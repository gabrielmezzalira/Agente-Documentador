# docudata-backend/tests/test_classificador_estatistica.py
"""Recálculo do aprendizado (spec A2 §4)."""
from services.classificador_estatistica import metricas_acuracia, nnls, pesos_iniciais, recalcular

H = 3600


def _ex(i, nivel, horas, op="ana", ger="g1", **kw):
    base = {"task_id": f"t{i}", "concluida_em": f"2026-10-01T{i:02d}:00:00+00:00", "nivel_sugerido": nivel,
            "tempo_limpo_s": horas * H, "operacional_id": op, "gerente_id": ger,
            "opiniao_operacional": None, "excluida": False, "sinais": None}
    base.update(kw)
    return base


def test_sem_historico_nivel_real_e_o_sugerido_e_cria_media():
    r = recalcular([_ex(1, 3, 10)])
    assert r["rotulos"]["t1"]["nivel_real"] == 3
    assert r["parametros"][("media_nivel", "3")] == (10 * H, 1)


def test_nivel_pelo_tempo_usa_media_anterior_mais_proxima():
    exs = [_ex(1, 1, 2, op="x1"), _ex(2, 5, 40, op="x2"), _ex(3, 1, 35, op="x3")]
    r = recalcular(exs)
    assert r["rotulos"]["t3"]["nivel_pelo_tempo"] == 5
    assert r["rotulos"]["t3"]["nivel_real"] == 5


def test_ritmo_encolhido_normaliza_o_tempo():
    exs = [_ex(i, 2, 4, op="rapido") for i in range(1, 6)] + [_ex(6, 2, 8, op="rapido")]
    r = recalcular(exs)
    assert r["rotulos"]["t6"]["ritmo_usado"] == 1.0
    assert r["parametros"][("ritmo_pessoa", "rapido")][1] == 6


def test_excluida_nao_entra_na_media_nem_no_ritmo():
    exs = [_ex(1, 2, 4), _ex(2, 2, 100, excluida=True)]
    r = recalcular(exs)
    assert r["parametros"][("media_nivel", "2")] == (4 * H, 1)


def test_alerta_acima_de_3x_media():
    r = recalcular([_ex(1, 2, 4, op="a"), _ex(2, 2, 13, op="b")])
    assert r["rotulos"]["t2"]["nivel_real"] == 2   # único degrau com média
    assert r["rotulos"]["t2"]["alerta"] is True    # 13h > 3 × 4h


def test_vies_do_gerente_encolhido():
    exs = [_ex(1, 1, 2, op="a", ger="g"), _ex(2, 5, 40, op="b", ger="h")] + [
        _ex(i, 1, 40, op=f"o{i}", ger="g") for i in range(3, 13)
    ]
    r = recalcular(exs)
    valor, n = r["parametros"][("vies_gerente", "g")]
    assert n == 11
    assert 1.0 < valor < 3.0   # sugere 1 e o tempo diz 5 (+3 degraus) em 10 de 11, encolhido


def test_opiniao_do_operacional_move_um_degrau_perto_da_fronteira_se_tiver_peso():
    # constrói médias 2→4h e 3→8h e um operacional "opina" cuja opinião costuma acertar
    base = [_ex(1, 2, 4, op="a"), _ex(2, 3, 8, op="b")]
    acertos = [_ex(i, 3, 8, op="z", opiniao_operacional=3) for i in range(3, 8)]
    alvo = [_ex(9, 2, 6, op="z", opiniao_operacional=3)]  # tn ≈ 6h, fronteira = 6h
    r = recalcular(base + acertos + alvo)
    assert r["rotulos"]["t9"]["nivel_pelo_tempo"] in (2, 3)
    assert r["rotulos"]["t9"]["nivel_real"] == 3


def test_pesos_iniciais_e_nnls_nao_negativo():
    assert pesos_iniciais() == {s: 0.25 for s in ("partes", "novidade", "incerteza", "dependencia", "tamanho", "risco")}
    w = nnls([[1, 0], [0, 1], [1, 1]], [2, -1, 1])
    assert all(x >= 0 for x in w)
    assert abs(w[0] - 1.5) < 0.1


def test_metricas_acuracia():
    m = metricas_acuracia([(2, 2), (2, 3), (3, 3), (1, 5)])
    assert m["n"] == 4
    assert m["exata"] == 0.5
    assert m["mais_menos_um"] == 0.75
    assert m["erro_medio_degraus"] == (0 + 1 + 0 + 3) / 4
    assert m["matriz"][2][3] == 1
    assert m["por_nivel"][2] == {"precisao": 0.5, "cobertura": 1.0}
    assert m["por_nivel"][5] == {"precisao": None, "cobertura": 0.0}
    assert metricas_acuracia([])["n"] == 0


def test_tempo_zero_ou_nulo_so_rotula_e_nao_alimenta_parametros():
    r = recalcular([_ex(1, 3, 0)])
    assert r["rotulos"]["t1"]["nivel_real"] == 3
    assert r["rotulos"]["t1"]["tempo_normalizado_s"] == 0
    assert r["rotulos"]["t1"]["alerta"] is False
    assert not any(k[0] == "media_nivel" for k in r["parametros"])
    mistos = recalcular([_ex(1, 2, 4), _ex(2, 2, 0, op="b"), _ex(3, 2, 1, op="c", tempo_limpo_s=None), _ex(4, 2, 6, op="d")])
    assert mistos["parametros"][("media_nivel", "2")] == (5 * H, 2)
    assert ("ritmo_pessoa", "b") not in mistos["parametros"]
    assert mistos["parametros"][("vies_gerente", "g1")][1] == 2


def test_ritmo_diferente_de_um_normaliza_exemplo_posterior():
    # pessoa lenta: 8h num nível cuja média é 4h -> ritmo > 1 nas seguintes
    exs = [_ex(1, 2, 4, op="ref"), _ex(2, 2, 8, op="lenta"), _ex(3, 2, 8, op="lenta")]
    r = recalcular(exs)
    rit = r["rotulos"]["t3"]["ritmo_usado"]
    assert rit > 1.0
    assert abs(r["rotulos"]["t3"]["tempo_normalizado_s"] - 8 * H / rit) < 1e-6


def test_empate_entre_medias_fica_com_o_degrau_menor():
    exs = [_ex(1, 2, 4, op="a"), _ex(2, 3, 8, op="b"), _ex(3, 2, 6, op="c")]
    assert recalcular(exs)["rotulos"]["t3"]["nivel_pelo_tempo"] == 2


def test_acerto_de_opiniao_nao_conta_o_proprio_ajuste():
    base = [_ex(1, 2, 4, op="a"), _ex(2, 3, 8, op="b")]
    acertos = [_ex(i, 3, 8, op="z", opiniao_operacional=3) for i in range(3, 8)]
    nudged = [_ex(9, 2, 6, op="z", opiniao_operacional=3)]  # empurrado para 3; tempo diz 2
    r = recalcular(base + acertos + nudged)
    assert r["rotulos"]["t9"]["nivel_real"] == 3
    assert r["rotulos"]["t9"]["nivel_pelo_tempo"] == 2
    assert r["parametros"][("peso_opiniao_operacional", "z")] == (5 / 16, 6)


def test_peso_opiniao_gerente_limitado_ao_teto_e_pelo_tempo():
    # tempos iguais caem na faixa mais baixa dos quartis (nível 1): a opinião 1 acerta o tempo
    exs = [_ex(i, 2, 4, op=f"o{i}", opiniao_gerente=1) for i in range(1, 41)]
    valor, n = recalcular(exs)["parametros"][("peso_opiniao_gerente", "g1")]
    assert n == 40
    assert valor == 0.15


def test_nnls_com_doze_exemplos_recupera_padrao_de_pesos():
    import itertools
    exs = []
    for i, (a, b) in enumerate(itertools.product([0, 1, 2, 3], [0, 1, 2]), start=1):
        sinais = {"partes": a, "novidade": b, "incerteza": 0, "dependencia": 0, "tamanho": 0, "risco": 0}
        exs.append(_ex(i, 3, 8, op=f"o{i}", sinais=sinais))
    r = recalcular(exs)["parametros"]
    assert r[("peso_sinal", "partes")][1] == 12
    assert all(r[("peso_sinal", s)][0] >= 0 for s in ("partes", "novidade", "incerteza"))
    assert r[("peso_sinal", "incerteza")][0] == 0.0


def _quartis(n=40, **kw):
    """n tasks com tempos de 1h a n h e sugestões equilibradas entre os 4 níveis (as faixas viram
    quartis). A sugestão de cada task é embaralhada em relação ao tempo: não decide o rótulo dela."""
    return [_ex(i, (1, 2, 3, 5)[(i * 3) % 4], i, op=f"o{i}", **kw) for i in range(1, n + 1)]


def test_quartis_dividem_as_tasks_em_quatro_niveis_independente_do_sugerido():
    r = recalcular(_quartis(40))["rotulos"]
    assert r["t1"]["nivel_real"] == 1 and r["t10"]["nivel_real"] == 1
    assert r["t20"]["nivel_real"] == 2 and r["t30"]["nivel_real"] == 3
    assert r["t40"]["nivel_real"] == 5
    from collections import Counter
    assert sorted(Counter(v["nivel_real"] for v in r.values()).values()) == [10, 10, 10, 10]


def test_quartis_media_do_nivel_e_a_mediana_da_faixa():
    p = recalcular(_quartis(40))["parametros"]
    assert p[("media_nivel", "1")][1] == 10 and p[("media_nivel", "5")][1] == 10
    assert p[("media_nivel", "1")][0] < p[("media_nivel", "2")][0] < p[("media_nivel", "3")][0] < p[("media_nivel", "5")][0]


def test_quartis_task_com_menos_de_dez_minutos_fica_sem_nivel_e_nao_entra_na_media():
    exs = _quartis(40) + [_ex(99, 3, 0.1, op="curta")]   # 6 min
    r = recalcular(exs)
    assert r["rotulos"]["t99"]["nivel_real"] is None and r["rotulos"]["t99"]["nivel_pelo_tempo"] is None
    assert r["parametros"][("media_nivel", "1")][1] == 10
    assert ("ritmo_pessoa", "curta") not in r["parametros"]


def test_quartis_excluida_nao_define_os_cortes():
    exs = _quartis(40) + [_ex(98, 1, 5000, op="x", excluida=True)]
    r = recalcular(exs)["rotulos"]
    assert r["t10"]["nivel_real"] == 1 and r["t40"]["nivel_real"] == 5
    assert r["t98"]["nivel_real"] == 5   # recebe faixa, mas não entrou nos cortes


def test_poucos_exemplos_mantem_o_rotulo_antigo_pelo_sugerido():
    r = recalcular([_ex(i, 3, i) for i in range(1, 10)])["rotulos"]
    assert all(v["nivel_real"] == 3 for v in r.values())


def test_faixas_seguem_a_proporcao_que_os_gerentes_sugerem():
    # 70% das tasks sugeridas como nível 1: a faixa do nível 1 fica bem maior que um quarto.
    niveis = [1] * 28 + [2] * 4 + [3] * 4 + [5] * 4
    exs = [_ex(i, niveis[(i * 7) % 40], i, op=f"o{i}") for i in range(1, 41)]
    from collections import Counter
    contagem = Counter(v["nivel_real"] for v in recalcular(exs)["rotulos"].values())
    assert contagem[1] > 20 and contagem[5] < 10
    assert sum(contagem.values()) == 40


def test_opiniao_do_gerente_vale_mais_que_o_nivel_aplicado_na_proporcao():
    # O classificador aplicou 1 em tudo, mas o gerente opinou 5 em metade.
    exs = [_ex(i, 1, i, op=f"o{i}", **({"opiniao_gerente": 5} if i % 2 else {})) for i in range(1, 41)]
    from collections import Counter
    contagem = Counter(v["nivel_real"] for v in recalcular(exs)["rotulos"].values())
    assert contagem[5] > 10
