"""Montagem do MCP no backend: desligado não existe; ligado expõe OAuth e /mcp."""
import asyncio

from fastapi import FastAPI
from fastapi.testclient import TestClient

from mcp_remoto import chamada, servidor


def _ligar(monkeypatch):
    monkeypatch.setenv("MCP_HABILITADO", "true")
    monkeypatch.setenv("MCP_URL_PUBLICA", "https://backend.test")
    monkeypatch.setenv("FRONTEND_URL", "https://front.test")


def test_desligado_nao_monta_nada(monkeypatch):
    monkeypatch.delenv("MCP_HABILITADO", raising=False)
    app = FastAPI()
    assert servidor.montar(app) is None
    cli = TestClient(app)
    assert cli.post("/mcp").status_code == 404
    assert cli.get("/.well-known/oauth-authorization-server").status_code == 404
    assert cli.get("/mcp-oauth/conexoes").status_code == 404


def test_ligado_expoe_metadados_oauth_e_exige_token(monkeypatch):
    _ligar(monkeypatch)
    app = FastAPI()
    servidor.montar(app)
    with TestClient(app) as cli:
        meta = cli.get("/.well-known/oauth-authorization-server").json()
        assert meta["issuer"].rstrip("/") == "https://backend.test"
        assert meta["registration_endpoint"].endswith("/register")
        assert cli.post("/mcp", json={}).status_code == 401


def test_ferramentas_de_lider_somem_para_quem_nao_e_lider(monkeypatch):
    _ligar(monkeypatch)
    monkeypatch.setattr(servidor, "SO_LIDERANCA", {"so_lider_teste"})
    srv = servidor.criar_servidor()

    @srv.tool()
    def so_lider_teste() -> str:
        return "x"

    @srv.tool()
    def comum_teste() -> str:
        return "y"

    for cargo in ("gerente", "operacional", "lider", "owner"):
        monkeypatch.setattr(chamada, "pessoa_atual", lambda c=cargo: {"id": "p", "email": "e", "nome": "n", "cargo": c})
        nomes = {t.name for t in asyncio.run(srv.list_tools())}
        assert "comum_teste" in nomes
        assert ("so_lider_teste" in nomes) == (cargo in ("lider", "owner"))
