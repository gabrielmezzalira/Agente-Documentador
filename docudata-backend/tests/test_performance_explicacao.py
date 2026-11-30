"""Explicação da nota da Performance: a conta que vai junto com cada item do
ranking precisa bater com a nota exibida e mostrar os insumos de cada dimensão."""
import pytest

import services.performance as perf

_PESOS = {
    "padrao": {
        "arquetipo": "padrao", "peso_gerente": 0.5, "peso_entrega": 0.3,
        "peso_qualidade": 0.1, "peso_autonomia": 0.1, "peso_commit_qualidade": 0.5,
        "peso_pergunta3_autonomia": 0.5,
    },
}


@pytest.fixture(autouse=True)
def _sem_banco(monkeypatch):
    monkeypatch.setattr(perf, "_arquetipos_dos_projetos", lambda client, ids: {i: "padrao" for i in ids})


def _linha(sprint_fim, **overrides):
    base = {
        "operacional_id": "op-1", "sprint_id": f"sprint-{sprint_fim}", "projeto_id": "proj-1",
        "sprint_fim": sprint_fim, "entrega_modo": "PONTOS_ATRIBUIDOS",
        "gerente_media": 4.0, "gerente_pergunta3": 4,
        "entrega_pontos_concluidos": 8, "entrega_pontos_alocados": 10, "entrega_pontos_penalizados": 1.5,
        "qualidade_reaberturas": 1, "qualidade_tasks_concluidas": 4, "qualidade_commit_media": 8.0,
        "autonomia_bloqueios_resolvidos_proprio": 1, "autonomia_bloqueios_totais": 2,
        "bonus_pontos_extra": 2, "bonus_pontos_inovacao": 4,
    }
    base.update(overrides)
    return base


def _dim(explicacao, key):
    return next(d for d in explicacao["dimensoes"] if d["key"] == key)


def test_conta_bate_com_a_nota():
    r = perf._calcular_janela(None, [_linha("2026-11-20")], 1, _PESOS)
    exp = r["explicacao"]
    assert exp["score_final"] == r["score_final"]
    assert round(sum(d["contribuicao"] for d in exp["dimensoes"] if d["contribuicao"] is not None), 2) == pytest.approx(exp["base"], abs=0.02)
    assert exp["bonus"]["aplicado"] == r["bonus_extra"]
    assert exp["score_final"] == round(min(exp["base"] + exp["bonus"]["aplicado"], 100), 2)
    assert exp["sprints"] == 1


def test_detalhe_de_cada_dimensao():
    exp = perf._calcular_janela(None, [_linha("2026-11-20")], 1, _PESOS)["explicacao"]

    entrega = _dim(exp, "entrega")
    assert entrega["valor"] == 65.0  # (8 - 1,5) / 10
    assert entrega["detalhe"] == {"modo": "PONTOS_ATRIBUIDOS", "concluidos": 8, "penalizados": 1.5, "alocados": 10, "efetivos": 6.5}

    gerente = _dim(exp, "gerente")
    assert gerente["valor"] == 80.0
    assert gerente["detalhe"] == {"notas": [4.0], "media": 4.0}

    qualidade = _dim(exp, "qualidade")
    assert qualidade["detalhe"]["reaberturas"] == 1
    assert qualidade["detalhe"]["tasks_concluidas"] == 4
    assert qualidade["detalhe"]["retrabalho_score"] == 75.0
    assert qualidade["detalhe"]["commit_media"] == 8.0
    assert qualidade["detalhe"]["commit_score"] == 80.0
    assert qualidade["detalhe"]["peso_commit"] == 0.5
    assert qualidade["valor"] == 77.5

    autonomia = _dim(exp, "autonomia")
    assert autonomia["detalhe"]["bloqueios_resolvidos"] == 1
    assert autonomia["detalhe"]["bloqueios_totais"] == 2
    assert autonomia["detalhe"]["bloqueio_score"] == 50.0
    assert autonomia["detalhe"]["pergunta3_notas"] == [4]
    assert autonomia["detalhe"]["pergunta3_score"] == 80.0
    assert autonomia["valor"] == 65.0

    bonus = exp["bonus"]
    assert bonus["pontos_extra"] == 2
    assert bonus["pontos_inovacao"] == 4
    assert bonus["bruto"] == 4.0  # 2 + 4 × 0,5
    assert bonus["teto"] == perf.BONUS_EXTRA_TETO
    assert bonus["aplicado"] == 4.0


def test_dimensao_sem_dado_redistribui_o_peso():
    linha = _linha(
        "2026-11-20", qualidade_tasks_concluidas=0, qualidade_reaberturas=0, qualidade_commit_media=None,
        bonus_pontos_extra=0, bonus_pontos_inovacao=0,
    )
    exp = perf._calcular_janela(None, [linha], 1, _PESOS)["explicacao"]
    qualidade = _dim(exp, "qualidade")
    assert qualidade["valor"] is None
    assert qualidade["contribuicao"] is None
    assert qualidade["peso_efetivo"] == 0
    # 0,9 de peso disponível: cada peso vira peso / 0,9
    assert _dim(exp, "gerente")["peso_efetivo"] == pytest.approx(0.5 / 0.9, abs=0.0001)
    assert sum(d["peso_efetivo"] for d in exp["dimensoes"]) == pytest.approx(1.0)


def test_bonus_limitado_ao_teto_e_nota_limitada_a_100():
    linha = _linha(
        "2026-11-20", gerente_media=5.0, gerente_pergunta3=5, entrega_pontos_concluidos=10,
        entrega_pontos_penalizados=0, qualidade_reaberturas=0, qualidade_commit_media=10.0,
        autonomia_bloqueios_resolvidos_proprio=2, bonus_pontos_extra=9,
    )
    exp = perf._calcular_janela(None, [linha], 1, _PESOS)["explicacao"]
    assert exp["bonus"]["bruto"] == 11.0
    assert exp["bonus"]["aplicado"] == perf.BONUS_EXTRA_TETO
    assert exp["limitado_a_100"] is True
    assert exp["score_final"] == 100.0


def test_entrega_relativa_lista_as_notas_por_sprint():
    linhas = [
        _linha("2026-11-20", entrega_modo="PONTOS_RELATIVO", entrega_nota_relativa=90.0,
               entrega_pontos_pessoa=9, entrega_denominador=6.0),
        _linha("2026-11-13", entrega_modo="PONTOS_RELATIVO", entrega_nota_relativa=70.0,
               entrega_pontos_pessoa=7, entrega_denominador=6.0),
    ]
    exp = perf._calcular_janela(None, linhas, 2, _PESOS)["explicacao"]
    entrega = _dim(exp, "entrega")
    assert entrega["valor"] == 80.0
    assert entrega["detalhe"]["modo"] == "PONTOS_RELATIVO"
    assert entrega["detalhe"]["notas_relativas"] == [90.0, 70.0]
