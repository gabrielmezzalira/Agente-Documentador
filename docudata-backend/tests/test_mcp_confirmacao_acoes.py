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
    assert nomes == {"apagar_task", "rejeitar_task", "reabrir_funcionalidade", "avaliar_operacional",
                     "confirmar_avaliacoes_da_sprint"}
