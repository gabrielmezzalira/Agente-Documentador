"""Visão de Projeto de Produto (spec 2026-12-19).

Todas as rotas carregam o projeto no servidor e validam o acesso. Projeto cujo
perfil não é Produto responde 404, então Tech e PTA não são afetados.
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query

from core.observability import falha_externa
from services.auth import require_project_access
from services.perfil_projeto import eh_produto
from services.produto import drive as drive_produto
from services.produto.dados import carregar, tabela_ausente
from services.produto.visao import montar
from services.supabase_client import get_client

router = APIRouter(prefix="/produto", tags=["produto"])

FUSO = ZoneInfo("America/Sao_Paulo")
MSG_NAO_ATIVADO = "Visão de Produto ainda não ativada no servidor (migração v30)."


def hoje():
    return datetime.now(FUSO).date()


def projeto_de_produto(client, project_id: str) -> dict:
    """Carrega o projeto do banco; 404 se não existe ou se o perfil não é Produto."""
    linhas = (
        client.table("projects").select("id, name, subarea, data_inicio, data_fim_contratada")
        .eq("id", project_id).limit(1).execute().data or []
    )
    if not linhas or not eh_produto(linhas[0]):
        raise HTTPException(status_code=404, detail="Projeto de Produto não encontrado")
    return linhas[0]


@router.get("/projetos/{project_id}", dependencies=[Depends(require_project_access)])
def visao_do_projeto(project_id: str) -> dict:
    client = get_client()
    projeto = projeto_de_produto(client, project_id)
    try:
        dados = carregar(client, projeto)
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        raise falha_externa("supabase.produto.visao", exc, "Não foi possível carregar o projeto", status_code=500)
    return montar(dados, hoje())


@router.get("/projetos/{project_id}/drive", dependencies=[Depends(require_project_access)])
def drive_do_projeto(project_id: str, pasta: Optional[str] = Query(default=None, max_length=200)) -> dict:
    client = get_client()
    projeto = projeto_de_produto(client, project_id)
    try:
        linhas = (
            client.table("produto_projetos").select("drive_pasta_id, drive_pasta_nome")
            .eq("project_id", project_id).limit(1).execute().data or []
        )
    except Exception as exc:  # noqa: BLE001
        if tabela_ausente(exc):
            return {"configurada": False, "ativo": False}
        raise falha_externa("supabase.produto.drive", exc, "Não foi possível ler a pasta do projeto", status_code=500)
    raiz = (linhas[0] if linhas else {}).get("drive_pasta_id")
    if not raiz:
        return {"configurada": False, "ativo": True}
    try:
        lista = drive_produto.listar(projeto["subarea"], raiz, pasta)
    except drive_produto.PastaInvalida as exc:
        raise HTTPException(status_code=404, detail=exc.mensagem)
    except Exception as exc:  # noqa: BLE001 — Google fora do ar, token vencido, sem acesso
        raise falha_externa("google.drive.produto", exc, "Não foi possível ler a pasta no Google Drive")
    return {"configurada": True, "ativo": True, **lista}
