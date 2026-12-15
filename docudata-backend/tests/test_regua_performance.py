"""Régua 2 da Performance (services/regua_performance.py): extras na Entrega, teto
fixo, Qualidade só retrabalho, Autonomia dentro do gerente, visões A e B escolhidas
na tela, "não se aplicou" nas perguntas 5 e 7 e a versão da régua guardada por sprint."""
from services.performance import _calcular_janela, calcular_ranking_pessoa
from services.pontuacao import atualizar_entrega_snapshot, calcular_e_travar_pontuacao, campos_gerente
from services.regua_performance import bonus_v2, mesma_regua_da_mais_recente, pesos_v2
from tests.test_entrega_viva import DEPOIS, FECHOU, Fake, _concluiu, _linha_de

PADRAO = {
    "arquetipo": "padrao", "peso_gerente": 0.40, "peso_entrega": 0.28,
    "peso_qualidade": 0.18, "peso_autonomia": 0.14, "peso_commit_qualidade": 0.5,
    "peso_pergunta3_autonomia": 0.5,
}
PESOS = {"padrao": PADRAO}


def _linha(**kw):
    base = {
        "operacional_id": "op-1", "sprint_id": "s1", "projeto_id": "p1", "sprint_fim": "2026-12-12",
        "gerente_media": 4.0, "gerente_pergunta3": 5, "entrega_modo": "PONTOS_RELATIVO",
        "entrega_nota_relativa": 60.0, "entrega_pontos_concluidos": 0, "entrega_pontos_alocados": 0,
        "qualidade_reaberturas": 1, "qualidade_tasks_concluidas": 10, "qualidade_commit_media": 5.0,
        "autonomia_bloqueios_resolvidos_proprio": 0, "autonomia_bloqueios_totais": 1,
        "bonus_pontos_extra": 4, "bonus_pontos_inovacao": 2,
    }
    base.update(kw)
    return base


# ── régua ──────────────────────────────────────────────────────────────────

def test_regua_a_passa_o_peso_de_autonomia_para_o_gerente():
    assert pesos_v2("A", PADRAO) == {"entrega": 0.28, "gerente": 0.54, "qualidade": 0.18}


def test_regua_b_e_so_entrega_e_retrabalho():
    assert pesos_v2("B", PADRAO) == {"entrega": 0.80, "qualidade": 0.20}


def test_bonus_da_regua_2_e_so_inovacao_e_a_b_nao_tem():
    linhas = [_linha(bonus_pontos_extra=9, bonus_pontos_inovacao=4)]
    assert bonus_v2("A", linhas)["aplicado"] == 2.0
    assert bonus_v2("B", linhas)["aplicado"] == 0.0


def test_janela_nao_junta_versoes_diferentes():
    linhas = [
        _linha(sprint_id="s3", regua_versao=2),
        _linha(sprint_id="s2", regua_versao=2),
        _linha(sprint_id="s1"),  # régua 1
    ]
    assert [l["sprint_id"] for l in mesma_regua_da_mais_recente(linhas)] == ["s3", "s2"]


# ── nota ───────────────────────────────────────────────────────────────────

def test_linha_sem_versao_continua_na_conta_antiga():
    r = _calcular_janela(None, [_linha()], 1, PESOS, {"p1": "padrao"})
    assert r["autonomia"] is not None
    assert r["bonus_extra"] == 5.0  # 4 de extra + 2 × 0,5 de inovação = 5 (teto)
    assert "regua" not in r["explicacao"]


def test_regua_2_a_gerente_inclui_pergunta_3_e_qualidade_so_retrabalho():
    r = _calcular_janela(None, [_linha(regua_versao=2)], 1, PESOS, {"p1": "padrao"})
    assert r["autonomia"] is None
    assert r["gerente"] == 80.0       # média guardada (com a pergunta 3) × 20
    assert r["qualidade"] == 90.0     # 1 reabertura em 10 tasks; commit 5/10 não entra
    assert r["entrega"] == 60.0
    base = round((0.28 * 60 + 0.54 * 80 + 0.18 * 90) / 1.0, 2)
    assert r["explicacao"]["base"] == base
    assert r["bonus_extra"] == 1.0    # só inovação: 2 × 0,5
    assert r["score_final"] == round(base + 1.0, 2)
    assert [d["key"] for d in r["explicacao"]["dimensoes"]] == ["entrega", "gerente", "qualidade"]
    assert r["explicacao"]["regua"] == {"versao": 2, "tipo": "A"}


def test_visao_b_ignora_gerente_e_bonus():
    r = _calcular_janela(None, [_linha(regua_versao=2)], 1, PESOS, {"p1": "padrao"}, regua="B")
    assert r["gerente"] is None
    assert r["score_final"] == round(0.8 * 60 + 0.2 * 90, 2)
    assert r["bonus_extra"] == 0.0
    assert r["explicacao"]["regua"] == {"versao": 2, "tipo": "B"}


def test_a_e_b_saem_da_mesma_sprint():
    linha = _linha(regua_versao=2)
    a = _calcular_janela(None, [linha], 1, PESOS, {"p1": "padrao"}, regua="A")
    b = _calcular_janela(None, [linha], 1, PESOS, {"p1": "padrao"}, regua="B")
    assert a["entrega"] == b["entrega"] == 60.0
    assert a["score_final"] != b["score_final"]


def test_visao_b_tambem_vale_para_sprint_da_regua_1():
    r = _calcular_janela(None, [_linha()], 1, PESOS, {"p1": "padrao"}, regua="B")
    assert r["autonomia"] is None and r["gerente"] is None
    assert r["score_final"] == round(0.8 * 60 + 0.2 * 90, 2)
    assert r["explicacao"]["regua"] == {"versao": 1, "tipo": "B"}


def test_visao_invalida_cai_na_a():
    r = _calcular_janela(None, [_linha(regua_versao=2)], 1, PESOS, {"p1": "padrao"}, regua="Z")
    assert r["explicacao"]["regua"]["tipo"] == "A"


def test_janela_quinzenal_fica_parcial_quando_a_sprint_anterior_e_de_outra_regua(monkeypatch):
    seq = [
        _linha(sprint_id="s2", sprint_fim="2026-12-12", regua_versao=2),
        _linha(sprint_id="s1", sprint_fim="2026-12-05"),
    ]
    monkeypatch.setattr("services.performance._sequencia_pessoal", lambda c, ids: seq)
    monkeypatch.setattr("services.performance._arquetipos_dos_projetos", lambda c, ids: {"p1": "padrao"})
    r = calcular_ranking_pessoa(None, {"operacional_ids": ["op-1"]}, PESOS)
    assert r["quinzenal"]["janela_parcial"] is True
    assert r["quinzenal"]["explicacao"]["sprints"] == 1


# ── avaliação: "não se aplicou" ────────────────────────────────────────────

def test_nao_se_aplicou_fica_fora_da_media_do_gerente():
    aval = {"resposta_1": 4, "resposta_2": 4, "resposta_3": 5, "resposta_4": 3, "resposta_5": None, "resposta_6": None, "resposta_7": None}
    assert campos_gerente(aval)["gerente_media"] == 4.0


def test_avaliacao_toda_vazia_nao_quebra():
    aval = {k: None for k in ("resposta_1", "resposta_2", "resposta_3", "resposta_4", "resposta_5", "resposta_6", "resposta_7")}
    assert campos_gerente(aval)["gerente_media"] is None


# ── Entrega viva da última sprint ──────────────────────────────────────────

def _linha_viva(op, concluidos, **extra):
    return {
        "id": f"l-{op}", "operacional_id": op, "sprint_id": "s1", "projeto_id": "p1",
        "finalizado_em": FECHOU, "entrega_modo": "PONTOS_RELATIVO",
        "entrega_pontos_alocados": concluidos, "entrega_pontos_concluidos": concluidos,
        "entrega_pontos_penalizados": 0, "entrega_pontos_pessoa": concluidos,
        "entrega_tasks_concluidas": 0, "entrega_tasks_alocadas": 0,
        "regua_versao": None, **extra,
    }


def test_ultima_sprint_passa_a_contar_extra_teto_fixo_e_ganha_a_regua():
    fake = Fake(
        pontuacao_operacional_sprint=[_linha_viva("ana", 3), _linha_viva("bia", 3)],
        projects=[{"id": "p1", "pull_piso_pontos": 1, "pull_teto": 2.0}],
        operacionais=[
            {"id": "ana", "project_id": "p1", "ativo": True, "vinculado_desde": None},
            {"id": "bia", "project_id": "p1", "ativo": True, "vinculado_desde": None},
        ],
        tasks=[
            {"id": "t1", "sprint_id": "s1", "operacional_id": "ana", "pontos": 3, "coluna_kanban": "concluida"},
            {"id": "t2", "sprint_id": "s1", "operacional_id": "ana", "pontos": 3, "coluna_kanban": "concluida", "extra": True},
            {"id": "t3", "sprint_id": "s1", "operacional_id": "bia", "pontos": 3, "coluna_kanban": "concluida"},
        ],
        task_transicoes=[_concluiu("t1", "ana", FECHOU), _concluiu("t2", "ana", FECHOU), _concluiu("t3", "bia", FECHOU)],
    )
    atualizar_entrega_snapshot(fake, "s1")
    ana = _linha_de(fake, "ana")
    assert ana["entrega_pontos_concluidos"] == 6
    assert ana["entrega_tasks_concluidas"] == 2
    # média do time 4,5 pts e 1,5 task; ana tem 6/4,5 = 1,33 e 2/1,5 = 1,33, abaixo
    # do teto 1,5 (o 2,0 do projeto não vale mais): 1,33 / 1,5 = 88,89
    assert ana["entrega_nota_relativa"] == 88.89
    assert ana["regua_versao"] == 2
    assert "regua_tipo" not in ana


def test_fechamento_ignora_o_teto_do_projeto():
    fake = Fake(
        sprints=[{"id": "s1", "project_id": "p1", "modo_trabalho": "PULL", "modo_avaliacao": "PONTOS_RELATIVO"}],
        projects=[{"id": "p1", "modo_trabalho": "PULL", "modo_avaliacao": "PONTOS_RELATIVO", "pull_piso_pontos": 1, "pull_teto": 2.0}],
        operacionais=[
            {"id": "ana", "project_id": "p1", "ativo": True, "vinculado_desde": None},
            {"id": "bia", "project_id": "p1", "ativo": True, "vinculado_desde": None},
        ],
        tasks=[
            {"id": "t1", "sprint_id": "s1", "operacional_id": "ana", "pontos": 6, "coluna_kanban": "concluida"},
            {"id": "t2", "sprint_id": "s1", "operacional_id": "bia", "pontos": 2, "coluna_kanban": "concluida"},
        ],
        task_transicoes=[_concluiu("t1", "ana", DEPOIS), _concluiu("t2", "bia", DEPOIS)],
    )
    linhas = {l["operacional_id"]: l for l in calcular_e_travar_pontuacao(fake, "s1")}
    # média 4 pts e 1 task: ana 1,5× nos pontos e 1× nas tasks → (100 + 66,67) / 2
    assert linhas["ana"]["entrega_nota_relativa"] == 83.33
    assert linhas["ana"]["regua_versao"] == 2
    assert "regua_tipo" not in linhas["ana"]


# ── visão escolhida na tela ────────────────────────────────────────────────

from tests.test_pta_performance_escopo import _cenario  # noqa: E402
from tests.test_performance_endpoint import _client_as  # noqa: E402


def test_tela_pede_a_visao_b(monkeypatch):
    pedidas = []
    import routers.performance as rp
    original = rp.calcular_por_sprint
    monkeypatch.setattr(rp, "calcular_por_sprint", lambda c, p, pesos, regua: pedidas.append(regua) or original(c, p, pesos, regua))
    tc = _client_as(monkeypatch, _cenario(), "lider")
    assert tc.get("/performance?regua=B").status_code == 200
    assert pedidas and set(pedidas) == {"B"}


def test_visao_padrao_da_tela_e_a(monkeypatch):
    pedidas = []
    import routers.performance as rp
    original = rp.calcular_por_sprint
    monkeypatch.setattr(rp, "calcular_por_sprint", lambda c, p, pesos, regua: pedidas.append(regua) or original(c, p, pesos, regua))
    tc = _client_as(monkeypatch, _cenario(), "lider")
    assert tc.get("/performance").status_code == 200
    assert set(pedidas) == {"A"}


def test_visao_invalida_e_recusada(monkeypatch):
    tc = _client_as(monkeypatch, _cenario(), "lider")
    assert tc.get("/performance?regua=C").status_code == 422


def test_projeto_nao_tem_mais_rota_de_regua():
    from routers.projects import router
    assert not any("regua-performance" in r.path for r in router.routes)


def test_formulario_aceita_nao_se_aplicou_so_nas_perguntas_5_e_7():
    import pytest
    from pydantic import ValidationError

    from models.schemas import AvaliacaoGerenteCreate

    base = {"operacional_id": "op", "sprint_id": "s", "resposta_1": 4, "resposta_2": 4, "resposta_3": 4, "resposta_4": 4}
    aval = AvaliacaoGerenteCreate(**base, resposta_5=None, resposta_7=None)
    assert aval.resposta_5 is None and aval.resposta_7 is None
    with pytest.raises(ValidationError):
        AvaliacaoGerenteCreate(**{**base, "resposta_1": None}, resposta_5=3, resposta_7=3)
    with pytest.raises(ValidationError):
        AvaliacaoGerenteCreate(**base)  # 5 e 7 continuam obrigatórias (null explícito)
