"""O que foi prometido ao cliente e a conferência do que está sendo feito contra isso.

`fontes_de_escopo` é o único lugar que junta as fontes. A conferência nunca lê o arquivo de novo: usa as extrações. O que
não corresponde a nenhuma fonte vira pergunta para a Head de CS, nunca conclusão.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from models.cs_agente import ChecagemEscopo, ClassificacaoArquivos
from services import projeto_contrato
from services.cs_agente import comum, drive, extracao, modelo, perguntas
from services.cs_agente.comum import Delimitador
from services.discovery_redacao import redigir_segredos
from services.perfil_projeto import eh_produto
from services.supabase_paginacao import ler_tudo

MAX_ITENS_BASE = 400
MAX_POR_RODADA = 60
JANELA_TASKS = timedelta(days=30)
ROTULOS = {"contrato": "contrato", "prd": "PRD", "proposta": "proposta"}
RITOS = ("planning", "review", "retrospectiva", "daily", "commit")


@dataclass
class ItemBase:
    descricao: str
    prioridade: int  # 1 contrato e PRD da criação, 2 do CS, 3 do gerente, 4 o que o DocuData já guarda
    rotulo: str
    fonte_tipo: str
    fonte_id: str


@dataclass
class Base:
    itens: list[ItemBase] = field(default_factory=list)
    prazos: list[dict] = field(default_factory=list)
    lacunas: list[str] = field(default_factory=list)
    contrato: dict | None = None  # como o contrato define o escopo, com a fonte
    incompleta: bool = False  # um documento ainda não foi extraído: conferir agora geraria pergunta à toa

    @property
    def tem_documento(self) -> bool:
        return any(i.prioridade <= 3 for i in self.itens)

    def rotulos(self) -> list[str]:
        return list(dict.fromkeys(i.rotulo for i in sorted(self.itens, key=lambda i: i.prioridade)))

    def assinatura(self) -> str:
        return _hash("|".join(sorted(f"{i.fonte_id}:{comum.normalizar(i.descricao)}" for i in self.itens)))


def _hash(texto: str) -> str:
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()[:16]


def funcionalidades(client, project_id: str) -> list[dict]:
    """Com a origem (v43); sem a coluna, todas valem como de origem desconhecida."""
    campos = "id, id_funcional, titulo, descricao, prioridade, status, sprint_alvo, aprovada_em, created_at"

    def consultar(colunas: str):
        return ler_tudo(lambda: client.table("funcionalidades").select(colunas).eq("project_id", project_id).order("id"))

    try:
        return consultar(f"{campos}, origem, origem_documento_id")
    except Exception as exc:  # noqa: BLE001
        if "origem" not in str(exc):
            raise
        return consultar(campos)


def arquivos_do_gerente(client, project_id: str, limite: int = 40) -> list[dict]:
    """Arquivos enviados à sprint, já extraídos no upload. Ritos, commits e eventos de task ficam de fora."""
    campos = "id, sprint_number, file_name, file_type, tipo_documentacao, extracted_content, created_at"
    base = lambda: client.table("ingestions").select(campos).eq("project_id", project_id)  # noqa: E731
    linhas = [
        *(base().eq("tipo_documentacao", "outro").order("created_at", desc=True).limit(limite).execute().data or []),
        *(base().is_("tipo_documentacao", "null").neq("file_type", "task_event").order("created_at", desc=True).limit(limite).execute().data or []),
    ]
    validos = [i for i in linhas if i.get("file_name") and i.get("file_type") != "task_event" and i.get("tipo_documentacao") not in RITOS
               and not i["file_name"].startswith("task_event:")]
    return sorted(validos, key=lambda i: str(i["created_at"]), reverse=True)[:limite]


# ---------------------------------------------------------------- base

def fontes_de_escopo(client, projeto: dict) -> Base:
    pid, base = projeto["id"], Base()
    extracoes = extracao.por_documento(client, pid)

    def documento(origem: str, doc_id: str, prioridade: int, rotulo: str) -> None:
        linha = extracoes.get((origem, doc_id))
        if linha is None or linha["estado"] in ("processando", "falhou"):
            base.incompleta = True
        if not linha or linha["estado"] != "pronto":
            return
        dados = linha.get("extracao") or {}
        # Vale o primeiro contrato que diz a modalidade; se nenhum diz, o de maior prioridade.
        if (c := dados.get("contrato")) and (not base.contrato or (base.contrato["modalidade_escopo"] == "nao_identificado" != c["modalidade_escopo"])):
            base.contrato = {**c, "rotulo": rotulo, "fonte_tipo": origem, "fonte_id": doc_id}
        base.itens += [ItemBase(i["descricao"], prioridade, rotulo, origem, doc_id) for i in dados.get("itens_de_escopo") or [] if i.get("descricao")]
        base.prazos += [{**p, "prioridade": prioridade, "rotulo": rotulo} for p in dados.get("prazos") or [] if p.get("marco")]

    contratos = comum.ler(lambda: client.table("projeto_documentos_contrato").select("id, tipo").eq("project_id", pid).eq("atual", True))
    for d in sorted(contratos, key=lambda d: d["tipo"]):
        documento("contrato_projeto", d["id"], 1, f"{ROTULOS[d['tipo']]} da criação do projeto")
    docs = client.table("cs_documentos").select("id, tipo, titulo").eq("project_id", pid).eq("categoria", "referencia").in_("tipo", list(ROTULOS)).execute().data or []
    for d in docs:
        documento("cs_documento", d["id"], 2, f"{ROTULOS[d['tipo']]} guardado pelo CS ({d['titulo']})")

    confirmados = {p["referencia_id"]: p["proposta"]["classificar_como"] for p in perguntas.confirmadas_como(client, pid, tuple(ROTULOS))
                   if p["referencia_tipo"] == "ingestion"}
    do_drive = {p["referencia_id"] for p in perguntas.confirmadas_como(client, pid, tuple(ROTULOS)) if p["referencia_tipo"] == drive.ORIGEM}
    for a in drive.arquivos(client, pid):
        linha = extracoes.get((drive.ORIGEM, a["id"])) or {}
        tipo = (linha.get("extracao") or {}).get("tipo_inferido")
        if tipo in ROTULOS and (drive.tipo_pelo_nome(a["nome"]) == tipo or a["id"] in do_drive):
            documento(drive.ORIGEM, a["id"], 3, f"{ROTULOS[tipo]} na pasta do Drive ({a['nome']})")
    if not base.contrato and (c := extracao.contrato_da_descricao(client, projeto, extracoes)):
        base.contrato = {**c, "rotulo": "descrição do projeto", "fonte_tipo": extracao.DESCRICAO, "fonte_id": pid}
    for i in arquivos_do_gerente(client, pid) if confirmados else []:
        if i["id"] in confirmados:
            conteudo = i.get("extracted_content") or {}
            rotulo = f"{ROTULOS[confirmados[i['id']]]} anexado pelo gerente ({i['file_name']})"
            textos = [*(conteudo.get("tarefas") or []), *(conteudo.get("decisoes") or []), conteudo.get("resumo"), conteudo.get("contexto_cliente")]
            base.itens += [ItemBase(t, 3, rotulo, "ingestion", i["id"]) for t in textos if isinstance(t, str) and t.strip()]

    base.itens += [ItemBase(f"{f.get('id_funcional') or ''} {f['titulo']}. {comum.corte(f.get('descricao'), 300)}".strip(), 4,
                            "escopo importado do contrato", "funcionalidade", f["id"])
                   for f in funcionalidades(client, pid) if f.get("origem") == "importada_contrato"]
    if eh_produto(projeto):
        requisitos = comum.ler(lambda: client.table("requisitos").select("id, codigo, titulo, descricao, status").eq("project_id", pid))
        base.itens += [ItemBase(f"{r['codigo']} {r['titulo']}. {comum.corte(r.get('descricao'), 300)}", 4, "requisitos do discovery", "requisito", r["id"])
                       for r in requisitos if r["status"] != "rejeitado"]
        iniciais = (client.table("generated_docs").select("id, content, created_at").eq("project_id", pid).eq("doc_type", "documentacao_inicial")
                    .order("created_at", desc=True).limit(1).execute().data or [])
        base.itens += [ItemBase(comum.corte(d["content"], 12_000), 4, "documentação inicial", "documento", d["id"]) for d in iniciais]
    if not base.tem_documento and set(projeto_contrato.dispensados(client, pid)) != {"contrato", "prd"}:
        base.lacunas.append("Falta o contrato ou o PRD com texto: o escopo só pode ser comparado com o que já está no DocuData."
                            if base.itens else "Falta o contrato ou o PRD: não há com o que comparar o escopo.")
    return base


def prazos(base: Base) -> list[dict]:
    """Um por marco. Se duas fontes se contradizem, vale a de maior prioridade."""
    melhores: dict[str, dict] = {}
    for p in sorted(base.prazos, key=lambda p: p["prioridade"]):
        melhores.setdefault(comum.normalizar(p["marco"]), p)
    return list(melhores.values())


# ---------------------------------------------------------------- o que examinar

def _a_examinar(client, projeto: dict, base: Base, agora: datetime) -> list[dict]:
    pid = projeto["id"]
    funcs = funcionalidades(client, pid)
    cobertas = {f["id"] for f in funcs if f.get("origem") == "importada_contrato"}
    if eh_produto(projeto):  # funcionalidade promovida de um requisito já nasceu do escopo
        cobertas |= {r["funcionalidade_id"] for r in comum.ler(lambda: client.table("requisitos").select("id, funcionalidade_id").eq("project_id", pid)) if r.get("funcionalidade_id")}
    itens = []
    for f in funcs:
        # Origem nula é desconhecida: só dá para conferir contra um documento, nunca presumir.
        if f["id"] in cobertas or not (f.get("origem") == "manual" or base.tem_documento):
            continue
        itens.append({"tipo": "funcionalidade", "id": f["id"], "titulo": f["titulo"], "descricao": f.get("descricao"), "nome": "funcionalidade"})
    desde = (agora - JANELA_TASKS).isoformat()
    tasks = ler_tudo(lambda: client.table("tasks").select("id, titulo, descricao, funcionalidade_id, created_at")
                     .eq("project_id", pid).gte("created_at", desde).order("id"))
    # Task ligada a uma funcionalidade é conferida por ela.
    itens += [{"tipo": "task", "id": t["id"], "titulo": t["titulo"], "descricao": t.get("descricao"), "nome": "task"}
              for t in tasks if not t.get("funcionalidade_id")]
    for i in itens:
        i["chave"] = f"{i['tipo']}:{i['id']}:{_hash(comum.normalizar(i['titulo'] + ' ' + (i['descricao'] or '')))}"
    return itens


_SISTEMA = """Você confere se o que um squad está fazendo foi prometido ao cliente.
Recebe a base de escopo (contrato, PRD, proposta e escopo cadastrado) e uma lista de itens (funcionalidades e tasks).
Para cada item, devolva o mesmo ref e diga se ele corresponde a algum item da base.
Regras:
- corresponde = true quando o item faz parte, detalha, prepara ou é meio técnico para algo da base. Exemplos: configurar ambiente, corrigir erro, testar, documentar, publicar, reunião.
- corresponde = false só quando o item entrega ao cliente algo que nenhum item da base cobre.
- Na dúvida, true.
- motivo: uma frase curta dizendo o que faltou na base. Não invente cláusula nem seção.
- {cerca}
"""


def conferir(client, projeto: dict, estado: dict, agora: datetime) -> None:
    """Confere só o que é novo desde a última vez; se a base mudou, confere tudo de novo."""
    base = fontes_de_escopo(client, projeto)
    if not base.itens or base.incompleta:
        return
    if base.contrato and base.contrato["modalidade_escopo"] == "aberto":
        return  # as entregas são combinadas ao longo do período: o que é novo não é mudança de escopo
    assinatura = base.assinatura()
    guardados = set(estado.get("escopo_vistos") or [])
    arquivos = {v for v in guardados if v.startswith("arquivo:")}  # classificação de arquivo não depende da base
    vistos = guardados if estado.get("escopo_base") == assinatura else set()
    itens = _a_examinar(client, projeto, base, agora)
    novos = [i for i in itens if i["chave"] not in vistos][:MAX_POR_RODADA]
    if novos:
        modelo.exigir_folga(client, projeto["id"], agora, manual=False)
        cerca = Delimitador()
        linhas_base = "\n".join(f"- [{i.rotulo}] {comum.corte(i.descricao, 12_000 if i.fonte_tipo == 'documento' else 400)}"
                                for i in sorted(base.itens, key=lambda i: i.prioridade)[:MAX_ITENS_BASE])
        linhas_itens = "\n".join(f"- ref {n} ({i['nome']}): {comum.corte(i['titulo'], 200)}. {comum.corte(i['descricao'], 400)}" for n, i in enumerate(novos, 1))
        conteudo = "\n\n".join([cerca.cercar("base de escopo", redigir_segredos(linhas_base)[0]), cerca.cercar("itens", redigir_segredos(linhas_itens)[0])])
        saida, _ = modelo.chamar(client, projeto["id"], "escopo", ChecagemEscopo, _SISTEMA.format(cerca=cerca.regra()), conteudo)
        respostas = {r.ref.strip().removeprefix("ref").strip(): r for r in saida.itens}
        consultadas = ", ".join(base.rotulos())
        for n, item in enumerate(novos, 1):
            r = respostas.get(str(n))
            if r is None:
                continue  # sem resposta não é "fora do escopo": volta na próxima rodada
            if not r.corresponde:
                perguntas.criar(client, projeto["id"], tipo="possivel_fora_escopo", referencia_tipo=item["tipo"], referencia_id=item["id"],
                                pergunta=f"A {item['nome']} “{comum.corte(item['titulo'], 160)}” não aparece no que foi prometido. É uma mudança de escopo?",
                                evidencia=f"{comum.corte(r.motivo, 500)} Fontes consultadas: {consultadas}.".strip())
            vistos.add(item["chave"])
    atuais = {i["chave"] for i in itens}
    client.table(comum.ESTADO).update({"escopo_base": assinatura, "escopo_vistos": sorted(vistos & atuais | arquivos)}).eq("project_id", projeto["id"]).execute()


# ---------------------------------------------------------------- arquivos do gerente sem tipo

_SISTEMA_ARQUIVOS = """Você classifica arquivos de um projeto pelo resumo do conteúdo.
Tipos: contrato, proposta (proposta comercial), prd (documento de requisitos), onboarding (transcrição ou ata da reunião de início com o cliente, também chamada de kickoff) e outro.
Devolva o mesmo ref para cada arquivo. Use outro sempre que não tiver certeza. motivo: uma frase curta.
{cerca}
"""
_NOMES = {"contrato": "o contrato", "proposta": "a proposta comercial", "prd": "o PRD", "onboarding": "o registro do onboarding"}


def classificar_arquivos(client, projeto: dict, agora: datetime) -> None:
    """Contrato, PRD, proposta e onboarding podem chegar como arquivo comum. O agente reconhece, e a Head de CS confirma."""
    pid = projeto["id"]
    conhecidas = {(p["referencia_tipo"], p["referencia_id"]) for p in perguntas.listar(client, pid)}
    estado = client.table(comum.ESTADO).select("escopo_vistos").eq("project_id", pid).execute().data or [{}]
    vistos = set(estado[0].get("escopo_vistos") or [])
    tem_onboarding = extracao.onboarding_atual(client, pid) is not None or bool(
        client.table("cs_documentos").select("id").eq("project_id", pid).eq("tipo", "onboarding").limit(1).execute().data)
    if not tem_onboarding:
        reunioes = comum.ler(lambda: client.table("discovery_reunioes").select("id, tipo, ocorrida_em").eq("project_id", pid).eq("tipo", "contexto_empresa"))
        for r in reunioes:
            if ("discovery_reuniao", r["id"]) not in conhecidas:
                perguntas.criar(client, pid, tipo="outra", referencia_tipo="discovery_reuniao", referencia_id=r["id"],
                                pergunta=f"A reunião de discovery de {comum.data_br(r.get('ocorrida_em'))} é o onboarding deste projeto?",
                                evidencia="É a reunião de contexto da empresa. Com o sim, o agente tira dela a definição de sucesso.",
                                proposta={"classificar_como": "onboarding"})
    novos = [a for a in arquivos_do_gerente(client, pid) if f"arquivo:{a['id']}" not in vistos and ("ingestion", a["id"]) not in conhecidas]
    if not novos:
        return
    cerca = Delimitador()
    linhas = "\n".join(f"- ref {n}: {a['file_name']}. {comum.corte(extracao.conteudo_em_texto(a.get('extracted_content')), 900)}" for n, a in enumerate(novos, 1))
    saida, _ = modelo.chamar(client, pid, "classificacao", ClassificacaoArquivos, _SISTEMA_ARQUIVOS.format(cerca=cerca.regra()),
                             cerca.cercar("arquivos", redigir_segredos(linhas)[0]))
    respostas = {r.ref.strip().removeprefix("ref").strip(): r for r in saida.arquivos}
    for n, a in enumerate(novos, 1):
        r = respostas.get(str(n))
        if r and r.tipo in _NOMES and not (r.tipo == "onboarding" and tem_onboarding):
            perguntas.criar(client, pid, tipo="outra", referencia_tipo="ingestion", referencia_id=a["id"],
                            pergunta=f"O arquivo “{comum.corte(a['file_name'], 120)}”, anexado na Sprint {a['sprint_number']}, é {_NOMES[r.tipo]} deste projeto?",
                            evidencia=comum.corte(r.motivo, 500), proposta={"classificar_como": r.tipo})
    vistos |= {f"arquivo:{a['id']}" for a in novos}
    client.table(comum.ESTADO).update({"escopo_vistos": sorted(vistos)}).eq("project_id", pid).execute()
