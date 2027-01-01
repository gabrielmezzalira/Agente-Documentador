import type { StatusRito, TipoRito } from "../../lib/api";
import type { Tone } from "../../lib/ds";

export const STATUS_RITO: Record<StatusRito, { nome: string; tom: Tone }> = {
  nao_marcado: { nome: "Não marcado", tom: "amber" },
  marcado: { nome: "Marcado", tom: "neutral" },
  pendente: { nome: "Pendente", tom: "amber" },
  atrasado: { nome: "Atrasado", tom: "red" },
  feito: { nome: "Feito", tom: "green" },
  nao_aconteceu: { nome: "Não aconteceu", tom: "neutral" },
  no_fim: { nome: "No fim da sprint", tom: "neutral" },
  opcional: { nome: "Opcional", tom: "neutral" },
};

export const TIPOS_RITO: { value: TipoRito; label: string }[] = [
  { value: "planning", label: "Planning" }, { value: "review", label: "Review" },
  { value: "working_day", label: "Working day presencial" }, { value: "cliente", label: "Reunião com cliente" },
  { value: "daily", label: "Daily" }, { value: "outro", label: "Outra reunião" },
];

const DIA = new Intl.DateTimeFormat("pt-BR", { timeZone: "America/Sao_Paulo", weekday: "short", day: "2-digit", month: "2-digit" });
const HORA = new Intl.DateTimeFormat("pt-BR", { timeZone: "America/Sao_Paulo", hour: "2-digit", minute: "2-digit" });

/** "qua., 30/12, 14:30", sempre no horário de Brasília. */
export function quandoFoi(r: { inicio: string; dia_inteiro?: boolean }): string {
  const d = new Date(r.inicio);
  return r.dia_inteiro ? `${DIA.format(d)}, dia inteiro` : `${DIA.format(d)}, ${HORA.format(d)}`;
}

/** Sem a migração v44 as telas de ritos não aparecem; o resto da página segue igual. */
export const ritosDesligados = (e: unknown) => e instanceof Error && e.message.includes("migração v44");
