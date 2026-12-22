"""Área de CS: documentos do CS por projeto e marcação de sprints de homologação. Só líder/owner.

Tudo aqui vive em tabelas próprias (`cs_documentos`, `cs_sprints_homologacao`) e num bucket próprio:
não toca em ingestões, sprints, tasks nem documentos gerados, então a operação dos squads não muda.
"""
from datetime import date, datetime, timezone
from typing import Literal, Optional
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from pydantic import BaseModel, Field

from core.observability import falha_externa
from services import cs_documentos as docs
from services.auth import require_role
from services.supabase_client import get_client

router = APIRouter(prefix="/cs", tags=["cs"])

_CAMPOS_DOC = "id, project_id, categoria, tipo, titulo, data_reuniao, sprint_numero, extensao, tamanho, criado_por, created_at"


def _uuid_ou_404(valor: str, detalhe: str) -> str:
    try:
        UUID(valor)
    except ValueError:
        raise HTTPException(status_code=404, detail=detalhe)
    return valor


def _projeto_ou_404(client, project_id: str) -> None:
    _uuid_ou_404(project_id, "Projeto não encontrado")
    if not client.table("projects").select("id").eq("id", project_id).execute().data:
        raise HTTPException(status_code=404, detail="Projeto não encontrado")


def _doc_ou_404(client, doc_id: str) -> dict:
    _uuid_ou_404(doc_id, "Documento não encontrado")
    linhas = client.table("cs_documentos").select(_CAMPOS_DOC).eq("id", doc_id).execute().data
    if not linhas:
        raise HTTPException(status_code=404, detail="Documento não encontrado")
    return linhas[0]


# ---------------------------------------------------------------- documentos

@router.get("/projetos/{project_id}/documentos")
def listar_documentos(project_id: str, _=Depends(require_role("lider"))):
    client = get_client()
    _projeto_ou_404(client, project_id)
    return (client.table("cs_documentos").select(_CAMPOS_DOC).eq("project_id", project_id)
            .order("created_at", desc=True).execute().data or [])


@router.post("/projetos/{project_id}/documentos", status_code=201)
async def anexar_documento(
    project_id: str,
    arquivo: UploadFile = File(...),
    categoria: str = Form(...),
    titulo: str = Form(...),
    tipo: Optional[str] = Form(None),
    data_reuniao: Optional[date] = Form(None),
    sprint_numero: Optional[int] = Form(None),
    pessoa: dict = Depends(require_role("lider")),
):
    client = get_client()
    _projeto_ou_404(client, project_id)
    try:
        categoria, tipo, titulo = docs.validar_campos(categoria, tipo, titulo)
        # lê um byte a mais que o limite: arquivo maior é recusado sem carregar tudo na memória
        dados = await arquivo.read(docs.MAX_BYTES + 1)
        extensao = docs.detectar_formato(dados, arquivo.filename)
    except docs.DocumentoInvalido as exc:
        raise HTTPException(status_code=422, detail=exc.mensagem)
    if sprint_numero is not None and (categoria != "transcricao" or sprint_numero < 1):
        raise HTTPException(status_code=422, detail="Sprint só vale para transcrições, a partir da 1.")

    doc_id = docs.novo_id()
    path = docs.caminho(project_id, doc_id, extensao)
    try:
        docs.garantir_bucket(client)
        client.storage.from_(docs.BUCKET).upload(path, dados, {"content-type": docs.MIMES[extensao]})
    except Exception as exc:
        raise falha_externa("supabase.storage.upload", exc, "Não foi possível salvar o arquivo", status_code=503)

    linha = {
        "id": doc_id, "project_id": project_id, "categoria": categoria, "tipo": tipo, "titulo": titulo,
        "data_reuniao": data_reuniao.isoformat() if data_reuniao else None, "sprint_numero": sprint_numero,
        "extensao": extensao, "tamanho": len(dados), "criado_por": pessoa.get("id"),
    }
    try:
        salvo = client.table("cs_documentos").insert(linha).execute().data
    except Exception as exc:
        # sem a linha o arquivo ficaria órfão: remove (best-effort) e avisa
        try:
            client.storage.from_(docs.BUCKET).remove([path])
        except Exception:
            pass
        raise falha_externa("supabase.cs_documentos.insert", exc, "Não foi possível registrar o documento", status_code=503)
    return (salvo or [linha])[0]


@router.get("/documentos/{doc_id}/arquivo")
def baixar_documento(doc_id: str, _=Depends(require_role("lider"))):
    client = get_client()
    doc = _doc_ou_404(client, doc_id)
    try:
        dados = client.storage.from_(docs.BUCKET).download(docs.caminho(doc["project_id"], doc["id"], doc["extensao"]))
    except Exception:
        raise HTTPException(status_code=404, detail="Arquivo não encontrado")
    nome = docs.nome_para_baixar(doc["titulo"], doc["extensao"])
    return Response(
        content=dados,
        media_type=docs.MIMES[doc["extensao"]],
        headers={
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
            # sempre download: um PDF ou texto enviado nunca é renderizado na origem do DocuData
            "Content-Disposition": f'attachment; filename="{nome}"',
        },
    )


@router.delete("/documentos/{doc_id}", status_code=204)
def remover_documento(doc_id: str, _=Depends(require_role("lider"))):
    client = get_client()
    doc = _doc_ou_404(client, doc_id)
    client.table("cs_documentos").delete().eq("id", doc_id).execute()
    try:
        client.storage.from_(docs.BUCKET).remove([docs.caminho(doc["project_id"], doc["id"], doc["extensao"])])
    except Exception:
        pass  # a linha já saiu; um arquivo solto no bucket privado não aparece para ninguém


# ---------------------------------------------------------------- último contato

@router.get("/contatos")
def ultimos_contatos(_=Depends(require_role("lider"))):
    """Último contato de CS por projeto: call de feedback anexada ou resposta de CSAT/NPS.

    Vale a data informada no anexo; sem ela, o dia em que o arquivo entrou. Datas futuras não contam.
    """
    linhas = (get_client().table("cs_documentos").select("project_id, tipo, data_reuniao, created_at")
              .in_("tipo", ["feedback_cs", "csat"]).execute().data or [])
    hoje = datetime.now(ZoneInfo("America/Recife")).date().isoformat()
    contatos: dict[str, dict] = {}
    for x in linhas:
        data = x.get("data_reuniao") or _dia_local(x.get("created_at"))
        if not data or data > hoje:
            continue
        atual = contatos.get(x["project_id"])
        if atual is None or data > atual["data"]:
            contatos[x["project_id"]] = {"data": data, "origem": x["tipo"]}
    return contatos


def _dia_local(instante: Optional[str]) -> Optional[str]:
    if not instante:
        return None
    momento = datetime.fromisoformat(instante.replace("Z", "+00:00"))
    return momento.astimezone(ZoneInfo("America/Recife")).date().isoformat()


# ---------------------------------------------------------------- base da gestão

class BaseItem(BaseModel):
    categoria: Literal["pesquisa", "matriz", "regra"]
    titulo: str = Field(min_length=1, max_length=160)
    link: Optional[str] = Field(None, max_length=2000)
    conteudo: str = Field("", max_length=50_000)


_CAMPOS_BASE = "id, categoria, titulo, link, conteudo, updated_at"


def _linha_base(body: BaseItem) -> dict:
    titulo = " ".join(body.titulo.split())
    link = (body.link or "").strip() or None
    if not titulo:
        raise HTTPException(status_code=422, detail="Dê um título ao item.")
    if link and not link.lower().startswith(("https://", "http://")):
        raise HTTPException(status_code=422, detail="O link precisa começar com https://")
    return {"categoria": body.categoria, "titulo": titulo, "link": link, "conteudo": body.conteudo.strip()}


@router.get("/base")
def listar_base(_=Depends(require_role("lider"))):
    try:
        return get_client().table("cs_base_itens").select(_CAMPOS_BASE).order("titulo").execute().data or []
    except Exception as exc:
        raise falha_externa("supabase.cs_base_itens.select", exc, "A Base de CS ainda não foi ativada no banco", status_code=503)


@router.post("/base", status_code=201)
def criar_item_base(body: BaseItem, pessoa: dict = Depends(require_role("lider"))):
    linha = {**_linha_base(body), "id": str(uuid4()), "criado_por": pessoa.get("id"),
             "updated_at": datetime.now(timezone.utc).isoformat()}
    salvo = get_client().table("cs_base_itens").insert(linha).execute().data
    return (salvo or [linha])[0]


@router.put("/base/{item_id}")
def editar_item_base(item_id: str, body: BaseItem, _=Depends(require_role("lider"))):
    _uuid_ou_404(item_id, "Item não encontrado")
    linha = {**_linha_base(body), "updated_at": datetime.now(timezone.utc).isoformat()}
    salvo = get_client().table("cs_base_itens").update(linha).eq("id", item_id).execute().data
    if not salvo:
        raise HTTPException(status_code=404, detail="Item não encontrado")
    return salvo[0]


@router.delete("/base/{item_id}", status_code=204)
def remover_item_base(item_id: str, _=Depends(require_role("lider"))):
    _uuid_ou_404(item_id, "Item não encontrado")
    get_client().table("cs_base_itens").delete().eq("id", item_id).execute()


# ---------------------------------------------------------------- cliente do projeto

class ClienteUpdate(BaseModel):
    cliente: str


@router.patch("/projetos/{project_id}/cliente")
def editar_cliente(project_id: str, body: ClienteUpdate, _=Depends(require_role("lider"))):
    """Corrige o nome do cliente do projeto, que dá nome à conta na Carteira.

    É a única escrita em tabela da operação feita pela área de CS: só o campo `client`,
    o mesmo texto livre preenchido na criação do projeto.
    """
    cliente = " ".join(body.cliente.split())
    if not cliente:
        raise HTTPException(status_code=422, detail="O nome do cliente não pode ficar vazio.")
    if len(cliente) > 120:
        raise HTTPException(status_code=422, detail="O nome do cliente passa de 120 caracteres.")
    client = get_client()
    _projeto_ou_404(client, project_id)
    client.table("projects").update({"client": cliente}).eq("id", project_id).execute()
    return {"id": project_id, "client": cliente}


# ---------------------------------------------------------------- homologação

class HomologacaoUpdate(BaseModel):
    homologacao: bool


@router.get("/projetos/{project_id}/homologacao")
def sprints_em_homologacao(project_id: str, _=Depends(require_role("lider"))):
    """Sprints marcadas como homologação pelo CS. A fase também considera transcrições de homologação."""
    client = get_client()
    _projeto_ou_404(client, project_id)
    linhas = client.table("cs_sprints_homologacao").select("sprint_id, sprint_numero").eq("project_id", project_id).execute().data or []
    return sorted(linhas, key=lambda x: x["sprint_numero"])


@router.put("/sprints/{sprint_id}/homologacao")
def marcar_homologacao(sprint_id: str, body: HomologacaoUpdate, pessoa: dict = Depends(require_role("lider"))):
    client = get_client()
    _uuid_ou_404(sprint_id, "Sprint não encontrada")
    sprint = client.table("sprints").select("id, project_id, numero").eq("id", sprint_id).execute().data
    if not sprint:
        raise HTTPException(status_code=404, detail="Sprint não encontrada")
    s = sprint[0]
    if body.homologacao:
        client.table("cs_sprints_homologacao").upsert(
            {"sprint_id": s["id"], "project_id": s["project_id"], "sprint_numero": s["numero"], "marcado_por": pessoa.get("id")},
            on_conflict="sprint_id",
        ).execute()
    else:
        client.table("cs_sprints_homologacao").delete().eq("sprint_id", s["id"]).execute()
    return {"sprint_id": s["id"], "sprint_numero": s["numero"], "homologacao": body.homologacao}
