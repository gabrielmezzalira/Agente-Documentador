"""Régua da nota de Performance: como as dimensões viram a nota de cada sprint.

Cada linha de pontuacao_operacional_sprint guarda a régua com que foi fechada
(`regua_versao` e `regua_tipo`). A nota é calculada na hora da leitura, então
guardar a régua é o que impede uma sprint antiga de mudar de conta quando a
régua muda, e o que deixa as janelas (quinzenal, mensal) juntarem só sprints da
mesma régua (decisão do Líder, 2026-12-14).

Versão 1 (linhas sem `regua_versao`): a conta de antes. Entrega, Gerente sem a
pergunta 3, Qualidade com commits, Autonomia (bloqueios + pergunta 3) e bônus de
task extra e de inovação. Fica em services/performance.py como estava.

Versão 2:
- Entrega conta as tasks extras concluídas (pontos e volume); o teto da nota
  relativa é 1,5 em todo projeto.
- Qualidade é só retrabalho: a nota dos commits ficava entre 9,5 e 10 para todo
  mundo e não separava ninguém.
- Autonomia deixa de ser dimensão: a pergunta 3 entra na média do gerente, e o
  bloqueio deixa de pesar (registrar bloqueio derrubava a nota de quem avisava).
- Régua A (padrão): Gerente + Entrega + Qualidade, com os pesos do arquétipo
  (o peso de Autonomia passa para o Gerente) e bônus só de inovação.
- Régua B: só o que foi entregue, 80% Entrega e 20% retrabalho, sem gerente e
  sem bônus. Serve para quando a opinião do gerente já entra por fora (ex.: o
  relato da reunião no ranking do PTA).
"""

REGUA_VERSAO_ATUAL = 2
REGUAS = ("A", "B")
REGUA_PADRAO = "A"

# Teto da nota relativa (múltiplo da média do time). Fixo para todos os
# projetos: um teto diferente por projeto deixava a Entrega de um squad 25% menor
# que a dos outros pela mesma entrega.
TETO_ENTREGA = 1.5

PESOS_REGUA_B = {"entrega": 0.80, "qualidade": 0.20}

BONUS_TETO = 5.0
BONUS_FATOR_INOVACAO = 0.5


def versao_da_linha(linha: dict) -> int:
    return int(linha.get("regua_versao") or 1)


def tipo_da_linha(linha: dict) -> str:
    tipo = linha.get("regua_tipo")
    return tipo if tipo in REGUAS else REGUA_PADRAO


def chave_regua(linha: dict) -> tuple[int, str]:
    """Versão e tipo juntos: duas sprints só entram na mesma janela se as duas
    batem. Linha de versão 1 não tem tipo (só existia uma régua)."""
    versao = versao_da_linha(linha)
    return (versao, tipo_da_linha(linha) if versao >= 2 else "-")


def mesma_regua_da_mais_recente(linhas: list[dict]) -> list[dict]:
    """Das linhas (da mais recente para a mais antiga), fica a sequência inicial
    que usa a mesma régua da mais recente: uma janela nunca mistura réguas."""
    if not linhas:
        return []
    chave = chave_regua(linhas[0])
    resultado = []
    for linha in linhas:
        if chave_regua(linha) != chave:
            break
        resultado.append(linha)
    return resultado


def tipo_normalizado(valor) -> str:
    return valor if valor in REGUAS else REGUA_PADRAO


def pesos_v2(tipo: str, pesos_arquetipo: dict) -> dict[str, float]:
    """Pesos das dimensões na versão 2. Na régua A, o peso de Autonomia do
    arquétipo passa para o Gerente (no padrão: 0,40 + 0,14 = 0,54)."""
    if tipo == "B":
        return dict(PESOS_REGUA_B)
    return {
        "entrega": float(pesos_arquetipo["peso_entrega"]),
        "gerente": float(pesos_arquetipo["peso_gerente"]) + float(pesos_arquetipo.get("peso_autonomia") or 0),
        "qualidade": float(pesos_arquetipo["peso_qualidade"]),
    }


def bonus_v2(tipo: str, linhas: list[dict]) -> dict:
    """Na versão 2 a task extra já conta na Entrega; o bônus fica só para a
    proposta de melhoria aprovada (inovação). A régua B não tem bônus."""
    pontos_inovacao = sum(l.get("bonus_pontos_inovacao") or 0 for l in linhas)
    bruto = 0.0 if tipo == "B" else float(pontos_inovacao * BONUS_FATOR_INOVACAO)
    return {
        "pontos_extra": 0,
        "pontos_inovacao": pontos_inovacao if tipo != "B" else 0,
        "fator_inovacao": BONUS_FATOR_INOVACAO,
        "bruto": bruto,
        "teto": BONUS_TETO,
        "aplicado": float(min(bruto, BONUS_TETO)),
    }


def media_gerente_v2(linha: dict) -> float | None:
    """Na versão 2 a média do gerente é a média guardada no fechamento: todas as
    perguntas respondidas (1, 2, 3, 4, 5 e 7), sem as marcadas como "não se
    aplicou" (services/pontuacao.py::campos_gerente)."""
    return linha.get("gerente_media")
