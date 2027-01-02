"""Ritos do projeto (só Tech): o que está na agenda, o registro de cada reunião e o painel da liderança."""
from datetime import datetime, timezone
from typing import Literal, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from core.observability import registrar_falha_externa
from core.rate_limit import GEMINI_RATE_LIMIT, limiter
from routers.agenda import erro_google, estado_da_conta, marcar_do_projeto
from routers.sprint_docs import gerar_ata
from services import google_agenda as google
from services import ritos
from services.acesso import exigir_acesso, gerentes_por_projeto, visiveis_do_observador
from services.agenda_leitura import FALHAS_GOOGLE
from services.auth import require_leitura_gestao, require_lideranca_ou_operacoes, require_not_operacional
from services.cs_documentos import MAX_BYTES, MIMES, DocumentoInvalido, detectar_formato
from services.ritos_avisos import projetos_ativos
from services.supabase_client import get_client

router = APIRouter(tags=["ritos"])
SO_TECH = "Os ritos pela agenda valem só para projetos de Tech."


def _projeto(client, pessoa: dict, project_id: str) -> dict:
    try:
        UUID(project_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="Projeto não encontrado")
    exigir_acesso(client, pessoa, project_id)
    try:
        linhas = client.table("projects").select("id, name, client, description, subarea, codigo_agenda").eq("id", project_id).execute().data
    except Exception as exc:  # noqa: BLE001
        raise ritos.traduzir(exc)
    if not linhas:
        raise HTTPException(status_code=404, detail="Projeto não encontrado")
    if linhas[0].get("subarea") != ritos.SUBAREA:
        raise HTTPException(status_code=409, detail=SO_TECH)
    return linhas[0]


def _rito(client, project_id: str, rito_id: str) -> dict:
    try:
        UUID(rito_id)
        linhas = client.table(ritos.TABELA).select("*").eq("id", rito_id).eq("project_id", project_id).execute().data
    except ValueError:
        linhas = None
    except Exception as exc:  # noqa: BLE001
        raise ritos.traduzir(exc)
    if not linhas:
        raise HTTPException(status_code=404, detail="Reunião não encontrada")
    return linhas[0]


@router.get("/projects/{project_id}/ritos")
def ver_ritos(project_id: str, sincronizar: bool = False, pessoa: dict = Depends(require_leitura_gestao)) -> dict:
    """Com `sincronizar`, lê o Google antes. Se ele falhar, mostra o que já estava guardado."""
    client = get_client()
    projeto = _projeto(client, pessoa, project_id)
    agora, sem_acesso, falhou = datetime.now(timezone.utc), [], False
    try:
        if sincronizar:
            try:
                sem_acesso = ritos.sincronizar(client, [projeto], agora)[project_id]["sem_acesso"]
            except FALHAS_GOOGLE as exc:
                registrar_falha_externa("google.ritos", exc, 200)
                falhou = True
        dados = ritos.carregar(client, [project_id])[project_id]
        ids = sorted({r["registrado_por"] for r in dados["ritos"] if r.get("registrado_por")})
        nomes = {p["id"]: p["nome"] for p in client.table("pessoa").select("id, nome").in_("id", ids).execute().data or []} if ids else {}
    except Exception as exc:  # noqa: BLE001
        raise ritos.traduzir(exc)
    lista = [ritos.para_tela(r, dados["docs"], agora, nomes) for r in dados["ritos"] if not r["cancelado"]]
    return {
        "codigo": projeto.get("codigo_agenda"), "sem_acesso": sem_acesso, "google_falhou": falhou,
        **ritos.resumo(dados, agora), "ritos": sorted(lista, key=lambda r: ritos._dt(r["inicio"])),
    }


class CodigoAgenda(BaseModel):
    codigo: Optional[str] = Field(default=None, pattern=r"^[A-Za-z0-9-]{2,20}$")


@router.put("/projects/{project_id}/ritos/codigo")
def definir_codigo(project_id: str, data: CodigoAgenda, pessoa: dict = Depends(require_not_operacional)) -> dict:
    """Código do título: "[VENDAS] Daily", criado direto no Google, conta como do projeto."""
    client = get_client()
    _projeto(client, pessoa, project_id)
    codigo = data.codigo.upper() if data.codigo else None
    try:
        if codigo and any(p["id"] != project_id for p in client.table("projects").select("id").eq("codigo_agenda", codigo).execute().data or []):
            raise HTTPException(status_code=409, detail="Outro projeto já usa este código.")
        client.table("projects").update({"codigo_agenda": codigo}).eq("id", project_id).execute()
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        if "23505" in str(exc):
            raise HTTPException(status_code=409, detail="Outro projeto já usa este código.")
        raise ritos.traduzir(exc)
    return {"codigo": codigo}


TipoRito = Literal["planning", "review", "working_day", "cliente", "daily", "outro"]


class TipoDoRito(BaseModel):
    tipo: TipoRito


@router.get("/projects/{project_id}/ritos/meu-calendario")
def meu_calendario(project_id: str, pessoa: dict = Depends(require_not_operacional)) -> dict:
    """Reuniões que a própria pessoa criou e pode vincular ao projeto. Só ela vê, e nada é guardado."""
    client = get_client()
    projeto = _projeto(client, pessoa, project_id)
    try:
        conexao = google.conexoes(client, [pessoa["id"]]).get(pessoa["id"]) if google.configurado() else None
    except Exception as exc:  # noqa: BLE001
        raise ritos.traduzir(exc)
    saida = {"configurado": google.configurado(), "conta": {"estado": estado_da_conta(conexao), "email": (conexao or {}).get("google_email")}, "eventos": []}
    if saida["conta"]["estado"] != "conectado":
        return saida
    try:
        return {**saida, "eventos": ritos.para_vincular(conexao, projeto, datetime.now(timezone.utc))}
    except google.ConexaoExpirada:
        google.marcar_expirada(client, pessoa["id"])
        return {**saida, "conta": {**saida["conta"], "estado": "expirada"}}
    except FALHAS_GOOGLE as exc:
        raise erro_google(exc)


class VincularRito(BaseModel):
    evento_id: str = Field(..., min_length=1, max_length=1024)
    tipo: TipoRito


@router.post("/projects/{project_id}/ritos/vincular", status_code=204)
def vincular(project_id: str, data: VincularRito, pessoa: dict = Depends(require_not_operacional)) -> None:
    """Uma reunião do calendário de quem está logado vira rito do projeto, do tipo escolhido. Na série, todas."""
    client = get_client()
    _projeto(client, pessoa, project_id)
    ev, _ = marcar_do_projeto(client, pessoa, project_id, data.evento_id)
    try:
        ritos.registrar_vinculo(client, project_id, ev, data.tipo, datetime.now(timezone.utc))
    except Exception as exc:  # noqa: BLE001
        raise ritos.traduzir(exc)


@router.patch("/projects/{project_id}/ritos/{rito_id}/tipo", status_code=204)
def mudar_tipo(project_id: str, rito_id: str, data: TipoDoRito, pessoa: dict = Depends(require_not_operacional)) -> None:
    """Em reunião que se repete, vale para todas."""
    client = get_client()
    _projeto(client, pessoa, project_id)
    rito = _rito(client, project_id, rito_id)
    try:
        ritos.definir_tipo(client, rito, data.tipo)
    except Exception as exc:  # noqa: BLE001
        raise ritos.traduzir(exc)


@router.post("/projects/{project_id}/ritos/{rito_id}/registro", status_code=201)
@limiter.limit(GEMINI_RATE_LIMIT)
async def registrar(
    request: Request, response: Response, project_id: str, rito_id: str,
    situacao: Literal["online", "presencial", "nao_aconteceu"] = Form(...),
    registro: str = Form("", max_length=5000),
    sem_transcricao: bool = Form(False),
    force: bool = Form(False),
    arquivo: Optional[UploadFile] = File(None),
    pessoa: dict = Depends(require_not_operacional),
) -> dict:
    """Online pede a transcrição; presencial, um registro curto ou a ata; não aconteceu, o motivo."""
    client = get_client()
    projeto = await run_in_threadpool(_projeto, client, pessoa, project_id)
    rito = await run_in_threadpool(_rito, client, project_id, rito_id)
    texto, agora = registro.strip(), datetime.now(timezone.utc)
    if situacao != "nao_aconteceu" and ritos._dt(rito["inicio"]) > agora:
        raise HTTPException(status_code=409, detail="Esta reunião ainda não aconteceu.")
    if situacao == "nao_aconteceu" and len(texto) < 5:
        raise HTTPException(status_code=422, detail="Escreva o motivo de a reunião não ter acontecido.")
    if situacao == "online" and rito["tipo"] == "working_day":
        raise HTTPException(status_code=422, detail="O working day é presencial. Se foi online, marque que não aconteceu e escreva o motivo.")
    tem_arquivo = situacao != "nao_aconteceu" and arquivo is not None
    if situacao == "online" and not tem_arquivo and not sem_transcricao and rito["tipo"] != "daily":
        raise HTTPException(status_code=422, detail="Anexe a transcrição ou marque que a chamada não foi transcrita.")
    precisa_texto = situacao != "nao_aconteceu" and not tem_arquivo and rito["tipo"] not in ("working_day", "daily")
    if precisa_texto and len(texto) < 20:
        raise HTTPException(status_code=422, detail="Escreva em poucas linhas o que foi decidido.")

    documento = None
    if tem_arquivo:
        # um byte a mais que o limite: arquivo maior é recusado sem carregar tudo na memória
        dados = await arquivo.read(MAX_BYTES + 1)
        try:
            formato = await run_in_threadpool(detectar_formato, dados, arquivo.filename)
        except DocumentoInvalido as exc:
            raise HTTPException(status_code=422, detail=exc.mensagem)
        sprints = client.table("sprints").select("numero, iniciada, data_inicio, data_fim, avaliacao_completa_em, created_at").eq("project_id", project_id).execute().data or []
        numero = ritos.sprint_do_rito(rito, sprints, agora)
        if numero is None:
            raise HTTPException(status_code=409, detail="Inicie uma sprint antes de anexar a transcrição.")
        documento = await gerar_ata(projeto, numero, arquivo.filename or f"transcricao.{formato}", MIMES[formato].split(";")[0], dados, force)

    linha = {
        "situacao": situacao, "registro": texto or None, "registrado_por": pessoa["id"], "registrado_em": agora.isoformat(),
        "sem_transcricao": situacao == "online" and not tem_arquivo,
        "ingestion_id": documento["ingestion_id"] if documento else None, "updated_at": agora.isoformat(),
    }
    try:
        client.table(ritos.TABELA).update(linha).eq("id", rito_id).execute()
    except Exception as exc:  # noqa: BLE001
        raise ritos.traduzir(exc)
    return {"documento_id": documento["id"] if documento else None}


def _ultimo_relatorio(relatorios: list[dict]) -> dict | None:
    """O mais recente já enviado à liderança; rascunho não aparece."""
    r = max((r for r in relatorios if r.get("lideranca")), key=lambda r: r["sprint_number"], default=None)
    return {"sprint": r["sprint_number"], "enviado_em": r["enviado_lideranca_em"], **r["lideranca"]} if r else None


@router.get("/acompanhamento/ritos")
def painel(pessoa: dict = Depends(require_lideranca_ou_operacoes)) -> dict:
    """Todos os projetos de Tech em andamento. Só o banco: quem lê o Google é a rotina de hora em hora."""
    client = get_client()
    agora = datetime.now(timezone.utc)
    visiveis = visiveis_do_observador(client, pessoa)
    try:
        projetos = [p for p in projetos_ativos(client) if visiveis is None or p["id"] in visiveis]
        dados = ritos.carregar(client, [p["id"] for p in projetos])
        gerentes = gerentes_por_projeto(client)
    except Exception as exc:  # noqa: BLE001
        raise ritos.traduzir(exc)
    linhas = [{
        "id": p["id"], "nome": p["name"], "gerentes": [g["nome"] for g in gerentes.get(p["id"], [])], **ritos.resumo(dados[p["id"]], agora),
        "relatorio": None if pessoa["cargo"] == "operacoes" else _ultimo_relatorio(dados[p["id"]]["relatorios"]),
    } for p in projetos]
    return {"projetos": sorted(linhas, key=lambda p: (not p["tres_semanas"], -p["sem_registro"], p["nome"].lower()))}
