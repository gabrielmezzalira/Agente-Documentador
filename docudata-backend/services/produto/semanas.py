"""Semanas do contrato e sprints feitas de semanas (regras 1, 2, 5 e 15).

- As semanas vão de segunda a sexta, do início ao fim do contrato.
- A semana inteira de recesso não conta como semana de sprint; a semana com
  recesso só em parte conta, e só os dias de recesso ficam marcados.
- Cada sprint pega as próximas semanas livres, na ordem das sprints. Tirar uma
  semana da Sprint 1 faz as seguintes andarem uma semana para trás.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta


@dataclass
class Semana:
    segunda: date
    sexta: date
    dias_recesso: list[date] = field(default_factory=list)
    recesso_inteiro: bool = False
    sprint_numero: int | None = None
    indice_na_sprint: int | None = None  # 1, 2, ...


def eh_recesso(dia: date, recesso: tuple[date, date] | None) -> bool:
    return bool(recesso) and recesso[0] <= dia <= recesso[1]


def semanas_do_contrato(inicio: date | None, fim: date | None,
                        recesso: tuple[date, date] | None) -> list[Semana]:
    """Todas as semanas do contrato, inclusive as de recesso (a Agenda mostra todas)."""
    if not inicio or not fim or fim < inicio:
        return []
    segunda = inicio - timedelta(days=inicio.weekday())
    lista: list[Semana] = []
    while segunda <= fim and len(lista) < 260:  # teto de 5 anos contra data errada
        dias = [segunda + timedelta(days=i) for i in range(5)]
        rec = [d for d in dias if eh_recesso(d, recesso)]
        lista.append(Semana(segunda, dias[4], rec, len(rec) == 5))
        segunda += timedelta(days=7)
    return lista


def distribuir(semanas: list[Semana], sprints: list[tuple[int, int | None]]) -> dict[int, list[Semana]]:
    """sprints = [(numero, qtd_semanas)] em qualquer ordem. Marca cada semana com a sprint dela."""
    uteis = [s for s in semanas if not s.recesso_inteiro]
    ptr = 0
    por_sprint: dict[int, list[Semana]] = {}
    for numero, qtd in sorted(sprints, key=lambda x: x[0]):
        n = max(0, min(int(qtd or 0), len(uteis) - ptr))
        fatia = uteis[ptr: ptr + n]
        for i, s in enumerate(fatia, start=1):
            s.sprint_numero, s.indice_na_sprint = numero, i
        por_sprint[numero] = fatia
        ptr += n
    return por_sprint


def contagem(semanas: list[Semana]) -> dict:
    uteis = [s for s in semanas if not s.recesso_inteiro]
    usadas = sum(1 for s in uteis if s.sprint_numero is not None)
    return {"total": len(uteis), "usadas": usadas, "livres": len(uteis) - usadas}
