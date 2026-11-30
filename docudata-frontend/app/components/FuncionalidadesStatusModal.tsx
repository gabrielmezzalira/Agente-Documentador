"use client";

import { useEffect, useState, type CSSProperties } from "react";
import { buttonClass, buttonStyle } from "./ds";
import {
  getSprintFuncionalidades,
  updateSprintFuncionalidade,
  type SprintFuncionalidade,
} from "../lib/api";

interface Props {
  open: boolean;
  onClose: () => void;
  sprintId: string;
  sprintNumero: number;
  onUpdated?: () => void;
}

// ---------- styles ----------

const overlay: CSSProperties = {
  position: "fixed",
  inset: 0,
  background: "rgba(15, 23, 42, 0.55)",
  display: "flex",
  alignItems: "center",
  justifyContent: "center",
  zIndex: 1100,
  padding: 16,
};

const modal: CSSProperties = {
  background: "var(--ds-modal-bg)",
  borderRadius: 14,
  width: "100%",
  maxWidth: 480,
  maxHeight: "80vh",
  overflowY: "auto",
  padding: 24,
  boxShadow: "0 20px 60px rgba(15, 23, 42, 0.25)",
};

const row: CSSProperties = {
  display: "flex",
  justifyContent: "space-between",
  alignItems: "center",
  padding: "12px 0",
  borderBottom: "1px solid rgb(var(--ds-fg-rgb) / 0.08)",
  gap: 12,
};

const funcTitle: CSSProperties = {
  fontSize: 13,
  color: "var(--ds-text)",
  fontWeight: 600,
  lineHeight: 1.4,
};

const funcCode: CSSProperties = {
  fontSize: 11,
  color: "var(--ds-muted)",
  marginTop: 2,
};

const toggleBtn = (active: boolean, color: "green" | "amber"): CSSProperties => ({
  padding: "6px 14px",
  borderRadius: 8,
  fontSize: 12,
  fontWeight: 700,
  border: "1px solid",
  cursor: "pointer",
  background: active ? (color === "green" ? "rgb(var(--ds-accent-rgb) / 0.12)" : "rgb(var(--ds-amber-rgb) / 0.10)") : "rgb(var(--ds-accent-rgb) / 0.055)",
  color: active ? (color === "green" ? "var(--ds-green)" : "var(--ds-amber)") : "var(--ds-muted)",
  borderColor: active ? (color === "green" ? "rgb(var(--ds-accent-rgb) / 0.35)" : "rgb(var(--ds-amber-rgb) / 0.30)") : "rgb(var(--ds-accent-rgb) / 0.2)",
  transition: "all 0.1s",
});

const btnPrimary: CSSProperties = buttonStyle("primary");

const btnSecondary: CSSProperties = buttonStyle("secondary");

// ---------- component ----------

export default function FuncionalidadesStatusModal({
  open,
  onClose,
  sprintId,
  sprintNumero,
  onUpdated,
}: Props) {
  const [items, setItems] = useState<SprintFuncionalidade[]>([]);
  const [statuses, setStatuses] = useState<Record<string, "em_andamento" | "concluida">>({});
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!open || !sprintId) return;
    setLoading(true);
    setError("");
    getSprintFuncionalidades(sprintId)
      .then((data) => {
        setItems(data);
        const init: Record<string, "em_andamento" | "concluida"> = {};
        data.forEach((sf) => { init[sf.id] = sf.status; });
        setStatuses(init);
      })
      .catch(() => setError("Não foi possível carregar as funcionalidades desta sprint."))
      .finally(() => setLoading(false));
  }, [open, sprintId]);

  useEffect(() => {
    if (!open) {
      setItems([]);
      setStatuses({});
      setError("");
    }
  }, [open]);

  if (!open) return null;

  async function handleSave() {
    setSaving(true);
    setError("");
    try {
      await Promise.all(
        items
          .filter((sf) => statuses[sf.id] !== sf.status)
          .map((sf) => updateSprintFuncionalidade(sf.id, { status: statuses[sf.id] }))
      );
      onUpdated?.();
      onClose();
    } catch {
      setError("Erro ao salvar status. Tente novamente.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div style={overlay} onClick={(e) => e.target === e.currentTarget && onClose()}>
      <div style={modal}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", marginBottom: 4 }}>
          <div>
            <h2 style={{ fontSize: 18, fontWeight: 800, color: "var(--ds-text)", margin: "0 0 4px", letterSpacing: "-0.02em" }}>
              Status das Funcionalidades
            </h2>
            <p style={{ fontSize: 13, color: "var(--ds-muted)", margin: 0 }}>
              Sprint {sprintNumero} — marque o que foi concluído nesta sprint.
            </p>
          </div>
          <button
            onClick={onClose}
            style={{ background: "none", border: "none", fontSize: 20, color: "var(--ds-muted)", cursor: "pointer" }}
          >
            ×
          </button>
        </div>

        {loading && (
          <p style={{ fontSize: 13, color: "var(--ds-muted)", padding: "20px 0", textAlign: "center" }}>
            Carregando…
          </p>
        )}

        {!loading && items.length === 0 && !error && (
          <p style={{ fontSize: 13, color: "var(--ds-muted)", padding: "20px 0", textAlign: "center" }}>
            Nenhuma funcionalidade associada a esta sprint. Use o botão de Planning para vincular funcionalidades.
          </p>
        )}

        {!loading && items.map((sf) => {
          const func = sf.funcionalidades;
          return (
            <div key={sf.id} style={row}>
              <div style={{ flex: 1, minWidth: 0 }}>
                <div style={funcTitle}>{func?.titulo ?? "—"}</div>
                {func?.id_funcional && <div style={funcCode}>{func.id_funcional}</div>}
              </div>
              <div style={{ display: "flex", gap: 6, flexShrink: 0 }}>
                <button
                  style={toggleBtn(statuses[sf.id] === "em_andamento", "amber")}
                  onClick={() => setStatuses((prev) => ({ ...prev, [sf.id]: "em_andamento" }))}
                >
                  Em andamento
                </button>
                <button
                  style={toggleBtn(statuses[sf.id] === "concluida", "green")}
                  onClick={() => setStatuses((prev) => ({ ...prev, [sf.id]: "concluida" }))}
                >
                  Concluída ✓
                </button>
              </div>
            </div>
          );
        })}

        {error && (
          <p style={{ color: "var(--ds-red)", fontSize: 13, marginTop: 12 }}>{error}</p>
        )}

        <div style={{ display: "flex", justifyContent: "flex-end", gap: 10, marginTop: 20 }}>
          <button className={buttonClass("secondary")} style={btnSecondary} onClick={onClose}>Pular</button>
          {items.length > 0 && (
            <button
              className={buttonClass("primary")} style={{ ...btnPrimary, opacity: saving ? 0.7 : 1 }}
              onClick={handleSave}
              disabled={saving}
            >
              {saving ? "Salvando…" : "Salvar status"}
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
