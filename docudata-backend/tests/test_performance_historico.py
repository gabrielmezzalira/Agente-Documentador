"""Linha do tempo de cada métrica da Performance (services/performance_historico.py)."""
from fastapi.testclient import TestClient

from services.auth import criar_jwt
from services.performance_historico import listar_historico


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

    def gt(self, campo, valor):
        self._rows = [r for r in self._rows if (r.get(campo) or "") > valor]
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


S1_FIM = "2026-11-20T12:00:00+00:00"
S2_FIM = "2026-11-27T12:00:00+00:00"


def _task(id, titulo, coluna, pontos, **kw):
    base = {"id": id, "titulo": titulo, "sprint_id": "s2", "operacional_id": "op-1", "coluna_kanban": coluna,
            "pontos": pontos, "extra": False, "bloqueado_manual": False, "bloqueio_tipo": None,
            "bloqueado_resolvido_em": None, "bloqueado_resolvido_por": None}
    base.update(kw)
    return base


def _client():
    return _Client({
        "pontuacao_operacional_sprint": [
            {"operacional_id": "op-1", "sprint_id": "s2", "projeto_id": "p1", "sprint_fim": S2_FIM, "finalizado_em": S2_FIM,
             "entrega_modo": "PONTOS_ATRIBUIDOS", "entrega_pontos_concluidos": 5, "entrega_pontos_alocados": 10},
            {"operacional_id": "op-1", "sprint_id": "s1", "projeto_id": "p1", "sprint_fim": S1_FIM, "finalizado_em": S1_FIM,
             "entrega_modo": "PONTOS_ATRIBUIDOS", "entrega_pontos_concluidos": 0, "entrega_pontos_alocados": 0},
        ],
        "sprints": [{"id": "s1", "numero": 1}, {"id": "s2", "numero": 2, "modo_trabalho": "ATRIBUICAO"}],
        "tasks": [
            _task("t1", "Pipeline", "concluida", 5),
            _task("t2", "Dashboard", "em_andamento", 3),
            _task("t3", "Extra", "concluida", 2, extra=True),
            _task("t4", "Bloqueada", "em_andamento", 0, bloqueado_resolvido_em="2026-11-24T10:00:00+00:00",
                  bloqueado_resolvido_por="operacional"),
            _task("t5", "Concluída tarde", "concluida", 0),
        ],
        "task_transicoes": [
            {"task_id": "t1", "campo": "coluna_kanban", "para": "concluida", "operacional_id": "op-1", "timestamp": "2026-11-25T09:00:00+00:00"},
            {"task_id": "t3", "campo": "coluna_kanban", "para": "concluida", "operacional_id": "op-1", "timestamp": "2026-11-26T09:00:00+00:00"},
            {"task_id": "t5", "campo": "coluna_kanban", "para": "concluida", "operacional_id": "op-1", "timestamp": "2026-11-29T09:00:00+00:00"},
        ],
        "task_travamentos": [
            {"task_id": "t1", "operacional_id": "op-1", "pontos": 5, "timestamp": "2026-11-23T09:00:00+00:00", "dispensado": False},
        ],
        "task_reaberturas": [
            {"task_id": "t1", "operacional_id": "op-1", "motivo": "faltou teste", "timestamp": "2026-11-24T09:00:00+00:00"},
        ],
        "commit_qualidade": [
            {"commit_hash": "abcdef123", "operacional_id": "op-1", "projeto_id": "p1", "nota": 8, "evidencia": "ok", "criado_em": "2026-11-22T09:00:00+00:00"},
            {"commit_hash": "zzz", "operacional_id": "op-1", "projeto_id": "p1", "nota": 2, "evidencia": "antigo", "criado_em": "2026-11-10T09:00:00+00:00"},
        ],
        "avaliacoes_gerente": [
            {"id": "a1", "operacional_id": "op-1", "sprint_id": "s2", "resposta_1": 5, "resposta_2": 4, "resposta_3": 3,
             "resposta_4": 5, "resposta_5": 4, "resposta_6": 1, "resposta_7": 3, "criado_em": "2026-11-27T10:00:00+00:00"},
        ],
        "avaliacoes_gerente_edicoes": [
            {"avaliacao_id": "a1", "antes": {"resposta_3": 2}, "depois": {"resposta_3": 3}, "motivo": "revisei", "criado_em": "2026-11-27T11:00:00+00:00"},
        ],
    })


def _s2(h, chave):
    return [e for e in h[chave] if e["sprint_id"] == "s2"]


def test_sprints_com_periodo():
    h = listar_historico(_client(), ["op-1"], 2)
    assert [(s["numero"], s["inicio"], s["fim"]) for s in h["sprints"]] == [(2, S1_FIM, S2_FIM), (1, None, S1_FIM)]


def test_entrega_lista_concluidas_pendentes_e_atraso_com_data():
    ent = _s2(listar_historico(_client(), ["op-1"], 2), "entrega")
    por = {(e["titulo"], e["o_que"]): e for e in ent}
    assert por[("Pipeline", "Concluída")]["pontos"] == 5
    assert por[("Pipeline", "Concluída")]["quando"] == "2026-11-25T09:00:00+00:00"
    assert por[("Dashboard", "Não concluída na sprint")]["efeito"] == "faltaram 3 pts"
    atraso = por[("Pipeline", "Travou: passou do tempo esperado")]
    assert atraso["pontos"] < 0
    assert atraso["quando"] == "2026-11-23T09:00:00+00:00"
    assert not any(e["titulo"] == "Extra" for e in ent)  # task extra vai para o bônus


def test_entrega_mostra_tasks_que_sairam_depois_do_fechamento():
    ent = _s2(listar_historico(_client(), ["op-1"], 2), "entrega")
    # snapshot tem 10 alocados; as tasks atuais somam 5 + 3 + 0 + 0 = 8
    saiu = [e for e in ent if e["titulo"] == "Tasks que saíram da sprint depois do fechamento"]
    assert saiu and saiu[0]["efeito"] == "faltaram 2 pts"


def test_qualidade_reabertura_commit_e_conclusao_depois_do_fechamento():
    q = _s2(listar_historico(_client(), ["op-1"], 2), "qualidade")
    reab = [e for e in q if e["o_que"] == "Reaberta"]
    assert reab[0]["titulo"] == "Pipeline" and reab[0]["nota"] == "faltou teste"
    commits = [e for e in q if e["o_que"] == "Commit avaliado"]
    assert [c["efeito"] for c in commits] == ["nota 8 de 10"]  # o commit antigo é da sprint 1
    tarde = next(e for e in q if e["titulo"] == "Concluída tarde")
    assert tarde["conta"] is False


def test_autonomia_bloqueio_e_pergunta_3():
    a = _s2(listar_historico(_client(), ["op-1"], 2), "autonomia")
    assert any(e["o_que"] == "Bloqueio resolvido pela própria pessoa" and e["tom"] == "pos" for e in a)
    assert any(e["efeito"] == "3 de 5" for e in a)


def test_gerente_avaliacao_com_respostas_e_edicao():
    g = _s2(listar_historico(_client(), ["op-1"], 2), "gerente")
    aval = next(e for e in g if e["titulo"] == "Avaliação do gerente")
    assert aval["respostas"]["resposta_7"] == 3
    assert "resposta_6" not in aval["respostas"]
    assert aval["efeito"] == "média 4,2 de 5"  # sem a pergunta 3, que conta em Autonomia
    ed = next(e for e in g if e["titulo"] == "Avaliação editada")
    assert ed["o_que"] == "pergunta 3: 2 → 3" and ed["nota"] == "revisei"


def test_bonus_task_extra():
    b = _s2(listar_historico(_client(), ["op-1"], 2), "bonus")
    assert [(e["titulo"], e["pontos"]) for e in b] == [("Extra", 2)]


def test_eventos_em_ordem_do_mais_recente():
    ent = listar_historico(_client(), ["op-1"], 2)["entrega"]
    datas = [e["quando"] for e in ent if e["quando"]]
    assert datas == sorted(datas, reverse=True)


def test_sem_linhas_retorna_vazio():
    assert listar_historico(_client(), ["op-x"], 4)["sprints"] == []


# --- Rota ---------------------------------------------------------------------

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


def test_rota_devolve_o_historico(monkeypatch):
    tc = _rota(monkeypatch, "lider", [{"id": "op-1", "project_id": "p1"}])
    resp = tc.get("/performance/p1/historico", params={"operacional_ids": "op-1", "janela": "quinzenal"})
    assert resp.status_code == 200
    assert [s["numero"] for s in resp.json()["sprints"]] == [2, 1]


def test_rota_recusa_operacional_de_outro_projeto(monkeypatch):
    tc = _rota(monkeypatch, "lider", [{"id": "op-1", "project_id": "p2"}])
    assert tc.get("/performance/p1/historico", params={"operacional_ids": "op-1"}).status_code == 403


def test_rota_restrita_a_lider(monkeypatch):
    tc = _rota(monkeypatch, "gerente", [{"id": "op-1", "project_id": "p1"}])
    assert tc.get("/performance/p1/historico", params={"operacional_ids": "op-1"}).status_code == 403


def test_historico_de_uma_sprint_escolhida():
    h = listar_historico(_client(), ["op-1"], sprint_id="s1")
    assert [s["sprint_id"] for s in h["sprints"]] == ["s1"]
    assert all(e["sprint_id"] == "s1" for e in h["entrega"])


def test_visao_b_nao_conta_gerente_commit_bloqueio_nem_bonus():
    h = listar_historico(_client(), ["op-1"], 2, regua="B")
    aval = next(e for e in _s2(h, "gerente") if e["titulo"] == "Avaliação do gerente")
    assert aval["conta"] is False
    commit = next(e for e in _s2(h, "qualidade") if e["o_que"] == "Commit avaliado")
    assert commit["conta"] is False
    assert all(e["conta"] is False for e in _s2(h, "autonomia"))
    assert _s2(h, "bonus") == []
    # A reabertura continua contando: é o retrabalho da visão B.
    assert next(e for e in _s2(h, "qualidade") if e["o_que"] == "Reaberta")["conta"] is True
