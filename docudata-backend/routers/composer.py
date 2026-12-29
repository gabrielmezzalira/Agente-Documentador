from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_google_genai import ChatGoogleGenerativeAI
from pydantic import BaseModel, field_validator

from services.acesso import OBSERVADORES, exigir_acesso
from services.auth import SO_ACOMPANHA, get_current_pessoa
from services.gemini_key import get_gemini_api_key
from services.previsto_sprint import tasks_da_planning
from services.supabase_client import get_client
from core.observability import falha_externa, registrar_falha_interna
from core.rate_limit import GEMINI_RATE_LIMIT, limiter

router = APIRouter(prefix="/composer", tags=["composer"])

# ---------------------------------------------------------------------------
# Constante do sistema — prompt para geração do planning
# ---------------------------------------------------------------------------

_PLANNING_SYSTEM_PROMPT = """Você é um assistente especializado em documentação de projetos de dados do CITi.
Sua tarefa é gerar um documento de Planning em markdown, em português, de forma objetiva e estruturada.

O documento deve conter as seguintes seções:
1. **Objetivo da Sprint** — uma frase descrevendo o foco principal da sprint
2. **Funcionalidades Selecionadas** — lista das funcionalidades com os critérios de aceite recortados para esta sprint
3. **Responsabilidades** — quem é responsável por cada funcionalidade (se informado)
4. **Transbordos da Sprint Anterior** — funcionalidades que não foram concluídas na sprint anterior e entram nesta
5. **Throughput de Referência** — média de funcionalidades concluídas nas últimas 3 sprints (informação de contexto)

Retorne APENAS o markdown, sem texto antes ou depois, sem blocos de código, sem backticks."""


# ---------------------------------------------------------------------------
# Pydantic schemas
# ---------------------------------------------------------------------------


class RascunhoResponse(BaseModel):
    rascunho: dict
    throughput_ref: Optional[float]
    transbordos: list[dict]
    backlog_tasks: list[dict] = []


class PatchRascunhoBody(BaseModel):
    step_atual: int
    dados_json: dict


class GerarBody(BaseModel):
    project_id: str
    sprint_numero: int


class ConfirmarBody(BaseModel):
    project_id: str
    sprint_numero: int
    markdown: str

    @field_validator("markdown")
    @classmethod
    def markdown_nao_vazio(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("markdown não pode ser vazio")
        return v


# ---------------------------------------------------------------------------
# Helper: calcular throughput de referência (últimas 3 sprints)
# ---------------------------------------------------------------------------


def calcular_throughput_ref(
    project_id: str, sprint_numero: int, client
) -> Optional[float]:
    """Throughput médio das últimas 3 sprints anteriores (N-1, N-2, N-3).

    Retorna funcionalidades concluídas / número de sprints de referência,
    ou None se não houver dados. Unidade: funcionalidades/sprint.

    ATENÇÃO: sprint_alvo é texto no banco — comparar sempre com str(N), nunca com int.
    """
    sprints_ref = [sprint_numero - 1, sprint_numero - 2, sprint_numero - 3]
    sprints_ref = [s for s in sprints_ref if s > 0]
    if not sprints_ref:
        return None

    funcs_resp = (
        client.table("funcionalidades")
        .select("id")
        .eq("project_id", project_id)
        .in_("sprint_alvo", [str(s) for s in sprints_ref])
        .eq("status", "concluida")
        .execute()
    )
    funcs = funcs_resp.data or []
    if not funcs:
        return None

    return round(len(funcs) / len(sprints_ref), 1)


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.get("/rascunho/{project_id}/{sprint_numero}", response_model=RascunhoResponse)
def get_rascunho(project_id: str, sprint_numero: int, pessoa: dict = Depends(get_current_pessoa)):
    exigir_acesso(get_client(), pessoa, project_id)
    if pessoa["cargo"] in OBSERVADORES:  # abrir o rascunho já o cria: é tela de quem planeja
        raise HTTPException(status_code=403, detail=SO_ACOMPANHA)
    step = "init"
    try:
        client = get_client()

        step = "upsert_rascunho"
        (
            client.table("planning_rascunhos")
            .upsert(
                {
                    "project_id": project_id,
                    "sprint_numero": sprint_numero,
                    "step_atual": 1,
                    "dados_json": {},
                },
                on_conflict="project_id,sprint_numero",
                ignore_duplicates=True,
            )
            .execute()
        )

        step = "fetch_rascunho"
        fetch_resp = (
            client.table("planning_rascunhos")
            .select("*")
            .eq("project_id", project_id)
            .eq("sprint_numero", sprint_numero)
            .execute()
        )
        if not fetch_resp.data:
            raise HTTPException(status_code=500, detail="Falha ao criar/buscar rascunho")
        rascunho = fetch_resp.data[0]

        step = "throughput_ref"
        throughput_ref = calcular_throughput_ref(project_id, sprint_numero, client)

        step = "transbordos"
        sprint_anterior = str(sprint_numero - 1)
        transbordos_resp = (
            client.table("funcionalidades")
            .select("id, titulo, sprint_alvo, status, criterios_aceite")
            .eq("project_id", project_id)
            .eq("sprint_alvo", sprint_anterior)
            .neq("status", "concluida")
            .execute()
        )
        transbordos = transbordos_resp.data or []

        step = "backlog_tasks"
        backlog_tasks: list[dict] = []
        sprint_resp = (
            client.table("sprints")
            .select("id, iniciada")
            .eq("project_id", project_id)
            .eq("numero", sprint_numero)
            .limit(1)
            .execute()
        )
        if sprint_resp.data:
            sprint_id = sprint_resp.data[0]["id"]
            tasks_resp = (
                client.table("tasks")
                .select(
                    "id, titulo, pontos, coluna_kanban, operacional_id, funcionalidade_id, "
                    "bloqueado, checklist, extra, prevista_no_inicio"
                )
                .eq("sprint_id", sprint_id)
                .order("coluna_kanban")
                .order("ordem")
                .execute()
            )
            backlog_tasks = tasks_da_planning(
                tasks_resp.data or [], bool(sprint_resp.data[0].get("iniciada"))
            )

        return RascunhoResponse(
            rascunho=rascunho,
            throughput_ref=throughput_ref,
            transbordos=transbordos,
            backlog_tasks=backlog_tasks,
        )
    except HTTPException:
        raise
    except Exception as e:
        registrar_falha_interna(f"composer.rascunho.{step}", e)
        raise HTTPException(status_code=500, detail="Não foi possível montar o rascunho")


@router.patch("/rascunho/{project_id}/{sprint_numero}")
def patch_rascunho(
    project_id: str, sprint_numero: int, body: PatchRascunhoBody,
    pessoa: dict = Depends(get_current_pessoa),
):
    """Atualiza step_atual e dados_json do rascunho.

    Retorna 404 se o rascunho não existir (o frontend deve chamar GET antes de PATCH).
    """
    client = get_client()
    exigir_acesso(client, pessoa, project_id)

    # Verificar que o rascunho existe antes de atualizar.
    check_resp = (
        client.table("planning_rascunhos")
        .select("id")
        .eq("project_id", project_id)
        .eq("sprint_numero", sprint_numero)
        .execute()
    )
    if not check_resp.data:
        raise HTTPException(
            status_code=404,
            detail=f"Rascunho não encontrado para projeto {project_id} sprint {sprint_numero}",
        )

    update_resp = (
        client.table("planning_rascunhos")
        .update(
            {
                "step_atual": body.step_atual,
                "dados_json": body.dados_json,
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }
        )
        .eq("project_id", project_id)
        .eq("sprint_numero", sprint_numero)
        .execute()
    )
    if not update_resp.data:
        raise HTTPException(status_code=500, detail="Falha ao atualizar rascunho")

    return update_resp.data[0]


@router.post("/confirmar", status_code=201)
def confirmar_planning(body: ConfirmarBody, pessoa: dict = Depends(get_current_pessoa)):
    """Oficializa o planning: insere em generated_docs e deleta o rascunho.

    ORDEM OBRIGATÓRIA (D-07 / Pitfall 3):
      1. INSERT em generated_docs
      2. Se sucesso: DELETE do rascunho
    Se o insert falhar, o rascunho é preservado.
    """
    client = get_client()
    exigir_acesso(client, pessoa, body.project_id)

    # Verificar que o rascunho existe (Pitfall 2).
    rascunho_resp = (
        client.table("planning_rascunhos")
        .select("id")
        .eq("project_id", body.project_id)
        .eq("sprint_numero", body.sprint_numero)
        .execute()
    )
    if not rascunho_resp.data:
        raise HTTPException(
            status_code=404,
            detail=f"Rascunho não encontrado para projeto {body.project_id} sprint {body.sprint_numero}",
        )

    # 1. INSERT em generated_docs PRIMEIRO (D-07).
    insert_resp = (
        client.table("generated_docs")
        .insert(
            {
                "project_id": body.project_id,
                "doc_type": "planning",
                "sprint_number": body.sprint_numero,
                "content": body.markdown,
            }
        )
        .execute()
    )
    if not insert_resp.data:
        # Insert falhou — NÃO deletar o rascunho.
        raise HTTPException(
            status_code=500, detail="Falha ao salvar o documento de planning"
        )

    doc = insert_resp.data[0]

    # 2. DELETE do rascunho SOMENTE após insert bem-sucedido (D-07).
    client.table("planning_rascunhos").delete().eq(
        "project_id", body.project_id
    ).eq("sprint_numero", body.sprint_numero).execute()

    return {
        "doc_id": doc["id"],
        "content": doc["content"],
        "created_at": doc["created_at"],
    }


# ---------------------------------------------------------------------------
# Helper: montar contexto de texto para o Gemini
# ---------------------------------------------------------------------------


def _montar_contexto_gerar(
    rascunho: dict,
    funcs_map: dict,
    projeto: dict,
    throughput_ref: Optional[float],
    transbordos: list[dict],
    backlog_tasks: Optional[list] = None,
) -> str:
    """Monta o bloco de contexto que será enviado como HumanMessage ao Gemini."""
    dados: dict = rascunho.get("dados_json") or {}
    sprint_numero: int = rascunho.get("sprint_numero", 0)
    selecionadas: list[str] = dados.get("funcionalidades_selecionadas") or []
    recortes: dict = dados.get("recortes") or {}
    alocacoes: dict = dados.get("alocacoes") or {}
    transbordos_ids: list[str] = dados.get("transbordos") or []

    linhas: list[str] = [
        f"Projeto: {projeto.get('name', '')}",
        f"Cliente: {projeto.get('client', '')}",
        f"Sprint: {sprint_numero}",
        "",
    ]

    if throughput_ref is not None:
        linhas.append(
            f"Throughput de referência (últimas 3 sprints): {throughput_ref} funcionalidades/sprint"
        )
    else:
        linhas.append("Throughput de referência: sem dados disponíveis")
    linhas.append("")

    # Transbordos da sprint anterior
    if transbordos:
        linhas.append("## Transbordos da sprint anterior (não concluídos):")
        for t in transbordos:
            linhas.append(f"- {t.get('titulo', t.get('id', ''))}")
        linhas.append("")
    elif transbordos_ids:
        linhas.append("## Transbordos da sprint anterior:")
        for tid in transbordos_ids:
            func = funcs_map.get(tid)
            titulo = func.get("titulo", tid) if func else tid
            linhas.append(f"- {titulo}")
        linhas.append("")

    # Funcionalidades selecionadas com critérios recortados
    linhas.append("## Funcionalidades selecionadas para esta sprint:")
    for func_id in selecionadas:
        func = funcs_map.get(func_id)
        if not func:
            continue
        titulo = func.get("titulo", func_id)
        criterios: list[str] = func.get("criterios_aceite") or []
        indices = [i for i in (recortes.get(func_id) or []) if i < len(criterios)]
        responsavel = alocacoes.get(func_id, "")

        linhas.append(f"\n### {titulo}")
        if responsavel:
            linhas.append(f"Responsável: {responsavel}")
        if indices:
            linhas.append("Critérios de aceite para esta sprint:")
            for i in indices:
                linhas.append(f"  - {criterios[i]}")
        else:
            linhas.append("Critérios de aceite: (nenhum recorte especificado)")

    # Contexto escrito à mão pelo gerente, em texto livre. Vem antes das tasks
    # porque costuma trazer o "porquê" da sprint, que o Kanban não carrega.
    contexto_livre = (dados.get("contexto_livre") or "").strip()
    if contexto_livre:
        linhas.append("\n## Contexto escrito pelo gerente:")
        linhas.append(contexto_livre)

    # Tasks da sprint no kanban
    if backlog_tasks:
        linhas.append("\n## Tasks da sprint no Kanban:")
        for t in backlog_tasks:
            col = (t.get("coluna_kanban") or "").replace("_", " ")
            bloq = " [BLOQUEADA]" if t.get("bloqueado") else ""
            pts = t.get("pontos") or 0
            linhas.append(f"- [{col}] {t.get('titulo', '')} ({pts}pt){bloq}")

    return "\n".join(linhas)


# ---------------------------------------------------------------------------
# Endpoint: POST /gerar
# ---------------------------------------------------------------------------


@router.post("/gerar")
@limiter.limit(GEMINI_RATE_LIMIT)
async def gerar_planning(
    request: Request, response: Response, body: GerarBody, pessoa: dict = Depends(get_current_pessoa)
):
    """Gera o texto do planning via Gemini sem persistir.

    Retorna {"markdown": str}. A persistência ocorre somente em POST /confirmar.
    Conforme D-06: preview via react-markdown, confirmação explícita antes de oficializar.
    """
    client = get_client()
    exigir_acesso(client, pessoa, body.project_id)

    # Buscar o rascunho (404 se não existe)
    rascunho_resp = (
        client.table("planning_rascunhos")
        .select("*")
        .eq("project_id", body.project_id)
        .eq("sprint_numero", body.sprint_numero)
        .execute()
    )
    if not rascunho_resp.data:
        raise HTTPException(
            status_code=404,
            detail=f"Rascunho não encontrado para projeto {body.project_id} sprint {body.sprint_numero}",
        )
    rascunho = rascunho_resp.data[0]

    # A existência do projeto e a configuração global são validadas separadamente.
    proj_resp = (
        client.table("projects")
        .select("name, client")
        .eq("id", body.project_id)
        .execute()
    )
    if not proj_resp.data:
        raise HTTPException(status_code=404, detail="Projeto não encontrado")
    projeto = proj_resp.data[0]
    api_key = get_gemini_api_key()

    # Buscar todas as funcionalidades do projeto
    funcs_resp = (
        client.table("funcionalidades")
        .select("*")
        .eq("project_id", body.project_id)
        .execute()
    )
    funcs_map: dict[str, dict] = {
        f["id"]: f for f in (funcs_resp.data or [])
    }

    # Calcular throughput_ref e transbordos para contexto
    throughput_ref = calcular_throughput_ref(body.project_id, body.sprint_numero, client)

    sprint_anterior = str(body.sprint_numero - 1)
    transbordos_resp = (
        client.table("funcionalidades")
        .select("id, titulo, sprint_alvo, status")
        .eq("project_id", body.project_id)
        .eq("sprint_alvo", sprint_anterior)
        .neq("status", "concluida")
        .execute()
    )
    transbordos = transbordos_resp.data or []

    # Buscar tasks da sprint para incluir no contexto
    backlog_tasks: list[dict] = []
    sprint_resp = (
        client.table("sprints")
        .select("id")
        .eq("project_id", body.project_id)
        .eq("numero", body.sprint_numero)
        .limit(1)
        .execute()
    )
    if sprint_resp.data:
        sprint_id = sprint_resp.data[0]["id"]
        tasks_resp = (
            client.table("tasks")
            .select("titulo, pontos, coluna_kanban, bloqueado")
            .eq("sprint_id", sprint_id)
            .order("coluna_kanban")
            .order("ordem")
            .execute()
        )
        backlog_tasks = tasks_resp.data or []

    # Montar contexto
    contexto = _montar_contexto_gerar(rascunho, funcs_map, projeto, throughput_ref, transbordos, backlog_tasks)

    # Chamar Gemini
    llm = ChatGoogleGenerativeAI(
        model="gemini-3.5-flash-lite",
        max_tokens=2048,
        google_api_key=api_key,
    )
    try:
        result = await llm.ainvoke(
            [
                SystemMessage(content=_PLANNING_SYSTEM_PROMPT),
                HumanMessage(content=contexto),
            ]
        )
        raw = result.content
        if isinstance(raw, list):
            markdown = "".join(
                part.get("text", "") if isinstance(part, dict) else str(part)
                for part in raw
            )
        else:
            markdown = str(raw)
    except Exception as exc:
        raise falha_externa("gemini.composer", exc, "Não foi possível gerar o conteúdo com a IA")

    # NÃO persistir — retornar apenas o markdown (D-06)
    return {"markdown": markdown}
