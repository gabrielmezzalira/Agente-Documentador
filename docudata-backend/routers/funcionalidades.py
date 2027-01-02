from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, Response, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from core.rate_limit import GEMINI_RATE_LIMIT, limiter

from models.schemas import (
    FuncionalidadeCreate,
    FuncionalidadeUpdate,
    FuncionalidadeResponse,
    TransicaoStatusResponse,
    ImportPropostaResponse,
    ImportConfirmarRequest,
    FuncionalidadeProposta,
    normalizar_sprint_alvo,
)
from services.aprovacao_funcionalidade import aprovar, com_tem_tasks, desfazer_aprovacao, nomes_dos_aprovadores, revogar_se_aprovada
from services.acesso import exigir_acesso, exigir_acesso_por
from services.auth import get_current_pessoa, require_not_operacional
from services import envio_em_partes, importacao_escopo, projeto_contrato
from services.discovery_redacao import redigir_segredos
from services.status_funcionalidade import concluir_pelo_gerente, reabrir_pelo_gerente, registrar_transicao_status, status_derivado, tasks_da_funcionalidade
from services.sprints import planejar_sprints_do_escopo
from services.supabase_client import get_client
from services.gemini_key import get_gemini_api_key


router = APIRouter(prefix="/funcionalidades", tags=["funcionalidades"])


class ImportarRequest(BaseModel):
    project_id: str
    texto_contrato: str


class ImportarAnexoRequest(BaseModel):
    project_id: str


def _exigir_projeto(client, pessoa: dict, project_id: str) -> None:
    exigir_acesso(client, pessoa, project_id)
    if not client.table("projects").select("id").eq("id", project_id).execute().data:
        raise HTTPException(status_code=404, detail="Project not found")


async def _propor(project_id: str, partes: list, docs: list[dict], falha: str) -> ImportPropostaResponse:
    """Lê todas as partes e devolve as propostas. `docs`: documentos guardados que foram lidos."""
    itens, aviso = await importacao_escopo.extrair(partes, project_id, get_gemini_api_key(), falha)
    propostas = []
    for item in itens:
        try:
            propostas.append(FuncionalidadeProposta(**item))
        except Exception:
            pass
    if not propostas:
        raise HTTPException(status_code=502, detail="Gemini retornou lista sem itens válidos")
    return ImportPropostaResponse(
        propostas=propostas,
        documentos=[{"id": d["id"], "tipo": d["tipo"], "nome_original": d["nome_original"]} for d in docs],
        aviso=aviso,
    )


@router.post("/importar", response_model=ImportPropostaResponse)
@limiter.limit(GEMINI_RATE_LIMIT)
async def importar_funcionalidades(request: Request, response: Response, data: ImportarRequest, pessoa: dict = Depends(require_not_operacional)):
    """Propõe funcionalidades a partir do texto colado do contrato via IA. Não salva nada."""
    if len(data.texto_contrato.strip()) < 20:
        raise HTTPException(status_code=422, detail="Texto do contrato muito curto para análise")
    _exigir_projeto(get_client(), pessoa, data.project_id)
    if len(data.texto_contrato) > projeto_contrato.MAX_TEXTO:
        raise HTTPException(status_code=422, detail="Texto do contrato grande demais")
    partes = importacao_escopo.partes_de_texto("contrato", None, redigir_segredos(data.texto_contrato)[0])
    return await _propor(data.project_id, partes, [], "Não foi possível extrair funcionalidades do contrato")


@router.post("/importar/arquivo", response_model=ImportPropostaResponse)
@limiter.limit(GEMINI_RATE_LIMIT)
async def importar_funcionalidades_arquivo(
    request: Request,
    response: Response,
    project_id: str = Form(...),
    arquivo: UploadFile | None = File(None),
    envio_id: str | None = Form(None),
    partes: int | None = Form(None),
    nome: str | None = Form(None),
    tipo: str = Form("contrato"),
    pessoa: dict = Depends(require_not_operacional),
):
    """Guarda o arquivo como nova versão do contrato (ou do PRD) e propõe funcionalidades a partir dele."""
    client = get_client()
    _exigir_projeto(client, pessoa, project_id)

    def _guardar() -> tuple[list, list[dict]]:
        dados, nome_original = envio_em_partes.ler(client, pessoa["id"], arquivo, envio_id, partes, nome)
        doc = projeto_contrato.validar(tipo, dados, nome_original)
        if projeto_contrato.ativado(client):
            salvo = projeto_contrato.nova_versao(client, project_id, doc, dados, pessoa["id"])
            return projeto_contrato.partes_para_importar(client, [salvo], {salvo["id"]: dados}), [salvo]
        # Antes da migração v43 a importação segue como era: lê e não guarda.
        return projeto_contrato.partes_para_importar(client, [{**doc, "id": "sem-registro"}], {"sem-registro": dados}), []

    trechos, docs = await run_in_threadpool(_guardar)
    return await _propor(project_id, trechos, docs, "Não foi possível extrair funcionalidades do arquivo")


@router.post("/importar/anexo", response_model=ImportPropostaResponse)
@limiter.limit(GEMINI_RATE_LIMIT)
async def importar_funcionalidades_anexo(
    request: Request, response: Response, data: ImportarAnexoRequest, pessoa: dict = Depends(require_not_operacional),
):
    """Propõe funcionalidades a partir do contrato e do PRD já anexados ao projeto."""
    client = get_client()
    _exigir_projeto(client, pessoa, data.project_id)

    def _ler() -> tuple[list, list[dict]]:
        docs = list(projeto_contrato.documentos_atuais(client, data.project_id).values())
        if not docs:
            raise HTTPException(status_code=409, detail="Este projeto ainda não tem contrato nem PRD anexados.")
        return projeto_contrato.partes_para_importar(client, docs), docs

    partes, docs = await run_in_threadpool(_ler)
    return await _propor(data.project_id, partes, docs, "Não foi possível extrair funcionalidades dos anexos")


def _inserir_funcionalidade(client, payload: dict, origem: str, documento_id: str | None = None):
    completo = {**payload, "origem": origem}
    if documento_id:
        completo["origem_documento_id"] = documento_id
    try:
        return client.table("funcionalidades").insert(completo).execute()
    except Exception as exc:
        if not projeto_contrato.coluna_origem_ausente(exc):
            raise
        # Antes da migração v43: a funcionalidade é criada como sempre, sem a origem.
        return client.table("funcionalidades").insert(payload).execute()


@router.post("/importar/confirmar", response_model=list[FuncionalidadeResponse], status_code=201)
def confirmar_importacao(data: ImportConfirmarRequest, pessoa: dict = Depends(require_not_operacional)):
    """Cria as funcionalidades confirmadas e descarta as rejeitadas."""
    client = get_client()
    exigir_acesso(client, pessoa, data.project_id)
    proj_check = client.table("projects").select("id").eq("id", data.project_id).execute()
    if not proj_check.data:
        raise HTTPException(status_code=404, detail="Project not found")

    confirmadas = [item for item in data.itens if item.confirmed]
    if not confirmadas:
        return []
    sprints_alvo: list[str] = []
    for item in confirmadas:
        try:
            sprints_alvo.append(normalizar_sprint_alvo(item.sprint_alvo))
        except ValueError:
            raise HTTPException(status_code=422, detail=f"Informe a sprint alvo de \"{item.proposta.titulo}\".")

    projeto_contrato.conferir_do_projeto(
        client, data.project_id, {i.proposta.origem_documento_id for i in confirmadas if i.proposta.origem_documento_id})

    criadas = []
    for item, sprint_alvo in zip(confirmadas, sprints_alvo):
        prop = item.proposta
        payload = {
            "project_id": data.project_id,
            "id_funcional": prop.id_funcional,
            "titulo": prop.titulo,
            "criterios_aceite": prop.criterios_aceite,
            "prioridade": prop.prioridade,
            "sprint_alvo": sprint_alvo,
        }
        if prop.descricao:
            payload["descricao"] = prop.descricao
        resp = _inserir_funcionalidade(client, payload, "importada_contrato", prop.origem_documento_id)
        if resp.data:
            criadas.append(resp.data[0])

    planejar_sprints_do_escopo(client, data.project_id)
    return criadas


@router.post("", response_model=FuncionalidadeResponse, status_code=201)
def create_funcionalidade(data: FuncionalidadeCreate, pessoa: dict = Depends(require_not_operacional)):
    client = get_client()
    exigir_acesso(client, pessoa, data.project_id)
    payload = {
        "project_id": data.project_id,
        "id_funcional": data.id_funcional,
        "titulo": data.titulo,
        "criterios_aceite": data.criterios_aceite,
        "prioridade": data.prioridade,
    }
    if data.descricao is not None:
        payload["descricao"] = data.descricao
    if data.responsavel is not None:
        payload["responsavel"] = data.responsavel
    payload["sprint_alvo"] = data.sprint_alvo
    response = _inserir_funcionalidade(client, payload, "manual")
    if not response.data:
        raise HTTPException(status_code=500, detail="Failed to create funcionalidade")
    planejar_sprints_do_escopo(client, data.project_id)
    return response.data[0]


@router.get("", response_model=list[FuncionalidadeResponse])
def list_funcionalidades(project_id: str = Query(...), pessoa: dict = Depends(get_current_pessoa)):
    client = get_client()
    exigir_acesso(client, pessoa, project_id)
    response = (
        client.table("funcionalidades")
        .select("*")
        .eq("project_id", project_id)
        .order("created_at", desc=False)
        .execute()
    )
    return com_tem_tasks(client, nomes_dos_aprovadores(client, response.data or []))


@router.get("/{funcionalidade_id}/transicoes", response_model=list[TransicaoStatusResponse])
def list_transicoes(funcionalidade_id: str, pessoa: dict = Depends(get_current_pessoa)):
    client = get_client()
    exigir_acesso_por(client, pessoa, "funcionalidade", funcionalidade_id)
    response = (
        client.table("transicoes_status")
        .select("*")
        .eq("funcionalidade_id", funcionalidade_id)
        .order("timestamp", desc=False)
        .execute()
    )
    return response.data or []


@router.post("/{funcionalidade_id}/aprovar", response_model=FuncionalidadeResponse)
def aprovar_funcionalidade(funcionalidade_id: str, pessoa: dict = Depends(require_not_operacional)):
    client = get_client()
    exigir_acesso_por(client, pessoa, "funcionalidade", funcionalidade_id)
    return aprovar(client, funcionalidade_id, pessoa["id"])


@router.delete("/{funcionalidade_id}/aprovacao", response_model=FuncionalidadeResponse)
def desfazer_aprovacao_funcionalidade(funcionalidade_id: str, pessoa: dict = Depends(require_not_operacional)):
    client = get_client()
    exigir_acesso_por(client, pessoa, "funcionalidade", funcionalidade_id)
    return desfazer_aprovacao(client, funcionalidade_id, pessoa["id"])


@router.get("/{funcionalidade_id}", response_model=FuncionalidadeResponse)
def get_funcionalidade(funcionalidade_id: str, pessoa: dict = Depends(get_current_pessoa)):
    client = get_client()
    response = client.table("funcionalidades").select("*").eq("id", funcionalidade_id).execute()
    if not response.data:
        raise HTTPException(status_code=404, detail="Funcionalidade not found")
    exigir_acesso(client, pessoa, response.data[0]["project_id"])
    return com_tem_tasks(client, nomes_dos_aprovadores(client, [response.data[0]]))[0]


@router.patch("/{funcionalidade_id}", response_model=FuncionalidadeResponse)
def patch_funcionalidade(
    funcionalidade_id: str,
    data: FuncionalidadeUpdate,
    pessoa: dict = Depends(require_not_operacional),
):
    client = get_client()

    # Fetch current row
    resp = client.table("funcionalidades").select("*").eq("id", funcionalidade_id).execute()
    if not resp.data:
        raise HTTPException(status_code=404, detail="Funcionalidade not found")
    func = resp.data[0]
    exigir_acesso(client, pessoa, func["project_id"])

    # Concluída sem aprovação (concluída pelas tasks na regra antiga) fica fora de Concluído:
    # o gerente arrastar para lá manda o mesmo status, e isso precisa aprovar.
    concluir_de_novo = data.status == "concluida" and func.get("status") == "concluida" and not func.get("aprovada_em")
    if data.status is not None and (data.status != func.get("status") or concluir_de_novo):
        # Com tasks, só concluir e reabrir são manuais; o resto vem das tasks.
        if "concluida" not in (data.status, func.get("status")) and status_derivado(tasks_da_funcionalidade(client, funcionalidade_id)) is not None:
            raise HTTPException(status_code=409, detail="O status vem das tasks desta funcionalidade.")
        if data.status == "concluida":
            concluir_pelo_gerente(client, funcionalidade_id, pessoa)
            data.status = None
        elif func.get("status") == "concluida" and status_derivado(tasks_da_funcionalidade(client, funcionalidade_id)) is not None:
            reabrir_pelo_gerente(client, funcionalidade_id, data.autor or pessoa.get("nome"))
            data.status = None
        if data.status is None:
            func = client.table("funcionalidades").select("*").eq("id", funcionalidade_id).execute().data[0]

    agora = datetime.now(timezone.utc)

    if data.status is not None and data.status != func.get("status"):
        registrar_transicao_status(client, func, data.status, data.autor, data.motivo, agora)

    # Build update payload
    updates: dict = {}
    for field in ("titulo", "descricao", "criterios_aceite", "prioridade", "responsavel", "sprint_alvo"):
        val = getattr(data, field, None)
        if val is not None:
            updates[field] = val

    for campo in ("status",):
        novo_valor = getattr(data, campo, None)
        if novo_valor is not None and novo_valor != func.get(campo):
            updates[campo] = novo_valor

    if not updates:
        return com_tem_tasks(client, nomes_dos_aprovadores(client, [func]))[0]

    result = client.table("funcionalidades").update(updates).eq("id", funcionalidade_id).execute()
    if "sprint_alvo" in updates:
        planejar_sprints_do_escopo(client, func["project_id"])
    if data.status is not None and data.status != "concluida":
        revogar_se_aprovada(client, funcionalidade_id, "revogada: status alterado")
        return com_tem_tasks(client, nomes_dos_aprovadores(client, client.table("funcionalidades").select("*").eq("id", funcionalidade_id).execute().data))[0]
    return com_tem_tasks(client, nomes_dos_aprovadores(client, result.data))[0]


@router.delete("/{funcionalidade_id}", status_code=204)
def delete_funcionalidade(funcionalidade_id: str, pessoa: dict = Depends(require_not_operacional)):
    client = get_client()
    check = client.table("funcionalidades").select("id, project_id").eq("id", funcionalidade_id).execute()
    if not check.data:
        raise HTTPException(status_code=404, detail="Funcionalidade not found")
    exigir_acesso(client, pessoa, check.data[0]["project_id"])
    client.table("funcionalidades").delete().eq("id", funcionalidade_id).execute()
