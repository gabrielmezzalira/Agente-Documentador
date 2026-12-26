"""Aba Onboarding: o que o time que recebe o projeto precisa para entendê-lo.

Vale para qualquer subárea. Lê o que Produto cadastrou (links, decisor, pontos focais
e pasta do Drive) e deixa a gestão do projeto completar os links.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from core.observability import falha_externa
from services.acesso import exigir_acesso
from services.auth import require_not_operacional, require_project_access
from services.produto import escrita
from services.produto.dados import coluna_ausente, tabela_ausente
from services.produto.links import LinkNovo, gravar, ordenar
from services.supabase_client import get_client

router = APIRouter(prefix="/onboarding", tags=["onboarding"])

GESTAO = [Depends(require_not_operacional), Depends(require_project_access)]


def _exigir_projeto(client, project_id: str) -> None:
    if not client.table("projects").select("id").eq("id", project_id).limit(1).execute().data:
        raise HTTPException(status_code=404, detail="Projeto não encontrado")


def _dados_de_produto(client, project_id: str) -> dict:
    def ler(campos: str) -> dict:
        r = client.table("produto_projetos").select(campos).eq("project_id", project_id).limit(1).execute().data or []
        return r[0] if r else {}

    campos = "pontos_focais, drive_pasta_id, drive_pasta_nome"
    try:
        return ler(f"{campos}, decisor")
    except Exception as exc:  # noqa: BLE001
        if not coluna_ausente(exc):  # sem a v31 não há decisor; o resto continua valendo
            raise
        return ler(campos)


@router.get("/projetos/{project_id}", dependencies=[Depends(require_project_access)])
def ver(project_id: str) -> dict:
    client = get_client()
    _exigir_projeto(client, project_id)
    try:
        produto = _dados_de_produto(client, project_id)
        links = client.table("produto_links").select("id, tipo, url").eq("project_id", project_id).execute().data or []
    except Exception as exc:  # noqa: BLE001
        if tabela_ausente(exc):  # sem a v30: a aba abre só com o que é do projeto
            return {"ativo": False, "links": [], "decisor": None, "pontos_focais": None, "pasta_drive": None}
        raise falha_externa("supabase.onboarding", exc, "Não foi possível carregar o onboarding", status_code=500)
    pasta = produto.get("drive_pasta_id")
    return {
        "ativo": True,
        "links": ordenar(links),
        "decisor": produto.get("decisor"),
        "pontos_focais": produto.get("pontos_focais"),
        "pasta_drive": {
            "nome": produto.get("drive_pasta_nome"),
            "url": f"https://drive.google.com/drive/folders/{pasta}",
        } if pasta else None,
    }


@router.put("/projetos/{project_id}/links", dependencies=GESTAO)
def definir_link(project_id: str, data: LinkNovo) -> dict:
    client = get_client()
    _exigir_projeto(client, project_id)
    return gravar(client, project_id, data)


@router.delete("/links/{item_id}", status_code=204)
def apagar_link(item_id: str, pessoa: dict = Depends(require_not_operacional)) -> None:
    client = get_client()
    exigir_acesso(client, pessoa, escrita.project_id_do_item(client, "produto_links", item_id))
    escrita.apagar(client, "produto_links", item_id)
