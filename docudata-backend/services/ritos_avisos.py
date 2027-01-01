"""Rotina de hora em hora: lê a agenda dos projetos de Tech e avisa os gerentes do que ficou sem registro."""
import logging
from datetime import datetime, timedelta, timezone
from html import escape

from core.observability import registrar_falha_interna
from services import google_agenda as google
from services import ritos
from services.acesso import gerentes_por_projeto
from services.agenda_equipe import FUSO
from services.email_service import _base_template, send_email
from services.supabase_client import get_client

log = logging.getLogger("ritos_avisos")

ESPERA = timedelta(hours=1)  # a transcrição leva um tempo para ficar pronta depois da chamada
RODAPE = "Este email foi enviado automaticamente pelo DocuData porque você é gerente deste projeto."


def projetos_ativos(client) -> list[dict]:
    linhas = client.table("projects").select("id, name, subarea, is_delivered").eq("subarea", ritos.SUBAREA).execute().data or []
    return [p for p in linhas if not p.get("is_delivered")]


def verificar_ritos() -> None:
    """Ponto de entrada do agendador."""
    try:
        client = get_client()
        projetos = projetos_ativos(client)
        client.table(ritos.TABELA).select("id").limit(1).execute()  # sem a v44, para antes de ir ao Google
        ritos.sincronizar(client, projetos)
        _avisar(client, projetos, datetime.now(timezone.utc))
    except Exception as exc:  # noqa: BLE001
        if ritos.migracao_ausente(exc):
            log.info("ritos ainda não ativados (migração v44)")
            return
        registrar_falha_interna("ritos_avisos", exc)


def _a_avisar(rito: dict, docs: list[dict], agora: datetime) -> bool:
    """Um aviso depois da reunião e um segundo quando passa do prazo. Nada sobre o que já era antigo ao ser lido."""
    status, fim = ritos.status_do_rito(rito, docs, agora), ritos._dt(rito["fim"])
    if rito["cancelado"] or fim < ritos._dt(rito["created_at"]) - ritos.PRAZO or agora < fim + ESPERA:
        return False
    return (status in ("pendente", "atrasado") and rito["avisos"] == 0) or (status == "atrasado" and rito["avisos"] == 1)


def _avisar(client, projetos: list[dict], agora: datetime) -> None:
    dados = ritos.carregar(client, [p["id"] for p in projetos])
    gerentes = gerentes_por_projeto(client)
    for p in projetos:
        emails = sorted({g["email"] for g in gerentes.get(p["id"], []) if g.get("email")})
        lista = [r for r in dados[p["id"]]["ritos"] if _a_avisar(r, dados[p["id"]]["docs"], agora)] if emails else []
        # Reserva antes de enviar: duas instâncias rodando juntas não mandam o mesmo aviso.
        meus = [r for r in lista if client.table(ritos.TABELA).update({"avisos": r["avisos"] + 1})
                .eq("id", r["id"]).eq("avisos", r["avisos"]).execute().data]
        if not meus:
            continue
        assunto, html = email_ritos(p["name"], meus, f"{google.endereco_do_site()}/{ritos.SUBAREA}/projects/{p['id']}?tab=agenda")
        enviados = 0
        for email in emails:
            try:
                send_email(email, assunto, html)
                enviados += 1
            except Exception as exc:  # noqa: BLE001
                registrar_falha_interna("ritos_avisos.email", exc)
        if not enviados:
            for r in meus:
                client.table(ritos.TABELA).update({"avisos": r["avisos"]}).eq("id", r["id"]).execute()


def email_ritos(projeto: str, lista: list[dict], link: str) -> tuple[str, str]:
    linhas = "".join(
        f"<li><strong>{escape(r['titulo'])}</strong>, {ritos._dt(r['inicio']).astimezone(FUSO):%d/%m às %H:%M}: "
        f"{'anexe a transcrição da chamada' if r['online'] else 'registre o que foi decidido'}</li>"
        for r in sorted(lista, key=lambda r: r["inicio"]))
    n = len(lista)
    corpo = f"""
    <p>{'Esta reunião' if n == 1 else 'Estas reuniões'} do projeto <strong>{escape(projeto)}</strong> já {'passou' if n == 1 else 'passaram'} e ainda não {'tem' if n == 1 else 'têm'} registro:</p>
    <ul>{linhas}</ul>
    <p>Se a reunião foi presencial ou não aconteceu, é só marcar.</p>
    <p><a class="btn" href="{escape(link)}">Registrar</a></p>
    """
    assunto = " ".join(f"[DocuData] {n} {'reunião' if n == 1 else 'reuniões'} de {projeto} sem registro".split())
    return assunto, _base_template("Reuniões sem registro", corpo, rodape=RODAPE)
