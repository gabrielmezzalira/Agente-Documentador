"""Edição da visão de Produto (parte c): quem pode, o que grava e o que recusa."""
import pytest
from fastapi.testclient import TestClient

from main import app
from services.produto import drive as drive_produto
from tests.fake_supabase import FakeClient
from tests.test_produto_visao import PID, TECH, FakeDrive, FakeSemV30, _tabelas


@pytest.fixture
def ambiente(monkeypatch, autenticar):
    fake = FakeSemV30(_tabelas())
    fake.tables["projects"].append({"id": "proj-outro", "name": "Outro", "subarea": "dev"})
    fake.tables["sprints"].append({"id": "s-outro", "project_id": "proj-outro", "numero": 1})
    # a pessoa logada nos testes de operacional faz parte da equipe do projeto
    fake.tables["operacionais"].append({"id": "op-eu", "project_id": PID, "nome": "Eu", "email": "pessoa@citi.org.br", "ativo": True})
    for alvo in ("routers.produto.get_client", "services.auth.get_client"):
        monkeypatch.setattr(alvo, lambda: fake, raising=False)
    monkeypatch.setattr(drive_produto, "_servico", lambda subarea: FakeDrive())

    def cliente(cargo="gerente"):
        return autenticar(TestClient(app), cargo)
    return fake, cliente


def test_semanas_da_sprint_mudam_as_datas(ambiente):
    fake, cliente = ambiente
    c = cliente()
    assert c.patch("/produto/sprints/s1", json={"qtd_semanas": 1}).status_code == 200
    assert c.patch("/produto/sprints/s2", json={"qtd_semanas": 2, "nome": "  Gargalos  "}).status_code == 200
    v = c.get(f"/produto/projetos/{PID}").json()
    s1, s2 = v["sprints"]
    assert (s1["inicio"], s1["fim"]) == ("2026-12-07", "2026-12-11")
    assert (s2["inicio"], s2["fim"], s2["nome"]) == ("2026-12-14", "2027-01-08", "Gargalos")


def test_aceite_e_checklist(ambiente):
    fake, cliente = ambiente
    c = cliente()
    r = c.patch("/produto/sprints/s1", json={"aceite_enviada_em": "2026-12-18", "aceite_prazo": "2026-12-22"})
    assert r.status_code == 200
    novo = c.post("/produto/sprints/s1/checklist", json={"texto": "Log de números em dia"})
    assert novo.status_code == 201
    item = novo.json()["id"]
    # o operacional marca e desmarca, mas não muda o texto nem apaga
    op = cliente("operacional")
    assert op.patch(f"/produto/checklist/{item}", json={"feito": True}).status_code == 200
    assert op.patch(f"/produto/checklist/{item}", json={"texto": "outro"}).status_code == 403
    assert op.delete(f"/produto/checklist/{item}").status_code == 403
    v = c.get(f"/produto/projetos/{PID}").json()
    s1 = v["sprints"][0]
    assert s1["aceite"]["enviada_em"] == "2026-12-18"
    assert [x["feito"] for x in s1["checklist"]] == [False, True]


def test_prazo_da_task_vira_manual_e_depende_do_cliente(ambiente):
    fake, cliente = ambiente
    c = cliente()
    assert c.patch("/produto/tasks/t2", json={"prazo": "2026-12-30", "depende_cliente": True}).status_code == 200
    t2 = c.get(f"/produto/projetos/{PID}").json()["tasks"]["t2"]
    assert (t2["prazo"], t2["prazo_origem"], t2["depende_cliente"]) == ("2026-12-30", "manual", True)
    assert c.patch("/produto/tasks/t2", json={"prazo": None}).status_code == 200
    t2 = c.get(f"/produto/projetos/{PID}").json()["tasks"]["t2"]
    assert t2["prazo"] is None and t2["depende_cliente"] is True


def test_links_so_https_e_um_por_tipo(ambiente):
    fake, cliente = ambiente
    c = cliente()
    assert c.put(f"/produto/projetos/{PID}/links", json={"tipo": "figjam", "url": "http://figma.com/a"}).status_code == 422
    assert c.put(f"/produto/projetos/{PID}/links", json={"tipo": "figjam", "url": "javascript:alert(1)"}).status_code == 422
    assert c.put(f"/produto/projetos/{PID}/links", json={"tipo": "figjam", "url": "https://figma.com/a"}).status_code == 200
    assert c.put(f"/produto/projetos/{PID}/links", json={"tipo": "figjam", "url": "https://figma.com/b"}).status_code == 200
    links = c.get(f"/produto/projetos/{PID}").json()["links"]
    assert [l["url"] for l in links] == ["https://figma.com/b"]
    assert c.patch("/produto/entregaveis/f1", json={"link_arquivo": "ftp://x"}).status_code == 422
    assert c.patch("/produto/entregaveis/f1", json={"link_arquivo": "https://docs.google.com/x", "prazo": "2026-12-18"}).status_code == 200


def test_eventos_combinados_sistemas_e_atencao(ambiente):
    fake, cliente = ambiente
    c = cliente()
    ev = c.post(f"/produto/projetos/{PID}/eventos", json={"data": "2026-12-16", "hora": "10:00", "tipo": "cliente", "titulo": "Conversa com o Igor"})
    assert ev.status_code == 201
    assert c.patch(f"/produto/eventos/{ev.json()['id']}", json={"titulo": "Conversa com o Igor e a Maria"}).status_code == 200
    assert c.post(f"/produto/projetos/{PID}/combinados", json={"titulo": "Canal", "texto": "WhatsApp"}).status_code == 201
    assert c.post(f"/produto/projetos/{PID}/sistemas", json={"nome": "ERP", "situacao": "Planejado", "situacao_tom": "ni"}).status_code == 201
    at = c.post(f"/produto/projetos/{PID}/atencao", json={"tipo": "risco", "titulo": "Contrato não conciliado"})
    assert at.status_code == 201
    v = c.get(f"/produto/projetos/{PID}").json()
    assert any(i["titulo"] == "Conversa com o Igor e a Maria" for w in v["agenda"] for d in w["dias"] for i in d["itens"])
    assert [x["titulo"] for x in v["atencao"]] == ["Contrato não conciliado"]
    assert c.patch(f"/produto/atencao/{at.json()['id']}", json={"resolvido": True}).status_code == 200
    assert c.get(f"/produto/projetos/{PID}").json()["atencao"] == []


def test_dados_do_projeto_recesso_checkpoint(ambiente):
    fake, cliente = ambiente
    c = cliente()
    assert c.patch(f"/produto/projetos/{PID}", json={"recesso_inicio": "2026-12-23"}).status_code == 422
    assert c.patch(f"/produto/projetos/{PID}", json={"recesso_inicio": "2027-01-03", "recesso_fim": "2026-12-23"}).status_code == 422
    r = c.patch(f"/produto/projetos/{PID}", json={"recesso_inicio": "2026-12-23", "recesso_fim": "2027-01-03",
                                                  "checkpoint_dia": 4, "checkpoint_hora": "16:30", "pontos_focais": "João"})
    assert r.status_code == 200
    v = c.get(f"/produto/projetos/{PID}").json()
    assert v["projeto"]["checkpoint"]["hora"] == "16:30" and v["projeto"]["pontos_focais"] == "João"


def test_pasta_do_drive_so_grava_depois_de_conferida(ambiente):
    fake, cliente = ambiente
    c = cliente()
    r = c.put(f"/produto/projetos/{PID}/drive", json={"link": "https://drive.google.com/file/d/arquivoarqui/view"})
    assert r.status_code == 422
    assert c.put(f"/produto/projetos/{PID}/drive", json={"link": "https://drive.google.com/drive/folders/naoexiste000"}).status_code == 422
    assert not (fake.tables["produto_projetos"][0].get("drive_pasta_id"))
    r = c.put(f"/produto/projetos/{PID}/drive", json={"link": "https://drive.google.com/drive/folders/raizraizraiz"})
    assert r.status_code == 200 and fake.tables["produto_projetos"][0]["drive_pasta_id"] == "raizraizraiz"
    lista = c.get(f"/produto/projetos/{PID}/drive", params={"pasta": "subsubsubsub"}).json()
    assert [p["nome"] for p in lista["caminho"]] == ["Discovery", "Entrevistas"]
    assert c.get(f"/produto/projetos/{PID}/drive", params={"pasta": "foraforafora"}).status_code == 404


def test_operacional_nao_edita(ambiente):
    _, cliente = ambiente
    op = cliente("operacional")
    assert op.patch("/produto/sprints/s1", json={"qtd_semanas": 3}).status_code == 403
    assert op.patch("/produto/tasks/t1", json={"depende_cliente": True}).status_code == 403
    assert op.put(f"/produto/projetos/{PID}/links", json={"tipo": "drive", "url": "https://drive.google.com/x"}).status_code == 403
    assert op.post(f"/produto/projetos/{PID}/eventos", json={"data": "2026-12-16", "tipo": "interna", "titulo": "x"}).status_code == 403


def test_projeto_tech_e_itens_de_tech_nao_tem_edicao_de_produto(ambiente):
    fake, cliente = ambiente
    fake.tables["sprints"].append({"id": "s-tech", "project_id": TECH, "numero": 1})
    c = cliente()
    assert c.patch(f"/produto/projetos/{TECH}", json={"pontos_focais": "x"}).status_code == 404
    assert c.patch("/produto/sprints/s-tech", json={"qtd_semanas": 2}).status_code == 404
    assert "produto_sprints" not in fake.tables or all(r["sprint_id"] != "s-tech" for r in fake.tables["produto_sprints"])


def test_sem_v30_a_edicao_responde_503(monkeypatch, autenticar):
    fake = FakeSemV30(_tabelas(com_v30=False))
    for alvo in ("routers.produto.get_client", "services.auth.get_client"):
        monkeypatch.setattr(alvo, lambda: fake, raising=False)
    c = autenticar(TestClient(app), "gerente")
    r = c.patch("/produto/sprints/s1", json={"qtd_semanas": 2})
    assert r.status_code == 503 and "v30" in r.json()["detail"]
    assert c.get(f"/produto/projetos/{PID}").json()["ativo"] is False
