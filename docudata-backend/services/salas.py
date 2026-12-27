"""Pedido de salas (migrações v41 e v42): quem pede, quem vê, quem responde e o formato das respostas.

Os horários são de Brasília e sem fuso. PTA fica de fora de tudo, porque a diretoria não o vê.
"""
from __future__ import annotations

import unicodedata
from datetime import date, datetime, timedelta, timezone

from fastapi import HTTPException

from services import acesso
from services.agenda_equipe import FUSO
from services.supabase_paginacao import ler_tudo

TABELA = "pedidos_sala"
ANTECEDENCIA_DIAS = 3
MAX_HORAS = 3
JANELA_DIAS = 90

AGUARDA_GERENTE = "aguardando_gerente"
AGUARDA_DIRETORIA = "aguardando_diretoria"
RECUSADO = "recusado"
APROVADO = "aprovado"
CANCELADO = "cancelado"
EM_ABERTO = (AGUARDA_GERENTE, AGUARDA_DIRETORIA)

VEEM_TUDO = ("lider", "owner", "cto", "coo")
RESPONDEM_PELA_DIRETORIA = ("cto", "coo", "owner")
PODEM_GERENCIAR = ("gerente", "lider", "owner")
# Cargos que pedem sala. CTO e COO não pedem: reservam direto. Operações fica de fora.
PEDEM = ("operacional", "gerente", "lider", "owner")
RESERVAM = ("cto", "coo")

SEM_V41 = "O pedido de salas ainda não está ativado no servidor (migrações v41 e v42)."
SEM_SALAS = "Seu perfil não usa o pedido de salas."
NAO_ENCONTRADO = "Pedido não encontrado"


def agora_utc() -> datetime:
    return datetime.now(timezone.utc)


def agora() -> datetime:
    """Agora em Brasília, sem fuso, como os horários do pedido."""
    return agora_utc().astimezone(FUSO).replace(tzinfo=None)


def exigir_v41(client) -> None:
    try:
        client.table(TABELA).select("sala_chave").limit(1).execute()  # coluna da v42
    except Exception as exc:
        texto = str(exc)
        if TABELA in texto and any(m in texto for m in ("PGRST205", "42P01", "42703", "does not exist")):
            raise HTTPException(status_code=503, detail=SEM_V41)
        raise


# ------------------------------------------------------------------ valores

def momento(valor) -> datetime | None:
    """Coluna `timestamp` (sem fuso) do banco."""
    return datetime.fromisoformat(str(valor)[:16]) if valor else None


def texto_hora(valor) -> str | None:
    m = momento(valor)
    return m.isoformat(timespec="minutes") if m else None


def instante_em_brasilia(valor) -> datetime | None:
    """Coluna `timestamptz` convertida para Brasília, sem fuso."""
    if not valor:
        return None
    d = datetime.fromisoformat(str(valor).replace("Z", "+00:00"))
    return d.astimezone(FUSO).replace(tzinfo=None) if d.tzinfo else d


def com_fuso(valor) -> str | None:
    """Coluna `timestamptz` com o fuso no texto: a tela pode estar em outro."""
    d = instante_em_brasilia(valor)
    return d.replace(tzinfo=FUSO).isoformat(timespec="minutes") if d else None


def uma_linha(texto: str | None) -> str:
    return " ".join((texto or "").split())


def nome_de_sala(sala: str) -> str:
    """Para comparar: sem acento, maiúsculas nem espaços repetidos."""
    sem_acento = "".join(c for c in unicodedata.normalize("NFKD", sala) if not unicodedata.combining(c))
    return uma_linha(sem_acento).casefold()


def antecedencia_curta(inicio: datetime, alt_inicio: datetime | None, hoje: date) -> bool:
    primeiro = min(d for d in (inicio, alt_inicio) if d)
    return (primeiro.date() - hoje).days < ANTECEDENCIA_DIAS


# ------------------------------------------------------------------ contexto em lote

class Contexto:
    """Projetos, vínculos de gerente e nomes lidos de uma vez, sem consulta por pedido."""

    def __init__(self, client, pessoa: dict, pedidos: list[dict] = ()):
        self.client, self.pessoa = client, pessoa
        self.projetos = {
            p["id"]: p for p in ler_tudo(
                lambda: client.table("projects").select("id, name, subarea, is_delivered").order("id"))
        }
        # None antes da migração v16: aí todo gerente vale como gerente de todos.
        self.meus_vinculos = acesso._ids_vinculados_gerente(client, pessoa["id"]) if pessoa["cargo"] == "gerente" else set()
        vinculos = []
        if self.meus_vinculos is not None:
            vinculos = self._vinculos()
        ids = {v["pessoa_id"] for v in vinculos}
        for p in pedidos:
            ids |= {p.get("solicitante_id"), p.get("gerente_id"), p.get("diretoria_id")}
        ids.discard(None)
        linhas = (client.table("pessoa").select("id, nome, email, cargo").in_("id", sorted(ids)).execute().data or []) if ids else []
        self.pessoas = {p["id"]: p for p in linhas}
        self.gerentes: dict[str, list[dict]] = {}
        for v in vinculos:
            p = self.pessoas.get(v["pessoa_id"])
            if p and p.get("cargo") in PODEM_GERENCIAR:
                self.gerentes.setdefault(v["project_id"], []).append(p)

    def _vinculos(self) -> list[dict]:
        try:
            return ler_tudo(lambda: self.client.table("projeto_gerentes").select("project_id, pessoa_id, criado_em")
                            .order("criado_em").order("pessoa_id").order("project_id"))
        except Exception as exc:
            if "projeto_gerentes" in str(exc) and any(m in str(exc) for m in ("PGRST205", "42P01", "does not exist")):
                return []
            raise

    def nome(self, pessoa_id: str | None) -> str:
        p = self.pessoas.get(pessoa_id)
        return uma_linha(p.get("nome")) or p.get("email", "") if p else "Conta removida"

    def nomes_dos_gerentes(self, project_id: str) -> list[str]:
        return [self.nome(p["id"]) for p in self.gerentes.get(project_id, [])]

    def projeto_valido(self, project_id: str) -> dict | None:
        p = self.projetos.get(project_id)
        return p if p and p.get("subarea") != "pta" else None

    def gerencia(self, project_id: str) -> bool:
        cargo = self.pessoa["cargo"]
        if cargo == "gerente" and self.meus_vinculos is None:
            return True
        return cargo in PODEM_GERENCIAR and any(p["id"] == self.pessoa["id"] for p in self.gerentes.get(project_id, []))

    def responde_primeira_etapa(self, project_id: str | None) -> bool:
        if not project_id:  # sem projeto, o pedido nasce na diretoria
            return False
        if self.gerencia(project_id):
            return True
        return not self.gerentes.get(project_id) and self.pessoa["cargo"] in ("lider", "owner")

    def vai_direto(self, project_id: str) -> bool:
        cargo = self.pessoa["cargo"]
        if cargo in ("lider", "owner"):
            return True
        return cargo == "gerente" and (self.meus_vinculos is None or project_id in self.meus_vinculos)

    def pode_ver(self, pedido: dict) -> bool:
        projeto = pedido.get("project_id")
        if projeto and not self.projeto_valido(projeto):
            return False
        if self.pessoa["cargo"] in VEEM_TUDO or pedido["solicitante_id"] == self.pessoa["id"]:
            return True
        return bool(projeto) and self.pessoa["cargo"] == "gerente" and self.gerencia(projeto)

    def posso_cancelar(self, pedido: dict) -> bool:
        """Só quem pediu: em aberto, ou aprovado cujo horário reservado ainda não começou."""
        if pedido["solicitante_id"] != self.pessoa["id"] or self.pessoa["cargo"] not in PEDEM + RESERVAM:
            return False
        if pedido["status"] == APROVADO:
            return momento(pedido.get("sala_inicio")) > agora()
        return pedido["status"] in EM_ABERTO

    def respondo_como(self, pedido: dict) -> str | None:
        if pedido["status"] == AGUARDA_GERENTE and self.responde_primeira_etapa(pedido["project_id"]):
            return "gerente"
        if pedido["status"] == AGUARDA_DIRETORIA and self.pessoa["cargo"] in RESPONDEM_PELA_DIRETORIA:
            return "diretoria"
        return None

    def onde_posso_pedir(self) -> list[dict]:
        if self.pessoa["cargo"] not in PEDEM:
            return []
        visiveis = acesso.projetos_visiveis(self.client, self.pessoa)
        projetos = [
            p for p in self.projetos.values()
            if (visiveis is None or p["id"] in visiveis) and p.get("subarea") != "pta" and not p.get("is_delivered")
        ]
        return [
            {"id": p["id"], "nome": p["name"], "subarea": p.get("subarea"),
             "gerentes": self.nomes_dos_gerentes(p["id"]), "vai_direto": self.vai_direto(p["id"])}
            for p in sorted(projetos, key=lambda p: p["name"].lower())
        ]

    def montar(self, pedido: dict) -> dict:
        projeto = self.projetos.get(pedido["project_id"]) or {}
        status = pedido["status"]

        def resposta(etapa: str) -> dict | None:
            quando = com_fuso(pedido.get(f"{etapa}_em"))
            return {"nome": self.nome(pedido.get(f"{etapa}_id")), "em": quando} if quando else None

        return {
            "id": pedido["id"], "projeto_id": pedido["project_id"], "projeto_nome": projeto.get("name"),
            "subarea": projeto.get("subarea"), "titulo": pedido["titulo"], "descricao": pedido["descricao"],
            "solicitante": self.nome(pedido["solicitante_id"]), "meu": pedido["solicitante_id"] == self.pessoa["id"],
            "inicio": texto_hora(pedido["inicio"]), "fim": texto_hora(pedido["fim"]),
            "alt_inicio": texto_hora(pedido.get("alt_inicio")), "alt_fim": texto_hora(pedido.get("alt_fim")),
            "urgente": bool(pedido.get("urgente")),
            "criado_em": com_fuso(pedido.get("criado_em")),
            "status": status, "respondo_como": self.respondo_como(pedido),
            "gerente": resposta("gerente"), "diretoria": resposta("diretoria"),
            "recusado_por": recusado_por(pedido), "motivo_recusa": pedido.get("motivo_recusa"),
            "sala": pedido.get("sala"),
            "sala_inicio": texto_hora(pedido.get("sala_inicio")), "sala_fim": texto_hora(pedido.get("sala_fim")),
            "horario": qual_horario(pedido), "reserva_direta": reserva_direta(pedido), "na_agenda": pedido.get("na_agenda"),
            "cancelado_em": com_fuso(pedido.get("cancelado_em")), "posso_cancelar": self.posso_cancelar(pedido),
        }


def recusado_por(pedido: dict) -> str | None:
    if pedido["status"] != RECUSADO:
        return None
    return "diretoria" if pedido.get("diretoria_em") else "gerente"


def reserva_direta(pedido: dict) -> bool:
    """Quem pediu é quem reservou (também depois de cancelada)."""
    return pedido["status"] in (APROVADO, CANCELADO) and pedido.get("diretoria_id") == pedido["solicitante_id"]


def qual_horario(pedido: dict) -> str | None:
    if pedido["status"] != APROVADO:
        return None
    aceito = (momento(pedido.get("sala_inicio")), momento(pedido.get("sala_fim")))
    if aceito == (momento(pedido["inicio"]), momento(pedido["fim"])):
        return "sugerido"
    if aceito == (momento(pedido.get("alt_inicio")), momento(pedido.get("alt_fim"))):
        return "alternativo"
    return "outro"


def ja_respondido(ctx: Contexto, pedido: dict) -> HTTPException:
    status = pedido["status"]
    if status == CANCELADO:
        return HTTPException(status_code=409, detail="Este pedido foi cancelado por quem pediu.")
    if status == AGUARDA_DIRETORIA and not pedido.get("gerente_em"):  # pulou a etapa do gerente
        return HTTPException(status_code=409, detail="Este pedido já está com a diretoria.")
    etapa = "diretoria" if pedido.get("diretoria_em") else "gerente"
    quem = ctx.nome(pedido.get(f"{etapa}_id"))
    feito = {RECUSADO: "recusado", APROVADO: "aprovado", AGUARDA_DIRETORIA: "encaminhado para a diretoria"}.get(status)
    detalhe = f"{quem} já respondeu este pedido: {feito}." if feito else "O pedido mudou. Recarregue a tela."
    return HTTPException(status_code=409, detail=detalhe)


def na_janela(pedido: dict, quando_agora: datetime) -> bool:
    """Todo pedido em aberto; o respondido, por 90 dias ou enquanto o horário não passou."""
    if pedido["status"] in EM_ABERTO:
        return True
    respondido = instante_em_brasilia(
        pedido.get("cancelado_em") or pedido.get("diretoria_em") or pedido.get("gerente_em"))
    if respondido and respondido > quando_agora - timedelta(days=JANELA_DIAS):
        return True
    if pedido["status"] == APROVADO:
        return momento(pedido.get("sala_fim")) > quando_agora
    return max(momento(pedido["fim"]), momento(pedido.get("alt_fim")) or datetime.min) > quando_agora


def ler_pedidos(client) -> list[dict]:
    return ler_tudo(lambda: client.table(TABELA).select("*").order("id"))


def salas_usadas(pedidos: list[dict]) -> list[str]:
    """Nomes já usados em aceites, um por sala, na grafia mais recente."""
    nomes: dict[str, str] = {}
    for p in sorted(pedidos, key=lambda p: str(p.get("diretoria_em") or "")):
        if p.get("status") == APROVADO and p.get("sala"):
            nomes[nome_de_sala(p["sala"])] = p["sala"]
    return sorted(nomes.values(), key=nome_de_sala)


def reserva_em_conflito(client, pedido_id: str, sala: str, inicio: datetime, fim: datetime) -> dict | None:
    """Outra reserva aprovada da mesma sala que se cruza; encostar não conta."""
    aprovados = ler_tudo(lambda: client.table(TABELA).select("*").eq("status", APROVADO).order("id"))
    return next((
        p for p in sorted(aprovados, key=lambda p: str(p["sala_inicio"]))
        if p["id"] != pedido_id and nome_de_sala(p.get("sala") or "") == nome_de_sala(sala)
        and momento(p["sala_inicio"]) < fim and momento(p["sala_fim"]) > inicio
    ), None)


# ------------------------------------------------------------------ destinatários

def _emails_do_cargo(client, cargos: tuple[str, ...]) -> list[str]:
    linhas = client.table("pessoa").select("email, cargo").in_("cargo", list(cargos)).execute().data or []
    return list(dict.fromkeys(p["email"] for p in linhas if p.get("email")))


def emails_dos_gerentes(ctx: Contexto, project_id: str) -> list[str]:
    """Só quem responde a etapa: vinculado que mudou de cargo não recebe."""
    emails = [p["email"] for p in ctx.gerentes.get(project_id, []) if p.get("email")]
    return emails or _emails_do_cargo(ctx.client, ("lider", "owner"))


def emails_da_diretoria(client) -> list[str]:
    return _emails_do_cargo(client, ("cto", "coo")) or _emails_do_cargo(client, ("owner",))


def emails_de(ctx: Contexto, *pessoa_ids: str | None) -> list[str]:
    """E-mails de pessoas já carregadas no contexto."""
    return [e for i in pessoa_ids if (e := ctx.pessoas.get(i, {}).get("email"))]


def sem_quem_pediu(ctx: Contexto, pedido: dict, emails: list[str]) -> list[str]:
    """Uma mensagem por endereço, nunca para quem pediu."""
    fora = {e.lower() for e in emails_de(ctx, pedido["solicitante_id"])}
    return list({e.lower(): e for e in emails if e.lower() not in fora}.values())
