"use client";
// Peças da agenda semanal, usadas pela agenda de Produto e pela aba Agenda de Tech e PTA.
import { useState } from "react";
import type { ProdutoItemAgenda, ProdutoSemanaAgenda } from "../../lib/api";
import { botao, botaoPrimario, entrada } from "./edicao";
import { dm } from "./ui";

const TIPOS: Record<string, [string, string]> = {
  cliente: ["Reunião com o cliente", "var(--ds-blue)"],
  interna: ["Interna", "var(--ds-muted)"],
  entrega: ["Entrega", "var(--ds-red)"],
  prazo: ["Prazo e marco", "var(--ds-amber)"],
  marco: ["Prazo e marco", "var(--ds-amber)"],
  task: ["Task: prazo ou conclusão", "var(--ds-dim)"],
};
const DIAS_NOME: Record<string, string> = {
  seg: "Segunda", ter: "Terça", qua: "Quarta", qui: "Quinta", sex: "Sexta", "sáb": "Sábado", dom: "Domingo",
};

const TIPOS_EVENTO = [["cliente", "Reunião com o cliente"], ["interna", "Interna"], ["entrega", "Entrega"], ["prazo", "Prazo"], ["marco", "Marco"]] as const;

/** Formulário de evento manual (criar ou editar). */
export function FormEvento({ inicial, onSalvar, onCancelar }: {
  inicial: { data: string; hora: string; tipo: string; titulo: string; detalhe: string };
  onSalvar: (v: Record<string, unknown>) => Promise<void>; onCancelar: () => void;
}) {
  const [v, setV] = useState(inicial);
  const set = (k: keyof typeof v) => (e: { target: { value: string } }) => setV({ ...v, [k]: e.target.value });
  return (
    <div style={{ display: "flex", flexWrap: "wrap", gap: 6, alignItems: "center" }}>
      <input type="date" aria-label="Data" value={v.data} onChange={set("data")} style={{ ...entrada, width: 150 }} />
      <input type="time" aria-label="Hora" value={v.hora} onChange={set("hora")} style={{ ...entrada, width: 110 }} />
      <select aria-label="Tipo" value={v.tipo} onChange={set("tipo")} style={entrada}>
        {TIPOS_EVENTO.map(([k, n]) => <option key={k} value={k}>{n}</option>)}
      </select>
      <input aria-label="Título" placeholder="Título" value={v.titulo} onChange={set("titulo")} style={{ ...entrada, width: 240 }} />
      <input aria-label="Detalhe" placeholder="Com quem, pauta… (opcional)" value={v.detalhe} onChange={set("detalhe")} style={{ ...entrada, width: 220 }} />
      <button type="button" style={botaoPrimario} disabled={!v.data || !v.titulo.trim()}
        onClick={() => void onSalvar({ data: v.data, hora: v.hora || null, tipo: v.tipo, titulo: v.titulo.trim(), detalhe: v.detalhe.trim() || null })}>
        Salvar
      </button>
      <button type="button" style={botao} onClick={onCancelar}>Cancelar</button>
    </div>
  );
}

/** Os dias da semana em colunas. Com `onEditar`, os eventos cadastrados à mão abrem para edição. */
export function GradeSemana({ dias, hoje, onEditar }: {
  dias: ProdutoSemanaAgenda["dias"]; hoje: string; onEditar?: (item: ProdutoItemAgenda) => void;
}) {
  return (
    <div style={{ display: "grid", gridTemplateColumns: `repeat(${dias.length}, minmax(${dias.length > 5 ? 120 : 150}px, 1fr))`, gap: 8, overflowX: "auto" }}>
      {dias.map((d) => (
        <div key={d.data} style={{
          minHeight: 150, borderRadius: 10, padding: 10, border: `1px solid ${d.data === hoje ? "var(--ds-green-line)" : "var(--ds-border)"}`,
          background: d.recesso ? "repeating-linear-gradient(135deg, rgb(var(--ds-fg-rgb) / 0.04) 0 10px, transparent 10px 20px)" : "var(--ds-surface-2)",
        }}>
          <div style={{ display: "flex", justifyContent: "space-between", fontSize: 12, color: "var(--ds-muted)", marginBottom: 8 }}>
            <b style={{ color: "var(--ds-text-2)", fontWeight: 600 }}>{DIAS_NOME[d.dia] ?? d.dia}</b>
            <span>{dm(d.data)}</span>
          </div>
          {d.recesso && <div style={{ fontSize: 11.5, color: "var(--ds-muted)", marginBottom: 6 }}>Recesso</div>}
          <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
            {d.itens.map((it, k) => {
              const editar = onEditar && it.evento_id ? () => onEditar(it) : undefined;
              return (
                <div key={it.evento_id ?? k}
                  role={editar ? "button" : undefined} tabIndex={editar ? 0 : undefined} onClick={editar}
                  onKeyDown={editar && ((e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); editar(); } })}
                  style={{ borderLeft: `3px solid ${TIPOS[it.tipo]?.[1] ?? "var(--ds-dim)"}`, padding: "4px 8px", borderRadius: 6, background: "rgb(var(--ds-fg-rgb) / 0.03)", cursor: editar ? "pointer" : "default", overflowWrap: "anywhere" }}>
                  {it.hora && <div style={{ fontSize: 10.5, color: TIPOS[it.tipo]?.[1] ?? "var(--ds-muted)", fontWeight: 600 }}>{it.hora}</div>}
                  <div style={{ fontSize: 12.5, color: "var(--ds-text)", lineHeight: 1.3 }}>{it.titulo}</div>
                  {it.detalhe && <div style={{ fontSize: 11, color: "var(--ds-muted)" }}>{it.detalhe}</div>}
                </div>
              );
            })}
            {!d.itens.length && !d.recesso && <span style={{ fontSize: 11.5, color: "var(--ds-dim)" }}>Livre</span>}
          </div>
        </div>
      ))}
    </div>
  );
}

/** Cores dos tipos. As tasks só entram na agenda de Produto. */
export function LegendaAgenda({ comTasks = true }: { comTasks?: boolean }) {
  return (
    <div style={{ display: "flex", gap: 14, flexWrap: "wrap", marginTop: 12, fontSize: 11.5, color: "var(--ds-muted)" }}>
      {["cliente", "interna", "entrega", "prazo", ...(comTasks ? ["task"] : [])].map((k) => (
        <span key={k} style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
          <span style={{ width: 8, height: 8, borderRadius: 2, background: TIPOS[k][1] }} />{TIPOS[k][0]}
        </span>
      ))}
    </div>
  );
}
