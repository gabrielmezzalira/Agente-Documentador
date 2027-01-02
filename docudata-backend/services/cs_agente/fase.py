"""Fase do projeto, calculada dos registros: ninguém digita e o agente não escolhe.

Fonte única para a tela de CS (GET /cs/projetos/{id}/fase) e para o retrato.
"""
from __future__ import annotations

from datetime import date, timedelta

from services.acompanhamento import escolher_sprints
from services.cs_agente.comum import data_br, ler

GARANTIA_PADRAO = 30


def fim_da_garantia(projeto: dict) -> date | None:
    """Fim do contrato mais o período de garantia do projeto (30 dias por padrão)."""
    if not projeto.get("data_fim_contratada"):
        return None
    dias = projeto.get("periodo_garantia_dias")
    return date.fromisoformat(str(projeto["data_fim_contratada"])[:10]) + timedelta(days=GARANTIA_PADRAO if dias is None else dias)


def sprints_de_homologacao(client, project_id: str) -> set[int]:
    """As marcadas pelo CS mais as que têm transcrição de homologação ligada a elas."""
    marcadas = ler(lambda: client.table("cs_sprints_homologacao").select("sprint_numero").eq("project_id", project_id))
    docs = ler(lambda: client.table("cs_documentos").select("sprint_numero").eq("project_id", project_id)
               .eq("categoria", "transcricao").eq("tipo", "homologacao"))
    return {x["sprint_numero"] for x in [*marcadas, *docs] if x.get("sprint_numero")}


def calcular(projeto: dict, sprints: list[dict], homologacao: set[int], hoje: date) -> str:
    if projeto.get("is_delivered"):
        return "Entregue"
    garantia = fim_da_garantia(projeto)
    if garantia and hoje > date.fromisoformat(str(projeto["data_fim_contratada"])[:10]):
        return f"Garantia até {data_br(garantia.isoformat(), com_ano=True)}" if hoje <= garantia else "Pós-projeto"
    atual, proximas, _ = escolher_sprints(sprints)
    if not atual:
        return "Onboarding"
    numero = atual["numero"]
    sprint = f"Sprint {numero} de {numero + len(proximas)}" if proximas else f"Sprint {numero}"
    return f"{sprint} · {'Homologação' if numero in homologacao else 'Execução'}"


def do_projeto(client, projeto: dict, hoje: date) -> str:
    sprints = client.table("sprints").select("id, numero, iniciada, avaliacao_completa_em").eq("project_id", projeto["id"]).execute().data or []
    return calcular(projeto, sprints, sprints_de_homologacao(client, projeto["id"]), hoje)


def acompanhado(projeto: dict, hoje: date) -> bool:
    """A rodada automática segue o projeto até a entrega ou o fim da garantia, o que vier depois."""
    if projeto.get("subarea") == "pta":
        return False
    garantia = fim_da_garantia(projeto)
    return not projeto.get("is_delivered") or bool(garantia and hoje <= garantia)
