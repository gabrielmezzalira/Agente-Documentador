"use client";
// Tasks de Produto: as quatro colunas do DocuData e a visão "Por pessoa"
// (regras 3, 4, 6, 7, 12, 13, 16 e 17). Prazo e "Depende do cliente" editados aqui;
// criar task, mudar título, pontos e responsável seguem no quadro de sempre do DocuData,
// aberto pelo botão "Criar e editar tasks" (o mesmo componente de Tech, sem mudança).
import dynamic from "next/dynamic";
import { useMemo, useState } from "react";
import {
  moverTaskKanban, produtoApi,
  type FuncionalidadeResponse, type OperacionalResponse, type ProdutoTaskExtra, type ProdutoVisao, type Project,
  type SprintWithStatus, type TaskKanbanResponse,
} from "../../lib/api";
import Modal from "../ds/Modal";
import { botao, botaoPrimario, entrada, useEdicao } from "./edicao";
import { useSomenteLeitura } from "../AuthGuard";
import { APreencher, Etiqueta, caixa, dividir, dm } from "./ui";

const QuadroDocuData = dynamic(() => import("../TasksKanbanTab"), { ssr: false });

const COLUNAS: { id: TaskKanbanResponse["coluna_kanban"]; n: string; cor: string }[] = [
  { id: "planejado", n: "Planejado", cor: "var(--ds-muted)" },
  { id: "em_andamento", n: "Em andamento", cor: "var(--ds-amber)" },
  { id: "pendente_aprovacao", n: "Pendente de aprovação", cor: "var(--ds-violet)" },
  { id: "concluida", n: "Concluída", cor: "var(--ds-green)" },
];

const CORES = ["#2F6FE0", "#7C4DCC", "#A9530A", "#0E7C86", "#B0367A", "#3B8A2E"];

type Filtro = "todas" | "sem" | "trav" | "cliente" | string;

function iniciais(nome: string) {
  const p = nome.trim().split(/\s+/);
  return ((p[0]?.[0] ?? "") + (p.length > 1 ? p[p.length - 1][0] : "")).toUpperCase() || "?";
}

function nomesCurtos(r: ProdutoTaskExtra["responsaveis"]) {
  const n = r.map((x) => x.nome.split(" ")[0]);
  return n.length <= 2 ? n.join(" e ") : `${n[0]} +${n.length - 1}`;
}

export default function TasksProduto({ visao, tasks, operacionais, funcionalidades, sprints, project, onMudou }: {
  visao: ProdutoVisao; tasks: TaskKanbanResponse[]; operacionais: OperacionalResponse[];
  funcionalidades: FuncionalidadeResponse[]; sprints: SprintWithStatus[]; project: Project; onMudou: () => Promise<void>;
}) {
  const somenteLeitura = useSomenteLeitura();
  const [completo, setCompleto] = useState(false);
  const [aberta, setAberta] = useState<TaskKanbanResponse | null>(null);
  const [filtro, setFiltro] = useState<Filtro>("todas");
  const [vista, setVista] = useState<"quadro" | "pessoa">("quadro");
  const [sprintSel, setSprintSel] = useState<string>("todas");

  const codigo = useMemo(() => new Map(funcionalidades.map((f) => [f.id, f.id_funcional])), [funcionalidades]);
  const cor = useMemo(() => new Map(operacionais.map((o, i) => [o.id, CORES[i % CORES.length]])), [operacionais]);
  const ex = (t: TaskKanbanResponse): ProdutoTaskExtra => visao.tasks[t.id] ?? {
    prazo: null, prazo_origem: null, depende_cliente: false, responsaveis: [], travada: false, atrasada: false, concluida_em: null,
  };

  const daSprint = tasks.filter((t) => sprintSel === "todas" || t.sprint_id === sprintSel);
  const visiveis = daSprint.filter((t) => {
    const x = ex(t);
    if (filtro === "todas") return true;
    if (filtro === "sem") return x.responsaveis.length === 0;
    if (filtro === "trav") return x.travada;
    if (filtro === "cliente") return x.depende_cliente;
    return x.responsaveis.some((r) => r.operacional_id === filtro);
  });

  const equipe = operacionais.filter((o) => o.ativo || tasks.some((t) => ex(t).responsaveis.some((r) => r.operacional_id === o.id)));
  const chips: [Filtro, string][] = [
    ["todas", "Todas"], ...equipe.map((o) => [o.id, o.nome.split(" ")[0]] as [Filtro, string]),
    ["sem", "Sem responsável"], ["trav", "Travadas"], ["cliente", "Depende do cliente"],
  ];
  const vazio: Record<string, string> = {
    cliente: "Nenhuma task depende de o cliente fazer algo (dar um acesso, mandar um dado ou participar de uma entrevista).",
    trav: "Nenhuma task travada.", sem: "Todas as tasks têm responsável.",
  };

  if (completo) {
    return (
      <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
        <div><button type="button" style={botao} onClick={() => { setCompleto(false); void onMudou(); }}>← Voltar ao quadro de Produto</button></div>
        <QuadroDocuData projectId={project.id} sprints={sprints} operacionais={operacionais} funcionalidades={funcionalidades}
          modoTrabalho={project.modo_trabalho ?? "ATRIBUICAO"} subarea={project.subarea} />
      </div>
    );
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
      {aberta && <EditorTask t={aberta} x={ex(aberta)} codigo={codigo.get(aberta.funcionalidade_id ?? "")} hoje={visao.hoje}
        equipe={equipe} cor={cor} onFechar={() => setAberta(null)} />}
      <div style={{ display: "flex", justifyContent: "space-between", gap: 12, flexWrap: "wrap", alignItems: "center" }}>
        <div role="group" aria-label="Filtrar tasks" style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
          {chips.map(([id, n]) => (
            <button key={id} type="button" aria-pressed={filtro === id} onClick={() => setFiltro(id)}
              style={{
                height: 28, padding: "0 11px", borderRadius: 999, cursor: "pointer", fontFamily: "inherit", fontSize: 12.5,
                border: `1px solid ${filtro === id ? "var(--ds-text)" : "var(--ds-border)"}`,
                background: filtro === id ? "var(--ds-text)" : "transparent", color: filtro === id ? "var(--ds-bg)" : "var(--ds-text-2)",
              }}>
              {n}
            </button>
          ))}
        </div>
        <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
          <button type="button" style={botao} onClick={() => setCompleto(true)}>{somenteLeitura ? "Ver quadro completo" : "Criar e editar tasks"}</button>
          <select aria-label="Sprint" value={sprintSel} onChange={(e) => setSprintSel(e.target.value)}
            style={{ height: 30, borderRadius: 8, background: "var(--ds-surface)", color: "var(--ds-text)", border: "1px solid var(--ds-border)", fontFamily: "inherit", fontSize: 12.5, padding: "0 8px" }}>
            <option value="todas">Todas as sprints</option>
            {sprints.map((s) => <option key={s.id} value={s.id}>Sprint {s.numero}</option>)}
          </select>
          <div role="tablist" aria-label="Visão" style={{ display: "flex", padding: 3, borderRadius: 9, background: "rgb(var(--ds-fg-rgb) / 0.06)" }}>
            {([["quadro", "Quadro"], ["pessoa", "Por pessoa"]] as const).map(([id, n]) => (
              <button key={id} type="button" role="tab" aria-selected={vista === id} onClick={() => setVista(id)}
                style={{ border: 0, borderRadius: 7, padding: "4px 12px", cursor: "pointer", fontFamily: "inherit", fontSize: 12.5, background: vista === id ? "var(--ds-surface-3)" : "transparent", color: vista === id ? "var(--ds-text)" : "var(--ds-muted)" }}>
                {n}
              </button>
            ))}
          </div>
        </div>
      </div>

      {vazio[filtro] && !visiveis.length && <p style={{ margin: 0, fontSize: 13, color: "var(--ds-muted)" }}>{vazio[filtro]}</p>}

      {vista === "quadro" ? (
        <div className="ds-tasks-grid" style={{ display: "grid", gridTemplateColumns: "repeat(4, minmax(220px, 1fr))", gap: 12, overflowX: "auto" }}>
          {COLUNAS.map((c) => {
            const ts = visiveis.filter((t) => t.coluna_kanban === c.id);
            return (
              <section key={c.id} aria-label={c.n} style={{ ...caixa, padding: 12, minWidth: 220 }}>
                <div style={{ display: "flex", justifyContent: "space-between", gap: 8, fontSize: 11.5, fontWeight: 700, letterSpacing: "0.06em", textTransform: "uppercase", color: c.cor, marginBottom: 10 }}>
                  <span>{c.n} · {ts.length}</span>
                  <span style={{ color: "var(--ds-muted)", whiteSpace: "nowrap" }}>{ts.reduce((a, t) => a + t.pontos, 0)} pts</span>
                </div>
                <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                  {ts.map((t) => <Card key={t.id} t={t} x={ex(t)} codigo={codigo.get(t.funcionalidade_id ?? "")} cor={cor} onAbrir={() => setAberta(t)} />)}
                  {!ts.length && <p style={{ margin: 0, fontSize: 12, color: "var(--ds-dim)" }}>Nenhuma task.</p>}
                </div>
              </section>
            );
          })}
        </div>
      ) : (
        <PorPessoa tasks={visiveis} ex={ex} equipe={equipe} codigo={codigo} cor={cor} />
      )}
    </div>
  );
}

function Card({ t, x, codigo, cor, onAbrir }: { t: TaskKanbanResponse; x: ProdutoTaskExtra; codigo?: string; cor: Map<string, string>; onAbrir: () => void }) {
  const feita = t.coluna_kanban === "concluida";
  const pts = x.responsaveis.length > 1 ? `${t.pontos}pt · ${x.responsaveis.map((r) => r.pontos).join(" + ")}` : `${t.pontos}pt`;
  return (
    <article role="button" tabIndex={0} aria-label={`Abrir task ${t.titulo}`} onClick={onAbrir}
      onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onAbrir(); } }}
      style={{ border: "1px solid var(--ds-border)", borderRadius: 10, padding: 10, background: "var(--ds-surface-2)", cursor: "pointer" }}>
      <div style={{ fontSize: 13, color: feita ? "var(--ds-muted)" : "var(--ds-text)", textDecoration: feita ? "line-through" : "none", lineHeight: 1.35 }}>{t.titulo}</div>
      <div style={{ display: "flex", flexWrap: "wrap", gap: 5, marginTop: 7 }}>
        {x.travada && !feita && <Etiqueta tom="trav">Travada</Etiqueta>}
        {x.depende_cliente && <Etiqueta tom="cli">Cliente</Etiqueta>}
        {x.atrasada && x.prazo && <Etiqueta tom="late">Atrasada · {dm(x.prazo)}</Etiqueta>}
        {!feita && !x.atrasada && x.prazo && <Etiqueta tom="neutro">Prazo {dm(x.prazo)}</Etiqueta>}
        {!feita && !x.prazo && <span style={{ fontSize: 11.5, color: "var(--ds-dim)" }}>sem prazo</span>}
        {feita && (x.concluida_em ? <Etiqueta tom="neutro">Concluída {dm(x.concluida_em)}</Etiqueta> : <APreencher>concluída em [a preencher]</APreencher>)}
      </div>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "4px 8px", marginTop: 8, fontSize: 11.5, color: "var(--ds-muted)" }}>
        <span style={{ display: "inline-flex", alignItems: "center", gap: 6, minWidth: 0 }}>
          {x.responsaveis.length ? (
            <>
              <span style={{ display: "inline-flex" }}>
                {x.responsaveis.map((r, i) => (
                  <span key={r.operacional_id} title={r.nome} style={{ width: 20, height: 20, borderRadius: 99, marginLeft: i ? -6 : 0, background: cor.get(r.operacional_id) ?? "var(--ds-dim)", color: "#fff", fontSize: 9, fontWeight: 700, display: "inline-flex", alignItems: "center", justifyContent: "center", border: "2px solid var(--ds-surface-2)" }}>
                    {iniciais(r.nome)}
                  </span>
                ))}
              </span>
              {nomesCurtos(x.responsaveis)}
            </>
          ) : <APreencher>responsável [a preencher]</APreencher>}
        </span>
        <span style={{ whiteSpace: "nowrap", marginLeft: "auto" }}>{codigo ? `${codigo} · ` : ""}{pts}</span>
      </div>
    </article>
  );
}

function PorPessoa({ tasks, ex, equipe, codigo, cor }: {
  tasks: TaskKanbanResponse[]; ex: (t: TaskKanbanResponse) => ProdutoTaskExtra; equipe: OperacionalResponse[];
  codigo: Map<string, string>; cor: Map<string, string>;
}) {
  const abertas = tasks.filter((t) => t.coluna_kanban !== "concluida");
  const col = (k: string) => COLUNAS.find((c) => c.id === k)?.n ?? k;
  const grupos = equipe.map((o) => {
    const minhas = abertas.filter((t) => ex(t).responsaveis.some((r) => r.operacional_id === o.id));
    const linhas = minhas.map((t) => {
      const x = ex(t), eu = x.responsaveis.find((r) => r.operacional_id === o.id)!;
      const outros = x.responsaveis.filter((r) => r.operacional_id !== o.id).map((r) => r.nome.split(" ")[0]);
      return { t, x, pts: eu.pontos, sub: [codigo.get(t.funcionalidade_id ?? ""), col(t.coluna_kanban), `${eu.pontos} pt`, outros.length ? `com ${outros.join(" e ")}` : "", x.atrasada ? "atrasada" : ""].filter(Boolean).join(" · ") };
    });
    return { id: o.id, nome: o.nome, papel: o.papel, cor: cor.get(o.id), linhas, pts: linhas.reduce((a, l) => a + l.pts, 0) };
  });
  const orfas = abertas.filter((t) => !ex(t).responsaveis.length);
  if (orfas.length) {
    grupos.push({
      id: "sem", nome: "Sem responsável", papel: "O DocuData não tem dono para estas tasks", cor: "var(--ds-dim)",
      linhas: orfas.map((t) => ({ t, x: ex(t), pts: t.pontos, sub: [codigo.get(t.funcionalidade_id ?? ""), col(t.coluna_kanban), `${t.pontos} pt`].filter(Boolean).join(" · ") })),
      pts: orfas.reduce((a, t) => a + t.pontos, 0),
    });
  }
  return (
    <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(280px, 1fr))", gap: 12 }}>
      {grupos.map((g) => (
        <section key={g.id} style={caixa} aria-label={g.nome}>
          <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 10 }}>
            <span style={{ width: 30, height: 30, borderRadius: 99, background: g.cor, color: "#fff", fontWeight: 700, fontSize: 11, display: "inline-flex", alignItems: "center", justifyContent: "center" }}>
              {g.id === "sem" ? "?" : iniciais(g.nome)}
            </span>
            <div>
              <div style={{ fontSize: 14, color: "var(--ds-text)", fontWeight: 600 }}>{g.nome}</div>
              <div style={{ fontSize: 12, color: "var(--ds-muted)" }}>{g.linhas.length} em aberto · {g.pts} pts{g.papel ? ` · ${g.papel}` : ""}</div>
            </div>
          </div>
          <ul style={{ listStyle: "none", margin: 0, padding: 0 }}>
            {g.linhas.map((l, i) => (
              <li key={l.t.id} style={{ padding: "8px 0", borderTop: i ? "1px solid var(--ds-border)" : "none" }}>
                <div style={{ fontSize: 13, color: "var(--ds-text)", display: "flex", gap: 6, alignItems: "center", flexWrap: "wrap" }}>
                  {l.t.titulo} {l.x.travada && <Etiqueta tom="trav">Travada</Etiqueta>}
                </div>
                <div style={{ fontSize: 11.5, color: "var(--ds-muted)", marginTop: 2 }}>{l.sub}</div>
              </li>
            ))}
            {!g.linhas.length && <li style={{ fontSize: 12.5, color: "var(--ds-dim)" }}>Nada em aberto.</li>}
          </ul>
        </section>
      ))}
    </div>
  );
}

const ORIGEM: Record<string, string> = {
  planning: "Herdado do prazo do item na planning. ",
  entregavel: "Herdado do prazo do entregável no Escopo. ",
};

/** Editor de Produto da task: coluna (pelas regras de sempre), prazo e "Depende do cliente". */
function EditorTask({ t, x, codigo, hoje, equipe, cor, onFechar }: {
  t: TaskKanbanResponse; x: ProdutoTaskExtra; codigo?: string; hoje: string;
  equipe: OperacionalResponse[]; cor: Map<string, string>; onFechar: () => void;
}) {
  const { pode, ativo, executar } = useEdicao();
  const somenteLeitura = useSomenteLeitura();
  const [coluna, setColuna] = useState(t.coluna_kanban);
  const iniciais = x.responsaveis.map((r) => r.operacional_id);
  const [quem, setQuem] = useState<string[]>(iniciais);
  const mudouQuem = quem.join(",") !== iniciais.join(",");
  const partes = dividir(t.pontos, quem.length);
  const nome = (id: string) => (equipe.find((o) => o.id === id)?.nome ?? "").split(" ")[0];
  const alternar = (id: string) => setQuem((q) => (q.includes(id) ? q.filter((x2) => x2 !== id) : [...q, id]));
  const [prazo, setPrazo] = useState(x.prazo ?? "");
  const [cliente, setCliente] = useState(x.depende_cliente);
  const [salvando, setSalvando] = useState(false);
  const mudouPrazo = (prazo || null) !== x.prazo;
  const nota = (!mudouPrazo && x.prazo_origem ? ORIGEM[x.prazo_origem] ?? "" : "")
    + (prazo ? (prazo < hoje ? "Já passou: a task aparece como atrasada." : "Aparece na Agenda neste dia.") : "Sem prazo, a task não entra em “atrasadas”.");

  const salvar = async () => {
    setSalvando(true);
    const ok = await executar(async () => {
      if (pode && mudouQuem && quem.length) await produtoApi.responsaveis(t.id, quem);
      if (coluna !== t.coluna_kanban) await moverTaskKanban(t.id, coluna);
      if (pode && (mudouPrazo || cliente !== x.depende_cliente)) {
        await produtoApi.task(t.id, { ...(mudouPrazo ? { prazo: prazo || null } : {}), depende_cliente: cliente });
      }
    });
    setSalvando(false);
    if (ok) onFechar();
  };

  if (somenteLeitura) {
    return (
      <Modal title="Task" onClose={onFechar} width={520}
        footer={<div style={{ display: "flex", justifyContent: "flex-end" }}><button type="button" style={{ ...botao, height: 44 }} onClick={onFechar}>Fechar</button></div>}>
        <div style={{ display: "flex", flexDirection: "column", gap: 10, fontSize: 13, color: "var(--ds-text-2)" }}>
          <div style={{ fontSize: 15, color: "var(--ds-text)", fontWeight: 600 }}>{t.titulo}</div>
          <div>{codigo ? `${codigo} · ` : ""}{t.pontos} pts · {COLUNAS.find((c) => c.id === t.coluna_kanban)?.n}</div>
          <div>Responsáveis: {x.responsaveis.length ? x.responsaveis.map((r) => `${r.nome.split(" ")[0]} ${r.pontos} pt`).join(", ") : "sem responsável"}</div>
          <div>Prazo da task: {x.prazo ? dm(x.prazo) : "sem prazo"}</div>
          <div>Depende do cliente: {x.depende_cliente ? "sim" : "não"}</div>
        </div>
      </Modal>
    );
  }

  return (
    <Modal title="Editar task" onClose={onFechar} width={520}
      footer={<div style={{ display: "flex", gap: 8, justifyContent: "flex-end" }}>
        <button type="button" style={botao} onClick={onFechar}>Cancelar</button>
        <button type="button" style={botaoPrimario} disabled={salvando || !ativo} onClick={() => void salvar()}>{salvando ? "Salvando…" : "Salvar"}</button>
      </div>}>
      <div style={{ display: "flex", flexDirection: "column", gap: 14, fontSize: 13, color: "var(--ds-text-2)" }}>
        <div>
          <div style={{ fontSize: 15, color: "var(--ds-text)", fontWeight: 600 }}>{t.titulo}</div>
          <div style={{ color: "var(--ds-muted)", marginTop: 4 }}>
            {codigo ? `${codigo} · ` : ""}{t.pontos} pts{x.responsaveis.length ? ` · ${x.responsaveis.map((r) => `${r.nome.split(" ")[0]} ${r.pontos} pt`).join(", ")}` : " · responsável [a preencher]"}
          </div>
        </div>
        <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
          Responsáveis
          <div role="group" aria-label="Responsáveis" style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
            {equipe.map((o) => {
              const i = quem.indexOf(o.id), on = i > -1;
              return (
                <button key={o.id} type="button" aria-pressed={on} disabled={!pode} onClick={() => alternar(o.id)}
                  style={{ ...botao, display: "inline-flex", alignItems: "center", gap: 6, borderColor: on ? cor.get(o.id) ?? "var(--ds-green)" : "var(--ds-border)", color: on ? "var(--ds-text)" : "var(--ds-text-2)" }}>
                  {on && <b style={{ fontSize: 11, color: cor.get(o.id) }}>{quem.length > 1 ? `${i + 1}ª` : "✓"}</b>}
                  {o.nome.split(" ")[0]}
                </button>
              );
            })}
          </div>
          <span style={{ fontSize: 12, color: "var(--ds-muted)" }}>
            {!quem.length ? "Sem responsável: a task fica em “Sem responsável”." : quem.length === 1
              ? "Uma pessoa fica com todos os pontos."
              : `${t.pontos} pts · ${quem.map((id, i) => `${nome(id)} ${partes[i]} pt`).join(" + ")} · `
                + (t.pontos < quem.length ? "menos pontos que pessoas: quem vem depois fica com 0 pt"
                  : t.pontos % quem.length ? "em partes iguais, o resto fica com a 1ª pessoa" : "em partes iguais")}
          </span>
          {pode && mudouQuem && !quem.length && (
            <span style={{ fontSize: 12, color: "var(--ds-amber)" }}>Para tirar todos os responsáveis, use o quadro de sempre (“Criar e editar tasks”).</span>
          )}
        </div>
        <label style={{ display: "flex", flexDirection: "column", gap: 4 }}>
          Coluna
          <select value={coluna} disabled={!ativo} onChange={(e) => setColuna(e.target.value as TaskKanbanResponse["coluna_kanban"])} style={entrada}>
            {COLUNAS.map((c) => <option key={c.id} value={c.id}>{c.n}</option>)}
          </select>
        </label>
        <label style={{ display: "flex", flexDirection: "column", gap: 4 }}>
          Prazo da task
          <input type="date" value={prazo} disabled={!pode} onChange={(e) => setPrazo(e.target.value)} style={{ ...entrada, width: 170 }} />
          <span style={{ fontSize: 12, color: "var(--ds-muted)" }}>{nota}</span>
        </label>
        <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
          Depende do cliente
          <div role="radiogroup" aria-label="Depende do cliente" style={{ display: "flex", gap: 6 }}>
            {([[true, "sim"], [false, "não"]] as const).map(([v, n]) => (
              <button key={n} type="button" role="radio" aria-checked={cliente === v} disabled={!pode} onClick={() => setCliente(v)}
                style={{ ...botao, borderColor: cliente === v ? "var(--ds-blue)" : "var(--ds-border)", color: cliente === v ? "var(--ds-blue)" : "var(--ds-text-2)" }}>
                {n}
              </button>
            ))}
          </div>
          <span style={{ fontSize: 12, color: "var(--ds-muted)" }}>
            Marque só se a task depende de o cliente fazer algo: dar um acesso, mandar um dado ou participar de uma entrevista. Mandar algo para o cliente validar não conta.
          </span>
        </div>
        {!ativo && <p style={{ margin: 0, fontSize: 12, color: "var(--ds-muted)" }}>A edição aparece quando o servidor novo for publicado.</p>}
      </div>
    </Modal>
  );
}
