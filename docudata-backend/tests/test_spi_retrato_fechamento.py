"""SPI por sprint com o retrato do fechamento: ao confirmar a avaliação, o SPI da sprint fica
guardado; mexer nas tasks depois (concluir atrasado, levar para a próxima) não muda o retrato."""
from fastapi.testclient import TestClient

from services.previsto_sprint import congelar_spi_da_sprint, spi_da_sprint
from tests.fake_supabase import FakeClient


def _task(tid, sprint, pontos, coluna, prevista=True, extra=False):
    return {"id": tid, "sprint_id": sprint, "pontos": pontos, "coluna_kanban": coluna, "extra": extra,
            "prevista_no_inicio": prevista, "surgiu_na_sprint": False}


def _fake():
    return FakeClient({
        "projects": [{"id": "p1"}],
        "sprints": [
            {"id": "s1", "project_id": "p1", "numero": 1, "iniciada": True, "avaliacao_completa_em": "2026-12-01T00:00:00+00:00"},
            {"id": "s2", "project_id": "p1", "numero": 2, "iniciada": True, "avaliacao_completa_em": None},
        ],
        "tasks": [
            _task("a", "s1", 5, "concluida"), _task("b", "s1", 5, "em_andamento"),
            _task("x", "s1", 3, "concluida", extra=True),  # extra não conta
            _task("c", "s2", 4, "concluida"), _task("d", "s2", 4, "planejado"),
        ],
    })


def test_spi_da_sprint_ignora_extras():
    assert spi_da_sprint(_fake(), "s1") == {"pontos_previstos": 10, "pontos_realizados": 5, "spi": 0.5}


def test_congelar_guarda_o_retrato_e_mexer_depois_nao_muda():
    fake = _fake()
    congelar_spi_da_sprint(fake, "s1")
    # depois do fechamento: a task pendente foi levada para a sprint 2 e concluída lá
    t = next(t for t in fake.tables["tasks"] if t["id"] == "b")
    t.update({"sprint_id": "s2", "coluna_kanban": "concluida"})
    s1 = next(s for s in fake.tables["sprints"] if s["id"] == "s1")
    assert (s1["spi_fechamento"], s1["pontos_previstos_fechamento"], s1["pontos_realizados_fechamento"]) == (0.5, 10, 5)


def test_rota_mostra_retrato_das_fechadas_e_valor_ao_vivo_da_atual(monkeypatch, autenticar):
    from main import app

    fake = _fake()
    congelar_spi_da_sprint(fake, "s1")
    next(t for t in fake.tables["tasks"] if t["id"] == "b").update({"sprint_id": "s2"})  # levada adiante
    import sys
    for nome, mod in list(sys.modules.items()):
        if nome.startswith(("routers.", "services.")) and hasattr(mod, "get_client"):
            monkeypatch.setattr(mod, "get_client", lambda: fake)
    api = autenticar(TestClient(app), "owner")
    r = api.get("/metricas/p1/spi")
    assert r.status_code == 200, r.text
    por_numero = {p["sprint_numero"]: p for p in r.json()}
    assert por_numero[1]["spi"] == 0.5 and por_numero[1]["retrato"] is True and por_numero[1]["fechada"] is True
    assert por_numero[2]["retrato"] is False and por_numero[2]["fechada"] is False


def test_sprint_fechada_antes_do_retrato_existir_mostra_o_valor_atual():
    fake = _fake()
    s1 = next(s for s in fake.tables["sprints"] if s["id"] == "s1")
    assert "spi_fechamento" not in s1  # sprint antiga, sem retrato: a rota cai no cálculo ao vivo
