import logging
import os
import re

import jwt
from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response
from fastapi.responses import RedirectResponse

from core.observability import registrar_falha_externa
from core.rate_limit import LOGIN_RATE_LIMIT, SIGNUP_RATE_LIMIT, limiter
from models.schemas import (
    ForgotPasswordRequest,
    LoginRequest,
    LoginResponse,
    MeResponse,
    OperacionalSemContaResponse,
    ResetPasswordRequest,
    SignupClaimRequest,
    SignupNovoRequest,
)
from mcp_remoto import tokens
from services import google_agenda as google
from services import google_login
from services.auth import (
    COOKIE_NAME,
    criar_jwt,
    criar_jwt_reset_senha,
    decodificar_jwt_reset_senha,
    get_current_pessoa,
    hash_senha,
    verificar_senha,
)
from services.email_service import email_esqueci_senha, send_email
from services.supabase_client import get_client

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["auth"])

# O limite é por IP e conta tentativas antes de qualquer consulta ao banco: o
# 429 sai igual para e-mail existente e inexistente, então não vira oráculo de
# enumeração de contas.


def _set_session_cookie(response: Response, pessoa_id: str, email: str, cargo: str) -> None:
    token = criar_jwt(pessoa_id, email, cargo)
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        httponly=True,
        secure=True,
        # O frontend chama a API pelo próprio domínio (/api). Com "none", outro site poderia
        # disparar ações com a sessão da pessoa, como liberar a agenda dela.
        samesite="lax",
        max_age=8 * 3600,
    )


@router.post("/login", response_model=LoginResponse)
@limiter.limit(LOGIN_RATE_LIMIT)
def login(request: Request, data: LoginRequest, response: Response):
    client = get_client()
    # senha_hash entra só para a verificação local; `select("*")` trazia junto
    # todo o resto da linha da pessoa para uma resposta de dois campos.
    resp = (
        client.table("pessoa")
        .select("id, nome, email, cargo, senha_hash")
        .eq("email", data.email)
        .execute()
    )
    if not resp.data:
        raise HTTPException(status_code=401, detail="Email ou senha inválidos")
    pessoa = resp.data[0]
    if not verificar_senha(data.senha, pessoa["senha_hash"]):
        raise HTTPException(status_code=401, detail="Email ou senha inválidos")
    _set_session_cookie(response, pessoa["id"], pessoa["email"], pessoa["cargo"])
    return {"nome": pessoa["nome"], "cargo": pessoa["cargo"]}


# ------------------------------------------------------------------ Google

def _conta_por_email(client, email: str, colunas: str = "id") -> dict | None:
    """Conta com este e-mail, sem diferenciar maiúsculas; a grafia idêntica vem primeiro."""
    padrao = email.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    linhas = client.table("pessoa").select(f"{colunas}, email").ilike("email", padrao).execute().data or []
    return min((p for p in linhas if p["email"].lower() == email.lower()), key=lambda p: p["email"] != email, default=None)


def _email_confirmado(selo: str = Cookie(default="", alias=google_login.COOKIE_CADASTRO)) -> dict:
    """E-mail que a pessoa acabou de confirmar no Google, para a tela de cadastro."""
    try:
        dados = google_login.ler_selo(selo)
    except google.NaoConfigurado:
        raise HTTPException(status_code=503, detail="O cadastro pelo Google ainda não está configurado no servidor.")
    if not dados:
        raise HTTPException(status_code=403, detail="Confirme seu e-mail com o Google para criar a conta.")
    return dados


def _selo_do_google(selo: str = Cookie(default="", alias=google_login.COOKIE_CADASTRO)) -> dict | None:
    """Como `_email_confirmado`, mas sem exigir: o Google é opcional para criar conta."""
    try:
        return google_login.ler_selo(selo)
    except google.NaoConfigurado:
        return None


def _email_do_cadastro(confirmado: dict | None, digitado: str | None) -> str:
    """O e-mail confirmado no Google vale sobre o digitado. Candidato do PTA não tem conta do CITi e digita o dele."""
    email = confirmado["email"] if confirmado else (digitado or "").strip()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+", email):
        raise HTTPException(status_code=422, detail="Informe um e-mail válido.")
    return email


def _guardar(response: Response, nome: str, valor: str, segundos: int) -> None:
    response.set_cookie(key=nome, value=valor, httponly=True, secure=True, samesite="lax", max_age=segundos)


def _ir(caminho: str) -> RedirectResponse:
    return RedirectResponse(google.endereco_do_site() + caminho, status_code=303)


@router.get("/google/entrar")
def google_entrar(voltar: str = "/") -> RedirectResponse:
    try:
        url, segredo = google_login.pedir(voltar)
    except google.NaoConfigurado:
        return _ir("/login?google=indisponivel")
    resposta = RedirectResponse(url, status_code=303)
    _guardar(resposta, google_login.COOKIE_PEDIDO, segredo, google.ESTADO_SEGUNDOS)
    return resposta


@router.get("/google/callback")
def google_callback(
    state: str = "", code: str = "", error: str = "",
    segredo: str = Cookie(default="", alias=google_login.COOKIE_PEDIDO),
) -> RedirectResponse:
    """Volta do Google: entra quem já tem conta com o e-mail; quem não tem segue para o cadastro."""
    try:
        pedido = google_login.ler_pedido(state, segredo)
        if not pedido:
            return _ir("/login?google=invalido")
        if error or not code:
            return _ir("/login?google=cancelado")
        email, nome = google_login.quem_entrou(code)
        pessoa = _conta_por_email(get_client(), email, "id, cargo")
        if pessoa:
            resposta = _ir(pedido["voltar"])
            _set_session_cookie(resposta, pessoa["id"], pessoa["email"], pessoa["cargo"])
        else:
            resposta = _ir("/cadastro")
            _guardar(resposta, google_login.COOKIE_CADASTRO, google_login.selo_de_cadastro(email, nome), google_login.CADASTRO_SEGUNDOS)
    except google.ContaDeFora:
        return _ir("/login?google=outra_conta")
    except Exception as exc:  # noqa: BLE001
        registrar_falha_externa("google.login", exc, 303)
        return _ir("/login?google=erro")
    resposta.delete_cookie(google_login.COOKIE_PEDIDO)
    return resposta


@router.get("/google/cadastro")
def google_cadastro(confirmado: dict = Depends(_email_confirmado)) -> dict:
    return {"email": confirmado["email"], "nome": confirmado["nome"]}


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie(COOKIE_NAME)
    return {"status": "ok"}


@router.get("/me", response_model=MeResponse)
def me(response: Response, pessoa: dict = Depends(get_current_pessoa)):
    client = get_client()
    resp = client.table("pessoa").select("nome, email, cargo").eq("id", pessoa["id"]).execute()
    if not resp.data:
        raise HTTPException(status_code=401, detail="Sessão inválida")
    row = resp.data[0]
    if row["cargo"] != pessoa["cargo"]:
        # A troca feita pelo Owner ou pela COO vale ao recarregar, sem novo login.
        _set_session_cookie(response, pessoa["id"], row["email"], row["cargo"])
    return {"nome": row["nome"], "email": row["email"], "cargo": row["cargo"]}


@router.get("/operacionais-sem-conta", response_model=list[OperacionalSemContaResponse])
def operacionais_sem_conta():
    client = get_client()
    ops = client.table("operacionais").select("id, nome, email, project_id").eq("ativo", True).execute().data or []
    pessoas = client.table("pessoa").select("email").execute().data or []
    emails_com_conta = {p["email"] for p in pessoas}
    projects = client.table("projects").select("id, name").execute().data or []
    nome_por_projeto = {p["id"]: p["name"] for p in projects}

    resultado = []
    for op in ops:
        if op.get("email") and op["email"] in emails_com_conta:
            continue
        resultado.append({
            "operacional_id": op["id"],
            "nome": op["nome"],
            "project_id": op["project_id"],
            "project_name": nome_por_projeto.get(op["project_id"], "—"),
        })
    return resultado


@router.post("/signup/claim", response_model=LoginResponse, status_code=201)
@limiter.limit(SIGNUP_RATE_LIMIT)
def signup_claim(request: Request, data: SignupClaimRequest, response: Response, confirmado: dict | None = Depends(_selo_do_google)):
    email = _email_do_cadastro(confirmado, data.email)
    client = get_client()
    op_resp = client.table("operacionais").select("*").eq("id", data.operacional_id).execute()
    if not op_resp.data:
        raise HTTPException(status_code=404, detail="Operacional não encontrado")
    operacional = op_resp.data[0]

    if operacional.get("email") and operacional["email"].strip().lower() != email.lower():
        raise HTTPException(status_code=403, detail="Email não confere com o cadastro deste operacional")

    if _conta_por_email(client, email):
        raise HTTPException(status_code=409, detail="Já existe uma conta com este email")

    if not operacional.get("email"):
        client.table("operacionais").update({"email": email}).eq("id", data.operacional_id).execute()
    if data.github_login and not operacional.get("github_login"):
        client.table("operacionais").update({"github_login": data.github_login}).eq("id", data.operacional_id).execute()
    if data.github_email and not operacional.get("github_email"):
        client.table("operacionais").update({"github_email": data.github_email}).eq("id", data.operacional_id).execute()

    senha_hash = hash_senha(data.senha)
    novo = client.table("pessoa").insert({
        "email": email,
        "nome": operacional["nome"],
        "senha_hash": senha_hash,
        "cargo": "operacional",
        "github_login": data.github_login,
        "github_email": data.github_email,
    }).execute()
    pessoa = novo.data[0]
    _set_session_cookie(response, pessoa["id"], pessoa["email"], pessoa["cargo"])
    response.delete_cookie(google_login.COOKIE_CADASTRO)
    return {"nome": pessoa["nome"], "cargo": pessoa["cargo"]}


@router.post("/signup/novo", response_model=LoginResponse, status_code=201)
@limiter.limit(SIGNUP_RATE_LIMIT)
def signup_novo(request: Request, data: SignupNovoRequest, response: Response, confirmado: dict | None = Depends(_selo_do_google)):
    email = _email_do_cadastro(confirmado, data.email)
    client = get_client()
    if _conta_por_email(client, email):
        raise HTTPException(status_code=409, detail="Já existe uma conta com este email")

    senha_hash = hash_senha(data.senha)
    novo = client.table("pessoa").insert({
        "email": email,
        "nome": data.nome,
        "senha_hash": senha_hash,
        "cargo": "operacional",
        "github_login": data.github_login,
        "github_email": data.github_email,
    }).execute()
    pessoa = novo.data[0]
    _set_session_cookie(response, pessoa["id"], pessoa["email"], pessoa["cargo"])
    response.delete_cookie(google_login.COOKIE_CADASTRO)
    return {"nome": pessoa["nome"], "cargo": pessoa["cargo"]}


_MENSAGEM_FORGOT_PASSWORD = {"message": "Se o e-mail existir, você vai receber um link em instantes."}


@router.post("/forgot-password")
@limiter.limit(SIGNUP_RATE_LIMIT)
def forgot_password(request: Request, data: ForgotPasswordRequest, response: Response):
    """Resposta idêntica exista ou não a conta (anti-enumeração) — o e-mail só
    é disparado quando a conta existe, mas o chamador nunca sabe qual caso
    ocorreu pela resposta."""
    client = get_client()
    resp = client.table("pessoa").select("id, nome, email").eq("email", data.email).execute()
    if resp.data:
        pessoa = resp.data[0]
        token = criar_jwt_reset_senha(pessoa["id"], pessoa["email"])
        frontend_url = os.environ.get("FRONTEND_URL", "http://localhost:3000").rstrip("/")
        link = f"{frontend_url}/redefinir-senha?token={token}"
        subject, body_html = email_esqueci_senha(pessoa["nome"], link)
        try:
            send_email(pessoa["email"], subject, body_html)
        except Exception:
            pass  # best-effort — não revela falha de envio pro chamador (anti-enumeração)
    return _MENSAGEM_FORGOT_PASSWORD


@router.post("/reset-password")
@limiter.limit(LOGIN_RATE_LIMIT)
def reset_password(request: Request, data: ResetPasswordRequest, response: Response):
    try:
        payload = decodificar_jwt_reset_senha(data.token)
    except jwt.PyJWTError:
        raise HTTPException(status_code=400, detail="Link inválido ou expirado. Solicite um novo.")

    client = get_client()
    senha_hash = hash_senha(data.nova_senha)
    resp = client.table("pessoa").update({"senha_hash": senha_hash}).eq("id", payload["sub"]).execute()
    if not resp.data:
        raise HTTPException(status_code=400, detail="Link inválido ou expirado. Solicite um novo.")
    try:
        # Senha nova derruba as conexões do Claude; a tabela só existe depois da migração v23 (manual).
        tokens.revogar_tudo(client, payload["sub"])
    except Exception:
        logger.warning("Não foi possível revogar as conexões do Claude de %s", payload["sub"], exc_info=True)
    return {"message": "Senha redefinida com sucesso."}
