"""Projetos, troféus e medalhas do Meu perfil.

As conquistas não são gravadas: saem do que o sistema já registra, então corrigir o dado corrige a conquista.
O banco guarda só os avisos que a pessoa já viu (v39), para cada um aparecer uma única vez.
Projetos do PTA não contam. Os nomes e os desenhos ficam no frontend (components/conquistas).
"""
from __future__ import annotations

from datetime import datetime, timezone

from services.acesso import OBSERVADORES
from services.performance import _arquetipos_dos_projetos, _calcular_janela
from services.pontuacao import (
    _coluna_ausente, _resolver_quem_completou, atualizar_entrega_das_sprints, ultima_sprint_por_projeto,
)
from services.produto.dados import MARCAS_TABELA_AUSENTE
from services.regua_performance import REGUA_PADRAO, mesma_regua_da_mais_recente
from services.supabase_paginacao import ler_tudo

COLUNAS_V38 = ("tech_lead", "builder_experiente")
TABELA_VISTAS, COLUNA_INICIO = "conquistas_vistas", "conquistas_iniciadas_em"  # v39
NIVEIS_ENTREGAS = (1, 3, 5)
NIVEIS_TASK_LIMPA = (10, 30, 50, 100)
NIVEIS_TOP = (1, 3, 10)
SPRINTS_POR_PERIODO = 2  # o top performer é anunciado a cada duas sprints fechadas (metodologia, seção 1)
MINIMO_NO_SQUAD = 2  # sozinho no squad não há disputa
LOTE = 100  # ids por consulta: mais que isso estoura o tamanho da URL do PostgREST

_INICIO = datetime.min.replace(tzinfo=timezone.utc)
_FIM = datetime.max.replace(tzinfo=timezone.utc)


def _ts(valor, vazio: datetime) -> datetime:
    if not valor:
        return vazio
    d = datetime.fromisoformat(str(valor).replace("Z", "+00:00"))
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def _email(valor) -> str:
    return (valor or "").strip().lower()


def _em_lotes(ids, consulta) -> list[dict]:
    """`consulta(lote)` monta a query de um pedaço dos ids, com ordem fixa."""
    ids = sorted(ids)
    return [l for i in range(0, len(ids), LOTE) for l in ler_tudo(lambda parte=ids[i:i + LOTE]: consulta(parte))]


def _opcional(tabela: str, ler) -> list[dict]:
    """Lista vazia quando a tabela ainda não existe neste banco (migração pendente)."""
    try:
        return ler()
    except Exception as exc:  # noqa: BLE001
        if tabela in str(exc) and any(m in str(exc) for m in MARCAS_TABELA_AUSENTE):
            return []
        raise


# ------------------------------------------------------------------ área do projeto

def area(subarea: str | None) -> str | None:
    """'produto' (Discovery) ou 'tech'. PTA é processo seletivo e fica de fora."""
    if subarea == "pta":
        return None
    return "produto" if subarea in ("dev", "produto") else "tech"


def areas_vividas(subarea_atual: str | None, mudancas: list[dict], entrada, saida) -> set[str]:
    """Áreas em que o projeto esteve enquanto a pessoa estava nele. Um projeto que passou de
    Produto para Tech conta como os dois para quem viveu a passagem."""
    ordenadas = sorted(mudancas, key=lambda m: _ts(m.get("created_at"), _INICIO))
    trechos, inicio = [], _INICIO
    for m in ordenadas:
        quando = _ts(m.get("created_at"), _INICIO)
        trechos.append((inicio, quando, m["origem"]))
        inicio = quando
    trechos.append((inicio, _FIM, subarea_atual))
    de, ate = _ts(entrada, _INICIO), _ts(saida, _FIM)
    return {a for ini, fim, sub in trechos if de < fim and ate > ini and (a := area(sub))}


# ------------------------------------------------------------------ leituras

def _vinculos_como_operacional(client, email: str) -> list[dict]:
    """Inclui quem já saiu do projeto."""
    padrao = email.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    campos = "id, project_id, email, papel, ativo, data_entrada, data_saida"

    def ler(colunas: str) -> list[dict]:
        return ler_tudo(lambda: client.table("operacionais").select(colunas).ilike("email", padrao).order("id"))

    try:
        return ler(f"{campos}, {', '.join(COLUNAS_V38)}")
    except Exception as exc:  # noqa: BLE001
        if not _coluna_ausente(exc, COLUNAS_V38):
            raise
        return ler(campos)


def _foi_head(client, pessoa: dict, cargo: str | None) -> bool:
    if cargo == "lider":
        return True
    # Quem já foi líder continua com a medalha: a troca de cargo fica na auditoria.
    trocas = (
        client.table("audit_log").select("id").eq("rota", f"/pessoas/{pessoa['id']}/cargo")
        .eq("acao", "cargo -> lider").limit(1).execute().data
    )
    return bool(trocas)


def contar_tasks_limpas(client, operacional_ids: set[str]) -> int:
    """Tasks que a pessoa concluiu sem travar por tempo e sem voltar para correção."""
    if not operacional_ids:
        return 0
    concluidas_por_ela = _em_lotes(operacional_ids, lambda ids: (
        client.table("task_transicoes").select("id, task_id").in_("operacional_id", ids)
        .eq("campo", "coluna_kanban").eq("para", "concluida").order("id")))
    # Tasks antigas não têm quem concluiu na transição: vale o responsável atual.
    do_dono = _em_lotes(operacional_ids, lambda ids: (
        client.table("tasks").select("id").in_("operacional_id", ids).eq("coluna_kanban", "concluida").order("id")))
    candidatas = {t["task_id"] for t in concluidas_por_ela} | {t["id"] for t in do_dono}
    if not candidatas:
        return 0
    tasks = _em_lotes(candidatas, lambda ids: (
        client.table("tasks").select("id, operacional_id").in_("id", ids).eq("coluna_kanban", "concluida").order("id")))
    quem: dict[str, str] = {}
    ids_tasks = sorted(t["id"] for t in tasks)
    for i in range(0, len(ids_tasks), LOTE):
        quem |= _resolver_quem_completou(client, ids_tasks[i:i + LOTE])
    minhas = {t["id"] for t in tasks if (quem.get(t["id"]) or t.get("operacional_id")) in operacional_ids}
    if not minhas:
        return 0
    # Só conta contra a pessoa o que aconteceu com ela: a task pode ter travado com outro dono.
    travadas = _em_lotes(minhas, lambda ids: (
        client.table("task_travamentos").select("id, task_id, operacional_id").in_("task_id", ids)
        .eq("dispensado", False).order("id")))
    corrigidas = _em_lotes(minhas, lambda ids: (
        client.table("task_reaberturas").select("id, task_id, operacional_id").in_("task_id", ids).order("id")))
    sujas = {l["task_id"] for l in travadas + corrigidas if l.get("operacional_id") in operacional_ids}
    return len(minhas - sujas)


def contar_top_performance(client, projeto_ids: set[str], email: str) -> int:
    """Quantos períodos de duas sprints fechadas a pessoa terminou com a maior nota do squad.
    É a mesma conta da tela de Performance (visão A). Só a quantidade sai daqui, nunca a nota."""
    if not projeto_ids:
        return 0

    def ler(campos: str) -> list[dict]:
        return _em_lotes(projeto_ids, lambda ids: (
            client.table("pontuacao_operacional_sprint").select(campos).in_("projeto_id", ids).order("id")))

    # Como na Performance: a última sprint fechada ainda acompanha as tasks até a seguinte fechar.
    fechadas_hoje = ler("id, sprint_id, projeto_id, finalizado_em")
    if not fechadas_hoje:
        return 0
    atualizar_entrega_das_sprints(client, ultima_sprint_por_projeto(fechadas_hoje))
    linhas = ler("*")
    pesos = {r["arquetipo"]: r for r in client.table("pesos_arquetipo").select("*").execute().data or []}
    if not pesos:
        return 0
    numeros = {s["id"]: s["numero"] for s in _em_lotes({l["sprint_id"] for l in linhas}, lambda ids: (
        client.table("sprints").select("id, numero").in_("id", ids).order("id")))}
    donos = {o["id"]: _email(o.get("email")) or o["id"] for o in _em_lotes(projeto_ids, lambda ids: (
        client.table("operacionais").select("id, email").in_("project_id", ids).order("id")))}
    arquetipos = _arquetipos_dos_projetos(client, sorted(projeto_ids))

    vezes = 0
    for projeto_id in projeto_ids:
        do_projeto = [l for l in linhas if l["projeto_id"] == projeto_id and l["sprint_id"] in numeros]
        fechadas = sorted({l["sprint_id"] for l in do_projeto}, key=lambda s: numeros[s])
        for i in range(0, len(fechadas) - SPRINTS_POR_PERIODO + 1, SPRINTS_POR_PERIODO):
            periodo = set(fechadas[i:i + SPRINTS_POR_PERIODO])
            por_pessoa: dict[str, list[dict]] = {}
            for l in do_projeto:
                if l["sprint_id"] in periodo and l["operacional_id"] in donos:
                    por_pessoa.setdefault(donos[l["operacional_id"]], []).append(l)
            notas = {}
            for quem, dela in por_pessoa.items():
                recentes = mesma_regua_da_mais_recente(sorted(dela, key=lambda l: numeros[l["sprint_id"]], reverse=True))
                nota = _calcular_janela(client, recentes, SPRINTS_POR_PERIODO, pesos, arquetipos, regua=REGUA_PADRAO)["score_final"]
                if nota is not None:
                    notas[quem] = nota
            if len(notas) >= MINIMO_NO_SQUAD and notas.get(email) == max(notas.values()):
                vezes += 1
    return vezes


# ------------------------------------------------------------------ resultado

def _peca(peca_id: str, total: int, niveis: tuple[int, ...] = (1,)) -> dict:
    """`nivel` é o maior alcançado (None = ainda não ganhou); `proximo`, o que falta alcançar."""
    alcancados = [n for n in niveis if total >= n]
    return {
        "id": peca_id, "total": total, "niveis": list(niveis),
        "nivel": alcancados[-1] if alcancados else None,
        "proximo": next((n for n in niveis if total < n), None),
    }


def montar(client, pessoa: dict) -> dict:
    conta = client.table("pessoa").select("email, cargo").eq("id", pessoa["id"]).limit(1).execute().data or []
    cargo = conta[0]["cargo"] if conta else pessoa["cargo"]  # o do banco: o da sessão dura até 8 horas
    email = _email(conta[0]["email"] if conta else pessoa["email"])

    operacional = [o for o in _vinculos_como_operacional(client, email) if _email(o.get("email")) == email]
    gerencia = _opcional("projeto_gerentes", lambda: (
        client.table("projeto_gerentes").select("project_id, criado_em").eq("pessoa_id", pessoa["id"]).execute().data or []))
    ids = {v["project_id"] for v in operacional + gerencia}
    projetos = {p["id"]: p for p in _em_lotes(ids, lambda parte: (
        client.table("projects").select("id, name, subarea, is_delivered, created_at").in_("id", parte).order("id")))
        if area(p.get("subarea")) and not (cargo in OBSERVADORES and p.get("subarea") == "pta")}
    mudancas: dict[str, list[dict]] = {}
    for m in _opcional("projeto_encaminhamentos", lambda: _em_lotes(projetos, lambda parte: (
            client.table("projeto_encaminhamentos").select("id, project_id, origem, destino, created_at")
            .in_("project_id", parte).order("id")))):
        mudancas.setdefault(m["project_id"], []).append(m)

    operacional = [o for o in operacional if o["project_id"] in projetos]
    gerencia = [g for g in gerencia if g["project_id"] in projetos]

    def areas(vinculos: list[dict], entrada: str, saida: str | None = None) -> set[str]:
        return {a for v in vinculos for a in areas_vividas(
            projetos[v["project_id"]].get("subarea"), mudancas.get(v["project_id"], []),
            v.get(entrada), v.get(saida) if saida else None)}

    areas_operacional = areas(operacional, "data_entrada", "data_saida")
    areas_gerente = areas(gerencia, "criado_em")

    gerenciados = {g["project_id"] for g in gerencia}
    por_projeto: dict[str, list[dict]] = {}
    for o in operacional:
        por_projeto.setdefault(o["project_id"], []).append(o)
    lista = []
    for pid, p in projetos.items():
        vinculos = por_projeto.get(pid, [])
        papeis = (["Gerente"] if pid in gerenciados else []) + list(dict.fromkeys(
            (o.get("papel") or "").strip() or "Operacional" for o in vinculos))
        lista.append({
            "id": pid, "nome": p["name"], "area": area(p.get("subarea")), "papeis": papeis,
            "finalizado": bool(p.get("is_delivered")),
            "saiu": pid not in gerenciados and not any(o.get("ativo", True) for o in vinculos),
        })
    # Em andamento primeiro; dentro de cada grupo, por nome.
    lista.sort(key=lambda p: (p["finalizado"], p["nome"].lower()))

    finalizados = sum(p["finalizado"] for p in lista)
    ids_operacional = {o["id"] for o in operacional}
    return {
        "projetos": lista,
        "conquistas": [
            # Quem saiu não está mais no projeto em andamento, mas ganha o troféu quando ele termina.
            _peca("projeto-em-andamento", sum(not p["finalizado"] and not p["saiu"] for p in lista)),
            _peca("projeto-finalizado", finalizados),
            _peca("entregas", finalizados, NIVEIS_ENTREGAS),
            _peca("task-limpa", contar_tasks_limpas(client, ids_operacional), NIVEIS_TASK_LIMPA),
            _peca("top-performance", contar_top_performance(client, set(por_projeto), email), NIVEIS_TOP),
            _peca("gerente", int(bool(gerencia))),
            _peca("head", int(_foi_head(client, pessoa, cargo))),
            _peca("tech-lead", int(any(o.get("tech_lead") for o in operacional))),
            _peca("builder", int(any(o.get("builder_experiente") for o in operacional))),
            _peca("tech-discovery", int("tech" in areas_operacional and "produto" in areas_operacional | areas_gerente)),
            _peca("gerente-tech-produto", int({"tech", "produto"} <= areas_gerente)),
        ],
    }


# ------------------------------------------------------------------ avisos

def ganhas(perfil: dict) -> list[dict]:
    """Cada conquista que merece um aviso: uma por projeto, uma por nível ou uma só, conforme a peça.
    A `chave` identifica o aviso no banco; mudar o formato faria os antigos aparecerem de novo."""
    por_projeto = {
        "projeto-em-andamento": [p for p in perfil["projetos"] if not p["finalizado"] and not p["saiu"]],
        "projeto-finalizado": [p for p in perfil["projetos"] if p["finalizado"]],
    }
    lista = []
    for c in perfil["conquistas"]:
        if c["id"] in por_projeto:
            lista += [{"chave": f"{c['id']}:{p['id']}", "id": c["id"], "nivel": 1, "projeto": p["nome"]}
                      for p in por_projeto[c["id"]]]
            continue
        lista += [{"chave": f"{c['id']}-{n}" if len(c["niveis"]) > 1 else c["id"], "id": c["id"], "nivel": n, "projeto": None}
                  for n in c["niveis"] if c["total"] >= n]
    return lista


def avisos_iniciados(client, pessoa_id: str) -> bool | None:
    """Falso para quem tem conta de antes da v39 e ainda não voltou; None sem a migração."""
    try:
        linhas = client.table("pessoa").select(f"id, {COLUNA_INICIO}").eq("id", pessoa_id).limit(1).execute().data or []
    except Exception as exc:  # noqa: BLE001
        if _coluna_ausente(exc, (COLUNA_INICIO,)):
            return None
        raise
    return bool(linhas[0].get(COLUNA_INICIO)) if linhas else None


def marcar_vistas(client, pessoa_id: str, chaves: list[str]) -> None:
    if chaves:
        client.table(TABELA_VISTAS).upsert(
            [{"pessoa_id": pessoa_id, "chave": c} for c in dict.fromkeys(chaves)],
            on_conflict="pessoa_id,chave", ignore_duplicates=True).execute()


def iniciar_avisos(client, pessoa_id: str, perfil: dict) -> None:
    """O que a pessoa ganhou antes dos avisos existirem conta como visto. A data vai por último:
    se algo falhar no meio, o próximo acesso repete."""
    marcar_vistas(client, pessoa_id, [g["chave"] for g in ganhas(perfil)])
    client.table("pessoa").update({COLUNA_INICIO: datetime.now(timezone.utc).isoformat()}).eq("id", pessoa_id).execute()


def novas(client, pessoa_id: str, perfil: dict) -> list[dict]:
    vistas = {l["chave"] for l in ler_tudo(lambda: (
        client.table(TABELA_VISTAS).select("chave").eq("pessoa_id", pessoa_id).order("chave")))}
    return [g for g in ganhas(perfil) if g["chave"] not in vistas]
