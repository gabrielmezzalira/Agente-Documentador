"""Rotas que a tela "Conectar o Claude" e a página "Conexões com o Claude" usam.
Todas exigem a sessão normal do site: é aqui que o pedido do Claude ganha dono."""
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException
from mcp.server.auth.provider import construct_redirect_uri
from pydantic import BaseModel

from mcp_remoto import tokens
from services.auth import get_current_pessoa
from services.supabase_client import get_client

router = APIRouter(prefix="/mcp-oauth", tags=["mcp-oauth"])
PEDIDO_EXPIRADO = "Esse pedido de conexão expirou. Volte ao Claude e conecte de novo."


class PedidoRequest(BaseModel):
    pedido: str


def _pedido_valido(db, pedido: str) -> dict:
    linha = tokens.buscar(db, "pedido", pedido)
    if not linha:
        raise HTTPException(status_code=404, detail=PEDIDO_EXPIRADO)
    return linha


def _redirect_http(d: dict) -> str:
    """O navegador vai para esse endereço: nada de javascript:, data: etc."""
    uri = d.get("redirect_uri", "")
    if urlparse(uri).scheme not in ("http", "https"):
        raise HTTPException(status_code=400, detail="Endereço de retorno inválido. Volte ao Claude e conecte de novo.")
    return uri


def _destino(uri: str) -> str:
    p = urlparse(uri)
    return f"{p.hostname}:{p.port}" if p.port else (p.hostname or "")


@router.get("/pedido/{pedido}")
def ver_pedido(pedido: str, pessoa: dict = Depends(get_current_pessoa)):
    dados = _pedido_valido(get_client(), pedido)["dados"]
    # O nome do cliente é livre (quem registra escolhe); o destino real é o que a pessoa pode conferir.
    return {"cliente": dados.get("cliente_nome", "Claude"), "destino": _destino(dados["redirect_uri"])}


@router.post("/consentir")
def consentir(body: PedidoRequest, pessoa: dict = Depends(get_current_pessoa)):
    db = get_client()
    linha = _pedido_valido(db, body.pedido)
    d = linha["dados"]
    _redirect_http(d)
    tokens.revogar(db, body.pedido)
    codigo, _ = tokens.emitir(db, "codigo", client_id=linha["client_id"], pessoa_id=pessoa["id"], dados=d)
    return {"redirect": construct_redirect_uri(d["redirect_uri"], code=codigo, state=d.get("state"))}


@router.post("/recusar")
def recusar(body: PedidoRequest, pessoa: dict = Depends(get_current_pessoa)):
    db = get_client()
    d = _pedido_valido(db, body.pedido)["dados"]
    _redirect_http(d)
    tokens.revogar(db, body.pedido)
    return {"redirect": construct_redirect_uri(d["redirect_uri"], error="access_denied", state=d.get("state"))}


@router.get("/conexoes")
def listar_conexoes(pessoa: dict = Depends(get_current_pessoa)):
    return tokens.conexoes(get_client(), pessoa["id"])


@router.delete("/conexoes/{client_id}", status_code=204)
def desconectar(client_id: str, pessoa: dict = Depends(get_current_pessoa)):
    tokens.revogar_conexao(get_client(), pessoa["id"], client_id)
