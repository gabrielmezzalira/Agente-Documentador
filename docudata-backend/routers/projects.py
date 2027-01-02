import logging
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query
from models.schemas import (
    ProjectCreate,
    ProjectComDocumentosCreate,
    ProjectResponse,
    TechTimelineResponse,
    ContratoUpdate,
    GerenteEmailUpdate,
    DescricaoUpdate,
    ProjectSubareaUpdate,
    ProjectEncaminharRequest,
    Subarea,
    ModosProjetoUpdate,
    ConfiguracaoHistoricoResponse,
    WipConfigUpdate,
    MigrarModoRequest,
    AgendamentoModoRequest,
    AgendamentoModoResponse,
    GerenteVinculoCreate,
)
from core.observability import falha_externa
from services.acesso import GESTAO, OBSERVADORES, exigir_fora_dos_observadores, _tabela_ausente, papel_no_projeto, emails_da_gerencia, projetos_visiveis, tem_acesso, vincular_gerente, gerentes_por_projeto
from services.audit import registrar_auditoria
from services.auth import get_current_pessoa, require_not_operacional, require_project_access, require_role
from services.discovery_promocao import promover_validados_do_projeto
from services.discovery_requisitos import RegraRequisitoErro
from services.encaminhamento import EncaminhamentoErro, executar_encaminhamento, registrar_mudanca_de_area, validar_origem
from services.email_service import email_modo_pull_ativado, send_email
from services import projeto_contrato
from services.cs_agente import gatilhos
from services.cs_agente.drive import pasta_cadastrada
from services.produto import drive as drive_produto, escrita, exportar
from services.paralelo import em_paralelo
from services.perfil_projeto import perfil_da_subarea
from services.supabase_client import get_client
from services.tech_timeline import build_tech_timeline
from services.sprints import get_current_sprint_id

router = APIRouter(prefix="/projects", tags=["projects"])
_LOG = logging.getLogger("docudata.projects")

# Projeção explícita das leituras que devolvem ProjectResponse. Cobre todos os
# campos do response model mais `github_token`/`github_repo`, usados só para
# derivar `has_github_config`. Deixa de fora `gemini_api_key`: era um segredo
# legado por projeto que vinha do banco a cada listagem só para ser descartado
# depois por _sanitize.
_CAMPOS_PROJETO = (
    "id, name, client, subarea, description, squad, "
    "is_delivered, created_at, data_inicio, data_fim_contratada, "
    "tolerancia_desvio_pontos, periodo_garantia_dias, gerente_email, arquetipo, "
    "github_token, github_repo, "
    "modo_trabalho, modo_avaliacao, pull_piso_pontos, pull_teto, wip_config"
)


def _sanitize(row: dict) -> dict:
    """Remove segredos legados e mantém apenas o status da integração de aceite."""
    has_github_config = bool(row.get("github_token")) and bool(row.get("github_repo"))
    filtered = {k: v for k, v in row.items() if k not in ("gemini_api_key", "github_token")}
    return filtered | {"has_github_config": has_github_config}


def _validar_criacao(client, data: ProjectCreate, pessoa: dict) -> tuple[str, list[dict]]:
    """(gerente, squad) já conferidos. Nada é gravado aqui, para não deixar projeto pela metade."""
    gerente_id = data.gerente_pessoa_id or pessoa["id"]
    if data.gerente_pessoa_id and data.gerente_pessoa_id != pessoa["id"]:
        alvo = client.table("pessoa").select("id, cargo").eq("id", data.gerente_pessoa_id).execute().data or []
        if not alvo or alvo[0].get("cargo") not in _CARGOS_GERENCIAVEIS:
            raise HTTPException(status_code=422, detail="Escolha como gerente alguém com conta de gerente, líder ou owner.")
    squad: list[dict] = []
    vistos: set[str] = set()
    for op in data.operacionais or []:
        nome = op.nome.strip()
        email = (op.email or "").strip().lower() or None
        chave = email or nome.lower()
        if not nome or chave in vistos:
            continue
        vistos.add(chave)
        # Mesmas chaves em todas as linhas: o insert em lote do PostgREST exige.
        squad.append({
            "nome": nome, "email": email, "papel": (op.papel or "").strip() or None,
            "github_login": (op.github_login or "").strip() or None,
            "github_email": (op.github_email or "").strip().lower() or None,
        })

    exigir_fora_dos_observadores(client, [o["email"] for o in squad])
    return gerente_id, squad


def _inserir_projeto(client, data: ProjectCreate, squad: list[dict]) -> dict:
    payload = {
        "name": data.name,
        "client": data.client,
        "subarea": data.subarea,
        "description": data.description,
        "squad": ", ".join(o["nome"] for o in squad) if squad else data.squad,
    }
    response = client.table("projects").insert(payload).execute()
    if not response.data:
        raise HTTPException(status_code=500, detail="Failed to create project")
    return response.data[0]


def _vincular_equipe(client, project_id: str, gerente_id: str, squad: list[dict], pessoa: dict) -> None:
    vincular_gerente(client, project_id, gerente_id, pessoa["id"])
    # Quem cria como gerente continua vendo o projeto que criou.
    if gerente_id != pessoa["id"] and pessoa["cargo"] == "gerente":
        vincular_gerente(client, project_id, pessoa["id"], pessoa["id"])
    if squad:
        # Um insert só: as pessoas entram juntas ou nenhuma entra.
        client.table("operacionais").insert([{"project_id": project_id, **o} for o in squad]).execute()


@router.post("", response_model=ProjectResponse, status_code=201)
def create_project(data: ProjectCreate, pessoa: dict = Depends(get_current_pessoa)):
    """Create a new project. Returns the inserted row with its generated UUID.
    O criador (gerente/líder/owner) já nasce vinculado como gerente do projeto.
    Não exige contrato e PRD: o formulário usa /projects/com-documentos."""
    if pessoa["cargo"] not in GESTAO:
        raise HTTPException(status_code=403, detail="Operacional não cria projeto")
    client = get_client()
    gerente_id, squad = _validar_criacao(client, data, pessoa)
    projeto = _inserir_projeto(client, data, squad)
    _vincular_equipe(client, projeto["id"], gerente_id, squad, pessoa)
    return _sanitize(projeto)


@router.post("/com-documentos", response_model=ProjectResponse, status_code=201)
def create_project_com_documentos(data: ProjectComDocumentosCreate, pessoa: dict = Depends(get_current_pessoa)):
    """Cria o projeto já com contrato e PRD, enviados antes por /projects/documentos-rascunho.
    O que é obrigatório depende da subárea (services/perfil_projeto.py)."""
    if pessoa["cargo"] not in GESTAO:
        raise HTTPException(status_code=403, detail="Operacional não cria projeto")
    client = get_client()
    ids = {"contrato": data.contrato_id, "prd": data.prd_id}
    sem = [t for t, nao_tem in (("contrato", data.sem_contrato), ("prd", data.sem_prd)) if nao_tem and not ids[t]]
    faltam = [projeto_contrato.ROTULOS[t] for t in perfil_da_subarea(data.subarea).documentos_obrigatorios if not ids[t] and t not in sem]
    if faltam:
        raise HTTPException(status_code=422, detail=f"Anexe o {' e o '.join(faltam)}, ou marque que o projeto não tem, para criar o projeto.")
    pasta = _pasta_de_produto(data)
    origem = exportar.projeto_de_origem(client, data.origem_produto_id) if data.origem_produto_id and data.subarea == "dados" else None
    gerente_id, squad = _validar_criacao(client, data, pessoa)
    docs = projeto_contrato.rascunhos_da_pessoa(client, ids, pessoa["id"])

    projeto = _inserir_projeto(client, data, squad)
    try:
        _vincular_equipe(client, projeto["id"], gerente_id, squad, pessoa)
        if docs:
            projeto_contrato.vincular(client, projeto["id"], [d["id"] for d in docs], pessoa["id"])
        projeto_contrato.dispensar(client, projeto["id"], sem, pessoa["id"])
        if pasta:
            escrita.upsert_um(client, "produto_projetos", "project_id", {"project_id": projeto["id"], "drive_pasta_id": pasta["id"],
                              "drive_pasta_nome": pasta["nome"], "drive_conferida_em": escrita.agora()})
    except Exception as exc:
        _desfazer_criacao(client, projeto["id"], docs)
        if isinstance(exc, HTTPException):
            raise
        raise falha_externa("supabase.projects.criar", exc, "Não foi possível criar o projeto. Tente de novo.", status_code=503)
    if origem:
        exportar.ligar(client, projeto["id"], origem["id"], pessoa["id"])
        gatilhos.agendar(client, origem["id"], "exportado")  # o que ainda não foi lido em Produto é lido agora
    if docs:
        gatilhos.agendar(client, projeto["id"], "contrato_prd")
    return _sanitize(projeto)


def _pasta_de_produto(data: ProjectComDocumentosCreate) -> dict | None:
    """Produto nasce com a pasta do Drive: é nela que ficam as transcrições e os entregáveis."""
    if not perfil_da_subarea(data.subarea).pasta_drive_obrigatoria:
        return None
    if not (data.drive_link or "").strip():
        raise HTTPException(status_code=422, detail="Informe a pasta do projeto no Google Drive.")
    try:
        return drive_produto.conferir_pasta(data.subarea, data.drive_link)
    except drive_produto.PastaInvalida as exc:
        raise HTTPException(status_code=422, detail=exc.mensagem)
    except Exception as exc:  # noqa: BLE001
        raise falha_externa("google.drive.produto", exc, "Não foi possível conferir a pasta no Google Drive. Tente de novo em instantes.")


def _desfazer_criacao(client, project_id: str, docs: list[dict]) -> None:
    """O CASCADE leva vínculos e operacionais. Os rascunhos ficam, para tentar de novo sem reenviar."""
    try:
        client.table("projects").delete().eq("id", project_id).execute()
    except Exception as exc:
        _LOG.error("projeto %s ficou pela metade: não foi possível desfazer exc=%s", project_id, type(exc).__name__)
        return
    projeto_contrato.limpar_apos_desfazer(client, docs)


@router.get("", response_model=list[ProjectResponse])
def list_projects(
    subarea: Subarea = Query(...),
    pessoa: dict = Depends(get_current_pessoa),
):
    """List projects ordered by creation date (most recent first).

    Operacional só vê os projetos em que está vinculado como operacional — sem
    isso, a home page expunha a existência (nome, cliente) de todo projeto do
    CITi a qualquer conta, mesmo projetos em que a pessoa nunca trabalhou."""
    client = get_client()

    def _projetos():
        return (
            client.table("projects")
            .select(_CAMPOS_PROJETO)
            .eq("subarea", subarea)
            .order("created_at", desc=True)
            .execute()
        )

    def _ids_do_operacional():
        vinculos = (
            client.table("operacionais")
            .select("project_id")
            .eq("email", pessoa["email"])
            .eq("ativo", True)
            .execute()
            .data or []
        )
        return {v["project_id"] for v in vinculos}

    # A lista de projetos e o filtro de acesso não dependem um do outro.
    if pessoa["cargo"] == "operacional":
        response, ids_permitidos = em_paralelo(_projetos, _ids_do_operacional)
        rows = [r for r in (response.data or []) if r["id"] in ids_permitidos]
    elif pessoa["cargo"] == "gerente" or pessoa["cargo"] in OBSERVADORES:
        response, visiveis = em_paralelo(_projetos, lambda: projetos_visiveis(client, pessoa))
        rows = response.data or []
        if visiveis is not None:
            rows = [r for r in rows if r["id"] in visiveis]
    else:
        rows = _projetos().data or []

    projects = [_sanitize(row) for row in rows]

    if projects:
        # Só os IDs que já vão ser devolvidos. Antes a consulta varria a tabela
        # inteira de ingestões — todo projeto do CITi, das duas subáreas,
        # inclusive os que o operacional não pode ver — para preencher uma
        # data de cada projeto da página.
        ids_da_pagina = [p["id"] for p in projects]
        # Ingestões, sprints e gerentes não dependem entre si: em paralelo.
        ing_resp, sprints_resp, gerentes = em_paralelo(
            lambda: (
                client.table("ingestions")
                .select("project_id, created_at")
                .in_("project_id", ids_da_pagina)
                .order("created_at", desc=True)
                .execute()
            ),
            lambda: (
                client.table("sprints")
                .select("project_id, numero, iniciada")
                .in_("project_id", ids_da_pagina)
                .execute()
            ),
            # Quem gerencia o projeto é informação de gestão: operacional não recebe.
            lambda: gerentes_por_projeto(client) if pessoa["cargo"] != "operacional" else {},
        )
        latest_by_project: dict = {}
        for ing in (ing_resp.data or []):
            pid = ing["project_id"]
            if pid not in latest_by_project:
                latest_by_project[pid] = ing["created_at"]
        # Sprint atual: a maior já iniciada; sem nenhuma iniciada, a maior que existir.
        iniciadas: dict[str, int] = {}
        todas: dict[str, int] = {}
        for sp in (sprints_resp.data or []):
            pid, n = sp["project_id"], sp["numero"]
            todas[pid] = max(todas.get(pid, n), n)
            if sp.get("iniciada"):
                iniciadas[pid] = max(iniciadas.get(pid, n), n)
        for p in projects:
            p["last_ingestion_at"] = latest_by_project.get(p["id"])
            p["sprint_atual"] = iniciadas.get(p["id"], todas.get(p["id"]))
            lista = gerentes.get(p["id"])
            p["gerente_nome"] = lista[0]["nome"] if lista else None

    return projects


@router.get("/{project_id}", response_model=ProjectResponse, dependencies=[Depends(require_project_access)])
def get_project(project_id: str, pessoa: dict = Depends(get_current_pessoa)):
    """Get a single project by UUID. Returns 404 if not found, 403 se o
    operacional não estiver vinculado a este projeto. `meu_papel` é o papel
    da pessoa NESTE projeto (gerente só onde está vinculado)."""
    client = get_client()
    response = client.table("projects").select(_CAMPOS_PROJETO).eq("id", project_id).execute()
    if not response.data:
        raise HTTPException(status_code=404, detail="Project not found")
    return {**_sanitize(response.data[0]), "meu_papel": papel_no_projeto(client, pessoa, project_id)}


@router.patch("/{project_id}/delivered", response_model=ProjectResponse, dependencies=[Depends(require_not_operacional), Depends(require_project_access)])
def toggle_delivered(project_id: str):
    """Toggle the delivered status of a project."""
    client = get_client()
    check = client.table("projects").select("id, is_delivered, subarea").eq("id", project_id).execute()
    if not check.data:
        raise HTTPException(status_code=404, detail="Project not found")
    current = check.data[0].get("is_delivered", False)
    if not current and perfil_da_subarea(check.data[0].get("subarea")).pasta_drive_obrigatoria and not pasta_cadastrada(client, project_id):
        raise HTTPException(status_code=409, detail="Cadastre a pasta do projeto no Google Drive, na aba Documentos, antes de marcar como entregue.")
    response = (
        client.table("projects")
        .update({"is_delivered": not current})
        .eq("id", project_id)
        .execute()
    )
    if not response.data:
        raise HTTPException(status_code=500, detail="Failed to update project")
    return _sanitize(response.data[0])


@router.get("/{project_id}/technologies", response_model=TechTimelineResponse, dependencies=[Depends(require_project_access)])
def get_technologies(project_id: str):
    """Retorna stack atual + timeline de introdução/abandono por tecnologia."""
    client = get_client()
    check = client.table("projects").select("id").eq("id", project_id).execute()
    if not check.data:
        raise HTTPException(status_code=404, detail="Project not found")
    response = (
        client.table("ingestions")
        .select("sprint_number, extracted_content")
        .eq("project_id", project_id)
        .execute()
    )
    ingestions = response.data or []
    # Sprint só planejada não conta: as tecnologias valem até a última sprint iniciada.
    sprints = client.table("sprints").select("numero, iniciada").eq("project_id", project_id).execute().data or []
    iniciadas = {s["numero"] for s in sprints if s.get("iniciada")}
    if iniciadas:
        ingestions = [i for i in ingestions if i.get("sprint_number") in iniciadas]
    return build_tech_timeline(ingestions)


@router.delete("/{project_id}", status_code=204, dependencies=[Depends(require_not_operacional), Depends(require_project_access)])
def delete_project(project_id: str):
    """Delete a project and all its ingestions and generated docs (cascade)."""
    client = get_client()
    response = client.table("projects").select("id").eq("id", project_id).execute()
    if not response.data:
        raise HTTPException(status_code=404, detail="Project not found")
    # task_transicoes.operacional_id não tem ON DELETE no banco (migração v15
    # acerta): sem soltar esse vínculo, apagar os operacionais do projeto em
    # cascata dá 23503 e o projeto não sai.
    op_ids = [o["id"] for o in (client.table("operacionais").select("id").eq("project_id", project_id).execute().data or [])]
    if op_ids:
        client.table("task_transicoes").update({"operacional_id": None}).in_("operacional_id", op_ids).execute()
    arquivos = projeto_contrato.caminhos_do_projeto(client, project_id)
    try:
        client.table("projects").delete().eq("id", project_id).execute()
    except Exception as exc:
        # Algum vínculo no banco sem ON DELETE CASCADE barra a exclusão; antes
        # isso virava um 500 mudo e ninguém sabia qual tabela travava.
        _LOG.error("falha ao excluir o projeto %s", project_id, exc_info=True)
        raise HTTPException(status_code=409, detail=f"Não foi possível excluir o projeto: {str(exc)[:300]}")
    projeto_contrato.remover_arquivos(client, arquivos)


@router.patch("/{project_id}/gerente-email", response_model=ProjectResponse, dependencies=[Depends(require_not_operacional), Depends(require_project_access)])
def update_gerente_email(project_id: str, data: GerenteEmailUpdate):
    """Atualiza ou limpa o email do gerente responsável pelo projeto."""
    client = get_client()
    check = client.table("projects").select("id").eq("id", project_id).execute()
    if not check.data:
        raise HTTPException(status_code=404, detail="Project not found")
    response = (
        client.table("projects")
        .update({"gerente_email": data.gerente_email or None})
        .eq("id", project_id)
        .execute()
    )
    if not response.data:
        raise HTTPException(status_code=500, detail="Failed to update gerente email")
    return _sanitize(response.data[0])


@router.patch("/{project_id}/descricao", response_model=ProjectResponse, dependencies=[Depends(require_not_operacional), Depends(require_project_access)])
def update_descricao(project_id: str, data: DescricaoUpdate):
    """Atualiza ou limpa a descrição do projeto."""
    client = get_client()
    check = client.table("projects").select("id").eq("id", project_id).execute()
    if not check.data:
        raise HTTPException(status_code=404, detail="Project not found")
    response = (
        client.table("projects")
        .update({"description": (data.description or "").strip() or None})
        .eq("id", project_id)
        .execute()
    )
    if not response.data:
        raise HTTPException(status_code=500, detail="Failed to update description")
    return _sanitize(response.data[0])


@router.patch("/{project_id}/subarea", response_model=ProjectResponse)
async def update_project_subarea(
    project_id: str,
    data: ProjectSubareaUpdate,
    pessoa: dict = Depends(require_not_operacional),
):
    """Move o projeto entre Dados e Dev sem alterar seus registros relacionados."""
    client = get_client()
    await require_project_access(project_id, pessoa)
    check = client.table("projects").select("id, subarea").eq("id", project_id).execute()
    if not check.data:
        raise HTTPException(status_code=404, detail="Project not found")
    if check.data[0].get("subarea") == "produto":
        # Projeto de Produto só sai pelo encaminhamento (atômico e auditado).
        raise HTTPException(
            status_code=409,
            detail="Projeto de Produto só pode sair por /projects/{id}/encaminhar",
        )
    if check.data[0].get("subarea") == data.subarea:
        response = client.table("projects").select(_CAMPOS_PROJETO).eq("id", project_id).execute()
    else:
        # Todos os vínculos usam project_id; só a classificação do projeto deve mudar.
        response = (
            client.table("projects")
            .update({"subarea": data.subarea})
            .eq("id", project_id)
            .execute()
        )
    if not response.data:
        raise HTTPException(status_code=500, detail="Failed to update project subarea")
    origem = check.data[0].get("subarea") or "dados"
    if origem != data.subarea:
        registrar_mudanca_de_area(
            client, project_id=project_id, origem=origem, destino=data.subarea, autor_email=pessoa["email"],
        )
    return _sanitize(response.data[0])


@router.post("/{project_id}/encaminhar", response_model=ProjectResponse)
async def encaminhar_projeto(
    project_id: str,
    data: ProjectEncaminharRequest,
    pessoa: dict = Depends(require_role("gerente")),
):
    """Bifurcação: o projeto sai de Produto e continua em Dados ou Dev, com todo o contexto."""
    client = get_client()
    await require_project_access(project_id, pessoa)
    check = client.table("projects").select("id, subarea").eq("id", project_id).execute()
    if not check.data:
        raise HTTPException(status_code=404, detail="Project not found")
    promovidos = 0
    try:
        validar_origem(check.data[0].get("subarea"))
        if data.promover_validados:
            # Só depois de validar a origem. Se a função SQL falhar depois de promover, as
            # funcionalidades permanecem: a promoção é idempotente, então repetir é seguro
            # (sem rollback necessário).
            try:
                promovidos = promover_validados_do_projeto(client, project_id, pessoa["email"])
            except RegraRequisitoErro:
                raise
            except Exception as exc:
                _LOG.warning("falha ao promover requisitos do projeto %s: %s", project_id, type(exc).__name__)
                raise HTTPException(status_code=502, detail="Falha ao promover os requisitos validados") from exc
        executar_encaminhamento(
            client, project_id=project_id, destino=data.destino, motivo=data.motivo,
            autor_email=pessoa["email"], requisitos_promovidos=promovidos,
        )
    except RegraRequisitoErro as exc:
        raise HTTPException(status_code=exc.status, detail=exc.detail) from exc
    except EncaminhamentoErro as exc:
        raise HTTPException(status_code=exc.status, detail=exc.detail) from exc
    try:
        registrar_auditoria(pessoa, f"/projects/{project_id}/encaminhar", f"encaminhar produto->{data.destino}")
    except Exception:  # a auditoria nunca desfaz um encaminhamento já gravado
        _LOG.warning("falha ao registrar auditoria do encaminhamento do projeto %s", project_id)
    resposta = client.table("projects").select(_CAMPOS_PROJETO).eq("id", project_id).execute()
    return _sanitize(resposta.data[0])


@router.patch("/{project_id}/contrato", response_model=ProjectResponse, dependencies=[Depends(require_not_operacional), Depends(require_project_access)])
def update_contrato(project_id: str, data: ContratoUpdate):
    """Atualiza campos de contrato do projeto: datas, tolerância, garantia e arquétipo."""
    client = get_client()
    check = client.table("projects").select("id").eq("id", project_id).execute()
    if not check.data:
        raise HTTPException(status_code=404, detail="Project not found")

    campos = data.model_dump()
    payload = {k: v for k, v in campos.items() if v is not None}

    try:
        if not payload:
            raise HTTPException(status_code=422, detail="Nenhum campo fornecido")
        for k, v in list(payload.items()):
            if hasattr(v, "isoformat"):
                payload[k] = v.isoformat()
        response = client.table("projects").update(payload).eq("id", project_id).execute()
    except HTTPException:
        raise
    except Exception as exc:
        # Sem isso, qualquer erro daqui vira "Internal Server Error" puro, sem
        # cabeçalho de CORS (o middleware nunca chega a rodar numa exceção não
        # tratada) — o navegador mostra como bloqueio de CORS, escondendo o
        # erro real. Levantar como HTTPException garante resposta formada.
        raise falha_externa(
            "supabase.projects.contrato", exc, "Não foi possível salvar o contrato", status_code=500
        )

    if not response.data:
        raise HTTPException(status_code=500, detail="Failed to update contract fields")
    return _sanitize(response.data[0])


def _derivar_modo_avaliacao(modo_trabalho: str) -> str:
    """modo_avaliacao deixou de ser escolha livre do gerente (Entrega 4):
    PULL sempre avalia por PONTOS_RELATIVO, ATRIBUICAO sempre por
    PONTOS_ATRIBUIDOS. Ver .planning/feature-flow-state.md (Design
    aprovado, item 1)."""
    return "PONTOS_RELATIVO" if modo_trabalho == "PULL" else "PONTOS_ATRIBUIDOS"


@router.patch("/{project_id}/modos", response_model=ProjectResponse)
async def update_modos(
    project_id: str,
    data: ModosProjetoUpdate,
    pessoa: dict = Depends(require_not_operacional),
):
    """RF-A1..A4/A6: ajusta parâmetros de PULL do projeto. modo_trabalho só
    pode ser trocado aqui quando igual ao valor atual (no-op) — a troca real
    exige POST /migrar-modo, que também reclassifica as tasks existentes
    (Entrega 4: fecha a brecha que deixava tasks com responsável desatualizado
    quando o modo mudava sem migração). modo_avaliacao nunca é aceito no
    payload — é sempre derivado de modo_trabalho. Toda mudança efetiva de
    modo_trabalho ou modo_avaliacao grava um registro imutável em
    configuracao_historico."""
    client = get_client()
    await require_project_access(project_id, pessoa)
    atual_resp = client.table("projects").select(
        "modo_trabalho, modo_avaliacao"
    ).eq("id", project_id).execute()
    if not atual_resp.data:
        raise HTTPException(status_code=404, detail="Project not found")
    atual = atual_resp.data[0]

    payload = {k: v for k, v in data.model_dump().items() if v is not None}
    if not payload:
        response = client.table("projects").select(_CAMPOS_PROJETO).eq("id", project_id).execute()
        return _sanitize(response.data[0])

    if "modo_trabalho" in payload and payload["modo_trabalho"] != atual.get("modo_trabalho"):
        raise HTTPException(
            status_code=422,
            detail="Para trocar o modo de trabalho, use POST /projects/{id}/migrar-modo — essa rota também reclassifica as tasks existentes.",
        )

    modo_trabalho_efetivo = payload.get("modo_trabalho", atual.get("modo_trabalho"))
    payload["modo_avaliacao"] = _derivar_modo_avaliacao(modo_trabalho_efetivo)

    for campo in ("modo_trabalho", "modo_avaliacao"):
        novo = payload.get(campo)
        if novo is not None and novo != atual.get(campo):
            client.table("configuracao_historico").insert({
                "project_id": project_id,
                "campo": campo,
                "valor_anterior": atual.get(campo),
                "valor_novo": novo,
                "usuario_email": pessoa["email"],
            }).execute()

    response = client.table("projects").update(payload).eq("id", project_id).execute()
    if not response.data:
        raise HTTPException(status_code=500, detail="Failed to update project modos")

    # RF-A5: entrar em PULL força WIP por pessoa = 1, mesmo que o gerente não
    # tenha mexido no campo agora — sem isso um projeto migrado ficaria em
    # modo pull com WIP de atribuição, incoerente com a regra do modo.
    if payload.get("modo_trabalho") == "PULL":
        wip_atual = response.data[0].get("wip_config") or {}
        if atual.get("modo_trabalho") != "PULL":
            _guardar_wip_anterior(client, project_id, wip_atual, pessoa["email"])
        novo_wip = {**wip_atual, "por_pessoa": 1}
        response = client.table("projects").update({"wip_config": novo_wip}).eq("id", project_id).execute()

    return _sanitize(response.data[0])


@router.get("/{project_id}/modos-historico", response_model=list[ConfiguracaoHistoricoResponse])
async def get_modos_historico(project_id: str, pessoa: dict = Depends(require_not_operacional)):
    client = get_client()
    await require_project_access(project_id, pessoa)
    resp = (
        client.table("configuracao_historico")
        .select("*")
        .eq("project_id", project_id)
        .in_("campo", ["modo_trabalho", "modo_avaliacao"])
        .order("criado_em", desc=True)
        .execute()
    )
    return resp.data or []


def _guardar_wip_anterior(client, project_id: str, wip_atual: dict, email: str) -> None:
    """Registra o WIP por pessoa de antes de entrar em Pull (texto; "" = nulo)."""
    anterior = wip_atual.get("por_pessoa")
    # Best-effort: sem a migração v10 aplicada o CHECK recusa o campo, e isso não
    # pode deixar a migração de modo pela metade (modo já gravado, WIP não forçado).
    try:
        client.table("configuracao_historico").insert({
            "project_id": project_id,
            "campo": "wip_por_pessoa",
            "valor_anterior": "" if anterior is None else str(anterior),
            "valor_novo": "1",
            "usuario_email": email,
        }).execute()
    except Exception:
        _LOG.warning("falha ao guardar o WIP anterior do projeto %s", project_id, exc_info=True)


def _restaurar_wip_anterior(client, project_id: str, wip_atual: dict) -> dict:
    """Volta o por_pessoa ao valor guardado na última entrada em Pull. Sem
    registro (projeto que já estava em Pull), mantém o que está."""
    linhas = (
        client.table("configuracao_historico").select("valor_anterior")
        .eq("project_id", project_id).eq("campo", "wip_por_pessoa")
        .order("criado_em", desc=True).limit(1).execute().data or []
    )
    if not linhas:
        return wip_atual
    bruto = linhas[0].get("valor_anterior")
    if bruto in (None, ""):
        return {**wip_atual, "por_pessoa": None}
    try:
        return {**wip_atual, "por_pessoa": int(bruto)}
    except (TypeError, ValueError):
        return wip_atual  # registro corrompido: trata como sem registro


@router.patch("/{project_id}/wip-config", response_model=ProjectResponse)
async def update_wip_config(
    project_id: str,
    data: WipConfigUpdate,
    pessoa: dict = Depends(require_not_operacional),
):
    """Atualiza projects.wip_config. Em projeto PULL, por_pessoa é sempre
    forçado a 1 no servidor (RF-A5) — o valor que o cliente mandar para esse
    campo é ignorado nesse modo, nunca confiado."""
    client = get_client()
    await require_project_access(project_id, pessoa)
    check = client.table("projects").select("modo_trabalho, wip_config").eq("id", project_id).execute()
    if not check.data:
        raise HTTPException(status_code=404, detail="Project not found")
    projeto = check.data[0]

    wip_atual = projeto.get("wip_config") or {}
    novo_wip = dict(wip_atual)
    if data.por_coluna_em_andamento is not None:
        novo_wip["por_coluna_em_andamento"] = data.por_coluna_em_andamento
    if data.por_pessoa is not None:
        novo_wip["por_pessoa"] = data.por_pessoa
    if projeto.get("modo_trabalho") == "PULL":
        novo_wip["por_pessoa"] = 1

    response = client.table("projects").update({"wip_config": novo_wip}).eq("id", project_id).execute()
    if not response.data:
        raise HTTPException(status_code=500, detail="Failed to update wip_config")
    return _sanitize(response.data[0])


@router.get("/{project_id}/migrar-modo/preview")
async def preview_migrar_modo(
    project_id: str,
    para: str = Query(...),
    pessoa: dict = Depends(require_not_operacional),
):
    """RF-M1/M2 (Entrega 3): dry-run — conta quantas tasks cairiam em cada
    categoria se a migração fosse aplicada agora, sem gravar nada."""
    if para not in ("ATRIBUICAO", "PULL"):
        raise HTTPException(status_code=422, detail="para deve ser ATRIBUICAO ou PULL")
    client = get_client()
    await require_project_access(project_id, pessoa)
    check = client.table("projects").select("id").eq("id", project_id).execute()
    if not check.data:
        raise HTTPException(status_code=404, detail="Project not found")

    tasks = client.table("tasks").select("id, coluna_kanban, operacional_id, titulo, pontos, descricao, checklist, bloqueado").eq("project_id", project_id).execute().data or []

    contagem = {"entrando_na_fila": 0, "mantem_responsavel": 0, "sem_alteracao": 0}
    for task in tasks:
        coluna = task.get("coluna_kanban")
        # "Bloqueada" no spec original é um estado lógico (RF-M2), mas neste
        # schema bloqueio é o booleano tasks.bloqueado, ortogonal à coluna —
        # checa primeiro, antes de dispachar por coluna, e nunca reclassifica
        # (mantém responsável e estado de bloqueio, igual o spec pede).
        if task.get("bloqueado"):
            contagem["mantem_responsavel"] += 1
        elif coluna == "concluida":
            contagem["sem_alteracao"] += 1
        elif coluna == "planejado":
            if para == "PULL":
                contagem["entrando_na_fila"] += 1
            else:
                contagem["sem_alteracao"] += 1
        elif coluna == "em_andamento":
            contagem["mantem_responsavel"] += 1
        else:
            contagem["sem_alteracao"] += 1

    return contagem


def _avisar_mudanca_para_pull(client, project_id: str, projeto_nome: str) -> None:
    """Best-effort: avisa operacionais ativos do projeto e gerentes/líderes
    que o modo de trabalho mudou para Pull. Mesmo racional de
    _avisar_gerente_task_concluida (routers/tasks.py) — a migração vale
    mesmo que o e-mail falhe."""
    try:
        subject, html = email_modo_pull_ativado(projeto_nome)

        operacionais = (
            client.table("operacionais")
            .select("email")
            .eq("project_id", project_id)
            .eq("ativo", True)
            .execute()
            .data or []
        )
        destinatarios = {p["email"] for p in operacionais if p.get("email")}
        destinatarios |= set(emails_da_gerencia(client, project_id))
        for email in destinatarios:
            send_email(email, subject, html)
    except Exception as exc:
        print(f"[projects] Aviso: falha ao notificar mudança para Pull ({exc}) — migração salva mesmo assim")


@router.post("/{project_id}/migrar-modo")
async def aplicar_migrar_modo(
    project_id: str,
    data: MigrarModoRequest,
    pessoa: dict = Depends(require_not_operacional),
):
    """RF-M1..M8 (Entrega 3): aplica a migração de modo agora, inclusive para a
    sprint em andamento. Para só começar numa sprint futura, ver
    PUT /projects/{id}/agendamento-modo."""
    client = get_client()
    await require_project_access(project_id, pessoa)
    return aplicar_migracao_modo(client, project_id, data.para, pessoa["email"], pessoa["id"])


def aplicar_migracao_modo(
    client,
    project_id: str,
    para: str,
    usuario_email: str,
    usuario_id: str,
    ajustar_sprint_atual: bool = True,
) -> dict:
    """RF-M1..M8 (Entrega 3): aplica a migração de modo. Nunca escreve em
    task_transicoes/task_reaberturas (RF-M3) — reclassificação estrutural,
    não movimento de Kanban.

    ajustar_sprint_atual=False é usado pelo início de uma sprint agendada
    (services/sprints.py): ali a sprint que começa herda o modo novo ao tirar a
    foto, e a sprint anterior não pode ser tocada."""
    proj = client.table("projects").select("id, name, modo_trabalho").eq("id", project_id).execute()
    if not proj.data:
        raise HTTPException(status_code=404, detail="Project not found")
    de_modo = proj.data[0].get("modo_trabalho") or "ATRIBUICAO"
    projeto_nome = proj.data[0].get("name") or "projeto"

    # Toda mudança de modo_trabalho grava um registro imutável em
    # configuracao_historico — mesmo formato que update_modos já usa para
    # esse campo (o histórico geral que outras telas leem), independente do
    # registro mais rico e migração-específico em migracoes_modo logo abaixo.
    if de_modo != para:
        client.table("configuracao_historico").insert({
            "project_id": project_id,
            "campo": "modo_trabalho",
            "valor_anterior": de_modo,
            "valor_novo": para,
            "usuario_email": usuario_email,
        }).execute()

    proj_update = client.table("projects").update({
        "modo_trabalho": para,
        "modo_avaliacao": _derivar_modo_avaliacao(para),
    }).eq("id", project_id).execute()

    # RF-A5: entrar em PULL força WIP por pessoa = 1, mesmo vindo de uma
    # migração (não só de PATCH /modos) — sem isso um projeto migrado ficaria
    # em modo pull com WIP de atribuição, incoerente com a regra do modo.
    wip_atual = (proj_update.data[0].get("wip_config") if proj_update.data else None) or {}
    if para == "PULL":
        if de_modo != "PULL":
            _guardar_wip_anterior(client, project_id, wip_atual, usuario_email)
        novo_wip = {**wip_atual, "por_pessoa": 1}
        client.table("projects").update({"wip_config": novo_wip}).eq("id", project_id).execute()
    elif de_modo == "PULL":
        # Sair de Pull devolve o WIP por pessoa de antes (o 1 era só do modo).
        novo_wip = _restaurar_wip_anterior(client, project_id, wip_atual)
        if novo_wip != wip_atual:
            client.table("projects").update({"wip_config": novo_wip}).eq("id", project_id).execute()

    tasks = client.table("tasks").select("id, coluna_kanban, operacional_id, titulo, pontos, descricao, checklist, bloqueado, sprint_id").eq("project_id", project_id).execute().data or []

    # Migração agendada (início de uma sprint): as tasks de sprints já iniciadas
    # pertencem ao modo antigo — tirar o dono delas mudaria a Entrega de quem as
    # tinha quando essas sprints fecharem. Só o que ainda não começou vai para a fila.
    sprints_preservadas: set[str] = set()
    if not ajustar_sprint_atual:
        sprints_preservadas = {
            s["id"]
            for s in (client.table("sprints").select("id, iniciada").eq("project_id", project_id).execute().data or [])
            if s.get("iniciada")
        }

    contagem = {"entrando_na_fila": 0, "mantem_responsavel": 0, "sem_alteracao": 0}
    for task in tasks:
        coluna = task.get("coluna_kanban")
        if task.get("bloqueado"):
            # Mantém responsável e estado de bloqueio — nunca reclassifica.
            contagem["mantem_responsavel"] += 1
        elif task.get("sprint_id") in sprints_preservadas and coluna != "concluida":
            contagem["mantem_responsavel"] += 1
        elif coluna == "planejado" and para == "PULL":
            updates = {
                "operacional_id": None,
                "entrou_na_fila_em": datetime.now(timezone.utc).isoformat(),
            }
            client.table("tasks").update(updates).eq("id", task["id"]).execute()
            contagem["entrando_na_fila"] += 1
        elif coluna == "planejado" and para == "ATRIBUICAO":
            client.table("tasks").update({"entrou_na_fila_em": None}).eq("id", task["id"]).execute()
            contagem["sem_alteracao"] += 1
        elif coluna == "em_andamento":
            if para == "PULL":
                client.table("tasks").update({"pull_em": datetime.now(timezone.utc).isoformat()}).eq("id", task["id"]).execute()
            contagem["mantem_responsavel"] += 1
        else:
            contagem["sem_alteracao"] += 1

    client.table("migracoes_modo").insert({
        "project_id": project_id,
        "de_modo": de_modo,
        "para_modo": para,
        "contagem": contagem,
        "aplicado_por": usuario_id,
    }).execute()

    # Migração disparada pelo início de uma sprint agendada não mexe na sprint
    # anterior: a sprint que está começando ainda nem tirou a foto do modo.
    sprint_ativa_id = get_current_sprint_id(client, project_id) if ajustar_sprint_atual else None
    if sprint_ativa_id and de_modo != para:
        sprint_update = {"hibrida": True}
        # Sprint já iniciada e ainda não fechada: a foto do modo (gravada no
        # início) passa a valer o novo modo, senão o fechamento avaliaria pelo
        # modo antigo. Fechada (pontuação travada) nunca é reescrita.
        sprint = (client.table("sprints").select("iniciada").eq("id", sprint_ativa_id).execute().data or [{}])[0]
        fechada = client.table("pontuacao_operacional_sprint").select("id").eq("sprint_id", sprint_ativa_id).execute().data
        if sprint.get("iniciada") and not fechada:
            sprint_update["modo_trabalho"] = para
            sprint_update["modo_avaliacao"] = _derivar_modo_avaliacao(para)
        client.table("sprints").update(sprint_update).eq("id", sprint_ativa_id).execute()

    if de_modo != para and para == "PULL":
        _avisar_mudanca_para_pull(client, project_id, projeto_nome)

    _limpar_agendamento_se_cumprido(client, project_id, para)

    return {"de_modo": de_modo, "para_modo": para, "contagem": contagem}


def _limpar_agendamento_se_cumprido(client, project_id: str, modo_atual: str) -> None:
    """Zera o agendamento quando o projeto já está no modo agendado (alguém
    migrou na mão). Tolera a coluna ausente: a migração v21 é manual."""
    try:
        linha = (
            client.table("projects").select("modo_agendado").eq("id", project_id).execute().data or [{}]
        )[0]
        if linha.get("modo_agendado") == modo_atual:
            client.table("projects").update(
                {"modo_agendado": None, "modo_agendado_sprint": None}
            ).eq("id", project_id).execute()
    except Exception as exc:
        _LOG.warning("agendamento de modo: não consegui limpar (%s)", exc)


def _coluna_agendamento_ausente(exc: Exception) -> bool:
    return "modo_agendado" in str(exc)


def _maior_sprint_iniciada(client, project_id: str) -> int:
    linhas = client.table("sprints").select("numero, iniciada").eq("project_id", project_id).execute().data or []
    return max((l["numero"] for l in linhas if l.get("iniciada")), default=0)


@router.get("/{project_id}/agendamento-modo", response_model=AgendamentoModoResponse)
async def get_agendamento_modo(project_id: str, pessoa: dict = Depends(require_not_operacional)):
    """Troca de modo agendada para o início de uma sprint (ou nulos, se não há)."""
    client = get_client()
    await require_project_access(project_id, pessoa)
    try:
        linha = (
            client.table("projects").select("modo_agendado, modo_agendado_sprint").eq("id", project_id).execute().data
        )
    except Exception as exc:
        if _coluna_agendamento_ausente(exc):
            raise HTTPException(status_code=503, detail="Agendamento de modo indisponível: aplique a migração v21.")
        raise
    if not linha:
        raise HTTPException(status_code=404, detail="Project not found")
    return {"para": linha[0].get("modo_agendado"), "a_partir_da_sprint": linha[0].get("modo_agendado_sprint")}


@router.put("/{project_id}/agendamento-modo", response_model=AgendamentoModoResponse)
async def agendar_modo(
    project_id: str,
    data: AgendamentoModoRequest,
    pessoa: dict = Depends(require_not_operacional),
):
    """Agenda a troca de modo para o início da Sprint N. Nada muda agora: quando
    a Sprint N (ou a primeira sprint com número maior) for iniciada, o projeto é
    migrado e a sprint já nasce no modo novo. Só aceita sprint ainda não
    iniciada, para não mexer em sprint em andamento ou fechada."""
    client = get_client()
    await require_project_access(project_id, pessoa)
    proj = client.table("projects").select("id, modo_trabalho").eq("id", project_id).execute().data
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found")
    if (proj[0].get("modo_trabalho") or "ATRIBUICAO") == data.para:
        raise HTTPException(status_code=422, detail="O projeto já está nesse modo.")
    ultima = _maior_sprint_iniciada(client, project_id)
    if data.a_partir_da_sprint <= ultima:
        raise HTTPException(
            status_code=422,
            detail=f"A Sprint {ultima} já foi iniciada. Agende a partir da Sprint {ultima + 1} ou use Migrar de modo para valer agora.",
        )
    try:
        client.table("projects").update(
            {"modo_agendado": data.para, "modo_agendado_sprint": data.a_partir_da_sprint}
        ).eq("id", project_id).execute()
    except Exception as exc:
        if _coluna_agendamento_ausente(exc):
            raise HTTPException(status_code=503, detail="Agendamento de modo indisponível: aplique a migração v21.")
        raise
    client.table("configuracao_historico").insert({
        "project_id": project_id,
        "campo": "modo_trabalho",
        "valor_anterior": proj[0].get("modo_trabalho") or "ATRIBUICAO",
        "valor_novo": f"{data.para} (agendado: Sprint {data.a_partir_da_sprint})",
        "usuario_email": pessoa["email"],
    }).execute()
    return {"para": data.para, "a_partir_da_sprint": data.a_partir_da_sprint}


@router.delete("/{project_id}/agendamento-modo", response_model=AgendamentoModoResponse)
async def cancelar_agendamento_modo(project_id: str, pessoa: dict = Depends(require_not_operacional)):
    client = get_client()
    await require_project_access(project_id, pessoa)
    client.table("projects").update({"modo_agendado": None, "modo_agendado_sprint": None}).eq("id", project_id).execute()
    return {"para": None, "a_partir_da_sprint": None}


@router.post("/{project_id}/desvincular-planejado")
async def desvincular_planejado(project_id: str, pessoa: dict = Depends(require_not_operacional)):
    """RF-M7 (Entrega 3): ação em massa independente de troca de modo — abre
    a fila numa sprint em andamento sem migrar o projeto inteiro."""
    client = get_client()
    await require_project_access(project_id, pessoa)
    sprint_id = get_current_sprint_id(client, project_id)
    if not sprint_id:
        return {"desvinculadas": 0}

    tasks = client.table("tasks").select("id, coluna_kanban, sprint_id").eq("project_id", project_id).eq("sprint_id", sprint_id).execute().data or []
    planejadas = [t for t in tasks if t.get("coluna_kanban") == "planejado" and t.get("sprint_id") == sprint_id]
    for task in planejadas:
        client.table("tasks").update({"operacional_id": None}).eq("id", task["id"]).execute()

    return {"desvinculadas": len(planejadas)}


_CARGOS_GERENCIAVEIS = ("gerente", "lider", "owner")
_ULTIMO_GERENTE = "O projeto precisa de pelo menos um gerente."


def _exigir_gerenciar_vinculos(client, pessoa: dict, project_id: str) -> None:
    """Gerenciar vínculos: owner/líder, ou gerente com acesso ao projeto."""
    if pessoa["cargo"] not in _CARGOS_GERENCIAVEIS or not tem_acesso(client, pessoa, project_id):
        raise HTTPException(status_code=403, detail="Acesso restrito a Gerente/Líder")


_V16_PENDENTE = "Migração v16 pendente: vínculo de gerentes indisponível."


def _listar_gerentes(client, project_id: str) -> list[dict]:
    try:
        vinculos = (
            client.table("projeto_gerentes").select("pessoa_id, criado_em")
            .eq("project_id", project_id).execute().data or []
        )
    except Exception as exc:
        if _tabela_ausente(exc):
            return []
        raise
    if not vinculos:
        return []
    pessoas = (
        client.table("pessoa").select("id, nome, email")
        .in_("id", [v["pessoa_id"] for v in vinculos]).execute().data or []
    )
    por_id = {p["id"]: p for p in pessoas}
    return [
        {
            "pessoa_id": v["pessoa_id"],
            "nome": por_id.get(v["pessoa_id"], {}).get("nome"),
            "email": por_id.get(v["pessoa_id"], {}).get("email"),
            "criado_em": v.get("criado_em"),
        }
        for v in vinculos
    ]


def _exigir_tabela_v16(client) -> None:
    try:
        client.table("projeto_gerentes").select("project_id").limit(1).execute()
    except Exception as exc:
        if _tabela_ausente(exc):
            raise HTTPException(status_code=503, detail=_V16_PENDENTE)
        raise


@router.get("/{project_id}/gerentes")
async def listar_gerentes(project_id: str, pessoa: dict = Depends(require_not_operacional)):
    client = get_client()
    await require_project_access(project_id, pessoa)
    return _listar_gerentes(client, project_id)


@router.get("/{project_id}/gerentes/candidatos")
async def listar_candidatos_gerente(project_id: str, pessoa: dict = Depends(require_not_operacional)):
    client = get_client()
    await require_project_access(project_id, pessoa)
    _exigir_gerenciar_vinculos(client, pessoa, project_id)
    ja = {g["pessoa_id"] for g in _listar_gerentes(client, project_id)}
    candidatos = (
        client.table("pessoa").select("id, nome, email, cargo")
        .in_("cargo", list(_CARGOS_GERENCIAVEIS)).execute().data or []
    )
    return [
        {"pessoa_id": c["id"], "nome": c.get("nome"), "email": c.get("email"), "cargo": c.get("cargo")}
        for c in candidatos if c["id"] not in ja
    ]


@router.post("/{project_id}/gerentes", status_code=201)
async def vincular_gerente_projeto(
    project_id: str,
    data: GerenteVinculoCreate,
    pessoa: dict = Depends(require_not_operacional),
):
    client = get_client()
    await require_project_access(project_id, pessoa)
    _exigir_gerenciar_vinculos(client, pessoa, project_id)
    alvo = client.table("pessoa").select("id, cargo").eq("id", data.pessoa_id).execute().data or []
    if not alvo:
        raise HTTPException(status_code=404, detail="Pessoa não encontrada")
    if alvo[0].get("cargo") not in _CARGOS_GERENCIAVEIS:
        raise HTTPException(status_code=422, detail="Só gerente, líder ou owner pode ser vinculado a um projeto.")
    _exigir_tabela_v16(client)
    vincular_gerente(client, project_id, data.pessoa_id, pessoa["id"])
    return _listar_gerentes(client, project_id)


@router.delete("/{project_id}/gerentes/{pessoa_id}", status_code=204)
async def desvincular_gerente_projeto(
    project_id: str,
    pessoa_id: str,
    pessoa: dict = Depends(require_not_operacional),
):
    client = get_client()
    await require_project_access(project_id, pessoa)
    _exigir_gerenciar_vinculos(client, pessoa, project_id)
    _exigir_tabela_v16(client)
    atuais = _listar_gerentes(client, project_id)
    if pessoa_id not in {g["pessoa_id"] for g in atuais}:
        raise HTTPException(status_code=404, detail="Vínculo não encontrado")
    if len(atuais) <= 1:
        raise HTTPException(status_code=409, detail=_ULTIMO_GERENTE)
    client.table("projeto_gerentes").delete().eq("project_id", project_id).eq("pessoa_id", pessoa_id).execute()
