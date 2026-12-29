"""Entrar e criar conta com o Google do CITi.

O Google confirma que o e-mail é da pessoa. Nada do Google é guardado aqui: o acesso ao Calendar
é outra autorização, pedida só no Perfil ou na Agenda (services/google_agenda.py).
"""
from __future__ import annotations

import hashlib
import json
import secrets
from urllib.parse import urlencode

from cryptography.fernet import InvalidToken

from services import google_agenda as google

COOKIE_PEDIDO = "docudata_google_pedido"
COOKIE_CADASTRO = "docudata_google_cadastro"
CADASTRO_SEGUNDOS = 1800


def caminho_interno(v: str) -> bool:
    return v.startswith("/") and not v.startswith("//") and "\\" not in v and not any(ord(c) < 33 for c in v)


def _redirecionamento() -> str:
    return google.endereco_do_site() + "/api/auth/google/callback"


def _resumo(segredo: str) -> str:
    return hashlib.sha256(segredo.encode()).hexdigest()


def _fechar(dados: dict) -> str:
    return google._fernet().encrypt(json.dumps(dados).encode()).decode()


def _abrir(texto: str, uso: str, segundos: int) -> dict | None:
    try:
        dados = json.loads(google._fernet().decrypt(texto.encode(), ttl=segundos))
    except (InvalidToken, ValueError):
        return None
    return dados if isinstance(dados, dict) and dados.get("uso") == uso else None


def pedir(voltar: str) -> tuple[str, str]:
    """(endereço do Google, segredo que fica em cookie). O segredo prende o pedido a este navegador:
    sem ele, um link pronto poderia pôr alguém dentro da conta de outra pessoa."""
    cid, _ = google._credenciais()
    segredo = secrets.token_urlsafe(32)
    estado = _fechar({"uso": "entrar", "voltar": voltar if caminho_interno(voltar) else "/", "navegador": _resumo(segredo)})
    return google.AUTORIZAR + "?" + urlencode({
        "client_id": cid, "redirect_uri": _redirecionamento(), "response_type": "code",
        "scope": "openid email profile", "prompt": "select_account", "hd": google._dominio(), "state": estado,
    }), segredo


def ler_pedido(estado: str, segredo: str) -> dict | None:
    dados = _abrir(estado, "entrar", google.ESTADO_SEGUNDOS)
    ok = dados and segredo and secrets.compare_digest(dados["navegador"], _resumo(segredo))
    return dados if ok else None


def quem_entrou(codigo: str) -> tuple[str, str]:
    """(e-mail confirmado, nome) da conta escolhida no Google."""
    dados = google.identidade(google.trocar(codigo, _redirecionamento()))
    return dados["email"], str(dados.get("name") or "")


def selo_de_cadastro(email: str, nome: str) -> str:
    return _fechar({"uso": "cadastro", "email": email, "nome": nome})


def ler_selo(selo: str) -> dict | None:
    return _abrir(selo, "cadastro", CADASTRO_SEGUNDOS)
