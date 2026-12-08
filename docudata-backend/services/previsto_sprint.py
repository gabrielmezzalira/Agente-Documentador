"""Previsto da sprint (spec A1 §4): foto das tasks no início + tasks que
surgiram depois que ela começou. Task extra nunca entra — é trabalho concedido
além do planejado."""


def marcas_ao_entrar_na_sprint(sprint_iniciada: bool, extra: bool) -> dict:
    """Marcas de uma task que acaba de entrar numa sprint (criada nela ou
    movida para ela). A foto do início pertence à sprint de origem, então
    prevista_no_inicio sempre zera; se a sprint destino ainda não começou, a
    foto será tirada quando ela começar."""
    return {"prevista_no_inicio": False, "surgiu_na_sprint": bool(sprint_iniciada and not extra)}


def marcar_foto_do_inicio(client, sprint_id: str) -> None:
    (
        client.table("tasks")
        .update({"prevista_no_inicio": True})
        .eq("sprint_id", sprint_id)
        .eq("extra", False)
        .execute()
    )


def previsto_da_sprint(client, sprint_id: str) -> dict:
    tasks = (
        client.table("tasks")
        .select("pontos, extra, prevista_no_inicio, surgiu_na_sprint")
        .eq("sprint_id", sprint_id)
        .execute()
        .data or []
    )
    planejado = sum(t["pontos"] for t in tasks if not t.get("extra") and t.get("prevista_no_inicio"))
    surgiu = sum(
        t["pontos"] for t in tasks
        if not t.get("extra") and t.get("surgiu_na_sprint") and not t.get("prevista_no_inicio")
    )
    return {"previsto": planejado + surgiu, "planejado_no_inicio": planejado, "surgiu_na_sprint": surgiu}


def spi_da_sprint(client, sprint_id: str) -> dict:
    """SPI ao vivo: pontos concluídos (sem extras) ÷ previsto (foto do início + o que surgiu)."""
    tasks = (
        client.table("tasks").select("pontos, coluna_kanban, extra").eq("sprint_id", sprint_id).execute().data or []
    )
    realizado = sum(t["pontos"] for t in tasks if t["coluna_kanban"] == "concluida" and not t.get("extra"))
    previsto = previsto_da_sprint(client, sprint_id)["previsto"]
    return {
        "pontos_previstos": previsto,
        "pontos_realizados": realizado,
        "spi": round(realizado / previsto, 3) if previsto > 0 else None,
    }


def congelar_spi_da_sprint(client, sprint_id: str) -> None:
    """Retrato do fechamento: guarda o SPI da sprint quando a avaliação é confirmada, para o
    histórico mostrar como ela terminou mesmo que as tasks mudem depois."""
    v = spi_da_sprint(client, sprint_id)
    client.table("sprints").update({
        "spi_fechamento": v["spi"],
        "pontos_previstos_fechamento": v["pontos_previstos"],
        "pontos_realizados_fechamento": v["pontos_realizados"],
    }).eq("id", sprint_id).execute()


def apagar_retrato_spi(client, sprint_id: str) -> None:
    client.table("sprints").update({
        "spi_fechamento": None, "pontos_previstos_fechamento": None, "pontos_realizados_fechamento": None,
    }).eq("id", sprint_id).execute()


def tasks_da_planning(tasks: list[dict], sprint_iniciada: bool) -> list[dict]:
    """Tasks que entram no backlog da Planning.

    Antes da sprint começar, o backlog é o que ainda não foi feito. Depois que
    ela começou (planning registrada atrasada), as tasks já andaram de coluna;
    o backlog verdadeiro é a foto do início, em qualquer coluna. Sprint
    iniciada antes da foto existir cai em todas as tasks não extras."""
    if not sprint_iniciada:
        return [t for t in tasks if t.get("coluna_kanban") in ("planejado", "em_andamento")]
    nao_extras = [t for t in tasks if not t.get("extra")]
    da_foto = [t for t in nao_extras if t.get("prevista_no_inicio")]
    return da_foto or nao_extras
