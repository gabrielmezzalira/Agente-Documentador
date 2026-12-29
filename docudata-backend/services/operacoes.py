"""Perfil de Operações (migração v40): os projetos liberados a cada pessoa e as regras da troca de cargo.

O vínculo vive em `operacoes_projetos`, nunca em `operacionais`: a pessoa não entra em squad,
ranking, avaliação, convite nem agenda.
"""
from fastapi import HTTPException

from services.acesso import tabela_operacoes_ausente
from services.supabase_paginacao import ler_tudo

SEM_V40 = "O perfil de Operações e os cargos novos ainda não estão ativados no servidor (migração v40)."


def exigir_v40(client) -> None:
    try:
        client.table("operacoes_projetos").select("project_id").limit(1).execute()
    except Exception as exc:
        if tabela_operacoes_ausente(exc):
            raise HTTPException(status_code=503, detail=SEM_V40)
        raise


def gravar_cargo(client, pessoa_id: str, cargo: str, anterior: str | None = None):
    """Com `anterior`, só grava se o cargo ainda for esse (dois cliques não se atropelam)."""
    query = client.table("pessoa").update({"cargo": cargo}).eq("id", pessoa_id)
    if anterior:
        query = query.eq("cargo", anterior)
    try:
        return query.execute()
    except Exception as exc:
        if "pessoa_cargo_check" in str(exc):
            raise HTTPException(status_code=503, detail=SEM_V40)
        raise


def apagar_vinculos(client, pessoa_id: str) -> None:
    try:
        client.table("operacoes_projetos").delete().eq("pessoa_id", pessoa_id).execute()
    except Exception as exc:
        if not tabela_operacoes_ausente(exc):
            raise


def squads_ativos(client) -> dict[str, list[dict]]:
    """E-mail (minúsculo) -> projetos não entregues em que a pessoa está ativa no squad."""
    linhas = ler_tudo(lambda: client.table("operacionais").select("id, email, project_id").eq("ativo", True).order("id"))
    ids = sorted({l["project_id"] for l in linhas})
    if not ids:
        return {}
    projetos = {
        p["id"]: p
        for p in client.table("projects").select("id, name, subarea, is_delivered").in_("id", ids).execute().data or []
        if not p.get("is_delivered")
    }
    saida: dict[str, dict[str, dict]] = {}
    for l in linhas:
        email = (l.get("email") or "").strip().lower()
        if email and l["project_id"] in projetos:
            saida.setdefault(email, {})[l["project_id"]] = projetos[l["project_id"]]
    return {e: sorted(p.values(), key=lambda x: x["name"].lower()) for e, p in saida.items()}


def nomes_de_squad(projetos: list[dict], *, sem_pta: bool = False) -> list[str]:
    """Com `sem_pta` (resposta lida por observador), o projeto do PTA aparece sem o nome."""
    nomes = ["projeto do PTA" if sem_pta and p.get("subarea") == "pta" else p["name"] for p in projetos]
    return list(dict.fromkeys(nomes))


def exigir_fora_do_squad(client, email: str | None, *, sem_pta: bool = False) -> None:
    projetos = squads_ativos(client).get((email or "").strip().lower())
    if projetos:
        nomes = ", ".join(nomes_de_squad(projetos, sem_pta=sem_pta))
        raise HTTPException(
            status_code=409,
            detail=f"Esta pessoa está no squad de: {nomes}. Tire-a do squad antes de colocar em Operações.",
        )
