"""Aba Agenda de Tech e PTA: espelho do Google Calendar da equipe do projeto.

Cada pessoa conecta a própria conta. Ler exige acesso ao projeto; gravar é sempre na agenda
de quem está logado, e só no que ela criou. Os eventos cadastrados em Produto aparecem junto,
só para leitura.
"""
from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from typing import Annotated, Optional

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field, field_validator

from core.observability import falha_externa, registrar_falha_externa
from services import agenda_equipe as agenda
from services import google_agenda as google
from services.auth import get_current_pessoa, require_project_access
from services.produto.dados import MARCAS_TABELA_AUSENTE, tabela_ausente
from services.supabase_client import get_client

router = APIRouter(prefix="/agenda", tags=["agenda"])

MAX_DIAS = 45  # a visão de mês mostra até seis semanas
Dia = Annotated[date, Query(ge=date(2000, 1, 1), le=date(2100, 1, 1))]
MSG_NAO_CONFIGURADO = "O Google Calendar ainda não está configurado no servidor."
MSG_SEM_V34 = "A conexão com o Google Calendar ainda não está ativada no servidor (migração v34)."
MSG_CONECTAR = "Conecte sua conta do Google para marcar compromissos."
MSG_RECONECTAR = "Sua conexão com o Google expirou. Conecte a conta de novo."
MSG_DONO = "Só quem criou o compromisso pode mudá-lo."


def _sem_v34(exc: Exception) -> bool:
    return google.TABELA in str(exc) and any(m in str(exc) for m in MARCAS_TABELA_AUSENTE)


def _erro_banco(exc: Exception) -> HTTPException:
    if _sem_v34(exc):
        return HTTPException(status_code=503, detail=MSG_SEM_V34)
    return falha_externa("supabase.agenda", exc, "Não foi possível acessar a agenda", status_code=500)


def _erro_google(exc: Exception) -> HTTPException:
    if isinstance(exc, google.NaoConfigurado):
        return HTTPException(status_code=503, detail=MSG_NAO_CONFIGURADO)
    if isinstance(exc, google.ConexaoExpirada):
        return HTTPException(status_code=409, detail=MSG_RECONECTAR)
    if isinstance(exc, google.ErroGoogle):
        if exc.status in (404, 410):
            return HTTPException(status_code=404, detail="Este compromisso não existe mais no Google Calendar.")
        if exc.status == 429 or exc.motivo in ("rateLimitExceeded", "userRateLimitExceeded", "quotaExceeded"):
            return HTTPException(status_code=503, detail="O Google limitou os pedidos. Tente de novo em um minuto.")
    return falha_externa("google.agenda", exc, "O Google Calendar não respondeu como esperado. Tente de novo.")


_FALHAS_GOOGLE = (google.NaoConfigurado, google.ConexaoExpirada, google.ErroGoogle, httpx.HTTPError)


# ------------------------------------------------------------------ equipe

def _equipe(client, project_id: str) -> list[dict]:
    """Operacionais ativos e gerentes do projeto, uma linha por pessoa."""
    if not client.table("projects").select("id").eq("id", project_id).limit(1).execute().data:
        raise HTTPException(status_code=404, detail="Projeto não encontrado")
    operacionais = client.table("operacionais").select("id, nome, email").eq("project_id", project_id).eq("ativo", True).execute().data or []
    try:
        gerentes = [g["pessoa_id"] for g in client.table("projeto_gerentes").select("pessoa_id").eq("project_id", project_id).execute().data or []]
    except Exception as exc:  # noqa: BLE001
        if not any(m in str(exc) for m in MARCAS_TABELA_AUSENTE):  # sem a v16 não há vínculo de gerente
            raise
        gerentes = []
    emails = {e for o in operacionais if o.get("email") for e in (o["email"].strip(), o["email"].strip().lower())}
    contas = client.table("pessoa").select("id, nome, email").in_("email", sorted(emails)).execute().data or [] if emails else []
    por_email = {c["email"].lower(): c for c in contas}
    membros: dict[str, dict] = {}
    if gerentes:
        for p in client.table("pessoa").select("id, nome, email").in_("id", gerentes).execute().data or []:
            membros[p["id"]] = {"id": p["id"], "nome": p["nome"], "email": p["email"].lower(), "tem_conta": True}
    for o in operacionais:
        email = (o.get("email") or "").strip().lower()
        conta = por_email.get(email)
        chave = conta["id"] if conta else o["id"]
        membros.setdefault(chave, {"id": chave, "nome": o["nome"], "email": email or None, "tem_conta": bool(conta)})
    return sorted(membros.values(), key=lambda m: m["nome"].lower())


def _emails_de_convite(membros: list[dict], conexoes: dict[str, dict]) -> list[str]:
    """Quem conectou recebe na conta conectada, que pode não ser a do login."""
    emails = [(conexoes.get(m["id"]) or {}).get("google_email") or m["email"] for m in membros]
    return sorted({e.lower() for e in emails if e})


# ------------------------------------------------------------------ conta do Google

class Conectar(BaseModel):
    voltar: str = Field(..., max_length=300)

    @field_validator("voltar")
    @classmethod
    def _caminho_interno(cls, v: str) -> str:
        if not v.startswith("/") or v.startswith("//") or "\\" in v or any(ord(c) < 33 for c in v):
            raise ValueError("Endereço de volta inválido")
        return v


@router.post("/google/conectar")
def conectar(data: Conectar, pessoa: dict = Depends(get_current_pessoa)) -> dict:
    try:
        google.conexoes(get_client(), [pessoa["id"]])  # sem a v34, avisa antes de ir ao Google
    except Exception as exc:  # noqa: BLE001
        raise _erro_banco(exc)
    try:
        return {"url": google.url_de_autorizacao(pessoa, data.voltar)}
    except google.NaoConfigurado as exc:
        raise _erro_google(exc)


@router.get("/google/callback")
def callback(state: str = "", code: str = "", error: str = "", pessoa: dict = Depends(get_current_pessoa)) -> RedirectResponse:
    """Volta do Google. O pedido tem que ser da mesma pessoa que está logada."""
    def ir(caminho: str, resultado: str) -> RedirectResponse:
        base = os.environ.get("FRONTEND_URL", "http://localhost:3000").rstrip("/")
        sep = "&" if "?" in caminho else "?"
        return RedirectResponse(f"{base}{caminho}{sep}google={resultado}", status_code=303)

    try:
        pedido = google.ler_estado(state)
    except google.NaoConfigurado:
        pedido = None
    if not pedido or pedido.get("pessoa") != pessoa["id"]:
        return ir("/", "invalido")
    if error or not code:
        return ir(pedido["voltar"], "cancelado")
    try:
        conta = google.trocar_codigo(code)
        if not conta:
            return ir(pedido["voltar"], "sem_permissao")
        google.salvar(get_client(), pessoa["id"], *conta)
    except Exception as exc:  # noqa: BLE001
        registrar_falha_externa("google.agenda.conectar", exc, 303)
        return ir(pedido["voltar"], "erro")
    return ir(pedido["voltar"], "conectado")


@router.delete("/google", status_code=204)
def desconectar(pessoa: dict = Depends(get_current_pessoa)) -> None:
    try:
        google.desconectar(get_client(), pessoa["id"])
    except Exception as exc:  # noqa: BLE001
        raise _erro_banco(exc)


# ------------------------------------------------------------------ leitura

def _eventos_de_produto(client, project_id: str, de: date, ate: date) -> list[dict]:
    try:
        linhas = (
            client.table("produto_eventos").select("id, data, hora, titulo, detalhe").eq("project_id", project_id)
            .gte("data", de.isoformat()).lte("data", ate.isoformat()).execute().data or []
        )
    except Exception as exc:  # noqa: BLE001
        if tabela_ausente(exc):
            return []
        raise
    return [agenda.evento_de_produto(e) for e in linhas]


@router.get("/projetos/{project_id}")
def ver(project_id: str, de: Dia, ate: Dia, pessoa: dict = Depends(require_project_access)) -> dict:
    if not 0 <= (ate - de).days <= MAX_DIAS:
        raise HTTPException(status_code=422, detail=f"Peça de 1 a {MAX_DIAS} dias")
    client, eu = get_client(), pessoa["id"]
    configurado, conexoes = google.configurado(), {}
    try:
        membros = _equipe(client, project_id)
        eventos = _eventos_de_produto(client, project_id, de, ate)
        if configurado:
            try:
                conexoes = google.conexoes(client, sorted({m["id"] for m in membros if m["tem_conta"]} | {eu}))
            except Exception as exc:  # noqa: BLE001
                if not _sem_v34(exc):
                    raise
                configurado = False
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        raise _erro_banco(exc)

    estados = {m["id"]: "sem_conexao" for m in membros} | {eu: "sem_conexao"}
    calendarios: dict[str, list[dict]] = {}
    if conexoes:
        limites = agenda.limites(de, ate)

        def ler(item: tuple[str, dict]):
            try:
                return item[0], google.listar(item[1], *limites)
            except _FALHAS_GOOGLE as exc:
                return item[0], exc

        # Um calendário com problema não derruba os outros: a tela diz de quem é.
        with ThreadPoolExecutor(max_workers=8) as executor:
            for pid, r in executor.map(ler, conexoes.items()):
                if isinstance(r, list):
                    calendarios[pid], estados[pid] = r, "conectado"
                elif isinstance(r, google.ConexaoExpirada):
                    estados[pid] = "expirada"
                    if not conexoes[pid].get("expirada_em"):
                        google.marcar_expirada(client, pid)
                else:
                    registrar_falha_externa("google.agenda.listar", r, 200)
                    estados[pid] = "indisponivel"

    ids = {m["id"] for m in membros}
    eventos += agenda.montar(calendarios, eu, ids, project_id, _emails_de_convite(membros, conexoes))
    return {
        "configurado": configurado,
        "conta": {"estado": estados[eu], "email": (conexoes.get(eu) or {}).get("google_email")},
        "membros": [{"id": m["id"], "nome": m["nome"], "eu": m["id"] == eu, "estado": estados[m["id"]],
                     "recebe_convite": bool(m["email"])} for m in membros],
        "eventos": eventos,
    }


# ------------------------------------------------------------------ gravação

def _minha_conexao(client, pessoa: dict) -> dict:
    try:
        conexao = google.conexoes(client, [pessoa["id"]]).get(pessoa["id"])
    except Exception as exc:  # noqa: BLE001
        raise _erro_banco(exc)
    if not conexao:
        raise HTTPException(status_code=409, detail=MSG_CONECTAR)
    return conexao


def _convites(client, project_id: str) -> list[str]:
    membros = _equipe(client, project_id)
    return _emails_de_convite(membros, google.conexoes(client, [m["id"] for m in membros if m["tem_conta"]]))


def _meu_evento(conexao: dict, evento_id: str) -> dict:
    ev = google.buscar(conexao, evento_id)
    if ev.get("status") == "cancelled":
        raise google.ErroGoogle(410)
    if not agenda.sou_dono(ev):
        raise HTTPException(status_code=403, detail=MSG_DONO)
    return ev


def _serie(conexao: dict, ev: dict) -> dict | None:
    return google.buscar(conexao, ev["recurringEventId"]) if ev.get("recurringEventId") else None


@router.post("/projetos/{project_id}/eventos", status_code=201)
def criar_evento(project_id: str, data: agenda.CompromissoNovo, pessoa: dict = Depends(require_project_access)) -> dict:
    client = get_client()
    conexao = _minha_conexao(client, pessoa)
    try:
        equipe = _convites(client, project_id) if data.do_projeto else []
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        raise _erro_banco(exc)
    try:
        ev = google.criar(conexao, agenda.corpo_novo(data, project_id, conexao["google_email"], equipe))
    except _FALHAS_GOOGLE as exc:
        raise _erro_google(exc)
    return {"id": ev["id"]}


MSG_SERIE = {
    "dia_inteiro": "Para trocar entre horário e dia inteiro na série toda, crie uma nova série",
    "dias_fixos": "Esta série tem dias fixos: para mudar o dia de todas, edite no Google Calendar",
}


@router.patch("/projetos/{project_id}/eventos/{evento_id}", dependencies=[Depends(require_project_access)])
def editar_evento(project_id: str, evento_id: str, data: agenda.CompromissoUpdate, pessoa: dict = Depends(get_current_pessoa)) -> dict:
    conexao = _minha_conexao(get_client(), pessoa)
    try:
        ev = _meu_evento(conexao, evento_id)
        serie = _serie(conexao, ev) if data.escopo == "todas" else None
        corpo = agenda.corpo_edicao(data, ev, serie)
        if corpo:
            google.alterar(conexao, (serie or ev)["id"], corpo)
    except agenda.SerieIncompativel as exc:
        raise HTTPException(status_code=422, detail=MSG_SERIE[exc.motivo])
    except _FALHAS_GOOGLE as exc:
        raise _erro_google(exc)
    return {"id": (serie or ev)["id"]}


@router.delete("/projetos/{project_id}/eventos/{evento_id}", status_code=204, dependencies=[Depends(require_project_access)])
def apagar_evento(project_id: str, evento_id: str, escopo: agenda.Escopo = "esta", pessoa: dict = Depends(get_current_pessoa)) -> None:
    conexao = _minha_conexao(get_client(), pessoa)
    try:
        ev = _meu_evento(conexao, evento_id)
        google.apagar(conexao, (ev.get("recurringEventId") if escopo == "todas" else None) or ev["id"])
    except _FALHAS_GOOGLE as exc:
        raise _erro_google(exc)


@router.post("/projetos/{project_id}/eventos/{evento_id}/projeto")
def tornar_do_projeto(project_id: str, evento_id: str, pessoa: dict = Depends(require_project_access)) -> dict:
    """Marca como do projeto e convida quem falta. Serve também para quem entrou na equipe depois.
    Na série, vale para todas as ocorrências."""
    client = get_client()
    conexao = _minha_conexao(client, pessoa)
    try:
        equipe = _convites(client, project_id)
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        raise _erro_banco(exc)
    try:
        ev = _meu_evento(conexao, evento_id)
        ev = _serie(conexao, ev) or ev
        if agenda.projeto_do(ev) not in (None, project_id):
            raise HTTPException(status_code=409, detail="Este compromisso já é de outro projeto.")
        google.alterar(conexao, ev["id"], agenda.corpo_convite(ev, project_id, conexao["google_email"], equipe))
    except _FALHAS_GOOGLE as exc:
        raise _erro_google(exc)
    return {"id": ev["id"]}
