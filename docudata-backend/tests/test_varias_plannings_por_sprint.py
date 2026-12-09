"""Sprint de mais de uma semana tem uma planning por semana: a lista de sprints conta
quantas já existem, e a planning da semana 2 soma tasks às da semana 1 sem apagá-las."""
import sys

from fastapi.testclient import TestClient

from tests.fake_supabase import FakeClient


def _api(monkeypatch, autenticar, fake):
    from main import app

    for nome, mod in list(sys.modules.items()):
        if nome.startswith(("routers.", "services.")) and hasattr(mod, "get_client"):
            monkeypatch.setattr(mod, "get_client", lambda: fake)
    return autenticar(TestClient(app), "owner")


def test_lista_de_sprints_conta_as_plannings(monkeypatch, autenticar):
    fake = FakeClient({
        "projects": [{"id": "p1"}],
        "sprints": [{"id": "s1", "project_id": "p1", "numero": 1, "iniciada": True,
                     "created_at": "2026-12-01T00:00:00+00:00", "updated_at": "2026-12-01T00:00:00+00:00"}],
        # Uma planning gerada (ingestão + doc) e uma escrita à mão (só o doc).
        "ingestions": [{"project_id": "p1", "sprint_number": 1, "tipo_documentacao": "planning", "id": "i1"}],
        "generated_docs": [
            {"id": "d1", "project_id": "p1", "sprint_number": 1, "doc_type": "planning"},
            {"id": "d2", "project_id": "p1", "sprint_number": 1, "doc_type": "planning"},
            {"id": "d3", "project_id": "p1", "sprint_number": 1, "doc_type": "daily"},
        ],
        "funcionalidades": [], "tasks": [], "operacionais": [], "avaliacoes_gerente": [],
    })
    r = _api(monkeypatch, autenticar, fake).get("/projects/p1/sprints")
    assert r.status_code == 200, r.text
    s = r.json()[0]
    assert s["plannings_count"] == 2 and s["tem_planning"] is True and "planning" not in s["pendencias"]


def test_planning_escrita_a_mao_tira_a_pendencia(monkeypatch, autenticar):
    fake = FakeClient({
        "projects": [{"id": "p1"}],
        "sprints": [{"id": "s1", "project_id": "p1", "numero": 1, "iniciada": True,
                     "created_at": "2026-12-01T00:00:00+00:00", "updated_at": "2026-12-01T00:00:00+00:00"}],
        "ingestions": [],
        "generated_docs": [{"id": "d1", "project_id": "p1", "sprint_number": 1, "doc_type": "planning"}],
        "funcionalidades": [], "tasks": [], "operacionais": [], "avaliacoes_gerente": [],
    })
    s = _api(monkeypatch, autenticar, fake).get("/projects/p1/sprints").json()[0]
    assert s["plannings_count"] == 1 and "planning" not in s["pendencias"]


def test_segunda_planning_soma_tasks_e_nao_reabre(monkeypatch, autenticar):
    fake = FakeClient({
        "sprints": [{"id": "s1", "project_id": "p1", "numero": 1}],
        "funcionalidades": [{"id": "f1", "project_id": "p1", "status": "em_andamento"}],
        "sprint_funcionalidades": [{"id": "sf1", "sprint_id": "s1", "funcionalidade_id": "f1",
                                    "tasks": [{"texto": "Tela de login", "responsavel": ""}], "status": "concluida"}],
    })
    api = _api(monkeypatch, autenticar, fake)
    r = api.post("/sprint-funcionalidades", json={"sprint_id": "s1", "correlacoes": [
        {"funcionalidade_id": "f1", "tasks": [{"texto": "Tela de login"}, {"texto": "Recuperar senha"}]},
    ]})
    assert r.status_code < 300, r.text
    (linha,) = [x for x in fake.tables["sprint_funcionalidades"] if x["funcionalidade_id"] == "f1"]
    assert [t["texto"] for t in linha["tasks"]] == ["Tela de login", "Recuperar senha"]
    assert linha["status"] == "concluida"
