"""Mapa de oportunidades. Quem vê e quem altera é decidido em services/mapa_oportunidades.py, para cada projeto."""
from datetime import date
from decimal import Decimal
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field

from services import mapa_oportunidades as mapa
from services.auth import get_current_pessoa
from services.projeto_contrato import eh_uuid
from services.supabase_client import get_client

router = APIRouter(tags=["oportunidades"])

Impactado = Literal["equipe_operacional", "departamento", "decisor", "empresa_toda"]


class Campos(BaseModel):
    titulo: str = Field("", max_length=200)
    dor: str = Field("", max_length=4000)
    ganho: str = Field("", max_length=4000)
    impactados: list[Impactado] = Field(default_factory=list, max_length=4)
    quem_impacta: Optional[str] = Field(None, max_length=300)
    cliente_falou: bool = False
    tipo: Optional[Literal["projeto", "aditivo", "renovacao", "retainer", "a_definir"]] = None


class Validacao(Campos):
    versao: int


class Descarte(BaseModel):
    versao: int
    motivo: str = Field(..., max_length=2000)


class Versao(BaseModel):
    versao: int


class Andamento(BaseModel):
    versao: int
    estado: Optional[Literal["validada", "apresentada", "qualificada", "negociacao"]] = None
    proximo_passo: Optional[str] = Field(None, max_length=600)
    prazo: Optional[date] = None
    valor_fechado: Optional[Decimal] = Field(None, ge=0, le=Decimal("999999999.99"), decimal_places=2)


def _fazer(acao, *args):
    try:
        return acao(get_client(), *args)
    except Exception as exc:  # noqa: BLE001
        raise mapa.traduzir(exc)


def _projeto(project_id: str) -> str:
    if not eh_uuid(project_id):
        raise HTTPException(status_code=404, detail="Projeto não encontrado")
    return project_id


@router.get("/projects/{project_id}/oportunidades")
def listar(project_id: str, pessoa: dict = Depends(get_current_pessoa)) -> dict:
    return _fazer(mapa.listar, pessoa, _projeto(project_id))


@router.post("/projects/{project_id}/oportunidades", status_code=201)
def registrar(project_id: str, body: Campos, pessoa: dict = Depends(get_current_pessoa)) -> dict:
    return _fazer(mapa.registrar, pessoa, _projeto(project_id), body.model_dump())


@router.get("/oportunidades/{oportunidade_id}/fontes/{ref}")
def abrir_fonte(oportunidade_id: str, ref: str, pessoa: dict = Depends(get_current_pessoa)) -> Response:
    """O documento de onde saiu um fato. Sempre como download: nada enviado por alguém é renderizado na origem do DocuData."""
    nome, mime, dados = _fazer(mapa.fonte, pessoa, oportunidade_id, ref)
    return Response(content=dados, media_type=mime, headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff", "Content-Disposition": f'attachment; filename="{nome}"'})


@router.post("/oportunidades/{oportunidade_id}/validar")
def validar(oportunidade_id: str, body: Validacao, pessoa: dict = Depends(get_current_pessoa)) -> dict:
    return _fazer(mapa.validar, pessoa, oportunidade_id, body.versao, body.model_dump())


@router.post("/oportunidades/{oportunidade_id}/descartar")
def descartar(oportunidade_id: str, body: Descarte, pessoa: dict = Depends(get_current_pessoa)) -> dict:
    return _fazer(mapa.descartar, pessoa, oportunidade_id, body.versao, body.motivo)


@router.post("/oportunidades/{oportunidade_id}/recuperar")
def recuperar(oportunidade_id: str, body: Versao, pessoa: dict = Depends(get_current_pessoa)) -> dict:
    return _fazer(mapa.recuperar, pessoa, oportunidade_id, body.versao)


@router.patch("/oportunidades/{oportunidade_id}/andamento")
def conduzir(oportunidade_id: str, body: Andamento, pessoa: dict = Depends(get_current_pessoa)) -> dict:
    dados = body.model_dump(exclude_unset=True, exclude={"versao"})
    if dados.get("valor_fechado") is not None:
        dados["valor_fechado"] = float(dados["valor_fechado"])
    return _fazer(mapa.conduzir, pessoa, oportunidade_id, body.versao, dados)
