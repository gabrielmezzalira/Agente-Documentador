import httpx
from supabase import ClientOptions, create_client, Client
import os

_clientes: dict[tuple[str, str], Client] = {}


def get_client() -> Client:
    """Cliente Supabase compartilhado pelo processo.

    Lê SUPABASE_URL e SUPABASE_SERVICE_KEY de os.environ na hora da chamada, não
    na importação — as variáveis podem ainda não ter sido carregadas.

    O cliente é reaproveitado: criar um por chamada abria uma conexão TLS nova a
    cada consulta (cerca de 70 ms de rede cada), e era o maior custo de qualquer
    rota com várias consultas. Reaproveitar mantém a conexão aberta (keep-alive)."""
    chave = (os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_KEY"])
    cliente = _clientes.get(chave)
    if cliente is None:
        # HTTP/1.1 com pool de conexões: o HTTP/2 multiplexa tudo numa conexão só e
        # falha de forma intermitente quando várias threads (consultas em paralelo,
        # rotas síncronas) usam o mesmo cliente.
        http = httpx.Client(http2=False, timeout=120.0, limits=httpx.Limits(max_connections=40, max_keepalive_connections=20, keepalive_expiry=30.0))
        cliente = _clientes[chave] = create_client(*chave, options=ClientOptions(httpx_client=http))
    return cliente
