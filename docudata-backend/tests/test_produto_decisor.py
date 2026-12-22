"""Decisor separado dos pontos focais (v31), com e sem a migração aplicada."""
import pytest
from fastapi.testclient import TestClient

from main import app
from tests.test_produto_visao import PID, FakeSemV30, _tabelas


class _SemDecisor:
    """Envolve uma query e falha como o PostgREST quando a coluna decisor não existe."""
    def __init__(self, q, nome):
        self._q, self._nome = q, nome

    def __getattr__(self, a):
        alvo = getattr(self._q, a)
        if a == "select":
            def select(campos="*", *args, **kw):
                if "decisor" in campos:
                    raise RuntimeError("{'code': '42703', 'message': 'column produto_projetos.decisor does not exist'}")
                return alvo(campos, *args, **kw)
            return select
        if a in ("upsert", "insert", "update"):
            def escrever(linha, *args, **kw):
                if "decisor" in linha:
                    raise RuntimeError("{'code': 'PGRST204', 'message': \"Could not find the 'decisor' column of 'produto_projetos' in the schema cache\"}")
                return alvo(linha, *args, **kw)
            return escrever
        return alvo


class FakeSemV31(FakeSemV30):
    def table(self, name):
        t = super().table(name)
        return _SemDecisor(t, name) if name == "produto_projetos" else t


def _cliente(monkeypatch, autenticar, fake):
    for alvo in ("routers.produto.get_client", "services.auth.get_client"):
        monkeypatch.setattr(alvo, lambda: fake, raising=False)
    return autenticar(TestClient(app), "gerente")


def test_decisor_grava_e_aparece_separado(monkeypatch, autenticar):
    c = _cliente(monkeypatch, autenticar, FakeSemV30(_tabelas()))
    r = c.patch(f"/produto/projetos/{PID}", json={"decisor": "  Uilson ", "pontos_focais": "Lucas, Maria"})
    assert r.status_code == 200, r.text
    p = c.get(f"/produto/projetos/{PID}").json()["projeto"]
    assert (p["decisor"], p["pontos_focais"], p["decisor_ativo"]) == ("Uilson", "Lucas, Maria", True)


def test_sem_v31_a_tela_abre_e_salvar_decisor_avisa(monkeypatch, autenticar):
    c = _cliente(monkeypatch, autenticar, FakeSemV31(_tabelas()))
    v = c.get(f"/produto/projetos/{PID}")
    assert v.status_code == 200 and v.json()["ativo"] is True
    assert v.json()["projeto"]["decisor"] is None and v.json()["projeto"]["decisor_ativo"] is False
    r = c.patch(f"/produto/projetos/{PID}", json={"decisor": "Uilson"})
    assert r.status_code == 503 and "v31" in r.json()["detail"]
    # os outros campos seguem salvando
    assert c.patch(f"/produto/projetos/{PID}", json={"pontos_focais": "Lucas"}).status_code == 200
