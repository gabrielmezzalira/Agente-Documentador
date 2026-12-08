"""Gráfico "SPI por operacional": todas as sprints ou uma só, com contagem de tasks além dos pontos."""
import sys

from fastapi.testclient import TestClient

from tests.fake_supabase import FakeClient


def _fake():
    return FakeClient({
        "projects": [{"id": "p1"}],
        "sprints": [{"id": "s1", "project_id": "p1", "numero": 1}, {"id": "s2", "project_id": "p1", "numero": 2}],
        "operacionais": [{"id": "op-1", "nome": "Ana", "ativo": True, "project_id": "p1"}],
        "tasks": [
            {"id": "a", "project_id": "p1", "sprint_id": "s1", "operacional_id": "op-1", "pontos": 5, "coluna_kanban": "concluida"},
            {"id": "b", "project_id": "p1", "sprint_id": "s2", "operacional_id": "op-1", "pontos": 3, "coluna_kanban": "concluida"},
            {"id": "c", "project_id": "p1", "sprint_id": "s2", "operacional_id": "op-1", "pontos": 2, "coluna_kanban": "planejado"},
        ],
    })


def _api(monkeypatch, autenticar):
    from main import app

    fake = _fake()
    for nome, mod in list(sys.modules.items()):
        if nome.startswith(("routers.", "services.")) and hasattr(mod, "get_client"):
            monkeypatch.setattr(mod, "get_client", lambda: fake)
    return autenticar(TestClient(app), "owner")


def test_todas_as_sprints_com_contagem_de_tasks(monkeypatch, autenticar):
    [ana] = _api(monkeypatch, autenticar).get("/metricas/p1/performance-operacional").json()
    assert (ana["pontos_atribuidos"], ana["pontos_realizados"]) == (10, 8)
    assert (ana["tasks_atribuidas"], ana["tasks_concluidas"]) == (3, 2)


def test_uma_sprint_so(monkeypatch, autenticar):
    [ana] = _api(monkeypatch, autenticar).get("/metricas/p1/performance-operacional", params={"sprint_numero": 2}).json()
    assert (ana["pontos_atribuidos"], ana["pontos_realizados"]) == (5, 3)
    assert (ana["tasks_atribuidas"], ana["tasks_concluidas"]) == (2, 1)


def test_sprint_inexistente(monkeypatch, autenticar):
    r = _api(monkeypatch, autenticar).get("/metricas/p1/performance-operacional", params={"sprint_numero": 9})
    assert r.status_code == 404
