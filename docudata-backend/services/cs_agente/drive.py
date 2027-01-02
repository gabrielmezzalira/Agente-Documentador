"""Pasta do projeto no Google Drive: o agente abre e lê o conteúdo de cada arquivo.

Só lê. Só entra na pasta cadastrada no projeto e nas subpastas dela: atalho e link solto podem levar a qualquer lugar e
ficam de fora. Usa a conta Google da subárea, a mesma da aba Documentos de Produto.
"""
from __future__ import annotations

import logging
import re
from datetime import date, datetime
from uuid import NAMESPACE_URL, uuid5

from core.observability import registrar_falha_interna
from services.cs_agente import comum, gatilhos
from services.documentacao_inicial import ler_arquivo
from services.produto import drive as pasta_drive

logger = logging.getLogger(__name__)

TABELA = "cs_drive_arquivos"
ORIGEM = "drive_arquivo"
COLUNAS = "id, project_id, drive_id, nome, caminho, mime, legivel, modificado_em, link, removido_em"
MAX_ARQUIVOS, MAX_PROFUNDIDADE = 300, 6
MAX_BYTES = 20 * 1024 * 1024
POR_RODADA = 15

_DOC, _PLANILHA, _SLIDES = (f"application/vnd.google-apps.{t}" for t in ("document", "spreadsheet", "presentation"))
# Arquivo do Google sai como texto; a planilha sai só com a primeira aba, que é o que a API permite em CSV.
_EXPORTAR = {_DOC: "text/plain", _SLIDES: "text/plain", _PLANILHA: "text/csv"}
_BAIXAR = {
    "application/pdf": "pdf", "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx",
    "text/plain": "txt", "text/markdown": "md", "text/x-markdown": "md", "text/vtt": "txt", "application/x-subrip": "txt", "text/csv": "txt",
}
_MIME_LEITURA = {"pdf": "application/pdf", "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "txt": "text/plain", "md": "text/markdown"}

# O nome do arquivo já diz o que ele é. Serve também para o que o CS anexa.
_NOMES = (
    ("onboarding", r"\b(kick ?off|kick off|onboarding)\b"), ("repasse_feedback", r"\b(repasse|resumo)\b.*\bfeedback\b|\bfeedback\b.*\b(squad|repasse)\b"),
    ("prd", r"\bprd\b|\bdocumento de requisitos\b"), ("contrato", r"\bcontrato\b"), ("proposta", r"\bproposta\b"),
)
_TRANSCRICAO = re.compile(r"\b(transcri\w*|ata|reuni\w*|entrevista\w*|call|daily|review|planning|kick ?off|onboarding|anota\w* do gemini|notes by gemini)\b")


def tipo_pelo_nome(nome: str) -> str | None:
    texto = comum.normalizar(re.sub(r"[_\-.]", " ", nome or ""))
    return next((tipo for tipo, padrao in _NOMES if re.search(padrao, texto)), None)


_DATA_ISO = re.compile(r"(?<!\d)(20\d{2})[-_. /](\d{1,2})[-_. /](\d{1,2})(?!\d)")
_DATA_BR = re.compile(r"(?<!\d)(\d{1,2})[-_. /](\d{1,2})[-_. /](20\d{2}|\d{2})(?!\d)")
_DIA_MES = re.compile(r"(?<!\d)(?<!\d[\-_./])(\d{2})[-_./](\d{2})(?![\d\-_./]*\d)")


def data_pelo_nome(nome: str, modificado_em: str | None) -> str | None:
    """A data da reunião escrita no nome do arquivo (18-12-2026, 2026-12-18, 18.12). Sem ano, a última vez que o dia passou antes da modificação."""
    limite = comum.dt(modificado_em).astimezone(comum.FUSO).date() if modificado_em else comum.agora_utc().astimezone(comum.FUSO).date()

    def montar(ano: int, mes: int, dia: int) -> date | None:
        try:
            d = date(ano, mes, dia)
        except ValueError:
            return None
        return d if d <= limite else None  # depois da própria modificação não é a data do que foi registrado

    if m := _DATA_ISO.search(nome or ""):
        d = montar(int(m[1]), int(m[2]), int(m[3]))
    elif m := _DATA_BR.search(nome or ""):
        d = montar(int(m[3]) + (2000 if len(m[3]) == 2 else 0), int(m[2]), int(m[1]))
    elif m := _DIA_MES.search(nome or ""):
        d = montar(limite.year, int(m[2]), int(m[1])) or montar(limite.year - 1, int(m[2]), int(m[1]))
    else:
        d = None
    return d.isoformat() if d else None


def classificar(arquivo: dict) -> tuple[str, str | None]:
    """(categoria, tipo) pelo nome do arquivo e da pasta em que ele está."""
    tipo = tipo_pelo_nome(arquivo["nome"])
    if tipo == "onboarding":
        return "transcricao", "onboarding"
    if tipo:
        return "referencia", tipo
    onde = comum.normalizar(re.sub(r"[_\-.]", " ", f"{arquivo.get('caminho') or ''} {arquivo['nome']}"))
    if _TRANSCRICAO.search(onde) or arquivo["mime"] in ("text/vtt", "application/x-subrip"):
        return "transcricao", "outra"
    return "referencia", "outro"


# ---------------------------------------------------------------- pasta

def pasta_cadastrada(client, project_id: str) -> str | None:
    """Id ou link da pasta: a da visão de Produto ou, sem ela, o link "Drive" do projeto (vale também para Tech)."""
    linhas = comum.ler(lambda: client.table("produto_projetos").select("drive_pasta_id").eq("project_id", project_id))
    if linhas and linhas[0].get("drive_pasta_id"):
        return linhas[0]["drive_pasta_id"]
    links = comum.ler(lambda: client.table("produto_links").select("url").eq("project_id", project_id).eq("tipo", "drive"))
    return links[0]["url"] if links and "/folders/" in links[0]["url"] else None


def _listar(servico, raiz_id: str) -> list[dict]:
    """Todos os arquivos da pasta e das subpastas, com o caminho. Para em MAX_ARQUIVOS."""
    arquivos, fila, vistas = [], [(raiz_id, "", 0)], {raiz_id}
    while fila and len(arquivos) < MAX_ARQUIVOS:
        pasta_id, caminho, nivel = fila.pop(0)
        pagina = None
        while True:
            r = servico.files().list(q=f"'{pasta_id}' in parents and trashed = false", fields="nextPageToken, files(id, name, mimeType, modifiedTime, size, webViewLink)",
                                     pageSize=200, pageToken=pagina, supportsAllDrives=True, includeItemsFromAllDrives=True).execute()
            for f in r.get("files") or []:
                if f["mimeType"] == pasta_drive.PASTA_MIME:
                    if nivel < MAX_PROFUNDIDADE and f["id"] not in vistas:
                        vistas.add(f["id"])
                        fila.append((f["id"], f"{caminho}{f['name']}/", nivel + 1))
                elif len(arquivos) < MAX_ARQUIVOS:
                    arquivos.append({**f, "caminho": caminho})
            pagina = r.get("nextPageToken")
            if not pagina or len(arquivos) >= MAX_ARQUIVOS:
                break
    return arquivos


def _legivel(f: dict) -> bool:
    return f["mimeType"] in _EXPORTAR or (f["mimeType"] in _BAIXAR and int(f.get("size") or 0) <= MAX_BYTES)


def sincronizar(client, projeto: dict, agora: datetime) -> bool:
    """Atualiza a lista de arquivos do projeto. True se algo entrou, mudou ou saiu. Levanta se o Drive não responder."""
    pid, cadastrada = projeto["id"], pasta_cadastrada(client, projeto["id"])
    conhecidos = {a["drive_id"]: a for a in client.table(TABELA).select(COLUNAS).eq("project_id", pid).execute().data or []}
    if not cadastrada:
        return False
    servico = pasta_drive._servico(projeto["subarea"])
    raiz = pasta_drive.conferir_pasta(projeto["subarea"], cadastrada, servico)["id"]
    atuais, mudou = _listar(servico, raiz), False
    for f in atuais:
        link = f.get("webViewLink") if str(f.get("webViewLink") or "").startswith("https://") else None
        linha = {"nome": comum.corte(f["name"], 300), "caminho": comum.corte(f["caminho"], 500), "mime": f["mimeType"], "legivel": _legivel(f),
                 "modificado_em": f.get("modifiedTime"), "link": link, "removido_em": None}
        antes = conhecidos.get(f["id"])
        arquivo_id = str(uuid5(NAMESPACE_URL, f"drive/{pid}/{f['id']}"))
        if antes is None:
            client.table(TABELA).upsert({"id": arquivo_id, "project_id": pid, "drive_id": f["id"], **linha}, on_conflict="id").execute()
            mudou = True
            continue
        nova_versao = not antes.get("modificado_em") or not linha["modificado_em"] or comum.dt(antes["modificado_em"]) != comum.dt(linha["modificado_em"])
        if nova_versao or antes.get("removido_em") or antes["nome"] != linha["nome"] or antes.get("caminho") != linha["caminho"]:
            client.table(TABELA).update(linha).eq("id", antes["id"]).execute()
            mudou = True
        if nova_versao:  # o conteúdo mudou: lê de novo
            client.table(comum.EXTRACOES).update({"estado": "processando", "tentativas": 0, "texto": None}).eq("origem", ORIGEM).eq("documento_id", antes["id"]).execute()
    if len(atuais) < MAX_ARQUIVOS:  # lista cortada não prova que o resto saiu
        fora = [a["id"] for d, a in conhecidos.items() if d not in {f["id"] for f in atuais} and not a.get("removido_em")]
        if fora:
            client.table(TABELA).update({"removido_em": agora.isoformat()}).in_("id", fora).execute()
            mudou = True
    return mudou


def arquivos(client, project_id: str) -> list[dict]:
    """Os que estão na pasta agora, do mais novo para o mais antigo. `data`: a do nome do arquivo ou, sem ela, a da modificação."""
    linhas = comum.ler(lambda: client.table(TABELA).select(COLUNAS).eq("project_id", project_id).is_("removido_em", "null"))
    linhas = [{**a, "data": data_pelo_nome(a["nome"], a.get("modificado_em")) or a.get("modificado_em")} for a in linhas]
    return sorted(linhas, key=lambda a: str(a["data"] or ""), reverse=True)


def baixar_texto(client, projeto: dict, arquivo_id: str) -> str:
    """O texto do arquivo, direto do Drive. MaterialInvalido se não der para ler."""
    a = client.table(TABELA).select("drive_id, mime").eq("id", arquivo_id).eq("project_id", projeto["id"]).execute().data
    if not a:
        return ""
    servico = pasta_drive._servico(projeto["subarea"])
    mime = a[0]["mime"]
    if mime in _EXPORTAR:
        dados = servico.files().export(fileId=a[0]["drive_id"], mimeType=_EXPORTAR[mime]).execute()
        return (dados if isinstance(dados, bytes) else str(dados).encode()).decode("utf-8-sig", errors="replace")
    extensao = _BAIXAR[mime]
    dados = servico.files().get_media(fileId=a[0]["drive_id"], supportsAllDrives=True).execute()
    return ler_arquivo(f"documento.{extensao}", _MIME_LEITURA[extensao], dados)


# ---------------------------------------------------------------- rotina

def verificar_pastas() -> None:
    """De hora em hora: o Drive não avisa quando entra arquivo, então o DocuData confere. Só chama o agente se algo mudou."""
    from services.cs_agente import fase
    from services.supabase_client import get_client

    try:
        client = get_client()
        client.table(TABELA).select("id").limit(1).execute()  # sem a v46, para aqui
        agora = comum.agora_utc()
        projetos = client.table("projects").select("id, subarea, is_delivered, data_fim_contratada, periodo_garantia_dias").in_("subarea", ["dados", "dev"]).execute().data or []
    except Exception as exc:  # noqa: BLE001
        if not comum.migracao_ausente(exc):
            registrar_falha_interna("cs_agente.drive", exc)
        return
    for p in projetos:
        if not fase.acompanhado(p, agora.astimezone(comum.FUSO).date()):
            continue
        try:
            if sincronizar(client, p, agora):
                gatilhos.agendar(client, p["id"], "drive")
        except Exception as exc:  # noqa: BLE001
            logger.warning("cs_agente: pasta do Drive não lida exc=%s", type(exc).__name__)
