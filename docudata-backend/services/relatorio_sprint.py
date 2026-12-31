"""Relatório da sprint: o que o gerente escreve e os números que o DocuData junta.

Uma linha por sprint, com três versões separadas de propósito: o rascunho (`texto` e `pessoas`), o que foi enviado à
liderança (`lideranca`) e o que foi enviado a cada operacional (`operacionais`). Editar não muda o que já foi enviado.
Nunca leva nota final, posição no ranking nem dado individual de colega.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from html import escape

from core.observability import registrar_falha_interna
from services import google_agenda as google
from services.email_service import _base_template, send_email
from services.performance import _entrega_por_projeto, _qualidade_por_projeto, _retrabalho_por_projeto
from services.performance_historico import listar_historico
from services.pontuacao import atualizar_entrega_das_sprints
from services.regua_performance import versao_da_linha

MINIMO_PARA_MEDIA = 5
JANELA_DA_MEDIA = timedelta(days=30)
CAMPOS = ("forte", "melhorar", "acao")
PONTUACAO = "pontuacao_operacional_sprint"


def _indicadores(linha: dict) -> dict:
    v2 = versao_da_linha(linha) >= 2
    media = linha.get("gerente_media")
    return {
        "entrega": _entrega_por_projeto([linha]),
        "qualidade": _retrabalho_por_projeto([linha]) if v2 else _qualidade_por_projeto([linha], 0.5),
        "gerente": float(media) if media is not None else None,
    }


def _medias_da_tech(client, fim: str) -> dict:
    """Média dos Builders de Tech: a última sprint fechada de cada um nos 30 dias até `fim`. Some com menos de 5
    pessoas, para ninguém deduzir a nota de um colega."""
    projetos = [p["id"] for p in client.table("projects").select("id").eq("subarea", "dados").execute().data or []]
    desde = (datetime.fromisoformat(fim.replace("Z", "+00:00")) - JANELA_DA_MEDIA).isoformat()
    linhas = client.table(PONTUACAO).select("*").in_("projeto_id", projetos).gte("sprint_fim", desde).lte("sprint_fim", fim).execute().data or []
    donos = {o["id"]: (o.get("email") or o["id"]).strip().lower()
             for o in client.table("operacionais").select("id, email").in_("id", sorted({l["operacional_id"] for l in linhas})).execute().data or []} if linhas else {}
    ultima: dict[str, dict] = {}
    for l in sorted(linhas, key=lambda l: l["sprint_fim"]):
        ultima[donos.get(l["operacional_id"], l["operacional_id"])] = _indicadores(l)
    medias = {}
    for k in ("entrega", "qualidade", "gerente"):
        valores = [i[k] for i in ultima.values() if i[k] is not None]
        medias[k] = round(sum(valores) / len(valores), 1) if len(valores) >= MINIMO_PARA_MEDIA else None
    return medias


def numeros(client, sprint_id: str, ids: list[str], com_tasks: bool = False) -> dict[str, dict]:
    """Por operacional, os números travados no fechamento. Vazio enquanto a avaliação não foi confirmada."""
    if not ids:
        return {}
    atualizar_entrega_das_sprints(client, [sprint_id])
    linhas = client.table(PONTUACAO).select("*").eq("sprint_id", sprint_id).in_("operacional_id", ids).execute().data or []
    if not linhas:
        return {}
    medias = _medias_da_tech(client, max(l["sprint_fim"] for l in linhas))
    saida = {}
    for l in linhas:
        valores = _indicadores(l)
        saida[l["operacional_id"]] = {
            "indicadores": [{"nome": nome, "valor": valores[k], "maximo": maximo, "media": medias[k]}
                            for k, nome, maximo in (("entrega", "Entrega", 100), ("qualidade", "Qualidade", 100), ("gerente", "Avaliação do gerente", 5))],
            "divergencia": _divergencia(valores),
            "tasks": _tasks(client, l["operacional_id"], sprint_id) if com_tasks else [],
        }
    return saida


def _divergencia(v: dict) -> str | None:
    """Sinal só para a liderança: número e leitura do gerente apontando para lados opostos."""
    if v["entrega"] is None or v["gerente"] is None:
        return None
    if v["entrega"] >= 80 and v["gerente"] < 3:
        return "Entrega alta e avaliação do gerente baixa"
    if v["entrega"] < 60 and v["gerente"] >= 4:
        return "Entrega baixa e avaliação do gerente alta"
    return None


def _tasks(client, operacional_id: str, sprint_id: str) -> list[dict]:
    h = listar_historico(client, [operacional_id], sprint_id=sprint_id)
    eventos = h["entrega"] + [e for e in h["qualidade"] if e["o_que"].startswith("Reaberta")]
    return [{"titulo": e["titulo"], "o_que": e["o_que"], "efeito": e.get("efeito"), "tom": e["tom"]} for e in eventos]


def para_operacional(pessoa: dict, nums: dict | None) -> dict:
    """Só o que é da pessoa. O recado para a liderança e o alerta de divergência ficam de fora."""
    nums = nums or {}
    return {**{c: pessoa.get(c) or "" for c in CAMPOS}, "indicadores": nums.get("indicadores", []), "tasks": nums.get("tasks", [])}


# ---------------------------------------------------------------- e-mails, sem nenhum conteúdo do relatório

def _enviar(emails: list[str], assunto: str, titulo: str, corpo: str, link: str, rodape: str) -> None:
    html = _base_template(titulo, f"{corpo}<p><a class=\"btn\" href=\"{escape(link)}\">Abrir</a></p>", rodape=rodape)
    for email in emails:
        try:
            send_email(email, " ".join(assunto.split()), html)
        except Exception as exc:  # noqa: BLE001
            registrar_falha_interna("relatorio_sprint.email", exc)


def avisar_lideranca(emails: list[str], projeto: str, sprint: int) -> None:
    _enviar(emails, f"[DocuData] Relatório da Sprint {sprint} de {projeto}", "Relatório da sprint",
            f"<p>O gerente de <strong>{escape(projeto)}</strong> enviou o relatório da Sprint {sprint}.</p>",
            f"{google.endereco_do_site()}/acompanhamento?visao=ritos", "Este email foi enviado automaticamente pelo DocuData porque você é da liderança.")


def avisar_operacionais(emails: list[str], projeto: str, sprint: int) -> None:
    _enviar(emails, f"[DocuData] Seu relatório da Sprint {sprint} de {projeto}", "Seu relatório da sprint",
            f"<p>Seu gerente enviou o seu relatório da Sprint {sprint} do projeto <strong>{escape(projeto)}</strong>. Só você o recebe.</p>",
            f"{google.endereco_do_site()}/perfil?aba=relatorios", "Este email foi enviado automaticamente pelo DocuData porque você faz parte deste projeto.")
