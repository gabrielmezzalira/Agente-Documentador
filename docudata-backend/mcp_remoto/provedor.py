"""Provedor OAuth do conector do Claude. O login em si acontece no site
(/conectar-claude): aqui só nascem e morrem pedidos, códigos e tokens."""
import os
from urllib.parse import urlparse

from mcp.server.auth.provider import (
    AccessToken, AuthorizationCode, AuthorizationParams, AuthorizeError, RefreshToken, RegistrationError,
)
from mcp.shared.auth import OAuthClientInformationFull, OAuthToken

from mcp_remoto import tokens
from services.supabase_client import get_client

ESCOPO = "docudata"


REDIRECTS_FIXOS = {
    "https://claude.ai/api/mcp/auth_callback",
    "https://claude.com/api/mcp/auth_callback",
}


def redirect_permitido(uri: str) -> bool:
    """Quem registra escolhe o redirect_uri; sem esta lista, qualquer um conseguiria um
    código/token de outra pessoa que clicasse em Permitir. Loopback é o Claude Code."""
    uri = str(uri)
    extras = {u.strip() for u in os.environ.get("MCP_REDIRECTS_PERMITIDOS", "").split(",") if u.strip()}
    if uri in REDIRECTS_FIXOS or uri in extras:
        return True
    try:
        p = urlparse(uri)
        return p.scheme == "http" and p.hostname in {"localhost", "127.0.0.1"} and not p.username and p.port != 0
    except ValueError:
        return False


def _ts(linha: dict) -> int:
    return int(tokens.ler_data(linha["expira_em"]).timestamp())


class ProvedorDocuData:
    def __init__(self, frontend_url: str, db=get_client):
        self._frontend = frontend_url.rstrip("/")
        self._db = db

    async def get_client(self, client_id: str) -> OAuthClientInformationFull | None:
        linhas = self._db().table("mcp_clientes").select("*").eq("client_id", client_id).execute().data
        return OAuthClientInformationFull.model_validate(linhas[0]["dados"]) if linhas else None

    async def register_client(self, client_info: OAuthClientInformationFull) -> None:
        for uri in client_info.redirect_uris or []:
            if not redirect_permitido(str(uri)):
                raise RegistrationError(error="invalid_redirect_uri",
                                        error_description=f"redirect_uri não permitido: {uri}")
        self._db().table("mcp_clientes").upsert(
            {"client_id": client_info.client_id, "dados": client_info.model_dump(mode="json")}, on_conflict="client_id",
        ).execute()

    async def authorize(self, client: OAuthClientInformationFull, params: AuthorizationParams) -> str:
        # Defesa em profundidade: cliente registrado antes da lista existir.
        if not redirect_permitido(str(params.redirect_uri)):
            raise AuthorizeError(error="invalid_request", error_description="redirect_uri não permitido")
        dados = {
            "redirect_uri": str(params.redirect_uri),
            "redirect_uri_provided_explicitly": params.redirect_uri_provided_explicitly,
            "code_challenge": params.code_challenge,
            "state": params.state,
            "scopes": params.scopes or [ESCOPO],
            "resource": params.resource,
            "cliente_nome": client.client_name or "Claude",
        }
        pedido, _ = tokens.emitir(self._db(), "pedido", client_id=client.client_id, dados=dados)
        return f"{self._frontend}/conectar-claude?pedido={pedido}"

    async def load_authorization_code(self, client: OAuthClientInformationFull, authorization_code: str) -> AuthorizationCode | None:
        linha = tokens.buscar(self._db(), "codigo", authorization_code)
        if not linha or linha["client_id"] != client.client_id:
            return None
        d = linha["dados"]
        return AuthorizationCode(
            code=authorization_code, scopes=d["scopes"], expires_at=_ts(linha), client_id=linha["client_id"],
            code_challenge=d["code_challenge"], redirect_uri=d["redirect_uri"],
            redirect_uri_provided_explicitly=d["redirect_uri_provided_explicitly"],
            resource=d.get("resource"), subject=linha["pessoa_id"],
        )

    def _emitir_par(self, db, client_id: str, pessoa_id: str, scopes: list[str], resource: str | None, nome: str) -> OAuthToken:
        dados = {"scopes": scopes, "resource": resource, "cliente_nome": nome}
        access, _ = tokens.emitir(db, "access", client_id=client_id, pessoa_id=pessoa_id, dados=dados)
        refresh, _ = tokens.emitir(db, "refresh", client_id=client_id, pessoa_id=pessoa_id, dados=dados)
        return OAuthToken(access_token=access, token_type="Bearer", expires_in=int(tokens.VALIDADE["access"].total_seconds()),
                          refresh_token=refresh, scope=" ".join(scopes))

    async def exchange_authorization_code(self, client: OAuthClientInformationFull, authorization_code: AuthorizationCode) -> OAuthToken:
        db = self._db()
        tokens.revogar(db, authorization_code.code)
        return self._emitir_par(db, client.client_id, authorization_code.subject, authorization_code.scopes,
                                authorization_code.resource, client.client_name or "Claude")

    async def load_refresh_token(self, client: OAuthClientInformationFull, refresh_token: str) -> RefreshToken | None:
        linha = tokens.buscar(self._db(), "refresh", refresh_token)
        if not linha or linha["client_id"] != client.client_id:
            return None
        d = linha.get("dados") or {}
        return RefreshToken(token=refresh_token, client_id=linha["client_id"], scopes=d.get("scopes", [ESCOPO]),
                            expires_at=_ts(linha), resource=d.get("resource"), subject=linha["pessoa_id"])

    async def exchange_refresh_token(self, client: OAuthClientInformationFull, refresh_token: RefreshToken, scopes: list[str]) -> OAuthToken:
        db = self._db()
        tokens.revogar(db, refresh_token.token)
        return self._emitir_par(db, client.client_id, refresh_token.subject, scopes or refresh_token.scopes,
                                refresh_token.resource, client.client_name or "Claude")

    async def load_access_token(self, token: str) -> AccessToken | None:
        db = self._db()
        linha = tokens.buscar(db, "access", token)
        if not linha:
            return None
        tokens.marcar_uso(db, linha["id"])
        d = linha.get("dados") or {}
        return AccessToken(token=token, client_id=linha["client_id"], scopes=d.get("scopes", [ESCOPO]),
                           expires_at=_ts(linha), resource=d.get("resource"), subject=linha["pessoa_id"])

    async def revoke_token(self, token: AccessToken | RefreshToken) -> None:
        tokens.revogar_conexao(self._db(), token.subject, token.client_id)
