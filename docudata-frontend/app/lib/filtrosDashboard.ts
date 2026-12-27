// Filtros dos dashboards, como funções puras. Só `import type` aqui: os testes transpilam este arquivo e o rodam.
import type { AcompPessoaProjeto, AvaliacaoHistoricoItem, PerformanceProjeto, PerformanceSprint } from "./api";

export type Escopo = "citi" | "pta";
export type Area = "todos" | "dados" | "dev";

/** PTA nunca entra em "Todos": o escopo vem antes da subárea, e em PTA a subárea não vale. */
export function noEscopo(subarea: string | null | undefined, escopo: Escopo, area: Area): boolean {
  if (escopo === "pta") return subarea === "pta";
  return subarea !== "pta" && (area === "todos" || subarea === area);
}

// ── seletores que se respeitam ──

export interface Opcao { valor: string; rotulo: string }
/** Para cada seletor, os valores que o item atende (um projeto pode ter vários gerentes). */
export type Facetas<T, K extends string> = Record<K, (item: T) => Opcao[]>;
export type Selecao<K extends string> = Record<K, string>;

export function filtrarPorFacetas<T, K extends string>(itens: T[], facetas: Facetas<T, K>, selecao: Selecao<K>, ignorar?: K): T[] {
  const chaves = (Object.keys(facetas) as K[]).filter((k) => k !== ignorar && selecao[k]);
  return itens.filter((item) => chaves.every((k) => facetas[k](item).some((o) => o.valor === selecao[k])));
}

/** Opções de um seletor: o que sobra depois dos outros seletores, sem repetir e em ordem. */
export function opcoesDaFaceta<T, K extends string>(itens: T[], facetas: Facetas<T, K>, selecao: Selecao<K>, chave: K): Opcao[] {
  const m = new Map<string, string>();
  for (const item of filtrarPorFacetas(itens, facetas, selecao, chave)) {
    for (const o of facetas[chave](item)) if (o.valor && !m.has(o.valor)) m.set(o.valor, o.rotulo);
  }
  return [...m].map(([valor, rotulo]) => ({ valor, rotulo })).sort((a, b) => a.rotulo.localeCompare(b.rotulo, "pt-BR", { numeric: true }));
}

/** Valor que deixou de existir volta para "Todos" (""). Sem mudança, devolve o mesmo objeto. */
export function ajustarSelecao<T, K extends string>(itens: T[], facetas: Facetas<T, K>, selecao: Selecao<K>): Selecao<K> {
  let atual = selecao;
  const chaves = Object.keys(facetas) as K[];
  // Primeiro o que sumiu da base; depois os conflitos entre seletores, um de cada vez.
  for (const k of chaves) {
    if (atual[k] && !itens.some((i) => facetas[k](i).some((o) => o.valor === atual[k]))) atual = { ...atual, [k]: "" };
  }
  for (const k of chaves) {
    if (atual[k] && !opcoesDaFaceta(itens, facetas, atual, k).some((o) => o.valor === atual[k])) atual = { ...atual, [k]: "" };
  }
  return atual;
}

// ── Performance ──

export const chaveEmail = (email: string) => email.trim().toLowerCase();

export type FiltroPerformance = "projeto" | "gerente" | "operacional";

export const FACETAS_PERFORMANCE: Facetas<PerformanceProjeto, FiltroPerformance> = {
  projeto: (p) => [{ valor: p.projeto_id, rotulo: p.projeto_nome }],
  gerente: (p) => (p.gerentes ?? []).map((g) => ({ valor: chaveEmail(g.email), rotulo: g.nome })),
  operacional: (p) => p.sprints.flatMap((s) => s.pessoas.map((o) => ({ valor: chaveEmail(o.email), rotulo: o.nome }))),
};

/** A posição é sempre a do ranking completo da sprint, mesmo mostrando só uma pessoa. */
export function ranking<P extends { email: string }>(pessoas: P[], operacional: string): { op: P; posicao: number }[] {
  return pessoas.map((op, i) => ({ op, posicao: i + 1 })).filter(({ op }) => !operacional || chaveEmail(op.email) === operacional);
}

export interface PontoEvolucao {
  sprint_id: string;
  numero: number | null;
  nota: number | null;
  /** Contra a nota anterior; null sem nota anterior ou quando a regra mudou. */
  variacao: number | null;
  regraDiferente: boolean;
}

/** Notas de uma pessoa da sprint mais antiga para a mais nova (o backend manda ao contrário). */
export function evolucaoDe(sprints: PerformanceSprint[], email: string): PontoEvolucao[] {
  let anterior: { nota: number; versao: number } | null = null;
  return [...sprints].reverse().map((s) => {
    const op = s.pessoas.find((o) => chaveEmail(o.email) === chaveEmail(email));
    const ponto: PontoEvolucao = { sprint_id: s.sprint_id, numero: s.numero, nota: op?.score_final ?? null, variacao: null, regraDiferente: false };
    if (op) {
      const versao = op.explicacao?.regua?.versao ?? 1;
      if (anterior) {
        if (anterior.versao !== versao) ponto.regraDiferente = true;
        else ponto.variacao = Math.round((op.score_final - anterior.nota) * 100) / 100;
      }
      anterior = { nota: op.score_final, versao };
    }
    return ponto;
  });
}

export function textoVariacao(v: number): string {
  if (v === 0) return "igual";
  return `${v > 0 ? "+" : "−"}${Math.abs(v).toLocaleString("pt-BR", { maximumFractionDigits: 2 })}`;
}

// ── Avaliações ──

export type FiltroAvaliacao = "projeto" | "sprint" | "avaliador" | "operacional";

export const FACETAS_AVALIACAO: Facetas<AvaliacaoHistoricoItem, FiltroAvaliacao> = {
  projeto: (a) => (a.projeto_id ? [{ valor: a.projeto_id, rotulo: a.projeto_nome }] : []),
  sprint: (a) => [{ valor: a.sprint_id, rotulo: `Sprint ${a.sprint_numero ?? "—"}` }],
  avaliador: (a) => (a.avaliador_id ? [{ valor: a.avaliador_id, rotulo: a.avaliador_nome }] : []),
  operacional: (a) => [{ valor: a.operacional_chave, rotulo: a.operacional_nome }],
};

export interface GrupoAvaliacoes {
  chave: string;
  projeto: string;
  sprint: number | null;
  linhas: AvaliacaoHistoricoItem[];
  /** A sprint mais recente do projeto, entre as filtradas, começa aberta. */
  abertoPorPadrao: boolean;
}

/** Agrupa projeto → sprint mantendo a ordem do backend (projeto, sprint desc, operacional). */
export function agruparAvaliacoes(itens: AvaliacaoHistoricoItem[]): GrupoAvaliacoes[] {
  const grupos = new Map<string, GrupoAvaliacoes>();
  const recente = new Map<string | null, GrupoAvaliacoes>();
  for (const i of itens) {
    const chave = `${i.projeto_id}:${i.sprint_id}`;
    const existente = grupos.get(chave);
    if (existente) { existente.linhas.push(i); continue; }
    const g: GrupoAvaliacoes = { chave, projeto: i.projeto_nome, sprint: i.sprint_numero, linhas: [i], abertoPorPadrao: false };
    grupos.set(chave, g);
    const atual = recente.get(i.projeto_id);
    if (!atual || (g.sprint ?? -1) > (atual.sprint ?? -1)) recente.set(i.projeto_id, g);
  }
  for (const g of recente.values()) g.abertoPorPadrao = true;
  return [...grupos.values()];
}

// ── Acompanhamento · por operacional ──

const duasCasas = (x: number) => Math.round(x * 100) / 100;

export function totaisDaPessoa(projetos: AcompPessoaProjeto[]) {
  const soma = (f: (p: AcompPessoaProjeto) => number) => duasCasas(projetos.reduce((a, p) => a + f(p), 0));
  return {
    previstos: soma((p) => p.pts_previstos),
    concluidos: soma((p) => p.pts_concluidos),
    tasksTotal: soma((p) => p.tasks_total),
    tasksConcluidas: soma((p) => p.tasks_concluidas),
    travadas: soma((p) => p.travadas),
    tasks: soma((p) => p.tasks.length),
  };
}
