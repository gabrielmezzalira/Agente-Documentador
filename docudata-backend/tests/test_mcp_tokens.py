"""Tokens do conector do Claude: só o hash vai ao banco; vencido ou revogado não vale."""
from datetime import datetime, timedelta, timezone

from mcp_remoto import tokens
from tests.fake_supabase import FakeClient

AGORA = datetime(2026, 12, 7, 12, 0, tzinfo=timezone.utc)


def _fake():
    return FakeClient({"mcp_tokens": []}, defaults={"mcp_tokens": {"revogado_em": None, "ultimo_uso_em": None}})


def test_emitir_guarda_so_o_hash():
    db = _fake()
    token, expira = tokens.emitir(db, "access", client_id="c1", pessoa_id="p1", agora=AGORA)
    linha = db.tables["mcp_tokens"][0]
    assert token not in str(linha)
    assert linha["token_hash"] == tokens.hash_token(token)
    assert expira == AGORA + timedelta(hours=1)


def test_buscar_recusa_vencido_revogado_e_tipo_errado():
    db = _fake()
    token, _ = tokens.emitir(db, "codigo", client_id="c1", pessoa_id="p1", agora=AGORA)
    assert tokens.buscar(db, "codigo", token, agora=AGORA)["pessoa_id"] == "p1"
    assert tokens.buscar(db, "access", token, agora=AGORA) is None
    assert tokens.buscar(db, "codigo", token, agora=AGORA + timedelta(minutes=6)) is None
    tokens.revogar(db, token, agora=AGORA)
    assert tokens.buscar(db, "codigo", token, agora=AGORA) is None


def test_revogar_conexao_derruba_access_e_refresh_da_pessoa_naquele_cliente():
    db = _fake()
    a, _ = tokens.emitir(db, "access", client_id="c1", pessoa_id="p1", agora=AGORA)
    r, _ = tokens.emitir(db, "refresh", client_id="c1", pessoa_id="p1", agora=AGORA)
    outro, _ = tokens.emitir(db, "access", client_id="c2", pessoa_id="p1", agora=AGORA)
    tokens.revogar_conexao(db, "p1", "c1", agora=AGORA)
    assert tokens.buscar(db, "access", a, agora=AGORA) is None
    assert tokens.buscar(db, "refresh", r, agora=AGORA) is None
    assert tokens.buscar(db, "access", outro, agora=AGORA) is not None


def test_conexoes_lista_por_cliente_com_ultimo_uso():
    db = _fake()
    a, _ = tokens.emitir(db, "access", client_id="c1", pessoa_id="p1",
                         dados={"cliente_nome": "Claude"}, agora=AGORA)
    tokens.emitir(db, "refresh", client_id="c1", pessoa_id="p1", dados={"cliente_nome": "Claude"}, agora=AGORA)
    linha = tokens.buscar(db, "access", a, agora=AGORA)
    tokens.marcar_uso(db, linha["id"], agora=AGORA + timedelta(minutes=3))
    lista = tokens.conexoes(db, "p1", agora=AGORA + timedelta(minutes=5))
    assert lista == [{"client_id": "c1", "nome": "Claude", "criado_em": AGORA.isoformat(),
                      "ultimo_uso_em": (AGORA + timedelta(minutes=3)).isoformat()}]


def test_ler_data_aceita_formatos_do_postgres():
    esperado = datetime(2026, 12, 7, 12, 0, 0, 123450, tzinfo=timezone.utc)
    assert tokens.ler_data("2026-12-07T12:00:00.12345+00:00") == esperado
    assert tokens.ler_data("2026-12-07T12:00:00Z") == datetime(2026, 12, 7, 12, 0, tzinfo=timezone.utc)
    assert tokens.ler_data("2026-12-07T12:00:00.1+00:00").microsecond == 100000
    assert tokens.ler_data("2026-12-07T12:00:00.1234567+00:00").microsecond == 123456
    assert tokens.ler_data("2026-12-07T12:00:00").tzinfo == timezone.utc


def test_revogar_tudo_derruba_todas_as_conexoes_da_pessoa():
    db = _fake()
    a, _ = tokens.emitir(db, "access", client_id="c1", pessoa_id="p1", agora=AGORA)
    r, _ = tokens.emitir(db, "refresh", client_id="c2", pessoa_id="p1", agora=AGORA)
    o, _ = tokens.emitir(db, "refresh", client_id="c1", pessoa_id="p2", agora=AGORA)
    tokens.revogar_tudo(db, "p1", agora=AGORA)
    assert tokens.buscar(db, "access", a, agora=AGORA) is None
    assert tokens.buscar(db, "refresh", r, agora=AGORA) is None
    assert tokens.buscar(db, "refresh", o, agora=AGORA) is not None
