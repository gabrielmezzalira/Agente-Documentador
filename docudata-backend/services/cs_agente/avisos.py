"""Aviso a quem anexou um documento sem texto legível. Um por versão do documento, nunca repetido."""
from __future__ import annotations

from datetime import datetime
from html import escape

from core.observability import registrar_falha_interna
from services import google_agenda as google
from services import projeto_contrato
from services.acesso import gerentes_por_projeto
from services.cs_agente import comum
from services.email_service import _base_template, send_email

RODAPE = "Este email foi enviado automaticamente pelo DocuData porque você anexou este documento ou é gerente do projeto."


def _documento(client, linha: dict) -> dict | None:
    """Título e quem anexou; None se o documento já foi trocado ou removido."""
    if linha["origem"] == "contrato_projeto":
        d = client.table(projeto_contrato.TABELA).select("id, tipo, nome_original, criado_por").eq("id", linha["documento_id"]).eq("atual", True).execute().data
        return {"titulo": f"{'PRD' if d[0]['tipo'] == 'prd' else 'Contrato'} ({d[0]['nome_original']})", "criado_por": d[0].get("criado_por"), "do_cs": False} if d else None
    d = client.table("cs_documentos").select("id, titulo, criado_por").eq("id", linha["documento_id"]).execute().data
    return {"titulo": d[0]["titulo"], "criado_por": d[0].get("criado_por"), "do_cs": True} if d else None


def _destinos(client, project_id: str, criado_por: str | None) -> list[dict]:
    if criado_por:
        pessoa = client.table("pessoa").select("id, nome, email").eq("id", criado_por).execute().data
        if pessoa and pessoa[0].get("email"):
            return [{"nome": pessoa[0].get("nome") or pessoa[0]["email"], "email": pessoa[0]["email"]}]
    return gerentes_por_projeto(client).get(project_id, [])


def email_sem_texto(projeto: str, documento: str, link: str) -> tuple[str, str]:
    corpo = f"""
    <p>O documento <strong>{escape(documento)}</strong>, do projeto <strong>{escape(projeto)}</strong>, não tem texto que o DocuData consiga ler. Ele deve ser uma imagem escaneada.</p>
    <p>Por isso, o conteúdo dele fica de fora do acompanhamento do projeto. Anexe uma versão com texto selecionável: PDF gerado do Word, DOCX ou TXT.</p>
    <p><a class="btn" href="{escape(link)}">Abrir o projeto</a></p>
    """
    return " ".join(f"[DocuData] Documento sem texto em {projeto}".split()), _base_template("Documento sem texto legível", corpo, rodape=RODAPE)


def avisar_sem_texto(client, projeto: dict, agora: datetime) -> None:
    linhas = (client.table(comum.EXTRACOES).select("id, origem, documento_id, aviso_sem_texto_em").eq("project_id", projeto["id"])
              .eq("estado", "sem_texto").execute().data or [])
    for linha in linhas:
        if linha.get("aviso_sem_texto_em") or linha["origem"] not in ("contrato_projeto", "cs_documento"):
            continue
        doc = _documento(client, linha)
        destinos = _destinos(client, projeto["id"], doc["criado_por"]) if doc else []
        if not destinos:
            continue
        # Reserva antes de enviar: duas instâncias juntas não mandam o mesmo aviso.
        reservado = (client.table(comum.EXTRACOES).update({"aviso_sem_texto_em": agora.isoformat(), "aviso_sem_texto_para": ", ".join(d["nome"] for d in destinos)})
                     .eq("id", linha["id"]).is_("aviso_sem_texto_em", "null").execute().data)
        if not reservado:
            continue
        caminho = f"cs/projetos/{projeto['id']}" if doc["do_cs"] else f"{projeto['subarea']}/projects/{projeto['id']}"
        assunto, html = email_sem_texto(projeto["name"], doc["titulo"], f"{google.endereco_do_site()}/{caminho}")
        enviados = 0
        for destino in destinos:
            try:
                send_email(destino["email"], assunto, html)
                enviados += 1
            except Exception as exc:  # noqa: BLE001
                registrar_falha_interna("cs_agente.email", exc)
        if not enviados:
            client.table(comum.EXTRACOES).update({"aviso_sem_texto_em": None, "aviso_sem_texto_para": None}).eq("id", linha["id"]).execute()
