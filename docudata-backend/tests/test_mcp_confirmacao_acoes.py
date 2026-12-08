"""Ações sensíveis: a prévia não grava nada; só o código certo executa."""
import asyncio

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from mcp_remoto import chamada
from mcp_remoto import ferramentas_acoes as a

PESSOA = {"id": "pg", "email": "g@citi.org.br", "nome": "Gabi", "cargo": "gerente"}


@pytest.fixture
def rotas(monkeypatch):
    chamadas = []

    async def falso(metodo, caminho, *, pessoa, params=None, json=None, data=None, files=None):
        chamadas.append((metodo, caminho, json))
        if caminho == "/tasks/t1":
            return {"id": "t1", "titulo": "Montar ETL", "operacional_id": "op1", "project_id": "pA"}
        return {"ok": True}

    monkeypatch.setattr(chamada, "chamar", falso)
    monkeypatch.setattr(chamada, "pessoa_atual", lambda: PESSOA)
    return chamadas


def _escritas(chamadas):
    return [c for c in chamadas if c[0] != "GET"]


def test_previa_nao_grava_e_explica_o_impacto(rotas):
    previa = asyncio.run(a.rejeitar_task("t1", "faltou teste"))
    assert "Montar ETL" in previa["previa"] and "Qualidade" in previa["previa"]
    assert previa["codigo_confirmacao"]
    assert _escritas(rotas) == []


def test_codigo_certo_executa(rotas):
    codigo = asyncio.run(a.rejeitar_task("t1", "faltou teste"))["codigo_confirmacao"]
    asyncio.run(a.rejeitar_task("t1", "faltou teste", confirmacao=codigo))
    assert _escritas(rotas) == [("POST", "/tasks/t1/rejeitar", {"motivo": "faltou teste", "autor": "Gabi (via Claude)"})]


def test_codigo_de_outro_argumento_e_recusado(rotas):
    codigo = asyncio.run(a.rejeitar_task("t1", "faltou teste"))["codigo_confirmacao"]
    with pytest.raises(ToolError, match="não bate"):
        asyncio.run(a.rejeitar_task("t1", "outro motivo", confirmacao=codigo))
    assert _escritas(rotas) == []


def test_apagar_task_tambem_pede_confirmacao(rotas):
    previa = asyncio.run(a.apagar_task("t1"))
    assert "não dá para desfazer" in previa["previa"]
    asyncio.run(a.apagar_task("t1", confirmacao=previa["codigo_confirmacao"]))
    assert _escritas(rotas) == [("DELETE", "/tasks/t1", None)]


def test_todas_as_sensiveis_registradas_como_destrutivas():
    nomes = {fn.__name__ for fn in a.SENSIVEIS}
    assert nomes == {"apagar_task", "rejeitar_task", "reabrir_funcionalidade", "avaliar_operacional", "editar_projeto", "editar_funcionalidade",
                     "confirmar_avaliacoes_da_sprint"}


# ---------- avaliar_operacional, confirmar_avaliacoes_da_sprint, reabrir_funcionalidade ----------

@pytest.fixture
def rotas_projeto(monkeypatch):
    chamadas = []

    async def falso(metodo, caminho, *, pessoa, params=None, json=None, data=None, files=None):
        chamadas.append((metodo, caminho, json))
        if caminho == "/projects":
            return [{"id": "pA", "name": "Projeto A"}] if (params or {}).get("subarea") == "dados" else []
        if caminho == "/projects/pA/sprints":
            return [{"id": "s3", "numero": 3}]
        if caminho == "/funcionalidades/f1":
            return {"id": "f1", "titulo": "Painel de vendas"}
        return {"ok": True}

    monkeypatch.setattr(chamada, "chamar", falso)
    monkeypatch.setattr(chamada, "pessoa_atual", lambda: PESSOA)
    return chamadas


RESPOSTAS = dict(resposta_1=4, resposta_2=3, resposta_3=5, resposta_4=4, resposta_5=2, resposta_7=3)


def test_avaliar_previa_nao_grava_e_avisa_que_substitui(rotas_projeto):
    previa = asyncio.run(a.avaliar_operacional("Projeto A", 3, "op1", **RESPOSTAS))
    assert "substitui" in previa["previa"] and "op1" in previa["previa"]
    assert previa["codigo_confirmacao"]
    assert _escritas(rotas_projeto) == []


def test_avaliar_codigo_certo_manda_o_corpo_da_rota(rotas_projeto):
    codigo = asyncio.run(a.avaliar_operacional("Projeto A", 3, "op1", **RESPOSTAS))["codigo_confirmacao"]
    asyncio.run(a.avaliar_operacional("Projeto A", 3, "op1", **RESPOSTAS, confirmacao=codigo))
    assert _escritas(rotas_projeto) == [("POST", "/avaliacoes", {
        "operacional_id": "op1", "sprint_id": "s3", "resposta_1": 4, "resposta_2": 3, "resposta_3": 5,
        "resposta_4": 4, "resposta_5": 2, "resposta_7": 3})]


def test_avaliar_mudar_uma_resposta_invalida_o_codigo(rotas_projeto):
    codigo = asyncio.run(a.avaliar_operacional("Projeto A", 3, "op1", **RESPOSTAS))["codigo_confirmacao"]
    mudada = {**RESPOSTAS, "resposta_5": 5}
    with pytest.raises(ToolError, match="não bate"):
        asyncio.run(a.avaliar_operacional("Projeto A", 3, "op1", **mudada, confirmacao=codigo))
    assert _escritas(rotas_projeto) == []


def test_confirmar_avaliacoes_previa_avisa_que_trava_a_pontuacao_e_so_o_codigo_executa(rotas_projeto):
    previa = asyncio.run(a.confirmar_avaliacoes_da_sprint("Projeto A", 3))
    assert "trava" in previa["previa"] and "pontuação" in previa["previa"]
    assert _escritas(rotas_projeto) == []
    with pytest.raises(ToolError, match="não bate"):
        asyncio.run(a.confirmar_avaliacoes_da_sprint("Projeto A", 3, confirmacao="1.abc"))
    asyncio.run(a.confirmar_avaliacoes_da_sprint("Projeto A", 3, confirmacao=previa["codigo_confirmacao"]))
    assert _escritas(rotas_projeto) == [("POST", "/avaliacoes/s3/confirmar", None)]


def test_reabrir_funcionalidade_previa_e_execucao(rotas_projeto):
    previa = asyncio.run(a.reabrir_funcionalidade("f1", "faltou validar"))
    assert "Painel de vendas" in previa["previa"]
    assert _escritas(rotas_projeto) == []
    with pytest.raises(ToolError, match="não bate"):
        asyncio.run(a.reabrir_funcionalidade("f1", "outro motivo", confirmacao=previa["codigo_confirmacao"]))
    asyncio.run(a.reabrir_funcionalidade("f1", "faltou validar", confirmacao=previa["codigo_confirmacao"]))
    assert _escritas(rotas_projeto) == [("PATCH", "/funcionalidades/f1", {
        "status": "em_andamento", "autor": "Gabi (via Claude)", "motivo": "faltou validar"})]


def test_registrar_aplica_destructive_hint_so_as_sensiveis(monkeypatch):
    from mcp_remoto import servidor
    monkeypatch.setenv("MCP_HABILITADO", "true")
    monkeypatch.setenv("MCP_URL_PUBLICA", "https://backend.test")
    srv = servidor.criar_servidor()
    monkeypatch.setattr(chamada, "pessoa_atual", lambda: {**PESSOA, "cargo": "owner"})
    por_nome = {t.name: t for t in asyncio.run(srv.list_tools())}
    for fn in a.SENSIVEIS:
        assert por_nome[fn.__name__].annotations.destructive_hint is True, fn.__name__
    for fn in a.ACOES:
        assert por_nome[fn.__name__].annotations.destructive_hint is False, fn.__name__


def test_criar_servidor_aceita_url_publica_sem_esquema(monkeypatch):
    from mcp_remoto import servidor
    monkeypatch.setenv("MCP_URL_PUBLICA", "backend.test/")
    srv = servidor.criar_servidor()
    assert str(srv.settings.auth.issuer_url).rstrip("/") == "https://backend.test"
    assert str(srv.settings.auth.resource_server_url) == "https://backend.test/mcp"


def test_editar_projeto_previa_mostra_arquetipo_e_so_o_codigo_grava(rotas_projeto):
    previa = asyncio.run(a.editar_projeto("Projeto A", descricao="Escopo novo", arquetipo="consultoria_discovery"))
    assert "padrão → consultoria e Discovery" in previa["previa"] and "Descrição" in previa["previa"]
    assert _escritas(rotas_projeto) == []
    with pytest.raises(ToolError, match="não bate"):
        asyncio.run(a.editar_projeto("Projeto A", descricao="Outro", arquetipo="consultoria_discovery",
                                     confirmacao=previa["codigo_confirmacao"]))
    asyncio.run(a.editar_projeto("Projeto A", descricao="Escopo novo", arquetipo="consultoria_discovery",
                                 confirmacao=previa["codigo_confirmacao"]))
    assert _escritas(rotas_projeto) == [
        ("PATCH", "/projects/pA/contrato", {"arquetipo": "consultoria_discovery"}),
        ("PATCH", "/projects/pA/descricao", {"description": "Escopo novo"})]


def test_editar_projeto_recusa_arquetipo_desconhecido(rotas_projeto):
    with pytest.raises(ToolError, match="arquetipo"):
        asyncio.run(a.editar_projeto("Projeto A", arquetipo="outro"))


def test_editar_funcionalidade_previa_e_execucao_com_autor(rotas_projeto):
    previa = asyncio.run(a.editar_funcionalidade("f1", titulo="Relatório de diagnóstico", sprint_alvo=2))
    assert "Painel de vendas" in previa["previa"] and "Relatório de diagnóstico" in previa["previa"]
    assert _escritas(rotas_projeto) == []
    asyncio.run(a.editar_funcionalidade("f1", titulo="Relatório de diagnóstico", sprint_alvo=2,
                                        confirmacao=previa["codigo_confirmacao"]))
    assert _escritas(rotas_projeto) == [("PATCH", "/funcionalidades/f1", {
        "titulo": "Relatório de diagnóstico", "sprint_alvo": "2", "autor": "Gabi (via Claude)"})]


def test_criar_funcionalidade_manda_o_corpo_do_site(rotas_projeto):
    asyncio.run(a.criar_funcionalidade("Projeto A", "F06", "Plano de ação", ["Plano aprovado pelo cliente"], 3))
    assert _escritas(rotas_projeto) == [("POST", "/funcionalidades", {
        "project_id": "pA", "id_funcional": "F06", "titulo": "Plano de ação",
        "criterios_aceite": ["Plano aprovado pelo cliente"], "sprint_alvo": "3", "prioridade": "should"})]
