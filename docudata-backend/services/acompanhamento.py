"""Painel de acompanhamento dos projetos, agrupado por gerente (Rodada B1, entrega 2).

Tudo que calcula é função pura sobre dicts já carregados; `montar_acompanhamento`
só lê em lote e monta as entradas.
"""
from datetime import datetime, timedelta, timezone
from statistics import quantiles

from routers.painel import calcular_bloco_a
from services.status_projeto import ORDEM_STATUS, diagnostico, motivos, sinais_do_projeto, status_de
from services import piso as piso_svc
from services.acesso import gerentes_por_projeto
from services.metas import _lotes, funcionalidade_entregue, metas_das_sprints, resultado_meta
from services.paralelo import em_paralelo
from services.supabase_paginacao import ler_tudo

SEM_GERENTE = "Sem gerente"
SUBAREAS_CITI = ["dados", "dev"]  # "todos" no acompanhamento; o PTA nunca entra
ORDEM_COLUNA = {"em_andamento": 0, "pendente_aprovacao": 1, "planejado": 2, "concluida": 3}
SPRINTS_NO_MAPA = 6
JANELA_P85_DIAS = 30


# ── funções puras ──

def pct_tasks(tasks_da_func: list[dict]) -> float | None:
    tasks = [t for t in tasks_da_func if not t.get("extra")]
    if not tasks:
        return None
    concluidas = sum(1 for t in tasks if t.get("coluna_kanban") == "concluida")
    return round(concluidas / len(tasks) * 100, 1)


def previsto_de(tasks_da_sprint: list[dict]) -> int:
    """Mesma regra de services/previsto_sprint.py::previsto_da_sprint, sobre tasks já carregadas."""
    planejado = sum(t["pontos"] for t in tasks_da_sprint if not t.get("extra") and t.get("prevista_no_inicio"))
    surgiu = sum(
        t["pontos"] for t in tasks_da_sprint
        if not t.get("extra") and t.get("surgiu_na_sprint") and not t.get("prevista_no_inicio")
    )
    return planejado + surgiu


def spi_de(tasks_da_sprint: list[dict]) -> float | None:
    previsto = previsto_de(tasks_da_sprint)
    if previsto <= 0:
        return None
    realizado = sum(
        t["pontos"] for t in tasks_da_sprint if t.get("coluna_kanban") == "concluida" and not t.get("extra")
    )
    return round(realizado / previsto, 3)


def previsto_da_pessoa(tasks_dela: list[dict], tasks_da_sprint: list[dict]) -> float:
    """Previsto de uma pessoa, na regra de `progresso_da_sprint`. Ter foto do início é decisão da
    sprint, não da pessoa: só assim a soma das pessoas fecha com o total do projeto."""
    if previsto_de(tasks_da_sprint) > 0:
        return previsto_de(tasks_dela)
    return sum(t.get("pontos") or 0 for t in tasks_dela if not t.get("extra"))


def progresso_da_sprint(tasks_da_sprint: list[dict]) -> dict:
    """Quanto do planejado da sprint já foi feito, em pontos e em tasks.

    Previsto segue a regra do SPI (foto do início + o que surgiu); sprint sem foto
    (iniciada antes da regra) usa a soma das tasks normais. Extras ficam fora dos
    pontos, mas entram na contagem de tasks por coluna."""
    normais = [t for t in tasks_da_sprint if not t.get("extra")]
    previsto = previsto_de(normais)
    if previsto <= 0:
        previsto = sum(t.get("pontos") or 0 for t in normais)
    concluido = sum(t.get("pontos") or 0 for t in normais if t.get("coluna_kanban") == "concluida")
    por_coluna = {"planejado": 0, "em_andamento": 0, "pendente_aprovacao": 0, "concluida": 0}
    for t in tasks_da_sprint:
        col = t.get("coluna_kanban") or "planejado"
        por_coluna[col] = por_coluna.get(col, 0) + 1
    return {
        "pts_previstos": previsto, "pts_concluidos": concluido,
        "pct": round(concluido / previsto * 100, 1) if previsto > 0 else None,
        "tasks_total": len(tasks_da_sprint), "tasks_planejadas": por_coluna["planejado"],
        "tasks_em_andamento": por_coluna["em_andamento"], "tasks_aguardando": por_coluna["pendente_aprovacao"],
        "tasks_concluidas": por_coluna["concluida"], "extras": sum(1 for t in tasks_da_sprint if t.get("extra")),
        "travadas": sum(1 for t in tasks_da_sprint if t.get("travado_automatico") and t.get("coluna_kanban") != "concluida"),
    }


def p85(valores: list[float]) -> float | None:
    if not valores:
        return None
    if len(valores) == 1:
        return round(valores[0], 1)
    return round(quantiles(valores, n=100)[84], 1)


def escolher_sprints(sprints: list[dict]) -> tuple[dict | None, list[dict], dict | None]:
    """(atual, próximas, última fechada)."""
    iniciadas = [s for s in sprints if s.get("iniciada") is not False]
    atual = max(iniciadas, key=lambda s: s["numero"]) if iniciadas else None
    proximas = sorted((s for s in sprints if s.get("iniciada") is False), key=lambda s: s["numero"])
    fechadas = [s for s in sprints if s.get("avaliacao_completa_em")]
    ultima = max(fechadas, key=lambda s: s["numero"]) if fechadas else None
    return atual, proximas, ultima


def _ref(s: dict) -> dict:
    return {"id": s["id"], "numero": s["numero"], "fechada": bool(s.get("avaliacao_completa_em"))}


def _aprovada(f: dict) -> bool:
    return f.get("status") == "concluida" and bool(f.get("aprovada_em"))


def calcular_projeto(
    projeto: dict, sprints: list[dict], funcs: list[dict], tasks: list[dict],
    planejadas_por_sprint: dict[str, set[str]], metas: dict[str, set[str]],
    tempos_limpos_h: list[float],
) -> dict:
    """`planejadas_por_sprint`: sprint_id -> funcionalidade_ids de sprint_funcionalidades;
    `metas`: sprint_id -> meta atual; `tempos_limpos_h`: horas das tasks concluídas na janela."""
    atual, proximas, ultima = escolher_sprints(sprints)
    funcs_por_id = {f["id"]: f for f in funcs}
    tasks_por_sprint: dict[str, list[dict]] = {}
    tasks_por_func: dict[str, list[dict]] = {}
    for t in tasks:
        if t.get("sprint_id"):
            tasks_por_sprint.setdefault(t["sprint_id"], []).append(t)
        if t.get("funcionalidade_id"):
            tasks_por_func.setdefault(t["funcionalidade_id"], []).append(t)

    meta_out = {"total": 0, "entregues": 0, "batida": None, "funcionalidades": []}
    fora_da_meta: list[dict] = []
    planejado = {"funcs_planejadas": 0, "funcs_planejadas_entregues": 0, "spi": None}
    if atual is not None:
        fechada_em = atual.get("avaliacao_completa_em")
        meta = {f for f in metas.get(atual["id"], set()) if f in funcs_por_id}
        planejadas = {f for f in planejadas_por_sprint.get(atual["id"], set()) if f in funcs_por_id}
        entregues = {i for i, f in funcs_por_id.items() if funcionalidade_entregue(f, fechada_em)}
        meta_out = {
            **resultado_meta(meta, entregues),
            "funcionalidades": [
                {
                    "id": f["id"], "id_funcional": f.get("id_funcional"), "titulo": f.get("titulo"),
                    "status": f.get("status"), "aprovada": _aprovada(f),
                    "pct_tasks": pct_tasks(tasks_por_func.get(f["id"], [])),
                    "planejada_na_sprint": f["id"] in planejadas,
                }
                for f in sorted((funcs_por_id[i] for i in meta), key=lambda f: f.get("id_funcional") or "")
            ],
        }
        fora_da_meta = [
            {"id": f["id"], "id_funcional": f.get("id_funcional"), "titulo": f.get("titulo")}
            for f in sorted((funcs_por_id[i] for i in planejadas - meta), key=lambda f: f.get("id_funcional") or "")
        ]
        planejado = {
            "funcs_planejadas": len(planejadas),
            "funcs_planejadas_entregues": len(planejadas & entregues),
            "spi": spi_de(tasks_por_sprint.get(atual["id"], [])),
        }

    prazo_escopo = calcular_bloco_a(projeto, funcs, sprints)
    saude = {
        "tasks_travadas": sum(1 for t in tasks if t.get("travado_automatico") and t.get("coluna_kanban") != "concluida"),
        "wip": sum(1 for f in funcs if f.get("status") == "em_andamento"),
        "p85_horas": p85(tempos_limpos_h),
    }

    ultima_out = None
    if ultima is not None:
        meta_u = {f for f in metas.get(ultima["id"], set()) if f in funcs_por_id}
        entregues_u = {i for i, f in funcs_por_id.items() if funcionalidade_entregue(f, ultima["avaliacao_completa_em"])}
        res = resultado_meta(meta_u, entregues_u)
        ultima_out = {
            "numero": ultima["numero"], "meta_total": res["total"], "meta_entregues": res["entregues"],
            "meta_batida": res["batida"], "spi": spi_de(tasks_por_sprint.get(ultima["id"], [])),
        }

    riscos: list[str] = []
    if prazo_escopo.get("desvio_detectado"):
        riscos.append("prazo à frente do escopo")
    if ultima_out and ultima_out["meta_total"] > 0 and ultima_out["meta_entregues"] / ultima_out["meta_total"] < 0.5:
        riscos.append("meta da última sprint abaixo de 50%")
    if ultima_out and ultima_out["spi"] is not None and ultima_out["spi"] < 0.7:
        riscos.append("SPI da última sprint abaixo de 0,7")

    return {
        "id": projeto["id"], "nome": projeto.get("name"), "cliente": projeto.get("client"),
        "sprint_atual": _ref(atual) if atual else None,
        "proximas_sprints": [_ref(s) for s in proximas],
        "meta": meta_out, "planejadas_fora_da_meta": fora_da_meta, "planejado": planejado,
        "prazo_escopo": prazo_escopo, "saude": saude, "riscos": riscos, "ultima_fechada": ultima_out,
        "_total_funcs": len(funcs), "_funcs_aprovadas": sum(1 for f in funcs if _aprovada(f)),
    }


def resumo_do_grupo(projetos: list[dict]) -> dict:
    com_meta = [p for p in projetos if p["ultima_fechada"] and p["ultima_fechada"]["meta_total"] > 0]
    total_funcs = sum(p["_total_funcs"] for p in projetos)
    aprovadas = sum(p["_funcs_aprovadas"] for p in projetos)
    return {
        "projetos": len(projetos),
        "em_risco": sum(1 for p in projetos if p["riscos"]),
        "metas_fechadas": len(com_meta),
        "metas_batidas": sum(1 for p in com_meta if p["ultima_fechada"]["meta_batida"]),
        "pct_funcs_aprovadas": round(aprovadas / total_funcs * 100, 1) if total_funcs else 0.0,
    }


def agrupar_por_gerente(projetos: list[dict], pessoas_por_email: dict[str, dict]) -> list[dict]:
    """`projetos`: saída de calcular_projeto + chave `_gerente_email`."""
    grupos: dict[str, dict] = {}
    for p in projetos:
        email = (p.get("_gerente_email") or "").strip().lower()
        if email:
            pessoa = pessoas_por_email.get(email) or {}
            gerente = {"nome": pessoa.get("nome") or email, "email": email}
        else:
            email = ""
            gerente = {"nome": SEM_GERENTE, "email": None}
        grupos.setdefault(email, {"gerente": gerente, "projetos": []})["projetos"].append(p)
    saida = []
    for g in grupos.values():
        projs = sorted(g["projetos"], key=lambda p: (p["nome"] or "").casefold())
        saida.append({"gerente": g["gerente"], "resumo": resumo_do_grupo(projs),
                      "projetos": [{k: v for k, v in p.items() if not k.startswith("_")} for p in projs]})
    saida.sort(key=lambda g: (g["gerente"]["email"] is None, g["gerente"]["nome"].casefold()))
    return saida


# ── funções puras do dashboard ──

def sprints_relativas(sprints: list[dict]) -> list[dict]:
    """Até 6 sprints iniciadas, da atual (rel 0) para trás, por `numero` decrescente."""
    iniciadas = sorted((s for s in sprints if s.get("iniciada") is not False), key=lambda s: s["numero"], reverse=True)
    return [{"numero": s["numero"], "id": s["id"], "rel": -i} for i, s in enumerate(iniciadas[:SPRINTS_NO_MAPA])]


def _dt(v) -> datetime:
    d = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def _inicio_da_sprint(sprint: dict) -> datetime | None:
    if not sprint.get("data_inicio"):
        return None
    d = _dt(sprint["data_inicio"])
    return datetime(d.year, d.month, d.day, tzinfo=timezone.utc)


def janela_da_sprint(sprint: dict, anterior: dict | None, agora: datetime,
                     proxima: dict | None = None) -> tuple[datetime | None, datetime]:
    """Início: `data_inicio` 00:00 UTC; sem ela, o fechamento da anterior; sem nenhum, None.
    Fim: o que vier primeiro entre o fechamento e o início da próxima sprint; sem
    nenhum dos dois, agora. O corte na próxima evita contar a mesma aprovação em duas
    sprints: o fechamento costuma sair dias depois de a próxima ter começado, e sem
    fechamento a sprint passada engolia tudo o que foi aprovado na atual."""
    inicio = _inicio_da_sprint(sprint)
    if inicio is None and anterior and anterior.get("avaliacao_completa_em"):
        inicio = _dt(anterior["avaliacao_completa_em"])
    cortes = [c for c in (_dt(sprint["avaliacao_completa_em"]) if sprint.get("avaliacao_completa_em") else None,
                          _inicio_da_sprint(proxima) if proxima else None) if c is not None]
    return inicio, min(cortes) if cortes else agora


def features_entregues_na_janela(funcs: list[dict], inicio: datetime | None, fim: datetime) -> int | None:
    """Fechada no início, aberta no fim."""
    if inicio is None:
        return None
    return sum(1 for f in funcs if f.get("status") == "concluida" and f.get("aprovada_em") and inicio <= _dt(f["aprovada_em"]) < fim)


def variacao(atual: float | None, anterior: float | None) -> float | None:
    if atual is None or anterior is None:
        return None
    return round(atual - anterior, 2)


def mapa_do_projeto(sprints: list[dict], funcs: list[dict], tasks_por_sprint: dict[str, list[dict]],
                    metas: dict[str, set[str]], agora: datetime) -> tuple[list[dict], list[float | None], int | None, int | None]:
    """(6 posições -5..0 (a atual aberta leva `parcial`), SPI sem arredondar de cada posição, features entregues na sprint atual, idem na -1)."""
    por_numero = sorted((s for s in sprints if s.get("iniciada") is not False), key=lambda s: s["numero"])
    funcs_por_id = {f["id"]: f for f in funcs}
    por_rel = {r["rel"]: r for r in sprints_relativas(sprints)}
    posicoes: list[dict] = []
    spis_brutos: list[float | None] = []
    features: dict[int, int | None] = {}
    for rel in range(-(SPRINTS_NO_MAPA - 1), 1):
        ref = por_rel.get(rel)
        if ref is None:
            posicoes.append({"rel": rel, "numero": None, "spi": None, "meta_total": 0, "meta_entregues": 0, "meta_batida": None,
                             "parcial": False})
            spis_brutos.append(None)
            continue
        sp = next(s for s in por_numero if s["id"] == ref["id"])
        idx = por_numero.index(sp)
        anterior = por_numero[idx - 1] if idx > 0 else None
        proxima = por_numero[idx + 1] if idx + 1 < len(por_numero) else None
        fechada_em = sp.get("avaliacao_completa_em")
        if not fechada_em and proxima and _inicio_da_sprint(proxima):
            # Sprint passada sem avaliação: o que foi aprovado depois que ela acabou não é dela.
            fechada_em = _inicio_da_sprint(proxima).isoformat()
        meta = {f for f in metas.get(sp["id"], set()) if f in funcs_por_id}
        entregues = {i for i, f in funcs_por_id.items() if funcionalidade_entregue(f, fechada_em)}
        res = resultado_meta(meta, entregues)
        spi = spi_de(tasks_por_sprint.get(sp["id"], []))
        spis_brutos.append(spi)
        posicoes.append({"rel": rel, "numero": sp["numero"], "spi": round(spi, 2) if spi is not None else None,
                         "meta_total": res["total"], "meta_entregues": res["entregues"], "meta_batida": res["batida"],
                         "parcial": rel == 0 and not sp.get("avaliacao_completa_em")})
        if rel >= -1:
            inicio, fim = janela_da_sprint(sp, anterior, agora, proxima)
            features[rel] = features_entregues_na_janela(funcs, inicio, fim)
    return posicoes, spis_brutos, features.get(0), features.get(-1)


def _media(valores: list[float]) -> float | None:
    return sum(valores) / len(valores) if valores else None


def montar_kpis(itens: list[dict]) -> dict:
    """`itens`: projetos calculados com `_status`, `_feat`, `_feat_ant`, `_spi`, `_spi_ant`."""
    contagem = {s: sum(1 for i in itens if i["_status"] == s) for s in ORDEM_STATUS}
    feat = [i["_feat"] for i in itens if i["_feat"] is not None]
    spis = [i["_spi"] for i in itens if i["_spi"] is not None]
    # variações só entre os mesmos projetos: os que têm o valor na sprint atual e na -1
    par_feat = [(i["_feat"], i["_feat_ant"]) for i in itens if i["_feat"] is not None and i["_feat_ant"] is not None]
    par_spi = [(i["_spi"], i["_spi_ant"]) for i in itens if i["_spi"] is not None and i["_spi_ant"] is not None]
    medio = _media(spis)
    com_meta = [i for i in itens if i["ultima_fechada"] and i["ultima_fechada"]["meta_total"] > 0]
    return {
        "projetos": len(itens), "criticos": contagem["critico"], "atencao": contagem["atencao"],
        "sem_dados": contagem["sem_dados"], "saudaveis": contagem["saudavel"],
        "features_entregues": sum(feat) if feat else None,
        "features_entregues_var": sum(a for a, _ in par_feat) - sum(b for _, b in par_feat) if par_feat else None,
        "spi_medio": round(medio, 2) if medio is not None else None,
        "spi_medio_var": variacao(_media([a for a, _ in par_spi]), _media([b for _, b in par_spi])),
        "metas_batidas": sum(1 for i in com_meta if i["ultima_fechada"]["meta_batida"]),
        "metas_fechadas": len(com_meta),
        "projetos_sem_meta": sum(1 for i in itens if i["sprint_atual"] and i["meta"]["total"] == 0),
        "tasks_travadas": sum(i["saude"]["tasks_travadas"] for i in itens),
    }


# ── carregador em lote ──

def _em_lote(ids: list[str], consulta) -> list[dict]:
    saida: list[dict] = []
    for lote in _lotes(ids):
        saida += consulta(lote)
    return saida


def ler_projetos_da_subarea(client, subarea: str) -> list[dict]:
    def consulta():
        q = client.table("projects").select(
            "id, name, client, subarea, data_inicio, data_fim_contratada, tolerancia_desvio_pontos, gerente_email, is_delivered")
        q = q.in_("subarea", SUBAREAS_CITI) if subarea == "todos" else q.eq("subarea", subarea)
        return q.order("id")

    return ler_tudo(consulta)


def escolher_carteira(projetos: list[dict], vinculados: dict[str, list[dict]], gerente_email: str | None = None,
                      visiveis: set[str] | None = None, projeto_id: str | None = None) -> tuple[list[dict], list[dict]]:
    """(carteira antes do filtro de gerente, projetos escolhidos). Grava o gerente do vínculo em cada projeto."""
    # Antes de qualquer conta: KPIs, fila, grupos e lista de gerentes saem só do que a pessoa alcança.
    if visiveis is not None:
        projetos = [p for p in projetos if p["id"] in visiveis]
    # Projeto já entregue não tem mais ritmo nem prazo a acompanhar; só aparece se for pedido pelo id.
    if not projeto_id:
        projetos = [p for p in projetos if not p.get("is_delivered")]
    # O gerente do projeto vem dos vínculos (projeto_gerentes); o e-mail de lembrete
    # antigo só vale quando não há vínculo.
    for p in projetos:
        lista = vinculados.get(p["id"])
        if lista:
            p["gerente_email"] = lista[0]["email"]
    carteira = projetos
    if gerente_email:
        alvo = gerente_email.strip().lower()
        projetos = [p for p in projetos
                    if ((p.get("gerente_email") or "").strip().lower() == "" if alvo == "sem"
                        else (p.get("gerente_email") or "").strip().lower() == alvo)]
    if projeto_id:
        projetos = [p for p in projetos if p["id"] == projeto_id]
    return carteira, projetos


def carregar_projetos(client, subarea: str, agora: datetime | None = None,
                      gerente_email: str | None = None, projeto_id: str | None = None,
                      visiveis: set[str] | None = None) -> tuple[list[dict], list[dict], dict[str, dict]]:
    """Lê tudo em lote. Devolve (projetos calculados já filtrados, gerentes da subárea, pessoas por email)."""
    agora = agora or datetime.now(timezone.utc)
    corte = agora - timedelta(days=JANELA_P85_DIAS)
    # Quatro leituras que não dependem uma da outra: em paralelo, vale só a mais lenta.
    projetos, vinculados, aprend, pessoas = em_paralelo(
        lambda: ler_projetos_da_subarea(client, subarea),
        lambda: gerentes_por_projeto(client),
        lambda: ler_tudo(lambda: client.table("task_aprendizado")
                         .select("task_id, tempo_limpo_s, concluida_em, excluida")
                         .gte("concluida_em", corte.isoformat()).eq("excluida", False)
                         .order("task_id").order("concluida_em")),
        lambda: ler_tudo(lambda: client.table("pessoa").select("id, nome, email").order("id")),
    )
    todos, projetos = escolher_carteira(projetos, vinculados, gerente_email, visiveis, projeto_id)
    pids = [p["id"] for p in projetos]

    sprints, funcs, tasks = em_paralelo(
        lambda: _em_lote(pids, lambda l: ler_tudo(lambda: client.table("sprints")
                         .select("id, project_id, numero, iniciada, data_inicio, data_fim, avaliacao_completa_em")
                         .in_("project_id", l).order("id"))),
        lambda: _em_lote(pids, lambda l: ler_tudo(lambda: client.table("funcionalidades")
                         .select("id, project_id, id_funcional, titulo, status, aprovada_em")
                         .in_("project_id", l).order("id"))),
        lambda: _em_lote(pids, lambda l: ler_tudo(lambda: client.table("tasks")
                         .select("id, project_id, sprint_id, funcionalidade_id, operacional_id, coluna_kanban, extra, pontos, "
                                 "travado_automatico, prevista_no_inicio, surgiu_na_sprint")
                         .in_("project_id", l).order("id"))),
    )

    sprints_por_proj: dict[str, list[dict]] = {}
    for s in sprints:
        sprints_por_proj.setdefault(s["project_id"], []).append(s)
    atuais = [a["id"] for a in (escolher_sprints(v)[0] for v in sprints_por_proj.values()) if a]
    fechadas = [u["id"] for u in (escolher_sprints(v)[2] for v in sprints_por_proj.values()) if u]
    no_mapa = [r["id"] for v in sprints_por_proj.values() for r in sprints_relativas(v)]
    sprint_ids = list(dict.fromkeys(atuais + fechadas + no_mapa))

    metas, sf = em_paralelo(
        lambda: metas_das_sprints(client, sprint_ids),
        lambda: _em_lote(atuais, lambda l: ler_tudo(lambda: client.table("sprint_funcionalidades")
                         .select("sprint_id, funcionalidade_id").in_("sprint_id", l).order("id"))),
    )
    planejadas: dict[str, set[str]] = {}
    for r in sf:
        planejadas.setdefault(r["sprint_id"], set()).add(r["funcionalidade_id"])

    projeto_da_task = {t["id"]: t["project_id"] for t in tasks}
    horas: dict[str, list[float]] = {}
    for a in aprend:
        if a["task_id"] not in projeto_da_task or a.get("excluida") or a.get("tempo_limpo_s") is None or not a.get("concluida_em"):
            continue
        dt = datetime.fromisoformat(str(a["concluida_em"]).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        if dt >= corte:
            horas.setdefault(projeto_da_task[a["task_id"]], []).append(a["tempo_limpo_s"] / 3600)

    for p in pessoas:
        p["nome"] = " ".join((p.get("nome") or "").split())
    por_email = {(p.get("email") or "").lower(): p for p in pessoas}

    funcs_por_proj: dict[str, list[dict]] = {}
    for f in funcs:
        funcs_por_proj.setdefault(f["project_id"], []).append(f)
    tasks_por_proj: dict[str, list[dict]] = {}
    for t in tasks:
        tasks_por_proj.setdefault(t["project_id"], []).append(t)

    calculados = []
    for p in projetos:
        sps, ts = sprints_por_proj.get(p["id"], []), tasks_por_proj.get(p["id"], [])
        c = calcular_projeto(p, sps, funcs_por_proj.get(p["id"], []), ts, planejadas, metas, horas.get(p["id"], []))
        por_sprint: dict[str, list[dict]] = {}
        for t in ts:
            if t.get("sprint_id"):
                por_sprint.setdefault(t["sprint_id"], []).append(t)
        atual_id = c["sprint_atual"]["id"] if c["sprint_atual"] else None
        c["_progresso"] = progresso_da_sprint(por_sprint.get(atual_id, [])) if atual_id else None
        c["_planejadas_ids"] = planejadas.get(atual_id, set()) if atual_id else set()
        c["_funcs"] = funcs_por_proj.get(p["id"], [])
        ids_funcs = {f["id"] for f in c["_funcs"]}
        c["_funcs_na_sprint"] = len(c["_planejadas_ids"] & ids_funcs | {
            t["funcionalidade_id"] for t in por_sprint.get(atual_id, []) if t.get("funcionalidade_id") in ids_funcs})
        mapa, spis_brutos, feat, feat_ant = mapa_do_projeto(sps, funcs_por_proj.get(p["id"], []), por_sprint, metas, agora)
        # SPI parcial da sprint aberta não vira sinal nem KPI: só sprints fechadas contam
        fechadas = [i for i, m in enumerate(mapa) if m["numero"] is not None and not m["parcial"]
                    and next(s for s in sps if s["numero"] == m["numero"]).get("avaliacao_completa_em")]
        spi_atual = mapa[fechadas[-1]]["spi"] if fechadas else None
        spi_ant = mapa[fechadas[-2]]["spi"] if len(fechadas) > 1 else None
        spis_fechadas = [spis_brutos[i] for i in reversed(fechadas)]
        sem_funcionalidades = not funcs_por_proj.get(p["id"]) and not c["prazo_escopo"].get("sem_dados")
        c["prazo_escopo"] = {**c["prazo_escopo"], "sem_funcionalidades": sem_funcionalidades}
        sinais = sinais_do_projeto({
            "spi_atual": spis_fechadas[0] if spis_fechadas else None, "spis_recentes": spis_fechadas,
            "sem_funcionalidades": sem_funcionalidades,
            "prazo_escopo": c["prazo_escopo"], "tolerancia": p.get("tolerancia_desvio_pontos"),
            "ultima_fechada": c["ultima_fechada"], "travadas": c["saude"]["tasks_travadas"],
            "tem_meta_atual": c["meta"]["total"] > 0, # Sprint com tasks já está planejada, mesmo sem funcionalidade vinculada.
            "tem_planejamento_atual": c["planejado"]["funcs_planejadas"] > 0 or bool(c["_progresso"] and c["_progresso"]["tasks_total"]),
            "tem_gerente": bool((p.get("gerente_email") or "").strip()), "tem_sprint": c["sprint_atual"] is not None,
        })
        status = status_de(sinais)
        c.update({
            "subarea": p.get("subarea") or subarea,
            "_gerente_email": p.get("gerente_email"), "_status": status, "_sinais": sinais,
            "_mapa": mapa, "_feat": feat, "_feat_ant": feat_ant, "_spi": spi_atual, "_spi_ant": spi_ant,
            "_motivos": motivos(sinais), "_diagnostico": diagnostico(status, sinais),
            "_sprints": sps, "_tasks": ts, "_gerente_nome": ((por_email.get((p.get("gerente_email") or "").strip().lower()) or {})
                                                            .get("nome") or (p.get("gerente_email") or "").strip() or None),
        })
        calculados.append(c)

    emails = sorted({(p.get("gerente_email") or "").strip().lower() for p in todos} - {""},
                    key=lambda e: ((por_email.get(e) or {}).get("nome") or e).casefold())
    gerentes = [{"nome": (por_email.get(e) or {}).get("nome") or e, "email": e} for e in emails]
    return calculados, gerentes, por_email


def montar_acompanhamento(client, subarea: str, agora: datetime | None = None, gerente_email: str | None = None,
                          visiveis: set[str] | None = None) -> dict:
    itens, gerentes, por_email = carregar_projetos(client, subarea, agora, gerente_email, visiveis=visiveis)

    def nome_do_gerente(i: dict) -> str:
        email = (i.get("_gerente_email") or "").strip().lower()
        return ((por_email.get(email) or {}).get("nome") or email) if email else SEM_GERENTE

    fila = sorted((i for i in itens if i["_status"] != "saudavel"),
                  key=lambda i: (ORDEM_STATUS[i["_status"]], -len(i["_sinais"]), (i["nome"] or "").casefold()))
    status_por_id = {i["id"]: i["_status"] for i in itens}
    por_gerente = [{
        "nome": g["gerente"]["nome"], "email": g["gerente"]["email"],
        "projetos": g["resumo"]["projetos"],
        "criticos": sum(1 for p in g["projetos"] if status_por_id[p["id"]] == "critico"),
        "atencao": sum(1 for p in g["projetos"] if status_por_id[p["id"]] == "atencao"),
        "metas_batidas": g["resumo"]["metas_batidas"], "metas_fechadas": g["resumo"]["metas_fechadas"],
    } for g in agrupar_por_gerente(itens, por_email)]
    com_datas = [i for i in itens if not i["prazo_escopo"].get("sem_dados")]
    sem_func = [i for i in com_datas if i["prazo_escopo"].get("sem_funcionalidades")]
    plotaveis = [i for i in com_datas if not i["prazo_escopo"].get("sem_funcionalidades")]
    ordenados = sorted(itens, key=lambda i: (i["nome"] or "").casefold())
    return {
        "subarea": subarea, "filtro_gerente": gerente_email, "gerentes": gerentes,
        "kpis": montar_kpis(itens),
        "fila": [{"projeto_id": i["id"], "nome": i["nome"], "gerente": nome_do_gerente(i),
                  "status": i["_status"], "motivos": i["_motivos"]} for i in fila],
        "mapa": [{"projeto_id": i["id"], "nome": i["nome"], "sprints": i["_mapa"]} for i in ordenados],
        "dispersao": {
            "pontos": [{"projeto_id": i["id"], "nome": i["nome"],
                        "pct_prazo": i["prazo_escopo"]["pct_prazo_consumido"],
                        "pct_escopo": i["prazo_escopo"]["pct_escopo_concluido"],
                        "travadas": i["saude"]["tasks_travadas"], "status": i["_status"]} for i in plotaveis],
            "sem_datas": len(itens) - len(com_datas), "sem_funcionalidades": len(sem_func),
        },
        "por_gerente": por_gerente,
        "projetos": [resumo_do_projeto(i, nome_do_gerente(i)) for i in ordenados],
    }


def _pct_prazo_escopo(pe: dict) -> tuple[float | None, float | None]:
    if pe.get("sem_dados") or pe.get("sem_funcionalidades"):
        return None, None
    return pe.get("pct_prazo_consumido"), pe.get("pct_escopo_concluido")


def resumo_do_projeto(i: dict, gerente: str) -> dict:
    """Linha do projeto na lista do acompanhamento: status, progresso da sprint atual,
    prazo × escopo, pendências e a tendência de SPI das sprints anteriores."""
    pct_prazo, pct_escopo = _pct_prazo_escopo(i["prazo_escopo"])
    return {
        "id": i["id"], "nome": i["nome"], "cliente": i.get("cliente"), "subarea": i["subarea"], "gerente": gerente,
        "status": i["_status"], "motivos": i["_motivos"], "diagnostico": i["_diagnostico"],
        "sinais": [{"codigo": s["codigo"], "texto": s["texto"]} for s in i["_sinais"]],
        "sprint_atual": i["sprint_atual"], "proximas_sprints": len(i["proximas_sprints"]),
        "progresso": i.get("_progresso"),
        "funcs_planejadas": i.get("_funcs_na_sprint", i["planejado"]["funcs_planejadas"]),
        "funcs_planejadas_entregues": i["planejado"]["funcs_planejadas_entregues"],
        "meta_total": i["meta"]["total"], "meta_entregues": i["meta"]["entregues"],
        "meta_funcionalidades": [{"id": f["id"], "id_funcional": f["id_funcional"], "titulo": f["titulo"],
                                  "aprovada": f["aprovada"], "pct_tasks": f["pct_tasks"]} for f in i["meta"]["funcionalidades"]],
        "pct_prazo": pct_prazo, "pct_escopo": pct_escopo, "travadas": i["saude"]["tasks_travadas"],
        "tendencia": [{"numero": m["numero"], "spi": m["spi"], "parcial": m["parcial"], "meta_batida": m["meta_batida"]}
                      for m in i["_mapa"] if m["numero"] is not None],
    }


# ── detalhe do projeto ──

def _medianas_da_subarea(client, subarea: str, trimestre: str) -> float | None:
    """Mediana dos realizados de pessoa×sprint das sprints da subárea no trimestre dado (leitura em lote)."""
    pids = [p["id"] for p in ler_tudo(lambda: client.table("projects").select("id").eq("subarea", subarea).order("id"))]
    sprints = _em_lote(pids, lambda l: ler_tudo(lambda: client.table("sprints")
                       .select("id, project_id, data_fim, avaliacao_completa_em").in_("project_id", l).order("id")))
    ids = [s["id"] for s in sprints if piso_svc.trimestre_de(s) == trimestre]
    tasks = _em_lote(ids, lambda l: ler_tudo(lambda: client.table("tasks")
                     .select("id, sprint_id, operacional_id, coluna_kanban, extra, pontos")
                     .in_("sprint_id", l).order("id")))
    por_sprint: dict[str, list[dict]] = {}
    for t in tasks:
        por_sprint.setdefault(t["sprint_id"], []).append(t)
    return piso_svc.mediana(v for ts in por_sprint.values() for v in piso_svc.realizados_do_squad(ts).values())


def montar_detalhe(client, projeto_id: str, agora: datetime | None = None) -> dict | None:
    agora = agora or datetime.now(timezone.utc)
    linha = ler_tudo(lambda: client.table("projects").select("id, subarea").eq("id", projeto_id).order("id"))
    if not linha:
        return None
    subarea = linha[0].get("subarea") or "dados"
    itens, _, _ = carregar_projetos(client, subarea, agora, projeto_id=projeto_id)
    if not itens:
        return None
    c = itens[0]
    pe = c["prazo_escopo"]
    sem_dados = bool(pe.get("sem_dados"))
    sem_func = bool(pe.get("sem_funcionalidades"))
    tasks, sprints = c["_tasks"], c["_sprints"]
    por_sprint: dict[str, list[dict]] = {}
    for t in tasks:
        if t.get("sprint_id"):
            por_sprint.setdefault(t["sprint_id"], []).append(t)

    por_numero = {r["numero"]: r for r in sprints_relativas(sprints)}
    mapa_por_numero = {m["numero"]: m for m in c["_mapa"] if m["numero"] is not None}
    lista = []
    for numero in sorted(por_numero):
        ts = por_sprint.get(por_numero[numero]["id"], [])
        m = mapa_por_numero.get(numero, {})
        lista.append({
            "numero": numero, "previsto": previsto_de(ts),
            "realizado": sum(t["pontos"] for t in ts if t.get("coluna_kanban") == "concluida" and not t.get("extra")),
            "spi": m.get("spi"), "meta_batida": m.get("meta_batida"),
        })

    atual = c["sprint_atual"]
    time = {"sprint_numero": None, "mediana_squad": None, "mediana_subarea": None, "pessoas": []}
    if atual is not None:
        rel = {r["rel"]: r for r in sprints_relativas(sprints)}
        ts_atual = por_sprint.get(atual["id"], [])
        ts_ant = por_sprint.get(rel[-1]["id"], []) if -1 in rel else []
        med_squad = piso_svc.mediana(piso_svc.realizados_do_squad(ts_ant).values()) if ts_ant else None
        sprint_atual_raw = next(s for s in sprints if s["id"] == atual["id"])
        tri = piso_svc.trimestre_de(sprint_atual_raw) or piso_svc.trimestre_do_instante(agora)
        med_sub = _medianas_da_subarea(client, subarea, piso_svc.trimestre_anterior(tri))
        limite = piso_svc.piso(med_squad, med_sub)
        feito = piso_svc.realizados_por_pessoa(ts_atual)
        ids = sorted(piso_svc.squad(ts_atual))
        nomes = {o["id"]: o.get("nome") for o in _em_lote(ids, lambda l: ler_tudo(
            lambda: client.table("operacionais").select("id, nome").in_("id", l).order("id")))}
        # Com a sprint aberta o realizado ainda é parcial: comparar com um piso de sprints
        # inteiras pintaria todo mundo de "abaixo" no começo da semana.
        aberta = not sprint_atual_raw.get("avaliacao_completa_em")
        dela: dict[str, list[dict]] = {}
        for t in ts_atual:
            if t.get("operacional_id"):
                dela.setdefault(t["operacional_id"], []).append(t)
        pessoas = [{"operacional_id": i, "nome": nomes.get(i), "realizado": feito.get(i, 0.0), "piso": limite,
                    "abaixo": None if limite is None or aberta else feito.get(i, 0.0) < limite,
                    "previsto": previsto_da_pessoa(dela.get(i, []), ts_atual), "tasks_total": len(dela.get(i, [])),
                    "tasks_concluidas": sum(1 for t in dela.get(i, []) if t.get("coluna_kanban") == "concluida")}
                   for i in ids]
        pessoas.sort(key=lambda p: (p["nome"] or "").casefold())
        time = {"sprint_numero": atual["numero"], "mediana_squad": med_squad, "mediana_subarea": med_sub, "pessoas": pessoas}

    planejamento: list[dict] = []
    tasks_out: list[dict] = []
    if atual is not None:
        ts_atual = por_sprint.get(atual["id"], [])
        funcs_por_id = {f["id"]: f for f in c["_funcs"]}
        meta_ids = {f["id"] for f in c["meta"]["funcionalidades"]}
        ids = list(dict.fromkeys(
            [i for i in sorted(c["_planejadas_ids"]) if i in funcs_por_id]
            + [t["funcionalidade_id"] for t in ts_atual if t.get("funcionalidade_id") in funcs_por_id]
        ))
        for fid in ids:
            f = funcs_por_id[fid]
            dela = [t for t in ts_atual if t.get("funcionalidade_id") == fid and not t.get("extra")]
            planejamento.append({
                "id": fid, "id_funcional": f.get("id_funcional"), "titulo": f.get("titulo"), "status": f.get("status"),
                "aprovada": _aprovada(f), "na_meta": fid in meta_ids,
                "tasks_total": len(dela), "tasks_concluidas": sum(1 for t in dela if t.get("coluna_kanban") == "concluida"),
                "pts_total": sum(t.get("pontos") or 0 for t in dela),
                "pts_concluidos": sum(t.get("pontos") or 0 for t in dela if t.get("coluna_kanban") == "concluida"),
            })
        planejamento.sort(key=lambda f: (f["id_funcional"] or "", f["titulo"] or ""))

        linhas = _em_lote([atual["id"]], lambda l: ler_tudo(lambda: client.table("tasks")
                          .select("id, titulo, coluna_kanban, pontos, operacional_id, funcionalidade_id, extra, travado_automatico")
                          .in_("sprint_id", l).order("id")))
        ops = sorted({t["operacional_id"] for t in linhas if t.get("operacional_id")})
        nomes_ops = {o["id"]: o.get("nome") for o in _em_lote(ops, lambda l: ler_tudo(
            lambda: client.table("operacionais").select("id, nome").in_("id", l).order("id")))}
        for t in linhas:
            f = funcs_por_id.get(t.get("funcionalidade_id") or "")
            tasks_out.append({
                "id": t["id"], "titulo": t.get("titulo"), "coluna": t.get("coluna_kanban") or "planejado",
                "pontos": t.get("pontos") or 0, "responsavel": nomes_ops.get(t.get("operacional_id")),
                "operacional_id": t.get("operacional_id"),
                "funcionalidade": (f.get("id_funcional") or f.get("titulo")) if f else None,
                "extra": bool(t.get("extra")),
                "travada": bool(t.get("travado_automatico")) and t.get("coluna_kanban") != "concluida",
            })
        tasks_out.sort(key=lambda t: (not t["travada"], ORDEM_COLUNA.get(t["coluna"], 9), (t["titulo"] or "").casefold()))

    return {
        "projeto": {"id": c["id"], "nome": c["nome"], "cliente": c["cliente"], "gerente": c["_gerente_nome"]},
        "progresso": c.get("_progresso"), "planejamento": planejamento, "tasks": tasks_out,
        "status": c["_status"], "diagnostico": c["_diagnostico"], "sinais": c["_sinais"],
        "numeros": {
            "spi_atual": c["_mapa"][-1]["spi"], "spi_ultima_fechada": c["_spi"],
            "pct_prazo": None if sem_dados or sem_func else pe.get("pct_prazo_consumido"),
            "pct_escopo": None if sem_dados or sem_func else pe.get("pct_escopo_concluido"),
            "prazo_sem_dados": sem_dados, "sem_funcionalidades": sem_func, "travadas": c["saude"]["tasks_travadas"], "p85_horas": c["saude"]["p85_horas"],
        },
        "sprint_atual": atual, "proximas_sprints": c["proximas_sprints"],
        "meta": c["meta"], "planejadas_fora_da_meta": c["planejadas_fora_da_meta"],
        "sprints": lista, "time": time,
    }
