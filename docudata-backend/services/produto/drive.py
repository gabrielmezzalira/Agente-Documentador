"""Pasta do projeto de Produto no Google Drive: conferir e navegar.

Usa a mesma conta Google da subárea que o backend já usa para exportar documentos
(services/google_docs._get_services, derivada de projects.subarea carregada no
servidor). Nenhum ID vindo do navegador é usado sem conferência:
- para gravar a pasta do projeto, o servidor lê o ID no Drive e exige que seja pasta;
- para navegar, toda subpasta pedida precisa estar dentro da pasta gravada
  (o servidor sobe pelos `parents` até encontrá-la).
Não registra token nem resposta integral da API.
"""
from __future__ import annotations

import re

PASTA_MIME = "application/vnd.google-apps.folder"
MAX_NIVEIS = 10
MAX_ITENS = 200
CAMPOS_ITEM = "id, name, mimeType, modifiedTime, webViewLink, lastModifyingUser(displayName)"

_ID_RE = re.compile(r"^[A-Za-z0-9_-]{10,200}$")
_LINK_RE = re.compile(r"/folders/([A-Za-z0-9_-]{10,200})|[?&]id=([A-Za-z0-9_-]{10,200})")


class PastaInvalida(Exception):
    """Link, ID ou pasta que o servidor não aceita. `mensagem` é texto próprio, seguro para a tela."""

    def __init__(self, mensagem: str):
        super().__init__(mensagem)
        self.mensagem = mensagem


def extrair_id(link_ou_id: str) -> str:
    texto = (link_ou_id or "").strip()
    if _ID_RE.match(texto):
        return texto
    if not texto.startswith("https://drive.google.com/"):
        raise PastaInvalida("Use o link da pasta no Google Drive (https://drive.google.com/...).")
    m = _LINK_RE.search(texto)
    if not m:
        raise PastaInvalida("Não encontrei o ID da pasta nesse link.")
    return m.group(1) or m.group(2)


def _servico(subarea: str):
    from services.google_docs import _get_services
    _docs, drive = _get_services(subarea)
    return drive


def _meta(drive, file_id: str) -> dict:
    return drive.files().get(
        fileId=file_id, fields="id, name, mimeType, parents, trashed", supportsAllDrives=True
    ).execute()


def conferir_pasta(subarea: str, link_ou_id: str, drive=None) -> dict:
    """Lê o ID no Drive com a conta da subárea. Só devolve se for uma pasta acessível."""
    file_id = extrair_id(link_ou_id)
    drive = drive or _servico(subarea)
    try:
        meta = _meta(drive, file_id)
    except Exception as exc:  # noqa: BLE001 — 404/403 do Google viram mensagem amigável
        raise PastaInvalida("A conta do Drive desta área não encontrou essa pasta. Confira o link e se a conta é membro do Drive compartilhado.") from exc
    if meta.get("mimeType") != PASTA_MIME or meta.get("trashed"):
        raise PastaInvalida("O link precisa ser de uma pasta, não de um arquivo.")
    return {"id": meta["id"], "nome": meta.get("name") or ""}


def caminho_ate_raiz(drive, raiz_id: str, pasta_id: str) -> list[dict]:
    """[raiz, ..., pasta] se a pasta estiver dentro da raiz; senão PastaInvalida."""
    if pasta_id == raiz_id:
        meta = _meta(drive, raiz_id)
        return [{"id": raiz_id, "nome": meta.get("name") or ""}]
    trilha: list[dict] = []
    atual = pasta_id
    for _ in range(MAX_NIVEIS):
        meta = _meta(drive, atual)
        if meta.get("mimeType") != PASTA_MIME:
            raise PastaInvalida("Não é uma pasta.")
        trilha.append({"id": meta["id"], "nome": meta.get("name") or ""})
        pais = meta.get("parents") or []
        if raiz_id in pais:
            raiz = _meta(drive, raiz_id)
            return [{"id": raiz_id, "nome": raiz.get("name") or ""}] + list(reversed(trilha))
        if not pais:
            break
        atual = pais[0]
    raise PastaInvalida("Essa pasta não está dentro da pasta do projeto.")


def listar(subarea: str, raiz_id: str, pasta_id: str | None = None, drive=None) -> dict:
    drive = drive or _servico(subarea)
    alvo = pasta_id or raiz_id
    if not _ID_RE.match(alvo):
        raise PastaInvalida("Pasta inválida.")
    caminho = caminho_ate_raiz(drive, raiz_id, alvo)
    resp = drive.files().list(
        q=f"'{alvo}' in parents and trashed = false",
        fields=f"files({CAMPOS_ITEM})",
        orderBy="folder,name",
        pageSize=MAX_ITENS,
        supportsAllDrives=True,
        includeItemsFromAllDrives=True,
    ).execute()
    itens = []
    for f in resp.get("files", []) or []:
        itens.append({
            "id": f.get("id"), "nome": f.get("name") or "",
            "pasta": f.get("mimeType") == PASTA_MIME,
            "tipo": _tipo(f.get("mimeType") or ""),
            "modificado_em": f.get("modifiedTime"),
            "autor": ((f.get("lastModifyingUser") or {}).get("displayName")) or None,
            "link": f.get("webViewLink") if str(f.get("webViewLink") or "").startswith("https://") else None,
        })
    return {"caminho": caminho, "itens": itens}


_TIPOS = {
    PASTA_MIME: "Pasta",
    "application/vnd.google-apps.document": "Documento",
    "application/vnd.google-apps.spreadsheet": "Planilha",
    "application/vnd.google-apps.presentation": "Apresentação",
    "application/pdf": "PDF",
}


def _tipo(mime: str) -> str:
    if mime in _TIPOS:
        return _TIPOS[mime]
    if mime.startswith("image/"):
        return "Imagem"
    if mime.startswith("video/"):
        return "Vídeo"
    if "word" in mime:
        return "Word"
    if "sheet" in mime or "excel" in mime:
        return "Excel"
    if "presentation" in mime or "powerpoint" in mime:
        return "PowerPoint"
    return "Arquivo"
