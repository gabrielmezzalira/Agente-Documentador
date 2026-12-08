from datetime import date

from routers.enrich import _data_daily_plausivel

HOJE = date(2026, 12, 8)


def test_data_recente_passa_igual():
    assert _data_daily_plausivel("2026-12-04", HOJE) == "2026-12-04"


def test_ano_chutado_pela_ia_vira_ano_atual():
    assert _data_daily_plausivel("2025-12-05", HOJE) == "2026-12-05"
    assert _data_daily_plausivel("2023-12-06", HOJE) == "2026-12-06"


def test_dia_e_mes_trocados_sao_desfeitos():
    # "03/12" lido como 12 de março
    assert _data_daily_plausivel("2025-03-12", HOJE) == "2026-12-03"


def test_virada_de_ano_usa_ano_anterior():
    assert _data_daily_plausivel("2026-12-30", date(2027, 1, 4)) == "2026-12-30"


def test_futuro_ou_sem_candidato_vira_none():
    assert _data_daily_plausivel("2026-12-20", HOJE) is None
    assert _data_daily_plausivel("2026-06-15", HOJE) is None
    assert _data_daily_plausivel("lixo", HOJE) is None
    assert _data_daily_plausivel(None, HOJE) is None
