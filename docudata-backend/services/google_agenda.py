"""Google Calendar por pessoa: conexão OAuth e chamadas à agenda principal dela.

O refresh token fica criptografado no banco e nunca sai do servidor. Os compromissos
não são guardados: cada leitura vai ao Google.
"""
from __future__ import annotations

import json
import os
import time
from datetime import datetime, timezone
from urllib.parse import quote, urlencode

import httpx
import jwt
from cryptography.fernet import Fernet, InvalidToken

AUTORIZAR = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN = "https://oauth2.googleapis.com/token"
REVOGAR = "https://oauth2.googleapis.com/revoke"
EVENTOS = "https://www.googleapis.com/calendar/v3/calendars/primary/events"
# Só os eventos das agendas da própria pessoa, sem as que outros compartilharam com ela.
ESCOPO_AGENDA = "https://www.googleapis.com/auth/calendar.events.owned"

TABELA = "google_agenda_conexoes"
ESTADO_SEGUNDOS = 600
FUSO = "America/Sao_Paulo"
_ESPERA = 15.0

# token cifrado -> (access token, validade). Sem a linha no banco, a entrada nunca é consultada.
_acessos: dict[str, tuple[str, float]] = {}


class NaoConfigurado(Exception):
    """Faltam as credenciais do Google Calendar ou a chave de criptografia."""


class ConexaoExpirada(Exception):
    """A pessoa revogou o acesso, ou o Google o encerrou: precisa conectar de novo."""


class ContaDeFora(Exception):
    """A conta escolhida no Google não é do CITi."""


class ErroGoogle(Exception):
    def __init__(self, status: int, motivo: str = ""):
        super().__init__(f"Google Calendar respondeu {status} {motivo}".strip())
        self.status, self.motivo = status, motivo


def _credenciais() -> tuple[str, str]:
    cid = os.environ.get("GOOGLE_CALENDAR_CLIENT_ID", "").strip()
    segredo = os.environ.get("GOOGLE_CALENDAR_CLIENT_SECRET", "").strip()
    if not cid or not segredo:
        raise NaoConfigurado
    return cid, segredo


def configurado() -> bool:
    try:
        _credenciais()
        _fernet()
    except NaoConfigurado:
        return False
    return True


def _fernet() -> Fernet:
    try:
        return Fernet(os.environ.get("DOCUDATA_SECRETS_KEY", "").encode())
    except ValueError as exc:
        raise NaoConfigurado from exc


def _dominio() -> str:
    return (os.environ.get("GOOGLE_CALENDAR_DOMINIO", "").strip() or "citi.org.br").lower()


def endereco_do_site() -> str:
    return os.environ.get("FRONTEND_URL", "http://localhost:3000").rstrip("/")


def _redirecionamento() -> str:
    return endereco_do_site() + "/api/agenda/google/callback"


# ------------------------------------------------------------------ conexão da conta

def url_de_autorizacao(pessoa: dict, voltar: str, liberar: bool) -> str:
    """`liberar`: a pessoa já leu o aviso e permite mostrar a agenda aos colegas."""
    cid, _ = _credenciais()
    estado = _fernet().encrypt(json.dumps({"uso": "agenda", "pessoa": pessoa["id"], "voltar": voltar, "liberar": liberar}).encode()).decode()
    do_citi = pessoa["email"].lower().endswith(f"@{_dominio()}")
    return AUTORIZAR + "?" + urlencode({
        "client_id": cid, "redirect_uri": _redirecionamento(), "response_type": "code",
        "scope": f"openid email {ESCOPO_AGENDA}", "access_type": "offline", "prompt": "consent" if do_citi else "select_account consent",
        "hd": _dominio(), "state": estado, **({"login_hint": pessoa["email"]} if do_citi else {}),
    })


def ler_estado(estado: str) -> dict | None:
    """O pedido de conexão, ou None se foi alterado ou passou de 10 minutos."""
    try:
        dados = json.loads(_fernet().decrypt(estado.encode(), ttl=ESTADO_SEGUNDOS))
    except (InvalidToken, ValueError):
        return None
    return dados if isinstance(dados, dict) and dados.get("uso") == "agenda" else None


def trocar(codigo: str, redirecionamento: str) -> dict:
    """Troca o código da volta do Google pelos tokens."""
    cid, segredo = _credenciais()
    r = httpx.post(TOKEN, timeout=_ESPERA, data={
        "code": codigo, "client_id": cid, "client_secret": segredo,
        "redirect_uri": redirecionamento, "grant_type": "authorization_code",
    })
    if r.status_code != 200:
        raise ErroGoogle(r.status_code, _motivo(r))
    return r.json()


def identidade(tokens: dict) -> dict:
    """Dados da conta no `id_token`, com o e-mail em minúsculas. Só aceita conta do Workspace do CITi.
    A assinatura não é conferida porque o token veio direto do Google, por HTTPS e com a nossa chave."""
    cid, _ = _credenciais()
    try:
        d = jwt.decode(tokens.get("id_token") or "", options={"verify_signature": False})
    except jwt.PyJWTError as exc:
        raise ErroGoogle(200, "id_token inválido") from exc
    emissor = d.get("iss") in ("https://accounts.google.com", "accounts.google.com")
    if not emissor or d.get("aud") != cid or d.get("exp", 0) < time.time() or not d.get("email") or d.get("email_verified") is not True:
        raise ErroGoogle(200, "id_token recusado")
    email = d["email"].lower()
    # O `hd` do pedido só sugere a conta; o do token diz de qual Workspace ela é.
    if str(d.get("hd", "")).lower() != _dominio() or not email.endswith(f"@{_dominio()}"):
        raise ContaDeFora
    return {**d, "email": email}


def trocar_codigo(codigo: str) -> tuple[str, str] | None:
    """(e-mail, refresh token cifrado). None se a pessoa desmarcou a permissão da agenda."""
    d = trocar(codigo, _redirecionamento())
    if ESCOPO_AGENDA not in d.get("scope", "").split() or not d.get("refresh_token"):
        return None
    email = identidade(d)["email"]
    return email, _fernet().encrypt(d["refresh_token"].encode()).decode()


def salvar(client, pessoa_id: str, email: str, token_cifrado: str, liberar: bool) -> None:
    """Reconectar a mesma conta mantém a permissão dada; trocar de conta pede de novo."""
    antes, agora = conexoes(client, [pessoa_id]).get(pessoa_id) or {}, datetime.now(timezone.utc).isoformat()
    mantida = antes.get("agenda_liberada_em") if antes.get("google_email") == email else None
    client.table(TABELA).upsert({
        "pessoa_id": pessoa_id, "google_email": email, "token_cifrado": token_cifrado,
        "conectado_em": agora, "expirada_em": None, "agenda_liberada_em": agora if liberar else mantida,
    }, on_conflict="pessoa_id").execute()


def conexoes(client, pessoa_ids: list[str]) -> dict[str, dict]:
    if not pessoa_ids:
        return {}
    r = client.table(TABELA).select("pessoa_id, google_email, token_cifrado, expirada_em, agenda_liberada_em").in_("pessoa_id", pessoa_ids).execute()
    return {c["pessoa_id"]: c for c in r.data or []}


def marcar_expirada(client, pessoa_id: str) -> None:
    client.table(TABELA).update({"expirada_em": datetime.now(timezone.utc).isoformat()}).eq("pessoa_id", pessoa_id).execute()


def liberar(client, pessoa_id: str, sim: bool) -> None:
    """Mostra ou deixa de mostrar a agenda da pessoa no DocuData."""
    quando = datetime.now(timezone.utc).isoformat() if sim else None
    client.table(TABELA).update({"agenda_liberada_em": quando}).eq("pessoa_id", pessoa_id).execute()


def desconectar(client, pessoa_id: str) -> None:
    """Apaga daqui e avisa o Google. A falha no aviso não impede apagar."""
    conexao = conexoes(client, [pessoa_id]).get(pessoa_id)
    if not conexao:
        return
    client.table(TABELA).delete().eq("pessoa_id", pessoa_id).execute()
    _acessos.pop(conexao["token_cifrado"], None)
    try:
        httpx.post(REVOGAR, timeout=_ESPERA, data={"token": _decifrar(conexao)})
    except (httpx.HTTPError, ConexaoExpirada, NaoConfigurado):
        pass


def _decifrar(conexao: dict) -> str:
    try:
        return _fernet().decrypt(conexao["token_cifrado"].encode()).decode()
    except InvalidToken as exc:  # a DOCUDATA_SECRETS_KEY mudou
        raise ConexaoExpirada from exc


def _acesso(conexao: dict, renovar: bool = False) -> str:
    chave = conexao["token_cifrado"]
    guardado = _acessos.get(chave)
    if guardado and not renovar and guardado[1] > time.time():
        return guardado[0]
    if conexao.get("expirada_em"):
        raise ConexaoExpirada
    cid, segredo = _credenciais()
    r = httpx.post(TOKEN, timeout=_ESPERA, data={
        "refresh_token": _decifrar(conexao), "client_id": cid, "client_secret": segredo, "grant_type": "refresh_token",
    })
    if r.status_code != 200:
        if _motivo(r) == "invalid_grant":
            raise ConexaoExpirada
        raise ErroGoogle(r.status_code, _motivo(r))
    d = r.json()
    _acessos[chave] = (d["access_token"], time.time() + int(d.get("expires_in", 3600)) - 60)
    return d["access_token"]


# ------------------------------------------------------------------ eventos

def _motivo(r: httpx.Response) -> str:
    """Só o código do erro: o texto pode citar título e e-mail e iria para o log."""
    try:
        e = r.json().get("error")
    except (ValueError, AttributeError):
        return ""
    if isinstance(e, dict):
        itens = e.get("errors") or [{}]
        return str(itens[0].get("reason") or e.get("status") or "")
    return str(e or "")


def _chamar(conexao: dict, metodo: str, evento_id: str = "", params: dict | None = None, corpo: dict | None = None) -> dict:
    url = EVENTOS + (f"/{quote(evento_id, safe='')}" if evento_id else "")
    for tentativa in (0, 1):
        r = httpx.request(metodo, url, params=params, json=corpo, timeout=_ESPERA,
                          headers={"Authorization": f"Bearer {_acesso(conexao, renovar=tentativa == 1)}"})
        if r.status_code != 401:
            break
    if r.status_code == 401:
        raise ConexaoExpirada
    if r.status_code >= 400:
        raise ErroGoogle(r.status_code, _motivo(r))
    return r.json() if r.content else {}


def listar(conexao: dict, inicio: str, fim: str) -> list[dict]:
    """Eventos do intervalo, com cada repetição como um item."""
    itens, pagina = [], None
    while True:
        r = _chamar(conexao, "GET", params={
            "timeMin": inicio, "timeMax": fim, "singleEvents": "true", "orderBy": "startTime",
            "timeZone": FUSO, "maxResults": 2500, "eventTypes": ["default", "focusTime", "outOfOffice"],
            **({"pageToken": pagina} if pagina else {}),
        })
        itens += r.get("items", [])
        pagina = r.get("nextPageToken")
        if not pagina:
            return itens


def buscar(conexao: dict, evento_id: str) -> dict:
    return _chamar(conexao, "GET", evento_id, {"timeZone": FUSO})


# Quem é convidado recebe o aviso do próprio Google, como se o evento tivesse sido criado lá.
_ENVIO = {"sendUpdates": "all", "conferenceDataVersion": 1}


def criar(conexao: dict, corpo: dict) -> dict:
    return _chamar(conexao, "POST", params=_ENVIO, corpo=corpo)


def alterar(conexao: dict, evento_id: str, corpo: dict) -> dict:
    return _chamar(conexao, "PATCH", evento_id, _ENVIO, corpo)


def apagar(conexao: dict, evento_id: str) -> None:
    _chamar(conexao, "DELETE", evento_id, {"sendUpdates": "all"})
