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


def test_lista_completa_de_ferramentas_e_nada_de_sql_livre(monkeypatch):
    _ligar(monkeypatch)
    srv = servidor.criar_servidor()
    monkeypatch.setattr(chamada, "pessoa_atual", lambda: {"id": "p", "email": "e", "nome": "n", "cargo": "owner"})
    nomes = {t.name for t in asyncio.run(srv.list_tools())}
    assert {"meus_projetos", "documentacao", "mover_task", "registrar_daily", "rejeitar_task",
            "avaliar_operacional", "performance"} <= nomes
    assert not ({"consultar", "tabelas", "foto"} & nomes)


def test_ferramentas_nao_leem_tabelas_direto_nem_senha():
    import pathlib
    pasta = pathlib.Path(__file__).resolve().parents[1] / "mcp_remoto"
    for nome in ("ferramentas_leitura.py", "ferramentas_acoes.py"):
        fonte = (pasta / nome).read_text(encoding="utf-8")
        assert ".table(" not in fonte and "senha_hash" not in fonte, nome
    assert "senha_hash" not in (pasta / "chamada.py").read_text(encoding="utf-8")


def test_register_http_recusa_redirect_arbitrario(monkeypatch):
    _ligar(monkeypatch)
    app = FastAPI()
    servidor.montar(app)
    with TestClient(app) as cli:
        for ruim in ("javascript:alert(1)", "https://evil.com/cb"):
            resp = cli.post("/register", json={"client_name": "X", "redirect_uris": [ruim], "token_endpoint_auth_method": "none"})
            assert resp.status_code == 400, resp.text
            assert resp.json()["error"] == "invalid_redirect_uri"


def test_sem_url_publica_o_erro_e_claro(monkeypatch):
    import pytest
    monkeypatch.setenv("MCP_HABILITADO", "true")
    monkeypatch.delenv("MCP_URL_PUBLICA", raising=False)
    with pytest.raises(RuntimeError, match="MCP_URL_PUBLICA"):
        servidor.criar_servidor()
