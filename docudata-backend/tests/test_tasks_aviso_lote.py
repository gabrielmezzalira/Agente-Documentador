"""Criação em lote: sem e-mail por task e um resumo por pessoa (2026-12-21)."""
import pytest
from fastapi.testclient import TestClient

from main import app
from tests.fake_supabase import FakeClient


@pytest.fixture
def ambiente(monkeypatch, autenticar):
    fake = FakeClient({
        "projects": [{"id": "p1", "name": "Discovery US", "subarea": "dev"}],
        "sprints": [{"id": "s1", "project_id": "p1", "numero": 1}, {"id": "s2", "project_id": "p1", "numero": 2}],
        "operacionais": [
            {"id": "op-g", "project_id": "p1", "nome": "Gabriela", "email": "gabriela@citi.org.br"},
            {"id": "op-m", "project_id": "p1", "nome": "Matheus", "email": "matheus@citi.org.br"},
            {"id": "op-x", "project_id": "p1", "nome": "Sem e-mail", "email": None},
        ],
        "tasks": [
            {"id": "t1", "project_id": "p1", "titulo": "Roteiro <b>da</b> entrevista", "operacional_id": "op-g", "sprint_id": "s1"},
            {"id": "t2", "project_id": "p1", "titulo": "Protótipo", "operacional_id": "op-g", "sprint_id": "s2"},
            {"id": "t3", "project_id": "p1", "titulo": "Arquitetura", "operacional_id": "op-m", "sprint_id": "s2"},
            {"id": "t4", "project_id": "p1", "titulo": "Sem dono", "operacional_id": None, "sprint_id": "s1"},
            {"id": "t5", "project_id": "p1", "titulo": "De quem não tem e-mail", "operacional_id": "op-x", "sprint_id": "s1"},
            {"id": "t9", "project_id": "outro", "titulo": "De outro projeto", "operacional_id": "op-g", "sprint_id": "s1"},
        ],
    })
    enviados = []
    for alvo in ("routers.tasks.get_client", "services.auth.get_client"):
        monkeypatch.setattr(alvo, lambda: fake, raising=False)
    monkeypatch.setattr("routers.tasks.send_email", lambda to, subject, html: enviados.append((to, subject, html)))
    return enviados, (lambda cargo="gerente": autenticar(TestClient(app), cargo))


def test_um_email_por_pessoa_com_todas_as_tasks(ambiente):
    enviados, cliente = ambiente
    r = cliente().post("/tasks/avisar-atribuicoes", json={"project_id": "p1", "task_ids": ["t1", "t2", "t3", "t4", "t5", "t9"]})
    assert r.status_code == 200, r.text
    assert sorted(r.json()["enviados"], key=lambda e: e["nome"]) == [{"nome": "Gabriela", "tasks": 2}, {"nome": "Matheus", "tasks": 1}]
    assert len(enviados) == 2
    para, assunto, html = next(e for e in enviados if e[0] == "gabriela@citi.org.br")
    assert assunto == "[DocuData] 2 tasks atribuídas a você em Discovery US"
    assert "Roteiro &lt;b&gt;da&lt;/b&gt; entrevista" in html and "Protótipo" in html
    assert "De outro projeto" not in html        # task de outro projeto não entra


def test_operacional_nao_dispara_aviso_em_lote(ambiente):
    enviados, cliente = ambiente
    assert cliente("operacional").post("/tasks/avisar-atribuicoes", json={"project_id": "p1", "task_ids": ["t1"]}).status_code == 403
    assert enviados == []


@pytest.mark.parametrize("avisar,esperado", [(True, 1), (False, 0)])
def test_criar_task_em_lote_nao_manda_o_email_individual(monkeypatch, autenticar, avisar, esperado):
    from tests.test_nivel_gerente import BODY, _fake, _tc
    import routers.tasks as tasks_router
    import services.classificador_ciclo as ciclo
    async def explode(**kw):
        raise AssertionError("nível manual não chama o classificador")
    monkeypatch.setattr(ciclo, "classificar", explode)
    chamadas = []
    monkeypatch.setattr(tasks_router, "_avisar_operacional_atribuicao", lambda c, t: chamadas.append(t["id"]))
    resp = _tc(monkeypatch, autenticar, _fake()).post(
        "/tasks", json={**BODY, "nivel_gerente": 3, "operacional_id": "op1", "avisar_atribuicao": avisar})
    assert resp.status_code == 201, resp.text
    assert len(chamadas) == esperado
