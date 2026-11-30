"""Tasks da janela na Performance: cada task que deu ou tirou ponto, por sprint."""
from services.performance_tasks import listar_tasks_da_janela


class _Query:
    def __init__(self, rows):
        self._rows = list(rows)
        self._limit = None

    def select(self, *_):
        return self

    def eq(self, campo, valor):
        self._rows = [r for r in self._rows if r.get(campo) == valor]
        return self

    def in_(self, campo, valores):
        valores = set(valores)
        self._rows = [r for r in self._rows if r.get(campo) in valores]
        return self

    def order(self, campo, desc=False):
        self._rows.sort(key=lambda r: r.get(campo) or "", reverse=desc)
        return self

    def limit(self, n):
        self._limit = n
        return self

    def execute(self):
        class R:
            pass
        r = R()
        r.data = self._rows[: self._limit] if self._limit else self._rows
        return r


class _Client:
    def __init__(self, tabelas):
        self.tabelas = tabelas

    def table(self, nome):
        return _Query(self.tabelas.get(nome, []))


def _client():
    return _Client({
        "pontuacao_operacional_sprint": [
            {"operacional_id": "op-1", "sprint_id": "s2", "projeto_id": "p1", "sprint_fim": "2026-11-27",
             "entrega_pontos_concluidos": 8, "entrega_pontos_alocados": 10, "entrega_pontos_penalizados": 1.5},
            {"operacional_id": "op-1", "sprint_id": "s1", "projeto_id": "p1", "sprint_fim": "2026-11-20",
             "entrega_pontos_concluidos": 3, "entrega_pontos_alocados": 3, "entrega_pontos_penalizados": 0},
        ],
        "sprints": [{"id": "s1", "numero": 1}, {"id": "s2", "numero": 2}],
        "pontuacao_eventos": [
            {"operacional_id": "op-1", "sprint_id": "s2", "task_id": "t1", "tipo": "entrega_concluida", "pontos": 5, "descricao": None, "criado_em": "1"},
            {"operacional_id": "op-1", "sprint_id": "s2", "task_id": "t1", "tipo": "travamento_penalidade", "pontos": -1.5, "descricao": "Travamento", "criado_em": "2"},
            {"operacional_id": "op-1", "sprint_id": "s1", "task_id": "t4", "tipo": "entrega_concluida", "pontos": 3, "descricao": None, "criado_em": "0"},
            {"operacional_id": "op-9", "sprint_id": "s2", "task_id": "t9", "tipo": "entrega_concluida", "pontos": 8, "descricao": None, "criado_em": "3"},
        ],
        "tasks": [
            {"id": "t1", "titulo": "Pipeline de ingestão", "sprint_id": "s2", "operacional_id": "op-1", "coluna_kanban": "concluida", "pontos": 5, "extra": False},
            {"id": "t2", "titulo": "Dashboard", "sprint_id": "s2", "operacional_id": "op-1", "coluna_kanban": "em_andamento", "pontos": 2, "extra": False},
            {"id": "t3", "titulo": "Extra", "sprint_id": "s2", "operacional_id": "op-1", "coluna_kanban": "planejado", "pontos": 1, "extra": True},
            {"id": "t4", "titulo": "Setup", "sprint_id": "s1", "operacional_id": "op-1", "coluna_kanban": "concluida", "pontos": 3, "extra": False},
        ],
    })


def test_agrupa_por_sprint_na_ordem_da_janela():
    sprints = listar_tasks_da_janela(_client(), ["op-1"], 2)
    assert [s["numero"] for s in sprints] == [2, 1]
    s2 = sprints[0]
    assert s2["concluidos"] == 8
    assert s2["alocados"] == 10
    assert s2["penalizados"] == 1.5
    assert [(i["titulo"], i["tipo"], i["pontos"]) for i in s2["itens"]] == [
        ("Pipeline de ingestão", "entrega_concluida", 5),
        ("Pipeline de ingestão", "travamento_penalidade", -1.5),
    ]


def test_lista_pendentes_sem_task_extra():
    s2 = listar_tasks_da_janela(_client(), ["op-1"], 2)[0]
    assert s2["pendentes"] == [{"task_id": "t2", "titulo": "Dashboard", "pontos": 2}]


def test_ajuste_quando_o_extrato_nao_cobre_o_snapshot():
    sprints = listar_tasks_da_janela(_client(), ["op-1"], 2)
    # snapshot diz 8 concluídos, extrato só tem 5: 3 pontos vieram depois do fechamento
    assert sprints[0]["ajuste_concluidos"] == 3
    assert sprints[1]["ajuste_concluidos"] == 0


def test_janela_de_uma_sprint_so_traz_a_ultima():
    sprints = listar_tasks_da_janela(_client(), ["op-1"], 1)
    assert [s["sprint_id"] for s in sprints] == ["s2"]


def test_sem_linhas_retorna_vazio():
    assert listar_tasks_da_janela(_client(), ["op-x"], 4) == []


# --- Rota GET /performance/{projeto_id}/tasks --------------------------------

from fastapi.testclient import TestClient  # noqa: E402

from services.auth import criar_jwt  # noqa: E402


def _rota(monkeypatch, cargo, operacionais):
    monkeypatch.setenv("JWT_SECRET", "test-secret-nao-usar-em-producao")
    import routers.performance as performance_router
    fake = _client()
    fake.tabelas["operacionais"] = operacionais
    monkeypatch.setattr(performance_router, "get_client", lambda: fake)
    from main import app
    tc = TestClient(app)
    tc.cookies.set("docudata_session", criar_jwt("pessoa-1", "p@citi.com", cargo))
    return tc


def test_rota_devolve_as_sprints(monkeypatch):
    tc = _rota(monkeypatch, "lider", [{"id": "op-1", "project_id": "p1"}])
    resp = tc.get("/performance/p1/tasks", params={"operacional_ids": "op-1", "janela": "quinzenal"})
    assert resp.status_code == 200
    assert [s["numero"] for s in resp.json()["sprints"]] == [2, 1]


def test_rota_recusa_operacional_de_outro_projeto(monkeypatch):
    tc = _rota(monkeypatch, "lider", [{"id": "op-1", "project_id": "p2"}])
    resp = tc.get("/performance/p1/tasks", params={"operacional_ids": "op-1", "janela": "sprint"})
    assert resp.status_code == 403


def test_rota_restrita_a_lider(monkeypatch):
    tc = _rota(monkeypatch, "gerente", [{"id": "op-1", "project_id": "p1"}])
    resp = tc.get("/performance/p1/tasks", params={"operacional_ids": "op-1", "janela": "sprint"})
    assert resp.status_code == 403
