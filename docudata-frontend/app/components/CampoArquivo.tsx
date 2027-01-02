"use client";

import { useState } from "react";
import { ds } from "../lib/ds";
import { ARQUIVO_MAX_MB, ARQUIVO_TIPOS, erroDoArquivo, tamanhoArquivo } from "../lib/contrato";

/** Área de arrastar e soltar um documento (PDF, DOCX, TXT ou MD). Formato e tamanho são avisados antes do envio. */
export default function CampoArquivo({ id, rotulo, arquivo, onArquivo, onErro, compacto = false, disabled = false }: {
  id?: string;
  rotulo: string;
  arquivo: File | null;
  onArquivo: (f: File) => void;
  onErro: (mensagem: string) => void;
  compacto?: boolean;
  disabled?: boolean;
}) {
  const [dragging, setDragging] = useState(false);

  function escolher(f: File | undefined) {
    if (!f || disabled) return;
    const erro = erroDoArquivo(f);
    onErro(erro ?? "");
    if (!erro) onArquivo(f);
  }

  return (
    <label
      onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
      onDragLeave={() => setDragging(false)}
      onDrop={(e) => { e.preventDefault(); setDragging(false); escolher(e.dataTransfer.files?.[0]); }}
      style={{
        display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", gap: 6, textAlign: "center",
        border: `1.5px dashed ${dragging || arquivo ? ds.greenLine : ds.borderStrong}`,
        borderRadius: 12, padding: compacto ? "20px 16px" : "40px 24px", cursor: disabled ? "default" : "pointer",
        background: dragging || arquivo ? ds.greenSoft : ds.inner,
        transition: "background 0.15s, border-color 0.15s",
      }}
    >
      <input
        id={id}
        type="file"
        aria-label={rotulo}
        accept={ARQUIVO_TIPOS}
        disabled={disabled}
        style={{ position: "absolute", width: 1, height: 1, opacity: 0, overflow: "hidden" }}
        onChange={(e) => { escolher(e.target.files?.[0]); e.target.value = ""; }}
      />
      {dragging ? (
        <span style={{ fontSize: 14, fontWeight: 600, color: ds.green }}>Solte aqui</span>
      ) : arquivo ? (
        <>
          <span style={{ fontSize: 14, fontWeight: 600, color: ds.green, overflowWrap: "anywhere" }}>✓ {arquivo.name}</span>
          <span style={{ fontFamily: ds.fontMono, fontSize: 12, color: ds.muted }}>{tamanhoArquivo(arquivo.size)} · clique ou arraste para trocar</span>
        </>
      ) : (
        <>
          <span style={{ fontSize: 14, fontWeight: 600, color: ds.text2 }}>Arraste o arquivo aqui</span>
          <span style={{ fontSize: 12.5, color: ds.muted }}>ou clique para selecionar · PDF, DOCX, TXT ou MD, até {ARQUIVO_MAX_MB} MB</span>
        </>
      )}
    </label>
  );
}
