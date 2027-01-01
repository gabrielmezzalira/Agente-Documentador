"""Troca de cargo e entrada em Operações (migração v40), só pela tela de Pessoas."""
import pytest

from tests.fake_banco import Banco, cliente, ligar

SQUAD = {"id": "o1", "project_id": "tech", "email": "Squad@citi.org.br", "ativo": True}


def _banco():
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
    })


def _cargo(banco, pessoa_id):
    return next(p for p in banco.tabelas["pessoa"] if p["id"] == pessoa_id)["cargo"]


def test_a_aba_operacoes_saiu(monkeypatch):
    banco = ligar(monkeypatch, _banco())
    for cargo in ("coo", "owner"):
        assert cliente(cargo).get("/operacoes").status_code == 404
        assert cliente(cargo).post("/operacoes/pessoas", json={"pessoa_id": "livre"}).status_code in (403, 404)
    assert banco.escritas == []


def test_squad_de_projeto_entregue_nao_impede(monkeypatch):
    banco = _banco()
    banco.tabelas["operacionais"] = [{**SQUAD, "project_id": "velho"}]
    ligar(monkeypatch, banco)
    assert cliente("owner").patch("/pessoas/squad/cargo", json={"cargo": "operacoes"}).status_code == 200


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
    recusa = tc.patch("/pessoas/squad/cargo", json={"cargo": "operacoes"})
    assert recusa.status_code == 409 and "Alfa" in recusa.json()["detail"]
    assert tc.patch("/pessoas/livre/cargo", json={"cargo": "operacoes"}).status_code == 200
    assert tc.patch("/pessoas/squad/cargo", json={"cargo": "coo"}).status_code == 200
    assert tc.patch("/pessoas/ops/cargo", json={"cargo": "operacional"}).status_code == 200
    assert (_cargo(banco, "livre"), _cargo(banco, "ops")) == ("operacoes", "operacional")
    assert cliente("coo").patch("/pessoas/livre/cargo", json={"cargo": "lider"}).status_code == 403
