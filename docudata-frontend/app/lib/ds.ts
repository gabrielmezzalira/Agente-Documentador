import type { CSSProperties } from "react";

/**
 * Tokens do design system CITi (temas escuro e claro, via variáveis CSS em globals.css) — espelham o DESIGN.md.
 * Use estes valores em estilos inline; os mesmos existem como variáveis CSS em globals.css.
 */
export const ds = {
  bg: "var(--ds-bg)",
  sidebar: "var(--ds-sidebar)",
  cardTop: "var(--ds-card-top)",
  cardBottom: "var(--ds-card-bottom)",
  surface: "var(--ds-surface)",
  surface2: "var(--ds-surface-2)",
  surface3: "var(--ds-surface-3)",
  inner: "rgb(var(--ds-accent-rgb) / 0.055)",
  innerBorder: "rgb(var(--ds-accent-rgb) / 0.17)",
  border: "var(--ds-border)",
  borderStrong: "var(--ds-border-strong)",
  text: "var(--ds-text)",
  white: "var(--ds-white)",
  text2: "var(--ds-text-2)",
  muted: "var(--ds-muted)",
  dim: "var(--ds-dim)",
  /** Verde para texto e ícones: escurece no tema claro para manter o contraste. */
  green: "var(--ds-green)",
  /** Verde de preenchimento (botão, barra, ponto): o mesmo nos dois temas. */
  greenFill: "var(--ds-green-fill)",
  greenHover: "var(--ds-green-hover)",
  greenSoft: "var(--ds-green-soft)",
  greenLine: "var(--ds-green-line)",
  onGreen: "var(--ds-on-green)",
  red: "var(--ds-red)",
  redSoft: "rgb(var(--ds-red-rgb) / 0.10)",
  redLine: "rgb(var(--ds-red-rgb) / 0.30)",
  amber: "var(--ds-amber)",
  amberSoft: "rgb(var(--ds-amber-rgb) / 0.10)",
  amberLine: "rgb(var(--ds-amber-rgb) / 0.30)",
  violet: "var(--ds-violet)",
  violetSoft: "rgb(var(--ds-violet-rgb) / 0.10)",
  violetLine: "rgb(var(--ds-violet-rgb) / 0.30)",
  chartGrey: "var(--ds-chart-grey)",
  fontSans: "'Geist', system-ui, -apple-system, 'Segoe UI', sans-serif",
  fontMono: "'Geist Mono', ui-monospace, 'SF Mono', Menlo, monospace",
} as const;

export type Tone = "neutral" | "green" | "red" | "amber" | "violet";

export const toneColors: Record<Tone, { fg: string; bg: string; line: string }> = {
  neutral: { fg: ds.text2, bg: "rgb(var(--ds-fg-rgb) / 0.05)", line: ds.border },
  green: { fg: ds.green, bg: ds.greenSoft, line: ds.greenLine },
  red: { fg: ds.red, bg: ds.redSoft, line: ds.redLine },
  amber: { fg: ds.amber, bg: ds.amberSoft, line: ds.amberLine },
  violet: { fg: ds.violet, bg: ds.violetSoft, line: ds.violetLine },
};

/** Cartão padrão: gradiente verde escuro, contorno verde, brilho interno e sombra. */
export const cardStyle: CSSProperties = {
  background: `linear-gradient(180deg, ${ds.cardTop} 0%, ${ds.cardBottom} 100%)`,
  border: "1px solid var(--ds-card-line)",
  borderRadius: 16,
  boxShadow: "var(--ds-card-shadow)",
};

/** Item/entrada dentro de um cartão. */
export const innerStyle: CSSProperties = {
  background: ds.inner,
  border: `1px solid ${ds.innerBorder}`,
  borderRadius: 12,
};

/** Rótulo de seção: mono 11px, caixa alta, tracking 0.16em. */
export const labelStyle: CSSProperties = {
  fontFamily: ds.fontMono,
  fontSize: 11,
  letterSpacing: "0.16em",
  textTransform: "uppercase",
  color: ds.muted,
  fontWeight: 500,
};
