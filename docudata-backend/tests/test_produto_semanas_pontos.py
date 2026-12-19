"""Semanas da sprint e divisão de pontos (regras 1, 2, 5, 6, 15 e 17)."""
from datetime import date

from services.produto.pontos import dividir, partes_da_task
from services.produto.semanas import contagem, distribuir, semanas_do_contrato

D = date


def test_tera2_quatro_semanas_e_sprint_1_de_07_a_18_12():
    # Contrato 07/12 a 16/01 (o DocuData registra um sábado); recesso 19/12 a 03/01.
    sem = semanas_do_contrato(D(2026, 12, 7), D(2027, 1, 16), (D(2026, 12, 19), D(2027, 1, 3)))
    por = distribuir(sem, [(1, 2), (2, 0), (3, None), (4, 0)])
    assert contagem(sem) == {"total": 4, "usadas": 2, "livres": 2}
    assert [w.segunda for w in por[1]] == [D(2026, 12, 7), D(2026, 12, 14)]
    assert por[1][-1].sexta == D(2026, 12, 18)
    assert por[2] == [] and por[3] == []
    assert [w.segunda for w in sem if w.recesso_inteiro] == [D(2026, 12, 21), D(2026, 12, 28)]


def test_us_rad_semana_parcial_de_recesso_conta():
    # Recesso de qua 23/12 a dom 03/01: a semana de 21/12 conta (21 e 22 de trabalho), a de 28/12 não.
    sem = semanas_do_contrato(D(2026, 12, 7), D(2027, 2, 5), (D(2026, 12, 23), D(2027, 1, 3)))
    por = distribuir(sem, [(1, 2), (2, 2)])
    assert [w.segunda for w in por[2]] == [D(2026, 12, 21), D(2027, 1, 4)]
    assert por[2][0].dias_recesso == [D(2026, 12, 23), D(2026, 12, 24), D(2026, 12, 25)]
    assert not any(w.segunda == D(2026, 12, 28) for w in por[2])


def test_tirar_uma_semana_da_sprint_1_puxa_as_seguintes():
    base = lambda: semanas_do_contrato(D(2027, 1, 4), D(2027, 2, 26), None)  # noqa: E731
    antes = distribuir(base(), [(1, 2), (2, 2)])
    depois = distribuir(base(), [(1, 1), (2, 2)])
    assert antes[2][0].segunda == D(2027, 1, 18)
    assert depois[2][0].segunda == D(2027, 1, 11)


def test_sprint_nao_passa_do_fim_do_contrato():
    sem = semanas_do_contrato(D(2027, 1, 4), D(2027, 1, 15), None)
    por = distribuir(sem, [(1, 5), (2, 2)])
    assert len(por[1]) == 2 and por[2] == []


def test_contrato_sem_datas_nao_tem_semanas():
    assert semanas_do_contrato(None, D(2027, 1, 1), None) == []
    assert semanas_do_contrato(D(2027, 1, 1), D(2026, 1, 1), None) == []


def test_divisao_em_inteiros_resto_para_a_primeira():
    assert dividir(3, 2) == [2, 1]
    assert dividir(4, 2) == [2, 2]
    assert dividir(1, 2) == [1, 0]
    assert dividir(5, 3) == [3, 1, 1]
    assert dividir(3, 1) == [3]
    assert dividir(3, 0) == []
    assert sum(dividir(13, 4)) == 13


def test_partes_da_task_respeita_a_ordem_e_ignora_repetidos():
    assert partes_da_task(3, ["b", "a"]) == [("b", 2), ("a", 1)]
    assert partes_da_task(3, ["a", "a", "b"]) == [("a", 2), ("b", 1)]
    assert partes_da_task(2, []) == []
