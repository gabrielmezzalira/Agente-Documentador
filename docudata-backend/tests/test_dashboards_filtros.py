"""Campos e rota novos dos filtros dos dashboards (Performance, Avaliações e Acompanhamento)."""
import pytest

from services.acompanhamento import previsto_da_pessoa
from tests.fake_banco import Banco, cliente, ligar

PID = {n: f"00000000-0000-0000-0000-00000000000{i}" for i, n in enumerate(("tech", "prod", "pta"), 1)}
TECH, PROD, PTA = PID["tech"], PID["prod"], PID["pta"]


def _task(i, projeto, sprint, op, pontos, coluna="planejado", **kw):
    return {"id": i, "project_id": projeto, "sprint_id": sprint, "operacional_id": op, "titulo": i,
            "coluna_kanban": coluna, "pontos": pontos, "extra": False, "travado_automatico": False,
            "prevista_no_inicio": False, "surgiu_na_sprint": False, **kw}


def _op(i, projeto, nome, email, ativo=True):
    return {"id": i, "project_id": projeto, "nome": nome, "email": email, "ativo": ativo}


def _banco(foto=True, **extra):
    """`foto`: as sprints atuais têm a foto do início (prevista_no_inicio)."""
    projetos = [{"id": p, "name": n, "client": "c", "subarea": s, "is_delivered": False, "gerente_email": None}
                for p, n, s in ((TECH, "Alfa", "dados"), (PROD, "Beta", "dev"), (PTA, "Segredo", "pta"))]
    f = {"prevista_no_inicio": foto}
    tabelas = {
        "projects": projetos,
        "operacoes_projetos": [{"pessoa_id": "id-operacoes", "project_id": TECH}],
        "sprints": [{"id": f"s{n}-{p}", "project_id": p, "numero": n, "iniciada": True, "avaliacao_completa_em": None}
                    for p in (TECH, PROD, PTA) for n in (1, 2)],
        "operacionais": [
            _op("a-tech", TECH, "Ana", "Ana@citi.org.br "),
            _op("a-prod", PROD, "Ana", "ana@citi.org.br"),
            _op("b-tech", TECH, "Ana", "outra@citi.org.br"),     # homônima
            _op("c-prod", PROD, "Caio", None),
            _op("d-tech", TECH, "Davi", "davi@citi.org.br", ativo=False),  # saiu e não tem task
            _op("e-tech", TECH, "Eva", "eva@citi.org.br", ativo=False),    # saiu, mas tem task na sprint
            _op("f-tech", TECH, "Fábio", "fabio@citi.org.br"),             # ativo sem task
            _op("p-pta", PTA, "Pedro", "pedro@citi.org.br"),
        ],
        "tasks": [
            _task("t1", TECH, f"s2-{TECH}", "a-tech", 3, "concluida", **f),
            _task("t2", TECH, f"s2-{TECH}", "a-tech", 5, "em_andamento", travado_automatico=True, **f),
            _task("t3", TECH, f"s2-{TECH}", "b-tech", 2, **f),
            _task("t4", TECH, f"s2-{TECH}", None, 4, **f),                 # sem responsável
            _task("t5", TECH, f"s2-{TECH}", "e-tech", 1, **f),
            _task("t6", TECH, f"s2-{TECH}", "b-tech", 8, "concluida", extra=True),
            _task("t7", TECH, f"s2-{TECH}", "b-tech", 7),                  # fora da foto
            _task("t8", TECH, f"s1-{TECH}", "a-tech", 13, "em_andamento", travado_automatico=True),
            _task("t9", TECH, f"s1-{TECH}", "a-tech", 13, "concluida", travado_automatico=True),
            _task("p1", PROD, f"s2-{PROD}", "a-prod", 2, "concluida", **f),
            # Dividida em Produto: conta só para o responsável da task.
            _task("p2", PROD, f"s2-{PROD}", "c-prod", 6, "concluida", divisao_de_pontos={"a-prod": 3, "c-prod": 3}, **f),
            _task("x1", PTA, f"s2-{PTA}", "p-pta", 2, **f),
        ],
        **extra,
    }
    return Banco(tabelas)


def _pessoas(tc, consulta="subarea=todos"):
    r = tc.get(f"/acompanhamento/operacionais?{consulta}")
    assert r.status_code == 200, r.text
    return {p["chave"]: p for p in r.json()["pessoas"]}


def test_previsto_da_pessoa_decide_pela_sprint():
    foto = _task("a", "p", "s", "o", 3, prevista_no_inicio=True)
    fora = _task("b", "p", "s", "u", 5)
    assert previsto_da_pessoa([fora], [foto, fora]) == 0  # a sprint tem foto: o que ficou fora não conta
    assert previsto_da_pessoa([fora], [fora]) == 5
    assert previsto_da_pessoa([{**fora, "extra": True}], [fora]) == 0


def test_operacionais_contrato_e_juncao(monkeypatch):
    ligar(monkeypatch, _banco())
    r = cliente("lider").get("/acompanhamento/operacionais?subarea=todos")
    assert r.json()["subarea"] == "todos"
    pessoas = _pessoas(cliente("lider"))
    # Pessoa em dois projetos vira uma; homônimas com e-mails diferentes não; PTA fora; inativo sem task fora.
    assert [(p["nome"], c) for c, p in pessoas.items()] == [
        ("Ana", "a-prod"), ("Ana", "b-tech"), ("Caio", "c-prod"), ("Eva", "e-tech"), ("Fábio", "f-tech")]
    ana = pessoas["a-prod"]["projetos"]
    assert [p["nome"] for p in ana] == ["Alfa", "Beta"]
    alfa = ana[0]
    assert {k: v for k, v in alfa.items() if k != "tasks"} == {
        "projeto_id": TECH, "nome": "Alfa", "subarea": "dados", "sprint_numero": 2, "pts_previstos": 8,
        "pts_concluidos": 3, "tasks_total": 2, "tasks_concluidas": 1, "travadas": 2}
    # Travadas primeiro (a de outra sprint marcada, fora dos pontos); travada concluída não entra.
    assert [(t["id"], t["travada"], t["fora_da_sprint"]) for t in alfa["tasks"]] == [
        ("t2", True, False), ("t8", True, True), ("t1", False, False)]
    assert alfa["tasks"][0] == {"id": "t2", "titulo": "t2", "coluna": "em_andamento", "pontos": 5, "extra": False,
                                "travada": True, "fora_da_sprint": False}
    # Task dividida: os 6 pontos são só de Caio.
    assert ana[1]["pts_concluidos"] == 2 and pessoas["c-prod"]["projetos"][0]["pts_concluidos"] == 6
    vazio = pessoas["f-tech"]["projetos"][0]
    assert (vazio["pts_previstos"], vazio["pts_concluidos"], vazio["tasks_total"], vazio["tasks"]) == (0, 0, 0, [])


@pytest.mark.parametrize("foto", [True, False])
def test_soma_das_pessoas_fecha_com_o_total_do_projeto(monkeypatch, foto):
    banco = ligar(monkeypatch, _banco(foto))
    tc = cliente("lider")
    detalhe = tc.get(f"/acompanhamento/projetos/{TECH}").json()
    pessoas = _pessoas(tc).values()
    no_projeto = [pr for p in pessoas for pr in p["projetos"] if pr["projeto_id"] == TECH]
    sem_dono = [t for t in banco.tabelas["tasks"] if t["sprint_id"] == f"s2-{TECH}" and not t["operacional_id"]]
    total = detalhe["progresso"]
    assert total["pts_previstos"] == (15 if foto else 22)
    assert sum(p["pts_previstos"] for p in no_projeto) + sum(t["pontos"] for t in sem_dono) == total["pts_previstos"]
    assert sum(p["pts_concluidos"] for p in no_projeto) == total["pts_concluidos"]
    assert sum(p["tasks_total"] for p in no_projeto) + len(sem_dono) == total["tasks_total"]
    # A aba Time usa a mesma regra da rota por operacional.
    time = {p["operacional_id"]: p for p in detalhe["time"]["pessoas"]}
    assert (time["a-tech"]["previsto"], time["a-tech"]["tasks_total"], time["a-tech"]["tasks_concluidas"]) == (8, 2, 1)
    assert sum(p["previsto"] for p in time.values()) + 4 == total["pts_previstos"]
    assert {t["id"]: t["operacional_id"] for t in detalhe["tasks"]} == {
        "t1": "a-tech", "t2": "a-tech", "t3": "b-tech", "t4": None, "t5": "e-tech", "t6": "b-tech", "t7": "b-tech"}


def test_operacoes_so_ve_o_liberado(monkeypatch):
    banco = ligar(monkeypatch, _banco())
    pessoas = _pessoas(cliente("operacoes"))
    # Ana também está no Beta, não liberado: nada dele aparece, nem a chave.
    assert sorted(pessoas) == ["a-tech", "b-tech", "e-tech", "f-tech"]
    assert {pr["projeto_id"] for p in pessoas.values() for pr in p["projetos"]} == {TECH}
    banco.tabelas["operacoes_projetos"] = []
    assert _pessoas(cliente("operacoes")) == {}


def test_operacionais_acesso(monkeypatch):
    ligar(monkeypatch, _banco())
    for cargo in ("cto", "coo", "operacoes"):
        assert cliente(cargo).get("/acompanhamento/operacionais?subarea=pta").status_code == 403
    assert cliente("gerente").get("/acompanhamento/operacionais").status_code == 403
    assert cliente("lider").get("/acompanhamento/operacionais?subarea=x").status_code == 422
    assert list(_pessoas(cliente("lider"), "subarea=pta")) == ["p-pta"]
    assert cliente("lider").get("/acompanhamento/operacionais").json()["subarea"] == "dados"


def test_operacionais_filtra_por_gerente(monkeypatch):
    ligar(monkeypatch, _banco(projeto_gerentes=[{"project_id": PROD, "pessoa_id": "g", "criado_em": "2026"}],
                              pessoa=[{"id": "g", "nome": "Gil", "email": "gil@citi.org.br"}]))
    tc = cliente("lider")
    assert sorted(_pessoas(tc, "subarea=todos&gerente_email=GIL@citi.org.br")) == ["a-prod", "c-prod"]
    assert "c-prod" not in _pessoas(tc, "subarea=todos&gerente_email=sem")


def test_acompanhamento_todos_sem_pta(monkeypatch):
    ligar(monkeypatch, _banco())
    corpo = cliente("lider").get("/acompanhamento?subarea=todos").json()
    assert corpo["subarea"] == "todos"
    assert [(p["nome"], p["subarea"]) for p in corpo["projetos"]] == [("Alfa", "dados"), ("Beta", "dev")]
    assert [p["subarea"] for p in cliente("operacoes").get("/acompanhamento?subarea=todos").json()["projetos"]] == ["dados"]


def test_performance_traz_subarea_e_gerentes(monkeypatch):
    banco = ligar(monkeypatch, _banco(
        pesos_arquetipo=[{"arquetipo": "padrao"}],
        projeto_gerentes=[{"project_id": TECH, "pessoa_id": i, "criado_em": i} for i in ("g1", "g2")],
        pessoa=[{"id": "g1", "nome": "Gil", "email": "gil@citi.org.br"},
                {"id": "g2", "nome": "Lia", "email": "lia@citi.org.br"},
                {"id": "g3", "nome": " Rui  Sá ", "email": "rui@citi.org.br"}],
    ))
    import routers.performance as rota

    nota = {"score_final": 80.0, "janela_parcial": False, "arquetipo_usado": "padrao"}
    monkeypatch.setattr(rota, "calcular_por_sprint", lambda *_: {f"s1-{TECH}": nota})

    def buscar():
        return {p["projeto_nome"]: p for p in cliente("lider").get("/performance").json()["projetos"]}

    projetos = buscar()
    assert projetos["Alfa"]["subarea"] == "dados" and projetos["Beta"]["subarea"] == "dev"
    assert projetos["Alfa"]["gerentes"] == [{"nome": "Gil", "email": "gil@citi.org.br"},
                                            {"nome": "Lia", "email": "lia@citi.org.br"}]
    assert projetos["Beta"]["gerentes"] == []
    banco.tabelas["projects"][1]["gerente_email"] = "RUI@citi.org.br"
    assert buscar()["Beta"]["gerentes"] == [{"nome": "Rui Sá", "email": "rui@citi.org.br"}]


def test_historico_de_avaliacoes_traz_os_campos_de_filtro(monkeypatch):
    respostas = {f"resposta_{n}": 3 for n in (1, 2, 3, 4, 5, 7)}
    ligar(monkeypatch, _banco(avaliacoes_gerente=[
        {"id": f"av-{op}", "operacional_id": op, "gerente_id": "g1", "sprint_id": f"s1-{p}",
         "criado_em": "2026-09-20T12:00:00+00:00", **respostas}
        for op, p in (("a-tech", TECH), ("a-prod", PROD), ("c-prod", PROD))]))
    itens = {i["id"]: i for i in cliente("lider").get("/avaliacoes/historico").json()}
    assert [(i["subarea"], i["avaliador_id"], i["operacional_chave"]) for i in
            (itens["av-a-tech"], itens["av-a-prod"], itens["av-c-prod"])] == [
        ("dados", "g1", "ana@citi.org.br"), ("dev", "g1", "ana@citi.org.br"), ("dev", "g1", "c-prod")]
