from datetime import date, datetime, timezone
from statistics import mean, quantiles

from fastapi import APIRouter, Depends, HTTPException

from services.auth import require_project_access

from services.paralelo import em_paralelo
from services.supabase_client import get_client
from core.observability import registrar_falha_interna
from services.supabase_paginacao import ler_tudo

router = APIRouter(prefix="/projects", tags=["painel"])


def _parse_date(val) -> date | None:
    if val is None:
        return None
    if isinstance(val, date):
        return val
    try:
        return date.fromisoformat(str(val)[:10])
    except Exception:
        return None


def _parse_dt(val) -> datetime | None:
    if val is None:
        return None
    if isinstance(val, datetime):
        return val.replace(tzinfo=timezone.utc) if val.tzinfo is None else val
    try:
        dt = datetime.fromisoformat(str(val).replace("Z", "+00:00"))
        return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt
    except Exception:
        return None


def _sprint_alvo(f: dict) -> int | None:
    a = str(f.get("sprint_alvo") or "").strip()
    return int(a) if a.isdigit() and int(a) >= 1 else None


def _entregue(f: dict) -> bool:
    return f.get("status") == "concluida" and bool(f.get("aprovada_em"))


def calcular_ritmo(funcs: list[dict], sprints: list[dict]) -> dict | None:
    """No ritmo do combinado (para o cliente): das funcionalidades cuja sprint alvo já passou
    (anterior à sprint atual = maior iniciada), a fração entregue. De 0 a 1; não reinicia a
    cada sprint, porque a sprint em andamento só é cobrada quando a próxima começar.
    None quando não há plano (nenhuma sprint iniciada ou escopo sem sprint alvo)."""
    iniciadas = [s["numero"] for s in sprints if s.get("iniciada") is not False]
    com_alvo = [f for f in funcs if _sprint_alvo(f) is not None]
    if not iniciadas or not com_alvo:
        return None
    atual = max(iniciadas)
    previstas = [f for f in com_alvo if _sprint_alvo(f) < atual]
    entregues = sum(1 for f in previstas if _entregue(f))
    return {
        "indice": round(entregues / len(previstas), 3) if previstas else None,
        "previstas": len(previstas),
        "entregues": entregues,
        "adiantadas": sum(1 for f in com_alvo if _sprint_alvo(f) >= atual and _entregue(f)),
        "sprint_atual": atual,
    }


def calcular_bloco_a(proj: dict, funcs: list[dict], sprints: list[dict] | None = None) -> dict:
    data_inicio = _parse_date(proj.get("data_inicio"))
    data_fim = _parse_date(proj.get("data_fim_contratada"))
    ritmo = calcular_ritmo(funcs, sprints) if sprints is not None else None

    if data_inicio is None or data_fim is None:
        return {"sem_dados": True, "ritmo": ritmo}

    hoje = date.today()
    total_dias = (data_fim - data_inicio).days
    pct_prazo = 0.0
    if total_dias > 0:
        dias_consumidos = max((hoje - data_inicio).days, 0)
        pct_prazo = round(min(dias_consumidos / total_dias * 100, 100.0), 1)

    total_funcs = len(funcs)
    concluidas = sum(1 for f in funcs if _entregue(f))

    pct_escopo = round(concluidas / total_funcs * 100, 1) if total_funcs > 0 else 0.0

    tolerancia = proj.get("tolerancia_desvio_pontos") or 0
    if ritmo is not None and total_funcs > 0:
        # Com plano por sprint, o atraso é a fatia do escopo vencida e não entregue (não a linha reta do prazo).
        desvio = round((ritmo["previstas"] - ritmo["entregues"]) / total_funcs * 100, 1)
    else:
        desvio = pct_prazo - pct_escopo
    desvio_detectado = desvio > tolerancia

    return {
        "sem_dados": False,
        "pct_prazo_consumido": pct_prazo,
        "pct_escopo_concluido": pct_escopo,
        "desvio_detectado": desvio_detectado,
        "desvio_pontos": round(desvio, 1),
        "ritmo": ritmo,
    }


def ultimo_movimento_das_tasks(client, func_ids: list[str], lote: int = 50) -> dict[str, datetime]:
    """Última transição de task (qualquer campo) por funcionalidade, lida em lote, sem N+1."""
    task_func: dict[str, str] = {}
    for i in range(0, len(func_ids), lote):
        parte = func_ids[i:i + lote]
        rows = ler_tudo(lambda: client.table("tasks").select("id, funcionalidade_id").in_("funcionalidade_id", parte).order("id"))
        task_func.update({r["id"]: r["funcionalidade_id"] for r in rows})
    ids = sorted(task_func)
    ultimo: dict[str, datetime] = {}
    for i in range(0, len(ids), lote):
        parte = ids[i:i + lote]
        rows = ler_tudo(lambda: client.table("task_transicoes").select("task_id, timestamp").in_("task_id", parte).order("id"))
        for r in rows:
            ts = _parse_dt(r.get("timestamp"))
            fid = task_func.get(r.get("task_id"))
            if ts is not None and fid and (fid not in ultimo or ts > ultimo[fid]):
                ultimo[fid] = ts
    return ultimo


def entrada_na_sprint_das_funcionalidades(client, func_ids: list[str], lote: int = 50) -> dict[str, datetime]:
    """Quando cada funcionalidade entrou na sprint mais recente (sprint_funcionalidades.created_at)."""
    entrada: dict[str, datetime] = {}
    for i in range(0, len(func_ids), lote):
        parte = func_ids[i:i + lote]
        rows = ler_tudo(lambda: client.table("sprint_funcionalidades").select("id, funcionalidade_id, created_at").in_("funcionalidade_id", parte).order("id"))
        for r in rows:
            ts = _parse_dt(r.get("created_at"))
            fid = r.get("funcionalidade_id")
            if ts is not None and fid and (fid not in entrada or ts > entrada[fid]):
                entrada[fid] = ts
    return entrada


def calcular_bloco_b(
    funcs: list[dict],
    transicoes: list[dict],
    revisao_recente: dict | None = None,
    ultimo_movimento_task: dict[str, datetime] | None = None,
    entrada_na_sprint: dict[str, datetime] | None = None,
) -> dict:
    ultimo_movimento_task = ultimo_movimento_task or {}
    entrada_na_sprint = entrada_na_sprint or {}
    hoje = datetime.now(timezone.utc)

    ultima_transicao_status: dict[str, datetime] = {}

    for t in transicoes:
        fid = t.get("funcionalidade_id")
        if not fid:
            continue
        campo = t.get("campo")
        ts = _parse_dt(t.get("timestamp"))
        if ts is None:
            continue

        if campo == "status":
            ultima_transicao_status[fid] = ts

    travadas = []

    for f in funcs:
        fid = f.get("id")
        status = f.get("status")
        titulo = f.get("titulo", "")

        if status == "em_andamento":
            # O sinal de vida mais recente: task mexida, mudança de status ou entrada numa sprint.
            sinais = [ultimo_movimento_task.get(fid), ultima_transicao_status.get(fid), entrada_na_sprint.get(fid)]
            ref_ts = max((x for x in sinais if x is not None), default=None)
            if ref_ts is None:
                created_dt = _parse_dt(f.get("created_at"))
                ref_ts = created_dt if created_dt else hoje
            dias = (hoje - ref_ts).days
            if dias > 7:
                travadas.append({"id": fid, "titulo": titulo, "dias": dias})

    if revisao_recente:
        achados_raw: list[dict] = revisao_recente.get("achados") or []
        achados_criticos = [
            a for a in achados_raw
            if a.get("severidade") in ("CRITICA", "ALTA") and a.get("confianca") == "ALTA"
        ]
        relatorio_gerente = revisao_recente.get("relatorio_gerente")
        relatorio_tecnico = revisao_recente.get("relatorio_tecnico")
        data_revisao = revisao_recente.get("data_revisao")
    else:
        achados_criticos = []
        relatorio_gerente = None
        relatorio_tecnico = None
        data_revisao = None

    return {
        "travadas": travadas,
        "achados_criticos": achados_criticos,
        "relatorio_gerente": relatorio_gerente,
        "relatorio_tecnico": relatorio_tecnico,
        "data_revisao": data_revisao,
    }


def calcular_bloco_c(funcs: list[dict], transicoes: list[dict]) -> dict:
    trans_by_func: dict[str, list[dict]] = {}
    for t in transicoes:
        fid = t.get("funcionalidade_id")
        if fid:
            trans_by_func.setdefault(fid, []).append(t)

    cycle_times: list[float] = []
    for f in funcs:
        if f.get("status") != "concluida":
            continue
        fid = f.get("id")
        ts_list = trans_by_func.get(fid, [])

        ts_inicio = None
        ts_fim = None
        for t in ts_list:
            if t.get("campo") == "status" and t.get("para") == "em_andamento" and ts_inicio is None:
                ts_inicio = _parse_dt(t.get("timestamp"))
            if t.get("campo") == "status" and t.get("para") == "concluida":
                ts_fim = _parse_dt(t.get("timestamp"))

        if ts_inicio and ts_fim and ts_fim > ts_inicio:
            ct = (ts_fim - ts_inicio).total_seconds() / 86400
            cycle_times.append(ct)

    wip = sum(1 for f in funcs if f.get("status") in ("em_andamento", "em_ajuste"))

    now = datetime.now(timezone.utc)
    created_dates = [_parse_dt(f.get("created_at")) for f in funcs if f.get("created_at")]
    created_dates = [d for d in created_dates if d is not None]
    if created_dates:
        earliest = min(created_dates)
        weeks = max((now - earliest).days / 7, 1)
    else:
        weeks = 1

    # Toda funcionalidade concluída conta no throughput, mesmo sem a transição
    # de início registrada (fechada direto pela tela de status pós-review);
    # o cycle time continua só com quem tem o intervalo completo.
    total_concluidas = sum(1 for f in funcs if f.get("status") == "concluida")
    throughput = round(total_concluidas / weeks, 2) if weeks > 0 else 0.0

    p50 = None
    p85 = None
    if len(cycle_times) >= 2:
        p50 = round(quantiles(cycle_times, n=100)[49], 1)
        p85 = round(quantiles(cycle_times, n=100)[84], 1)
    elif len(cycle_times) == 1:
        p50 = round(cycle_times[0], 1)
        p85 = round(cycle_times[0], 1)

    return {
        "throughput_por_semana": throughput,
        "wip": wip,
        "cycle_time_p50_dias": p50,
        "cycle_time_p85_dias": p85,
        "total_concluidas": total_concluidas,
    }


def calcular_bloco_d(funcs: list[dict], transicoes: list[dict]) -> dict:
    from collections import defaultdict

    now = datetime.now(timezone.utc)
    duracoes_por_fase: dict[str, list[float]] = defaultdict(list)
    detalhe: dict[str, dict[str, float]] = {}

    for t in transicoes:
        dur = t.get("duracao_fase_anterior_segundos")
        if dur is None:
            continue
        campo = t.get("campo")
        if campo != "status":
            continue
        fase = t.get("de")
        if not fase:
            continue
        fid = t.get("funcionalidade_id")
        dias = dur / 86400
        duracoes_por_fase[fase].append(dias)
        if fid:
            if fid not in detalhe:
                detalhe[fid] = {}
            detalhe[fid][fase] = detalhe[fid].get(fase, 0) + dias

    fases_resumo = {}
    for fase, vals in duracoes_por_fase.items():
        media = round(mean(vals), 1)
        p85_val = None
        if len(vals) >= 2:
            p85_val = round(quantiles(vals, n=100)[84], 1)
        elif len(vals) == 1:
            p85_val = round(vals[0], 1)
        fases_resumo[fase] = {
            "media_dias": media,
            "p85_dias": p85_val,
            "amostras": len(vals),
        }

    trans_by_func: dict[str, list[dict]] = {}
    for t in transicoes:
        fid = t.get("funcionalidade_id")
        if fid:
            trans_by_func.setdefault(fid, []).append(t)

    eficiencias = []
    for f in funcs:
        fid = f.get("id")
        ts_list = trans_by_func.get(fid, [])

        tempo_andamento = 0.0
        tempo_total = 0.0
        for t in ts_list:
            dur = t.get("duracao_fase_anterior_segundos")
            if dur is None:
                continue
            if t.get("campo") == "status":
                tempo_total += dur / 86400
                if t.get("de") == "em_andamento":
                    tempo_andamento += dur / 86400

        if tempo_total <= 0:
            created = _parse_dt(f.get("created_at"))
            if created:
                tempo_total = (now - created).total_seconds() / 86400

        if tempo_total > 0:
            eficiencias.append(tempo_andamento / tempo_total * 100)

    eficiencia_media = round(mean(eficiencias), 1) if eficiencias else None

    func_map = {f["id"]: f for f in funcs if f.get("id")}
    detalhe_list = []
    for fid, tempos in detalhe.items():
        if fid in func_map:
            detalhe_list.append({
                "id": fid,
                "titulo": func_map[fid].get("titulo", ""),
                "tempos_por_fase": {k: round(v, 2) for k, v in tempos.items()},
            })

    return {
        "fases_resumo": fases_resumo,
        "eficiencia_fluxo_pct": eficiencia_media,
        "detalhe_por_funcionalidade": detalhe_list,
    }


@router.get("/{project_id}/painel", dependencies=[Depends(require_project_access)])
def get_painel(project_id: str):
    step = "init"
    try:
        client = get_client()

        step = "consultas"
        # Projeto, funcionalidades e última revisão não dependem entre si.
        proj_result, func_result, revisao_resp, sprints_resp = em_paralelo(
            lambda: client.table("projects").select("*").eq("id", project_id).single().execute(),
            lambda: client.table("funcionalidades").select("*").eq("project_id", project_id).execute(),
            lambda: (
                client.table("revisoes_diarias")
                .select("achados, relatorio_gerente, relatorio_tecnico, data_revisao")
                .eq("project_id", project_id)
                .order("created_at", desc=True)
                .limit(1)
                .execute()
            ),
            lambda: client.table("sprints").select("numero, iniciada").eq("project_id", project_id).execute(),
        )
        if not proj_result.data:
            raise HTTPException(status_code=404, detail="Projeto não encontrado")
        proj = proj_result.data
        func_list: list[dict] = func_result.data or []
        revisao_recente = revisao_resp.data[0] if revisao_resp.data else None

        trans_list: list[dict] = []
        ultimo_movimento: dict[str, datetime] = {}
        entrada_sprint: dict[str, datetime] = {}
        if func_list:
            step = "transicoes_status"
            func_ids = [f["id"] for f in func_list]
            # Dependem das funcionalidades, mas não uma da outra.
            trans_result, ultimo_movimento, entrada_sprint = em_paralelo(
                lambda: (
                    client.table("transicoes_status")
                    .select("*")
                    .in_("funcionalidade_id", func_ids)
                    .order("timestamp", desc=False)
                    .execute()
                ),
                lambda: ultimo_movimento_das_tasks(client, func_ids),
                lambda: entrada_na_sprint_das_funcionalidades(client, func_ids),
            )
            trans_list = trans_result.data or []

        step = "calc"
        bloco_a = calcular_bloco_a(proj, func_list, sprints_resp.data or [])
        bloco_b = calcular_bloco_b(func_list, trans_list, revisao_recente, ultimo_movimento, entrada_sprint)
        bloco_c = calcular_bloco_c(func_list, trans_list)
        bloco_d = calcular_bloco_d(func_list, trans_list)

        return {
            "bloco_a": bloco_a,
            "bloco_b": bloco_b,
            "bloco_c": bloco_c,
            "bloco_d": bloco_d,
        }
    except HTTPException:
        raise
    except Exception as e:
        # O traceback com step/nome de tabela ia inteiro para o navegador;
        # agora fica só no log, correlacionado pelo request id da resposta.
        registrar_falha_interna(f"painel.{step}", e)
        raise HTTPException(status_code=500, detail="Não foi possível montar o painel")
