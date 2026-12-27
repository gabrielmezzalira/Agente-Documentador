"""Aba Agenda: espelho do Google Calendar da equipe, com as regras de quem vê e quem mexe."""
import httpx
import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from main import app
from services import google_agenda as google
from services.google_agenda import ConexaoExpirada, ErroGoogle
from tests.fake_google import FakeGoogle
from tests.test_produto_visao import PID, TECH, FakeSemV30, _tabelas

EU, ANA, BIA = "pessoa@citi.org.br", "ana@citi.org.br", "bia@citi.org.br"
URL = f"/agenda/projetos/{TECH}"
EV = "/agenda/eventos"
MINHA = "/agenda/minha"
SEMANA = "?de=2026-12-28&ate=2027-01-03"
NOVO = {"titulo": "Review", "inicio": "2026-12-30T14:30", "fim": "2026-12-30T15:00"}


def _g(dia, h1="10:00", h2="11:00"):
    return {"start": {"dateTime": f"{dia}T{h1}:00-03:00"}, "end": {"dateTime": f"{dia}T{h2}:00-03:00"}}


class FakeSemV34(FakeSemV30):
    def table(self, name):
        if name == google.TABELA and name not in self.tables:
            raise RuntimeError(f"PGRST205 Could not find the table 'public.{name}' in the schema cache")
        return super().table(name)


@pytest.fixture
def amb(monkeypatch, autenticar):
    """Eu e a Ana conectadas; a Bia tem conta e não conectou; o Caio não tem e-mail."""
    monkeypatch.setenv("GOOGLE_CALENDAR_CLIENT_ID", "cid")
    monkeypatch.setenv("GOOGLE_CALENDAR_CLIENT_SECRET", "segredo")
    monkeypatch.setenv("FRONTEND_URL", "http://front.test")
    fake, g = FakeSemV34(_tabelas()), FakeGoogle()
    fake.tables["pessoa"] += [{"id": "p-ana", "nome": "Ana", "email": ANA}, {"id": "p-bia", "nome": "Bia", "email": BIA}]
    fake.tables["operacionais"] += [
        {"id": f"op-{n}", "project_id": TECH, "nome": n, "email": e, "ativo": True}
        for n, e in [("Eu", EU), ("Ana", "Ana@citi.org.br"), ("Bia", BIA), ("Caio", None)]
    ] + [{"id": "op-saiu", "project_id": TECH, "nome": "Saiu", "email": "saiu@citi.org.br", "ativo": False}]
    fake.tables["projeto_gerentes"] = []
    fake.tables[google.TABELA] = [
        {"pessoa_id": p, "google_email": e, "token_cifrado": f"t-{p}", "expirada_em": None, "agenda_liberada_em": "2026-12-01T00:00:00Z"}
        for p, e in [("pessoa-teste", EU), ("p-ana", ANA)]
    ]
    for mod in ("routers.agenda", "services.auth"):
        monkeypatch.setattr(f"{mod}.get_client", lambda: fake)
    monkeypatch.setattr(google, "_chamar", g.chamar)

    class Amb:
        banco, agenda = fake, g

        @staticmethod
        def cliente(cargo="operacional"):
            return autenticar(TestClient(app, follow_redirects=False), cargo)
    return Amb


def _ver(c, periodo=SEMANA):
    r = c.get(URL + periodo)
    assert r.status_code == 200, r.text
    return r.json()


def _um(c, periodo=SEMANA):
    eventos = _ver(c, periodo)["eventos"]
    assert len(eventos) == 1, eventos
    return eventos[0]


# ------------------------------------------------------------------ marcar

def test_compromisso_do_projeto_convida_a_equipe_e_aparece_uma_vez(amb):
    c = amb.cliente()
    r = c.post(f"{URL}/eventos", json={**NOVO, "meet": True, "descricao": "Pauta"})
    assert r.status_code == 201
    email, metodo, _, params, corpo = amb.agenda.chamadas[-1]
    assert (email, metodo, params["sendUpdates"]) == (EU, "POST", "all")
    assert [a["email"] for a in corpo["attendees"]] == [EU, ANA, BIA]  # quem saiu da equipe não é convidado
    assert corpo["start"] == {"dateTime": "2026-12-30T14:30:00", "timeZone": "America/Sao_Paulo"}
    e = _um(c)
    assert (e["titulo"], e["inicio"], e["fim"], e["projeto"], e["pode_editar"]) == ("Review", "2026-12-30T14:30", "2026-12-30T15:00", TECH, True)
    assert sorted(e["membros"]) == ["p-ana", "pessoa-teste"] and e["meet"] and e["descricao"] == "Pauta"


def test_compromisso_pessoal_nao_convida_ninguem(amb):
    c = amb.cliente()
    assert c.post(EV, json=NOVO).status_code == 201
    assert not {"attendees", "extendedProperties"} & set(amb.agenda.chamadas[-1][4])
    assert (_um(c)["projeto"], _um(c)["membros"]) == (None, ["pessoa-teste"])


def test_convite_vai_para_a_conta_conectada(amb):
    amb.banco.tables[google.TABELA][1]["google_email"] = "ana@gmail.com"
    amb.cliente().post(f"{URL}/eventos", json=NOVO)
    assert [a["email"] for a in amb.agenda.chamadas[-1][4]["attendees"]] == [EU, "ana@gmail.com", BIA]


@pytest.mark.parametrize("extra, regra", [
    ({"repeticao": "semanal"}, "RRULE:FREQ=WEEKLY"),
    ({"repeticao": "dias_uteis", "repetir_ate": "2027-01-08"}, "RRULE:FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR;UNTIL=20270109T025959Z"),
    ({"repeticao": "quinzenal", "dia_inteiro": True, "repetir_ate": "2027-02-01"}, "RRULE:FREQ=WEEKLY;INTERVAL=2;UNTIL=20270201"),
])
def test_repeticao(amb, extra, regra):
    assert amb.cliente().post(f"{URL}/eventos", json={**NOVO, **extra}).status_code == 201
    assert amb.agenda.chamadas[-1][4]["recurrence"] == [regra]


@pytest.mark.parametrize("troca", [
    {"titulo": "  "}, {"fim": "2026-12-30T14:30"}, {"inicio": "2026-12-30T14:30-05:00"}, {"fim": "2027-06-30T15:00"},
    {"repeticao": "semanal", "repetir_ate": "2026-12-01"}, {"repeticao": "anual"},
    {"repeticao": "dias_uteis", "inicio": "2027-01-02T10:00", "fim": "2027-01-02T11:00"}, {"inicio": "9999-12-31T10:00", "fim": "9999-12-31T11:00"},
])
def test_compromisso_invalido(amb, troca):
    assert amb.cliente().post(f"{URL}/eventos", json={**NOVO, **troca}).status_code == 422
    assert not amb.agenda.chamadas


def test_dia_inteiro_ida_e_volta(amb):
    c = amb.cliente()
    c.post(f"{URL}/eventos", json={**NOVO, "dia_inteiro": True, "inicio": "2026-12-30T00:00", "fim": "2026-12-31T00:00"})
    corpo = amb.agenda.chamadas[-1][4]
    assert (corpo["start"], corpo["end"]) == ({"date": "2026-12-30"}, {"date": "2027-01-01"})
    e = _um(c)
    assert (e["inicio"][:10], e["fim"][:10], e["dia_inteiro"]) == ("2026-12-30", "2026-12-31", True)


# ------------------------------------------------------------------ o que cada um vê

def test_do_colega_so_titulo_e_horario(amb):
    amb.agenda.por(ANA, summary="Dentista", description="Rua X", location="Clínica", conferenceData={"x": 1},
                   attendees=[{"email": ANA}, {"email": "medico@x.com"}], **_g("2026-12-29"))
    e = _um(amb.cliente())
    assert (e["titulo"], e["membros"], e["id"], e["pode_editar"]) == ("Dentista", ["p-ana"], None, False)
    assert [e[k] for k in ("descricao", "local", "meet", "link", "convidados")] == [None, None, None, None, []]


@pytest.mark.parametrize("visibilidade", ["private", "confidential"])
def test_particular_vira_ocupado_para_os_colegas(amb, visibilidade):
    amb.agenda.por(ANA, summary="Segredo", description="Segredo", visibility=visibilidade, **_g("2026-12-29"))
    r = amb.cliente().get(URL + SEMANA)
    assert "Segredo" not in r.text and r.json()["eventos"][0]["titulo"] == "Ocupado"


def test_particular_aparece_inteiro_para_quem_participa(amb):
    amb.agenda.por(ANA, summary="A dois", visibility="private", attendees=[{"email": ANA}, {"email": EU}], **_g("2026-12-29"))
    e = _um(amb.cliente())
    assert (e["titulo"], e["ocupado"], sorted(e["membros"])) == ("A dois", False, ["p-ana", "pessoa-teste"])


def test_recusado_e_cancelado_somem(amb):
    amb.agenda.por(ANA, attendees=[{"email": ANA, "responseStatus": "declined"}], **_g("2026-12-29"))
    amb.agenda.por(ANA, status="cancelled", **_g("2026-12-29"))
    assert _ver(amb.cliente())["eventos"] == []


def test_lider_fora_da_equipe_ve_a_equipe_e_nao_expoe_a_propria_agenda(amb, autenticar):
    amb.banco.tables["operacionais"] = [o for o in amb.banco.tables["operacionais"] if o["nome"] != "Eu"]
    amb.agenda.por(EU, summary="Pessoal do líder", **_g("2026-12-29"))
    amb.agenda.por(ANA, summary="Da Ana", **_g("2026-12-29"))
    c = amb.cliente("lider")
    v = _ver(c)
    assert [e["titulo"] for e in v["eventos"]] == ["Da Ana"] and not any(m["eu"] for m in v["membros"])
    c.post(f"{URL}/eventos", json=NOVO)
    assert "Review" in [e["titulo"] for e in _ver(c)["eventos"]]


def test_estados_dos_membros_e_falha_de_um_nao_derruba_os_outros(amb):
    amb.agenda.por(EU, summary="Meu", **_g("2026-12-29"))
    amb.agenda.falhas[ANA] = ErroGoogle(500)
    v = _ver(amb.cliente())
    assert {m["nome"]: (m["estado"], m["recebe_convite"]) for m in v["membros"]} == {
        "Ana": ("indisponivel", True), "Bia": ("sem_conexao", True), "Caio": ("sem_conexao", False), "Eu": ("conectado", True)}
    assert [e["titulo"] for e in v["eventos"]] == ["Meu"]
    assert "email" not in v["membros"][0]


def test_conexao_revogada_fica_marcada(amb):
    amb.agenda.falhas[EU] = ConexaoExpirada()
    c = amb.cliente()
    assert _ver(c)["conta"]["estado"] == "expirada"
    assert amb.banco.tables[google.TABELA][0]["expirada_em"]
    r = c.post(f"{URL}/eventos", json=NOVO)
    assert r.status_code == 409 and "Conecte" in r.json()["detail"]


def test_eventos_de_produto_aparecem_so_para_leitura(amb):
    amb.banco.tables["produto_eventos"].append({"id": "e9", "project_id": TECH, "data": "2026-12-29", "hora": "23:30:00",
                                                "tipo": "cliente", "titulo": "Entrevista", "detalhe": "Com a Maria"})
    e = _um(amb.cliente())
    assert (e["titulo"], e["inicio"], e["fim"], e["origem"], e["pode_editar"]) == ("Entrevista", "2026-12-29T23:30", "2026-12-29T23:59", "docudata", False)


# ------------------------------------------------------------------ editar e apagar

def test_editar_e_apagar_o_proprio(amb):
    c = amb.cliente()
    c.post(f"{URL}/eventos", json=NOVO)
    i = _um(c)["id"]
    assert c.patch(f"{EV}/{i}", json={"titulo": "Nova", "inicio": "2026-12-31T09:00", "fim": "2026-12-31T10:00", "dia_inteiro": False}).status_code == 200
    e = _um(c)
    assert (e["titulo"], e["inicio"], e["projeto"], len(e["membros"])) == ("Nova", "2026-12-31T09:00", TECH, 2)
    assert c.patch(f"{EV}/{i}", json={"meet": True}).status_code == 200 and _um(c)["meet"]
    assert c.patch(f"{EV}/{i}", json={"meet": False}).status_code == 200 and not _um(c)["meet"]
    assert c.delete(f"{EV}/{i}").status_code == 204
    assert _ver(c)["eventos"] == [] and c.delete(f"{EV}/{i}").status_code == 404


@pytest.mark.parametrize("cargo", ["operacional", "gerente", "owner"])
def test_ninguem_mexe_no_que_outro_criou(amb, cargo):
    ev = amb.agenda.por(ANA, attendees=[{"email": ANA}, {"email": EU}], **_g("2026-12-29"))
    so_dela = amb.agenda.por(ANA, **_g("2026-12-29"))
    c = amb.cliente(cargo)
    for i, status in ((ev["id"], 403), (so_dela["id"], 404)):
        assert c.patch(f"{EV}/{i}", json={"titulo": "x"}).status_code == status
        assert c.delete(f"{EV}/{i}").status_code == status
        assert c.post(f"{URL}/eventos/{i}/projeto").status_code == status
    assert not [x for x in amb.agenda.chamadas if x[1] != "GET"]


@pytest.mark.parametrize("corpo", [{"titulo": None}, {"inicio": "2026-12-30T10:00"}, {"titulo": " "},
                                   {"inicio": "2026-12-30T10:00", "fim": "2026-12-30T09:00", "dia_inteiro": False}, {"escopo": "seguintes"}])
def test_edicao_invalida(amb, corpo):
    assert amb.cliente().patch(f"{EV}/ev1", json=corpo).status_code == 422


def test_serie_mudar_uma_ou_todas(amb):
    c = amb.cliente()
    c.post(f"{URL}/eventos", json={**NOVO, "repeticao": "semanal", "repetir_ate": "2027-01-20"})
    mes = "?de=2026-12-28&ate=2027-01-31"
    ocorr = _ver(c, mes)["eventos"]
    assert [e["inicio"][:10] for e in ocorr] == ["2026-12-30", "2027-01-06", "2027-01-13", "2027-01-20"] and ocorr[0]["recorrente"]
    segunda = ocorr[1]["id"]
    # só esta
    assert c.patch(f"{EV}/{segunda}", json={"titulo": "Especial"}).status_code == 200
    assert [e["titulo"] for e in _ver(c, mes)["eventos"]] == ["Review", "Especial", "Review", "Review"]
    # todas: um dia e uma hora depois, a partir da terceira ocorrência
    terceira = ocorr[2]["id"]
    r = c.patch(f"{EV}/{terceira}", json={"inicio": "2027-01-14T15:30", "fim": "2027-01-14T16:30", "dia_inteiro": False, "escopo": "todas"})
    assert r.status_code == 200
    assert amb.agenda.eventos["ev1"]["start"]["dateTime"].startswith("2026-12-31T15:30")
    assert amb.agenda.eventos["ev1"]["end"]["dateTime"].startswith("2026-12-31T16:30")
    # apagar uma e depois todas
    primeira = _ver(c, mes)["eventos"][0]["id"]
    assert c.delete(f"{EV}/{primeira}").status_code == 204
    assert [e["inicio"][:10] for e in _ver(c, mes)["eventos"]] == ["2027-01-07", "2027-01-14", "2027-01-21"]
    resto = _ver(c, mes)["eventos"][0]["id"]
    assert c.delete(f"{EV}/{resto}?escopo=todas").status_code == 204
    assert _ver(c, mes)["eventos"] == []


def test_serie_de_dias_fixos_nao_muda_de_dia(amb):
    c = amb.cliente()
    c.post(f"{URL}/eventos", json={**NOVO, "repeticao": "dias_uteis", "repetir_ate": "2027-01-08"})
    i = _ver(c)["eventos"][0]["id"]
    novo = {"dia_inteiro": False, "escopo": "todas"}
    assert c.patch(f"{EV}/{i}", json={**novo, "inicio": "2026-12-31T14:30", "fim": "2026-12-31T15:00"}).status_code == 422
    r = c.patch(f"{EV}/{i}", json={**novo, "inicio": "2026-12-31T14:30", "fim": "2026-12-31T15:00"})
    assert "dias fixos" in r.json()["detail"]
    assert c.patch(f"{EV}/{i}", json={**novo, "inicio": "2026-12-30T16:00", "fim": "2026-12-30T17:00"}).status_code == 200


# ------------------------------------------------------------------ "é deste projeto"

def test_marcar_evento_do_google_convida_quem_falta_e_mantem_os_demais(amb):
    ev = amb.agenda.por(EU, summary="Daily", attendees=[{"email": "cliente@x.com", "responseStatus": "accepted"}, {"email": ANA}], **_g("2026-12-29"))
    c = amb.cliente()
    assert _um(c)["projeto"] is None
    assert c.post(f"{URL}/eventos/{ev['id']}/projeto").status_code == 200
    assert [(a["email"], a.get("responseStatus")) for a in amb.agenda.eventos[ev["id"]]["attendees"]] == [
        ("cliente@x.com", "accepted"), (ANA, "needsAction"), (EU, "accepted"), (BIA, None)]
    assert (_um(c)["projeto"], _um(c)["faltam_convites"]) == (TECH, 0)
    amb.banco.tables["operacionais"].append({"id": "op-d", "project_id": TECH, "nome": "Duda", "email": "duda@citi.org.br", "ativo": True})
    assert _um(c)["faltam_convites"] == 1


def test_evento_de_outro_projeto_nao_troca_de_dono(amb):
    ev = amb.agenda.por(EU, extendedProperties={"shared": {"docudata_projeto": "outro"}}, **_g("2026-12-29"))
    c = amb.cliente()
    assert _um(c)["projeto"] is None
    assert c.post(f"{URL}/eventos/{ev['id']}/projeto").status_code == 409


# ------------------------------------------------------------------ Meu backlog

def _minha(c, extra=""):
    r = c.get(MINHA + SEMANA + extra)
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture
def dois(amb):
    """Gerencio Discovery (Produto), com a Duda, e sou da equipe de Tech. Há um projeto entregue e um alheio."""
    t = amb.banco.tables
    t["projects"] += [{"id": "p-fim", "name": "Entregue", "subarea": "dados", "is_delivered": True},
                      {"id": "p-alheio", "name": "Alheio", "subarea": "dados"}]
    t["projeto_gerentes"] += [{"project_id": p, "pessoa_id": "pessoa-teste"} for p in (PID, "p-fim")]
    t["operacionais"] = [o for o in t["operacionais"] if o["project_id"] == TECH] + [
        {"id": f"op-{n}", "project_id": p, "nome": n, "email": f"{n.lower()}@citi.org.br", "ativo": True}
        for n, p in [("Duda", PID), ("Zeca", "p-alheio"), ("Fabi", "p-fim")]]
    for n in ("duda", "zeca", "fabi"):
        t["pessoa"].append({"id": f"p-{n}", "nome": n.title(), "email": f"{n}@citi.org.br"})
        t[google.TABELA].append({"pessoa_id": f"p-{n}", "google_email": f"{n}@citi.org.br", "token_cifrado": "t", "expirada_em": None, "agenda_liberada_em": "2026-12-01T00:00:00Z"})
        amb.agenda.por(f"{n}@citi.org.br", summary=f"De {n}", **_g("2026-12-29"))
    t["produto_eventos"].append({"id": "e9", "project_id": PID, "data": "2026-12-29", "hora": None, "tipo": "cliente", "titulo": "Entrevista", "detalhe": None})
    amb.agenda.por(ANA, summary="Da Ana", **_g("2026-12-29"))
    amb.agenda.por(EU, summary="Meu", **_g("2026-12-29"))
    return amb


def test_minha_agenda_junta_os_meus_projetos_e_so_le_os_colegas_quando_pedido(dois):
    c = dois.cliente("gerente")
    v = _minha(c)
    assert {x[0] for x in dois.agenda.chamadas} == {EU}
    assert sorted(e["titulo"] for e in v["eventos"]) == ["Entrevista", "Meu"]
    assert [(p["nome"], p["marca_no_google"]) for p in v["projetos"]] == [("Discovery", False), ("Tech", True)]
    v = _minha(c, "&equipe=true")
    assert sorted(e["titulo"] for e in v["eventos"]) == ["Da Ana", "De duda", "Entrevista", "Meu"]
    assert sorted(m["nome"] for m in v["membros"]) == ["Ana", "Bia", "Caio", "Duda", "Eu"]


def test_minha_agenda_diz_o_projeto_e_quem_falta_em_cada_um(dois):
    c = dois.cliente("gerente")
    c.post(f"{URL}/eventos", json=NOVO)
    alheio = dois.agenda.por(ANA, summary="Outro", extendedProperties={"shared": {"docudata_projeto": "p-alheio"}},
                             description="Sigiloso", **_g("2026-12-30"))
    assert alheio
    por = {e["titulo"]: e for e in _minha(c, "&equipe=true")["eventos"]}
    assert (por["Review"]["projeto"], por["Review"]["faltam_convites"]) == (TECH, 0)
    assert (por["Outro"]["projeto"], por["Outro"]["descricao"]) == (None, None)
    assert (por["Entrevista"]["projeto"], por["Meu"]["projeto"]) == (PID, None)


def test_minha_agenda_do_lider_sem_projeto_e_so_a_dele(dois):
    dois.banco.tables["projeto_gerentes"] = []
    dois.banco.tables["operacionais"] = [o for o in dois.banco.tables["operacionais"] if o["nome"] != "Eu"]
    v = _minha(dois.cliente("lider"), "&equipe=true")
    assert ([e["titulo"] for e in v["eventos"]], v["projetos"], [m["eu"] for m in v["membros"]]) == (["Meu"], [], [True])
    assert v["conta"]["estado"] == "conectado"


def test_minha_agenda_segue_o_acesso_do_backlog(amb):
    assert amb.cliente().get(MINHA + SEMANA).status_code == 403
    assert amb.cliente("gerente").get(MINHA + "?de=2026-12-28&ate=2027-03-28").status_code == 422
    app_sem_login = TestClient(app)
    assert app_sem_login.get(MINHA + SEMANA).status_code == 401
    for metodo, url in (("POST", EV), ("PATCH", f"{EV}/ev1"), ("DELETE", f"{EV}/ev1")):
        assert app_sem_login.request(metodo, url, json=NOVO).status_code == 401


# ------------------------------------------------------------------ acesso e servidor

def test_projeto_sem_acesso(amb):
    c = amb.cliente()
    assert c.get(f"/agenda/projetos/{PID}{SEMANA}").status_code == 403
    assert c.post(f"/agenda/projetos/{PID}/eventos", json=NOVO).status_code == 403
    assert c.post(f"/agenda/projetos/{PID}/eventos/ev1/projeto").status_code == 403
    assert not amb.agenda.chamadas and TestClient(app).get(URL + SEMANA).status_code == 401


@pytest.mark.parametrize("periodo", ["", "?de=2026-12-28&ate=2027-03-28", "?de=2026-12-28&ate=2026-12-01", "?de=x&ate=y"])
def test_periodo_invalido(amb, periodo):
    assert amb.cliente().get(URL + periodo).status_code == 422


def test_sem_credenciais_ou_sem_v34_a_aba_abre(amb, monkeypatch):
    c = amb.cliente()
    del amb.banco.tables[google.TABELA]
    v = _ver(c)
    assert v["configurado"] is False and len(v["membros"]) == 4
    r = c.post("/agenda/google/conectar", json={"voltar": "/x"})
    assert r.status_code == 503 and "v34" in r.json()["detail"]
    amb.banco.tables[google.TABELA] = []
    monkeypatch.delenv("GOOGLE_CALENDAR_CLIENT_SECRET")
    assert _ver(c)["configurado"] is False
    assert c.post("/agenda/google/conectar", json={"voltar": "/x"}).status_code == 503


# ------------------------------------------------------------------ conta do Google

def _pedir(c, voltar="/dados/projects/1?tab=agenda", liberar=True):
    r = c.post("/agenda/google/conectar", json={"voltar": voltar, "liberar": liberar})
    return httpx.URL(r.json()["url"]).params


@pytest.fixture
def oauth(monkeypatch):
    respostas = {"token": httpx.Response(200, json={"access_token": "a", "refresh_token": "r-secreto", "scope": f"openid {google.ESCOPO_AGENDA}"}),
                 "perfil": httpx.Response(200, json={"email": "Pessoa@Citi.org.br", "email_verified": True})}
    monkeypatch.setattr(google.httpx, "post", lambda url, **k: respostas["token"])
    monkeypatch.setattr(google.httpx, "get", lambda url, **k: respostas["perfil"])
    return respostas


def test_conectar_guarda_a_chave_cifrada_e_volta_para_a_aba(amb, oauth):
    amb.banco.tables[google.TABELA] = []
    c = amb.cliente()
    p = _pedir(c)
    assert (p["access_type"], p["redirect_uri"]) == ("offline", "http://front.test/api/agenda/google/callback")
    r = c.get("/agenda/google/callback", params={"state": p["state"], "code": "x"})
    assert (r.status_code, r.headers["location"]) == (303, "http://front.test/dados/projects/1?tab=agenda&google=conectado")
    linha = amb.banco.tables[google.TABELA][0]
    assert (linha["pessoa_id"], linha["google_email"]) == ("pessoa-teste", EU) and "r-secreto" not in linha["token_cifrado"]
    assert google._decifrar(linha) == "r-secreto"


def _conectar(c, **k):
    r = c.get("/agenda/google/callback", params={"state": _pedir(c, **k)["state"], "code": "x"})
    return r.headers["location"].split("google=")[1]


def test_conectar_no_perfil_nao_mostra_a_agenda_ate_permitir(amb, oauth):
    amb.banco.tables[google.TABELA] = []
    amb.agenda.por(EU, summary="Meu", **_g("2026-12-29"))
    c = amb.cliente()
    conta = lambda: c.get("/agenda/google").json()["conta"]  # noqa: E731
    assert conta() == {"estado": "sem_conexao", "email": None}
    assert c.post("/agenda/google/permissao").status_code == 409
    assert _conectar(c, voltar="/perfil", liberar=False) == "conectado"
    assert conta() == {"estado": "sem_permissao", "email": EU}
    v = _ver(c)
    assert (v["conta"]["estado"], v["eventos"], amb.agenda.chamadas) == ("sem_permissao", [], [])
    r = c.post(f"{URL}/eventos", json=NOVO)
    assert r.status_code == 409 and "Permita" in r.json()["detail"]
    assert c.post("/agenda/google/permissao").status_code == 204
    assert (_um(c)["titulo"], conta()["estado"]) == ("Meu", "conectado")
    assert c.delete("/agenda/google/permissao").status_code == 204
    assert _ver(c)["eventos"] == [] and conta()["estado"] == "sem_permissao"


def test_reconectar_mantem_a_permissao_so_na_mesma_conta(amb, oauth):
    amb.banco.tables[google.TABELA][0]["expirada_em"] = "2026-12-02T00:00:00Z"
    c = amb.cliente()
    assert _conectar(c, liberar=False) == "conectado"
    assert amb.banco.tables[google.TABELA][0]["agenda_liberada_em"] and not amb.banco.tables[google.TABELA][0]["expirada_em"]
    oauth["perfil"] = httpx.Response(200, json={"email": "outra@citi.org.br", "email_verified": True})
    _conectar(c, liberar=False)
    assert c.get("/agenda/google").json()["conta"] == {"estado": "sem_permissao", "email": "outra@citi.org.br"}


@pytest.mark.parametrize("email", ["eu@gmail.com", "eu@citi.org.br.mal.com", "eu@malciti.org.br"])
def test_so_conecta_conta_do_citi(amb, oauth, email):
    amb.banco.tables[google.TABELA] = []
    oauth["perfil"] = httpx.Response(200, json={"email": email, "email_verified": True})
    c = amb.cliente()
    assert _pedir(c)["hd"] == "citi.org.br"
    assert _conectar(c) == "outra_conta" and amb.banco.tables[google.TABELA] == []


def test_colega_que_nao_permitiu_nao_tem_a_agenda_lida(amb):
    amb.banco.tables[google.TABELA][1]["agenda_liberada_em"] = None
    amb.agenda.por(ANA, summary="Da Ana", **_g("2026-12-29"))
    v = _ver(amb.cliente())
    assert v["eventos"] == [] and {x[0] for x in amb.agenda.chamadas} == {EU}
    assert next(m for m in v["membros"] if m["nome"] == "Ana")["estado"] == "sem_permissao"


def test_conta_sem_login_ou_sem_migracao(amb):
    del amb.banco.tables[google.TABELA]
    assert amb.cliente().get("/agenda/google").json() == {"configurado": False, "conta": {"estado": "sem_conexao", "email": None}}
    for metodo, url in (("GET", ""), ("DELETE", ""), ("POST", "/permissao"), ("DELETE", "/permissao")):
        assert TestClient(app).request(metodo, "/agenda/google" + url).status_code == 401


def test_volta_do_google_com_problema_nao_conecta(amb, oauth):
    amb.banco.tables[google.TABELA] = []
    c = amb.cliente()
    estado = _pedir(c)["state"]
    ir = lambda **p: c.get("/agenda/google/callback", params=p).headers["location"].split("google=")[1]  # noqa: E731
    assert ir(state="mexido", code="x") == "invalido"
    assert ir(state=estado, error="access_denied") == "cancelado"
    alheio = google._fernet().encrypt(b'{"uso": "agenda", "pessoa": "p-ana", "voltar": "/"}').decode()
    assert ir(state=alheio, code="x") == "invalido"
    velho = google._fernet().encrypt_at_time(b'{"uso": "agenda", "pessoa": "pessoa-teste", "voltar": "/"}', 1).decode()
    assert ir(state=velho, code="x") == "invalido"
    oauth["token"] = httpx.Response(200, json={"access_token": "a", "refresh_token": "r", "scope": "openid email"})
    assert ir(state=estado, code="x") == "sem_permissao"
    oauth["token"] = httpx.Response(400, json={"error": "invalid_grant"})
    assert ir(state=estado, code="x") == "erro"
    assert amb.banco.tables[google.TABELA] == []


@pytest.mark.parametrize("voltar", ["https://mal.com", "//mal.com", "/\\mal.com", "/a\nb", "dados"])
def test_nao_volta_para_fora_do_docudata(amb, voltar):
    assert amb.cliente().post("/agenda/google/conectar", json={"voltar": voltar}).status_code == 422


def test_desconectar_apaga_a_chave_mesmo_se_o_google_falhar(amb, monkeypatch):
    def cai(*a, **k):
        raise httpx.ConnectError("fora")
    monkeypatch.setattr(google.httpx, "post", cai)
    amb.banco.tables[google.TABELA][0]["token_cifrado"] = google._fernet().encrypt(b"r").decode()
    assert amb.cliente().delete("/agenda/google").status_code == 204
    assert [l["pessoa_id"] for l in amb.banco.tables[google.TABELA]] == ["p-ana"]


def test_chamada_renova_o_acesso_uma_vez_e_escapa_o_id(monkeypatch):
    monkeypatch.setenv("GOOGLE_CALENDAR_CLIENT_ID", "cid")
    monkeypatch.setenv("GOOGLE_CALENDAR_CLIENT_SECRET", "s")
    con = {"token_cifrado": google._fernet().encrypt(b"r").decode(), "expirada_em": None}
    n, urls = [], []

    def post(url, **k):
        n.append(1)
        return httpx.Response(200, json={"access_token": f"a{len(n)}", "expires_in": 3600})

    def request(metodo, url, headers=None, **k):
        urls.append(url)
        return httpx.Response(200, json={"id": "1"}) if headers["Authorization"] == "Bearer a2" else httpx.Response(401, json={})
    monkeypatch.setattr(google.httpx, "post", post)
    monkeypatch.setattr(google.httpx, "request", request)
    assert google.buscar(con, "../../calendarList") == {"id": "1"}
    assert urls[0].endswith("/primary/events/..%2F..%2FcalendarList") and len(n) == 2
    google.buscar(con, "x")
    assert len(n) == 2  # o acesso novo ficou guardado
    monkeypatch.setattr(google.httpx, "post", lambda url, **k: httpx.Response(400, json={"error": "invalid_grant"}))
    google._acessos.clear()
    with pytest.raises(ConexaoExpirada):
        google.buscar(con, "x")


def test_chave_de_criptografia_trocada_pede_nova_conexao(monkeypatch):
    con = {"token_cifrado": Fernet(Fernet.generate_key()).encrypt(b"r").decode()}
    with pytest.raises(ConexaoExpirada):
        google._decifrar(con)
