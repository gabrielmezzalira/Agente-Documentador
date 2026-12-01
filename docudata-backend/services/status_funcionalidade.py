"""Status da funcionalidade derivado das tasks (Rodada B1, entrega 1).

Regra (extras ignoradas): sem tasks → não mexe; todas em planejado →
nao_iniciada; senão → em_andamento. Concluída nunca vem das tasks: só o
gerente conclui (a próxima sprint pode trazer tasks novas para a mesma
funcionalidade), e só ele tira de concluída.
Com tasks o derivado vence sobre os outros status (inclusive em_ajuste); sem
tasks o status é manual."""
import logging
from datetime import datetime, timezone

from services.aprovacao_funcionalidade import aprovar_sem_checar, revogar_se_aprovada

logger = logging.getLogger(__name__)


def status_derivado(tasks: list[dict]) -> str | None:
    colunas = [t.get("coluna_kanban") for t in tasks if not t.get("extra")]
    if not colunas:
        return None
    if all(c == "planejado" for c in colunas):
        return "nao_iniciada"
    return "em_andamento"


def status_alvo(atual: str | None, tasks: list[dict]) -> str | None:
    """Status para o qual a funcionalidade deve ir, ou None se nada muda."""
    if atual == "concluida":
        return None
    novo = status_derivado(tasks)
    if novo is None or novo == atual:
        return None
    return novo


def _ts(valor: str) -> datetime:
    dt = datetime.fromisoformat(valor.replace("Z", "+00:00"))
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def registrar_transicao_status(client, func: dict, novo: str, autor: str | None, motivo: str | None, agora: datetime, *, com_duracao: bool = True) -> None:
    duracao = None
    if com_duracao:
        anterior = (
            client.table("transicoes_status")
            .select("timestamp")
            .eq("funcionalidade_id", func["id"])
            .eq("campo", "status")
            .order("timestamp", desc=True)
            .limit(1)
            .execute()
        )
        base = anterior.data[0]["timestamp"] if anterior.data else func["created_at"]
        duracao = int((agora - _ts(base)).total_seconds())
    client.table("transicoes_status").insert({
        "funcionalidade_id": func["id"],
        "campo": "status",
        "de": func.get("status"),
        "para": novo,
        "autor": autor,
        "timestamp": agora.isoformat(),
        "motivo": motivo,
        "duracao_fase_anterior_segundos": duracao,
    }).execute()


def tasks_da_funcionalidade(client, funcionalidade_id: str) -> list[dict]:
    return (
        client.table("tasks")
        .select("coluna_kanban, extra")
        .eq("funcionalidade_id", funcionalidade_id)
        .execute()
        .data or []
    )


def funcionalidade_tem_tasks(client, funcionalidade_id: str) -> bool:
    return status_derivado(tasks_da_funcionalidade(client, funcionalidade_id)) is not None


def sincronizar_status(client, funcionalidade_id: str | None, autor: str | None = "sistema", *, com_duracao: bool = True) -> str | None:
    if not funcionalidade_id:
        return None
    try:
        resp = client.table("funcionalidades").select("*").eq("id", funcionalidade_id).execute()
        if not resp.data:
            return None
        func = resp.data[0]
        atual = func.get("status")
        novo = status_alvo(atual, tasks_da_funcionalidade(client, funcionalidade_id))
        if novo is None:
            return None
        agora = datetime.now(timezone.utc)
        # Update condicionado ao status lido: se outra escrita venceu, não grava transição órfã/duplicada.
        atualizada = client.table("funcionalidades").update({"status": novo}).eq("id", funcionalidade_id).eq("status", atual).execute()
        if not atualizada.data:
            return None
        registrar_transicao_status(client, func, novo, autor, "derivado das tasks", agora, com_duracao=com_duracao)
        return novo
    except Exception:
        logger.exception("falha ao sincronizar status da funcionalidade %s", funcionalidade_id)
        return None


def concluir_pelo_gerente(client, funcionalidade_id: str, pessoa: dict) -> None:
    """Gerente arrastou para Concluído: conclui (mesmo com task aberta) e já
    aprova, para contar no Escopo concluído. Operacional só conclui."""
    resp = client.table("funcionalidades").select("*").eq("id", funcionalidade_id).execute()
    if not resp.data:
        return
    func = resp.data[0]
    autor = pessoa.get("nome") or pessoa.get("email")
    if func.get("status") != "concluida":
        registrar_transicao_status(client, func, "concluida", autor, "concluída pelo gerente", datetime.now(timezone.utc))
        client.table("funcionalidades").update({"status": "concluida"}).eq("id", funcionalidade_id).execute()
        func = {**func, "status": "concluida"}
    if pessoa.get("cargo") != "operacional" and not func.get("aprovada_em"):
        aprovar_sem_checar(client, func, pessoa["id"])


def reabrir_pelo_gerente(client, funcionalidade_id: str, autor: str | None) -> None:
    """Tirar de Concluído: perde a aprovação e o status volta a vir das tasks
    (sem tasks, fica em andamento)."""
    resp = client.table("funcionalidades").select("*").eq("id", funcionalidade_id).execute()
    if not resp.data or resp.data[0].get("status") != "concluida":
        return
    func = resp.data[0]
    novo = status_derivado(tasks_da_funcionalidade(client, funcionalidade_id)) or "em_andamento"
    if not client.table("funcionalidades").update({"status": novo}).eq("id", funcionalidade_id).eq("status", "concluida").execute().data:
        return
    registrar_transicao_status(client, func, novo, autor, "reaberta pelo gerente", datetime.now(timezone.utc))
    revogar_se_aprovada(client, funcionalidade_id, "revogada: status alterado")
