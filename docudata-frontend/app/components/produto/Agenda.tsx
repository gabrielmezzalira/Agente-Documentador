"use client";
// Agenda de Produto, semana a semana pelas semanas do contrato (regras 5, 14 e 15).
// Só cadastro manual nesta versão; o resto (fim de sprint, checkpoint, tasks) sai sozinho.
import { useState } from "react";
import type { ProdutoVisao } from "../../lib/api";
import { APreencher, caixa, dm, rotuloSecao } from "./ui";

const TIPOS: Record<string, [string, string]> = {
  cliente: ["Reunião com o cliente", "var(--ds-blue)"],
  interna: ["Interna", "var(--ds-muted)"],
  entrega: ["Entrega", "var(--ds-red)"],
  prazo: ["Prazo e marco", "var(--ds-amber)"],
  marco: ["Prazo e marco", "var(--ds-amber)"],
  task: ["Task: prazo ou conclusão", "var(--ds-dim)"],
};
const LEGENDA = ["cliente", "interna", "entrega", "prazo", "task"];
const DIAS_NOME = ["Segunda", "Terça", "Quarta", "Quinta", "Sexta"];

export default function Agenda({ visao }: { visao: ProdutoVisao }) {
  const semanas = visao.agenda;
  let hoje = 0;
  semanas.forEach((w, i) => { if (w.segunda <= visao.hoje) hoje = i; });
  const [idx, setIdx] = useState(hoje);
  const [abertos, setAbertos] = useState(false);
  const w = semanas[Math.max(0, Math.min(semanas.length - 1, idx))];

  const botao = { height: 30, padding: "0 12px", borderRadius: 8, border: "1px solid var(--ds-border)", background: "transparent", color: "var(--ds-text-2)", cursor: "pointer", fontFamily: "inherit", fontSize: 12.5 } as const;

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
      {!w ? (
        <section style={caixa}>
          <p style={{ margin: 0, fontSize: 13, color: "var(--ds-text-2)" }}>
            A Agenda é montada pelas semanas do contrato. Início e fim do contrato <APreencher />
          </p>
        </section>
      ) : (
        <section style={caixa} aria-label="Semana">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap", marginBottom: 14 }}>
            <div>
              <div style={{ fontSize: 17, fontWeight: 650, color: "var(--ds-white)" }}>{w.rotulo}</div>
              <div style={{ fontSize: 12.5, color: "var(--ds-muted)", marginTop: 2 }}>{w.sprint}</div>
            </div>
            <div style={{ display: "flex", gap: 6 }}>
              <button type="button" style={botao} onClick={() => setIdx((i) => Math.max(0, i - 1))} disabled={idx <= 0}>← Anterior</button>
              <button type="button" style={botao} onClick={() => setIdx(hoje)}>Hoje</button>
              <button type="button" style={botao} onClick={() => setIdx((i) => Math.min(semanas.length - 1, i + 1))} disabled={idx >= semanas.length - 1}>Próxima →</button>
            </div>
          </div>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(5, minmax(150px, 1fr))", gap: 8, overflowX: "auto" }}>
            {w.dias.map((d, i) => (
              <div key={d.data} style={{
                minHeight: 150, borderRadius: 10, padding: 10, border: `1px solid ${d.data === visao.hoje ? "var(--ds-green-line)" : "var(--ds-border)"}`,
                background: d.recesso ? "repeating-linear-gradient(135deg, rgb(var(--ds-fg-rgb) / 0.04) 0 10px, transparent 10px 20px)" : "var(--ds-surface-2)",
              }}>
                <div style={{ display: "flex", justifyContent: "space-between", fontSize: 12, color: "var(--ds-muted)", marginBottom: 8 }}>
                  <b style={{ color: "var(--ds-text-2)", fontWeight: 600 }}>{DIAS_NOME[i]}</b>
                  <span>{dm(d.data)}</span>
                </div>
                {d.recesso && <div style={{ fontSize: 11.5, color: "var(--ds-muted)", marginBottom: 6 }}>Recesso</div>}
                <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                  {d.itens.map((it, k) => (
                    <div key={k} style={{ borderLeft: `3px solid ${TIPOS[it.tipo]?.[1] ?? "var(--ds-dim)"}`, padding: "4px 8px", borderRadius: 6, background: "rgb(var(--ds-fg-rgb) / 0.03)" }}>
                      {it.hora && <div style={{ fontSize: 10.5, color: TIPOS[it.tipo]?.[1] ?? "var(--ds-muted)", fontWeight: 600 }}>{it.hora}</div>}
                      <div style={{ fontSize: 12.5, color: "var(--ds-text)", lineHeight: 1.3 }}>{it.titulo}</div>
                      {it.detalhe && <div style={{ fontSize: 11, color: "var(--ds-muted)" }}>{it.detalhe}</div>}
                    </div>
                  ))}
                  {!d.itens.length && !d.recesso && <span style={{ fontSize: 11.5, color: "var(--ds-dim)" }}>Livre</span>}
                </div>
              </div>
            ))}
          </div>
          <div style={{ display: "flex", gap: 14, flexWrap: "wrap", marginTop: 12, fontSize: 11.5, color: "var(--ds-muted)" }}>
            {LEGENDA.map((k) => (
              <span key={k} style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
                <span style={{ width: 8, height: 8, borderRadius: 2, background: TIPOS[k][1] }} />{TIPOS[k][0]}
              </span>
            ))}
          </div>
        </section>
      )}

      <section style={caixa} aria-label="Combinados com o cliente">
        <button type="button" aria-expanded={abertos} onClick={() => setAbertos((v) => !v)}
          style={{ ...rotuloSecao, margin: 0, background: "none", border: 0, padding: 0, cursor: "pointer", fontFamily: "inherit" }}>
          Combinados com o cliente · {abertos ? "ocultar" : `ver ${visao.combinados.length + 2}`} {abertos ? "▴" : "▾"}
        </button>
        {abertos && (
          <dl style={{ margin: "12px 0 0", display: "grid", gridTemplateColumns: "max-content 1fr", gap: "8px 16px", fontSize: 13 }}>
            <dt style={{ color: "var(--ds-muted)" }}>Checkpoint</dt>
            <dd style={{ margin: 0, color: "var(--ds-text-2)" }}>
              {visao.projeto.checkpoint
                ? `${DIAS_NOME[visao.projeto.checkpoint.dia - 1]}${visao.projeto.checkpoint.hora ? `, ${visao.projeto.checkpoint.hora}` : ""}${visao.projeto.checkpoint.com_quem ? `, com ${visao.projeto.checkpoint.com_quem}` : ""}`
                : <APreencher />}
            </dd>
            <dt style={{ color: "var(--ds-muted)" }}>Recesso</dt>
            <dd style={{ margin: 0, color: "var(--ds-text-2)" }}>
              {visao.projeto.recesso_inicio && visao.projeto.recesso_fim ? `${dm(visao.projeto.recesso_inicio)} a ${dm(visao.projeto.recesso_fim)}` : <APreencher />}
            </dd>
            {visao.combinados.map((c) => (
              <div key={c.id} style={{ display: "contents" }}>
                <dt style={{ color: "var(--ds-muted)" }}>{c.titulo}</dt>
                <dd style={{ margin: 0, color: "var(--ds-text-2)" }}>{c.texto || <APreencher />}</dd>
              </div>
            ))}
          </dl>
        )}
      </section>
    </div>
  );
}
