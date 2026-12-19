"use client";
// Tasks de Produto: as quatro colunas do DocuData e a visão "Por pessoa"
// (regras 3, 4, 6, 7, 12, 13, 16 e 17). Nesta versão só de leitura.
import { useMemo, useState } from "react";
import type {
  FuncionalidadeResponse, OperacionalResponse, ProdutoTaskExtra, ProdutoVisao, SprintWithStatus, TaskKanbanResponse,
} from "../../lib/api";
import { APreencher, Etiqueta, caixa, dm } from "./ui";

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

export default function TasksProduto({ visao, tasks, operacionais, funcionalidades, sprints }: {
  visao: ProdutoVisao; tasks: TaskKanbanResponse[]; operacionais: OperacionalResponse[];
  funcionalidades: FuncionalidadeResponse[]; sprints: SprintWithStatus[];
}) {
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

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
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
        <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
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
        <div style={{ display: "grid", gridTemplateColumns: "repeat(4, minmax(220px, 1fr))", gap: 12, overflowX: "auto" }}>
          {COLUNAS.map((c) => {
            const ts = visiveis.filter((t) => t.coluna_kanban === c.id);
            return (
              <section key={c.id} aria-label={c.n} style={{ ...caixa, padding: 12, minWidth: 220 }}>
                <div style={{ display: "flex", justifyContent: "space-between", gap: 8, fontSize: 11.5, fontWeight: 700, letterSpacing: "0.06em", textTransform: "uppercase", color: c.cor, marginBottom: 10 }}>
                  <span>{c.n} · {ts.length}</span>
                  <span style={{ color: "var(--ds-muted)", whiteSpace: "nowrap" }}>{ts.reduce((a, t) => a + t.pontos, 0)} pts</span>
                </div>
                <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                  {ts.map((t) => <Card key={t.id} t={t} x={ex(t)} codigo={codigo.get(t.funcionalidade_id ?? "")} cor={cor} />)}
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

function Card({ t, x, codigo, cor }: { t: TaskKanbanResponse; x: ProdutoTaskExtra; codigo?: string; cor: Map<string, string> }) {
  const feita = t.coluna_kanban === "concluida";
  const pts = x.responsaveis.length > 1 ? `${t.pontos}pt · ${x.responsaveis.map((r) => r.pontos).join(" + ")}` : `${t.pontos}pt`;
  return (
    <article style={{ border: "1px solid var(--ds-border)", borderRadius: 10, padding: 10, background: "var(--ds-surface-2)" }}>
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
