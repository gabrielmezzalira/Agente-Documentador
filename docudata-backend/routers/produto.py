"""Visão de Projeto de Produto (spec 2026-12-19).

Todas as rotas carregam o projeto no servidor e validam o acesso. Projeto cujo
perfil não é Produto responde 404, então Tech e PTA não são afetados.
"""
from __future__ import annotations

from datetime import date, datetime, time
from typing import Literal, Optional
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator

from core.observability import falha_externa
from services.acesso import exigir_acesso, exigir_acesso_por
from services.audit import registrar_auditoria
from services.auth import get_current_pessoa, require_not_operacional, require_project_access
from services.cs_agente import gatilhos
from services.perfil_projeto import eh_produto
from services.produto import drive as drive_produto
from services.produto import escrita, exportar
from services.produto.dados import carregar, tabela_ausente
from services.produto.eventos import EventoNovo, EventoUpdate
from services.produto.links import LinkNovo, gravar as gravar_link, https as _https
from services.produto.visao import montar
from services.supabase_client import get_client

router = APIRouter(prefix="/produto", tags=["produto"])

FUSO = ZoneInfo("America/Sao_Paulo")
MSG_NAO_ATIVADO = "Visão de Produto ainda não ativada no servidor (migração v30)."


def hoje():
    return datetime.now(FUSO).date()


def projeto_de_produto(client, project_id: str) -> dict:
    """Carrega o projeto do banco; 404 se não existe ou se o perfil não é Produto."""
    linhas = (
        client.table("projects").select("id, name, subarea, data_inicio, data_fim_contratada")
        .eq("id", project_id).limit(1).execute().data or []
    )
    if not linhas or not eh_produto(linhas[0]):
        raise HTTPException(status_code=404, detail="Projeto de Produto não encontrado")
    return linhas[0]


@router.get("/projetos/{project_id}", dependencies=[Depends(require_project_access)])
def visao_do_projeto(project_id: str) -> dict:
    client = get_client()
    projeto = projeto_de_produto(client, project_id)
    try:
        dados = carregar(client, projeto)
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        raise falha_externa("supabase.produto.visao", exc, "Não foi possível carregar o projeto", status_code=500)
    return montar(dados, hoje())


@router.get("/projetos/{project_id}/drive", dependencies=[Depends(require_project_access)])
def drive_do_projeto(project_id: str, pasta: Optional[str] = Query(default=None, max_length=200)) -> dict:
    client = get_client()
    projeto = projeto_de_produto(client, project_id)
    try:
        linhas = (
            client.table("produto_projetos").select("drive_pasta_id, drive_pasta_nome")
            .eq("project_id", project_id).limit(1).execute().data or []
        )
    except Exception as exc:  # noqa: BLE001
        if tabela_ausente(exc):
            return {"configurada": False, "ativo": False}
        raise falha_externa("supabase.produto.drive", exc, "Não foi possível ler a pasta do projeto", status_code=500)
    raiz = (linhas[0] if linhas else {}).get("drive_pasta_id")
    if not raiz:
        return {"configurada": False, "ativo": True}
    try:
        lista = drive_produto.listar(projeto["subarea"], raiz, pasta)
    except drive_produto.PastaInvalida as exc:
        raise HTTPException(status_code=404, detail=exc.mensagem)
    except Exception as exc:  # noqa: BLE001 — Google fora do ar, token vencido, sem acesso
        raise falha_externa("google.drive.produto", exc, "Não foi possível ler a pasta no Google Drive")
    return {"configurada": True, "ativo": True, **lista}


# =========================================================================== edição (parte c)
# Escrita é da gestão (gerente vinculado, líder, owner). A exceção é marcar e
# desmarcar o checklist "Antes de enviar", que qualquer pessoa do projeto faz.

GESTAO = [Depends(require_not_operacional), Depends(require_project_access)]


def _texto(v: Optional[str]) -> Optional[str]:
    return (v or "").strip() or None


def _pelo_item(client, pessoa: dict, entidade: str, item_id: str) -> dict:
    """Projeto de Produto dono de um sprint/task/funcionalidade, com acesso validado."""
    project_id = exigir_acesso_por(client, pessoa, entidade, item_id)
    return projeto_de_produto(client, project_id)


def _pelo_item_produto(client, pessoa: dict, tabela: str, item_id: str) -> dict:
    project_id = escrita.project_id_do_item(client, tabela, item_id)
    exigir_acesso(client, pessoa, project_id)
    return projeto_de_produto(client, project_id)


class ProjetoProdutoUpdate(BaseModel):
    decisor: Optional[str] = Field(default=None, max_length=200)
    pontos_focais: Optional[str] = Field(default=None, max_length=500)
    recesso_inicio: Optional[date] = None
    recesso_fim: Optional[date] = None
    aceite_quem: Optional[str] = Field(default=None, max_length=200)
    aceite_dias_uteis: Optional[int] = Field(default=None, ge=0, le=60)
    checkpoint_dia: Optional[int] = Field(default=None, ge=1, le=5)
    checkpoint_hora: Optional[time] = None
    checkpoint_com_quem: Optional[str] = Field(default=None, max_length=200)
    checkpoint_desde: Optional[date] = None
    tec_acessos: Optional[str] = Field(default=None, max_length=5000)
    tec_lacunas: Optional[str] = Field(default=None, max_length=5000)


@router.patch("/projetos/{project_id}", dependencies=GESTAO)
def editar_projeto(project_id: str, data: ProjetoProdutoUpdate) -> dict:
    client = get_client()
    projeto_de_produto(client, project_id)
    campos = data.model_dump(exclude_unset=True, mode="json")
    for k in ("decisor", "pontos_focais", "aceite_quem", "checkpoint_com_quem", "tec_acessos", "tec_lacunas"):
        if k in campos:
            campos[k] = _texto(campos[k])
    if ("recesso_inicio" in campos) != ("recesso_fim" in campos):
        raise HTTPException(status_code=422, detail="Informe início e fim do recesso juntos")
    if campos.get("recesso_inicio") and campos.get("recesso_fim") and campos["recesso_fim"] < campos["recesso_inicio"]:
        raise HTTPException(status_code=422, detail="O fim do recesso vem antes do início")
    return escrita.upsert_um(client, "produto_projetos", "project_id", {"project_id": project_id, **campos})


class PastaDrive(BaseModel):
    link: str = Field(..., min_length=10, max_length=2000)


@router.put("/projetos/{project_id}/drive", dependencies=GESTAO)
def definir_pasta(project_id: str, data: PastaDrive) -> dict:
    """Só grava o ID depois que o servidor confere no Drive, com a conta da subárea, que é uma pasta."""
    client = get_client()
    projeto = projeto_de_produto(client, project_id)
    try:
        pasta = drive_produto.conferir_pasta(projeto["subarea"], data.link)
    except drive_produto.PastaInvalida as exc:
        raise HTTPException(status_code=422, detail=exc.mensagem)
    except Exception as exc:  # noqa: BLE001
        raise falha_externa("google.drive.produto", exc, "Não foi possível conferir a pasta no Google Drive")
    salvo = escrita.upsert_um(client, "produto_projetos", "project_id", {
        "project_id": project_id, "drive_pasta_id": pasta["id"], "drive_pasta_nome": pasta["nome"],
        "drive_conferida_em": escrita.agora(),
    })
    gatilhos.agendar(client, project_id, "drive")
    return salvo


@router.delete("/projetos/{project_id}/drive", dependencies=GESTAO, status_code=204)
def remover_pasta(project_id: str) -> None:
    client = get_client()
    projeto_de_produto(client, project_id)
    escrita.upsert_um(client, "produto_projetos", "project_id", {
        "project_id": project_id, "drive_pasta_id": None, "drive_pasta_nome": None, "drive_conferida_em": None,
    })


# =========================================================================== exportar para Tech

@router.get("/exportar", dependencies=[Depends(require_not_operacional)])
def projetos_para_exportar() -> list[dict]:
    """Projetos de Produto que podem dar origem a um de Tech. Só nome e cliente: quem cria o de Tech não precisa estar neles."""
    return exportar.projetos(get_client())


@router.get("/exportar/{project_id}", dependencies=[Depends(require_not_operacional)])
def prds_para_exportar(project_id: str) -> dict:
    client = get_client()
    origem = exportar.projeto_de_origem(client, project_id)
    try:
        r = exportar.candidatos(client, origem)
    except drive_produto.PastaInvalida as exc:
        raise HTTPException(status_code=422, detail=exc.mensagem)
    except Exception as exc:  # noqa: BLE001
        raise falha_externa("google.drive.exportar", exc, "Não foi possível ler a pasta de Produto no Google Drive")
    return {"pasta": r["pasta"], "arquivos": [{k: a[k] for k in ("id", "nome", "modificado_em")} for a in r["arquivos"]]}


class PrdExportado(BaseModel):
    arquivo_id: str = Field(..., min_length=10, max_length=200)


@router.post("/exportar/{project_id}/prd", status_code=201)
def exportar_prd(project_id: str, data: PrdExportado, pessoa: dict = Depends(require_not_operacional)) -> dict:
    """Copia o PRD para um rascunho, que entra no projeto novo quando ele for criado."""
    client = get_client()
    origem = exportar.projeto_de_origem(client, project_id)
    try:
        doc = exportar.copiar_prd(client, origem, data.arquivo_id, pessoa["id"])
    except HTTPException:
        raise
    except drive_produto.PastaInvalida as exc:
        raise HTTPException(status_code=422, detail=exc.mensagem)
    except Exception as exc:  # noqa: BLE001
        raise falha_externa("google.drive.exportar", exc, "Não foi possível copiar o PRD do Google Drive")
    registrar_auditoria(pessoa, f"/produto/exportar/{project_id}/prd", "exportar PRD de Produto")
    return {"id": doc["id"], "nome_original": doc["nome_original"]}


class SprintProdutoUpdate(BaseModel):
    nome: Optional[str] = Field(default=None, max_length=120)
    qtd_semanas: Optional[int] = Field(default=None, ge=0, le=52)
    aceite_enviada_em: Optional[date] = None
    aceite_prazo: Optional[date] = None
    aceite_aceita_em: Optional[date] = None


@router.patch("/sprints/{sprint_id}")
def editar_sprint(sprint_id: str, data: SprintProdutoUpdate, pessoa: dict = Depends(require_not_operacional)) -> dict:
    client = get_client()
    projeto = _pelo_item(client, pessoa, "sprint", sprint_id)
    campos = data.model_dump(exclude_unset=True, mode="json")
    if "nome" in campos:
        campos["nome"] = _texto(campos["nome"])
    return escrita.upsert_um(client, "produto_sprints", "sprint_id", {"sprint_id": sprint_id, "project_id": projeto["id"], **campos})


class ChecklistNovo(BaseModel):
    texto: str = Field(..., min_length=1, max_length=300)


class ChecklistUpdate(BaseModel):
    texto: Optional[str] = Field(default=None, min_length=1, max_length=300)
    feito: Optional[bool] = None


@router.post("/sprints/{sprint_id}/checklist", status_code=201)
def novo_item_checklist(sprint_id: str, data: ChecklistNovo, pessoa: dict = Depends(require_not_operacional)) -> dict:
    client = get_client()
    projeto = _pelo_item(client, pessoa, "sprint", sprint_id)
    try:
        existentes = client.table("produto_sprint_checklist").select("ordem").eq("sprint_id", sprint_id).execute().data or []
    except Exception as exc:  # noqa: BLE001
        raise escrita.erro(exc, "checklist")
    ordem = max([r.get("ordem") or 0 for r in existentes], default=-1) + 1
    return escrita.inserir(client, "produto_sprint_checklist", {
        "sprint_id": sprint_id, "project_id": projeto["id"], "texto": data.texto.strip(), "feito": False, "ordem": ordem,
    })


@router.patch("/checklist/{item_id}")
def editar_item_checklist(item_id: str, data: ChecklistUpdate, pessoa: dict = Depends(get_current_pessoa)) -> dict:
    client = get_client()
    campos = data.model_dump(exclude_unset=True)
    if "texto" in campos:
        # Mudar o texto é da gestão; marcar e desmarcar, de qualquer pessoa do projeto.
        pessoa = {**pessoa}
        if pessoa.get("cargo") not in ("gerente", "lider", "owner"):
            raise HTTPException(status_code=403, detail="Acesso restrito a Gerente/Líder")
        from services.acesso import EXIGE_GESTAO
        pessoa[EXIGE_GESTAO] = True
        campos["texto"] = campos["texto"].strip()
    _pelo_item_produto(client, pessoa, "produto_sprint_checklist", item_id)
    if not campos:
        raise HTTPException(status_code=422, detail="Nada para alterar")
    return escrita.atualizar(client, "produto_sprint_checklist", item_id, campos)


@router.delete("/checklist/{item_id}", status_code=204)
def apagar_item_checklist(item_id: str, pessoa: dict = Depends(require_not_operacional)) -> None:
    client = get_client()
    _pelo_item_produto(client, pessoa, "produto_sprint_checklist", item_id)
    escrita.apagar(client, "produto_sprint_checklist", item_id)


class EntregavelUpdate(BaseModel):
    prazo: Optional[date] = None
    link_arquivo: Optional[str] = None

    _link = field_validator("link_arquivo")(classmethod(lambda cls, v: _https(v)))


@router.patch("/entregaveis/{funcionalidade_id}")
def editar_entregavel(funcionalidade_id: str, data: EntregavelUpdate, pessoa: dict = Depends(require_not_operacional)) -> dict:
    client = get_client()
    projeto = _pelo_item(client, pessoa, "funcionalidade", funcionalidade_id)
    campos = data.model_dump(exclude_unset=True, mode="json")
    return escrita.upsert_um(client, "produto_entregaveis", "funcionalidade_id",
                             {"funcionalidade_id": funcionalidade_id, "project_id": projeto["id"], **campos})


class TaskProdutoUpdate(BaseModel):
    prazo: Optional[date] = None
    depende_cliente: Optional[bool] = None


@router.patch("/tasks/{task_id}")
def editar_task(task_id: str, data: TaskProdutoUpdate, pessoa: dict = Depends(require_not_operacional)) -> dict:
    client = get_client()
    projeto = _pelo_item(client, pessoa, "task", task_id)
    campos = data.model_dump(exclude_unset=True, mode="json")
    if "prazo" in campos:
        campos["prazo_origem"] = "manual" if campos["prazo"] else None
    if campos.get("depende_cliente") is None:
        campos.pop("depende_cliente", None)
    return escrita.upsert_um(client, "produto_tasks", "task_id", {"task_id": task_id, "project_id": projeto["id"], **campos})


# --------------------------------------------------------------------------- listas do projeto

class CombinadoNovo(BaseModel):
    titulo: str = Field(..., min_length=1, max_length=120)
    texto: Optional[str] = Field(default=None, max_length=2000)


class CombinadoUpdate(BaseModel):
    titulo: Optional[str] = Field(default=None, min_length=1, max_length=120)
    texto: Optional[str] = Field(default=None, max_length=2000)
    ordem: Optional[int] = Field(default=None, ge=0, le=1000)


Tom = Literal["and", "ok", "cli", "ni"]


class SistemaNovo(BaseModel):
    nome: str = Field(..., min_length=1, max_length=160)
    o_que_se_sabe: Optional[str] = Field(default=None, max_length=2000)
    situacao: Optional[str] = Field(default=None, max_length=80)
    situacao_tom: Optional[Tom] = None
    produto_stack: Optional[str] = Field(default=None, max_length=300)


class SistemaUpdate(BaseModel):
    nome: Optional[str] = Field(default=None, min_length=1, max_length=160)
    o_que_se_sabe: Optional[str] = Field(default=None, max_length=2000)
    situacao: Optional[str] = Field(default=None, max_length=80)
    situacao_tom: Optional[Tom] = None
    produto_stack: Optional[str] = Field(default=None, max_length=300)
    ordem: Optional[int] = Field(default=None, ge=0, le=1000)


class AtencaoNovo(BaseModel):
    tipo: Literal["cli", "ent", "risco"]
    titulo: str = Field(..., min_length=1, max_length=200)
    detalhe: Optional[str] = Field(default=None, max_length=500)


class AtencaoUpdate(BaseModel):
    tipo: Optional[Literal["cli", "ent", "risco"]] = None
    titulo: Optional[str] = Field(default=None, min_length=1, max_length=200)
    detalhe: Optional[str] = Field(default=None, max_length=500)
    resolvido: Optional[bool] = None


# (rota, tabela, modelo de criação, modelo de edição)
_LISTAS = {
    "eventos": ("produto_eventos", EventoNovo, EventoUpdate),
    "combinados": ("produto_combinados", CombinadoNovo, CombinadoUpdate),
    "sistemas": ("produto_sistemas", SistemaNovo, SistemaUpdate),
    "atencao": ("produto_atencao", AtencaoNovo, AtencaoUpdate),
}


def _proxima_ordem(client, tabela: str, project_id: str) -> int:
    try:
        r = client.table(tabela).select("ordem").eq("project_id", project_id).execute().data or []
    except Exception as exc:  # noqa: BLE001
        raise escrita.erro(exc, tabela)
    return max([x.get("ordem") or 0 for x in r], default=-1) + 1


def _criar(nome: str):
    tabela, Novo, _ = _LISTAS[nome]

    def rota(project_id: str, data: Novo, pessoa: dict = Depends(require_not_operacional)) -> dict:  # type: ignore[valid-type]
        client = get_client()
        projeto_de_produto(client, project_id)
        linha = {"project_id": project_id, **data.model_dump(mode="json")}
        if nome == "eventos":
            linha["criado_por"] = pessoa.get("id")
        if nome in ("combinados", "sistemas"):
            linha["ordem"] = _proxima_ordem(client, tabela, project_id)
        return escrita.inserir(client, tabela, linha)

    rota.__annotations__["data"] = Novo  # o módulo usa anotações adiadas; o FastAPI precisa da classe
    return rota


def _editar(nome: str):
    tabela, _, Upd = _LISTAS[nome]

    def rota(item_id: str, data: Upd, pessoa: dict = Depends(require_not_operacional)) -> dict:  # type: ignore[valid-type]
        client = get_client()
        _pelo_item_produto(client, pessoa, tabela, item_id)
        campos = data.model_dump(exclude_unset=True, mode="json")
        if nome == "atencao" and "resolvido" in campos:
            campos["resolvido_em"] = escrita.agora() if campos.pop("resolvido") else None
        if nome == "eventos":
            campos["updated_at"] = escrita.agora()
        if not campos:
            raise HTTPException(status_code=422, detail="Nada para alterar")
        return escrita.atualizar(client, tabela, item_id, campos)

    rota.__annotations__["data"] = Upd
    return rota


def _apagar(nome: str):
    tabela = _LISTAS[nome][0]

    def rota(item_id: str, pessoa: dict = Depends(require_not_operacional)) -> None:
        client = get_client()
        _pelo_item_produto(client, pessoa, tabela, item_id)
        escrita.apagar(client, tabela, item_id)

    return rota


for _nome in _LISTAS:
    router.add_api_route(f"/projetos/{{project_id}}/{_nome}", _criar(_nome), methods=["POST"], status_code=201,
                         dependencies=[Depends(require_project_access)], name=f"criar_{_nome}")
    router.add_api_route(f"/{_nome}/{{item_id}}", _editar(_nome), methods=["PATCH"], name=f"editar_{_nome}")
    router.add_api_route(f"/{_nome}/{{item_id}}", _apagar(_nome), methods=["DELETE"], status_code=204, name=f"apagar_{_nome}")


@router.put("/projetos/{project_id}/links", dependencies=GESTAO)
def definir_link(project_id: str, data: LinkNovo) -> dict:
    """Um link por tipo: gravar de novo troca o anterior."""
    client = get_client()
    projeto_de_produto(client, project_id)
    return gravar_link(client, project_id, data)


@router.delete("/links/{item_id}", status_code=204)
def apagar_link(item_id: str, pessoa: dict = Depends(require_not_operacional)) -> None:
    client = get_client()
    _pelo_item_produto(client, pessoa, "produto_links", item_id)
    escrita.apagar(client, "produto_links", item_id)


# =========================================================================== vários responsáveis e fechamento (parte d)


class Responsaveis(BaseModel):
    """Operacionais do projeto, na ordem escolhida: a 1ª pessoa fica com o resto da divisão."""
    operacionais: list[str] = Field(..., min_length=1, max_length=10)


@router.put("/tasks/{task_id}/responsaveis")
def definir_responsaveis(task_id: str, data: Responsaveis, pessoa: dict = Depends(require_not_operacional)) -> dict:
    """Grava a lista em ordem e o responsável principal (tasks.operacional_id = 1ª pessoa)
    numa transação só (função produto_definir_responsaveis da v30)."""
    client = get_client()
    projeto = _pelo_item(client, pessoa, "task", task_id)
    ids: list[str] = []
    for op in data.operacionais:
        if op not in ids:
            ids.append(op)
    try:
        equipe = {
            o["id"] for o in client.table("operacionais").select("id").eq("project_id", projeto["id"]).execute().data or []
        }
    except Exception as exc:  # noqa: BLE001
        raise escrita.erro(exc, "responsaveis")
    if any(op not in equipe for op in ids):
        raise HTTPException(status_code=422, detail="Escolha pessoas da equipe deste projeto")
    try:
        client.rpc("produto_definir_responsaveis", {"p_task_id": task_id, "p_operacionais": ids}).execute()
    except Exception as exc:  # noqa: BLE001
        texto = str(exc)
        if "produto_definir_responsaveis" in texto and any(m in texto for m in ("PGRST202", "42883", "does not exist", "schema cache")):
            raise HTTPException(status_code=503, detail=escrita.MSG_NAO_ATIVADO)
        raise escrita.erro(exc, "responsaveis")
    from services.produto.pontos import partes_da_task
    pontos = (client.table("tasks").select("pontos").eq("id", task_id).execute().data or [{}])[0].get("pontos") or 0
    return {"task_id": task_id, "responsaveis": [{"operacional_id": op, "pontos": p} for op, p in partes_da_task(pontos, ids)]}


@router.post("/sprints/{sprint_id}/fechar")
def fechar_sprint(sprint_id: str, pessoa: dict = Depends(require_not_operacional)) -> dict:
    """Fecha a sprint de Produto sem Avaliação (decisão 2026-12-19): roda o mesmo cálculo
    de pontuação do fechamento de Tech, sem o questionário do gerente. A Performance mostra
    essa sprint pela régua B (Entrega + retrabalho). Idempotente."""
    from services.pontuacao import calcular_e_travar_pontuacao
    from services.previsto_sprint import congelar_spi_da_sprint
    from services.sprints import iniciar_sprint_e_ancorar_tasks

    client = get_client()
    _pelo_item(client, pessoa, "sprint", sprint_id)
    sprint = (client.table("sprints").select("id, project_id, numero, iniciada, avaliacao_completa_em")
              .eq("id", sprint_id).execute().data or [None])[0]
    if not sprint:
        raise HTTPException(status_code=404, detail="Sprint não encontrada")
    if sprint.get("avaliacao_completa_em"):
        n = client.table("pontuacao_operacional_sprint").select("id").eq("sprint_id", sprint_id).execute().data or []
        return {"sprint_id": sprint_id, "fechada_em": sprint["avaliacao_completa_em"], "pontuacao_travada_count": len(n)}
    if not sprint.get("iniciada"):
        raise HTTPException(status_code=409, detail="Esta sprint ainda não começou")

    pontuacoes = calcular_e_travar_pontuacao(client, sprint_id)
    agora = escrita.agora()
    client.table("sprints").update({"avaliacao_completa_em": agora}).eq("id", sprint_id).execute()
    try:
        escrita.upsert_um(client, "produto_sprints", "sprint_id",
                          {"sprint_id": sprint_id, "project_id": sprint["project_id"], "fechada_em": agora})
    except HTTPException:
        pass  # sem a v30 a marca de Produto fica de fora; a sprint já está fechada
    try:
        congelar_spi_da_sprint(client, sprint_id)
    except Exception:  # noqa: BLE001 — sem a v24 o histórico usa o SPI ao vivo
        pass
    try:
        prox = (client.table("sprints").select("id, iniciada").eq("project_id", sprint["project_id"])
                .eq("numero", sprint["numero"] + 1).execute().data or [])
        if prox and not prox[0]["iniciada"]:
            iniciar_sprint_e_ancorar_tasks(client, prox[0]["id"])
    except Exception:  # noqa: BLE001 — best-effort, como no fechamento de Tech
        pass
    return {"sprint_id": sprint_id, "fechada_em": agora, "pontuacao_travada_count": len(pontuacoes)}
