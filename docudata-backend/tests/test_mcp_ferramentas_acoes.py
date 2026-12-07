"""Ações: mandam o corpo que o site manda e marcam o autor como 'via Claude'."""
import asyncio
import json as _json

import pytest

from mcp_remoto import chamada
from mcp_remoto import ferramentas_acoes as a

PESSOA = {"id": "pg", "email": "g@citi.org.br", "nome": "Gabi", "cargo": "gerente"}


@pytest.fixture
def rotas(monkeypatch):
    chamadas = []

    async def falso(metodo, caminho, *, pessoa, params=None, json=None, data=None, files=None):
        chamadas.append({"metodo": metodo, "caminho": caminho, "params": params, "json": json, "data": data, "files": files})
        if caminho == "/projects":
            return [{"id": "pA", "name": "Alfa", "subarea": "dados"}] if params["subarea"] == "dados" else []
        if caminho == "/projects/pA/sprints":
            return [{"id": "s1", "numero": 2}]
        return {"ok": True}

    monkeypatch.setattr(chamada, "chamar", falso)
    monkeypatch.setattr(chamada, "pessoa_atual", lambda: PESSOA)
    return chamadas


def test_mover_task_manda_autor_via_claude(rotas):
    asyncio.run(a.mover_task("t1", "em_andamento"))
    c = rotas[-1]
    assert (c["metodo"], c["caminho"]) == ("POST", "/tasks/t1/mover")
    assert c["params"] == {"coluna_destino": "em_andamento", "autor": "Gabi (via Claude)", "motivo": None}


def test_criar_task_resolve_projeto_e_sprint(rotas):
    asyncio.run(a.criar_task("Alfa", "Montar ETL", funcionalidade_id="f1", sprint=2))
    c = rotas[-1]
    assert (c["metodo"], c["caminho"]) == ("POST", "/tasks")
    assert c["json"]["project_id"] == "pA" and c["json"]["sprint_id"] == "s1" and c["json"]["titulo"] == "Montar ETL"


def test_registrar_daily_manda_formulario(rotas):
    asyncio.run(a.registrar_daily("Alfa", 2, "2026-12-07", feito="ETL", proximo="testes"))
    c = rotas[-1]
    assert c["caminho"] == "/sprint-docs/daily"
    assert c["data"] == {"projeto_id": "pA", "sprint_numero": "2", "data": "2026-12-07", "feito": "ETL", "proximo": "testes"}


def test_registrar_planning_serializa_listas_e_marca_sem_itens(rotas):
    asyncio.run(a.registrar_planning("Alfa", 2, descricao="d", squad="s", periodo_inicio="2026-12-01",
                                     periodo_fim="2026-12-14", horas_disponiveis=40, horas_estimadas=30,
                                     itens_backlog=[{"item": "ETL"}]))
    d = rotas[-1]["data"]
    assert _json.loads(d["itens_backlog"]) == [{"item": "ETL"}]
    assert d["sem_dependencias"] == "true" and d["sem_riscos"] == "true" and d["sem_carry_over"] == "true"


def test_registrar_ata_vira_anexo_de_texto(rotas):
    asyncio.run(a.registrar_ata("Alfa", 2, "Reunião com o cliente..."))
    nome, conteudo, tipo = rotas[-1]["files"]["anexo"]
    assert nome.endswith(".txt") and conteudo == "Reunião com o cliente...".encode() and tipo == "text/plain"


def test_aprovar_e_concluir_mandam_autor(rotas):
    asyncio.run(a.aprovar_task("t1"))
    assert rotas[-1]["params"] == {"autor": "Gabi (via Claude)"}
    asyncio.run(a.concluir_funcionalidade("f1"))
    assert rotas[-1]["json"] == {"status": "concluida", "autor": "Gabi (via Claude)"}


def test_gerar_documento_manda_ingestion_id(rotas):
    asyncio.run(a.gerar_documento("Alfa", "daily", sprint=2, ingestion_id="i1"))
    c = rotas[-1]
    assert (c["metodo"], c["caminho"]) == ("POST", "/generate")
    assert c["json"] == {"projeto_id": "pA", "tipo_doc": "daily", "sprint_numero": 2, "ingestion_id": "i1"}
