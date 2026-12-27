"""MCP do DocuData por pessoa: conector do Claude montado dentro do backend.
Cada pessoa entra com a própria conta e só vê e faz o que o site deixa."""
import os

from mcp.server.auth.settings import AuthSettings, ClientRegistrationOptions, RevocationOptions
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings

from mcp_remoto import chamada, consentimento, ferramentas_acoes, ferramentas_leitura
from mcp_remoto.provedor import ESCOPO, ProvedorDocuData
from services.acesso import DIRETORIA

SO_LIDERANCA = {"performance", "historico_pessoa", "acompanhamento", "historico_avaliacoes"}
# Quem só observa não vê as ferramentas que alteram (o site recusaria de qualquer jeito).
ACOES = {f.__name__ for f in ferramentas_acoes.ACOES + ferramentas_acoes.SENSIVEIS}

INSTRUCOES = (
    "DocuData do CITi, com a conta de quem conectou: você vê e faz só o que essa pessoa faz no site. "
    "Comece por `meus_projetos`, que mostra o papel da pessoa em cada projeto (gerente ou operacional). "
    "Projetos aceitam nome ou id; sprints aceitam o número. Dailies, planning, review, retro e atas "
    "estão em `documentacao`. Ações marcadas como sensíveis devolvem primeiro uma prévia com um "
    "`codigo_confirmacao`: mostre a prévia à pessoa e só chame de novo com `confirmacao` se ela aceitar."
)


def habilitado() -> bool:
    return os.environ.get("MCP_HABILITADO", "false").strip().lower() in {"1", "true", "yes", "on"}


class ServidorDocuData(MCPServer):
    async def list_tools(self):
        ferramentas = await super().list_tools()
        try:
            cargo = chamada.pessoa_atual()["cargo"]
        except ToolError:
            cargo = None
        if cargo in ("lider", "owner"):
            return ferramentas
        if cargo in DIRETORIA:
            escondidas = ACOES
        elif cargo == "operacoes":
            escondidas = ACOES | (SO_LIDERANCA & {"historico_avaliacoes"})
        else:
            escondidas = SO_LIDERANCA
        return [f for f in ferramentas if f.name not in escondidas]


def criar_servidor() -> ServidorDocuData:
    url = os.environ.get("MCP_URL_PUBLICA", "").strip().rstrip("/")
    if not url:
        raise RuntimeError("MCP_HABILITADO está ligado, mas falta a variável MCP_URL_PUBLICA "
                           "(a URL pública do backend, ex.: https://docudata-backend.up.railway.app).")
    if "://" not in url:  # o painel do Railway mostra o domínio sem esquema e é fácil colar assim
        url = f"https://{url}"
    frontend = os.environ.get("FRONTEND_URL", "http://localhost:3000")
    srv = ServidorDocuData(
        name="DocuData",
        instructions=INSTRUCOES,
        auth_server_provider=ProvedorDocuData(frontend),
        auth=AuthSettings(
            issuer_url=url,
            resource_server_url=f"{url}/mcp",
            client_registration_options=ClientRegistrationOptions(enabled=True, valid_scopes=[ESCOPO], default_scopes=[ESCOPO]),
            revocation_options=RevocationOptions(enabled=True),
            required_scopes=[ESCOPO],
        ),
    )
    ferramentas_leitura.registrar(srv)
    ferramentas_acoes.registrar(srv)
    return srv


def montar(app) -> ServidorDocuData | None:
    """Chame depois de todas as rotas: o sub-app vai em "/" e só recebe o que o FastAPI não atendeu."""
    if not habilitado():
        return None
    srv = criar_servidor()
    chamada.configurar(app)
    app.include_router(consentimento.router)
    sub = srv.streamable_http_app(
        streamable_http_path="/mcp",
        stateless_http=True,
        json_response=True,
        # Atrás do proxy do Railway o Host é o domínio público; a proteção contra DNS rebinding é para servidor local.
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )
    app.mount("/", sub)
    return srv
