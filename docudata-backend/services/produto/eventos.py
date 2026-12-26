"""Eventos da agenda do projeto (tabela produto_eventos), compartilhados entre subáreas.

O evento pertence ao projeto: quando ele passa de Produto para Tech, os mesmos
registros aparecem na aba Agenda.
"""
from __future__ import annotations

from datetime import date, time
from typing import Annotated, Literal, Optional

from pydantic import BaseModel, Field, StringConstraints, field_validator

TipoEvento = Literal["cliente", "interna", "entrega", "prazo", "marco"]
Titulo = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


class EventoNovo(BaseModel):
    data: date
    hora: Optional[time] = None
    tipo: TipoEvento
    titulo: Titulo
    detalhe: Optional[str] = Field(default=None, max_length=500)


class EventoUpdate(BaseModel):
    data: Optional[date] = None
    hora: Optional[time] = None
    tipo: Optional[TipoEvento] = None
    titulo: Optional[Titulo] = None
    detalhe: Optional[str] = Field(default=None, max_length=500)

    @field_validator("data", "tipo", "titulo")
    @classmethod
    def _obrigatorio(cls, v):
        """Só roda quando o campo vem no corpo: pode faltar, mas não pode ser apagado."""
        if v is None:
            raise ValueError("Data, tipo e título são obrigatórios")
        return v
