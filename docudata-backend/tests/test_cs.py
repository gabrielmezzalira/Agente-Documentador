"""Área de CS: documentos do CS e marcação de homologação. Só líder/owner, tabelas e bucket próprios."""
import pytest
from fastapi.testclient import TestClient

import services.cs_documentos as docs
from main import app
from tests.fake_supabase import FakeClient

PID = "11111111-1111-1111-1111-111111111111"
SID = "22222222-2222-2222-2222-222222222222"
PDF = b"%PDF-1.7\n1 0 obj<<>>endobj\n%%EOF"


class _Bucket:
    def __init__(self, arquivos):
        self.arquivos = arquivos

    def upload(self, path, dados, opcoes=None):
        self.arquivos[path] = dados

    def download(self, path):
        if path not in self.arquivos:
            raise KeyError(path)
        return self.arquivos[path]

    def remove(self, paths):
        for p in paths:
            self.arquivos.pop(p, None)


class _Storage:
    def __init__(self):
        self.arquivos = {}
        self.buckets = []

    def list_buckets(self):
        return [type("B", (), {"name": n})() for n in self.buckets]

    def create_bucket(self, nome, options=None):
        self.buckets.append(nome)

    def from_(self, nome):
        assert nome == docs.BUCKET  # nunca escreve no bucket de outra função
        return _Bucket(self.arquivos)


@pytest.fixture
def api(monkeypatch, autenticar):
    fake = FakeClient({
        "projects": [{"id": PID, "name": "Acreditar - Dados", "client": "Eduardo"}],
        "sprints": [{"id": SID, "project_id": PID, "numero": 3}],
        "cs_documentos": [],
        "cs_base_itens": [],
        "cs_sprints_homologacao": [],
    })
    fake.storage = _Storage()
    monkeypatch.setattr("routers.cs.get_client", lambda: fake)
    monkeypatch.setattr(docs, "_bucket_garantido", False)
    c = autenticar(TestClient(app), "lider")
    c.fake = fake
    c.como = lambda cargo: autenticar(TestClient(app), cargo)
    return c


def _anexar(c, dados=PDF, nome="ata.pdf", **campos):
    form = {"categoria": "transcricao", "tipo": "onboarding", "titulo": "Onboarding com o cliente", **campos}
    return c.post(f"/cs/projetos/{PID}/documentos", data=form, files={"arquivo": (nome, dados, "application/pdf")})


def test_lider_anexa_lista_baixa_e_remove(api):
    r = _anexar(api, data_reuniao="2026-11-20")
    assert r.status_code == 201, r.text
    doc = r.json()
    assert doc["extensao"] == "pdf" and doc["titulo"] == "Onboarding com o cliente" and doc["data_reuniao"] == "2026-11-20"

    lista = api.get(f"/cs/projetos/{PID}/documentos").json()
    assert [d["id"] for d in lista] == [doc["id"]]

    b = api.get(f"/cs/documentos/{doc['id']}/arquivo")
    assert b.status_code == 200 and b.content == PDF
    assert b.headers["content-disposition"].startswith("attachment;")
    assert b.headers["x-content-type-options"] == "nosniff"

    assert api.delete(f"/cs/documentos/{doc['id']}").status_code == 204
    assert api.get(f"/cs/projetos/{PID}/documentos").json() == []
    assert api.fake.storage.arquivos == {}


@pytest.mark.parametrize("cargo", ["gerente", "operacional"])
def test_abaixo_de_lider_nao_acessa(api, cargo):
    outro = api.como(cargo)
    assert outro.get(f"/cs/projetos/{PID}/documentos").status_code == 403
    assert _anexar(outro).status_code == 403
    assert outro.put(f"/cs/sprints/{SID}/homologacao", json={"homologacao": True}).status_code == 403


def test_recusa_arquivo_que_nao_e_documento(api):
    r = _anexar(api, dados=b"\x89PNG\r\n\x1a\n\x00\x00", nome="foto.png")
    assert r.status_code == 422
    assert api.fake.storage.arquivos == {}


def test_texto_md_vira_md_e_txt_vira_txt(api):
    assert _anexar(api, dados="# Ata\nCliente feliz".encode(), nome="ata.md").json()["extensao"] == "md"
    assert _anexar(api, dados=b"Cliente feliz", nome="ata").json()["extensao"] == "txt"


def test_campos_validados(api):
    assert _anexar(api, titulo="   ").status_code == 422
    assert _anexar(api, tipo="contrato").status_code == 422  # contrato não é tipo de reunião
    assert _anexar(api, categoria="referencia", tipo="contrato", sprint_numero="2").status_code == 422
    assert _anexar(api, categoria="referencia", tipo="contrato", titulo="Contrato assinado").status_code == 201


def test_projeto_inexistente_ou_id_invalido(api):
    assert api.get("/cs/projetos/nao-e-uuid/documentos").status_code == 404
    assert api.get("/cs/projetos/33333333-3333-3333-3333-333333333333/documentos").status_code == 404
    assert api.get("/cs/documentos/33333333-3333-3333-3333-333333333333/arquivo").status_code == 404


def test_marca_e_desmarca_homologacao(api):
    r = api.put(f"/cs/sprints/{SID}/homologacao", json={"homologacao": True})
    assert r.status_code == 200 and r.json()["sprint_numero"] == 3
    assert [x["sprint_numero"] for x in api.get(f"/cs/projetos/{PID}/homologacao").json()] == [3]
    api.put(f"/cs/sprints/{SID}/homologacao", json={"homologacao": False})
    assert api.get(f"/cs/projetos/{PID}/homologacao").json() == []


def test_nao_toca_em_tabelas_da_operacao(api):
    _anexar(api)
    api.put(f"/cs/sprints/{SID}/homologacao", json={"homologacao": True})
    assert api.fake.tables["sprints"] == [{"id": SID, "project_id": PID, "numero": 3}]
    assert api.fake.tables["projects"][0]["client"] == "Eduardo"


def test_lider_corrige_o_cliente_e_so_o_cliente(api):
    r = api.patch(f"/cs/projetos/{PID}/cliente", json={"cliente": "  Acreditar  "})
    assert r.status_code == 200 and r.json()["client"] == "Acreditar"
    assert api.fake.tables["projects"][0] == {"id": PID, "name": "Acreditar - Dados", "client": "Acreditar"}
    assert api.patch(f"/cs/projetos/{PID}/cliente", json={"cliente": "   "}).status_code == 422
    assert api.patch(f"/cs/projetos/{PID}/cliente", json={"cliente": "x" * 121}).status_code == 422


@pytest.mark.parametrize("cargo", ["gerente", "operacional"])
def test_abaixo_de_lider_nao_edita_cliente(api, cargo):
    assert api.como(cargo).patch(f"/cs/projetos/{PID}/cliente", json={"cliente": "Outro"}).status_code == 403
    assert api.fake.tables["projects"][0]["client"] == "Eduardo"
    assert "ingestions" not in api.fake.tables


def test_ultimo_contato_vale_a_call_ou_o_csat_mais_recente(api):
    _anexar(api, tipo="feedback_cs", data_reuniao="2026-11-20")
    _anexar(api, categoria="referencia", tipo="csat", data_reuniao="2026-12-01")
    _anexar(api, tipo="onboarding", data_reuniao="2026-12-10")  # não conta como contato de CS
    _anexar(api, tipo="feedback_cs", data_reuniao="2099-01-01")  # futuro não conta
    assert api.get("/cs/contatos").json() == {PID: {"data": "2026-12-01", "origem": "csat"}}


def test_base_cria_edita_lista_e_remove(api):
    item = {"categoria": "pesquisa", "titulo": "CSAT + NPS final", "link": "https://exemplo.com/f", "conteudo": "Oi!"}
    r = api.post("/cs/base", json=item)
    assert r.status_code == 201, r.text
    iid = r.json()["id"]
    assert api.put(f"/cs/base/{iid}", json={**item, "titulo": "Final"}).json()["titulo"] == "Final"
    assert [i["titulo"] for i in api.get("/cs/base").json()] == ["Final"]
    assert api.post("/cs/base", json={**item, "link": "javascript:alert(1)"}).status_code == 422
    assert api.delete(f"/cs/base/{iid}").status_code == 204
    assert api.get("/cs/base").json() == []


@pytest.mark.parametrize("cargo", ["gerente", "operacional"])
def test_abaixo_de_lider_nao_ve_base_nem_contatos(api, cargo):
    outro = api.como(cargo)
    assert outro.get("/cs/base").status_code == 403
    assert outro.get("/cs/contatos").status_code == 403
