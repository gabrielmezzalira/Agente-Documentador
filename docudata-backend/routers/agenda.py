"""Aba Agenda de Tech e PTA: uma semana por vez, com os eventos cadastrados à mão.

Usa a mesma tabela da agenda de Produto, mas não depende das datas do contrato.
Todo o time do projeto lê; só a gestão grava.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Annotated, Optional
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query

from core.observability import falha_externa
from services.acesso import exigir_acesso
from services.auth import require_not_operacional, require_project_access
from services.produto import escrita
from services.produto.dados import tabela_ausente
from services.produto.eventos import EventoNovo, EventoUpdate
from services.produto.visao import DIAS, hora_curta, rotulo_semana
from services.supabase_client import get_client

router = APIRouter(prefix="/agenda", tags=["agenda"])

FUSO = ZoneInfo("America/Sao_Paulo")
TABELA = "produto_eventos"


def hoje() -> date:
    return datetime.now(FUSO).date()


def _exigir_projeto(client, project_id: str) -> None:
    if not client.table("projects").select("id").eq("id", project_id).limit(1).execute().data:
        raise HTTPException(status_code=404, detail="Projeto não encontrado")


def _exigir_acesso_ao_evento(client, pessoa: dict, evento_id: str) -> None:
    exigir_acesso(client, pessoa, escrita.project_id_do_item(client, TABELA, evento_id))


@router.get("/projetos/{project_id}", dependencies=[Depends(require_project_access)])
def ver_semana(
    project_id: str,
    dia: Annotated[Optional[date], Query(ge=date(2000, 1, 1), le=date(2100, 1, 1))] = None,
) -> dict:
    """A semana que contém `dia` (sem ele, a atual). Sábado e domingo só aparecem com evento."""
    client = get_client()
    _exigir_projeto(client, project_id)
    ref = dia or hoje()
    segunda = ref - timedelta(days=ref.weekday())
    ativo, eventos = True, []
    try:
        eventos = (
            client.table(TABELA).select("id, data, hora, tipo, titulo, detalhe").eq("project_id", project_id)
            .gte("data", segunda.isoformat()).lte("data", (segunda + timedelta(days=6)).isoformat())
            .execute().data or []
        )
    except Exception as exc:  # noqa: BLE001
        if not tabela_ausente(exc):
            raise falha_externa("supabase.agenda", exc, "Não foi possível carregar a agenda", status_code=500)
        ativo = False  # sem a v30: a semana abre vazia e sem edição

    por_dia: dict[str, list[dict]] = {}
    for e in sorted(eventos, key=lambda e: str(e.get("hora") or "")):
        por_dia.setdefault(str(e["data"])[:10], []).append({
            "evento_id": e["id"], "tipo": e["tipo"], "hora": hora_curta(e.get("hora")),
            "titulo": e["titulo"], "detalhe": e.get("detalhe") or None,
        })
    dias = []
    for i in range(7):
        d = (segunda + timedelta(days=i)).isoformat()
        if i < 5 or d in por_dia:
            dias.append({"data": d, "dia": DIAS[i], "recesso": False, "itens": por_dia.get(d, [])})
    return {
        "ativo": ativo,
        "hoje": hoje().isoformat(),
        "segunda": segunda.isoformat(),
        "rotulo": rotulo_semana(segunda, segunda + timedelta(days=4)),
        "dias": dias,
    }


@router.post("/projetos/{project_id}/eventos", status_code=201, dependencies=[Depends(require_project_access)])
def criar_evento(project_id: str, data: EventoNovo, pessoa: dict = Depends(require_not_operacional)) -> dict:
    client = get_client()
    _exigir_projeto(client, project_id)
    return escrita.inserir(client, TABELA, {
        "project_id": project_id, **data.model_dump(mode="json"), "criado_por": pessoa.get("id"),
    })


@router.patch("/eventos/{evento_id}")
def editar_evento(evento_id: str, data: EventoUpdate, pessoa: dict = Depends(require_not_operacional)) -> dict:
    client = get_client()
    _exigir_acesso_ao_evento(client, pessoa, evento_id)
    campos = data.model_dump(exclude_unset=True, mode="json")
    if not campos:
        raise HTTPException(status_code=422, detail="Nada para alterar")
    return escrita.atualizar(client, TABELA, evento_id, {**campos, "updated_at": escrita.agora()})


@router.delete("/eventos/{evento_id}", status_code=204)
def apagar_evento(evento_id: str, pessoa: dict = Depends(require_not_operacional)) -> None:
    client = get_client()
    _exigir_acesso_ao_evento(client, pessoa, evento_id)
    escrita.apagar(client, TABELA, evento_id)
