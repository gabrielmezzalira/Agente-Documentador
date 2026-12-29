import type { Cargo } from "../../lib/api";
import { ehObservador, veLideranca } from "../../lib/cargos";
import type { IconName } from "./Icon";

export const SUBAREAS = [
  { slug: "dados", label: "Tech" },
  { slug: "dev", label: "Produto" },
  { slug: "pta", label: "PTA" },
] as const;

export type SubareaSlug = (typeof SUBAREAS)[number]["slug"];

/** Área de CS: visão da carteira de clientes, acima das subáreas. Não é subárea de projeto. */
export const AREA_CS = { slug: "cs", label: "CS" } as const;
/** Onde a pessoa está: numa subárea de projetos ou na área de CS. */
export type AreaSlug = SubareaSlug | "cs";

export function isCsPath(pathname: string): boolean {
  return pathname === "/cs" || pathname.startsWith("/cs/");
}

/** Líder, owner e diretoria abrem a área de CS; os demais a veem bloqueada. */
export function podeAcessarCs(cargo?: Cargo): boolean {
  return veLideranca(cargo);
}

export function subareaFromPath(pathname: string): SubareaSlug | null {
  const first = pathname.split("/")[1];
  return SUBAREAS.find((s) => s.slug === first)?.slug ?? null;
}

export interface NavItem {
  href: string;
  label: string;
  icon: IconName;
  /** Seção do menu lateral. */
  group: "Trabalho" | "Liderança" | "Sistema";
  /** Tela restrita à liderança (mostra o cadeado). */
  lock?: boolean;
  /** Rotas que também deixam o item ativo. */
  active: (pathname: string) => boolean;
}

/** Itens do menu lateral, na ordem do protótipo, respeitando o cargo (mesmas regras do seletor de subárea). */
export function navItemsFor(cargo: Cargo | undefined, subarea: SubareaSlug, includeProjects: boolean, area?: AreaSlug): NavItem[] {
  const items: NavItem[] = [];
  if (area === "cs" && podeAcessarCs(cargo)) {
    // Na área de CS, Dashboard e Carteira ocupam o lugar de Projetos; o resto do menu não muda.
    items.push({ href: "/cs", label: "Dashboard", icon: "grid", group: "Trabalho", active: (p) => p === "/cs" });
    items.push({ href: "/cs/carteira", label: "Carteira", icon: "briefcase", group: "Trabalho", active: (p) => p.startsWith("/cs/carteira") || p.startsWith("/cs/projetos") });
  } else if (includeProjects) {
    items.push({ href: `/${subarea}`, label: "Projetos", icon: "folder", group: "Trabalho", active: (p) => SUBAREAS.some((s) => p === `/${s.slug}` || p.startsWith(`/${s.slug}/`)) });
  }
  if (veLideranca(cargo) || cargo === "operacoes") items.push({ href: "/performance", label: "Performance", icon: "trophy", group: "Liderança", lock: true, active: (p) => p.startsWith("/performance") });
  if (veLideranca(cargo) || cargo === "operacoes") items.push({ href: "/acompanhamento", label: "Acompanhamento", icon: "pulse", group: "Trabalho", active: (p) => p.startsWith("/acompanhamento") });
  if (veLideranca(cargo)) items.push({ href: "/classificador", label: "Classificador", icon: "layers", group: "Liderança", lock: true, active: (p) => p.startsWith("/classificador") });
  if (veLideranca(cargo)) items.push({ href: "/avaliacoes", label: "Avaliações", icon: "star", group: "Liderança", active: (p) => p.startsWith("/avaliacoes") });
  if (veLideranca(cargo)) items.push({ href: "/pessoas", label: "Pessoas", icon: "users", group: "Liderança", active: (p) => p.startsWith("/pessoas") });
  if (cargo === "coo" || cargo === "owner") items.push({ href: "/operacoes", label: "Operações", icon: "users", group: "Trabalho", active: (p) => p.startsWith("/operacoes") });
  if (cargo) items.push({ href: "/backlog", label: "Meu backlog", icon: "list", group: "Trabalho", active: (p) => p.startsWith("/backlog") });
  if (cargo && cargo !== "operacoes") items.push({ href: "/salas", label: "Salas", icon: "door", group: "Trabalho", active: (p) => p.startsWith("/salas") });
  items.push({ href: "/metodologia", label: "Documentos", icon: "book", group: "Sistema", active: (p) => p.startsWith("/metodologia") });
  items.push({ href: "/conexoes-claude", label: "Conexões com o Claude", icon: "plug", group: "Sistema", active: (p) => p.startsWith("/conexoes-claude") });
  if (veLideranca(cargo)) items.push({ href: "/settings", label: "Configurações", icon: "gear", group: "Sistema", active: (p) => p.startsWith("/settings") });
  return items;
}

const ORDEM_GRUPO = { Trabalho: 0, "Liderança": 1, Sistema: 2 } as const;
const ORDEM_ITEM = ["/performance", "/avaliacoes", "/classificador", "/pessoas"];

/** Itens do menu lateral agrupados em seções, na ordem do protótipo. */
export function navGroupsFor(items: NavItem[]): { group: NavItem["group"]; items: NavItem[] }[] {
  const ordenados = [...items].sort((a, b) => {
    const g = ORDEM_GRUPO[a.group] - ORDEM_GRUPO[b.group];
    if (g !== 0) return g;
    if (a.group === "Trabalho") {
      const ORDEM_TRABALHO = ["/cs", "/cs/carteira", "/acompanhamento", "/operacoes", "/backlog", "/salas"];
      const ordem = (i: NavItem) => ORDEM_TRABALHO.indexOf(i.href);
      return ordem(a) - ordem(b);
    }
    return ORDEM_ITEM.indexOf(a.href) - ORDEM_ITEM.indexOf(b.href);
  });
  const saida: { group: NavItem["group"]; items: NavItem[] }[] = [];
  for (const item of ordenados) {
    const ultimo = saida[saida.length - 1];
    if (ultimo && ultimo.group === item.group) ultimo.items.push(item);
    else saida.push({ group: item.group, items: [item] });
  }
  return saida;
}

/** Título de cada tela, usado nas migalhas da barra superior. */
export const TITULO_DA_TELA: { prefixo: string; titulo: string }[] = [
  { prefixo: "/performance", titulo: "Performance" },
  { prefixo: "/acompanhamento", titulo: "Acompanhamento" },
  { prefixo: "/classificador", titulo: "Classificador" },
  { prefixo: "/avaliacoes", titulo: "Avaliações" },
  { prefixo: "/pessoas", titulo: "Pessoas" },
  { prefixo: "/operacoes", titulo: "Operações" },
  { prefixo: "/backlog", titulo: "Meu backlog" },
  { prefixo: "/salas", titulo: "Salas" },
  { prefixo: "/metodologia", titulo: "Documentos" },
  { prefixo: "/conexoes-claude", titulo: "Conexões com o Claude" },
  { prefixo: "/perfil", titulo: "Meu perfil" },
  { prefixo: "/settings", titulo: "Configurações" },
];

export const CARGO_LABEL: Record<Cargo, string> = {
  owner: "Owner",
  lider: "Líder",
  gerente: "Gerente",
  operacional: "Operacional",
  cto: "CTO",
  coo: "COO",
  operacoes: "Operações",
};

/** Subáreas que o cargo enxerga: observadores nunca veem a PTA. */
export function subareasDe(cargo?: Cargo) {
  return SUBAREAS.filter((s) => s.slug !== "pta" || !ehObservador(cargo));
}

export function initialsOf(nome: string): string {
  const parts = nome.trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return "?";
  return (parts[0][0] + (parts.length > 1 ? parts[parts.length - 1][0] : "")).toUpperCase();
}
