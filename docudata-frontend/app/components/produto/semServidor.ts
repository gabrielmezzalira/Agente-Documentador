// Visão de Produto montada só com o que o backend já publicado devolve (sprints,
// funcionalidades, tasks e operacionais). Vale enquanto as rotas /produto não
// estão no servidor, como no preview ligado ao backend de produção. Não calcula
// semanas, agenda nem prazos: esses campos aparecem como "[a preencher]".
// A regra completa (e testada) fica no backend: services/produto/visao.py.
import type {
  FuncionalidadeResponse, OperacionalResponse, ProdutoEntregavel, ProdutoStatusEntregavel,
  ProdutoVisao, SprintWithStatus, TaskKanbanResponse,
} from "../../lib/api";

const STATUS: Record<string, ProdutoStatusEntregavel> = {
  nao_iniciada: "ni", em_andamento: "and", em_ajuste: "and", concluida: "ok",
};

/** Mesma regra do backend: travamento automático sem liberação, ou bloqueio. */
export function taskTravada(t: Pick<TaskKanbanResponse, "bloqueado" | "travado_automatico" | "travado_override">): boolean {
  return !!t.bloqueado || (!!t.travado_automatico && !t.travado_override);
}

export function visaoSemServidor(
  sprints: SprintWithStatus[],
  funcionalidades: FuncionalidadeResponse[],
  tasks: TaskKanbanResponse[],
  operacionais: OperacionalResponse[],
  hoje: string,
): ProdutoVisao {
  const nome = new Map(operacionais.map((o) => [o.id, o.nome]));
  const extras: ProdutoVisao["tasks"] = {};
  for (const t of tasks) {
    extras[t.id] = {
      prazo: null, prazo_origem: null, depende_cliente: false, atrasada: false, concluida_em: null,
      travada: taskTravada(t),
      responsaveis: t.operacional_id ? [{ operacional_id: t.operacional_id, nome: nome.get(t.operacional_id) ?? "", pontos: t.pontos }] : [],
    };
  }
  const ordenadas = [...sprints].sort((a, b) => a.numero - b.numero);
  const fechada = (s: SprintWithStatus) => !!s.avaliacao_completa_em;
  const abertas = ordenadas.filter((s) => s.iniciada && !fechada(s));
  const atual = abertas[0] ?? ordenadas.find((s) => !fechada(s)) ?? null;

  const entregavel = (f: FuncionalidadeResponse): ProdutoEntregavel => {
    const ts = tasks.filter((t) => t.funcionalidade_id === f.id);
    const pontos = new Map<string, number>();
    for (const t of ts) for (const r of extras[t.id].responsaveis) pontos.set(r.nome, (pontos.get(r.nome) ?? 0) + r.pontos);
    return {
      id: f.id, codigo: f.id_funcional, titulo: f.titulo, criterios: f.criterios_aceite ?? [],
      prioridade: f.prioridade, status: STATUS[f.status] ?? "ni", responsavel: f.responsavel ?? null,
      pessoas_das_tasks: [...pontos.entries()].sort((a, b) => b[1] - a[1]).map(([n]) => n).filter(Boolean),
      aprovada_em: f.aprovada_em ? f.aprovada_em.slice(0, 10) : null, prazo: null, link: null,
      tasks_total: ts.length, tasks_concluidas: ts.filter((t) => t.coluna_kanban === "concluida").length,
    };
  };

  const travadas = tasks.filter((t) => extras[t.id].travada);
  const orfas = tasks.filter((t) => !t.operacional_id && t.coluna_kanban !== "concluida");
  const atencao_auto: ProdutoVisao["atencao_auto"] = [];
  if (travadas.length) atencao_auto.push({ tipo: "trav", quantidade: travadas.length, detalhe: `${travadas.filter((t) => t.coluna_kanban !== "concluida").length} em aberto` });
  if (orfas.length) atencao_auto.push({ tipo: "sem", quantidade: orfas.length, detalhe: orfas.map((t) => t.titulo).join(" · ") });

  return {
    ativo: false,
    hoje,
    projeto: {
      pontos_focais: null, contrato_inicio: null, contrato_fim: null, recesso_inicio: null, recesso_fim: null,
      aceite_quem: null, aceite_dias_uteis: null, checkpoint: null, drive: null, tec_acessos: null, tec_lacunas: null,
    },
    links: [],
    semanas: { total: 0, usadas: 0, livres: 0 },
    sprints: ordenadas.map((s) => ({
      id: s.id, numero: s.numero, nome: null,
      status: fechada(s) ? "fechada" : atual && s.id === atual.id ? "atual" : s.iniciada ? "aberta" : "futura",
      qtd_semanas: null, inicio: null, fim: null, semanas: [],
      aceite: { enviada_em: null, prazo: null, aceita_em: null }, checklist: [],
      entregaveis: funcionalidades
        .filter((f) => String(f.sprint_alvo ?? "").trim() === String(s.numero))
        .sort((a, b) => a.id_funcional.localeCompare(b.id_funcional))
        .map(entregavel),
    })),
    tasks: extras,
    proxima_entrega: atual ? { sprint_numero: atual.numero, fim: null, dias: null } : null,
    atencao_auto,
    atencao: [], eventos: [], combinados: [], sistemas: [], agenda: [],
  };
}
