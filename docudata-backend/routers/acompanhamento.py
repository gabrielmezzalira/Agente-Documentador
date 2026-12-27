"""Acompanhamento dos projetos por gerente (Rodada B1). Líder/owner; CTO e COO sem o PTA; Operações só o liberado."""
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query

from models.schemas import AcompDetalheResponse, AcompOperacionaisResponse, AcompanhamentoResponse
from services.acompanhamento import montar_acompanhamento, montar_detalhe
from services.acompanhamento_pessoas import montar_operacionais
from services.acesso import OBSERVADORES, exigir_acesso_observador, visiveis_do_observador
from services.auth import require_lideranca_ou_operacoes
from services.supabase_client import get_client

router = APIRouter(prefix="/acompanhamento", tags=["acompanhamento"])
SEM_ACESSO_PTA = "Seu perfil não alcança o PTA."


SUBAREAS = "^(dados|dev|pta|todos)$"


def _barrar_pta(subarea: str, pessoa: dict) -> None:
    if subarea == "pta" and pessoa["cargo"] in OBSERVADORES:
        raise HTTPException(403, SEM_ACESSO_PTA)


@router.get("", response_model=AcompanhamentoResponse)
def get_acompanhamento(subarea: str = Query("dados", pattern=SUBAREAS), gerente_email: str | None = Query(None),
                       pessoa: dict = Depends(require_lideranca_ou_operacoes)):
    _barrar_pta(subarea, pessoa)
    client = get_client()
    return montar_acompanhamento(client, subarea, gerente_email=gerente_email or None,
                                 visiveis=visiveis_do_observador(client, pessoa))


@router.get("/operacionais", response_model=AcompOperacionaisResponse)
def get_operacionais(subarea: str = Query("dados", pattern=SUBAREAS), gerente_email: str | None = Query(None),
                     pessoa: dict = Depends(require_lideranca_ou_operacoes)):
    _barrar_pta(subarea, pessoa)
    client = get_client()
    return montar_operacionais(client, subarea, gerente_email=gerente_email or None,
                               visiveis=visiveis_do_observador(client, pessoa))


@router.get("/projetos/{projeto_id}", response_model=AcompDetalheResponse)
def get_detalhe_projeto(projeto_id: str, pessoa: dict = Depends(require_lideranca_ou_operacoes)):
    try:
        UUID(projeto_id)
    except ValueError:
        raise HTTPException(404, "Projeto não encontrado")
    client = get_client()
    exigir_acesso_observador(client, pessoa, projeto_id)
    detalhe = montar_detalhe(client, projeto_id)
    if detalhe is None:
        raise HTTPException(404, "Projeto não encontrado")
    return detalhe
