"""Ritos dos projetos de Tech pela agenda: o que entra, a situação de cada um, o registro e os avisos."""
from datetime import datetime, timedelta, timezone

import pytest

from routers import ritos as rota
from services import google_agenda as google
from services import relatorio_sprint, ritos, ritos_avisos
from services.agenda_equipe import FUSO
from services.google_agenda import ErroGoogle
from tests.fake_banco import Banco, cliente, ligar
from tests.fake_google import FakeGoogle

TECH, OUTRO, PROD, PTA = (f"0000000{i}-0000-4000-8000-000000000000" for i in range(1, 5))
GER, OP = "ger@citi.org.br", "op@citi.org.br"
AGORA = datetime.now(timezone.utc).replace(microsecond=0)


def _quando(delta, duracao=timedelta(hours=1)):
    ini = (AGORA + delta).astimezone(FUSO)
    return {"start": {"dateTime": ini.isoformat()}, "end": {"dateTime": (ini + duracao).isoformat()}}


def _marca(pid):
    return {"extendedProperties": {"shared": {"docudata_projeto": pid}}}


@pytest.fixture
def amb(monkeypatch, acesso_original):
    monkeypatch.setattr("services.acesso._ids_vinculados_gerente", acesso_original)
    monkeypatch.setenv("GOOGLE_CALENDAR_CLIENT_ID", "cid")
    monkeypatch.setenv("GOOGLE_CALENDAR_CLIENT_SECRET", "segredo")
    inicio = (AGORA - timedelta(days=5)).astimezone(FUSO).date().isoformat()
    b = Banco({
        "projects": [{"id": i, "name": n, "client": "C", "description": "", "subarea": s, "is_delivered": False, "codigo_agenda": c}
                     for i, n, s, c in [(TECH, "Vendas", "dados", "VENDAS"), (OUTRO, "Outro", "dados", "OUTRO"),
                                        (PROD, "Prod", "dev", None), (PTA, "Pta", "pta", None)]],
        "pessoa": [{"id": "id-gerente", "nome": "Gê", "email": GER, "cargo": "gerente"}, {"id": "id-op", "nome": "Opa", "email": OP, "cargo": "operacional"}],
        "projeto_gerentes": [{"project_id": p, "pessoa_id": "id-gerente", "criado_em": "2026-01-01"} for p in (TECH, PROD)],
        "operacionais": [{"id": "op1", "project_id": TECH, "nome": "Opa", "email": OP, "ativo": True}],
        "sprints": [{"project_id": TECH, "numero": 1, "iniciada": True, "data_inicio": inicio, "data_fim": None, "avaliacao_completa_em": None, "created_at": AGORA.isoformat()}],
        google.TABELA: [{"pessoa_id": p, "google_email": e, "token_cifrado": "t", "expirada_em": None, "agenda_liberada_em": "2026-12-01"}
                        for p, e in [("id-gerente", GER), ("id-op", OP)]],
        ritos.TABELA: [], ritos.RELATORIOS: [], "ingestions": [], "generated_docs": [],
    })
    g = FakeGoogle()
    monkeypatch.setattr(google, "_chamar", g.chamar)
    b.google = g
    return ligar(monkeypatch, b)


def _sinc(b, agora=AGORA):
    return ritos.sincronizar(b, [p for p in b.tabelas["projects"] if p["subarea"] == "dados"], agora)


def _ritos(b, pid=TECH):
    return [r for r in b.tabelas[ritos.TABELA] if r["project_id"] == pid]


def _passado(b, **campos):
    b.google.por(GER, **{"summary": "Review", **_marca(TECH), **_quando(timedelta(hours=-3)), **campos})
    _sinc(b)
    return _ritos(b)[-1]


def _url(r):
    return f"/projects/{TECH}/ritos/{r['id']}"


# ---------------------------------------------------------------- o que entra

def test_so_entra_o_que_e_do_projeto(amb):
    g, q = amb.google, _quando(timedelta(days=1))
    g.por(GER, summary="Review", **_marca(TECH), **q)
    g.por(GER, summary="[vendas] Planning", **q)
    for fora in ("Dentista", "Vendas: planning", "Falar de [VENDAS]", "[OUTRO] Daily", "[SEI LÁ] Review"):
        g.por(GER, summary=fora, **q)  # o gerente não é do projeto Outro
    g.por(GER, summary="Reunião de Produto", **_marca(PROD), **q)
    _sinc(amb)
    assert sorted(r["titulo"] for r in amb.tabelas[ritos.TABELA]) == ["Review", "[vendas] Planning"]
    assert {r["project_id"] for r in amb.tabelas[ritos.TABELA]} == {TECH}


def test_ler_de_novo_nao_repete_e_acompanha_mudanca(amb):
    ev = amb.google.por(GER, summary="Review", attendees=[{"email": OP}], **_marca(TECH), **_quando(timedelta(days=1)))
    _sinc(amb)
    escritas = len(amb.escritas)
    _sinc(amb)
    assert len(_ritos(amb)) == 1 and len(amb.escritas) == escritas  # duas agendas, um rito, nada regravado
    ev["summary"] = "Review com o time"
    _sinc(amb)
    assert _ritos(amb)[0]["titulo"] == "Review com o time"


def test_particular_nao_guarda_o_titulo(amb):
    amb.google.por(GER, summary="Planning do assunto sigiloso", visibility="private", **_marca(TECH), **_quando(timedelta(days=1)))
    _sinc(amb)
    assert "sigiloso" not in str(amb.tabelas[ritos.TABELA])


def test_desmarcado_some_so_se_leu_todo_mundo_e_so_se_for_futuro(amb):
    amb.google.por(GER, summary="Review", **_marca(TECH), **_quando(timedelta(days=2)))
    amb.google.por(GER, summary="Planning", **_marca(TECH), **_quando(timedelta(hours=-3)))
    _sinc(amb)
    amb.google.eventos.clear()
    amb.google.falhas[OP] = ErroGoogle("fora")
    assert _sinc(amb)[TECH]["sem_acesso"] == ["Opa"]
    assert not any(r["cancelado"] for r in _ritos(amb))
    amb.google.falhas.clear()
    _sinc(amb)
    assert {r["titulo"]: r["cancelado"] for r in _ritos(amb)} == {"Review": True, "Planning": False}


@pytest.mark.parametrize("titulo, tipo", [
    ("[VENDAS] Daily", "daily"), ("Sprint Planning", "planning"), ("Review da sprint 3", "review"), ("Retrô", "outro"),
    ("Working day", "working_day"), ("Alinhamento com o cliente", "cliente"), ("Papo", "outro"), (None, "outro"),
])
def test_tipo_pelo_titulo(titulo, tipo):
    assert ritos.tipo_pelo_titulo(titulo) == tipo


def test_tipo_trocado_vale_para_a_serie_e_para_as_proximas(amb):
    amb.google.por(GER, summary="Encontro", recurrence=["RRULE:FREQ=WEEKLY"], **_marca(TECH), **_quando(timedelta(days=1)))
    _sinc(amb)
    antes = len(_ritos(amb))
    assert antes > 2 and {r["tipo"] for r in _ritos(amb)} == {"outro"}
    c = cliente("gerente", email=GER)
    assert c.patch(f"{_url(_ritos(amb)[0])}/tipo", json={"tipo": "review"}).status_code == 204
    _sinc(amb, AGORA + timedelta(days=14))
    assert len(_ritos(amb)) > antes and {r["tipo"] for r in _ritos(amb)} == {"review"}


# ---------------------------------------------------------------- situação

def _r(tipo="review", fim=-1, **campos):
    f = AGORA + timedelta(hours=fim)
    return {"tipo": tipo, "inicio": (f - timedelta(hours=1)).isoformat(), "fim": f.isoformat(), "situacao": None, **campos}


@pytest.mark.parametrize("rito, esperado", [
    (_r(fim=5), "marcado"), (_r(fim=-1), "pendente"), (_r(fim=-25), "atrasado"), (_r(fim=-25, situacao="presencial"), "feito"),
    (_r(situacao="nao_aconteceu"), "nao_aconteceu"), (_r("daily", -300), "opcional"), (_r("daily", 2), "marcado"),
])
def test_status(rito, esperado):
    assert ritos.status_do_rito(rito, [], AGORA) == esperado


def test_documento_do_rito_conta_como_feito_so_perto_da_data():
    doc = [{"tipo": "review", "sprint": 1, "quando": AGORA}]
    assert ritos.status_do_rito(_r(fim=-30), doc, AGORA) == "feito"
    assert ritos.status_do_rito(_r(fim=-24 * 15), doc, AGORA) == "atrasado"


def test_itens_obrigatorios_da_sprint_e_daily_fora(amb):
    _passado(amb, summary="Daily")
    d = cliente("gerente", email=GER).get(f"/projects/{TECH}/ritos").json()
    assert d["sprint"] == 1 and d["sem_registro"] == 0 and d["no_prazo_pct"] is None
    assert {i["tipo"]: i["status"] for i in d["itens"]} == {
        "planning": "nao_marcado", "review": "nao_marcado", "working_day": "nao_marcado",
        "avaliacao": "no_fim", "relatorio": "no_fim", "devolutiva": "no_fim", "ata_sprint": "no_fim"}
    assert [r["status"] for r in d["ritos"]] == ["opcional"]


def test_reuniao_registrada_sem_documento_ainda_falta(amb):
    r = _passado(amb)
    c = cliente("gerente", email=GER)
    item = lambda: next(i for i in c.get(f"/projects/{TECH}/ritos").json()["itens"] if i["tipo"] == "review")
    assert item()["status"] == "pendente"
    assert c.post(f"{_url(r)}/registro", data={"situacao": "presencial", "registro": "Aprovamos o painel de vendas inteiro."}).status_code == 201
    assert item()["status"] == "pendente" and "Falta gerar" in item()["detalhe"]
    amb.tabelas["generated_docs"].append({"id": "d", "project_id": TECH, "sprint_number": 1, "doc_type": "review", "created_at": AGORA.isoformat()})
    assert item()["status"] == "feito"


# ---------------------------------------------------------------- registro

@pytest.mark.parametrize("titulo, dados, status", [
    ("Review", {"situacao": "online"}, 422),
    ("Review", {"situacao": "online", "sem_transcricao": "true"}, 422),
    ("Review", {"situacao": "online", "sem_transcricao": "true", "registro": "Aprovamos o painel de vendas."}, 201),
    ("Review", {"situacao": "presencial", "registro": "ok"}, 422),
    ("Review", {"situacao": "nao_aconteceu"}, 422),
    ("Review", {"situacao": "nao_aconteceu", "registro": "Cliente faltou"}, 201),
    ("Working day", {"situacao": "presencial"}, 201),
    ("Working day", {"situacao": "online", "registro": "x" * 30}, 422),
    ("Daily", {"situacao": "online"}, 201),
    ("Review", {"situacao": "talvez"}, 422),
])
def test_registro_pede_o_necessario(amb, titulo, dados, status):
    r = _passado(amb, summary=titulo)
    assert cliente("gerente", email=GER).post(f"{_url(r)}/registro", data=dados).status_code == status
    assert bool(_ritos(amb)[0]["situacao"]) is (status == 201)


def test_transcricao_gera_a_ata_na_sprint_do_rito(amb, monkeypatch):
    r, pedidos = _passado(amb), []

    async def gerar(project, sprint, nome, mime, dados, force):
        pedidos.append((project["id"], sprint, nome, mime, dados))
        return {"id": "doc", "ingestion_id": "ing"}
    monkeypatch.setattr(rota, "gerar_ata", gerar)
    c = cliente("gerente", email=GER)
    enviar = lambda conteudo: c.post(f"{_url(r)}/registro", data={"situacao": "online"}, files={"arquivo": ("call.txt", conteudo)})
    assert enviar(b"\x00\x01").status_code == 422 and not pedidos
    assert enviar("Ana: fechado".encode()).json() == {"documento_id": "doc"}
    assert pedidos == [(TECH, 1, "call.txt", "text/plain", b"Ana: fechado")]
    salvo = _ritos(amb)[0]
    assert (salvo["ingestion_id"], salvo["sem_transcricao"], salvo["registrado_por"]) == ("ing", False, "id-gerente")


def test_falha_ao_gerar_a_ata_nao_marca_como_feito(amb, monkeypatch):
    from fastapi import HTTPException

    async def gerar(*_a):
        raise HTTPException(status_code=422, detail="não parece ata")
    monkeypatch.setattr(rota, "gerar_ata", gerar)
    r = _passado(amb)
    resp = cliente("gerente", email=GER).post(f"{_url(r)}/registro", data={"situacao": "online"}, files={"arquivo": ("a.txt", b"oi")})
    assert resp.status_code == 422 and _ritos(amb)[0]["situacao"] is None


def test_futuro_nao_pode_ter_acontecido(amb):
    amb.google.por(GER, summary="Review", **_marca(TECH), **_quando(timedelta(days=1)))
    _sinc(amb)
    c, u = cliente("gerente", email=GER), f"{_url(_ritos(amb)[0])}/registro"
    assert c.post(u, data={"situacao": "presencial", "registro": "x" * 30}).status_code == 409
    assert c.post(u, data={"situacao": "nao_aconteceu", "registro": "Remarcada"}).status_code == 201


# ---------------------------------------------------------------- vincular a partir do rito

def _meu(c, pid=TECH):
    return c.get(f"/projects/{pid}/ritos/meu-calendario")


def _vincular(c, ev, tipo="review", pid=TECH):
    return c.post(f"/projects/{pid}/ritos/vincular", json={"evento_id": ev, "tipo": tipo})


def test_meu_calendario_so_tem_o_que_eu_criei_e_esta_livre(amb):
    g, q = amb.google, _quando(timedelta(days=1))
    g.por(GER, summary="Papo com o cliente", **q)
    g.por(GER, summary="Já do projeto", **_marca(TECH), **q)
    g.por(GER, summary="[VENDAS] Com código", **q)
    g.por(GER, summary="De outro projeto", **_marca(OUTRO), **q)
    g.por(OP, summary="Da colega", attendees=[{"email": GER}], **q)
    g.por(GER, summary="Longe", **_quando(timedelta(days=60)))
    g.por(GER, summary="Semanal", recurrence=["RRULE:FREQ=WEEKLY"], **_quando(timedelta(days=-6)))
    d = _meu(cliente("gerente", email=GER)).json()
    assert d["configurado"] is True and d["conta"] == {"estado": "conectado", "email": GER}
    assert sorted((e["titulo"], e["do_projeto"], e["recorrente"]) for e in d["eventos"]) == [
        ("Já do projeto", True, False), ("Papo com o cliente", False, False), ("Semanal", False, True), ("[VENDAS] Com código", True, False)]
    assert amb.escritas == []  # só leitura: nada do calendário é guardado


def test_meu_calendario_sem_conexao_ou_expirado(amb):
    conexoes = amb.tabelas[google.TABELA]
    conexoes[0]["agenda_liberada_em"] = None
    c = cliente("gerente", email=GER)
    assert _meu(c).json()["conta"]["estado"] == "sem_permissao"
    conexoes[0]["agenda_liberada_em"] = "2026-12-01"
    amb.google.falhas[GER] = google.ConexaoExpirada()
    d = _meu(c).json()
    assert d["conta"]["estado"] == "expirada" and d["eventos"] == [] and conexoes[0]["expirada_em"]
    conexoes.clear()
    assert _meu(c).json()["conta"]["estado"] == "sem_conexao"
    assert _vincular(c, "ev1").status_code == 409


def test_vincular_marca_no_google_convida_e_ja_aparece_com_o_tipo(amb):
    ev = amb.google.por(GER, summary="Papo com a turma", **_quando(timedelta(days=1)))
    c = cliente("gerente", email=GER)
    assert _vincular(c, ev["id"], "planning").status_code == 204
    assert ev["extendedProperties"]["shared"]["docudata_projeto"] == TECH
    assert {a["email"] for a in ev["attendees"]} == {GER, OP}
    _sinc(amb)  # a leitura seguinte não repete nem troca o tipo escolhido
    assert [(r["titulo"], r["tipo"], r["tipo_manual"]) for r in _ritos(amb)] == [("Papo com a turma", "planning", True)]
    d = c.get(f"/projects/{TECH}/ritos").json()
    assert next(i["status"] for i in d["itens"] if i["tipo"] == "planning") == "marcado"
    mudancas = sum(m == "PATCH" for _, m, *_ in amb.google.chamadas)
    assert _vincular(c, ev["id"], "review").status_code == 204  # de novo: troca o tipo sem reenviar convite
    assert sum(m == "PATCH" for _, m, *_ in amb.google.chamadas) == mudancas and _ritos(amb)[0]["tipo"] == "review"


def test_vincular_serie_vale_para_todas(amb):
    mae = amb.google.por(GER, summary="Encontro", recurrence=["RRULE:FREQ=WEEKLY"], **_quando(timedelta(days=1)))
    c = cliente("gerente", email=GER)
    ocorrencia = _meu(c).json()["eventos"][0]["id"]
    assert ocorrencia != mae["id"] and _vincular(c, ocorrencia, "working_day").status_code == 204
    assert mae["extendedProperties"]["shared"]["docudata_projeto"] == TECH
    _sinc(amb)
    assert len(_ritos(amb)) > 2 and {r["tipo"] for r in _ritos(amb)} == {"working_day"}


def test_vincular_recusa_o_que_nao_pode(amb):
    q = _quando(timedelta(days=1))
    alheio = amb.google.por(OP, summary="Da colega", attendees=[{"email": GER}], **q)["id"]
    de_outro = amb.google.por(GER, summary="Outro", **_marca(OUTRO), **q)["id"]
    meu = amb.google.por(GER, summary="Meu", **q)["id"]
    c = cliente("gerente", email=GER)
    assert _vincular(c, alheio).status_code == 403
    assert _vincular(c, de_outro).status_code == 409
    assert _vincular(c, "nao-existe").status_code == 404
    assert _vincular(c, meu, "retro").status_code == 422
    assert _vincular(c, meu, pid=OUTRO).status_code == 403
    assert _vincular(c, meu, pid=PROD).status_code == 409
    for outro in (cliente("operacional", "id-op", OP), cliente("cto")):
        assert _vincular(outro, meu).status_code == 403
    assert _meu(cliente("operacional", "id-op", OP)).status_code == 403
    assert _ritos(amb) == [] and not any(m == "PATCH" for _, m, *_ in amb.google.chamadas)


# ---------------------------------------------------------------- quem pode e o que falta

def test_acesso(amb):
    r = _passado(amb)
    g = cliente("gerente", email=GER)
    assert g.get(f"/projects/{OUTRO}/ritos").status_code == 403
    amb.tabelas["operacionais"].append({"id": "op2", "project_id": OUTRO, "nome": "Gê", "email": GER, "ativo": True})
    assert g.get(f"/projects/{OUTRO}/ritos").status_code == 403  # nesse, é só da equipe
    assert g.get(f"/projects/{PROD}/ritos").status_code == 409  # só Tech
    assert g.post(f"/projects/{PROD}/ritos/{r['id']}/registro", data={"situacao": "presencial"}).status_code == 409
    assert g.get("/acompanhamento/ritos").status_code == 403
    assert cliente("operacional", "id-op", OP).get(f"/projects/{TECH}/ritos").status_code == 403
    cto = cliente("cto")
    assert cto.get(f"/projects/{TECH}/ritos").status_code == 200
    assert cto.post(f"{_url(r)}/registro", data={"situacao": "nao_aconteceu", "registro": "motivo"}).status_code == 403
    assert _ritos(amb)[0]["situacao"] is None


def test_painel_da_lideranca_so_tech_em_andamento(amb):
    _passado(amb)
    d = cliente("lider").get("/acompanhamento/ritos").json()["projetos"]
    assert [(p["nome"], p["sem_registro"], p["gerentes"]) for p in d] == [("Vendas", 1, ["Gê"]), ("Outro", 0, [])]
    _ritos(amb)[0].update(inicio=(AGORA - timedelta(days=23)).isoformat(), fim=(AGORA - timedelta(days=22)).isoformat())
    assert cliente("lider").get("/acompanhamento/ritos").json()["projetos"][0]["tres_semanas"] is True


def test_percentual_no_prazo_ignora_o_que_ja_estava_vencido(amb):
    r = _passado(amb, **_quando(timedelta(days=-3)))
    pct = lambda: ritos.resumo(ritos.carregar(amb, [TECH])[TECH], AGORA)["no_prazo_pct"]
    assert pct() is None
    r["created_at"] = (AGORA - timedelta(days=4)).isoformat()
    assert pct() == 0
    r.update(situacao="presencial", registrado_em=r["fim"])
    assert pct() == 100


def test_codigo_do_projeto(amb):
    c = cliente("gerente", email=GER)
    por = lambda v: c.put(f"/projects/{TECH}/ritos/codigo", json={"codigo": v})
    assert por("loja-1").json() == {"codigo": "LOJA-1"}
    assert (por("outro").status_code, por("a b").status_code, por(None).status_code) == (409, 422, 200)


@pytest.mark.parametrize("ausente", [ritos.TABELA, ritos.RELATORIOS, "projects.codigo_agenda"])
def test_sem_a_migracao_responde_503_e_a_rotina_nao_quebra(amb, ausente):
    amb.ausentes.add(ausente)
    r = cliente("gerente", email=GER).get(f"/projects/{TECH}/ritos")
    assert r.status_code == 503 and "v44" in r.json()["detail"]
    ritos_avisos.verificar_ritos()


def test_google_fora_mostra_o_que_ja_estava_guardado(amb):
    _passado(amb)
    amb.google.falhas.update({GER: ErroGoogle("x"), OP: ErroGoogle("x")})
    d = cliente("gerente", email=GER).get(f"/projects/{TECH}/ritos?sincronizar=true").json()
    assert len(d["ritos"]) == 1 and d["sem_acesso"] == ["Gê", "Opa"]


# ---------------------------------------------------------------- relatório da sprint

REL = f"/projects/{TECH}/sprints/1/relatorio"
BOLETIM = "Sprint boa, mas a homologação atrasou por acesso do cliente."
OPA = {"id": "op1", "forte": "Destravou a integração com o ERP.", "melhorar": "Avisar do bloqueio no mesmo dia.", "acao": "", "lideranca": "SEGREDO: anda desmotivada"}


@pytest.fixture
def correio(monkeypatch):
    enviados = []
    monkeypatch.setattr(relatorio_sprint, "send_email", lambda para, assunto, html: enviados.append((para, assunto, html)))
    return enviados


@pytest.fixture
def fechada(amb):
    fim = (AGORA - timedelta(hours=2)).isoformat()
    amb.tabelas["sprints"][0].update(id="s1", avaliacao_completa_em=fim)
    amb.tabelas["pessoa"].append({"id": "l", "nome": "Líder", "email": "lider@citi.org.br", "cargo": "lider"})
    amb.tabelas["pontuacao_operacional_sprint"] = [_pontos("op1", 16, 16, 2.5)]
    return amb


def _pontos(op, feitos, alocados, gerente, projeto=TECH, sprint="s1"):
    fim = (AGORA - timedelta(hours=2)).isoformat()
    return {"operacional_id": op, "sprint_id": sprint, "projeto_id": projeto, "sprint_fim": fim, "finalizado_em": fim, "regua_versao": 2,
            "gerente_media": gerente, "entrega_pontos_concluidos": feitos, "entrega_pontos_alocados": alocados, "entrega_pontos_penalizados": 0,
            "qualidade_reaberturas": 1, "qualidade_tasks_concluidas": 4}


def _enviar(c, para=None, texto=BOLETIM, **opa):
    return c.put(REL, json={"texto": texto, "pessoas": [{**OPA, **opa}], "enviar": para})


def test_rascunho_e_so_de_quem_escreve(fechada, correio):
    g, lider = cliente("gerente", email=GER), cliente("lider", email="lider@citi.org.br")
    assert _enviar(g, forte="", melhorar="", texto="").status_code == 200  # rascunho aceita pela metade
    assert _enviar(g).status_code == 200 and correio == []
    assert g.get(REL).json()["pessoas"][0]["lideranca"].startswith("SEGREDO")
    r = lider.get(REL).json()
    assert (r["texto"], r["pessoas"], r["pode_escrever"], r["enviado_lideranca_em"]) == ("", [], False, None)
    assert _enviar(lider).status_code == 403
    assert len(fechada.tabelas[ritos.RELATORIOS]) == 1


def test_enviar_para_a_lideranca(fechada, correio):
    g = cliente("gerente", email=GER)
    assert _enviar(g, "lideranca", texto="").status_code == 422
    faltou = _enviar(g, "lideranca", melhorar="")
    assert faltou.status_code == 422 and "Opa" in faltou.json()["detail"]
    assert _enviar(g, "lideranca", texto="Linha.\n" * 1000).json() == {"avisados": 1, "sem_email": []}  # sem limite de linhas
    assert [e[0] for e in correio] == ["lider@citi.org.br"] and "SEGREDO" not in str(correio)
    _enviar(g, texto="mudei depois")
    p = cliente("lider").get("/acompanhamento/ritos").json()["projetos"]
    r = next(x for x in p if x["id"] == TECH)["relatorio"]
    assert r["texto"].startswith("Linha.")  # editar não muda o que já foi enviado
    assert r["pessoas"][0]["lideranca"].startswith("SEGREDO") and r["pessoas"][0]["divergencia"] == "Entrega alta e avaliação do gerente baixa"
    assert cliente("operacional", "id-op", OP).get("/perfil/relatorios").json() == {"relatorios": []}


def test_enviar_para_o_operacional_leva_so_o_que_e_dele(fechada, correio):
    g, op = cliente("gerente", email=GER), cliente("operacional", "id-op", OP)
    assert _enviar(g, "operacional", acao="Parear com o tech lead").json() == {"avisados": 1, "sem_email": []}
    assert [e[0] for e in correio] == [OP]
    resposta = op.get("/perfil/relatorios")
    r = resposta.json()["relatorios"][0]
    assert (r["projeto"], r["sprint"], r["forte"], r["acao"]) == ("Vendas", 1, OPA["forte"], "Parear com o tech lead")
    assert [(i["nome"], i["valor"], i["media"]) for i in r["indicadores"]] == [("Entrega", 100.0, None), ("Qualidade", 75.0, None), ("Avaliação do gerente", 2.5, None)]
    for proibido in ("SEGREDO", "divergencia", BOLETIM, "score", "peso"):
        assert proibido not in resposta.text + str(correio), proibido
    assert _enviar(g, "operacional", acao="Parear com o tech lead").json()["avisados"] == 0  # nada mudou, ninguém é avisado de novo
    assert cliente("operacional", "x", "outra@citi.org.br").get("/perfil/relatorios").json() == {"relatorios": []}


def test_tasks_que_explicam_os_numeros_sao_so_as_da_pessoa(fechada, correio):
    t = lambda i, dono, coluna: {"id": i, "project_id": TECH, "sprint_id": "s1", "titulo": f"Task {i}", "pontos": 3, "coluna_kanban": coluna, "operacional_id": dono, "extra": False}
    fechada.tabelas["tasks"] = [t("a", "op1", "concluida"), t("b", "op1", "em_andamento"), t("c", "outro", "em_andamento")]
    fechada.tabelas["pontuacao_operacional_sprint"] = [_pontos("op1", 3, 6, 4)]
    assert _enviar(cliente("gerente", email=GER), "operacional").status_code == 200
    r = cliente("operacional", "id-op", OP).get("/perfil/relatorios").json()["relatorios"][0]
    assert sorted((x["titulo"], x["o_que"]) for x in r["tasks"]) == [("Task a", "Concluída"), ("Task b", "Não concluída na sprint")]


def test_operacional_so_depois_da_avaliacao_e_avisa_quem_nao_tem_email(fechada, correio):
    g = cliente("gerente", email=GER)
    fechada.tabelas["operacionais"][0]["email"] = None
    assert _enviar(g, "operacional").json() == {"avisados": 0, "sem_email": ["Opa"]}
    fechada.tabelas["sprints"][0]["avaliacao_completa_em"] = None
    assert _enviar(g, "operacional").status_code == 409


def test_media_da_tech_so_com_cinco_pessoas(fechada):
    for i in range(2, 6):
        fechada.tabelas["operacionais"].append({"id": f"b{i}", "project_id": OUTRO, "nome": f"B{i}", "email": f"b{i}@x", "ativo": True})
        fechada.tabelas["pontuacao_operacional_sprint"].append(_pontos(f"b{i}", 8, 16, 4, OUTRO, "s9"))
    fechada.tabelas["pontuacao_operacional_sprint"].append(_pontos("dev", 0, 16, 0, PROD, "s8"))  # Produto não entra
    ind = lambda: relatorio_sprint.numeros(fechada, "s1", ["op1"])["op1"]["indicadores"]
    assert [i["media"] for i in ind()] == [60.0, 75.0, 3.7]
    fechada.tabelas["pontuacao_operacional_sprint"].pop(1)
    assert [i["media"] for i in ind()] == [None, None, None]


def test_relatorio_acesso(fechada):
    g = cliente("gerente", email=GER)
    for cargo, status in [("cto", 200), ("lider", 200), ("operacoes", 403), ("operacional", 403)]:
        assert cliente(cargo, email=OP if cargo == "operacional" else None).get(REL).status_code == status, cargo
    assert _enviar(cliente("cto")).status_code == 403
    assert g.get(REL.replace(TECH, PROD)).status_code == 409
    assert g.get(REL.replace("/1/", "/9/")).status_code == 404
    fechada.tabelas["projeto_gerentes"] = []
    assert _enviar(cliente("lider")).status_code == 200  # sem gerente no projeto, o líder escreve


def test_o_que_ficou_devendo_continua_depois_que_a_seguinte_comeca(amb, correio):
    c = cliente("gerente", email=GER)
    itens = lambda: [(i["nome"], i["status"]) for i in c.get(f"/projects/{TECH}/ritos").json()["itens"] if i.get("sprint")]
    s = amb.tabelas["sprints"][0]
    s.update(id="s1", avaliacao_completa_em=(AGORA - timedelta(hours=2)).isoformat())
    assert itens() == [("Avaliação semanal", "feito"), ("Relatório para a liderança", "pendente"),
                       ("Relatório para o operacional", "pendente"), ("Ata da sprint para o cliente", "pendente")]
    amb.tabelas["sprints"].append({**s, "id": "s2", "numero": 2, "data_inicio": None, "avaliacao_completa_em": None})
    s["avaliacao_completa_em"] = (AGORA - timedelta(hours=30)).isoformat()
    devendo = [("Relatório para a liderança · Sprint 1", "atrasado"), ("Relatório para o operacional · Sprint 1", "pendente"), ("Ata da sprint para o cliente · Sprint 1", "atrasado")]
    assert itens()[4:] == devendo
    _enviar(c, "lideranca")
    assert itens()[4:] == devendo[1:]


# ---------------------------------------------------------------- avisos

@pytest.fixture
def emails(monkeypatch):
    enviados = []
    monkeypatch.setattr(ritos_avisos, "send_email", lambda para, assunto, html: enviados.append((para, assunto, html)))
    return enviados


def _avisar(b, agora=AGORA):
    ritos_avisos._avisar(b, [p for p in b.tabelas["projects"] if p["subarea"] == "dados"], agora)


def test_aviso_so_para_o_gerente_uma_vez_e_outro_no_atraso(amb, emails):
    _passado(amb, summary="Review <b>", conferenceData={"x": 1})
    _avisar(amb)
    _avisar(amb)
    assert [e[0] for e in emails] == [GER] and "transcrição" in emails[0][2] and "&lt;b&gt;" in emails[0][2]
    _avisar(amb, AGORA + timedelta(hours=30))
    _avisar(amb, AGORA + timedelta(hours=60))
    assert len(emails) == 2


def test_daily_registrada_recente_e_antiga_nao_avisam(amb, emails):
    _passado(amb, summary="Daily")
    _passado(amb, **_quando(timedelta(minutes=-90)))  # acabou há meia hora
    feito = _passado(amb)
    feito["situacao"] = "presencial"
    _passado(amb, **_quando(timedelta(days=-6)))  # já era antiga quando foi lida
    _avisar(amb)
    assert emails == []


def test_email_que_falha_tenta_de_novo(amb, monkeypatch):
    def falha(*_a):
        raise RuntimeError("smtp")
    monkeypatch.setattr(ritos_avisos, "send_email", falha)
    _passado(amb)
    _avisar(amb)
    assert _ritos(amb)[0]["avisos"] == 0
