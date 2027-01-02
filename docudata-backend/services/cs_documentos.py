"""Documentos que o CS anexa a um projeto: transcrições de reuniões com o cliente e documentos de referência.

Separado da operação dos squads: tabela própria (`cs_documentos`), bucket próprio (`cs-documentos`)
e rotas só para líder/owner. Nada aqui lê ou altera ingestões, sprints ou documentos gerados.

O arquivo fica no Supabase Storage em `{project_id}/{id}.{ext}`; o download passa pelo backend,
que confere o cargo. O conteúdo não vai ao Gemini por enquanto (o agente da cronologia vem depois).
"""
import logging
import re
import unicodedata
from uuid import uuid4

logger = logging.getLogger(__name__)

BUCKET = "cs-documentos"
MAX_BYTES = 4 * 1024 * 1024  # abaixo dos 4,5 MB que o proxy do Vercel aceita no corpo da requisição
MAX_TITULO = 160

CATEGORIAS = {"transcricao", "referencia"}
TIPOS = {
    "transcricao": {"onboarding", "review_cliente", "homologacao", "feedback_cs", "outra"},
    "referencia": {"contrato", "proposta", "csat", "outro"},
}

# extensão -> mime. O tipo é decidido pelo conteúdo, não pelo que o navegador declara.
MIMES = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "txt": "text/plain; charset=utf-8",
    "md": "text/markdown; charset=utf-8",
}

_bucket_garantido = False


class DocumentoInvalido(ValueError):
    """Pedido recusado. `mensagem` é um texto fixo, escrito aqui, e pode ir direto ao usuário."""

    def __init__(self, mensagem: str):
        super().__init__(mensagem)
        self.mensagem = mensagem


def _extensao_declarada(nome: str | None) -> str:
    return (nome or "").rsplit(".", 1)[-1].lower() if "." in (nome or "") else ""


def detectar_formato(dados: bytes, nome_original: str | None, max_bytes: int = MAX_BYTES) -> str:
    """Extensão a guardar, a partir dos primeiros bytes. Texto puro vira .md ou .txt conforme o nome."""
    if not dados:
        raise DocumentoInvalido("O arquivo está vazio.")
    if len(dados) > max_bytes:
        raise DocumentoInvalido(f"O arquivo passa de {max_bytes // (1024 * 1024)} MB.")
    if dados.startswith(b"%PDF-"):
        return "pdf"
    if dados.startswith(b"PK\x03\x04"):
        # DOCX é um zip com word/document.xml; um zip qualquer não serve.
        if b"word/" in dados[:65536]:
            return "docx"
        raise DocumentoInvalido("Use PDF, DOCX, TXT ou MD.")
    if b"\x00" in dados[:8192]:
        raise DocumentoInvalido("Use PDF, DOCX, TXT ou MD.")
    try:
        dados.decode("utf-8")
    except UnicodeDecodeError:
        raise DocumentoInvalido("O texto precisa estar em UTF-8. Use PDF, DOCX, TXT ou MD.")
    return "md" if _extensao_declarada(nome_original) == "md" else "txt"


def nome_para_baixar(titulo: str, extensao: str) -> str:
    """Nome ASCII seguro para o Content-Disposition, montado do título (nunca do nome enviado)."""
    base = unicodedata.normalize("NFKD", titulo).encode("ascii", "ignore").decode()
    base = re.sub(r"[^A-Za-z0-9]+", "-", base).strip("-")[:60] or "documento"
    return f"{base}.{extensao}"


def validar_campos(categoria: str, tipo: str | None, titulo: str) -> tuple[str, str | None, str]:
    if categoria not in CATEGORIAS:
        raise DocumentoInvalido("Categoria inválida.")
    tipo = (tipo or "").strip() or None
    if tipo is not None and tipo not in TIPOS[categoria]:
        raise DocumentoInvalido("Tipo inválido para esta categoria.")
    if categoria == "transcricao" and tipo is None:
        raise DocumentoInvalido("Escolha o tipo da reunião.")
    titulo = " ".join((titulo or "").split())
    if not titulo:
        raise DocumentoInvalido("Dê um título ao documento.")
    if len(titulo) > MAX_TITULO:
        raise DocumentoInvalido(f"O título passa de {MAX_TITULO} caracteres.")
    return categoria, tipo, titulo


def criar_bucket_privado(client, nome: str, max_bytes: int) -> None:
    """Idempotente. Também usado pelo contrato e PRD do projeto (services/projeto_contrato.py)."""
    try:
        existente = next((b for b in client.storage.list_buckets() if b.name == nome), None)
        if existente is None:
            client.storage.create_bucket(nome, options={"public": False, "file_size_limit": max_bytes})
        elif (getattr(existente, "file_size_limit", None) or max_bytes) < max_bytes:
            # Bucket criado quando o limite era menor: sem isto o Storage recusa o arquivo maior.
            client.storage.update_bucket(nome, {"public": False, "file_size_limit": max_bytes})
    except Exception as exc:
        # duas instâncias subindo juntas: quem perdeu a corrida recebe "já existe"
        if "exist" not in str(exc).lower():
            raise


def garantir_bucket(client) -> None:
    global _bucket_garantido
    if _bucket_garantido:
        return
    criar_bucket_privado(client, BUCKET, MAX_BYTES)
    _bucket_garantido = True


def caminho(project_id: str, doc_id: str, extensao: str) -> str:
    return f"{project_id}/{doc_id}.{extensao}"


def novo_id() -> str:
    return str(uuid4())
