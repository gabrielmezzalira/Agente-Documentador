from dotenv import load_dotenv
load_dotenv()

import logging
import os
from contextlib import asynccontextmanager

from fastapi import BackgroundTasks, Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from core.observability import (
    MENSAGEM_ERRO_INTERNO,
    REQUEST_ID_HEADER,
    encerrar_contexto_requisicao,
    iniciar_contexto_requisicao,
    normalizar_request_id,
    registrar_excecao,
    registrar_resposta,
)
from core.rate_limit import limiter
from core.security import require_app_key, require_discovery_key, require_painel_key
from routers import projects, ingest, generate, ingestions, search, sprints, sprint_docs, export, commit_ingest, enrich, funcionalidades, painel, revisao_ingest, composer, boletins, sprint_funcionalidades, operacionais, tasks, metricas, auth, performance, avaliacoes, pontuacao, metodologia, solicitacoes, pessoas, settings, github_integration, discovery_ingest, discovery, classificador, metas, acompanhamento, propostas, painel_leitura, task_anexos, fotos, backlog, cs
from routers import produto
from routers import agenda
from routers import onboarding
from routers import perfil
from routers import salas
from routers import projeto_contrato
from routers import ritos
from routers import relatorios
from routers import cs_agente
from routers import oportunidades
from services.gemini_key import (
    GeminiApiKeyInvalid,
    GeminiApiKeyNotConfigured,
    GeminiApiKeyStorageError,
)
from services.notification_checker import check_and_send_notifications
from services.ritos_avisos import verificar_ritos
from services.cs_agente import drive as drive_cs, fila as fila_cs, oportunidades as oportunidades_cs
from services.cs_agente.comum import FUSO
from services.classificador_aprendizado import recalcular_diario
from services.classificador_ciclo import reclassificar_provisorias
from services.travamento_checker import check_travamento_automatico
from services.auth import get_current_pessoa, require_leitura_gestao, require_not_operacional

logging.basicConfig(level=logging.INFO)

from mcp_remoto.servidor import montar as montar_mcp

_mcp = None  # preenchido no fim do arquivo, depois de todas as rotas

_scheduler = AsyncIOScheduler()


@asynccontextmanager
async def lifespan(app: FastAPI):
    _scheduler.add_job(check_and_send_notifications, "interval", hours=1, id="sprint_notifications")
    _scheduler.add_job(verificar_ritos, "interval", hours=1, id="ritos_da_agenda")
    _scheduler.add_job(check_travamento_automatico, "interval", hours=24, id="task_travamento_check")
    _scheduler.add_job(reclassificar_provisorias, "interval", minutes=10, id="classificador_provisorias")
    _scheduler.add_job(recalcular_diario, "interval", hours=24, id="classificador_recalculo_diario")
    _scheduler.add_job(fila_cs.processar_fila, "interval", minutes=1, id="cs_agente_fila")
    _scheduler.add_job(drive_cs.verificar_pastas, "interval", hours=1, id="cs_agente_drive")
    _scheduler.add_job(fila_cs.rodada_diaria, "cron", hour=3, minute=17, timezone=FUSO, misfire_grace_time=3600, id="cs_agente_rodada_diaria")
    _scheduler.add_job(oportunidades_cs.rodada_mensal, "cron", day=1, hour=4, minute=23, timezone=FUSO, misfire_grace_time=3600, id="cs_oportunidades_mensal")
    _scheduler.start()
    if _mcp is not None:
        async with _mcp.session_manager.run():
            yield
    else:
        yield
    _scheduler.shutdown()


def _flag_habilitada(nome: str, padrao: str) -> bool:
    return os.environ.get(nome, padrao).strip().lower() in {"1", "true", "yes", "on"}


# Local fica ligada para o time explorar a API; produção deve subir com
# API_DOCS_ENABLED=false para não publicar o mapa completo de rotas e schemas.
API_DOCS_ENABLED = _flag_habilitada("API_DOCS_ENABLED", "true")

app = FastAPI(
    title="DocuData API",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs" if API_DOCS_ENABLED else None,
    redoc_url="/redoc" if API_DOCS_ENABLED else None,
    openapi_url="/openapi.json" if API_DOCS_ENABLED else None,
)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)


@app.exception_handler(GeminiApiKeyNotConfigured)
async def gemini_key_not_configured_handler(request: Request, exc: GeminiApiKeyNotConfigured):
    return JSONResponse(
        status_code=422,
        content={
            "detail": "A chave Gemini da aplicação ainda não está configurada. Configure-a em Configurações antes de usar recursos de IA."
        },
    )


@app.exception_handler(GeminiApiKeyInvalid)
async def gemini_key_invalid_handler(request: Request, exc: GeminiApiKeyInvalid):
    return JSONResponse(status_code=422, content={"detail": "A chave Gemini não pode estar vazia."})


@app.exception_handler(GeminiApiKeyStorageError)
async def gemini_key_storage_handler(request: Request, exc: GeminiApiKeyStorageError):
    return JSONResponse(
        status_code=500,
        content={"detail": "Não foi possível acessar a configuração segura do Gemini."},
    )


try:
    max_upload_mb = int(os.environ.get("MAX_UPLOAD_MB", "20"))
except ValueError as exc:
    raise RuntimeError("MAX_UPLOAD_MB deve ser um inteiro positivo") from exc
if max_upload_mb < 1:
    raise RuntimeError("MAX_UPLOAD_MB deve ser um inteiro positivo")
max_upload_bytes = max_upload_mb * 1024 * 1024

_frontend_url = os.environ.get("FRONTEND_URL", "http://localhost:3000")
allowed_origins = {
    origin.strip()
    for origin in os.environ.get("ALLOWED_ORIGINS", "").split(",")
    if origin.strip()
}
allowed_origins.add(_frontend_url.rstrip("/"))
if "*" in allowed_origins:
    raise RuntimeError("ALLOWED_ORIGINS não pode conter '*'")

app.add_middleware(
    CORSMiddleware,
    allow_origins=sorted(allowed_origins),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=[REQUEST_ID_HEADER],
)


@app.middleware("http")
async def reject_oversized_request(request: Request, call_next):
    content_length = request.headers.get("Content-Length")
    if content_length:
        try:
            request_size = int(content_length)
        except ValueError:
            request_size = None
        if request_size is not None and request_size > max_upload_bytes:
            return JSONResponse(
                status_code=413,
                content={"detail": f"Upload excede o limite de {max_upload_mb} MB"},
            )

    # Streams sem Content-Length seguem sem bloqueio; leitura em chunks fica fora desta implementação.
    return await call_next(request)


@app.middleware("http")
async def correlacionar_requisicao(request: Request, call_next):
    """Atribui (ou reaproveita) o `X-Request-ID` e devolve no response."""
    request_id = normalizar_request_id(request.headers.get(REQUEST_ID_HEADER))
    request.scope.setdefault("state", {})["request_id"] = request_id
    token = iniciar_contexto_requisicao(request_id, request.method, request.url.path)
    try:
        response = await call_next(request)
        response.headers[REQUEST_ID_HEADER] = request_id
        registrar_resposta(request_id, request.method, request.url.path, response.status_code)
        return response
    finally:
        encerrar_contexto_requisicao(token)


@app.exception_handler(Exception)
async def _erro_nao_tratado(request: Request, exc: Exception):
    """Sem isso, qualquer exceção não tratada em qualquer rota escapa da
    ExceptionMiddleware do FastAPI e o navegador reporta "bloqueado por CORS"
    mesmo o servidor estando configurado corretamente, escondendo o erro real
    de quem está debugando pelo DevTools.

    O corpo devolve apenas mensagem genérica + `request_id`: interpolar a
    exceção aqui já vazou nome de tabela, URL interna e trecho de payload para
    o navegador. O detalhe real fica no log, correlacionado pelo mesmo id."""
    request_id = registrar_excecao(request, exc)
    return JSONResponse(
        status_code=500,
        content={"detail": MENSAGEM_ERRO_INTERNO, "request_id": request_id},
        headers={REQUEST_ID_HEADER: request_id},
    )


app_key = [Depends(require_app_key)]
authenticated = [Depends(get_current_pessoa)]
restricted = [Depends(require_not_operacional)]
leitura_gestao = [Depends(require_leitura_gestao)]
discovery_service = [Depends(require_discovery_key)]
painel_service = [Depends(require_painel_key)]

app.include_router(auth.router)
app.include_router(painel_leitura.router, dependencies=painel_service)
app.include_router(projects.router, dependencies=authenticated)
app.include_router(projeto_contrato.router, dependencies=authenticated)
app.include_router(ritos.router, dependencies=authenticated)
app.include_router(relatorios.router, dependencies=authenticated)
app.include_router(sprints.router, dependencies=authenticated)
app.include_router(sprint_docs.router, dependencies=authenticated)
app.include_router(ingest.router, dependencies=authenticated)
app.include_router(generate.router, dependencies=authenticated)
app.include_router(ingestions.router, dependencies=authenticated)
app.include_router(search.router, dependencies=authenticated)
app.include_router(export.router, dependencies=authenticated)
# O hook legado autentica pela chave da aplicação e não possui cookie de usuário.
app.include_router(commit_ingest.router, dependencies=app_key)
app.include_router(enrich.router, dependencies=authenticated)
app.include_router(funcionalidades.router, dependencies=authenticated)
app.include_router(painel.router, dependencies=leitura_gestao)
app.include_router(revisao_ingest.router, dependencies=app_key)
app.include_router(discovery_ingest.router, dependencies=discovery_service)
app.include_router(discovery.router, dependencies=authenticated)
app.include_router(classificador.router, dependencies=authenticated)
app.include_router(metas.router, dependencies=authenticated)
app.include_router(acompanhamento.router, dependencies=authenticated)
# Área de CS: só líder/owner (cada rota exige); tabelas e bucket próprios, separados da operação.
app.include_router(cs.router, dependencies=authenticated)
app.include_router(cs_agente.router, dependencies=authenticated)
app.include_router(oportunidades.router, dependencies=authenticated)
app.include_router(composer.router, dependencies=authenticated)
app.include_router(boletins.router, dependencies=authenticated)
app.include_router(sprint_funcionalidades.router, dependencies=authenticated)
app.include_router(operacionais.router, dependencies=authenticated)
app.include_router(tasks.router, dependencies=authenticated)
app.include_router(task_anexos.router, dependencies=authenticated)
app.include_router(fotos.router, dependencies=authenticated)
app.include_router(backlog.router, dependencies=authenticated)
app.include_router(produto.router, dependencies=authenticated)
app.include_router(onboarding.router, dependencies=authenticated)
app.include_router(agenda.router, dependencies=authenticated)
app.include_router(perfil.router, dependencies=authenticated)
app.include_router(metricas.router, dependencies=leitura_gestao)
app.include_router(avaliacoes.router, dependencies=restricted)
app.include_router(pontuacao.router, dependencies=authenticated)
app.include_router(performance.router)
app.include_router(metodologia.router, dependencies=authenticated)
app.include_router(solicitacoes.router, dependencies=authenticated)
app.include_router(propostas.router, dependencies=authenticated)
app.include_router(pessoas.router, dependencies=authenticated)
app.include_router(salas.router, dependencies=authenticated)
app.include_router(settings.router, dependencies=restricted)
app.include_router(github_integration.router, dependencies=restricted)

# O GitHub usa state assinado ou HMAC do corpo bruto, sem credenciais do navegador.
app.include_router(github_integration.public_router)


@app.get("/health")
async def health():
    """Health check endpoint — returns ok without hitting Supabase or Gemini."""
    return {"status": "ok"}


@app.post("/notifications/check", dependencies=restricted)
async def trigger_notification_check(background_tasks: BackgroundTasks):
    """Dispara manualmente o check de notificações (uso em testes). Retorna imediatamente."""
    background_tasks.add_task(check_and_send_notifications)
    return {"status": "ok", "message": "Check iniciado em background — veja os logs do Railway para detalhes."}


@app.post("/tasks/travamento/check", dependencies=restricted)
async def trigger_travamento_check(background_tasks: BackgroundTasks):
    """Dispara manualmente o check de travamento automático (uso em testes). Retorna imediatamente."""
    background_tasks.add_task(check_travamento_automatico)
    return {"status": "ok", "message": "Check de travamento automático iniciado em background — veja os logs do Railway para detalhes."}

# Tem que ser a última linha: o mount em "/" captura tudo o que for registrado depois.
_mcp = montar_mcp(app)
