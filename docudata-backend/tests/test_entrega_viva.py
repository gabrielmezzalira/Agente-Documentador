"""Entrega viva: a última sprint fechada acompanha as tasks, mas sem reescrever
quem ficou devendo no fechamento (services/pontuacao.py::atualizar_entrega_snapshot)."""
from unittest.mock import MagicMock

from services.pontuacao import atualizar_entrega_snapshot, calcular_e_travar_pontuacao

FECHOU = "2026-11-10T12:00:00+00:00"
DEPOIS = "2026-11-12T12:00:00+00:00"


class Fake:
    def __init__(self, **tabelas):
        self.t = {k: [dict(r) for r in v] for k, v in tabelas.items()}

    def table(self, nome):
        return Q(self, nome)


class Q:
    def __init__(self, db, nome):
        self.db, self.nome, self.f, self.op, self.payload = db, nome, [], "select", None
        self.ordem, self.limite = None, None

    def select(self, *_a, **_k): return self
    def eq(self, c, v): self.f.append(lambda r: r.get(c) == v); return self
    def neq(self, c, v): self.f.append(lambda r: r.get(c) != v); return self
    def gt(self, c, v): self.f.append(lambda r: r.get(c) is not None and r.get(c) > v); return self
    def lt(self, c, v): self.f.append(lambda r: r.get(c) is not None and r.get(c) < v); return self
    def in_(self, c, vs): self.f.append(lambda r: r.get(c) in vs); return self
    def order(self, c, desc=False): self.ordem = (c, desc); return self
    def limit(self, n): self.limite = n; return self
    def update(self, p): self.op, self.payload = "update", p; return self
    def insert(self, p): self.op, self.payload = "insert", p; return self

    def execute(self):
        linhas = self.db.t.setdefault(self.nome, [])
        achadas = [r for r in linhas if all(f(r) for f in self.f)]
        if self.op == "update":
            for r in achadas:
                r.update(self.payload)
        elif self.op == "insert":
            novas = self.payload if isinstance(self.payload, list) else [self.payload]
            linhas.extend(dict(n) for n in novas)
            achadas = novas
        if self.ordem:
            c, desc = self.ordem
            achadas = sorted(achadas, key=lambda r: r.get(c) or "", reverse=desc)
        if self.limite is not None:
            achadas = achadas[: self.limite]
        resp = MagicMock()
        resp.data = achadas
        return resp


def _linha(op, alocados, concluidos=0, **extra):
    return {
        "id": f"l-{op}", "operacional_id": op, "sprint_id": "s1", "projeto_id": "p1",
        "finalizado_em": FECHOU, "entrega_modo": "PONTOS_ATRIBUIDOS",
        "entrega_pontos_alocados": alocados, "entrega_pontos_concluidos": concluidos,
        "entrega_pontos_penalizados": 0, **extra,
    }


def _concluiu(task_id, op, quando=DEPOIS):
    return {"task_id": task_id, "campo": "coluna_kanban", "para": "concluida", "operacional_id": op, "timestamp": quando}


def _linha_de(fake, op):
    return next(l for l in fake.t["pontuacao_operacional_sprint"] if l["operacional_id"] == op)


def test_task_concluida_depois_do_fechamento_sobe_a_entrega():
    fake = Fake(
        pontuacao_operacional_sprint=[_linha("ana", 5)],
        tasks=[{"id": "t1", "sprint_id": "s1", "operacional_id": "ana", "pontos": 5, "coluna_kanban": "concluida"}],
        task_transicoes=[_concluiu("t1", "ana")],
    )
    atualizar_entrega_snapshot(fake, "s1")
    assert _linha_de(fake, "ana")["entrega_pontos_concluidos"] == 5
    assert _linha_de(fake, "ana")["entrega_pontos_alocados"] == 5


def test_task_pendente_levada_para_outra_sprint_continua_como_falta():
    # Ana fechou a sprint devendo 5 pontos; o gerente levou a task para a sprint 2.
    fake = Fake(
        pontuacao_operacional_sprint=[_linha("ana", 5)],
        tasks=[{"id": "t1", "sprint_id": "s2", "operacional_id": "ana", "pontos": 5, "coluna_kanban": "planejado"}],
        task_transicoes=[{"task_id": "t1", "campo": "sprint_id", "de": "s1", "para": "s2", "timestamp": DEPOIS}],
    )
    atualizar_entrega_snapshot(fake, "s1")
    assert _linha_de(fake, "ana")["entrega_pontos_alocados"] == 5
    assert _linha_de(fake, "ana")["entrega_pontos_concluidos"] == 0


def test_task_pendente_que_perdeu_o_dono_continua_como_falta():
    # Migração para Pull devolve a task à fila sem registrar transição.
    fake = Fake(
        pontuacao_operacional_sprint=[_linha("ana", 5)],
        tasks=[{"id": "t1", "sprint_id": "s1", "operacional_id": None, "pontos": 5, "coluna_kanban": "planejado"}],
    )
    atualizar_entrega_snapshot(fake, "s1")
    assert _linha_de(fake, "ana")["entrega_pontos_alocados"] == 5


def test_task_que_entrou_na_sprint_fechada_depois_nao_conta():
    fake = Fake(
        pontuacao_operacional_sprint=[_linha("ana", 5)],
        tasks=[
            {"id": "t1", "sprint_id": "s1", "operacional_id": "ana", "pontos": 5, "coluna_kanban": "planejado"},
            {"id": "t2", "sprint_id": "s1", "operacional_id": "ana", "pontos": 8, "coluna_kanban": "concluida"},
        ],
        task_transicoes=[
            {"task_id": "t2", "campo": "sprint_id", "de": "s2", "para": "s1", "timestamp": DEPOIS},
            _concluiu("t2", "ana"),
        ],
    )
    atualizar_entrega_snapshot(fake, "s1")
    assert _linha_de(fake, "ana")["entrega_pontos_concluidos"] == 0
    assert _linha_de(fake, "ana")["entrega_pontos_alocados"] == 5


def test_relativo_usa_os_vinculados_do_fechamento_na_media():
    # Bia saiu do projeto antes do fechamento, mas tem linha porque concluiu uma task.
    rel = {"entrega_modo": "PONTOS_RELATIVO"}
    fake = Fake(
        pontuacao_operacional_sprint=[_linha("ana", 4, 4, **rel), _linha("bia", 0, 0, **rel)],
        tasks=[
            {"id": "t1", "sprint_id": "s1", "operacional_id": "ana", "pontos": 4, "coluna_kanban": "concluida"},
            {"id": "t2", "sprint_id": "s1", "operacional_id": "bia", "pontos": 0, "coluna_kanban": "concluida"},
        ],
        task_transicoes=[_concluiu("t1", "ana", "2026-11-09T00:00:00+00:00"), _concluiu("t2", "bia", "2026-11-01T00:00:00+00:00")],
        projects=[{"id": "p1", "pull_piso_pontos": 1, "pull_teto": 1.5}],
        operacionais=[
            {"id": "ana", "project_id": "p1", "data_entrada": "2026-01-01"},
            {"id": "bia", "project_id": "p1", "data_entrada": "2026-01-01", "data_saida": "2026-11-05T00:00:00+00:00"},
        ],
    )
    atualizar_entrega_snapshot(fake, "s1")
    # Média só da Ana (4): Ana = 4/4 = 1.0 do teto 1.5 → 66.67. Com a Bia na média seria 2 → 100.
    assert _linha_de(fake, "ana")["entrega_denominador"] == 4
    assert _linha_de(fake, "ana")["entrega_nota_relativa"] == 66.67


def test_fechar_a_sprint_seguinte_atualiza_a_anterior_antes_de_congelar():
    fake = Fake(
        sprints=[{"id": "s2", "project_id": "p1", "numero": 2, "modo_trabalho": "ATRIBUICAO", "modo_avaliacao": "PONTOS_ATRIBUIDOS"}],
        projects=[{"id": "p1", "modo_trabalho": "ATRIBUICAO", "modo_avaliacao": "PONTOS_ATRIBUIDOS"}],
        pontuacao_operacional_sprint=[_linha("ana", 5)],
        # A task da sprint 1 foi concluída depois do fechamento e ninguém abriu painel nem ranking.
        tasks=[{"id": "t1", "sprint_id": "s1", "operacional_id": "ana", "pontos": 5, "coluna_kanban": "concluida"}],
        task_transicoes=[_concluiu("t1", "ana")],
        operacionais=[],
    )
    calcular_e_travar_pontuacao(fake, "s2")
    assert _linha_de(fake, "ana")["entrega_pontos_concluidos"] == 5


def test_recalculo_so_olha_a_ultima_sprint_fechada_de_cada_projeto():
    from services.pontuacao import ultima_sprint_por_projeto

    linhas = [
        {"sprint_id": "a1", "projeto_id": "A", "finalizado_em": "2026-10-01"},
        {"sprint_id": "a2", "projeto_id": "A", "finalizado_em": "2026-11-01"},
        {"sprint_id": "a2", "projeto_id": "A", "finalizado_em": "2026-11-01"},
        {"sprint_id": "b1", "projeto_id": "B", "finalizado_em": "2026-09-01"},
    ]
    assert sorted(ultima_sprint_por_projeto(linhas)) == ["a2", "b1"]
