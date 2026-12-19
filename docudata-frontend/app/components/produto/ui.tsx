"use client";
// Peças de tela da visão de Produto. Cores só pelos tokens --ds-* (tema claro e escuro).
import type { CSSProperties, ReactNode } from "react";

/** Dado que ainda não está no DocuData: "[a preencher]" com borda tracejada (regra 10). */
export function APreencher({ children = "[a preencher]", style }: { children?: ReactNode; style?: CSSProperties }) {
  return (
    <span
      style={{
        display: "inline-flex", alignItems: "center", padding: "1px 7px", borderRadius: 6,
        border: "1px dashed var(--ds-border-strong)", color: "var(--ds-dim)", fontSize: 12,
        fontStyle: "normal", whiteSpace: "nowrap", ...style,
      }}
    >
      {children}
    </span>
  );
}

export type TomEtiqueta = "late" | "trav" | "sem" | "cli" | "ent" | "risco" | "ok" | "and" | "ni" | "ini" | "neutro";

const TONS: Record<TomEtiqueta, { fg: string; bg: string }> = {
  late: { fg: "var(--ds-bg)", bg: "var(--ds-text)" },
  trav: { fg: "var(--ds-violet)", bg: "color-mix(in srgb, var(--ds-violet) 14%, transparent)" },
  sem: { fg: "var(--ds-muted)", bg: "rgb(var(--ds-fg-rgb) / 0.06)" },
  cli: { fg: "var(--ds-blue)", bg: "color-mix(in srgb, var(--ds-blue) 14%, transparent)" },
  ent: { fg: "var(--ds-red)", bg: "rgb(var(--ds-red-rgb) / 0.12)" },
  risco: { fg: "var(--ds-amber)", bg: "color-mix(in srgb, var(--ds-amber) 14%, transparent)" },
  ok: { fg: "var(--ds-green)", bg: "var(--ds-green-soft)" },
  and: { fg: "var(--ds-amber)", bg: "color-mix(in srgb, var(--ds-amber) 14%, transparent)" },
  ni: { fg: "var(--ds-text-2)", bg: "rgb(var(--ds-fg-rgb) / 0.06)" },
  ini: { fg: "var(--ds-blue)", bg: "color-mix(in srgb, var(--ds-blue) 14%, transparent)" },
  neutro: { fg: "var(--ds-text-2)", bg: "rgb(var(--ds-fg-rgb) / 0.06)" },
};

export function Etiqueta({ tom, children }: { tom: TomEtiqueta; children: ReactNode }) {
  const c = TONS[tom];
  return (
    <span style={{ display: "inline-flex", alignItems: "center", height: 20, padding: "0 8px", borderRadius: 999, background: c.bg, color: c.fg, fontSize: 11.5, fontWeight: 600, whiteSpace: "nowrap" }}>
      {children}
    </span>
  );
}

export const corTom = (tom: TomEtiqueta) => TONS[tom].fg;

const DIAS = ["dom", "seg", "ter", "qua", "qui", "sex", "sáb"];

/** "2026-12-18" → "18/12". */
export function dm(iso: string | null | undefined): string {
  if (!iso) return "";
  const [, m, d] = iso.slice(0, 10).split("-");
  return `${d}/${m}`;
}

/** "2026-12-18" → "sex 18/12". */
export function dsem(iso: string | null | undefined): string {
  if (!iso) return "";
  const [a, m, d] = iso.slice(0, 10).split("-").map(Number);
  return `${DIAS[new Date(a, m - 1, d).getDay()]} ${dm(iso)}`;
}

export const STATUS_ENTREGAVEL: Record<string, [string, TomEtiqueta]> = {
  ok: ["Pronto", "ok"], and: ["Em andamento", "and"], ni: ["Não iniciado", "ni"],
};

export const STATUS_SPRINT: Record<string, [string, TomEtiqueta]> = {
  atual: ["Atual", "and"], aberta: ["Iniciada", "ini"], futura: ["Futura", "ni"], fechada: ["Fechada", "ok"],
};

/** Mesma regra do backend (services/produto/pontos.py): partes iguais em inteiros, resto para a 1ª pessoa. */
export function dividir(pontos: number, pessoas: number): number[] {
  if (pessoas <= 0) return [];
  const base = Math.floor(pontos / pessoas), resto = pontos - base * pessoas;
  return Array.from({ length: pessoas }, (_, i) => base + (i === 0 ? resto : 0));
}

export const nSemanas = (n: number) => (n === 1 ? "1 semana" : `${n} semanas`);

export const caixa: CSSProperties = {
  background: "var(--ds-surface)", border: "1px solid var(--ds-border)", borderRadius: 14, padding: 18,
};

export const rotuloSecao: CSSProperties = {
  fontSize: 11, fontWeight: 700, letterSpacing: "0.08em", textTransform: "uppercase", color: "var(--ds-muted)", margin: "0 0 10px",
};
