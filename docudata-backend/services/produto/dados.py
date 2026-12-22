"""Leitura do banco para a visão de Produto.

Lê as tabelas comuns (projects, sprints, funcionalidades, tasks, operacionais,
task_transicoes) e as de Produto (v30). Sem a v30 aplicada, as de Produto voltam
vazias e `ativo` fica False: a tela abre com o que já existe e "[a preencher]".
Só projeções mínimas; nada de conteúdo grande nem segredo.
"""
from __future__ import annotations

from dataclasses import dataclass, field

MARCAS_TABELA_AUSENTE = ("PGRST205", "42P01", "does not exist", "schema cache")

TABELAS_PRODUTO = (
    "produto_projetos", "produto_sprints", "produto_sprint_checklist", "produto_entregaveis",
    "produto_tasks", "task_responsaveis", "produto_eventos", "produto_links",
    "produto_combinados", "produto_sistemas", "produto_atencao",
)


# Colunas que vieram depois da v30. Sem a migração delas, a tela segue sem o campo.
COLUNAS_NOVAS = ("decisor",)
MARCAS_COLUNA_AUSENTE = ("42703", "PGRST204", "does not exist", "Could not find", "schema cache")


def coluna_ausente(exc: Exception) -> str | None:
    """Nome da coluna nova (v31+) que o banco ainda não tem, se for esse o erro."""
    texto = str(exc)
    for coluna in COLUNAS_NOVAS:
        if coluna in texto and any(m in texto for m in MARCAS_COLUNA_AUSENTE):
            return coluna
    return None


class TabelaProdutoAusente(Exception):
    """A v30 ainda não foi aplicada no banco."""


def tabela_ausente(exc: Exception) -> bool:
    texto = str(exc)
    return any(t in texto for t in TABELAS_PRODUTO) and any(m in texto for m in MARCAS_TABELA_AUSENTE)


@dataclass
class DadosProduto:
    projeto: dict
    sprints: list[dict]
    funcionalidades: list[dict]
    tasks: list[dict]
    operacionais: list[dict]
    concluida_em: dict[str, str]
    ativo: bool = True
    extra: dict = field(default_factory=dict)
    responsaveis: dict[str, list[str]] = field(default_factory=dict)


def _ler(client, tabela: str, campos: str, project_id: str) -> list[dict]:
    return client.table(tabela).select(campos).eq("project_id", project_id).execute().data or []


def carregar(client, projeto: dict) -> DadosProduto:
    pid = projeto["id"]
    sprints = _ler(client, "sprints", "id, numero, iniciada, avaliacao_completa_em, created_at", pid)
    funcs = _ler(
        client, "funcionalidades",
        "id, id_funcional, titulo, criterios_aceite, prioridade, status, responsavel, sprint_alvo, aprovada_em, aprovada_por",
        pid,
    )
    tasks = _ler(
        client, "tasks",
        "id, titulo, sprint_id, funcionalidade_id, operacional_id, pontos, coluna_kanban, "
        "bloqueado, travado_automatico, travado_override, extra",
        pid,
    )
    ops = _ler(client, "operacionais", "id, nome, papel, ativo", pid)

    concluida_em: dict[str, str] = {}
    ids = [t["id"] for t in tasks if t.get("coluna_kanban") == "concluida"]
    for i in range(0, len(ids), 200):  # lotes, para a URL do PostgREST não estourar
        linhas = (
            client.table("task_transicoes").select("task_id, para, campo, timestamp")
            .in_("task_id", ids[i:i + 200]).eq("campo", "coluna_kanban").eq("para", "concluida")
            .execute().data or []
        )
        for linha in linhas:
            ts = str(linha.get("timestamp") or "")
            if ts and ts > concluida_em.get(linha["task_id"], ""):
                concluida_em[linha["task_id"]] = ts  # a mais recente vale

    dados = DadosProduto(projeto, sprints, funcs, tasks, ops, concluida_em)
    try:
        dados.extra = _carregar_extra(client, pid)
    except Exception as exc:  # noqa: BLE001 — só a ausência da v30 é tolerada
        if not tabela_ausente(exc):
            raise
        dados.ativo, dados.extra = False, {}
    for r in sorted(dados.extra.get("task_responsaveis", []), key=lambda r: r.get("ordem") or 0):
        dados.responsaveis.setdefault(r["task_id"], []).append(r["operacional_id"])
    return dados


def _carregar_extra(client, pid: str) -> dict:
    proj = _ler(
        client, "produto_projetos",
        "pontos_focais, recesso_inicio, recesso_fim, aceite_quem, aceite_dias_uteis, checkpoint_dia, "
        "checkpoint_hora, checkpoint_com_quem, checkpoint_desde, drive_pasta_id, drive_pasta_nome, "
        "tec_acessos, tec_lacunas",
        pid,
    )
    projeto = dict(proj[0]) if proj else {}
    try:  # v31: decisor separado dos pontos focais
        linha = _ler(client, "produto_projetos", "decisor", pid)
        projeto["decisor"] = linha[0].get("decisor") if linha else None
        projeto["decisor_ativo"] = True
    except Exception as exc:  # noqa: BLE001
        if not coluna_ausente(exc):
            raise
        projeto["decisor"], projeto["decisor_ativo"] = None, False
    return {
        "projeto": projeto,
        "sprints": _ler(client, "produto_sprints", "sprint_id, nome, qtd_semanas, aceite_enviada_em, aceite_prazo, aceite_aceita_em, fechada_em", pid),
        "checklist": _ler(client, "produto_sprint_checklist", "id, sprint_id, texto, feito, ordem", pid),
        "entregaveis": _ler(client, "produto_entregaveis", "funcionalidade_id, prazo, link_arquivo", pid),
        "tasks": _ler(client, "produto_tasks", "task_id, prazo, prazo_origem, depende_cliente", pid),
        "task_responsaveis": _ler(client, "task_responsaveis", "task_id, operacional_id, ordem", pid),
        "eventos": _ler(client, "produto_eventos", "id, data, hora, tipo, titulo, detalhe", pid),
        "links": _ler(client, "produto_links", "id, tipo, url", pid),
        "combinados": _ler(client, "produto_combinados", "id, titulo, texto, ordem", pid),
        "sistemas": _ler(client, "produto_sistemas", "id, nome, o_que_se_sabe, situacao, situacao_tom, produto_stack, ordem", pid),
        "atencao": _ler(client, "produto_atencao", "id, tipo, titulo, detalhe, resolvido_em", pid),
    }
