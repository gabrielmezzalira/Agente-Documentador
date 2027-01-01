"""Troca de cargo e a regra de quem é de Operações (migração v40): vê todos os projetos fora do PTA, mas não
entra em squad, ranking, avaliação, convite nem agenda.

A tabela `operacoes_projetos`, da antiga escolha de projetos por pessoa, continua no banco sem uso.
"""
from fastapi import HTTPException

from services.supabase_paginacao import ler_tudo

SEM_V40 = "O perfil de Operações e os cargos novos ainda não estão ativados no servidor (migração v40)."


def gravar_cargo(client, pessoa_id: str, cargo: str):
    try:
        return client.table("pessoa").update({"cargo": cargo}).eq("id", pessoa_id).execute()
    except Exception as exc:
        if "pessoa_cargo_check" in str(exc):
            raise HTTPException(status_code=503, detail=SEM_V40)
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


def exigir_fora_do_squad(client, email: str | None) -> None:
    projetos = squads_ativos(client).get((email or "").strip().lower())
    if projetos:
        nomes = ", ".join(dict.fromkeys(p["name"] for p in projetos))
        raise HTTPException(
            status_code=409,
            detail=f"Esta pessoa está no squad de: {nomes}. Tire-a do squad antes de colocar em Operações.",
        )
