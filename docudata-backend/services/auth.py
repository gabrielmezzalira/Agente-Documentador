"""
Autenticação e RBAC (Phase 16). JWT em cookie httpOnly — sem tabela de
sessão, o próprio token é a fonte de verdade (sub=pessoa.id, email, cargo,
exp). Sem refresh token no MVP: expirado, pede login de novo.
"""
import os
import re
from datetime import datetime, timedelta, timezone
from typing import Optional

import bcrypt
import jwt
from fastapi import Cookie, Depends, HTTPException, Request

from services.acesso import DIRETORIA, EXIGE_GESTAO, GESTAO, OBSERVADORES, exigir_acesso
from services.supabase_client import get_client

_JWT_ALG = "HS256"
_JWT_EXP_HOURS = 8
_RESET_SENHA_EXP_MINUTES = 30
COOKIE_NAME = "docudata_session"

# Hierarquia de acesso. Um cargo alcança tudo que os abaixo dele alcançam, então
# require_role("lider") também passa para owner. Sem isso, cada rota restrita ao
# Líder precisaria listar owner à mão e uma delas ia ficar para trás.
_HIERARQUIA = ["operacional", "gerente", "lider", "owner"]
# Para LEITURA, a diretoria vale como líder e Operações como operacional. Escrita é barrada
# antes, em get_current_pessoa.
_EQUIVALE = {"cto": "lider", "coo": "lider", "operacoes": "operacional"}

SO_ACOMPANHA = "Seu perfil só acompanha os projetos, sem alterar nada."

# Únicas escritas de um observador: coisas da própria pessoa, a aba Operações e a resposta da
# diretoria a pedidos de sala, a reserva direta dela e o cancelamento (a rota ainda confere o cargo). Método e caminho exatos; rota nova nasce bloqueada.
_ID = r"[^/]+"
ESCRITAS_DE_OBSERVADOR = [
    (metodo, re.compile(caminho)) for metodo, caminho in (
        ("POST", r"/backlog"),
        ("POST", r"/backlog/reordenar"),
        ("PATCH", rf"/backlog/{_ID}"),
        ("DELETE", rf"/backlog/{_ID}"),
        ("POST", r"/perfil/conquistas/vistas"),
        ("PUT", r"/fotos"),
        ("DELETE", rf"/fotos/{_ID}"),
        ("POST", r"/agenda/google/conectar"),
        ("POST", r"/agenda/google/permissao"),
        ("DELETE", r"/agenda/google/permissao"),
        ("DELETE", r"/agenda/google"),
        ("POST", r"/agenda/eventos"),
        ("PATCH", rf"/agenda/eventos/{_ID}"),
        ("DELETE", rf"/agenda/eventos/{_ID}"),
        ("POST", r"/mcp-oauth/consentir"),
        ("POST", r"/mcp-oauth/recusar"),
        ("DELETE", rf"/mcp-oauth/conexoes/{_ID}"),
        ("POST", r"/operacoes/pessoas"),
        ("DELETE", rf"/operacoes/pessoas/{_ID}"),
        ("PUT", rf"/operacoes/pessoas/{_ID}/projetos"),
        ("POST", rf"/salas/pedidos/{_ID}/recusar"),
        ("POST", rf"/salas/pedidos/{_ID}/aprovar"),
        ("POST", rf"/salas/pedidos/{_ID}/cancelar"),
        ("POST", r"/salas/reservas"),
    )
]


def nivel(cargo: str) -> int:
    cargo = _EQUIVALE.get(cargo, cargo)
    return _HIERARQUIA.index(cargo) if cargo in _HIERARQUIA else -1


def hash_senha(senha: str) -> str:
    return bcrypt.hashpw(senha.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verificar_senha(senha: str, senha_hash: str) -> bool:
    return bcrypt.checkpw(senha.encode("utf-8"), senha_hash.encode("utf-8"))


def criar_jwt(pessoa_id: str, email: str, cargo: str) -> str:
    agora = datetime.now(timezone.utc)
    payload = {
        "sub": pessoa_id,
        "email": email,
        "cargo": cargo,
        "iat": agora,
        "exp": agora + timedelta(hours=_JWT_EXP_HOURS),
    }
    return jwt.encode(payload, os.environ["JWT_SECRET"], algorithm=_JWT_ALG)


def decodificar_jwt(token: str) -> dict:
    return jwt.decode(token, os.environ["JWT_SECRET"], algorithms=[_JWT_ALG])


def criar_jwt_reset_senha(pessoa_id: str, email: str) -> str:
    """Token de vida curta (30min) para o fluxo de 'esqueci minha senha'.
    Carrega purpose='password_reset' para não poder ser confundido com um
    token de sessão normal — ver decodificar_jwt_reset_senha."""
    agora = datetime.now(timezone.utc)
    payload = {
        "sub": pessoa_id,
        "email": email,
        "purpose": "password_reset",
        "iat": agora,
        "exp": agora + timedelta(minutes=_RESET_SENHA_EXP_MINUTES),
    }
    return jwt.encode(payload, os.environ["JWT_SECRET"], algorithm=_JWT_ALG)


def decodificar_jwt_reset_senha(token: str) -> dict:
    """Valida assinatura, expiração E o claim purpose — sem isso, qualquer
    JWT válido do sistema (inclusive um token de sessão de 8h) serviria para
    trocar a senha de qualquer pessoa."""
    payload = jwt.decode(token, os.environ["JWT_SECRET"], algorithms=[_JWT_ALG])
    if payload.get("purpose") != "password_reset":
        raise jwt.InvalidTokenError("Token não é de redefinição de senha")
    return payload


def _escrita_liberada(metodo: str, caminho: str) -> bool:
    return any(m == metodo and r.fullmatch(caminho) for m, r in ESCRITAS_DE_OBSERVADOR)


async def get_current_pessoa(
    request: Request,
    session: Optional[str] = Cookie(default=None, alias=COOKIE_NAME),
) -> dict:
    if not session:
        raise HTTPException(status_code=401, detail="Não autenticado")
    try:
        payload = decodificar_jwt(session)
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail="Sessão inválida ou expirada")
    if (
        payload["cargo"] in OBSERVADORES
        and request.method not in ("GET", "HEAD", "OPTIONS")
        and not _escrita_liberada(request.method, request.scope["path"])
    ):
        raise HTTPException(status_code=403, detail=SO_ACOMPANHA)
    return {"id": payload["sub"], "email": payload["email"], "cargo": payload["cargo"]}


def require_role(cargo_minimo: str):
    """Exige o cargo informado ou qualquer um acima dele na hierarquia."""
    async def _dep(pessoa: dict = Depends(get_current_pessoa)) -> dict:
        if nivel(pessoa["cargo"]) < nivel(cargo_minimo):
            raise HTTPException(status_code=403, detail=f"Acesso restrito a {cargo_minimo}")
        if nivel(cargo_minimo) >= nivel("gerente"):
            pessoa[EXIGE_GESTAO] = True
        return pessoa
    return _dep


async def require_not_operacional(pessoa: dict = Depends(get_current_pessoa)) -> dict:
    if pessoa["cargo"] in ("operacional", "operacoes"):
        raise HTTPException(status_code=403, detail="Acesso restrito a Gerente/Líder")
    pessoa[EXIGE_GESTAO] = True
    return pessoa


async def require_leitura_gestao(pessoa: dict = Depends(get_current_pessoa)) -> dict:
    """Só para LEITURA, sempre junto da checagem de projeto: gestão, diretoria e Operações."""
    if pessoa["cargo"] not in GESTAO + OBSERVADORES:
        raise HTTPException(status_code=403, detail="Acesso restrito a Gerente/Líder")
    pessoa[EXIGE_GESTAO] = True
    return pessoa


async def require_lideranca_ou_operacoes(pessoa: dict = Depends(get_current_pessoa)) -> dict:
    """Leitura de liderança que Operações também faz, filtrada pelos projetos liberados."""
    if pessoa["cargo"] not in ("lider", "owner", "operacoes") + DIRETORIA:
        raise HTTPException(status_code=403, detail="Acesso restrito a lider")
    pessoa[EXIGE_GESTAO] = True
    return pessoa


class _ClienteTardio:
    """Só abre o cliente Supabase quando alguma regra realmente consulta o banco
    (owner/líder não consultam nada)."""
    def __getattr__(self, nome):
        return getattr(get_client(), nome)


async def require_project_access(project_id: str, pessoa: dict = Depends(get_current_pessoa)) -> dict:
    exigir_acesso(_ClienteTardio(), pessoa, project_id)
    return pessoa
