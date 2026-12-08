import statistics
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from typing import Optional

from services.previsto_sprint import spi_da_sprint
from services.auth import require_project_access
from services.supabase_client import get_client

router = APIRouter(prefix="/metricas", tags=["metricas"])


def _ultima_transicao_para(client, task_id: str, para: str) -> Optional[dict]:
    resp = (
        client.table("task_transicoes")
        .select("duracao_fase_anterior_segundos, timestamp")
        .eq("task_id", task_id)
        .eq("campo", "coluna_kanban")
        .eq("para", para)
        .order("timestamp", desc=True)
        .limit(1)
        .execute()
    )
    return resp.data[0] if resp.data else None


def _parse_ts(valor) -> Optional[datetime]:
    if not valor:
        return None
    try:
        dt = datetime.fromisoformat(str(valor).replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _cycle_time_segundos(client, task_id: str, pull_em=None) -> Optional[int]:
    """Segundos entre a entrada em em_andamento e a saída pra concluida.

    NÃO usa `duracao_fase_anterior_segundos` da transição -> concluida: esse
    campo mede só a fase imediatamente anterior, então numa task que passou por
    pendente_aprovacao (em_andamento -> pendente_aprovacao -> concluida) ele
    contaria apenas a espera pela aprovação do gerente — cycle-time
    artificialmente baixo justo nas tasks com mais cerimônia. Diferença de
    timestamps é robusta a quantas idas e vindas a task tenha tido.

    Task puxada via /puxar não grava transição -> em_andamento (é estrutural);
    aí o início é `pull_em`, e também quando ele é posterior à transição. Sem nenhum dos dois, volta ao comportamento
    antigo em vez de sumir com a task do relatório.
    """
    concluida = _ultima_transicao_para(client, task_id, "concluida")
    if not concluida:
        return None

    em_andamento = _ultima_transicao_para(client, task_id, "em_andamento")
    ts_fim = _parse_ts(concluida.get("timestamp"))
    ts_transicao = _parse_ts(em_andamento.get("timestamp")) if em_andamento else None
    ts_pull = _parse_ts(pull_em)
    # Puxar (de novo) depois da transição antiga reinicia o trabalho: o tempo na
    # fila não é cycle time. /puxar não grava transição, por isso o pull_em manda.
    if ts_pull and (ts_transicao is None or ts_pull > ts_transicao):
        ts_inicio = ts_pull
    else:
        ts_inicio = ts_transicao
    if ts_inicio and ts_fim and ts_fim >= ts_inicio:
        return int((ts_fim - ts_inicio).total_seconds())

    return concluida.get("duracao_fase_anterior_segundos")


def _percentiles(cycle_times_horas: list[float]) -> dict:
    """p50/p85 (em horas) via statistics.quantiles; lida com 0/1 pontos de dados."""
    if len(cycle_times_horas) < 2:
        return {
            "p50_horas": cycle_times_horas[0] if cycle_times_horas else None,
            "p85_horas": cycle_times_horas[0] if cycle_times_horas else None,
        }
    q = statistics.quantiles(cycle_times_horas, n=100, method="inclusive")
    return {"p50_horas": round(q[49], 1), "p85_horas": round(q[84], 1)}


@router.get("/{project_id}/spi", dependencies=[Depends(require_project_access)])
def get_spi(project_id: str):
    """SPI por sprint: realizado (tasks concluídas, sem extras) ÷ previsto (foto do início + o que surgiu).
    Sprint com avaliação confirmada mostra o retrato do fechamento; as demais, o valor ao vivo."""
    client = get_client()
    proj = client.table("projects").select("id").eq("id", project_id).execute()
    if not proj.data:
        raise HTTPException(status_code=404, detail="Project not found")

    # "*": as colunas do retrato só existem depois da migração v24.
    sprints = client.table("sprints").select("*").eq("project_id", project_id).order("numero").execute().data or []

    result = []
    for s in sprints:
        fechada = bool(s.get("avaliacao_completa_em"))
        retrato = fechada and s.get("pontos_previstos_fechamento") is not None
        if retrato:
            v = {"pontos_previstos": s["pontos_previstos_fechamento"], "pontos_realizados": s["pontos_realizados_fechamento"],
                 "spi": float(s["spi_fechamento"]) if s.get("spi_fechamento") is not None else None}
        else:
            v = spi_da_sprint(client, s["id"])
        result.append({
            "sprint_numero": s["numero"],
            "pontos_previstos": v["pontos_previstos"] or None,
            "pontos_realizados": v["pontos_realizados"],
            "spi": v["spi"],
            "fechada": fechada,
            "retrato": retrato,
        })
    return result


@router.get("/{project_id}/throughput", dependencies=[Depends(require_project_access)])
def get_throughput(project_id: str):
    """Tasks concluídas e pontos realizados por sprint."""
    client = get_client()
    proj = client.table("projects").select("id").eq("id", project_id).execute()
    if not proj.data:
        raise HTTPException(status_code=404, detail="Project not found")

    sprints = (
        client.table("sprints")
        .select("id, numero")
        .eq("project_id", project_id)
        .order("numero")
        .execute()
        .data or []
    )

    result = []
    for s in sprints:
        tasks_resp = (
            client.table("tasks")
            .select("pontos, coluna_kanban")
            .eq("sprint_id", s["id"])
            .execute()
        )
        tasks = tasks_resp.data or []
        concluidas = [t for t in tasks if t["coluna_kanban"] == "concluida"]
        result.append({
            "sprint_numero": s["numero"],
            "tasks_total": len(tasks),
            "tasks_concluidas": len(concluidas),
            "pontos_concluidos": sum(t["pontos"] for t in concluidas),
        })
    return result


@router.get("/{project_id}/cycle-time", dependencies=[Depends(require_project_access)])
def get_cycle_time(
    project_id: str,
    sprint_numero: Optional[int] = Query(default=None),
):
    """
    Cycle-time por task: tempo (em horas) entre entrada em em_andamento e saída para concluida.
    Usa task_transicoes (campo=coluna_kanban): diferença entre o timestamp da
    transição → concluida e o da transição → em_andamento, então uma parada em
    pendente_aprovacao no meio não encolhe o número (ver _cycle_time_segundos).
    """
    client = get_client()
    proj = client.table("projects").select("id").eq("id", project_id).execute()
    if not proj.data:
        raise HTTPException(status_code=404, detail="Project not found")

    tasks_query = (
        client.table("tasks")
        .select("id, titulo, sprint_id, operacional_id, coluna_kanban, pull_em")
        .eq("project_id", project_id)
        .eq("coluna_kanban", "concluida")
    )

    if sprint_numero is not None:
        sprint_resp = (
            client.table("sprints")
            .select("id")
            .eq("project_id", project_id)
            .eq("numero", sprint_numero)
            .execute()
        )
        if not sprint_resp.data:
            return []
        tasks_query = tasks_query.eq("sprint_id", sprint_resp.data[0]["id"])

    tasks = tasks_query.execute().data or []

    operacionais_map: dict = {}
    sprints_map: dict = {}

    result = []
    for task in tasks:
        # Tempo de em_andamento até concluida (robusto ao pulo por
        # pendente_aprovacao — ver _cycle_time_segundos).
        duracao_s = _cycle_time_segundos(client, task["id"], task.get("pull_em"))
        if not duracao_s:
            continue

        # Sprint numero
        sprint_id = task.get("sprint_id")
        sprint_num = None
        if sprint_id:
            if sprint_id not in sprints_map:
                sr = client.table("sprints").select("numero").eq("id", sprint_id).execute()
                sprints_map[sprint_id] = sr.data[0]["numero"] if sr.data else None
            sprint_num = sprints_map[sprint_id]

        # Operacional nome
        op_id = task.get("operacional_id")
        op_nome = None
        if op_id:
            if op_id not in operacionais_map:
                or_ = client.table("operacionais").select("nome").eq("id", op_id).execute()
                operacionais_map[op_id] = or_.data[0]["nome"] if or_.data else None
            op_nome = operacionais_map[op_id]

        result.append({
            "task_titulo": task["titulo"],
            "sprint_numero": sprint_num,
            "cycle_time_horas": round(duracao_s / 3600, 1),
            "operacional_nome": op_nome,
        })

    result.sort(key=lambda x: (x["sprint_numero"] or 0, x["cycle_time_horas"]))
    return result


@router.get("/{project_id}/cfd", dependencies=[Depends(require_project_access)])
def get_cfd(project_id: str):
    """
    Flow snapshot por sprint: total de tasks em cada coluna.
    Retorna dados para gráfico de área empilhado.
    """
    client = get_client()
    proj = client.table("projects").select("id").eq("id", project_id).execute()
    if not proj.data:
        raise HTTPException(status_code=404, detail="Project not found")

    sprints = (
        client.table("sprints")
        .select("id, numero")
        .eq("project_id", project_id)
        .order("numero")
        .execute()
        .data or []
    )

    result = []
    for s in sprints:
        tasks = (
            client.table("tasks")
            .select("coluna_kanban")
            .eq("sprint_id", s["id"])
            .execute()
            .data or []
        )
        planejado = sum(1 for t in tasks if t["coluna_kanban"] == "planejado")
        em_andamento = sum(1 for t in tasks if t["coluna_kanban"] == "em_andamento")
        pendente_aprovacao = sum(1 for t in tasks if t["coluna_kanban"] == "pendente_aprovacao")
        concluida = sum(1 for t in tasks if t["coluna_kanban"] == "concluida")
        if tasks:
            result.append({
                "sprint_numero": s["numero"],
                "planejado": planejado,
                "em_andamento": em_andamento,
                "pendente_aprovacao": pendente_aprovacao,
                "concluida": concluida,
            })
    return result


@router.get("/{project_id}/performance-operacional", dependencies=[Depends(require_project_access)])
def get_performance_operacional(project_id: str, sprint_numero: int | None = None):
    """
    Performance por operacional (MET-01 + MET-06): pontos_atribuidos, pontos_realizados,
    tasks_concluidas e um SPI interino (estimado) por operacional.

    O "spi" aqui é um proxy interino recomputado ao vivo a partir da soma de todos os
    pontos já atribuídos ao operacional (qualquer coluna) — NÃO é um baseline travado.
    O baseline formal por operacional é responsabilidade da Phase 18 / SCORE-03.

    Com `sprint_numero`, só as tasks daquela sprint; sem ele, todas as do projeto.
    Traz também a contagem de tasks (atribuídas e concluídas), não só os pontos.
    """
    client = get_client()
    proj = client.table("projects").select("id").eq("id", project_id).execute()
    if not proj.data:
        raise HTTPException(status_code=404, detail="Project not found")

    operacionais_raw = (
        client.table("operacionais")
        .select("id, nome, ativo")
        .eq("project_id", project_id)
        .execute()
        .data or []
    )
    operacionais = [o for o in operacionais_raw if o.get("ativo", True)]
    q = client.table("tasks").select("operacional_id, pontos, coluna_kanban").eq("project_id", project_id)
    if sprint_numero is not None:
        sprint = (
            client.table("sprints").select("id").eq("project_id", project_id).eq("numero", sprint_numero).execute().data or []
        )
        if not sprint:
            raise HTTPException(status_code=404, detail="Sprint not found")
        q = q.eq("sprint_id", sprint[0]["id"])
    tasks = q.execute().data or []

    vazio = {"pontos_atribuidos": 0, "pontos_realizados": 0, "tasks_atribuidas": 0, "tasks_concluidas": 0}
    by_op: dict = {}
    for t in tasks:
        op_id = t.get("operacional_id")
        if not op_id:
            continue
        bucket = by_op.setdefault(op_id, dict(vazio))
        bucket["pontos_atribuidos"] += t["pontos"]
        bucket["tasks_atribuidas"] += 1
        if t["coluna_kanban"] == "concluida":
            bucket["pontos_realizados"] += t["pontos"]
            bucket["tasks_concluidas"] += 1

    result = []
    for op in operacionais:
        b = by_op.get(op["id"], vazio)
        spi = round(b["pontos_realizados"] / b["pontos_atribuidos"], 3) if b["pontos_atribuidos"] > 0 else None
        result.append({
            "operacional_id": op["id"],
            "operacional_nome": op["nome"],
            **b,
            "spi": spi,
        })
    return result


@router.get("/{project_id}/cycle-time/stats", dependencies=[Depends(require_project_access)])
def get_cycle_time_stats(project_id: str):
    """
    Estatísticas agregadas de cycle-time (MET-02): p50_horas e p85_horas via
    statistics.quantiles. Mesma régua do histograma (/cycle-time, via
    _cycle_time_segundos) — antes usava só `duracao_fase_anterior_segundos` da
    transição -> concluida, que numa task com aprovação mede só a espera pelo
    gerente, e o p50 do card não batia com o histograma ao lado.
    """
    client = get_client()
    proj = client.table("projects").select("id").eq("id", project_id).execute()
    if not proj.data:
        raise HTTPException(status_code=404, detail="Project not found")

    tasks = (
        client.table("tasks")
        .select("id, sprint_id, operacional_id, coluna_kanban, pull_em")
        .eq("project_id", project_id)
        .eq("coluna_kanban", "concluida")
        .execute()
        .data or []
    )

    cycle_times_horas: list[float] = []
    for task in tasks:
        duracao_s = _cycle_time_segundos(client, task["id"], task.get("pull_em"))
        if not duracao_s:
            continue
        cycle_times_horas.append(round(duracao_s / 3600, 1))

    return _percentiles(cycle_times_horas)
