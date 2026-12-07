"""Chamada em processo: as regras de acesso do site valem sem serem reescritas."""
import asyncio

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from mcp_remoto import chamada
from services.acesso import SEM_GESTAO
from tests.fake_supabase import FakeClient

GERENTE = {"id": "pg", "email": "g@citi.org.br", "nome": "Gabi", "cargo": "gerente"}


def _fake():
    return FakeClient({
        "projects": [{"id": "pA", "name": "Alfa", "client": "X", "subarea": "dados", "created_at": "2026-01-01T00:00:00+00:00"},
                     {"id": "pB", "name": "Beta", "client": "Y", "subarea": "pta", "created_at": "2026-01-01T00:00:00+00:00"}],
        "projeto_gerentes": [{"project_id": "pA", "pessoa_id": "pg"}],
        "operacionais": [{"id": "op-g", "project_id": "pB", "email": "g@citi.org.br", "nome": "Gabi", "ativo": True}],
        "sprints": [], "tasks": [], "task_transicoes": [], "funcionalidades": [],
    })


@pytest.fixture
def app_real(monkeypatch, acesso_original):
    import routers.metricas as metricas
    import routers.projects as projects
    import services.auth as auth
    from main import app
    db = _fake()
    for mod in (metricas, projects, auth):
        monkeypatch.setattr(mod, "get_client", lambda: db)
    monkeypatch.setattr("services.acesso._ids_vinculados_gerente", acesso_original)
    chamada.configurar(app)
    return db


def test_gerente_num_projeto_e_operacional_no_outro(app_real):
    spi = asyncio.run(chamada.chamar("GET", "/metricas/pA/spi", pessoa=GERENTE))
    assert isinstance(spi, list)
    with pytest.raises(ToolError, match=SEM_GESTAO):
        asyncio.run(chamada.chamar("GET", "/metricas/pB/spi", pessoa=GERENTE))


def test_resolve_projeto_por_nome_e_avisa_ambiguidade(app_real):
    assert asyncio.run(chamada.projeto(GERENTE, "alfa"))["id"] == "pA"
    app_real.tables["projects"].append({"id": "pC", "name": "Alfa 2", "client": "Z", "subarea": "dados", "created_at": "2026-01-01T00:00:00+00:00"})
    app_real.tables["projeto_gerentes"].append({"project_id": "pC", "pessoa_id": "pg"})
    with pytest.raises(ToolError, match="Mais de um projeto"):
        asyncio.run(chamada.projeto(GERENTE, "alf"))
    with pytest.raises(ToolError, match="Não encontrei projeto"):
        asyncio.run(chamada.projeto(GERENTE, "gama"))


def test_mensagens_de_erro():
    class R:
        def __init__(self, status, corpo):
            self.status_code, self._c = status, corpo
        def json(self):
            return self._c
    assert chamada._mensagem(R(401, {})) == chamada.MSG_401
    assert chamada._mensagem(R(500, {})) == chamada.MSG_500
    assert chamada._mensagem(R(403, {"detail": "Você não tem acesso a este projeto"})) == "Você não tem acesso a este projeto"
    assert chamada._mensagem(R(422, {"detail": [{"loc": ["body", "titulo"], "msg": "Field required"}]})) == "titulo: Field required"


def test_autor_marca_via_claude():
    assert chamada.autor(GERENTE) == "Gabi (via Claude)"
