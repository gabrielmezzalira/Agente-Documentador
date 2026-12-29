"use client";
// Edição na visão de Produto (parte c): quem pode editar, como salvar e recarregar.
// Esconder o botão não é segurança: o servidor confere a gestão em toda gravação.
import { createContext, useContext, useState, type CSSProperties, type ReactNode } from "react";
import { APreencher } from "./ui";

export interface Edicao {
  /** Gestão do projeto e o servidor já tem as rotas de Produto. */
  pode: boolean;
  /** O servidor já tem as rotas de Produto (marcar o checklist vale para todos do projeto). */
  ativo: boolean;
  projectId: string;
  /** Roda a gravação, recarrega a visão e devolve false se deu erro (o erro aparece no topo). */
  executar: (fn: () => Promise<unknown>) => Promise<boolean>;
}

export const EdicaoContexto = createContext<Edicao>({ pode: false, ativo: false, projectId: "", executar: async () => false });
export const useEdicao = () => useContext(EdicaoContexto);

export const botaoLink: CSSProperties = {
  background: "none", border: 0, padding: 0, color: "var(--ds-green)", cursor: "pointer", fontFamily: "inherit", fontSize: 12.5,
};

export const botao: CSSProperties = {
  height: 28, padding: "0 11px", borderRadius: 8, border: "1px solid var(--ds-border)", background: "transparent",
  color: "var(--ds-text-2)", cursor: "pointer", fontFamily: "inherit", fontSize: 12.5, whiteSpace: "nowrap",
};

export const botaoPrimario: CSSProperties = {
  ...botao, background: "var(--ds-green)", color: "var(--ds-on-green)", border: "1px solid var(--ds-green)", fontWeight: 600,
};

export const entrada: CSSProperties = {
  height: 30, borderRadius: 8, border: "1px solid var(--ds-border-strong)", background: "var(--ds-surface-2)",
  color: "var(--ds-text)", fontFamily: "inherit", fontSize: 13, padding: "0 8px", minWidth: 0,
};

type Tipo = "texto" | "data" | "hora" | "numero" | "textarea" | "link";

/** Mostra o valor (ou "[a preencher]") e, para a gestão, um "editar" que vira campo + Salvar/Cancelar. */
export function CampoEditavel({ valor, mostrar, tipo = "texto", rotulo, onSalvar, vazio, acaoVazio = "editar", largura = 220 }: {
  valor: string | number | null | undefined;
  mostrar?: ReactNode;
  tipo?: Tipo;
  rotulo: string;
  onSalvar: (v: string | null) => Promise<unknown>;
  vazio?: ReactNode;
  /** Texto do botão enquanto não há valor. */
  acaoVazio?: string;
  largura?: number;
}) {
  const { pode, executar } = useEdicao();
  const [editando, setEditando] = useState(false);
  const [rascunho, setRascunho] = useState("");
  const [salvando, setSalvando] = useState(false);
  const temValor = valor !== null && valor !== undefined && valor !== "";

  if (!editando) {
    return (
      <span style={{ display: "inline-flex", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
        {temValor ? (mostrar ?? String(valor)) : (vazio ?? <APreencher />)}
        {pode && (
          <button type="button" style={botaoLink} aria-label={`Editar ${rotulo}`}
            onClick={() => { setRascunho(temValor ? String(valor) : ""); setEditando(true); }}>
            {temValor ? "editar" : acaoVazio}
          </button>
        )}
      </span>
    );
  }

  const salvar = async () => {
    setSalvando(true);
    const ok = await executar(() => onSalvar(rascunho.trim() === "" ? null : rascunho.trim()));
    setSalvando(false);
    if (ok) setEditando(false);
  };
  const props = {
    "aria-label": rotulo, value: rascunho, autoFocus: true,
    onChange: (e: { target: { value: string } }) => setRascunho(e.target.value),
  };
  return (
    <span style={{ display: "inline-flex", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
      {tipo === "textarea"
        ? <textarea {...props} rows={3} style={{ ...entrada, height: "auto", padding: 8, width: Math.max(largura, 320) }} />
        : <input {...props}
            type={tipo === "data" ? "date" : tipo === "hora" ? "time" : tipo === "numero" ? "number" : tipo === "link" ? "url" : "text"}
            placeholder={tipo === "link" ? "https://" : undefined}
            onKeyDown={(e) => { if (e.key === "Enter") void salvar(); if (e.key === "Escape") setEditando(false); }}
            style={{ ...entrada, width: tipo === "data" || tipo === "hora" ? 150 : tipo === "numero" ? 80 : largura }} />}
      <button type="button" style={botaoPrimario} disabled={salvando} onClick={() => void salvar()}>{salvando ? "Salvando…" : "Salvar"}</button>
      <button type="button" style={botao} onClick={() => setEditando(false)}>Cancelar</button>
    </span>
  );
}

/** Formulário curto de "adicionar" que abre por um botão. */
export function Adicionar({ rotulo, children, estilo }: {
  rotulo: string; children: (fechar: () => void) => ReactNode; estilo?: CSSProperties;
}) {
  const { pode } = useEdicao();
  const [aberto, setAberto] = useState(false);
  if (!pode) return null;
  if (!aberto) return <button type="button" style={estilo ?? botaoLink} onClick={() => setAberto(true)}>+ {rotulo}</button>;
  return <div style={{ display: "flex", flexWrap: "wrap", gap: 6, alignItems: "center", marginTop: 6 }}>{children(() => setAberto(false))}</div>;
}
