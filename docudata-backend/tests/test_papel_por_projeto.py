"""Papel por projeto: gerente que é só operacional (ex.: candidato do PTA) em um projeto não age como gerente nele."""
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from main import app

PID, OUTRO = "proj-1", "proj-2"


class Fake:
    def __init__(self):
        self.t = {
            "pessoa": [{"id": "pessoa-teste", "nome": "Eu", "email": "pessoa@citi.org.br", "cargo": "gerente"}],
            "projects": [{"id": PID, "name": "A"}, {"id": OUTRO, "name": "B"}],
            "operacionais": [
                {"id": "o-in", "project_id": PID, "nome": "Ana"},
                {"id": "o-out", "project_id": OUTRO, "nome": "Bia", "email": "pessoa@citi.org.br", "ativo": True},
            ],
            "sprints": [
                {"id": "s-in", "project_id": PID, "numero": 1},
                {"id": "s-out", "project_id": OUTRO, "numero": 1},
            ],
            "avaliacoes_gerente": [
                {"id": "a-in", "sprint_id": "s-in", "operacional_id": "o-in", "gerente_id": "pessoa-teste", "criado_em": "2026-01-01T00:00:00+00:00", **{f"resposta_{i}": 3 for i in range(1, 8)}},
                {"id": "a-out", "sprint_id": "s-out", "operacional_id": "o-out", "gerente_id": "pessoa-teste", "criado_em": "2026-01-01T00:00:00+00:00", **{f"resposta_{i}": 3 for i in range(1, 8)}},
            ],
        }
        self.writes = []

    def table(self, name):
        return Q(self, name)


class Q:
    def __init__(self, db, name):
        self.db, self.name, self.f, self.op, self.payload = db, name, [], "select", None

    def __getattr__(self, _nome):
        return lambda *a, **k: self

    def eq(self, c, v): self.f.append((c, lambda x: x == v)); return self
    def in_(self, c, vs): self.f.append((c, lambda x: x in vs)); return self
    def insert(self, p): self.op, self.payload = "insert", p; return self
    def update(self, p): self.op, self.payload = "update", p; return self
    def delete(self): self.op = "delete"; return self

    def execute(self):
        rows = self.db.t.setdefault(self.name, [])
        match = [r for r in rows if all(fn(r.get(c)) for c, fn in self.f)]
        r = MagicMock()
        if self.op != "select":
            self.db.writes.append((self.name, self.op))
        r.data = match if self.op != "insert" else [{"id": "novo", **self.payload}]
        return r


@pytest.fixture
def api(monkeypatch, autenticar, vinculos_gerente):
    fake = Fake()
    for mod in ("routers.avaliacoes", "routers.sprints", "services.auth", "routers.pontuacao"):
        monkeypatch.setattr(f"{mod}.get_client", lambda: fake)
    monkeypatch.setattr("services.acesso.get_client", lambda: fake, raising=False)
    vinculos_gerente["pessoa-teste"] = {PID}  # gerente do PID; só equipe (operacional) no OUTRO
    c = TestClient(app, raise_server_exceptions=False)
    autenticar(c, "gerente")
    c.fake = fake
    return c


def test_projeto_que_e_so_operacional_nao_abre_telas_de_gestao(api):
    assert api.get("/avaliacoes/s-out/pendencias").status_code == 403
    assert api.get("/avaliacoes/s-out/elegiveis").status_code == 403
    assert api.post("/avaliacoes/s-out/confirmar").status_code == 403
    assert api.get(f"/projects/{OUTRO}/spi").status_code == 403
    assert api.fake.writes == []


def test_projeto_que_gerencia_continua_igual(api):
    assert api.get("/avaliacoes/s-in/pendencias").status_code != 403
    assert api.get("/avaliacoes/s-in/elegiveis").status_code != 403


def test_papel_no_projeto_nao_apaga_nada(api, vinculos_gerente):
    from services.acesso import papel_no_projeto, projetos_visiveis
    pessoa = {"id": "pessoa-teste", "email": "pessoa@citi.org.br", "cargo": "gerente"}
    assert papel_no_projeto(api.fake, pessoa, PID) == "gerente"
    assert papel_no_projeto(api.fake, pessoa, OUTRO) == "operacional"
    # continua enxergando os dois projetos
    assert projetos_visiveis(api.fake, pessoa) == {PID, OUTRO}
    assert api.fake.writes == []


def test_lider_nao_muda(api, autenticar):
    autenticar(api, "lider")
    assert api.get("/avaliacoes/s-out/pendencias").status_code != 403


def test_marcar_entregue_e_trocar_gerente_email_exigem_gestao(api, autenticar, monkeypatch):
    monkeypatch.setattr("routers.projects.get_client", lambda: api.fake)
    # gerente que é só da equipe no OUTRO
    assert api.patch(f"/projects/{OUTRO}/delivered").status_code == 403
    assert api.patch(f"/projects/{OUTRO}/gerente-email", json={"gerente_email": None}).status_code == 403
    assert api.patch(f"/projects/{OUTRO}/descricao", json={"description": "x"}).status_code == 403
    # operacional comum, vinculado ao projeto
    autenticar(api, "operacional")
    api.fake.t["operacionais"].append({"id": "o-me", "project_id": PID, "nome": "Eu", "email": "pessoa@citi.org.br", "ativo": True})
    assert api.patch(f"/projects/{PID}/delivered").status_code == 403
    assert api.patch(f"/projects/{PID}/gerente-email", json={"gerente_email": None}).status_code == 403
    assert api.patch(f"/projects/{PID}/descricao", json={"description": "x"}).status_code == 403
    assert api.fake.writes == []
