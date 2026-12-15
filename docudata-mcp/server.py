"""Servidor MCP do DocuData: consulta o banco de produção, só leitura.

Roda local (stdio) com as credenciais de docudata-backend/.env. Reaproveita
as mesmas funções de cálculo do backend (Painel, Performance, Métricas,
Acompanhamento), então os números batem com o que aparece na tela.

Toda escrita é bloqueada no cliente (insert/update/upsert/delete/rpc/storage),
e colunas com segredo (senha, token, chave de API) nunca saem. A única leitura
de storage é a das fotos de perfil (listar e baixar), na ferramenta `foto`.
"""
import os
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

BACKEND = Path(__file__).resolve().parent.parent / "docudata-backend"
sys.path.insert(0, str(BACKEND))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(BACKEND / ".env")

import logging  # noqa: E402

import httpx  # noqa: E402

logging.getLogger("httpx").setLevel(logging.WARNING)
from mcp.server.mcpserver import Image, MCPServer  # noqa: E402
from mcp.types import ToolAnnotations  # noqa: E402

import services.supabase_client as supabase_client  # noqa: E402

# --- cliente só leitura -------------------------------------------------------

_ESCRITAS = ("insert", "update", "upsert", "delete")


class _TabelaSoLeitura:
    def __init__(self, builder):
        self._b = builder

    def __getattr__(self, nome):
        if nome in _ESCRITAS:
            raise PermissionError(f"MCP do DocuData é só leitura: {nome} bloqueado")
        return getattr(self._b, nome)


class ClienteSoLeitura:
    def __init__(self, client):
        self._c = client

    def table(self, nome):
        return _TabelaSoLeitura(self._c.table(nome))

    from_ = table

    def __getattr__(self, nome):
        raise PermissionError(f"MCP do DocuData é só leitura: {nome} bloqueado")


_original_get_client = supabase_client.get_client
_cliente: ClienteSoLeitura | None = None


def cliente() -> ClienteSoLeitura:
    global _cliente
    if _cliente is None:
        _cliente = ClienteSoLeitura(_original_get_client())
    return _cliente


# Os módulos do backend fazem `from services.supabase_client import get_client`:
# troca na origem e em cada módulo importado, para nada escapar do modo leitura.
supabase_client.get_client = cliente

import routers.metricas as r_metricas  # noqa: E402
import routers.painel as r_painel  # noqa: E402
import services.acompanhamento as s_acomp  # noqa: E402
import services.fotos_perfil as s_fotos  # noqa: E402
import services.performance as s_perf  # noqa: E402
import services.performance_historico as s_hist  # noqa: E402
from routers.avaliacoes import _montar_historico  # noqa: E402

import routers.performance  # noqa: E402,F401  (JANELAS)

for _m in list(sys.modules.values()):
    if getattr(_m, "get_client", None) is _original_get_client:
        _m.get_client = cliente

# --- utilidades ---------------------------------------------------------------

_SEGREDO = re.compile(r"(senha|password|secret|api_key|apikey|token_hash|state_hash|^token$|_token$)", re.I)
_TABELAS_BLOQUEADAS = {"github_connection_sessions", "app_settings"}
_UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.I)


def _limpo(linhas: list[dict]) -> list[dict]:
    return [{k: v for k, v in r.items() if not _SEGREDO.search(k)} for r in linhas]


def _ler_tudo(montar, passo: int = 1000) -> list[dict]:
    out, ini = [], 0
    while True:
        rows = montar().range(ini, ini + passo - 1).execute().data or []
        out += rows
        if len(rows) < passo:
            return out
        ini += passo


def _em_lotes(tabela: str, colunas: str, campo: str, ids, lote: int = 100) -> list[dict]:
    ids = sorted({i for i in ids if i})
    out: list[dict] = []
    for i in range(0, len(ids), lote):
        parte = ids[i:i + lote]
        out += _ler_tudo(lambda: cliente().table(tabela).select(colunas).in_(campo, parte).order("id"))
    return out


def _projeto(projeto: str) -> dict:
    """Aceita id ou parte do nome do projeto."""
    c = cliente()
    if _UUID.match(projeto.strip()):
        rows = c.table("projects").select("*").eq("id", projeto.strip()).execute().data
    else:
        rows = c.table("projects").select("*").ilike("name", f"%{projeto.strip()}%").execute().data
    if not rows:
        raise ValueError(f"Nenhum projeto encontrado para '{projeto}'.")
    if len(rows) > 1:
        exato = [r for r in rows if r["name"].lower() == projeto.strip().lower()]
        if len(exato) == 1:
            return _limpo(exato)[0]
        raise ValueError("Mais de um projeto bate: " + ", ".join(f"{r['name']} ({r['id']})" for r in rows))
    return _limpo(rows)[0]


def _ts(v) -> datetime | None:
    if not v:
        return None
    dt = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _horas(seg: float | None) -> float | None:
    return None if seg is None else round(seg / 3600, 1)


def _gerentes_por_projeto() -> dict[str, list[str]]:
    try:
        vinc = _ler_tudo(lambda: cliente().table("projeto_gerentes").select("project_id, pessoa_id").order("id"))
    except Exception:
        return {}
    nomes = {p["id"]: p["nome"] for p in _em_lotes("pessoa", "id, nome", "id", [v["pessoa_id"] for v in vinc])}
    out: dict[str, list[str]] = defaultdict(list)
    for v in vinc:
        out[v["project_id"]].append(nomes.get(v["pessoa_id"], v["pessoa_id"]))
    return out


LEITURA = ToolAnnotations(readOnlyHint=True, openWorldHint=False)

mcp = MCPServer(
    "docudata",
    instructions=(
        "Banco de produção do DocuData (CITi), só leitura. Projetos aceitam nome ou id. "
        "Comece por `projetos` para ver o que existe; `resumo_projeto` traz Painel, escopo, SPI e saúde. "
        "O que os squads registraram (dailies com o que cada operacional fez, planning, review, atas, uploads) "
        "sai em `documentacao`, por projeto e sprint. "
        "Para qualquer coisa que as outras ferramentas não cobrem, use `tabelas` e depois `consultar`. "
        "Documentos gerados não guardam quem os criou: o 'gerente' de um documento é o gerente vinculado ao projeto."
    ),
)

# --- ferramentas ----------------------------------------------------------------


@mcp.tool(annotations=LEITURA)
def projetos(subarea: str | None = None) -> list[dict]:
    """Lista os projetos: id, nome, cliente, subárea, datas, modo de trabalho, gerentes e se já foi entregue.
    subarea: 'dados' (Tech), 'dev' (Produto) ou 'pta' (opcional)."""
    q = cliente().table("projects").select("*").order("name")
    if subarea:
        q = q.eq("subarea", subarea)
    gerentes = _gerentes_por_projeto()
    campos = ("id", "name", "client", "subarea", "squad", "data_inicio", "data_fim_contratada", "modo_trabalho",
              "modo_avaliacao", "arquetipo", "is_delivered", "created_at")
    return [{**{k: p.get(k) for k in campos}, "gerentes": gerentes.get(p["id"], [])} for p in q.execute().data or []]


@mcp.tool(annotations=LEITURA)
def resumo_projeto(projeto: str) -> dict:
    """Andamento do projeto, igual ao Painel e ao Acompanhamento: prazo consumido x escopo concluído, desvio,
    funcionalidades travadas, WIP/throughput/cycle time das funcionalidades, tempo por fase, SPI por sprint,
    contagem de funcionalidades e tasks por status, e a saúde do projeto."""
    p = _projeto(projeto)
    pid = p["id"]
    funcs = _ler_tudo(lambda: cliente().table("funcionalidades").select("id, status, aprovada_em").eq("project_id", pid).order("id"))
    tasks = _ler_tudo(lambda: cliente().table("tasks").select("id, coluna_kanban, pontos, extra").eq("project_id", pid).order("id"))
    sprints = cliente().table("sprints").select("id, numero, iniciada, avaliacao_completa_em, data_inicio, data_fim").eq("project_id", pid).order("numero").execute().data or []
    out: dict[str, Any] = {
        "projeto": {k: p.get(k) for k in ("id", "name", "client", "subarea", "data_inicio", "data_fim_contratada", "modo_trabalho")},
        "gerentes": _gerentes_por_projeto().get(pid, []),
        "funcionalidades": {
            "total": len(funcs),
            "por_status": dict(Counter(f["status"] for f in funcs)),
            "concluidas_e_aprovadas": sum(1 for f in funcs if f["status"] == "concluida" and f.get("aprovada_em")),
        },
        "tasks": {
            "total": len(tasks),
            "por_coluna": dict(Counter(t["coluna_kanban"] for t in tasks)),
            "pontos_total": sum(t["pontos"] or 0 for t in tasks),
            "pontos_concluidos": sum(t["pontos"] or 0 for t in tasks if t["coluna_kanban"] == "concluida"),
            "extras": sum(1 for t in tasks if t.get("extra")),
        },
        "sprints": sprints,
    }
    for nome, fn in (("painel", lambda: r_painel.get_painel(pid)),
                     ("spi_por_sprint", lambda: r_metricas.get_spi(pid)),
                     ("acompanhamento", lambda: s_acomp.montar_detalhe(cliente(), pid))):
        try:
            out[nome] = fn()
        except Exception as e:  # um bloco quebrado não derruba o resumo
            out[nome] = {"erro": f"{type(e).__name__}: {e}"}
    return out


@mcp.tool(annotations=LEITURA)
def funcionalidades(projeto: str, status: str | None = None) -> list[dict]:
    """Funcionalidades (features) do projeto com status, aprovação, tasks (total/concluídas/pontos),
    quando começou e terminou, e quanto tempo ficou em cada status (horas, pelo histórico de transições).
    status: nao_iniciada | em_andamento | em_ajuste | concluida (opcional)."""
    p = _projeto(projeto)
    q = cliente().table("funcionalidades").select("*").eq("project_id", p["id"]).order("id_funcional")
    if status:
        q = q.eq("status", status)
    funcs = q.execute().data or []
    ids = [f["id"] for f in funcs]
    tasks = _em_lotes("tasks", "id, funcionalidade_id, coluna_kanban, pontos, extra", "funcionalidade_id", ids)
    trans = _em_lotes("transicoes_status", "id, funcionalidade_id, campo, de, para, timestamp, autor, motivo, duracao_fase_anterior_segundos",
                      "funcionalidade_id", ids)
    por_func_t: dict[str, list] = defaultdict(list)
    for t in tasks:
        por_func_t[t["funcionalidade_id"]].append(t)
    por_func_tr: dict[str, list] = defaultdict(list)
    for t in sorted(trans, key=lambda t: t["timestamp"] or ""):
        por_func_tr[t["funcionalidade_id"]].append(t)
    out = []
    for f in funcs:
        ts = por_func_t[f["id"]]
        trs = [t for t in por_func_tr[f["id"]] if t["campo"] == "status"]
        tempo: dict[str, float] = defaultdict(float)
        for t in trs:
            if t.get("de") and t.get("duracao_fase_anterior_segundos"):
                tempo[t["de"]] += t["duracao_fase_anterior_segundos"]
        if trs and f["status"] != "concluida":
            tempo[f["status"]] += (datetime.now(timezone.utc) - _ts(trs[-1]["timestamp"])).total_seconds()
        inicio = next((t["timestamp"] for t in trs if t["para"] == "em_andamento"), None)
        fim = next((t["timestamp"] for t in reversed(trs) if t["para"] == "concluida"), None)
        out.append({
            "id": f["id"], "id_funcional": f.get("id_funcional"), "titulo": f["titulo"], "status": f["status"],
            "prioridade": f.get("prioridade"), "sprint_alvo": f.get("sprint_alvo"),
            "aprovada_em": f.get("aprovada_em"),
            "tasks": len([t for t in ts if not t.get("extra")]),
            "tasks_concluidas": len([t for t in ts if not t.get("extra") and t["coluna_kanban"] == "concluida"]),
            "pontos": sum(t["pontos"] or 0 for t in ts),
            "criada_em": f.get("created_at"), "inicio": inicio, "concluida_em": fim,
            "horas_por_status": {k: _horas(v) for k, v in tempo.items()},
            "cycle_time_horas": _horas((_ts(fim) - _ts(inicio)).total_seconds()) if inicio and fim else None,
        })
    return out


@mcp.tool(annotations=LEITURA)
def tasks(projeto: str | None = None, pessoa: str | None = None, sprint: int | None = None,
          coluna: str | None = None, desde: str | None = None, ate: str | None = None,
          detalhar: bool = True, limite: int = 300) -> dict:
    """Tasks com totais. Filtros: projeto (nome/id), pessoa (parte do nome do operacional), sprint (número,
    exige projeto), coluna (planejado | em_andamento | pendente_aprovacao | concluida), desde/ate (AAAA-MM-DD,
    filtram pela data de conclusão quando coluna=concluida, senão pela criação).
    Devolve totais por coluna e por pessoa, e (se detalhar) cada task com responsável, pontos, sprint,
    quando entrou em andamento, quando concluiu e o tempo de ciclo em horas."""
    c = cliente()
    q = lambda: c.table("tasks").select("*")  # noqa: E731
    filtros: list = []
    projeto_row = _projeto(projeto) if projeto else None
    if projeto_row:
        filtros.append(("eq", "project_id", projeto_row["id"]))
    if sprint is not None:
        if not projeto_row:
            raise ValueError("Para filtrar por sprint, informe o projeto.")
        s = c.table("sprints").select("id").eq("project_id", projeto_row["id"]).eq("numero", sprint).execute().data
        if not s:
            raise ValueError(f"Sprint {sprint} não existe nesse projeto.")
        filtros.append(("eq", "sprint_id", s[0]["id"]))
    if coluna:
        filtros.append(("eq", "coluna_kanban", coluna))
    ops_filtro = None
    if pessoa:
        oq = c.table("operacionais").select("id").ilike("nome", f"%{pessoa}%")
        if projeto_row:
            oq = oq.eq("project_id", projeto_row["id"])
        ops_filtro = [o["id"] for o in oq.execute().data or []]
        if not ops_filtro:
            raise ValueError(f"Nenhuma pessoa encontrada para '{pessoa}'.")
        filtros.append(("in_", "operacional_id", ops_filtro))

    def montar():
        b = q()
        for op, campo, valor in filtros:
            b = getattr(b, op)(campo, valor)
        return b.order("id")

    rows = _limpo(_ler_tudo(montar))
    trans = _em_lotes("task_transicoes", "task_id, campo, para, timestamp", "task_id", [t["id"] for t in rows])
    entrou: dict[str, str] = {}
    concluiu: dict[str, str] = {}
    for t in sorted(trans, key=lambda t: t["timestamp"] or ""):
        if t["campo"] != "coluna_kanban":
            continue
        if t["para"] == "em_andamento" and t["task_id"] not in entrou:
            entrou[t["task_id"]] = t["timestamp"]
        if t["para"] == "concluida":
            concluiu[t["task_id"]] = t["timestamp"]

    def data_ref(t):
        return (concluiu.get(t["id"]) if coluna == "concluida" else t.get("created_at")) or ""

    if desde:
        rows = [t for t in rows if data_ref(t)[:10] >= desde]
    if ate:
        rows = [t for t in rows if data_ref(t) and data_ref(t)[:10] <= ate]

    ops = {o["id"]: o for o in _em_lotes("operacionais", "id, nome, project_id", "id", [t.get("operacional_id") for t in rows])}
    sps = {s["id"]: s for s in _em_lotes("sprints", "id, numero", "id", [t.get("sprint_id") for t in rows])}
    projs = {p["id"]: p["name"] for p in _em_lotes("projects", "id, name", "id", [t["project_id"] for t in rows])}

    por_pessoa: dict[str, dict] = defaultdict(lambda: {"tasks": 0, "concluidas": 0, "pontos_concluidos": 0})
    for t in rows:
        nome = ops.get(t.get("operacional_id"), {}).get("nome", "sem responsável")
        por_pessoa[nome]["tasks"] += 1
        if t["coluna_kanban"] == "concluida":
            por_pessoa[nome]["concluidas"] += 1
            por_pessoa[nome]["pontos_concluidos"] += t["pontos"] or 0

    out: dict[str, Any] = {
        "total": len(rows),
        "pontos": sum(t["pontos"] or 0 for t in rows),
        "por_coluna": dict(Counter(t["coluna_kanban"] for t in rows)),
        "por_pessoa": dict(por_pessoa),
    }
    if detalhar:
        itens = []
        for t in rows[:limite]:
            ini, fim = entrou.get(t["id"]), concluiu.get(t["id"])
            itens.append({
                "id": t["id"], "titulo": t["titulo"], "projeto": projs.get(t["project_id"]),
                "sprint": sps.get(t.get("sprint_id"), {}).get("numero"),
                "pessoa": ops.get(t.get("operacional_id"), {}).get("nome"),
                "coluna": t["coluna_kanban"], "pontos": t["pontos"], "extra": t.get("extra"),
                "funcionalidade_id": t.get("funcionalidade_id"), "criada_em": t.get("created_at"),
                "entrou_em_andamento": ini, "concluida_em": fim,
                "cycle_time_horas": _horas((_ts(fim) - _ts(ini)).total_seconds()) if ini and fim else None,
                "reaberturas": t.get("contador_reaberturas"), "bloqueado": t.get("bloqueado"),
            })
        out["tasks"] = itens
        if len(rows) > limite:
            out["aviso"] = f"Mostrando {limite} de {len(rows)} tasks; aumente `limite` ou filtre mais."
    return out


@mcp.tool(annotations=LEITURA)
def metricas(projeto: str) -> dict:
    """Métricas do projeto, as mesmas da aba Métricas: SPI por sprint, throughput semanal, cycle time das tasks
    (p50/p85) e performance por operacional (pontos atribuídos x realizados, tasks concluídas)."""
    pid = _projeto(projeto)["id"]
    out: dict[str, Any] = {}
    for nome, fn in (("spi", lambda: r_metricas.get_spi(pid)),
                     ("throughput", lambda: r_metricas.get_throughput(pid)),
                     ("cycle_time_stats", lambda: r_metricas.get_cycle_time_stats(pid)),
                     ("performance_operacional", lambda: r_metricas.get_performance_operacional(pid))):
        try:
            out[nome] = fn()
        except Exception as e:
            out[nome] = {"erro": f"{type(e).__name__}: {e}"}
    return out


@mcp.tool(annotations=LEITURA)
def avaliacoes_gerente(projeto: str | None = None, sprint: int | None = None, pessoa: str | None = None) -> list[dict]:
    """Avaliações que os gerentes deram aos operacionais (respostas 1 a 7, de 0 a 5), com projeto, sprint,
    avaliado, avaliador, data e edições. Filtros opcionais: projeto, sprint (número, exige projeto) e
    pessoa (parte do nome do avaliado)."""
    c = cliente()
    q = c.table("avaliacoes_gerente").select("*")
    if projeto:
        pid = _projeto(projeto)["id"]
        sq = c.table("sprints").select("id").eq("project_id", pid)
        if sprint is not None:
            sq = sq.eq("numero", sprint)
        ids = [s["id"] for s in sq.execute().data or []]
        if not ids:
            return []
        q = q.in_("sprint_id", ids)
    elif sprint is not None:
        raise ValueError("Para filtrar por sprint, informe o projeto.")
    itens = _montar_historico(c, q.execute().data or [])
    if pessoa:
        itens = [i for i in itens if pessoa.lower() in (i["operacional_nome"] or "").lower()]
    return itens


@mcp.tool(annotations=LEITURA)
def performance(escopo: str = "citi", projeto: str | None = None, regua: str = "A") -> list[dict]:
    """Ranking de performance, igual à tela Performance: por projeto e por janela (sprint, quinzenal, mensal),
    a nota final de cada pessoa, as notas de cada métrica e a explicação da conta.
    escopo: 'citi' ou 'pta'. projeto (opcional) filtra um projeto.
    regua: 'A' (gerente, entrega e qualidade; padrão) ou 'B' (só entrega e retrabalho), a mesma escolha da tela."""
    if regua not in ("A", "B"):
        raise ValueError("regua deve ser 'A' ou 'B'.")
    c = cliente()
    pesos = {r["arquetipo"]: r for r in c.table("pesos_arquetipo").select("*").execute().data or []}
    alvo = _projeto(projeto)["id"] if projeto else None
    out = []
    for pid, info in s_perf.listar_pessoas_ativas_por_projeto(c, escopo).items():
        if alvo and pid != alvo:
            continue
        janelas: dict[str, list] = {"sprint": [], "quinzenal": [], "mensal": []}
        for p in info["pessoas"]:
            for janela, dados in s_perf.calcular_ranking_pessoa(c, p, pesos, regua).items():
                if dados and dados.get("score_final") is not None:
                    janelas[janela].append({"nome": p["nome"], "email": p["email"],
                                            "operacional_ids": p["operacional_ids"], **dados})
        for j in janelas.values():
            j.sort(key=lambda r: r["score_final"], reverse=True)
        out.append({"projeto_id": pid, "projeto": info["projeto_nome"], **janelas})
    return sorted(out, key=lambda p: p["projeto"])


@mcp.tool(annotations=LEITURA)
def historico_pessoa(projeto: str, pessoa: str, janela: str = "sprint", regua: str = "A") -> Any:
    """Linha do tempo da nota de uma pessoa num projeto: cada evento (task concluída, travamento, reabertura,
    commit, bloqueio, avaliação, edição) com data e quanto pesou em cada métrica.
    janela: sprint | quinzenal | mensal. regua: 'A' ou 'B' (o que conta em cada visão)."""
    if regua not in ("A", "B"):
        raise ValueError("regua deve ser 'A' ou 'B'.")
    c = cliente()
    pid = _projeto(projeto)["id"]
    ops = c.table("operacionais").select("id, nome").eq("project_id", pid).ilike("nome", f"%{pessoa}%").execute().data or []
    if not ops:
        raise ValueError(f"Nenhuma pessoa '{pessoa}' nesse projeto.")
    return {"pessoas": [o["nome"] for o in ops],
            "historico": s_hist.listar_historico(c, [o["id"] for o in ops], s_perf.JANELAS[janela], regua=regua)}


@mcp.tool(annotations=LEITURA)
def acompanhamento(subarea: str = "dados", gerente: str | None = None) -> dict:
    """Visão de acompanhamento de todos os projetos da subárea (igual à tela Acompanhamento): saúde, prazo,
    escopo, SPI e alertas por projeto. subarea: dados (Tech) | dev (Produto) | pta. gerente: e-mail do gerente (opcional)."""
    return s_acomp.montar_acompanhamento(cliente(), subarea, gerente_email=gerente)


@mcp.tool(annotations=LEITURA)
def documentos(projeto: str | None = None, gerente: str | None = None, tipo: str | None = None,
               desde: str | None = None, incluir_ingestoes: bool = True, incluir_commits: bool = False,
               limite: int = 100) -> dict:
    """Documentações do DocuData, sem o conteúdo (use `documento` para ler): documentos gerados (status de
    sprint, retrospectiva, decisões, completo...) e arquivos/registros enviados (ingestões), com projeto,
    sprint, tipo, data e gerente(s) do projeto. Contagem por gerente incluída.
    Filtros: projeto, gerente (parte do nome), tipo (doc_type ou tipo_documentacao), desde (AAAA-MM-DD).
    Commits do GitHub (ingestões tipo 'commit') ficam fora por padrão (incluir_commits=True para ver).
    `limite` corta só a lista de itens (mais recentes primeiro); o total e a contagem por gerente são completos.
    Obs.: o banco não guarda quem gerou cada documento; o gerente é o vinculado ao projeto."""
    c = cliente()
    gerentes = _gerentes_por_projeto()
    projs = {p["id"]: p["name"] for p in _ler_tudo(lambda: c.table("projects").select("id, name").order("id"))}
    alvo = _projeto(projeto)["id"] if projeto else None
    if gerente:
        ids_g = {pid for pid, gs in gerentes.items() if any(gerente.lower() in g.lower() for g in gs)}
        if not ids_g:
            raise ValueError(f"Nenhum projeto com gerente '{gerente}'.")
    else:
        ids_g = None

    def ok(r):
        return ((not alvo or r["project_id"] == alvo) and (ids_g is None or r["project_id"] in ids_g)
                and (not desde or (r.get("created_at") or "")[:10] >= desde))

    docs = [r for r in _ler_tudo(lambda: c.table("generated_docs").select("id, project_id, doc_type, sprint_number, created_at").order("id"))
            if ok(r) and (not tipo or r["doc_type"] == tipo)]
    ings = []
    if incluir_ingestoes:
        ings = [r for r in _ler_tudo(lambda: c.table("ingestions").select("id, project_id, sprint_number, file_name, file_type, tipo_documentacao, created_at").order("id"))
                if ok(r) and (not tipo or r.get("tipo_documentacao") == tipo)
                and (incluir_commits or tipo == "commit" or r.get("tipo_documentacao") != "commit")]

    def enriquecer(r, origem):
        return {**r, "origem": origem, "projeto": projs.get(r["project_id"]), "gerentes": gerentes.get(r["project_id"], [])}

    itens = sorted([enriquecer(d, "gerado") for d in docs] + [enriquecer(i, "ingestao") for i in ings],
                   key=lambda r: r.get("created_at") or "", reverse=True)
    por_gerente: dict[str, Counter] = defaultdict(Counter)
    for i in itens:
        for g in i["gerentes"] or ["sem gerente vinculado"]:
            por_gerente[g][f"{i['origem']}:{i.get('doc_type') or i.get('tipo_documentacao') or 'outro'}"] += 1
    return {"total": len(itens), "por_gerente": {g: dict(cn) for g, cn in por_gerente.items()},
            "mostrando": min(limite, len(itens)), "itens": itens[:limite]}


@mcp.tool(annotations=LEITURA)
def documento(id: str) -> dict:
    """Conteúdo completo de uma documentação pelo id: markdown de um documento gerado, ou o conteúdo extraído
    (resumo, tarefas, decisões, problemas, contexto do cliente, próximos passos) de uma ingestão."""
    c = cliente()
    d = c.table("generated_docs").select("id, project_id, doc_type, sprint_number, content, created_at").eq("id", id).execute().data
    if d:
        return {"origem": "gerado", **d[0]}
    i = c.table("ingestions").select("*").eq("id", id).execute().data
    if i:
        return {"origem": "ingestao", **_limpo(i)[0]}
    raise ValueError("Documento não encontrado.")


@mcp.tool(annotations=LEITURA)
def documentacao(projeto: str, sprint: int | None = None, tipo: str | None = None,
                 incluir_gerados: bool = False) -> dict:
    """Conteúdo da documentação de um projeto, já lido, em ordem cronológica: dailies (o que cada operacional
    fez, o próximo passo e os impedimentos), planning (backlog, squad, riscos), review, atas, retro e arquivos
    enviados. Use para saber o que o squad fez no dia a dia, além dos números das tasks.
    sprint (opcional): número da sprint. tipo (opcional): daily | planning | review | retrospectiva | ata...
    incluir_gerados=True também traz o markdown dos documentos que a IA gerou a partir desses registros.
    Commits do GitHub e movimentações do Kanban ficam fora (estão em `tasks` e em `consultar`)."""
    c = cliente()
    p = _projeto(projeto)

    def montar(tabela, colunas):
        def q():
            b = c.table(tabela).select(colunas).eq("project_id", p["id"])
            if sprint is not None:
                b = b.eq("sprint_number", sprint)
            return b.order("id")
        return q

    registros = []
    for r in _ler_tudo(montar("ingestions", "id, sprint_number, file_name, tipo_documentacao, extracted_content, created_at")):
        t = r.get("tipo_documentacao")
        # Commits e movimentações do Kanban viram ingestão automática; são ruído
        # aqui e já saem em `tasks` e `consultar`.
        if t == "commit" or (r.get("file_name") or "").startswith("task_event:") or (tipo and t != tipo):
            continue
        conteudo = {k: v for k, v in (r.get("extracted_content") or {}).items() if v not in ("", [], {}, None)}
        # A daily guarda o texto do gerente em campos_daily; o resto é o mesmo texto repetido.
        if "campos_daily" in conteudo:
            conteudo = conteudo["campos_daily"]
        registros.append({"id": r["id"], "sprint": r["sprint_number"], "tipo": t, "arquivo": r.get("file_name"),
                          "criado_em": r.get("created_at"), "conteudo": conteudo})
    # Pela data de registro: a data digitada na daily às vezes vem com o ano errado.
    registros.sort(key=lambda r: r["criado_em"] or "")

    out = {"projeto": p["name"], "sprint": sprint, "total": len(registros), "registros": registros}
    if incluir_gerados:
        out["gerados"] = sorted(
            [d for d in _ler_tudo(montar("generated_docs", "id, sprint_number, doc_type, content, created_at"))
             if not tipo or d["doc_type"] == tipo],
            key=lambda d: d.get("created_at") or "",
        )
    return out


def _openapi() -> dict:
    url = os.environ["SUPABASE_URL"].rstrip("/") + "/rest/v1/"
    chave = os.environ["SUPABASE_SERVICE_KEY"]
    r = httpx.get(url, headers={"apikey": chave, "Authorization": f"Bearer {chave}"}, timeout=30)
    r.raise_for_status()
    return r.json()


@mcp.tool(annotations=LEITURA)
def tabelas(tabela: str | None = None) -> Any:
    """Sem argumento: lista as tabelas do banco. Com `tabela`: as colunas dela e seus tipos.
    Use antes de `consultar` para saber o que existe."""
    defs = _openapi().get("definitions", {})
    if tabela is None:
        return sorted(t for t in defs if t not in _TABELAS_BLOQUEADAS)
    if tabela not in defs or tabela in _TABELAS_BLOQUEADAS:
        raise ValueError(f"Tabela '{tabela}' não existe ou não está disponível.")
    props = defs[tabela].get("properties", {})
    return {k: v.get("format") or v.get("type") for k, v in props.items() if not _SEGREDO.search(k)}


def _fotos():
    """Bucket das fotos, só para listar e baixar (o cliente só leitura bloqueia o storage inteiro)."""
    return _original_get_client().storage.from_(s_fotos.BUCKET)


@mcp.tool(annotations=LEITURA)
def foto(pessoa: str, completa: bool = False) -> Image:
    """Foto de perfil de uma pessoa pelo nome (o mesmo nome que aparece nos squads e na Performance).
    Aceita parte do nome se só uma pessoa bater (ex.: "Theo"). completa=True traz a versão maior, sem recorte."""
    chaves = sorted(
        it["name"][:-5] for it in (_fotos().list("", {"limit": 1000}) or [])
        if it.get("name", "").endswith(".webp") and s_fotos.chave_valida(it["name"][:-5])
    )
    alvo = s_fotos.chave_do_nome(pessoa)
    if alvo not in chaves:
        candidatas = [c for c in chaves if all(p in c.split("-") for p in alvo.split("-"))] or \
                     [c for c in chaves if alvo and alvo in c]
        if len(candidatas) != 1:
            raise ValueError(f"Nenhuma foto única para '{pessoa}'. Com foto: {', '.join(candidatas or chaves)}")
        alvo = candidatas[0]
    dados = None
    if completa:
        try:
            dados = _fotos().download(f"completa/{alvo}.webp")
        except Exception:
            pass  # foto antiga, sem versão ampliável
    return Image(data=dados or _fotos().download(f"{alvo}.webp"), format="webp")


_OPS = {"eq", "neq", "gt", "gte", "lt", "lte", "like", "ilike", "is_", "in_"}


@mcp.tool(annotations=LEITURA)
def consultar(tabela: str, colunas: str = "*", filtros: list[list] | None = None,
              ordem: str | None = None, desc: bool = False, limite: int = 200) -> dict:
    """SELECT genérico em qualquer tabela (só leitura), para o que as outras ferramentas não cobrem.
    colunas: no formato do PostgREST, ex. "id, titulo, sprints(numero)".
    filtros: lista de [coluna, operador, valor]; operadores: eq, neq, gt, gte, lt, lte, like, ilike, is_, in_
    (in_ recebe lista). Ex.: [["project_id","eq","..."], ["coluna_kanban","in_",["concluida"]]].
    limite: máximo de linhas (até 5000). Colunas com segredo são removidas."""
    if tabela in _TABELAS_BLOQUEADAS:
        raise ValueError(f"Tabela '{tabela}' não está disponível.")
    limite = max(1, min(limite, 5000))
    b = cliente().table(tabela).select(colunas, count="exact")
    for f in filtros or []:
        col, op, val = f
        if op not in _OPS:
            raise ValueError(f"Operador '{op}' não suportado.")
        b = getattr(b, op)(col, val)
    if ordem:
        b = b.order(ordem, desc=desc)
    r = b.range(0, limite - 1).execute()
    return {"total_no_banco": r.count, "linhas": _limpo(r.data or [])}


if __name__ == "__main__":
    mcp.run()
