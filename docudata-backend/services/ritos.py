"""Ritos dos projetos de Tech, lidos do Google Calendar da equipe (migração v44).

Só entra o que é do projeto: evento com a marca `docudata_projeto` ou com o código do projeto no começo do
título. O resto do calendário é lido e descartado, sem ser guardado. A agenda prova que o rito foi marcado, não
que aconteceu: ele só conta como feito com registro do gerente ou com o documento do rito.
A daily é opcional: aparece se estiver na agenda, e ninguém é cobrado por ela.
"""
from __future__ import annotations

import re
import unicodedata
import uuid
from datetime import date, datetime, time, timedelta, timezone

from fastapi import HTTPException

from core.observability import falha_externa
from services import agenda_equipe as agenda
from services import google_agenda as google
from services.agenda_leitura import codigos_da_agenda, equipes, ler_calendarios
from services.supabase_paginacao import ler_tudo

TABELA = "projeto_ritos"
RELATORIOS = "sprint_relatorios"
SUBAREA = "dados"  # Tech; Produto tem agenda própria e o PTA fica fora
NAO_ATIVADO = "Os ritos do projeto ainda não foram ativados no servidor (migração v44 pendente)."
TIPOS = ("planning", "review", "working_day", "cliente", "daily", "outro")
NOMES = {"planning": "Planning", "review": "Review", "working_day": "Working day presencial",
         "cliente": "Reunião com cliente", "daily": "Daily", "outro": "Outra reunião"}
SITUACOES = ("online", "presencial", "nao_aconteceu")
PRAZO = timedelta(hours=24)
PRAZO_OPERACIONAL = timedelta(days=7)  # sai depois da call de ondas, que é semanal
SEM_REGISTRO_CRITICO = timedelta(weeks=3)
DIAS_ATRAS, DIAS_A_FRENTE = 7, 30
PARTICULAR = "Compromisso particular"

_POR_TITULO = (
    ("review", r"\breview\b|\brevisao da sprint\b"), ("planning", r"\bplanning\b|\bplanejamento\b"),
    ("daily", r"\bdail(y|ys|ies)\b|\bdiaria\b"), ("working_day", r"\bwork(ing)? ?day\b|\bdia presencial\b"),
    ("cliente", r"\bcliente\b|\bkick ?off\b|\bhomologacao\b|\bentrega\b"),
)
_LINK_DE_CHAMADA = re.compile(r"https?://[^\s]*(zoom\.us|teams\.(microsoft|live)\.com|meet\.google\.com|webex\.com)", re.I)


def migracao_ausente(exc: Exception) -> bool:
    texto = str(exc)
    return (TABELA in texto or RELATORIOS in texto or "codigo_agenda" in texto) and any(
        m in texto for m in ("PGRST205", "PGRST204", "42P01", "42703", "does not exist"))


def traduzir(exc: Exception) -> HTTPException:
    if migracao_ausente(exc):
        return HTTPException(status_code=503, detail=NAO_ATIVADO)
    return falha_externa("supabase.ritos", exc, "Não foi possível acessar os ritos do projeto", status_code=503)


def _dt(valor) -> datetime:
    d = valor if isinstance(valor, datetime) else datetime.fromisoformat(str(valor).replace("Z", "+00:00"))
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


# ---------------------------------------------------------------- o que vem do Google

def tipo_pelo_titulo(titulo: str | None) -> str:
    t = unicodedata.normalize("NFD", titulo or "").encode("ascii", "ignore").decode().lower()
    return next((tipo for tipo, padrao in _POR_TITULO if re.search(padrao, t)), "outro")


def _ponto(p: dict) -> datetime:
    if p.get("date"):
        return datetime.combine(date.fromisoformat(p["date"]), time(), agenda.FUSO)
    return _dt(p["dateTime"])


def _online(ev: dict) -> bool:
    return bool(ev.get("hangoutLink") or ev.get("conferenceData")
                or _LINK_DE_CHAMADA.search(f"{ev.get('location') or ''} {ev.get('description') or ''}"))


def _do_evento(ev: dict) -> dict:
    particular = ev.get("visibility") in ("private", "confidential")
    return {
        "serie": ev.get("iCalUID") if ev.get("recurringEventId") else None,
        "titulo": PARTICULAR if particular else (ev.get("summary") or agenda.SEM_TITULO)[:300],
        "tipo": tipo_pelo_titulo(ev.get("summary")),
        "inicio": _ponto(ev["start"]).astimezone(timezone.utc).isoformat(),
        "fim": _ponto(ev["end"]).astimezone(timezone.utc).isoformat(),
        "dia_inteiro": bool(ev["start"].get("date")),
        "online": _online(ev),
        "cancelado": False,
    }


def _chave(ev: dict) -> str:
    original = ev.get("originalStartTime") or {}
    # Em UTC: o Google devolve o mesmo instante com o fuso de cada calendário.
    quando = _dt(original["dateTime"]).astimezone(timezone.utc).isoformat() if original.get("dateTime") else original.get("date") or ""
    return f"{ev.get('iCalUID') or ev['id']}|{quando}"


def sincronizar(client, projetos: list[dict], agora: datetime | None = None) -> dict[str, dict]:
    """Traz para o banco os ritos dos projetos. Devolve, por projeto, o que impediu a leitura completa:
    {id: {"lidos": n, "sem_acesso": [nomes]}}."""
    agora = agora or datetime.now(timezone.utc)
    ids = [p["id"] for p in projetos]
    if not ids:
        return {}
    times = equipes(client, ids)
    pessoas = {m["id"]: m["nome"] for lista in times.values() for m in lista if m["tem_conta"]}
    conexoes = google.conexoes(client, sorted(pessoas)) if google.configurado() and pessoas else {}
    hoje = agora.astimezone(agenda.FUSO).date()
    de, ate = hoje - timedelta(days=DIAS_ATRAS), hoje + timedelta(days=DIAS_A_FRENTE)
    calendarios, _ = ler_calendarios(client, {k: v for k, v in conexoes.items() if v.get("agenda_liberada_em")}, de, ate)
    codigos = codigos_da_agenda(client, ids)
    projetos_de: dict[str, set[str]] = {}
    for pid, lista in times.items():
        for m in lista:
            projetos_de.setdefault(m["id"], set()).add(pid)

    achados: dict[str, dict[str, dict]] = {i: {} for i in ids}
    for pessoa, eventos in calendarios.items():
        # O código só vale para projeto da própria pessoa; a marca vem do DocuData e vale sempre.
        meus = {c: p for c, p in codigos.items() if p in projetos_de.get(pessoa, ())}
        for ev in eventos:
            pid = agenda.projeto_do(ev, meus)
            if (pid not in achados or ev.get("status") == "cancelled" or not ev.get("start") or not ev.get("end")
                    or ev.get("eventType", "default") != "default" or agenda._recusou(ev)):
                continue
            novo, chave = _do_evento(ev), _chave(ev)
            antes = achados[pid].get(chave)
            if antes:
                novo["online"] = novo["online"] or antes["online"]
                if PARTICULAR in (antes["titulo"], novo["titulo"]):
                    novo["titulo"] = PARTICULAR
            achados[pid][chave] = novo

    estado = {}
    for pid in ids:
        membros = [m for m in times[pid] if m["tem_conta"]]
        fora = sorted(m["nome"] for m in membros if m["id"] not in calendarios)
        estado[pid] = {"lidos": len(membros) - len(fora), "sem_acesso": fora}
        _gravar(client, pid, achados[pid], agora, completo=bool(membros) and not fora)
    return estado


def _gravar(client, project_id: str, achados: dict[str, dict], agora: datetime, completo: bool) -> None:
    existentes = {r["chave"]: r for r in ler_tudo(
        lambda: client.table(TABELA).select("*").eq("project_id", project_id).order("id"))}
    manual = {r["serie"]: r["tipo"] for r in existentes.values() if r.get("serie") and r.get("tipo_manual")}
    momento = agora.isoformat()
    for chave, novo in achados.items():
        atual = existentes.get(chave)
        if not atual:
            tipo = manual.get(novo["serie"]) if novo["serie"] else None
            linha = {**novo, "id": str(uuid.uuid4()), "project_id": project_id, "chave": chave, "tipo": tipo or novo["tipo"],
                     "tipo_manual": bool(tipo), "situacao": None, "avisos": 0, "created_at": momento, "updated_at": momento}
            try:
                client.table(TABELA).insert(linha).execute()
            except Exception as exc:  # noqa: BLE001
                if "23505" not in str(exc):  # a rotina de hora em hora e a tela podem ler juntas
                    raise
            continue
        if atual.get("tipo_manual"):
            novo = {**novo, "tipo": atual["tipo"]}
        mudou = {k: v for k, v in novo.items()
                 if (_dt(v) != _dt(atual[k]) if k in ("inicio", "fim") else v != atual.get(k))}
        if mudou:
            client.table(TABELA).update({**mudou, "updated_at": momento}).eq("id", atual["id"]).execute()
    if not completo:
        return  # sem ler todo mundo, sumir do calendário não prova que foi desmarcado
    limite = agora + timedelta(days=DIAS_A_FRENTE - 1)
    for chave, r in existentes.items():
        # Rito que já passou não some quando apagam o evento: precisa de "não aconteceu", com motivo.
        if chave not in achados and not r["cancelado"] and not r.get("situacao") and agora < _dt(r["inicio"]) < limite:
            client.table(TABELA).update({"cancelado": True, "updated_at": momento}).eq("id", r["id"]).execute()


def definir_tipo(client, rito: dict, tipo: str) -> None:
    """Escolha da pessoa: a leitura do título não troca mais. Em reunião que se repete, vale para todas."""
    q = client.table(TABELA).update({"tipo": tipo, "tipo_manual": True}).eq("project_id", rito["project_id"])
    (q.eq("serie", rito["serie"]) if rito.get("serie") else q.eq("id", rito["id"])).execute()


def registrar_vinculo(client, project_id: str, ev: dict, tipo: str, agora: datetime) -> None:
    """Grava na hora a reunião escolhida; as outras da série chegam na próxima leitura, já com o tipo."""
    chave = _chave(ev)
    _gravar(client, project_id, {chave: _do_evento(ev)}, agora, completo=False)
    rito = client.table(TABELA).select("id, project_id, serie").eq("project_id", project_id).eq("chave", chave).execute().data[0]
    definir_tipo(client, rito, tipo)


def para_vincular(conexao: dict, projeto: dict, agora: datetime) -> list[dict]:
    """O que a pessoa criou e não é de outro projeto. Série aparece uma vez, na data mais próxima de hoje."""
    hoje = agora.astimezone(agenda.FUSO).date()
    eventos = google.listar(conexao, *agenda.limites(hoje - timedelta(days=DIAS_ATRAS), hoje + timedelta(days=DIAS_A_FRENTE)))
    codigo = projeto.get("codigo_agenda")
    codigos = {codigo.upper(): projeto["id"]} if codigo else {}
    escolhidos: dict[str, dict] = {}
    for ev in eventos:
        if ev.get("status") == "cancelled" or not ev.get("start") or not ev.get("end") or not agenda.sou_dono(ev):
            continue
        if agenda.projeto_do(ev) not in (None, projeto["id"]):
            continue
        chave = ev.get("recurringEventId") or ev["id"]
        antes = escolhidos.get(chave)
        if not antes or abs(_ponto(ev["start"]) - agora) < abs(_ponto(antes["start"]) - agora):
            escolhidos[chave] = ev
    saida = []
    for ev in escolhidos.values():
        inicio, fim, inteiro = agenda._periodo(ev)
        saida.append({
            "id": ev["id"], "titulo": ev.get("summary") or agenda.SEM_TITULO, "dia_inteiro": inteiro,
            "inicio": inicio.isoformat(timespec="minutes"), "fim": fim.isoformat(timespec="minutes"),
            "recorrente": bool(ev.get("recurringEventId")), "do_projeto": agenda.projeto_do(ev, codigos) == projeto["id"],
        })
    return sorted(saida, key=lambda e: (e["inicio"], e["titulo"]))


# ---------------------------------------------------------------- situação de cada rito

DOCS_DO_RITO = {"planning": "planning", "review": "review", "sprint_review": "review"}


def _documento_do_rito(rito: dict, docs: list[dict]) -> dict | None:
    """O documento feito perto da data: em sprint longa há uma planning por semana."""
    inicio = _dt(rito["inicio"])
    return next((d for d in docs if d["tipo"] == rito["tipo"]
                 and inicio - timedelta(days=2) <= d["quando"] <= inicio + timedelta(days=6)), None)


def status_do_rito(rito: dict, docs: list[dict], agora: datetime) -> str:
    """marcado, pendente, atrasado, feito, nao_aconteceu ou opcional (daily sem registro)."""
    if rito.get("situacao") == "nao_aconteceu":
        return "nao_aconteceu"
    if rito.get("situacao") or _documento_do_rito(rito, docs):
        return "feito"
    fim = _dt(rito["fim"])
    if fim > agora:
        return "marcado"
    if rito["tipo"] == "daily":
        return "opcional"
    return "pendente" if agora <= fim + PRAZO else "atrasado"


def _no_prazo(rito: dict, docs: list[dict]) -> bool:
    limite = _dt(rito["fim"]) + PRAZO
    doc = _documento_do_rito(rito, docs)
    if rito.get("situacao") in ("online", "presencial") and rito.get("registrado_em") and _dt(rito["registrado_em"]) <= limite:
        return True
    return bool(doc and doc["quando"] <= limite)


# ---------------------------------------------------------------- sprint e o que é esperado nela

def _janelas(sprints: list[dict], agora: datetime) -> list[dict]:
    """Sprints iniciadas com começo e fim. Sem data de início, vale o fechamento da anterior."""
    saida, anterior = [], None
    for s in sorted((s for s in sprints if s.get("iniciada")), key=lambda s: s["numero"]):
        if s.get("data_inicio"):
            ini = datetime.combine(date.fromisoformat(str(s["data_inicio"])[:10]), time(), agenda.FUSO)
        elif anterior and anterior.get("avaliacao_completa_em"):
            ini = _dt(anterior["avaliacao_completa_em"])
        else:
            ini = _dt(s["created_at"]) if s.get("created_at") else agora - timedelta(days=14)
        fim = (datetime.combine(date.fromisoformat(str(s["data_fim"])[:10]) + timedelta(days=1), time(), agenda.FUSO)
               if s.get("data_fim") else None)
        fechada = _dt(s["avaliacao_completa_em"]) if s.get("avaliacao_completa_em") else None
        if saida and not saida[-1]["acabou"]:
            saida[-1]["acabou"] = ini  # a seguinte começou sem ninguém fechar esta
        saida.append({"numero": s["numero"], "inicio": ini, "acabou": min(filter(None, (fechada, fim)), default=None), "avaliada": bool(fechada)})
        anterior = s
    return saida


def sprint_do_rito(rito: dict, sprints: list[dict], agora: datetime) -> int | None:
    """Número da sprint em que o rito caiu; a planning pode ser marcada até 3 dias antes de a sprint começar."""
    janelas = _janelas(sprints, agora)
    folga = timedelta(days=3) if rito["tipo"] == "planning" else timedelta()
    antes = [j for j in janelas if j["inicio"] - folga <= _dt(rito["inicio"])]
    alvo = antes[-1] if antes else (janelas[0] if janelas else None)
    return alvo["numero"] if alvo else None


def _fechamento(sprint: dict, docs: list[dict], relatorios: dict[int, dict], agora: datetime) -> list[dict]:
    """O que o gerente faz quando a sprint acaba: em até 24 h, menos o relatório do operacional."""
    n, acabou = sprint["numero"], sprint["acabou"]
    enviados = relatorios.get(n) or {}

    def aberto(prazo: timedelta) -> str:
        return "no_fim" if not acabou or acabou > agora else "pendente" if agora <= acabou + prazo else "atrasado"

    feitos = (
        ("avaliacao", "Avaliação semanal", sprint["avaliada"], "No card da sprint, na aba Sprints."),
        ("relatorio", "Relatório para a liderança", bool(enviados.get("enviado_lideranca_em")), "O boletim e cada pessoa, antes da call de ondas."),
        ("devolutiva", "Relatório para o operacional", bool(enviados.get("enviado_operacional_em")), "Depois da call de ondas."),
        ("ata_sprint", "Ata da sprint para o cliente", any(d["tipo"] == "ata_sprint" and d["sprint"] == n for d in docs),
         "Use Gerar Repasse Semanal no card da sprint."),
    )
    return [{"tipo": t, "nome": nome, "sprint": n, "status": "feito" if ok else aberto(PRAZO_OPERACIONAL if t == "devolutiva" else PRAZO), "detalhe": None if ok else dica}
            for t, nome, ok, dica in feitos]


def itens_da_sprint(ritos: list[dict], docs: list[dict], sprints: list[dict], relatorios: dict[int, dict],
                    agora: datetime) -> tuple[int | None, list[dict]]:
    """(sprint atual, situação de cada item obrigatório). Status extras: nao_marcado e no_fim."""
    janelas = _janelas(sprints, agora)
    if not janelas:
        return None, []
    sprint = janelas[-1]
    n = sprint["numero"]
    vivos = [r for r in ritos if not r["cancelado"]]

    def da_sprint(tipo: str) -> list[dict]:
        return [r for r in vivos if r["tipo"] == tipo and sprint_do_rito(r, sprints, agora) == n]

    def resumir(tipo: str, lista: list[dict], tem_doc: bool) -> dict:
        base = {"tipo": tipo, "nome": NOMES[tipo], "detalhe": None}
        if tem_doc:
            return {**base, "status": "feito"}
        if not lista:
            return {**base, "status": "nao_marcado"}
        por_status = {status_do_rito(r, docs, agora): r for r in lista}
        for s in ("atrasado", "pendente", "marcado", "feito", "nao_aconteceu"):
            if s in por_status:
                r = por_status[s]
                break
        if s == "feito" and tipo in DOCS_DO_RITO:
            return {**base, "status": "pendente", "detalhe": f"Reunião registrada. Falta gerar o documento de {NOMES[tipo].lower()}."}
        return {**base, "status": s, "detalhe": r["registro"] if s == "nao_aconteceu" else None, "quando": r["inicio"]}

    itens = []
    for tipo in ("planning", "review"):
        itens.append(resumir(tipo, da_sprint(tipo), any(d["tipo"] == tipo and d["sprint"] == n for d in docs)))
    itens.append(resumir("working_day", da_sprint("working_day"), False))
    for r in da_sprint("cliente"):
        itens.append({"tipo": "cliente", "nome": "Ata da reunião com cliente", "detalhe": r["titulo"], "quando": r["inicio"],
                      "status": status_do_rito(r, docs, agora)})
    itens += _fechamento(sprint, docs, relatorios, agora)
    # Confirmar a avaliação já abre a sprint seguinte: o que ficou devendo na anterior continua à vista.
    if len(janelas) > 1:
        itens += [{**i, "nome": f"{i['nome']} · Sprint {i['sprint']}"}
                  for i in _fechamento(janelas[-2], docs, relatorios, agora) if i["status"] != "feito"]
    return n, itens


# ---------------------------------------------------------------- leitura para as telas

def carregar(client, ids: list[str]) -> dict[str, dict]:
    """Por projeto: ritos, documentos, sprints e relatórios. Só o banco, sem ir ao Google."""
    saida = {i: {"ritos": [], "docs": [], "sprints": [], "relatorios": []} for i in ids}
    if not ids:
        return saida
    for r in ler_tudo(lambda: client.table(TABELA).select("*").in_("project_id", ids).order("id")):
        saida[r["project_id"]]["ritos"].append(r)
    for r in ler_tudo(lambda: client.table(RELATORIOS).select("*").in_("project_id", ids).order("id")):
        saida[r["project_id"]]["relatorios"].append(r)
    for s in client.table("sprints").select("project_id, numero, iniciada, data_inicio, data_fim, avaliacao_completa_em, created_at").in_("project_id", ids).execute().data or []:
        saida[s["project_id"]]["sprints"].append(s)
    ingestoes = ler_tudo(lambda: client.table("ingestions").select("project_id, sprint_number, tipo_documentacao, created_at")
                         .in_("project_id", ids).in_("tipo_documentacao", ["planning", "review"]).order("id"))
    gerados = ler_tudo(lambda: client.table("generated_docs").select("project_id, sprint_number, doc_type, created_at")
                       .in_("project_id", ids).in_("doc_type", ["planning", "review", "sprint_review", "repasse_semanal"]).order("id"))
    for d in [*ingestoes, *gerados]:
        tipo = "ata_sprint" if d.get("doc_type") == "repasse_semanal" else DOCS_DO_RITO.get(d.get("tipo_documentacao") or d.get("doc_type"))
        if tipo and d.get("created_at"):
            saida[d["project_id"]]["docs"].append({"tipo": tipo, "sprint": d.get("sprint_number"), "quando": _dt(d["created_at"])})
    return saida


def resumo(dados: dict, agora: datetime) -> dict:
    """Números do projeto. A conta de prazo olha os últimos 30 dias e deixa a daily de fora."""
    exigidos = [r for r in dados["ritos"] if not r["cancelado"] and r["tipo"] != "daily"
                and agora - timedelta(days=30) <= _dt(r["fim"]) <= agora - PRAZO
                and _dt(r["created_at"]) <= _dt(r["fim"]) + PRAZO]  # já vencida ao ser lida: ninguém pôde registrar a tempo
    abertos = [r for r in dados["ritos"] if not r["cancelado"] and status_do_rito(r, dados["docs"], agora) in ("pendente", "atrasado")]
    sprint, itens = itens_da_sprint(dados["ritos"], dados["docs"], dados["sprints"], {r["sprint_number"]: r for r in dados["relatorios"]}, agora)
    mais_antigo = min((_dt(r["fim"]) for r in abertos), default=None)
    return {
        "sprint": sprint, "itens": itens, "sem_registro": len(abertos),
        "no_prazo_pct": round(100 * sum(_no_prazo(r, dados["docs"]) for r in exigidos) / len(exigidos)) if exigidos else None,
        "tres_semanas": bool(mais_antigo and agora - mais_antigo > SEM_REGISTRO_CRITICO),
    }


def para_tela(rito: dict, docs: list[dict], agora: datetime, nomes: dict[str, str]) -> dict:
    return {
        **{k: rito.get(k) for k in ("id", "titulo", "tipo", "dia_inteiro", "online", "situacao", "registro", "registrado_em")},
        "tipo_nome": NOMES[rito["tipo"]], "inicio": rito["inicio"], "fim": rito["fim"], "recorrente": bool(rito.get("serie")),
        "status": status_do_rito(rito, docs, agora), "sem_transcricao": bool(rito.get("sem_transcricao")),
        "registrado_por_nome": nomes.get(rito.get("registrado_por")),
    }
