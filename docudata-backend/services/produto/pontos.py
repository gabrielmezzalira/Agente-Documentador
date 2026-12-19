"""Divisão dos pontos de uma task entre vários responsáveis (regras 6 e 17).

Partes iguais em inteiros; o resto fica com a 1ª pessoa escolhida. Não existe
"valor cheio para cada". Com menos pontos que pessoas, quem vem depois fica com 0.
"""
from __future__ import annotations


def dividir(pontos: int, pessoas: int) -> list[int]:
    if pessoas <= 0:
        return []
    pontos = max(0, int(pontos or 0))
    base, resto = divmod(pontos, pessoas)
    return [base + (resto if i == 0 else 0) for i in range(pessoas)]


def partes_da_task(pontos: int, responsaveis: list[str]) -> list[tuple[str, int]]:
    """[(operacional_id, pontos)] na ordem dos responsáveis (sem repetir pessoa)."""
    vistos: list[str] = []
    for op in responsaveis:
        if op and op not in vistos:
            vistos.append(op)
    return list(zip(vistos, dividir(pontos, len(vistos))))
