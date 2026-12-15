from fastapi import APIRouter, Depends, HTTPException, Query

from models.schemas import PerformanceResponse
from services.audit import registrar_auditoria
from services.auth import get_current_pessoa, require_role
from services.performance import JANELAS, calcular_por_sprint, listar_pessoas_ativas_por_projeto
from services.performance_historico import listar_historico
from services.supabase_client import get_client

router = APIRouter(tags=["performance"])


@router.get("/performance", response_model=PerformanceResponse, dependencies=[Depends(require_role("lider"))])
def performance(
    escopo: str = Query("citi", pattern="^(citi|pta)$"),
    regua: str = Query("A", pattern="^(A|B)$"),
    pessoa: dict = Depends(get_current_pessoa),
):
    """Ranking por projeto e sprint. `regua` é só a visão: A (gerente, entrega e
    qualidade) ou B (só entrega e retrabalho), calculadas da mesma sprint."""
    registrar_auditoria(pessoa, "/performance", "acesso")
    client = get_client()

    pesos_rows = client.table("pesos_arquetipo").select("*").execute().data or []
    pesos_por_arquetipo = {r["arquetipo"]: r for r in pesos_rows}
    if not pesos_por_arquetipo:
        raise HTTPException(status_code=500, detail="pesos_arquetipo não configurado")

    projetos_resultado = []
    for projeto_id, info in listar_pessoas_ativas_por_projeto(client, escopo).items():
        # A nota de cada pessoa em cada sprint fechada, isolada: a tela escolhe a sprint.
        por_sprint: dict[str, list[dict]] = {}
        for pessoa_ranking in info["pessoas"]:
            for sprint_id, dados in calcular_por_sprint(client, pessoa_ranking, pesos_por_arquetipo, regua).items():
                if dados.get("score_final") is None:
                    continue
                por_sprint.setdefault(sprint_id, []).append({
                    "email": pessoa_ranking["email"],
                    "nome": pessoa_ranking["nome"],
                    "operacional_ids": pessoa_ranking["operacional_ids"],
                    **dados,
                })
        if not por_sprint:
            continue
        sprints_rows = (
            client.table("sprints").select("id, numero").in_("id", list(por_sprint)).execute().data or []
        )
        numero = {r["id"]: r.get("numero") for r in sprints_rows}
        sprints = [
            {"sprint_id": sid, "numero": numero.get(sid), "pessoas": sorted(pessoas, key=lambda r: r["score_final"], reverse=True)}
            for sid, pessoas in por_sprint.items()
        ]
        sprints.sort(key=lambda s: s["numero"] or 0, reverse=True)
        projetos_resultado.append({
            "projeto_id": projeto_id,
            "projeto_nome": info["projeto_nome"],
            "sprints": sprints,
        })

    projetos_resultado.sort(key=lambda p: p["projeto_nome"])
    return {"projetos": projetos_resultado}


@router.get("/performance/{projeto_id}/historico", dependencies=[Depends(require_role("lider"))])
def performance_historico(
    projeto_id: str,
    operacional_ids: str = Query(..., min_length=1),
    janela: str = Query("sprint", pattern="^(sprint|quinzenal|mensal)$"),
    sprint_id: str | None = Query(None),
    regua: str = Query("A", pattern="^(A|B)$"),
):
    """Linha do tempo de cada métrica da pessoa na janela: o que aconteceu,
    quando e quanto pesou. Os operacional_ids vêm do item do ranking e
    precisam ser do projeto."""
    client = get_client()
    ids = [i for i in operacional_ids.split(",") if i]
    do_projeto = {
        r["id"]
        for r in client.table("operacionais").select("id, project_id").in_("id", ids).execute().data or []
        if r.get("project_id") == projeto_id
    }
    if not ids or set(ids) - do_projeto:
        raise HTTPException(status_code=403, detail="Operacional não pertence a este projeto.")
    return listar_historico(client, ids, JANELAS[janela], sprint_id=sprint_id, regua=regua)
