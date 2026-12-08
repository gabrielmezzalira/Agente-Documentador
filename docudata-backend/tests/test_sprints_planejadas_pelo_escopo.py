"""Funcionalidade com sprint alvo N faz a sprint N existir como planejada (sem iniciar),
para aparecer na aba Sprints e no Kanban de Sprint mesmo sem tasks."""
from services.sprints import planejar_sprints_do_escopo
from tests.fake_supabase import FakeClient


def _funcs(*alvos):
    return [{"id": f"f{i}", "project_id": "p1", "sprint_alvo": a} for i, a in enumerate(alvos)]


def _sprints(fake):
    return sorted((s["numero"], s["iniciada"]) for s in fake.tables["sprints"] if s["project_id"] == "p1")


def test_cria_as_sprints_do_escopo_como_planejadas():
    fake = FakeClient({"sprints": [], "funcionalidades": _funcs("1", "2", "2", "3", "5")})
    planejar_sprints_do_escopo(fake, "p1")
    assert _sprints(fake) == [(1, False), (2, False), (3, False), (5, False)]


def test_nao_duplica_nem_mexe_nas_que_ja_existem():
    fake = FakeClient({
        "sprints": [{"id": "s1", "project_id": "p1", "numero": 1, "iniciada": False}],
        "funcionalidades": _funcs("1", "2"),
    })
    planejar_sprints_do_escopo(fake, "p1")
    planejar_sprints_do_escopo(fake, "p1")
    assert _sprints(fake) == [(1, False), (2, False)]


def test_nao_recria_sprint_anterior_a_uma_ja_iniciada():
    # Sprint 1 apagada depois que a 3 começou: o alvo "1" não volta como planejada.
    fake = FakeClient({
        "sprints": [{"id": "s3", "project_id": "p1", "numero": 3, "iniciada": True}],
        "funcionalidades": _funcs("1", "3", "4"),
    })
    planejar_sprints_do_escopo(fake, "p1")
    assert _sprints(fake) == [(3, True), (4, False)]


def test_ignora_sprint_alvo_vazio_ou_invalido():
    fake = FakeClient({"sprints": [], "funcionalidades": _funcs(None, "", "abc", "0", "2")})
    planejar_sprints_do_escopo(fake, "p1")
    assert _sprints(fake) == [(2, False)]


def test_abrir_a_lista_de_sprints_planeja_o_escopo_de_projeto_antigo(monkeypatch, autenticar):
    from fastapi.testclient import TestClient

    from main import app

    fake = FakeClient({"projects": [{"id": "p1"}], "sprints": [], "funcionalidades": _funcs("1", "2"),
                       "ingestions": [], "generated_docs": [], "tasks": [], "operacionais": [], "avaliacoes_gerente": []},
                      defaults={"sprints": {"id": "nova", "created_at": "2026-12-08T00:00:00+00:00",
                                            "updated_at": "2026-12-08T00:00:00+00:00"}})
    import sys
    for nome, mod in list(sys.modules.items()):
        if nome.startswith(("routers.", "services.")) and hasattr(mod, "get_client"):
            monkeypatch.setattr(mod, "get_client", lambda: fake)
    api = autenticar(TestClient(app), "owner")
    r = api.get("/projects/p1/sprints")
    assert r.status_code == 200, r.text
    assert sorted((s["numero"], s["iniciada"]) for s in r.json()) == [(1, False), (2, False)]
