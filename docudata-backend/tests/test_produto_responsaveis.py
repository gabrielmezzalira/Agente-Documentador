"""Vários responsáveis e pontos divididos (parte d, regras 6 e 17).

Em Produto, a task com 2+ responsáveis dá a cada um a sua parte, em inteiros,
com o resto para a 1ª pessoa. Tech e PTA seguem idênticos (responsável único).
"""
import pytest
from fastapi.testclient import TestClient

from main import app
from services.pontuacao import atualizar_entrega_snapshot, calcular_e_travar_pontuacao, divisao_de_pontos
from tests.fake_supabase import FakeClient
from tests.test_pontuacao_dependencia_cliente import _op, _por_op, _task
from tests.test_pontuacao_fechamento import _mock_client
from tests.test_produto_visao import PID, FakeSemV30, _tabelas

_SPRINT = {"id": "sprint-1", "project_id": "proj-1"}
PRODUTO = {"modo_trabalho": "ATRIBUICAO", "modo_avaliacao": "PONTOS_ATRIBUIDOS", "subarea": "dev"}
TECH = {"modo_trabalho": "ATRIBUICAO", "modo_avaliacao": "PONTOS_ATRIBUIDOS", "subarea": "dados"}


def _com_responsaveis(client, linhas):
    """Põe a tabela task_responsaveis (v30) por cima do mock do fechamento."""
    fake = FakeClient({"task_responsaveis": linhas})
    original = client.table.side_effect
    client.table.side_effect = lambda nome: fake.table(nome) if nome == "task_responsaveis" else original(nome)
    return client


def _cenario(projeto, responsaveis, capture=None):
    client = _mock_client(
        sprint=_SPRINT, projeto=projeto,
        tasks=[
            _task("t1", "op-a", 3, coluna="concluida"),   # 3 pts entre A e B: 2 + 1
            _task("t2", "op-b", 1, coluna="concluida"),   # 1 pt entre B e A: 1 + 0
            _task("t3", "op-a", 5),                        # aberta, 5 pts entre A e B: 3 + 2
        ],
        task_transicoes=[
            {"task_id": "t1", "operacional_id": "op-a", "timestamp": "2026-12-10T00:00:00Z"},
            {"task_id": "t2", "operacional_id": "op-b", "timestamp": "2026-12-10T00:00:00Z"},
        ],
        operacionais=[_op("op-a"), _op("op-b")],
        eventos_insert_capture=capture,
    )
    return _com_responsaveis(client, responsaveis)


RESP = [
    {"task_id": "t1", "operacional_id": "op-a", "ordem": 1}, {"task_id": "t1", "operacional_id": "op-b", "ordem": 2},
    {"task_id": "t2", "operacional_id": "op-b", "ordem": 1}, {"task_id": "t2", "operacional_id": "op-a", "ordem": 2},
    {"task_id": "t3", "operacional_id": "op-a", "ordem": 1}, {"task_id": "t3", "operacional_id": "op-b", "ordem": 2},
]


def test_produto_divide_os_pontos_no_fechamento():
    por = _por_op(calcular_e_travar_pontuacao(_cenario(PRODUTO, RESP), "sprint-1"))
    # A: 2 (t1) + 0 (t2) concluídos; alocados 2 + 0 + 3 (t3 aberta)
    assert por["op-a"]["entrega_pontos_concluidos"] == 2
    assert por["op-a"]["entrega_pontos_alocados"] == 5
    # B: 1 (t1) + 1 (t2) concluídos; alocados 1 + 1 + 2
    assert por["op-b"]["entrega_pontos_concluidos"] == 2
    assert por["op-b"]["entrega_pontos_alocados"] == 4
    # a soma das partes é sempre o total da task
    assert sum(r["entrega_pontos_alocados"] for r in por.values()) == 3 + 1 + 5


def test_extrato_tem_uma_linha_por_pessoa_com_a_sua_parte():
    capture = []
    calcular_e_travar_pontuacao(_cenario(PRODUTO, RESP, capture), "sprint-1")
    linhas = [e for lote in capture for e in (lote if isinstance(lote, list) else [lote])]
    t1 = sorted((e["operacional_id"], e["pontos"]) for e in linhas if e.get("task_id") == "t1" and e["tipo"] == "entrega_concluida")
    assert t1 == [("op-a", 2), ("op-b", 1)]
    assert all("sua parte de 3 pts" in e["descricao"] for e in linhas if e.get("task_id") == "t1")


def test_tech_ignora_task_responsaveis_e_fica_igual():
    sem = _por_op(calcular_e_travar_pontuacao(_cenario(TECH, []), "sprint-1"))
    com = _por_op(calcular_e_travar_pontuacao(_cenario(TECH, RESP), "sprint-1"))
    campos = ("entrega_pontos_concluidos", "entrega_pontos_alocados", "entrega_tasks_concluidas", "entrega_tasks_alocadas")
    for op in ("op-a", "op-b"):
        assert {k: sem[op].get(k) for k in campos} == {k: com[op].get(k) for k in campos}
    assert com["op-a"]["entrega_pontos_concluidos"] == 3 and com["op-b"]["entrega_pontos_concluidos"] == 1


def test_produto_com_um_responsavel_so_segue_a_regra_de_sempre():
    um = [{"task_id": "t1", "operacional_id": "op-a", "ordem": 1}]
    por = _por_op(calcular_e_travar_pontuacao(_cenario(PRODUTO, um), "sprint-1"))
    assert por["op-a"]["entrega_pontos_concluidos"] == 3 and por["op-b"]["entrega_pontos_concluidos"] == 1


def test_divisao_sem_a_v30_fica_vazia():
    class SemTabela(FakeClient):
        def table(self, nome):
            if nome == "task_responsaveis":
                raise RuntimeError("PGRST205 task_responsaveis")
            return super().table(nome)
    c = SemTabela({"projects": [{"id": "p", "subarea": "dev"}]})
    assert divisao_de_pontos(c, "p", [{"id": "t1", "pontos": 3}]) == {}


def test_entrega_viva_tambem_divide():
    linhas = [
        {"id": "l-a", "sprint_id": "sprint-1", "projeto_id": "proj-1", "operacional_id": "op-a", "entrega_modo": "PONTOS_ATRIBUIDOS",
         "finalizado_em": None, "entrega_pontos_alocados": 0, "entrega_pontos_concluidos": 0},
        {"id": "l-b", "sprint_id": "sprint-1", "projeto_id": "proj-1", "operacional_id": "op-b", "entrega_modo": "PONTOS_ATRIBUIDOS",
         "finalizado_em": None, "entrega_pontos_alocados": 0, "entrega_pontos_concluidos": 0},
    ]
    fake = FakeClient({
        "pontuacao_operacional_sprint": linhas,
        "projects": [{"id": "proj-1", "subarea": "dev"}],
        "tasks": [{"id": "t1", "sprint_id": "sprint-1", "operacional_id": "op-a", "pontos": 3, "coluna_kanban": "concluida", "extra": False}],
        "task_transicoes": [{"task_id": "t1", "operacional_id": "op-a", "campo": "coluna_kanban", "para": "concluida", "timestamp": "2026-12-10"}],
        "task_responsaveis": RESP[:2],
        "task_travamentos": [],
    })
    atualizar_entrega_snapshot(fake, "sprint-1")
    por = {l["operacional_id"]: l for l in fake.tables["pontuacao_operacional_sprint"]}
    assert por["op-a"]["entrega_pontos_concluidos"] == 2 and por["op-b"]["entrega_pontos_concluidos"] == 1


# ---------------------------------------------------------------- rotas


@pytest.fixture
def ambiente(monkeypatch, autenticar):
    fake = FakeSemV30(_tabelas())
    chamadas = []

    def rpc(params):
        chamadas.append(params)
        fake.tables["task_responsaveis"] = [r for r in fake.tables["task_responsaveis"] if r["task_id"] != params["p_task_id"]]
        for i, op in enumerate(params["p_operacionais"], start=1):
            fake.tables["task_responsaveis"].append({"task_id": params["p_task_id"], "operacional_id": op, "project_id": PID, "ordem": i})
        for t in fake.tables["tasks"]:
            if t["id"] == params["p_task_id"]:
                t["operacional_id"] = params["p_operacionais"][0]
        return []
    fake.rpcs["produto_definir_responsaveis"] = rpc
    for alvo in ("routers.produto.get_client", "services.auth.get_client"):
        monkeypatch.setattr(alvo, lambda: fake, raising=False)
    return fake, chamadas, (lambda cargo="gerente": autenticar(TestClient(app), cargo))


def test_rota_grava_ordem_e_principal(ambiente):
    fake, chamadas, cliente = ambiente
    r = cliente().put("/produto/tasks/t1/responsaveis", json={"operacionais": ["op-g", "op-a", "op-g"]})
    assert r.status_code == 200, r.text
    assert r.json()["responsaveis"] == [{"operacional_id": "op-g", "pontos": 2}, {"operacional_id": "op-a", "pontos": 1}]
    assert chamadas[-1]["p_operacionais"] == ["op-g", "op-a"]
    assert next(t for t in fake.tables["tasks"] if t["id"] == "t1")["operacional_id"] == "op-g"
    v = cliente().get(f"/produto/projetos/{PID}").json()
    assert [(x["nome"], x["pontos"]) for x in v["tasks"]["t1"]["responsaveis"]] == [("Gabriela", 2), ("Antonio", 1)]


def test_rota_recusa_pessoa_de_fora_e_operacional(ambiente):
    fake, chamadas, cliente = ambiente
    assert cliente().put("/produto/tasks/t1/responsaveis", json={"operacionais": ["op-de-outro-projeto"]}).status_code == 422
    assert cliente().put("/produto/tasks/t1/responsaveis", json={"operacionais": []}).status_code == 422
    assert cliente("operacional").put("/produto/tasks/t1/responsaveis", json={"operacionais": ["op-a"]}).status_code == 403
    assert chamadas == []


def test_fechar_sprint_de_produto(ambiente, monkeypatch):
    fake, _, cliente = ambiente
    chamado = {}
    monkeypatch.setattr("services.pontuacao.calcular_e_travar_pontuacao", lambda c, sid: chamado.setdefault("sid", sid) and [{"id": "x"}])
    monkeypatch.setattr("services.previsto_sprint.congelar_spi_da_sprint", lambda c, sid: None)
    monkeypatch.setattr("services.sprints.iniciar_sprint_e_ancorar_tasks", lambda c, sid: chamado.setdefault("iniciou", sid))
    r = cliente().post("/produto/sprints/s1/fechar")
    assert r.status_code == 200, r.text
    assert chamado == {"sid": "s1", "iniciou": "s2"}
    s1 = next(s for s in fake.tables["sprints"] if s["id"] == "s1")
    assert s1["avaliacao_completa_em"]
    # idempotente e só para sprint iniciada
    assert cliente().post("/produto/sprints/s1/fechar").status_code == 200
    assert cliente("operacional").post("/produto/sprints/s1/fechar").status_code == 403
