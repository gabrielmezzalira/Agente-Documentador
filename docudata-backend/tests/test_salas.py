"""Pedido de salas (v41): caminho operacional -> gerente -> diretoria, e-mails e Google Calendar."""
from datetime import date, datetime, timezone

import httpx
import pytest

from tests.fake_banco import Banco, cliente, ligar
import routers.salas as rota
from services import salas
from services.auth import SO_ACOMPANHA

CARGOS = ("operacional", "gerente", "lider", "owner", "cto", "coo", "operacoes")
# 2026-03-02 é uma segunda-feira, 09:00 em Brasília.
AGORA = datetime(2026, 3, 2, 12, 0, tzinfo=timezone.utc)
QUINTA, QUARTA = "2026-03-05", "2026-03-04"


def pessoa(pid, cargo, nome=None, email=None):
    return {"id": pid, "nome": nome or pid.title(), "email": email or f"{pid}@citi.org.br", "cargo": cargo}


PESSOAS = [
    pessoa("ana", "operacional"), pessoa("bia", "operacional"), pessoa("gil", "gerente", "Gil"),
    pessoa("gal", "gerente", "Gal"), pessoa("outro", "gerente"), pessoa("lia", "lider"), pessoa("dono", "owner"),
    pessoa("julia", "cto", "Júlia"), pessoa("marcela", "coo"), pessoa("ops", "operacoes"),
]


def banco(**extra):
    projetos = [
        {"id": "tech", "name": "Alfa", "subarea": "dados", "is_delivered": False},
        {"id": "prod", "name": "Beta", "subarea": "dev", "is_delivered": False},
        {"id": "sem", "name": "Delta", "subarea": "dados", "is_delivered": False},
        {"id": "pta", "name": "Segredo", "subarea": "pta", "is_delivered": False},
        {"id": "fim", "name": "Velho", "subarea": "dados", "is_delivered": True},
    ]
    squad = [("ana", "tech"), ("ana", "pta"), ("ana", "fim"), ("ana", "sem"), ("bia", "prod"), ("gil", "prod")]
    tabelas = {
        "projects": projetos, "pessoa": PESSOAS,
        "projeto_gerentes": [{"project_id": p, "pessoa_id": g, "criado_em": "2026"}
                             for p, g in (("tech", "gil"), ("tech", "gal"), ("prod", "outro"),
                                          ("pta", "gil"), ("fim", "gil"))],
        "operacionais": [{"id": f"{e}-{p}", "email": f"{e}@citi.org.br", "project_id": p, "ativo": True}
                         for e, p in squad],
        "operacoes_projetos": [{"pessoa_id": "ops", "project_id": "tech"}],
        "pedidos_sala": [],
    }
    tabelas.update(extra)
    return Banco(tabelas)


@pytest.fixture
def mundo(monkeypatch, acesso_original):
    monkeypatch.setattr("services.acesso._ids_vinculados_gerente", acesso_original)
    enviados = []
    monkeypatch.setattr(salas, "agora_utc", lambda: AGORA)
    monkeypatch.setattr(rota, "send_email", lambda para, assunto, html: enviados.append((para, assunto, html)))
    monkeypatch.setattr(rota.google, "configurado", lambda: False)
    b = ligar(monkeypatch, banco())
    b.enviados = enviados
    return b


def como(pid):
    p = next(x for x in PESSOAS if x["id"] == pid)
    return cliente(p["cargo"], p["id"], p["email"])


def corpo(**extra):
    return {"project_id": "tech", "titulo": "Reunião", "descricao": "Falar com o cliente",
            "inicio": f"{QUINTA}T14:00", "fim": f"{QUINTA}T15:00", "urgente": False, **extra}


def pedir(pid="ana", **extra):
    return como(pid).post("/salas/pedidos", json=corpo(**extra))


def novo(pid="ana", **extra) -> str:
    resposta = pedir(pid, **extra)
    assert resposta.status_code == 201, resposta.text
    return resposta.json()["id"]


def responder(pid, pedido_id, acao, **dados):
    return como(pid).post(f"/salas/pedidos/{pedido_id}/{acao}", json=dados or None)


def aceite(**extra):
    return {"sala": "Aquário", "inicio": f"{QUINTA}T14:00", "fim": f"{QUINTA}T15:00", **extra}


def na_diretoria(pid="ana", **extra) -> str:
    pedido_id = novo(pid, **extra)
    if pid == "ana":
        assert responder("gil", pedido_id, "encaminhar").status_code == 200
    return pedido_id


def para(mundo):
    return sorted(e[0].split("@")[0] for e in mundo.enviados)


# ------------------------------------------------------------------ caminho

def test_caminho_completo(mundo):
    pedido = pedir().json()
    assert (pedido["status"], pedido["inicio"], pedido["solicitante"], pedido["meu"]) == (
        "aguardando_gerente", f"{QUINTA}T14:00", "Ana", True)
    assert pedido["criado_em"] == "2026-03-02T09:00-03:00" and pedido["respondo_como"] is None
    assert para(mundo) == ["gal", "gil"] and "http://localhost:3000/salas" in mundo.enviados[0][2]
    mundo.enviados.clear()

    meio = responder("gil", pedido["id"], "encaminhar").json()
    assert (meio["status"], meio["gerente"]) == ("aguardando_diretoria", {"nome": "Gil", "em": "2026-03-02T09:00-03:00"})
    assert para(mundo) == ["julia", "marcela"]
    mundo.enviados.clear()

    fim = responder("julia", pedido["id"], "aprovar", **aceite(sala="  Sala   Aquário ")).json()
    assert (fim["status"], fim["sala"], fim["horario"]) == ("aprovado", "Sala Aquário", "sugerido")
    assert fim["diretoria"]["nome"] == "Júlia" and fim["na_agenda"] is None
    assert para(mundo) == ["ana"] and "Não foi possível colocar a reserva" in mundo.enviados[0][2]
    assert mundo.tabelas["pedidos_sala"][0]["na_agenda"] is False
    assert [a["rota"].rsplit("/", 1)[1] for a in mundo.tabelas["audit_log"]] == ["encaminhar", "aprovar"]


@pytest.mark.parametrize("pid,projeto", [("gil", "tech"), ("lia", "tech"), ("dono", "tech")])
def test_gestao_vai_direto_para_a_diretoria(mundo, pid, projeto):
    pedido = pedir(pid, project_id=projeto).json()
    assert pedido["status"] == "aguardando_diretoria" and pedido["gerente"] is None
    assert para(mundo) == ["julia", "marcela"]
    assert responder("gal", pedido["id"], "encaminhar").json()["detail"] == "Este pedido já está com a diretoria."


def test_sem_cto_nem_coo_o_aviso_vai_aos_owners(mundo):
    mundo.tabelas["pessoa"] = [p for p in PESSOAS if p["cargo"] not in ("cto", "coo")]
    novo("lia")
    assert para(mundo) == ["dono"]


def test_gerente_de_outro_projeto_e_operacional_onde_so_trabalha(mundo):
    pedido = pedir("gil", project_id="prod").json()
    assert pedido["status"] == "aguardando_gerente" and para(mundo) == ["outro"]
    assert pedido["respondo_como"] is None
    assert responder("gil", pedido["id"], "encaminhar").status_code == 403
    assert responder("outro", pedido["id"], "encaminhar").status_code == 200


def test_gerente_nao_ve_pedido_de_projeto_que_nao_gerencia(mundo):
    pedido_id = novo()
    assert responder("outro", pedido_id, "encaminhar").status_code == 404
    assert como("outro").get("/salas").json()["pedidos"] == []
    assert responder("bia", pedido_id, "recusar", motivo="x").status_code == 404


@pytest.mark.parametrize("pid", ["lia", "dono"])
def test_projeto_sem_gerente_quem_responde_e_lider_ou_owner(mundo, pid):
    pedido = pedir(project_id="sem").json()
    assert para(mundo) == ["dono", "lia"]
    visto = como(pid).get("/salas").json()["pedidos"][0]
    assert visto["respondo_como"] == "gerente"
    assert responder(pid, pedido["id"], "encaminhar").status_code == 200


def test_com_gerente_o_lider_nao_responde_a_primeira_etapa(mundo):
    pedido_id = novo()
    for pid in ("lia", "dono", "julia"):
        status = responder(pid, pedido_id, "recusar", motivo="x").status_code
        assert status == 403, pid


def test_vale_a_primeira_resposta(mundo):
    pedido_id = novo()
    assert responder("gil", pedido_id, "encaminhar").status_code == 200
    for acao, dados in (("encaminhar", {}), ("recusar", {"motivo": "x"})):
        resposta = responder("gal", pedido_id, acao, **dados)
        assert (resposta.status_code, resposta.json()["detail"]) == (
            409, "Gil já respondeu este pedido: encaminhado para a diretoria.")
    assert responder("julia", pedido_id, "aprovar", **aceite()).status_code == 200
    for acao, dados in (("aprovar", aceite()), ("recusar", {"motivo": "x"})):
        resposta = responder("marcela", pedido_id, acao, **dados)
        assert (resposta.status_code, resposta.json()["detail"]) == (409, "Júlia já respondeu este pedido: aprovado.")


def test_resposta_que_chega_entre_a_leitura_e_a_gravacao(mundo, monkeypatch):
    pedido_id = novo()
    original = salas.Contexto.responde_primeira_etapa

    def outro_responde_antes(ctx, project_id):
        """Gal recusa depois de o pedido de Gil já ter sido lido."""
        monkeypatch.setattr(salas.Contexto, "responde_primeira_etapa", original)
        mundo.tabelas["pedidos_sala"][0].update(
            status="recusado", gerente_id="gal", gerente_em=AGORA.isoformat(), motivo_recusa="não")
        return original(ctx, project_id)

    monkeypatch.setattr(salas.Contexto, "responde_primeira_etapa", outro_responde_antes)
    resposta = responder("gil", pedido_id, "encaminhar")
    assert (resposta.status_code, resposta.json()["detail"]) == (409, "Gal já respondeu este pedido: recusado.")
    assert mundo.tabelas["pedidos_sala"][0]["status"] == "recusado"


@pytest.mark.parametrize("quem,etapa", [("gil", "gerente"), ("julia", "diretoria")])
def test_recusa_exige_motivo_e_avisa_quem_pediu(mundo, quem, etapa):
    pedido_id = novo() if etapa == "gerente" else na_diretoria()
    mundo.enviados.clear()
    assert responder(quem, pedido_id, "recusar", motivo="   ").status_code == 422
    assert responder(quem, pedido_id, "recusar").status_code == 422
    pedido = responder(quem, pedido_id, "recusar", motivo="Sala em obra").json()
    assert (pedido["status"], pedido["recusado_por"], pedido["motivo_recusa"]) == ("recusado", etapa, "Sala em obra")
    assert pedido["horario"] is None
    assert para(mundo) == ["ana"] and "Sala em obra" in mundo.enviados[0][2]
    assert next(p for p in PESSOAS if p["id"] == quem)["nome"] in mundo.enviados[0][2]


# ------------------------------------------------------------------ antecedência e horários

def test_tres_dias_exatos(mundo):
    assert pedir(inicio=f"{QUINTA}T00:00", fim=f"{QUINTA}T01:00").json()["urgente"] is False
    curto = pedir(inicio=f"{QUARTA}T14:00", fim=f"{QUARTA}T15:00")
    assert curto.status_code == 422 and "Gil ou Gal, gerente do projeto" in curto.json()["detail"]
    assert pedir(inicio=f"{QUARTA}T14:00", fim=f"{QUARTA}T15:00", urgente=True).json()["urgente"] is True
    # urgente marcado sem precisar não vira urgente
    assert pedir(urgente=True).json()["urgente"] is False


def test_o_alternativo_tambem_conta(mundo):
    alt = {"alt_inicio": f"{QUARTA}T14:00", "alt_fim": f"{QUARTA}T15:00"}
    assert pedir(**alt).status_code == 422
    assert pedir(**alt, urgente=True).json()["urgente"] is True


@pytest.mark.parametrize("pid,quem", [("gil", "líder"), ("lia", "CTO")])
def test_lideranca_direta_no_texto(mundo, pid, quem):
    resposta = pedir(pid, inicio=f"{QUARTA}T14:00", fim=f"{QUARTA}T15:00")
    assert resposta.status_code == 422 and quem in resposta.json()["detail"]


def test_o_dia_e_o_de_brasilia(mundo, monkeypatch):
    # 02:30 UTC de terça ainda é segunda à noite em Brasília.
    monkeypatch.setattr(salas, "agora_utc", lambda: datetime(2026, 3, 3, 2, 30, tzinfo=timezone.utc))
    assert como("ana").get("/salas").json()["hoje"] == "2026-03-02"
    assert pedir().status_code == 201
    monkeypatch.setattr(salas, "agora_utc", lambda: datetime(2026, 3, 3, 3, 30, tzinfo=timezone.utc))
    assert pedir().status_code == 422


@pytest.mark.parametrize("extra", [
    {"inicio": "2026-03-02T08:00", "fim": "2026-03-02T10:00", "urgente": True},
    {"fim": "2026-03-06T09:00"},
    {"fim": f"{QUINTA}T14:00"},
    {"inicio": f"{QUINTA}T14:00Z", "fim": f"{QUINTA}T15:00Z"},
    {"alt_inicio": f"{QUINTA}T16:00"},
    {"alt_inicio": "2026-03-01T16:00", "alt_fim": "2026-03-01T17:00", "urgente": True},
    {"titulo": "  "},
    {"descricao": " "},
])
def test_pedido_invalido(mundo, extra):
    resposta = pedir(**extra)
    assert resposta.status_code == 422 and isinstance(resposta.json()["detail"], str)
    assert mundo.tabelas["pedidos_sala"] == []


def test_mais_de_tres_horas_passa(mundo):
    assert pedir(fim=f"{QUINTA}T20:00").status_code == 201


# ------------------------------------------------------------------ cargos e PTA

def test_quem_pede(mundo):
    esperado = {"operacional": 201, "gerente": 201, "lider": 201, "owner": 201,
                "cto": 403, "coo": 403, "operacoes": 403}
    ids = {"operacional": "ana", "gerente": "gil", "lider": "lia", "owner": "dono",
           "cto": "julia", "coo": "marcela", "operacoes": "ops"}
    for cargo in CARGOS:
        assert pedir(ids[cargo]).status_code == esperado[cargo], cargo
    assert pedir("julia").json()["detail"] == SO_ACOMPANHA


def test_quem_responde_cada_rota(mundo):
    ids = {"operacional": "ana", "gerente": "gil", "lider": "lia", "owner": "dono",
           "cto": "julia", "coo": "marcela", "operacoes": "ops"}
    esperado = {
        "encaminhar": {"operacional": 403, "gerente": 200, "lider": 403, "owner": 403,
                       "cto": 403, "coo": 403, "operacoes": 403},
        "recusar": {"operacional": 403, "gerente": 409, "lider": 403, "owner": 200,
                    "cto": 200, "coo": 200, "operacoes": 403},
        "aprovar": {"operacional": 403, "gerente": 403, "lider": 403, "owner": 200,
                    "cto": 200, "coo": 200, "operacoes": 403},
    }
    dados = {"encaminhar": {}, "recusar": {"motivo": "x"}, "aprovar": aceite(mesmo_ocupada=True)}
    for acao, tabela in esperado.items():
        for cargo in CARGOS:
            pedido_id = novo() if acao == "encaminhar" else na_diretoria()
            status = responder(ids[cargo], pedido_id, acao, **dados[acao]).status_code
            assert status == tabela[cargo], (acao, cargo)


def test_quem_ve_o_que(mundo):
    meu, dela, direto = novo(), novo("bia", project_id="prod"), novo("lia", project_id="sem")
    mundo.tabelas["pedidos_sala"].append({**mundo.tabelas["pedidos_sala"][0], "id": "00000000-0000-0000-0000-000000000000",
                                          "project_id": "pta"})
    esperado = {"ana": {meu}, "bia": {dela}, "gil": {meu}, "outro": {dela}, "lia": {meu, dela, direto},
                "dono": {meu, dela, direto}, "julia": {meu, dela, direto}, "marcela": {meu, dela, direto}}
    for pid, ids in esperado.items():
        assert {p["id"] for p in como(pid).get("/salas").json()["pedidos"]} == ids, pid
    assert como("ops").get("/salas").status_code == 403
    assert responder("dono", "00000000-0000-0000-0000-000000000000", "aprovar", **aceite()).status_code == 404
    assert responder("julia", "x1", "aprovar", **aceite()).status_code == 404


def test_onde_posso_pedir(mundo):
    def projetos(pid):
        return {p["id"]: p for p in como(pid).get("/salas").json()["projetos"]}

    assert set(projetos("ana")) == {"tech", "sem"}
    assert projetos("ana")["tech"] == {"id": "tech", "nome": "Alfa", "subarea": "dados",
                                       "gerentes": ["Gil", "Gal"], "vai_direto": False}
    assert {k: v["vai_direto"] for k, v in projetos("gil").items()} == {"tech": True, "prod": False}
    assert set(projetos("lia")) == {"tech", "prod", "sem"} and projetos("lia")["sem"]["vai_direto"]
    assert projetos("julia") == {} and projetos("marcela") == {}


@pytest.mark.parametrize("pid,projeto,status", [
    ("ana", "pta", 403), ("lia", "pta", 403), ("gil", "pta", 403), ("ana", "prod", 403),
    ("ana", "fim", 409), ("gil", "fim", 409), ("lia", "nada", 404),
])
def test_projeto_que_nao_pede(mundo, pid, projeto, status):
    assert pedir(pid, project_id=projeto).status_code == status


# ------------------------------------------------------------------ aceite

def test_horario_aceito_e_salas_usadas(mundo):
    alt = {"alt_inicio": f"{QUINTA}T16:00", "alt_fim": f"{QUINTA}T17:00"}
    casos = [(f"{QUINTA}T16:00", f"{QUINTA}T17:00", "alternativo"),
             (f"{QUINTA}T18:00", f"{QUINTA}T19:00", "outro")]
    for inicio, fim, horario in casos:
        pedido = responder("julia", na_diretoria(**alt), "aprovar", sala="Aquário", inicio=inicio, fim=fim).json()
        assert pedido["horario"] == horario
    assert "diferente dos que você sugeriu" in mundo.enviados[-1][2]
    assert como("julia").get("/salas").json()["salas_usadas"] == ["Aquário"]
    assert como("dono").get("/salas").json()["salas_usadas"] == ["Aquário"]
    for pid in ("ana", "gil", "lia"):
        assert como(pid).get("/salas").json()["salas_usadas"] == []


@pytest.mark.parametrize("inicio,fim,ocupada", [
    ("14:30", "15:30", True), ("13:00", "14:01", True), ("13:00", "16:00", True),
    ("15:00", "16:00", False), ("13:00", "14:00", False),
])
def test_sala_ocupada(mundo, inicio, fim, ocupada):
    responder("julia", na_diretoria(), "aprovar", **aceite())
    pedido_id = na_diretoria()
    dados = aceite(sala="  AQUARIO ", inicio=f"{QUINTA}T{inicio}", fim=f"{QUINTA}T{fim}")
    resposta = responder("marcela", pedido_id, "aprovar", **dados)
    if not ocupada:
        assert resposta.status_code == 200
        return
    assert resposta.status_code == 409
    detalhe = resposta.json()["detail"]
    assert detalhe["codigo"] == "sala_ocupada"
    assert "Ana em 05/03/2026, das 14:00 às 15:00" in detalhe["mensagem"]
    assert responder("marcela", pedido_id, "aprovar", **dados, mesmo_ocupada=True).status_code == 200


def test_horarios_encostados_passam(mundo):
    responder("julia", na_diretoria(), "aprovar", **aceite())
    dados = aceite(inicio=f"{QUINTA}T15:00", fim=f"{QUINTA}T16:00")
    assert responder("julia", na_diretoria(), "aprovar", **dados).status_code == 200


@pytest.mark.parametrize("extra", [
    {"sala": "  "}, {"inicio": "2026-03-01T14:00", "fim": "2026-03-01T15:00"}, {"fim": f"{QUINTA}T13:00"},
    {"fim": "2026-03-06T10:00"},
])
def test_aceite_invalido(mundo, extra):
    assert responder("julia", na_diretoria(), "aprovar", **aceite(**extra)).status_code == 422


# ------------------------------------------------------------------ e-mail e Google

def test_html_no_titulo_e_quebra_de_linha(mundo):
    novo(titulo="<b>oi</b>\nBcc: x", descricao="<script>x</script>")
    _, assunto, html = mundo.enviados[0]
    assert "\n" not in assunto
    assert "<b>oi</b>" not in html and "&lt;b&gt;oi&lt;/b&gt;" in html and "<script>" not in html


def test_falha_do_email_nao_derruba(mundo, monkeypatch, caplog):
    tentativas = []

    def quebra(para, *_):
        tentativas.append(para)
        raise RuntimeError("segredo ana@citi.org.br")

    monkeypatch.setattr(rota, "send_email", quebra)
    pedido_id = novo()
    assert len(tentativas) == 2  # a falha de um não tira o outro
    assert responder("gil", pedido_id, "encaminhar").status_code == 200
    assert responder("julia", pedido_id, "aprovar", **aceite()).status_code == 200
    assert "resend.salas" in caplog.text and "ana@citi.org.br" not in caplog.text


def _google(monkeypatch, conexao, criar):
    monkeypatch.setattr(rota.google, "configurado", lambda: True)
    monkeypatch.setattr(rota.google, "conexoes", lambda _c, ids: {i: conexao for i in ids} if conexao else {})
    monkeypatch.setattr(rota.google, "criar", criar)


CONEXAO = {"google_email": "ana@citi.org.br", "agenda_liberada_em": "2026-01-01", "expirada_em": None}


def test_aceite_marca_so_na_agenda_de_quem_pediu(mundo, monkeypatch):
    criados = []
    _google(monkeypatch, CONEXAO, lambda _c, corpo_: criados.append(corpo_) or {"id": "e"})
    pedido_id = na_diretoria()
    responder("julia", pedido_id, "aprovar", **aceite())
    assert criados == [{"summary": "Reunião", "location": "Aquário", "description": "Falar com o cliente",
                        "start": {"dateTime": f"{QUINTA}T14:00:00", "timeZone": "America/Sao_Paulo"},
                        "end": {"dateTime": f"{QUINTA}T15:00:00", "timeZone": "America/Sao_Paulo"}}]
    assert mundo.tabelas["pedidos_sala"][0]["na_agenda"] is True
    assert "já está na sua agenda" in mundo.enviados[-1][2]


@pytest.mark.parametrize("conexao", [None, {**CONEXAO, "agenda_liberada_em": None}, {**CONEXAO, "expirada_em": "2026"}])
def test_sem_conta_pede_para_conectar(mundo, monkeypatch, conexao):
    _google(monkeypatch, conexao, lambda *_: pytest.fail("não podia criar"))
    responder("julia", na_diretoria(), "aprovar", **aceite())
    assert mundo.tabelas["pedidos_sala"][0]["na_agenda"] is False
    assert "conecte sua conta do Google" in mundo.enviados[-1][2]


@pytest.mark.parametrize("erro", [httpx.ConnectError("x"), rota.google.ErroGoogle(500), Exception("PGRST205")])
def test_falha_do_google_fica_coerente(mundo, monkeypatch, erro):
    def quebra(*_):
        raise erro

    _google(monkeypatch, CONEXAO, quebra)
    assert responder("julia", na_diretoria(), "aprovar", **aceite()).status_code == 200
    assert mundo.tabelas["pedidos_sala"][0]["na_agenda"] is False
    assert "Não foi possível colocar a reserva" in mundo.enviados[-1][2]


# ------------------------------------------------------------------ listagem e v41

def test_janela_da_listagem(mundo):
    base = {"project_id": "tech", "solicitante_id": "ana", "titulo": "t", "descricao": "d",
            "inicio": "2025-01-01T10:00:00", "fim": "2025-01-01T11:00:00"}
    velho, recente = "2025-01-01T00:00:00+00:00", "2026-02-01T00:00:00+00:00"
    mundo.tabelas["pedidos_sala"] = [
        {**base, "id": "aberto", "status": "aguardando_gerente", "criado_em": velho},
        {**base, "id": "recusado-velho", "status": "recusado", "gerente_em": velho, "criado_em": velho},
        {**base, "id": "recusado-recente", "status": "recusado", "gerente_em": recente, "criado_em": recente},
        {**base, "id": "aprovado-por-vir", "status": "aprovado", "diretoria_em": velho, "criado_em": "2025-06-01",
         "sala": "A", "sala_inicio": "2026-04-01T10:00:00", "sala_fim": "2026-04-01T11:00:00"},
    ]
    assert [p["id"] for p in como("lia").get("/salas").json()["pedidos"]] == [
        "recusado-recente", "aprovado-por-vir", "aberto"]


def test_resposta_da_listagem(mundo):
    dados = como("ana").get("/salas").json()
    assert (dados["hoje"], dados["antecedencia_dias"], dados["max_horas"]) == (str(date(2026, 3, 2)), 3, 3)


def test_sem_a_tabela_responde_503(monkeypatch, acesso_original):
    monkeypatch.setattr("services.acesso._ids_vinculados_gerente", acesso_original)
    b = banco()
    b.ausentes = {"pedidos_sala"}
    ligar(monkeypatch, b)
    pid = "00000000-0000-0000-0000-000000000000"
    respostas = [como("ana").get("/salas"), pedir(), responder("gil", pid, "encaminhar"),
                 responder("gil", pid, "recusar", motivo="x"), responder("julia", pid, "aprovar", **aceite())]
    for resposta in respostas:
        assert (resposta.status_code, resposta.json()["detail"]) == (503, salas.SEM_V41)
    assert como("ana").get("/auth/me").status_code == 200
    assert b.escritas == []
