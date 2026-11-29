"use client";

import { useEffect, useRef, useState } from "react";
import { uploadManualDocPdf, type GeneratedDoc } from "../lib/api";
import { DOC_TYPES, type DocTypeKey } from "../lib/doc_types";

interface Props {
  open: boolean;
  onClose: () => void;
  projetoId: string;
  /** Pré-selecionado se o modal for aberto de dentro de uma sprint. */
  defaultSprintNumero?: number | null;
  defaultDocType?: DocTypeKey;
  onCreated?: (doc: GeneratedDoc) => void;
}

const overlayStyle: React.CSSProperties = {
  position: "fixed",
  inset: 0,
  background: "rgba(15, 23, 42, 0.55)",
  display: "flex",
  alignItems: "center",
  justifyContent: "center",
  zIndex: 1000,
  padding: 16,
};

const modalStyle: React.CSSProperties = {
  background: "var(--ds-modal-bg)",
  borderRadius: 12,
  width: "100%",
  maxWidth: 560,
  maxHeight: "90vh",
  overflowY: "auto",
  padding: 28,
  boxShadow: "0 20px 60px rgba(15, 23, 42, 0.25)",
};

const labelStyle: React.CSSProperties = {
  display: "block",
  fontSize: 13,
  fontWeight: 600,
  color: "var(--ds-text-2)",
  marginBottom: 6,
  marginTop: 16,
};

const inputStyle: React.CSSProperties = {
  width: "100%",
  border: "1px solid rgb(var(--ds-accent-rgb) / 0.2)",
  borderRadius: 8,
  padding: "10px 12px",
  fontSize: 14,
  outline: "none",
  background: "var(--ds-modal-bg)",
  boxSizing: "border-box",
};

const primaryBtn: React.CSSProperties = {
  background: "var(--ds-green-fill)",
  color: "var(--ds-on-green)",
  border: "none",
  padding: "10px 18px",
  borderRadius: 8,
  fontWeight: 700,
  fontSize: 14,
  cursor: "pointer",
};

const ghostBtn: React.CSSProperties = {
  background: "rgb(var(--ds-accent-rgb) / 0.055)",
  color: "var(--ds-text-2)",
  border: "1px solid rgb(var(--ds-accent-rgb) / 0.2)",
  padding: "10px 18px",
  borderRadius: 8,
  fontWeight: 600,
  fontSize: 14,
  cursor: "pointer",
};

const TIPOS_SELECIONAVEIS: DocTypeKey[] = [
  "repasse_semanal",
  "retrospectiva",
  "ata_reuniao",
  "log_decisoes",
  "onboarding",
  "documentacao_final",
  "planning",
  "daily",
  "review",
];

const CUSTOM_SENTINEL = "_custom";

export default function ManualDocModal({
  open,
  onClose,
  projetoId,
  defaultSprintNumero = null,
  defaultDocType = "documentacao_final",
  onCreated,
}: Props) {
  const [docType, setDocType] = useState<string>(defaultDocType);
  const [customLabel, setCustomLabel] = useState("");
  const [sprintNumero, setSprintNumero] = useState<number | null>(defaultSprintNumero);
  const fileRef = useRef<HTMLInputElement | null>(null);
  const [fileName, setFileName] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const isCustom = docType === CUSTOM_SENTINEL;
  const effectiveDocType = isCustom ? customLabel.trim() : docType;

  useEffect(() => {
    if (open) {
      setDocType(defaultDocType);
      setCustomLabel("");
      setSprintNumero(defaultSprintNumero);
      setFileName(null);
      setError(null);
      if (fileRef.current) fileRef.current.value = "";
    }
  }, [open, defaultDocType, defaultSprintNumero]);

  if (!open) return null;

  async function submit() {
    const file = fileRef.current?.files?.[0];
    if (!file) {
      setError("Selecione um PDF ou Markdown.");
      return;
    }
    if (isCustom && !customLabel.trim()) {
      setError("Informe o nome do tipo de documento.");
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      const doc = await uploadManualDocPdf({
        projetoId,
        docType: effectiveDocType,
        sprintNumero: sprintNumero ?? null,
        arquivo: file,
      });
      onCreated?.(doc);
      onClose();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Erro ao subir documento");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div style={overlayStyle} onClick={onClose}>
      <div style={modalStyle} onClick={(e) => e.stopPropagation()}>
        <h2 style={{ fontSize: 20, fontWeight: 700, margin: 0, color: "var(--ds-text)" }}>
          Adicionar documento manual
        </h2>
        <p style={{ fontSize: 13, color: "var(--ds-muted)", margin: "8px 0 0", lineHeight: 1.5 }}>
          Subir um PDF ou Markdown de doc final escrito fora do sistema. O texto é extraído e armazenado
          junto com os outros documentos do projeto. Não chama o LLM (sem custo).
        </p>

        <label style={labelStyle}>Tipo de documento</label>
        <select
          value={docType}
          onChange={(e) => setDocType(e.target.value)}
          style={inputStyle}
        >
          {TIPOS_SELECIONAVEIS.map((k) => (
            <option key={k} value={k}>
              {DOC_TYPES[k].label}
            </option>
          ))}
          <option value={CUSTOM_SENTINEL}>Outro (personalizado)</option>
        </select>
        {isCustom && (
          <input
            type="text"
            value={customLabel}
            onChange={(e) => setCustomLabel(e.target.value)}
            placeholder="Ex: Contrato do Projeto, Proposta Comercial…"
            style={{ ...inputStyle, marginTop: 8 }}
          />
        )}

        <label style={labelStyle}>
          Sprint (opcional)
          <span style={{ fontWeight: 400, color: "var(--ds-muted)", marginLeft: 6 }}>
            — vazio se for doc do projeto inteiro
          </span>
        </label>
        <input
          type="number"
          min={1}
          value={sprintNumero ?? ""}
          onChange={(e) =>
            setSprintNumero(e.target.value === "" ? null : Number(e.target.value))
          }
          style={{ ...inputStyle, width: 140 }}
          placeholder="—"
        />

        <label style={labelStyle}>PDF ou Markdown do documento</label>
        <input
          ref={fileRef}
          type="file"
          accept="application/pdf,.md"
          onChange={(e) => setFileName(e.target.files?.[0]?.name ?? null)}
          style={{ fontSize: 13 }}
        />
        {fileName && (
          <div style={{ fontSize: 12, color: "var(--ds-muted)", marginTop: 6 }}>
            Selecionado: {fileName}
          </div>
        )}
        <p style={{ fontSize: 12, color: "var(--ds-muted)", margin: "8px 0 0", lineHeight: 1.5 }}>
          PDFs escaneados sem camada de texto não são suportados aqui — use o upload livre da sprint nesse caso.
        </p>

        {error && (
          <div
            style={{
              marginTop: 14,
              padding: 10,
              background: "rgb(var(--ds-red-rgb) / 0.10)",
              color: "var(--ds-red)",
              borderRadius: 8,
              fontSize: 13,
            }}
          >
            {error}
          </div>
        )}

        <div style={{ display: "flex", gap: 10, justifyContent: "flex-end", marginTop: 22 }}>
          <button type="button" style={ghostBtn} onClick={onClose} disabled={submitting}>
            Cancelar
          </button>
          <button
            type="button"
            style={{ ...primaryBtn, opacity: submitting ? 0.6 : 1 }}
            onClick={submit}
            disabled={submitting}
          >
            {submitting ? "Salvando…" : "Salvar documento"}
          </button>
        </div>
      </div>
    </div>
  );
}
