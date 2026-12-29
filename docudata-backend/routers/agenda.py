"""Aba Agenda de Tech e PTA e agenda do Meu backlog: espelho do Google Calendar da equipe.

Cada pessoa conecta a própria conta. Ler a agenda de um projeto exige acesso a ele; gravar é sempre na agenda
de quem está logado, e só no que ela criou. Os eventos cadastrados em Produto aparecem junto,
só para leitura.
"""
from __future__ import annotations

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
from services.acesso import DIRETORIA, OBSERVADORES, _ids_vinculados_gerente
from services.auth import SO_ACOMPANHA, get_current_pessoa, require_project_access
from services.google_login import caminho_interno
from services.produto.dados import MARCAS_TABELA_AUSENTE, tabela_ausente
from services.supabase_client import get_client

router = APIRouter(prefix="/agenda", tags=["agenda"])

MAX_DIAS = 45  # a visão de mês mostra até seis semanas
Dia = Annotated[date, Query(ge=date(2000, 1, 1), le=date(2100, 1, 1))]
MSG_NAO_CONFIGURADO = "O Google Calendar ainda não está configurado no servidor."
MSG_SEM_V34 = "A conexão com o Google Calendar ainda não está ativada no servidor (migrações v34 e v35)."
MSG_CONECTAR = "Conecte sua conta do Google para marcar compromissos."
MSG_PERMITIR = "Permita o acesso ao seu Google Calendar para marcar compromissos."
MSG_RECONECTAR = "Sua conexão com o Google expirou. Conecte a conta de novo."
MSG_DONO = "Só quem criou o compromisso pode mudá-lo."
MSG_AGENDA_EQUIPE = "Seu perfil não abre a agenda da equipe do projeto."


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

def _equipes(client, ids: list[str]) -> dict[str, list[dict]]:
    """Projeto -> operacionais ativos e gerentes dele, uma linha por pessoa."""
    if not ids:
        return {}
    operacionais = client.table("operacionais").select("id, project_id, nome, email").in_("project_id", ids).eq("ativo", True).execute().data or []
    try:
        gerentes = client.table("projeto_gerentes").select("project_id, pessoa_id").in_("project_id", ids).execute().data or []
    except Exception as exc:  # noqa: BLE001
        if not any(m in str(exc) for m in MARCAS_TABELA_AUSENTE):  # sem a v16 não há vínculo de gerente
            raise
        gerentes = []
    emails = {e for o in operacionais if o.get("email") for e in (o["email"].strip(), o["email"].strip().lower())}
    contas = client.table("pessoa").select("id, nome, email").in_("email", sorted(emails)).execute().data or [] if emails else []
    por_email = {c["email"].lower(): c for c in contas}
    ids_gerentes = sorted({g["pessoa_id"] for g in gerentes})
    por_id = {p["id"]: p for p in client.table("pessoa").select("id, nome, email").in_("id", ids_gerentes).execute().data or []} if ids_gerentes else {}
    membros: dict[str, dict[str, dict]] = {i: {} for i in ids}
    for g in gerentes:
        if p := por_id.get(g["pessoa_id"]):
            membros[g["project_id"]][p["id"]] = {"id": p["id"], "nome": p["nome"], "email": p["email"].lower(), "tem_conta": True}
    for o in operacionais:
        email = (o.get("email") or "").strip().lower()
        conta = por_email.get(email)
        chave = conta["id"] if conta else o["id"]
        membros[o["project_id"]].setdefault(chave, {"id": chave, "nome": o["nome"], "email": email or None, "tem_conta": bool(conta)})
    return {i: sorted(m.values(), key=lambda x: x["nome"].lower()) for i, m in membros.items()}


def _projeto(client, project_id: str) -> dict:
    linhas = client.table("projects").select("id, name, subarea").eq("id", project_id).limit(1).execute().data
    if not linhas:
        raise HTTPException(status_code=404, detail="Projeto não encontrado")
    return linhas[0]


def _meus_projetos(client, pessoa: dict) -> list[dict]:
    """Projetos não entregues em que a pessoa trabalha, como gerente ou na equipe. Para líder e owner,
    ver todos os projetos não é participar deles."""
    if pessoa.get("cargo") == "operacoes":  # não entra na agenda de equipe nenhuma
        return []
    ids = set(_ids_vinculados_gerente(client, pessoa["id"]) or ())
    emails = sorted({pessoa["email"], pessoa["email"].lower()})
    ids |= {o["project_id"] for o in client.table("operacionais").select("project_id").in_("email", emails).eq("ativo", True).execute().data or []}
    if not ids:
        return []
    linhas = client.table("projects").select("id, name, subarea, is_delivered").in_("id", sorted(ids)).execute().data or []
    if pessoa.get("cargo") in DIRETORIA:
        linhas = [p for p in linhas if p.get("subarea") != "pta"]
    return sorted((p for p in linhas if not p.get("is_delivered")), key=lambda p: p["name"].lower())


def _emails_de_convite(membros: list[dict], conexoes: dict[str, dict]) -> list[str]:
    """Quem conectou recebe na conta conectada, que pode não ser a do login."""
    emails = [(conexoes.get(m["id"]) or {}).get("google_email") or m["email"] for m in membros]
    return sorted({e.lower() for e in emails if e})


# ------------------------------------------------------------------ conta do Google

class Conectar(BaseModel):
    voltar: str = Field(..., max_length=300)
    liberar: bool = False

    @field_validator("voltar")
    @classmethod
    def _caminho_interno(cls, v: str) -> str:
        if not caminho_interno(v):
            raise ValueError("Endereço de volta inválido")
        return v


def _estado_da_conta(conexao: dict | None) -> str:
    if not conexao:
        return "sem_conexao"
    if conexao.get("expirada_em"):
        return "expirada"
    return "conectado" if conexao.get("agenda_liberada_em") else "sem_permissao"


@router.get("/google")
def minha_conta(pessoa: dict = Depends(get_current_pessoa)) -> dict:
    """Conta conectada, para o Perfil. Não chama o Google."""
    configurado, conexao = google.configurado(), None
    try:
        conexao = google.conexoes(get_client(), [pessoa["id"]]).get(pessoa["id"])
    except Exception as exc:  # noqa: BLE001
        if not _sem_v34(exc):
            raise _erro_banco(exc)
        configurado = False
    return {"configurado": configurado, "conta": {"estado": _estado_da_conta(conexao), "email": (conexao or {}).get("google_email")}}


@router.post("/google/conectar")
def conectar(data: Conectar, pessoa: dict = Depends(get_current_pessoa)) -> dict:
    try:
        google.conexoes(get_client(), [pessoa["id"]])  # sem a v34, avisa antes de ir ao Google
    except Exception as exc:  # noqa: BLE001
        raise _erro_banco(exc)
    try:
        return {"url": google.url_de_autorizacao(pessoa, data.voltar, data.liberar)}
    except google.NaoConfigurado as exc:
        raise _erro_google(exc)


@router.get("/google/callback")
def callback(state: str = "", code: str = "", error: str = "", pessoa: dict = Depends(get_current_pessoa)) -> RedirectResponse:
    """Volta do Google. O pedido tem que ser da mesma pessoa que está logada."""
    def ir(caminho: str, resultado: str) -> RedirectResponse:
        sep = "&" if "?" in caminho else "?"
        return RedirectResponse(f"{google.endereco_do_site()}{caminho}{sep}google={resultado}", status_code=303)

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
        google.salvar(get_client(), pessoa["id"], *conta, liberar=bool(pedido.get("liberar")))
    except google.ContaDeFora:
        return ir(pedido["voltar"], "outra_conta")
    except Exception as exc:  # noqa: BLE001
        registrar_falha_externa("google.agenda.conectar", exc, 303)
        return ir(pedido["voltar"], "erro")
    return ir(pedido["voltar"], "conectado")


def _liberar(pessoa: dict, sim: bool) -> None:
    client = get_client()
    try:
        if not google.conexoes(client, [pessoa["id"]]):
            raise HTTPException(status_code=409, detail=MSG_CONECTAR)
        google.liberar(client, pessoa["id"], sim)
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        raise _erro_banco(exc)


@router.post("/google/permissao", status_code=204)
def permitir(pessoa: dict = Depends(get_current_pessoa)) -> None:
    _liberar(pessoa, True)


@router.delete("/google/permissao", status_code=204)
def retirar_permissao(pessoa: dict = Depends(get_current_pessoa)) -> None:
    _liberar(pessoa, False)


@router.delete("/google", status_code=204)
def desconectar(pessoa: dict = Depends(get_current_pessoa)) -> None:
    try:
        google.desconectar(get_client(), pessoa["id"])
    except Exception as exc:  # noqa: BLE001
        raise _erro_banco(exc)


# ------------------------------------------------------------------ leitura

def _eventos_de_produto(client, ids: list[str], de: date, ate: date) -> list[dict]:
    if not ids:
        return []
    try:
        linhas = (
            client.table("produto_eventos").select("id, project_id, data, hora, titulo, detalhe").in_("project_id", ids)
            .gte("data", de.isoformat()).lte("data", ate.isoformat()).execute().data or []
        )
    except Exception as exc:  # noqa: BLE001
        if tabela_ausente(exc):
            return []
        raise
    return [agenda.evento_de_produto(e) for e in linhas]


def _ler_calendarios(client, conexoes: dict[str, dict], de: date, ate: date) -> tuple[dict[str, list[dict]], dict[str, str]]:
    """Eventos e estado da conexão de cada pessoa. Um calendário com problema não derruba os
    outros: a tela diz de quem é."""
    calendarios, estados = {}, {}
    if not conexoes:
        return calendarios, estados
    limites = agenda.limites(de, ate)

    def ler(item: tuple[str, dict]):
        try:
            return item[0], google.listar(item[1], *limites)
        except _FALHAS_GOOGLE as exc:
            return item[0], exc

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
    return calendarios, estados


def _montar_agenda(client, eu: dict, projetos: list[dict], de: date, ate: date, *, pessoal: bool) -> dict:
    """`pessoal` (Meu backlog): só o calendário de quem pede é lido, por inteiro."""
    if not 0 <= (ate - de).days <= MAX_DIAS:
        raise HTTPException(status_code=422, detail=f"Peça de 1 a {MAX_DIAS} dias")
    configurado, conexoes, ids = google.configurado(), {}, [p["id"] for p in projetos]
    try:
        equipes = _equipes(client, ids)
        membros = {m["id"]: m for lista in equipes.values() for m in lista}
        if pessoal and eu["id"] not in membros:
            conta = client.table("pessoa").select("nome").eq("id", eu["id"]).limit(1).execute().data
            membros[eu["id"]] = {"id": eu["id"], "nome": conta[0]["nome"] if conta else eu["email"], "email": eu["email"], "tem_conta": True}
        eventos = [] if pessoal else _eventos_de_produto(client, ids, de, ate)
        if configurado:
            try:
                conexoes = google.conexoes(client, sorted({m["id"] for m in membros.values() if m["tem_conta"]} | {eu["id"]}))
            except Exception as exc:  # noqa: BLE001
                if not _sem_v34(exc):
                    raise
                configurado = False
    except Exception as exc:  # noqa: BLE001
        raise _erro_banco(exc)

    a_ler = {k: v for k, v in conexoes.items() if v.get("agenda_liberada_em") and (not pessoal or k == eu["id"])}
    calendarios, estados = _ler_calendarios(client, a_ler, de, ate)

    def estado(pid: str) -> str:
        return estados.get(pid) or _estado_da_conta(conexoes.get(pid))

    convites = {pid: _emails_de_convite(lista, conexoes) for pid, lista in equipes.items()}
    eventos += agenda.montar(calendarios, eu["id"], set(membros), convites)
    return {
        "configurado": configurado,
        "conta": {"estado": estado(eu["id"]), "email": (conexoes.get(eu["id"]) or {}).get("google_email")},
        # Produto (`dev`) tem agenda própria, que não usa o Google: nela não se marca por aqui.
        "projetos": [{"id": p["id"], "nome": p["name"], "marca_no_google": p.get("subarea") != "dev"} for p in projetos],
        "membros": [{"id": m["id"], "nome": m["nome"], "eu": m["id"] == eu["id"], "estado": estado(m["id"]),
                     "recebe_convite": bool(m["email"])} for m in sorted(membros.values(), key=lambda m: m["nome"].lower())],
        "eventos": eventos,
    }


@router.get("/projetos/{project_id}")
def ver(project_id: str, de: Dia, ate: Dia, pessoa: dict = Depends(require_project_access)) -> dict:
    if pessoa["cargo"] == "operacoes":  # a agenda tem compromissos pessoais da equipe
        raise HTTPException(status_code=403, detail=MSG_AGENDA_EQUIPE)
    client = get_client()
    try:
        projeto = _projeto(client, project_id)
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        raise _erro_banco(exc)
    return _montar_agenda(client, pessoa, [projeto], de, ate, pessoal=False)


@router.get("/minha")
def minha(de: Dia, ate: Dia, pessoa: dict = Depends(get_current_pessoa)) -> dict:
    """Agenda do Meu backlog: só a da pessoa. Os projetos vêm para marcar compromissos neles."""
    client = get_client()
    try:
        projetos = _meus_projetos(client, pessoa)
    except Exception as exc:  # noqa: BLE001
        raise _erro_banco(exc)
    return _montar_agenda(client, pessoa, projetos, de, ate, pessoal=True)


# ------------------------------------------------------------------ gravação

def _minha_conexao(client, pessoa: dict) -> dict:
    try:
        conexao = google.conexoes(client, [pessoa["id"]]).get(pessoa["id"])
    except Exception as exc:  # noqa: BLE001
        raise _erro_banco(exc)
    if not conexao:
        raise HTTPException(status_code=409, detail=MSG_CONECTAR)
    if not conexao.get("agenda_liberada_em"):
        raise HTTPException(status_code=409, detail=MSG_PERMITIR)
    return conexao


def _convites(client, project_id: str) -> list[str]:
    _projeto(client, project_id)
    membros = _equipes(client, [project_id])[project_id]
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


def _recusar_evento_de_projeto(pessoa: dict, conexao: dict, ev: dict, escopo: str) -> None:
    """Mudar um compromisso de projeto mexe na agenda da equipe: quem só observa não faz, mesmo
    sendo o organizador (criou antes de trocar de cargo, por exemplo)."""
    if pessoa["cargo"] not in OBSERVADORES:
        return
    serie = _serie(conexao, ev) if escopo == "todas" else None
    if agenda.projeto_do(ev) or (serie and agenda.projeto_do(serie)):
        raise HTTPException(status_code=403, detail=SO_ACOMPANHA)


def _criar(conexao: dict, data: agenda.CompromissoNovo, project_id: str | None, equipe: list[str]) -> dict:
    try:
        ev = google.criar(conexao, agenda.corpo_novo(data, project_id, conexao["google_email"], equipe))
    except _FALHAS_GOOGLE as exc:
        raise _erro_google(exc)
    return {"id": ev["id"]}


@router.post("/eventos", status_code=201)
def criar_pessoal(data: agenda.CompromissoNovo, pessoa: dict = Depends(get_current_pessoa)) -> dict:
    """Compromisso só na agenda de quem marcou, sem convidados."""
    return _criar(_minha_conexao(get_client(), pessoa), data, None, [])


@router.post("/projetos/{project_id}/eventos", status_code=201)
def criar_do_projeto(project_id: str, data: agenda.CompromissoNovo, pessoa: dict = Depends(require_project_access)) -> dict:
    client = get_client()
    conexao = _minha_conexao(client, pessoa)
    try:
        equipe = _convites(client, project_id)
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        raise _erro_banco(exc)
    return _criar(conexao, data, project_id, equipe)


MSG_SERIE = {
    "dia_inteiro": "Para trocar entre horário e dia inteiro na série toda, crie uma nova série",
    "dias_fixos": "Esta série tem dias fixos: para mudar o dia de todas, edite no Google Calendar",
}


# Editar e apagar não dependem do projeto: o evento é da agenda de quem está logado.
@router.patch("/eventos/{evento_id}")
def editar_evento(evento_id: str, data: agenda.CompromissoUpdate, pessoa: dict = Depends(get_current_pessoa)) -> dict:
    conexao = _minha_conexao(get_client(), pessoa)
    try:
        ev = _meu_evento(conexao, evento_id)
        _recusar_evento_de_projeto(pessoa, conexao, ev, data.escopo)
        serie = _serie(conexao, ev) if data.escopo == "todas" else None
        corpo = agenda.corpo_edicao(data, ev, serie)
        if corpo:
            google.alterar(conexao, (serie or ev)["id"], corpo)
    except agenda.SerieIncompativel as exc:
        raise HTTPException(status_code=422, detail=MSG_SERIE[exc.motivo])
    except _FALHAS_GOOGLE as exc:
        raise _erro_google(exc)
    return {"id": (serie or ev)["id"]}


@router.delete("/eventos/{evento_id}", status_code=204)
def apagar_evento(evento_id: str, escopo: agenda.Escopo = "esta", pessoa: dict = Depends(get_current_pessoa)) -> None:
    conexao = _minha_conexao(get_client(), pessoa)
    try:
        ev = _meu_evento(conexao, evento_id)
        _recusar_evento_de_projeto(pessoa, conexao, ev, escopo)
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
