"""Contrato e PRD maiores que uma requisição: o navegador manda em partes e o servidor junta.

O proxy do Vercel recusa corpo acima de ~4,5 MB. Cada parte cabe nele e fica guardada no bucket do contrato,
numa pasta da própria pessoa, até o último pedido juntar tudo. Parte solta não aparece para ninguém.
"""
import logging
from datetime import datetime, timezone

from fastapi import HTTPException, UploadFile

from core.observability import falha_externa
from services import projeto_contrato as contrato

logger = logging.getLogger(__name__)

PARTE_BYTES = 4 * 1024 * 1024
MAX_PARTES = -(-contrato.MAX_BYTES // PARTE_BYTES)
SUMIU = "O envio do arquivo não foi concluído. Envie de novo."


def _caminho(pessoa_id: str, envio_id: str, n: int) -> str:
    return f"partes/{pessoa_id}/{envio_id}/{n:03d}"


def _conferir_envio(envio_id: str | None) -> None:
    if not contrato.eh_uuid(envio_id):
        raise HTTPException(status_code=422, detail="Envio inválido.")


def guardar_parte(client, pessoa_id: str, envio_id: str, n: int, dados: bytes) -> None:
    _conferir_envio(envio_id)
    if not 0 <= n < MAX_PARTES:
        raise HTTPException(status_code=422, detail=f"O arquivo passa de {contrato.MAX_MB} MB.")
    if not dados or len(dados) > PARTE_BYTES:
        raise HTTPException(status_code=422, detail="Parte do arquivo inválida.")
    contrato.exigir_ativado(client)
    if n == 0:
        _limpar_vencidas(client, pessoa_id)
    try:
        contrato.garantir_bucket(client)
        # upsert: repetir a mesma parte depois de uma queda de rede não pode falhar
        client.storage.from_(contrato.BUCKET).upload(
            _caminho(pessoa_id, envio_id, n), dados, {"content-type": "application/octet-stream", "upsert": "true"})
    except Exception as exc:
        raise falha_externa("supabase.storage.upload", exc, "Não foi possível salvar o arquivo", status_code=503)


def ler(client, pessoa_id: str, arquivo: UploadFile | None, envio_id: str | None, partes: int | None, nome: str | None) -> tuple[bytes, str | None]:
    """(conteúdo, nome) do arquivo que veio inteiro ou que já subiu em partes."""
    if arquivo is not None:
        # um byte a mais que o limite: arquivo maior é recusado sem carregar tudo na memória
        return arquivo.file.read(contrato.MAX_BYTES + 1), arquivo.filename
    if not envio_id:
        raise HTTPException(status_code=422, detail="Envie o arquivo.")
    _conferir_envio(envio_id)
    if not partes or not 1 <= partes <= MAX_PARTES:
        raise HTTPException(status_code=422, detail=SUMIU)
    caminhos = [_caminho(pessoa_id, envio_id, n) for n in range(partes)]
    bucket = client.storage.from_(contrato.BUCKET)
    dados = bytearray()
    try:
        for c in caminhos:
            dados += bucket.download(c)
    except Exception as exc:
        logger.warning("envio em partes: parte não lida exc=%s", type(exc).__name__)
        raise HTTPException(status_code=409, detail=SUMIU)
    contrato.remover_arquivos(client, caminhos)
    return bytes(dados), nome


def _limpar_vencidas(client, pessoa_id: str) -> None:
    """Quem fechou a tela no meio do envio deixa partes para trás; o próximo envio da pessoa limpa."""
    limite = datetime.now(timezone.utc) - contrato.VALIDADE_RASCUNHO
    raiz = f"partes/{pessoa_id}"
    try:
        bucket = client.storage.from_(contrato.BUCKET)
        for envio in bucket.list(raiz):
            pasta = f"{raiz}/{envio['name']}"
            velhas = [f"{pasta}/{p['name']}" for p in bucket.list(pasta)
                      if p.get("created_at") and datetime.fromisoformat(p["created_at"].replace("Z", "+00:00")) < limite]
            contrato.remover_arquivos(client, velhas)
    except Exception as exc:
        logger.warning("envio em partes: vencidas não limpas exc=%s", type(exc).__name__)
