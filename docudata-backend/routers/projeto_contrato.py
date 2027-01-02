"""Contrato e PRD do projeto: envio, troca com histórico, listagem e download.

Escreve quem gerencia o projeto; leem também CTO, COO e Operações (CS). Operacional não acessa: o contrato
pode ter valores. Rotas síncronas de propósito: ler PDF e DOCX roda no threadpool, fora do event loop.
"""
from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile

from models.schemas import DocumentoContratoRascunho, DocumentoContratoResponse
from services import envio_em_partes, projeto_contrato as contrato
from services.acesso import GESTAO, exigir_acesso
from services.auth import get_current_pessoa, require_leitura_gestao, require_not_operacional
from services.cs_documentos import MIMES, nome_para_baixar
from services.supabase_client import get_client

router = APIRouter(prefix="/projects", tags=["projeto-contrato"])


def _projeto_com_acesso(client, pessoa: dict, project_id: str) -> dict:
    if not contrato.eh_uuid(project_id):
        raise HTTPException(status_code=404, detail="Projeto não encontrado")
    exigir_acesso(client, pessoa, project_id)
    projeto = client.table("projects").select("id, name").eq("id", project_id).execute().data
    if not projeto:
        raise HTTPException(status_code=404, detail="Projeto não encontrado")
    return projeto[0]


@router.put("/documentos-partes/{envio_id}/{n}", status_code=204)
def enviar_parte(envio_id: str, n: int, parte: UploadFile = File(...), pessoa: dict = Depends(get_current_pessoa)):
    """Arquivo que não cabe numa requisição do proxy: sobe em partes, e as rotas abaixo recebem só o `envio_id`."""
    if pessoa["cargo"] not in GESTAO:
        raise HTTPException(status_code=403, detail="Operacional não envia contrato nem PRD")
    envio_em_partes.guardar_parte(get_client(), pessoa["id"], envio_id, n, parte.file.read(envio_em_partes.PARTE_BYTES + 1))


@router.post("/documentos-rascunho", response_model=DocumentoContratoRascunho, status_code=201)
def enviar_rascunho(
    tipo: str = Form(...), arquivo: UploadFile | None = File(None), envio_id: str | None = Form(None),
    partes: int | None = Form(None), nome: str | None = Form(None), pessoa: dict = Depends(get_current_pessoa),
):
    """Primeiro passo da criação do projeto: cada arquivo sobe sozinho e ainda não pertence a projeto nenhum."""
    if pessoa["cargo"] not in GESTAO:
        raise HTTPException(status_code=403, detail="Operacional não cria projeto")
    client = get_client()
    dados, nome = envio_em_partes.ler(client, pessoa["id"], arquivo, envio_id, partes, nome)
    return contrato.guardar_rascunho(client, contrato.validar(tipo, dados, nome), dados, pessoa["id"])


@router.get("/{project_id}/documentos-contrato", response_model=list[DocumentoContratoResponse])
def listar_documentos(project_id: str, pessoa: dict = Depends(require_leitura_gestao)):
    client = get_client()
    _projeto_com_acesso(client, pessoa, project_id)
    return contrato.listar(client, project_id)


@router.post("/{project_id}/documentos-contrato", response_model=DocumentoContratoResponse, status_code=201)
def anexar_documento(
    project_id: str, tipo: str = Form(...), arquivo: UploadFile | None = File(None), envio_id: str | None = Form(None),
    partes: int | None = Form(None), nome: str | None = Form(None), pessoa: dict = Depends(require_not_operacional),
):
    """Anexa ou troca: a versão anterior continua guardada."""
    client = get_client()
    _projeto_com_acesso(client, pessoa, project_id)
    dados, nome = envio_em_partes.ler(client, pessoa["id"], arquivo, envio_id, partes, nome)
    return contrato.nova_versao(client, project_id, contrato.validar(tipo, dados, nome), dados, pessoa["id"])


@router.get("/{project_id}/documentos-contrato/{doc_id}/arquivo")
def baixar_documento(project_id: str, doc_id: str, pessoa: dict = Depends(require_leitura_gestao)):
    client = get_client()
    projeto = _projeto_com_acesso(client, pessoa, project_id)
    doc, dados = contrato.baixar(client, project_id, doc_id)
    nome = nome_para_baixar(f"{doc['tipo']} {projeto['name']}", doc["extensao"])
    return Response(
        content=dados,
        media_type=MIMES[doc["extensao"]],
        headers={
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
            # sempre download: um PDF ou texto enviado nunca é renderizado na origem do DocuData
            "Content-Disposition": f'attachment; filename="{nome}"',
        },
    )
