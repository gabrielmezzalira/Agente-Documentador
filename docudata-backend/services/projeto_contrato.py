"""Contrato e PRD do projeto: arquivos guardados, com histórico de versões, e o texto usado na importação.

O arquivo sobe antes de pertencer a um projeto (rascunho: linha sem `project_id`), porque contrato e PRD
juntos podem não caber numa requisição do proxy do Vercel. A função `vincular_documentos_contrato` do banco
(migração v43) liga os rascunhos ao projeto e aposenta a versão anterior numa transação só.
O contrato pode ter valores: operacional nunca lê nada daqui.
"""
import hashlib
import logging
import re
from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import HTTPException

from core.observability import falha_externa
from services.cs_documentos import (
    MAX_BYTES, MIMES, DocumentoInvalido, caminho, criar_bucket_privado, detectar_formato, novo_id,
)
from services.discovery_redacao import redigir_segredos
from services.file_parser import ArquivoInvalido, ProcessamentoDemorouDemais, paginas_para_base64, parse_docx_completo, parse_txt, textos_das_paginas
from services.importacao_escopo import Parte, partes_de_imagem, partes_de_texto

logger = logging.getLogger(__name__)

BUCKET = "projeto-contratos"
TABELA = "projeto_documentos_contrato"
FUNCAO_VINCULAR = "vincular_documentos_contrato"
TIPOS = ("contrato", "prd")
ROTULOS = {"contrato": "contrato", "prd": "PRD"}
MAX_TEXTO = 1_000_000
_PAGINA_IMAGEM = re.compile(r"^\[Página (\d{1,5}) sem texto: lida como imagem\]$", re.M)
VALIDADE_RASCUNHO = timedelta(hours=24)
NAO_ATIVADO = "Contrato e PRD ainda não foram ativados no servidor (migração v43 pendente)."

# `texto` e `caminho` ficam de fora das listagens: conteúdo do contrato só sai pelo download.
CAMPOS = "id, project_id, tipo, nome_original, extensao, tamanho, atual, substituido_por, criado_por, created_at"

_bucket_garantido = False


def migracao_ausente(exc: Exception) -> bool:
    texto = str(exc)
    return (TABELA in texto or FUNCAO_VINCULAR in texto) and any(
        m in texto for m in ("PGRST205", "PGRST202", "42P01", "42883", "does not exist")
    )


def coluna_origem_ausente(exc: Exception) -> bool:
    texto = str(exc)
    return "origem" in texto and any(m in texto for m in ("PGRST204", "42703"))


def _traduzir(exc: Exception, escopo: str, mensagem: str) -> HTTPException:
    if migracao_ausente(exc):
        return HTTPException(status_code=503, detail=NAO_ATIVADO)
    return falha_externa(escopo, exc, mensagem, status_code=503)


def ativado(client) -> bool:
    try:
        client.table(TABELA).select("id").limit(1).execute()
    except Exception as exc:
        if migracao_ausente(exc):
            return False
        raise _traduzir(exc, "supabase.projeto_contrato.select", "Não foi possível consultar os documentos")
    return True


def exigir_ativado(client) -> None:
    if not ativado(client):
        raise HTTPException(status_code=503, detail=NAO_ATIVADO)


def eh_uuid(valor) -> bool:
    try:
        UUID(str(valor))
    except ValueError:
        return False
    return True


# ---------------------------------------------------------------- arquivo

def _nome_limpo(nome: str | None) -> str:
    """Só para mostrar na tela: nunca vira caminho."""
    base = re.split(r"[\\/]", nome or "")[-1]
    return "".join(c for c in base if c.isprintable()).strip()[:200] or "documento"


def _extrair_texto(dados: bytes, extensao: str) -> str | None:
    """Texto sem segredos conhecidos; None quando é PDF escaneado (sem camada de texto)."""
    try:
        if extensao == "pdf":
            paginas = [p.strip() for p in textos_das_paginas(dados)]
            if not any(paginas):
                # Confere já no envio se dá para virar imagem, que é como a importação lê.
                if not paginas_para_base64(dados, 1, 1):
                    raise ArquivoInvalido("PDF sem páginas")
                return None
            # PDF misto: a página escaneada fica marcada no texto, e a importação lê a imagem dela.
            texto = "\n".join(p or f"[Página {n} sem texto: lida como imagem]" for n, p in enumerate(paginas, 1))
        elif extensao == "docx":
            texto = parse_docx_completo(dados)
        else:
            texto = parse_txt(dados)
    except ArquivoInvalido:
        raise DocumentoInvalido("Não foi possível ler o arquivo. Confira se ele abre no seu computador.")
    except ProcessamentoDemorouDemais:
        raise DocumentoInvalido("O PDF demorou demais para ser processado. Envie uma versão mais leve.")
    texto = texto.replace("\x00", "").strip()
    if not texto:
        raise DocumentoInvalido("O arquivo está sem texto.")
    if len(texto) > MAX_TEXTO:
        raise DocumentoInvalido("O texto do arquivo é grande demais.")
    return redigir_segredos(texto)[0]


def validar(tipo: str, dados: bytes, nome: str | None) -> dict:
    """Confere tudo o que dá para conferir antes de gravar qualquer coisa."""
    if tipo not in TIPOS:
        raise HTTPException(status_code=422, detail="Tipo inválido: use contrato ou prd.")
    try:
        extensao = detectar_formato(dados, nome)
        texto = _extrair_texto(dados, extensao)
    except DocumentoInvalido as exc:
        raise HTTPException(status_code=422, detail=f"{'PRD' if tipo == 'prd' else 'Contrato'}: {exc.mensagem}")
    return {
        "tipo": tipo, "nome_original": _nome_limpo(nome), "extensao": extensao, "tamanho": len(dados),
        "texto": texto, "sha256": hashlib.sha256(dados).hexdigest(),
    }


def _garantir_bucket(client) -> None:
    global _bucket_garantido
    if not _bucket_garantido:
        criar_bucket_privado(client, BUCKET, MAX_BYTES)
        _bucket_garantido = True


def remover_arquivos(client, caminhos: list[str]) -> None:
    """Best-effort: arquivo solto num bucket privado não aparece para ninguém."""
    if not caminhos:
        return
    try:
        client.storage.from_(BUCKET).remove(caminhos)
    except Exception as exc:
        logger.warning("projeto_contrato: arquivo não removido exc=%s", type(exc).__name__)


def _limpar_rascunhos_vencidos(client, pessoa_id: str) -> None:
    """Quem desistiu de criar o projeto deixa rascunho para trás; o próximo envio da pessoa limpa."""
    limite = (datetime.now(timezone.utc) - VALIDADE_RASCUNHO).isoformat()
    try:
        apagados = (client.table(TABELA).delete().eq("criado_por", pessoa_id).is_("project_id", "null")
                    .lte("created_at", limite).execute().data or [])
        remover_arquivos(client, [d["caminho"] for d in apagados])
    except Exception as exc:
        logger.warning("projeto_contrato: rascunhos vencidos não limpos exc=%s", type(exc).__name__)


def guardar_rascunho(client, doc: dict, dados: bytes, pessoa_id: str, pasta: str = "rascunhos") -> dict:
    """Sobe o arquivo e registra a linha ainda sem projeto. `doc` vem de `validar`."""
    exigir_ativado(client)
    _limpar_rascunhos_vencidos(client, pessoa_id)
    doc_id = novo_id()
    path = caminho(pasta, doc_id, doc["extensao"])
    try:
        _garantir_bucket(client)
        client.storage.from_(BUCKET).upload(path, dados, {"content-type": MIMES[doc["extensao"]]})
    except Exception as exc:
        raise falha_externa("supabase.storage.upload", exc, "Não foi possível salvar o arquivo", status_code=503)
    linha = {**doc, "id": doc_id, "project_id": None, "atual": False, "caminho": path, "criado_por": pessoa_id}
    try:
        client.table(TABELA).insert(linha).execute()
    except Exception as exc:
        remover_arquivos(client, [path])
        raise _traduzir(exc, "supabase.projeto_contrato.insert", "Não foi possível registrar o documento")
    return linha


# ---------------------------------------------------------------- vínculo com o projeto

def vincular(client, project_id: str, doc_ids: list[str], pessoa_id: str) -> None:
    try:
        client.rpc(FUNCAO_VINCULAR, {
            "p_project_id": project_id, "p_doc_ids": doc_ids, "p_pessoa_id": pessoa_id,
        }).execute()
    except Exception as exc:
        if "rascunho_indisponivel" in str(exc):
            raise HTTPException(status_code=409, detail="Os arquivos enviados não estão mais disponíveis. Envie de novo.")
        raise _traduzir(exc, "supabase.projeto_contrato.vincular", "Não foi possível anexar os documentos ao projeto")


def rascunhos_da_pessoa(client, ids: dict[str, str | None], pessoa_id: str) -> list[dict]:
    """Confere que cada id é um rascunho desta pessoa e do tipo certo. `ids`: {tipo: id ou None}."""
    pedidos = {tipo: i for tipo, i in ids.items() if i}
    if not pedidos:
        return []
    linhas: list[dict] = []
    if all(eh_uuid(i) for i in pedidos.values()):
        try:
            linhas = (client.table(TABELA).select("id, tipo, caminho").in_("id", list(pedidos.values()))
                      .eq("criado_por", pessoa_id).is_("project_id", "null").execute().data or [])
        except Exception as exc:
            raise _traduzir(exc, "supabase.projeto_contrato.select", "Não foi possível conferir os documentos")
    por_id = {d["id"]: d for d in linhas}
    if any(por_id.get(i, {}).get("tipo") != tipo for tipo, i in pedidos.items()):
        raise HTTPException(status_code=409, detail="Os arquivos enviados não estão mais disponíveis. Envie de novo.")
    return linhas


def limpar_apos_desfazer(client, docs: list[dict]) -> None:
    """Depois de desfazer a criação: rascunho que continua no banco serve para tentar de novo; o que saiu
    junto com o projeto não pode deixar arquivo para trás."""
    if not docs:
        return
    try:
        vivos = {d["id"] for d in client.table(TABELA).select("id").in_("id", [d["id"] for d in docs]).execute().data or []}
    except Exception:
        return  # na dúvida, não apaga: os rascunhos vencem em 24 h
    remover_arquivos(client, [d["caminho"] for d in docs if d["id"] not in vivos])


def nova_versao(client, project_id: str, doc: dict, dados: bytes, pessoa_id: str) -> dict:
    """Guarda uma nova versão. O mesmo arquivo já atual é reaproveitado: repetir a importação não duplica."""
    exigir_ativado(client)
    atual = documentos_atuais(client, project_id).get(doc["tipo"])
    if atual and atual.get("sha256") == doc["sha256"]:
        return atual
    linha = guardar_rascunho(client, doc, dados, pessoa_id, pasta=project_id)
    try:
        vincular(client, project_id, [linha["id"]], pessoa_id)
    except HTTPException:
        try:
            # Só apaga se continuou rascunho: a resposta pode ter se perdido depois de gravar.
            apagado = client.table(TABELA).delete().eq("id", linha["id"]).is_("project_id", "null").execute().data
            if apagado:
                remover_arquivos(client, [linha["caminho"]])
        except Exception as exc:
            logger.warning("projeto_contrato: rascunho não removido exc=%s", type(exc).__name__)
        raise
    return {**linha, "project_id": project_id, "atual": True}


# ---------------------------------------------------------------- "este projeto não tem"

DISPENSADOS = "projeto_documentos_dispensados"
SEM_DISPENSA = "Marcar que o projeto não tem contrato ou PRD ainda não foi ativado no servidor (migração v46 pendente)."


def _dispensa_ausente(exc: Exception) -> bool:
    return DISPENSADOS in str(exc) and any(m in str(exc) for m in ("PGRST205", "42P01", "does not exist"))


def dispensados(client, project_id: str) -> list[str]:
    """Tipos que alguém da gestão marcou como inexistentes neste projeto. Sem a v46, nenhum."""
    try:
        linhas = client.table(DISPENSADOS).select("tipo").eq("project_id", project_id).execute().data or []
    except Exception as exc:
        if _dispensa_ausente(exc):
            return []
        raise falha_externa("supabase.documentos_dispensados", exc, "Não foi possível consultar os documentos", status_code=503)
    return sorted({l["tipo"] for l in linhas})


def dispensar(client, project_id: str, tipos: list[str], pessoa_id: str) -> None:
    """Para de cobrar o documento. Anexar depois continua possível, e o anexo vale mais que a marca."""
    if not tipos:
        return
    linhas = [{"project_id": project_id, "tipo": t, "dispensado_por": pessoa_id, "dispensado_em": datetime.now(timezone.utc).isoformat()} for t in tipos]
    try:
        client.table(DISPENSADOS).upsert(linhas, on_conflict="project_id,tipo").execute()
    except Exception as exc:
        if _dispensa_ausente(exc):
            raise HTTPException(status_code=503, detail=SEM_DISPENSA)
        raise falha_externa("supabase.documentos_dispensados", exc, "Não foi possível salvar. Tente de novo.", status_code=503)


def voltar_a_cobrar(client, project_id: str, tipo: str) -> None:
    try:
        client.table(DISPENSADOS).delete().eq("project_id", project_id).eq("tipo", tipo).execute()
    except Exception as exc:
        raise falha_externa("supabase.documentos_dispensados", exc, "Não foi possível salvar. Tente de novo.", status_code=503)


# ---------------------------------------------------------------- leitura

def listar(client, project_id: str) -> list[dict]:
    """Todas as versões, da mais nova para a mais antiga, sem o conteúdo."""
    try:
        docs = (client.table(TABELA).select(CAMPOS).eq("project_id", project_id)
                .order("created_at", desc=True).execute().data or [])
    except Exception as exc:
        raise _traduzir(exc, "supabase.projeto_contrato.select", "Não foi possível buscar os documentos")
    ids = list({d["criado_por"] for d in docs if d.get("criado_por")})
    pessoas = client.table("pessoa").select("id, nome").in_("id", ids).execute().data or [] if ids else []
    nomes = {p["id"]: p.get("nome") for p in pessoas}
    return [{**d, "criado_por_nome": nomes.get(d.get("criado_por"))} for d in docs]


def documentos_atuais(client, project_id: str) -> dict[str, dict]:
    try:
        docs = (client.table(TABELA).select(f"{CAMPOS}, caminho, sha256, texto").eq("project_id", project_id)
                .eq("atual", True).execute().data or [])
    except Exception as exc:
        raise _traduzir(exc, "supabase.projeto_contrato.select", "Não foi possível buscar os documentos")
    return {d["tipo"]: d for d in docs}


def baixar(client, project_id: str, doc_id: str) -> tuple[dict, bytes]:
    if not eh_uuid(doc_id):
        raise HTTPException(status_code=404, detail="Documento não encontrado")
    try:
        docs = (client.table(TABELA).select("id, tipo, extensao, caminho").eq("id", doc_id)
                .eq("project_id", project_id).execute().data or [])
    except Exception as exc:
        raise _traduzir(exc, "supabase.projeto_contrato.select", "Não foi possível buscar o documento")
    if not docs:
        raise HTTPException(status_code=404, detail="Documento não encontrado")
    try:
        return docs[0], client.storage.from_(BUCKET).download(docs[0]["caminho"])
    except Exception:
        raise HTTPException(status_code=404, detail="Arquivo não encontrado")


def caminhos_do_projeto(client, project_id: str) -> list[str]:
    """Para apagar os arquivos junto com o projeto. Sem a v43 não há nenhum."""
    try:
        docs = client.table(TABELA).select("caminho").eq("project_id", project_id).execute().data or []
    except Exception as exc:
        if not migracao_ausente(exc):
            logger.warning("projeto_contrato: caminhos não listados exc=%s", type(exc).__name__)
        return []
    return [d["caminho"] for d in docs if d.get("caminho")]


def conferir_do_projeto(client, project_id: str, ids: set[str]) -> None:
    """O id vem do navegador: cada um precisa ser de um documento deste projeto."""
    if not ids:
        return
    achados: set[str] = set()
    if all(eh_uuid(i) for i in ids):
        try:
            achados = {d["id"] for d in client.table(TABELA).select("id").in_("id", sorted(ids))
                       .eq("project_id", project_id).execute().data or []}
        except Exception as exc:
            raise _traduzir(exc, "supabase.projeto_contrato.select", "Não foi possível conferir o documento de origem")
    if ids - achados:
        raise HTTPException(status_code=422, detail="O documento de origem não pertence a este projeto.")


# ---------------------------------------------------------------- texto para a importação

def delimitar(tipo: str, texto: str) -> str:
    """Conteúdo não confiável: marca onde o documento começa e termina, sem deixar que ele feche a marca."""
    texto = re.sub(r"<\s*/?\s*documento", "[documento", texto, flags=re.I)
    return f'<documento tipo="{tipo}">\n{texto}\n</documento>'


def partes_para_importar(client, docs: list[dict], dados: dict[str, bytes] | None = None) -> list[Parte]:
    """O documento inteiro em partes, com o PRD primeiro: ele detalha as funcionalidades. Página sem texto vai como
    imagem. `dados` ({id: bytes}) evita baixar de novo o PDF que acabou de ser enviado."""
    partes: list[Parte] = []
    for doc in sorted(docs, key=lambda d: d["tipo"] != "prd"):
        # Antes da v43 o arquivo não é guardado e a proposta fica sem documento de origem.
        doc_id = doc["id"] if doc.get("project_id") else None
        texto = doc.get("texto") or ""
        sem_texto = [int(n) for n in _PAGINA_IMAGEM.findall(texto)] if doc["extensao"] == "pdf" else []
        if texto and len(_PAGINA_IMAGEM.sub("", texto).strip()) >= 20:
            partes += partes_de_texto(doc["tipo"], doc_id, texto)
        if texto and not sem_texto:
            continue
        pdf = (dados or {}).get(doc["id"])
        if pdf is None:
            pdf = baixar(client, doc["project_id"], doc["id"])[1]
        if not texto:
            try:
                sem_texto = list(range(1, len(textos_das_paginas(pdf)) + 1))
            except ArquivoInvalido:
                raise HTTPException(status_code=422, detail=f"Não foi possível ler o {ROTULOS[doc['tipo']]} escaneado.")
        partes += partes_de_imagem(doc["tipo"], doc_id, pdf, sem_texto)
    if not partes:
        raise HTTPException(status_code=422, detail="Os documentos têm pouco texto para análise")
    return partes
