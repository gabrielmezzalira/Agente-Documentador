import type { AcompDetalheResponse, CsDestaques, CsDocumento, CsEstadoEixo, CsFonte, CsItemComFonte, CsItemCronologia, CsRetrato, FuncionalidadeResponse, Ingestion, Project, SprintWithStatus } from "../../../lib/api";

/** Tudo o que a visão de CS do projeto calcula a partir dos registros que já existem no DocuData. */

/** `informativo`: o item só mostra a contagem; não conta como feito. */
export interface ItemDoc { rotulo: string; detalhe: string; ok: boolean; informativo?: boolean }
export interface MarcoLinha { etiqueta: string; titulo: string; detalhe?: string; tom: "feito" | "atencao" | "hoje" | "futuro"; sprintId?: string; sprintNumero?: number; homologacao?: boolean }

const DIA = 86_400_000;

export function dataBr(iso?: string | null): string | null {
  if (!iso) return null;
  const [a, m, d] = iso.slice(0, 10).split("-");
  return `${d}/${m}/${a}`;
}

function soData(iso: string): Date {
  const [a, m, d] = iso.slice(0, 10).split("-").map(Number);
  return new Date(a, m - 1, d);
}

function isoDe(d: Date): string {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

/** Fim da garantia: fim do contrato + o período de garantia do projeto (30 dias por padrão). */
export function fimDaGarantia(p: Project): string | null {
  if (!p.data_fim_contratada) return null;
  const dias = p.periodo_garantia_dias ?? 30;
  return isoDe(new Date(soData(p.data_fim_contratada).getTime() + dias * DIA));
}

export function sprintsIniciadas(sprints: SprintWithStatus[]): SprintWithStatus[] {
  return sprints.filter((s) => s.iniciada).sort((a, b) => a.numero - b.numero);
}

/**
 * Sprints de homologação: as marcadas pelo CS mais as que têm transcrição de homologação ligada a elas.
 * (Resposta 1 do documento de pendências: as duas formas valem.)
 */
export function sprintsDeHomologacao(marcadas: number[], docs: CsDocumento[]): Set<number> {
  const s = new Set(marcadas);
  for (const d of docs) if (d.categoria === "transcricao" && d.tipo === "homologacao" && d.sprint_numero) s.add(d.sprint_numero);
  return s;
}

/** Conclusão da execução: pontos concluídos sobre pontos previstos, somando todas as sprints. */
export function execucao(d: AcompDetalheResponse | null): { feito: number; previsto: number; pct: number | null } {
  const sprints = d?.sprints ?? [];
  const feito = sprints.reduce((s, x) => s + x.realizado, 0);
  const previsto = sprints.reduce((s, x) => s + x.previsto, 0);
  return { feito, previsto, pct: previsto > 0 ? (feito / previsto) * 100 : null };
}

/** Conclusão da validação: funcionalidades que o cliente já aprovou sobre o escopo todo. */
export function validacao(funcs: FuncionalidadeResponse[]): { aprovadas: number; total: number; pct: number | null } {
  const aprovadas = funcs.filter((f) => f.aprovada_em).length;
  return { aprovadas, total: funcs.length, pct: funcs.length > 0 ? (aprovadas / funcs.length) * 100 : null };
}

function tipoDe(i: Ingestion): string | null | undefined {
  return i.tipo_documentacao as string | null | undefined;
}

/** Os 9 itens da documentação, com peso igual. Dailys ficam de fora por serem opcionais. */
export function documentacao(p: Project, d: AcompDetalheResponse | null, sprints: SprintWithStatus[], ingestions: Ingestion[], csDocs: CsDocumento[] = [], definicaoSucesso: string | null = null): ItemDoc[] {
  const transcricoes = csDocs.filter((x) => x.categoria === "transcricao").length;
  const ini = sprintsIniciadas(sprints);
  const n = ini.length;
  const com = (f: (s: SprintWithStatus) => boolean) => ini.filter(f).length;
  const retroPorSprint = new Set(ingestions.filter((i) => tipoDe(i) === "retrospectiva").map((i) => i.sprint_number));
  const planning = com((s) => s.tem_planning);
  const review = com((s) => s.tem_review);
  const retro = com((s) => retroPorSprint.has(s.numero));
  const avaliacao = com((s) => !!s.avaliacao_completa_em);
  const atual = d?.sprint_atual?.numero;
  const metas = (d?.sprints ?? []).filter((s) => s.meta_batida !== null || (s.numero === atual && (d?.meta.total ?? 0) > 0)).length;
  const deN = (x: number) => (n === 0 ? "nenhuma sprint iniciada" : `${x} de ${n} sprints`);
  return [
    { rotulo: "Planning", detalhe: deN(planning), ok: n > 0 && planning === n },
    { rotulo: "Review", detalhe: deN(review), ok: n > 0 && review === n },
    { rotulo: "Retrospectiva", detalhe: deN(retro), ok: n > 0 && retro === n },
    { rotulo: "Avaliação do squad", detalhe: deN(avaliacao), ok: n > 0 && avaliacao === n },
    { rotulo: "Meta das sprints", detalhe: deN(metas), ok: n > 0 && metas >= n },
    { rotulo: "Datas do contrato", detalhe: p.data_inicio && p.data_fim_contratada ? `${dataBr(p.data_inicio)} a ${dataBr(p.data_fim_contratada)}` : "não cadastradas", ok: !!(p.data_inicio && p.data_fim_contratada) },
    { rotulo: "Descrição do projeto", detalhe: p.description?.trim() ? "preenchida" : "campo vazio", ok: !!p.description?.trim() },
    { rotulo: "Definição de sucesso", detalhe: definicaoSucesso?.trim() ? "preenchida" : "sai da transcrição do onboarding", ok: !!definicaoSucesso?.trim() },
    // Ter transcrição não marca o item como feito: só mostra quantas há.
    { rotulo: "Transcrições com o cliente", detalhe: transcricoes ? `${transcricoes} anexada${transcricoes === 1 ? "" : "s"}` : "nenhuma anexada", ok: false, informativo: transcricoes > 0 },
  ];
}

const SAUDE: Record<string, string> = { verde: "saúde verde", amarelo: "saúde amarela", vermelho: "saúde vermelha" };

export function linhaDoTempo(p: Project, d: AcompDetalheResponse | null, sprints: SprintWithStatus[], hoje: Date, fase: string, homologacao: Set<number> = new Set()): MarcoLinha[] {
  const marcos: MarcoLinha[] = [];
  const inicio = dataBr(p.data_inicio) ?? dataBr(p.created_at);
  marcos.push({ etiqueta: `ONBOARDING · ${inicio}`, titulo: "Projeto criado e contrato iniciado", tom: "feito" });
  const pts = new Map((d?.sprints ?? []).map((s) => [s.numero, s]));
  for (const s of sprintsIniciadas(sprints)) {
    const x = pts.get(s.numero);
    const pontos = x ? `${x.realizado} de ${x.previsto} pts` : `${s.previsto} pts previstos`;
    const saude = s.status_saude ? ` · ${SAUDE[s.status_saude] ?? s.status_saude}` : "";
    const avaliada = s.avaliacao_completa_em ? `avaliada em ${dataBr(s.avaliacao_completa_em)}` : "em andamento";
    const homolog = homologacao.has(s.numero);
    marcos.push({
      etiqueta: `${homolog ? "HOMOLOGAÇÃO" : "EXECUÇÃO"} · SPRINT ${s.numero}`,
      titulo: `${pontos}${saude}`,
      detalhe: avaliada,
      tom: s.status_saude && s.status_saude !== "verde" ? "atencao" : "feito",
      sprintId: s.id,
      sprintNumero: s.numero,
      homologacao: homolog,
    });
  }
  const fim = p.data_fim_contratada;
  const fimGar = fimDaGarantia(p);
  const hojeMarco: MarcoLinha = { etiqueta: `HOJE · ${dataBr(isoDe(hoje))}`, titulo: fase, tom: "hoje" };
  if (fim && hoje > soData(fim)) {
    marcos.push({ etiqueta: `ENCERRAMENTO · ${dataBr(fim)}`, titulo: "Fim do contrato", tom: "feito" });
    marcos.push(hojeMarco);
    if (fimGar) marcos.push({ etiqueta: `PÓS-PROJETO · ${dataBr(fimGar)}`, titulo: "Fim da garantia", tom: "futuro" });
  } else {
    marcos.push(hojeMarco);
    if (fim) marcos.push({ etiqueta: `ENCERRAMENTO · ${dataBr(fim)}`, titulo: "Fim do contrato", tom: "futuro" });
    if (fimGar) marcos.push({ etiqueta: `PÓS-PROJETO · ${dataBr(fimGar)}`, titulo: "Fim da garantia", tom: "futuro" });
  }
  return marcos;
}

export interface Pendencia { quando: string; titulo: string; detalhe?: string }

/** "À vista": o que pede ação do CS, tirado dos sinais do Acompanhamento e das datas do contrato. */
export function aVista(p: Project, d: AcompDetalheResponse | null, funcs: FuncionalidadeResponse[], hoje: Date, tituloSinal: (codigo: string, texto: string) => string): Pendencia[] {
  const itens: Pendencia[] = [];
  const fim = p.data_fim_contratada;
  const encerrado = !!fim && hoje > soData(fim);
  if (encerrado && !p.is_delivered) {
    const fora = funcs.filter((f) => !f.aprovada_em);
    if (fora.length) {
      itens.push({ quando: "agora", titulo: `Decidir ${fora.length === 1 ? "o item que ficou" : `os ${fora.length} itens que ficaram`} de fora`, detalhe: fora.slice(0, 4).map((f) => `${f.titulo} (${f.id_funcional})`).join(", ") + (fora.length > 4 ? "…" : "") });
    }
    itens.push({ quando: "agora", titulo: "Marcar o projeto como entregue", detalhe: `O contrato terminou em ${dataBr(fim)} e o projeto ainda aparece como em andamento.` });
  }
  if (!p.is_delivered) {
    for (const s of d?.sinais ?? []) itens.push({ quando: "agora", titulo: tituloSinal(s.codigo, s.texto) });
  }
  if (fim && !encerrado && !p.is_delivered) itens.push({ quando: dataBr(fim) ?? "", titulo: "Fim do contrato" });
  const fimGar = fimDaGarantia(p);
  if (fimGar && !p.is_delivered && hoje <= soData(fimGar)) {
    itens.push({ quando: dataBr(fimGar) ?? "", titulo: "Fim da garantia", detalhe: "Bom momento para a conversa de pós-projeto." });
  }
  return itens;
}

export interface GrupoRegistros { sprint: number; itens: { tipo: string; data: string }[] }

const NOME_TIPO: Record<string, string> = { planning: "Planning", review: "Review", retrospectiva: "Retrospectiva", daily: "Daily" };

/** Registros de rito do squad, por sprint, do mais recente ao mais antigo. Commits e outros ficam de fora. */
export function registrosDoSquad(ingestions: Ingestion[]): { total: number; ultimo: string | null; grupos: GrupoRegistros[] } {
  const rito = ingestions.filter((i) => { const t = tipoDe(i); return !!t && t in NOME_TIPO; });
  const porSprint = new Map<number, GrupoRegistros>();
  for (const i of rito) {
    const g = porSprint.get(i.sprint_number) ?? { sprint: i.sprint_number, itens: [] };
    g.itens.push({ tipo: NOME_TIPO[tipoDe(i) as string], data: i.created_at });
    porSprint.set(i.sprint_number, g);
  }
  const grupos = [...porSprint.values()].sort((a, b) => b.sprint - a.sprint);
  for (const g of grupos) g.itens.sort((a, b) => b.data.localeCompare(a.data));
  const ultimo = rito.map((i) => i.created_at).sort().pop() ?? null;
  return { total: rito.length, ultimo, grupos };
}

/** "31/12 às 14:05", no horário de quem lê. */
export function momentoBr(iso: string): string {
  const d = new Date(iso);
  const dois = (n: number) => String(n).padStart(2, "0");
  return `${dois(d.getDate())}/${dois(d.getMonth() + 1)} às ${dois(d.getHours())}:${dois(d.getMinutes())}`;
}

/** Dia de um instante no horário de quem lê; uma data pura fica como está. */
const diaBr = (iso: string): string => dataBr(iso.length === 10 ? iso : isoDe(new Date(iso))) ?? "";

const GATILHO: Record<string, string> = {
  transcricao_cs: "transcrição anexada pelo CS", referencia_cs: "documento anexado pelo CS", contrato_prd: "contrato ou PRD novo", rito_registrado: "reunião registrada",
  relatorio_sprint: "relatório da sprint", registro_sprint: "registro da sprint", arquivo_sprint: "arquivo do squad", discovery: "reunião do discovery",
  drive: "arquivo na pasta do Drive", exportado: "ligado ao projeto de Produto",
  pergunta_respondida: "resposta do CS", rodada_diaria: "rodada diária", nova_tentativa: "nova tentativa", manual: "atualizado à mão",
};
export const nomeGatilho = (g: string): string => GATILHO[g] ?? g;

export const EIXOS = [["prazo", "Prazo"], ["escopo", "Escopo"], ["dependencias", "Dependências"], ["relacionamento", "Relacionamento"]] as const;
export const ROTULO_EIXO: Record<CsEstadoEixo, string> = { verde: "Verde", amarelo: "Amarelo", vermelho: "Vermelho", sem_dados: "Sem dados" };

/** Mesma ordem na leitura do documento e na cronologia: primeiro o que o cliente disse. */
export const DESTAQUES: readonly [Exclude<keyof CsDestaques, "sinal_satisfacao">, string][] = [
  ["elogios", "O cliente elogiou"], ["preocupacoes", "O cliente se preocupa com"], ["pedidos", "O cliente pediu"], ["pendencias", "Riscos e pendências"], ["decisoes", "Decisões"],
];

/** "Hoje", "Amanhã" ou "Em 5 dias", contando por dia e não por hora. */
export function faltam(iso: string, hoje: Date): string {
  const quando = iso.length === 10 ? soData(iso) : new Date(iso);
  const dias = Math.round((soData(isoDe(quando)).getTime() - soData(isoDe(hoje)).getTime()) / DIA);
  return dias <= 0 ? "Hoje" : dias === 1 ? "Amanhã" : `Em ${dias} dias`;
}

const fonteMd = (f: CsFonte) => ` _(${f.rotulo}${f.data ? `, ${dataBr(f.data)}` : ""})_`;
/** O texto vem do modelo e de documentos: nada dele vira título, HTML ou imagem (um endereço escrito por extenso ainda aparece como link). */
const limpo = (t: string) => t.replace(/\s+/g, " ").replace(/([\\`*_[\]<>#!|])/g, "\\$1");

function retratoMd(r: CsRetrato): string {
  const lista = (titulo: string, itens: string[]) => (itens.length ? `**${titulo}**\n\n${itens.map((i) => `- ${i}`).join("\n")}\n\n` : "");
  const comFonte = (i: CsItemComFonte) => `${limpo(i.texto)}${i.evidencia ? ` ${limpo(i.evidencia)}` : ""}${i.quem_cobrar ? ` Cobrar: ${limpo(i.quem_cobrar)}.` : ""}${fonteMd({ ...i.fonte, rotulo: limpo(i.fonte.rotulo) })}`;
  return `${limpo(r.situacao_atual)}\n\n`
    + lista("Eixos", EIXOS.map(([k, nome]) => `${nome}: ${ROTULO_EIXO[r.eixos[k].estado].toLowerCase()}${r.eixos[k].motivo ? `. ${limpo(r.eixos[k].motivo)}` : ""}`))
    + lista("O que mudou", r.o_que_mudou.map(comFonte)) + lista("Reconhecer", r.reconhecer.map(comFonte)) + lista("Melhorar", r.melhorar.map(comFonte))
    + lista("Pontos de atenção", r.pontos_de_atencao.map(limpo)) + lista("Divergências", r.divergencias.map(limpo)) + lista("O que falta registrar", r.lacunas.map(limpo));
}

/** A cronologia inteira em Markdown, do começo do projeto para cá. */
export function cronologiaMd(nome: string, itens: CsItemCronologia[]): string {
  const blocos = [...itens].sort((a, b) => a.data.localeCompare(b.data)).map((i) => {
    if (i.tipo === "retrato") return `## ${diaBr(i.data)} · ${limpo(i.retrato.fase)}\n\n_Retrato: ${nomeGatilho(i.retrato.gatilho)}_\n\n${retratoMd(i.retrato)}`;
    if (i.tipo === "extracao") {
      const e = i.extracao;
      const destaques = DESTAQUES.flatMap(([k, nome]) => (e[k].length ? [`**${nome}**\n\n${e[k].map((t) => `- ${limpo(t)}`).join("\n")}`] : []));
      const sinal = e.sinal_satisfacao ? [`Sinal do cliente: ${limpo(e.sinal_satisfacao)}`] : [];
      return [`### ${diaBr(i.data)} · ${limpo(e.titulo)}`, limpo(e.resumo ?? ""), ...sinal, ...destaques].join("\n\n") + "\n";
    }
    const p = i.pergunta;
    return `### ${diaBr(i.data)} · Pergunta do agente\n\n${limpo(p.pergunta)}\n\n**Resposta do CS:** ${p.estado === "confirmada" ? "sim" : "não"}${p.observacao ? `. ${limpo(p.observacao)}` : ""}\n`;
  });
  return `# Cronologia do projeto ${limpo(nome)}\n\n${blocos.join("\n\n")}`;
}
