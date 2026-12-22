"""Monta a visão de Projeto de Produto a partir de DadosProduto (função pura).

Tudo o que a tela mostra e é calculado (semanas, datas das sprints, atrasadas,
travadas, "Precisa de atenção", Próxima entrega e Agenda) sai daqui, para ficar
num só lugar e com teste. A tela só desenha.
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta

from services.produto.dados import DadosProduto
from services.produto.pontos import partes_da_task
from services.produto.semanas import Semana, contagem, distribuir, eh_recesso, semanas_do_contrato

DIAS = ("seg", "ter", "qua", "qui", "sex", "sáb", "dom")
MESES = ("janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho",
         "agosto", "setembro", "outubro", "novembro", "dezembro")
STATUS_ENTREGAVEL = {"nao_iniciada": "ni", "em_andamento": "and", "em_ajuste": "and", "concluida": "ok"}
LIMITE_TASKS_NO_DIA = 2  # com mais que isso no mesmo dia, viram um item só


def _data(v) -> date | None:
    if not v:
        return None
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    try:
        return date.fromisoformat(str(v)[:10])
    except ValueError:
        return None


def _iso(d: date | None) -> str | None:
    return d.isoformat() if d else None


def dm(d: date) -> str:
    return f"{d.day:02d}/{d.month:02d}"


def _hora(v) -> str | None:
    if not v:
        return None
    if isinstance(v, time):
        return v.strftime("%H:%M")
    return str(v)[:5]


def travada(task: dict) -> bool:
    """Decisão 2026-12-19: travamento automático sem liberação manual, ou bloqueio."""
    return bool(task.get("bloqueado")) or (bool(task.get("travado_automatico")) and not task.get("travado_override"))


def _rotulo_semana(seg: date, sex: date) -> str:
    if seg.month == sex.month:
        return f"{_dia1(seg)} a {_dia1(sex)} de {MESES[seg.month - 1]}"
    return f"{_dia1(seg)} de {MESES[seg.month - 1]} a {_dia1(sex)} de {MESES[sex.month - 1]}"


def _dia1(d: date) -> str:
    return "1º" if d.day == 1 else str(d.day)


def montar(dados: DadosProduto, hoje: date) -> dict:
    proj, extra = dados.projeto, dados.extra
    pp = extra.get("projeto") or {}
    nomes = {o["id"]: o.get("nome") or "" for o in dados.operacionais}

    recesso = None
    ri, rf = _data(pp.get("recesso_inicio")), _data(pp.get("recesso_fim"))
    if ri and rf:
        recesso = (ri, rf)

    # ---- sprints e semanas
    ps = {r["sprint_id"]: r for r in extra.get("sprints", [])}
    sprints = sorted(dados.sprints, key=lambda s: s.get("numero") or 0)
    semanas = semanas_do_contrato(_data(proj.get("data_inicio")), _data(proj.get("data_fim_contratada")), recesso)
    por_sprint = distribuir(semanas, [(s["numero"], (ps.get(s["id"]) or {}).get("qtd_semanas")) for s in sprints])

    fechada = {s["id"]: bool(s.get("avaliacao_completa_em") or (ps.get(s["id"]) or {}).get("fechada_em")) for s in sprints}
    abertas = [s for s in sprints if s.get("iniciada") and not fechada[s["id"]]]
    atual = abertas[0] if abertas else next((s for s in sprints if not fechada[s["id"]]), None)

    # ---- tasks
    extra_task = {r["task_id"]: r for r in extra.get("tasks", [])}
    tasks_out: dict[str, dict] = {}
    for t in dados.tasks:
        et = extra_task.get(t["id"]) or {}
        resp = dados.responsaveis.get(t["id"]) or ([t["operacional_id"]] if t.get("operacional_id") else [])
        prazo = _data(et.get("prazo"))
        concluida = t.get("coluna_kanban") == "concluida"
        tasks_out[t["id"]] = {
            "prazo": _iso(prazo),
            "prazo_origem": et.get("prazo_origem"),
            "depende_cliente": bool(et.get("depende_cliente")),
            "responsaveis": [{"operacional_id": op, "nome": nomes.get(op, ""), "pontos": p}
                             for op, p in partes_da_task(t.get("pontos") or 0, resp)],
            "travada": travada(t),
            "atrasada": bool(prazo and not concluida and prazo < hoje),
            "concluida_em": (dados.concluida_em.get(t["id"]) or "")[:10] or None,
        }

    # ---- entregáveis (funcionalidades com sprint_alvo = número da sprint; sprint_alvo é texto)
    pe = {r["funcionalidade_id"]: r for r in extra.get("entregaveis", [])}
    tasks_por_func: dict[str, list[dict]] = {}
    for t in dados.tasks:
        if t.get("funcionalidade_id"):
            tasks_por_func.setdefault(t["funcionalidade_id"], []).append(t)

    def entregavel(f: dict) -> dict:
        ts = tasks_por_func.get(f["id"], [])
        e = pe.get(f["id"]) or {}
        pessoas: dict[str, int] = {}
        for t in ts:
            for r in tasks_out[t["id"]]["responsaveis"]:
                pessoas[r["nome"]] = pessoas.get(r["nome"], 0) + r["pontos"]
        return {
            "id": f["id"], "codigo": f.get("id_funcional") or "", "titulo": f.get("titulo") or "",
            "criterios": f.get("criterios_aceite") or [], "prioridade": f.get("prioridade"),
            "status": STATUS_ENTREGAVEL.get(f.get("status") or "", "ni"),
            "responsavel": f.get("responsavel") or None,
            "pessoas_das_tasks": [n for n, _ in sorted(pessoas.items(), key=lambda x: -x[1]) if n],
            "aprovada_em": _iso(_data(f.get("aprovada_em"))),
            "prazo": _iso(_data(e.get("prazo"))), "link": e.get("link_arquivo") or None,
            "tasks_total": len(ts), "tasks_concluidas": sum(1 for t in ts if t.get("coluna_kanban") == "concluida"),
        }

    funcs_por_sprint: dict[str, list[dict]] = {}
    for f in sorted(dados.funcionalidades, key=lambda f: f.get("id_funcional") or ""):
        alvo = str(f.get("sprint_alvo") or "").strip()
        if alvo:
            funcs_por_sprint.setdefault(alvo, []).append(f)

    checklist: dict[str, list[dict]] = {}
    for c in sorted(extra.get("checklist", []), key=lambda c: c.get("ordem") or 0):
        checklist.setdefault(c["sprint_id"], []).append({"id": c["id"], "texto": c["texto"], "feito": bool(c.get("feito"))})

    sprints_out = []
    for s in sprints:
        extra_s = ps.get(s["id"]) or {}
        sem = por_sprint.get(s["numero"], [])
        if fechada[s["id"]]:
            status = "fechada"
        elif atual and s["id"] == atual["id"]:
            status = "atual"
        elif s.get("iniciada"):
            status = "aberta"
        else:
            status = "futura"
        sprints_out.append({
            "id": s["id"], "numero": s["numero"], "nome": extra_s.get("nome") or None, "status": status,
            "qtd_semanas": extra_s.get("qtd_semanas"),
            "inicio": _iso(sem[0].segunda) if sem else None, "fim": _iso(sem[-1].sexta) if sem else None,
            "semanas": [{"segunda": _iso(w.segunda), "sexta": _iso(w.sexta), "tem_recesso": bool(w.dias_recesso)} for w in sem],
            "aceite": {"enviada_em": _iso(_data(extra_s.get("aceite_enviada_em"))),
                       "prazo": _iso(_data(extra_s.get("aceite_prazo"))),
                       "aceita_em": _iso(_data(extra_s.get("aceite_aceita_em")))},
            "checklist": checklist.get(s["id"], []),
            "entregaveis": [entregavel(f) for f in funcs_por_sprint.get(str(s["numero"]), [])],
        })

    # ---- Próxima entrega: fim da sprint atual
    proxima = None
    if atual:
        sem = por_sprint.get(atual["numero"], [])
        if sem:
            proxima = {"sprint_numero": atual["numero"], "fim": _iso(sem[-1].sexta), "dias": (sem[-1].sexta - hoje).days}
        else:
            proxima = {"sprint_numero": atual["numero"], "fim": None, "dias": None}

    # ---- "Precisa de atenção": atrasadas, travadas e sem responsável saem sozinhos
    ts_por_id = {t["id"]: t for t in dados.tasks}
    atencao_auto = []
    atrasadas = [i for i, x in tasks_out.items() if x["atrasada"]]
    if atrasadas:
        por_data: dict[str, int] = {}
        for i in atrasadas:
            por_data[tasks_out[i]["prazo"]] = por_data.get(tasks_out[i]["prazo"], 0) + 1
        atencao_auto.append({
            "tipo": "late", "quantidade": len(atrasadas),
            "detalhe": " · ".join(f"{n} com prazo em {dm(date.fromisoformat(d))}" for d, n in sorted(por_data.items())),
        })
    trav = [i for i, x in tasks_out.items() if x["travada"]]
    if trav:
        abertas_trav = sum(1 for i in trav if ts_por_id[i].get("coluna_kanban") != "concluida")
        atencao_auto.append({"tipo": "trav", "quantidade": len(trav), "detalhe": f"{abertas_trav} em aberto"})
    orfas = [t for t in dados.tasks if not tasks_out[t["id"]]["responsaveis"] and t.get("coluna_kanban") != "concluida"]
    if orfas:
        atencao_auto.append({"tipo": "sem", "quantidade": len(orfas), "detalhe": " · ".join(t.get("titulo") or "" for t in orfas)})

    # ---- Agenda: semanas do contrato com o que aparece sozinho
    eventos = sorted(extra.get("eventos", []), key=lambda e: (str(e.get("data")), str(e.get("hora") or "")))
    ev_por_dia: dict[str, list[dict]] = {}
    for e in eventos:
        ev_por_dia.setdefault(str(e["data"])[:10], []).append(
            {"tipo": e["tipo"], "hora": _hora(e.get("hora")), "titulo": e["titulo"], "detalhe": e.get("detalhe") or None, "evento_id": e["id"]}
        )
    fim_sprint = {sem[-1].sexta: n for n, sem in por_sprint.items() if sem}
    nome_sprint = {s["numero"]: (ps.get(s["id"]) or {}).get("nome") for s in sprints}
    ck_dia = pp.get("checkpoint_dia")
    ck_desde = _data(pp.get("checkpoint_desde"))

    def itens_do_dia(d: date, rec: bool) -> list[dict]:
        itens = list(ev_por_dia.get(d.isoformat(), []))
        if (ck_dia and not rec and d.weekday() == int(ck_dia) - 1 and (not ck_desde or d >= ck_desde)):
            itens.append({"tipo": "cliente", "hora": _hora(pp.get("checkpoint_hora")), "titulo": "Checkpoint",
                          "detalhe": pp.get("checkpoint_com_quem") or None, "gerado": "checkpoint"})
        if d in fim_sprint:
            n = fim_sprint[d]
            itens.append({"tipo": "entrega", "hora": "Fim da sprint", "gerado": "fim_sprint",
                          "titulo": f"Fim da Sprint {n}" + (f" · {nome_sprint.get(n)}" if nome_sprint.get(n) else ""), "detalhe": None})
        for t in dados.tasks:
            x = tasks_out[t["id"]]
            if x["concluida_em"] == d.isoformat():
                itens.append({"tipo": "task", "hora": "Task concluída", "titulo": t.get("titulo") or "",
                              "detalhe": " e ".join(r["nome"] for r in x["responsaveis"]) or None, "gerado": "task_concluida"})
        vencem = [t for t in dados.tasks if tasks_out[t["id"]]["prazo"] == d.isoformat() and t.get("coluna_kanban") != "concluida"]
        if len(vencem) > LIMITE_TASKS_NO_DIA:
            itens.append({"tipo": "task", "hora": "Prazo de tasks", "titulo": f"{len(vencem)} tasks em aberto vencem neste dia",
                          "detalhe": "Abra o quadro para ver quais", "gerado": "prazo_tasks"})
        else:
            for t in vencem:
                quem = " e ".join(r["nome"] for r in tasks_out[t["id"]]["responsaveis"])
                itens.append({"tipo": "task", "hora": "Prazo da task", "titulo": t.get("titulo") or "",
                              "detalhe": quem or "sem responsável", "gerado": "prazo_task"})
        return itens

    def rotulo_sprint(w: Semana) -> str:
        if w.recesso_inteiro:
            return "Recesso"
        resto = f" · recesso a partir de {dm(w.dias_recesso[0])}" if w.dias_recesso else ""
        if w.sprint_numero is not None:
            return f"Sprint {w.sprint_numero} · semana {w.indice_na_sprint}{resto}"
        return "Semana do contrato ainda sem sprint" + resto

    agenda = []
    for w in semanas:
        dias = []
        for i in range(5):
            d = w.segunda + timedelta(days=i)
            rec = eh_recesso(d, recesso)
            dias.append({"data": d.isoformat(), "dia": DIAS[i], "recesso": rec, "itens": itens_do_dia(d, rec)})
        agenda.append({"segunda": w.segunda.isoformat(), "rotulo": _rotulo_semana(w.segunda, w.sexta),
                       "sprint": rotulo_sprint(w), "dias": dias})

    links = sorted(extra.get("links", []), key=lambda l: ["figjam", "prototipo", "business_case", "drive"].index(l["tipo"]))
    return {
        "ativo": dados.ativo,
        "hoje": hoje.isoformat(),
        "projeto": {
            "decisor": pp.get("decisor"),
            "decisor_ativo": bool(pp.get("decisor_ativo")),
            "pontos_focais": pp.get("pontos_focais"),
            "contrato_inicio": _iso(_data(proj.get("data_inicio"))),
            "contrato_fim": _iso(_data(proj.get("data_fim_contratada"))),
            "recesso_inicio": _iso(ri), "recesso_fim": _iso(rf),
            "aceite_quem": pp.get("aceite_quem"), "aceite_dias_uteis": pp.get("aceite_dias_uteis"),
            "checkpoint": ({"dia": ck_dia, "hora": _hora(pp.get("checkpoint_hora")),
                            "com_quem": pp.get("checkpoint_com_quem"), "desde": _iso(ck_desde)} if ck_dia else None),
            "drive": ({"pasta_id": pp["drive_pasta_id"], "pasta_nome": pp.get("drive_pasta_nome")}
                      if pp.get("drive_pasta_id") else None),
            "tec_acessos": pp.get("tec_acessos"), "tec_lacunas": pp.get("tec_lacunas"),
        },
        "links": [{"id": l.get("id") or l["tipo"], "tipo": l["tipo"], "url": l["url"]} for l in links],
        "semanas": contagem(semanas),
        "sprints": sprints_out,
        "tasks": tasks_out,
        "proxima_entrega": proxima,
        "atencao_auto": atencao_auto,
        "atencao": [a for a in extra.get("atencao", []) if not a.get("resolvido_em")],
        "eventos": [{**e, "data": str(e["data"])[:10], "hora": _hora(e.get("hora"))} for e in eventos],
        "combinados": sorted(extra.get("combinados", []), key=lambda c: c.get("ordem") or 0),
        "sistemas": sorted(extra.get("sistemas", []), key=lambda c: c.get("ordem") or 0),
        "agenda": agenda,
    }
