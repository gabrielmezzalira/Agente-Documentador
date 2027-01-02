"""Marca um projeto para a próxima rodada do agente. Módulo leve de propósito: as rotas da operação importam só isto."""
from __future__ import annotations

from datetime import timedelta

from core.observability import registrar_falha_interna
from services.cs_agente import comum

ESPERA = timedelta(minutes=3)  # junta registros próximos


def agendar(client, project_id: str, gatilho: str, espera: timedelta = ESPERA) -> None:
    """Marca o projeto para uma rodada. Nunca levanta: a operação que disparou o gatilho não pode falhar por causa do agente."""
    try:
        marcar(client, project_id, gatilho, espera)
    except Exception as exc:  # noqa: BLE001
        if not comum.migracao_ausente(exc):
            registrar_falha_interna("cs_agente.agendar", exc)


def marcar(client, project_id: str, gatilho: str, espera: timedelta = ESPERA) -> None:
    agora = comum.agora_utc()
    quando = agora + espera
    for _ in range(3):
        atual = client.table(comum.ESTADO).select("project_id, agendado_para, gatilho").eq("project_id", project_id).execute().data
        if not atual:
            try:
                client.table(comum.ESTADO).insert({"project_id": project_id, "agendado_para": quando.isoformat(), "gatilho": gatilho, "iniciado_em": None,
                                                   "tentativas": 0, "escopo_vistos": [], "updated_at": agora.isoformat()}).execute()
                return
            except Exception as exc:  # noqa: BLE001
                if not comum.duplicado(exc):
                    raise
                continue
        antes = atual[0].get("agendado_para")
        linha = {
            # Já marcado: fica o horário mais cedo, para um projeto movimentado não ser adiado para sempre.
            "agendado_para": min(quando, comum.dt(antes)).isoformat() if antes else quando.isoformat(),
            # O pedido da Head de CS não se perde, e a rodada diária não apaga o motivo que já estava marcado.
            "gatilho": atual[0]["gatilho"] if antes and atual[0].get("gatilho") and (atual[0]["gatilho"] == "manual" or gatilho == "rodada_diaria") else gatilho,
            "tentativas": 0, "updated_at": agora.isoformat(),
        }
        consulta = client.table(comum.ESTADO).update(linha).eq("project_id", project_id)
        consulta = consulta.eq("agendado_para", antes) if antes else consulta.is_("agendado_para", "null")
        if consulta.execute().data:
            return
