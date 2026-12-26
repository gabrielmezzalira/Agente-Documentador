"""Links do projeto (tabela produto_links), compartilhados entre Produto e Onboarding.

O link pertence ao projeto, não à subárea: quando o projeto passa de Produto para
Tech, os mesmos registros aparecem na aba Onboarding.
"""
from __future__ import annotations

from typing import Literal, Optional, get_args

from fastapi import HTTPException
from pydantic import BaseModel, field_validator

from services.produto import escrita

TipoLink = Literal["prd", "discovery", "figjam", "prototipo", "business_case", "drive", "claude"]
_ORDEM = {tipo: i for i, tipo in enumerate(get_args(TipoLink))}

MSG_TIPO_NAO_ATIVADO = "Este tipo de link ainda não está ativado no servidor (migração v33)."


def https(v: Optional[str]) -> Optional[str]:
    if v is None:
        return None
    v = v.strip()
    if not v:
        return None
    if not v.startswith("https://") or len(v) > 2000 or any(c.isspace() for c in v):
        raise ValueError("Use um link completo começando com https://")
    return v


class LinkNovo(BaseModel):
    tipo: TipoLink
    url: str

    @field_validator("url")
    @classmethod
    def _url(cls, v: str) -> str:
        limpo = https(v)
        if not limpo:
            raise ValueError("Informe o link")
        return limpo


def ordenar(links: list[dict]) -> list[dict]:
    """Na ordem de TipoLink. Tipo desconhecido vai para o fim, sem derrubar a tela."""
    return sorted(links, key=lambda l: _ORDEM.get(l["tipo"], len(_ORDEM)))


def gravar(client, project_id: str, link: LinkNovo) -> dict:
    """Um link por tipo: gravar de novo troca o anterior."""
    linha = {"project_id": project_id, "tipo": link.tipo, "url": link.url}
    try:
        r = client.table("produto_links").upsert(linha, on_conflict="project_id,tipo").execute().data or []
    except Exception as exc:  # noqa: BLE001
        # Sem a v33, o CHECK da v30 recusa os tipos novos.
        if "produto_links_tipo_check" in str(exc):
            raise HTTPException(status_code=503, detail=MSG_TIPO_NAO_ATIVADO)
        raise escrita.erro(exc, "links")
    return r[0] if r else linha
