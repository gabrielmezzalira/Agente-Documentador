// Regras puras do pedido de salas. Datas "AAAA-MM-DDTHH:MM" no horário de Brasília, como o servidor manda.
import type { PedidoSala } from "./api";

const emUtc = (s: string) => Date.parse(`${s.length === 10 ? `${s}T00:00` : s}:00Z`);

export const diasEntre = (hoje: string, momento: string) => Math.round((emUtc(momento.slice(0, 10)) - emUtc(hoje)) / 86_400_000);

/** O mais próximo entre o sugerido e o alternativo (vazios não contam). */
export const maisProximo = (inicio: string, altInicio?: string | null) => (altInicio && altInicio < inicio ? altInicio : inicio);

export const precisaUrgente = (hoje: string, antecedencia: number, inicio: string, altInicio?: string | null) =>
  diasEntre(hoje, maisProximo(inicio, altInicio)) < antecedencia;

export const passaDoMaximo = (inicio: string, fim: string, maxHoras: number) => emUtc(fim) - emUtc(inicio) > maxHoras * 3_600_000;

/** Com quem falar quando o prazo é curto: operacional → gerente, gerente → líder, líder → CTO.
 *  `gerentes` null: pedido sem projeto, que vai direto para a diretoria. */
export function liderancaDireta(cargo: string | undefined, vaiDireto: boolean, gerentes: string[] | null): string {
  if (!gerentes) return "CTO ou COO";
  if (cargo === "lider" || cargo === "owner") return "CTO";
  if (vaiDireto) return "líder";
  if (!gerentes.length) return "líder";
  return `${gerentes.join(" ou ")} (gerência do projeto)`;
}

const DIA = new Intl.DateTimeFormat("pt-BR", { weekday: "long", day: "numeric", month: "long", year: "numeric", timeZone: "UTC" });
export const diaPorExtenso = (momento: string) => DIA.format(new Date(emUtc(momento.slice(0, 10))));

/** "quinta-feira, 31 de dezembro de 2026, das 14:00 às 15:00" */
export const horarioPorExtenso = (inicio: string, fim: string) =>
  `${diaPorExtenso(inicio)}, das ${inicio.slice(11, 16)} às ${fim.slice(11, 16)}`;

const INSTANTE = new Intl.DateTimeFormat("pt-BR", { dateStyle: "short", timeStyle: "short", timeZone: "America/Sao_Paulo" });
/** Momento de uma resposta (timestamp com fuso), no horário de Brasília. */
export const quando = (iso: string) => INSTANTE.format(new Date(iso));

const PARTES = new Intl.DateTimeFormat("sv-SE", { dateStyle: "short", timeStyle: "short", timeZone: "America/Sao_Paulo" });
export const agoraEmBrasilia = (d = new Date()) => PARTES.format(d).replace(" ", "T");

export const aguardando = (p: Pick<PedidoSala, "status">) => p.status === "aguardando_gerente" || p.status === "aguardando_diretoria";

/** Sem resposta e sem nenhum dos horários propostos por vir. */
export const horarioPassou = (p: Pick<PedidoSala, "status" | "inicio" | "alt_inicio">, agora: string) =>
  aguardando(p) && p.inicio < agora && (!p.alt_inicio || p.alt_inicio < agora);

export const ETAPAS: Record<PedidoSala["status"], string> = {
  aguardando_gerente: "Aguardando o gerente do projeto",
  aguardando_diretoria: "Aguardando a diretoria (CTO ou COO)",
  recusado: "Recusado",
  aprovado: "Aprovado",
  cancelado: "Cancelado",
};

export const MUDANCA_DE_HORARIO = { sugerido: "no horário sugerido", alternativo: "no horário alternativo", outro: "em outro horário" } as const;

/** Cada pedido cai em um só bloco. Para responder: urgentes primeiro, depois o horário mais próximo. */
export function separarPedidos<T extends Pick<PedidoSala, "respondo_como" | "meu" | "urgente" | "inicio" | "alt_inicio">>(pedidos: T[]) {
  const responder = pedidos.filter((p) => p.respondo_como).sort((a, b) =>
    Number(b.urgente) - Number(a.urgente) || maisProximo(a.inicio, a.alt_inicio).localeCompare(maisProximo(b.inicio, b.alt_inicio)));
  const resto = pedidos.filter((p) => !p.respondo_como);
  return { responder, meus: resto.filter((p) => p.meu), outros: resto.filter((p) => !p.meu) };
}
