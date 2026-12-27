import logging
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from models.schemas import (
    OpiniaoNivelRequest,
    ReclassificarResponse,
    RejeitarTaskRequest,
    NivelGerenteRequest,
    RevisaoNivelRequest,
    TaskCreate,
    TaskUpdate,
    TaskResponse,
    TaskReordenarItem,
    TaskTransicaoResponse,
    TaskSugestaoResponse,
    TaskSugestaoResolve,
    _COLUNAS_VALIDAS,
)
from services import classificador_ciclo as ciclo
from services.task_anexos import remover_todos as remover_todos_anexos
from services.acesso import GESTAO, emails_da_gerencia, exigir_acesso, exigir_acesso_por
from services.auth import (
    get_current_pessoa,
    nivel as nivel_do_cargo,
    require_not_operacional,
    require_project_access,
    require_role,
)
from services.frente import atualizar_frente_da_task
from services.email_service import (
    email_task_atribuida,
    email_tasks_atribuidas_lote,
    email_task_concluida,
    email_task_pendente_aprovacao,
    email_task_rejeitada,
    send_email,
)
from services.supabase_client import get_client
from services.wip_check import check_wip
from services.previsto_sprint import marcas_ao_entrar_na_sprint
from services.regua import ajuste_pontos_reabertura
from services.classificador_aprendizado import registrar_conclusao, registrar_opiniao_operacional
from services.classificador_regua import texto_da_task
from services.supabase_paginacao import ler_tudo
from services.status_funcionalidade import sincronizar_status
from services.task_events import on_task_transition
from services.spi_health import auto_update_sprint_health
from services.pontuacao import rotear_evento_pos_fechamento, pontos_travamento_ativo

_LOG = logging.getLogger("docudata.tasks")

router = APIRouter(prefix="/tasks", tags=["tasks"])

_CAMPOS_TRANSICAO = {"coluna_kanban", "operacional_id", "sprint_id", "bloqueado"}

# Operacional só executa: move a task no kanban e marca checklist. Pontos,
# sprint, responsável, título/descrição e bloqueio são decisão de gerente/líder.
_CAMPOS_BLOQUEADOS_PARA_OPERACIONAL = {
    "titulo", "descricao", "pontos", "funcionalidade_id", "sprint_id",
    "operacional_id", "ordem", "extra", "bloqueado", "motivo_bloqueio",
    "bloqueado_manual", "bloqueado_por", "bloqueado_resolvido_por",
    "bloqueio_tipo", "requer_aprovacao", "frente", "material_apoio",
}


MSG_MIGRACAO_MATERIAL = "Material de apoio indisponível: aplique a migração v17 no banco."


def _coluna_material_ausente(exc: Exception) -> bool:
    texto = str(exc)
    return "material_apoio" in texto and any(m in texto for m in ("PGRST204", "42703", "does not exist", "schema cache"))


def _sincronizar_funcionalidades(client, funcionalidade_ids, autor: Optional[str] = "sistema") -> None:
    """Recalcula o status das funcionalidades afetadas por uma escrita de task.
    Nunca altera a resposta da rota: qualquer falha só vira log."""
    for fid in dict.fromkeys(f for f in funcionalidade_ids if f):
        try:
            sincronizar_status(client, fid, autor)
        except Exception:
            _LOG.warning("Falha ao sincronizar status da funcionalidade %s", fid)


def _registrar_task_transicao(
    client,
    task_id: str,
    task_atual: dict,
    campo: str,
    novo_valor,
    autor: Optional[str],
    motivo: Optional[str],
    agora: datetime,
    bloqueio_tipo: Optional[str] = None,
) -> Optional[str]:
    anterior = (
        client.table("task_transicoes")
        .select("timestamp")
        .eq("task_id", task_id)
        .eq("campo", campo)
        .order("timestamp", desc=True)
        .limit(1)
        .execute()
    )
    if anterior.data:
        ts_anterior = datetime.fromisoformat(anterior.data[0]["timestamp"]).replace(tzinfo=timezone.utc)
    elif task_atual.get("pull_em"):
        # Task puxada via /puxar nunca ganhou uma task_transicoes anterior
        # (puxar_task é estrutural, não passa por aqui — ver comentário acima
        # de puxar_task/devolver_task). Sem isso, a primeira transição
        # registrada por patch_task (ex.: -> concluida) ancoraria em
        # created_at e a duração absorveria todo o tempo de espera na fila,
        # não só o tempo de trabalho após o pull.
        ts_anterior = datetime.fromisoformat(task_atual["pull_em"]).replace(tzinfo=timezone.utc)
    else:
        ts_anterior = datetime.fromisoformat(task_atual["created_at"]).replace(tzinfo=timezone.utc)

    duracao = int((agora - ts_anterior).total_seconds())
    linha = {
        "task_id": task_id,
        "campo": campo,
        "de": str(task_atual.get(campo)) if task_atual.get(campo) is not None else None,
        "para": str(novo_valor) if novo_valor is not None else None,
        "autor": autor,
        "timestamp": agora.isoformat(),
        "motivo": motivo,
        "duracao_fase_anterior_segundos": duracao,
        "operacional_id": task_atual.get("operacional_id"),
    }
    if bloqueio_tipo is not None:  # só envia a coluna quando há valor (tolera deploy antes da migração)
        linha["bloqueio_tipo"] = bloqueio_tipo
    resp = client.table("task_transicoes").insert(linha).execute()
    return resp.data[0]["id"] if resp.data else None


def _avisar_operacional_atribuicao(client, task: dict) -> None:
    """Best-effort: notifica por e-mail o operacional designado para a task.
    A atribuição vale mesmo que o e-mail falhe — o nome já aparece no card do Kanban."""
    try:
        operacional_id = task.get("operacional_id")
        if not operacional_id:
            return
        op = client.table("operacionais").select("nome, email").eq("id", operacional_id).execute().data
        if not op or not op[0].get("email"):
            return
        operacional_nome = op[0]["nome"]
        operacional_email = op[0]["email"]

        proj = client.table("projects").select("name").eq("id", task["project_id"]).execute().data
        projeto_nome = proj[0]["name"] if proj else "projeto"

        sprint_numero = None
        sprint_id = task.get("sprint_id")
        if sprint_id:
            sp = client.table("sprints").select("numero").eq("id", sprint_id).execute().data
            sprint_numero = sp[0]["numero"] if sp else None

        subject, html = email_task_atribuida(projeto_nome, operacional_nome, task["titulo"], sprint_numero)
        send_email(operacional_email, subject, html)
    except Exception as exc:
        _LOG.warning("notificacao_atribuicao_falhou exc=%s", type(exc).__name__)


class AvisoAtribuicoesLote(BaseModel):
    project_id: str
    task_ids: list[str] = Field(..., min_length=1, max_length=500)


@router.post("/avisar-atribuicoes")
def avisar_atribuicoes_em_lote(data: AvisoAtribuicoesLote, pessoa: dict = Depends(require_not_operacional)) -> dict:
    """Depois de criar várias tasks com avisar_atribuicao=false: um e-mail por pessoa,
    com a lista das tasks dela, em vez de um e-mail por task. Best-effort por pessoa."""
    client = get_client()
    exigir_acesso(client, pessoa, data.project_id)
    tasks = []
    for i in range(0, len(data.task_ids), _LOTE_IN):
        tasks += (
            client.table("tasks").select("id, titulo, operacional_id, sprint_id, project_id")
            .in_("id", data.task_ids[i:i + _LOTE_IN]).eq("project_id", data.project_id).execute().data or []
        )
    proj = client.table("projects").select("name").eq("id", data.project_id).execute().data
    projeto_nome = proj[0]["name"] if proj else "projeto"
    sprints = {
        s["id"]: s["numero"]
        for s in client.table("sprints").select("id, numero").eq("project_id", data.project_id).execute().data or []
    }
    por_op: dict[str, list[tuple[str, int | None]]] = {}
    for t in sorted(tasks, key=lambda t: (sprints.get(t.get("sprint_id")) or 0, t.get("titulo") or "")):
        if t.get("operacional_id"):
            por_op.setdefault(t["operacional_id"], []).append((t["titulo"], sprints.get(t.get("sprint_id"))))
    enviados = []
    for op_id, itens in por_op.items():
        op = client.table("operacionais").select("nome, email").eq("id", op_id).execute().data or []
        if not op or not op[0].get("email"):
            continue
        try:
            subject, html = email_tasks_atribuidas_lote(projeto_nome, op[0]["nome"], itens)
            send_email(op[0]["email"], subject, html)
            enviados.append({"nome": op[0]["nome"], "tasks": len(itens)})
        except Exception as exc:  # noqa: BLE001 — um e-mail que falha não impede os outros
            _LOG.warning("aviso_lote_falhou exc=%s", type(exc).__name__)
    return {"enviados": enviados}


_LOTE_IN = 100


def _status_classificacao_por_task(client, task_ids: list[str]) -> dict[str, tuple[str, str | None]]:
    """(status, motivo_revisao) da classificação mais recente de cada task (em lotes de 100 ids)."""
    atual: dict[str, tuple[str, str | None]] = {}
    for i in range(0, len(task_ids), _LOTE_IN):
        lote = task_ids[i:i + _LOTE_IN]
        linhas = ler_tudo(
            lambda: client.table("task_classificacoes").select("task_id, status, motivo_revisao, criado_em")
            .in_("task_id", lote).order("criado_em", desc=True).order("id")
        )
        for l in linhas:
            atual.setdefault(l["task_id"], (l["status"], l.get("motivo_revisao")))
    return atual


def _com_classificacao_status(client, tasks: list[dict]) -> list[dict]:
    atual = _status_classificacao_por_task(client, [t["id"] for t in tasks])
    saida = []
    for t in tasks:
        status, motivo = atual.get(t["id"], (None, None))
        # Em "resolvida" o motivo é a justificativa do líder, não um pendência: só expõe na revisão.
        saida.append({**t, "classificacao_status": status, "motivo_revisao": motivo if status == "em_revisao" else None})
    return saida


def _norm(texto) -> str:
    """None, "" e diferenças de espaço/quebra de linha contam como o mesmo texto."""
    return " ".join(str(texto or "").split())


def _texto_mudou(task: dict, data) -> bool:
    """Título, descrição ou texto do checklist mudaram (marcar `done` não conta)."""
    if data.titulo is not None and _norm(data.titulo) != _norm(task.get("titulo")):
        return True
    if data.descricao is not None and _norm(data.descricao) != _norm(task.get("descricao")):
        return True
    if data.checklist is not None:
        novos = [_norm(i.get("texto")) for i in data.checklist]
        antigos = [_norm(i.get("texto")) for i in (task.get("checklist") or [])]
        return novos != antigos
    return False


def _travar_e_atualizar(client, linha: dict) -> dict:
    """Trava o nível da task e devolve a linha com o `nivel_travado_em` novo."""
    ciclo.travar_nivel(client, [linha["id"]])
    fresca = client.table("tasks").select("nivel_travado_em").eq("id", linha["id"]).execute().data
    return {**linha, "nivel_travado_em": fresca[0].get("nivel_travado_em")} if fresca else linha


def _registrar_aprendizado_best_effort(client, task_id: str) -> None:
    try:
        registrar_conclusao(client, task_id)
    except Exception as exc:
        _LOG.warning("aprendizado_classificador_falhou task=%s exc=%s", task_id, type(exc).__name__)


def _avisar_gerente_task_concluida(client, task: dict) -> None:
    """Best-effort: avisa gerente/líder quando um operacional marca uma task
    como concluída. A conclusão vale mesmo que o e-mail falhe."""
    try:
        proj = client.table("projects").select("name").eq("id", task["project_id"]).execute().data
        projeto_nome = proj[0]["name"] if proj else "projeto"

        operacional_nome = "Alguém"
        op_id = task.get("operacional_id")
        if op_id:
            op = client.table("operacionais").select("nome").eq("id", op_id).execute().data
            if op:
                operacional_nome = op[0]["nome"]

        sprint_numero = None
        sprint_id = task.get("sprint_id")
        if sprint_id:
            sp = client.table("sprints").select("numero").eq("id", sprint_id).execute().data
            sprint_numero = sp[0]["numero"] if sp else None

        destinatarios = emails_da_gerencia(client, task["project_id"])
        if not destinatarios:
            return

        subject, html = email_task_concluida(projeto_nome, operacional_nome, task["titulo"], sprint_numero)
        for email in destinatarios:
            send_email(email, subject, html)
    except Exception as exc:
        print(f"[tasks] Aviso: falha ao notificar gerente sobre conclusão ({exc}) — task salva mesmo assim")


def _avisar_gerente_pendente_aprovacao(client, task: dict) -> None:
    """Best-effort: avisa gerente/líder que uma task está esperando
    aprovação. A transição vale mesmo que o e-mail falhe."""
    try:
        proj = client.table("projects").select("name").eq("id", task["project_id"]).execute().data
        projeto_nome = proj[0]["name"] if proj else "projeto"

        operacional_nome = "Alguém"
        op_id = task.get("operacional_id")
        if op_id:
            op = client.table("operacionais").select("nome").eq("id", op_id).execute().data
            if op:
                operacional_nome = op[0]["nome"]

        destinatarios = emails_da_gerencia(client, task["project_id"])
        if not destinatarios:
            return

        subject, html = email_task_pendente_aprovacao(projeto_nome, operacional_nome, task["titulo"])
        for email in destinatarios:
            send_email(email, subject, html)
    except Exception as exc:
        _LOG.warning("notificacao_pendente_aprovacao_falhou exc=%s", type(exc).__name__)


def _avisar_operacional_rejeicao(client, task: dict, motivo: str) -> None:
    """Best-effort: avisa o operacional que estava na task que ela foi
    rejeitada. A rejeição vale mesmo que o e-mail falhe."""
    try:
        operacional_id = task.get("operacional_id")
        if not operacional_id:
            return
        op = client.table("operacionais").select("nome, email").eq("id", operacional_id).execute().data
        if not op or not op[0].get("email"):
            return
        proj = client.table("projects").select("name").eq("id", task["project_id"]).execute().data
        projeto_nome = proj[0]["name"] if proj else "projeto"

        subject, html = email_task_rejeitada(projeto_nome, task["titulo"], motivo)
        send_email(op[0]["email"], subject, html)
    except Exception as exc:
        _LOG.warning("notificacao_rejeicao_falhou exc=%s", type(exc).__name__)


def _registrar_reabertura(
    client,
    task_id: str,
    transicao_id: Optional[str],
    operacional_id: Optional[str],
    motivo: Optional[str],
    agora: datetime,
) -> None:
    """Conta como reabertura (Qualidade): concluida -> em_andamento (TRANS-03) e a rejeição de Pendente de aprovação."""
    client.table("task_reaberturas").insert({
        "task_id": task_id,
        "transicao_id": transicao_id,
        "operacional_id": operacional_id,
        "motivo": motivo,
        "timestamp": agora.isoformat(),
    }).execute()


def _exigir_acesso_nao_operacional(client, pessoa: dict, project_id: str) -> None:
    """Operacional tem a própria checagem de vínculo (e mensagens) em cada rota."""
    if pessoa["cargo"] != "operacional":
        exigir_acesso(client, pessoa, project_id)


@router.post("", response_model=TaskResponse, status_code=201)
async def create_task(
    data: TaskCreate,
    background: BackgroundTasks,
    pessoa: dict = Depends(require_not_operacional),
):
    client = get_client()
    exigir_acesso(client, pessoa, data.project_id)

    check = client.table("projects").select("id, modo_trabalho").eq("id", data.project_id).execute()
    if not check.data:
        raise HTTPException(status_code=404, detail="Project not found")
    projeto_row = check.data[0]

    if data.operacional_id and projeto_row.get("modo_trabalho") == "PULL":
        raise HTTPException(
            status_code=422,
            detail="Em modo Pull, tasks não podem ter responsável definido manualmente. Use a fila de puxar.",
        )
    if not data.operacional_id and projeto_row.get("modo_trabalho") == "ATRIBUICAO":
        raise HTTPException(
            status_code=422,
            detail="Em modo Atribuição, toda task precisa de um responsável. Escolha quem vai fazer a task.",
        )

    if data.operacional_id:
        op_check = (
            client.table("operacionais")
            .select("id")
            .eq("id", data.operacional_id)
            .eq("project_id", data.project_id)
            .execute()
        )
        if not op_check.data:
            raise HTTPException(status_code=422, detail="operacional_id não pertence a este projeto")

    if data.funcionalidade_id:
        fn_check = (
            client.table("funcionalidades")
            .select("id")
            .eq("id", data.funcionalidade_id)
            .eq("project_id", data.project_id)
            .execute()
        )
        if not fn_check.data:
            raise HTTPException(status_code=422, detail="funcionalidade_id não pertence a este projeto")

    if data.sprint_id:
        sp_check = (
            client.table("sprints")
            .select("id, iniciada")
            .eq("id", data.sprint_id)
            .eq("project_id", data.project_id)
            .execute()
        )
        if not sp_check.data:
            raise HTTPException(status_code=422, detail="sprint_id não pertence a este projeto")

    # O nível vem do agente (spec A2): o `pontos` enviado pelo cliente é ignorado.
    # Um 422 com `faltando` sai aqui, antes de criar a task. Exceção: quando o
    # gerente escolhe o nível (`nivel_gerente`), o modelo nem é chamado. Operacional
    # já não chega aqui (require_not_operacional → 403).
    if data.nivel_gerente is not None:
        resultado = ciclo.resultado_manual(data.nivel_gerente)
    else:
        resultado = await ciclo.classificar_para_criacao(
            client, titulo=data.titulo, descricao=data.descricao, checklist=data.checklist,
            opiniao_gerente=data.opiniao_nivel, gerente_id=pessoa["id"],
        )

    payload: dict = {
        "project_id": data.project_id,
        "titulo": data.titulo,
        "pontos": resultado["nivel_final"],
        "coluna_kanban": data.coluna_kanban,
        "ordem": data.ordem,
        "checklist": data.checklist or [],
        "extra": data.extra,
        # requer_aprovacao é bool com default (nunca None), então entra direto
        # no payload — se dependesse do loop de Optional abaixo, `False` seria
        # indistinguível de "não enviado" e a flag nunca chegaria ao banco.
        "requer_aprovacao": data.requer_aprovacao,
    }
    for field in ("funcionalidade_id", "sprint_id", "operacional_id", "descricao"):
        val = getattr(data, field, None)
        if val is not None:
            payload[field] = val
    if (data.material_apoio or "").strip():
        payload["material_apoio"] = data.material_apoio.strip()

    # ALERT-01/ALERT-04: o relógio de travamento automático conta desde que a
    # task esteja ativa (planejado ou em_andamento) E a sprint dela já tenha
    # começado (sprints.iniciada) — task de sprint futura não deve contar tempo
    # parado antes da hora (evita alerta em massa quando a sprint finalmente
    # inicia; nesse momento iniciar_sprint_e_ancorar_tasks ancora essas tasks).
    sprint_iniciada = bool(data.sprint_id and sp_check.data and sp_check.data[0].get("iniciada"))
    if payload.get("coluna_kanban") != "concluida" and sprint_iniciada:
        payload["entrou_em_andamento_em"] = datetime.now(timezone.utc).isoformat()

    if data.sprint_id:
        payload.update(marcas_ao_entrar_na_sprint(sprint_iniciada, data.extra))

    try:
        resp = client.table("tasks").insert(payload).execute()
    except Exception as exc:
        if "material_apoio" in payload and _coluna_material_ausente(exc):
            raise HTTPException(status_code=503, detail=MSG_MIGRACAO_MATERIAL)
        raise
    if not resp.data:
        raise HTTPException(status_code=500, detail="Failed to create task")

    criada = resp.data[0]
    try:
        ciclo.gravar_classificacao(
            client, criada["id"], resultado, tipo="criacao", criado_por=pessoa["id"],
            texto=texto_da_task(data.titulo, data.descricao, data.checklist),
        )
    except Exception:
        if data.nivel_gerente is None:
            raise
        # Caminho manual: o CHECK de status pode ainda não aceitar 'manual'
        # (migração v12 pendente). Não deixa task órfã sem classificação.
        _LOG.error("falha ao gravar a classificação manual da task %s", criada["id"], exc_info=True)
        client.table("tasks").delete().eq("id", criada["id"]).execute()
        raise HTTPException(
            status_code=503,
            detail="Nível do gerente indisponível: aplique a migração v12.",
        )
    if (sprint_iniciada and payload.get("coluna_kanban") != "concluida") or payload.get("coluna_kanban") == "em_andamento":
        criada = _travar_e_atualizar(client, criada)

    _sincronizar_funcionalidades(client, [data.funcionalidade_id], pessoa.get("email"))

    if payload.get("operacional_id") and data.avisar_atribuicao:
        _avisar_operacional_atribuicao(client, criada)

    background.add_task(atualizar_frente_da_task, criada["id"])

    return {
        **criada,
        "classificacao_status": resultado["status"],
        "justificativa_nivel": resultado.get("justificativa_geral"),
    }


@router.get("", response_model=list[TaskResponse], dependencies=[Depends(require_project_access)])
def list_tasks(
    project_id: str = Query(...),
    sprint_id: Optional[str] = Query(default=None),
    operacional_id: Optional[str] = Query(default=None),
    coluna: Optional[str] = Query(default=None),
    funcionalidade_id: Optional[str] = Query(default=None),
):
    client = get_client()
    query = (
        client.table("tasks")
        .select("*")
        .eq("project_id", project_id)
        .order("coluna_kanban", desc=False)
        .order("ordem", desc=False)
    )
    if sprint_id is not None:
        query = query.eq("sprint_id", sprint_id)
    if operacional_id is not None:
        query = query.eq("operacional_id", operacional_id)
    if coluna is not None:
        query = query.eq("coluna_kanban", coluna)
    if funcionalidade_id is not None:
        query = query.eq("funcionalidade_id", funcionalidade_id)

    return _com_classificacao_status(client, query.execute().data or [])


# ── Sugestões — rotas fixas antes de /{task_id} para evitar captura pelo path param ──

@router.get("/sugestoes", response_model=list[TaskSugestaoResponse])
def list_task_sugestoes(project_id: str = Query(...), pessoa: dict = Depends(get_current_pessoa)):
    client = get_client()
    exigir_acesso(client, pessoa, project_id)
    resp = (
        client.table("task_sugestoes")
        .select("*, tasks(titulo, project_id, coluna_kanban)")
        .is_("aceita", "null")
        .execute()
    )
    rows = resp.data or []
    result = []
    for row in rows:
        task_info = row.get("tasks") or {}
        if task_info.get("project_id") != project_id:
            continue
        result.append(TaskSugestaoResponse(
            id=row["id"],
            task_id=row["task_id"],
            task_titulo=task_info.get("titulo", ""),
            acao=row["acao"],
            motivo=row.get("motivo"),
            origem_ingestion_id=row.get("origem_ingestion_id"),
            aceita=row.get("aceita"),
            criado_em=row["criado_em"],
            task_coluna_atual=task_info.get("coluna_kanban"),
        ))
    return result


@router.patch("/sugestoes/{sugestao_id}", response_model=TaskSugestaoResponse)
async def resolve_task_sugestao(sugestao_id: str, data: TaskSugestaoResolve, pessoa: dict = Depends(get_current_pessoa)):
    client = get_client()
    resp = (
        client.table("task_sugestoes")
        .select("*, tasks(titulo, project_id, coluna_kanban)")
        .eq("id", sugestao_id)
        .execute()
    )
    if not resp.data:
        raise HTTPException(status_code=404, detail="Sugestão não encontrada")
    row = resp.data[0]
    exigir_acesso_por(client, pessoa, "sugestao", sugestao_id)

    if data.aceita and row["acao"] == "mover_para_concluida":
        task_id = row["task_id"]
        # Delega ao mesmo caminho gated usado por PATCH /tasks/{id} e POST /tasks/{id}/mover
        # (DoR/DoD/WIP + gravação em task_transicoes). Se patch_task levantar HTTPException
        # (ex.: DoD com checklist incompleto), a exceção propaga e a sugestão continua não
        # resolvida — o update de "aceita" abaixo nunca acontece.
        await patch_task(task_id, TaskUpdate(coluna_kanban="concluida", autor="sugestao_ia"), pessoa=pessoa)

    updated = (
        client.table("task_sugestoes")
        .update({"aceita": data.aceita})
        .eq("id", sugestao_id)
        .select("*, tasks(titulo, project_id, coluna_kanban)")
        .execute()
    )
    row = updated.data[0]
    task_info = row.get("tasks") or {}
    return TaskSugestaoResponse(
        id=row["id"],
        task_id=row["task_id"],
        task_titulo=task_info.get("titulo", ""),
        acao=row["acao"],
        motivo=row.get("motivo"),
        origem_ingestion_id=row.get("origem_ingestion_id"),
        aceita=row.get("aceita"),
        criado_em=row["criado_em"],
        task_coluna_atual=task_info.get("coluna_kanban"),
    )


def _resolver_operacional_id_da_pessoa(client, project_id: str, pessoa_email: str) -> Optional[str]:
    """pessoa (login) e operacionais (registro por projeto) são tabelas
    diferentes, reconciliadas por e-mail — nunca pelo mesmo id (mesmo padrão
    de services/auth.py::require_project_access)."""
    resp = client.table("operacionais").select("id").eq("project_id", project_id).eq("email", pessoa_email).execute()
    return resp.data[0]["id"] if resp.data else None


# puxar_task e devolver_task deliberadamente NÃO chamam
# _registrar_transicao/on_task_transition/auto_update_sprint_health: são
# operações estruturais da fila de PULL, não movimentos de Kanban
# autorados pela pessoa — mesmo racional já documentado para a exclusão de
# RF-M3 em aplicar_migrar_modo (routers/projects.py). Consequência: o
# cycle-time em routers/metricas.py não tem task_transicoes para ancorar o
# início do trabalho dessas tasks; o fallback de duração usa pull_em (ver
# _registrar_task_transicao) para não contar o tempo de fila como trabalho.
@router.post("/{task_id}/puxar", response_model=TaskResponse)
def puxar_task(task_id: str, pessoa: dict = Depends(get_current_pessoa)):
    client = get_client()
    resp = client.table("tasks").select("*").eq("id", task_id).execute()
    if not resp.data:
        raise HTTPException(status_code=404, detail="Task not found")
    task = resp.data[0]
    _exigir_acesso_nao_operacional(client, pessoa, task["project_id"])

    if task.get("operacional_id") is not None:
        raise HTTPException(status_code=403, detail="Esta task não está disponível na fila.")

    # Só se puxa da fila (planejado). Defesa em profundidade: hoje nenhuma task
    # em pendente_aprovacao fica sem operacional_id (só /rejeitar limpa o
    # responsável, e ele já move pra planejado no mesmo update), mas sem esta
    # checagem /puxar seria mais uma saída não auditada de pendente_aprovacao —
    # mesma classe de bug fechada em /devolver logo abaixo.
    if task.get("coluna_kanban") != "planejado":
        raise HTTPException(status_code=403, detail="Esta task não está disponível na fila.")

    # Auto-atribuição só existe em modo PULL — em ATRIBUICAO, patch_task já
    # bloqueia o operacional de setar operacional_id (_CAMPOS_BLOQUEADOS_
    # PARA_OPERACIONAL); sem esta checagem, /puxar seria um desvio dessa regra.
    proj = client.table("projects").select("modo_trabalho").eq("id", task["project_id"]).execute()
    if not proj.data or proj.data[0].get("modo_trabalho") != "PULL":
        raise HTTPException(status_code=403, detail="Este projeto não está em modo Pull.")

    operacional_id = _resolver_operacional_id_da_pessoa(client, task["project_id"], pessoa["email"])
    if not operacional_id:
        raise HTTPException(status_code=403, detail="Você não está vinculado a este projeto.")

    if not task.get("sprint_id"):
        raise HTTPException(
            status_code=409,
            detail="DoR: associe a task a uma sprint antes de movê-la para Em Andamento.",
        )

    ok, motivo = check_wip(client, task["project_id"], operacional_id, "em_andamento")
    if not ok:
        raise HTTPException(status_code=409, detail=motivo)

    agora = datetime.now(timezone.utc).isoformat()
    updates = {
        "operacional_id": operacional_id,
        "coluna_kanban": "em_andamento",
        "entrou_em_andamento_em": agora,
        "pull_em": agora,
        "ordem_fila": None,
        "updated_at": agora,
    }
    result = (
        client.table("tasks")
        .update(updates)
        .eq("id", task_id)
        .is_("operacional_id", "null")
        .execute()
    )
    if not result.data:
        raise HTTPException(status_code=409, detail="Esta task já foi puxada.")

    _sincronizar_funcionalidades(client, [task.get("funcionalidade_id")], pessoa.get("email"))
    return _travar_e_atualizar(client, result.data[0])


@router.post("/{task_id}/devolver", response_model=TaskResponse)
def devolver_task(task_id: str, pessoa: dict = Depends(get_current_pessoa)):
    """D5/D6 (Entrega 3): o operacional dono da task ou gerente/líder pode
    devolver. Se a task já estava travado_automatico, registra a mesma
    penalidade que um travamento normal geraria — sem punir devolução antes
    de travar (incentivaria segurar a task)."""
    client = get_client()
    resp = client.table("tasks").select("*").eq("id", task_id).execute()
    if not resp.data:
        raise HTTPException(status_code=404, detail="Task not found")
    task = resp.data[0]
    _exigir_acesso_nao_operacional(client, pessoa, task["project_id"])

    # Pendente de aprovação só sai via /aprovar ou /rejeitar — mesmo gate que
    # patch_task aplica. Sem isto, o próprio dono da task devolvia ela pra fila
    # sem transição registrada, sem e-mail e sem motivo (e ainda podia levar a
    # penalidade de travamento do bloco abaixo), furando a regra na origem.
    if task.get("coluna_kanban") == "pendente_aprovacao":
        raise HTTPException(
            status_code=409,
            detail="Task está em Pendente de aprovação — use /aprovar ou /rejeitar.",
        )

    proj = client.table("projects").select("modo_trabalho").eq("id", task["project_id"]).execute()
    if not proj.data or proj.data[0].get("modo_trabalho") != "PULL":
        raise HTTPException(status_code=422, detail="Devolver à fila só existe em projetos em modo Pull.")
    if task.get("coluna_kanban") not in ("em_andamento", "planejado"):
        raise HTTPException(status_code=422, detail="Só dá para devolver uma task em Em andamento (ou parada em Planejado com dono).")

    if pessoa["cargo"] not in ("owner", "lider", "gerente"):
        meu_operacional_id = _resolver_operacional_id_da_pessoa(client, task["project_id"], pessoa["email"])
        if not meu_operacional_id:
            raise HTTPException(status_code=403, detail="Você não está vinculado a este projeto.")
        if meu_operacional_id != task.get("operacional_id"):
            raise HTTPException(status_code=403, detail="Só quem está com a task (ou gerente/líder) pode devolvê-la.")

    if task.get("travado_automatico"):
        pontos = pontos_travamento_ativo(client, task_id)
        # sprint_id é NOT NULL em pontuacao_eventos — uma task sem sprint não
        # tem onde atribuir o evento; pular o insert (não a devolução).
        if pontos > 0 and task.get("sprint_id"):
            # Extrato (pontuacao_eventos) é best-effort, mesmo racional de
            # services/pontuacao.py::calcular_e_travar_pontuacao: a devolução
            # em si (abaixo) não pode falhar por causa de um erro só no ledger.
            try:
                client.table("pontuacao_eventos").insert({
                    "operacional_id": task["operacional_id"],
                    "sprint_id": task.get("sprint_id"),
                    "projeto_id": task["project_id"],
                    "task_id": task_id,
                    "tipo": "devolucao_penalidade",
                    "pontos": -pontos,
                    "descricao": "Devolução após travamento automático",
                }).execute()
            except Exception:
                _LOG.warning("Falha ao registrar extrato de pontos (pontuacao_eventos) da devolução da task %s", task_id)

    # A task volta para a fila: quem concluir depois não pode herdar a penalidade
    # do dono antigo (task_travamentos.operacional_id aponta para ele). O extrato
    # acima já registrou a devolução.
    try:
        (
            client.table("task_travamentos")
            .update({"dispensado": True})
            .eq("task_id", task_id)
            .eq("dispensado", False)
            .execute()
        )
    except Exception:
        _LOG.warning("Falha ao dispensar travamentos da task %s na devolução", task_id)

    agora = datetime.now(timezone.utc).isoformat()
    fila = client.table("tasks").select("ordem_fila").eq("project_id", task["project_id"]).eq("coluna_kanban", "planejado").execute().data or []
    max_ordem = max((t.get("ordem_fila") or 0) for t in fila) if fila else 0

    updates = {
        "operacional_id": None,
        "coluna_kanban": "planejado",
        "pull_em": None,
        "entrou_em_andamento_em": None,
        "travado_automatico": False,
        "ordem_fila": max_ordem + 1,
        "updated_at": agora,
    }
    result = client.table("tasks").update(updates).eq("id", task_id).execute()
    _sincronizar_funcionalidades(client, [task.get("funcionalidade_id")], pessoa.get("email"))
    return result.data[0]


@router.post("/{task_id}/aprovar", response_model=TaskResponse)
def aprovar_task(
    task_id: str,
    autor: Optional[str] = None,
    pessoa: dict = Depends(require_not_operacional),
):
    """Só gerente/líder — aprova uma task em Pendente de aprovação, movendo
    pra Concluída. Único jeito de sair de pendente_aprovacao pra concluida
    (patch_task bloqueia a saída genérica — ver o gate em patch_task)."""
    client = get_client()
    resp = client.table("tasks").select("*").eq("id", task_id).execute()
    if not resp.data:
        raise HTTPException(status_code=404, detail="Task not found")
    task = resp.data[0]
    exigir_acesso(client, pessoa, task["project_id"])
    if task.get("coluna_kanban") != "pendente_aprovacao":
        raise HTTPException(status_code=409, detail="Task não está em Pendente de aprovação.")

    agora = datetime.now(timezone.utc)
    _registrar_task_transicao(client, task_id, task, "coluna_kanban", "concluida", autor, None, agora)

    result = client.table("tasks").update({
        "coluna_kanban": "concluida",
        "updated_at": agora.isoformat(),
    }).eq("id", task_id).execute()

    on_task_transition(client, task, "coluna_kanban", "pendente_aprovacao", "concluida")
    _sincronizar_funcionalidades(client, [task.get("funcionalidade_id")], pessoa.get("email"))
    _registrar_aprendizado_best_effort(client, task_id)
    sprint_id_atual = task.get("sprint_id")
    if sprint_id_atual:
        try:
            auto_update_sprint_health(client, sprint_id_atual)
        except Exception:
            pass  # best-effort

    return result.data[0]


@router.post("/{task_id}/rejeitar", response_model=TaskResponse)
def rejeitar_task(
    task_id: str,
    data: RejeitarTaskRequest,
    pessoa: dict = Depends(require_not_operacional),
):
    """Só gerente/líder — rejeita uma task em Pendente de aprovação, sem
    penalidade de travamento (o relógio já estava pausado desde a entrada em
    pendente_aprovacao). Em Pull, limpa o responsável e volta pra fila; em
    Atribuição, a task volta pra Em andamento com o mesmo responsável, que é
    quem tem de corrigir — antes ela ia pra fila sem dono e o gerente tinha
    de reatribuir toda vez."""
    client = get_client()
    resp = client.table("tasks").select("*").eq("id", task_id).execute()
    if not resp.data:
        raise HTTPException(status_code=404, detail="Task not found")
    task = resp.data[0]
    exigir_acesso(client, pessoa, task["project_id"])
    if task.get("coluna_kanban") != "pendente_aprovacao":
        raise HTTPException(status_code=409, detail="Task não está em Pendente de aprovação.")

    proj = client.table("projects").select("modo_trabalho").eq("id", task["project_id"]).execute()
    em_pull = bool(proj.data) and proj.data[0].get("modo_trabalho") == "PULL"
    devolve_ao_dono = not em_pull and bool(task.get("operacional_id"))
    destino = "em_andamento" if devolve_ao_dono else "planejado"

    agora = datetime.now(timezone.utc)
    transicao_id = _registrar_task_transicao(client, task_id, task, "coluna_kanban", destino, data.autor, data.motivo, agora)
    # Rejeitada pelo gerente é retrabalho de quem entregou: conta na Qualidade
    # como reabertura, igual a concluida -> em_andamento.
    _registrar_reabertura(client, task_id, transicao_id, task.get("operacional_id"), data.motivo, agora)

    if devolve_ao_dono:
        updates = {
            "coluna_kanban": "em_andamento",
            "entrou_em_andamento_em": agora.isoformat(),
            "travado_automatico": False,
            "updated_at": agora.isoformat(),
        }
    else:
        fila = client.table("tasks").select("ordem_fila").eq("project_id", task["project_id"]).eq("coluna_kanban", "planejado").execute().data or []
        max_ordem = max((t.get("ordem_fila") or 0) for t in fila) if fila else 0
        updates = {
            "operacional_id": None,
            "coluna_kanban": "planejado",
            "pull_em": None,
            "entrou_em_andamento_em": None,
            "travado_automatico": False,
            "ordem_fila": max_ordem + 1,
            "updated_at": agora.isoformat(),
        }
    updates["contador_reaberturas"] = (task.get("contador_reaberturas") or 0) + 1
    result = client.table("tasks").update(updates).eq("id", task_id).execute()

    on_task_transition(client, task, "coluna_kanban", "pendente_aprovacao", destino)
    try:
        rotear_evento_pos_fechamento(client, task, "qualidade_reaberturas")
    except Exception:
        pass  # best-effort
    _sincronizar_funcionalidades(client, [task.get("funcionalidade_id")], pessoa.get("email"))
    _avisar_operacional_rejeicao(client, task, data.motivo)

    return result.data[0]


@router.post("/{task_id}/reclassificar", response_model=ReclassificarResponse)
async def reclassificar_task(task_id: str, pessoa: dict = Depends(require_role("lider"))):
    client = get_client()
    exigir_acesso_por(client, pessoa, "task", task_id)
    resultado = await ciclo.reclassificar(client, task_id, pessoa["id"])
    return {
        "task_id": task_id,
        "nivel_final": resultado["nivel_final"],
        "status": resultado["status"],
        "justificativa_nivel": resultado.get("justificativa_geral"),
        "motivo_revisao": resultado.get("motivo_revisao"),
    }


@router.post("/{task_id}/revisao-nivel", response_model=ReclassificarResponse)
def revisar_nivel_task(task_id: str, data: RevisaoNivelRequest, pessoa: dict = Depends(require_role("lider"))):
    client = get_client()
    exigir_acesso_por(client, pessoa, "task", task_id)
    resultado = ciclo.resolver_revisao(client, task_id, data.nivel, data.motivo, pessoa["id"])
    return {
        "task_id": task_id,
        "nivel_final": resultado["nivel_final"],
        "status": resultado["status"],
        "justificativa_nivel": resultado.get("justificativa_geral"),
        "motivo_revisao": resultado.get("motivo_revisao"),
    }


@router.post("/{task_id}/nivel-gerente", response_model=TaskResponse)
async def definir_nivel_gerente_task(
    task_id: str, data: NivelGerenteRequest, pessoa: dict = Depends(require_role("gerente")),
):
    """Gerente/líder/owner escolhe o nível da task, sem o classificador (spec PTA §3)."""
    client = get_client()
    rows = client.table("tasks").select("id, project_id").eq("id", task_id).execute().data
    if not rows:
        raise HTTPException(status_code=404, detail="Task not found")
    await require_project_access(rows[0]["project_id"], pessoa)
    ciclo.definir_nivel_gerente(client, task_id, data.nivel, pessoa["id"])
    fresca = client.table("tasks").select("*").eq("id", task_id).execute().data[0]
    return _com_classificacao_status(client, [fresca])[0]


@router.post("/{task_id}/opiniao-nivel", status_code=204)
async def opiniao_nivel_task(task_id: str, data: OpiniaoNivelRequest, pessoa: dict = Depends(get_current_pessoa)):
    """Opinião do operacional sobre o nível, depois de concluir (spec A2 §4)."""
    client = get_client()
    rows = client.table("tasks").select("id, project_id, operacional_id, coluna_kanban").eq("id", task_id).execute().data
    if not rows:
        raise HTTPException(status_code=404, detail="Task not found")
    task = rows[0]
    if nivel_do_cargo(pessoa["cargo"]) >= nivel_do_cargo("gerente"):
        await require_project_access(task["project_id"], pessoa)
    else:
        # operacionais (por projeto) e pessoa (login) se reconciliam por e-mail
        dono = task.get("operacional_id") and _resolver_operacional_id_da_pessoa(
            client, task["project_id"], pessoa["email"]
        ) == task["operacional_id"]
        if not dono:
            raise HTTPException(status_code=403, detail="Só o responsável pela task opina sobre o nível.")
    if task.get("coluna_kanban") != "concluida":
        raise HTTPException(status_code=409, detail="A opinião sobre o nível só vale depois de concluir a task.")
    registrar_opiniao_operacional(client, task_id, data.nivel)


@router.get("/{task_id}", response_model=TaskResponse)
def get_task(task_id: str, pessoa: dict = Depends(get_current_pessoa)):
    client = get_client()
    resp = client.table("tasks").select("*").eq("id", task_id).execute()
    if not resp.data:
        raise HTTPException(status_code=404, detail="Task not found")
    exigir_acesso(client, pessoa, resp.data[0]["project_id"])
    return _com_classificacao_status(client, [resp.data[0]])[0]


@router.get("/{task_id}/transicoes", response_model=list[TaskTransicaoResponse])
def list_task_transicoes(task_id: str, pessoa: dict = Depends(get_current_pessoa)):
    client = get_client()
    exigir_acesso_por(client, pessoa, "task", task_id)
    resp = (
        client.table("task_transicoes")
        .select("*")
        .eq("task_id", task_id)
        .order("timestamp", desc=False)
        .execute()
    )
    return resp.data or []


def _checar_operacional_pode_mexer(client, pessoa: dict, task: dict, data: TaskUpdate) -> None:
    """Operacional só altera task própria, ou puxa da fila em Pull (task sem
    dono em Planejado). Precisa estar vinculado ao projeto. Gerente/líder/owner
    passam direto. Vale para PATCH e para /mover (que delega ao PATCH)."""
    if pessoa["cargo"] in GESTAO:
        return
    project_id = task["project_id"]
    meu_id = _resolver_operacional_id_da_pessoa(client, project_id, pessoa["email"])
    if not meu_id:
        raise HTTPException(status_code=403, detail="Você não está vinculado a este projeto.")
    dono = task.get("operacional_id")
    if dono == meu_id:
        return
    if dono is None and task.get("coluna_kanban") == "planejado":
        proj = client.table("projects").select("modo_trabalho").eq("id", project_id).execute()
        if (
            proj.data
            and proj.data[0].get("modo_trabalho") == "PULL"
            and data.coluna_kanban not in (None, "planejado")
        ):
            # Só arrastar para fora de Planejado (puxar) é permitido em task sem
            # dono; patch_task devolve 422 se o destino não for Em andamento.
            return
    raise HTTPException(status_code=403, detail="Só quem está com a task pode alterá-la.")


@router.patch("/{task_id}", response_model=TaskResponse)
async def patch_task(
    task_id: str,
    data: TaskUpdate,
    pessoa: dict = Depends(get_current_pessoa),
    background: BackgroundTasks = None,
):
    client = get_client()

    resp = client.table("tasks").select("*").eq("id", task_id).execute()
    if not resp.data:
        raise HTTPException(status_code=404, detail="Task not found")
    task = resp.data[0]
    project_id = task["project_id"]
    # Antes das regras de operacional: gerente que é só da equipe neste projeto vira operacional aqui.
    _exigir_acesso_nao_operacional(client, pessoa, project_id)
    if pessoa["cargo"] == "operacional":
        pedidos = set(data.model_dump(exclude_unset=True))
        negados = pedidos & _CAMPOS_BLOQUEADOS_PARA_OPERACIONAL
        if negados:
            raise HTTPException(
                status_code=403,
                detail=f"Operacional não pode alterar: {', '.join(sorted(negados))}",
            )
    _checar_operacional_pode_mexer(client, pessoa, task, data)

    # Null explícito (campo presente no JSON) = "Sem operacional" em Atribuição.
    # Campo ausente continua significando "não mexer".
    desatribuir = "operacional_id" in data.model_fields_set and data.operacional_id is None
    operacional_muda = (
        data.operacional_id is not None and data.operacional_id != task.get("operacional_id")
    ) or (desatribuir and task.get("operacional_id") is not None)

    if operacional_muda:
        proj_modo = client.table("projects").select("modo_trabalho").eq("id", project_id).execute()
        if proj_modo.data and proj_modo.data[0].get("modo_trabalho") == "PULL":
            raise HTTPException(
                status_code=422,
                detail="Em modo Pull, tasks não podem ter responsável definido manualmente. Use a fila de puxar.",
            )

    if data.operacional_id is not None:
        op_check = (
            client.table("operacionais")
            .select("id")
            .eq("id", data.operacional_id)
            .eq("project_id", project_id)
            .execute()
        )
        if not op_check.data:
            raise HTTPException(status_code=422, detail="operacional_id não pertence a este projeto")

    if data.sprint_id is not None:
        sp_check = (
            client.table("sprints")
            .select("id")
            .eq("id", data.sprint_id)
            .eq("project_id", project_id)
            .execute()
        )
        if not sp_check.data:
            raise HTTPException(status_code=422, detail="sprint_id não pertence a este projeto")

    # WIP check — rejeita antes de qualquer escrita se o limite for ultrapassado
    coluna_nova = data.coluna_kanban
    coluna_atual = task.get("coluna_kanban")

    # Pull: arrastar uma task da fila (sem dono) para fora de Planejado é puxar.
    # Sem isto a coluna mudava e ninguém virava responsável — o card ficava sem
    # nome, a Entrega não creditava ninguém e o gerente não conseguia corrigir,
    # porque em Pull o responsável não se define à mão e /puxar só aceita
    # Planejado.
    puxada_por: Optional[str] = None
    if (
        coluna_nova is not None
        and coluna_nova != coluna_atual
        and coluna_atual == "planejado"
        and not task.get("operacional_id")
        and data.operacional_id is None
        and not desatribuir
    ):
        proj_modo = client.table("projects").select("modo_trabalho").eq("id", project_id).execute()
        if proj_modo.data and proj_modo.data[0].get("modo_trabalho") == "PULL":
            if coluna_nova != "em_andamento":
                raise HTTPException(
                    status_code=422,
                    detail="Em modo Pull, a task precisa ser puxada para Em andamento antes.",
                )
            puxada_por = _resolver_operacional_id_da_pessoa(client, project_id, pessoa["email"])
            if not puxada_por:
                raise HTTPException(
                    status_code=422,
                    detail="Em modo Pull, quem vai fazer a task é quem a puxa. Peça para a pessoa puxar a task.",
                )

    if coluna_nova is not None and coluna_nova != coluna_atual:
        # Pendente de aprovação só sai via /aprovar ou /rejeitar (endpoints
        # dedicados, gerente/líder-only) — fecha a saída na origem, mesmo
        # princípio já aplicado a modo_trabalho na Entrega 4.
        if coluna_atual == "pendente_aprovacao":
            raise HTTPException(
                status_code=422,
                detail="Task em Pendente de aprovação só sai via POST /tasks/{id}/aprovar ou /tasks/{id}/rejeitar.",
            )
        # DoR: task sem sprint não pode ir para em_andamento
        sprint_efetivo = data.sprint_id if data.sprint_id is not None else task.get("sprint_id")
        if coluna_nova == "em_andamento" and not sprint_efetivo:
            raise HTTPException(
                status_code=409,
                detail="DoR: associe a task a uma sprint antes de movê-la para Em Andamento.",
            )
        # requer_aprovacao=true bloqueia o caminho rápido em_andamento -> concluida
        # — a task tem que passar por pendente_aprovacao primeiro.
        if coluna_nova == "concluida" and task.get("requer_aprovacao"):
            raise HTTPException(
                status_code=422,
                detail="Esta task requer aprovação do gerente — mova para Pendente de aprovação em vez de Concluída direto.",
            )
        # DoD: checklist deve estar completo (ou vazio) antes de ir para Concluída
        # ou Pendente de aprovação — a entrada em pendente_aprovacao é quando o
        # operacional declara o trabalho pronto, mesmo gate redirecionado.
        # MET-07 (ganchos daily/commit/retrospectiva -> sinais de saúde) é explicitamente
        # NÃO implementado nesta task — deferido, não silenciosamente descartado.
        if coluna_nova in ("concluida", "pendente_aprovacao"):
            checklist_efetivo = data.checklist if data.checklist is not None else task.get("checklist", [])
            pendentes = [item for item in (checklist_efetivo or []) if not item.get("done")]
            if pendentes:
                raise HTTPException(
                    status_code=409,
                    detail=f"DoD: {len(pendentes)} item(ns) do checklist ainda não concluído(s).",
                )
        op_efetivo = data.operacional_id if data.operacional_id is not None else (puxada_por or task.get("operacional_id"))
        ok, motivo = check_wip(client, project_id, op_efetivo, coluna_nova)
        if not ok:
            raise HTTPException(status_code=409, detail=motivo)

    # TRANS-05: desmarcar bloqueado_manual exige informar quem resolveu — gate roda
    # independentemente de mudança de coluna, antes de qualquer escrita. Bloqueio
    # de cliente é exceção: quem destrava é o cliente e ele não conta em Autonomia.
    era_bloqueio_cliente = bool(task.get("bloqueado_manual")) and task.get("bloqueio_tipo") == "cliente"
    if (
        data.bloqueado_manual is not None
        and data.bloqueado_manual != task.get("bloqueado_manual", False)
        and data.bloqueado_manual is False
        and data.bloqueado_resolvido_por not in ("operacional", "gerente")
        and not era_bloqueio_cliente
    ):
        raise HTTPException(
            status_code=422,
            detail="Informe quem resolveu o bloqueio (operacional ou gerente) antes de desmarcar.",
        )

    agora = datetime.now(timezone.utc)

    # Registra transições para campos monitorados
    houve_reabertura = False
    houve_bloqueio_resolvido = False
    houve_atribuicao_operacional = False
    for campo in ("coluna_kanban", "operacional_id", "sprint_id"):
        novo_valor = getattr(data, campo, None)
        if campo == "operacional_id" and desatribuir and task.get("operacional_id") is not None:
            _registrar_task_transicao(client, task_id, task, "operacional_id", None, data.autor, data.motivo, agora)
            continue
        if novo_valor is None or str(novo_valor) == str(task.get(campo) or ""):
            continue
        if campo == "operacional_id":
            houve_atribuicao_operacional = True
        transicao_id = _registrar_task_transicao(client, task_id, task, campo, novo_valor, data.autor, data.motivo, agora)
        # TRANS-03: saindo de concluida, só concluida -> em_andamento é reabertura
        # (concluida -> planejado não conta). A rejeição de pendente_aprovacao
        # também conta, registrada em /rejeitar.
        if campo == "coluna_kanban" and task.get("coluna_kanban") == "concluida" and novo_valor == "em_andamento":
            _registrar_reabertura(client, task_id, transicao_id, task.get("operacional_id"), data.motivo, agora)
            houve_reabertura = True

    if puxada_por:
        # Fica no histórico quem puxou; sem e-mail de atribuição, a pessoa puxou para si.
        _registrar_task_transicao(client, task_id, task, "operacional_id", puxada_por, data.autor, "puxada pelo Kanban", agora)

    if data.bloqueado is not None and data.bloqueado != task.get("bloqueado", False):
        # Tipo do trecho que abre (o novo, padrão interno) ou fecha (o que a task tinha).
        tipo_trecho = (
            (data.bloqueio_tipo or task.get("bloqueio_tipo") or "interno")
            if data.bloqueado
            else task.get("bloqueio_tipo")
        )
        _registrar_task_transicao(
            client, task_id, task, "bloqueado", data.bloqueado, data.autor, data.motivo, agora,
            bloqueio_tipo=tipo_trecho,
        )

    updates: dict = {"updated_at": agora.isoformat()}
    # ALERT-01/ALERT-04: o relógio de travamento automático conta desde que a
    # task esteja ativa (planejado OU em_andamento) E a sprint dela já tenha
    # começado — não só a partir de em_andamento, porque um operacional pode
    # estar trabalhando numa task sem nunca arrastar o card. Reavalia sempre
    # que coluna ou sprint mudam: cobre reabertura (concluida -> qualquer
    # coluna ativa), troca de sprint (pode ganhar ou perder a âncora conforme a
    # sprint nova já tenha começado) e entrada em concluída (relógio para).
    if coluna_nova is not None or data.sprint_id is not None:
        coluna_efetiva = coluna_nova if coluna_nova is not None else coluna_atual
        sprint_efetivo_id = data.sprint_id if data.sprint_id is not None else task.get("sprint_id")
        anchor_atual = task.get("entrou_em_andamento_em")

        if coluna_efetiva in ("concluida", "pendente_aprovacao") or not sprint_efetivo_id:
            sprint_iniciada = False
        else:
            sp_iniciada_resp = client.table("sprints").select("iniciada").eq("id", sprint_efetivo_id).execute()
            sprint_iniciada = bool(sp_iniciada_resp.data and sp_iniciada_resp.data[0].get("iniciada"))

        if sprint_iniciada and anchor_atual is None:
            updates["entrou_em_andamento_em"] = agora.isoformat()
            updates["travado_automatico"] = False
            updates["travado_override"] = False
            updates["travado_override_por"] = None
            updates["travado_override_em"] = None
        elif not sprint_iniciada and anchor_atual is not None:
            updates["entrou_em_andamento_em"] = None
            updates["travado_automatico"] = False
            updates["travado_override"] = False
            updates["travado_override_por"] = None
            updates["travado_override_em"] = None
    # `pontos` do cliente é ignorado: o nível é do classificador (spec A2).
    for field in (
        "titulo", "descricao", "funcionalidade_id", "sprint_id",
        "operacional_id", "coluna_kanban", "bloqueado", "motivo_bloqueio",
        "checklist", "ordem", "requer_aprovacao",
    ):
        val = getattr(data, field, None)
        if val is not None:
            updates[field] = val
    # bloqueado pode ser False, precisa checar explicitamente
    if data.bloqueado is not None:
        updates["bloqueado"] = data.bloqueado
    if desatribuir and task.get("operacional_id") is not None:
        updates["operacional_id"] = None
    if puxada_por:
        updates.update({
            "operacional_id": puxada_por, "pull_em": agora.isoformat(), "ordem_fila": None,
            "entrou_em_andamento_em": agora.isoformat(),
            "travado_automatico": False,
        })
    if data.extra is not None:
        updates["extra"] = data.extra
    if data.sprint_id is not None and str(data.sprint_id) != str(task.get("sprint_id") or ""):
        sp_dest = client.table("sprints").select("iniciada").eq("id", data.sprint_id).execute()
        destino_iniciada = bool(sp_dest.data and sp_dest.data[0].get("iniciada"))
        extra_efetivo = data.extra if data.extra is not None else bool(task.get("extra"))
        updates.update(marcas_ao_entrar_na_sprint(destino_iniciada, extra_efetivo))
    elif (
        data.extra is False
        and task.get("extra")
        and task.get("sprint_id")
        and not task.get("prevista_no_inicio")
        and not task.get("surgiu_na_sprint")
    ):
        # Extra que vira normal numa sprint já iniciada entra no previsto como
        # "surgiu": sem marca, contaria no realizado mas em nenhum previsto.
        sp_atual = client.table("sprints").select("iniciada").eq("id", task["sprint_id"]).execute()
        atual_iniciada = bool(sp_atual.data and sp_atual.data[0].get("iniciada"))
        updates.update(marcas_ao_entrar_na_sprint(atual_iniciada, False))
    if houve_reabertura:
        updates["contador_reaberturas"] = (task.get("contador_reaberturas") or 0) + 1
    # Régua (spec A1 §5): task concluída antes da régua pode ter pontos fora
    # dela; ao sair de concluida ela volta a ser trabalho aberto e precisa de
    # um nível válido. O original fica em pontos_legado.
    if coluna_atual == "concluida" and coluna_nova is not None and coluna_nova != "concluida":
        updates.update(ajuste_pontos_reabertura(task))

    # TRANS-04/TRANS-05: bloqueado_manual (gate 422 acima já garantiu que, ao
    # desmarcar um bloqueio interno, bloqueado_resolvido_por veio válido).
    # Bloqueio de cliente (2026-09-23): não conta em Autonomia — ao destravar
    # não grava resolvido_por/_em (o fechamento só conta bloqueado_resolvido_em)
    # e reinicia o prazo do relógio de travamento, que ficou pausado.
    virou_cliente = False
    if data.bloqueado_manual is not None and data.bloqueado_manual != task.get("bloqueado_manual", False):
        updates["bloqueado_manual"] = data.bloqueado_manual
        if data.bloqueado_manual is True:
            updates["bloqueado_em"] = agora.isoformat()
            updates["bloqueado_por"] = data.bloqueado_por
            updates["bloqueio_tipo"] = data.bloqueio_tipo or "interno"
            virou_cliente = updates["bloqueio_tipo"] == "cliente"
        elif era_bloqueio_cliente:
            updates["bloqueio_tipo"] = None
            if task.get("entrou_em_andamento_em"):
                updates["entrou_em_andamento_em"] = agora.isoformat()
                updates["travado_automatico"] = False
        else:
            updates["bloqueado_resolvido_por"] = data.bloqueado_resolvido_por
            updates["bloqueado_resolvido_em"] = agora.isoformat()
            houve_bloqueio_resolvido = True
    elif (
        data.bloqueio_tipo is not None
        and task.get("bloqueado_manual")
        and data.bloqueio_tipo != task.get("bloqueio_tipo")
    ):
        updates["bloqueio_tipo"] = data.bloqueio_tipo
        virou_cliente = data.bloqueio_tipo == "cliente"
        # Troca de tipo com a task já bloqueada: fecha o trecho com o tipo antigo
        # e abre outro com o novo, no mesmo instante, para o tempo limpo descontar
        # só o trecho de cliente. Se `bloqueado` muda no mesmo PATCH, a transição
        # acima já foi gravada.
        tipo_antigo = task.get("bloqueio_tipo") or "interno"
        if (data.bloqueado is None or data.bloqueado == task.get("bloqueado", False)) and data.bloqueio_tipo != tipo_antigo:
            _registrar_task_transicao(
                client, task_id, task, "bloqueado", False, data.autor, data.motivo, agora,
                bloqueio_tipo=tipo_antigo,
            )
            _registrar_task_transicao(
                client, task_id, task, "bloqueado", True, data.autor, data.motivo, agora,
                bloqueio_tipo=data.bloqueio_tipo,
            )

    if virou_cliente:
        updates["travado_automatico"] = False

    frente_override = "frente" in data.model_fields_set and data.frente is not None
    if frente_override:
        updates["frente"] = data.frente
        updates["frente_definida_por"] = "gerente"

    if "material_apoio" in data.model_fields_set:
        updates["material_apoio"] = (data.material_apoio or "").strip() or None

    try:
        result = client.table("tasks").update(updates).eq("id", task_id).execute()
    except Exception as exc:
        if "material_apoio" in updates and _coluna_material_ausente(exc):
            raise HTTPException(status_code=503, detail=MSG_MIGRACAO_MATERIAL)
        raise

    if (
        background is not None
        and not frente_override
        and task.get("frente_definida_por") != "gerente"
        and _texto_mudou(task, data)
    ):
        background.add_task(atualizar_frente_da_task, task_id)

    if _texto_mudou(task, data) and not task.get("nivel_travado_em"):
        if await ciclo.reclassificar_apos_edicao(client, result.data[0], pessoa["id"]):
            # O nível novo já foi gravado em tasks.pontos: devolve a linha fresca.
            fresca = client.table("tasks").select("*").eq("id", task_id).execute().data
            if fresca:
                result.data[0] = fresca[0]

    if coluna_nova in ("em_andamento", "pendente_aprovacao", "concluida") and coluna_nova != coluna_atual:
        result.data[0] = _travar_e_atualizar(client, result.data[0])

    func_efetiva = data.funcionalidade_id if data.funcionalidade_id is not None else task.get("funcionalidade_id")
    # Task nova ou reaberta não tira a funcionalidade de concluída nem a aprovação: só o gerente reabre.
    _sincronizar_funcionalidades(client, [func_efetiva, task.get("funcionalidade_id")], pessoa.get("email"))

    if virou_cliente:
        # Mesma válvula do override de travamento: atraso por espera do
        # cliente não é culpa do operacional e não pode penalizar Entrega.
        try:
            (
                client.table("task_travamentos")
                .update({"dispensado": True})
                .eq("task_id", task_id)
                .eq("dispensado", False)
                .execute()
            )
        except Exception:
            pass  # best-effort

    if houve_atribuicao_operacional:
        _avisar_operacional_atribuicao(client, result.data[0])

    try:
        if houve_reabertura:
            rotear_evento_pos_fechamento(client, task, "qualidade_reaberturas")
        if houve_bloqueio_resolvido:
            rotear_evento_pos_fechamento(client, task, "autonomia_bloqueios_totais")
            if data.bloqueado_resolvido_por == "operacional":
                rotear_evento_pos_fechamento(client, task, "autonomia_bloqueios_resolvidos_proprio")
    except Exception:
        pass  # best-effort

    # Dispara evento de transição de coluna para logging e detecção de funcionalidade completa
    if coluna_nova is not None and coluna_nova != coluna_atual:
        on_task_transition(client, task, "coluna_kanban", coluna_atual, coluna_nova)
        if coluna_nova == "concluida":
            _registrar_aprendizado_best_effort(client, task_id)
            sprint_id_atual = task.get("sprint_id")
            if sprint_id_atual:
                try:
                    auto_update_sprint_health(client, sprint_id_atual)
                except Exception:
                    pass  # best-effort
            if pessoa["cargo"] == "operacional":
                _avisar_gerente_task_concluida(client, result.data[0])
        elif coluna_nova == "pendente_aprovacao":
            _avisar_gerente_pendente_aprovacao(client, result.data[0])

    return result.data[0]


@router.post("/{task_id}/mover", response_model=TaskResponse)
async def mover_task(
    task_id: str,
    coluna_destino: str,
    autor: Optional[str] = None,
    motivo: Optional[str] = None,
    pessoa: dict = Depends(get_current_pessoa),
):
    """Endpoint semântico para drag-and-drop entre colunas."""
    if coluna_destino not in _COLUNAS_VALIDAS:
        raise HTTPException(status_code=422, detail="coluna_destino inválida")
    return await patch_task(task_id, TaskUpdate(coluna_kanban=coluna_destino, autor=autor, motivo=motivo), pessoa=pessoa)


@router.post("/{task_id}/travado/override", response_model=TaskResponse)
async def override_travamento(
    task_id: str,
    autor: Optional[str] = None,
    pessoa: dict = Depends(require_not_operacional),
):
    """
    ALERT-03: suprime o alerta de travamento automático e reinicia o relógio
    (revisão 2026-09-12) — não é mais imunidade permanente. Muita task trava
    por motivo alheio ao operacional (ex: falta de retorno do cliente); nesses
    casos o gerente precisa de um novo prazo do zero, não de uma isenção
    eterna que nunca mais avisa se a task continuar parada.

    travado_automatico volta a False (o badge some porque a condição de
    exibição no frontend é travado_automatico && !travado_override) e
    entrou_em_andamento_em é reancorado em agora, então o job diário volta a
    avaliar essa task normalmente a partir daqui — se ficar parada além do
    novo prazo, trava de novo. travado_override/_por/_em continuam gravados
    como histórico de que houve uma supressão.

    Desde a revisão de 2026-09-07 o override também dispensa a penalidade de
    Entrega: os eventos de travamento ainda não contabilizados desta task são
    marcados como dispensados e o fechamento da sprint passa a ignorá-los. É a
    válvula de escape para travamento que não é culpa do operacional.
    """
    client = get_client()

    resp = client.table("tasks").select("*").eq("id", task_id).execute()
    if not resp.data:
        raise HTTPException(status_code=404, detail="Task not found")
    task = resp.data[0]
    await require_project_access(task["project_id"], pessoa)

    if task.get("coluna_kanban") == "concluida" or not task.get("entrou_em_andamento_em"):
        raise HTTPException(
            status_code=409,
            detail="Task não tem relógio de travamento rodando — não há alerta para suprimir.",
        )

    agora = datetime.now(timezone.utc)
    updates = {
        "travado_override": True,
        "travado_override_por": autor or pessoa["email"],
        "travado_override_em": agora.isoformat(),
        "travado_automatico": False,
        "entrou_em_andamento_em": agora.isoformat(),
    }
    result = client.table("tasks").update(updates).eq("id", task_id).execute()

    try:
        (
            client.table("task_travamentos")
            .update({"dispensado": True})
            .eq("task_id", task_id)
            .eq("dispensado", False)
            .execute()
        )
    except Exception:
        pass  # best-effort — o override do alerta não pode falhar por causa disso

    return result.data[0]


@router.patch("/reordenar/batch", status_code=200)
def reordenar_tasks(
    itens: list[TaskReordenarItem],
    pessoa: dict = Depends(get_current_pessoa),
):
    """Atualiza a ordem de múltiplas tasks de uma vez (drag-and-drop na mesma coluna).

    Gerente/líder/owner reordenam qualquer task. Operacional só as próprias —
    a fila do Pull (sem dono) e tasks alheias o barram com 403, e nada é gravado.
    """
    client = get_client()
    if pessoa["cargo"] in ("owner", "lider", "gerente") and itens:
        linhas = client.table("tasks").select("id, project_id").in_("id", [i.id for i in itens]).execute().data or []
        for pid in {r["project_id"] for r in linhas}:
            exigir_acesso(client, pessoa, pid)
    if pessoa["cargo"] not in ("owner", "lider", "gerente") and itens:
        ids = [i.id for i in itens]
        linhas = client.table("tasks").select("id, project_id, operacional_id").in_("id", ids).execute().data or []
        por_id = {r["id"]: r for r in linhas}
        meus: dict[str, Optional[str]] = {}
        for item in itens:
            row = por_id.get(item.id)
            if row is None or not row.get("operacional_id"):
                raise HTTPException(status_code=403, detail="Você só pode reordenar as suas próprias tasks")
            pid = row["project_id"]
            if pid not in meus:
                meus[pid] = _resolver_operacional_id_da_pessoa(client, pid, pessoa["email"])
            if meus[pid] != row["operacional_id"]:
                raise HTTPException(status_code=403, detail="Você só pode reordenar as suas próprias tasks")
    for item in itens:
        client.table("tasks").update({"ordem": item.ordem}).eq("id", item.id).execute()
    return {"updated": len(itens)}


@router.delete("/{task_id}", status_code=204)
def delete_task(task_id: str, pessoa: dict = Depends(require_not_operacional)):
    client = get_client()
    check = client.table("tasks").select("id, project_id, sprint_id, funcionalidade_id").eq("id", task_id).execute()
    if not check.data:
        raise HTTPException(status_code=404, detail="Task not found")
    exigir_acesso(client, pessoa, check.data[0]["project_id"])

    sprint_id = check.data[0].get("sprint_id")
    if sprint_id:
        sprint = client.table("sprints").select("avaliacao_completa_em").eq("id", sprint_id).execute()
        if sprint.data and sprint.data[0].get("avaliacao_completa_em"):
            raise HTTPException(
                status_code=409,
                detail="A pontuação desta sprint já foi travada (Avaliação Semanal confirmada); exclusão de task bloqueada.",
            )

    client.table("tasks").delete().eq("id", task_id).execute()
    remover_todos_anexos(client, check.data[0]["project_id"], task_id)
    _sincronizar_funcionalidades(client, [check.data[0].get("funcionalidade_id")], pessoa.get("email"))
