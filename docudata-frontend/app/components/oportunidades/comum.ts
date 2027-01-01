import type { Impactado, Oportunidade, TipoOportunidade } from "../../lib/api";
import type { Tone } from "../../lib/ds";

/** O servidor confere a mesma regra. Aqui ela só aparece ao registrar ou validar, nunca durante a escrita. */
export const CURTO = "Registro muito curto. Descreva com pelo menos 80 caracteres.";
export const curto = (t: string): boolean => t.trim().replace(/\s+/g, " ").length < 80;

export const TIPOS: readonly [TipoOportunidade, string, string][] = [
  ["projeto", "Projeto", "Uma nova frente, com contrato próprio."],
  ["aditivo", "Aditivo", "Amplia o que já está contratado."],
  ["renovacao", "Renovação", "Estende o contrato por mais um período."],
  ["retainer", "Retainer", "Acompanhamento contínuo, com valor recorrente."],
];
export const IMPACTADOS: readonly [Impactado, string][] = [
  ["equipe_operacional", "Equipe operacional"], ["departamento", "Departamento"], ["decisor", "Decisor"], ["empresa_toda", "Empresa toda"],
];
export const PADRAO: Record<number, string> = { 1: "padrão entre projetos", 2: "dor resolvida pela metade", 3: "risco não percebido", 4: "pedido do cliente" };
export const ESTADOS: Record<Oportunidade["estado"], [string, Tone]> = {
  sugerida: ["Aguardando o gerente", "amber"], validada: ["Validada", "neutral"], apresentada: ["Apresentada", "violet"],
  qualificada: ["Qualificada pelo cliente", "violet"], negociacao: ["Virou negociação", "green"], descartada: ["Descartada", "red"],
};
export const ETAPAS = ["validada", "apresentada", "qualificada", "negociacao"] as const;

export const nomeTipo = (t: string | null | undefined): string => TIPOS.find(([v]) => v === t)?.[1] ?? "A definir";
export const nomesImpactados = (o: Pick<Oportunidade, "impactados" | "quem_impacta">): string =>
  [o.impactados.map((i) => IMPACTADOS.find(([v]) => v === i)?.[1]).filter(Boolean).join(", "), o.quem_impacta].filter(Boolean).join(": ") || "A definir";
export const dataCurta = (iso: string): string => new Date(iso.length === 10 ? `${iso}T12:00:00` : iso).toLocaleDateString("pt-BR");

/** De onde a oportunidade veio, para quem está lendo. */
export function origem(o: Oportunidade): string {
  const base = o.origem === "agente" ? "Sugestão do agente" : o.minha ? "Registrada por você"
    : o.origem === "review" ? "Pedido da Review" : o.autor ? `Registrada por ${o.autor}` : "Registrada no projeto";
  return o.cliente_falou && o.origem !== "review" ? `${base}, o cliente falou` : base;
}

/** "12.500,50" e "12500.5" viram 12500.5; vazio vira null; o que não é valor vira undefined. */
export function lerValor(texto: string): number | null | undefined {
  const t = texto.replace(/[R$\s]/g, "");
  if (!t) return null;
  const normal = t.includes(",") ? t.replace(/\./g, "").replace(",", ".") : /^\d{1,3}(\.\d{3})+$/.test(t) ? t.replace(/\./g, "") : t;
  return /^\d+(\.\d{1,2})?$/.test(normal) ? Number(normal) : undefined;
}
