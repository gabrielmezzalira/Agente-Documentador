"use client";

import { useState, type FormEvent } from "react";
import { editarClienteCs } from "../../../lib/api";
import { ds } from "../../../lib/ds";

/** "Cliente X · Editar": corrige o nome do cliente, que é o nome da conta na Carteira. */
export default function EditarCliente({ projectId, cliente, podeEditar, onSalvo }: {
  projectId: string; cliente: string; podeEditar: boolean; onSalvo: (novo: string) => void;
}) {
  const [editando, setEditando] = useState(false);
  const [valor, setValor] = useState(cliente);
  const [salvando, setSalvando] = useState(false);
  const [erro, setErro] = useState<string | null>(null);
  const botao = { padding: "4px 10px", minHeight: 32, borderRadius: 8, border: `1px solid ${ds.borderStrong}`, background: "transparent", font: "inherit", fontSize: 12.5, fontWeight: 600, color: ds.text2, cursor: "pointer" } as const;

  async function salvar(e: FormEvent) {
    e.preventDefault();
    setSalvando(true);
    setErro(null);
    try {
      const novo = await editarClienteCs(projectId, valor);
      onSalvo(novo);
      setEditando(false);
    } catch (err) {
      setErro((err as Error).message);
    } finally {
      setSalvando(false);
    }
  }

  if (!editando) {
    return (
      <span style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
        Cliente <b style={{ color: ds.white }}>{cliente}</b>
        {podeEditar && (
          <button type="button" onClick={() => { setValor(cliente); setEditando(true); }} style={botao} aria-label="Editar o nome do cliente">Editar</button>
        )}
      </span>
    );
  }

  return (
    <form onSubmit={salvar} style={{ display: "inline-flex", flexWrap: "wrap", alignItems: "center", gap: 8 }}>
      <label htmlFor={`cliente-${projectId}`}>Cliente</label>
      <input id={`cliente-${projectId}`} autoFocus required maxLength={120} value={valor} onChange={(e) => setValor(e.target.value)}
        style={{ minHeight: 32, padding: "4px 10px", borderRadius: 8, border: `1px solid ${ds.borderStrong}`, background: ds.surface, color: ds.text, font: "inherit", fontSize: 14 }} />
      <button type="submit" disabled={salvando} style={{ ...botao, border: 0, background: ds.greenFill, color: ds.onGreen }}>{salvando ? "Salvando…" : "Salvar"}</button>
      <button type="button" onClick={() => { setEditando(false); setErro(null); }} disabled={salvando} style={botao}>Cancelar</button>
      {erro && <span role="alert" style={{ fontSize: 12.5, color: ds.red }}>{erro}</span>}
    </form>
  );
}
