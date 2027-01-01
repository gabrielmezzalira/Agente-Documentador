"""Contrato e PRD do projeto: envio, troca com histórico, listagem e download.

Escreve quem gerencia o projeto; leem também CTO, COO e Operações (CS). Operacional não acessa: o contrato
pode ter valores. Rotas síncronas de propósito: ler PDF e DOCX roda no threadpool, fora do event loop.
"""
from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile

from models.schemas import DocumentoContratoRascunho, DocumentoContratoResponse
from services import projeto_contrato as contrato
from services.acesso import GESTAO, exigir_acesso
from services.auth import get_current_pessoa, require_leitura_gestao, require_not_operacional
from services.cs_agente import gatilhos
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


def _ler(arquivo: UploadFile) -> bytes:
    # um byte a mais que o limite: arquivo maior é recusado sem carregar tudo na memória
    return arquivo.file.read(contrato.MAX_BYTES + 1)


@router.post("/documentos-rascunho", response_model=DocumentoContratoRascunho, status_code=201)
def enviar_rascunho(tipo: str = Form(...), arquivo: UploadFile = File(...), pessoa: dict = Depends(get_current_pessoa)):
    """Primeiro passo da criação do projeto: cada arquivo sobe sozinho e ainda não pertence a projeto nenhum."""
    if pessoa["cargo"] not in GESTAO:
        raise HTTPException(status_code=403, detail="Operacional não cria projeto")
    dados = _ler(arquivo)
    doc = contrato.validar(tipo, dados, arquivo.filename)
    return contrato.guardar_rascunho(get_client(), doc, dados, pessoa["id"])


@router.get("/{project_id}/documentos-contrato", response_model=list[DocumentoContratoResponse])
def listar_documentos(project_id: str, pessoa: dict = Depends(require_leitura_gestao)):
    client = get_client()
    _projeto_com_acesso(client, pessoa, project_id)
    return contrato.listar(client, project_id)


@router.post("/{project_id}/documentos-contrato", response_model=DocumentoContratoResponse, status_code=201)
def anexar_documento(
    project_id: str, tipo: str = Form(...), arquivo: UploadFile = File(...), pessoa: dict = Depends(require_not_operacional),
):
    """Anexa ou troca: a versão anterior continua guardada."""
    client = get_client()
    _projeto_com_acesso(client, pessoa, project_id)
    dados = _ler(arquivo)
    doc = contrato.nova_versao(client, project_id, contrato.validar(tipo, dados, arquivo.filename), dados, pessoa["id"])
    gatilhos.agendar(client, project_id, "contrato_prd")
    return doc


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
