"""Sprint Funcionalidades — vincula funcionalidades a sprints com tasks e status de conclusão."""
import logging
from datetime import datetime, timezone
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from services.acesso import SEM_ACESSO, exigir_acesso, exigir_acesso_por
from services.auth import get_current_pessoa
from services.status_funcionalidade import concluir_pelo_gerente, reabrir_pelo_gerente, registrar_transicao_status
from services.supabase_client import get_client

_LOG = logging.getLogger("docudata.sprint_funcionalidades")

router = APIRouter(prefix="/sprint-funcionalidades", tags=["sprint-funcionalidades"])


class TaskItem(BaseModel):
    texto: str
    responsavel: str = ""


class Correlacao(BaseModel):
    funcionalidade_id: Optional[str] = None
    tasks: list[TaskItem] = []


class BatchCreate(BaseModel):
    sprint_id: str
    correlacoes: list[Correlacao]


class SprintFuncionalidadeUpdate(BaseModel):
    status: Optional[str] = None
    tasks: Optional[list[dict]] = None


@router.post("")
def create_sprint_funcionalidades(data: BatchCreate, pessoa: dict = Depends(get_current_pessoa)):
    """Cria ou atualiza sprint_funcionalidades a partir das correlações confirmadas pelo gerente.

    Atualiza funcionalidades.status para em_andamento se ainda estavam como nao_iniciada.
    """
    client = get_client()

    sprint_resp = client.table("sprints").select("id, project_id, numero").eq("id", data.sprint_id).execute()
    if not sprint_resp.data:
        raise HTTPException(status_code=404, detail="Sprint não encontrada")
    sprint_project_id = sprint_resp.data[0]["project_id"]
    exigir_acesso(client, pessoa, sprint_project_id)

    func_ids = list({c.funcionalidade_id for c in data.correlacoes if c.funcionalidade_id})
    if func_ids:
        achadas = client.table("funcionalidades").select("id, project_id").in_("id", func_ids).execute().data or []
        por_id = {f["id"]: f["project_id"] for f in achadas}
        if any(fid not in por_id for fid in func_ids):
            raise HTTPException(status_code=422, detail="Funcionalidade não encontrada")
        if any(pid != sprint_project_id for pid in por_id.values()):
            raise HTTPException(status_code=403, detail=SEM_ACESSO)

    results = []
    func_ids_to_update: list[str] = []

    # Sprint longa tem uma planning por semana: a da semana 2 soma tasks às da semana 1,
    # não as apaga, e não reabre funcionalidade que já fechou na sprint.
    existentes = {
        r["funcionalidade_id"]: r
        for r in (client.table("sprint_funcionalidades").select("funcionalidade_id, tasks, status")
                  .eq("sprint_id", data.sprint_id).execute().data or [])
    }

    for corr in data.correlacoes:
        func_id = corr.funcionalidade_id
        if not func_id:
            continue

        anterior = existentes.get(func_id) or {}
        tasks_payload = list(anterior.get("tasks") or [])
        ja_tem = {(t or {}).get("texto") for t in tasks_payload}
        tasks_payload += [t.model_dump() for t in corr.tasks if t.texto not in ja_tem]

        try:
            resp = client.table("sprint_funcionalidades").upsert(
                {
                    "sprint_id": data.sprint_id,
                    "funcionalidade_id": func_id,
                    "tasks": tasks_payload,
                    "status": anterior.get("status") or "em_andamento",
                },
                on_conflict="sprint_id,funcionalidade_id",
            ).execute()
            results.extend(resp.data or [])
            func_ids_to_update.append(func_id)
        except Exception as exc:
            _LOG.warning("upsert_funcionalidade_falhou func_id=%s exc=%s", func_id, type(exc).__name__)

    # Promove funcionalidades de nao_iniciada → em_andamento
    for func_id in func_ids_to_update:
        try:
            func_resp = client.table("funcionalidades").select("*").eq("id", func_id).execute()
            if func_resp.data and func_resp.data[0]["status"] == "nao_iniciada":
                antes = dict(func_resp.data[0])
                client.table("funcionalidades").update({"status": "em_andamento"}).eq("id", func_id).execute()
                # Sem a transição, o Painel contaria os dias parada desde a criação da funcionalidade.
                registrar_transicao_status(client, antes, "em_andamento", pessoa.get("nome") or "sistema",
                                           "entrou na sprint", datetime.now(timezone.utc))
        except Exception as exc:
            _LOG.warning("status_funcionalidade_falhou func_id=%s exc=%s", func_id, type(exc).__name__)

    return {"created": len(results), "sprint_funcionalidades": results}


@router.get("/sprint/{sprint_id}")
def get_sprint_funcionalidades(sprint_id: str, pessoa: dict = Depends(get_current_pessoa)):
    """Lista sprint_funcionalidades de uma sprint com dados da funcionalidade."""
    client = get_client()
    exigir_acesso_por(client, pessoa, "sprint", sprint_id)
    resp = client.table("sprint_funcionalidades").select(
        "*, funcionalidades(id, id_funcional, titulo, status, prioridade)"
    ).eq("sprint_id", sprint_id).execute()
    return resp.data or []


@router.patch("/{sf_id}")
def update_sprint_funcionalidade(sf_id: str, data: SprintFuncionalidadeUpdate, pessoa: dict = Depends(get_current_pessoa)):
    """Atualiza status ou tasks de uma sprint_funcionalidade.

    Se status = concluida, conclui e aprova a funcionalidade (o gerente pode
    concluir mesmo com task aberta; só ele conclui). Voltar para em_andamento
    desfaz isso: perde a aprovação e o status volta a vir das tasks.
    """
    client = get_client()
    exigir_acesso_por(client, pessoa, "sprint_funcionalidade", sf_id)

    updates: dict[str, Any] = {}
    if data.status is not None:
        if data.status not in ("em_andamento", "concluida"):
            raise HTTPException(status_code=422, detail="Status inválido. Use: em_andamento | concluida")
        updates["status"] = data.status
    if data.tasks is not None:
        updates["tasks"] = data.tasks

    if not updates:
        raise HTTPException(status_code=422, detail="Nenhum campo para atualizar")

    resp = client.table("sprint_funcionalidades").update(updates).eq("id", sf_id).execute()
    if not resp.data:
        raise HTTPException(status_code=404, detail="sprint_funcionalidade não encontrada")

    sf = resp.data[0]

    func_id = sf.get("funcionalidade_id")
    if func_id and data.status == "concluida":
        try:
            concluir_pelo_gerente(client, func_id, pessoa)
        except Exception as exc:
            _LOG.warning("conclusao_funcionalidade_falhou func_id=%s exc=%s", func_id, type(exc).__name__)
    elif func_id and data.status == "em_andamento":
        try:
            reabrir_pelo_gerente(client, func_id, pessoa.get("nome") or "sistema")
        except Exception as exc:
            _LOG.warning("reabertura_funcionalidade_falhou func_id=%s exc=%s", func_id, type(exc).__name__)

    return sf


@router.get("/recomendadas/{project_id}")
def get_funcionalidades_recomendadas(project_id: str, pessoa: dict = Depends(get_current_pessoa)):
    """Retorna funcionalidades em_andamento do projeto para sugestão na próxima planning."""
    client = get_client()
    exigir_acesso(client, pessoa, project_id)
    resp = (
        client.table("funcionalidades")
        .select("id, id_funcional, titulo, status, sprint_alvo")
        .eq("project_id", project_id)
        .eq("status", "em_andamento")
        .execute()
    )
    return resp.data or []
