"""Exportar de Produto: leva o PRD de um projeto de Produto para o projeto de Tech que continua o trabalho.

O PRD é copiado, não linkado: se o original mudar ou sair do Drive, o registro do projeto novo fica. Quem cria o projeto
de Tech quase nunca está no de Produto, então daqui só saem o nome, o cliente e os arquivos com cara de PRD.
"""
from __future__ import annotations

import logging
import re

from fastapi import HTTPException

from services import projeto_contrato
from services.cs_agente import comum
from services.cs_agente import drive as leitura
from services.cs_documentos import MAX_BYTES, MIMES
from services.perfil_projeto import eh_produto, subareas_de_produto
from services.produto import drive as pasta_drive

logger = logging.getLogger(__name__)

TABELA = "projeto_origens"
_DOCX = MIMES["docx"]
_ID_ARQUIVO = re.compile(r"^https://(?:docs|drive)\.google\.com/(?:document|file)/d/([A-Za-z0-9_-]{10,200})")
_ACEITOS = {leitura._DOC: "docx", "application/pdf": "pdf", _DOCX: "docx", "text/plain": "txt", "text/markdown": "md"}


def projetos(client) -> list[dict]:
    linhas = client.table("projects").select("id, name, client, is_delivered, created_at").in_("subarea", subareas_de_produto()).order("created_at", desc=True).execute().data or []
    return [{"id": p["id"], "nome": p["name"].strip(), "cliente": p["client"].strip(), "entregue": bool(p.get("is_delivered"))} for p in linhas]


def projeto_de_origem(client, project_id: str) -> dict:
    if projeto_contrato.eh_uuid(project_id):
        linhas = client.table("projects").select("id, name, client, subarea").eq("id", project_id).execute().data
        if linhas and eh_produto(linhas[0]):
            return linhas[0]
    raise HTTPException(status_code=404, detail="Projeto de Produto não encontrado")


def candidatos(client, origem: dict, servico=None) -> dict:
    """{pasta: bool, arquivos: [{id, nome, modificado_em}]}. O link "PRD" do projeto vem primeiro."""
    cadastrada = leitura.pasta_cadastrada(client, origem["id"])
    link = comum.ler(lambda: client.table("produto_links").select("url").eq("project_id", origem["id"]).eq("tipo", "prd"))
    do_link = _ID_ARQUIVO.match(link[0]["url"]) if link else None
    achados: dict[str, dict] = {}
    if not (cadastrada or do_link):
        return {"pasta": False, "arquivos": []}
    servico = servico or pasta_drive._servico(origem["subarea"])
    if do_link:
        try:
            f = servico.files().get(fileId=do_link[1], fields="id, name, mimeType, modifiedTime, trashed", supportsAllDrives=True).execute()
            if not f.get("trashed") and f["mimeType"] in _ACEITOS:
                achados[f["id"]] = f
        except Exception as exc:  # noqa: BLE001
            logger.warning("exportar: link do PRD não lido exc=%s", type(exc).__name__)
    if cadastrada:
        raiz = pasta_drive.conferir_pasta(origem["subarea"], cadastrada, servico)["id"]
        for f in leitura._listar(servico, raiz):
            if f["mimeType"] in _ACEITOS and leitura.tipo_pelo_nome(f["name"]) == "prd":
                achados.setdefault(f["id"], f)
    return {"pasta": bool(cadastrada), "arquivos": [{"id": f["id"], "nome": f["name"], "modificado_em": f.get("modifiedTime"), "mime": f["mimeType"]} for f in achados.values()]}


def copiar_prd(client, origem: dict, arquivo_id: str, pessoa_id: str) -> dict:
    """Baixa o PRD do Drive e o guarda como rascunho, no mesmo caminho de quem anexa o arquivo à mão."""
    servico = pasta_drive._servico(origem["subarea"])
    # O id vem do navegador: só vale se for um dos que esta mesma tela ofereceria.
    f = next((a for a in candidatos(client, origem, servico)["arquivos"] if a["id"] == arquivo_id), None)
    if f is None:
        raise HTTPException(status_code=404, detail="Esse arquivo não é um PRD deste projeto de Produto.")
    extensao = _ACEITOS[f["mime"]]
    if f["mime"] == leitura._DOC:
        dados = servico.files().export(fileId=f["id"], mimeType=_DOCX).execute()
    else:
        dados = servico.files().get_media(fileId=f["id"], supportsAllDrives=True).execute()
    if len(dados) > MAX_BYTES:
        raise HTTPException(status_code=422, detail="O PRD passa do tamanho aceito. Baixe uma versão mais leve e anexe à mão.")
    nome = f["nome"] if f["nome"].lower().endswith(f".{extensao}") else f"{f['nome']}.{extensao}"
    return projeto_contrato.guardar_rascunho(client, projeto_contrato.validar("prd", dados, nome), dados, pessoa_id)


def ligar(client, project_id: str, origem_id: str, pessoa_id: str) -> None:
    """Registra de qual projeto de Produto este nasceu. Não desfaz a criação se falhar: o PRD já foi copiado."""
    try:
        client.table(TABELA).upsert({"project_id": project_id, "origem_project_id": origem_id, "criado_por": pessoa_id}, on_conflict="project_id").execute()
    except Exception as exc:  # noqa: BLE001
        logger.warning("exportar: origem não registrada exc=%s", type(exc).__name__)


def origem_de(client, project_id: str) -> str | None:
    linhas = comum.ler(lambda: client.table(TABELA).select("origem_project_id").eq("project_id", project_id))
    return linhas[0]["origem_project_id"] if linhas else None
