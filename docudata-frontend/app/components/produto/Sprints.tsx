"use client";
// Sprints de Produto: lista à esquerda, detalhe à direita (regras 1, 2 e 18).
// Semanas, entregáveis com critério de pronto, "Antes de enviar" e aceite do cliente.
import { useState } from "react";
import type { ProdutoSprint, ProdutoVisao } from "../../lib/api";
import { APreencher, Etiqueta, STATUS_ENTREGAVEL, STATUS_SPRINT, caixa, dm, dsem, nSemanas, rotuloSecao } from "./ui";

function periodo(s: ProdutoSprint) {
  return s.inicio && s.fim ? `${dm(s.inicio)}–${dm(s.fim)}` : "sem semanas";
}

function progresso(s: ProdutoSprint) {
  const d = s.entregaveis.filter((e) => e.status === "ok").length;
  return { d, t: s.entregaveis.length, p: s.entregaveis.length ? Math.round((d * 100) / s.entregaveis.length) : 0 };
}

export default function Sprints({ visao }: { visao: ProdutoVisao }) {
  const inicial = visao.sprints.find((s) => s.status === "atual")?.id ?? visao.sprints[0]?.id ?? null;
  const [sel, setSel] = useState<string | null>(inicial);
  const sb = visao.sprints.find((s) => s.id === sel) ?? null;

  if (!visao.sprints.length) return <p style={{ color: "var(--ds-muted)", fontSize: 13 }}>Este projeto ainda não tem sprints.</p>;

  return (
    <div style={{ display: "grid", gridTemplateColumns: "minmax(220px, 300px) 1fr", gap: 16, alignItems: "start" }}>
      <aside style={{ display: "flex", flexDirection: "column", gap: 8 }} aria-label="Sprints do projeto">
        <p style={{ ...rotuloSecao, margin: "2px 0 4px" }}>
          {visao.semanas.total ? `${visao.semanas.usadas} de ${visao.semanas.total} semanas usadas` : <>Semanas do contrato <APreencher /></>}
        </p>
        {visao.sprints.map((s) => {
          const on = s.id === sel, pr = progresso(s), [st, tom] = STATUS_SPRINT[s.status];
          return (
            <button
              key={s.id} type="button" onClick={() => setSel(s.id)} aria-pressed={on}
              style={{
                textAlign: "left", cursor: "pointer", fontFamily: "inherit", padding: 12, borderRadius: 12,
                background: on ? "var(--ds-surface-2)" : "transparent",
                border: `1px solid ${on ? "var(--ds-green-line)" : "var(--ds-border)"}`, color: "var(--ds-text)",
              }}
            >
              <div style={{ display: "flex", justifyContent: "space-between", gap: 8, alignItems: "center" }}>
                <b style={{ fontSize: 13.5 }}>Sprint {s.numero}</b>
                <Etiqueta tom={tom}>{st}</Etiqueta>
              </div>
              <div style={{ fontSize: 12.5, color: "var(--ds-text-2)", margin: "3px 0" }}>{s.nome ?? <APreencher>nome [a preencher]</APreencher>}</div>
              <div style={{ display: "flex", justifyContent: "space-between", fontSize: 11.5, color: "var(--ds-muted)" }}>
                <span>{periodo(s)}</span>
                <span>{pr.t ? `${pr.d}/${pr.t}` : "sem entregável"}</span>
              </div>
              <div style={{ height: 4, borderRadius: 99, background: "rgb(var(--ds-fg-rgb) / 0.08)", marginTop: 6, overflow: "hidden" }}>
                <div style={{ width: `${pr.p}%`, height: "100%", background: "var(--ds-green)" }} />
              </div>
            </button>
          );
        })}
      </aside>

      {sb && <Detalhe s={sb} visao={visao} />}
    </div>
  );
}

function Detalhe({ s, visao }: { s: ProdutoSprint; visao: ProdutoVisao }) {
  const [st, tom] = STATUS_SPRINT[s.status];
  const pr = progresso(s);
  const feitos = s.checklist.filter((c) => c.feito).length;
  const recesso = visao.projeto.recesso_inicio && visao.projeto.recesso_fim
    ? `O recesso (${dm(visao.projeto.recesso_inicio)} a ${dm(visao.projeto.recesso_fim)}) não conta como semana. ` : "";
  const prazoAceite = visao.projeto.aceite_dias_uteis != null
    ? `Combinado: ${visao.projeto.aceite_quem ? `${visao.projeto.aceite_quem} dá` : "o cliente dá"} o aceite em até ${visao.projeto.aceite_dias_uteis} dias úteis depois do envio.`
    : null;

  return (
    <section style={{ ...caixa, display: "flex", flexDirection: "column", gap: 18 }} aria-label={`Sprint ${s.numero}`}>
      <header style={{ display: "flex", justifyContent: "space-between", gap: 12, flexWrap: "wrap" }}>
        <div>
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <h2 style={{ margin: 0, fontSize: 20, color: "var(--ds-white)" }}>Sprint {s.numero}</h2>
            <Etiqueta tom={tom}>{st}</Etiqueta>
          </div>
          <div style={{ fontSize: 13.5, color: "var(--ds-text-2)", marginTop: 4 }}>{s.nome ?? <APreencher>nome [a preencher]</APreencher>}</div>
          <div style={{ fontSize: 12.5, color: "var(--ds-muted)", marginTop: 6 }}>
            {s.inicio && s.fim
              ? `Início ${dsem(s.inicio)} · Fim ${dsem(s.fim)} · ${nSemanas(s.semanas.length)}`
              : <APreencher>início e fim [a preencher]</APreencher>}
          </div>
        </div>
        <div style={{ textAlign: "right" }}>
          <div style={{ fontSize: 24, fontWeight: 700, color: "var(--ds-text)" }}>{pr.p}%</div>
          <div style={{ fontSize: 12, color: "var(--ds-muted)" }}>{pr.d} de {pr.t} entregáveis prontos</div>
        </div>
      </header>

      <div>
        <p style={rotuloSecao}>Semanas da sprint</p>
        {s.semanas.length ? (
          <ol style={{ margin: 0, paddingLeft: 18, fontSize: 13, color: "var(--ds-text-2)" }}>
            {s.semanas.map((w, i) => (
              <li key={w.segunda} style={{ padding: "2px 0" }}>
                Semana {i + 1}: {dsem(w.segunda)} a {dsem(w.sexta)}{w.tem_recesso ? " (com recesso)" : ""}
              </li>
            ))}
          </ol>
        ) : <APreencher>semanas [a preencher]</APreencher>}
        <p style={{ margin: "8px 0 0", fontSize: 12, color: "var(--ds-muted)" }}>
          {recesso}{visao.semanas.total ? (visao.semanas.livres ? `Restam ${nSemanas(visao.semanas.livres)} livres no contrato.` : "Todas as semanas do contrato já estão em sprints.") : ""}
        </p>
      </div>

      <div>
        <p style={rotuloSecao}>Entregáveis</p>
        {!s.entregaveis.length && (
          <p style={{ margin: 0, fontSize: 13, color: "var(--ds-muted)" }}>Nenhuma funcionalidade do Escopo está nesta sprint.</p>
        )}
        <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
          {s.entregaveis.map((e) => {
            const [rot, t] = STATUS_ENTREGAVEL[e.status];
            const quem = e.responsavel ?? (e.pessoas_das_tasks.length ? e.pessoas_das_tasks.join(", ") : null);
            return (
              <article key={e.id} style={{ border: "1px solid var(--ds-border)", borderRadius: 12, padding: 14, background: e.status === "ok" ? "var(--ds-green-soft)" : "transparent" }}>
                <div style={{ display: "flex", justifyContent: "space-between", gap: 10, flexWrap: "wrap", alignItems: "center" }}>
                  <div style={{ fontSize: 14, color: "var(--ds-text)" }}>
                    <b style={{ color: "var(--ds-muted)", fontWeight: 600, marginRight: 6 }}>{e.codigo}</b>{e.titulo}
                  </div>
                  <div style={{ display: "flex", gap: 6, alignItems: "center" }}>
                    {e.prioridade === "should" && <Etiqueta tom="neutro">should</Etiqueta>}
                    <Etiqueta tom={t}>{rot}</Etiqueta>
                  </div>
                </div>
                <div style={{ fontSize: 12.5, color: "var(--ds-text-2)", marginTop: 8 }}>
                  <b style={{ fontWeight: 600 }}>Pronto quando: </b>
                  {e.criterios.length ? e.criterios.join("; ") : <APreencher />}
                </div>
                <div style={{ display: "flex", gap: 14, flexWrap: "wrap", fontSize: 12, color: "var(--ds-muted)", marginTop: 8, alignItems: "center" }}>
                  <span>Responsável {quem ?? <APreencher />}</span>
                  <span>Prazo {e.prazo ? dm(e.prazo) : <APreencher />}</span>
                  <span>{e.tasks_total ? `${e.tasks_concluidas}/${e.tasks_total} tasks` : "sem tasks"}</span>
                  <span>
                    Arquivo {e.link
                      ? <a href={e.link} target="_blank" rel="noopener noreferrer" style={{ color: "var(--ds-green)" }}>abrir ↗</a>
                      : <APreencher>link [a preencher]</APreencher>}
                  </span>
                  {e.aprovada_em && <span>Aprovada em {dm(e.aprovada_em)}</span>}
                </div>
              </article>
            );
          })}
        </div>
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))", gap: 16 }}>
        <div>
          <p style={rotuloSecao}>Antes de enviar {s.checklist.length ? `· ${feitos} de ${s.checklist.length}` : ""}</p>
          {s.checklist.length ? (
            <ul style={{ listStyle: "none", margin: 0, padding: 0, display: "flex", flexDirection: "column", gap: 6 }}>
              {s.checklist.map((c) => (
                <li key={c.id} style={{ display: "flex", gap: 8, fontSize: 13, color: c.feito ? "var(--ds-muted)" : "var(--ds-text)", textDecoration: c.feito ? "line-through" : "none" }}>
                  <span aria-hidden style={{ width: 16, height: 16, borderRadius: 4, border: `1px solid ${c.feito ? "var(--ds-green)" : "var(--ds-border-strong)"}`, background: c.feito ? "var(--ds-green)" : "transparent", color: "var(--ds-on-green)", fontSize: 11, display: "inline-flex", alignItems: "center", justifyContent: "center", flexShrink: 0 }}>{c.feito ? "✓" : ""}</span>
                  <span>{c.texto}</span>
                </li>
              ))}
            </ul>
          ) : <APreencher>checklist [a preencher]</APreencher>}
        </div>
        <div>
          <p style={rotuloSecao}>Aceite do cliente</p>
          <div style={{ display: "flex", flexDirection: "column", gap: 5, fontSize: 13, color: "var(--ds-text-2)" }}>
            <span>Enviada em {s.aceite.enviada_em ? dsem(s.aceite.enviada_em) : <APreencher />}</span>
            <span>Prazo de aceite {s.aceite.prazo ? dsem(s.aceite.prazo) : <APreencher />}</span>
            <span>Aceita em {s.aceite.aceita_em ? dsem(s.aceite.aceita_em) : <APreencher />}</span>
          </div>
          <p style={{ margin: "8px 0 0", fontSize: 12, color: "var(--ds-muted)" }}>
            {prazoAceite ?? <>Combinado de aceite <APreencher /></>}
          </p>
        </div>
      </div>
    </section>
  );
}
