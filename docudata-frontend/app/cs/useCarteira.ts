"use client";

import { useEffect, useState } from "react";
import { ORDEM_STATUS } from "../components/acompanhamento/visual";
import { getAcompanhamento, listProjects, type AcompProjetoStatus, type AcompStatus, type Project, type Subarea } from "../lib/api";

export const SUBAREA_LABEL: Record<Subarea, string> = { dados: "Tech", dev: "Produto", pta: "PTA" };

// PTA fica de fora: são projetos do processo seletivo, com clientes fictícios.
const SUBAREAS_DA_CARTEIRA: Subarea[] = ["dados", "dev"];

export interface ProjetoAtual extends AcompProjetoStatus {
  subarea: Subarea;
}

export interface Conta {
  /** Nome normalizado: agrupa "Grupo ARA" e "grupo ara" na mesma conta. */
  chave: string;
  nome: string;
  /** Projetos em andamento, cada um com a saúde calculada pelo Acompanhamento. */
  atuais: ProjetoAtual[];
  /** Projetos já entregues. */
  historico: Project[];
  /** Saúde geral da conta: o pior status entre os projetos atuais; null se a conta só tem histórico. */
  status: AcompStatus | null;
  subareas: Subarea[];
}

function normalizar(nome: string): string {
  return nome.normalize("NFD").replace(/[\u0300-\u036f]/g, "").trim().toLowerCase().replace(/\s+/g, " ");
}

/** "Sprint X de Y" quando há sprints planejadas depois da atual; "Sprint X" quando não há. */
export function rotuloSprint(p: AcompProjetoStatus): string {
  if (!p.sprint_atual) return "Sem sprint iniciada";
  const total = p.sprint_atual.numero + p.proximas_sprints;
  return p.proximas_sprints > 0 ? `Sprint ${p.sprint_atual.numero} de ${total}` : `Sprint ${p.sprint_atual.numero}`;
}

export function agruparContas(atuais: ProjetoAtual[], entregues: Project[]): Conta[] {
  const mapa = new Map<string, Conta>();
  const contaDe = (cliente: string | null | undefined, subarea: Subarea) => {
    const nome = cliente?.trim() || "Sem cliente cadastrado";
    const chave = normalizar(nome);
    let conta = mapa.get(chave);
    if (!conta) {
      conta = { chave, nome, atuais: [], historico: [], status: null, subareas: [] };
      mapa.set(chave, conta);
    }
    if (!conta.subareas.includes(subarea)) conta.subareas.push(subarea);
    return conta;
  };
  for (const p of atuais) {
    const conta = contaDe(p.cliente, p.subarea);
    conta.atuais.push(p);
    if (conta.status === null || ORDEM_STATUS[p.status] < ORDEM_STATUS[conta.status]) conta.status = p.status;
  }
  for (const p of entregues) contaDe(p.client, p.subarea).historico.push(p);
  // Contas com projeto ativo primeiro, da mais crítica à mais saudável; depois as que só têm histórico.
  const peso = (c: Conta) => (c.status === null ? 99 : ORDEM_STATUS[c.status]);
  return [...mapa.values()].sort((a, b) => peso(a) - peso(b) || a.nome.localeCompare(b.nome, "pt-BR"));
}

/**
 * Junta Tech e Produto numa carteira só. Projetos atuais vêm do Acompanhamento (já com a saúde);
 * os entregues vêm da lista de projetos. As duas rotas já existem e o Acompanhamento só abre para
 * líder/owner, então nada muda no backend nem no banco.
 */
export function useCarteira() {
  const [contas, setContas] = useState<Conta[] | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [falhas, setFalhas] = useState<Subarea[]>([]);

  useEffect(() => {
    let ativo = true;
    Promise.allSettled(
      SUBAREAS_DA_CARTEIRA.map((s) => Promise.all([getAcompanhamento(s), listProjects(s)])),
    ).then((resultados) => {
      if (!ativo) return;
      const atuais: ProjetoAtual[] = [];
      const entregues: Project[] = [];
      const semDados: Subarea[] = [];
      resultados.forEach((r, i) => {
        const subarea = SUBAREAS_DA_CARTEIRA[i];
        if (r.status === "rejected") { semDados.push(subarea); return; }
        const [acomp, projetos] = r.value;
        atuais.push(...acomp.projetos.map((p) => ({ ...p, subarea })));
        entregues.push(...projetos.filter((p) => p.is_delivered).map((p) => ({ ...p, subarea })));
      });
      if (semDados.length === SUBAREAS_DA_CARTEIRA.length) {
        const r0 = resultados[0];
        setErro((r0.status === "rejected" && (r0.reason as Error)?.message) || "Não foi possível carregar a carteira.");
      }
      setFalhas(semDados);
      setContas(agruparContas(atuais, entregues));
    });
    return () => { ativo = false; };
  }, []);

  return { contas, erro, falhas };
}
