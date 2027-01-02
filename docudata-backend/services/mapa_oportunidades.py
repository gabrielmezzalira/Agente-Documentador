"""Mapa de oportunidades: o squad e o agente levantam dores, o gerente filtra e o CS conduz até a negociação.

Uma tabela só (`cs_oportunidades`, v46). Tudo o que cada perfil vê e faz é decidido aqui; a tela só desenha.
- Operacional: registra e vê as próprias.
- Gerente vinculado: registra (já validada), vê todas as do projeto, valida ou descarta as sugeridas.
- CS (líder e owner): vê e conduz as validadas e registra (já validada). Só valida onde não há gerente vinculado.
- CTO e COO: leem o mesmo que o CS. Operações não acessa a área de CS, então também não vê aqui. PTA fica fora.
"""
from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass
from datetime import date, datetime
from uuid import uuid4

from fastapi import HTTPException

from core.observability import falha_externa
from services import cs_documentos, projeto_contrato
from services.acesso import DIRETORIA, GESTAO, OBSERVADORES, exigir_acesso
from services.audit import registrar_auditoria
from services.cs_agente import comum
from services.cs_agente.comum import corte

logger = logging.getLogger(__name__)

TABELA = comum.OPORTUNIDADES
COLUNAS = ("id, project_id, projetos_base, origem, autor_id, titulo, dor, ganho, impactados, quem_impacta, tipo, tipo_sugerido, cliente_falou, "
           "fatos, padrao, interpretacao, oportunidade, pergunta_ao_cliente, confianca, estado, estado_anterior, motivo_descarte, "
           "proximo_passo, prazo, valor_fechado, validada_em, historico, versao, created_at")
MINIMO = 80
CURTO = "Registro muito curto. Descreva com pelo menos 80 caracteres."
TIPOS = ("projeto", "aditivo", "renovacao", "retainer")
ANDAMENTO = ("validada", "apresentada", "qualificada", "negociacao")  # só o CS mexe, depois da validação
NAO_ATIVADO = "As oportunidades ainda não foram ativadas no servidor (migração v46 pendente)."


def traduzir(exc: Exception) -> HTTPException:
    if isinstance(exc, HTTPException):
        return exc
    if comum.migracao_ausente(exc):
        return HTTPException(status_code=503, detail=NAO_ATIVADO)
    return falha_externa("supabase.oportunidades", exc, "Não foi possível acessar as oportunidades", status_code=503)


# ---------------------------------------------------------------- quem é a pessoa neste projeto

@dataclass(frozen=True)
class Perfil:
    """`gerente` e `cs` podem valer juntos: um líder também pode ser o gerente vinculado do projeto."""
    pessoa_id: str
    operacional: bool = False
    gerente: bool = False
    cs: bool = False
    observa: bool = False
    tem_gerente: bool = True

    @property
    def registra(self) -> bool:
        return self.operacional or self.gerente or self.cs

    @property
    def valida(self) -> bool:
        return self.gerente or (self.cs and not self.tem_gerente)

    def ve(self, o: dict) -> bool:
        if self.gerente or (self.operacional and o.get("autor_id") == self.pessoa_id):
            return True
        if self.cs or self.observa:
            # O que o gerente ainda não filtrou, ou descartou antes de validar, não chega ao CS.
            return bool(o.get("validada_em")) or not self.tem_gerente
        return False


def _gerentes(client, project_id: str) -> set[str]:
    """Vinculados que ainda podem agir como gerente. Quem mudou para um cargo sem gestão não conta."""
    vinculos = client.table("projeto_gerentes").select("pessoa_id").eq("project_id", project_id).execute().data or []
    ids = [v["pessoa_id"] for v in vinculos if v.get("pessoa_id")]
    if not ids:
        return set()
    return {p["id"] for p in client.table("pessoa").select("id, cargo").in_("id", ids).execute().data or [] if p.get("cargo") in GESTAO}


def perfil(client, pessoa: dict, project_id: str) -> Perfil:
    """403 para quem não tem acesso ao projeto; 404 se ele não existe ou é do PTA."""
    projeto = client.table("projects").select("id, subarea").eq("id", project_id).execute().data
    if not projeto or projeto[0].get("subarea") == comum.PTA:
        raise HTTPException(status_code=404, detail="Projeto não encontrado")
    pessoa = dict(pessoa)  # exigir_acesso rebaixa o cargo de quem só é operacional neste projeto
    exigir_acesso(client, pessoa, project_id)
    gerentes, cargo = _gerentes(client, project_id), pessoa["cargo"]
    base = {"pessoa_id": pessoa["id"], "tem_gerente": bool(gerentes)}
    if cargo in DIRETORIA:
        return Perfil(observa=True, **base)
    if cargo in OBSERVADORES:
        raise _proibido("As oportunidades são da área de CS, que o seu perfil não acessa.")
    if cargo == "operacional":
        return Perfil(operacional=True, **base)
    return Perfil(gerente=pessoa["id"] in gerentes, cs=cargo in ("lider", "owner"), **base)


def _proibido(detalhe: str) -> HTTPException:
    return HTTPException(status_code=403, detail=detalhe)


# ---------------------------------------------------------------- leitura

def _nomes(client, tabela: str, coluna: str, ids) -> dict[str, str]:
    ids = sorted({i for i in ids if i})
    return {l["id"]: (l.get(coluna) or "").strip() for l in client.table(tabela).select(f"id, {coluna}").in_("id", ids).execute().data or []} if ids else {}


# Fontes que têm um documento para abrir, com o nome que a tela mostra. As outras (funcionalidade, ficha) são só o rótulo.
DOCUMENTOS = {"cs_documento": "documento do CS", "contrato_projeto": "contrato ou PRD do projeto", "drive_arquivo": "arquivo da pasta do Drive", "registro": "registro do squad",
              "arquivo": "arquivo do squad", "discovery_reuniao": "reunião do discovery", "documento": "documento gerado no DocuData"}


def _fatos(o: dict) -> list[dict]:
    """Cada fato com as suas fontes. `ref` abre o documento pela rota da oportunidade, sem expor o id dele."""
    return [{"texto": f["texto"], "fontes": [
        {"rotulo": x.get("rotulo"), "data": x.get("data"), "tipo": DOCUMENTOS.get(x["tipo"]), "ref": f"{i}-{j}" if x["tipo"] in DOCUMENTOS and x.get("id") and x.get("project_id") else None}
        for j, x in enumerate(f["fontes"])]} for i, f in enumerate(o.get("fatos") or [])]


def _para_tela(o: dict, p: Perfil, projetos: dict[str, str], pessoas: dict[str, str]) -> dict:
    saida = {
        **{k: o.get(k) for k in ("id", "titulo", "origem", "dor", "ganho", "impactados", "quem_impacta", "tipo", "tipo_sugerido", "cliente_falou", "estado",
                                 "motivo_descarte", "versao", "created_at")},
        "projeto": projetos.get(o["project_id"]), "minha": bool(o.get("autor_id")) and o["autor_id"] == p.pessoa_id,
        "pode_validar": p.valida and o["estado"] == "sugerida", "pode_conduzir": p.cs and o["estado"] in ANDAMENTO,
        "pode_recuperar": o["estado"] == "descartada" and (p.valida if o.get("estado_anterior") == "sugerida" else p.cs),
    }
    if p.operacional:
        return saida
    saida |= {k: o.get(k) for k in ("padrao", "interpretacao", "oportunidade", "pergunta_ao_cliente", "confianca", "proximo_passo", "prazo", "valor_fechado")}
    saida["fatos"] = _fatos(o)
    saida["projetos"] = [projetos[i] for i in dict.fromkeys([o["project_id"], *(o.get("projetos_base") or [])]) if projetos.get(i)]
    saida["autor"] = pessoas.get(o.get("autor_id"))
    saida["historico"] = [{"em": h["em"], "por": pessoas.get(h.get("por")), "de": h.get("de"), "para": h["para"]} for h in o.get("historico") or [] if h.get("para")]
    return saida


def _montar(client, linhas: list[dict], p: Perfil) -> list[dict]:
    projetos = _nomes(client, "projects", "name", [i for o in linhas for i in (o["project_id"], *(o.get("projetos_base") or []))])
    pessoas = _nomes(client, "pessoa", "nome", [i for o in linhas for i in (o.get("autor_id"), *(h.get("por") for h in o.get("historico") or []))])
    return [_para_tela(o, p, projetos, pessoas) for o in linhas]


def listar(client, pessoa: dict, project_id: str) -> dict:
    p = perfil(client, pessoa, project_id)
    daqui = client.table(TABELA).select(COLUNAS).eq("project_id", project_id).execute().data or []
    visiveis = [o for o in daqui if p.ve(o)]
    if p.cs or p.observa:
        # O mesmo registro aparece nos outros projetos que o sustentam; lá, só depois de validado.
        de_fora = client.table(TABELA).select(COLUNAS).contains("projetos_base", [project_id]).neq("project_id", project_id).execute().data or []
        visiveis += [o for o in de_fora if o.get("validada_em")]
    visiveis.sort(key=lambda o: str(o["created_at"]), reverse=True)
    aguardando = [] if p.operacional else [o["created_at"] for o in daqui if o["estado"] == "sugerida"]
    return {"perfil": {"registra": p.registra, "gerente": p.gerente, "valida": p.valida, "cs": p.cs, "operacional": p.operacional, "tem_gerente": p.tem_gerente},
            "aguardando": {"total": len(aguardando), "mais_antiga": min(aguardando, default=None)}, "itens": _montar(client, visiveis, p)}


def _uma(client, pessoa: dict, oportunidade_id: str) -> tuple[dict, Perfil]:
    """A oportunidade e o perfil no projeto dela. Quem não pode vê-la recebe 404, para não confirmar que existe."""
    linhas = client.table(TABELA).select(COLUNAS).eq("id", oportunidade_id).execute().data if projeto_contrato.eh_uuid(oportunidade_id) else None
    if not linhas:
        raise HTTPException(status_code=404, detail="Oportunidade não encontrada")
    p = perfil(client, pessoa, linhas[0]["project_id"])
    if not p.ve(linhas[0]):
        raise HTTPException(status_code=404, detail="Oportunidade não encontrada")
    return linhas[0], p


def fonte(client, pessoa: dict, oportunidade_id: str, ref: str) -> tuple[str, str, bytes]:
    """(nome do arquivo, mime, conteúdo) do documento que sustenta um fato.

    Decisão da Head de CS (2027-01-01): quem julga a oportunidade pode conferir a origem, mesmo que ela seja de outro projeto. O acesso vale só para
    os documentos citados nela, e cada abertura fica na auditoria. O operacional não abre."""
    o, p = _uma(client, pessoa, oportunidade_id)
    if not (p.gerente or p.cs or p.observa):
        raise _proibido("Só a gestão do projeto abre os documentos.")
    try:
        i, j = (int(x) for x in ref.split("-"))
        f = o["fatos"][i]["fontes"][j] if i >= 0 and j >= 0 else None
    except (ValueError, IndexError):
        f = None
    conteudo = _conteudo(client, f) if f and f.get("tipo") in DOCUMENTOS and f.get("id") and f.get("project_id") else None
    if not conteudo:
        raise HTTPException(status_code=404, detail="O documento de origem não está mais guardado no DocuData.")
    registrar_auditoria(pessoa, f"/oportunidades/{o['id']}/fontes/{ref}", "abrir documento de origem de oportunidade")
    return conteudo


def _conteudo(client, f: dict) -> tuple[str, str, bytes] | None:
    """O arquivo original quando o DocuData o guarda; senão, o texto que o agente leu. Confere sempre o projeto da fonte."""
    from services.cs_agente import extracao

    tipo, doc_id, pid, nome = f["tipo"], f["id"], f["project_id"], f.get("rotulo") or "documento"

    def texto(t: str | None) -> tuple[str, str, bytes] | None:
        return (cs_documentos.nome_para_baixar(nome, "txt"), "text/plain; charset=utf-8", t.encode("utf-8")) if (t or "").strip() else None

    def linha(tabela: str, colunas: str) -> dict | None:
        achado = client.table(tabela).select(colunas).eq("id", doc_id).eq("project_id", pid).execute().data
        return achado[0] if achado else None

    if tipo in ("cs_documento", "contrato_projeto"):
        try:
            if tipo == "contrato_projeto":
                doc, dados = projeto_contrato.baixar(client, pid, doc_id)
            else:
                doc = linha("cs_documentos", "id, extensao")
                if not doc:
                    return None
                dados = client.storage.from_(cs_documentos.BUCKET).download(cs_documentos.caminho(pid, doc_id, doc["extensao"]))
        except HTTPException:
            return None
        except Exception as exc:  # noqa: BLE001
            logger.warning("oportunidades: arquivo de origem não lido exc=%s", type(exc).__name__)
            return None
        return cs_documentos.nome_para_baixar(nome, doc["extensao"]), cs_documentos.MIMES[doc["extensao"]], dados
    if tipo == "drive_arquivo":  # o gerente pode não ter acesso à pasta: vale o texto lido, sem os segredos conhecidos
        lido = client.table(comum.EXTRACOES).select("texto").eq("origem", tipo).eq("documento_id", doc_id).eq("project_id", pid).execute().data
        return texto(lido[0].get("texto") if lido else None)
    if tipo == "discovery_reuniao":
        return texto(legivel(extracao.texto_do_discovery(client, pid, doc_id, comum.agora_utc())))
    if tipo == "documento":
        return texto((linha("generated_docs", "id, content") or {}).get("content"))
    return texto(legivel(extracao.conteudo_em_texto((linha("ingestions", "id, extracted_content") or {}).get("extracted_content"))))


def legivel(texto: str) -> str:
    """O registro do squad é guardado como dados; aqui vira um texto com títulos. O que já é texto fica como está."""
    try:
        dados = json.loads(texto)
    except ValueError:
        return texto

    def escrever(v, nivel: int) -> list[str]:
        recuo = "  " * nivel
        if isinstance(v, dict):
            saida = []
            for k, x in v.items():
                if x in (None, "", [], {}):
                    continue
                nome = str(k).replace("_", " ").capitalize()
                saida += [f"{recuo}{nome}: {x}"] if not isinstance(x, (dict, list)) else [f"{recuo}{nome}:", *escrever(x, nivel + 1)]
            return saida
        if isinstance(v, list):
            return [l for x in v for l in ([f"{recuo}- {x}"] if not isinstance(x, (dict, list)) else [f"{recuo}-", *escrever(x, nivel + 1)])]
        return [f"{recuo}{v}"]

    return "\n".join(escrever(dados, 0)) if isinstance(dados, (dict, list)) else texto


# ---------------------------------------------------------------- escrita

def _limpo(texto: str | None, limite: int) -> str:
    return corte(" ".join((texto or "").split()), limite)


def _campos(dados: dict) -> dict:
    """Os campos que uma pessoa preenche, limpos."""
    return {"titulo": _limpo(dados.get("titulo"), 120), "dor": _limpo(dados.get("dor"), 2000), "ganho": _limpo(dados.get("ganho"), 2000),
            "impactados": list(dict.fromkeys(dados.get("impactados") or [])), "quem_impacta": _limpo(dados.get("quem_impacta"), 200) or None,
            "cliente_falou": bool(dados.get("cliente_falou"))}


def _exigir_completo(c: dict, tipo: str | None, *, pode_nao_saber: bool) -> None:
    if min(len(c["dor"]), len(c["ganho"])) < MINIMO:
        raise HTTPException(status_code=422, detail=CURTO)
    if not c["titulo"] or not c["impactados"]:
        raise HTTPException(status_code=422, detail="Informe o título e quem é impactado.")
    if tipo not in TIPOS and not (pode_nao_saber and tipo == "a_definir"):
        raise HTTPException(status_code=422, detail="Defina o tipo da oportunidade.")


def _evento(por: str | None, de: str | None, para: str | None, agora: datetime, **mudou) -> dict:
    return {"em": agora.isoformat(), "por": por, "de": de, "para": para, **({"mudou": mudou} if mudou else {})}


def nova(project_id: str, origem: str, estado: str, autor_id: str | None, agora: datetime, **campos) -> dict:
    """A linha de qualquer origem, com o primeiro evento do histórico."""
    return {"id": str(uuid4()), "project_id": project_id, "projetos_base": [project_id], "origem": origem, "autor_id": autor_id, "estado": estado,
            "validada_em": agora.isoformat() if estado == "validada" else None, "historico": [_evento(autor_id, None, estado, agora)], "versao": 1,
            "created_at": agora.isoformat(), **campos}


def registrar(client, pessoa: dict, project_id: str, dados: dict) -> dict:
    """Do operacional, vai para o gerente (ou para o CS, sem gerente). Do gerente e do CS, já entra validada."""
    p = perfil(client, pessoa, project_id)
    if not p.registra:
        raise _proibido("Seu perfil só acompanha: não registra oportunidades.")
    campos, tipo = _campos(dados), dados.get("tipo")
    _exigir_completo(campos, tipo, pode_nao_saber=p.operacional)
    if p.operacional:
        linha = nova(project_id, "manual", "sugerida", p.pessoa_id, comum.agora_utc(), **campos, tipo=None, tipo_sugerido=tipo)
    else:
        linha = nova(project_id, "manual", "validada", p.pessoa_id, comum.agora_utc(), **campos, tipo=tipo, tipo_sugerido=None)
    return _montar(client, client.table(TABELA).insert(linha).execute().data, p)[0]


def _gravar(client, o: dict, p: Perfil, versao: int, evento: dict, **mudancas) -> dict:
    """Só grava se ninguém mudou a oportunidade desde que a tela a abriu."""
    salvo = client.table(TABELA).update({**mudancas, "historico": [*(o.get("historico") or []), evento], "versao": o["versao"] + 1}) \
        .eq("id", o["id"]).eq("versao", versao).execute().data
    if not salvo:
        raise HTTPException(status_code=409, detail="Esta oportunidade mudou enquanto você a via. Abra de novo para continuar.")
    return _montar(client, salvo, p)[0]


def validar(client, pessoa: dict, oportunidade_id: str, versao: int, dados: dict) -> dict:
    o, p = _uma(client, pessoa, oportunidade_id)
    if not p.valida:
        raise _proibido("Só o gerente deste projeto valida as oportunidades.")
    if o["estado"] != "sugerida":
        raise HTTPException(status_code=409, detail="Esta oportunidade já foi avaliada.")
    campos, tipo, agora = _campos(dados), dados.get("tipo"), comum.agora_utc()
    _exigir_completo(campos, tipo, pode_nao_saber=False)
    return _gravar(client, o, p, versao, _evento(p.pessoa_id, "sugerida", "validada", agora), **campos, tipo=tipo, estado="validada", validada_em=agora.isoformat())


def descartar(client, pessoa: dict, oportunidade_id: str, versao: int, motivo: str) -> dict:
    o, p = _uma(client, pessoa, oportunidade_id)
    if o["estado"] == "descartada":
        raise HTTPException(status_code=409, detail="Esta oportunidade já foi descartada.")
    if not (p.valida if o["estado"] == "sugerida" else p.cs):
        raise _proibido("Só o gerente deste projeto descarta uma sugestão." if o["estado"] == "sugerida" else "Depois de validada, só o CS altera a oportunidade.")
    motivo = _limpo(motivo, 1000)
    if not motivo:
        raise HTTPException(status_code=422, detail="Diga por que está descartando.")
    return _gravar(client, o, p, versao, _evento(p.pessoa_id, o["estado"], "descartada", comum.agora_utc(), motivo=motivo),
                   estado="descartada", estado_anterior=o["estado"], motivo_descarte=motivo)


def recuperar(client, pessoa: dict, oportunidade_id: str, versao: int) -> dict:
    """Volta para onde estava. Quem recupera é quem podia descartar naquela etapa."""
    o, p = _uma(client, pessoa, oportunidade_id)
    if o["estado"] != "descartada":
        raise HTTPException(status_code=409, detail="Esta oportunidade não está descartada.")
    antes = o.get("estado_anterior") or "sugerida"
    if not (p.valida if antes == "sugerida" else p.cs):
        raise _proibido("Só quem podia descartar esta oportunidade pode recuperá-la.")
    return _gravar(client, o, p, versao, _evento(p.pessoa_id, "descartada", antes, comum.agora_utc()), estado=antes, estado_anterior=None, motivo_descarte=None)


def conduzir(client, pessoa: dict, oportunidade_id: str, versao: int, dados: dict) -> dict:
    """Status, próximo passo, prazo e, em negociação, o valor fechado. Só os campos enviados mudam."""
    o, p = _uma(client, pessoa, oportunidade_id)
    if not p.cs:
        raise _proibido("Depois de validada, só o CS altera a oportunidade.")
    if o["estado"] not in ANDAMENTO:
        raise HTTPException(status_code=409, detail="A oportunidade precisa estar validada para andar.")
    estado = dados.get("estado") or o["estado"]
    novos = {"estado": estado}
    if "proximo_passo" in dados:
        novos["proximo_passo"] = _limpo(dados["proximo_passo"], 300) or None
    if "prazo" in dados:
        novos["prazo"] = dados["prazo"].isoformat() if isinstance(dados["prazo"], date) else None
    if estado != "negociacao":
        if dados.get("valor_fechado") is not None:
            raise HTTPException(status_code=422, detail="O valor fechado só vale quando a oportunidade virou negociação.")
        novos["valor_fechado"] = None  # voltou atrás: não pode continuar somando na receita
    elif "valor_fechado" in dados:
        novos["valor_fechado"] = dados["valor_fechado"]
    mudou = {k: v for k, v in novos.items() if k != "estado" and v != o.get(k)}
    if estado == o["estado"] and not mudou:
        return _montar(client, [o], p)[0]
    evento = _evento(p.pessoa_id, o["estado"] if estado != o["estado"] else None, estado if estado != o["estado"] else None, comum.agora_utc(), **mudou)
    return _gravar(client, o, p, versao, evento, **novos)


# ---------------------------------------------------------------- pedidos da Review

def _chave(descricao: str) -> str:
    return hashlib.sha256(comum.normalizar(descricao).encode("utf-8")).hexdigest()[:32]


def _descricoes(itens) -> dict[str, str]:
    textos = [_limpo(i["descricao"], 2000) for i in itens or [] if isinstance(i, dict) and isinstance(i.get("descricao"), str)]
    return {_chave(t): t for t in textos if comum.normalizar(t)}


def da_review(client, pessoa: dict, project_id: str, sprint: int, ingestion_id: str, pedidos) -> int:
    """Cada pedido novo da tabela "Pedidos fora do escopo" vira uma sugestão para o gerente completar.

    O que já estava numa Review anterior da mesma sprint não entra: assim, reenviar não duplica nem importa Review antiga.
    Nunca levanta: a Review não pode falhar por causa do mapa."""
    try:
        novos = _descricoes(pedidos)
        if not novos:
            return 0
        projeto = client.table("projects").select("id, subarea").eq("id", project_id).execute().data
        if not projeto or projeto[0].get("subarea") == comum.PTA:
            return 0
        anteriores = (client.table("ingestions").select("id, extracted_content").eq("project_id", project_id).eq("sprint_number", sprint)
                      .eq("tipo_documentacao", "review").neq("id", ingestion_id).execute().data or [])
        vistos = {c for a in anteriores for c in _descricoes(((a.get("extracted_content") or {}).get("campos_review") or {}).get("pedidos_fora_escopo_itens"))}
        vistos |= {o["review_chave"] for o in client.table(TABELA).select("review_chave").eq("project_id", project_id).eq("origem", "review").execute().data or []}
        criadas = 0
        for chave, texto in novos.items():
            if chave in vistos:
                continue
            linha = nova(project_id, "review", "sugerida", pessoa["id"], comum.agora_utc(), titulo=corte(texto, 80), dor=texto, ganho="", impactados=[], quem_impacta=None,
                         cliente_falou=True, tipo=None, tipo_sugerido="a_definir", review_chave=chave)
            try:
                client.table(TABELA).insert(linha).execute()
                criadas += 1
            except Exception as exc:  # noqa: BLE001
                if not comum.duplicado(exc):  # a mesma Review enviada duas vezes ao mesmo tempo
                    raise
        return criadas
    except Exception as exc:  # noqa: BLE001
        if not comum.migracao_ausente(exc):
            logger.warning("oportunidades: pedidos da review não registrados exc=%s", type(exc).__name__)
        return 0
