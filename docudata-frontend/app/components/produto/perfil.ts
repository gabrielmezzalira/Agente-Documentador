// Única decisão do frontend sobre "este projeto é de Produto?".
// Usa o perfil que o servidor devolve com o projeto (services/perfil_projeto.py).
// Se o backend publicado ainda não manda `perfil`, cai na subárea que o servidor
// devolveu do banco (nunca na URL): "dev" é Produto desde a migração v22.
import type { PerfilProjeto, Project } from "../../lib/api";

export function perfilDoProjeto(project: Pick<Project, "subarea" | "perfil">): PerfilProjeto["visao"] {
  if (project.perfil?.visao) return project.perfil.visao;
  return project.subarea === "dev" ? "produto" : project.subarea === "pta" ? "pta" : "tech";
}

/** GitHub (commits no contexto). Produto não tem repositório. Backend antigo sem o campo: decide pela visão. */
export function temRepositorios(project: Pick<Project, "subarea" | "perfil">): boolean {
  if (typeof project.perfil?.tem_repositorios === "boolean") return project.perfil.tem_repositorios;
  return perfilDoProjeto(project) !== "produto";
}

/** Abas de Produto. Ids próprios (p_*) para nunca casar com os ramos da tela de Tech;
 *  Escopo, Métricas e Configurações são as que já existem. */
export const ABAS_PRODUTO = [
  { id: "p_visao", label: "Visão geral" },
  { id: "p_sprints", label: "Sprints" },
  { id: "escopo", label: "Escopo" },
  { id: "p_tasks", label: "Tasks" },
  { id: "p_agenda", label: "Agenda" },
  { id: "metricas", label: "Métricas" },
  { id: "p_tecnologias", label: "Tecnologias" },
  { id: "p_documentos", label: "Documentos" },
  { id: "p_links", label: "Links" },
  { id: "config", label: "Configurações" },
] as const;

export type AbaProduto = "p_visao" | "p_sprints" | "p_tasks" | "p_agenda" | "p_tecnologias" | "p_documentos" | "p_links";

/** O operacional vê o mesmo recorte que já vê em Tech: trabalho e documentos, sem gestão. */
export const ABAS_PRODUTO_OPERACIONAL = new Set<string>(["p_sprints", "p_tasks", "p_agenda", "p_tecnologias", "p_documentos", "p_links"]);

export function ehAbaProduto(id: string): id is AbaProduto {
  return id.startsWith("p_");
}

/** Espaços no topo da tela do projeto onde o cabeçalho de Produto se desenha (portais). */
export const SLOT_SPRINT = "produto-slot-sprint";
export const SLOT_PESSOAS = "produto-slot-pessoas";
