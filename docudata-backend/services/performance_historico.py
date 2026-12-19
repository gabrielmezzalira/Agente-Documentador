"""Linha do tempo de cada métrica da Performance: tudo que aconteceu com a
pessoa nas sprints da janela, quando aconteceu e quanto pesou.

Lê as mesmas fontes que o fechamento (services/pontuacao.py::calcular_e_travar_pontuacao)
usa, com os mesmos recortes de tempo: o período de uma sprint vai do fechamento
da anterior (cutoff) até o fechamento dela. Gerente, Qualidade e Autonomia ficam
congeladas no fechamento, então o que aconteceu depois aparece marcado como
"não entrou" em vez de sumir. A Entrega da última sprint fechada acompanha o
Kanban depois do fechamento (Entrega viva).
"""
from services.pontuacao import (
    _aguardando_cliente,
    _bonus_inovacao_da_sprint,
    _conclusoes_por_task,
    _eventos_travamento,
    _penalidade_por_atraso,
    _resolver_quem_completou,
    _conta_na_entrega,
    divisao_de_pontos,
    partes,
)
from services.regua_performance import REGUA_PADRAO, mesma_regua_da_mais_recente, versao_da_linha

PERGUNTAS = ("resposta_1", "resposta_2", "resposta_3", "resposta_4", "resposta_5", "resposta_7")


def _evento(quando, sprint_id, titulo, o_que, *, pontos=None, efeito=None, tom="neutro", conta=True, nota=None, extra=None):
    ev = {
        "quando": quando, "sprint_id": sprint_id, "titulo": titulo, "o_que": o_que,
        "pontos": pontos, "efeito": efeito, "tom": tom, "conta": conta, "nota": nota,
    }
    if extra:
        ev.update(extra)
    return ev


def _iso(v) -> str | None:
    if v is None:
        return None
    return v.isoformat() if hasattr(v, "isoformat") else str(v)


def _no_periodo(ts, cutoff, fim) -> bool:
    if not ts:
        return False
    ts = _iso(ts).replace("Z", "+00:00")
    return (cutoff is None or ts > cutoff) and (fim is None or ts <= fim)


def _depois_do_fechamento(ts, fim) -> bool:
    return bool(ts and fim and _iso(ts).replace("Z", "+00:00") > fim)


def listar_historico(
    client, operacional_ids: list[str], tamanho: int = 1, sprint_id: str | None = None, regua: str = REGUA_PADRAO
) -> dict:
    """Com `sprint_id`, só aquela sprint; sem ele, as últimas `tamanho` sprints fechadas.
    `regua` é a visualização escolhida na tela (A ou B): muda o que conta, não os eventos."""
    vazio = {"sprints": [], "entrega": [], "gerente": [], "qualidade": [], "autonomia": [], "bonus": []}
    if not operacional_ids:
        return vazio
    ids = set(operacional_ids)
    q = (
        client.table("pontuacao_operacional_sprint")
        .select("*")
        .in_("operacional_id", operacional_ids)
    )
    if sprint_id:
        q = q.eq("sprint_id", sprint_id)
    linhas = q.order("sprint_fim", desc=True).limit(tamanho if not sprint_id else 50).execute().data or []
    if not sprint_id:
        # Mesma regra do ranking: a janela não junta sprints de réguas diferentes.
        linhas = mesma_regua_da_mais_recente(linhas)
    if not linhas:
        return vazio

    sprint_ids = [l["sprint_id"] for l in linhas]
    projeto_id = linhas[0]["projeto_id"]
    sprints_rows = {
        s["id"]: s
        for s in client.table("sprints").select("id, numero, modo_trabalho").in_("id", sprint_ids).execute().data or []
    }
    # Fechamentos do projeto, para achar o cutoff (fechamento anterior) de cada sprint.
    fechamentos = sorted({
        r["finalizado_em"]
        for r in client.table("pontuacao_operacional_sprint").select("finalizado_em").eq("projeto_id", projeto_id).execute().data or []
        if r.get("finalizado_em")
    })

    resultado = {k: [] for k in vazio}
    for linha in linhas:
        sid = linha["sprint_id"]
        fim = _iso(linha.get("finalizado_em"))
        anteriores = [f for f in fechamentos if fim and f < fim]
        cutoff = anteriores[-1] if anteriores else None
        s_row = sprints_rows.get(sid, {})
        resultado["sprints"].append({
            "sprint_id": sid, "numero": s_row.get("numero"), "inicio": cutoff, "fim": fim,
            "modo_trabalho": s_row.get("modo_trabalho") or "ATRIBUICAO",
        })
        _sprint(client, resultado, linha, ids, projeto_id, sid, cutoff, fim, regua)

    for k in ("entrega", "gerente", "qualidade", "autonomia", "bonus"):
        resultado[k].sort(key=lambda e: e["quando"] or "9999", reverse=True)
    return resultado


def _sprint(client, out, linha, ids, projeto_id, sid, cutoff, fim, regua=REGUA_PADRAO):
    # Régua 2: extra conta na Entrega, Qualidade é só retrabalho, Autonomia não é
    # métrica (a pergunta 3 vai para a média do gerente). A visão B não tem
    # gerente nem bônus, em qualquer sprint (services/regua_performance.py).
    v2 = versao_da_linha(linha) >= 2
    regua_b = regua == "B"
    sem_regua1 = v2 or regua_b
    tasks = client.table("tasks").select("*").eq("sprint_id", sid).execute().data or []
    if fim and tasks:
        entraram_depois = {
            r["task_id"]
            for r in client.table("task_transicoes").select("task_id")
            .in_("task_id", [t["id"] for t in tasks])
            .eq("campo", "sprint_id").eq("para", sid)
            .gt("timestamp", fim)
            .execute().data or []
        }
        tasks = [t for t in tasks if t["id"] not in entraram_depois]
    titulo = {t["id"]: t.get("titulo") or "Task" for t in tasks}
    concluidas_ids = [t["id"] for t in tasks if t.get("coluna_kanban") == "concluida"]
    quem = _resolver_quem_completou(client, concluidas_ids)
    quando_concluiu = _conclusoes_por_task(client, concluidas_ids)
    _, penalidades = _penalidade_por_atraso(client, concluidas_ids, cutoff)
    travou_em = {r["task_id"]: r.get("timestamp") for r in _eventos_travamento(client, concluidas_ids, cutoff)}

    def dono(t):
        if t.get("coluna_kanban") == "concluida":
            return quem.get(t["id"]) or t.get("operacional_id")
        return t.get("operacional_id")

    # Em Produto a task pode ter vários responsáveis: cada um vê só a sua parte.
    divisao = divisao_de_pontos(client, projeto_id, tasks)

    def minha_parte(t):
        return sum(p for op, p in partes(t, dono(t), divisao) if op in ids)

    minhas = [t for t in tasks if any(op in ids for op, _ in partes(t, dono(t), divisao))]

    # ── Entrega ──────────────────────────────────────────────────────────
    concluidos = alocados = 0
    for t in minhas:
        if t.get("extra") and not (v2 and _conta_na_entrega(t) and t.get("coluna_kanban") == "concluida"):
            continue
        pontos = minha_parte(t)
        if t.get("coluna_kanban") == "concluida":
            concluidos += pontos
            alocados += pontos
            out["entrega"].append(_evento(
                _iso(quando_concluiu.get(t["id"])), sid, titulo[t["id"]],
                "Task extra concluída" if t.get("extra") else "Concluída",
                pontos=pontos, efeito=f"+{pontos} pts entregues", tom="pos",
            ))
        elif _aguardando_cliente(t):
            out["entrega"].append(_evento(
                None, sid, titulo[t["id"]], "Esperando o cliente",
                efeito=f"{pontos} pts fora da conta", conta=False, nota="Task travada pelo cliente não conta contra a pessoa.",
            ))
        else:
            alocados += pontos
            out["entrega"].append(_evento(
                None, sid, titulo[t["id"]], "Não concluída na sprint",
                pontos=0, efeito=f"faltaram {pontos} pts", tom="neg",
            ))
    for p in penalidades:
        if p["operacional_id"] not in ids:
            continue
        pts_task = next((t.get("pontos") or 0 for t in tasks if t["id"] == p["task_id"]), 0)
        fracao = round(-p["pontos"] / pts_task * 100) if pts_task else None
        out["entrega"].append(_evento(
            _iso(travou_em.get(p["task_id"])), sid, titulo.get(p["task_id"], "Task"), "Travou: passou do tempo esperado",
            pontos=p["pontos"], efeito=f"{p['pontos']:+.2f} pts".replace(".", ","), tom="neg",
            nota=f"Desconto de {fracao}% dos pontos da task, que cresce com o tempo travada até concluir." if fracao is not None else None,
        ))
    if linha.get("entrega_modo") != "PONTOS_RELATIVO":
        sobra_aloc = (linha.get("entrega_pontos_alocados") or 0) - alocados
        if sobra_aloc > 0:
            out["entrega"].append(_evento(
                fim, sid, "Tasks que saíram da sprint depois do fechamento", "Continuam contando como não entregues",
                pontos=0, efeito=f"faltaram {sobra_aloc} pts", tom="neg",
                nota="Task pendente levada para outra sprint ou reatribuída depois do fechamento não apaga a falta.",
            ))

    # ── Bônus ────────────────────────────────────────────────────────────
    for t in minhas:
        if sem_regua1:
            break
        if t.get("extra") and t.get("coluna_kanban") == "concluida" and not t.get("inovacao"):
            pts = t.get("pontos") or 0
            out["bonus"].append(_evento(
                _iso(quando_concluiu.get(t["id"])), sid, titulo[t["id"]], "Task extra concluída",
                pontos=pts, efeito=f"+{pts} pts de bônus", tom="pos",
            ))
    for prop in _bonus_inovacao_da_sprint(client, sid):
        if prop["operacional_id"] in ids:
            out["bonus"].append(_evento(
                fim, sid, titulo.get(prop.get("task_id"), "Proposta de melhoria"), "Proposta de melhoria aprovada",
                pontos=prop["esforco"] * 0.5, efeito=f"esforço {prop['esforco']} × 0,5", tom="pos",
                conta=not regua_b, nota="A régua B não tem bônus." if regua_b else None,
            ))

    # ── Qualidade ────────────────────────────────────────────────────────
    for t in minhas:
        if t.get("coluna_kanban") != "concluida":
            continue
        quando = quando_concluiu.get(t["id"])
        depois = _depois_do_fechamento(quando, fim)
        out["qualidade"].append(_evento(
            _iso(quando), sid, titulo[t["id"]], "Task concluída",
            efeito="conta 1 task entregue", conta=not depois,
            nota="Concluída depois do fechamento: não entrou na Qualidade desta sprint." if depois else None,
        ))
    if tasks:
        for r in (
            client.table("task_reaberturas").select("task_id, operacional_id, motivo, timestamp")
            .in_("task_id", [t["id"] for t in tasks]).execute().data or []
        ):
            if r.get("operacional_id") not in ids or not _no_periodo(r.get("timestamp"), cutoff, None):
                continue
            depois = _depois_do_fechamento(r.get("timestamp"), fim)
            out["qualidade"].append(_evento(
                _iso(r.get("timestamp")), sid, titulo.get(r["task_id"], "Task"), "Reaberta",
                efeito="1 reabertura", tom="neg", conta=not depois,
                nota=("Depois do fechamento: conta na sprint seguinte." if depois else (r.get("motivo") or None)),
            ))
    for c in (
        client.table("commit_qualidade").select("commit_hash, task_id, operacional_id, nota, evidencia, criado_em")
        .eq("projeto_id", projeto_id).in_("operacional_id", list(ids)).execute().data or []
    ):
        if not _no_periodo(c.get("criado_em"), cutoff, fim):
            continue
        nota = c.get("nota") or 0
        out["qualidade"].append(_evento(
            _iso(c.get("criado_em")), sid, f"Commit {str(c.get('commit_hash') or '')[:7]}", "Commit avaliado",
            efeito=f"nota {nota} de 10", tom="pos" if nota >= 7 else "neg" if nota < 5 else "neutro",
            conta=not sem_regua1,
            nota="A nota dos commits não entra na Qualidade nesta régua." if sem_regua1 else c.get("evidencia"),
        ))

    # ── Autonomia ────────────────────────────────────────────────────────
    for t in tasks:
        resolvido_em = t.get("bloqueado_resolvido_em")
        if t.get("operacional_id") not in ids or not _no_periodo(resolvido_em, cutoff, None):
            continue
        depois = _depois_do_fechamento(resolvido_em, fim)
        propria = t.get("bloqueado_resolvido_por") == "operacional"
        out["autonomia"].append(_evento(
            _iso(resolvido_em), sid, titulo[t["id"]],
            "Bloqueio resolvido pela própria pessoa" if propria else "Bloqueio resolvido pelo gerente",
            efeito="resolveu sozinha" if propria else "precisou de ajuda", tom="pos" if propria else "neg",
            conta=not depois and not sem_regua1,
            nota=(
                "Bloqueio não pesa na nota nesta régua." if sem_regua1
                else "Depois do fechamento: conta na sprint seguinte." if depois else None
            ),
        ))

    # Eventos de task de sprint anterior que caíram nesta (reabertura/bloqueio tardio).
    for ev in (
        client.table("eventos_pontuacao_tardios").select("operacional_id, dimensao, task_id, criado_em")
        .eq("sprint_id_alvo", sid).execute().data or []
    ):
        if ev["operacional_id"] not in ids:
            continue
        nome = ev.get("task_id")
        if nome and nome not in titulo:
            achou = client.table("tasks").select("id, titulo").eq("id", nome).execute().data or []
            titulo[nome] = (achou[0].get("titulo") if achou else None) or "Task"
        task_nome = titulo.get(nome, "Task de sprint anterior")
        if ev["dimensao"] == "qualidade_reaberturas":
            out["qualidade"].append(_evento(
                _iso(ev.get("criado_em")), sid, task_nome, "Reaberta (task de sprint anterior)", efeito="1 reabertura", tom="neg",
            ))
        elif ev["dimensao"] == "autonomia_bloqueios_resolvidos_proprio":
            out["autonomia"].append(_evento(
                _iso(ev.get("criado_em")), sid, task_nome, "Bloqueio resolvido pela própria pessoa (task de sprint anterior)",
                efeito="resolveu sozinha", tom="pos", conta=not sem_regua1,
            ))
        elif ev["dimensao"] == "autonomia_bloqueios_totais":
            out["autonomia"].append(_evento(
                _iso(ev.get("criado_em")), sid, task_nome, "Bloqueio (task de sprint anterior)", efeito="1 bloqueio",
                conta=not sem_regua1,
            ))

    # ── Gerente (e pergunta 3 na Autonomia) ──────────────────────────────
    avals = (
        client.table("avaliacoes_gerente").select("*").eq("sprint_id", sid).in_("operacional_id", list(ids)).execute().data or []
    )
    for aval in avals:
        respostas = {c: aval.get(c) for c in PERGUNTAS}
        # Régua 1: a pergunta 3 conta só em Autonomia (services/performance.py::_media_gerente).
        # Régua 2: entra na média; pergunta marcada "não se aplicou" (vazia) fica fora.
        notas = [v for c, v in respostas.items() if v is not None and (v2 or c != "resposta_3")]
        media = round(sum(notas) / len(notas), 2) if notas else None
        out["gerente"].append(_evento(
            _iso(aval.get("criado_em")), sid, "Avaliação do gerente", "Respondeu o questionário da sprint",
            efeito=f"média {media:g} de 5".replace(".", ",") if media is not None else None,
            tom="pos" if (media or 0) >= 4 else "neg" if (media or 0) < 3 else "neutro",
            conta=not regua_b, nota="A régua B não usa a avaliação do gerente." if regua_b else None,
            extra={"respostas": respostas},
        ))
        if not sem_regua1:
            out["autonomia"].append(_evento(
                _iso(aval.get("criado_em")), sid, "Avaliação do gerente", 'Pergunta 3: "destravou sozinha antes de te escalar?"',
                efeito=f"{aval.get('resposta_3')} de 5", tom="pos" if (aval.get("resposta_3") or 0) >= 4 else "neg" if (aval.get("resposta_3") or 0) < 3 else "neutro",
            ))
        for ed in (
            client.table("avaliacoes_gerente_edicoes").select("antes, depois, motivo, criado_em")
            .eq("avaliacao_id", aval["id"]).execute().data or []
        ):
            antes, depois = ed.get("antes") or {}, ed.get("depois") or {}
            mudou = [
                f"pergunta {i + 1}: {antes.get(c)} → {depois.get(c)}"
                for i, c in enumerate(PERGUNTAS)
                if antes.get(c) != depois.get(c)
            ]
            out["gerente"].append(_evento(
                _iso(ed.get("criado_em")), sid, "Avaliação editada", "; ".join(mudou) or "Edição sem mudança de nota",
                nota=ed.get("motivo"),
            ))
