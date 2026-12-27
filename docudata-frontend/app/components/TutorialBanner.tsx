"use client";

import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { useSomenteLeitura } from "./AuthGuard";

export interface TutorialStep {
  title: string;
  body: string;
}

interface Props {
  heading: string;
  steps: TutorialStep[];
}

/** Espaço no cabeçalho do projeto onde a pílula "Como usar" da aba ativa aparece (como no protótipo). */
export const PROJECT_HELP_SLOT_ID = "project-help-slot";

export default function TutorialBanner({ heading, steps }: Props) {
  const [open, setOpen] = useState(false);
  const [current, setCurrent] = useState(0);
  const [slot, setSlot] = useState<HTMLElement | null>(null);
  const somenteLeitura = useSomenteLeitura();

  useEffect(() => {
    setSlot(document.getElementById(PROJECT_HELP_SLOT_ID));
  }, []);

  function handleOpen() {
    setCurrent(0);
    setOpen(true);
  }

  function handleClose() {
    setOpen(false);
  }

  // Os tutoriais ensinam a alterar o projeto: quem só observa não precisa deles.
  if (somenteLeitura) return null;

  const step = steps[current];
  const total = steps.length;

  const trigger = (
    <button
      type="button"
      onClick={handleOpen}
      className="ds-help-pill"
      style={{
        display: "inline-flex",
        alignItems: "center",
        gap: 6,
        padding: "4px 10px",
        borderRadius: 999,
        background: "rgb(var(--ds-fg-rgb) / 0.05)",
        color: "var(--ds-text-2)",
        border: "1px solid rgb(var(--ds-fg-rgb) / 0.08)",
        fontSize: 12,
        fontWeight: 600,
        whiteSpace: "nowrap",
        cursor: "pointer",
        fontFamily: "inherit",
        marginBottom: slot ? 0 : 18,
      }}
    >
      <span aria-hidden="true" style={{
        display: "inline-flex", alignItems: "center", justifyContent: "center",
        width: 16, height: 16, borderRadius: "50%",
        background: "rgb(var(--ds-accent-rgb) / 0.12)", color: "var(--ds-green)",
        fontSize: 10,
      }}>?</span>
      Como usar: {heading}
    </button>
  );

  return (
    <>
      {slot ? createPortal(trigger, slot) : trigger}

      {/* Modal overlay */}
      {open && (
        <div
          onClick={(e) => { if (e.target === e.currentTarget) handleClose(); }}
          style={{
            position: "fixed", inset: 0, zIndex: 1000,
            background: "rgba(0,0,0,0.35)",
            display: "flex", alignItems: "center", justifyContent: "center",
            padding: 24,
          }}
        >
          <div style={{
            background: "var(--ds-modal-bg)",
            borderRadius: 16,
            width: "100%",
            maxWidth: 520,
            boxShadow: "0 20px 60px rgba(0,0,0,0.18)",
            overflow: "hidden",
            display: "flex",
            flexDirection: "column",
          }}>
            {/* Progress bar */}
            <div style={{ display: "flex", gap: 4, padding: "20px 24px 0" }}>
              {steps.map((_, i) => (
                <div
                  key={i}
                  onClick={() => setCurrent(i)}
                  style={{
                    flex: 1, height: 4, borderRadius: 99, cursor: "pointer",
                    background: i <= current ? "var(--ds-green)" : "rgb(var(--ds-fg-rgb) / 0.08)",
                    transition: "background 0.2s",
                  }}
                />
              ))}
            </div>

            {/* Content */}
            <div style={{ padding: "24px 28px 20px" }}>
              {/* Header */}
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", marginBottom: 20 }}>
                <div>
                  <p style={{ fontSize: 11, fontWeight: 700, color: "var(--ds-muted)", letterSpacing: "0.08em", textTransform: "uppercase", margin: "0 0 4px" }}>
                    {heading} · {current + 1} de {total}
                  </p>
                  <h2 style={{ fontSize: 20, fontWeight: 800, color: "var(--ds-text)", margin: 0, letterSpacing: "-0.02em" }}>
                    {step.title}
                  </h2>
                </div>
                <button
                  onClick={handleClose}
                  style={{
                    background: "none", border: "none", cursor: "pointer",
                    fontSize: 18, color: "var(--ds-muted)", lineHeight: 1, padding: 4, marginLeft: 12,
                  }}
                >×</button>
              </div>

              {/* Body */}
              <p style={{ fontSize: 14, color: "var(--ds-text-2)", lineHeight: 1.75, margin: 0, minHeight: 80 }}>
                {step.body}
              </p>
            </div>

            {/* Navigation */}
            <div style={{
              display: "flex", justifyContent: "space-between", alignItems: "center",
              padding: "16px 28px 24px",
              borderTop: "1px solid rgb(var(--ds-fg-rgb) / 0.08)",
            }}>
              <button
                onClick={() => setCurrent((c) => Math.max(0, c - 1))}
                disabled={current === 0}
                style={{
                  background: "var(--ds-inner)", color: "var(--ds-text-2)",
                  border: "1px solid var(--ds-inner-border)", borderRadius: 10,
                  padding: "9px 18px", fontSize: 13, fontWeight: 600,
                  cursor: current === 0 ? "default" : "pointer",
                  opacity: current === 0 ? 0.4 : 1,
                }}
              >
                ← Anterior
              </button>

              {current < total - 1 ? (
                <button
                  onClick={() => setCurrent((c) => c + 1)}
                  style={{
                    background: "var(--ds-green-fill)", color: "var(--ds-on-green)",
                    border: "none", borderRadius: 10,
                    padding: "9px 22px", fontSize: 13, fontWeight: 700,
                    cursor: "pointer",
                  }}
                >
                  Próximo →
                </button>
              ) : (
                <button
                  onClick={handleClose}
                  style={{
                    background: "var(--ds-green-fill)", color: "var(--ds-on-green)",
                    border: "none", borderRadius: 10,
                    padding: "9px 22px", fontSize: 13, fontWeight: 700,
                    cursor: "pointer",
                  }}
                >
                  Entendido ✓
                </button>
              )}
            </div>
          </div>
        </div>
      )}
    </>
  );
}
