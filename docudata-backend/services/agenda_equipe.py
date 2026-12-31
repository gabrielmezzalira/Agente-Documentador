"""Agenda da equipe de um ou mais projetos: junta os calendários dos membros e monta os eventos.

O compromisso do projeto é um evento comum do Google, com a equipe convidada e a marca
`docudata_projeto`, que acompanha a cópia de cada convidado. O mesmo evento aparece no
calendário de vários membros; aqui ele vira um só.

O que cada um vê: dos compromissos pessoais dos colegas, só o título e o horário. Evento
"Particular" vira "Ocupado", salvo para quem participa dele.
"""
from __future__ import annotations

import hashlib
import html
import re
import uuid
from datetime import date, datetime, time, timedelta, timezone
from typing import Annotated, Literal, Optional
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field, StringConstraints, field_validator, model_validator

FUSO = ZoneInfo("America/Sao_Paulo")
MARCA = "docudata_projeto"
OCUPADO = "Ocupado"
SEM_TITULO = "(sem título)"
_CODIGO = re.compile(r"\s*\[([^\]]{2,20})\]")

Titulo = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Escopo = Literal["esta", "todas"]
_REGRAS = {
    "diaria": "FREQ=DAILY", "dias_uteis": "FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR", "semanal": "FREQ=WEEKLY",
    "quinzenal": "FREQ=WEEKLY;INTERVAL=2", "mensal": "FREQ=MONTHLY",
}


# ------------------------------------------------------------------ o que chega da tela

def _validar_periodo(inicio: datetime, fim: datetime, dia_inteiro: bool) -> None:
    if inicio.tzinfo or fim.tzinfo:
        raise ValueError("Use o horário de Brasília, sem fuso")
    if not date(2000, 1, 1) <= inicio.date() <= date(2100, 1, 1):
        raise ValueError("Data fora do intervalo aceito")
    if (fim.date() < inicio.date()) if dia_inteiro else (fim <= inicio):
        raise ValueError("O fim precisa ser depois do início")
    if fim - inicio > timedelta(days=60):
        raise ValueError("Um compromisso pode durar até 60 dias")


class CompromissoNovo(BaseModel):
    """`inicio` e `fim` no horário de Brasília. No dia inteiro só a data conta, e o fim é o último dia."""
    titulo: Titulo
    inicio: datetime
    fim: datetime
    dia_inteiro: bool = False
    descricao: Optional[str] = Field(default=None, max_length=4000)
    meet: bool = False
    repeticao: Optional[Literal["diaria", "dias_uteis", "semanal", "quinzenal", "mensal"]] = None
    repetir_ate: Optional[date] = None

    @model_validator(mode="after")
    def _conferir(self):
        _validar_periodo(self.inicio, self.fim, self.dia_inteiro)
        if self.repeticao == "dias_uteis" and self.inicio.weekday() > 4:
            raise ValueError("Para repetir nos dias úteis, comece em um dia útil")
        if self.repetir_ate and self.repetir_ate < self.inicio.date():
            raise ValueError("A repetição precisa terminar depois do início")
        return self


class CompromissoUpdate(BaseModel):
    """Só o que mudou. Início, fim e dia inteiro andam juntos."""
    titulo: Optional[Titulo] = None
    inicio: Optional[datetime] = None
    fim: Optional[datetime] = None
    dia_inteiro: Optional[bool] = None
    descricao: Optional[str] = Field(default=None, max_length=4000)
    meet: Optional[bool] = None
    escopo: Escopo = "esta"

    @field_validator("titulo", "inicio", "fim", "dia_inteiro", "meet")
    @classmethod
    def _sem_nulo(cls, v):
        if v is None:
            raise ValueError("Título e horário são obrigatórios")
        return v

    @model_validator(mode="after")
    def _conferir(self):
        periodo = (self.inicio, self.fim, self.dia_inteiro)
        if any(v is not None for v in periodo):
            if any(v is None for v in periodo):
                raise ValueError("Informe início, fim e se é o dia inteiro")
            _validar_periodo(*periodo)
        return self


# ------------------------------------------------------------------ datas do Google

def _periodo_google(inicio: datetime, fim: datetime, dia_inteiro: bool) -> dict:
    """Os campos não usados vão nulos para trocar entre horário e dia inteiro na edição."""
    if dia_inteiro:  # no Google o fim do dia inteiro é o dia seguinte ao último
        return {"start": {"date": inicio.date().isoformat(), "dateTime": None, "timeZone": None},
                "end": {"date": (fim.date() + timedelta(days=1)).isoformat(), "dateTime": None, "timeZone": None}}
    return {k: {"date": None, "dateTime": v.replace(second=0, microsecond=0).isoformat(), "timeZone": FUSO.key}
            for k, v in (("start", inicio), ("end", fim))}


def _momento(ponto: dict) -> datetime:
    """Início ou fim do Google em horário de Brasília, sem fuso."""
    if ponto.get("date"):
        return datetime.combine(date.fromisoformat(ponto["date"]), time())
    return datetime.fromisoformat(ponto["dateTime"].replace("Z", "+00:00")).astimezone(FUSO).replace(tzinfo=None)


def _periodo(ev: dict) -> tuple[datetime, datetime, bool]:
    inteiro = bool(ev["start"].get("date"))
    inicio, fim = _momento(ev["start"]), _momento(ev["end"])
    return inicio, (max(inicio, fim - timedelta(days=1)) if inteiro else fim), inteiro


def limites(de: date, ate: date) -> tuple[str, str]:
    """Do começo do primeiro dia ao fim do último."""
    return (datetime.combine(de, time(), FUSO).isoformat(),
            datetime.combine(ate + timedelta(days=1), time(), FUSO).isoformat())


# ------------------------------------------------------------------ gravação

def _meet() -> dict:
    return {"createRequest": {"requestId": uuid.uuid4().hex, "conferenceSolutionKey": {"type": "hangoutsMeet"}}}


def corpo_novo(d: CompromissoNovo, project_id: str | None, meu_email: str, equipe: list[str]) -> dict:
    """Sem projeto, é um compromisso só da pessoa."""
    periodo = _periodo_google(d.inicio, d.fim, d.dia_inteiro)
    corpo = {"summary": d.titulo, **{k: {c: v for c, v in p.items() if v} for k, p in periodo.items()}}
    if d.descricao:
        corpo["description"] = d.descricao
    if d.meet:
        corpo["conferenceData"] = _meet()
    if d.repeticao:
        regra = _REGRAS[d.repeticao]
        if d.repetir_ate and d.dia_inteiro:
            regra += f";UNTIL={d.repetir_ate:%Y%m%d}"
        elif d.repetir_ate:
            limite = datetime.combine(d.repetir_ate, time(23, 59, 59), FUSO).astimezone(timezone.utc)
            regra += f";UNTIL={limite:%Y%m%dT%H%M%SZ}"
        corpo["recurrence"] = ["RRULE:" + regra]
    if project_id:
        corpo["extendedProperties"] = {"shared": {MARCA: project_id}}
        corpo["attendees"] = [{"email": meu_email, "responseStatus": "accepted"},
                              *({"email": e} for e in equipe if e != meu_email)]
    return corpo


class SerieIncompativel(ValueError):
    """A mudança pedida quebraria a regra de repetição da série."""

    def __init__(self, motivo: Literal["dia_inteiro", "dias_fixos"]):
        super().__init__(motivo)
        self.motivo = motivo


def _mover_limite(regra: str, dias: timedelta) -> str:
    return re.sub(r"(?<=UNTIL=)\d{8}", lambda m: f"{datetime.strptime(m[0], '%Y%m%d') + dias:%Y%m%d}", regra)


def corpo_edicao(d: CompromissoUpdate, ocorrencia: dict, serie: dict | None) -> dict:
    """Com `serie`, a mudança vale para todas: o horário anda o mesmo tanto que na ocorrência."""
    alvo, campos = serie or ocorrencia, d.model_fields_set
    corpo: dict = {}
    if "titulo" in campos:
        corpo["summary"] = d.titulo
    if "descricao" in campos:
        corpo["description"] = d.descricao or ""
    if "meet" in campos and d.meet != bool(alvo.get("conferenceData")):
        corpo["conferenceData"] = _meet() if d.meet else None
    if d.inicio is None:
        return corpo
    inicio, fim, inteiro = d.inicio, d.fim, bool(d.dia_inteiro)
    if serie:
        antes, _, era_inteiro = _periodo(ocorrencia)
        if inteiro != era_inteiro:
            raise SerieIncompativel("dia_inteiro")
        regra = " ".join(serie.get("recurrence") or [])
        if inicio.date() != antes.date() and re.search(r"BYDAY|BYMONTHDAY|BYSETPOS", regra):
            raise SerieIncompativel("dias_fixos")
        dias = inicio.date() - antes.date()
        if dias and "UNTIL=" in regra:  # sem isso, a última ocorrência sumiria ou sobraria uma
            corpo["recurrence"] = [_mover_limite(r, dias) for r in serie["recurrence"]]
        duracao = fim - inicio
        inicio = _periodo(serie)[0] + (inicio - antes)
        fim = inicio + duracao
    return {**corpo, **_periodo_google(inicio, fim, inteiro)}


def corpo_convite(ev: dict, project_id: str, meu_email: str, equipe: list[str]) -> dict:
    """Marca o evento como do projeto e chama quem ainda não está nele, sem mexer nos demais."""
    convidados = list(ev.get("attendees") or [])
    presentes = {(c.get("email") or "").lower() for c in convidados}
    if meu_email not in presentes:
        convidados.append({"email": meu_email, "responseStatus": "accepted"})
        presentes.add(meu_email)
    convidados += [{"email": e} for e in equipe if e not in presentes]
    return {"extendedProperties": {"shared": {MARCA: project_id}}, "attendees": convidados}


def projeto_do(ev: dict, codigos: dict[str, str] | None = None) -> str | None:
    """Pela marca escondida ou, sem ela, pelo código no começo do título: "[VENDAS] Daily"."""
    marca = ((ev.get("extendedProperties") or {}).get("shared") or {}).get(MARCA)
    if marca or not codigos:
        return marca
    m = _CODIGO.match(ev.get("summary") or "")
    return codigos.get(m[1].strip().upper()) if m else None


def sou_dono(ev: dict) -> bool:
    return bool((ev.get("organizer") or {}).get("self")) and ev.get("eventType", "default") == "default"


# ------------------------------------------------------------------ leitura

def _texto(descricao: str | None) -> str | None:
    """A descrição do Google pode vir em HTML; a tela mostra só texto."""
    if not descricao:
        return None
    s = re.sub(r"(?i)<br\s*/?>|</p>|</li>", "\n", descricao)
    return html.unescape(re.sub(r"<[^>]+>", "", s)).strip() or None


def _recusou(ev: dict) -> bool:
    return any(c.get("self") and c.get("responseStatus") == "declined" for c in ev.get("attendees") or [])


def montar(calendarios: dict[str, list[dict]], eu: str, membros: set[str], equipes: dict[str, list[str]],
           codigos: dict[str, str] | None = None) -> list[dict]:
    """`calendarios`: pessoa -> eventos dela. `equipes`: projeto -> e-mails de convite; compromisso de
    projeto fora daqui conta como pessoal. `eu` pode não ser da equipe (líder, owner): aí só entram,
    da agenda dele, os compromissos desses projetos."""
    grupos: dict[str, dict] = {}
    for pessoa, eventos in calendarios.items():
        for ev in eventos:
            if ev.get("status") == "cancelled" or not ev.get("start") or not ev.get("end") or _recusou(ev):
                continue
            if pessoa not in membros and projeto_do(ev, codigos) not in equipes:
                continue
            repeticao = ev.get("originalStartTime") or {}
            chave = f"{ev.get('iCalUID') or ev['id']}|{repeticao.get('dateTime') or repeticao.get('date') or ''}"
            g = grupos.setdefault(chave, {"copias": [], "membros": [], "meu": None})
            g["copias"].append(ev)
            if pessoa in membros:
                g["membros"].append(pessoa)
            if pessoa == eu:
                g["meu"] = ev

    saida = []
    for chave, g in grupos.items():
        meu = g["meu"]
        ev = meu or g["copias"][0]
        projeto = next((p for p in (projeto_do(c, codigos) for c in g["copias"]) if p in equipes), None)
        particular = any(c.get("visibility") in ("private", "confidential") for c in g["copias"])
        ocupado = particular and not meu
        detalhes = bool(meu) or (projeto is not None and not particular)
        dono = bool(meu) and sou_dono(meu)
        inicio, fim, inteiro = _periodo(ev)
        convidados = [
            {"nome": c.get("displayName") or c["email"], "resposta": c.get("responseStatus", "needsAction")}
            for c in ev.get("attendees") or [] if c.get("email") and not c.get("resource")
        ] if detalhes else []
        presentes = {(c.get("email") or "").lower() for c in ev.get("attendees") or []}
        saida.append({
            "chave": hashlib.sha256(chave.encode()).hexdigest()[:16],
            "id": meu["id"] if dono else None,
            "titulo": OCUPADO if ocupado else (ev.get("summary") or SEM_TITULO),
            "inicio": inicio.isoformat(timespec="minutes"), "fim": fim.isoformat(timespec="minutes"),
            "dia_inteiro": inteiro, "ocupado": ocupado, "projeto": projeto, "membros": g["membros"],
            "recorrente": bool(ev.get("recurringEventId")), "pode_editar": dono, "origem": "google",
            "descricao": _texto(ev.get("description")) if detalhes else None,
            "local": ev.get("location") if detalhes else None,
            "meet": ev.get("hangoutLink") if detalhes else None,
            "link": ev.get("htmlLink") if meu else None,
            "convidados": convidados,
            "faltam_convites": len([e for e in equipes[projeto] if e not in presentes]) if dono and projeto else 0,
        })
    return sorted(saida, key=lambda e: (e["inicio"], e["titulo"]))


def evento_de_produto(e: dict) -> dict:
    """Evento cadastrado em Produto, antes de o projeto mudar de subárea: só leitura."""
    hora = str(e["hora"])[:5] if e.get("hora") else None
    inicio = datetime.fromisoformat(f"{str(e['data'])[:10]}T{hora or '00:00'}")
    fim = min(inicio + timedelta(hours=1), datetime.combine(inicio.date(), time(23, 59))) if hora else inicio
    return {
        "chave": f"docudata-{e['id']}", "id": None, "titulo": e["titulo"],
        "inicio": inicio.isoformat(timespec="minutes"), "fim": fim.isoformat(timespec="minutes"),
        "dia_inteiro": not hora, "ocupado": False, "projeto": e["project_id"], "membros": [], "recorrente": False,
        "pode_editar": False, "origem": "docudata", "descricao": e.get("detalhe") or None, "local": None,
        "meet": None, "link": None, "convidados": [], "faltam_convites": 0,
    }
