"""Ferramentas de leitura: cada uma chama a rota que o site usa."""
import asyncio

import pytest

from mcp_remoto import chamada
from mcp_remoto import ferramentas_leitura as f

PESSOA = {"id": "pg", "email": "g@citi.org.br", "nome": "Gabi", "cargo": "gerente"}


@pytest.fixture
def rotas(monkeypatch):
    respostas = {
        ("GET", "/projects"): lambda params: [{"id": "pA", "name": "Alfa", "client": "X", "subarea": "dados"}] if params["subarea"] == "dados" else [],
        ("GET", "/projects/pA"): lambda params: {"id": "pA", "name": "Alfa"},
        ("GET", "/projects/pA/sprints"): lambda params: [{"id": "s1", "numero": 1}],
        ("GET", "/funcionalidades"): lambda params: [{"id": "f1", "titulo": "Login"}],
        ("GET", "/tasks"): lambda params: [{"id": "t1", "operacional_id": params.get("operacional_id")}],
        ("GET", "/operacionais/projects/pA"): lambda params: [{"id": "op-g", "email": "G@citi.org.br"}],
        ("GET", "/ingestions/pA/1"): lambda params: [
            {"id": "i1", "tipo_documentacao": "daily", "file_name": "daily", "extracted_content": {"resumo": "r", "tarefas": ["x"], "campos_daily": {"feito": "x", "bloqueio": "y"}, "tecnologias": []}, "created_at": "2026-12-01"},
            {"id": "i2", "tipo_documentacao": "commit", "file_name": "c", "created_at": "2026-12-01"},
            {"id": "i4", "tipo_documentacao": "ata", "file_name": "ata", "extracted_content": {"resumo": "r", "tarefas": [], "decisoes": [], "contexto_cliente": ""}, "created_at": "2026-12-02"},
            {"id": "i3", "tipo_documentacao": None, "file_name": "task_event:abc", "created_at": "2026-12-01"}],
    }
    chamadas = []

    async def falso(metodo, caminho, *, pessoa, params=None, json=None, data=None, files=None):
        chamadas.append((metodo, caminho, params, json))
        return respostas[(metodo, caminho)](params or {})

    async def falso_projeto(pessoa, nome_ou_id):
        return {"id": "pA", "name": "Alfa"}

    async def falso_sprint(pessoa, project_id, numero_ou_id):
        return {"id": "s1", "numero": 1}

    async def falso_op(pessoa, project_id):
        return "op-g"

    monkeypatch.setattr(chamada, "chamar", falso)
    monkeypatch.setattr(chamada, "projeto", falso_projeto)
    monkeypatch.setattr(chamada, "sprint", falso_sprint)
    monkeypatch.setattr(chamada, "meu_operacional_id", falso_op)
    monkeypatch.setattr(chamada, "pessoa_atual", lambda: PESSOA)
    monkeypatch.setattr(f, "_papel", lambda pessoa, pid: "operacional")
    return chamadas


def test_meus_projetos_traz_papel_por_projeto(rotas):
    assert asyncio.run(f.meus_projetos()) == [{"id": "pA", "nome": "Alfa", "cliente": "X", "subarea": "Tech", "papel": "operacional"}]


def test_tasks_minhas_filtra_pelo_operacional_da_pessoa(rotas):
    asyncio.run(f.tasks("Alfa", sprint=1, minhas=True))
    metodo, caminho, params, _ = rotas[-1]
    assert (metodo, caminho) == ("GET", "/tasks")
    assert params == {"project_id": "pA", "sprint_id": "s1", "coluna": None, "operacional_id": "op-g"}


def test_documentacao_pula_commits_e_eventos_de_task(rotas):
    docs = asyncio.run(f.documentacao("Alfa", sprint=1))
    assert [d["id"] for d in docs] == ["i1", "i4"]
    assert docs[0]["conteudo"] == {"feito": "x", "bloqueio": "y"}
    assert docs[1]["conteudo"] == {"resumo": "r"}


def test_nenhuma_ferramenta_de_leitura_le_o_banco_direto():
    import inspect
    assert ".table(" not in inspect.getsource(f)
