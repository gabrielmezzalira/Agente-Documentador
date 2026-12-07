"""Provedor OAuth: registro, pedido → código → tokens, renovação, revogação."""
import asyncio
from urllib.parse import parse_qs, urlparse

from mcp.server.auth.provider import AuthorizationParams
from mcp.shared.auth import OAuthClientInformationFull

from mcp_remoto import tokens
from mcp_remoto.provedor import ProvedorDocuData
from tests.fake_supabase import FakeClient


def _rodar(coro):
    return asyncio.run(coro)


def _setup():
    db = FakeClient({"mcp_clientes": [], "mcp_tokens": []},
                    defaults={"mcp_tokens": {"revogado_em": None, "ultimo_uso_em": None}})
    prov = ProvedorDocuData("https://docudata.test", db=lambda: db)
    cliente = OAuthClientInformationFull(client_id="c1", client_name="Claude",
                                         redirect_uris=["https://claude.ai/api/mcp/auth_callback"])
    _rodar(prov.register_client(cliente))
    return db, prov, cliente


def _pedido_para_codigo(db, prov, cliente):
    params = AuthorizationParams(state="st", scopes=["docudata"], code_challenge="x" * 43,
                                 redirect_uri="https://claude.ai/api/mcp/auth_callback",
                                 redirect_uri_provided_explicitly=True)
    url = _rodar(prov.authorize(cliente, params))
    pedido = parse_qs(urlparse(url).query)["pedido"][0]
    linha = tokens.buscar(db, "pedido", pedido)
    codigo, _ = tokens.emitir(db, "codigo", client_id="c1", pessoa_id="p1", dados=linha["dados"])
    return url, codigo


def test_registro_e_get_client():
    db, prov, cliente = _setup()
    assert _rodar(prov.get_client("c1")).client_name == "Claude"
    assert _rodar(prov.get_client("nao-existe")) is None


def test_authorize_manda_para_tela_de_consentimento():
    db, prov, cliente = _setup()
    url, _ = _pedido_para_codigo(db, prov, cliente)
    assert url.startswith("https://docudata.test/conectar-claude?pedido=")


def test_codigo_vira_tokens_e_so_vale_uma_vez():
    db, prov, cliente = _setup()
    _, codigo = _pedido_para_codigo(db, prov, cliente)
    ac = _rodar(prov.load_authorization_code(cliente, codigo))
    assert ac.subject == "p1"
    par = _rodar(prov.exchange_authorization_code(cliente, ac))
    assert par.expires_in == 3600
    assert _rodar(prov.load_authorization_code(cliente, codigo)) is None
    acesso = _rodar(prov.load_access_token(par.access_token))
    assert acesso.subject == "p1" and acesso.client_id == "c1"


def test_renovacao_troca_o_par_e_invalida_o_refresh_antigo():
    db, prov, cliente = _setup()
    _, codigo = _pedido_para_codigo(db, prov, cliente)
    par = _rodar(prov.exchange_authorization_code(cliente, _rodar(prov.load_authorization_code(cliente, codigo))))
    rt = _rodar(prov.load_refresh_token(cliente, par.refresh_token))
    novo = _rodar(prov.exchange_refresh_token(cliente, rt, []))
    assert novo.access_token != par.access_token
    assert _rodar(prov.load_refresh_token(cliente, par.refresh_token)) is None


def test_revogar_derruba_a_conexao():
    db, prov, cliente = _setup()
    _, codigo = _pedido_para_codigo(db, prov, cliente)
    par = _rodar(prov.exchange_authorization_code(cliente, _rodar(prov.load_authorization_code(cliente, codigo))))
    acesso = _rodar(prov.load_access_token(par.access_token))
    _rodar(prov.revoke_token(acesso))
    assert _rodar(prov.load_access_token(par.access_token)) is None
    assert _rodar(prov.load_refresh_token(cliente, par.refresh_token)) is None


def test_codigo_de_outro_cliente_nao_vale():
    db, prov, cliente = _setup()
    _, codigo = _pedido_para_codigo(db, prov, cliente)
    outro = OAuthClientInformationFull(client_id="c2", redirect_uris=["https://claude.ai/api/mcp/auth_callback"])
    assert _rodar(prov.load_authorization_code(outro, codigo)) is None


# ---------- redirect_uri permitido ----------

import pytest
from mcp.server.auth.provider import AuthorizeError, RegistrationError


def _registrar(prov, *uris):
    return _rodar(prov.register_client(OAuthClientInformationFull(client_id="x", client_name="X", redirect_uris=list(uris))))


@pytest.mark.parametrize("uri", ["javascript:alert(1)", "https://evil.com/cb", "http://evil.com/cb",
                                 "https://claude.ai.evil.com/api/mcp/auth_callback", "http://localhost.evil.com/cb",
                                 "https://localhost/cb"])
def test_registro_recusa_redirect_fora_da_lista(uri):
    _, prov, _ = _setup()
    with pytest.raises(RegistrationError) as e:
        _registrar(prov, uri)
    assert e.value.error == "invalid_redirect_uri"


def test_registro_recusa_se_qualquer_redirect_for_ruim():
    _, prov, _ = _setup()
    with pytest.raises(RegistrationError):
        _registrar(prov, "https://claude.ai/api/mcp/auth_callback", "https://evil.com/cb")


@pytest.mark.parametrize("uri", ["https://claude.ai/api/mcp/auth_callback", "https://claude.com/api/mcp/auth_callback",
                                 "http://localhost:54321/callback", "http://127.0.0.1:8080/cb", "http://localhost/cb"])
def test_registro_aceita_claude_e_loopback(uri):
    _, prov, _ = _setup()
    _registrar(prov, uri)


def test_env_amplia_a_lista(monkeypatch):
    _, prov, _ = _setup()
    with pytest.raises(RegistrationError):
        _registrar(prov, "https://app.exemplo.com/cb")
    monkeypatch.setenv("MCP_REDIRECTS_PERMITIDOS", "https://app.exemplo.com/cb, https://outro.exemplo.com/cb")
    _registrar(prov, "https://app.exemplo.com/cb")
    _registrar(prov, "https://outro.exemplo.com/cb")


def test_authorize_recusa_redirect_de_cliente_antigo():
    db, prov, _ = _setup()
    ruim = OAuthClientInformationFull(client_id="velho", client_name="V", redirect_uris=["https://evil.com/cb"])
    params = AuthorizationParams(state="st", scopes=["docudata"], code_challenge="x" * 43,
                                 redirect_uri="https://evil.com/cb", redirect_uri_provided_explicitly=True)
    with pytest.raises(AuthorizeError) as e:
        _rodar(prov.authorize(ruim, params))
    assert e.value.error == "invalid_request"
    assert db.tables["mcp_tokens"] == []
