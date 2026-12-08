"""No ritmo do combinado: das funcionalidades cuja sprint alvo já passou (anterior à sprint
atual), quantas foram entregues (concluídas e aprovadas). Vai de 0 a 1 e não reinicia a
cada sprint: a sprint em andamento só é cobrada quando a próxima começar."""
from datetime import date, timedelta

from routers.painel import calcular_bloco_a, calcular_ritmo

APROVADA = "2026-12-01T00:00:00+00:00"


def _f(fid, alvo, entregue=False):
    return {"id": fid, "sprint_alvo": alvo, "status": "concluida" if entregue else "em_andamento",
            "aprovada_em": APROVADA if entregue else None}


def _sprints(atual, planejadas=()):
    return [{"numero": n, "iniciada": True} for n in range(1, atual + 1)] + [
        {"numero": n, "iniciada": False} for n in planejadas]


ESCOPO = ["1", "2", "2", "3", "4", "5"]  # Discovery Softvalle


def _escopo(entregues):
    return [_f(f"F0{i + 1}", a, entregue=(i + 1) in entregues) for i, a in enumerate(ESCOPO)]


def test_durante_a_primeira_sprint_nada_e_cobrado():
    r = calcular_ritmo(_escopo(set()), _sprints(1, planejadas=(2, 3, 4, 5)))
    assert r["indice"] is None and r["previstas"] == 0


def test_sprint_nova_comeca_e_o_ritmo_nao_zera():
    r = calcular_ritmo(_escopo({1}), _sprints(2))
    assert (r["indice"], r["previstas"], r["entregues"]) == (1.0, 1, 1)


def test_atraso_derruba_e_entrega_recupera():
    atrasado = calcular_ritmo(_escopo({1, 2}), _sprints(3))
    assert (atrasado["indice"], atrasado["previstas"], atrasado["entregues"]) == (0.667, 3, 2)
    recuperado = calcular_ritmo(_escopo({1, 2, 3}), _sprints(3))
    assert recuperado["indice"] == 1.0


def test_adiantado_nao_passa_de_1_nem_esconde_atraso():
    # F04 (sprint 3) adiantada não compensa a F03 (sprint 2) que faltou.
    r = calcular_ritmo(_escopo({1, 2, 4}), _sprints(3))
    assert (r["indice"], r["adiantadas"]) == (0.667, 1)


def test_concluida_sem_aprovacao_nao_conta():
    funcs = _escopo({1}) + []
    funcs[1] = {**funcs[1], "status": "concluida"}  # F02 concluída, sem aprovação
    r = calcular_ritmo(funcs, _sprints(3))
    assert r["entregues"] == 1


def test_sem_sprint_iniciada_ou_sem_sprint_alvo_nao_ha_ritmo():
    assert calcular_ritmo(_escopo(set()), _sprints(0, planejadas=(1, 2))) is None
    assert calcular_ritmo([_f("F1", None), _f("F2", "")], _sprints(2)) is None


def _projeto(tolerancia):
    hoje = date.today()
    return {"data_inicio": (hoje - timedelta(days=50)).isoformat(),
            "data_fim_contratada": (hoje + timedelta(days=50)).isoformat(),
            "tolerancia_desvio_pontos": tolerancia}


def test_com_plano_o_desvio_vem_do_ritmo_e_nao_da_linha_reta():
    # Linha reta: 50% do prazo e 1/6 entregue → desvio de 33 pontos. Pelo plano está em dia.
    bloco = calcular_bloco_a(_projeto(10), _escopo({1}), _sprints(2))
    assert bloco["ritmo"]["indice"] == 1.0
    assert bloco["desvio_pontos"] == 0.0 and bloco["desvio_detectado"] is False


def test_com_plano_atrasado_o_desvio_e_a_fatia_do_escopo_em_atraso():
    bloco = calcular_bloco_a(_projeto(10), _escopo({1}), _sprints(3))  # faltam F02 e F03: 2 de 6
    assert bloco["desvio_pontos"] == 33.3 and bloco["desvio_detectado"] is True


def test_sem_sprints_continua_a_conta_de_hoje():
    bloco = calcular_bloco_a(_projeto(10), _escopo({1}))
    assert bloco["ritmo"] is None
    assert bloco["desvio_pontos"] == round(50.0 - 16.7, 1)
