"""Regra única do que cada subárea tem na tela e nas regras de negócio.

Código novo pergunta ao perfil, nunca à subárea. "Produto" na tela é a subárea
`dev` no banco (migration v22). O valor `produto` da Spec 11 (Discovery) não é
a visão de Produto: segue com a tela padrão.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, replace
from typing import Literal

Visao = Literal["tech", "produto", "pta"]

ABAS_PADRAO: tuple[str, ...] = (
    "sprints", "onboarding", "escopo", "painel", "tasks", "metricas", "tecnologias", "documentos", "config",
)
ABAS_PRODUTO: tuple[str, ...] = (
    "visao", "sprints", "escopo", "tasks", "agenda", "metricas", "tecnologias", "documentos", "links", "config",
)


@dataclass(frozen=True)
class PerfilProjeto:
    visao: Visao
    abas: tuple[str, ...]
    varios_responsaveis: bool
    tem_cerimonias: bool
    tem_semanas_de_sprint: bool
    tem_repositorios: bool  # GitHub (commits no contexto). Produto não tem repositório.
    # Exigidos para criar o projeto pelo formulário. Em Produto o PRD nasce no Discovery, depois da criação.
    documentos_obrigatorios: tuple[str, ...]
    # Onde ficam as transcrições e os entregáveis. Exigida para criar e para entregar o projeto.
    pasta_drive_obrigatoria: bool = False

    def como_dict(self) -> dict:
        d = asdict(self)
        d["abas"] = list(self.abas)
        d["documentos_obrigatorios"] = list(self.documentos_obrigatorios)
        return d


_TECH = PerfilProjeto("tech", ABAS_PADRAO, False, True, False, True, ("contrato", "prd"))
_PTA = PerfilProjeto("pta", ABAS_PADRAO, False, True, False, True, ())
_PRODUTO = PerfilProjeto("produto", ABAS_PRODUTO, True, False, True, False, ("contrato",), pasta_drive_obrigatoria=True)
# Discovery da Spec 11: tela padrão, mas o PRD também só existe no fim.
_DISCOVERY = replace(_TECH, documentos_obrigatorios=("contrato",))

_POR_SUBAREA = {"dados": _TECH, "dev": _PRODUTO, "pta": _PTA, "produto": _DISCOVERY}


def perfil_da_subarea(subarea: str | None) -> PerfilProjeto:
    """Subárea vem do banco. Desconhecida (ou o `produto` da Spec 11) cai na tela padrão."""
    return _POR_SUBAREA.get(subarea or "", _TECH)


def perfil_do_projeto(projeto: dict) -> PerfilProjeto:
    return perfil_da_subarea(projeto.get("subarea"))


def subareas_de_produto() -> list[str]:
    return [s for s, perfil in _POR_SUBAREA.items() if perfil.visao == "produto"]


def eh_produto(projeto: dict) -> bool:
    return perfil_do_projeto(projeto).visao == "produto"
