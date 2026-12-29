"""CTO, COO e Operações só leem, e nunca o PTA. Os cargos antigos seguem como antes."""
import asyncio
import re

import fastapi.routing
import pytest

from tests.fake_banco import Banco, cliente, ligar
from mcp_remoto import chamada, consentimento, servidor
from services import acesso
from services.auth import ESCRITAS_DE_OBSERVADOR, SO_ACOMPANHA, get_current_pessoa, nivel

OBSERVADORES = ("cto", "coo", "operacoes")

# Lista por extenso de propósito: rota de escrita nova obriga a decidir se entra aqui.
LIBERADAS = {
    ("POST", "/backlog"),
    ("POST", "/backlog/reordenar"),
    ("PATCH", "/backlog/{item_id}"),
    ("DELETE", "/backlog/{item_id}"),
    ("POST", "/perfil/conquistas/vistas"),
    ("PUT", "/fotos"),
    ("DELETE", "/fotos/{chave}"),
    ("POST", "/agenda/google/conectar"),
    ("POST", "/agenda/google/permissao"),
    ("DELETE", "/agenda/google/permissao"),
    ("DELETE", "/agenda/google"),
    ("POST", "/agenda/eventos"),
    ("PATCH", "/agenda/eventos/{evento_id}"),
    ("DELETE", "/agenda/eventos/{evento_id}"),
    ("POST", "/mcp-oauth/consentir"),
    ("POST", "/mcp-oauth/recusar"),
    ("DELETE", "/mcp-oauth/conexoes/{client_id}"),
    ("POST", "/operacoes/pessoas"),
    ("DELETE", "/operacoes/pessoas/{pessoa_id}"),
    ("PUT", "/operacoes/pessoas/{pessoa_id}/projetos"),
    ("POST", "/salas/pedidos/{pedido_id}/recusar"),
    ("POST", "/salas/pedidos/{pedido_id}/aprovar"),
    ("POST", "/salas/pedidos/{pedido_id}/cancelar"),
    ("POST", "/salas/reservas"),
}


def _usa_sessao(dependant) -> bool:
    return any(d.call is get_current_pessoa or _usa_sessao(d) for d in dependant.dependencies)


def _rotas_de_escrita():
    from main import app

    listar = getattr(fastapi.routing, "iter_route_contexts", None)
    rotas = list(listar(app.routes) if listar else app.routes) + list(consentimento.router.routes)
    achadas = set()
    for r in rotas:
        dependant = getattr(r, "dependant", None)
        if dependant is None or not _usa_sessao(dependant):
            continue
        achadas |= {(m, r.path) for m in r.methods if m not in ("GET", "HEAD", "OPTIONS")}
    return achadas


def _preencher(caminho: str) -> str:
    return re.sub(r"\{[^}]+\}", "x1", caminho)


def test_toda_escrita_fora_da_lista_recusa_os_observadores(monkeypatch):
    banco = ligar(monkeypatch, Banco())
    rotas = _rotas_de_escrita()
    assert len(rotas) > 100
    bloqueadas = [r for r in rotas - LIBERADAS if not r[1].startswith("/mcp-oauth")]
    for cargo in OBSERVADORES:
        tc = cliente(cargo)
        for metodo, caminho in bloqueadas:
            resposta = tc.request(metodo, _preencher(caminho))
            assert (resposta.status_code, resposta.json().get("detail")) == (403, SO_ACOMPANHA), (cargo, metodo, caminho)
    assert banco.escritas == []


def test_a_lista_liberada_e_exatamente_a_do_codigo():
    assert LIBERADAS <= _rotas_de_escrita()
    for metodo, caminho in LIBERADAS:
        assert any(m == metodo and r.fullmatch(_preencher(caminho)) for m, r in ESCRITAS_DE_OBSERVADOR)
    assert len(ESCRITAS_DE_OBSERVADOR) == len(LIBERADAS)
    for metodo, caminho in _rotas_de_escrita() - LIBERADAS:
        assert not any(m == metodo and r.fullmatch(_preencher(caminho)) for m, r in ESCRITAS_DE_OBSERVADOR), (metodo, caminho)


def test_niveis():
    assert nivel("cto") == nivel("coo") == nivel("lider")
    assert nivel("operacoes") == nivel("operacional")
    assert nivel("inventado") == -1


DATAS = {"created_at": "2026-01-01T00:00:00Z", "updated_at": "2026-01-01T00:00:00Z"}


def _banco(**extra):
    projetos = [
        {"id": "tech", "name": "Alfa", "client": "c", "subarea": "dados", "is_delivered": False, "created_at": "2026-01-01T00:00:00Z"},
        {"id": "prod", "name": "Beta", "client": "c", "subarea": "dev", "is_delivered": False, "created_at": "2026-01-01T00:00:00Z"},
        {"id": "pta", "name": "Segredo", "client": "c", "subarea": "pta", "is_delivered": False, "created_at": "2026-01-01T00:00:00Z"},
    ]
    tabelas = {
        "projects": projetos,
        "operacoes_projetos": [{"pessoa_id": "id-operacoes", "project_id": "tech"},
                               {"pessoa_id": "id-operacoes", "project_id": "pta"}],
        "tasks": [{"id": f"t-{p['id']}", "project_id": p["id"], "titulo": f"task {p['id']}", "pontos": 1,
                   "coluna_kanban": "planejado", "bloqueado": False, "ordem": 0, **DATAS} for p in projetos],
        "sprints": [{"id": f"s-{p['id']}", "project_id": p["id"], "numero": 1, "iniciada": True, **DATAS}
                    for p in projetos],
        "operacionais": [{"id": f"o-{p['id']}", "project_id": p["id"], "nome": "Ana", "email": "ana@citi.org.br",
                          "ativo": True, "data_entrada": DATAS["created_at"], **DATAS}
                         for p in projetos],
        **extra,
    }
    return Banco(tabelas)


def test_quem_ve_o_que():
    banco = _banco()
    for cargo in ("cto", "coo"):
        pessoa = {"id": f"id-{cargo}", "email": "x", "cargo": cargo}
        assert acesso.projetos_visiveis(banco, pessoa) == {"tech", "prod"}
        assert acesso.tem_acesso(banco, pessoa, "prod") and not acesso.tem_acesso(banco, pessoa, "pta")
    ops = {"id": "id-operacoes", "email": "x", "cargo": "operacoes"}
    assert acesso.projetos_visiveis(banco, ops) == {"tech"}  # o PTA liberado por engano não conta
    assert acesso.tem_acesso(banco, ops, "tech")
    assert not acesso.tem_acesso(banco, ops, "prod") and not acesso.tem_acesso(banco, ops, "pta")
    sem_v40 = Banco(banco.tabelas, ausentes={"operacoes_projetos"})
    assert acesso.projetos_visiveis(sem_v40, ops) == set()
    assert not acesso.tem_acesso(sem_v40, ops, "tech")
    for cargo in ("lider", "owner"):
        assert acesso.projetos_visiveis(banco, {"id": "x", "email": "x", "cargo": cargo}) is None


@pytest.mark.parametrize("cargo,esperado", [("cto", ["prod", "tech"]), ("coo", ["prod", "tech"]),
                                            ("operacoes", ["tech"]), ("lider", ["prod", "pta", "tech"])])
def test_lista_e_id_direto(monkeypatch, cargo, esperado):
    ligar(monkeypatch, _banco())
    tc = cliente(cargo)
    listados = []
    for subarea in ("dados", "dev", "pta"):
        listados += [p["id"] for p in tc.get(f"/projects?subarea={subarea}").json()]
    assert sorted(listados) == esperado
    for projeto in ("tech", "prod", "pta"):
        status = 200 if projeto in esperado else 403
        for url in (f"/projects/{projeto}", f"/tasks?project_id={projeto}", f"/docs/{projeto}",
                    f"/ingestions/{projeto}", f"/funcionalidades?project_id={projeto}",
                    f"/operacionais/projects/{projeto}", f"/metricas/{projeto}/throughput"):
            if url.startswith("/metricas") and status == 403:
                assert tc.get(url).status_code == 403, url
            elif not url.startswith("/metricas"):
                assert tc.get(url).status_code == status, url
        assert (tc.get(f"/tasks/t-{projeto}/transicoes").status_code == 200) == (projeto in esperado)


def test_abrir_sprints_nao_grava_nada(monkeypatch):
    banco = ligar(monkeypatch, _banco(funcionalidades=[{"id": "f", "project_id": "tech", "sprint_alvo": "3"}]))
    for cargo in OBSERVADORES:
        assert cliente(cargo).get("/projects/tech/sprints").status_code == 200
        assert cliente(cargo).get("/composer/rascunho/tech/1").status_code == 403
    assert banco.escritas == []


def test_operacoes_nao_abre_as_telas_de_gestao(monkeypatch):
    ligar(monkeypatch, _banco())
    tc = cliente("operacoes")
    for url in ("/avaliacoes/historico", "/avaliacoes/s-tech/pendencias", "/pessoas", "/classificador/revisao",
                "/cs/projetos/tech/documentos", "/settings/gemini", "/sprints/s-tech/meta",
                "/metodologia/performance", "/agenda/projetos/tech?de=2026-01-01&ate=2026-01-07",
                "/projects/tech/repositories"):
        assert tc.get(url).status_code == 403, url
    assert "performance" not in [d["slug"] for d in tc.get("/metodologia").json()]
    assert tc.get("/projects/tech/spi").status_code == 200
    assert tc.get("/projects/prod/spi").status_code == 403
    assert tc.get("/operacionais/o-prod/extrato").status_code == 403
    # O detalhe do Acompanhamento mostra o histórico da meta.
    assert tc.get("/sprints/s-tech/meta/eventos").status_code == 200
    assert tc.get("/sprints/s-prod/meta/eventos").status_code == 403


def test_acompanhamento_recalcula_so_sobre_o_liberado(monkeypatch):
    ligar(monkeypatch, _banco(projeto_gerentes=[{"project_id": p, "pessoa_id": f"g-{p}", "criado_em": "2026"}
                                                for p in ("tech", "prod")],
                              pessoa=[{"id": f"g-{p}", "nome": f"Gerente {p}", "email": f"{p}@citi.org.br"}
                                      for p in ("tech", "prod")]))
    tc = cliente("operacoes")
    corpo = tc.get("/acompanhamento?subarea=dados").json()
    assert corpo["kpis"]["projetos"] == 1
    assert [g["email"] for g in corpo["gerentes"]] == ["tech@citi.org.br"]
    assert tc.get("/acompanhamento?subarea=dev").json()["kpis"]["projetos"] == 0
    assert tc.get("/acompanhamento/projetos/prod".replace("prod", "00000000-0000-0000-0000-000000000000")).status_code == 403
    for cargo in OBSERVADORES:
        assert cliente(cargo).get("/acompanhamento?subarea=pta").status_code == 403
        assert cliente(cargo).get("/performance?escopo=pta").status_code == 403
    assert cliente("cto").get("/acompanhamento?subarea=dev").json()["kpis"]["projetos"] == 1
    assert cliente("lider").get("/acompanhamento?subarea=pta").status_code == 200
    assert cliente("gerente").get("/acompanhamento").status_code == 403


def test_performance_filtra_antes_de_calcular(monkeypatch):
    ligar(monkeypatch, _banco(pesos_arquetipo=[{"arquetipo": "padrao"}]))
    import routers.performance as rota

    calculados = []
    monkeypatch.setattr(rota, "calcular_por_sprint",
                        lambda _c, pessoa, *_a: calculados.extend(pessoa["operacional_ids"]) or {})
    for cargo, esperado in (("operacoes", ["o-tech"]), ("coo", ["o-prod", "o-tech"]), ("lider", ["o-prod", "o-tech"])):
        calculados.clear()
        assert cliente(cargo).get("/performance").status_code == 200
        assert sorted(calculados) == esperado
    url = "/performance/{0}/historico?operacional_ids=o-{0}"
    for cargo in OBSERVADORES:
        assert cliente(cargo).get(url.format("pta")).status_code == 403
    assert cliente("operacoes").get(url.format("prod")).status_code == 403


def test_diretoria_nao_alcanca_o_pta_nas_telas_de_lideranca(monkeypatch):
    ligar(monkeypatch, _banco(
        task_classificacoes=[{"id": f"c-{p}", "task_id": f"t-{p}", "status": "em_revisao", "criado_em": "2026-01-01"}
                             for p in ("tech", "pta")],
        pessoa=[{"id": "1", "nome": "Ana", "email": "ana@citi.org.br", "cargo": "operacional"}],
    ))
    for cargo in ("cto", "coo"):
        tc = cliente(cargo)
        assert [t["task_id"] for t in tc.get("/classificador/revisao").json()] == ["t-tech"]
        assert tc.get("/classificador/tasks/t-pta").status_code == 403
        assert tc.get("/sprints/s-pta/meta").status_code == 403
        assert tc.get("/sprints/s-pta/meta/eventos").status_code == 403
        assert tc.get("/avaliacoes/historico?project_id=pta").status_code == 403
        assert tc.get("/avaliacoes/s-pta/pendencias").status_code == 403
        assert tc.get("/search?q=python&subarea=pta").json()["results"] == []
        assert tc.get("/pessoas").json()[0]["projetos"] == ["Alfa", "Beta"]
    assert sorted(t["task_id"] for t in cliente("lider").get("/classificador/revisao").json()) == ["t-pta", "t-tech"]
    assert cliente("lider").get("/pessoas").json()[0]["projetos"] == ["Alfa", "Beta", "Segredo"]


def test_cs_do_pta(monkeypatch):
    pid = {"tech": "11111111-1111-1111-1111-111111111111", "pta": "22222222-2222-2222-2222-222222222222"}
    doc = "33333333-3333-3333-3333-333333333333"
    ligar(monkeypatch, Banco({
        "projects": [{"id": pid["tech"], "subarea": "dados"}, {"id": pid["pta"], "subarea": "pta"}],
        "cs_documentos": [{"id": doc, "project_id": pid["pta"], "titulo": "x", "extensao": "pdf"}],
    }))
    tc = cliente("coo")
    assert tc.get(f"/cs/projetos/{pid['tech']}/documentos").status_code == 200
    assert tc.get(f"/cs/projetos/{pid['pta']}/documentos").status_code == 403
    assert tc.get(f"/cs/projetos/{pid['pta']}/homologacao").status_code == 403
    assert tc.get(f"/cs/documentos/{doc}/arquivo").status_code == 403


def test_foto_so_a_propria(monkeypatch):
    ligar(monkeypatch, Banco({"pessoa": [{"id": "id-cto", "nome": "Júlia"}]}))
    assert cliente("cto").delete("/fotos/outra-pessoa").status_code == 403


def test_auth_me_reemite_a_sessao_quando_o_cargo_mudou(monkeypatch):
    ligar(monkeypatch, Banco({"pessoa": [{"id": "id-operacional", "nome": "A", "email": "a@citi.org.br",
                                          "cargo": "operacoes"}]}))
    resposta = cliente("operacional").get("/auth/me")
    assert resposta.json()["cargo"] == "operacoes"
    assert "docudata_session" in resposta.cookies
    ligar(monkeypatch, Banco({"pessoa": [{"id": "id-gerente", "nome": "G", "email": "g@citi.org.br",
                                          "cargo": "gerente"}]}))
    assert "docudata_session" not in cliente("gerente").get("/auth/me").cookies


@pytest.mark.parametrize("cargo", OBSERVADORES)
def test_observador_nao_entra_em_squad(monkeypatch, cargo):
    ligar(monkeypatch, _banco(pessoa=[{"id": "1", "email": "Obs@citi.org.br", "cargo": cargo}]))
    resposta = cliente("lider").post("/operacionais", json={"project_id": "tech", "nome": "Obs", "email": "obs@citi.org.br"})
    assert resposta.status_code == 409
    resposta = cliente("lider").patch("/operacionais/o-tech", json={"email": "obs@citi.org.br"})
    assert resposta.status_code == 409


def test_evento_de_projeto_na_agenda_e_so_leitura(monkeypatch):
    ligar(monkeypatch, Banco())
    import routers.agenda as rota

    mexidos = []
    evento = {"id": "e1", "organizer": {"self": True},
              "extendedProperties": {"shared": {"docudata_projeto": "tech"}}}
    monkeypatch.setattr(rota, "_minha_conexao", lambda *_: {})
    monkeypatch.setattr(rota.google, "buscar", lambda _c, _i: evento)
    monkeypatch.setattr(rota.google, "apagar", lambda *_: mexidos.append("apagar"))
    monkeypatch.setattr(rota.google, "alterar", lambda *_: mexidos.append("alterar"))
    for cargo in OBSERVADORES:
        assert cliente(cargo).delete("/agenda/eventos/e1").status_code == 403
        assert cliente(cargo).patch("/agenda/eventos/e1", json={"titulo": "novo"}).status_code == 403
    assert mexidos == []
    assert cliente("lider").delete("/agenda/eventos/e1").status_code == 204
    evento.pop("extendedProperties")  # compromisso pessoal continua sendo dela
    assert cliente("cto").delete("/agenda/eventos/e1").status_code == 204


def test_mcp_esconde_o_que_o_perfil_nao_faz(monkeypatch):
    monkeypatch.setenv("MCP_HABILITADO", "true")
    monkeypatch.setenv("MCP_URL_PUBLICA", "https://backend.test")
    srv = servidor.criar_servidor()

    def nomes(cargo):
        monkeypatch.setattr(chamada, "pessoa_atual", lambda: {"id": "p", "email": "e", "nome": "n", "cargo": cargo})
        return {t.name for t in asyncio.run(srv.list_tools())}

    lideranca = servidor.SO_LIDERANCA
    for cargo in ("cto", "coo"):
        assert lideranca <= nomes(cargo) and not nomes(cargo) & servidor.ACOES
    assert nomes("operacoes") & lideranca == lideranca - {"historico_avaliacoes"}
    assert not nomes("operacoes") & servidor.ACOES
    assert servidor.ACOES <= nomes("gerente") and not nomes("gerente") & lideranca
