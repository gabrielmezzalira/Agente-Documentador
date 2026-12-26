"""Aba Onboarding: o que o time que recebe o projeto precisa para entendê-lo.

Vale para qualquer subárea. Lê o que Produto cadastrou (links, decisor, pontos focais
e pasta do Drive), deixa a gestão completar os links e cria a Documentação inicial.
"""
from __future__ import annotations

from typing import Literal, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.concurrency import run_in_threadpool

from core.observability import falha_externa
from core.rate_limit import GEMINI_RATE_LIMIT, limiter
from models.schemas import GenerateResponse
from services import documentacao_inicial as doc_inicial
from services.acesso import exigir_acesso
from services.auth import require_not_operacional, require_project_access
from services.gemini_key import GeminiApiKeyNotConfigured, GeminiApiKeyStorageError, get_gemini_api_key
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


@router.post("/projetos/{project_id}/documentacao-inicial", response_model=GenerateResponse, status_code=201, dependencies=GESTAO)
@limiter.limit(GEMINI_RATE_LIMIT)
async def criar_documentacao_inicial(
    request: Request,
    response: Response,
    project_id: str,
    arquivos: list[UploadFile] = File(...),
    modo: Literal["gerar", "pronto"] = Form("pronto"),
    observacoes: Optional[str] = Form(None, max_length=2000),
) -> dict:
    """`pronto`: guarda o texto do arquivo, sem IA. `gerar`: a IA escreve a partir dos arquivos (bloqueado)."""
    if modo == "gerar" and not doc_inicial.GERACAO_IA_LIBERADA:
        raise HTTPException(status_code=403, detail="A geração com IA está bloqueada por enquanto.")
    client = get_client()
    linhas = client.table("projects").select("id, name, client, description").eq("id", project_id).limit(1).execute().data
    if not linhas:
        raise HTTPException(status_code=404, detail="Projeto não encontrado")
    if modo == "pronto" and len(arquivos) != 1:
        raise HTTPException(status_code=422, detail="Envie um arquivo só.")
    if len(arquivos) > doc_inicial.MAX_ARQUIVOS:
        raise HTTPException(status_code=422, detail=f"Envie de 1 a {doc_inicial.MAX_ARQUIVOS} arquivos.")

    lidos = [(a.filename, a.content_type, await a.read()) for a in arquivos]
    try:
        material = await run_in_threadpool(doc_inicial.ler_material, lidos)
        if modo == "pronto":
            conteudo = material[0][1]
        else:
            conteudo = await doc_inicial.gerar(linhas[0], material, observacoes, get_gemini_api_key())
    except doc_inicial.MaterialInvalido as exc:
        raise HTTPException(status_code=422, detail=exc.mensagem)
    except (GeminiApiKeyNotConfigured, GeminiApiKeyStorageError):
        raise  # o app já responde com a mensagem certa
    except Exception as exc:  # noqa: BLE001
        raise falha_externa("gemini.documentacao_inicial", exc, "Não foi possível gerar a Documentação inicial", status_code=502)

    try:
        salvo = client.table("generated_docs").insert(
            {"project_id": project_id, "doc_type": doc_inicial.DOC_TYPE, "sprint_number": None, "content": conteudo}
        ).execute().data
    except Exception as exc:  # noqa: BLE001
        raise falha_externa("supabase.documentacao_inicial", exc, "Não foi possível salvar o documento", status_code=500)
    return salvo[0]
