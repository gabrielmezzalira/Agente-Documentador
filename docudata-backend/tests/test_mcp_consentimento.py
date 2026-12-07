"""Tela de consentimento e página de conexões: tudo com a sessão do site."""
from urllib.parse import parse_qs, urlparse

from fastapi import FastAPI
from fastapi.testclient import TestClient

from mcp_remoto import consentimento, tokens
from tests.fake_supabase import FakeClient


def _api(monkeypatch, autenticar):
    db = FakeClient({"mcp_tokens": []}, defaults={"mcp_tokens": {"revogado_em": None, "ultimo_uso_em": None}})
    monkeypatch.setattr(consentimento, "get_client", lambda: db)
    app = FastAPI()
    app.include_router(consentimento.router)
    return db, autenticar(TestClient(app), cargo="gerente")


def _pedido(db):
    pedido, _ = tokens.emitir(db, "pedido", client_id="c1", dados={
        "redirect_uri": "https://claude.ai/api/mcp/auth_callback", "state": "st", "scopes": ["docudata"],
        "code_challenge": "x" * 43, "redirect_uri_provided_explicitly": True, "cliente_nome": "Claude"})
    return pedido


def test_consentir_gera_codigo_da_pessoa_e_volta_para_o_claude(monkeypatch, autenticar):
    db, api = _api(monkeypatch, autenticar)
    pedido = _pedido(db)
    assert api.get(f"/mcp-oauth/pedido/{pedido}").json() == {"cliente": "Claude", "destino": "claude.ai"}
    resp = api.post("/mcp-oauth/consentir", json={"pedido": pedido})
    assert resp.status_code == 200
    url = urlparse(resp.json()["redirect"])
    q = parse_qs(url.query)
    assert url.netloc == "claude.ai" and q["state"] == ["st"]
    assert tokens.buscar(db, "codigo", q["code"][0])["pessoa_id"] == "pessoa-teste"
    assert api.post("/mcp-oauth/consentir", json={"pedido": pedido}).status_code == 404  # uso único


def test_recusar_volta_com_access_denied(monkeypatch, autenticar):
    db, api = _api(monkeypatch, autenticar)
    resp = api.post("/mcp-oauth/recusar", json={"pedido": _pedido(db)})
    assert parse_qs(urlparse(resp.json()["redirect"]).query)["error"] == ["access_denied"]


def test_pedido_vencido_ou_inexistente_da_404(monkeypatch, autenticar):
    _, api = _api(monkeypatch, autenticar)
    resp = api.get("/mcp-oauth/pedido/nao-existe")
    assert resp.status_code == 404
    assert resp.json()["detail"] == consentimento.PEDIDO_EXPIRADO


def test_sem_sessao_da_401(monkeypatch, autenticar):
    db, _ = _api(monkeypatch, autenticar)
    app = FastAPI()
    app.include_router(consentimento.router)
    assert TestClient(app).post("/mcp-oauth/consentir", json={"pedido": _pedido(db)}).status_code == 401


def test_listar_e_desconectar(monkeypatch, autenticar):
    db, api = _api(monkeypatch, autenticar)
    tokens.emitir(db, "refresh", client_id="c1", pessoa_id="pessoa-teste", dados={"cliente_nome": "Claude"})
    tokens.emitir(db, "refresh", client_id="c9", pessoa_id="outra-pessoa", dados={"cliente_nome": "Claude"})
    assert [c["client_id"] for c in api.get("/mcp-oauth/conexoes").json()] == ["c1"]
    assert api.delete("/mcp-oauth/conexoes/c1").status_code == 204
    assert api.get("/mcp-oauth/conexoes").json() == []


def test_consentir_e_recusar_recusam_redirect_que_nao_e_http(monkeypatch, autenticar):
    db, api = _api(monkeypatch, autenticar)
    for ruim in ("javascript:alert(1)", "data:text/html,x", "ftp://x.com/cb"):
        pedido, _ = tokens.emitir(db, "pedido", client_id="c1", dados={
            "redirect_uri": ruim, "state": "st", "scopes": ["docudata"], "code_challenge": "x" * 43,
            "redirect_uri_provided_explicitly": True, "cliente_nome": "Claude"})
        assert api.post("/mcp-oauth/consentir", json={"pedido": pedido}).status_code == 400
        assert api.post("/mcp-oauth/recusar", json={"pedido": pedido}).status_code == 400
    assert [l for l in db.tables["mcp_tokens"] if l["tipo"] == "codigo"] == []


def test_destino_mostra_so_o_hostname(monkeypatch, autenticar):
    db, api = _api(monkeypatch, autenticar)
    for uri, esperado in (("https://user:senha@claude.ai/cb", "claude.ai"), ("http://localhost:54321/callback", "localhost:54321")):
        pedido, _ = tokens.emitir(db, "pedido", client_id="c1", dados={
            "redirect_uri": uri, "state": "st", "scopes": ["docudata"], "code_challenge": "x" * 43,
            "redirect_uri_provided_explicitly": True, "cliente_nome": "Claude"})
        assert api.get(f"/mcp-oauth/pedido/{pedido}").json()["destino"] == esperado
