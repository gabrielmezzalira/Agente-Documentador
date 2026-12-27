"""Cálculo de ranking do Motor de Score (Phase 19).

Agrega a sequência pessoal de cada operacional em 3 janelas por contagem de
sprints (nunca calendário), com agregação em duas camadas por dimensão: por
projeto primeiro, depois média simples entre projetos — mesmo método de
services/pontuacao.py::calcular_spi_operacional. Uma pessoa pode ter mais de
uma linha `operacionais` (uma por projeto) — agrupadas aqui por e-mail.
"""

from services.acesso import gerentes_por_projeto
from services.pontuacao import PESO_VOLUME_ENTREGA, atualizar_entrega_das_sprints, ultima_sprint_por_projeto
from services.regua_performance import (
    REGUA_PADRAO,
    bonus_v2,
    media_gerente_v2,
    mesma_regua_da_mais_recente,
    pesos_v2,
    tipo_normalizado,
    versao_da_linha,
)
from services.supabase_paginacao import ler_tudo

JANELAS = {"sprint": 1, "quinzenal": 2, "mensal": 4}

# Bônus de task extra: cada ponto entregue além do que a pessoa tinha vale 1
# ponto de score, até o teto. O teto é o que impede o bônus de virar a alavanca
# principal do ranking.
BONUS_EXTRA_POR_PONTO = 1.0
BONUS_EXTRA_TETO = 5.0
# Proposta de melhoria aprovada (PTA): cada ponto de esforço vale metade de um
# ponto de task extra, dentro do mesmo teto.
BONUS_INOVACAO_FATOR = 0.5


def listar_pessoas_ativas_por_projeto(client, escopo: str = "citi") -> dict[str, dict]:
    """Agrupa operacionais ativos por projeto e, dentro de cada projeto, por
    e-mail — o ranking passa a ser por projeto, não mais cross-projeto
    (decisão do usuário, 2026-09-23: "eu quero que o ranking seja dividido
    por projeto, nao geral"). Retorna {projeto_id: {"projeto_nome": str,
    "pessoas": [...]}}. Sem e-mail, cada linha vira sua própria pessoa (mesmo
    racional da função anterior).

    `escopo` separa o PTA das métricas reais: "citi" (padrão) só considera
    projetos cuja subárea não é `pta`; "pta" só considera os projetos PTA.
    Projeto sem subárea (legado) conta como CITi."""
    rows = (
        client.table("operacionais")
        .select("id, nome, email, ativo, project_id")
        .eq("ativo", True)
        .execute()
        .data or []
    )
    if not rows:
        return {}
    projeto_ids = list({r["project_id"] for r in rows})
    projetos_rows = client.table("projects").select("id, name, subarea, gerente_email").in_("id", projeto_ids).execute().data or []
    por_id = {p["id"]: p for p in projetos_rows}
    nomes_projeto = {p["id"]: p["name"] for p in projetos_rows}
    e_pta = {p["id"]: p.get("subarea") == "pta" for p in projetos_rows}
    quer_pta = escopo == "pta"
    rows = [r for r in rows if e_pta.get(r["project_id"], False) == quer_pta]
    if not rows:
        return {}

    por_projeto: dict[str, dict] = {}
    for row in rows:
        pid = row["project_id"]
        projeto = por_projeto.setdefault(pid, {
            "projeto_nome": nomes_projeto.get(pid, "Projeto"), "subarea": por_id.get(pid, {}).get("subarea"),
            "gerente_email": por_id.get(pid, {}).get("gerente_email"), "pessoas": {},
        })
        chave = row.get("email") or row["id"]
        pessoa = projeto["pessoas"].setdefault(chave, {"email": chave, "nome": row["nome"], "operacional_ids": []})
        pessoa["operacional_ids"].append(row["id"])

    return {pid: {**info, "pessoas": list(info["pessoas"].values())} for pid, info in por_projeto.items()}


def gerentes_dos_projetos(client, emails_antigos: dict[str, str | None]) -> dict[str, list[dict]]:
    """projeto_id -> [{nome, email}] dos vinculados; sem vínculo, o `projects.gerente_email` antigo.
    `emails_antigos`: projeto_id -> esse e-mail."""
    vinculados = gerentes_por_projeto(client)
    antigos = {pid: (email or "").strip().lower() for pid, email in emails_antigos.items() if not vinculados.get(pid)}
    pessoas = {}
    if any(antigos.values()):
        linhas = ler_tudo(lambda: client.table("pessoa").select("id, nome, email").order("id"))
        pessoas = {(p.get("email") or "").strip().lower(): p for p in linhas}

    def antigo(email: str) -> list[dict]:
        if not email:
            return []
        p = pessoas.get(email) or {}
        return [{"nome": " ".join((p.get("nome") or "").split()) or email, "email": p.get("email") or email}]

    return {pid: vinculados.get(pid) or antigo(antigos[pid]) for pid in emails_antigos}


def _sequencia_pessoal(client, operacional_ids: list[str]) -> list[dict]:
    """Entrega 2: NÃO filtra mais por entrega_pontos_alocados > 0 — antes
    disso, quem estava vinculado mas não tinha alocado nada (ex.: PULL, não
    puxou nenhuma task) sumia da própria sequência em vez de aparecer com 0.
    A Task 6 (services/pontuacao.py) garante que toda linha zerada
    relevante já existe em pontuacao_operacional_sprint."""
    if not operacional_ids:
        return []
    _sprints_travadas = (
        client.table("pontuacao_operacional_sprint").select("sprint_id, projeto_id, finalizado_em").in_("operacional_id", operacional_ids).execute().data or []
    )
    atualizar_entrega_das_sprints(client, ultima_sprint_por_projeto(_sprints_travadas))
    return (
        client.table("pontuacao_operacional_sprint")
        .select("*")
        .in_("operacional_id", operacional_ids)
        .order("sprint_fim", desc=True)
        .execute()
        .data or []
    )


def calcular_ranking_pessoa(client, pessoa: dict, pesos_por_arquetipo: dict[str, dict], regua: str = REGUA_PADRAO) -> dict:
    """Calcula o score das 3 janelas pra uma pessoa. `pesos_por_arquetipo` é
    pré-carregado ({arquetipo: row de pesos_arquetipo}) — evita reconsultar
    a tabela pra cada pessoa do ranking."""
    sequencia = _sequencia_pessoal(client, pessoa["operacional_ids"])
    # Uma janela nunca junta sprints de réguas diferentes: fica só a sequência
    # mais recente fechada com a mesma régua (a janela sai parcial se faltar sprint).
    mesma_regua = mesma_regua_da_mais_recente(sequencia)
    resultado: dict[str, dict | None] = {}
    for nome_janela, tamanho in JANELAS.items():
        linhas = mesma_regua[:tamanho]
        if not linhas:
            resultado[nome_janela] = None
            continue
        resultado[nome_janela] = _calcular_janela(client, linhas, tamanho, pesos_por_arquetipo, regua=regua)
    return resultado


def calcular_por_sprint(client, pessoa: dict, pesos_por_arquetipo: dict[str, dict], regua: str = REGUA_PADRAO) -> dict[str, dict]:
    """Nota da pessoa em cada sprint fechada, isolada: só as linhas daquela
    sprint entram na conta (a tela de Performance escolhe a sprint, em vez de
    juntar as últimas N). `regua` é a visão escolhida na tela (A ou B).
    Retorna {sprint_id: dados}."""
    sequencia = _sequencia_pessoal(client, pessoa["operacional_ids"])
    if not sequencia:
        return {}
    arquetipos = _arquetipos_dos_projetos(client, list({l["projeto_id"] for l in sequencia}))
    por_sprint: dict[str, list[dict]] = {}
    for linha in sequencia:
        por_sprint.setdefault(linha["sprint_id"], []).append(linha)
    return {
        sid: _calcular_janela(client, linhas, len(linhas), pesos_por_arquetipo, arquetipos, regua=regua)
        for sid, linhas in por_sprint.items()
    }


def _calcular_janela(
    client, linhas: list[dict], tamanho_esperado: int, pesos_por_arquetipo: dict,
    arquetipos: dict | None = None, regua: str = REGUA_PADRAO,
) -> dict:
    if arquetipos is None:
        arquetipos = _arquetipos_dos_projetos(client, list({l["projeto_id"] for l in linhas}))
    arquetipo_usado = _arquetipo_dominante(linhas, arquetipos)
    pesos = pesos_por_arquetipo.get(arquetipo_usado) or pesos_por_arquetipo["padrao"]
    regua = tipo_normalizado(regua)
    # A visão B tem a mesma conta em qualquer versão; a A só muda na versão 2.
    if regua == "B" or versao_da_linha(linhas[0]) >= 2:
        return _calcular_janela_v2(linhas, tamanho_esperado, pesos, arquetipo_usado, regua)

    por_projeto: dict[str, list[dict]] = {}
    for linha in linhas:
        por_projeto.setdefault(linha["projeto_id"], []).append(linha)

    sub_scores = {
        "entrega": _media_cross_projeto(por_projeto, _entrega_por_projeto),
        "gerente": _media_cross_projeto(por_projeto, _gerente_por_projeto),
        "autonomia": _media_cross_projeto(
            por_projeto,
            lambda ls: _autonomia_por_projeto(ls, float(pesos.get("peso_pergunta3_autonomia") or 0.5)),
        ),
        "qualidade": _media_cross_projeto(
            por_projeto,
            lambda ls: _qualidade_por_projeto(ls, float(pesos.get("peso_commit_qualidade") or 0.5)),
        ),
    }

    base = _score_final(sub_scores, pesos)
    bonus = _bonus_extra(linhas)
    score_final = None if base is None else round(min(base + bonus, 100.0), 2)

    return {
        **sub_scores,
        "score_final": score_final,
        "bonus_extra": bonus,
        "janela_parcial": len(linhas) < tamanho_esperado,
        "arquetipo_usado": arquetipo_usado,
        "explicacao": _explicar(linhas, sub_scores, pesos, base, bonus, score_final),
    }


def _explicar(linhas: list[dict], sub_scores: dict, pesos: dict, base, bonus: float, score_final) -> dict:
    """A conta que gerou a nota, para a tela de Performance mostrar de onde veio
    cada ponto. Usa as mesmas somas das funções de cálculo acima; não decide
    nada. O ranking é por projeto, então as linhas da janela são de um projeto só."""
    mapa_peso = {
        "entrega": float(pesos["peso_entrega"]),
        "gerente": float(pesos["peso_gerente"]),
        "qualidade": float(pesos["peso_qualidade"]),
        "autonomia": float(pesos["peso_autonomia"]),
    }
    peso_disponivel = sum(p for k, p in mapa_peso.items() if sub_scores.get(k) is not None)
    detalhes = {
        "entrega": _detalhe_entrega(linhas),
        "gerente": _detalhe_gerente(linhas),
        "qualidade": _detalhe_qualidade(linhas, float(pesos.get("peso_commit_qualidade") or 0.5)),
        "autonomia": _detalhe_autonomia(linhas, float(pesos.get("peso_pergunta3_autonomia") or 0.5)),
    }
    dimensoes = []
    for key in ("entrega", "gerente", "qualidade", "autonomia"):
        valor = sub_scores.get(key)
        efetivo = mapa_peso[key] / peso_disponivel if valor is not None and peso_disponivel > 0 else 0
        dimensoes.append({
            "key": key,
            "valor": valor,
            "peso": mapa_peso[key],
            "peso_efetivo": round(efetivo, 4),
            "contribuicao": None if valor is None else round(valor * efetivo, 2),
            "detalhe": detalhes[key],
        })

    pontos_extra = sum(l.get("bonus_pontos_extra") or 0 for l in linhas)
    pontos_inovacao = sum(l.get("bonus_pontos_inovacao") or 0 for l in linhas)
    return {
        "dimensoes": dimensoes,
        "base": base,
        "bonus": {
            "pontos_extra": pontos_extra,
            "pontos_inovacao": pontos_inovacao,
            "fator_inovacao": BONUS_INOVACAO_FATOR,
            "bruto": float((pontos_extra + pontos_inovacao * BONUS_INOVACAO_FATOR) * BONUS_EXTRA_POR_PONTO),
            "teto": BONUS_EXTRA_TETO,
            "aplicado": bonus,
        },
        "score_final": score_final,
        "limitado_a_100": base is not None and base + bonus > 100.0,
        "sprints": len(linhas),
    }


def _calcular_janela_v2(
    linhas: list[dict], tamanho_esperado: int, pesos_arquetipo: dict, arquetipo_usado: str, tipo: str = REGUA_PADRAO,
) -> dict:
    """Régua 2 (services/regua_performance.py). A: Entrega, Gerente (com a
    pergunta 3) e Qualidade só de retrabalho, mais bônus de inovação. B: só
    Entrega e retrabalho."""
    versao = versao_da_linha(linhas[0])
    pesos = pesos_v2(tipo, pesos_arquetipo)

    por_projeto: dict[str, list[dict]] = {}
    for linha in linhas:
        por_projeto.setdefault(linha["projeto_id"], []).append(linha)

    sub_scores: dict[str, float | None] = {
        "entrega": _media_cross_projeto(por_projeto, _entrega_por_projeto),
        "gerente": _media_cross_projeto(por_projeto, _gerente_v2_por_projeto) if "gerente" in pesos else None,
        "qualidade": _media_cross_projeto(por_projeto, _retrabalho_por_projeto),
        "autonomia": None,
    }
    base = _media_ponderada(sub_scores, pesos)
    bonus = bonus_v2(tipo, linhas)
    score_final = None if base is None else round(min(base + bonus["aplicado"], 100.0), 2)

    peso_disponivel = sum(p for k, p in pesos.items() if sub_scores.get(k) is not None)
    detalhes = {
        "entrega": _detalhe_entrega(linhas),
        "gerente": _detalhe_gerente_v2(linhas),
        "qualidade": _detalhe_qualidade(linhas, 0.0),
    }
    dimensoes = []
    for key, peso in pesos.items():
        valor = sub_scores.get(key)
        efetivo = peso / peso_disponivel if valor is not None and peso_disponivel > 0 else 0
        dimensoes.append({
            "key": key,
            "valor": valor,
            "peso": peso,
            "peso_efetivo": round(efetivo, 4),
            "contribuicao": None if valor is None else round(valor * efetivo, 2),
            "detalhe": detalhes[key],
        })

    return {
        **sub_scores,
        "score_final": score_final,
        "bonus_extra": bonus["aplicado"],
        "janela_parcial": len(linhas) < tamanho_esperado,
        "arquetipo_usado": arquetipo_usado,
        "explicacao": {
            "regua": {"versao": versao, "tipo": tipo},
            "dimensoes": dimensoes,
            "base": base,
            "bonus": bonus,
            "score_final": score_final,
            "limitado_a_100": base is not None and base + bonus["aplicado"] > 100.0,
            "sprints": len(linhas),
        },
    }


def _gerente_v2_por_projeto(linhas: list[dict]) -> float | None:
    valores = [m for m in (media_gerente_v2(l) for l in linhas) if m is not None]
    if not valores:
        return None
    return round(min(sum(valores) / len(valores) * 20, 100), 2)


def _detalhe_gerente_v2(linhas: list[dict]) -> dict:
    notas = [m for m in (media_gerente_v2(l) for l in linhas) if m is not None]
    return {"notas": notas, "media": round(sum(notas) / len(notas), 2) if notas else None, "inclui_pergunta3": True}


def _retrabalho_por_projeto(linhas: list[dict]) -> float | None:
    """Qualidade da régua 2: só retrabalho (reaberturas sobre tasks concluídas).
    Sem task concluída fica sem dado, como antes."""
    reaberturas = sum(l["qualidade_reaberturas"] for l in linhas)
    tasks_concluidas = sum(l["qualidade_tasks_concluidas"] for l in linhas)
    if tasks_concluidas <= 0:
        return None
    return round(max(1 - reaberturas / tasks_concluidas, 0) * 100, 2)


def _media_ponderada(sub_scores: dict[str, float | None], pesos: dict[str, float]) -> float | None:
    """Média ponderada das dimensões com dado; o peso de quem ficou sem dado é
    dividido entre as outras."""
    disponiveis = {k: sub_scores[k] for k in pesos if sub_scores.get(k) is not None}
    peso_disponivel = sum(pesos[k] for k in disponiveis)
    if not disponiveis or peso_disponivel <= 0:
        return None
    return round(sum(pesos[k] * v for k, v in disponiveis.items()) / peso_disponivel, 2)


def _detalhe_entrega(linhas: list[dict]) -> dict:
    relativas = [l for l in linhas if l.get("entrega_modo") == "PONTOS_RELATIVO"]
    if relativas and len(relativas) == len(linhas):
        return {
            "modo": "PONTOS_RELATIVO",
            "notas_relativas": [l.get("entrega_nota_relativa") for l in relativas],
            "pontos_pessoa": [l.get("entrega_pontos_pessoa") for l in relativas],
            "denominadores": [l.get("entrega_denominador") for l in relativas],
            "tasks_pessoa": [l.get("entrega_tasks_concluidas") for l in relativas],
            "denominadores_tasks": [l.get("entrega_denominador_tasks") for l in relativas],
            "peso_volume": PESO_VOLUME_ENTREGA,
        }
    atribuidas = [l for l in linhas if l.get("entrega_modo") != "PONTOS_RELATIVO"]
    concluidos = sum(l["entrega_pontos_concluidos"] for l in atribuidas)
    penalizados = sum(l.get("entrega_pontos_penalizados") or 0 for l in atribuidas)
    detalhe = {
        "modo": "PONTOS_ATRIBUIDOS",
        "concluidos": concluidos,
        "penalizados": penalizados,
        "alocados": sum(l["entrega_pontos_alocados"] for l in atribuidas),
        "efetivos": max(concluidos - penalizados, 0),
    }
    volume = _volume_atribuicao(atribuidas)
    if volume is not None:
        detalhe["nota_pontos"] = _nota_pontos_atribuicao(atribuidas)
        detalhe["tasks_concluidas"] = sum(l["entrega_tasks_concluidas"] for l in atribuidas)
        detalhe["tasks_alocadas"] = sum(l["entrega_tasks_alocadas"] for l in atribuidas)
        detalhe["nota_volume"] = volume
        detalhe["peso_volume"] = PESO_VOLUME_ENTREGA
    if relativas:
        detalhe["modo"] = "MISTO"
        detalhe["notas_relativas"] = [l.get("entrega_nota_relativa") for l in relativas]
    return detalhe


def _detalhe_gerente(linhas: list[dict]) -> dict:
    notas = [m for m in (_media_gerente(l) for l in linhas) if m is not None]
    return {"notas": notas, "media": round(sum(notas) / len(notas), 2) if notas else None}


def _detalhe_qualidade(linhas: list[dict], peso_commit: float) -> dict:
    reaberturas = sum(l["qualidade_reaberturas"] for l in linhas)
    tasks_concluidas = sum(l["qualidade_tasks_concluidas"] for l in linhas)
    notas_commit = [l["qualidade_commit_media"] for l in linhas if l.get("qualidade_commit_media") is not None]
    commit_media = round(sum(notas_commit) / len(notas_commit), 2) if notas_commit else None
    return {
        "reaberturas": reaberturas,
        "tasks_concluidas": tasks_concluidas,
        "retrabalho_score": None if tasks_concluidas <= 0 else round(max(1 - reaberturas / tasks_concluidas, 0) * 100, 2),
        "commit_media": commit_media,
        "commit_score": None if commit_media is None else round(min(commit_media * 10, 100), 2),
        "peso_commit": peso_commit,
    }


def _detalhe_autonomia(linhas: list[dict], peso_pergunta3: float) -> dict:
    resolvidos = sum(l["autonomia_bloqueios_resolvidos_proprio"] for l in linhas)
    totais = sum(l["autonomia_bloqueios_totais"] for l in linhas)
    notas3 = [l["gerente_pergunta3"] for l in linhas if l.get("gerente_pergunta3") is not None]
    return {
        "bloqueios_resolvidos": resolvidos,
        "bloqueios_totais": totais,
        "bloqueio_score": round(resolvidos / totais * 100, 2) if totais > 0 else None,
        "pergunta3_notas": notas3,
        "pergunta3_score": round(min(sum(notas3) / len(notas3) * 20, 100), 2) if notas3 else None,
        "peso_pergunta3": peso_pergunta3,
    }


def _bonus_extra(linhas: list[dict]) -> float:
    """Task extra é a que o operacional pediu depois de fechar tudo que tinha.
    Ela não entra em Entrega (não entra no previsto da sprint, e entrar no
    denominador puniria quem pediu mais trabalho): vira um bônus somado ao score
    final, com teto, para que o ranking não vire "quem pediu mais task"."""
    pontos = sum(l.get("bonus_pontos_extra") or 0 for l in linhas)
    pontos_inovacao = sum(l.get("bonus_pontos_inovacao") or 0 for l in linhas)
    bruto = (pontos + pontos_inovacao * BONUS_INOVACAO_FATOR) * BONUS_EXTRA_POR_PONTO
    return float(min(bruto, BONUS_EXTRA_TETO))


def _media_cross_projeto(por_projeto: dict[str, list[dict]], calc_por_projeto) -> float | None:
    valores = [v for v in (calc_por_projeto(linhas) for linhas in por_projeto.values()) if v is not None]
    if not valores:
        return None
    return round(sum(valores) / len(valores), 2)


def _entrega_por_projeto(linhas: list[dict]) -> float | None:
    """Combina os dois modos de avaliação de Entrega dentro de uma janela.
    Na prática o caso comum é homogêneo (projeto nunca trocou de modo); o
    caso misto só acontece se o projeto migrou de ATRIBUICAO<->PULL no meio
    do período coberto pela janela (Onda B desta entrega)."""
    atribuidas = [l for l in linhas if l.get("entrega_modo") != "PONTOS_RELATIVO"]
    relativas = [l for l in linhas if l.get("entrega_modo") == "PONTOS_RELATIVO"]

    score_atribuicao = _entrega_atribuicao(atribuidas)
    score_relativo = _entrega_relativa(relativas)

    if score_atribuicao is None:
        return score_relativo
    if score_relativo is None:
        return score_atribuicao
    # Janela mista: as duas fórmulas não são comensuráveis em pontos brutos
    # (uma soma pontos, a outra já é nota 0-100 por sprint), então pondera
    # pela quantidade de sprints de cada regime em vez de tentar somar pontos
    # de bases diferentes. Decisão de plano (Entrega 3, Task 3) — não coberta
    # explicitamente pelo spec original, que não previa migração mid-window.
    peso_atrib = len(atribuidas)
    peso_rel = len(relativas)
    return round((score_atribuicao * peso_atrib + score_relativo * peso_rel) / (peso_atrib + peso_rel), 2)


def _entrega_atribuicao(linhas: list[dict]) -> float | None:
    """Entrega desconta os pontos penalizados por travamento automático: uma task
    que ficou parada muito além do tempo esperado não conta como entrega cheia
    (decisão do Líder, 2026-09-07). O gerente pode dispensar o travamento no
    alerta da task, e aí ele não penaliza.

    Metade da nota é pontos e metade é volume (tasks concluídas ÷ tasks que
    eram da pessoa). Sem as contagens de tasks (sprint fechada antes da
    migração v26) fica só em pontos."""
    pontos = _nota_pontos_atribuicao(linhas)
    if pontos is None:
        return None
    volume = _volume_atribuicao(linhas)
    if volume is None:
        return pontos
    return round(pontos * (1 - PESO_VOLUME_ENTREGA) + volume * PESO_VOLUME_ENTREGA, 2)


def _volume_atribuicao(linhas: list[dict]) -> float | None:
    """O desconto por atraso fica só na parte de pontos: ele é medido em pontos."""
    if not linhas or any(l.get("entrega_tasks_alocadas") is None for l in linhas):
        return None
    alocadas = sum(l["entrega_tasks_alocadas"] for l in linhas)
    if alocadas <= 0:
        return None
    concluidas = sum(l.get("entrega_tasks_concluidas") or 0 for l in linhas)
    return round(min(concluidas / alocadas * 100, 100), 2)


def _nota_pontos_atribuicao(linhas: list[dict]) -> float | None:
    if not linhas:
        return None
    concluidos = sum(l["entrega_pontos_concluidos"] for l in linhas)
    penalizados = sum(l.get("entrega_pontos_penalizados") or 0 for l in linhas)
    alocados = sum(l["entrega_pontos_alocados"] for l in linhas)
    if alocados <= 0:
        return None
    efetivos = max(concluidos - penalizados, 0)
    return round(min(efetivos / alocados * 100, 100), 2)


def _entrega_relativa(linhas: list[dict]) -> float | None:
    """PONTOS_RELATIVO: a nota já vem normalizada (0-100) por sprint,
    congelada no fechamento (services/pontuacao.py::calcular_e_travar_pontuacao)
    — aqui só faz a média simples entre as sprints da janela, sem reprocessar
    piso/teto (esses já foram aplicados na hora do congelamento)."""
    if not linhas:
        return None
    valores = [l["entrega_nota_relativa"] for l in linhas if l.get("entrega_nota_relativa") is not None]
    if not valores:
        return None
    return round(sum(valores) / len(valores), 2)


def _media_gerente(linha: dict) -> float | None:
    """Média do gerente SEM a pergunta 3: ela já é a Autonomia (que na prática quase
    nunca tem bloqueio registrado), então contar de novo aqui fazia uma pergunta só
    pesar ~21% da nota (decisão do usuário, 2026-12-08). O snapshot guarda a média
    das 6 perguntas; tirar a 3 dela vale também para as avaliações passadas."""
    media = linha.get("gerente_media")
    p3 = linha.get("gerente_pergunta3")
    if media is None or p3 is None:
        return media
    return round((media * 6 - p3) / 5, 2)


def _gerente_por_projeto(linhas: list[dict]) -> float | None:
    valores = [m for m in (_media_gerente(l) for l in linhas) if m is not None]
    if not valores:
        return None
    return round(min(sum(valores) / len(valores) * 20, 100), 2)


def _autonomia_por_projeto(linhas: list[dict], peso_pergunta3: float) -> float | None:
    """Combina dois sinais: os bloqueios que a pessoa resolveu sozinha e a leitura
    do gerente na pergunta 3 ("destravou sozinha antes de te escalar?").

    O sinal de bloqueio só existe quando alguém marca bloqueio, o que na prática
    é raro. Sem ele, Autonomia era sempre 100 e virava peso morto; por isso a
    pergunta 3 entra como segunda fonte e sustenta a dimensão sozinha quando não
    houve bloqueio nenhum (decisão do Líder, 2026-09-07)."""
    resolvidos = sum(l["autonomia_bloqueios_resolvidos_proprio"] for l in linhas)
    totais = sum(l["autonomia_bloqueios_totais"] for l in linhas)
    bloqueio_score = round(resolvidos / totais * 100, 2) if totais > 0 else None

    notas3 = [l["gerente_pergunta3"] for l in linhas if l.get("gerente_pergunta3") is not None]
    pergunta3_score = round(min(sum(notas3) / len(notas3) * 20, 100), 2) if notas3 else None

    if bloqueio_score is None and pergunta3_score is None:
        return None
    if bloqueio_score is None:
        return pergunta3_score
    if pergunta3_score is None:
        return bloqueio_score
    return round(peso_pergunta3 * pergunta3_score + (1 - peso_pergunta3) * bloqueio_score, 2)


def _qualidade_por_projeto(linhas: list[dict], peso_commit: float) -> float | None:
    """Sem nenhuma task concluída e sem nota de commit, a dimensão fica
    indisponível em vez de 100. Dar 100 a quem não entregou nada era premiar a
    ausência de entrega (decisão do Líder, 2026-09-07)."""
    reaberturas = sum(l["qualidade_reaberturas"] for l in linhas)
    tasks_concluidas = sum(l["qualidade_tasks_concluidas"] for l in linhas)
    retrabalho = None if tasks_concluidas <= 0 else round(max(1 - reaberturas / tasks_concluidas, 0) * 100, 2)

    notas_commit = [l["qualidade_commit_media"] for l in linhas if l.get("qualidade_commit_media") is not None]
    commit_score = min(sum(notas_commit) / len(notas_commit) * 10, 100) if notas_commit else None

    if retrabalho is None and commit_score is None:
        return None
    if commit_score is None:
        return retrabalho
    if retrabalho is None:
        return round(commit_score, 2)
    return round(peso_commit * commit_score + (1 - peso_commit) * retrabalho, 2)


def _arquetipos_dos_projetos(client, projeto_ids: list[str]) -> dict[str, str]:
    rows = client.table("projects").select("id, arquetipo").in_("id", projeto_ids).execute().data or []
    return {r["id"]: r.get("arquetipo") or "padrao" for r in rows}


def _arquetipo_dominante(linhas: list[dict], arquetipos: dict[str, str]) -> str:
    contagem: dict[str, int] = {}
    mais_recente: dict[str, str] = {}
    for linha in linhas:
        pid = linha["projeto_id"]
        contagem[pid] = contagem.get(pid, 0) + 1
        if pid not in mais_recente or linha["sprint_fim"] > mais_recente[pid]:
            mais_recente[pid] = linha["sprint_fim"]
    maior = max(contagem.values())
    empatados = [pid for pid, c in contagem.items() if c == maior]
    vencedor = max(empatados, key=lambda pid: mais_recente[pid])
    return arquetipos.get(vencedor, "padrao")


def _score_final(sub_scores: dict[str, float | None], pesos: dict) -> float | None:
    mapa_peso = {
        "entrega": float(pesos["peso_entrega"]),
        "gerente": float(pesos["peso_gerente"]),
        "qualidade": float(pesos["peso_qualidade"]),
        "autonomia": float(pesos["peso_autonomia"]),
    }
    disponiveis = {k: v for k, v in sub_scores.items() if v is not None}
    if not disponiveis:
        return None
    peso_disponivel = sum(mapa_peso[k] for k in disponiveis)
    if peso_disponivel <= 0:
        return None
    soma_ponderada = sum(mapa_peso[k] * v for k, v in disponiveis.items())
    return round(soma_ponderada / peso_disponivel, 2)
