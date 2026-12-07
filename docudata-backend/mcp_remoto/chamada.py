"""As ferramentas do MCP remoto chamam as rotas do próprio backend, em processo,
com a sessão da pessoa: o que o site recusa, o Claude também não consegue."""
from typing import Any

import httpx
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.mcpserver.exceptions import ToolError

from services.auth import COOKIE_NAME, criar_jwt
from services.supabase_client import get_client

SUBAREAS = ("dados", "dev", "pta")
MSG_401 = "Sua conexão expirou; reconecte o DocuData no Claude."
MSG_500 = "Deu erro no DocuData; confira no site antes de tentar de novo."

_app = None


def configurar(app) -> None:
    global _app
    _app = app


def pessoa_atual() -> dict:
    """O cargo vem sempre do banco: mudou de cargo ou saiu, a próxima chamada já reflete."""
    token = get_access_token()
    if token is None or not token.subject:
        raise ToolError(MSG_401)
    linhas = get_client().table("pessoa").select("id, email, nome, cargo").eq("id", token.subject).execute().data
    if not linhas:
        raise ToolError(MSG_401)
    return linhas[0]


def autor(pessoa: dict) -> str:
    return f"{pessoa['nome']} (via Claude)"


def _mensagem(resp) -> str:
    if resp.status_code == 401:
        return MSG_401
    if resp.status_code >= 500:
        return MSG_500
    try:
        detalhe = resp.json().get("detail")
    except (ValueError, AttributeError):
        detalhe = None
    if isinstance(detalhe, list):
        detalhe = "; ".join(f"{'.'.join(str(p) for p in d.get('loc', [])[1:])}: {d.get('msg')}" for d in detalhe)
    if resp.status_code == 404 and (not detalhe or detalhe == "Not Found"):
        return "Não encontrei isso no DocuData."
    return detalhe or f"O DocuData recusou o pedido ({resp.status_code})."


async def chamar(metodo: str, caminho: str, *, pessoa: dict, params: dict | None = None,
                 json: Any = None, data: dict | None = None, files: dict | None = None) -> Any:
    sessao = criar_jwt(pessoa["id"], pessoa["email"], pessoa["cargo"])
    # client = pessoa: o rate limit das rotas que chamam o Gemini conta por pessoa, não um balde só para o MCP.
    transporte = httpx.ASGITransport(app=_app, client=(f"mcp:{pessoa['id']}", 0))
    async with httpx.AsyncClient(transport=transporte, base_url="http://docudata.interno",
                                 cookies={COOKIE_NAME: sessao}, timeout=180) as c:
        resp = await c.request(metodo, caminho, json=json, data=data, files=files,
                               params={k: v for k, v in (params or {}).items() if v is not None})
    if resp.status_code >= 400:
        raise ToolError(_mensagem(resp))
    if resp.status_code == 204 or not resp.content:
        return None
    return resp.json()


async def projeto(pessoa: dict, nome_ou_id: str) -> dict:
    todos: list[dict] = []
    for subarea in SUBAREAS:
        todos += await chamar("GET", "/projects", pessoa=pessoa, params={"subarea": subarea})
    alvo = nome_ou_id.strip().casefold()
    achados = [p for p in todos if p["id"] == nome_ou_id or p["name"].casefold() == alvo] \
        or [p for p in todos if alvo in p["name"].casefold()]
    if len(achados) == 1:
        return achados[0]
    if not achados:
        raise ToolError(f"Não encontrei projeto com o nome ou id '{nome_ou_id}'. Use meus_projetos para ver a lista.")
    opcoes = "; ".join(f"{p['name']} (id {p['id']})" for p in achados)
    raise ToolError(f"Mais de um projeto bate com '{nome_ou_id}': {opcoes}. Diga qual.")


async def sprint(pessoa: dict, project_id: str, numero_ou_id: int | str) -> dict:
    for s in await chamar("GET", f"/projects/{project_id}/sprints", pessoa=pessoa):
        if s["id"] == str(numero_ou_id) or str(s.get("numero")) == str(numero_ou_id):
            return s
    raise ToolError(f"Não encontrei a sprint {numero_ou_id} nesse projeto.")


async def meu_operacional_id(pessoa: dict, project_id: str) -> str | None:
    for op in await chamar("GET", f"/operacionais/projects/{project_id}", pessoa=pessoa):
        if (op.get("email") or "").casefold() == pessoa["email"].casefold():
            return op["id"]
    return None
