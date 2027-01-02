"""Extração estruturada dos documentos, uma vez por documento.

Lê o que o CS anexou, o contrato e o PRD da criação do projeto (pelo texto já guardado) e o onboarding que a Head de CS
confirmou entre os arquivos do gerente ou do discovery. O resto dos arquivos já chega extraído e só é lido no contexto.
"""
from __future__ import annotations

import hashlib
import io
import json
import logging
import re
import zipfile
from datetime import date, datetime
from uuid import uuid4

from models.cs_agente import DadosContrato, ExtracaoOnboarding, ExtracaoReferencia, ExtracaoTranscricao
from services import cs_documentos, projeto_contrato
from services.cs_agente import comum, drive, modelo, perguntas
from services.cs_agente.comum import Delimitador
from services.discovery_redacao import redigir_segredos
from services.documentacao_inicial import MaterialInvalido, ler_arquivo
from services.gemini_key import GeminiApiKeyNotConfigured

logger = logging.getLogger(__name__)

MAX_TENTATIVAS = 3
DESCRICAO = "descricao_projeto"
MIN_DESCRICAO = 40  # menos que isso não diz como o escopo foi combinado
MAX_TRECHOS, MAX_PALAVRAS = 5, 25
COLUNAS = ("id, project_id, origem, documento_id, estado, texto_chars, truncado, extracao, extracao_onboarding, modelo, "
           "input_tokens, output_tokens, cost_usd, tentativas, erro_codigo, extraido_em, aviso_sem_texto_em, "
           "aviso_sem_texto_para, created_at")  # sem `texto`: conteúdo integral não circula


class ExtracaoTranscricaoOnboarding(ExtracaoTranscricao):
    """Uma chamada só para a transcrição de onboarding: ler o texto duas vezes dobraria o custo."""
    onboarding: ExtracaoOnboarding


class SemTexto(Exception):
    """Não sai texto do documento (PDF escaneado, arquivo vazio ou ilegível)."""


_BASE = """Você extrai dados de documentos de projetos do CITi, uma empresa júnior de tecnologia, para a área de Customer Success.
Regras:
- Use somente o que está no documento. Nunca invente, deduza números ou complete lacunas.
- Sem informação: lista vazia ou null.
- Escreva em português do Brasil, com frases curtas.
- Citações em trechos_evidencia e trecho_evidencia são cópias literais do documento, com até 25 palavras cada.
- {cerca}
"""
_TRANSCRICAO = """O documento é a transcrição de uma reunião do projeto: com o cliente ou só do CITi, como a passagem de um gerente para outro.
- com_cliente: false quando nenhum representante do cliente participa. Nesse caso, sinal_satisfacao é null e o que for contado sobre o cliente entra em preocupacoes_do_cliente, elogios ou pedidos_do_cliente só se a fala deixar claro que foi ele quem disse.
- riscos_e_pendencias: o que ficou aberto, travado ou preocupa, com responsável e prazo se ditos. Numa passagem de gerência, é a parte mais importante.
- resumo: 3 a 5 frases, só fatos ditos na reunião.
- sinal_satisfacao: a opção que melhor descreve o tom do cliente, ou null se não der para inferir.
- compromissos: o que o CITi e o cliente prometeram fazer.
- pedidos_do_cliente: marque parece_fora_do_escopo só quando o pedido claramente não está na lista de escopo enviada. Sem lista, use false.
- trechos_evidencia: no máximo 5, os que sustentam o sinal de satisfação e os pedidos.
"""
_ONBOARDING = """É a reunião de onboarding. Preencha também:
- definicao_sucesso: o que o CLIENTE considera sucesso, nas palavras dele, em até 3 frases. Se não ficou claro, null e confianca baixa.
- como_medir: como o cliente vai saber que deu certo (indicador, prazo, comportamento), ou null.
- cadencia_reunioes: a frequência e o formato combinados, ou null.
- trechos_evidencia do onboarding: as falas que sustentam a definição de sucesso.
"""
_REFERENCIA = """O documento é um material de referência do projeto.
- resumo: o que o documento é e o que diz de importante para o projeto.
- tipo_inferido: decida pelo conteúdo, não pelo título. repasse_feedback é o documento que resume uma conversa de feedback do CS com o cliente.
- contrato: só quando o documento é um contrato; nos outros, null. Identifique como ele define o escopo.
  - modalidade_escopo: "fechado" quando há lista definida de entregas; "aberto" quando contrata período, equipe ou capacidade, e as entregas são combinadas ao longo do tempo; "nao_identificado" quando o texto não permite afirmar.
  - vigencia_inicio e vigencia_fim: só se as datas estiverem escritas. duracao_meses: só se estiver escrita. Não calcule uma a partir da outra.
  - trecho_evidencia: cópia literal do trecho que sustenta a modalidade, com até 25 palavras.
  - Não deduza a modalidade pela quantidade de projetos do cliente. Sem trecho que comprove, use "nao_identificado".
- itens_de_escopo: cada funcionalidade ou entregável prometido. Só para contrato, proposta ou PRD; nos outros, lista vazia.
- prazos: marcos com data. Converta para AAAA-MM-DD só se o dia estiver escrito.
- condicoes_relevantes: garantia, homologação, responsabilidades do cliente e o que mais afetar o acompanhamento.
- feedback_do_cliente: preencha quando o documento relata o que o cliente disse, como um repasse de call de feedback ou uma pesquisa. Separe elogios, preocupações e pedidos. Sem relato do cliente, null.
- riscos_e_pendencias: o que está aberto, travado ou preocupa, com responsável e prazo se escritos. Num repasse de gerência, registre todas.
- decisoes e recomendacoes: o que já foi decidido e o que o documento pede que alguém faça.
- data_do_conteudo: a data a que o conteúdo se refere, só se estiver escrita.
- pontos_de_atencao: outros fatos que mudam o acompanhamento. Deixe de fora detalhe técnico sem efeito para o cliente, o prazo ou o squad.
"""


_DESCRICAO_PROJETO = """O documento é a descrição de um projeto que não tem contrato guardado. Identifique como ela define o escopo.
- modalidade_escopo: "fechado" quando há lista definida de entregas; "aberto" quando fala em período, equipe ou capacidade, e as entregas são combinadas ao longo do tempo; "nao_identificado" quando o texto não permite afirmar.
- vigencia_inicio e vigencia_fim: o período do projeto, só se as datas estiverem escritas na descrição. Se faltar só o ano, use o das datas da ficha.
- duracao_meses: só se estiver escrita na descrição.
- trecho_evidencia: cópia literal do trecho da descrição que sustenta a modalidade. Sem trecho que comprove, use "nao_identificado".
"""


# ---------------------------------------------------------------- o que falta extrair

def por_documento(client, project_id: str) -> dict[tuple[str, str], dict]:
    linhas = client.table(comum.EXTRACOES).select(COLUNAS).eq("project_id", project_id).execute().data or []
    return {(l["origem"], l["documento_id"]): l for l in linhas}


def _alvos(client, projeto: dict) -> list[dict]:
    """Referências primeiro: a lista de escopo ajuda a ler os pedidos das transcrições."""
    pid = projeto["id"]
    contratos = comum.ler(lambda: client.table(projeto_contrato.TABELA).select("id, tipo, nome_original, criado_por, texto, created_at")
                          .eq("project_id", pid).eq("atual", True))
    alvos = [{"origem": "contrato_projeto", "id": d["id"], "categoria": "referencia", "tipo": d["tipo"],
              "titulo": f"{'PRD' if d['tipo'] == 'prd' else 'Contrato'} da criação do projeto", "pronto": d.get("texto") or ""} for d in contratos]
    docs = (client.table("cs_documentos").select("id, categoria, tipo, titulo, extensao, criado_por, created_at, data_reuniao")
            .eq("project_id", pid).execute().data or [])
    alvos += [{"origem": "cs_documento", "id": d["id"], "categoria": d["categoria"], "tipo": d.get("tipo"), "titulo": d["titulo"],
               "extensao": d["extensao"]} for d in sorted(docs, key=lambda d: d["categoria"] != "referencia")]
    for a in drive.arquivos(client, pid):
        if a["legivel"]:
            categoria, tipo = drive.classificar(a)
            alvos.append({"origem": drive.ORIGEM, "id": a["id"], "categoria": categoria, "tipo": tipo, "titulo": a["nome"]})
    alvos += [{"origem": p["referencia_tipo"], "id": p["referencia_id"], "categoria": "onboarding", "tipo": "onboarding", "titulo": "Onboarding"}
              for p in perguntas.confirmadas_como(client, pid, ("onboarding",)) if p["referencia_tipo"] in ("ingestion", "discovery_reuniao")]
    descricao = (projeto.get("description") or "").strip()
    if len(descricao) >= MIN_DESCRICAO and not any(a["tipo"] == "contrato" for a in alvos):
        alvos.append({"origem": DESCRICAO, "id": pid, "categoria": "descricao", "tipo": None, "titulo": "Descrição do projeto", "pronto": descricao, "versao": versao(descricao)})
    return alvos


def versao(texto: str) -> str:
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()[:16]


def contrato_da_descricao(client, projeto: dict, extracoes: dict) -> dict | None:
    """O escopo lido da descrição, só enquanto não houver contrato e se a descrição ainda for a mesma."""
    linha = extracoes.get((DESCRICAO, projeto["id"]))
    if not linha or linha["estado"] != "pronto":
        return None
    alvo = next((a for a in _alvos(client, projeto) if a["origem"] == DESCRICAO), None)
    return linha["extracao"]["contrato"] if alvo and linha["extracao"]["versao"] == alvo["versao"] else None


def _falta(linha: dict | None, alvo: dict) -> bool:
    if linha and alvo["origem"] == DESCRICAO and linha["estado"] == "pronto":
        return linha["extracao"]["versao"] != alvo["versao"]  # a descrição mudou
    return linha is None or (linha["estado"] in ("processando", "falhou") and linha["tentativas"] < MAX_TENTATIVAS)


def extrair_pendentes(client, projeto: dict, agora: datetime) -> str | None:
    """Extrai o que falta. Uma falha não impede os outros documentos; devolve o código da última, se houve."""
    erro, feitas, do_drive = None, por_documento(client, projeto["id"]), 0
    for alvo in _alvos(client, projeto):
        linha = feitas.get((alvo["origem"], alvo["id"]))
        if not _falta(linha, alvo):
            continue
        if alvo["origem"] == drive.ORIGEM:
            do_drive += 1
            if do_drive > drive.POR_RODADA:  # pasta grande é lida em partes: `faltam_do_drive` pede a próxima
                continue
        codigo = _extrair(client, projeto, alvo, linha, agora)
        if codigo == "sem_chave":  # sem a chave Gemini nenhum outro vai passar
            return codigo
        erro = codigo or erro
    return erro


def faltam_do_drive(client, projeto: dict) -> int:
    feitas = por_documento(client, projeto["id"])
    return sum(a["origem"] == drive.ORIGEM and _falta(feitas.get((a["origem"], a["id"])), a) for a in _alvos(client, projeto))


# ---------------------------------------------------------------- um documento

def _texto_do(client, projeto: dict, alvo: dict, linha: dict | None) -> str:
    origem = alvo["origem"]
    if origem in ("contrato_projeto", DESCRICAO):  # a v43 já guardou o texto sem segredos; o arquivo nunca é baixado de novo
        texto = alvo["pronto"]
    elif origem == drive.ORIGEM:
        try:
            texto = drive.baixar_texto(client, projeto, alvo["id"])
        except MaterialInvalido as exc:
            raise SemTexto from exc
    elif origem == "cs_documento":
        if linha:
            salvo = client.table(comum.EXTRACOES).select("texto").eq("id", linha["id"]).execute().data
            if salvo and salvo[0].get("texto"):
                return salvo[0]["texto"]
        dados = client.storage.from_(cs_documentos.BUCKET).download(cs_documentos.caminho(projeto["id"], alvo["id"], alvo["extensao"]))
        try:
            texto = ler_arquivo(f"documento.{alvo['extensao']}", cs_documentos.MIMES[alvo["extensao"]].split(";")[0], dados)
        except MaterialInvalido as exc:
            raise SemTexto from exc
    elif origem == "ingestion":
        achado = client.table("ingestions").select("extracted_content").eq("id", alvo["id"]).eq("project_id", projeto["id"]).execute().data
        texto = conteudo_em_texto(achado[0].get("extracted_content") if achado else None)
    else:
        texto = texto_do_discovery(client, projeto["id"], alvo["id"], comum.agora_utc())
    if not texto.strip():
        raise SemTexto
    return redigir_segredos(texto)[0]


def conteudo_em_texto(conteudo: dict | None) -> str:
    """Conteúdo já extraído, sem os metadados e os campos vazios."""
    limpo = {k: v for k, v in (conteudo if isinstance(conteudo, dict) else {}).items() if not k.startswith("_") and v not in (None, "", [], {})}
    return json.dumps(limpo, ensure_ascii=False, sort_keys=True) if limpo else ""


def texto_do_discovery(client, project_id: str, reuniao_id: str, agora: datetime) -> str:
    """A transcrição enquanto existir; expirada, vale o conteúdo estruturado."""
    reuniao = comum.ler(lambda: client.table("discovery_reunioes").select("id, conteudo_estruturado").eq("id", reuniao_id).eq("project_id", project_id))
    if not reuniao:
        return ""
    t = comum.ler(lambda: client.table("discovery_transcricoes").select("conteudo, expira_em").eq("reuniao_id", reuniao_id))
    if t and t[0].get("conteudo") and not (t[0].get("expira_em") and comum.dt(t[0]["expira_em"]) <= agora):
        return t[0]["conteudo"]
    return conteudo_em_texto(reuniao[0].get("conteudo_estruturado"))


def _pedido(client, projeto: dict, alvo: dict, texto: str) -> tuple[type, str, str]:
    """(modelo de saída, prompt do sistema, conteúdo)."""
    cerca = Delimitador()
    sistema = _BASE.format(cerca=cerca.regra())
    partes = [cerca.cercar("ficha", f"Projeto: {projeto.get('name')}\nCliente: {projeto.get('client')}\nTítulo do documento: {alvo['titulo']}")]
    if alvo["categoria"] == "descricao":
        saida, sistema = DadosContrato, sistema + _DESCRICAO_PROJETO
        partes.append(cerca.cercar("datas da ficha", f"Início: {comum.data_br(projeto.get('data_inicio'), True)}. Fim: {comum.data_br(projeto.get('data_fim_contratada'), True)}."))
    elif alvo["categoria"] == "referencia":
        saida, sistema = ExtracaoReferencia, sistema + _REFERENCIA
    elif alvo["categoria"] == "onboarding":
        saida, sistema = ExtracaoOnboarding, sistema + _ONBOARDING
    else:
        from services.cs_agente import escopo  # escopo lê as extrações daqui

        onboarding = alvo["tipo"] == "onboarding"
        saida = ExtracaoTranscricaoOnboarding if onboarding else ExtracaoTranscricao
        sistema += _TRANSCRICAO + (_ONBOARDING if onboarding else "")
        itens = escopo.fontes_de_escopo(client, projeto).itens[:80]
        if itens:
            partes.append(cerca.cercar("lista de escopo", "\n".join(f"- {comum.corte(i.descricao, 200)}" for i in itens)))
    partes.append(cerca.cercar("documento", texto))
    return saida, sistema, "\n\n".join(partes)


def _imagens_do_docx(client, project_id: str, doc_id: str) -> int:
    """O texto sai do DOCX, mas print e tabela colada como figura não: a tela precisa dizer isso."""
    try:
        dados = client.storage.from_(cs_documentos.BUCKET).download(cs_documentos.caminho(project_id, doc_id, "docx"))
        with zipfile.ZipFile(io.BytesIO(dados)) as z:
            return sum(n.startswith("word/media/") for n in z.namelist())
    except Exception as exc:  # noqa: BLE001
        logger.info("cs_agente: imagens do docx não contadas exc=%s", type(exc).__name__)
        return 0


def _links(client, project_id: str, alvo: dict, texto: str) -> int:
    """Quantos links o documento cita. O agente não os abre, mas a tela avisa que existem."""
    achados = set(re.findall(r"https?://[^\s<>()\"']+", texto))
    if alvo.get("extensao") == "docx":  # no Word o endereço fica escondido atrás do texto
        try:
            dados = client.storage.from_(cs_documentos.BUCKET).download(cs_documentos.caminho(project_id, alvo["id"], "docx"))
            with zipfile.ZipFile(io.BytesIO(dados)) as z:
                relacoes = z.read("word/_rels/document.xml.rels").decode("utf-8", "replace")
            achados |= set(re.findall(r'Target="(https?://[^"]+)"', relacoes))
        except Exception as exc:  # noqa: BLE001
            logger.info("cs_agente: links do docx não contados exc=%s", type(exc).__name__)
    return len(achados)


def _conferir_trechos(trechos: list[str], texto_normalizado: str) -> list[str]:
    """Só fica a citação que existe mesmo no documento."""
    validos = [" ".join(t.split()[:MAX_PALAVRAS]) for t in trechos if t and t.strip()]
    return [t for t in validos if comum.normalizar(t) and comum.normalizar(t) in texto_normalizado][:MAX_TRECHOS]


def _conferir(extraido, texto: str) -> tuple[dict | None, dict | None]:
    """(extração, extração do onboarding), com as citações conferidas."""
    base = comum.normalizar(texto)
    dados = extraido.model_dump()
    onboarding = dados.pop("onboarding", None)
    if isinstance(extraido, ExtracaoOnboarding):
        dados, onboarding = None, dados
    if onboarding:
        onboarding["trechos_evidencia"] = _conferir_trechos(onboarding["trechos_evidencia"], base)
        if not (onboarding.get("definicao_sucesso") or "").strip():
            onboarding["definicao_sucesso"] = None
        if not onboarding["definicao_sucesso"] or not onboarding["trechos_evidencia"]:
            onboarding["confianca"] = "baixa"
    if dados and "trechos_evidencia" in dados:
        dados["trechos_evidencia"] = _conferir_trechos(dados["trechos_evidencia"], base)
    for item in [*(dados or {}).get("itens_de_escopo", []), *(dados or {}).get("prazos", [])]:
        item["trecho_evidencia"] = next(iter(_conferir_trechos([item["trecho_evidencia"]], base)), "")
    if dados and dados.get("contrato"):
        dados["contrato"] = _conferir_contrato(dados["contrato"], base) if dados["tipo_inferido"] == "contrato" else None
    if dados and dados.get("com_cliente") is False:
        dados["sinal_satisfacao"] = None  # conversa interna não mede o cliente
    return dados, onboarding


_MESES = ("um", "dois", "três", "quatro", "cinco", "seis", "sete", "oito", "nove", "dez", "onze", "doze")


def _conferir_contrato(c: dict, texto_normalizado: str, anos: frozenset[str] = frozenset()) -> dict:
    """Modalidade sem trecho que exista no contrato vira "não identificado"; data e duração que não estão escritas saem.

    `anos`: os da ficha do projeto, que valem quando a descrição traz dia e mês sem o ano."""
    c["trecho_evidencia"] = next(iter(_conferir_trechos([c["trecho_evidencia"]], texto_normalizado)), "")
    if not c["trecho_evidencia"]:
        c["modalidade_escopo"] = "nao_identificado"
    palavras = set(texto_normalizado.split())
    for campo in ("vigencia_inicio", "vigencia_fim"):
        try:
            dia = date.fromisoformat(c[campo] or "")
            escrita = str(dia.year) in palavras | anos and bool({str(dia.day), f"{dia.day:02d}", f"{dia.day}º"} & palavras)
        except ValueError:
            escrita = False
        if not escrita:
            c[campo] = None
    n = c["duracao_meses"]
    nomes = {str(n), f"{n:02d}", *(_MESES[n - 1:n] if n > 0 else ())} if n else set()
    if not re.search(rf"\b(?:{'|'.join(nomes)})\b(?: \w+)? m[eê]s(?:es)?\b", texto_normalizado) if nomes else True:
        c["duracao_meses"] = None
    return c


def _extrair(client, projeto: dict, alvo: dict, linha: dict | None, agora: datetime) -> str | None:
    tentativas = (linha["tentativas"] if linha else 0) + 1
    extracao_id = linha["id"] if linha else str(uuid4())
    if linha:
        client.table(comum.EXTRACOES).update({"estado": "processando", "tentativas": tentativas, "erro_codigo": None}).eq("id", extracao_id).execute()
    else:
        client.table(comum.EXTRACOES).insert({
            "id": extracao_id, "project_id": projeto["id"], "origem": alvo["origem"], "documento_id": alvo["id"],
            "cs_documento_id": alvo["id"] if alvo["origem"] == "cs_documento" else None,
            "contrato_documento_id": alvo["id"] if alvo["origem"] == "contrato_projeto" else None,
            "estado": "processando", "tentativas": tentativas, "texto_chars": 0, "truncado": False, "aviso_sem_texto_em": None,
            "created_at": agora.isoformat()}).execute()

    def salvar(**campos) -> None:
        client.table(comum.EXTRACOES).update(campos).eq("id", extracao_id).execute()

    try:
        texto = _texto_do(client, projeto, alvo, linha)
        truncado = len(texto) > comum.MAX_CARACTERES
        texto = texto[:comum.MAX_CARACTERES]
        salvar(texto_chars=len(texto), truncado=truncado, **({"texto": texto} if alvo["origem"] in ("cs_documento", drive.ORIGEM) else {}))
        saida, sistema, conteudo = _pedido(client, projeto, alvo, texto)
        extraido, uso = modelo.chamar(client, projeto["id"], "extracao", saida, sistema, conteudo)
        if alvo["origem"] == DESCRICAO:
            anos = frozenset(str(projeto[c])[:4] for c in ("data_inicio", "data_fim_contratada") if projeto.get(c))
            dados, onboarding = {"contrato": _conferir_contrato(extraido.model_dump(), comum.normalizar(texto), anos), "versao": alvo["versao"]}, None
        else:
            dados, onboarding = _conferir(extraido, texto)
        if dados and alvo.get("extensao") == "docx" and (imagens := _imagens_do_docx(client, projeto["id"], alvo["id"])):
            dados["imagens_nao_lidas"] = imagens
        if dados and alvo["origem"] != DESCRICAO and (links := _links(client, projeto["id"], alvo, texto)):
            dados["links_nao_abertos"] = links
    except SemTexto:
        salvar(estado="sem_texto", erro_codigo=None, extraido_em=agora.isoformat())
        return None
    except Exception as exc:  # noqa: BLE001
        codigo = codigo_do_erro(exc)
        logger.warning("cs_agente: extração falhou codigo=%s exc=%s", codigo, type(exc).__name__)
        # Falta de chave não é culpa do documento: não gasta uma das tentativas dele.
        salvar(estado="falhou", erro_codigo=codigo, **({"tentativas": tentativas - 1} if codigo == "sem_chave" else {}))
        return codigo
    salvar(estado="pronto", extracao=dados, extracao_onboarding=onboarding, erro_codigo=None, extraido_em=agora.isoformat(), **uso)
    if alvo["origem"] == "cs_documento" and alvo["categoria"] == "referencia":
        _conferir_tipo(client, projeto["id"], alvo, dados)
    elif alvo["origem"] == drive.ORIGEM and alvo["categoria"] == "referencia":
        _perguntar_drive(client, projeto["id"], alvo, dados)
    return None


def codigo_do_erro(exc: Exception) -> str:
    """Código fixo para a tela: nunca a mensagem da exceção."""
    if isinstance(exc, GeminiApiKeyNotConfigured):
        return "sem_chave"
    return "resposta_invalida" if isinstance(exc, modelo.RespostaInvalida) else "falha_externa"


_ROTULOS = {"contrato": "o contrato", "proposta": "a proposta comercial", "prd": "o PRD"}


def _perguntar_drive(client, project_id: str, alvo: dict, dados: dict) -> None:
    """O conteúdo parece contrato, proposta ou PRD, mas o nome não diz: só vale como escopo depois do sim."""
    inferido = dados["tipo_inferido"]
    if inferido in _ROTULOS and alvo["tipo"] != inferido and dados["confianca"] != "baixa":
        perguntas.criar(client, project_id, tipo="outra", referencia_tipo=drive.ORIGEM, referencia_id=alvo["id"],
                        pergunta=f"O arquivo “{alvo['titulo']}”, da pasta do Drive, é {_ROTULOS[inferido]} deste projeto?",
                        evidencia=dados["resumo"], proposta={"classificar_como": inferido})


def _conferir_tipo(client, project_id: str, alvo: dict, dados: dict) -> None:
    """Guardado como "Outro documento", com o título e o conteúdo dizendo a mesma coisa: corrige sem perguntar."""
    inferido = dados["tipo_inferido"]
    if (alvo["tipo"] or "outro") == "outro" and inferido in perguntas.TIPOS_QUE_CORRIGE and drive.tipo_pelo_nome(alvo["titulo"]) == inferido:
        perguntas.corrigir_tipo(client, alvo["id"], inferido, dados.get("data_do_conteudo"))
        return
    _perguntar_tipo(client, project_id, alvo, dados)


def _perguntar_tipo(client, project_id: str, alvo: dict, dados: dict) -> None:
    nomes = {"contrato": "contrato", "proposta": "proposta comercial", "prd": "PRD", "repasse_feedback": "repasse de uma call de feedback", "outro": "outro documento"}
    inferido, escolhido = dados["tipo_inferido"], alvo["tipo"] or "outro"
    if inferido == escolhido or inferido not in perguntas.TIPOS_QUE_CORRIGE or escolhido not in nomes or dados["confianca"] == "baixa":
        return
    perguntas.criar(client, project_id, tipo="outra", referencia_tipo="cs_documento", referencia_id=alvo["id"],
                    pergunta=f"“{alvo['titulo']}” está guardado como {nomes[escolhido]}, mas parece ser {nomes[inferido]}. Quer mudar o tipo?",
                    evidencia=dados["resumo"], proposta={"classificar_como": inferido, "data": dados.get("data_do_conteudo")})


# ---------------------------------------------------------------- onboarding que vale

def onboarding_atual(client, project_id: str) -> dict | None:
    """O do CS quando existir; sem ele, o que ela confirmou entre os arquivos do gerente ou do discovery."""
    prontas = {k: l for k, l in por_documento(client, project_id).items() if l["estado"] == "pronto" and l.get("extracao_onboarding")}
    docs = client.table("cs_documentos").select("id, data_reuniao, created_at").eq("project_id", project_id).eq("tipo", "onboarding").execute().data or []
    do_cs = [(comum.dia_local(d.get("data_reuniao") or d.get("created_at")) or "", d["id"]) for d in docs if ("cs_documento", d["id"]) in prontas]
    if do_cs:
        data, doc_id = max(do_cs)
        linha = prontas[("cs_documento", doc_id)]
        return {"extracao": linha["extracao_onboarding"], "extraido_em": linha["extraido_em"], "fonte": {"tipo": "cs_documento", "id": doc_id, "data": data or None}}
    na_pasta = {a["id"] for a in drive.arquivos(client, project_id)}
    outras = sorted(((l["created_at"], k, l) for k, l in prontas.items() if k[0] in ("ingestion", "discovery_reuniao") or (k[0] == drive.ORIGEM and k[1] in na_pasta)),
                    key=lambda x: str(x[0]))
    if not outras:
        return None
    _, (origem, doc_id), linha = outras[-1]
    return {"extracao": linha["extracao_onboarding"], "extraido_em": linha["extraido_em"], "fonte": {"tipo": origem, "id": doc_id, "data": _data_de(client, origem, doc_id)}}


def _data_de(client, origem: str, doc_id: str) -> str | None:
    if origem == drive.ORIGEM and (a := comum.ler(lambda: client.table(drive.TABELA).select("id, nome, modificado_em").eq("id", doc_id))):
        return drive.data_pelo_nome(a[0]["nome"], a[0].get("modificado_em")) or comum.dia_local(a[0].get("modificado_em"))
    tabela, coluna = {"ingestion": ("ingestions", "created_at")}.get(origem, ("discovery_reunioes", "ocorrida_em"))
    linha = comum.ler(lambda: client.table(tabela).select(f"id, {coluna}").eq("id", doc_id))
    return comum.dia_local(linha[0].get(coluna)) if linha else None
