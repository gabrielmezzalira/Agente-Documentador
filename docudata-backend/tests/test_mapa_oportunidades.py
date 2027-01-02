"""Mapa de oportunidades: quem vê e altera o quê, pedidos da Review, oportunidade de vários projetos e o agente."""
import json
from datetime import timedelta
from types import SimpleNamespace

import pytest

from models import cs_agente as m
from routers import sprint_docs
from services import mapa_oportunidades as mapa
from services.cs_agente import comum, drive, modelo, oportunidades
from tests.fake_banco import cliente, ligar
from tests.fake_supabase import FakeClient

P1, P2, P3, PTA, LIVRE = (f"0000000{i}-0000-4000-8000-000000000000" for i in range(1, 6))
GER, GER2, LID, OP, OP2, LIDG = (f"2000000{i}-0000-4000-8000-000000000000" for i in range(1, 7))
AGORA = comum.agora_utc().replace(microsecond=0)
DOR = "A equipe confere o fechamento em planilha em cada área e refaz a conta quando os valores não batem."
GANHO = "O fechamento passa a ter um valor só para as áreas, e a equipe deixa de refazer a conferência no fim do mês."
CAMPOS = {"titulo": "Fechamento único", "dor": DOR, "ganho": GANHO, "impactados": ["departamento"], "tipo": "projeto"}
T = comum.OPORTUNIDADES


def _ha(**k):
    return (AGORA - timedelta(**k)).isoformat()


@pytest.fixture
def b(monkeypatch, acesso_original):
    """P1 e P2: mesma cliente, gerentes diferentes. P3: gerenciado por um líder. LIVRE: sem gerente."""
    projeto = lambda i, n, c, s="dados", **x: {"id": i, "name": n, "client": c, "description": "", "subarea": s, "is_delivered": False, "created_at": _ha(days=10), **x}  # noqa: E731
    monkeypatch.setattr("services.acesso._ids_vinculados_gerente", acesso_original)  # o vínculo de verdade: é o que está em teste
    fake = FakeClient({
        "projects": [projeto(P1, "Vendas", "ARA"), projeto(P2, "Estoque", "Ara ", "dev"), projeto(P3, "Do líder", "Beto"), projeto(PTA, "Seletivo", "X", "pta"), projeto(LIVRE, "Sem gerente", "Caio")],
        "pessoa": [{"id": i, "nome": n, "email": f"{i[:8]}@citi.org.br", "cargo": c} for i, n, c in
                   [(GER, "Gê", "gerente"), (GER2, "Téo", "gerente"), (LID, "Bia", "lider"), (OP, "Davi", "operacional"), (OP2, "Sofia", "operacional"), (LIDG, "Lia", "lider")]],
        "projeto_gerentes": [{"project_id": p, "pessoa_id": g, "criado_em": "2026-01-01"} for p, g in [(P1, GER), (P2, GER2), (P3, LIDG), (PTA, GER)]],
        "operacionais": [{"id": f"{o[:8]}-{p[:8]}", "project_id": p, "email": f"{o[:8]}@citi.org.br", "ativo": True} for o in (OP, OP2) for p in (P1, LIVRE, PTA)],
        T: [],
    })
    return ligar(monkeypatch, fake)


CARGO = {GER: "gerente", GER2: "gerente", LID: "lider", LIDG: "lider", OP: "operacional", OP2: "operacional"}


def _como(quem):
    return cliente(CARGO.get(quem, quem), quem if quem in CARGO else None, f"{quem[:8]}@citi.org.br" if quem in CARGO else None)


def _criar(quem, projeto=P1, **x):
    return _como(quem).post(f"/projects/{projeto}/oportunidades", json={**CAMPOS, **x})


def _lista(quem, projeto=P1):
    return _como(quem).get(f"/projects/{projeto}/oportunidades").json()


def _ids(quem, projeto=P1):
    return [o["id"] for o in _lista(quem, projeto)["itens"]]


def _acao(quem, o, acao, metodo="post", **corpo):
    atual = next(x for x in mapa.get_cliente_de_teste[T] if x["id"] == o["id"])
    return getattr(_como(quem), metodo)(f"/oportunidades/{o['id']}/{acao}", json={"versao": atual["versao"], **corpo})


@pytest.fixture(autouse=True)
def _tabelas(b, monkeypatch):
    monkeypatch.setattr(mapa, "get_cliente_de_teste", b.tables, raising=False)


# ---------------------------------------------------------------- registro

@pytest.mark.parametrize("quem,estado", [(OP, "sugerida"), (GER, "validada"), (LID, "validada")])
def test_quem_registra_e_como_entra(b, quem, estado):
    r = _criar(quem)
    assert r.status_code == 201 and r.json()["estado"] == estado
    o = b.tables[T][0]
    assert (o["origem"], o["autor_id"], o["project_id"]) == ("manual", quem, P1) and o["historico"][0]["por"] == quem
    # o tipo do operacional é sugestão; o do gerente e o do CS já vale
    assert (o["tipo"], o["tipo_sugerido"]) == ((None, "projeto") if quem == OP else ("projeto", None))
    assert not any(o.get(c) for c in ("fatos", "padrao", "interpretacao", "confianca", "pergunta_ao_cliente"))


@pytest.mark.parametrize("quem", ["cto", "coo", "operacoes", GER2])
def test_quem_nao_registra(b, quem):
    assert _criar(quem).status_code == 403 and not b.tables[T]


@pytest.mark.parametrize("campo", ["dor", "ganho"])
def test_texto_curto_e_recusado_no_backend(b, campo):
    for texto in ("curto", "x" * 79, "a" + " " * 200):
        r = _criar(GER, **{campo: texto})
        assert r.status_code == 422 and r.json()["detail"] == mapa.CURTO
    assert _criar(GER, **{campo: "x" * 80}).status_code == 201


@pytest.mark.parametrize("falta", [{"titulo": " "}, {"impactados": []}, {"tipo": None}])
def test_campos_obrigatorios(b, falta):
    assert _criar(OP, **falta).status_code == 422


def test_ainda_nao_sei_e_so_do_operacional(b):
    assert _criar(OP, tipo="a_definir").status_code == 201
    assert _criar(GER, tipo="a_definir").status_code == 422 and _criar(LID, tipo="a_definir").status_code == 422


@pytest.mark.parametrize("quem", [GER, LID, OP, "cto"])
def test_pta_fica_fora(b, quem):
    assert _criar(quem, PTA).status_code in (403, 404) and _como(quem).get(f"/projects/{PTA}/oportunidades").status_code in (403, 404)


# ---------------------------------------------------------------- o que cada um vê

def test_cada_perfil_ve_o_que_lhe_cabe(b):
    minha, outra, validada = _criar(OP).json(), _criar(OP2).json(), _criar(GER, titulo="Portal").json()
    assert _ids(OP) == [minha["id"]] and set(_ids(GER)) == {minha["id"], outra["id"], validada["id"]}
    assert _como("operacoes").get(f"/projects/{P1}/oportunidades").status_code == 403  # não acessa a área de CS
    for quem in (LID, "cto", "coo"):
        r = _lista(quem)
        assert [o["id"] for o in r["itens"]] == [validada["id"]] and r["aguardando"]["total"] == 2 and r["aguardando"]["mais_antiga"]
    assert _como(GER2).get(f"/projects/{P1}/oportunidades").status_code == 403
    assert _lista(OP)["aguardando"]["total"] == 0


def test_operacional_ve_status_e_motivo_mas_nao_o_que_e_do_cs(b):
    o = _criar(OP).json()
    assert _acao(GER, o, "descartar", motivo="Cabe no período atual").status_code == 200
    vista = _lista(OP)["itens"][0]
    assert vista["estado"] == "descartada" and vista["motivo_descarte"] == "Cabe no período atual"
    assert not {"valor_fechado", "proximo_passo", "fatos", "historico"} & set(vista)


def test_cs_nao_ve_nem_toca_no_que_o_gerente_nao_validou(b):
    o = _criar(OP).json()
    assert _acao(LID, o, "validar", **CAMPOS).status_code == 404 and _acao(LID, o, "descartar", motivo="x").status_code == 404
    _acao(GER, o, "descartar", motivo="Não procede")
    assert _ids(LID) == [] and _acao(LID, o, "recuperar").status_code == 404


def test_validar_sem_gerente_e_so_do_cs():
    assert [mapa.Perfil("x", cs=True, tem_gerente=t).valida for t in (True, False)] == [False, True]
    assert not mapa.Perfil("x", observa=True, tem_gerente=False).valida and not mapa.Perfil("x", operacional=True, tem_gerente=False).valida


# ---------------------------------------------------------------- validação

def test_gerente_completa_e_valida(b):
    o = _criar(OP, tipo="a_definir").json()
    assert _acao(GER, o, "validar", **{**CAMPOS, "tipo": "a_definir"}).status_code == 422
    r = _acao(GER, o, "validar", **{**CAMPOS, "tipo": "retainer", "quem_impacta": "TI"})
    assert r.status_code == 200 and (r.json()["tipo"], r.json()["tipo_sugerido"]) == ("retainer", "a_definir")
    assert [h["para"] for h in b.tables[T][0]["historico"]] == ["sugerida", "validada"] and b.tables[T][0]["historico"][1]["por"] == GER
    assert _ids(LID) == [o["id"]]


@pytest.mark.parametrize("quem", [OP, OP2, GER2, "cto", "operacoes"])
def test_quem_nao_valida_nem_descarta(b, quem):
    o = _criar(OP).json()
    assert _acao(quem, o, "validar", **CAMPOS).status_code in (403, 404)
    assert _acao(quem, o, "descartar", motivo="x").status_code in (403, 404)
    assert b.tables[T][0]["estado"] == "sugerida"


def test_sem_gerente_vinculado_o_cs_valida(b):
    o = _criar(OP, LIVRE).json()
    assert _ids(LID, LIVRE) == [o["id"]] and _lista(LID, LIVRE)["perfil"]["tem_gerente"] is False
    assert _acao(LID, o, "validar", **CAMPOS).status_code == 200


def test_gerente_que_perdeu_o_cargo_nao_trava_o_projeto(b):
    next(p for p in b.tables["pessoa"] if p["id"] == GER)["cargo"] = "operacional"
    o = _criar(OP).json()
    assert _acao(LID, o, "validar", **CAMPOS).status_code == 200


def test_lider_vinculado_valida_so_no_projeto_dele(b):
    o = _criar(LIDG, P3).json()
    b.tables[T].append({**b.tables[T][0], "id": P1[:-1] + "9", "estado": "sugerida", "validada_em": None, "versao": 1})
    assert len(_ids(LIDG, P3)) == 2 and _ids(LID, P3) == [o["id"]]
    assert _acao(LID, b.tables[T][1], "validar", **CAMPOS).status_code == 404
    assert _acao(LIDG, b.tables[T][1], "validar", **CAMPOS).status_code == 200
    assert _acao(LIDG, _criar(OP).json(), "validar", **CAMPOS).status_code == 404


def test_descarte_pede_motivo_e_da_para_recuperar(b):
    o = _criar(OP).json()
    assert _acao(GER, o, "descartar", motivo="  ").status_code == 422
    assert _acao(GER, o, "descartar", motivo="Não procede").status_code == 200
    assert _acao(OP, o, "recuperar").status_code == 403
    r = _acao(GER, o, "recuperar").json()
    assert r["estado"] == "sugerida" and r["motivo_descarte"] is None
    assert [h["para"] for h in b.tables[T][0]["historico"]] == ["sugerida", "descartada", "sugerida"]


# ---------------------------------------------------------------- andamento

def _andar(quem, o, **x):
    return _acao(quem, o, "andamento", "patch", **x)


def test_depois_de_validada_so_o_cs_altera(b):
    o = _criar(GER).json()
    for quem in (GER, OP, "cto", "operacoes"):
        assert _andar(quem, o, estado="apresentada").status_code in (403, 404)
        assert _acao(quem, o, "descartar", motivo="x").status_code in (403, 404)
    r = _andar(LID, o, estado="apresentada", proximo_passo="Levar à call", prazo="2027-01-08").json()
    assert (r["estado"], r["proximo_passo"], r["prazo"]) == ("apresentada", "Levar à call", "2027-01-08")
    assert _andar(LID, o, prazo=None).json()["prazo"] is None and b.tables[T][0]["proximo_passo"] == "Levar à call"


def test_valor_fechado_so_em_negociacao_e_some_se_voltar(b):
    o = _criar(LID).json()
    assert _andar(LID, o, valor_fechado=1000).status_code == 422
    assert _andar(LID, o, estado="negociacao", valor_fechado=12500.5).json()["valor_fechado"] == 12500.5
    assert _andar(LID, o, valor_fechado=-1).status_code == 422
    assert _andar(LID, o, estado="qualificada").json()["valor_fechado"] is None
    h = b.tables[T][0]["historico"]
    assert [x["para"] for x in h] == ["validada", "negociacao", "qualificada"] and h[1]["mudou"] == {"valor_fechado": 12500.5} and h[1]["por"] == LID


def test_cs_descarta_e_recupera_na_etapa_em_que_estava(b):
    o = _criar(LID).json()
    _andar(LID, o, estado="qualificada")
    assert _acao(LID, o, "descartar", motivo="O cliente desistiu").status_code == 200
    assert _andar(LID, o, estado="apresentada").status_code == 409 and _acao(GER, o, "recuperar").status_code == 403
    assert _acao(LID, o, "recuperar").json()["estado"] == "qualificada"


def test_tela_velha_nao_sobrescreve_a_mudanca_de_outra_pessoa(b):
    o = _criar(LID).json()
    _andar(LID, o, estado="apresentada")
    r = _como(LID).patch(f"/oportunidades/{o['id']}/andamento", json={"versao": 1, "estado": "validada"})
    assert r.status_code == 409 and b.tables[T][0]["estado"] == "apresentada"


def test_sem_a_v46_responde_503(b, monkeypatch):
    tabela = b.table
    def sem(nome):
        if nome == T:
            raise Exception(f"PGRST205: Could not find the table 'public.{T}'")
        return tabela(nome)
    monkeypatch.setattr(b, "table", sem)
    assert _como(GER).get(f"/projects/{P1}/oportunidades").status_code == 503
    assert mapa.da_review(b, {"id": GER}, P1, 1, "x", [{"descricao": "Relatório em PDF"}]) == 0


# ---------------------------------------------------------------- Review

@pytest.fixture
def review(b, monkeypatch):
    async def gerar(**_):
        if review_falha:
            raise RuntimeError("geração caiu")
        return {"id": "doc", "content": "ok", "created_at": AGORA.isoformat()}
    review_falha = []
    monkeypatch.setattr(sprint_docs, "_run_generation", gerar)
    monkeypatch.setattr(sprint_docs, "get_gemini_api_key", lambda: "k")
    monkeypatch.setattr(sprint_docs, "ensure_sprint_row", lambda *_: None)
    monkeypatch.setattr(sprint_docs.gatilhos, "agendar", lambda *a, **k: None)
    sprint_docs.limiter.enabled = False

    def enviar(*pedidos, quem=GER, projeto=P1, sprint=1):
        return _como(quem).post("/sprint-docs/review", data={
            "projeto_id": projeto, "sprint_numero": sprint, "observacoes": "ok", "percepcao_cliente": "bom", "sinal_satisfacao": "Neutro / sem sinal", "squad": "s",
            "periodo_inicio": "2026-12-01", "periodo_fim": "2026-12-14", "subarea": "dados", "percentual_itens_prontos": "100%",
            "itens_planejados_entregues": json.dumps([{"item": "a", "entregue": "S"}]), "sem_itens_proxima_sprint": True,
            "pedidos_fora_escopo_itens": json.dumps([{"data": "10/12", "descricao": p, "status": "Insistência"} for p in pedidos]), "sem_pedidos_fora_escopo": not pedidos})
    yield SimpleNamespace(enviar=enviar, falha=review_falha)
    sprint_docs.limiter.enabled = True


def test_pedidos_da_review_viram_sugestoes_e_reenviar_nao_duplica(b, review):
    assert review.enviar("Relatório em PDF", "App no celular").status_code == 201
    assert [o["titulo"] for o in b.tables[T]] == ["Relatório em PDF", "App no celular"]
    o = b.tables[T][0]
    assert (o["origem"], o["estado"], o["cliente_falou"], o["ganho"], o["tipo"]) == ("review", "sugerida", True, "", None)
    review.enviar("Relatório em PDF", "  relatório em pdf. ", "App no celular", "Alerta por e-mail")
    assert [o["titulo"] for o in b.tables[T]] == ["Relatório em PDF", "App no celular", "Alerta por e-mail"]
    _acao(GER, o, "descartar", motivo="Cabe no contrato")
    review.enviar("Relatório em PDF")
    assert len(b.tables[T]) == 3
    assert _acao(GER, b.tables[T][1], "validar", **{**CAMPOS, "dor": "App no celular"}).status_code == 422  # completar é na validação


def test_review_antiga_nao_e_importada(b, review):
    b.tables["ingestions"] = [{"id": "antiga", "project_id": P1, "sprint_number": 1, "tipo_documentacao": "review", "extracted_content": {"campos_review": {"pedidos_fora_escopo_itens": [{"descricao": "Pedido velho"}]}}}]
    review.enviar("Pedido velho", "Pedido novo")
    assert [o["titulo"] for o in b.tables[T]] == ["Pedido novo"]


def test_geracao_que_falha_e_reenviada_nao_perde_nem_duplica(b, review):
    review.falha.append(1)
    with pytest.raises(RuntimeError):
        review.enviar("Relatório em PDF")
    review.falha.clear()
    assert review.enviar("Relatório em PDF").status_code == 201 and len(b.tables[T]) == 1


def test_review_do_pta_e_sem_pedidos_nao_criam(b, review):
    review.enviar("Algo", projeto=PTA)
    review.enviar()
    assert not b.tables[T]


# ---------------------------------------------------------------- agente e vários projetos

def _fato(texto, *projetos):
    return {"texto": texto, "fontes": [{"tipo": "cs_documento", "id": "x", "data": "2026-12-01", "rotulo": f"{'Vendas' if p == P1 else 'Estoque'}: Contrato secreto", "project_id": p} for p in projetos]}


def _do_agente(b, dono, base, fatos, **x):
    o = mapa.nova(dono, "agente", "sugerida", None, AGORA, **{**CAMPOS, "tipo": None}, cliente_falou=False, tipo_sugerido="aditivo", fatos=fatos, padrao=1, interpretacao="i", pergunta_ao_cliente="p?", confianca="media")
    b.tables[T].append({**o, "projetos_base": base, **x})
    return b.tables[T][-1]


def test_oportunidade_de_varios_projetos_e_um_registro_so(b):
    o = _do_agente(b, P1, [P1, P2], [_fato("Vendas usa planilha.", P1), _fato("Estoque também.", P2)])
    assert _ids(GER) == [o["id"]] and _ids(GER2, P2) == []  # quem valida é o gerente do projeto dela
    assert _ids(LID) == [] and _ids(LID, P2) == []
    assert _acao(GER2, o, "validar", **CAMPOS).status_code == 403
    assert _acao(GER, o, "validar", **CAMPOS).json()["tipo_sugerido"] == "aditivo"
    for p in (P1, P2):
        item = _lista(LID, p)["itens"][0]
        assert item["id"] == o["id"] and item["projetos"] == ["Vendas", "Estoque"] and item["projeto"] == "Vendas"
    _andar(LID, o, estado="apresentada")
    assert _lista(LID, P2)["itens"][0]["estado"] == "apresentada" and len(b.tables[T]) == 1


def _f(tipo, doc_id, pid, rotulo="Estoque: Entrevista"):
    return {"tipo": tipo, "id": doc_id, "data": "2026-12-01", "rotulo": rotulo, "project_id": pid}


@pytest.fixture
def com_fontes(b):
    """Uma oportunidade do P1 com um fato por tipo de fonte, todas do P2, onde o gerente do P1 não está."""
    arquivos = {f"{P2}/{OP}.pdf": b"%PDF do CS", "ct.docx": b"PK contrato"}
    b.storage = SimpleNamespace(from_=lambda _b: SimpleNamespace(download=lambda c: arquivos[c]))
    b.tables |= {
        "cs_documentos": [{"id": OP, "project_id": P2, "extensao": "pdf"}],
        "projeto_documentos_contrato": [{"id": OP2, "project_id": P2, "tipo": "contrato", "extensao": "docx", "caminho": "ct.docx"}],
        comum.EXTRACOES: [{"id": "e", "origem": "drive_arquivo", "documento_id": LID, "project_id": P2, "texto": "Texto da entrevista"}],
        "ingestions": [{"id": GER, "project_id": P2, "extracted_content": {"resumo": "Review boa", "decisoes": ["Usar planilha"], "_interno": "x", "itens": [{"item": "a", "prazo": ""}]}}],
    }
    fontes = [_f("cs_documento", OP, P2), _f("contrato_projeto", OP2, P2), _f("drive_arquivo", LID, P2), _f("registro", GER, P2), _f("funcionalidade", LID, P2), _f("cs_documento", LIDG, P2)]
    return _do_agente(b, P1, [P1, P2], [{"texto": f"fato {i}", "fontes": [f]} for i, f in enumerate(fontes)])


def _abrir(quem, o, ref):
    return _como(quem).get(f"/oportunidades/{o['id']}/fontes/{ref}")


def test_gerente_abre_o_documento_de_origem_mesmo_de_outro_projeto(b, com_fontes):
    fatos = _lista(GER)["itens"][0]["fatos"]
    assert fatos[0]["fontes"][0] == {"rotulo": "Estoque: Entrevista", "data": "2026-12-01", "tipo": "documento do CS", "ref": "0-0"}
    assert fatos[4]["fontes"][0]["ref"] is None and OP not in json.dumps(fatos)  # funcionalidade não tem documento; o id não sai
    r = _abrir(GER, com_fontes, "0-0")
    assert r.content == b"%PDF do CS" and r.headers["content-type"] == "application/pdf" and r.headers["content-disposition"].startswith("attachment")
    assert _abrir(GER, com_fontes, "1-0").content == b"PK contrato" and _abrir(GER, com_fontes, "2-0").text == "Texto da entrevista"
    assert _abrir(GER, com_fontes, "3-0").text == "Decisoes:\n  - Usar planilha\nItens:\n  -\n    Item: a\nResumo: Review boa"
    assert _como(GER).get(f"/projects/{P2}/oportunidades").status_code == 403  # o resto do outro projeto continua fechado


@pytest.mark.parametrize("ref", ["4-0", "5-0", "9-0", "0-9", "-1-0", "x", "0"])
def test_fonte_que_nao_abre_responde_404(com_fontes, ref):
    assert _abrir(GER, com_fontes, ref).status_code == 404


def test_quem_nao_julga_nao_abre_o_documento(b, com_fontes):
    for quem in (OP, GER2, LID, "operacoes"):  # o CS só depois que o gerente validar
        assert _abrir(quem, com_fontes, "0-0").status_code in (403, 404)
    b.tables[T][0]["autor_id"] = OP
    assert _abrir(OP, com_fontes, "0-0").status_code == 403
    _acao(GER, com_fontes, "validar", **CAMPOS)
    assert _abrir(LID, com_fontes, "0-0").status_code == 200 and _abrir("cto", com_fontes, "0-0").status_code == 200


def test_fonte_com_projeto_trocado_nao_abre(b, com_fontes):
    b.tables[T][0]["fatos"][0]["fontes"][0]["project_id"] = P3
    assert _abrir(GER, com_fontes, "0-0").status_code == 404


@pytest.mark.parametrize("fatos,entregue,dono", [
    ([_fato("a", P2), _fato("b", P2), _fato("c", P1)], [], P2),  # mais fatos
    ([_fato("a", P1), _fato("b", P2)], [P1], P2),  # empate: em andamento
    ([_fato("a", P1), _fato("b", P2)], [], P2),  # empate: o mais recente
])
def test_dono_e_o_projeto_com_mais_fatos(fatos, entregue, dono):
    projetos = [{"id": P1, "created_at": "2026-01-01", "is_delivered": P1 in entregue}, {"id": P2, "created_at": "2026-05-01", "is_delivered": False}]
    assert oportunidades._dono(fatos, projetos) == (dono, [dono, P1 if dono == P2 else P2])


@pytest.fixture
def agente(b, monkeypatch):
    """O modelo devolve o que o teste pedir; o resto do caminho é o de verdade."""
    chamadas, saida = [], m.OportunidadesGeradas()
    def chamar(_client, pid, tipo, _saida, _sistema, conteudo, *, manual=False):
        chamadas.append((pid, tipo, conteudo))
        return estado.saida, {"modelo": "x", "input_tokens": 1, "output_tokens": 1, "cost_usd": 0}
    estado = SimpleNamespace(saida=saida, chamadas=chamadas)
    monkeypatch.setattr(modelo, "chamar", chamar)
    return estado


def test_agente_conhece_as_manuais_e_as_da_review(b, agente):
    _criar(OP, titulo="Painel de metas")
    mapa.da_review(b, {"id": GER}, P1, 1, "x", [{"descricao": "Relatório em PDF"}])
    agente.saida = m.OportunidadesGeradas(oportunidades=[m.OportunidadeGerada(
        titulo="Painel de metas", padrao="1", fatos=[m.FatoGerado(texto="a", fontes=["F1"])], interpretacao="i", dor=DOR, ganho=GANHO, oportunidade="o",
        pergunta_ao_cliente="p", impactados=["departamento"])])
    oportunidades.procurar(b, b.tables["projects"][1], AGORA, manual=True)
    enviado = agente.chamadas[-1][2]
    assert "Painel de metas (sugerida)" in enviado and "Relatório em PDF (sugerida)" in enviado
    assert len(b.tables[T]) == 2  # a parecida com a manual não entrou


def test_agente_grava_os_projetos_que_sustentam(b, agente):
    agente.saida = m.OportunidadesGeradas(oportunidades=[m.OportunidadeGerada(
        titulo="Fechamento único", padrao="1", origem="pedido_do_cliente", fatos=[m.FatoGerado(texto="a", fontes=["F1"]), m.FatoGerado(texto="b", fontes=["F2"])], interpretacao="i",
        dor=DOR, ganho=GANHO, oportunidade="o", pergunta_ao_cliente="p", impactados=["departamento"], tipo_sugerido="renovacao")])
    b.tables["projects"][1]["is_delivered"] = True
    oportunidades.procurar(b, b.tables["projects"][1], AGORA, manual=True)  # disparada pelo Estoque
    o = b.tables[T][0]
    assert o["project_id"] == P1 and set(o["projetos_base"]) == {P1, P2} and o["cliente_falou"] and (o["tipo"], o["tipo_sugerido"]) == (None, "renovacao")
    assert o["origem"] == "agente" and o["autor_id"] is None


def test_rodada_mensal_so_para_cliente_com_tudo_entregue_e_so_com_novidade(b, agente):
    for p in b.tables["projects"][:2]:
        p["is_delivered"] = True
    oportunidades.rodada_mensal()
    oportunidade = [c for c in agente.chamadas if c[1] == "oportunidades"]
    assert len(oportunidade) == 1  # uma por cliente, e não por projeto; Beto e Caio têm projeto em andamento
    b.tables[comum.ANALISES][0]["gerado_em"] = _ha(days=31)
    oportunidades.rodada_mensal()
    assert len([c for c in agente.chamadas if c[1] == "oportunidades"]) == 1
    b.tables["projects"][0]["description"] = "Agora com uma descrição nova do projeto."
    oportunidades.rodada_mensal()
    assert len([c for c in agente.chamadas if c[1] == "oportunidades"]) == 2


def test_iniciativa_sem_contrato_sabe_do_contrato_aberto_do_cliente(b, monkeypatch):
    from services.cs_agente import escopo
    def base(_client, p):
        return escopo.Base(contrato={"modalidade_escopo": "aberto", "fonte_tipo": "contrato_projeto", "fonte_id": "c"} if p["id"] == P1 else None)
    monkeypatch.setattr(oportunidades.escopo, "fontes_de_escopo", base)
    monkeypatch.setattr(oportunidades, "_do_projeto", lambda _c, p, _a: oportunidades.Contexto(p, ""))
    blocos = dict(oportunidades.montar(b, b.tables["projects"][:2], AGORA).blocos)
    assert "escopo aberto em Vendas" in next(v for k, v in blocos.items() if "Estoque" in k and "contrato do cliente" in k)[0].texto
    assert not any("Vendas" in k and "contrato do cliente" in k for k in blocos)


# ---------------------------------------------------------------- data no nome do arquivo

@pytest.mark.parametrize("nome,data", [
    ("Repasse 18-12-2026.docx", "2026-12-18"), ("2026-12-18 repasse", "2026-12-18"), ("Repasse 18.12.26", "2026-12-18"), ("Repasse_18_12", "2026-12-18"), ("Repasse 18/12", "2026-12-18"),
    ("Repasse", None), ("Repasse 45-12-2026", None), ("Repasse 18-12-2027", None), ("v1-2", None), ("Ata 123456", None),
])
def test_data_pelo_nome(nome, data):
    assert drive.data_pelo_nome(nome, "2026-12-20T10:00:00Z") == data


def test_dia_e_mes_de_dezembro_lidos_em_janeiro_sao_do_ano_passado():
    assert drive.data_pelo_nome("Repasse 18-12", "2027-01-05T10:00:00Z") == "2026-12-18"
