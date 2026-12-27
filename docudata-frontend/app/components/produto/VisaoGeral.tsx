"use client";
// Visão geral de Produto: sem Kanban de Sprint. Próxima entrega, progresso dos
// entregáveis, linha do tempo, "Precisa de atenção" e o que vem pela frente.
import { useState } from "react";
import { produtoApi, type ProdutoVisao, type TaskKanbanResponse } from "../../lib/api";
import { Adicionar, botao, botaoLink, botaoPrimario, entrada, useEdicao } from "./edicao";
import type { AbaProduto } from "./perfil";
import { useAuth } from "../AuthGuard";
import { APreencher, Etiqueta, caixa, dm, dsem, nSemanas, rotuloSecao, type TomEtiqueta } from "./ui";

const TAG: Record<string, [string, TomEtiqueta]> = {
  late: ["Atrasada", "late"], trav: ["Travada", "trav"], sem: ["Sem dono", "sem"],
  cli: ["Cliente", "cli"], ent: ["Entrega", "ent"], risco: ["Risco", "risco"],
};

const COR_EVENTO: Record<string, string> = {
  cliente: "var(--ds-blue)", interna: "var(--ds-muted)", entrega: "var(--ds-red)",
  prazo: "var(--ds-amber)", marco: "var(--ds-amber)", task: "var(--ds-dim)",
};

export default function VisaoGeral({ visao, onAba }: { visao: ProdutoVisao; tasks: TaskKanbanResponse[]; onAba: (a: AbaProduto) => void }) {
  const { pode, executar } = useEdicao();
  const semAgenda = useAuth()?.cargo === "operacoes"; // Operações não abre a agenda do projeto
  const atual = visao.sprints.find((s) => s.status === "atual") ?? null;
  const pe = visao.proxima_entrega;
  const todos = visao.sprints.flatMap((s) => s.entregaveis);
  const prontosAtual = atual ? atual.entregaveis.filter((e) => e.status === "ok").length : 0;
  const totalAtual = atual ? atual.entregaveis.length : 0;
  const pct = totalAtual ? Math.round((prontosAtual * 100) / totalAtual) : 0;

  const atencao = [
    ...visao.atencao_auto.map((a) => ({
      tag: a.tipo,
      t: a.tipo === "late" ? `${a.quantidade} ${a.quantidade > 1 ? "tasks passaram do prazo" : "task passou do prazo"}`
        : a.tipo === "trav" ? `${a.quantidade} ${a.quantidade > 1 ? "tasks travadas" : "task travada"}`
        : `${a.quantidade} ${a.quantidade > 1 ? "tasks sem responsável" : "task sem responsável"}`,
      s: a.detalhe,
    })),
    ...visao.atencao.map((a) => ({ tag: a.tipo, t: a.titulo, s: a.detalhe ?? "", id: a.id })),
  ];

  const proximos = visao.agenda
    .flatMap((w) => w.dias.flatMap((d) => d.itens.filter((i) => i.tipo !== "task").map((i) => ({ ...i, data: d.data }))))
    .filter((i) => i.data >= visao.hoje)
    .slice(0, 4);

  const fases: { n: string; d: string | null; st: "now" | "done" | "pause" | "" }[] = [];
  for (const s of visao.sprints) {
    fases.push({
      n: `Sprint ${s.numero}`,
      d: s.inicio && s.fim ? `${dm(s.inicio)}–${dm(s.fim)}` : null,
      st: s.status === "atual" ? "now" : s.status === "fechada" ? "done" : "",
    });
  }
  if (visao.projeto.recesso_inicio && visao.projeto.recesso_fim) {
    const ini = visao.projeto.recesso_inicio;
    const pos = visao.sprints.findIndex((s) => !s.fim || s.fim > ini);
    fases.splice(pos < 0 ? fases.length : pos, 0, { n: "Recesso", d: `${dm(ini)}–${dm(visao.projeto.recesso_fim)}`, st: "pause" });
  }
  fases.push({ n: "Fim", d: visao.projeto.contrato_fim ? dsem(visao.projeto.contrato_fim) : null, st: "" });

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(240px, 1fr))", gap: 16 }}>
        <section style={caixa} aria-label="Próxima entrega">
          <p style={rotuloSecao}>Próxima entrega</p>
          {pe && pe.dias !== null && pe.fim ? (
            <>
              <div style={{ display: "flex", alignItems: "baseline", gap: 8 }}>
                <span style={{ fontSize: 40, fontWeight: 700, letterSpacing: "-0.03em", color: pe.dias >= 0 ? "var(--ds-green)" : "var(--ds-red)" }}>
                  {Math.abs(pe.dias)}
                </span>
                <span style={{ color: "var(--ds-text-2)", fontSize: 14 }}>
                  {pe.dias >= 0 ? "dias para a entrega da" : `${Math.abs(pe.dias) === 1 ? "dia" : "dias"} depois do fim da`} Sprint {pe.sprint_numero}
                </span>
              </div>
              <p style={{ margin: "6px 0 0", fontSize: 12.5, color: "var(--ds-muted)" }}>
                {pe.dias >= 0 ? `Fim da sprint: ${dsem(pe.fim)}.` : `O fim era ${dsem(pe.fim)} e a sprint segue aberta.`}
                {visao.projeto.contrato_fim && ` Fim do contrato: ${dsem(visao.projeto.contrato_fim)}.`}
              </p>
            </>
          ) : (
            <p style={{ margin: 0, fontSize: 13, color: "var(--ds-text-2)" }}>
              {pe ? `Sprint ${pe.sprint_numero} ainda não tem semanas. ` : "Nenhuma sprint em aberto. "}
              <APreencher>início e fim [a preencher]</APreencher>
            </p>
          )}
        </section>

        <section style={caixa} aria-label="Entregáveis">
          <p style={rotuloSecao}>Entregáveis {atual ? `da Sprint ${atual.numero}` : ""}</p>
          <div style={{ fontSize: 26, fontWeight: 700, color: "var(--ds-text)" }}>{prontosAtual} de {totalAtual}</div>
          <div style={{ height: 6, borderRadius: 99, background: "rgb(var(--ds-fg-rgb) / 0.08)", margin: "10px 0 8px", overflow: "hidden" }}>
            <div style={{ width: `${pct}%`, height: "100%", background: "var(--ds-green)" }} />
          </div>
          <p style={{ margin: 0, fontSize: 12.5, color: "var(--ds-muted)" }}>
            entregáveis da sprint prontos · {todos.filter((e) => e.status === "ok").length} de {todos.length} no projeto
          </p>
        </section>

        <section style={caixa} aria-label="Onde estamos">
          <p style={rotuloSecao}>Onde estamos</p>
          {atual ? (
            <>
              <div style={{ fontSize: 15, fontWeight: 600, color: "var(--ds-text)" }}>
                Sprint {atual.numero}{atual.nome ? ` · ${atual.nome}` : ""}
              </div>
              <p style={{ margin: "6px 0 0", fontSize: 12.5, color: "var(--ds-muted)" }}>
                {atual.inicio && atual.fim ? `${dsem(atual.inicio)} a ${dsem(atual.fim)} · ${nSemanas(atual.semanas.length)}` : <APreencher>início e fim [a preencher]</APreencher>}
              </p>
              <button type="button" onClick={() => onAba("p_sprints")} style={{ marginTop: 10, background: "none", border: 0, padding: 0, color: "var(--ds-green)", cursor: "pointer", fontSize: 12.5, fontFamily: "inherit" }}>
                Ver a sprint →
              </button>
            </>
          ) : <APreencher />}
        </section>
      </div>

      <section style={caixa} aria-label="Linha do tempo">
        <p style={rotuloSecao}>Linha do tempo</p>
        <div style={{ display: "grid", gridTemplateColumns: `repeat(${fases.length}, minmax(80px, 1fr))`, gap: 6, overflowX: "auto" }}>
          {fases.map((f, i) => (
            <div key={i} style={{ minWidth: 80 }}>
              <div style={{
                height: 8, borderRadius: 99, marginBottom: 8,
                background: f.st === "now" ? "var(--ds-green)" : f.st === "done" ? "var(--ds-green-line)"
                  : f.st === "pause" ? "repeating-linear-gradient(45deg, rgb(var(--ds-fg-rgb) / 0.16) 0 4px, transparent 4px 8px)"
                  : "rgb(var(--ds-fg-rgb) / 0.08)",
              }} />
              <div style={{ fontSize: 12.5, fontWeight: 600, color: f.st === "now" ? "var(--ds-text)" : "var(--ds-text-2)" }}>{f.n}</div>
              <div style={{ fontSize: 11.5, color: "var(--ds-muted)" }}>{f.d ?? <APreencher />}</div>
            </div>
          ))}
        </div>
      </section>

      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(min(320px, 100%), 1fr))", gap: 16 }}>
        <section style={caixa} aria-label="Precisa de atenção">
          <p style={rotuloSecao}>Precisa de atenção · {atencao.length} {atencao.length === 1 ? "item" : "itens"}</p>
          {atencao.length === 0 && <p style={{ margin: 0, fontSize: 13, color: "var(--ds-muted)" }}>Nada pedindo atenção agora.</p>}
          <ul style={{ listStyle: "none", margin: 0, padding: 0 }}>
            {atencao.map((a, i) => (
              <li key={i} style={{ display: "flex", gap: 10, alignItems: "flex-start", padding: "10px 0", borderTop: i ? "1px solid var(--ds-border)" : "none" }}>
                <Etiqueta tom={TAG[a.tag][1]}>{TAG[a.tag][0]}</Etiqueta>
                <div style={{ flex: 1 }}>
                  <div style={{ fontSize: 13.5, color: "var(--ds-text)" }}>{a.t}</div>
                  {a.s && <div style={{ fontSize: 12, color: "var(--ds-muted)", marginTop: 2 }}>{a.s}</div>}
                </div>
                {pode && "id" in a && a.id && (
                  <button type="button" style={{ ...botaoLink, color: "var(--ds-muted)" }}
                    onClick={() => void executar(() => produtoApi.editar("atencao", a.id as string, { resolvido: true }))}>resolvido</button>
                )}
              </li>
            ))}
          </ul>
          <NovoAtencao />
        </section>

        <section style={caixa} aria-label="Próximos">
          <p style={rotuloSecao}>Próximos</p>
          {proximos.length === 0 && (
            <p style={{ margin: 0, fontSize: 13, color: "var(--ds-muted)" }}>
              {visao.agenda.length ? "Nada marcado nas próximas semanas." : <>Agenda <APreencher /></>}
            </p>
          )}
          <ul style={{ listStyle: "none", margin: 0, padding: 0 }}>
            {proximos.map((p, i) => (
              <li key={i} style={{ display: "flex", gap: 12, padding: "9px 0", borderTop: i ? "1px solid var(--ds-border)" : "none" }}>
                <div style={{ width: 44, textAlign: "center" }}>
                  <div style={{ fontSize: 18, fontWeight: 700, color: COR_EVENTO[p.tipo] }}>{p.data.slice(8, 10)}</div>
                  <div style={{ fontSize: 11, color: "var(--ds-muted)" }}>{dsem(p.data).split(" ")[0]}</div>
                </div>
                <div>
                  <div style={{ fontSize: 13.5, color: "var(--ds-text)" }}>{p.titulo}</div>
                  <div style={{ fontSize: 12, color: "var(--ds-muted)" }}>{[p.hora, p.detalhe].filter(Boolean).join(" · ")}</div>
                </div>
              </li>
            ))}
          </ul>
          {!semAgenda && (
            <button type="button" onClick={() => onAba("p_agenda")} style={{ marginTop: 6, background: "none", border: 0, padding: 0, color: "var(--ds-green)", cursor: "pointer", fontSize: 12.5, fontFamily: "inherit" }}>
              Abrir a agenda →
            </button>
          )}
        </section>
      </div>
    </div>
  );
}

function NovoAtencao() {
  const { projectId, executar } = useEdicao();
  const [tipo, setTipo] = useState<"cli" | "ent" | "risco">("cli");
  const [titulo, setTitulo] = useState("");
  const [detalhe, setDetalhe] = useState("");
  return (
    <Adicionar rotulo="Item de atenção">
      {(fechar) => (
        <>
          <select aria-label="Tipo" value={tipo} onChange={(e) => setTipo(e.target.value as typeof tipo)} style={entrada}>
            <option value="cli">Cliente</option><option value="ent">Entrega</option><option value="risco">Risco</option>
          </select>
          <input aria-label="O que precisa de atenção" placeholder="O que precisa de atenção" value={titulo} onChange={(e) => setTitulo(e.target.value)} style={{ ...entrada, width: 240 }} />
          <input aria-label="Detalhe" placeholder="Detalhe (opcional)" value={detalhe} onChange={(e) => setDetalhe(e.target.value)} style={{ ...entrada, width: 200 }} />
          <button type="button" style={botaoPrimario} disabled={!titulo.trim()} onClick={async () => {
            if (await executar(() => produtoApi.criar("atencao", projectId, { tipo, titulo: titulo.trim(), detalhe: detalhe.trim() || null }))) { setTitulo(""); setDetalhe(""); fechar(); }
          }}>Salvar</button>
          <button type="button" style={botao} onClick={fechar}>Cancelar</button>
        </>
      )}
    </Adicionar>
  );
}
