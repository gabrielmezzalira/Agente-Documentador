import logging
from collections import defaultdict
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from models.schemas import (
    SprintCreate,
    SprintHealthUpdate,
    SprintResponse,
    SprintStatusResponse,
)
from core.observability import falha_externa
from services.acesso import OBSERVADORES, exigir_acesso
from services.auth import get_current_pessoa, require_not_operacional, require_project_access
from services.supabase_client import get_client
from services.supabase_paginacao import ler_tudo
from services.previsto_sprint import previsto_da_sprint
from services.sprints import (
    congelar_modo_da_sprint,
    iniciar_sprint_e_ancorar_tasks,
    normalizar_sprint_unica,
    planejar_sprints_do_escopo,
    renumerar_sprint,
)
from services.status_funcionalidade import sincronizar_status
from services.avaliacoes import contar_avaliacao_por_sprint

logger = logging.getLogger(__name__)

router = APIRouter(tags=["sprints"])

_VALID_HEALTH = {"verde", "amarelo", "vermelho"}


@router.post("/projects/{project_id}/sprints", response_model=SprintResponse, status_code=201, dependencies=[Depends(require_project_access)])
def create_sprint(project_id: str, data: SprintCreate):
    """Cria uma sprint para o projeto. Se `numero` não vier, usa max(numero)+1 (ou 1 se primeira)."""
    client = get_client()
    check = client.table("projects").select("id").eq("id", project_id).execute()
    if not check.data:
        raise HTTPException(status_code=404, detail="Project not found")

    numero = data.numero
    if numero is None:
        existing = (
            client.table("sprints")
            .select("numero")
            .eq("project_id", project_id)
            .order("numero", desc=True)
            .limit(1)
            .execute()
        )
        numero = (existing.data[0]["numero"] + 1) if existing.data else 1

    try:
        response = (
            client.table("sprints")
            .insert({"project_id": project_id, "numero": numero, "iniciada": data.iniciada})
            .execute()
        )
    except Exception as exc:
        # Provável violação do UNIQUE (project_id, numero)
        msg = str(exc).lower()
        if "unique" in msg or "duplicate" in msg or "23505" in msg:
            raise HTTPException(
                status_code=409,
                detail=f"Sprint {numero} já existe neste projeto",
            )
        raise falha_externa(
            "supabase.sprints.insert", exc, "Não foi possível criar a sprint", status_code=500
        )

    if not response.data:
        raise HTTPException(status_code=500, detail="Failed to create sprint")
    if data.iniciada:
        try:
            congelar_modo_da_sprint(client, response.data[0]["id"])
        except Exception:
            # Sem snapshot o fechamento cai no modo atual do projeto.
            logger.warning("Falha ao congelar o modo da sprint %s", response.data[0]["id"], exc_info=True)
    return response.data[0]


@router.get("/projects/{project_id}/sprints", response_model=list[SprintStatusResponse])
def list_sprints(project_id: str, pessoa: dict = Depends(require_project_access)):
    """Lista sprints do projeto + agregados de mínimo obrigatório.

    Para cada sprint, calcula em uma única passada:
    - tem_planning / tem_review (≥1 ingestão do tipo correspondente)
    - dailys_count (dias distintos com documento de daily)
    - ingestions_count (total de ingestões da sprint, qualquer tipo)
    - docs_gerados_count (generated_docs com sprint_number daquela sprint)
    - pendencias (subset de ['planning','review'] que está faltando)
    """
    client = get_client()
    check = client.table("projects").select("id").eq("id", project_id).execute()
    if not check.data:
        raise HTTPException(status_code=404, detail="Project not found")
    # Sprint alvo do escopo vira sprint planejada (cobre projetos com escopo anterior a esta regra).
    if pessoa["cargo"] not in OBSERVADORES:  # quem só observa não grava nada, nem por tabela
        planejar_sprints_do_escopo(client, project_id)

    sprints_resp = (
        client.table("sprints")
        .select("*")
        .eq("project_id", project_id)
        .order("numero", desc=True)
        .execute()
    )
    sprints = sprints_resp.data or []
    if not sprints:
        return []

    # Paginado: projeto com GitHub passa de 1000 ingestões (commits) e o PostgREST
    # cortava o resto — Review recém-registrada sumia e a sprint ficava 0/1.
    ingestoes = ler_tudo(lambda: (
        client.table("ingestions")
        .select("sprint_number, tipo_documentacao")
        .eq("project_id", project_id)
        .order("id")
    ))
    docs_gerados = ler_tudo(lambda: (
        client.table("generated_docs")
        .select("sprint_number, doc_type, created_at")
        .eq("project_id", project_id)
        .order("id")
    ))

    # Andamento da avaliação semanal é de gestão: operacional (ou gerente só da equipe aqui) não vê.
    contagem_avaliacao = (
        {} if pessoa["cargo"] in ("operacional", "operacoes")
        else contar_avaliacao_por_sprint(client, project_id, [s["id"] for s in sprints])
    )

    # Agrega ingestões por (sprint_number, tipo)
    ing_by_sprint: defaultdict = defaultdict(
        lambda: {"planning": 0, "daily": 0, "review": 0, "total": 0}
    )
    for ing in ingestoes:
        sn = ing.get("sprint_number")
        if sn is None:
            continue
        ing_by_sprint[sn]["total"] += 1
        tipo = ing.get("tipo_documentacao")
        if tipo in ("planning", "daily", "review"):
            ing_by_sprint[sn][tipo] += 1

    # Conta docs gerados por sprint
    docs_by_sprint: defaultdict = defaultdict(int)
    # Sprint longa tem uma planning por semana. Conta pelo documento: a planning
    # escrita à mão (composer) não cria ingestão.
    plannings_by_sprint: defaultdict = defaultdict(int)
    # Daily conta pelo documento, um por dia: apagar o doc não apaga a ingestão, e
    # geração que falha depois de gravar a ingestão deixava órfãs que inflavam o N/5.
    dias_daily_by_sprint: defaultdict = defaultdict(set)
    for d in docs_gerados:
        sn = d.get("sprint_number")
        if sn is not None:
            docs_by_sprint[sn] += 1
            if d.get("doc_type") == "planning":
                plannings_by_sprint[sn] += 1
            elif d.get("doc_type") == "daily":
                dias_daily_by_sprint[sn].add((d.get("created_at") or "")[:10])

    enriched = []
    for sprint in sprints:
        n = sprint["numero"]
        agg = ing_by_sprint[n]
        pendencias = []
        plannings = max(agg["planning"], plannings_by_sprint[n])
        if plannings == 0:
            pendencias.append("planning")
        if agg["review"] == 0:
            pendencias.append("review")
        enriched.append({
            **sprint,
            "tem_planning": plannings > 0,
            "plannings_count": plannings,
            "tem_review": agg["review"] > 0,
            "dailys_count": len(dias_daily_by_sprint[n]),
            "ingestions_count": agg["total"],
            "docs_gerados_count": docs_by_sprint[n],
            "pendencias": pendencias,
            **previsto_da_sprint(client, sprint["id"]),
            "avaliados_count": contagem_avaliacao.get(sprint["id"], {}).get("avaliados", 0),
            "elegiveis_avaliacao_count": contagem_avaliacao.get(sprint["id"], {}).get("elegiveis", 0),
        })
    return enriched


@router.delete("/sprints/{sprint_id}", status_code=204, dependencies=[Depends(require_not_operacional)])
def delete_sprint(sprint_id: str, pessoa: dict = Depends(get_current_pessoa)):
    """
    Remove uma sprint e TUDO associado a ela (cascade completo):
    tasks, ingestões e documentos gerados. Sem confirmação adicional no backend —
    o frontend já exige confirmação explícita do usuário antes de chamar este endpoint.

    ingestions/generated_docs não têm FK pra sprints (ligam por project_id +
    sprint_number), então o cascade é feito aqui em vez de depender do banco.
    """
    client = get_client()
    check = client.table("sprints").select("id, project_id, numero").eq("id", sprint_id).execute()
    if not check.data:
        raise HTTPException(status_code=404, detail="Sprint not found")

    sprint = check.data[0]
    exigir_acesso(client, pessoa, sprint["project_id"])
    project_id = sprint["project_id"]
    numero = sprint["numero"]

    # tasks.sprint_id é FK real — apaga explícito (não depende da migration de
    # ON DELETE CASCADE já ter sido aplicada em produção). task_transicoes e
    # task_sugestoes cascadeiam a partir de tasks no schema.
    funcionalidades_afetadas = {
        t["funcionalidade_id"]
        for t in (client.table("tasks").select("funcionalidade_id").eq("sprint_id", sprint_id).execute().data or [])
        if t.get("funcionalidade_id")
    }
    client.table("tasks").delete().eq("sprint_id", sprint_id).execute()
    for funcionalidade_id in funcionalidades_afetadas:
        try:
            sincronizar_status(client, funcionalidade_id)
        except Exception:
            # best-effort: a exclusão da sprint não pode falhar por isso
            logger.exception("falha ao sincronizar status da funcionalidade %s ao excluir a sprint", funcionalidade_id)

    # ingestions e generated_docs ligam por (project_id, sprint_number) — sem FK.
    client.table("ingestions").delete().eq("project_id", project_id).eq("sprint_number", numero).execute()
    client.table("generated_docs").delete().eq("project_id", project_id).eq("sprint_number", numero).execute()
    client.table("planning_rascunhos").delete().eq("project_id", project_id).eq("sprint_numero", numero).execute()

    client.table("sprints").delete().eq("id", sprint_id).execute()
    # Sobrou uma sprint só: ela volta a se chamar Sprint 1.
    normalizar_sprint_unica(client, project_id)


class SprintRenumerar(BaseModel):
    numero: int = Field(ge=1, le=999)


@router.patch("/sprints/{sprint_id}/numero", response_model=SprintResponse, dependencies=[Depends(require_not_operacional)])
def renumerar(sprint_id: str, data: SprintRenumerar, pessoa: dict = Depends(get_current_pessoa)):
    """Muda o número (o nome) da sprint, levando junto ingestões, documentos e o
    sprint_alvo das funcionalidades. Recusa número já usado no projeto."""
    client = get_client()
    check = client.table("sprints").select("id, project_id, numero").eq("id", sprint_id).execute()
    if not check.data:
        raise HTTPException(status_code=404, detail="Sprint not found")
    sprint = check.data[0]
    exigir_acesso(client, pessoa, sprint["project_id"])
    ocupado = (
        client.table("sprints").select("id").eq("project_id", sprint["project_id"])
        .eq("numero", data.numero).neq("id", sprint_id).execute().data
    )
    if ocupado:
        raise HTTPException(status_code=409, detail=f"Já existe a Sprint {data.numero} neste projeto.")
    renumerar_sprint(client, sprint["project_id"], sprint_id, sprint["numero"], data.numero)
    return client.table("sprints").select("*").eq("id", sprint_id).execute().data[0]


@router.patch("/sprints/{sprint_id}/iniciar", response_model=SprintResponse, dependencies=[Depends(require_not_operacional)])
def iniciar_sprint(sprint_id: str, pessoa: dict = Depends(get_current_pessoa)):
    """Tira a sprint do modo planejamento e a faz aparecer na aba Sprints, com
    Planning/Daily/Review/Kanban/Avaliação Semanal. Sem volta pela API: uma vez
    iniciada, a sprint é execução real, não mais uma sprint só de planejamento."""
    client = get_client()
    check = client.table("sprints").select("id, project_id").eq("id", sprint_id).execute()
    if not check.data:
        raise HTTPException(status_code=404, detail="Sprint not found")
    exigir_acesso(client, pessoa, check.data[0]["project_id"])

    iniciar_sprint_e_ancorar_tasks(client, sprint_id)

    response = client.table("sprints").select("*").eq("id", sprint_id).execute()
    if not response.data:
        raise HTTPException(status_code=500, detail="Falha ao iniciar sprint")
    return response.data[0]


@router.patch("/sprints/{sprint_id}/health", response_model=SprintResponse, dependencies=[Depends(require_not_operacional)])
def update_health(sprint_id: str, data: SprintHealthUpdate, pessoa: dict = Depends(get_current_pessoa)):
    """Atualiza semáforo de saúde e plano de correção da sprint."""
    if data.status_saude is not None and data.status_saude not in _VALID_HEALTH:
        raise HTTPException(
            status_code=400,
            detail=f"status_saude deve ser um de {sorted(_VALID_HEALTH)} ou null",
        )

    client = get_client()
    check = client.table("sprints").select("id, project_id").eq("id", sprint_id).execute()
    if not check.data:
        raise HTTPException(status_code=404, detail="Sprint not found")
    exigir_acesso(client, pessoa, check.data[0]["project_id"])

    payload = {
        "status_saude": data.status_saude,
        "plano_correcao": data.plano_correcao,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    response = client.table("sprints").update(payload).eq("id", sprint_id).execute()
    if not response.data:
        raise HTTPException(status_code=500, detail="Failed to update sprint health")
    return response.data[0]
