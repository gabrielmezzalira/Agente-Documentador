"use client";

import { useEffect, useRef } from "react";

interface TabItem {
  id: string;
  label: string;
  badge?: number | string;
}

interface Props {
  tabs: TabItem[];
  active: string;
  onChange: (id: string) => void;
  /** Sem margens e sem linha própria: para abas dentro de um cabeçalho (drawer). */
  compact?: boolean;
}

const stripStyle: React.CSSProperties = {
  width: "100%",
  display: "flex",
  gap: 4,
  overflowX: "auto",
  overscrollBehaviorX: "contain",
  WebkitOverflowScrolling: "touch",
  scrollbarWidth: "thin",
  borderBottom: "1px solid var(--ds-border)",
  marginBottom: 24,
  marginTop: 6,
};

const tabBaseStyle: React.CSSProperties = {
  background: "transparent",
  border: "none",
  padding: "10px 12px",
  fontSize: 13.5,
  fontFamily: "inherit",
  fontWeight: 500,
  color: "var(--ds-muted)",
  cursor: "pointer",
  borderBottom: "2px solid transparent",
  marginBottom: -1,
  display: "flex",
  alignItems: "center",
  gap: 8,
  flex: "0 0 auto",
  whiteSpace: "nowrap",
};

const tabActiveStyle: React.CSSProperties = {
  ...tabBaseStyle,
  color: "var(--ds-white)",
  fontWeight: 500,
  // linha de destaque com brilho, recuada 10px de cada lado, como no protótipo
  backgroundImage: "linear-gradient(var(--ds-green-fill), var(--ds-green-fill))",
  backgroundSize: "calc(100% - 20px) 2px",
  backgroundPosition: "center bottom",
  backgroundRepeat: "no-repeat",
};

const badgeStyle: React.CSSProperties = {
  fontFamily: "'Geist Mono', ui-monospace, monospace",
  fontSize: 10.5,
  background: "rgb(var(--ds-fg-rgb) / 0.06)",
  color: "var(--ds-muted)",
  padding: "0 6px",
  borderRadius: 999,
};

export default function Tabs({ tabs, active, onChange, compact }: Props) {
  const activeRef = useRef<HTMLButtonElement | null>(null);

  useEffect(() => {
    activeRef.current?.scrollIntoView({ behavior: "smooth", block: "nearest", inline: "nearest" });
  }, [active]);

  return (
    <div style={compact ? { ...stripStyle, margin: 0, borderBottom: "none" } : stripStyle} role="tablist" aria-label="Seções do projeto">
      {tabs.map((t) => (
        <button
          key={t.id}
          ref={t.id === active ? activeRef : undefined}
          type="button"
          role="tab"
          aria-selected={t.id === active}
          style={t.id === active ? tabActiveStyle : tabBaseStyle}
          onClick={() => onChange(t.id)}
        >
          {t.label}
          {t.badge !== undefined && t.badge !== 0 && <span style={badgeStyle}>{t.badge}</span>}
        </button>
      ))}
    </div>
  );
}
