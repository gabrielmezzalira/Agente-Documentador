"""Operacional só faz o que é de operacional, no site e no conector do Claude (que chama estas mesmas rotas).

Duas pessoas: alguém com cargo operacional e um gerente que é só da equipe em um projeto (caso do PTA).
Cada ação de gestão que o conector expõe tem que dar 403 sem gravar nada.
"""
import sys

import pytest
from fastapi.testclient import TestClient

from main import app
from tests.test_papel_por_projeto import OUTRO, PID, Fake

AVALIACAO = {f"resposta_{i}": 3 for i in (1, 2, 3, 4, 5, 7)}


def _acoes_de_gestao(projeto: str, sufixo: str) -> list[tuple[str, str, dict | None]]:
    t, f, s, o = f"t-{sufixo}", f"f-{sufixo}", f"s-{sufixo}", f"o-{sufixo}"
    return [
        ("POST", "/tasks", {"project_id": projeto, "titulo": "x", "funcionalidade_id": f}),
        ("PATCH", f"/tasks/{t}", {"titulo": "outro título"}),
        ("POST", f"/tasks/{t}/aprovar", None),
        ("POST", f"/tasks/{t}/rejeitar", {"motivo": "x"}),
        ("DELETE", f"/tasks/{t}", None),
        ("POST", "/funcionalidades", {"project_id": projeto, "id_funcional": "F9", "titulo": "x",
                                      "criterios_aceite": ["y"], "sprint_alvo": "1"}),
        ("PATCH", f"/funcionalidades/{f}", {"titulo": "x"}),
        ("PATCH", f"/funcionalidades/{f}", {"status": "concluida"}),
        ("DELETE", f"/funcionalidades/{f}", None),
        ("PATCH", f"/projects/{projeto}/contrato", {"arquetipo": "consultoria_discovery"}),
        ("PATCH", f"/projects/{projeto}/descricao", {"description": "x"}),
        ("POST", f"/propostas/p-{sufixo}/decisao", {"acao": "aprovar"}),
        ("POST", "/avaliacoes", {"operacional_id": o, "sprint_id": s, **AVALIACAO}),
        ("POST", f"/avaliacoes/{s}/confirmar", None),
        ("GET", f"/avaliacoes/{s}/pendencias", None),
        ("GET", "/avaliacoes/historico", None),
        ("GET", f"/projects/{projeto}/spi", None),
        ("GET", f"/operacionais/{o}/extrato", None),
        ("GET", "/performance", None),
        ("GET", "/acompanhamento", None),
        ("POST", "/boletins/resumo_semanal", {"project_id": projeto}),
        ("DELETE", f"/docs/d-{sufixo}", None),
        ("PATCH", f"/docs/d-{sufixo}", {"content": "x"}),
    ]


@pytest.fixture
def api(monkeypatch, autenticar, vinculos_gerente):
    fake = Fake()
    fake.t["operacionais"].append({"id": "o-me", "project_id": PID, "nome": "Eu", "email": "pessoa@citi.org.br", "ativo": True})
    fake.t["tasks"] = [
        {"id": "t-in", "project_id": PID, "titulo": "A", "operacional_id": "o-me", "coluna_kanban": "pendente_aprovacao"},
        {"id": "t-out", "project_id": OUTRO, "titulo": "B", "operacional_id": "o-out", "coluna_kanban": "pendente_aprovacao"},
    ]
    fake.t["funcionalidades"] = [
        {"id": "f-in", "project_id": PID, "titulo": "F", "status": "em_andamento"},
        {"id": "f-out", "project_id": OUTRO, "titulo": "G", "status": "em_andamento"},
    ]
    fake.t["propostas_melhoria"] = [
        {"id": "p-in", "project_id": PID, "status": "pendente"},
        {"id": "p-out", "project_id": OUTRO, "status": "pendente"},
    ]
    fake.t["generated_docs"] = [
        {"id": "d-in", "project_id": PID, "doc_type": "daily", "content": "a"},
        {"id": "d-out", "project_id": OUTRO, "doc_type": "daily", "content": "b"},
    ]
    for nome, mod in list(sys.modules.items()):
        if nome.startswith(("routers.", "services.")) and hasattr(mod, "get_client"):
            monkeypatch.setattr(mod, "get_client", lambda: fake)
    vinculos_gerente["pessoa-teste"] = {PID}  # gerente do PID; só equipe no OUTRO
    c = TestClient(app, raise_server_exceptions=False)
    c.fake = fake
    return c


def _tentar_tudo(api, projeto, sufixo):
    liberadas = []
    for metodo, caminho, corpo in _acoes_de_gestao(projeto, sufixo):
        r = api.request(metodo, caminho, json=corpo)
        if r.status_code != 403:
            liberadas.append(f"{metodo} {caminho} {corpo or ''} → {r.status_code}")
    return liberadas


def test_cargo_operacional_nao_faz_nada_de_gestao(api, autenticar):
    autenticar(api, "operacional")
    assert _tentar_tudo(api, PID, "in") == []
    assert api.fake.writes == []


def test_gerente_que_e_so_da_equipe_no_projeto_nao_faz_nada_de_gestao_nele(api, autenticar):
    autenticar(api, "gerente")
    assert _tentar_tudo(api, OUTRO, "out") == []
    assert api.fake.writes == []


def test_controle_gerente_do_projeto_passa_das_travas(api, autenticar):
    autenticar(api, "gerente")
    assert api.patch(f"/projects/{PID}/contrato", json={"arquetipo": "consultoria_discovery"}).status_code != 403
    assert api.patch("/funcionalidades/f-in", json={"titulo": "x"}).status_code != 403


def test_lista_de_sprints_nao_mostra_andamento_da_avaliacao_para_operacional(api, autenticar, monkeypatch):
    chamado = []
    monkeypatch.setattr("routers.sprints.contar_avaliacao_por_sprint", lambda *a: chamado.append(1) or {})
    autenticar(api, "operacional")
    api.get(f"/projects/{PID}/sprints")
    autenticar(api, "gerente")
    api.get(f"/projects/{OUTRO}/sprints")
    assert chamado == []
