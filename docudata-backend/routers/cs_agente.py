"""Agente da cronologia do CS: situação, cronologia, campos do onboarding, perguntas e extrações. Só líder/owner
(CTO, COO e Operações leem). Projeto de PTA não é atendido.

Prompt, resposta bruta do modelo e texto integral de documento nunca saem daqui.
"""
from datetime import timedelta
from typing import Literal, Optional
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field

from core.rate_limit import GEMINI_RATE_LIMIT, limiter
from services import ritos
from services.acesso import exigir_acesso_observador
from services.auth import require_role
from services.cs_agente import campos, comum, contato, drive, escopo, extracao, fase, fila, gatilhos, modelo, oportunidades, perguntas, retrato
from services.supabase_client import get_client

router = APIRouter(prefix="/cs", tags=["cs-agente"])

Campo = Literal["definicao_sucesso", "como_medir", "cadencia_reunioes"]


def _uuid(valor: str, detalhe: str) -> None:
    try:
        UUID(valor)
    except ValueError:
        raise HTTPException(status_code=404, detail=detalhe)


def _projeto(client, pessoa: dict, project_id: str, *, atende_pta: bool = False) -> dict:
    _uuid(project_id, "Projeto não encontrado")
    linhas = client.table("projects").select("id, subarea, is_delivered, data_fim_contratada, periodo_garantia_dias").eq("id", project_id).execute().data
    if not linhas:
        raise HTTPException(status_code=404, detail="Projeto não encontrado")
    exigir_acesso_observador(client, pessoa, project_id)
    if linhas[0].get("subarea") == comum.PTA and not atende_pta:
        raise HTTPException(status_code=409, detail=comum.SEM_PTA)
    return linhas[0]


# ---------------------------------------------------------------- situação

@router.get("/projetos/{project_id}/fase")
def ver_fase(project_id: str, pessoa: dict = Depends(require_role("lider"))) -> dict:
    """Fonte única da fase. Não depende da v46 e vale também para o PTA."""
    client = get_client()
    projeto = _projeto(client, pessoa, project_id, atende_pta=True)
    return {"fase": fase.do_projeto(client, projeto, comum.agora_utc().astimezone(comum.FUSO).date())}


@router.get("/projetos/{project_id}/reuniao")
def proxima_reuniao(project_id: str, pessoa: dict = Depends(require_role("lider"))) -> dict:
    """Próxima reunião com o cliente nos próximos 30 dias. Não depende da v46. `cobertura` diz por que pode faltar."""
    client = get_client()
    projeto = _projeto(client, pessoa, project_id, atende_pta=True)
    agora = comum.agora_utc()
    ate = agora + timedelta(days=30)
    if projeto.get("subarea") == ritos.SUBAREA:
        linhas = comum.ler(lambda: client.table(ritos.TABELA).select("id, titulo, tipo, inicio, online, dia_inteiro, cancelado").eq("project_id", project_id)
                           .in_("tipo", ["cliente", "review"]).gte("inicio", agora.isoformat()).lte("inicio", ate.isoformat()))
        vivas = sorted((l for l in linhas if not l.get("cancelado")), key=lambda l: comum.dt(l["inicio"]))
        codigo = comum.ler(lambda: client.table("projects").select("codigo_agenda").eq("id", project_id))
        return {"cobertura": "agenda" if codigo and codigo[0].get("codigo_agenda") else "sem_codigo", "reuniao": {
            "titulo": vivas[0]["titulo"], "tipo": vivas[0]["tipo"], "inicio": vivas[0]["inicio"], "online": bool(vivas[0].get("online")), "dia_inteiro": bool(vivas[0].get("dia_inteiro"))} if vivas else None}
    hoje = agora.astimezone(comum.FUSO).date()
    linhas = comum.ler(lambda: client.table("produto_eventos").select("id, data, hora, titulo").eq("project_id", project_id).eq("tipo", "cliente")
                       .gte("data", hoje.isoformat()).lte("data", ate.date().isoformat()))
    proxima = min(linhas, key=lambda l: (str(l["data"]), str(l.get("hora") or "")), default=None)
    return {"cobertura": "agenda", "reuniao": {
        "titulo": proxima["titulo"], "tipo": "cliente", "online": False, "dia_inteiro": not proxima.get("hora"),
        "inicio": f"{proxima['data']}T{proxima['hora']}-03:00" if proxima.get("hora") else str(proxima["data"])} if proxima else None}


@router.get("/projetos/{project_id}/ultimos")
def ultimos(project_id: str, pessoa: dict = Depends(require_role("lider"))) -> dict:
    """Último registro do projeto e último contato do CS com o cliente."""
    client = get_client()
    projeto = _projeto(client, pessoa, project_id, atende_pta=True)
    hoje = comum.agora_utc().astimezone(comum.FUSO).date()
    return {"registro": contato.ultimo_registro(client, project_id), "contato": contato.ultimo_contato(client, project_id, hoje),
            "encerramento": contato.encerramento(client, projeto, hoje)}


def _estado(client, project_id: str) -> tuple[str, str | None]:
    linhas = client.table(comum.ESTADO).select("agendado_para, iniciado_em, resultado, erro_codigo").eq("project_id", project_id).execute().data
    if not linhas:
        return "pronto", None
    l = linhas[0]
    # Com falha anterior, a nova tentativa marcada não esconde o aviso.
    if l.get("iniciado_em") or (l.get("agendado_para") and l.get("resultado") != "falhou"):
        return "processando", None
    return l.get("resultado") or "pronto", l.get("erro_codigo")


@router.get("/projetos/{project_id}/situacao")
def ver_situacao(project_id: str, pessoa: dict = Depends(require_role("lider"))) -> dict:
    client = get_client()
    _projeto(client, pessoa, project_id)
    try:
        ultimo = retrato.ultimo(client, project_id)
        estado, erro = _estado(client, project_id)
        usadas = modelo.chamadas_de_hoje(client, project_id, comum.agora_utc(), manual=True)
    except Exception as exc:  # noqa: BLE001
        raise comum.traduzir(exc)
    return {
        "retrato": _retrato_para_tela(ultimo) if ultimo else None, "estado": estado, "erro_codigo": erro,
        "atualizacoes_restantes": max(0, comum.MAX_MANUAIS_DIA - usadas),
    }


def _retrato_para_tela(r: dict) -> dict:
    return {"id": r["id"], "gatilho": r["gatilho"], "gerado_em": r["gerado_em"], "fase": r["fase"], **r["retrato"]}


@router.post("/projetos/{project_id}/situacao/atualizar", status_code=202)
@limiter.limit(GEMINI_RATE_LIMIT)
def atualizar_agora(request: Request, response: Response, project_id: str, tarefas: BackgroundTasks,
                    pessoa: dict = Depends(require_role("lider"))) -> dict:
    """Botão "Atualizar agora": escreve um retrato mesmo sem mudança, até o teto do dia."""
    client = get_client()
    _projeto(client, pessoa, project_id)
    try:
        modelo.exigir_folga(client, project_id, comum.agora_utc(), manual=True)
        gatilhos.marcar(client, project_id, "manual", timedelta())
    except modelo.TetoAtingido:
        raise HTTPException(status_code=429, detail=f"Este projeto já foi atualizado {comum.MAX_MANUAIS_DIA} vezes hoje. Tente de novo amanhã.")
    except Exception as exc:  # noqa: BLE001
        raise comum.traduzir(exc)
    tarefas.add_task(fila.processar_projeto, project_id)
    return {"estado": "processando"}


# ---------------------------------------------------------------- cronologia

def _destaques(e: dict) -> dict:
    """O que vale levar para a cronologia, com os mesmos nomes para transcrição e documento."""
    feedback = e.get("feedback_do_cliente") or {}
    pedidos = [p["descricao"] for p in e.get("pedidos_do_cliente") or []]
    return {
        "sinal_satisfacao": e.get("sinal_satisfacao") or feedback.get("sinal_satisfacao"),
        "elogios": [*(e.get("elogios") or []), *(feedback.get("elogios") or [])][:5],
        "preocupacoes": [*(e.get("preocupacoes_do_cliente") or []), *(feedback.get("preocupacoes") or [])][:5],
        "pedidos": [*pedidos, *(feedback.get("pedidos") or [])][:5],
        "pendencias": [p["descricao"] + (f" ({p['responsavel']})" if p.get("responsavel") else "") for p in e.get("riscos_e_pendencias") or []][:8],
        "decisoes": (e.get("decisoes") or [])[:5],
    }


@router.get("/projetos/{project_id}/cronologia")
def ver_cronologia(project_id: str, limite: int = Query(20, ge=1, le=100), inicio: int = Query(0, ge=0, le=5000),
                   pessoa: dict = Depends(require_role("lider"))) -> dict:
    """Retratos, extrações e perguntas respondidas, do mais recente para o mais antigo."""
    client = get_client()
    _projeto(client, pessoa, project_id)
    ate = inicio + limite + 1

    def recentes(tabela: str, colunas: str, quando: str, **filtros) -> list[dict]:
        consulta = client.table(tabela).select(colunas).eq("project_id", project_id)
        for coluna, valor in filtros.items():
            consulta = consulta.in_(coluna, valor)
        return consulta.order(quando, desc=True).limit(ate).execute().data or []

    try:
        itens = [{"tipo": "retrato", "data": r["gerado_em"], "retrato": _retrato_para_tela(r)} for r in recentes(comum.RETRATOS, retrato.COLUNAS, "gerado_em")]
        extracoes = (client.table(comum.EXTRACOES).select(extracao.COLUNAS).eq("project_id", project_id).eq("estado", "pronto")
                     .in_("origem", ["cs_documento", "contrato_projeto", drive.ORIGEM]).execute().data or [])
        perguntas_feitas = recentes(comum.PERGUNTAS, perguntas.COLUNAS, "respondida_em", estado=["confirmada", "descartada"])
        docs = {d["id"]: d for d in client.table("cs_documentos").select("id, titulo, categoria, tipo, data_reuniao, created_at").eq("project_id", project_id).execute().data or []}
        docs |= {a["id"]: {"titulo": a["nome"], "created_at": a["modificado_em"], "categoria": drive.classificar(a)[0]} for a in drive.arquivos(client, project_id)}
        contratos = {d["id"]: d for d in comum.ler(lambda: client.table("projeto_documentos_contrato").select("id, tipo, created_at").eq("project_id", project_id))}
    except Exception as exc:  # noqa: BLE001
        raise comum.traduzir(exc)
    for e in extracoes:
        if not e.get("extracao"):  # onboarding confirmado: só alimenta os campos
            continue
        if e["origem"] == drive.ORIGEM and e["documento_id"] not in docs:
            continue  # saiu da pasta
        doc = docs.get(e["documento_id"]) or contratos.get(e["documento_id"]) or {}
        # Entra no dia do fato, não no dia em que o agente leu: um repasse antigo fica no lugar dele.
        quando = doc.get("data_reuniao") or e["extracao"].get("data_do_conteudo") or doc.get("created_at") or e["extraido_em"]
        try:
            comum.dt(quando)
        except ValueError:  # a data do conteúdo vem do modelo
            quando = doc.get("created_at") or e["extraido_em"]
        itens.append({"tipo": "extracao", "data": quando, "extracao": {
            "documento_id": e["documento_id"], "titulo": doc.get("titulo") or f"{'PRD' if doc.get('tipo') == 'prd' else 'Contrato'} da criação do projeto",
            "categoria": doc.get("categoria") or "referencia", "resumo": e["extracao"].get("resumo"), **_destaques(e["extracao"])}})
    itens += [{"tipo": "pergunta", "data": p["respondida_em"], "pergunta": {k: p[k] for k in ("id", "tipo", "pergunta", "evidencia", "estado", "observacao")}} for p in perguntas_feitas]
    itens.sort(key=lambda i: comum.dt(i["data"]), reverse=True)
    return {"itens": itens[inicio:inicio + limite], "tem_mais": len(itens) > inicio + limite}


# ---------------------------------------------------------------- campos do onboarding

class CamposUpdate(BaseModel):
    definicao_sucesso: Optional[str] = Field(None, max_length=campos.MAX_VALOR)
    como_medir: Optional[str] = Field(None, max_length=campos.MAX_VALOR)
    cadencia_reunioes: Optional[str] = Field(None, max_length=campos.MAX_VALOR)


def _campos_para_tela(client, project_id: str) -> dict:
    salvos = campos.ler(client, project_id)
    return {nome: {k: salvos[nome].get(k) for k in ("valor", "origem", "fonte_tipo", "fonte_data", "atualizado_em")} if nome in salvos else None for nome in campos.NOMES}


@router.get("/projetos/{project_id}/campos")
def ver_campos(project_id: str, pessoa: dict = Depends(require_role("lider"))) -> dict:
    client = get_client()
    _projeto(client, pessoa, project_id)
    try:
        return _campos_para_tela(client, project_id)
    except Exception as exc:  # noqa: BLE001
        raise comum.traduzir(exc)


@router.patch("/projetos/{project_id}/campos")
def editar_campos(project_id: str, body: CamposUpdate, pessoa: dict = Depends(require_role("lider"))) -> dict:
    """Só os campos enviados mudam. A partir daqui o agente não mexe mais neles."""
    client = get_client()
    _projeto(client, pessoa, project_id)
    try:
        campos.editar(client, project_id, {k: v or "" for k, v in body.model_dump(exclude_unset=True).items()}, pessoa.get("id"))
        return _campos_para_tela(client, project_id)
    except Exception as exc:  # noqa: BLE001
        raise comum.traduzir(exc)


@router.post("/projetos/{project_id}/campos/{campo}/agente")
def devolver_campo(project_id: str, campo: Campo, pessoa: dict = Depends(require_role("lider"))) -> dict:
    """"Deixar o agente preencher": volta ao que está na última extração do onboarding."""
    client = get_client()
    _projeto(client, pessoa, project_id)
    try:
        campos.devolver_ao_agente(client, project_id, campo, extracao.onboarding_atual(client, project_id))
        return _campos_para_tela(client, project_id)
    except Exception as exc:  # noqa: BLE001
        raise comum.traduzir(exc)


# ---------------------------------------------------------------- perguntas

def _pergunta_para_tela(p: dict) -> dict:
    return {k: p.get(k) for k in ("id", "tipo", "referencia_tipo", "referencia_id", "pergunta", "evidencia", "estado", "respondida_em", "observacao", "created_at")}


@router.get("/projetos/{project_id}/perguntas")
def listar_perguntas(project_id: str, estado: Optional[Literal["pendente", "confirmada", "descartada"]] = None,
                     pessoa: dict = Depends(require_role("lider"))) -> list[dict]:
    client = get_client()
    _projeto(client, pessoa, project_id)
    try:
        return [_pergunta_para_tela(p) for p in perguntas.listar(client, project_id, estado)]
    except Exception as exc:  # noqa: BLE001
        raise comum.traduzir(exc)


class Resposta(BaseModel):
    resposta: Literal["confirmada", "descartada"]
    observacao: Optional[str] = Field(None, max_length=1000)


@router.post("/perguntas/{pergunta_id}/responder")
def responder_pergunta(pergunta_id: str, body: Resposta, pessoa: dict = Depends(require_role("lider"))) -> dict:
    _uuid(pergunta_id, "Pergunta não encontrada")
    client = get_client()
    try:
        linhas = client.table(comum.PERGUNTAS).select(perguntas.COLUNAS).eq("id", pergunta_id).execute().data
    except Exception as exc:  # noqa: BLE001
        raise comum.traduzir(exc)
    if not linhas:
        raise HTTPException(status_code=404, detail="Pergunta não encontrada")
    _projeto(client, pessoa, linhas[0]["project_id"])
    try:
        salva = perguntas.responder(client, linhas[0], body.resposta, body.observacao, pessoa.get("id"))
    except Exception as exc:  # noqa: BLE001
        raise comum.traduzir(exc)
    gatilhos.agendar(client, linhas[0]["project_id"], "pergunta_respondida")
    return _pergunta_para_tela(salva)


# ---------------------------------------------------------------- contrato e oportunidades

def _oportunidade_para_tela(o: dict, nomes: dict[str, str]) -> dict:
    return {**{k: o.get(k) for k in ("id", "titulo", "origem", "padrao", "fatos", "interpretacao", "dor", "ganho", "oportunidade", "pergunta_ao_cliente",
                                     "confianca", "tipo_sugerido", "impactados", "quem_impacta", "estado", "observacao", "respondida_em", "created_at")}, "projeto": nomes.get(o["project_id"])}


@router.get("/projetos/{project_id}/oportunidades")
def ver_oportunidades(project_id: str, pessoa: dict = Depends(require_role("lider"))) -> dict:
    """Como o contrato define o escopo e as oportunidades do cliente, somando todos os projetos dele."""
    client = get_client()
    _projeto(client, pessoa, project_id)
    try:
        projeto = client.table("projects").select(comum.COLUNAS_PROJETO).eq("id", project_id).execute().data[0]
        projetos = oportunidades.projetos_do_cliente(client, projeto)
        nomes = {p["id"]: p["name"].strip() for p in projetos}
        analise = oportunidades.ultima_analise(client, list(nomes))
        contrato = escopo.fontes_de_escopo(client, projeto).contrato
        itens = [_oportunidade_para_tela(o, nomes) for o in oportunidades.listar(client, list(nomes))]
    except Exception as exc:  # noqa: BLE001
        raise comum.traduzir(exc)
    return {
        "contrato": {k: contrato.get(k) for k in ("modalidade_escopo", "vigencia_inicio", "vigencia_fim", "duracao_meses", "trecho_evidencia", "fonte_tipo")} if contrato else None,
        "projetos": list(nomes.values()), "analisado_em": analise["gerado_em"] if analise else None, "lacunas": analise["lacunas"] if analise else [], "itens": itens}


class RespostaOportunidade(BaseModel):
    estado: Literal["sugerida", "validada", "confirmada", "descartada"]
    observacao: Optional[str] = Field(None, max_length=1000)


@router.patch("/oportunidades/{oportunidade_id}")
def responder_oportunidade(oportunidade_id: str, body: RespostaOportunidade, pessoa: dict = Depends(require_role("lider"))) -> dict:
    """validada: o gerente concorda. confirmada: o cliente disse que a dor existe. descartada: não volta a ser sugerida."""
    _uuid(oportunidade_id, "Oportunidade não encontrada")
    client = get_client()
    try:
        linhas = client.table(comum.OPORTUNIDADES).select("id, project_id").eq("id", oportunidade_id).execute().data
    except Exception as exc:  # noqa: BLE001
        raise comum.traduzir(exc)
    if not linhas:
        raise HTTPException(status_code=404, detail="Oportunidade não encontrada")
    _projeto(client, pessoa, linhas[0]["project_id"])
    try:
        salva = oportunidades.responder(client, oportunidade_id, body.estado, body.observacao, pessoa.get("id"))
        nome = client.table("projects").select("id, name").eq("id", linhas[0]["project_id"]).execute().data[0]["name"].strip()
    except Exception as exc:  # noqa: BLE001
        raise comum.traduzir(exc)
    return _oportunidade_para_tela(salva, {linhas[0]["project_id"]: nome})


# ---------------------------------------------------------------- extrações

@router.get("/projetos/{project_id}/extracoes")
def listar_extracoes(project_id: str, pessoa: dict = Depends(require_role("lider"))) -> list[dict]:
    """Só a situação de cada documento do CS; o conteúdo vem ao abrir um deles."""
    client = get_client()
    _projeto(client, pessoa, project_id)
    try:
        linhas = client.table(comum.EXTRACOES).select("origem, documento_id, estado, truncado").eq("project_id", project_id).eq("origem", "cs_documento").execute().data or []
    except Exception as exc:  # noqa: BLE001
        raise comum.traduzir(exc)
    return [{"documento_id": l["documento_id"], "estado": l["estado"], "truncado": bool(l.get("truncado"))} for l in linhas]


@router.get("/documentos/{doc_id}/extracao")
def ver_extracao(doc_id: str, pessoa: dict = Depends(require_role("lider"))) -> dict:
    _uuid(doc_id, "Documento não encontrado")
    client = get_client()
    doc = client.table("cs_documentos").select("id, project_id").eq("id", doc_id).execute().data
    if not doc:
        raise HTTPException(status_code=404, detail="Documento não encontrado")
    _projeto(client, pessoa, doc[0]["project_id"])
    try:
        linhas = client.table(comum.EXTRACOES).select(extracao.COLUNAS).eq("origem", "cs_documento").eq("documento_id", doc_id).execute().data
    except Exception as exc:  # noqa: BLE001
        raise comum.traduzir(exc)
    if not linhas:
        return {"documento_id": doc_id, "estado": "processando", "truncado": False, "extracao": None, "extracao_onboarding": None, "extraido_em": None}
    return {**{k: linhas[0].get(k) for k in ("documento_id", "estado", "truncado", "extracao", "extracao_onboarding", "extraido_em")},
            "destaques": _destaques(linhas[0].get("extracao") or {})}
