"""Aba Onboarding: links de Produto visíveis em qualquer subárea, com gestão e acesso conferidos."""
import pytest
from fastapi.testclient import TestClient

from main import app
from tests.test_produto_visao import PID, TECH, FakeSemV30, _tabelas

TIPOS = ["prd", "discovery", "figjam", "prototipo", "business_case", "drive", "claude"]


@pytest.fixture
def ambiente(monkeypatch, autenticar):
    def montar(com_v30=True):
        fake = FakeSemV30(_tabelas(com_v30))
        fake.tables["projects"].append({"id": "proj-pta", "name": "PTA", "subarea": "pta"})
        fake.tables["operacionais"].append({"id": "op-eu", "project_id": TECH, "nome": "Eu", "email": "pessoa@citi.org.br", "ativo": True})
        for mod in ("routers.onboarding", "routers.produto", "routers.projects", "services.auth"):
            monkeypatch.setattr(f"{mod}.get_client", lambda: fake, raising=False)
        return fake, lambda cargo="gerente": autenticar(TestClient(app), cargo)
    return montar


@pytest.mark.parametrize("projeto", [TECH, "proj-pta", PID])
def test_todos_os_tipos_em_qualquer_subarea(ambiente, projeto):
    _, cliente = ambiente()
    c = cliente()
    for tipo in TIPOS:
        assert c.put(f"/onboarding/projetos/{projeto}/links", json={"tipo": tipo, "url": f"https://x.com/{tipo}"}).status_code == 200
    assert {l["tipo"] for l in c.get(f"/onboarding/projetos/{projeto}").json()["links"]} == set(TIPOS)


def test_links_seguem_o_projeto_de_produto_para_tech(ambiente):
    fake, cliente = ambiente()
    c = cliente()
    fake.tables["projects"][0].update({"client": "Cliente", "created_at": "2026-12-01T00:00:00Z"})
    fake.tables["produto_projetos"][0].update({"decisor": "Ana", "drive_pasta_id": "abc", "drive_pasta_nome": "Pasta"})
    assert c.put(f"/produto/projetos/{PID}/links", json={"tipo": "claude", "url": "https://claude.ai/project/1"}).status_code == 200
    assert c.patch(f"/projects/{PID}/subarea", json={"subarea": "dados"}).status_code == 200
    assert c.get(f"/produto/projetos/{PID}").status_code == 404
    o = c.get(f"/onboarding/projetos/{PID}").json()
    assert [(l["tipo"], l["url"]) for l in o["links"]] == [("claude", "https://claude.ai/project/1")]
    assert (o["decisor"], o["pontos_focais"]) == ("Ana", "Igor e Maria Fernanda")
    assert o["pasta_drive"] == {"nome": "Pasta", "url": "https://drive.google.com/drive/folders/abc"}


def test_visao_de_produto_abre_com_todos_os_tipos(ambiente):
    """A ordenação da visão só conhecia os tipos da v30 e respondia 500 com os novos."""
    fake, cliente = ambiente()
    c = cliente()
    for tipo in reversed(TIPOS):
        assert c.put(f"/produto/projetos/{PID}/links", json={"tipo": tipo, "url": "https://a.com"}).status_code == 200
    r = c.get(f"/produto/projetos/{PID}")
    assert r.status_code == 200 and [l["tipo"] for l in r.json()["links"]] == TIPOS


def test_trocar_e_apagar(ambiente):
    fake, cliente = ambiente()
    c = cliente()
    url = f"/onboarding/projetos/{TECH}"
    for u in ("https://a.com", "https://b.com"):
        assert c.put(f"{url}/links", json={"tipo": "prd", "url": u}).status_code == 200
    fake.tables["produto_links"][0]["id"] = "l1"
    assert [(l["id"], l["url"]) for l in c.get(url).json()["links"]] == [("l1", "https://b.com")]
    assert c.delete("/onboarding/links/l1").status_code == 204
    assert c.get(url).json()["links"] == []


@pytest.mark.parametrize("corpo", [
    {"tipo": "prd", "url": "http://a.com"}, {"tipo": "prd", "url": "javascript:alert(1)"},
    {"tipo": "prd", "url": "  "}, {"tipo": "outro", "url": "https://a.com"},
])
def test_link_invalido_e_recusado(ambiente, corpo):
    _, cliente = ambiente()
    assert cliente().put(f"/onboarding/projetos/{TECH}/links", json=corpo).status_code == 422


def test_operacional_le_o_proprio_projeto_e_nao_grava(ambiente):
    fake, cliente = ambiente()
    fake.tables["produto_links"].append({"id": "l1", "project_id": TECH, "tipo": "prd", "url": "https://a.com"})
    op = cliente("operacional")
    assert op.get(f"/onboarding/projetos/{TECH}").json()["links"][0]["id"] == "l1"
    assert op.get(f"/onboarding/projetos/{PID}").status_code == 403
    assert op.put(f"/onboarding/projetos/{TECH}/links", json={"tipo": "prd", "url": "https://b.com"}).status_code == 403
    assert op.delete("/onboarding/links/l1").status_code == 403


def test_gerente_sem_vinculo_nao_le_nem_grava(ambiente, vinculos_gerente):
    fake, cliente = ambiente()
    vinculos_gerente["pessoa-teste"] = {TECH}
    fake.tables["produto_links"].append({"id": "l1", "project_id": PID, "tipo": "prd", "url": "https://a.com"})
    c = cliente()
    assert c.get(f"/onboarding/projetos/{TECH}").status_code == 200
    assert c.get(f"/onboarding/projetos/{PID}").status_code == 403
    assert c.put(f"/onboarding/projetos/{PID}/links", json={"tipo": "prd", "url": "https://b.com"}).status_code == 403
    assert c.delete("/onboarding/links/l1").status_code == 403
    assert len(fake.tables["produto_links"]) == 1


def test_sem_a_v30_a_aba_abre_vazia_e_gravar_responde_503(ambiente):
    _, cliente = ambiente(com_v30=False)
    c = cliente()
    r = c.get(f"/onboarding/projetos/{TECH}")
    assert r.status_code == 200 and r.json()["ativo"] is False
    assert c.put(f"/onboarding/projetos/{TECH}/links", json={"tipo": "drive", "url": "https://a.com"}).status_code == 503


@pytest.mark.parametrize("rota", [f"/onboarding/projetos/{TECH}/links", f"/produto/projetos/{PID}/links"])
def test_sem_a_v33_o_tipo_novo_responde_503(ambiente, monkeypatch, rota):
    fake, cliente = ambiente()
    original = fake.table

    def tabela(nome):
        q = original(nome)
        if nome == "produto_links":
            def recusa(*a, **k):
                raise RuntimeError('23514 violates check constraint "produto_links_tipo_check"')
            q.upsert = recusa
        return q
    monkeypatch.setattr(fake, "table", tabela)
    r = cliente().put(rota, json={"tipo": "prd", "url": "https://a.com"})
    assert r.status_code == 503 and "v33" in r.json()["detail"]


def test_projeto_inexistente(ambiente):
    _, cliente = ambiente()
    assert cliente("owner").get("/onboarding/projetos/nada").status_code == 404
