"""Aba Operações: quem é de Operações e quais projetos cada pessoa acompanha. Só COO e owner."""
from fastapi import APIRouter, Depends, HTTPException

from models.schemas import OperacoesPessoaNova, OperacoesProjetos
from services import operacoes
from services.audit import registrar_auditoria
from services.auth import get_current_pessoa
from services.supabase_client import get_client


def _coo_ou_owner(pessoa: dict = Depends(get_current_pessoa)) -> dict:
    # Cargo exato, não por nível: líder e CTO não entram.
    if pessoa["cargo"] not in ("coo", "owner"):
        raise HTTPException(status_code=403, detail="Acesso restrito à COO e ao Owner")
    return pessoa


router = APIRouter(prefix="/operacoes", tags=["operacoes"])


def _projetos(client) -> dict[str, dict]:
    """Fora o PTA, que Operações nunca vê."""
    linhas = client.table("projects").select("id, name, subarea, is_delivered").execute().data or []
    return {p["id"]: p for p in linhas if p.get("subarea") != "pta"}


def _resumo(projeto: dict) -> dict:
    return {"id": projeto["id"], "nome": projeto["name"], "subarea": projeto.get("subarea")}


def _liberados(client, pessoa_ids: list[str]) -> list[dict]:
    if not pessoa_ids:
        return []
    return (
        client.table("operacoes_projetos").select("pessoa_id, project_id")
        .in_("pessoa_id", pessoa_ids).execute().data or []
    )


def _montar(conta: dict, vinculos: list[dict], projetos: dict[str, dict]) -> dict:
    dela = [projetos[v["project_id"]] for v in vinculos if v["pessoa_id"] == conta["id"] and v["project_id"] in projetos]
    return {
        "id": conta["id"], "nome": conta.get("nome"), "email": conta.get("email"),
        "projetos": [{**_resumo(p), "entregue": bool(p.get("is_delivered"))}
                     for p in sorted(dela, key=lambda p: p["name"].lower())],
    }


def _contas(client, cargo: str) -> list[dict]:
    linhas = client.table("pessoa").select("id, nome, email").eq("cargo", cargo).execute().data or []
    return sorted(linhas, key=lambda p: (p.get("nome") or "").lower())


def _conta(client, pessoa_id: str) -> dict:
    linhas = client.table("pessoa").select("id, nome, email, cargo").eq("id", pessoa_id).execute().data
    if not linhas:
        raise HTTPException(status_code=404, detail="Pessoa não encontrada")
    return linhas[0]


@router.get("")
def listar(_: dict = Depends(_coo_ou_owner)):
    client = get_client()
    operacoes.exigir_v40(client)
    contas = _contas(client, "operacoes")
    projetos = _projetos(client)
    vinculos = _liberados(client, [c["id"] for c in contas])
    abertos = sorted((p for p in projetos.values() if not p.get("is_delivered")), key=lambda p: p["name"].lower())
    return {
        "pessoas": [_montar(c, vinculos, projetos) for c in contas],
        "projetos": [_resumo(p) for p in abertos],
    }


@router.get("/candidatos")
def candidatos(_: dict = Depends(_coo_ou_owner)):
    client = get_client()
    operacoes.exigir_v40(client)
    squads = operacoes.squads_ativos(client)
    return [
        {
            "id": c["id"], "nome": c.get("nome"), "email": c.get("email"),
            "projetos_ativos": operacoes.nomes_de_squad(
                squads.get((c.get("email") or "").strip().lower(), []), sem_pta=True),
        }
        for c in _contas(client, "operacional")
    ]


@router.post("/pessoas", status_code=201)
def incluir(data: OperacoesPessoaNova, solicitante: dict = Depends(_coo_ou_owner)):
    client = get_client()
    operacoes.exigir_v40(client)
    conta = _conta(client, data.pessoa_id)
    if conta["cargo"] != "operacional":
        raise HTTPException(status_code=409, detail="Só uma conta de operacional pode ir para Operações.")
    operacoes.exigir_fora_do_squad(client, conta.get("email"), sem_pta=True)
    if not operacoes.gravar_cargo(client, conta["id"], "operacoes", anterior="operacional").data:
        raise HTTPException(status_code=409, detail="O cargo desta pessoa mudou. Recarregue a tela.")
    operacoes.apagar_vinculos(client, conta["id"])  # sobra de uma passagem anterior não volta a valer
    registrar_auditoria(solicitante, f"/operacoes/pessoas/{conta['id']}", "cargo -> operacoes")
    return _montar(conta, [], {})


@router.delete("/pessoas/{pessoa_id}", status_code=204)
def tirar(pessoa_id: str, solicitante: dict = Depends(_coo_ou_owner)) -> None:
    client = get_client()
    operacoes.exigir_v40(client)
    _conta(client, pessoa_id)
    if not operacoes.gravar_cargo(client, pessoa_id, "operacional", anterior="operacoes").data:
        raise HTTPException(status_code=409, detail="Esta pessoa não está em Operações.")
    operacoes.apagar_vinculos(client, pessoa_id)
    registrar_auditoria(solicitante, f"/operacoes/pessoas/{pessoa_id}", "cargo -> operacional")


@router.put("/pessoas/{pessoa_id}/projetos")
def liberar_projetos(pessoa_id: str, data: OperacoesProjetos, solicitante: dict = Depends(_coo_ou_owner)):
    client = get_client()
    operacoes.exigir_v40(client)
    conta = _conta(client, pessoa_id)
    if conta["cargo"] != "operacoes":
        raise HTTPException(status_code=409, detail="Esta pessoa não está em Operações.")
    projetos = _projetos(client)
    pedidos = set(data.project_ids)
    if pedidos - set(projetos):
        raise HTTPException(status_code=422, detail="Há projeto que não existe ou é do PTA na lista.")
    atuais = {v["project_id"] for v in _liberados(client, [pessoa_id])}
    if atuais - pedidos:
        (client.table("operacoes_projetos").delete().eq("pessoa_id", pessoa_id)
         .in_("project_id", sorted(atuais - pedidos)).execute())
    if pedidos - atuais:
        client.table("operacoes_projetos").upsert(
            [{"pessoa_id": pessoa_id, "project_id": p, "criado_por": solicitante["id"]} for p in sorted(pedidos - atuais)],
            on_conflict="pessoa_id,project_id", ignore_duplicates=True,
        ).execute()
    registrar_auditoria(solicitante, f"/operacoes/pessoas/{pessoa_id}/projetos",
                        f"projetos -> {','.join(sorted(pedidos)) or 'nenhum'}")
    return _montar(conta, [{"pessoa_id": pessoa_id, "project_id": p} for p in pedidos], projetos)
