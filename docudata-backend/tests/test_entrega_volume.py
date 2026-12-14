"""Entrega meio pontos, meio volume (decisão do Líder, 2026-12-14): cada task
conta 1 na metade de volume, independente do peso 1-2-3-5."""
import pytest

import services.performance as perf
from services.pontuacao import atualizar_entrega_snapshot, nota_relativa, piso_tasks
from tests.test_entrega_viva import FECHOU, Fake, _concluiu, _linha_de


def _atrib(**over):
    base = {
        "entrega_modo": "PONTOS_ATRIBUIDOS", "entrega_pontos_concluidos": 5,
        "entrega_pontos_alocados": 10, "entrega_pontos_penalizados": 0,
        "entrega_tasks_concluidas": 3, "entrega_tasks_alocadas": 4,
    }
    base.update(over)
    return base


def test_atribuicao_mistura_pontos_e_volume():
    # pontos 5/10 = 50; volume 3/4 = 75 -> 62,5
    assert perf._entrega_atribuicao([_atrib()]) == 62.5


def test_atribuicao_task_grande_pesa_so_na_metade_de_pontos():
    # Fez a task de 5 e deixou quatro de 1: pontos 5/9 = 55,56; volume 1/5 = 20
    linha = _atrib(entrega_pontos_concluidos=5, entrega_pontos_alocados=9, entrega_tasks_concluidas=1, entrega_tasks_alocadas=5)
    assert perf._entrega_atribuicao([linha]) == pytest.approx(37.78, abs=0.01)


def test_desconto_por_atraso_fica_so_nos_pontos():
    # pontos (5 - 2)/10 = 30; volume 4/4 = 100 -> 65
    linha = _atrib(entrega_pontos_penalizados=2, entrega_tasks_concluidas=4)
    assert perf._entrega_atribuicao([linha]) == 65.0


def test_sprint_sem_contagem_de_tasks_fica_so_em_pontos():
    linha = _atrib(entrega_tasks_concluidas=None, entrega_tasks_alocadas=None)
    assert perf._entrega_atribuicao([linha]) == 50.0
    assert "nota_volume" not in perf._detalhe_entrega([linha])


def test_detalhe_mostra_as_duas_metades():
    d = perf._detalhe_entrega([_atrib()])
    assert d["nota_pontos"] == 50.0
    assert d["nota_volume"] == 75.0
    assert (d["tasks_concluidas"], d["tasks_alocadas"], d["peso_volume"]) == (3, 4, 0.5)


def test_nota_relativa_aplica_teto_em_cada_metade():
    # pontos 6/2 = 3 -> teto 1,5 -> 100; tasks 1/2 = 0,5 -> 33,33
    assert nota_relativa(6, 2, 1, 2, 1.5) == pytest.approx(66.67, abs=0.01)
    assert nota_relativa(6, 2, None, None, 1.5) == 100.0


def test_piso_de_tasks_acompanha_o_tamanho_medio_das_tasks():
    assert piso_tasks(2, {"a": 8}, {"a": 2}) == 0.5
    assert piso_tasks(2, {}, {}) == 2


def test_entrega_viva_atualiza_contagem_de_tasks_e_nunca_encolhe_o_alocado():
    linha = {
        "id": "l-ana", "operacional_id": "ana", "sprint_id": "s1", "projeto_id": "p1",
        "finalizado_em": FECHOU, "entrega_modo": "PONTOS_ATRIBUIDOS",
        "entrega_pontos_alocados": 6, "entrega_pontos_concluidos": 0, "entrega_pontos_penalizados": 0,
        "entrega_tasks_concluidas": 0, "entrega_tasks_alocadas": 3, "entrega_denominador_tasks": None,
    }
    fake = Fake(
        pontuacao_operacional_sprint=[linha],
        tasks=[
            {"id": "t1", "sprint_id": "s1", "operacional_id": "ana", "pontos": 3, "coluna_kanban": "concluida"},
            {"id": "t2", "sprint_id": "s1", "operacional_id": "ana", "pontos": 1, "coluna_kanban": "planejado"},
        ],
        task_transicoes=[_concluiu("t1", "ana")],
    )
    atualizar_entrega_snapshot(fake, "s1")
    ana = _linha_de(fake, "ana")
    assert ana["entrega_tasks_concluidas"] == 1
    assert ana["entrega_tasks_alocadas"] == 3


def test_entrega_viva_sem_coluna_de_volume_nao_grava_volume():
    linha = {
        "id": "l-ana", "operacional_id": "ana", "sprint_id": "s1", "projeto_id": "p1",
        "finalizado_em": FECHOU, "entrega_modo": "PONTOS_ATRIBUIDOS",
        "entrega_pontos_alocados": 3, "entrega_pontos_concluidos": 0, "entrega_pontos_penalizados": 0,
    }
    fake = Fake(
        pontuacao_operacional_sprint=[linha],
        tasks=[{"id": "t1", "sprint_id": "s1", "operacional_id": "ana", "pontos": 3, "coluna_kanban": "concluida"}],
        task_transicoes=[_concluiu("t1", "ana")],
    )
    atualizar_entrega_snapshot(fake, "s1")
    assert "entrega_tasks_concluidas" not in _linha_de(fake, "ana")
