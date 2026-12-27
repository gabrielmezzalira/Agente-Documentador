"use client";

import { useEffect, useRef, type ReactNode } from "react";
import { ds } from "../../lib/ds";

interface DrawerProps {
  title: string;
  onClose: () => void;
  /** Cabeçalho acima das abas (status, nome, gerente). Sem ele, só o título. */
  header?: ReactNode;
  /** Faixa de abas colada ao cabeçalho. */
  tabs?: ReactNode;
  footer?: ReactNode;
  children: ReactNode;
  width?: number;
}

/** Painel lateral que desliza da direita (protótipo). Esc e clique fora fecham; o foco vai para o botão de fechar ao abrir. */
export default function Drawer({ title, onClose, header, tabs, footer, children, width = 620 }: DrawerProps) {
  const closeRef = useRef<HTMLButtonElement>(null);
  const onCloseRef = useRef(onClose);
  onCloseRef.current = onClose;

  useEffect(() => {
    closeRef.current?.focus();
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") onCloseRef.current(); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  return (
    <div
      onClick={(e) => { if (e.target === e.currentTarget) onClose(); }}
      style={{ position: "fixed", inset: 0, zIndex: 200, background: "rgba(0, 0, 0, 0.55)", backdropFilter: "blur(3px)" }}
    >
      <aside
        role="dialog"
        aria-modal="true"
        aria-label={title}
        className="ds-drawer"
        style={{
          position: "absolute", top: 0, right: 0, bottom: 0, width: `min(${width}px, 94vw)`, display: "flex", flexDirection: "column",
          background: ds.surface, borderLeft: `1px solid ${ds.border}`, boxShadow: "var(--ds-shadow)",
        }}
      >
        <div style={{ padding: "20px 24px 0", borderBottom: `1px solid ${ds.border}` }}>
          <div style={{ display: "flex", alignItems: "flex-start", gap: 12 }}>
            <div style={{ flex: 1, minWidth: 0 }}>{header ?? <span style={{ fontSize: 18, fontWeight: 600, color: ds.white }}>{title}</span>}</div>
            <button ref={closeRef} type="button" onClick={onClose} aria-label="Fechar" style={{ background: "none", border: "none", color: ds.muted, fontSize: 22, cursor: "pointer", lineHeight: 1, padding: 4 }}>×</button>
          </div>
          {tabs && <div style={{ marginTop: 14, marginBottom: -1 }}>{tabs}</div>}
        </div>
        <div style={{ flex: 1, overflowY: "auto", padding: "20px 24px 32px" }}>{children}</div>
        {footer && <div style={{ display: "flex", justifyContent: "flex-end", flexWrap: "wrap", gap: 8, padding: "14px 24px", borderTop: `1px solid ${ds.border}`, background: "rgb(var(--ds-fg-rgb) / 0.03)" }}>{footer}</div>}
      </aside>
    </div>
  );
}
