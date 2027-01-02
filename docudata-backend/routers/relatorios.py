"""Relatório da sprint (só Tech): o gerente escreve, envia à liderança e, depois, a cada operacional."""
from datetime import datetime, timezone
from typing import Literal, Optional
from uuid import uuid4

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, Field

from routers.ritos import _projeto
from services import relatorio_sprint as rel
from services import ritos
from services.acesso import gerentes_por_projeto
from services.auth import get_current_pessoa, require_leitura_gestao, require_not_operacional
from services.conquistas import _vinculos_como_operacional
from services.cs_agente import gatilhos
from services.elegibilidade import listar_vinculados_no_projeto
from services.supabase_client import get_client

router = APIRouter(tags=["relatorios"])
TETO_TEXTO = 100_000  # sem limite para quem escreve; só barra envio absurdo


class PessoaNoRelatorio(BaseModel):
    id: str
    forte: str = Field("", max_length=TETO_TEXTO)
    melhorar: str = Field("", max_length=TETO_TEXTO)
    acao: str = Field("", max_length=TETO_TEXTO)
    lideranca: str = Field("", max_length=TETO_TEXTO)


class RelatorioDaSprint(BaseModel):
    texto: str = Field("", max_length=TETO_TEXTO)
    pessoas: list[PessoaNoRelatorio] = Field(max_length=60)
    enviar: Optional[Literal["lideranca", "operacional"]] = None


def _escreve(client, pessoa: dict, project_id: str) -> bool:
    """O gerente do projeto. Líder e owner só escrevem onde são o gerente ou onde não há nenhum."""
    if pessoa["cargo"] == "gerente":
        return True
    if pessoa["cargo"] not in ("lider", "owner"):
        return False
    gerentes = gerentes_por_projeto(client).get(project_id, [])
    return not gerentes or pessoa.get("email") in {g["email"] for g in gerentes}


def _sprint(client, project_id: str, numero: int) -> dict:
    linhas = client.table("sprints").select("id, numero, iniciada, avaliacao_completa_em").eq("project_id", project_id).eq("numero", numero).execute().data
    if not linhas or not linhas[0].get("iniciada"):
        raise HTTPException(status_code=404, detail="Sprint não encontrada ou ainda não iniciada")
    return linhas[0]


def _equipe(client, project_id: str, sprint: dict) -> list[dict]:
    """Quem estava no projeto quando a sprint acabou, a mesma regra da avaliação semanal."""
    momento = sprint.get("avaliacao_completa_em") or datetime.now(timezone.utc).isoformat()
    return sorted(listar_vinculados_no_projeto(client, project_id, momento), key=lambda p: p["nome"].lower())


def _salvo(client, project_id: str, numero: int) -> dict | None:
    linhas = client.table(ritos.RELATORIOS).select("*").eq("project_id", project_id).eq("sprint_number", numero).execute().data
    return linhas[0] if linhas else None


@router.get("/projects/{project_id}/sprints/{numero}/relatorio")
def ver_relatorio(project_id: str, numero: int, pessoa: dict = Depends(require_leitura_gestao)) -> dict:
    """Quem escreve vê o rascunho; a liderança vê só o que foi enviado a ela."""
    client = get_client()
    if pessoa["cargo"] == "operacoes":
        raise HTTPException(status_code=403, detail="Relatório restrito à gestão do projeto e à liderança.")
    _projeto(client, pessoa, project_id)
    try:
        sprint, escreve = _sprint(client, project_id, numero), _escreve(client, pessoa, project_id)
        salvo = _salvo(client, project_id, numero) or {}
        base = {"sprint": numero, "pode_escrever": escreve, "avaliada": bool(sprint.get("avaliacao_completa_em")),
                "enviado_lideranca_em": salvo.get("enviado_lideranca_em"), "enviado_operacional_em": salvo.get("enviado_operacional_em")}
        if not escreve:
            enviado = salvo.get("lideranca") or {}
            return {**base, "texto": enviado.get("texto", ""), "pessoas": enviado.get("pessoas", [])}
        equipe = _equipe(client, project_id, sprint)
        textos = {p["id"]: p for p in salvo.get("pessoas") or []}
        nums = rel.numeros(client, sprint["id"], [p["id"] for p in equipe])
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        raise ritos.traduzir(exc)
    return {**base, "texto": salvo.get("texto") or "", "pessoas": [{
        "id": p["id"], "nome": p["nome"], "indicadores": nums.get(p["id"], {}).get("indicadores", []), "divergencia": None,
        **{c: textos.get(p["id"], {}).get(c, "") for c in (*rel.CAMPOS, "lideranca")},
    } for p in equipe]}


@router.put("/projects/{project_id}/sprints/{numero}/relatorio")
def salvar_relatorio(project_id: str, numero: int, data: RelatorioDaSprint, tarefas: BackgroundTasks,
                     pessoa: dict = Depends(require_not_operacional)) -> dict:
    """Salva o rascunho e, se pedido, envia. Não muda nota nem ranking: isso é da avaliação semanal."""
    client = get_client()
    projeto = _projeto(client, pessoa, project_id)
    try:
        if not _escreve(client, pessoa, project_id):
            raise HTTPException(status_code=403, detail="Quem escreve o relatório é o gerente do projeto.")
        sprint = _sprint(client, project_id, numero)
        equipe = _equipe(client, project_id, sprint)
        recebidos = {p.id: p for p in data.pessoas}
        pessoas = [{"id": p["id"], "nome": p["nome"],
                    **{c: getattr(recebidos[p["id"]], c).strip() if p["id"] in recebidos else "" for c in (*rel.CAMPOS, "lideranca")}} for p in equipe]
        texto, agora = data.texto.strip(), datetime.now(timezone.utc).isoformat()
        linha = {"texto": texto, "pessoas": pessoas, "escrito_por": pessoa["id"], "updated_at": agora}
        salvo = _salvo(client, project_id, numero)
        destinos: list[str] = []
        sem_email: list[str] = []

        if data.enviar:
            faltam = [p["nome"] for p in pessoas if not p["forte"] or not p["melhorar"]]
            if faltam:
                raise HTTPException(status_code=422, detail=f"Falta o que foi bem ou o que melhorar de: {', '.join(faltam)}.")
        if data.enviar == "lideranca":
            if not texto:
                raise HTTPException(status_code=422, detail="Escreva o boletim da sprint antes de enviar.")
            nums = rel.numeros(client, sprint["id"], [p["id"] for p in pessoas])
            linha |= {"enviado_lideranca_em": agora, "lideranca": {"texto": texto, "pessoas": [
                {**p, "indicadores": nums.get(p["id"], {}).get("indicadores", []), "divergencia": nums.get(p["id"], {}).get("divergencia")} for p in pessoas]}}
            destinos = sorted({p["email"] for p in client.table("pessoa").select("email").eq("cargo", "lider").execute().data or []
                               if p.get("email") and p["email"] != pessoa.get("email")})
        elif data.enviar == "operacional":
            if not sprint.get("avaliacao_completa_em"):
                raise HTTPException(status_code=409, detail="Confirme a avaliação semanal antes: é ela que fecha os números de cada pessoa.")
            if not pessoas:
                raise HTTPException(status_code=409, detail="Não havia ninguém no projeto nesta sprint.")
            nums = rel.numeros(client, sprint["id"], [p["id"] for p in pessoas], com_tasks=True)
            novos = {p["id"]: rel.para_operacional(p, nums.get(p["id"])) for p in pessoas}
            antes = (salvo or {}).get("operacionais") or {}
            linha |= {"enviado_operacional_em": agora, "operacionais": novos}
            # Reenviar avisa só quem teve o relatório mudado.
            mudou = [p for p in equipe if novos[p["id"]] != antes.get(p["id"])]
            destinos = sorted({p["email"].strip() for p in mudou if (p.get("email") or "").strip()})
            sem_email = [p["nome"] for p in equipe if not (p.get("email") or "").strip()]

        gravar = lambda: client.table(ritos.RELATORIOS).update(linha).eq("project_id", project_id).eq("sprint_number", numero).execute()  # noqa: E731
        if salvo:
            gravar()
        else:
            try:
                client.table(ritos.RELATORIOS).insert({**linha, "id": str(uuid4()), "project_id": project_id, "sprint_number": numero, "created_at": agora}).execute()
            except Exception as exc:  # noqa: BLE001
                if "23505" not in str(exc):  # dois gerentes salvando juntos: vale o último
                    raise
                gravar()
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        raise ritos.traduzir(exc)
    if destinos:
        tarefas.add_task(rel.avisar_lideranca if data.enviar == "lideranca" else rel.avisar_operacionais, destinos, projeto["name"], numero)
    gatilhos.agendar(client, project_id, "relatorio_sprint")
    return {"avisados": len(destinos), "sem_email": sem_email}


@router.get("/perfil/relatorios")
def meus_relatorios(pessoa: dict = Depends(get_current_pessoa)) -> dict:
    """Os relatórios da própria pessoa. A rota não recebe id de ninguém."""
    client = get_client()
    try:
        vinculos = {v["id"]: v["project_id"] for v in _vinculos_como_operacional(client, pessoa.get("email") or "")} if pessoa.get("email") else {}
        projetos = sorted(set(vinculos.values()))
        linhas = client.table(ritos.RELATORIOS).select("project_id, sprint_number, operacionais, enviado_operacional_em").in_("project_id", projetos).execute().data or []
        nomes = {p["id"]: p["name"] for p in client.table("projects").select("id, name").in_("id", projetos).execute().data or []} if projetos else {}
    except Exception as exc:  # noqa: BLE001
        raise ritos.traduzir(exc)
    saida = [{"projeto": nomes.get(l["project_id"], ""), "sprint": l["sprint_number"], "enviado_em": l["enviado_operacional_em"], **meu}
             for l in linhas for op, meu in (l.get("operacionais") or {}).items() if vinculos.get(op) == l["project_id"]]
    return {"relatorios": sorted(saida, key=lambda r: r["enviado_em"], reverse=True)}
