"""Quando o agente roda. Uma linha por projeto em `cs_agente_estado` guarda o pedido e a situação do processamento.

Os gatilhos (gatilhos.py) só marcam o projeto; quem trabalha é a rotina de um em um minuto (main.py) ou a tarefa em segundo plano da
própria requisição. Assim, vários registros seguidos viram um retrato só, e um reinício do servidor não perde o pedido.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta

from core.observability import registrar_falha_interna
from services.cs_agente import anexos, avisos, campos, comum, drive, escopo, extracao, fase, oportunidades, retrato
from services.cs_agente.gatilhos import agendar, marcar
from services.cs_agente.modelo import TetoAtingido
from services.supabase_client import get_client

logger = logging.getLogger(__name__)

RESERVA = timedelta(minutes=30)  # processo que caiu no meio: outro assume depois disso
REPETIR_EM = timedelta(minutes=10)
MAX_TENTATIVAS = 3
POR_RODADA = 5


def _reservar(client, linha: dict, agora: datetime) -> bool:
    """Só quem trocar a linha processa o projeto: a rotina e a requisição podem chegar juntas."""
    consulta = client.table(comum.ESTADO).update({"iniciado_em": agora.isoformat(), "agendado_para": None, "updated_at": agora.isoformat()}).eq("project_id", linha["project_id"])
    for coluna in ("agendado_para", "iniciado_em"):
        consulta = consulta.eq(coluna, linha[coluna]) if linha.get(coluna) else consulta.is_(coluna, "null")
    return bool(consulta.execute().data)


def _pronta(linha: dict, agora: datetime) -> bool:
    if linha.get("iniciado_em"):
        return comum.dt(linha["iniciado_em"]) <= agora - RESERVA
    return bool(linha.get("agendado_para")) and comum.dt(linha["agendado_para"]) <= agora


# ---------------------------------------------------------------- processamento

def processar_projeto(project_id: str, client=None) -> None:
    """Entrada das tarefas em segundo plano e da rotina. Nunca levanta; o resultado fica em `cs_agente_estado`."""
    try:
        client = client or get_client()
        agora = comum.agora_utc()
        linhas = client.table(comum.ESTADO).select("*").eq("project_id", project_id).execute().data or []
        if not linhas or not _pronta(linhas[0], agora) or not _reservar(client, linhas[0], agora):
            return
        linha = linhas[0]
        if linha.get("iniciado_em"):  # o processo anterior caiu: conta como tentativa, para não repetir sem fim
            linha["tentativas"] = (linha.get("tentativas") or 0) + 1
            if linha["tentativas"] >= MAX_TENTATIVAS:
                _encerrar(client, linha, "interrompido")
                return
        try:
            erro = _rodar(client, project_id, linha, agora)
        except Exception as exc:  # noqa: BLE001
            registrar_falha_interna("cs_agente.processar", exc)
            erro = extracao.codigo_do_erro(exc)
        _encerrar(client, linha, erro)
    except Exception as exc:  # noqa: BLE001
        if not comum.migracao_ausente(exc):
            registrar_falha_interna("cs_agente.fila", exc)


def _encerrar(client, linha: dict, erro: str | None) -> None:
    agora, pid = comum.agora_utc(), linha["project_id"]
    tentativas = (linha.get("tentativas") or 0) + 1 if erro else 0
    client.table(comum.ESTADO).update({"iniciado_em": None, "resultado": "falhou" if erro else "pronto", "erro_codigo": erro,
                                       "tentativas": tentativas, "updated_at": agora.isoformat()}).eq("project_id", pid).execute()
    if erro and erro != "sem_chave" and tentativas < MAX_TENTATIVAS:
        # Só se ninguém marcou de novo enquanto rodava.
        client.table(comum.ESTADO).update({"agendado_para": (agora + REPETIR_EM * tentativas).isoformat(), "gatilho": "nova_tentativa"}) \
            .eq("project_id", pid).is_("agendado_para", "null").execute()


def _rodar(client, project_id: str, linha: dict, agora: datetime) -> str | None:
    """Devolve o código do erro, ou None. Um documento que falhou não impede o retrato com o resto."""
    projeto = client.table("projects").select(comum.COLUNAS_PROJETO).eq("id", project_id).execute().data
    gatilho = linha.get("gatilho") or "rodada_diaria"
    if not projeto or projeto[0].get("subarea") == comum.PTA:
        return None
    projeto = projeto[0]
    if gatilho == "rodada_diaria" and not fase.acompanhado(projeto, agora.astimezone(comum.FUSO).date()):
        return None
    erro_drive = None
    try:
        drive.sincronizar(client, projeto, agora)
    except Exception as exc:  # noqa: BLE001
        # Pasta fora do ar ou sem acesso não impede o resto; a rotina de hora em hora tenta de novo.
        registrar_falha_interna("cs_agente.drive", exc)
        erro_drive = "drive"
    erro = extracao.extrair_pendentes(client, projeto, agora)
    avisos.avisar_sem_texto(client, projeto, agora)
    campos.preencher(client, project_id, extracao.onboarding_atual(client, project_id))
    if erro == "sem_chave":
        return erro
    if extracao.faltam_do_drive(client, projeto):
        # Pasta grande: continua lendo antes de escrever, para não gastar um retrato por parte.
        marcar(client, project_id, gatilho, timedelta(minutes=1))
        return erro
    try:
        erro = anexos.ler_pendentes(client, projeto, agora) or erro
    except Exception as exc:  # noqa: BLE001
        registrar_falha_interna("cs_agente.anexos", exc)
        erro = extracao.codigo_do_erro(exc)
    try:
        escopo.classificar_arquivos(client, projeto, agora)
        estado = client.table(comum.ESTADO).select("escopo_base, escopo_vistos").eq("project_id", project_id).execute().data[0]
        escopo.conferir(client, projeto, estado, agora)
    except TetoAtingido:
        pass  # fica para a próxima rodada
    except Exception as exc:  # noqa: BLE001
        registrar_falha_interna("cs_agente.escopo", exc)
        erro = extracao.codigo_do_erro(exc)
    try:
        retrato.gerar(client, projeto, gatilho, agora)
    except TetoAtingido:
        logger.info("cs_agente: teto diário atingido projeto=%s", project_id)
    try:
        oportunidades.procurar(client, projeto, agora, manual=gatilho == "manual")
    except Exception as exc:  # noqa: BLE001
        # O retrato já saiu: não vira falha na tela nem nova tentativa. O próximo registro procura de novo.
        registrar_falha_interna("cs_agente.oportunidades", exc)
    return erro or erro_drive


def processar_fila() -> None:
    """De um em um minuto: os projetos marcados cuja hora chegou e os que ficaram presos."""
    try:
        client = get_client()
        agora = comum.agora_utc()
        campos_fila = "project_id, agendado_para, iniciado_em"
        marcados = client.table(comum.ESTADO).select(campos_fila).lte("agendado_para", agora.isoformat()).order("agendado_para").limit(POR_RODADA).execute().data or []
        presos = client.table(comum.ESTADO).select(campos_fila).lte("iniciado_em", (agora - RESERVA).isoformat()).limit(POR_RODADA).execute().data or []
    except Exception as exc:  # noqa: BLE001
        if not comum.migracao_ausente(exc):
            registrar_falha_interna("cs_agente.fila", exc)
        return
    for project_id in dict.fromkeys(l["project_id"] for l in [*marcados, *presos] if _pronta(l, agora)):
        processar_projeto(project_id, client)


def rodada_diaria() -> None:
    """De madrugada: marca cada projeto acompanhado. Quem decide se há o que escrever é o hash do contexto."""
    try:
        client = get_client()
        client.table(comum.ESTADO).select("project_id").limit(1).execute()  # sem a v46, para aqui
        hoje = comum.agora_utc().astimezone(comum.FUSO).date()
        projetos = client.table("projects").select("id, subarea, is_delivered, data_fim_contratada, periodo_garantia_dias").in_("subarea", ["dados", "dev", "produto"]).execute().data or []
        for p in projetos:
            if fase.acompanhado(p, hoje):
                agendar(client, p["id"], "rodada_diaria", timedelta())
    except Exception as exc:  # noqa: BLE001
        if comum.migracao_ausente(exc):
            logger.info("agente da cronologia ainda não ativado (migração v46)")
            return
        registrar_falha_interna("cs_agente.rodada_diaria", exc)
