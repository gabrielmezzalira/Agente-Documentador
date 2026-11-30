"""POST /sprint-docs/daily — a data informada vira a data da ingestão e do doc."""
from datetime import date, timedelta
from unittest.mock import AsyncMock

from tests.test_sprint_docs_planning_required_fields import (
    _PROJECT,
    _make_mock_client,
    _patch_and_client,
)


def _campos(data: str) -> dict:
    return {
        "projeto_id": "proj-1",
        "sprint_numero": "3",
        "data": data,
        "feito": "Ajustei o ETL",
        "proximo": "Validar com o cliente",
    }


def _capturar_insert_ingestion(mock_sb) -> list:
    inseridos = []
    original = mock_sb.table.side_effect

    def table(name):
        tbl = original(name)
        if name == "ingestions":
            insert_original = tbl.insert.side_effect

            def insert(payload):
                inseridos.append(payload)
                return insert_original(payload)

            tbl.insert.side_effect = insert
        return tbl

    mock_sb.table.side_effect = table
    return inseridos


def test_daily_retroativa_grava_data_escolhida(monkeypatch):
    mock_sb = _make_mock_client(project_data=_PROJECT)
    inseridos = _capturar_insert_ingestion(mock_sb)
    tc = _patch_and_client(monkeypatch, mock_sb)
    import routers.sprint_docs as sprint_docs_router
    ainvoke = sprint_docs_router.generation_graph.ainvoke

    resp = tc.post("/sprint-docs/daily", data=_campos("2026-09-10"))

    assert resp.status_code == 201
    assert inseridos[0]["created_at"] == "2026-09-10T12:00:00-03:00"
    assert inseridos[0]["file_name"] == "daily-2026-09-10"
    state = ainvoke.call_args.args[0]
    assert state["data_atual"] == "10/09/2026"
    assert state["data_referencia"] == "2026-09-10T12:00:00-03:00"


def test_daily_de_hoje_mantem_created_at_do_banco(monkeypatch):
    mock_sb = _make_mock_client(project_data=_PROJECT)
    inseridos = _capturar_insert_ingestion(mock_sb)
    tc = _patch_and_client(monkeypatch, mock_sb)
    import routers.sprint_docs as sprint_docs_router
    hoje = sprint_docs_router.datetime.now(sprint_docs_router._FUSO_CITI).date()

    resp = tc.post("/sprint-docs/daily", data=_campos(hoje.isoformat()))

    assert resp.status_code == 201
    assert "created_at" not in inseridos[0]
    state = sprint_docs_router.generation_graph.ainvoke.call_args.args[0]
    assert state["data_referencia"] is None


def test_daily_no_futuro_e_rejeitada(monkeypatch):
    mock_sb = _make_mock_client(project_data=_PROJECT)
    tc = _patch_and_client(monkeypatch, mock_sb)
    amanha = date.today() + timedelta(days=2)

    resp = tc.post("/sprint-docs/daily", data=_campos(amanha.isoformat()))

    assert resp.status_code == 400


def test_daily_com_data_invalida_e_rejeitada(monkeypatch):
    mock_sb = _make_mock_client(project_data=_PROJECT)
    tc = _patch_and_client(monkeypatch, mock_sb)

    resp = tc.post("/sprint-docs/daily", data=_campos("10/09/2026"))

    assert resp.status_code == 400


def test_doc_gerado_e_buscado_pelo_id_devolvido_pelo_grafo(monkeypatch):
    mock_sb = _make_mock_client(project_data=_PROJECT)
    tc = _patch_and_client(monkeypatch, mock_sb, generation_result={"erro_contexto": None, "doc_id": "doc-1"})

    resp = tc.post("/sprint-docs/daily", data=_campos("2026-09-10"))

    assert resp.status_code == 201
    assert resp.json()["doc_id"] == "doc-1"
