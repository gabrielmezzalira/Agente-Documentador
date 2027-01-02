"""Campos do onboarding (definição de sucesso e irmãos). O que a Head de CS escreve vence para sempre."""
from __future__ import annotations

from services.cs_agente import comum, perguntas

NOMES = ("definicao_sucesso", "como_medir", "cadencia_reunioes")
COLUNAS = "project_id, campo, valor, origem, fonte_tipo, fonte_id, fonte_data, atualizado_em, atualizado_por"
MAX_VALOR = 2000


def ler(client, project_id: str) -> dict[str, dict]:
    linhas = client.table(comum.CAMPOS).select(COLUNAS).eq("project_id", project_id).execute().data or []
    return {l["campo"]: l for l in linhas}


def _gravar_do_agente(client, project_id: str, campo: str, valor: str, fonte: dict, *, novo: bool) -> None:
    linha = {"valor": valor, "fonte_tipo": fonte["tipo"], "fonte_id": fonte["id"], "fonte_data": fonte.get("data"),
             "atualizado_em": comum.agora_utc().isoformat(), "atualizado_por": None}
    if novo:
        try:
            client.table(comum.CAMPOS).insert({**linha, "project_id": project_id, "campo": campo, "origem": "agente"}).execute()
            return
        except Exception as exc:  # noqa: BLE001
            if not comum.duplicado(exc):  # alguém criou a linha entre a leitura e a gravação
                raise
    # O filtro por origem fica na própria gravação: uma edição feita agora há pouco não é atropelada.
    client.table(comum.CAMPOS).update(linha).eq("project_id", project_id).eq("campo", campo).eq("origem", "agente").execute()


def preencher(client, project_id: str, onboarding: dict | None) -> None:
    """`onboarding`: {"extracao": ExtracaoOnboarding, "extraido_em": ..., "fonte": {tipo, id, data}} do onboarding mais recente."""
    if not onboarding:
        return
    extracao, fonte = onboarding["extracao"], onboarding["fonte"]
    atuais = ler(client, project_id)
    for campo in NOMES:
        valor = comum.corte(extracao.get(campo), MAX_VALOR)
        if not valor:
            continue
        atual = atuais.get(campo)
        if atual and atual["origem"] == "cs":
            # Só um onboarding lido depois da edição merece pergunta: o de antes ela já viu e corrigiu.
            novo = comum.dt(onboarding["extraido_em"]) > comum.dt(atual["atualizado_em"])
            if campo == "definicao_sucesso" and novo and comum.normalizar(valor) != comum.normalizar(atual.get("valor") or ""):
                perguntas.criar(
                    client, project_id, tipo="revisar_definicao_sucesso", referencia_tipo=fonte["tipo"], referencia_id=fonte["id"],
                    pergunta=f"A transcrição de {comum.data_br(fonte.get('data'))} sugere outra definição de sucesso. Quer trocar a sua por ela?",
                    evidencia=valor, proposta={"definicao_sucesso": valor})
            continue
        if not atual or atual.get("valor") != valor or atual.get("fonte_id") != fonte["id"]:
            _gravar_do_agente(client, project_id, campo, valor, fonte, novo=atual is None)


def editar(client, project_id: str, valores: dict[str, str], pessoa_id: str | None) -> None:
    """Edição pela tela. Texto vazio também é decisão do CS: o agente não volta a preencher."""
    for campo, valor in valores.items():
        linha = {"valor": valor.strip() or None, "origem": "cs", "fonte_tipo": None, "fonte_id": None, "fonte_data": None,
                 "atualizado_em": comum.agora_utc().isoformat(), "atualizado_por": pessoa_id}
        client.table(comum.CAMPOS).upsert({**linha, "project_id": project_id, "campo": campo}, on_conflict="project_id,campo").execute()


def devolver_ao_agente(client, project_id: str, campo: str, onboarding: dict | None) -> None:
    """O valor volta a ser o da última extração, sem chamar o modelo de novo."""
    fonte = (onboarding or {}).get("fonte") or {}
    valor = comum.corte(((onboarding or {}).get("extracao") or {}).get(campo), MAX_VALOR) or None
    client.table(comum.CAMPOS).upsert({
        "project_id": project_id, "campo": campo, "valor": valor, "origem": "agente",
        "fonte_tipo": fonte.get("tipo") if valor else None, "fonte_id": fonte.get("id") if valor else None,
        "fonte_data": fonte.get("data") if valor else None,
        "atualizado_em": comum.agora_utc().isoformat(), "atualizado_por": None}, on_conflict="project_id,campo").execute()
