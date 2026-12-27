"""Pedido de salas (v41 e v42): caminho operacional -> gerente -> diretoria, e-mails e Google Calendar."""
from datetime import date, datetime, timezone

import httpx
import pytest
from postgrest.exceptions import APIError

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
    # Endereço fixo: o do CI é outro, e o link do e-mail sai desta variável.
    monkeypatch.setenv("FRONTEND_URL", "http://front.test")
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
    if pid == "ana" and extra.get("project_id", "tech"):
        assert responder("gil", pedido_id, "encaminhar").status_code == 200
    return pedido_id


def para(mundo):
    return sorted(e[0].split("@")[0] for e in mundo.enviados)


def enviado_para(mundo, pid):
    return [e[2] for e in mundo.enviados if e[0].startswith(f"{pid}@")][-1]


# ------------------------------------------------------------------ caminho

def test_caminho_completo(mundo):
    pedido = pedir().json()
    assert (pedido["status"], pedido["inicio"], pedido["solicitante"], pedido["meu"]) == (
        "aguardando_gerente", f"{QUINTA}T14:00", "Ana", True)
    assert pedido["criado_em"] == "2026-03-02T09:00-03:00" and pedido["respondo_como"] is None
    assert para(mundo) == ["gal", "gil"] and "http://front.test/salas" in mundo.enviados[0][2]
    mundo.enviados.clear()

    meio = responder("gil", pedido["id"], "encaminhar").json()
    assert (meio["status"], meio["gerente"]) == ("aguardando_diretoria", {"nome": "Gil", "em": "2026-03-02T09:00-03:00"})
    assert para(mundo) == ["julia", "marcela"]
    mundo.enviados.clear()

    fim = responder("julia", pedido["id"], "aprovar", **aceite(sala="  Sala   Aquário ")).json()
    assert (fim["status"], fim["sala"], fim["horario"]) == ("aprovado", "Sala Aquário", "sugerido")
    assert fim["diretoria"]["nome"] == "Júlia" and fim["na_agenda"] is None
    assert para(mundo) == ["ana", "julia"]
    assert "Não foi possível colocar a reserva" in enviado_para(mundo, "ana")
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
    assert para(mundo) == (["ana"] if etapa == "gerente" else ["ana", "julia"])
    for _, _, html in mundo.enviados:
        assert "Sala em obra" in html and next(p for p in PESSOAS if p["id"] == quem)["nome"] in html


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
    dados = {"encaminhar": {}, "recusar": {"motivo": "x"}, "aprovar": aceite()}
    for acao, tabela in esperado.items():
        for cargo in CARGOS:
            pedido_id = novo() if acao == "encaminhar" else na_diretoria()
            extra = {"sala": f"Sala {cargo}"} if acao == "aprovar" else {}  # uma sala por reserva
            status = responder(ids[cargo], pedido_id, acao, **{**dados[acao], **extra}).status_code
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
    assert "diferente dos que você sugeriu" in enviado_para(mundo, "ana")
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
    assert detalhe["mensagem"].endswith("Escolha outra sala ou outro horário.")
    # não existe mais "reservar mesmo assim"
    assert responder("marcela", pedido_id, "aprovar", **dados, mesmo_ocupada=True).status_code == 409
    assert mundo.tabelas["pedidos_sala"][1]["status"] == "aguardando_diretoria"
    assert responder("marcela", pedido_id, "aprovar", **{**dados, "sala": "Outra"}).status_code == 200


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
    assert mundo.tabelas["pedidos_sala"][0]["evento_id"] == "e"
    assert "já está na sua agenda" in enviado_para(mundo, "ana")


@pytest.mark.parametrize("conexao", [None, {**CONEXAO, "agenda_liberada_em": None}, {**CONEXAO, "expirada_em": "2026"}])
def test_sem_conta_pede_para_conectar(mundo, monkeypatch, conexao):
    _google(monkeypatch, conexao, lambda *_: pytest.fail("não podia criar"))
    responder("julia", na_diretoria(), "aprovar", **aceite())
    assert mundo.tabelas["pedidos_sala"][0]["na_agenda"] is False
    assert "conecte sua conta do Google" in enviado_para(mundo, "ana")


@pytest.mark.parametrize("erro", [httpx.ConnectError("x"), rota.google.ErroGoogle(500), Exception("PGRST205")])
def test_falha_do_google_fica_coerente(mundo, monkeypatch, erro):
    def quebra(*_):
        raise erro

    _google(monkeypatch, CONEXAO, quebra)
    assert responder("julia", na_diretoria(), "aprovar", **aceite()).status_code == 200
    assert mundo.tabelas["pedidos_sala"][0]["na_agenda"] is False
    assert "Não foi possível colocar a reserva" in enviado_para(mundo, "ana")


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
                 responder("gil", pid, "recusar", motivo="x"), responder("julia", pid, "aprovar", **aceite()),
                 responder("ana", pid, "cancelar")]
    for resposta in respostas:
        assert (resposta.status_code, resposta.json()["detail"]) == (503, salas.SEM_V41)
    assert como("ana").get("/auth/me").status_code == 200
    assert b.escritas == []


def test_com_a_v41_mas_sem_a_v42_responde_503(mundo):
    mundo.ausentes = {"pedidos_sala.sala_chave"}
    resposta = como("ana").get("/salas")
    assert (resposta.status_code, resposta.json()["detail"]) == (503, salas.SEM_V41)
    assert "v42" in salas.SEM_V41 and mundo.escritas == []


# ------------------------------------------------------------------ pedido sem projeto

def sem_projeto(pid="ana", **extra):
    return pedir(pid, project_id=None, **extra)


@pytest.mark.parametrize("pid", ["ana", "gil", "lia", "dono"])
def test_sem_projeto_vai_direto_para_a_diretoria(mundo, pid):
    pedido = sem_projeto(pid).json()
    assert (pedido["status"], pedido["projeto_id"], pedido["projeto_nome"], pedido["subarea"]) == (
        "aguardando_diretoria", None, None, None)
    assert para(mundo) == ["julia", "marcela"] and "sem projeto" in mundo.enviados[0][2]
    assert responder("gil", pedido["id"], "encaminhar").status_code in (403, 404)
    assert responder("julia", pedido["id"], "aprovar", **aceite()).status_code == 200


def test_quem_nao_esta_em_projeto_pede_sem_projeto(mundo):
    mundo.tabelas["operacionais"] = []
    dados = como("ana").get("/salas").json()
    assert dados["pode_pedir"] is True and dados["projetos"] == []
    corpo_ = corpo()
    del corpo_["project_id"]
    assert como("ana").post("/salas/pedidos", json=corpo_).status_code == 201
    assert como("julia").get("/salas").json()["pode_pedir"] is False


@pytest.mark.parametrize("pid", ["julia", "marcela", "ops"])
def test_sem_projeto_nao_libera_quem_nao_pede(mundo, pid):
    assert sem_projeto(pid).status_code == 403


@pytest.mark.parametrize("pid", ["ana", "gil", "lia", "dono"])
def test_sem_projeto_com_pouca_antecedencia(mundo, pid):
    resposta = sem_projeto(pid, inicio=f"{QUARTA}T14:00", fim=f"{QUARTA}T15:00")
    assert resposta.status_code == 422 and resposta.json()["detail"].endswith("CTO ou COO.")


@pytest.mark.parametrize("sem_vinculos", [False, True])
def test_quem_ve_o_pedido_sem_projeto(mundo, sem_vinculos):
    if sem_vinculos:  # antes da v16 todo gerente vale por todos, mas não aqui
        mundo.ausentes = {"projeto_gerentes"}
    pedido_id = sem_projeto().json()["id"]
    for pid in ("ana", "lia", "dono", "julia", "marcela"):
        assert [p["id"] for p in como(pid).get("/salas").json()["pedidos"]] == [pedido_id], pid
    for pid in ("gil", "outro", "bia"):
        assert como(pid).get("/salas").json()["pedidos"] == [], pid
        assert responder(pid, pedido_id, "recusar", motivo="x").status_code == 404


# ------------------------------------------------------------------ uma sala, uma reserva

@pytest.mark.parametrize("outra_visivel", [True, False])
def test_violacao_do_banco_vira_sala_ocupada(mundo, monkeypatch, outra_visivel):
    """Os dois aceites passam pela leitura prévia; o banco recusa o segundo."""
    responder("julia", na_diretoria(), "aprovar", **aceite())
    pedido_id = na_diretoria()
    leitura = salas.reserva_em_conflito
    chamadas = []

    def limpa_na_primeira(*args):
        chamadas.append(1)
        return leitura(*args) if outra_visivel and len(chamadas) > 1 else None

    def recusa(*_):
        raise APIError({"code": "23P01", "message": "conflicting key value", "details": "", "hint": ""})

    monkeypatch.setattr(salas, "reserva_em_conflito", limpa_na_primeira)
    monkeypatch.setattr(rota, "_gravar", recusa)
    mundo.enviados.clear()
    resposta = responder("marcela", pedido_id, "aprovar", **aceite())
    detalhe = resposta.json()["detail"]
    assert (resposta.status_code, detalhe["codigo"]) == (409, "sala_ocupada")
    assert ("Ana em 05/03/2026" in detalhe["mensagem"]) is outra_visivel
    assert "outra sala ou outro horário" in detalhe["mensagem"] and mundo.enviados == []


def test_aceite_grava_a_chave_da_sala(mundo):
    responder("julia", na_diretoria(), "aprovar", **aceite(sala=" Sala   Aquário "))
    assert mundo.tabelas["pedidos_sala"][0]["sala_chave"] == "sala aquario"


# ------------------------------------------------------------------ cancelamento

def cancelar(pid, pedido_id):
    return responder(pid, pedido_id, "cancelar")


def aprovado(pid="ana", quem="julia", **extra) -> str:
    pedido_id = na_diretoria(pid, **extra)
    assert responder(quem, pedido_id, "aprovar", **aceite()).status_code == 200
    return pedido_id


@pytest.mark.parametrize("montar,destinos", [
    (lambda: novo(), ["gal", "gil"]),
    (lambda: na_diretoria(), ["gil", "julia", "marcela"]),
    (lambda: aprovado(), ["gil", "julia"]),
    (lambda: novo(project_id="sem"), ["dono", "lia"]),
    (lambda: novo(project_id=None), ["julia", "marcela"]),
    (lambda: aprovado("dono", "marcela", project_id=None), ["marcela"]),
    (lambda: aprovado("dono", "dono"), []),
])
def test_cancelar_avisa_quem_estava_com_o_pedido(mundo, montar, destinos):
    pedido_id = montar()
    pid = mundo.tabelas["pedidos_sala"][0]["solicitante_id"]
    assert como(pid).get("/salas").json()["pedidos"][0]["posso_cancelar"] is True
    mundo.enviados.clear()
    pedido = cancelar(pid, pedido_id).json()
    assert (pedido["status"], pedido["cancelado_em"], pedido["posso_cancelar"], pedido["horario"]) == (
        "cancelado", "2026-03-02T09:00-03:00", False, None)
    assert para(mundo) == destinos
    assert all("cancelou o pedido" in html and "agenda do Google" not in html for _, _, html in mundo.enviados)
    assert mundo.tabelas["audit_log"][-1]["rota"].endswith("/cancelar")


def test_so_quem_pediu_cancela(mundo):
    pedido_id = novo()
    for pid in ("gil", "lia", "dono"):
        assert como(pid).get("/salas").json()["pedidos"][0]["posso_cancelar"] is False
        assert cancelar(pid, pedido_id).status_code == 403, pid
    for pid in ("julia", "marcela"):
        assert cancelar(pid, pedido_id).json()["detail"] == "Só quem pediu pode cancelar este pedido."
    assert cancelar("ops", pedido_id).status_code == 403
    assert cancelar("bia", pedido_id).status_code == 404  # nem vê
    assert mundo.tabelas["pedidos_sala"][0]["status"] == "aguardando_gerente"


def test_cancelado_e_final_e_libera_a_sala(mundo):
    pedido_id = aprovado()
    assert cancelar("ana", pedido_id).status_code == 200
    assert cancelar("ana", pedido_id).json()["detail"] == "Este pedido já foi cancelado."
    for pid, acao, dados in (("gil", "encaminhar", {}), ("julia", "aprovar", aceite()),
                             ("julia", "recusar", {"motivo": "x"}), ("gil", "recusar", {"motivo": "x"})):
        resposta = responder(pid, pedido_id, acao, **dados)
        assert (resposta.status_code, resposta.json()["detail"]) == (409, "Este pedido foi cancelado por quem pediu.")
    assert responder("julia", na_diretoria(), "aprovar", **aceite()).status_code == 200


def test_recusado_nao_cancela(mundo):
    pedido_id = novo()
    responder("gil", pedido_id, "recusar", motivo="x")
    resposta = cancelar("ana", pedido_id)
    assert (resposta.status_code, resposta.json()["detail"]) == (409, "Este pedido foi recusado e não pode ser cancelado.")


def test_reserva_que_ja_comecou_nao_cancela(mundo, monkeypatch):
    pedido_id = aprovado()
    # 14:00 em Brasília, a hora exata do início
    monkeypatch.setattr(salas, "agora_utc", lambda: datetime(2026, 3, 5, 17, 0, tzinfo=timezone.utc))
    assert como("ana").get("/salas").json()["pedidos"][0]["posso_cancelar"] is False
    resposta = cancelar("ana", pedido_id)
    assert resposta.status_code == 409 and "já começou" in resposta.json()["detail"]
    monkeypatch.setattr(salas, "agora_utc", lambda: datetime(2026, 3, 5, 16, 59, tzinfo=timezone.utc))
    assert cancelar("ana", pedido_id).status_code == 200


def test_resposta_que_chega_antes_do_cancelamento(mundo, monkeypatch):
    pedido_id = novo()
    original = salas.Contexto.posso_cancelar

    def gerente_responde_antes(ctx, pedido):
        monkeypatch.setattr(salas.Contexto, "posso_cancelar", original)
        mundo.tabelas["pedidos_sala"][0].update(
            status="aguardando_diretoria", gerente_id="gil", gerente_em=AGORA.isoformat())
        return original(ctx, pedido)

    monkeypatch.setattr(salas.Contexto, "posso_cancelar", gerente_responde_antes)
    mundo.enviados.clear()
    assert cancelar("ana", pedido_id).status_code == 409
    assert mundo.tabelas["pedidos_sala"][0]["status"] == "aguardando_diretoria" and mundo.enviados == []


@pytest.mark.parametrize("erro,saiu", [
    (None, True), (rota.google.ErroGoogle(410), True), (rota.google.ErroGoogle(500), False),
    (rota.google.ErroGoogle(404), False), (httpx.ConnectError("x"), False), (rota.google.ConexaoExpirada(), False),
])
def test_cancelar_apaga_o_evento(mundo, monkeypatch, erro, saiu):
    apagados = []

    def apagar(_conexao, evento_id):
        apagados.append(evento_id)
        if erro:
            raise erro

    _google(monkeypatch, CONEXAO, lambda *_: {"id": "ev1"})
    monkeypatch.setattr(rota.google, "apagar", apagar)
    pedido_id = aprovado()
    mundo.enviados.clear()
    assert cancelar("ana", pedido_id).status_code == 200
    assert apagados == ["ev1"] and mundo.tabelas["pedidos_sala"][0]["status"] == "cancelado"
    for _, _, html in mundo.enviados:
        assert ("saiu da agenda" in html) is saiu
        assert ("Não foi possível confirmar a retirada" in html) is not saiu


def test_cancelamento_durante_a_marcacao_na_agenda(mundo, monkeypatch):
    """O aceite em segundo plano cria o evento depois de o pedido já estar cancelado."""
    apagados = []

    def criar(*_):
        assert cancelar("ana", mundo.tabelas["pedidos_sala"][0]["id"]).status_code == 200
        return {"id": "ev1"}

    _google(monkeypatch, CONEXAO, criar)
    monkeypatch.setattr(rota.google, "apagar", lambda _c, e: apagados.append(e))
    pedido_id = na_diretoria()
    mundo.enviados.clear()
    assert responder("julia", pedido_id, "aprovar", **aceite()).status_code == 200
    linha = mundo.tabelas["pedidos_sala"][0]
    assert apagados == ["ev1"] and linha["status"] == "cancelado" and not linha.get("evento_id")
    # só o aviso do cancelamento: nada de "sala reservada" depois dele
    assert para(mundo) == ["gil", "julia"] and all("cancelou" in e[2] for e in mundo.enviados)


def test_cancelado_fica_90_dias_na_lista(mundo):
    mundo.tabelas["pedidos_sala"] = [
        {"id": i, "project_id": None, "solicitante_id": "ana", "titulo": "t", "descricao": "d", "status": "cancelado",
         "inicio": "2025-01-01T10:00:00", "fim": "2025-01-01T11:00:00", "cancelado_em": quando}
        for i, quando in (("velho", "2025-01-01T00:00:00+00:00"), ("recente", "2026-02-01T00:00:00+00:00"))]
    assert [p["id"] for p in como("ana").get("/salas").json()["pedidos"]] == ["recente"]


# ------------------------------------------------------------------ confirmação do resultado

@pytest.mark.parametrize("acao,dados", [("aprovar", aceite()), ("recusar", {"motivo": "Obra"})])
@pytest.mark.parametrize("pid,projeto,quem,destinos", [
    ("ana", "tech", "julia", ["ana", "julia"]),     # o gerente que encaminhou não recebe
    ("ana", None, "marcela", ["ana", "marcela"]),
    ("dono", "tech", "dono", ["dono"]),       # quem pediu não recebe a segunda versão
])
def test_quem_recebe_o_resultado(mundo, acao, dados, pid, projeto, quem, destinos):
    pedido_id = na_diretoria(pid, project_id=projeto)
    mundo.enviados.clear()
    assert responder(quem, pedido_id, acao, **dados).status_code == 200
    assert para(mundo) == destinos


def test_mesma_pessoa_encaminha_e_aprova_recebe_uma_vez(mundo):
    pedido_id = novo(project_id="sem")
    assert responder("dono", pedido_id, "encaminhar").status_code == 200
    mundo.enviados.clear()
    assert responder("dono", pedido_id, "aprovar", **aceite()).status_code == 200
    assert para(mundo) == ["ana", "dono"]
    assert "pedido aprovado" in enviado_para(mundo, "dono") and "Aquário" in enviado_para(mundo, "dono")


# ------------------------------------------------------------------ reserva direta da CTO e da COO

def reservar(pid="julia", **extra):
    dados = {"titulo": "Conselho", "sala": "Aquário", "inicio": f"{QUINTA}T14:00", "fim": f"{QUINTA}T15:00", **extra}
    return como(pid).post("/salas/reservas", json=dados)


def test_quem_reserva_direto(mundo):
    ids = {"operacional": "ana", "gerente": "gil", "lider": "lia", "owner": "dono",
           "cto": "julia", "coo": "marcela", "operacoes": "ops"}
    for n, cargo in enumerate(CARGOS):
        resposta = reservar(ids[cargo], sala=f"Sala {n}")
        assert resposta.status_code == (201 if cargo in ("cto", "coo") else 403), cargo
        assert como(ids[cargo]).get("/salas").json().get("pode_reservar", False) is (cargo in ("cto", "coo"))
    assert len(mundo.tabelas["pedidos_sala"]) == 2


@pytest.mark.parametrize("pid", ["julia", "marcela"])
def test_reserva_nasce_aprovada_e_avisa_so_quem_reservou(mundo, pid):
    resposta = reservar(pid, sala="  Sala   Aquário ")
    assert resposta.status_code == 201, resposta.text
    pedido = resposta.json()
    assert (pedido["status"], pedido["reserva_direta"], pedido["sala"], pedido["projeto_id"], pedido["urgente"],
            pedido["meu"], pedido["respondo_como"], pedido["posso_cancelar"]) == (
        "aprovado", True, "Sala Aquário", None, False, True, None, True)
    assert pedido["inicio"] == pedido["sala_inicio"] == f"{QUINTA}T14:00" and pedido["descricao"] == ""
    linha = mundo.tabelas["pedidos_sala"][0]
    assert linha["diretoria_id"] == linha["solicitante_id"] == pid and linha["sala_chave"] == "sala aquario"
    assert para(mundo) == [pid]
    html = mundo.enviados[0][2]
    assert "A sala foi reservada" in html and "Sala Aquário" in html
    assert "foi aprovado" not in html and "você sugeriu" not in html
    assert mundo.tabelas["audit_log"][-1]["rota"] == "/salas/reservas"


def test_pedido_comum_nao_e_reserva_direta(mundo):
    pedido_id = na_diretoria()
    assert como("ana").get("/salas").json()["pedidos"][0]["reserva_direta"] is False
    assert responder("julia", pedido_id, "aprovar", **aceite()).json()["reserva_direta"] is False


def test_reserva_sem_antecedencia_e_longa(mundo):
    assert reservar(inicio="2026-03-02T10:00", fim="2026-03-02T18:00").status_code == 201


@pytest.mark.parametrize("extra", [
    {"titulo": "  "}, {"sala": "  "}, {"inicio": "2026-03-01T14:00", "fim": "2026-03-01T15:00"},
    {"fim": f"{QUINTA}T14:00"}, {"fim": f"{QUINTA}T13:00"}, {"fim": "2026-03-06T10:00"},
    {"inicio": f"{QUINTA}T14:00Z", "fim": f"{QUINTA}T15:00Z"},
])
def test_reserva_invalida(mundo, extra):
    resposta = reservar(**extra)
    assert resposta.status_code == 422 and isinstance(resposta.json()["detail"], str)
    assert mundo.tabelas["pedidos_sala"] == [] and mundo.enviados == []


def test_reserva_direta_respeita_a_sala_ocupada(mundo):
    pedido_id = na_diretoria()
    assert reservar().status_code == 201
    for resposta in (reservar("marcela", sala=" AQUARIO "),
                     responder("marcela", pedido_id, "aprovar", **aceite())):
        assert (resposta.status_code, resposta.json()["detail"]["codigo"]) == (409, "sala_ocupada")
        assert "Júlia em 05/03/2026" in resposta.json()["detail"]["mensagem"]
    assert reservar("marcela", inicio=f"{QUINTA}T15:00", fim=f"{QUINTA}T16:00").status_code == 201


def test_reserva_direta_recusada_pelo_banco(mundo, monkeypatch):
    def recusa(*_):
        raise APIError({"code": "23P01", "message": "conflicting key value", "details": "", "hint": ""})

    monkeypatch.setattr(rota, "_inserir", recusa)
    resposta = reservar()
    assert (resposta.status_code, resposta.json()["detail"]["codigo"]) == (409, "sala_ocupada")
    assert mundo.enviados == [] and "audit_log" not in mundo.tabelas


def test_reserva_direta_vai_para_a_agenda(mundo, monkeypatch):
    criados = []
    _google(monkeypatch, CONEXAO, lambda _c, corpo_: criados.append(corpo_) or {"id": "e"})
    assert reservar().status_code == 201
    assert (criados[0]["summary"], criados[0]["location"]) == ("Conselho", "Aquário")
    linha = mundo.tabelas["pedidos_sala"][0]
    assert (linha["na_agenda"], linha["evento_id"]) == (True, "e")
    assert "já está na sua agenda" in enviado_para(mundo, "julia")


def test_quem_ve_a_reserva_direta(mundo):
    pedido_id = reservar().json()["id"]
    for pid in ("julia", "marcela", "lia", "dono"):
        assert [p["id"] for p in como(pid).get("/salas").json()["pedidos"]] == [pedido_id], pid
    for pid in ("ana", "gil"):
        assert como(pid).get("/salas").json()["pedidos"] == [], pid


def test_so_quem_reservou_cancela(mundo, monkeypatch):
    apagados = []
    _google(monkeypatch, CONEXAO, lambda *_: {"id": "ev1"})
    monkeypatch.setattr(rota.google, "apagar", lambda _c, e: apagados.append(e))
    pedido_id = reservar().json()["id"]
    for pid in ("marcela", "lia", "dono"):
        assert como(pid).get("/salas").json()["pedidos"][0]["posso_cancelar"] is False
        assert cancelar(pid, pedido_id).status_code == 403, pid
    assert cancelar("ops", pedido_id).status_code == 403
    assert cancelar("ana", pedido_id).status_code == 404  # nem vê
    mundo.enviados.clear()
    pedido = cancelar("julia", pedido_id).json()
    assert (pedido["status"], pedido["reserva_direta"]) == ("cancelado", True)
    assert apagados == ["ev1"] and mundo.enviados == []  # não há mais ninguém a avisar
    assert reservar("marcela").status_code == 201
