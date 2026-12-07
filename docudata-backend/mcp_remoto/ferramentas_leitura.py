"""Ferramentas de leitura do MCP por pessoa. Todas passam pelas rotas do site;
quem não pode ver algo no site recebe a mesma recusa aqui."""
from mcp_types import ToolAnnotations

from mcp_remoto import chamada
from services.acesso import papel_no_projeto
from services.supabase_client import get_client

ROTULO_SUBAREA = {"dados": "Tech", "dev": "Produto", "pta": "PTA"}
LEITURA = ToolAnnotations(readOnlyHint=True)


def _papel(pessoa: dict, project_id: str) -> str:
    return papel_no_projeto(get_client(), dict(pessoa), project_id)


async def _ctx(projeto: str):
    pessoa = chamada.pessoa_atual()
    return pessoa, await chamada.projeto(pessoa, projeto)


async def meus_projetos() -> list[dict]:
    """Projetos que você vê no DocuData, com o seu papel em cada um (gerente ou operacional)."""
    pessoa = chamada.pessoa_atual()
    saida = []
    for subarea in chamada.SUBAREAS:
        for p in await chamada.chamar("GET", "/projects", pessoa=pessoa, params={"subarea": subarea}):
            saida.append({"id": p["id"], "nome": p["name"], "cliente": p.get("client"),
                          "subarea": ROTULO_SUBAREA.get(p.get("subarea"), p.get("subarea")),
                          "papel": _papel(pessoa, p["id"])})
    return saida


async def resumo_projeto(projeto: str) -> dict:
    """Dados do projeto, sprints (com planning/review/dailies registradas) e funcionalidades. projeto: nome ou id."""
    pessoa, p = await _ctx(projeto)
    return {
        "projeto": await chamada.chamar("GET", f"/projects/{p['id']}", pessoa=pessoa),
        "sprints": await chamada.chamar("GET", f"/projects/{p['id']}/sprints", pessoa=pessoa),
        "funcionalidades": await chamada.chamar("GET", "/funcionalidades", pessoa=pessoa, params={"project_id": p["id"]}),
    }


async def tasks(projeto: str, sprint: int | None = None, coluna: str | None = None, minhas: bool = False) -> list[dict]:
    """Tasks do projeto. coluna: planejado | em_andamento | pendente_aprovacao | concluida. minhas=true: só as suas."""
    pessoa, p = await _ctx(projeto)
    params = {"project_id": p["id"], "sprint_id": (await chamada.sprint(pessoa, p["id"], sprint))["id"] if sprint is not None else None,
              "coluna": coluna}
    if minhas:
        params["operacional_id"] = await chamada.meu_operacional_id(pessoa, p["id"]) or "nenhum"
    return await chamada.chamar("GET", "/tasks", pessoa=pessoa, params=params)


async def funcionalidades(projeto: str) -> list[dict]:
    """Funcionalidades do escopo e o status de cada uma."""
    pessoa, p = await _ctx(projeto)
    return await chamada.chamar("GET", "/funcionalidades", pessoa=pessoa, params={"project_id": p["id"]})


async def metricas(projeto: str) -> dict:
    """SPI por sprint, throughput e cycle time (só quem vê Métricas no site)."""
    pessoa, p = await _ctx(projeto)
    base = f"/metricas/{p['id']}"
    return {"spi": await chamada.chamar("GET", f"{base}/spi", pessoa=pessoa),
            "throughput": await chamada.chamar("GET", f"{base}/throughput", pessoa=pessoa),
            "cycle_time": await chamada.chamar("GET", f"{base}/cycle-time/stats", pessoa=pessoa)}


async def documentacao(projeto: str, sprint: int | None = None, tipo: str | None = None) -> list[dict]:
    """Registros do projeto: dailies, planning, review, retrospectiva, atas e arquivos enviados.
    tipo filtra por tipo de documentação (ex.: daily, planning, review, retrospectiva, ata)."""
    pessoa, p = await _ctx(projeto)
    caminho = f"/ingestions/{p['id']}" + (f"/{sprint}" if sprint is not None else "")
    saida = []
    for i in await chamada.chamar("GET", caminho, pessoa=pessoa):
        if i.get("tipo_documentacao") == "commit" or (i.get("file_name") or "").startswith("task_event:"):
            continue
        if tipo and i.get("tipo_documentacao") != tipo:
            continue
        conteudo = {k: v for k, v in (i.get("extracted_content") or {}).items() if v not in ("", [], {}, None)}
        # A daily guarda o texto do gerente em campos_daily; o resto é o mesmo texto repetido.
        if "campos_daily" in conteudo:
            conteudo = conteudo["campos_daily"]
        saida.append({"id": i["id"], "sprint": i.get("sprint_number"), "tipo": i.get("tipo_documentacao"),
                      "arquivo": i.get("file_name"), "criado_em": i.get("created_at"),
                      "conteudo": conteudo})
    # A data digitada na daily às vezes tem o ano errado; a ordem real é a de criação.
    return sorted(saida, key=lambda d: d["criado_em"] or "")


async def documento(projeto: str, doc_id: str | None = None) -> list[dict] | dict:
    """Documentos gerados do projeto (status, retro, decisões, completo). Sem doc_id, lista; com doc_id, traz o texto."""
    pessoa, p = await _ctx(projeto)
    docs = await chamada.chamar("GET", f"/docs/{p['id']}", pessoa=pessoa)
    if doc_id is None:
        return [{"id": d["id"], "tipo": d.get("doc_type"), "sprint": d.get("sprint_number"), "criado_em": d.get("created_at")} for d in docs]
    for d in docs:
        if d["id"] == doc_id:
            return d
    return {"erro": "Não encontrei esse documento no projeto."}


async def discovery(projeto: str) -> dict:
    """Requisitos levantados no discovery e o contexto consolidado do projeto."""
    pessoa, p = await _ctx(projeto)
    base = f"/discovery/projetos/{p['id']}"
    return {"requisitos": await chamada.chamar("GET", f"{base}/requisitos", pessoa=pessoa),
            "contexto": await chamada.chamar("GET", f"{base}/contexto", pessoa=pessoa)}


async def propostas(projeto: str) -> list[dict]:
    """Propostas de melhoria do projeto (PTA) e o status de cada uma."""
    pessoa, p = await _ctx(projeto)
    return await chamada.chamar("GET", f"/projects/{p['id']}/propostas", pessoa=pessoa)


async def metodologia(slug: str | None = None) -> list[dict] | dict:
    """Documentos de metodologia do CITi. Sem slug, lista; com slug, traz o texto."""
    pessoa = chamada.pessoa_atual()
    return await chamada.chamar("GET", f"/metodologia/{slug}" if slug else "/metodologia", pessoa=pessoa)


async def extrato_pontos(projeto: str, sprint: int | None = None) -> list[dict]:
    """(Gerente) SPI e extrato de pontos de cada operacional do projeto."""
    pessoa, p = await _ctx(projeto)
    sprint_id = (await chamada.sprint(pessoa, p["id"], sprint))["id"] if sprint is not None else None
    saida = []
    for op in await chamada.chamar("GET", f"/operacionais/projects/{p['id']}", pessoa=pessoa):
        saida.append({"operacional": op.get("nome"), "id": op["id"],
                      "spi": await chamada.chamar("GET", f"/operacionais/{op['id']}/spi", pessoa=pessoa),
                      "extrato": await chamada.chamar("GET", f"/operacionais/{op['id']}/extrato", pessoa=pessoa,
                                                      params={"sprint_id": sprint_id})})
    return saida


async def transcricao_reuniao(projeto: str, reuniao_id: str | None = None) -> list[dict] | dict:
    """(Gerente) Reuniões do discovery. Sem reuniao_id, lista; com reuniao_id, traz a transcrição."""
    pessoa, p = await _ctx(projeto)
    if reuniao_id is None:
        return await chamada.chamar("GET", f"/discovery/projetos/{p['id']}/reunioes", pessoa=pessoa)
    return await chamada.chamar("GET", f"/discovery/reunioes/{reuniao_id}/transcricao", pessoa=pessoa)


async def pendencias_avaliacao(projeto: str, sprint: int) -> list[dict]:
    """(Gerente) Quem ainda não foi avaliado na sprint."""
    pessoa, p = await _ctx(projeto)
    s = await chamada.sprint(pessoa, p["id"], sprint)
    return await chamada.chamar("GET", f"/avaliacoes/{s['id']}/pendencias", pessoa=pessoa)


async def performance() -> dict:
    """(Liderança) Ranking e notas de performance."""
    return await chamada.chamar("GET", "/performance", pessoa=chamada.pessoa_atual())


async def historico_pessoa(projeto: str) -> list[dict] | dict:
    """(Liderança) Histórico de performance das pessoas de um projeto."""
    pessoa, p = await _ctx(projeto)
    return await chamada.chamar("GET", f"/performance/{p['id']}/historico", pessoa=pessoa)


async def acompanhamento(projeto: str | None = None) -> dict:
    """(Liderança) Acompanhamento de todos os projetos, ou o detalhe de um."""
    pessoa = chamada.pessoa_atual()
    if projeto is None:
        return await chamada.chamar("GET", "/acompanhamento", pessoa=pessoa)
    p = await chamada.projeto(pessoa, projeto)
    return await chamada.chamar("GET", f"/acompanhamento/projetos/{p['id']}", pessoa=pessoa)


async def historico_avaliacoes(projeto: str | None = None, sprint: int | None = None) -> list[dict]:
    """(Liderança) Histórico das avaliações semanais dos gerentes."""
    pessoa = chamada.pessoa_atual()
    params: dict = {}
    if projeto is not None:
        p = await chamada.projeto(pessoa, projeto)
        params["project_id"] = p["id"]
        if sprint is not None:
            params["sprint_id"] = (await chamada.sprint(pessoa, p["id"], sprint))["id"]
    return await chamada.chamar("GET", "/avaliacoes/historico", pessoa=pessoa, params=params)


FERRAMENTAS = [meus_projetos, resumo_projeto, tasks, funcionalidades, metricas, documentacao, documento,
               discovery, propostas, metodologia, extrato_pontos, transcricao_reuniao, pendencias_avaliacao,
               performance, historico_pessoa, acompanhamento, historico_avaliacoes]


def registrar(servidor) -> None:
    for fn in FERRAMENTAS:
        servidor.tool(annotations=LEITURA)(fn)
