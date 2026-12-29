"use client";
// Sprints de Produto: lista à esquerda, detalhe à direita (regras 1, 2 e 18).
// Semanas, entregáveis com critério de pronto, "Antes de enviar" e aceite do cliente.
import { useState } from "react";
import { produtoApi, type ProdutoSprint, type ProdutoVisao } from "../../lib/api";
import { Adicionar, CampoEditavel, botao, botaoLink, botaoPrimario, entrada, useEdicao } from "./edicao";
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
    <div className="ds-duas-colunas" style={{ display: "grid", gridTemplateColumns: "minmax(220px, 300px) minmax(0, 1fr)", gap: 16, alignItems: "start" }}>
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
  const { pode, ativo, projectId, executar } = useEdicao();
  const [novoItem, setNovoItem] = useState("");
  const [confirmarFecho, setConfirmarFecho] = useState(false);
  const [st, tom] = STATUS_SPRINT[s.status];
  const nS = s.semanas.length;
  const mudarSemanas = (n: number) => void executar(() => produtoApi.sprint(s.id, { qtd_semanas: Math.max(0, n) }));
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
          <div style={{ fontSize: 13.5, color: "var(--ds-text-2)", marginTop: 4 }}>
            <CampoEditavel rotulo="nome da sprint" valor={s.nome} vazio={<APreencher>nome [a preencher]</APreencher>}
              onSalvar={(v) => produtoApi.sprint(s.id, { nome: v })} />
          </div>
          <div style={{ fontSize: 12.5, color: "var(--ds-muted)", marginTop: 6 }}>
            {s.inicio && s.fim
              ? `Início ${dsem(s.inicio)} · Fim ${dsem(s.fim)} · ${nSemanas(s.semanas.length)}`
              : <APreencher>início e fim [a preencher]</APreencher>}
          </div>
        </div>
        <div style={{ textAlign: "right" }}>
          <div style={{ fontSize: 24, fontWeight: 700, color: "var(--ds-text)" }}>{pr.p}%</div>
          <div style={{ fontSize: 12, color: "var(--ds-muted)" }}>{pr.d} de {pr.t} entregáveis prontos</div>
          {pode && (s.status === "atual" || s.status === "aberta") && (
            confirmarFecho ? (
              <div style={{ marginTop: 8, display: "flex", flexDirection: "column", alignItems: "flex-end", gap: 6, maxWidth: 300 }}>
                <span style={{ fontSize: 12, color: "var(--ds-text-2)", textAlign: "right" }}>
                  Fechar trava a pontuação desta sprint (Entrega e retrabalho, sem questionário do gerente) e inicia a próxima.
                </span>
                <span style={{ display: "inline-flex", gap: 6 }}>
                  <button type="button" style={botao} onClick={() => setConfirmarFecho(false)}>Cancelar</button>
                  <button type="button" style={botaoPrimario} onClick={async () => {
                    if (await executar(() => produtoApi.fecharSprint(s.id))) setConfirmarFecho(false);
                  }}>Confirmar fechamento</button>
                </span>
              </div>
            ) : <button type="button" style={{ ...botao, marginTop: 8 }} onClick={() => setConfirmarFecho(true)}>Fechar sprint</button>
          )}
        </div>
      </header>

      <div>
        <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
          <p style={rotuloSecao}>Semanas da sprint</p>
          {pode && (
            <span style={{ display: "inline-flex", gap: 6 }}>
              <button type="button" style={botao} disabled={nS === 0} onClick={() => mudarSemanas(nS - 1)}>− Semana</button>
              <button type="button" style={botao} disabled={visao.semanas.livres === 0 || !visao.semanas.total}
                title={!visao.semanas.total ? "Preencha início e fim do contrato em Configurações" : undefined}
                onClick={() => mudarSemanas(nS + 1)}>+ Semana</button>
            </span>
          )}
        </div>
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
                  <span>Prazo <CampoEditavel rotulo={`prazo do ${e.codigo}`} tipo="data" valor={e.prazo} mostrar={dm(e.prazo)}
                    onSalvar={(v) => produtoApi.entregavel(e.id, { prazo: v })} /></span>
                  <span>{e.tasks_total ? `${e.tasks_concluidas}/${e.tasks_total} tasks` : "sem tasks"}</span>
                  <span>
                    Arquivo <CampoEditavel rotulo={`link do arquivo do ${e.codigo}`} tipo="link" valor={e.link} largura={280}
                      mostrar={e.link ? <a href={e.link} target="_blank" rel="noopener noreferrer" style={{ color: "var(--ds-green)" }}>abrir ↗</a> : null}
                      vazio={<APreencher>link [a preencher]</APreencher>}
                      onSalvar={(v) => produtoApi.entregavel(e.id, { link_arquivo: v })} />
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
                <li key={c.id} style={{ display: "flex", gap: 8, alignItems: "center", fontSize: 13, color: c.feito ? "var(--ds-muted)" : "var(--ds-text)" }}>
                  <button type="button" role="checkbox" aria-checked={c.feito} aria-label={c.texto} disabled={!ativo}
                    onClick={() => void executar(() => produtoApi.checklist(c.id, { feito: !c.feito }))}
                    style={{ width: 16, height: 16, padding: 0, borderRadius: 4, cursor: ativo ? "pointer" : "default", border: `1px solid ${c.feito ? "var(--ds-green)" : "var(--ds-border-strong)"}`, background: c.feito ? "var(--ds-green)" : "transparent", color: "var(--ds-on-green)", fontSize: 11, display: "inline-flex", alignItems: "center", justifyContent: "center", flexShrink: 0 }}>{c.feito ? "✓" : ""}</button>
                  <span style={{ textDecoration: c.feito ? "line-through" : "none" }}>{c.texto}</span>
                  {pode && <button type="button" aria-label={`Remover ${c.texto}`} style={{ ...botaoLink, color: "var(--ds-muted)" }}
                    onClick={() => void executar(() => produtoApi.apagarChecklist(c.id))}>×</button>}
                </li>
              ))}
            </ul>
          ) : <APreencher>checklist [a preencher]</APreencher>}
          <Adicionar rotulo="Item">
            {(fechar) => (
              <>
                <input aria-label="Novo item do checklist" value={novoItem} onChange={(ev) => setNovoItem(ev.target.value)} style={{ ...entrada, width: 260 }} />
                <button type="button" style={botaoPrimario} disabled={!novoItem.trim()} onClick={async () => {
                  if (await executar(() => produtoApi.novoChecklist(s.id, novoItem.trim()))) { setNovoItem(""); fechar(); }
                }}>Salvar</button>
                <button type="button" style={botao} onClick={fechar}>Cancelar</button>
              </>
            )}
          </Adicionar>
        </div>
        <div>
          <p style={rotuloSecao}>Aceite do cliente</p>
          <div style={{ display: "flex", flexDirection: "column", gap: 5, fontSize: 13, color: "var(--ds-text-2)" }}>
            <span>Enviada em <CampoEditavel rotulo="data de envio" tipo="data" valor={s.aceite.enviada_em} mostrar={dsem(s.aceite.enviada_em)}
              onSalvar={(v) => produtoApi.sprint(s.id, { aceite_enviada_em: v })} /></span>
            <span>Prazo de aceite <CampoEditavel rotulo="prazo de aceite" tipo="data" valor={s.aceite.prazo} mostrar={dsem(s.aceite.prazo)}
              onSalvar={(v) => produtoApi.sprint(s.id, { aceite_prazo: v })} /></span>
            <span>Aceita em <CampoEditavel rotulo="data do aceite" tipo="data" valor={s.aceite.aceita_em} mostrar={dsem(s.aceite.aceita_em)}
              onSalvar={(v) => produtoApi.sprint(s.id, { aceite_aceita_em: v })} /></span>
          </div>
          <p style={{ margin: "8px 0 0", fontSize: 12, color: "var(--ds-muted)" }}>
            {prazoAceite ?? <>Combinado de aceite <APreencher /></>}
          </p>
          {pode && (
            <div style={{ display: "flex", flexDirection: "column", gap: 4, marginTop: 6, fontSize: 12, color: "var(--ds-muted)" }}>
              <span>Quem aceita <CampoEditavel rotulo="quem aceita" valor={visao.projeto.aceite_quem}
                onSalvar={(v) => produtoApi.projeto(projectId, { aceite_quem: v })} /></span>
              <span>Dias úteis para o aceite <CampoEditavel rotulo="dias úteis para o aceite" tipo="numero" valor={visao.projeto.aceite_dias_uteis}
                onSalvar={(v) => produtoApi.projeto(projectId, { aceite_dias_uteis: v === null ? null : Number(v) })} /></span>
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
