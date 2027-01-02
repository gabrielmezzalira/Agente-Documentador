"""Contexto do retrato: o que o DocuData sabe do projeto, filtrado, resumido e limitado por código.

Cada fato vira um `Item` com a sua fonte. `chave` é o que entra no hash: assim, um número que muda sozinho com o passar
dos dias (porcentagem do prazo) não gera retrato novo, mas uma mudança de verdade gera.
"""
from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from services import projeto_contrato, ritos
from services.acesso import gerentes_por_projeto
from services.acompanhamento import montar_detalhe
from services.cs_agente import anexos, campos, comum, drive, escopo, extracao, fase, perguntas
from services.cs_agente.comum import Delimitador, corte, data_br, dt, ler
from services.discovery_redacao import redigir_segredos
from services.produto import exportar
from services.perfil_projeto import eh_produto, perfil_do_projeto
from services.supabase_paginacao import ler_tudo

logger = logging.getLogger(__name__)

JANELA = timedelta(days=30)
MINIMO_AVALIADOS = 3  # com menos gente, a média do squad entregaria a nota de alguém
NOMES_RITO = {"planning": "Planning", "review": "Review", "retrospectiva": "Retrospectiva", "daily": "Daily"}
_IGNORADOS = ("squad", "subarea", "periodo_inicio", "periodo_fim", "horas_disponiveis", "horas_estimadas")


@dataclass
class Item:
    texto: str
    fonte: dict | None = None  # {tipo, id, data, rotulo}
    chave: str | None = None  # None: o próprio texto; "": fora do hash


@dataclass
class Contexto:
    projeto: dict
    fase: str
    blocos: list[tuple[str, list[Item]]] = field(default_factory=list)
    lacunas: list[str] = field(default_factory=list)
    atencao: list[str] = field(default_factory=list)  # próximas reuniões: entram no retrato por código
    divergencias: list[str] = field(default_factory=list)
    melhorar: list[dict] = field(default_factory=list)
    respostas: list[dict] = field(default_factory=list)  # perguntas respondidas
    fontes: dict[str, dict] = field(default_factory=dict)  # F1 -> fonte, preenchido ao renderizar

    def bloco(self, titulo: str, itens: list[Item]) -> None:
        if itens:
            self.blocos.append((titulo, itens))

    def hash(self) -> str:
        estavel = {
            "fase": self.fase, "lacunas": sorted(self.lacunas), "atencao": sorted(self.atencao), "divergencias": sorted(self.divergencias),
            "blocos": [[t, sorted(i.texto if i.chave is None else i.chave for i in itens if i.chave != "")] for t, itens in self.blocos],
        }
        return hashlib.sha256(json.dumps(estavel, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()

    def renderizar(self, cerca: Delimitador, limite: int = comum.MAX_CONTEXTO) -> str:
        """Texto do prompt, na ordem de importância. O que passa do limite fica de fora, e isso vira lacuna."""
        self.fontes, partes, usados, cortou = {}, [], 0, False
        por_fonte: dict[str, str] = {}
        for titulo, itens in self.blocos:
            linhas = []
            for item in itens:
                codigo = ""
                if item.fonte:
                    chave = f"{item.fonte['tipo']}:{item.fonte.get('id')}"
                    codigo = por_fonte.get(chave) or f"F{len(por_fonte) + 1}"
                linha = f"- {f'[{codigo}] ' if codigo else ''}{redigir_segredos(item.texto)[0]}"
                if usados + len(linha) > limite:
                    cortou = True
                    continue
                if codigo:
                    por_fonte[chave] = codigo
                    self.fontes[codigo] = item.fonte
                usados += len(linha)
                linhas.append(linha)
            if linhas:
                partes.append(cerca.cercar(titulo, "\n".join(linhas)))
        if cortou:
            self.lacunas = comum.sem_repetir([*self.lacunas, "O projeto tem mais registros do que cabe numa leitura: os menos importantes ficaram de fora."])
        return "\n\n".join(partes)


def _fonte(tipo: str, id_, data, rotulo: str) -> dict:
    return {"tipo": tipo, "id": id_, "data": comum.dia_local(data), "rotulo": rotulo}


def _num(v) -> str:
    return "sem dado" if v is None else f"{v:g}".replace(".", ",")


# ---------------------------------------------------------------- blocos essenciais

def _ficha(ctx: Contexto, client) -> None:
    p = ctx.projeto
    gerentes = ", ".join(f"{g['nome']} ({g['email']})" for g in gerentes_por_projeto(client).get(p["id"], [])) or p.get("gerente_email") or "sem gerente vinculado"
    fonte = _fonte("projeto", p["id"], p.get("created_at"), "Ficha do projeto")
    ctx.bloco("ficha do projeto", [
        Item(f"Projeto {p['name']}. Responsável no cliente: {p.get('client') or 'não informado'}. Gerente: {gerentes}. Squad: {p.get('squad') or 'não informado'}.", fonte),
        Item(f"Descrição: {corte(p.get('description'), 1500) or 'vazia'}.", fonte),
        Item(f"Início: {data_br(p.get('data_inicio'), True)}. Fim do contrato: {data_br(p.get('data_fim_contratada'), True)}. "
             f"Garantia: {p.get('periodo_garantia_dias') if p.get('periodo_garantia_dias') is not None else fase.GARANTIA_PADRAO} dias.", fonte),
        Item(f"Fase calculada: {ctx.fase}.", fonte),
    ])
    if not (p.get("description") or "").strip():
        ctx.lacunas.append("A descrição do projeto está vazia.")
    if not (p.get("data_inicio") and p.get("data_fim_contratada")):
        ctx.lacunas.append("Faltam as datas do contrato.")


def _numeros(ctx: Contexto, client, tasks: list[dict], agora: datetime) -> None:
    d = montar_detalhe(client, ctx.projeto["id"], agora)
    if not d:
        return
    n, fonte = d["numeros"], _fonte("acompanhamento", ctx.projeto["id"], agora.isoformat(), "Acompanhamento do DocuData")
    prazo = n["pct_prazo"]
    itens = [
        Item(f"Situação pelas regras: {d['diagnostico']}", fonte, chave=f"{d['status']}:{','.join(sorted(s['codigo'] for s in d['sinais']))}"),
        Item(f"Prazo consumido: {_num(prazo)}%. Escopo concluído: {_num(n['pct_escopo'])}%. SPI da última sprint fechada: {_num(n['spi_ultima_fechada'])}. "
             f"Tasks travadas: {n['travadas']}.", fonte,
             chave=f"{None if prazo is None else int(prazo // 10)}:{n['pct_escopo']}:{n['spi_ultima_fechada']}:{n['travadas']}"),
    ]
    sprints = client.table("sprints").select("id, numero, iniciada, data_inicio, data_fim, status_saude, plano_correcao, avaliacao_completa_em").eq("project_id", ctx.projeto["id"]).execute().data or []
    por_numero = {s["numero"]: s for s in d["sprints"]}
    for s in sorted(sprints, key=lambda s: s["numero"]):
        if s.get("iniciada") is False:
            itens.append(Item(f"Sprint {s['numero']}: planejada, ainda não iniciada.", _fonte("sprint", s["id"], s.get("data_inicio"), f"Sprint {s['numero']}")))
            continue
        x = por_numero.get(s["numero"], {})
        surgidos = sum(t.get("pontos") or 0 for t in tasks if t.get("sprint_id") == s["id"] and t.get("surgiu_na_sprint") and not t.get("extra"))
        itens.append(Item(
            f"Sprint {s['numero']} ({data_br(s.get('data_inicio'))} a {data_br(s.get('data_fim'))}, {'fechada' if s.get('avaliacao_completa_em') else 'aberta'}): "
            f"{_num(x.get('realizado'))} de {_num(x.get('previsto'))} pontos, {surgidos} marcados como surgidos na sprint, SPI {_num(x.get('spi'))}, "
            f"meta {'batida' if x.get('meta_batida') else 'não batida' if x.get('meta_batida') is False else 'sem registro'}. "
            f"Saúde marcada pelo gerente: {s.get('status_saude') or 'não marcada'}."
            + (f" Plano de correção: {corte(s['plano_correcao'], 500)}" if s.get("plano_correcao") else ""),
            _fonte("sprint", s["id"], s.get("data_inicio"), f"Sprint {s['numero']}")))
    meta, atual = d["meta"], d["sprint_atual"]
    if atual:
        if meta["total"]:
            itens.append(Item(f"Meta da Sprint {atual['numero']}: {meta['entregues']} de {meta['total']} funcionalidades entregues ({', '.join(corte(f['titulo'], 80) for f in meta['funcionalidades'][:8])}).", fonte))
        else:
            ctx.lacunas.append(f"A Sprint {atual['numero']} está sem meta.")
        saude = next((s.get("status_saude") for s in sprints if s["numero"] == atual["numero"]), None)
        esgotado = prazo is not None and prazo >= 100 and (n["pct_escopo"] or 0) < 100
        if saude == "verde" and (esgotado or d["status"] == "critico"):
            ctx.divergencias.append(f"A Sprint {atual['numero']} está marcada como verde, mas "
                                    + ("o prazo do contrato acabou com escopo aberto." if esgotado else "os números do projeto estão críticos."))
    ctx.bloco("números calculados e sprints", itens)


def _funcionalidades(ctx: Contexto, client, agora: datetime) -> None:
    funcs = escopo.funcionalidades(client, ctx.projeto["id"])
    if not funcs:
        ctx.lacunas.append("Nenhuma funcionalidade cadastrada no escopo.")
        return
    itens = [Item(f"{f.get('id_funcional') or ''} {corte(f['titulo'], 120)}: {f.get('status')}, prioridade {f.get('prioridade') or 'sem'}, sprint alvo {f.get('sprint_alvo') or 'sem'}"
                  f"{', aprovada no DocuData pelo CITi (não é aceite do cliente)' if f.get('aprovada_em') else ''}.".strip(),
                  _fonte("funcionalidade", f["id"], f.get("aprovada_em") or f.get("created_at"), f.get("id_funcional") or "Funcionalidade")) for f in funcs[:120]]
    nomes = {f["id"]: f.get("id_funcional") or f["titulo"] for f in funcs}
    transicoes = ler(lambda: client.table("transicoes_status").select("id, funcionalidade_id, campo, de, para, motivo, timestamp")
                     .in_("funcionalidade_id", list(nomes)[:200]).gte("timestamp", (agora - timedelta(days=14)).isoformat()).order("timestamp", desc=True).limit(20))
    itens += [Item(f"{data_br(t['timestamp'])}: {nomes.get(t['funcionalidade_id'])} mudou {t['campo']} de {t['de']} para {t['para']}. {corte(t.get('motivo'), 200)}".strip(),
                   _fonte("funcionalidade", t["funcionalidade_id"], t["timestamp"], str(nomes.get(t["funcionalidade_id"]))), chave="") for t in transicoes]
    ctx.bloco("funcionalidades", itens)


def sem_duplicados(registros: list[dict]) -> list[dict]:
    """O mesmo registro salvo várias vezes vale uma vez só; fica o mais recente."""
    unicos: dict[tuple, dict] = {}
    for r in sorted(registros, key=lambda r: str(r["created_at"]), reverse=True):
        conteudo = comum.normalizar(extracao.conteudo_em_texto(r.get("extracted_content")))
        unicos.setdefault((r.get("tipo_documentacao"), r.get("sprint_number"), conteudo), r)
    return list(unicos.values())


def _registros(ctx: Contexto, client, agora: datetime) -> None:
    pid = ctx.projeto["id"]
    linhas = ler_tudo(lambda: client.table("ingestions").select("id, sprint_number, tipo_documentacao, extracted_content, created_at")
                      .eq("project_id", pid).in_("tipo_documentacao", ["planning", "review", "retrospectiva"]).order("created_at", desc=True))
    linhas = sem_duplicados(linhas)

    def texto(r: dict) -> str:
        conteudo = {k: v for k, v in (r.get("extracted_content") or {}).items() if k not in _IGNORADOS}
        return f"{NOMES_RITO[r['tipo_documentacao']]} da Sprint {r['sprint_number']} ({data_br(r['created_at'])}): {corte(extracao.conteudo_em_texto(conteudo), 3000)}"

    ctx.bloco("registros do squad", [Item(texto(r), _fonte("registro", r["id"], r["created_at"], f"{NOMES_RITO[r['tipo_documentacao']]} da Sprint {r['sprint_number']}")) for r in linhas[:12]])
    if perfil_do_projeto(ctx.projeto).tem_cerimonias:
        feitos = {(r["tipo_documentacao"], r["sprint_number"]) for r in linhas}
        sprints = client.table("sprints").select("id, numero, iniciada, avaliacao_completa_em, data_fim").eq("project_id", pid).execute().data or []
        hoje = agora.astimezone(comum.FUSO).date().isoformat()
        for s in sorted((s for s in sprints if s.get("iniciada") is not False), key=lambda s: s["numero"]):
            if ("planning", s["numero"]) not in feitos:
                ctx.lacunas.append(f"Sem Planning da Sprint {s['numero']}.")
            acabou = s.get("avaliacao_completa_em") or (s.get("data_fim") and str(s["data_fim"])[:10] < hoje)
            if acabou and ("review", s["numero"]) not in feitos:
                ctx.lacunas.append(f"Sem Review da Sprint {s['numero']}.")


def _ritos_e_relatorios(ctx: Contexto, client, agora: datetime) -> set[str]:
    """Devolve os ids das atas que já entraram aqui, para não repetir entre os arquivos."""
    pid, usadas = ctx.projeto["id"], set()
    if ctx.projeto.get("subarea") != ritos.SUBAREA:
        return usadas
    try:
        dados = ritos.carregar(client, [pid])[pid]
    except Exception as exc:  # noqa: BLE001
        if not ritos.migracao_ausente(exc):
            raise
        return usadas
    relatorios = []
    for r in sorted(dados["relatorios"], key=lambda r: r["sprint_number"], reverse=True)[:2]:
        enviado = r.get("lideranca")
        corpo, pessoas = (enviado.get("texto"), enviado.get("pessoas")) if enviado else (r.get("texto"), r.get("pessoas"))
        fonte = _fonte("relatorio_sprint", r["id"], r.get("enviado_lideranca_em") or r.get("updated_at"), f"Relatório da Sprint {r['sprint_number']}")
        if corpo:
            relatorios.append(Item(f"Relatório da Sprint {r['sprint_number']} ({'enviado à liderança' if enviado else 'rascunho'}): {corte(corpo, 3000)}", fonte))
        # Sem nome, nota nem o recado reservado: serve para entender o squad, não para falar de alguém.
        for campo, nome in (("forte", "Pontos fortes no squad"), ("melhorar", "O que melhorar no squad"), ("acao", "Próximas ações")):
            textos = sorted(corte(p.get(campo), 300) for p in pessoas or [] if (p.get(campo) or "").strip())
            if textos:
                relatorios.append(Item(f"{nome}, Sprint {r['sprint_number']}, sem identificar pessoas: {' | '.join(textos)}", fonte))
    ctx.bloco("relatório da sprint", relatorios)

    itens, sem_registro = [], []
    vivos = sorted((r for r in dados["ritos"] if not r.get("cancelado")), key=lambda r: dt(r["inicio"]))
    passados = [r for r in vivos if dt(r["fim"]) <= agora and dt(r["inicio"]) >= agora - JANELA]
    atas = {}
    ids = [r["ingestion_id"] for r in passados if r.get("ingestion_id")]
    if ids:
        atas = {i["id"]: i for i in client.table("ingestions").select("id, extracted_content, created_at").in_("id", ids).execute().data or []}
    for r in passados:
        nome = f"{ritos.NOMES[r['tipo']]} de {data_br(r['inicio'])}"
        fonte = _fonte("rito", r["id"], r["inicio"], nome)
        status = ritos.status_do_rito(r, dados["docs"], agora)
        if status in ("pendente", "atrasado"):
            sem_registro.append((nome, fonte))
            ctx.lacunas.append(f"{nome} sem registro: não dá para saber se aconteceu.")
            itens.append(Item(f"{nome} (“{corte(r['titulo'], 100)}”) estava na agenda e não tem registro.", fonte))
            continue
        if status == "opcional":
            continue
        if r.get("sem_transcricao"):
            ctx.lacunas.append(f"{nome} foi online e ficou sem transcrição.")
        situacao = {"online": "aconteceu online", "presencial": "aconteceu presencialmente", "nao_aconteceu": "não aconteceu"}.get(r.get("situacao"), "tem documento")
        ata = atas.get(r.get("ingestion_id"))
        if ata:
            usadas.add(ata["id"])
        itens.append(Item(f"{nome} {situacao}. {corte(r.get('registro'), 800)} {('Ata da transcrição: ' + corte(extracao.conteudo_em_texto(ata.get('extracted_content')), 3000)) if ata else ''}".strip(), fonte))
    if len(sem_registro) >= 2:
        ctx.melhorar.append({"texto": f"{len(sem_registro)} reuniões dos últimos 30 dias ficaram sem registro.", "evidencia": ", ".join(n for n, _ in sem_registro[:6]),
                             "fonte": sem_registro[-1][1], "quem_cobrar": "gerente do projeto"})
    futuros = [r for r in vivos if agora < dt(r["inicio"]) <= agora + JANELA]
    for tipo, nome in (("cliente", "Reunião com o cliente"), ("review", "Review")):
        proximo = next((r for r in futuros if r["tipo"] == tipo), None)
        if proximo:
            quando = dt(proximo["inicio"]).astimezone(comum.FUSO)
            ctx.atencao.append(f"{nome} marcada para {quando:%d/%m às %H:%M}: {corte(proximo['titulo'], 100)}.")
            itens.append(Item(ctx.atencao[-1], _fonte("rito", proximo["id"], proximo["inicio"], f"{nome} de {quando:%d/%m}")))
    ctx.bloco("reuniões do projeto", itens)
    return usadas


def _extracao_em_texto(e: dict) -> str:
    return corte(extracao.conteudo_em_texto(e), 6000)


def _documentos(ctx: Contexto, client, atas_usadas: set[str], agora: datetime) -> None:
    p, pid, itens = ctx.projeto, ctx.projeto["id"], []
    extracoes = extracao.por_documento(client, pid)

    def estado(origem: str, doc: dict, titulo: str) -> dict | None:
        linha = extracoes.get((origem, doc["id"]))
        if linha and linha["estado"] == "sem_texto":
            aviso = f" {linha['aviso_sem_texto_para']} já foi avisado por e-mail." if linha.get("aviso_sem_texto_em") else ""
            ctx.lacunas.append(f"{titulo} não tem texto legível.{aviso}")
        elif not linha or linha["estado"] != "pronto":
            ctx.lacunas.append(f"{titulo} ainda não foi lido pelo agente.")
        elif linha.get("truncado"):
            ctx.lacunas.append(f"{titulo} é muito longo: só o começo foi lido.")
        if linha and linha["estado"] == "pronto" and (n := (linha.get("extracao") or {}).get("imagens_nao_lidas")):
            ctx.lacunas.append(f"{titulo} tem {n} {'imagem que o agente não lê' if n == 1 else 'imagens que o agente não lê'}: só o texto entrou.")
        if linha and linha["estado"] == "pronto" and (n := (linha.get("extracao") or {}).get("links_nao_abertos")):
            ctx.lacunas.append(f"{titulo} cita {n} {'link que o agente não abre' if n == 1 else 'links que o agente não abre'}.")
        return linha if linha and linha["estado"] == "pronto" else None

    atuais = {d["tipo"]: d for d in ler(lambda: client.table("projeto_documentos_contrato").select("id, tipo, created_at").eq("project_id", pid).eq("atual", True))}
    nao_tem = projeto_contrato.dispensados(client, pid)
    for tipo, nome in (("contrato", "Contrato"), ("prd", "PRD")):
        if tipo in atuais:
            linha = estado("contrato_projeto", atuais[tipo], f"{nome} da criação do projeto")
            if linha:
                itens.append(Item(f"{nome} da criação do projeto: {_extracao_em_texto(linha['extracao'])}", _fonte("contrato_projeto", atuais[tipo]["id"], atuais[tipo]["created_at"], nome)))
        elif tipo in nao_tem:
            itens.append(Item(f"A gestão registrou que este projeto não tem {nome if tipo == 'prd' else 'contrato'}.", _fonte("projeto", pid, p.get("created_at"), "Ficha do projeto")))
        elif tipo in perfil_do_projeto(p).documentos_obrigatorios:
            ctx.lacunas.append(f"Falta anexar o {nome[0].lower() + nome[1:] if tipo == 'contrato' else nome} na criação do projeto.")

    docs = client.table("cs_documentos").select("id, categoria, tipo, titulo, data_reuniao, sprint_numero, created_at").eq("project_id", pid).execute().data or []
    quando = lambda d: str(d.get("data_reuniao") or d["created_at"])  # noqa: E731
    for d in sorted(docs, key=quando, reverse=True):
        nome = f"{'Transcrição' if d['categoria'] == 'transcricao' else 'Documento'} “{d['titulo']}”"
        linha = estado("cs_documento", d, nome)
        if linha:
            itens.append(Item(f"{nome} ({(d.get('tipo') or 'outro').replace('_', ' ')}, {data_br(quando(d))}): {_extracao_em_texto(linha['extracao'])}", _fonte("cs_documento", d["id"], quando(d), d["titulo"])))
    itens += _pasta_do_drive(ctx, client, extracoes)
    if extracao.onboarding_atual(client, pid) is None:
        ctx.lacunas.append("Sem transcrição do onboarding: a definição de sucesso do cliente não está registrada.")

    for i in escopo.arquivos_do_gerente(client, pid):
        if i["id"] not in atas_usadas:
            itens.append(Item(f"Arquivo do squad “{corte(i['file_name'], 120)}”, Sprint {i['sprint_number']}: {corte(extracao.conteudo_em_texto(i.get('extracted_content')), 1800)}",
                              _fonte("arquivo", i["id"], i["created_at"], i["file_name"])))
    reunioes = ler(lambda: client.table("discovery_reunioes").select("id, tipo, ocorrida_em, created_at").eq("project_id", pid))
    for r in sorted(reunioes, key=lambda r: str(r.get("ocorrida_em") or r["created_at"]), reverse=True)[:5]:
        texto = extracao.texto_do_discovery(client, pid, r["id"], agora)
        if texto:
            data = r.get("ocorrida_em") or r["created_at"]
            itens.append(Item(f"Reunião do discovery ({r['tipo'].replace('_', ' ')}, {data_br(data)}): {corte(texto, 5000)}", _fonte("discovery_reuniao", r["id"], data, f"Discovery de {data_br(data)}")))
    for tipo, nome in (("repasse_semanal", "Repasse semanal"), ("documentacao_inicial", "Documentação inicial")):
        achado = client.table("generated_docs").select("id, content, created_at").eq("project_id", pid).eq("doc_type", tipo).order("created_at", desc=True).limit(1).execute().data
        for g in achado or []:
            itens.append(Item(f"{nome}, de {data_br(g['created_at'])}: {corte(g['content'], 4000)}", _fonte("documento", g["id"], g["created_at"], nome)))
    ctx.bloco("transcrições e documentos", itens)

    base = escopo.fontes_de_escopo(client, p)
    if base.contrato:
        pela_descricao = base.contrato["fonte_tipo"] == extracao.DESCRICAO
        ctx.bloco("escopo lido da descrição, sem contrato" if pela_descricao else "contrato", [Item(contrato_em_texto(base.contrato), _fonte(base.contrato["fonte_tipo"], base.contrato["fonte_id"], None, "Descrição do projeto" if pela_descricao else "Contrato"))])
        if base.contrato["modalidade_escopo"] == "nao_identificado":
            ctx.lacunas.append("Sem contrato, e a descrição do projeto não deixa claro se o escopo é aberto ou fechado." if pela_descricao else "O contrato não deixa claro se o escopo é aberto ou fechado.")
    ctx.lacunas += base.lacunas
    ctx.bloco("prazos prometidos", [Item(f"{x['marco']}: {x.get('data') or 'sem data'} (fonte: {x['rotulo']}).") for x in escopo.prazos(base)[:20]])


MODALIDADES = {"fechado": "fechado (há lista definida de entregas)", "aberto": "aberto (as entregas são combinadas ao longo do período)", "nao_identificado": "não identificado"}


def contrato_em_texto(c: dict) -> str:
    vigencia = f" Vigência: {data_br(c.get('vigencia_inicio'), True)} a {data_br(c.get('vigencia_fim'), True)}." if c.get("vigencia_inicio") or c.get("vigencia_fim") else ""
    duracao = f" Duração: {c['duracao_meses']} meses." if c.get("duracao_meses") else ""
    trecho = f" Trecho: “{c['trecho_evidencia']}”" if c.get("trecho_evidencia") else ""
    return f"Modalidade do escopo: {MODALIDADES[c['modalidade_escopo']]}.{vigencia}{duracao}{trecho}"


def _pasta_do_drive(ctx: Contexto, client, extracoes: dict) -> list[Item]:
    """Uma linha por arquivo lido. O que não deu para ler vira uma lacuna só, com os nomes."""
    pid = ctx.projeto["id"]
    if eh_produto(ctx.projeto) and not drive.pasta_cadastrada(client, pid):
        ctx.lacunas.append("Falta cadastrar a pasta do Drive do projeto: as transcrições e os entregáveis dela não são lidos.")
    itens, faltam, sem_texto, outros = [], [], [], []
    for a in drive.arquivos(client, pid):
        linha = extracoes.get((drive.ORIGEM, a["id"]))
        if not a["legivel"]:
            outros.append(a["nome"])
        elif linha and linha["estado"] == "sem_texto":
            sem_texto.append(a["nome"])
        elif not linha or linha["estado"] != "pronto":
            faltam.append(a["nome"])
        else:
            itens.append(Item(f"Arquivo do Drive “{corte((a.get('caminho') or '') + a['nome'], 200)}” ({data_br(a['data'])}): {corte(extracao.conteudo_em_texto(linha.get('extracao')), 3500)}",
                              _fonte(drive.ORIGEM, a["id"], a["data"], a["nome"])))
    for nomes, texto in ((faltam, "ainda não lidos"), (sem_texto, "sem texto legível"), (outros, "em formato que o agente não lê, como vídeo e imagem")):
        if nomes:
            ctx.lacunas.append(f"Pasta do Drive, arquivos {texto} ({len(nomes)}): {', '.join(corte(n, 60) for n in sorted(nomes)[:5])}{'…' if len(nomes) > 5 else ''}.")
    return itens


def _historico_de_produto(ctx: Contexto, client) -> None:
    """Tech que nasceu de um projeto de Produto: o que já foi lido lá entra como história, não como situação."""
    origem = exportar.origem_de(client, ctx.projeto["id"])
    if not origem:
        return
    nomes = {(drive.ORIGEM, a["id"]): (a["nome"], a["data"]) for a in drive.arquivos(client, origem)}
    nomes |= {("cs_documento", d["id"]): (d["titulo"], d.get("data_reuniao") or d["created_at"]) for d in
              client.table("cs_documentos").select("id, titulo, data_reuniao, created_at").eq("project_id", origem).execute().data or []}
    lidos = [(nomes[k], k, l) for k, l in extracao.por_documento(client, origem).items() if k in nomes and l["estado"] == "pronto" and l.get("extracao")]
    lidos.sort(key=lambda x: str(x[0][1] or ""), reverse=True)
    ctx.bloco("história no projeto de Produto, já encerrado: serve para saber o que foi combinado e descoberto", [
        Item(f"“{nome}” ({data_br(quando)}): {corte(extracao.conteudo_em_texto(l['extracao']), 1500)}", _fonte(k[0], k[1], quando, f"Produto: {nome}")) for (nome, quando), k, l in lidos[:30]])


def _respostas(ctx: Contexto, client) -> None:
    todas = perguntas.listar(client, ctx.projeto["id"])
    ctx.respostas = [p for p in todas if p["estado"] != "pendente"]
    itens = []
    for p in ctx.respostas:
        if p["tipo"] == "possivel_fora_escopo":
            resposta = "a Head de CS CONFIRMOU a mudança de escopo" if p["estado"] == "confirmada" else "a Head de CS DESCARTOU: está dentro do combinado"
        else:
            resposta = "sim" if p["estado"] == "confirmada" else "não"
        itens.append(Item(f"{p['pergunta']} Resposta em {data_br(p['respondida_em'])}: {resposta}. {corte(p.get('observacao'), 400)}".strip(), _fonte("pergunta", p["id"], p["respondida_em"], "Resposta da Head de CS")))
    ctx.bloco("perguntas respondidas pela Head de CS", itens)
    itens = [Item(f"{campo.replace('_', ' ')}: {corte(l['valor'], 800)}", _fonte("campo", None, l["atualizado_em"], "Onboarding"))
             for campo, l in campos.ler(client, ctx.projeto["id"]).items() if l.get("valor")]
    ctx.bloco("o que o cliente espera (já aparece em outro lugar da tela: não repita)", itens)


# ---------------------------------------------------------------- calibração

def _tasks(ctx: Contexto, client, tasks: list[dict]) -> None:
    pid = ctx.projeto["id"]
    abertas = [t for t in tasks if t.get("coluna_kanban") != "concluida"]
    atencao = anexos.que_pedem_atencao(tasks)
    aprovacao = [t for t in abertas if t.get("coluna_kanban") == "pendente_aprovacao" and t not in atencao]
    fonte = lambda t: _fonte("task", t["id"], t.get("created_at"), f"Task {corte(t['titulo'], 60)}")  # noqa: E731
    itens, leituras, sem_motivo, sem_leitura = [], extracao.por_documento(client, pid) if atencao else {}, 0, 0
    nomes = {f["id"]: f"{f.get('id_funcional') or ''} {f['titulo']}".strip() for f in escopo.funcionalidades(client, pid)} if atencao else {}
    for t in atencao:
        parada = t.get("bloqueado") or t.get("bloqueado_manual") or t.get("travado_automatico")
        motivo = corte(t.get("motivo_bloqueio"), 400)
        sem_motivo += bool(parada and not motivo)
        partes = [f"Task {'parada' if parada else 'reaberta'}: {corte(t['titulo'], 150)}."]
        if parada:
            partes.append(f"Motivo: {motivo}." if motivo else "Ninguém registrou o motivo" + (" (o sistema marcou como travada pelo tempo sem andar)." if t.get("travado_automatico") else "."))
        if (t.get("contador_reaberturas") or 0) > 0:
            partes.append(f"Reaberta {t['contador_reaberturas']} vez(es).")
        if t.get("entrou_em_andamento_em"):
            partes.append(f"Em andamento desde {data_br(t['entrou_em_andamento_em'])}.")
        if nomes.get(t.get("funcionalidade_id")):
            partes.append(f"Funcionalidade: {corte(nomes[t['funcionalidade_id']], 120)}.")
        if (t.get("descricao") or "").strip():
            partes.append(f"O que é: {corte(t['descricao'], 500)}")
        passos = [p for p in t.get("checklist") or [] if isinstance(p, dict) and p.get("texto")]
        faltam = [corte(p["texto"], 150) for p in passos if not p.get("done")]
        if passos:
            partes.append(f"Checklist: {len(passos) - len(faltam)} de {len(passos)} prontos." + (f" Falta: {'; '.join(faltam[:6])}." if faltam else ""))
        if (t.get("material_apoio") or "").strip():
            partes.append(f"Orientação do gerente: {corte(t['material_apoio'], 400)}")
        for a in anexos.listar(client, pid, t["id"]):
            lido = (leituras.get((anexos.ORIGEM, a["id"])) or {}).get("extracao")
            sem_leitura += not lido
            if lido:
                partes.append(f"Imagem anexada: {lido['descricao']}" + (f" Texto na imagem: {lido['texto_visivel']}" if lido.get("texto_visivel") else ""))
        itens.append(Item(" ".join(partes), fonte(t)))
    itens += [Item(f"Task esperando aprovação do gerente: {corte(t['titulo'], 150)}.", fonte(t)) for t in aprovacao[:15]]
    if sem_motivo:
        ctx.lacunas.append(f"{sem_motivo} {'task parada está' if sem_motivo == 1 else 'tasks paradas estão'} sem motivo registrado.")
    if sem_leitura:
        ctx.lacunas.append(f"{sem_leitura} {'imagem anexada' if sem_leitura == 1 else 'imagens anexadas'} a tasks paradas ou reabertas ainda não {'foi lida' if sem_leitura == 1 else 'foram lidas'}.")
    ctx.bloco("tasks que pedem atenção", itens)


def _squad(ctx: Contexto, client, agora: datetime) -> None:
    pid, itens = ctx.projeto["id"], []
    sprints = client.table("sprints").select("id, numero, avaliacao_completa_em").eq("project_id", pid).execute().data or []
    fechadas = sorted((s for s in sprints if s.get("avaliacao_completa_em")), key=lambda s: s["numero"])[-2:]
    for s in fechadas:
        respostas = ler(lambda: client.table("avaliacoes_gerente").select("operacional_id, resposta_1, resposta_2, resposta_3, resposta_4, resposta_5, resposta_6, resposta_7").eq("sprint_id", s["id"]))
        if len({r["operacional_id"] for r in respostas}) < MINIMO_AVALIADOS:
            continue
        notas = [r[f"resposta_{n}"] for r in respostas for n in range(1, 8) if r.get(f"resposta_{n}") is not None]
        itens.append(Item(f"Avaliação do gerente na Sprint {s['numero']}: média do squad {_num(round(sum(notas) / len(notas), 1))} de 5.", _fonte("avaliacao", s["id"], s["avaliacao_completa_em"], f"Avaliação da Sprint {s['numero']}")))
    dailys = sem_duplicados(client.table("ingestions").select("id, sprint_number, tipo_documentacao, extracted_content, created_at").eq("project_id", pid)
                            .eq("tipo_documentacao", "daily").order("created_at", desc=True).limit(5).execute().data or [])
    itens += [Item(f"Daily de {data_br(d['created_at'])}: {corte(extracao.conteudo_em_texto(d.get('extracted_content')), 500)}", _fonte("registro", d["id"], d["created_at"], "Daily"), chave="") for d in dailys]
    desde = (agora - timedelta(days=14)).isoformat()
    commits = client.table("ingestions").select("id").eq("project_id", pid).eq("tipo_documentacao", "commit").gte("created_at", desde).limit(500).execute().data or []
    if perfil_do_projeto(ctx.projeto).tem_repositorios:
        itens.append(Item(f"Commits registrados nos últimos 14 dias: {len(commits)}.", _fonte("commits", None, agora.isoformat(), "GitHub"), chave=f"commits:{bool(commits)}"))
    revisoes = ler(lambda: client.table("revisoes_diarias").select("id, data_revisao, relatorio_gerente, created_at").eq("project_id", pid).gte("created_at", desde).order("created_at", desc=True).limit(1))
    itens += [Item(f"Revisão de código de {data_br(r['data_revisao'])}: {corte(r.get('relatorio_gerente'), 1200)}", _fonte("revisao", r["id"], r["data_revisao"], "Revisor diário"), chave="") for r in revisoes if r.get("relatorio_gerente")]
    ctx.bloco("sinais do squad", itens)


def _produto(ctx: Contexto, client, agora: datetime) -> None:
    if not eh_produto(ctx.projeto):
        return
    pid, itens = ctx.projeto["id"], []
    for p in ler(lambda: client.table("produto_projetos").select("project_id, pontos_focais, aceite_quem, aceite_dias_uteis, updated_at").eq("project_id", pid)):
        itens.append(Item(f"Pontos focais do cliente: {corte(p.get('pontos_focais'), 500) or 'não informados'}. Quem dá o aceite: {corte(p.get('aceite_quem'), 200) or 'não informado'}. "
                          f"Prazo do aceite: {p.get('aceite_dias_uteis') if p.get('aceite_dias_uteis') is not None else 'sem'} dias úteis.", _fonte("produto", pid, p.get("updated_at"), "Visão de Produto")))
    numeros = {s["id"]: s["numero"] for s in client.table("sprints").select("id, numero").eq("project_id", pid).execute().data or []}
    for s in ler(lambda: client.table("produto_sprints").select("sprint_id, aceite_enviada_em, aceite_prazo, aceite_aceita_em").eq("project_id", pid)):
        if s.get("aceite_enviada_em"):
            itens.append(Item(f"Aceite da Sprint {numeros.get(s['sprint_id'], '?')}: enviado em {data_br(s['aceite_enviada_em'])}, prazo {data_br(s.get('aceite_prazo'))}, "
                              f"{'aceito em ' + data_br(s['aceite_aceita_em']) if s.get('aceite_aceita_em') else 'ainda sem resposta'}.", _fonte("sprint", s["sprint_id"], s["aceite_enviada_em"], f"Aceite da Sprint {numeros.get(s['sprint_id'], '?')}")))
    hoje = agora.astimezone(comum.FUSO).date()
    eventos = [(str(e["data"]), e["titulo"], e["id"]) for e in ler(lambda: client.table("produto_eventos").select("id, data, titulo").eq("project_id", pid)
               .gte("data", hoje.isoformat()).lte("data", (hoje + JANELA).isoformat()))] + _agenda_google(client, pid, hoje)
    for data, titulo, evento in sorted(set(eventos))[:10]:
        itens.append(Item(f"Na agenda em {data_br(data)}: {corte(titulo, 120)}.", _fonte("evento", evento, data, f"Agenda de {data_br(data)}")))
    if eventos:
        data, titulo, _ = min(eventos)
        ctx.atencao.append(f"Próximo compromisso do projeto em {data_br(data)}: {corte(titulo, 100)}.")
    ctx.bloco("dados de Produto", itens)


def _agenda_google(client, project_id: str, hoje) -> list[tuple[str, str, str]]:
    """Compromissos com a marca do projeto, de quem conectou e liberou a agenda. Sem o Google, segue sem eles."""
    from services import agenda_equipe, google_agenda
    from services.agenda_leitura import equipes, ler_calendarios

    try:
        pessoas = [m["id"] for m in equipes(client, [project_id])[project_id] if m["tem_conta"]]
        conexoes = google_agenda.conexoes(client, pessoas) if google_agenda.configurado() and pessoas else {}
        calendarios, _ = ler_calendarios(client, {k: v for k, v in conexoes.items() if v.get("agenda_liberada_em")}, hoje, hoje + JANELA)
    except Exception as exc:  # noqa: BLE001
        logger.warning("cs_agente: agenda de Produto não lida exc=%s", type(exc).__name__)
        return []
    eventos = {}
    for ev in (e for lista in calendarios.values() for e in lista):
        if agenda_equipe.projeto_do(ev) != project_id or ev.get("status") == "cancelled" or not ev.get("start") or ev.get("visibility") in ("private", "confidential"):
            continue
        inicio = ev["start"].get("date") or comum.dia_local(ev["start"].get("dateTime"))
        if inicio:
            eventos[(ev.get("iCalUID") or ev["id"], inicio)] = (inicio, ev.get("summary") or "Compromisso", ev["id"])
    return list(eventos.values())


# ---------------------------------------------------------------- montagem

def montar(client, projeto: dict, agora: datetime) -> Contexto:
    hoje = agora.astimezone(comum.FUSO).date()
    ctx = Contexto(projeto, fase.do_projeto(client, projeto, hoje))
    tasks = ler_tudo(lambda: client.table("tasks").select("id, titulo, sprint_id, coluna_kanban, pontos, extra, surgiu_na_sprint, bloqueado, bloqueado_manual, "
                                                          "motivo_bloqueio, travado_automatico, contador_reaberturas, descricao, material_apoio, checklist, funcionalidade_id, "
                                                          "entrou_em_andamento_em, created_at").eq("project_id", projeto["id"]).order("id"))
    _ficha(ctx, client)
    _numeros(ctx, client, tasks, agora)
    _respostas(ctx, client)
    _registros(ctx, client, agora)
    atas = _ritos_e_relatorios(ctx, client, agora)
    _documentos(ctx, client, atas, agora)
    _produto(ctx, client, agora)
    _historico_de_produto(ctx, client)
    _funcionalidades(ctx, client, agora)
    _tasks(ctx, client, tasks)
    _squad(ctx, client, agora)
    ctx.lacunas = comum.sem_repetir(ctx.lacunas)
    return ctx
