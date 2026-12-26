"""Documentação inicial: leitura dos arquivos, geração, documento pronto e acesso."""
import io
from types import SimpleNamespace

import pytest
from docx import Document
from fastapi.testclient import TestClient

from main import app
from services import documentacao_inicial as di
from services.gemini_key import GeminiApiKeyNotConfigured
from tests.fake_supabase import FakeClient

TECH, PROD, OUTRO = "p-tech", "p-prod", "p-outro"
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def _url(pid):
    return f"/onboarding/projetos/{pid}/documentacao-inicial"


def _arq(texto="Regra: pedido acima de R$ 500 exige aprovação.", nome="prd.md", tipo="text/markdown"):
    return ("arquivos", (nome, texto if isinstance(texto, bytes) else texto.encode(), tipo))


@pytest.fixture
def amb(monkeypatch, autenticar):
    projeto = lambda i, s: {"id": i, "name": f"Projeto {i}", "client": "ACME", "subarea": s, "description": "Desc", "created_at": "2026-12-01T00:00:00Z"}  # noqa: E731
    fake = FakeClient({
        "pessoa": [{"id": "pessoa-teste", "nome": "Eu", "email": "pessoa@citi.org.br", "cargo": "gerente"}],
        "projects": [projeto(TECH, "dados"), projeto(PROD, "dev"), projeto(OUTRO, "dados")],
        "operacionais": [{"id": "o1", "project_id": TECH, "email": "pessoa@citi.org.br", "ativo": True}],
        "generated_docs": [],
    }, defaults={"generated_docs": {"id": "doc-1", "created_at": "2026-12-26T12:00:00Z"}})
    for mod in ("routers.onboarding", "routers.generate", "routers.projects", "services.auth"):
        monkeypatch.setattr(f"{mod}.get_client", lambda: fake, raising=False)
    monkeypatch.setattr("routers.onboarding.get_gemini_api_key", lambda: "chave")
    chamadas = []
    resposta = SimpleNamespace(content="# Documentação Inicial", response_metadata={"finish_reason": "STOP"})

    class Modelo:
        async def ainvoke(self, mensagens):
            chamadas.append(mensagens)
            if isinstance(resposta.content, Exception):
                raise resposta.content
            return resposta
    monkeypatch.setattr(di, "_llm", lambda chave: Modelo())
    return SimpleNamespace(fake=fake, chamadas=chamadas, resposta=resposta,
                           cliente=lambda cargo="gerente": autenticar(TestClient(app), cargo))


def test_gera_com_o_texto_inteiro_de_todos_os_arquivos(amb):
    r = amb.cliente().post(_url(TECH), files=[_arq("REGRA-A {chaves}"), _arq("REGRA-B", "t.txt", "text/plain")], data={"observacoes": "foco em vendas"})
    assert r.status_code == 201 and r.json()["doc_type"] == "documentacao_inicial"
    sistema, humano = amb.chamadas[0]
    for trecho in ("REGRA-A {chaves}", "REGRA-B", "foco em vendas", "Projeto p-tech", "ACME"):
        assert trecho in humano.content
    assert "Regras de negócio" in sistema.content and "Não informado no material enviado." in sistema.content
    assert amb.fake.tables["generated_docs"][0]["content"] == "# Documentação Inicial"


def test_documento_pronto_guarda_o_texto_sem_ia_nem_chave(amb, monkeypatch):
    def sem_chave():
        raise GeminiApiKeyNotConfigured
    monkeypatch.setattr("routers.onboarding.get_gemini_api_key", sem_chave)
    r = amb.cliente().post(_url(TECH), files=[_arq("# Meu doc")], data={"modo": "pronto"})
    assert r.status_code == 201 and r.json()["content"] == "# Meu doc" and not amb.chamadas
    assert amb.cliente().post(_url(TECH), files=[_arq(), _arq()], data={"modo": "pronto"}).status_code == 422
    sem = amb.cliente().post(_url(TECH), files=[_arq()])
    assert sem.status_code == 422 and "chave Gemini" in sem.json()["detail"]


def test_documento_de_produto_segue_para_tech(amb):
    c = amb.cliente()
    assert c.post(_url(PROD), files=[_arq("# Doc")], data={"modo": "pronto"}).status_code == 201
    assert c.patch(f"/projects/{PROD}/subarea", json={"subarea": "dados"}).status_code == 200
    assert [d["content"] for d in c.get(f"/docs/{PROD}").json()] == ["# Doc"]


def test_docx_traz_as_tabelas(amb):
    doc = Document()
    doc.add_paragraph("Introdução")
    doc.add_table(rows=1, cols=2).rows[0].cells[1].text = "Desconto máximo de 10%"
    buf = io.BytesIO()
    doc.save(buf)
    r = amb.cliente().post(_url(TECH), files=[_arq(buf.getvalue(), "prd.docx", DOCX)], data={"modo": "pronto"})
    assert "Introdução" in r.json()["content"] and "Desconto máximo de 10%" in r.json()["content"]


@pytest.mark.parametrize("arquivo", [
    _arq(b"\x89PNG", "a.png", "image/png"), _arq("   "), _arq(b"nada", "a.docx", DOCX), _arq(b"nada", "a.pdf", "application/pdf"),
    _arq("x" * (di.MAX_CARACTERES + 1)),
])
def test_material_ruim_e_recusado_sem_chamar_a_ia(amb, arquivo):
    assert amb.cliente().post(_url(TECH), files=[arquivo]).status_code == 422
    assert not amb.chamadas and not amb.fake.tables["generated_docs"]


def test_pdf_escaneado_e_mais_de_cinco_arquivos(amb, monkeypatch):
    monkeypatch.setattr(di, "parse_pdf", lambda b: {"text": "", "is_scanned": True, "b64": "x"})
    r = amb.cliente().post(_url(TECH), files=[_arq(b"%PDF", "a.pdf", "application/pdf")])
    assert r.status_code == 422 and "imagem" in r.json()["detail"]
    assert amb.cliente().post(_url(TECH), files=[_arq()] * 6).status_code == 422


def test_segredo_nao_vai_para_a_ia_nem_para_o_banco(amb):
    c = amb.cliente()
    segredo = "senha: abc123forte"
    c.post(_url(TECH), files=[_arq(segredo)])
    c.post(_url(TECH), files=[_arq(segredo)], data={"modo": "pronto"})
    assert "abc123forte" not in amb.chamadas[0][1].content
    assert all("abc123forte" not in d["content"] for d in amb.fake.tables["generated_docs"])


def test_resposta_cortada_ou_falha_da_ia_nao_salva(amb):
    amb.resposta.response_metadata = {"finish_reason": "MAX_TOKENS"}
    assert amb.cliente().post(_url(TECH), files=[_arq()]).status_code == 422
    amb.resposta.content = RuntimeError("chave secreta")
    r = amb.cliente().post(_url(TECH), files=[_arq()])
    assert r.status_code == 502 and "secreta" not in r.text
    assert not amb.fake.tables["generated_docs"]


def test_so_a_gestao_do_projeto_cria(amb, vinculos_gerente):
    vinculos_gerente["pessoa-teste"] = {TECH}
    assert amb.cliente("operacional").post(_url(TECH), files=[_arq()]).status_code == 403
    assert amb.cliente().post(_url(OUTRO), files=[_arq()]).status_code == 403
    assert amb.cliente("owner").post(_url("nada"), files=[_arq()]).status_code == 404
    assert not amb.chamadas
