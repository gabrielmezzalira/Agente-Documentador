"""Acompanhamento visto por operacional: quanto cada pessoa fez na sprint atual de cada projeto.

Leitura leve em lote: não usa `carregar_projetos`, que lê o histórico inteiro.
"""
from services.acesso import gerentes_por_projeto
from services.acompanhamento import (
    ORDEM_COLUNA, _em_lote, escolher_carteira, escolher_sprints, ler_projetos_da_subarea, previsto_da_pessoa,
)
from services.paralelo import em_paralelo
from services.supabase_paginacao import ler_tudo

_COLUNAS_TASK = ("id, project_id, sprint_id, operacional_id, titulo, coluna_kanban, pontos, extra, "
                 "travado_automatico, prevista_no_inicio, surgiu_na_sprint")


def _travada(t: dict) -> bool:
    return bool(t.get("travado_automatico")) and t.get("coluna_kanban") != "concluida"


def _numeros_no_projeto(projeto: dict, sprint: dict | None, tasks_da_sprint: list[dict],
                        dela: list[dict], travadas_fora: list[dict]) -> dict:
    """Pontos e contagens só da sprint atual; travada de outra sprint entra em `travadas` e na lista."""
    linhas = [{
        "id": t["id"], "titulo": t.get("titulo"), "coluna": t.get("coluna_kanban") or "planejado",
        "pontos": t.get("pontos") or 0, "extra": bool(t.get("extra")), "travada": _travada(t),
        "fora_da_sprint": fora,
    } for grupo, fora in ((dela, False), (travadas_fora, True)) for t in grupo]
    linhas.sort(key=lambda t: (not t["travada"], ORDEM_COLUNA.get(t["coluna"], 9), (t["titulo"] or "").casefold()))
    return {
        "projeto_id": projeto["id"], "nome": projeto.get("name"), "subarea": projeto["subarea"],
        "sprint_numero": sprint["numero"] if sprint else None,
        "pts_previstos": previsto_da_pessoa(dela, tasks_da_sprint),
        "pts_concluidos": sum(t.get("pontos") or 0 for t in dela
                              if t.get("coluna_kanban") == "concluida" and not t.get("extra")),
        "tasks_total": len(dela),
        "tasks_concluidas": sum(1 for t in dela if t.get("coluna_kanban") == "concluida"),
        "travadas": sum(1 for t in linhas if t["travada"]),
        "tasks": linhas,
    }


def montar_operacionais(client, subarea: str, gerente_email: str | None = None,
                        visiveis: set[str] | None = None) -> dict:
    projetos, vinculados = em_paralelo(
        lambda: ler_projetos_da_subarea(client, subarea),
        lambda: gerentes_por_projeto(client),
    )
    _, projetos = escolher_carteira(projetos, vinculados, gerente_email, visiveis)
    pids = [p["id"] for p in projetos]

    sprints, operacionais = em_paralelo(
        lambda: _em_lote(pids, lambda l: ler_tudo(lambda: client.table("sprints")
                         .select("id, project_id, numero, iniciada, avaliacao_completa_em")
                         .in_("project_id", l).order("id"))),
        lambda: _em_lote(pids, lambda l: ler_tudo(lambda: client.table("operacionais")
                         .select("id, project_id, nome, email, ativo").in_("project_id", l).order("id"))),
    )
    sprints_por_proj: dict[str, list[dict]] = {}
    for s in sprints:
        sprints_por_proj.setdefault(s["project_id"], []).append(s)
    atual_por_proj = {pid: escolher_sprints(v)[0] for pid, v in sprints_por_proj.items()}
    atuais = [a["id"] for a in atual_por_proj.values() if a]

    da_sprint, travadas = em_paralelo(
        lambda: _em_lote(atuais, lambda l: ler_tudo(lambda: client.table("tasks")
                         .select(_COLUNAS_TASK).in_("sprint_id", l).order("id"))),
        lambda: _em_lote(pids, lambda l: ler_tudo(lambda: client.table("tasks")
                         .select(_COLUNAS_TASK).in_("project_id", l).eq("travado_automatico", True).order("id"))),
    )
    tasks_da_sprint: dict[str, list[dict]] = {}
    por_operacional: dict[str, list[dict]] = {}
    for t in da_sprint:
        tasks_da_sprint.setdefault(t["sprint_id"], []).append(t)
        if t.get("operacional_id"):
            por_operacional.setdefault(t["operacional_id"], []).append(t)
    fora_por_operacional: dict[str, list[dict]] = {}
    ids_atuais = set(atuais)
    for t in travadas:
        if _travada(t) and t.get("sprint_id") not in ids_atuais and t.get("operacional_id"):
            fora_por_operacional.setdefault(t["operacional_id"], []).append(t)

    # Mesma pessoa = mesmo e-mail; sem e-mail, cada linha é uma pessoa.
    linhas_por_pessoa: dict[str, list[dict]] = {}
    for o in sorted(operacionais, key=lambda o: o["id"]):
        linhas_por_pessoa.setdefault((o.get("email") or "").strip().lower() or o["id"], []).append(o)

    projetos_por_id = {p["id"]: p for p in projetos}
    pessoas = []
    for linhas in linhas_por_pessoa.values():
        por_projeto: dict[str, list[dict]] = {}
        for o in linhas:
            por_projeto.setdefault(o["project_id"], []).append(o)
        dela_por_projeto, linhas_visiveis = [], []
        for pid, do_projeto in por_projeto.items():
            dela = [t for o in do_projeto for t in por_operacional.get(o["id"], [])]
            fora = [t for o in do_projeto for t in fora_por_operacional.get(o["id"], [])]
            # Quem saiu do projeto só aparece se ainda tiver task na sprint atual ou travada.
            if not (dela or fora or any(o.get("ativo") for o in do_projeto)):
                continue
            sprint = atual_por_proj.get(pid)
            dela_por_projeto.append(_numeros_no_projeto(
                projetos_por_id[pid], sprint, tasks_da_sprint.get(sprint["id"], []) if sprint else [], dela, fora))
            linhas_visiveis += do_projeto
        if not dela_por_projeto:
            continue
        linhas_visiveis.sort(key=lambda o: o["id"])
        nome = next((o for o in linhas_visiveis if o.get("ativo")), linhas_visiveis[0]).get("nome")
        dela_por_projeto.sort(key=lambda p: (p["nome"] or "").casefold())
        pessoas.append({"chave": linhas_visiveis[0]["id"], "nome": " ".join((nome or "").split()),
                        "projetos": dela_por_projeto})
    pessoas.sort(key=lambda p: (p["nome"].casefold(), p["chave"]))
    return {"subarea": subarea, "pessoas": pessoas}
