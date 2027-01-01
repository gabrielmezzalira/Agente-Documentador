"""Perguntas do agente para a Head de CS. Ele desconfia e pergunta; quem conclui é ela."""
from __future__ import annotations

from datetime import date
from uuid import uuid4

from fastapi import HTTPException

from services.cs_agente import comum

COLUNAS = ("id, project_id, tipo, referencia_tipo, referencia_id, pergunta, evidencia, proposta, estado, "
           "respondida_por, respondida_em, observacao, created_at")
TIPOS_DE_REFERENCIA = ("contrato", "proposta", "prd")
TIPOS_QUE_CORRIGE = (*TIPOS_DE_REFERENCIA, "repasse_feedback")


def criar(client, project_id: str, *, tipo: str, referencia_tipo: str, referencia_id: str, pergunta: str,
          evidencia: str = "", proposta: dict | None = None) -> bool:
    """Uma pergunta por referência e tipo, para sempre: pendente ou respondida, ela não volta."""
    existe = (client.table(comum.PERGUNTAS).select("id").eq("project_id", project_id).eq("tipo", tipo)
              .eq("referencia_id", referencia_id).limit(1).execute().data)
    if existe:
        return False
    try:
        client.table(comum.PERGUNTAS).insert({
            "id": str(uuid4()), "project_id": project_id, "tipo": tipo, "referencia_tipo": referencia_tipo,
            "referencia_id": referencia_id, "pergunta": comum.corte(pergunta, 400), "evidencia": comum.corte(evidencia, 1200),
            "proposta": proposta, "estado": "pendente", "created_at": comum.agora_utc().isoformat(),
        }).execute()
    except Exception as exc:  # noqa: BLE001
        if comum.duplicado(exc):
            return False
        raise
    return True


def listar(client, project_id: str, estado: str | None = None) -> list[dict]:
    consulta = client.table(comum.PERGUNTAS).select(COLUNAS).eq("project_id", project_id)
    if estado:
        consulta = consulta.eq("estado", estado)
    return consulta.order("created_at", desc=True).execute().data or []


def confirmadas_como(client, project_id: str, classes: tuple[str, ...]) -> list[dict]:
    """Arquivos do gerente ou do discovery que a Head de CS confirmou ser contrato, PRD, proposta ou onboarding."""
    return [p for p in listar(client, project_id, "confirmada")
            if p["tipo"] == "outra" and (p.get("proposta") or {}).get("classificar_como") in classes]


def responder(client, pergunta: dict, estado: str, observacao: str | None, pessoa_id: str | None) -> dict:
    linha = {"estado": estado, "observacao": comum.corte(observacao, 1000) or None, "respondida_por": pessoa_id,
             "respondida_em": comum.agora_utc().isoformat()}
    # Só a primeira resposta vale: dois cliques, ou duas pessoas, não trocam o que já entrou na cronologia.
    salvo = client.table(comum.PERGUNTAS).update(linha).eq("id", pergunta["id"]).eq("estado", "pendente").execute().data
    if not salvo:
        raise HTTPException(status_code=409, detail="Esta pergunta já foi respondida.")
    if estado == "confirmada":
        _aplicar(client, pergunta, pessoa_id)
    return salvo[0]


def _aplicar(client, pergunta: dict, pessoa_id: str | None) -> None:
    from services.cs_agente import campos  # campos também cria perguntas

    proposta = pergunta.get("proposta") or {}
    if pergunta["tipo"] == "revisar_definicao_sucesso" and proposta.get("definicao_sucesso"):
        campos.editar(client, pergunta["project_id"], {"definicao_sucesso": proposta["definicao_sucesso"]}, pessoa_id)
    elif pergunta["referencia_tipo"] == "cs_documento" and proposta.get("classificar_como") in TIPOS_QUE_CORRIGE:
        corrigir_tipo(client, pergunta["referencia_id"], proposta["classificar_como"], proposta.get("data"))


def corrigir_tipo(client, doc_id: str, tipo: str, data_do_conteudo: str | None) -> None:
    client.table("cs_documentos").update({"tipo": tipo}).eq("id", doc_id).execute()
    try:  # o dia da call, não o do anexo, conta como último contato
        data = date.fromisoformat(data_do_conteudo or "").isoformat() if tipo == "repasse_feedback" else None
    except ValueError:  # a data vem do modelo
        return
    if data:
        client.table("cs_documentos").update({"data_reuniao": data}).eq("id", doc_id).is_("data_reuniao", "null").execute()
