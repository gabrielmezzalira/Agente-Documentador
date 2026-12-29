"""Entrar e criar conta pelo Google: quem entra, quem é barrado e como o cadastro usa o e-mail."""
import httpx
import pytest
from fastapi.testclient import TestClient

from main import app
from services import google_agenda as google
from services import google_login
from tests.fake_google import id_token
from tests.fake_supabase import FakeClient

ANA = {"id": "p-ana", "nome": "Ana", "email": "Ana@citi.org.br", "cargo": "gerente", "senha_hash": "x"}
CONTA = {"senha": "senha123", "github_login": "bia-dev", "github_email": "bia@users.noreply.github.com"}


@pytest.fixture
def amb(monkeypatch):
    monkeypatch.setenv("GOOGLE_CALENDAR_CLIENT_ID", "cid")
    monkeypatch.setenv("GOOGLE_CALENDAR_CLIENT_SECRET", "segredo")
    monkeypatch.setenv("FRONTEND_URL", "http://front.test")
    import routers.auth as rota
    banco = FakeClient({"pessoa": [dict(ANA)], "projects": [{"id": "p1", "name": "Tech"}], "operacionais": [
        {"id": "op-bia", "nome": "Bia Op", "email": "Bia@citi.org.br", "project_id": "p1", "ativo": True},
        {"id": "op-caio", "nome": "Caio", "email": "caio@citi.org.br", "project_id": "p1", "ativo": True},
        {"id": "op-livre", "nome": "Livre", "email": None, "project_id": "p1", "ativo": True}]})
    monkeypatch.setattr(rota, "get_client", lambda: banco)

    class Amb:
        tabelas = banco.tables

        @staticmethod
        def conta(**dados):
            monkeypatch.setattr(google.httpx, "post", lambda url, **k: httpx.Response(200, json={"id_token": id_token(**dados)}))
    Amb.conta()
    return Amb


def _navegador():
    return TestClient(app, follow_redirects=False, base_url="https://testserver")


def _pedir(c, voltar="/perfil"):
    r = c.get("/auth/google/entrar", params={"voltar": voltar})
    assert r.status_code == 303
    return httpx.URL(r.headers["location"]).params


def _entrar(c, voltar="/perfil"):
    r = c.get("/auth/google/callback", params={"state": _pedir(c, voltar)["state"], "code": "x"})
    assert r.status_code == 303
    return r.headers["location"].removeprefix("http://front.test")


def test_pede_so_a_identidade_e_deixa_escolher_a_conta(amb):
    p = _pedir(_navegador())
    assert (p["scope"], p["prompt"], p["hd"]) == ("openid email profile", "select_account", "citi.org.br")
    assert p["redirect_uri"] == "http://front.test/api/auth/google/callback" and "access_type" not in p


def test_quem_ja_tem_conta_entra_sem_diferenciar_maiusculas(amb):
    amb.conta(email="ana@citi.org.br")
    c = _navegador()
    assert _entrar(c) == "/perfil"
    assert c.get("/auth/me").json() == {"nome": "Ana", "email": "Ana@citi.org.br", "cargo": "gerente"}
    assert len(amb.tabelas["pessoa"]) == 1


@pytest.mark.parametrize("dados, resultado", [
    ({"email": "ana@gmail.com", "hd": None}, "outra_conta"),
    ({"email": "ana@citi.org.br", "hd": None}, "outra_conta"),  # conta pessoal criada com o e-mail do CITi
    ({"email": "ana@citi.org.br", "hd": "mal.com"}, "outra_conta"),
    ({"email": "ana@citi.org.br", "email_verified": False}, "erro"),
    ({"email": "ana@citi.org.br", "aud": "outro-app"}, "erro"),
    ({"email": "ana@citi.org.br", "iss": "https://mal.com"}, "erro"),
    ({"email": "ana@citi.org.br", "exp": 1}, "erro"),
])
def test_identidade_que_nao_vale_nao_entra(amb, dados, resultado):
    amb.conta(**dados)
    c = _navegador()
    assert _entrar(c) == f"/login?google={resultado}"
    assert c.get("/auth/me").status_code == 401 and google_login.COOKIE_CADASTRO not in c.cookies


def test_pedido_so_vale_no_navegador_que_o_abriu(amb):
    amb.conta(email="ana@citi.org.br")
    estado, vitima = _pedir(_navegador())["state"], _navegador()
    volta = lambda c, **p: c.get("/auth/google/callback", params=p).headers["location"]  # noqa: E731
    assert volta(vitima, state=estado, code="x").endswith("/login?google=invalido")
    _pedir(vitima)
    assert volta(vitima, state=estado, code="x").endswith("/login?google=invalido")
    assert volta(vitima, state="mexido", code="x").endswith("/login?google=invalido")
    assert volta(vitima, state=_pedir(vitima)["state"], error="access_denied").endswith("/login?google=cancelado")
    assert vitima.get("/auth/me").status_code == 401


@pytest.mark.parametrize("voltar", ["https://mal.com", "//mal.com", "/\\mal.com"])
def test_entrar_nao_leva_para_fora(amb, voltar):
    amb.conta(email="ana@citi.org.br")
    assert _entrar(_navegador(), voltar) == "/"


def test_sem_credenciais_avisa_e_nao_cria_conta(amb, monkeypatch):
    monkeypatch.delenv("GOOGLE_CALENDAR_CLIENT_ID")
    r = _navegador().get("/auth/google/entrar")
    assert r.headers["location"] == "http://front.test/login?google=indisponivel"


def test_cookie_de_sessao_nao_vai_em_pedido_de_outro_site(amb):
    amb.conta(email="ana@citi.org.br")
    c = _navegador()
    r = c.get("/auth/google/callback", params={"state": _pedir(c)["state"], "code": "x"})
    sessao = next(v for v in r.headers.get_list("set-cookie") if v.startswith("docudata_session="))
    assert all(x in sessao.lower() for x in ("httponly", "secure", "samesite=lax"))


# ------------------------------------------------------------------ cadastro

def test_sem_google_cadastra_com_email_e_senha(amb, monkeypatch):
    """Candidato do PTA não tem conta do CITi. Vale também com o Google fora do ar ou sem credenciais."""
    monkeypatch.delenv("GOOGLE_CALENDAR_CLIENT_ID")
    monkeypatch.delenv("DOCUDATA_SECRETS_KEY", raising=False)
    c = _navegador()
    assert {o["nome"] for o in c.get("/auth/operacionais-sem-conta").json()} >= {"Livre"}
    r = c.post("/auth/signup/novo", json={"nome": "Cândida", "email": " candida@gmail.com ", **CONTA})
    assert (r.status_code, r.json()) == (201, {"nome": "Cândida", "cargo": "operacional"})
    assert amb.tabelas["pessoa"][-1]["email"] == "candida@gmail.com"
    assert c.get("/auth/me").json()["email"] == "candida@gmail.com"


def test_sem_google_assume_operacional_so_com_o_email_dele(amb):
    c = _navegador()
    assumir = lambda op, email: c.post("/auth/signup/claim", json={"operacional_id": op, "email": email, **CONTA}).status_code  # noqa: E731
    assert assumir("op-caio", "outra@gmail.com") == 403
    assert assumir("op-caio", "caio@citi.org.br") == 201
    assert assumir("op-livre", "livre@gmail.com") == 201
    assert next(o for o in amb.tabelas["operacionais"] if o["id"] == "op-livre")["email"] == "livre@gmail.com"


@pytest.mark.parametrize("email, codigo", [(None, 422), ("", 422), ("sem-arroba", 422), ("ANA@citi.org.br", 409)])
def test_email_digitado_invalido_ou_ja_usado(amb, email, codigo):
    r = _navegador().post("/auth/signup/novo", json={"nome": "X", "email": email, **CONTA})
    assert r.status_code == codigo and len(amb.tabelas["pessoa"]) == 1


def test_selo_forjado_nao_vale_como_confirmacao(amb):
    c = _navegador()
    c.cookies.set(google_login.COOKIE_CADASTRO, google_login._fechar({"uso": "entrar", "email": "caio@citi.org.br"}))
    assert c.get("/auth/google/cadastro").status_code == 403
    assert c.post("/auth/signup/novo", json={"nome": "X", **CONTA}).status_code == 422


def test_cadastro_usa_o_email_confirmado_e_ignora_o_enviado(amb):
    amb.conta(email="bia@citi.org.br", name="Bia")
    c = _navegador()
    assert _entrar(c) == "/cadastro"
    assert c.get("/auth/google/cadastro").json() == {"email": "bia@citi.org.br", "nome": "Bia"}
    r = c.post("/auth/signup/novo", json={"nome": "Bia", "email": "caio@citi.org.br", **CONTA})
    assert r.status_code == 201
    nova = amb.tabelas["pessoa"][-1]
    assert (nova["email"], nova["cargo"]) == ("bia@citi.org.br", "operacional")
    assert c.get("/auth/me").status_code == 200 and google_login.COOKIE_CADASTRO not in c.cookies


def test_assumir_operacional_exige_o_email_dele(amb):
    amb.conta(email="bia@citi.org.br")
    c = _navegador()
    _entrar(c)
    assert {o["nome"] for o in c.get("/auth/operacionais-sem-conta").json()} >= {"Bia Op", "Livre"}
    assumir = lambda op: c.post("/auth/signup/claim", json={"operacional_id": op, **CONTA})  # noqa: E731
    assert assumir("op-caio").status_code == 403
    r = assumir("op-bia")
    assert (r.status_code, r.json()) == (201, {"nome": "Bia Op", "cargo": "operacional"})


def test_operacional_sem_email_recebe_o_confirmado(amb):
    amb.conta(email="nova@citi.org.br")
    c = _navegador()
    _entrar(c)
    assert c.post("/auth/signup/claim", json={"operacional_id": "op-livre", **CONTA}).status_code == 201
    assert next(o for o in amb.tabelas["operacionais"] if o["id"] == "op-livre")["email"] == "nova@citi.org.br"


def test_nao_duplica_conta_com_outra_grafia(amb):
    c = _navegador()
    c.cookies.set(google_login.COOKIE_CADASTRO, google_login.selo_de_cadastro("ana@citi.org.br", "Ana"))
    assert c.post("/auth/signup/novo", json={"nome": "Ana", **CONTA}).status_code == 409
    assert len(amb.tabelas["pessoa"]) == 1
