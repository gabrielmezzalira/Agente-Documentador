"""Tasks que deram ou tiraram ponto numa janela da Performance, por sprint.

Parte do extrato (pontuacao_eventos), gravado no fechamento. A Entrega da última
sprint fechada continua acompanhando as tasks depois disso (Entrega viva), então
o snapshot pode ter mais pontos concluídos do que o extrato: essa diferença vai
em `ajuste_concluidos` para a tela não esconder de onde ela veio.
"""


def listar_tasks_da_janela(client, operacional_ids: list[str], tamanho: int) -> list[dict]:
    if not operacional_ids:
        return []
    linhas = (
        client.table("pontuacao_operacional_sprint")
        .select("sprint_id, sprint_fim, entrega_pontos_concluidos, entrega_pontos_alocados, entrega_pontos_penalizados")
        .in_("operacional_id", operacional_ids)
        .order("sprint_fim", desc=True)
        .limit(tamanho)
        .execute()
        .data or []
    )
    if not linhas:
        return []
    sprint_ids = [l["sprint_id"] for l in linhas]

    numeros = {
        s["id"]: s.get("numero")
        for s in (client.table("sprints").select("id, numero").in_("id", sprint_ids).execute().data or [])
    }
    eventos = (
        client.table("pontuacao_eventos")
        .select("sprint_id, task_id, tipo, pontos, descricao, criado_em")
        .in_("operacional_id", operacional_ids)
        .in_("sprint_id", sprint_ids)
        .order("criado_em")
        .execute()
        .data or []
    )
    tasks = (
        client.table("tasks")
        .select("id, titulo, sprint_id, operacional_id, coluna_kanban, pontos, extra")
        .in_("sprint_id", sprint_ids)
        .execute()
        .data or []
    )
    titulos = {t["id"]: t.get("titulo") for t in tasks}
    faltam = list({e["task_id"] for e in eventos if e.get("task_id") and e["task_id"] not in titulos})
    if faltam:
        # Task que saiu da sprint depois do fechamento continua com evento lá.
        for t in client.table("tasks").select("id, titulo").in_("id", faltam).execute().data or []:
            titulos[t["id"]] = t.get("titulo")

    ids = set(operacional_ids)
    resultado = []
    for linha in linhas:
        sid = linha["sprint_id"]
        itens = [
            {
                "task_id": e.get("task_id"),
                "titulo": titulos.get(e.get("task_id")),
                "tipo": e["tipo"],
                "pontos": e.get("pontos") or 0,
                "descricao": e.get("descricao"),
            }
            for e in eventos if e["sprint_id"] == sid
        ]
        no_extrato = sum(i["pontos"] for i in itens if i["tipo"] == "entrega_concluida")
        pendentes = [
            {"task_id": t["id"], "titulo": t.get("titulo"), "pontos": t.get("pontos") or 0}
            for t in tasks
            if t["sprint_id"] == sid and t.get("operacional_id") in ids
            and t.get("coluna_kanban") != "concluida" and not t.get("extra")
        ]
        concluidos = linha.get("entrega_pontos_concluidos") or 0
        resultado.append({
            "sprint_id": sid,
            "numero": numeros.get(sid),
            "concluidos": concluidos,
            "alocados": linha.get("entrega_pontos_alocados") or 0,
            "penalizados": linha.get("entrega_pontos_penalizados") or 0,
            "itens": itens,
            "pendentes": pendentes,
            "ajuste_concluidos": round(concluidos - no_extrato, 2),
        })
    return resultado
