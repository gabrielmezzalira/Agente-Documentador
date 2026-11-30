from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

import services.sprints as sprints_service


class _Banco:
    """Cliente falso mínimo: tabelas em memória, filtros .eq encadeáveis."""

    def __init__(self, tabelas):
        self.tabelas = tabelas
        self.updates = []
        self.inserts = []

    def table(self, nome):
        return _Tabela(self, nome)


class _Tabela:
    def __init__(self, banco, nome):
        self.b, self.nome, self.filtros, self.op, self.payload = banco, nome, [], "select", None

    def select(self, *_):
        return self

    def eq(self, col, val):
        self.filtros.append((col, val))
        return self

    def update(self, payload):
        self.op, self.payload = "update", payload
        return self

    def insert(self, payload):
        self.op, self.payload = "insert", payload
        return self

    def execute(self):
        linhas = [l for l in self.b.tabelas.get(self.nome, []) if all(l.get(c) == v for c, v in self.filtros)]
        r = MagicMock()
        if self.op == "update":
            self.b.updates.append((self.nome, self.payload, list(self.filtros)))
            for l in linhas:
                l.update(self.payload)
            r.data = linhas
        elif self.op == "insert":
            self.b.inserts.append((self.nome, self.payload))
            r.data = [self.payload]
        else:
            r.data = [dict(l) for l in linhas]
        return r


def _banco(projeto_extra=None, sprints=None):
    projeto = {"id": "p1", "name": "P", "modo_trabalho": "ATRIBUICAO", "wip_config": {}, **(projeto_extra or {})}
    return _Banco({
        "projects": [projeto],
        "sprints": sprints or [
            {"id": "s1", "project_id": "p1", "numero": 1, "iniciada": True},
            {"id": "s2", "project_id": "p1", "numero": 2, "iniciada": False},
        ],
        "tasks": [],
    })


@pytest.fixture
def api(monkeypatch, autenticar):
    def _make(banco):
        import routers.projects as projects_router
        from main import app
        monkeypatch.setattr(projects_router, "get_client", lambda: banco)
        monkeypatch.setattr(projects_router, "get_current_sprint_id", lambda c, p: "s1")
        monkeypatch.setattr(projects_router, "_avisar_mudanca_para_pull", lambda *a, **k: None)
        return autenticar(TestClient(app), cargo="gerente")
    return _make


def test_agendar_grava_modo_e_sprint_sem_migrar_nada(api):
    banco = _banco()
    tc = api(banco)

    resp = tc.put("/projects/p1/agendamento-modo", json={"para": "PULL", "a_partir_da_sprint": 2})

    assert resp.status_code == 200
    assert resp.json() == {"para": "PULL", "a_partir_da_sprint": 2}
    projeto = banco.tabelas["projects"][0]
    assert projeto["modo_agendado"] == "PULL" and projeto["modo_agendado_sprint"] == 2
    assert projeto["modo_trabalho"] == "ATRIBUICAO"  # nada muda agora


def test_agendar_para_sprint_ja_iniciada_e_recusado(api):
    tc = api(_banco())

    resp = tc.put("/projects/p1/agendamento-modo", json={"para": "PULL", "a_partir_da_sprint": 1})

    assert resp.status_code == 422
    assert "Sprint 1 já foi iniciada" in resp.json()["detail"]


def test_agendar_para_o_modo_atual_e_recusado(api):
    tc = api(_banco({"modo_trabalho": "PULL"}))

    resp = tc.put("/projects/p1/agendamento-modo", json={"para": "PULL", "a_partir_da_sprint": 2})

    assert resp.status_code == 422


def test_cancelar_limpa_agendamento(api):
    banco = _banco({"modo_agendado": "PULL", "modo_agendado_sprint": 2})
    tc = api(banco)

    resp = tc.delete("/projects/p1/agendamento-modo")

    assert resp.status_code == 200
    assert banco.tabelas["projects"][0]["modo_agendado"] is None


def test_iniciar_sprint_agendada_migra_e_nao_toca_a_sprint_anterior(monkeypatch):
    import routers.projects as projects_router
    monkeypatch.setattr(projects_router, "get_current_sprint_id", lambda c, p: "s1")
    monkeypatch.setattr(projects_router, "_avisar_mudanca_para_pull", lambda *a, **k: None)
    banco = _banco({"modo_agendado": "PULL", "modo_agendado_sprint": 2})

    aplicado = sprints_service.aplicar_agendamento_de_modo(banco, "s2")

    assert aplicado == "PULL"
    projeto = banco.tabelas["projects"][0]
    assert projeto["modo_trabalho"] == "PULL" and projeto["modo_avaliacao"] == "PONTOS_RELATIVO"
    assert projeto["modo_agendado"] is None  # cumprido
    assert not [u for u in banco.updates if u[0] == "sprints"]  # Sprint 1 intacta


def test_iniciar_sprint_agendada_nao_tira_o_dono_das_tasks_da_sprint_anterior(monkeypatch):
    import routers.projects as projects_router
    monkeypatch.setattr(projects_router, "_avisar_mudanca_para_pull", lambda *a, **k: None)
    banco = _banco({"modo_agendado": "PULL", "modo_agendado_sprint": 2})
    banco.tabelas["tasks"] = [
        {"id": "t-velha", "project_id": "p1", "sprint_id": "s1", "coluna_kanban": "planejado", "operacional_id": "ana"},
        {"id": "t-nova", "project_id": "p1", "sprint_id": "s2", "coluna_kanban": "planejado", "operacional_id": "ana"},
    ]

    sprints_service.aplicar_agendamento_de_modo(banco, "s2")

    donos = {t["id"]: t["operacional_id"] for t in banco.tabelas["tasks"]}
    assert donos == {"t-velha": "ana", "t-nova": None}


def test_iniciar_sprint_anterior_ao_agendamento_nao_migra():
    banco = _banco(
        {"modo_agendado": "PULL", "modo_agendado_sprint": 3},
    )

    assert sprints_service.aplicar_agendamento_de_modo(banco, "s2") is None
    assert banco.tabelas["projects"][0]["modo_trabalho"] == "ATRIBUICAO"
    assert banco.tabelas["projects"][0]["modo_agendado"] == "PULL"  # segue pendente


def test_sem_agendamento_nao_faz_nada():
    banco = _banco()

    assert sprints_service.aplicar_agendamento_de_modo(banco, "s2") is None
    assert banco.updates == []


def test_agendamento_para_o_modo_que_o_projeto_ja_tem_apenas_limpa():
    banco = _banco({"modo_trabalho": "PULL", "modo_agendado": "PULL", "modo_agendado_sprint": 2})

    assert sprints_service.aplicar_agendamento_de_modo(banco, "s2") is None
    assert banco.tabelas["projects"][0]["modo_agendado"] is None
