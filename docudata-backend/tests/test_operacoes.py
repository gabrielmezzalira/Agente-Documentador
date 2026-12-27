"""Aba Operações e troca de cargo (migração v40)."""
import pytest

from tests.fake_banco import Banco, cliente, ligar

SQUAD = {"id": "o1", "project_id": "tech", "email": "Squad@citi.org.br", "ativo": True}


def _banco(ausentes=()):
    return Banco({
        "pessoa": [
            {"id": "ops", "nome": "Olívia", "email": "olivia@citi.org.br", "cargo": "operacoes"},
            {"id": "livre", "nome": "Lia", "email": "lia@citi.org.br", "cargo": "operacional"},
            {"id": "squad", "nome": "Saulo", "email": "squad@citi.org.br", "cargo": "operacional"},
            {"id": "ger", "nome": "Gil", "email": "gil@citi.org.br", "cargo": "gerente"},
        ],
        "projects": [
            {"id": "tech", "name": "Alfa", "subarea": "dados", "is_delivered": False},
            {"id": "velho", "name": "Zeta", "subarea": "dev", "is_delivered": True},
            {"id": "pta", "name": "Segredo", "subarea": "pta", "is_delivered": False},
        ],
        "operacionais": [SQUAD, {**SQUAD, "id": "o2", "project_id": "pta"}],
        "operacoes_projetos": [{"pessoa_id": "ops", "project_id": "velho"}],
    }, ausentes=ausentes)


def _cargo(banco, pessoa_id):
    return next(p for p in banco.tabelas["pessoa"] if p["id"] == pessoa_id)["cargo"]


def _liberados(banco, pessoa_id="ops"):
    return sorted(v["project_id"] for v in banco.tabelas["operacoes_projetos"] if v["pessoa_id"] == pessoa_id)


ROTAS = [("GET", "/operacoes", None), ("GET", "/operacoes/candidatos", None),
         ("POST", "/operacoes/pessoas", {"pessoa_id": "livre"}), ("DELETE", "/operacoes/pessoas/ops", None),
         ("PUT", "/operacoes/pessoas/ops/projetos", {"project_ids": []})]


@pytest.mark.parametrize("cargo", ["operacional", "gerente", "lider", "cto", "operacoes"])
def test_so_coo_e_owner(monkeypatch, cargo):
    banco = ligar(monkeypatch, _banco())
    for metodo, url, corpo in ROTAS:
        assert cliente(cargo).request(metodo, url, json=corpo).status_code == 403, (metodo, url)
    assert banco.escritas == []


@pytest.mark.parametrize("cargo", ["coo", "owner"])
def test_listagem_e_candidatos(monkeypatch, cargo):
    ligar(monkeypatch, _banco())
    corpo = cliente(cargo).get("/operacoes").json()
    assert corpo["projetos"] == [{"id": "tech", "nome": "Alfa", "subarea": "dados"}]
    assert corpo["pessoas"] == [{"id": "ops", "nome": "Olívia", "email": "olivia@citi.org.br",
                                 "projetos": [{"id": "velho", "nome": "Zeta", "subarea": "dev", "entregue": True}]}]
    candidatos = cliente(cargo).get("/operacoes/candidatos").json()
    assert [(c["id"], c["projetos_ativos"]) for c in candidatos] == [("livre", []), ("squad", ["Alfa", "projeto do PTA"])]


def test_incluir(monkeypatch):
    banco = ligar(monkeypatch, _banco())
    tc = cliente("coo")
    assert tc.post("/operacoes/pessoas", json={"pessoa_id": "nao-existe"}).status_code == 404
    assert tc.post("/operacoes/pessoas", json={"pessoa_id": "ger"}).status_code == 409
    recusa = tc.post("/operacoes/pessoas", json={"pessoa_id": "squad"})
    assert recusa.status_code == 409
    assert "Alfa" in recusa.json()["detail"] and "Segredo" not in recusa.json()["detail"]
    resposta = tc.post("/operacoes/pessoas", json={"pessoa_id": "livre"})
    assert resposta.status_code == 201
    assert resposta.json() == {"id": "livre", "nome": "Lia", "email": "lia@citi.org.br", "projetos": []}
    assert _cargo(banco, "livre") == "operacoes"
    assert banco.tabelas["audit_log"][-1]["acao"] == "cargo -> operacoes"


def test_squad_de_projeto_entregue_nao_impede(monkeypatch):
    banco = _banco()
    banco.tabelas["operacionais"] = [{**SQUAD, "project_id": "velho"}]
    ligar(monkeypatch, banco)
    assert cliente("coo").post("/operacoes/pessoas", json={"pessoa_id": "squad"}).status_code == 201


def test_tirar_limpa_os_vinculos(monkeypatch):
    banco = ligar(monkeypatch, _banco())
    assert cliente("coo").delete("/operacoes/pessoas/livre").status_code == 409
    assert cliente("coo").delete("/operacoes/pessoas/nao-existe").status_code == 404
    assert cliente("coo").delete("/operacoes/pessoas/ops").status_code == 204
    assert _cargo(banco, "ops") == "operacional"
    assert _liberados(banco) == []


def test_liberar_projetos_substitui(monkeypatch):
    banco = ligar(monkeypatch, _banco())
    tc = cliente("coo")
    for ruim in (["pta"], ["nao-existe"]):
        assert tc.put("/operacoes/pessoas/ops/projetos", json={"project_ids": ruim}).status_code == 422
    assert tc.put("/operacoes/pessoas/livre/projetos", json={"project_ids": []}).status_code == 409
    resposta = tc.put("/operacoes/pessoas/ops/projetos", json={"project_ids": ["tech", "tech"]})
    assert [p["id"] for p in resposta.json()["projetos"]] == ["tech"]
    assert _liberados(banco) == ["tech"]
    assert tc.put("/operacoes/pessoas/ops/projetos", json={"project_ids": []}).status_code == 200
    assert _liberados(banco) == []


def test_sem_a_v40(monkeypatch):
    banco = ligar(monkeypatch, _banco(ausentes={"operacoes_projetos"}))
    for metodo, url, corpo in ROTAS:
        resposta = cliente("coo").request(metodo, url, json=corpo)
        assert resposta.status_code == 503 and "v40" in resposta.json()["detail"], (metodo, url)
    assert cliente("owner").patch("/pessoas/livre/cargo", json={"cargo": "operacoes"}).status_code == 503
    assert banco.escritas == []


def test_cargo_novo_recusado_pela_constraint_vira_503(monkeypatch):
    banco = _banco()

    class Recusa(Banco):
        def table(self, nome):
            query = super().table(nome)
            if nome == "pessoa":
                def execute(original=query.execute):
                    if query.op == "update":
                        raise Exception('violates check constraint "pessoa_cargo_check"')
                    return original()
                query.execute = execute
            return query

    ligar(monkeypatch, Recusa(banco.tabelas))
    resposta = cliente("owner").patch("/pessoas/livre/cargo", json={"cargo": "cto"})
    assert resposta.status_code == 503 and "v40" in resposta.json()["detail"]


def test_owner_troca_cargo_pela_tela_de_pessoas(monkeypatch):
    banco = ligar(monkeypatch, _banco())
    tc = cliente("owner")
    assert tc.patch("/pessoas/squad/cargo", json={"cargo": "operacoes"}).status_code == 409
    assert tc.patch("/pessoas/livre/cargo", json={"cargo": "operacoes"}).status_code == 200
    assert tc.patch("/pessoas/squad/cargo", json={"cargo": "coo"}).status_code == 200
    assert tc.patch("/pessoas/ops/cargo", json={"cargo": "operacional"}).status_code == 200
    assert _liberados(banco) == []
    assert cliente("coo").patch("/pessoas/livre/cargo", json={"cargo": "lider"}).status_code == 403
