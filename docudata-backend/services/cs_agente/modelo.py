"""Única porta do agente para o Gemini: saída estruturada, custo e teto diário por projeto."""
from __future__ import annotations

import logging
from datetime import datetime, time
from typing import TypeVar
from uuid import uuid4

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_google_genai import ChatGoogleGenerativeAI
from pydantic import BaseModel

from services.cs_agente import comum
from services.gemini_key import get_gemini_api_key

logger = logging.getLogger(__name__)

MODELO = "gemini-3.5-flash-lite"
# US$ por milhão de tokens, tabela paga do Gemini em 2027-01-01. Ao trocar o MODELO, atualizar os dois.
PRECO_ENTRADA, PRECO_SAIDA = 0.30, 2.50

T = TypeVar("T", bound=BaseModel)


class RespostaInvalida(RuntimeError):
    """O modelo respondeu fora do formato."""


class TetoAtingido(RuntimeError):
    """O projeto já usou as chamadas do dia."""


def _llm(api_key: str, saida: type[BaseModel]):
    return ChatGoogleGenerativeAI(model=MODELO, google_api_key=api_key, timeout=180, max_retries=2).with_structured_output(
        saida, method="json_schema", include_raw=True)


def chamadas_de_hoje(client, project_id: str, agora: datetime, *, manual: bool) -> int:
    """Retratos e checagens de escopo de hoje. Extração fica fora: roda uma vez por documento."""
    inicio = datetime.combine(agora.astimezone(comum.FUSO).date(), time(), comum.FUSO).astimezone(comum.agora_utc().tzinfo)
    return len(client.table(comum.CHAMADAS).select("id").eq("project_id", project_id).eq("manual", manual)
               .in_("tipo", ["retrato", "escopo"]).gte("created_at", inicio.isoformat()).execute().data or [])


def exigir_folga(client, project_id: str, agora: datetime, *, manual: bool) -> None:
    if chamadas_de_hoje(client, project_id, agora, manual=manual) >= (comum.MAX_MANUAIS_DIA if manual else comum.MAX_AUTOMATICAS_DIA):
        raise TetoAtingido


def custo(entrada: int, saida: int) -> float:
    return round((entrada * PRECO_ENTRADA + saida * PRECO_SAIDA) / 1_000_000, 6)


def chamar(client, project_id: str, tipo: str, saida: type[T], sistema: str, conteudo: str | list, *, manual: bool = False) -> tuple[T, dict]:
    """Devolve (objeto validado, {modelo, input_tokens, output_tokens, cost_usd}).

    A chamada é registrada antes de sair: se o processo cair no meio, ela ainda conta no teto do dia."""
    api_key = get_gemini_api_key()
    chamada_id = str(uuid4())
    client.table(comum.CHAMADAS).insert({
        "id": chamada_id, "project_id": project_id, "tipo": tipo, "manual": manual, "ok": False, "modelo": MODELO,
        "created_at": comum.agora_utc().isoformat(),
    }).execute()
    bruto = _llm(api_key, saida).invoke([SystemMessage(content=sistema), HumanMessage(content=conteudo)])
    uso = getattr(bruto.get("raw"), "usage_metadata", None) or {}
    entrada, gerados = int(uso.get("input_tokens") or 0), int(uso.get("output_tokens") or 0)
    dados = {"modelo": MODELO, "input_tokens": entrada, "output_tokens": gerados, "cost_usd": custo(entrada, gerados)}
    objeto = bruto.get("parsed")
    client.table(comum.CHAMADAS).update({**{k: v for k, v in dados.items() if k != "modelo"}, "ok": objeto is not None}).eq("id", chamada_id).execute()
    if objeto is None:
        logger.warning("cs_agente: resposta fora do formato tipo=%s", tipo)
        raise RespostaInvalida(tipo)
    return objeto, dados
