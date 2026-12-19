"use client";
// Agenda de Produto, semana a semana pelas semanas do contrato (regras 5, 14 e 15).
// Só cadastro manual nesta versão; o resto (fim de sprint, checkpoint, tasks) sai sozinho.
import { useState } from "react";
import { produtoApi, type ProdutoItemAgenda, type ProdutoVisao } from "../../lib/api";
import { Adicionar, CampoEditavel, botao, botaoLink, botaoPrimario, entrada, useEdicao } from "./edicao";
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

const TIPOS_EVENTO = [["cliente", "Reunião com o cliente"], ["interna", "Interna"], ["entrega", "Entrega"], ["prazo", "Prazo"], ["marco", "Marco"]] as const;

/** Formulário de evento manual (criar ou editar). */
function FormEvento({ inicial, onSalvar, onCancelar }: {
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

export default function Agenda({ visao }: { visao: ProdutoVisao }) {
  const { pode, projectId, executar } = useEdicao();
  const [editando, setEditando] = useState<ProdutoItemAgenda | null>(null);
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
          {editando && editando.evento_id && (() => {
            const ev = visao.eventos.find((e) => e.id === editando.evento_id);
            if (!ev) return null;
            return (
              <div style={{ marginBottom: 12, padding: 10, borderRadius: 10, border: "1px solid var(--ds-border)" }}>
                <FormEvento
                  inicial={{ data: ev.data, hora: ev.hora ?? "", tipo: ev.tipo, titulo: ev.titulo, detalhe: ev.detalhe ?? "" }}
                  onSalvar={async (v) => { if (await executar(() => produtoApi.editar("eventos", ev.id, v))) setEditando(null); }}
                  onCancelar={() => setEditando(null)} />
                <button type="button" style={{ ...botaoLink, color: "var(--ds-red)", marginTop: 6 }}
                  onClick={async () => { if (await executar(() => produtoApi.apagar("eventos", ev.id))) setEditando(null); }}>
                  Apagar evento
                </button>
              </div>
            );
          })()}
          <div style={{ marginBottom: 10 }}>
            <Adicionar rotulo="Evento">
              {(fechar) => (
                <FormEvento inicial={{ data: w.dias[0].data, hora: "", tipo: "cliente", titulo: "", detalhe: "" }}
                  onSalvar={async (v) => { if (await executar(() => produtoApi.criar("eventos", projectId, v))) fechar(); }}
                  onCancelar={fechar} />
              )}
            </Adicionar>
          </div>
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
                    <div key={k}
                      role={pode && it.evento_id ? "button" : undefined} tabIndex={pode && it.evento_id ? 0 : undefined}
                      onClick={pode && it.evento_id ? () => setEditando(it) : undefined}
                      style={{ borderLeft: `3px solid ${TIPOS[it.tipo]?.[1] ?? "var(--ds-dim)"}`, padding: "4px 8px", borderRadius: 6, background: "rgb(var(--ds-fg-rgb) / 0.03)", cursor: pode && it.evento_id ? "pointer" : "default" }}>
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
              {pode ? <Checkpoint visao={visao} /> : visao.projeto.checkpoint
                ? `${DIAS_NOME[visao.projeto.checkpoint.dia - 1]}${visao.projeto.checkpoint.hora ? `, ${visao.projeto.checkpoint.hora}` : ""}${visao.projeto.checkpoint.com_quem ? `, com ${visao.projeto.checkpoint.com_quem}` : ""}`
                : <APreencher />}
            </dd>
            <dt style={{ color: "var(--ds-muted)" }}>Recesso</dt>
            <dd style={{ margin: 0, color: "var(--ds-text-2)", display: "flex", gap: 8, flexWrap: "wrap" }}>
              <span>de <CampoEditavel rotulo="início do recesso" tipo="data" valor={visao.projeto.recesso_inicio} mostrar={dm(visao.projeto.recesso_inicio)}
                onSalvar={(v) => produtoApi.projeto(projectId, { recesso_inicio: v, recesso_fim: v ? (visao.projeto.recesso_fim ?? v) : null })} /></span>
              <span>a <CampoEditavel rotulo="fim do recesso" tipo="data" valor={visao.projeto.recesso_fim} mostrar={dm(visao.projeto.recesso_fim)}
                onSalvar={(v) => produtoApi.projeto(projectId, { recesso_inicio: v ? (visao.projeto.recesso_inicio ?? v) : null, recesso_fim: v })} /></span>
            </dd>
            {visao.combinados.map((c) => (
              <div key={c.id} style={{ display: "contents" }}>
                <dt style={{ color: "var(--ds-muted)" }}>
                  <CampoEditavel rotulo="título do combinado" valor={c.titulo} largura={160}
                    onSalvar={(v) => v ? produtoApi.editar("combinados", c.id, { titulo: v }) : produtoApi.apagar("combinados", c.id)} />
                </dt>
                <dd style={{ margin: 0, color: "var(--ds-text-2)" }}>
                  <CampoEditavel rotulo={`combinado ${c.titulo}`} tipo="textarea" valor={c.texto}
                    onSalvar={(v) => produtoApi.editar("combinados", c.id, { texto: v })} />
                  {pode && <button type="button" style={{ ...botaoLink, color: "var(--ds-muted)", marginLeft: 8 }} aria-label={`Apagar combinado ${c.titulo}`}
                    onClick={() => void executar(() => produtoApi.apagar("combinados", c.id))}>apagar</button>}
                </dd>
              </div>
            ))}
          </dl>
        )}
        {abertos && <NovoCombinado />}
      </section>
    </div>
  );
}

function NovoCombinado() {
  const { projectId, executar } = useEdicao();
  const [titulo, setTitulo] = useState("");
  const [texto, setTexto] = useState("");
  return (
    <div style={{ marginTop: 10 }}>
      <Adicionar rotulo="Combinado">
        {(fechar) => (
          <>
            <input aria-label="Assunto do combinado" placeholder="Assunto (ex.: Canal)" value={titulo} onChange={(e) => setTitulo(e.target.value)} style={{ ...entrada, width: 180 }} />
            <input aria-label="O que foi combinado" placeholder="O que foi combinado" value={texto} onChange={(e) => setTexto(e.target.value)} style={{ ...entrada, width: 320 }} />
            <button type="button" style={botaoPrimario} disabled={!titulo.trim()} onClick={async () => {
              if (await executar(() => produtoApi.criar("combinados", projectId, { titulo: titulo.trim(), texto: texto.trim() || null }))) { setTitulo(""); setTexto(""); fechar(); }
            }}>Salvar</button>
            <button type="button" style={botao} onClick={fechar}>Cancelar</button>
          </>
        )}
      </Adicionar>
    </div>
  );
}

/** Checkpoint recorrente: dia da semana, hora, com quem e a partir de quando. */
function Checkpoint({ visao }: { visao: ProdutoVisao }) {
  const { projectId, executar } = useEdicao();
  const ck = visao.projeto.checkpoint;
  const [v, setV] = useState({ dia: String(ck?.dia ?? ""), hora: ck?.hora ?? "", com_quem: ck?.com_quem ?? "", desde: ck?.desde ?? "" });
  const [editando, setEditando] = useState(false);
  if (!editando) {
    return (
      <span style={{ display: "inline-flex", gap: 6, alignItems: "center", flexWrap: "wrap" }}>
        {ck ? `${DIAS_NOME[ck.dia - 1]}${ck.hora ? `, ${ck.hora}` : ""}${ck.com_quem ? `, com ${ck.com_quem}` : ""}${ck.desde ? ` · desde ${dm(ck.desde)}` : ""}` : <APreencher />}
        <button type="button" style={botaoLink} onClick={() => setEditando(true)}>editar</button>
      </span>
    );
  }
  const set = (k: keyof typeof v) => (e: { target: { value: string } }) => setV({ ...v, [k]: e.target.value });
  return (
    <span style={{ display: "inline-flex", gap: 6, alignItems: "center", flexWrap: "wrap" }}>
      <select aria-label="Dia do checkpoint" value={v.dia} onChange={set("dia")} style={entrada}>
        <option value="">Sem checkpoint</option>
        {DIAS_NOME.map((n, i) => <option key={n} value={i + 1}>{n}</option>)}
      </select>
      <input type="time" aria-label="Hora do checkpoint" value={v.hora} onChange={set("hora")} style={{ ...entrada, width: 110 }} />
      <input aria-label="Com quem" placeholder="Com quem" value={v.com_quem} onChange={set("com_quem")} style={{ ...entrada, width: 160 }} />
      <input type="date" aria-label="A partir de" value={v.desde} onChange={set("desde")} style={{ ...entrada, width: 150 }} />
      <button type="button" style={botaoPrimario} onClick={async () => {
        const ok = await executar(() => produtoApi.projeto(projectId, {
          checkpoint_dia: v.dia ? Number(v.dia) : null, checkpoint_hora: v.hora || null,
          checkpoint_com_quem: v.com_quem.trim() || null, checkpoint_desde: v.desde || null,
        }));
        if (ok) setEditando(false);
      }}>Salvar</button>
      <button type="button" style={botao} onClick={() => setEditando(false)}>Cancelar</button>
    </span>
  );
}
