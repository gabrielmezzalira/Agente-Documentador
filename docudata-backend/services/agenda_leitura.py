"""Leitura do Google Calendar da equipe: quem é de cada projeto e o que está no calendário de cada um."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import date

import httpx

from core.observability import registrar_falha_externa
from services import agenda_equipe as agenda
from services import google_agenda as google
from services.produto.dados import MARCAS_TABELA_AUSENTE

FALHAS_GOOGLE = (google.NaoConfigurado, google.ConexaoExpirada, google.ErroGoogle, httpx.HTTPError)


def equipes(client, ids: list[str]) -> dict[str, list[dict]]:
    """Projeto -> operacionais ativos e gerentes dele, uma linha por pessoa."""
    if not ids:
        return {}
    operacionais = client.table("operacionais").select("id, project_id, nome, email").in_("project_id", ids).eq("ativo", True).execute().data or []
    try:
        gerentes = client.table("projeto_gerentes").select("project_id, pessoa_id").in_("project_id", ids).execute().data or []
    except Exception as exc:  # noqa: BLE001
        if not any(m in str(exc) for m in MARCAS_TABELA_AUSENTE):  # sem a v16 não há vínculo de gerente
            raise
        gerentes = []
    emails = {e for o in operacionais if o.get("email") for e in (o["email"].strip(), o["email"].strip().lower())}
    contas = client.table("pessoa").select("id, nome, email").in_("email", sorted(emails)).execute().data or [] if emails else []
    por_email = {c["email"].lower(): c for c in contas}
    ids_gerentes = sorted({g["pessoa_id"] for g in gerentes})
    por_id = {p["id"]: p for p in client.table("pessoa").select("id, nome, email").in_("id", ids_gerentes).execute().data or []} if ids_gerentes else {}
    membros: dict[str, dict[str, dict]] = {i: {} for i in ids}
    for g in gerentes:
        if p := por_id.get(g["pessoa_id"]):
            membros[g["project_id"]][p["id"]] = {"id": p["id"], "nome": p["nome"], "email": p["email"].lower(), "tem_conta": True}
    for o in operacionais:
        email = (o.get("email") or "").strip().lower()
        conta = por_email.get(email)
        chave = conta["id"] if conta else o["id"]
        membros[o["project_id"]].setdefault(chave, {"id": chave, "nome": o["nome"], "email": email or None, "tem_conta": bool(conta)})
    return {i: sorted(m.values(), key=lambda x: x["nome"].lower()) for i, m in membros.items()}


def codigos_da_agenda(client, ids: list[str]) -> dict[str, str]:
    """Código do título -> projeto. Vazio antes da migração v44: a agenda segue como era."""
    if not ids:
        return {}
    try:
        linhas = client.table("projects").select("id, codigo_agenda").in_("id", ids).execute().data or []
    except Exception as exc:  # noqa: BLE001
        if "codigo_agenda" not in str(exc):
            raise
        return {}
    return {p["codigo_agenda"].upper(): p["id"] for p in linhas if p.get("codigo_agenda")}


def ler_calendarios(client, conexoes: dict[str, dict], de: date, ate: date) -> tuple[dict[str, list[dict]], dict[str, str]]:
    """Eventos e estado da conexão de cada pessoa. Um calendário com problema não derruba os
    outros: a tela diz de quem é."""
    calendarios, estados = {}, {}
    if not conexoes:
        return calendarios, estados
    limites = agenda.limites(de, ate)

    def ler(item: tuple[str, dict]):
        try:
            return item[0], google.listar(item[1], *limites)
        except FALHAS_GOOGLE as exc:
            return item[0], exc

    with ThreadPoolExecutor(max_workers=8) as executor:
        for pid, r in executor.map(ler, conexoes.items()):
            if isinstance(r, list):
                calendarios[pid], estados[pid] = r, "conectado"
            elif isinstance(r, google.ConexaoExpirada):
                estados[pid] = "expirada"
                if not conexoes[pid].get("expirada_em"):
                    google.marcar_expirada(client, pid)
            else:
                registrar_falha_externa("google.agenda.listar", r, 200)
                estados[pid] = "indisponivel"
    return calendarios, estados
