"""Criação de projeto com gerente e squad escolhidos pela busca (2026-12-21)."""
import pytest
from fastapi.testclient import TestClient

from main import app
from tests.fake_supabase import FakeClient


@pytest.fixture
def ambiente(monkeypatch, autenticar):
    fake = FakeClient({
        "pessoa": [
            {"id": "pessoa-teste", "nome": "Bia", "email": "pessoa@citi.org.br", "cargo": "owner"},
            {"id": "ger-1", "nome": "Ludmilla", "email": "ludmilla@citi.org.br", "cargo": "gerente"},
            {"id": "op-conta", "nome": "Matheus Agra", "email": "matheus@citi.org.br", "cargo": "operacional"},
        ],
        "projects": [{"id": "outro", "name": "Outro", "subarea": "dev"}],
        "operacionais": [{"id": "o1", "project_id": "outro", "nome": "Vivian Azevedo", "email": "vivian@citi.org.br", "papel": "Analista de produto", "ativo": True}],
        "projeto_gerentes": [],
    }, defaults={"projects": {"created_at": "2026-12-21T10:00:00Z"}})
    for alvo in ("routers.projects.get_client", "routers.operacionais.get_client", "services.auth.get_client"):
        monkeypatch.setattr(alvo, lambda: fake, raising=False)
    monkeypatch.setattr("routers.projects.vincular_gerente",
                        lambda c, pid, pes, por: fake.tables["projeto_gerentes"].append({"project_id": pid, "pessoa_id": pes}))
    return fake, (lambda cargo="owner": autenticar(TestClient(app), cargo))


def test_candidatos_para_projeto_novo(ambiente):
    _, cliente = ambiente
    r = cliente().get("/operacionais/candidatos-novo-projeto")
    assert r.status_code == 200, r.text
    corpo = r.json()
    assert [g["nome"] for g in corpo["gerentes"]] == ["Bia", "Ludmilla"]
    nomes = {o["nome"]: o for o in corpo["operacionais"]}
    assert nomes["Vivian Azevedo"]["papel"] == "Analista de produto"   # cadastro de outro projeto
    assert "Matheus Agra" in nomes                                    # conta de operacional sem projeto
    assert cliente("operacional").get("/operacionais/candidatos-novo-projeto").status_code == 403


def test_cria_com_gerente_e_squad_de_uma_vez(ambiente):
    fake, cliente = ambiente
    r = cliente().post("/projects", json={
        "name": "Discovery X", "client": "X", "subarea": "dev", "gerente_pessoa_id": "ger-1",
        "operacionais": [
            {"nome": "Vivian Azevedo", "email": "Vivian@citi.org.br", "papel": "Analista de produto"},
            {"nome": "Matheus Agra", "email": "matheus@citi.org.br"},
            {"nome": "Vivian Azevedo", "email": "vivian@citi.org.br"},
        ],
    })
    assert r.status_code == 201, r.text
    pid = r.json()["id"]
    assert r.json()["squad"] == "Vivian Azevedo, Matheus Agra"
    equipe = [o for o in fake.tables["operacionais"] if o["project_id"] == pid]
    assert sorted((o["nome"], o["email"]) for o in equipe) == [("Matheus Agra", "matheus@citi.org.br"), ("Vivian Azevedo", "vivian@citi.org.br")]
    assert all(set(o) >= {"nome", "email", "papel", "github_login", "github_email"} for o in equipe)
    assert [g["pessoa_id"] for g in fake.tables["projeto_gerentes"]] == ["ger-1"]


def test_gerente_precisa_ter_conta_de_gestao(ambiente):
    fake, cliente = ambiente
    r = cliente().post("/projects", json={"name": "Y", "client": "Y", "subarea": "dev", "gerente_pessoa_id": "op-conta"})
    assert r.status_code == 422
    assert [p for p in fake.tables["projects"] if p.get("name") == "Y"] == []   # nada gravado


def test_sem_escolha_segue_como_antes(ambiente):
    fake, cliente = ambiente
    r = cliente().post("/projects", json={"name": "Z", "client": "Z", "subarea": "dados", "squad": "texto antigo"})
    assert r.status_code == 201 and r.json()["squad"] == "texto antigo"
    assert fake.tables["projeto_gerentes"][-1]["pessoa_id"] == "pessoa-teste"
