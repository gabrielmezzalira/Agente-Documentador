export type ModoTrabalho = "ATRIBUICAO" | "PULL";

// Ordem das perguntas do questionário. resposta_6 (Evolução) saiu em
// 2026-09-23 — por isso a 6ª pergunta grava em resposta_7.
export const CAMPOS_RESPOSTA = [
  "resposta_1",
  "resposta_2",
  "resposta_3",
  "resposta_4",
  "resposta_5",
  "resposta_7",
] as const;

export type CampoResposta = (typeof CAMPOS_RESPOSTA)[number];

export function perguntas(modoTrabalho: ModoTrabalho): string[] {
  return [
    modoTrabalho === "PULL"
      ? "Puxou e entregou num ritmo consistente?"
      : "Entregou o que se comprometeu dentro do combinado nesta sprint?",
    "A qualidade da entrega precisou de pouca ou nenhuma correção?",
    "A pessoa destravou sozinha antes de te escalar?",
    "A comunicação da entrega foi clara a ponto de você não precisar perguntar?",
    "Ajudou, desbloqueou ou ensinou outro membro nesta sprint?",
    "Trouxe algo além do que foi pedido?",
  ];
}

// Perguntas que aceitam "não se aplicou" (null): ajudou outros (5) e trouxe algo
// além do pedido (7). Vazia fica fora da média em vez de contar como 0.
export const CAMPOS_OPCIONAIS: readonly CampoResposta[] = ["resposta_5", "resposta_7"];
export const ROTULO_NAO_SE_APLICOU = "Não se aplicou";

export function aceitaNaoSeAplicou(campo: CampoResposta): boolean {
  return CAMPOS_OPCIONAIS.includes(campo);
}

export type Notas = Record<CampoResposta, number | null>;

// Mesma escala da dimensão Gerente no ranking (régua 2): média 0-5 (2 casas) das
// perguntas respondidas, × 20. Sem nenhuma resposta, null.
export function mediaGerente100(r: Notas): number | null {
  const notas = CAMPOS_RESPOSTA.map((c) => r[c]).filter((n): n is number => n != null);
  if (notas.length === 0) return null;
  const media = Math.round((notas.reduce((acc, n) => acc + n, 0) / notas.length) * 100) / 100;
  return Math.round(media * 20 * 100) / 100;
}
