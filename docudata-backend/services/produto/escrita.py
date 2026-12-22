"""Gravações da visão de Produto (parte c). Só tabelas de Produto (v30).

Cada função recebe IDs já conferidos pelo router (projeto carregado no servidor,
acesso validado). Sem a v30, a gravação vira 503 com mensagem fixa.
"""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import HTTPException

from core.observability import falha_externa
from services.produto.dados import coluna_ausente, tabela_ausente

MSG_NAO_ATIVADO = "Visão de Produto ainda não ativada no servidor (migração v30)."


def agora() -> str:
    return datetime.now(timezone.utc).isoformat()


def erro(exc: Exception, escopo: str) -> HTTPException:
    if isinstance(exc, HTTPException):
        return exc
    if coluna_ausente(exc):  # antes da tabela: o erro de coluna também cita a tabela
        return HTTPException(status_code=503, detail="Este campo ainda não está ativado no servidor (migração v31)")
    if tabela_ausente(exc):
        return HTTPException(status_code=503, detail=MSG_NAO_ATIVADO)
    return falha_externa(f"supabase.produto.{escopo}", exc, "Não foi possível salvar", status_code=500)


def upsert_um(client, tabela: str, chave: str, linha: dict) -> dict:
    """Upsert por chave primária (uma linha por projeto/sprint/task/entregável)."""
    linha = {**linha, "updated_at": agora()}
    try:
        r = client.table(tabela).upsert(linha, on_conflict=chave).execute().data or []
    except Exception as exc:  # noqa: BLE001
        raise erro(exc, tabela)
    return r[0] if r else linha


def inserir(client, tabela: str, linha: dict) -> dict:
    try:
        r = client.table(tabela).insert(linha).execute().data or []
    except Exception as exc:  # noqa: BLE001
        raise erro(exc, tabela)
    return r[0] if r else linha


def atualizar(client, tabela: str, item_id: str, campos: dict) -> dict:
    try:
        r = client.table(tabela).update(campos).eq("id", item_id).execute().data or []
    except Exception as exc:  # noqa: BLE001
        raise erro(exc, tabela)
    if not r:
        raise HTTPException(status_code=404, detail="Não encontrado")
    return r[0]


def apagar(client, tabela: str, item_id: str) -> None:
    try:
        client.table(tabela).delete().eq("id", item_id).execute()
    except Exception as exc:  # noqa: BLE001
        raise erro(exc, tabela)


def project_id_do_item(client, tabela: str, item_id: str) -> str:
    """Resolve o projeto de um item de tabela de Produto antes de validar o acesso."""
    try:
        r = client.table(tabela).select("project_id").eq("id", item_id).limit(1).execute().data or []
    except Exception as exc:  # noqa: BLE001
        raise erro(exc, tabela)
    if not r:
        raise HTTPException(status_code=404, detail="Não encontrado")
    return r[0]["project_id"]
