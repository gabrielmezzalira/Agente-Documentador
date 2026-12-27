"""Projetos e conquistas do Meu perfil. Cada pessoa só vê os próprios: a rota não recebe id de ninguém."""
from fastapi import APIRouter, Depends

from core.observability import falha_externa
from services import conquistas
from services import google_agenda as google
from services.auth import get_current_pessoa
from services.produto.dados import MARCAS_TABELA_AUSENTE
from services.supabase_client import get_client

router = APIRouter(prefix="/perfil", tags=["perfil"])


def _conectou_o_citi(client, pessoa_id: str) -> bool:
    """Só contas do CITi conectam (services/google_agenda.py). Conexão expirada continua valendo:
    a pessoa já provou que é do CITi."""
    try:
        return pessoa_id in google.conexoes(client, [pessoa_id])
    except Exception as exc:  # noqa: BLE001
        if google.TABELA in str(exc) and any(m in str(exc) for m in MARCAS_TABELA_AUSENTE):
            return False
        raise


@router.get("/conquistas")
def minhas_conquistas(pessoa: dict = Depends(get_current_pessoa)) -> dict:
    client = get_client()
    try:
        if not _conectou_o_citi(client, pessoa["id"]):
            return {"liberado": False, "projetos": [], "conquistas": []}
        return {"liberado": True, **conquistas.montar(client, pessoa)}
    except Exception as exc:  # noqa: BLE001
        raise falha_externa("supabase.conquistas", exc, "Não foi possível carregar suas conquistas", status_code=500)
