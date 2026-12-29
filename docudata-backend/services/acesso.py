"""
Regra central de acesso por projeto.

owner/lider enxergam todos os projetos; cto/coo, todos fora do PTA; operacoes, só os liberados em
`operacoes_projetos` (também fora do PTA). Esses três são observadores: leem e não alteram.
Gerente só os vinculados em
`projeto_gerentes`; operacional só aqueles em que consta (por e-mail) em
`operacionais`. Antes da migração v16 (tabela ausente) o gerente é tratado
como antes: vê tudo, com um aviso no log.
"""
import logging

from fastapi import HTTPException

logger = logging.getLogger(__name__)

# Marca, na pessoa da requisição, que a rota é de gestão (posta por services.auth). A pessoa é
# montada de novo a cada requisição, então a marca não vaza.
EXIGE_GESTAO = "_exige_gestao"

OBSERVADORES = ("cto", "coo", "operacoes")
DIRETORIA = ("cto", "coo")
GESTAO = ("gerente", "lider", "owner")

SEM_ACESSO = "Você não tem acesso a este projeto"
SEM_GESTAO = "Você participa deste projeto como operacional: só o gerente dele faz isso"

_avisou_tabela_ausente = False

# entidade -> (tabela, coluna_project_id) ou (tabela, None, coluna_pai, entidade_pai)
_ENTIDADES = {
    "task": ("tasks", "project_id"),
    "sprint": ("sprints", "project_id"),
    "funcionalidade": ("funcionalidades", "project_id"),
    "doc": ("generated_docs", "project_id"),
    "ingestion": ("ingestions", "project_id"),
    "proposta": ("propostas_melhoria", "project_id"),
    "solicitacao": ("solicitacoes_task", "project_id"),
    "operacional": ("operacionais", "project_id"),
    # sem project_id próprio: resolvem pelo pai
    "sprint_funcionalidade": ("sprint_funcionalidades", None, "sprint_id", "sprint"),
    "sugestao": ("task_sugestoes", None, "task_id", "task"),
    "avaliacao": ("avaliacoes_gerente", None, "sprint_id", "sprint"),
}


def _tabela_ausente(exc: Exception) -> bool:
    texto = str(exc)
    return "projeto_gerentes" in texto and any(m in texto for m in ("PGRST205", "42P01", "does not exist"))


def _ids_vinculados_gerente(client, pessoa_id: str) -> set[str] | None:
    """Projetos vinculados ao gerente; None se a tabela ainda não existe (pré-v16)."""
    global _avisou_tabela_ausente
    try:
        resp = client.table("projeto_gerentes").select("project_id").eq("pessoa_id", pessoa_id).execute()
    except Exception as exc:
        if not _tabela_ausente(exc):
            raise
        if not _avisou_tabela_ausente:
            _avisou_tabela_ausente = True
            logger.warning("Tabela projeto_gerentes ausente: gerentes veem todos os projetos até a migração v16.")
        return None
    return {r["project_id"] for r in (resp.data or [])}


def tabela_operacoes_ausente(exc: Exception) -> bool:
    texto = str(exc)
    return "operacoes_projetos" in texto and any(m in texto for m in ("PGRST205", "42P01", "does not exist"))


def _liberados_operacoes(client, pessoa_id: str, project_id: str | None = None) -> set[str]:
    """Antes da migração v40 ninguém de Operações vê nada (e não tudo)."""
    try:
        query = client.table("operacoes_projetos").select("project_id").eq("pessoa_id", pessoa_id)
        if project_id:
            query = query.eq("project_id", project_id)
        linhas = query.execute().data or []
    except Exception as exc:
        if not tabela_operacoes_ausente(exc):
            raise
        logger.warning("Tabela operacoes_projetos ausente: Operações não vê projetos até a migração v40.")
        return set()
    return {r["project_id"] for r in linhas}


def _fora_do_pta(client, ids: set[str] | None = None) -> set[str]:
    """Projetos (todos, ou os de `ids`) que não são do PTA. Sem subárea conta como CITi."""
    if ids is not None and not ids:
        return set()
    query = client.table("projects").select("id, subarea")
    if ids is not None:
        query = query.in_("id", sorted(ids))
    return {p["id"] for p in query.execute().data or [] if p.get("subarea") != "pta"}


def projetos_visiveis(client, pessoa: dict) -> set[str] | None:
    """None = todos os projetos."""
    cargo = pessoa.get("cargo")
    if cargo in ("owner", "lider"):
        return None
    if cargo in DIRETORIA:
        return _fora_do_pta(client)
    if cargo == "operacoes":
        return _fora_do_pta(client, _liberados_operacoes(client, pessoa["id"]))
    vinculados: set[str] = set()
    if cargo == "gerente":
        vinculados = _ids_vinculados_gerente(client, pessoa["id"])
        if vinculados is None:
            return None
    resp = client.table("operacionais").select("project_id").eq("email", pessoa.get("email")).eq("ativo", True).execute()
    como_operacional = {r["project_id"] for r in (resp.data or [])}
    # Quem é gerente num projeto (ex.: PM do PTA) pode ser operacional em
    # outro; sem somar os dois, o projeto em que trabalha some da lista.
    return vinculados | como_operacional


def papel_no_projeto(client, pessoa: dict, project_id: str) -> str:
    """Papel da pessoa NESTE projeto. O cargo da conta vale para owner e líder; o gerente só
    age como gerente nos projetos em que está vinculado. Nos outros em que está na equipe,
    é operacional (ex.: quem gerencia projetos do CITi e é candidato no PTA)."""
    cargo = pessoa.get("cargo")
    if cargo != "gerente":
        return cargo
    vinculados = _ids_vinculados_gerente(client, pessoa["id"])
    if vinculados is None or project_id in vinculados:
        return "gerente"
    check = (
        client.table("operacionais").select("id")
        .eq("project_id", project_id).eq("email", pessoa.get("email")).eq("ativo", True).execute()
    )
    return "operacional" if check.data else "gerente"


def tem_acesso(client, pessoa: dict, project_id: str) -> bool:
    if pessoa.get("cargo") in DIRETORIA:
        return bool(_fora_do_pta(client, {project_id}))
    if pessoa.get("cargo") == "operacoes":
        return bool(_fora_do_pta(client, _liberados_operacoes(client, pessoa["id"], project_id)))
    if pessoa.get("cargo") == "operacional":
        # consulta pontual: mesma query de sempre, sem varrer todos os vínculos
        check = (
            client.table("operacionais").select("id")
            .eq("project_id", project_id).eq("email", pessoa.get("email")).eq("ativo", True).execute()
        )
        return bool(check.data)
    visiveis = projetos_visiveis(client, pessoa)
    return visiveis is None or project_id in visiveis


def exigir_acesso(client, pessoa: dict, project_id: str) -> None:
    if not tem_acesso(client, pessoa, project_id):
        raise HTTPException(status_code=403, detail=SEM_ACESSO)
    if pessoa.get("cargo") != "gerente":
        return
    if papel_no_projeto(client, pessoa, project_id) == "operacional":
        # Nada é apagado: a pessoa continua na equipe e vê o projeto, só não age como gerente nele.
        if pessoa.get(EXIGE_GESTAO):
            raise HTTPException(status_code=403, detail=SEM_GESTAO)
        pessoa["cargo"] = "operacional"  # só nesta requisição: as regras de operacional passam a valer


def visiveis_do_observador(client, pessoa: dict) -> set[str] | None:
    """Filtro extra das rotas que os cargos antigos leem sem checar projeto. None = não filtra."""
    return projetos_visiveis(client, pessoa) if pessoa.get("cargo") in OBSERVADORES else None


def exigir_acesso_observador(client, pessoa: dict, project_id: str) -> None:
    if pessoa.get("cargo") in OBSERVADORES:
        exigir_acesso(client, pessoa, project_id)


def emails_observadores(client) -> set[str]:
    linhas = client.table("pessoa").select("email, cargo").in_("cargo", list(OBSERVADORES)).execute().data or []
    return {(p.get("email") or "").strip().lower() for p in linhas if p.get("cargo") in OBSERVADORES} - {""}


def exigir_fora_dos_observadores(client, emails) -> None:
    """Quem só observa não entra em squad."""
    pedidos = {(e or "").strip().lower() for e in emails} - {""}
    if pedidos and pedidos & emails_observadores(client):
        raise HTTPException(
            status_code=409,
            detail="Esta conta só acompanha os projetos (CTO, COO ou Operações) e não entra em squad.",
        )


def project_id_de(client, entidade: str, objeto_id: str) -> str:
    cfg = _ENTIDADES.get(entidade)
    if cfg is None:
        raise ValueError(f"entidade desconhecida: {entidade}")
    tabela, coluna = cfg[0], cfg[1]
    coluna_sel = coluna or cfg[2]
    resp = client.table(tabela).select(coluna_sel).eq("id", objeto_id).limit(1).execute()
    if not resp.data:
        raise HTTPException(status_code=404, detail="Não encontrado")
    valor = resp.data[0].get(coluna_sel)
    if coluna is not None:
        if not valor:
            raise HTTPException(status_code=404, detail="Não encontrado")
        return valor
    return project_id_de(client, cfg[3], valor)


def exigir_acesso_por(client, pessoa: dict, entidade: str, objeto_id: str) -> str:
    project_id = project_id_de(client, entidade, objeto_id)
    exigir_acesso(client, pessoa, project_id)
    return project_id


def gerentes_por_projeto(client) -> dict[str, list[dict]]:
    """project_id -> gerentes vinculados ([{nome, email}], do vínculo mais antigo ao mais novo).
    Vazio se a tabela ainda não existe (pré-v16)."""
    try:
        vinculos = (
            client.table("projeto_gerentes").select("project_id, pessoa_id, criado_em")
            .order("criado_em").execute().data or []
        )
    except Exception as exc:
        if not _tabela_ausente(exc):
            raise
        return {}
    if not vinculos:
        return {}
    pessoas = client.table("pessoa").select("id, nome, email").in_("id", list({v["pessoa_id"] for v in vinculos})).execute().data or []
    por_id = {p["id"]: p for p in pessoas}
    saida: dict[str, list[dict]] = {}
    for v in vinculos:
        p = por_id.get(v["pessoa_id"])
        if p and p.get("email"):
            saida.setdefault(v["project_id"], []).append({"nome": " ".join((p.get("nome") or "").split()) or p["email"], "email": p["email"]})
    return saida


def emails_da_gerencia(client, project_id: str) -> list[str]:
    """Quem recebe os avisos de gestão do projeto: os gerentes vinculados a ele.
    Sem nenhum vínculo (ou antes da migração v16), cai para líderes e owners, para o
    aviso não se perder. Nunca manda para gerente de outro projeto."""
    emails: list[str] = []
    try:
        vinculos = client.table("projeto_gerentes").select("pessoa_id").eq("project_id", project_id).execute().data or []
        ids = [v["pessoa_id"] for v in vinculos if v.get("pessoa_id")]
        if ids:
            pessoas = client.table("pessoa").select("email").in_("id", ids).execute().data or []
            emails = [p["email"] for p in pessoas if p.get("email")]
    except Exception as exc:
        if not _tabela_ausente(exc):
            raise
    if not emails:
        pessoas = client.table("pessoa").select("email").in_("cargo", ["lider", "owner"]).execute().data or []
        emails = [p["email"] for p in pessoas if p.get("email")]
    return list(dict.fromkeys(emails))


def vincular_gerente(client, project_id: str, pessoa_id: str, criado_por: str | None) -> None:
    """Idempotente; tolera a tabela ausente (pré-v16)."""
    try:
        client.table("projeto_gerentes").upsert(
            {"project_id": project_id, "pessoa_id": pessoa_id, "criado_por": criado_por},
            on_conflict="project_id,pessoa_id", ignore_duplicates=True,
        ).execute()
    except Exception as exc:
        if not _tabela_ausente(exc):
            raise
        logger.warning("Tabela projeto_gerentes ausente: vínculo não gravado (migração v16 pendente).")
