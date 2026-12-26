"""Aba Agenda de Tech e PTA: semana, acesso e gravação dos eventos do projeto."""
from datetime import date

import pytest
from fastapi.testclient import TestClient

from main import app
from routers import agenda
from tests.test_produto_visao import PID, TECH, FakeSemV30, _tabelas

EV = {"data": "2026-12-09", "hora": "14:30", "tipo": "cliente", "titulo": "Review"}
URL = f"/agenda/projetos/{TECH}"


@pytest.fixture
def ambiente(monkeypatch, autenticar):
    def montar(com_v30=True):
        fake = FakeSemV30(_tabelas(com_v30))
        fake.tables["projects"].append({"id": "proj-pta", "name": "PTA", "subarea": "pta"})
        fake.tables["operacionais"].append({"id": "op-eu", "project_id": TECH, "nome": "Eu", "email": "pessoa@citi.org.br", "ativo": True})
        for mod in ("routers.agenda", "routers.projects", "services.auth"):
            monkeypatch.setattr(f"{mod}.get_client", lambda: fake, raising=False)
        monkeypatch.setattr(agenda, "hoje", lambda: date(2026, 12, 26))  # sábado
        return fake, lambda cargo="gerente": autenticar(TestClient(app), cargo)
    return montar


def _evento(fake, project_id=TECH, **campos):
    fake.tables["produto_eventos"].append({"id": "ev", "project_id": project_id, "detalhe": None, **EV, **campos})


def _itens(semana):
    return {d["data"]: [i["titulo"] for i in d["itens"]] for d in semana["dias"] if d["itens"]}


@pytest.mark.parametrize("projeto", [TECH, "proj-pta"])
def test_criar_e_ver_na_semana_sem_datas_de_contrato(ambiente, projeto):
    fake, cliente = ambiente()
    c = cliente()
    assert c.post(f"/agenda/projetos/{projeto}/eventos", json=EV).status_code == 201
    assert fake.tables["produto_eventos"][-1]["criado_por"] == "pessoa-teste"
    s = c.get(f"/agenda/projetos/{projeto}?dia=2026-12-11").json()
    assert (s["segunda"], s["rotulo"], len(s["dias"])) == ("2026-12-07", "7 a 11 de dezembro", 5)
    assert s["dias"][2]["itens"][0]["hora"] == "14:30"
    assert _itens(s) == {"2026-12-09": ["Review"]}  # o evento do projeto de Produto não vaza


def test_sem_dia_abre_a_semana_atual_e_nao_traz_as_vizinhas(ambiente):
    fake, cliente = ambiente()
    for i, d in enumerate(["2026-12-20", "2026-12-21", "2026-12-28"]):
        _evento(fake, id=f"e{i}", data=d, titulo=d)
    s = cliente().get(URL).json()
    assert (s["segunda"], s["hoje"]) == ("2026-12-21", "2026-12-26")
    assert _itens(s) == {"2026-12-21": ["2026-12-21"]}


def test_fim_de_semana_so_aparece_com_evento_e_o_dia_vem_por_hora(ambiente):
    fake, cliente = ambiente()
    _evento(fake, id="a", data="2026-12-12", hora="18:00:00", titulo="Tarde")
    _evento(fake, id="b", data="2026-12-12", hora="09:00:00", titulo="Cedo")
    _evento(fake, id="c", data="2026-12-12", hora=None, titulo="Dia todo")
    s = cliente().get(f"{URL}?dia=2026-12-12").json()
    assert [d["dia"] for d in s["dias"]] == ["seg", "ter", "qua", "qui", "sex", "sáb"]
    assert _itens(s) == {"2026-12-12": ["Dia todo", "Cedo", "Tarde"]}


def test_editar_e_apagar(ambiente):
    fake, cliente = ambiente()
    _evento(fake)
    c = cliente()
    assert c.patch("/agenda/eventos/ev", json={"titulo": " Nova ", "hora": None}).status_code == 200
    assert (fake.tables["produto_eventos"][-1]["titulo"], fake.tables["produto_eventos"][-1]["hora"]) == ("Nova", None)
    assert c.delete("/agenda/eventos/ev").status_code == 204
    assert c.patch("/agenda/eventos/ev", json={"titulo": "x"}).status_code == 404


@pytest.mark.parametrize("corpo", [{"titulo": "  "}, {"titulo": None}, {"data": None}, {"tipo": None}, {"tipo": "task"}, {"data": "ontem"}, {}])
def test_edicao_invalida_e_recusada(ambiente, corpo):
    fake, cliente = ambiente()
    _evento(fake)
    assert cliente().patch("/agenda/eventos/ev", json=corpo).status_code == 422


@pytest.mark.parametrize("falta", ["data", "tipo", "titulo"])
def test_evento_novo_exige_data_tipo_e_titulo(ambiente, falta):
    _, cliente = ambiente()
    assert cliente().post(f"{URL}/eventos", json={k: v for k, v in EV.items() if k != falta}).status_code == 422


@pytest.mark.parametrize("dia", ["9999-12-31", "0001-01-01", "x"])
def test_dia_fora_do_intervalo(ambiente, dia):
    _, cliente = ambiente()
    assert cliente().get(f"{URL}?dia={dia}").status_code == 422


def test_operacional_le_o_proprio_projeto_e_nao_grava(ambiente):
    fake, cliente = ambiente()
    _evento(fake)
    op = cliente("operacional")
    assert _itens(op.get(f"{URL}?dia=2026-12-09").json()) == {"2026-12-09": ["Review"]}
    assert op.get(f"/agenda/projetos/{PID}").status_code == 403
    assert op.post(f"{URL}/eventos", json=EV).status_code == 403
    assert op.patch("/agenda/eventos/ev", json={"titulo": "x"}).status_code == 403
    assert op.delete("/agenda/eventos/ev").status_code == 403


def test_gerente_sem_vinculo_nao_le_nem_grava(ambiente, vinculos_gerente):
    fake, cliente = ambiente()
    vinculos_gerente["pessoa-teste"] = {TECH}
    _evento(fake, project_id="proj-pta")
    antes = [dict(e) for e in fake.tables["produto_eventos"]]
    c = cliente()
    assert c.get(URL).status_code == 200
    assert c.get("/agenda/projetos/proj-pta").status_code == 403
    assert c.post("/agenda/projetos/proj-pta/eventos", json=EV).status_code == 403
    assert c.patch("/agenda/eventos/ev", json={"titulo": "x"}).status_code == 403
    assert c.delete("/agenda/eventos/ev").status_code == 403
    assert fake.tables["produto_eventos"] == antes


def test_sem_a_v30_abre_vazia_e_gravar_responde_503(ambiente):
    _, cliente = ambiente(com_v30=False)
    c = cliente()
    r = c.get(URL)
    assert r.status_code == 200 and r.json()["ativo"] is False and len(r.json()["dias"]) == 5
    assert c.post(f"{URL}/eventos", json=EV).status_code == 503


def test_projeto_inexistente(ambiente):
    _, cliente = ambiente()
    assert cliente("owner").get("/agenda/projetos/nada").status_code == 404
