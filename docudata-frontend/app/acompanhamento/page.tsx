"use client";
import Avatar from "../components/Avatar";

import { useCallback, useEffect, useMemo, useRef, useState, type CSSProperties, type ReactNode } from "react";
import { useAuth } from "../components/AuthGuard";
import { ehObservador, veLideranca } from "../lib/cargos";
import Indicadores from "../components/acompanhamento/Indicadores";
import ProjetoDetalhePainel from "../components/acompanhamento/ProjetoDetalhePainel";
import PainelRitos from "../components/ritos/PainelRitos";
import PorOperacional from "../components/acompanhamento/PorOperacional";
import {
  ORDEM_STATUS, PENDENCIAS, STATUS_INFO, TOM_STATUS, corDoSpi, num, proximaAcao, pts,
} from "../components/acompanhamento/visual";
import { EmptyState, ErrorNotice, PageHeader, SegmentedControl, Select, StatusDot } from "../components/ds";
import Icon from "../components/shell/Icon";
import { cardStyle, ds, labelStyle, toneColors, type Tone } from "../lib/ds";
import { nomeCurto } from "../lib/nome";
import {
  getAcompanhamento, type AcompanhamentoResponse, type AcompGerente, type AcompProjetoStatus, type AcompSinal, type AcompStatus, type AcompSubarea,
} from "../lib/api";

const SUBAREAS: { value: AcompSubarea; label: string }[] = [
  { value: "todos", label: "Todos" },
  { value: "dados", label: "Tech" },
  { value: "dev", label: "Produto" },
  { value: "pta", label: "PTA" },
];

const STATUS_ORDEM: AcompStatus[] = ["critico", "atencao", "sem_dados", "saudavel"];

const mono: CSSProperties = { fontFamily: ds.fontMono, fontVariantNumeric: "tabular-nums" };
const legenda: CSSProperties = { fontSize: 12.5, lineHeight: 1.4, color: ds.muted };
const vazio: CSSProperties = { fontSize: 13, color: ds.dim };

function plural(n: number, um: string, varios: string): string {
  return `${n} ${n === 1 ? um : varios}`;
}

function corDoTom(t: Tone): string {
  return t === "neutral" ? ds.dim : toneColors[t].fg;
}

// ── filtro por status (abas com contagem) ──

function Abas({ contagem, total, ativo, onMudar }: {
  contagem: Record<AcompStatus, number>; total: number; ativo: AcompStatus | null; onMudar: (s: AcompStatus | null) => void;
}) {
  const aba = (chave: AcompStatus | null, rotulo: string, qtd: number, tom?: Tone) => {
    const sel = ativo === chave;
    return (
      <button
        key={chave ?? "todos"}
        type="button"
        role="tab"
        aria-selected={sel}
        onClick={() => onMudar(chave)}
        title={chave ? STATUS_INFO[chave].regra : undefined}
        className="acomp-aba"
        style={{ color: sel ? ds.white : qtd === 0 ? ds.dim : ds.text2, borderBottomColor: sel ? ds.green : "transparent" }}
      >
        {tom && <span aria-hidden="true" style={{ width: 7, height: 7, borderRadius: "50%", background: qtd === 0 ? ds.dim : corDoTom(tom) }} />}
        {rotulo}
        <span style={{ ...mono, fontSize: 12.5, color: sel ? ds.text2 : ds.muted }}>{qtd}</span>
      </button>
    );
  };
  return (
    <div role="tablist" aria-label="Filtrar por status" className="acomp-abas">
      {aba(null, "Todos", total)}
      {STATUS_ORDEM.map((s) => aba(s, STATUS_INFO[s].nome, contagem[s], TOM_STATUS[s]))}
    </div>
  );
}

// ── células da linha ──

function Barra({ pct, cor, marca, rotulo }: { pct: number; cor: string; marca?: { pct: number; cor: string; titulo: string }; rotulo: string }) {
  const v = Math.max(0, Math.min(100, pct));
  return (
    <div role="img" aria-label={rotulo} style={{ position: "relative", height: 4, borderRadius: 2, background: "rgb(var(--ds-fg-rgb) / 0.08)" }}>
      <div style={{ width: `${v}%`, height: "100%", borderRadius: 2, background: cor }} />
      {marca && (
        <span title={marca.titulo} style={{ position: "absolute", top: -4, left: `calc(${Math.max(0, Math.min(100, marca.pct))}% - 1px)`, width: 2, height: 12, borderRadius: 1, background: marca.cor }} />
      )}
    </div>
  );
}

function Celula({ valor, barra, legenda: texto }: { valor: ReactNode; barra?: ReactNode; legenda: ReactNode }) {
  return (
    <div className="acomp-celula">
      <span style={{ ...mono, fontSize: 14, fontWeight: 600, color: ds.white }}>{valor}</span>
      {barra}
      <span style={legenda}>{texto}</span>
    </div>
  );
}

function CelulaSprint({ p }: { p: AcompProjetoStatus }) {
  const pr = p.progresso;
  if (!p.sprint_atual) return <span className="acomp-celula" style={vazio} data-rotulo="Sprint atual">Nenhuma sprint iniciada</span>;
  if (!pr || pr.tasks_total === 0) return <span className="acomp-celula" style={vazio} data-rotulo="Sprint atual">Sprint {p.sprint_atual.numero} sem tasks</span>;
  return (
    <Celula
      valor={pr.pct != null ? `${Math.round(pr.pct)}%` : "—"}
      barra={<Barra pct={pr.pct ?? 0} cor={ds.green} rotulo={`${Math.round(pr.pct ?? 0)}% dos pontos da sprint ${p.sprint_atual.numero} concluídos`} />}
      legenda={<>S{p.sprint_atual.numero}{p.sprint_atual.fechada ? " fechada" : ""} · {pts(pr.pts_concluidos)}/{pts(pr.pts_previstos)} pts · {pr.tasks_concluidas}/{pr.tasks_total} tasks</>}
    />
  );
}

function CelulaEscopo({ p }: { p: AcompProjetoStatus }) {
  if (p.pct_prazo == null || p.pct_escopo == null) {
    const semEscopo = p.sinais.some((s) => s.codigo === "sem_funcionalidades");
    return <span className="acomp-celula" style={vazio}>{semEscopo ? "Escopo vazio" : "Sem datas do contrato"}</span>;
  }
  const atrasado = p.pct_prazo > p.pct_escopo;
  return (
    <Celula
      valor={`${Math.round(p.pct_escopo)}%`}
      barra={
        <Barra
          pct={p.pct_escopo} cor={ds.violet}
          marca={{ pct: p.pct_prazo, cor: atrasado ? ds.amber : ds.text2, titulo: `${Math.round(p.pct_prazo)}% do prazo` }}
          rotulo={`${Math.round(p.pct_escopo)}% do escopo aprovado, ${Math.round(p.pct_prazo)}% do prazo consumido`}
        />
      }
      legenda={<span style={{ color: atrasado ? ds.amber : undefined }}>{Math.round(p.pct_prazo)}% do prazo passou</span>}
    />
  );
}

function CelulaRitmo({ p }: { p: AcompProjetoStatus }) {
  const fechadas = p.tendencia.filter((t) => !t.parcial).slice(-5);
  if (fechadas.length === 0) return <span className="acomp-celula" style={vazio}>—</span>;
  const ultima = fechadas[fechadas.length - 1];
  return (
    <div className="acomp-celula">
      <span style={{ ...mono, fontSize: 14, fontWeight: 600, color: ultima.spi != null ? corDoSpi(ultima.spi) : ds.dim }}>
        {ultima.spi != null ? num(ultima.spi) : "—"}
      </span>
      <span style={{ display: "flex", gap: 3, alignItems: "flex-end", height: 12 }} aria-hidden="true">
        {fechadas.map((t) => (
          <span
            key={t.numero}
            title={`Sprint ${t.numero} · SPI ${t.spi != null ? num(t.spi) : "sem dado"}`}
            style={{ width: 8, height: t.spi == null ? 3 : Math.max(3, Math.min(12, t.spi * 12)), borderRadius: 1, background: corDoSpi(t.spi) }}
          />
        ))}
      </span>
      <span style={legenda}>SPI de S{ultima.numero}</span>
    </div>
  );
}

const nomeSubarea = (s: string) => SUBAREAS.find((x) => x.value === s)?.label;

function ProjetoLinha({ p, mostrarSubarea, onAbrir }: { p: AcompProjetoStatus; mostrarSubarea: boolean; onAbrir: () => void }) {
  return (
    <li>
      <button type="button" onClick={onAbrir} className="acomp-cols acomp-linha" aria-label={`Abrir ${p.nome ?? "projeto"}: ${STATUS_INFO[p.status].nome}`}>
        <span className="acomp-nome">
          <span style={{ paddingTop: 7 }}><StatusDot tone={TOM_STATUS[p.status]} /></span>
          <span style={{ display: "flex", flexDirection: "column", gap: 3, minWidth: 0 }}>
            <span style={{ fontSize: 15, fontWeight: 600, color: ds.white, overflowWrap: "anywhere" }}>{p.nome ?? "Projeto"}</span>
            <span style={legenda}>
              {p.gerente && p.gerente !== "Sem gerente" ? <span style={{ display: "inline-flex", alignItems: "center", gap: 5, verticalAlign: "middle" }}><Avatar nome={p.gerente} size={16} />{nomeCurto(p.gerente)}</span> : "sem gerente"}
              {p.cliente ? ` · ${p.cliente}` : ""}
              {mostrarSubarea && p.subarea ? ` · ${nomeSubarea(p.subarea)}` : ""}
            </span>
          </span>
        </span>
        <CelulaSprint p={p} />
        <CelulaEscopo p={p} />
        <CelulaRitmo p={p} />
        <span className="acomp-acao" data-rotulo="Próxima ação">{proximaAcao(p.sinais) ?? <span style={{ color: ds.dim }}>Nada a fazer</span>}</span>
      </button>
    </li>
  );
}

// ── por gerente ──

function PorGerente({ projetos, onFiltrar }: { projetos: AcompProjetoStatus[]; onFiltrar: (nome: string) => void }) {
  const grupos = useMemo(() => {
    const m = new Map<string, AcompProjetoStatus[]>();
    for (const p of projetos) {
      const g = p.gerente ?? "Sem gerente";
      m.set(g, [...(m.get(g) ?? []), p]);
    }
    return [...m.entries()]
      .map(([nome, ps]) => {
        const comProgresso = ps.filter((p) => p.progresso && p.progresso.pts_previstos > 0);
        const prev = comProgresso.reduce((a, p) => a + p.progresso!.pts_previstos, 0);
        const conc = comProgresso.reduce((a, p) => a + p.progresso!.pts_concluidos, 0);
        return {
          nome, projetos: ps,
          criticos: ps.filter((p) => p.status === "critico").length,
          atencao: ps.filter((p) => p.status === "atencao").length,
          pendencias: ps.reduce((a, p) => a + p.sinais.length, 0),
          travadas: ps.reduce((a, p) => a + p.travadas, 0),
          pct: prev > 0 ? (conc / prev) * 100 : null,
        };
      })
      .sort((a, b) => (a.nome === "Sem gerente" ? 1 : 0) - (b.nome === "Sem gerente" ? 1 : 0) || b.criticos - a.criticos || b.atencao - a.atencao || a.nome.localeCompare(b.nome));
  }, [projetos]);

  const stat = (rotulo: string, v: number, cor: string) => (
    <div className="acomp-gstat">
      <div style={{ ...mono, fontSize: 18, fontWeight: 600, color: v > 0 ? cor : ds.dim }}>{v}</div>
      <div style={{ fontSize: 11.5, color: ds.muted }}>{rotulo}</div>
    </div>
  );
  return (
    <div className="acomp-gcards">
      {grupos.map((g) => (
        <div key={g.nome} className="acomp-gcard" style={{ ...cardStyle }}>
          <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
            {g.nome === "Sem gerente"
              ? <span aria-hidden="true" style={{ width: 36, height: 36, borderRadius: "50%", background: "rgb(var(--ds-fg-rgb) / 0.08)", display: "grid", placeItems: "center", color: ds.muted, fontWeight: 600 }}>?</span>
              : <Avatar nome={g.nome} size={36} />}
            <div style={{ flex: 1, minWidth: 0 }}>
              <h3 style={{ margin: 0, fontSize: 14, fontWeight: 600, color: ds.white }}>{g.nome === "Sem gerente" ? g.nome : nomeCurto(g.nome)}</h3>
              <span style={{ fontSize: 12.5, color: ds.muted }}>{plural(g.projetos.length, "projeto", "projetos")}</span>
            </div>
            <button type="button" onClick={() => onFiltrar(g.nome)} title="Ver só os projetos deste gerente" className="acomp-link" style={{ color: ds.text2 }}>Ver projetos</button>
          </div>
          <div>
            <div style={{ display: "flex", justifyContent: "space-between", fontSize: 12.5, marginBottom: 8 }}>
              <span style={{ color: ds.muted }}>Sprint atual</span>
              <span style={{ ...mono, color: ds.text }}>{g.pct == null ? "sem tasks" : `${Math.round(g.pct)}%`}</span>
            </div>
            <Barra pct={g.pct ?? 0} cor={ds.greenFill} rotulo={g.pct == null ? "sem tasks" : `${Math.round(g.pct)}% dos pontos concluídos`} />
          </div>
          <div className="acomp-gstats">
            {stat("Críticos", g.criticos, ds.red)}
            {stat("Atenção", g.atencao, ds.amber)}
            {stat("Travadas", g.travadas, g.travadas > 5 ? ds.red : ds.text)}
            {stat("Pendências", g.pendencias, ds.text)}
          </div>
        </div>
      ))}
    </div>
  );
}

// ── legenda ──

function Legenda() {
  return (
    <details className="acomp-legenda">
      <summary>O que significa cada status e pendência</summary>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(min(100%, 320px), 1fr))", gap: "24px 40px", marginTop: 20 }}>
        <dl style={{ margin: 0, display: "flex", flexDirection: "column", gap: 14 }}>
          {STATUS_ORDEM.map((s) => (
            <div key={s}>
              <dt style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 13.5, fontWeight: 600, color: ds.white }}>
                <span aria-hidden="true" style={{ width: 7, height: 7, borderRadius: "50%", background: corDoTom(TOM_STATUS[s]) }} />{STATUS_INFO[s].nome}
              </dt>
              <dd style={{ margin: "4px 0 0 15px", fontSize: 13, lineHeight: 1.5, color: ds.muted }}>{STATUS_INFO[s].regra}</dd>
            </div>
          ))}
        </dl>
        <dl style={{ margin: 0, display: "flex", flexDirection: "column", gap: 14 }}>
          {Object.entries(PENDENCIAS).map(([codigo, p]) => (
            <div key={codigo}>
              <dt style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 13.5, fontWeight: 600, color: ds.white }}>
                <span aria-hidden="true" style={{ width: 6, height: 6, borderRadius: 1.5, background: corDoTom(p.tom) }} />
                {p.titulo(codigo === "travadas" ? "2 travadas" : codigo === "spi_critico" ? "SPI 0,6" : "")}
              </dt>
              <dd style={{ margin: "4px 0 0 14px", fontSize: 13, lineHeight: 1.5, color: ds.muted }}>
                {p.explicacao} <span style={{ color: ds.text2 }}>Quem resolve: {p.quem}.</span>
              </dd>
            </div>
          ))}
        </dl>
      </div>
    </details>
  );
}

const painel: CSSProperties = { ...cardStyle, boxShadow: "none", borderRadius: 14 };

const CSS = `
.acomp-abas{display:flex;gap:4px;overflow-x:auto;padding:0 20px;border-bottom:1px solid ${ds.border}}
.acomp-aba{display:inline-flex;align-items:center;gap:8px;height:48px;padding:0 12px;background:none;border:none;border-bottom:2px solid transparent;
  margin-bottom:-1px;font-family:inherit;font-size:13.5px;font-weight:600;cursor:pointer;white-space:nowrap}
.acomp-aba:hover{color:${ds.white} !important}
.acomp-aba:focus-visible{outline:2px solid ${ds.green};outline-offset:-4px;border-radius:6px}
.acomp-cols{display:grid;grid-template-columns:minmax(220px,1.5fr) minmax(170px,1fr) minmax(170px,1fr) 110px minmax(130px,.8fr);column-gap:32px}
.acomp-cabecalho{padding:14px 24px 10px}
.acomp-cabecalho span{font-family:${ds.fontMono};font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:${ds.dim}}
.acomp-lista{list-style:none;margin:0;padding:0}
.acomp-linha{row-gap:12px;align-items:center;width:100%;text-align:left;
  background:none;border:none;border-top:1px solid ${ds.border};padding:18px 24px;cursor:pointer;font-family:inherit;color:${ds.text};transition:background .15s}
.acomp-linha:hover{background:rgb(var(--ds-fg-rgb) / 0.025)}
.acomp-linha:focus-visible{outline:2px solid ${ds.green};outline-offset:-2px}
.acomp-nome{display:flex;gap:12px;align-items:flex-start;min-width:0}
.acomp-celula{display:flex;flex-direction:column;gap:7px;min-width:0}
.acomp-acao{font-size:13px;color:${ds.text2}}
.acomp-linha:hover .acomp-acao{color:${ds.green}}
.acomp-tabs{display:flex;gap:4px;border-bottom:1px solid ${ds.border};overflow-x:auto}
.acomp-tab{display:inline-flex;align-items:center;gap:8px;height:44px;padding:0 14px;background:none;border:none;border-bottom:2px solid transparent;margin-bottom:-1px;
  font-family:inherit;font-size:14px;font-weight:600;cursor:pointer;white-space:nowrap;color:${ds.muted}}
.acomp-tab:hover{color:${ds.white}}
.acomp-tab[aria-selected="true"]{color:${ds.green};border-bottom-color:${ds.greenFill}}
.acomp-kpis{display:grid;grid-template-columns:repeat(3,1fr);background:linear-gradient(180deg,${ds.cardTop},${ds.cardBottom});border:1px solid var(--ds-card-line);border-radius:16px;box-shadow:var(--ds-card-shadow)}
.acomp-kpi{padding:16px 18px;display:flex;flex-direction:column;gap:6px}
.acomp-kpi+.acomp-kpi{border-left:1px solid ${ds.border}}
.acomp-kpi .v{font-size:28px;font-weight:700;letter-spacing:-.04em;color:${ds.white};line-height:1}
.acomp-kpi .v small{font-size:14px;font-weight:500;color:${ds.muted};letter-spacing:0;margin-left:4px}
.acomp-pend{display:flex;flex-wrap:wrap;gap:20px 40px;padding:18px 20px;position:relative}
.acomp-pend-g{display:flex;flex-direction:column;gap:10px}
.acomp-pend-row{display:flex;flex-wrap:wrap;gap:8px}
.acomp-tile{display:inline-flex;align-items:center;gap:10px;padding:8px 12px;border-radius:10px;background:${ds.surface2};border:1px solid transparent;
  font-family:inherit;color:${ds.text2};font-size:13px;cursor:pointer;transition:border-color .15s}
.acomp-tile:hover{border-color:var(--ds-card-line-hi)}
.acomp-tile[aria-pressed="true"]{border-color:${ds.greenLine};background:${ds.greenSoft};color:${ds.green}}
.acomp-tile b{font-family:${ds.fontMono};font-size:16px;font-weight:600;color:${ds.white}}
.acomp-tile.com-voce b{color:${ds.green}}
.acomp-gcards{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px}
.acomp-gcard{padding:20px;display:flex;flex-direction:column;gap:16px}
.acomp-gstats{display:grid;grid-template-columns:repeat(4,1fr);gap:8px}
.acomp-gstat{padding:10px;border-radius:9px;background:${ds.surface2}}
@media (max-width: 1100px){.acomp-gcards{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media (max-width: 700px){.acomp-gcards{grid-template-columns:1fr}.acomp-kpis{grid-template-columns:1fr}.acomp-kpi+.acomp-kpi{border-left:none;border-top:1px solid ${ds.border}}}
.acomp-tabela{width:100%;border-collapse:collapse;font-size:13.5px}
.acomp-tabela th{font-family:${ds.fontMono};font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:${ds.dim};font-weight:500;
  text-align:right;padding:0 12px 10px;white-space:nowrap}
.acomp-tabela td{text-align:right;padding:12px;border-top:1px solid ${ds.border}}
.acomp-tabela th:first-child,.acomp-tabela td:first-child{padding-left:0}
.acomp-tabela th:last-child,.acomp-tabela td:last-child{padding-right:0}
.acomp-link{background:none;border:none;padding:0;cursor:pointer;font-family:inherit;font-size:13.5px;font-weight:600;color:${ds.white};text-align:left}
.acomp-link:hover{color:${ds.green}}
.acomp-legenda summary{cursor:pointer;font-size:13.5px;font-weight:600;color:${ds.text2};list-style:none;display:flex;align-items:center;gap:8px}
.acomp-legenda summary::-webkit-details-marker{display:none}
.acomp-legenda summary::before{content:"";width:6px;height:6px;border-right:1.5px solid ${ds.muted};border-bottom:1.5px solid ${ds.muted};transform:rotate(-45deg);transition:transform .15s}
.acomp-legenda[open] summary::before{transform:rotate(45deg)}
@media (max-width: 700px){.acomp-tabs{flex-wrap:wrap}.acomp-tile{min-height:44px}.acomp-gerente{width:100% !important;height:44px !important}}
@media (max-width: 900px){
  .acomp-cabecalho{display:none !important}
  .acomp-linha{grid-template-columns:1fr 1fr;row-gap:14px;column-gap:20px;padding:16px 20px}
  .acomp-linha > .acomp-nome{grid-column:1 / -1}
}
`;

export default function AcompanhamentoPage() {
  const auth = useAuth();
  const permitido = !auth || veLideranca(auth.cargo) || auth.cargo === "operacoes";
  const somenteLeitura = ehObservador(auth?.cargo);
  const subareas = somenteLeitura ? SUBAREAS.filter((s) => s.value !== "pta") : SUBAREAS;
  const [subarea, setSubarea] = useState<AcompSubarea>("todos");
  const [gerente, setGerente] = useState(""); // "" = todos; "sem" = sem gerente; senão, e-mail
  const [statusFiltro, setStatusFiltro] = useState<AcompStatus | null>(null);
  const [visao, setVisao] = useState<"projetos" | "indicadores" | "gerentes" | "operacionais" | "ritos">("projetos");
  const [acaoFiltro, setAcaoFiltro] = useState<string | null>(null);
  const [dados, setDados] = useState<AcompanhamentoResponse | null>(null);
  const [gerentes, setGerentes] = useState<AcompGerente[]>([]); // sobrevive ao recarregar, para o select não esvaziar
  const [erro, setErro] = useState("");
  const [carregando, setCarregando] = useState(false);
  const [projetoAberto, setProjetoAberto] = useState<string | null>(null);

  // Link do e-mail do relatório abre direto nos ritos.
  useEffect(() => { if (new URLSearchParams(window.location.search).get("visao") === "ritos") setVisao("ritos"); }, []);

  const pedido = useRef(0); // só a resposta do pedido mais recente vale (ao mudar subárea ou gerente)

  const carregar = useCallback(async () => {
    const meu = ++pedido.current;
    setErro("");
    setCarregando(true);
    try {
      const r = await getAcompanhamento(subarea, gerente || undefined);
      if (meu === pedido.current) { setDados(r); setGerentes(r.gerentes); }
    } catch (e) {
      // Some com o dado anterior: depois de salvar uma meta ele já não vale, e mostrá-lo junto do erro confunde.
      if (meu === pedido.current) { setDados(null); setErro(e instanceof Error ? e.message : "Erro ao buscar o acompanhamento"); }
    } finally {
      if (meu === pedido.current) setCarregando(false);
    }
  }, [subarea, gerente]);

  useEffect(() => {
    if (!permitido) return;
    void carregar();
  }, [permitido, carregar]);

  const projetos = useMemo(
    () => [...(dados?.projetos ?? [])].sort((a, b) =>
      ORDEM_STATUS[a.status] - ORDEM_STATUS[b.status] || b.sinais.length - a.sinais.length || (a.nome ?? "").localeCompare(b.nome ?? "")),
    [dados],
  );
  const temSinal = (p: AcompProjetoStatus, c: string) => p.sinais.some((s) => s.codigo === c);
  const porAcao: Record<string, (p: AcompProjetoStatus) => boolean> = {
    sem_meta: (p) => temSinal(p, "sem_meta"), sem_gerente: (p) => temSinal(p, "sem_gerente"), travadas: (p) => p.travadas > 0,
    sem_planejamento: (p) => temSinal(p, "sem_planejamento"), sem_datas: (p) => temSinal(p, "sem_datas"),
    aprovar: (p) => (p.progresso?.tasks_aguardando ?? 0) > 0,
  };
  const visiveis = projetos
    .filter((p) => !statusFiltro || p.status === statusFiltro)
    .filter((p) => !acaoFiltro || porAcao[acaoFiltro](p));

  const carteira = useMemo(() => {
    const comSprint = projetos.filter((p) => p.progresso && p.progresso.pts_previstos > 0);
    const prev = comSprint.reduce((a, p) => a + p.progresso!.pts_previstos, 0);
    const conc = comSprint.reduce((a, p) => a + p.progresso!.pts_concluidos, 0);
    return {
      pct: prev > 0 ? (conc / prev) * 100 : null, conc, prev,
      travadas: projetos.reduce((a, p) => a + p.travadas, 0),
      semMeta: projetos.filter((p) => p.sinais.some((s) => s.codigo === "sem_meta")).length,
      aguardando: projetos.reduce((a, p) => a + (p.progresso?.tasks_aguardando ?? 0), 0),
    };
  }, [projetos]);

  if (!permitido) return <ErrorNotice>Acesso restrito a Líder e Owner.</ErrorNotice>;

  // "Abrir projeto" precisa da subárea do próprio projeto, nunca "todos".
  const subareaDoAberto = dados?.projetos.find((p) => p.id === projetoAberto)?.subarea ?? (subarea === "todos" ? undefined : subarea);
  const mudarSubarea = (s: AcompSubarea) => { setSubarea(s); if (visao === "ritos" && s !== "dados" && s !== "todos") setVisao("projetos"); setGerente(""); setStatusFiltro(null); setGerentes([]); setDados(null); setProjetoAberto(null); };
  const filtrarPorGerente = (nome: string) => {
    const g = gerentes.find((x) => x.nome === nome);
    setGerente(g?.email ?? "sem");
    setVisao("projetos");
    setStatusFiltro(null);
    setAcaoFiltro(null);
    setProjetoAberto(null);
  };
  const k = dados?.kpis;
  const contagem: Record<AcompStatus, number> = { critico: k?.criticos ?? 0, atencao: k?.atencao ?? 0, sem_dados: k?.sem_dados ?? 0, saudavel: k?.saudaveis ?? 0 };
  const forte = (t: ReactNode) => <strong style={{ ...mono, fontWeight: 600, color: ds.white }}>{t}</strong>;

  const spiTom = k?.spi_medio != null ? corDoSpi(k.spi_medio) : ds.muted;
  const emRisco = (k?.criticos ?? 0);
  const kpis = k && (
    <>
      <div className="acomp-kpis">
        <div className="acomp-kpi">
          <span style={{ fontSize: 12.5, fontWeight: 500, color: ds.muted }}>Sprint atual</span>
          <span className="v">{carteira.pct != null ? `${Math.round(carteira.pct)}%` : "—"}</span>
          <span style={{ fontSize: 12.5, color: ds.muted }}>{carteira.pct != null ? `${pts(carteira.conc)} de ${pts(carteira.prev)} pontos` : "sem sprint com tasks"}</span>
        </div>
        <div className="acomp-kpi">
          <span style={{ fontSize: 12.5, fontWeight: 500, color: ds.muted }}>Projetos em risco</span>
          <span className="v" style={{ color: emRisco > 0 ? ds.red : ds.white }}>{emRisco}<small>de {k.projetos}</small></span>
        </div>
        <div className="acomp-kpi">
          <span style={{ fontSize: 12.5, fontWeight: 500, color: ds.muted }}>SPI médio</span>
          <span className="v" style={{ color: spiTom }}>{k.spi_medio != null ? num(k.spi_medio) : "—"}</span>
          <span style={{ fontSize: 12.5, color: ds.muted }}>das sprints fechadas</span>
        </div>
      </div>
      <div className="acomp-pend" style={{ ...painel, marginTop: 0 }}>
        {([
          ["Com você", [["sem_meta", "Definir meta", carteira.semMeta, true], ["sem_gerente", "Vincular gerente", projetos.filter(porAcao.sem_gerente).length, true]]],
          ["Com os gerentes", [["travadas", "Destravar tasks", carteira.travadas, false], ["sem_planejamento", "Fazer planning", projetos.filter(porAcao.sem_planejamento).length, false], ["sem_datas", "Preencher datas", projetos.filter(porAcao.sem_datas).length, false], ["aprovar", "Aprovar tasks", carteira.aguardando, false]]],
        ] as const).filter(([titulo]) => !(somenteLeitura && titulo === "Com você")).map(([titulo, tiles]) => (
          <div key={titulo} className="acomp-pend-g">
            <span style={labelStyle}>{titulo}</span>
            <div className="acomp-pend-row">
              {tiles.filter(([, , qtd]) => qtd > 0).map(([cod, rot, qtd, comVoce]) => (
                <button key={cod} type="button" className={`acomp-tile ${comVoce ? "com-voce" : ""}`} aria-pressed={acaoFiltro === cod} onClick={() => { setAcaoFiltro(acaoFiltro === cod ? null : cod); setStatusFiltro(null); }}>
                  <b>{qtd}</b>{rot}
                </button>
              ))}
              {tiles.every(([, , qtd]) => qtd === 0) && <span style={vazio}>Nada pendente</span>}
            </div>
          </div>
        ))}
        {acaoFiltro && <button type="button" className="ds-btn ds-btn-ghost" style={{ position: "absolute", right: 16, top: 14, background: "none", border: "none", color: ds.muted, fontSize: 12.5, cursor: "pointer", fontFamily: "inherit" }} onClick={() => setAcaoFiltro(null)}>Limpar filtro</button>}
      </div>
    </>
  );

  return (
    <>
      <style>{CSS}</style>
      <PageHeader
        eyebrow={somenteLeitura ? "Somente leitura" : "Liderança"}
        title="Acompanhamento dos projetos"
        subtitle={somenteLeitura
          ? "Quanto cada projeto já fez da sprint atual, o que está pendente e como está o prazo."
          : "O que precisa de você hoje, quanto cada projeto já fez da sprint atual e como está o prazo."}
        actions={
          <div style={{ display: "flex", gap: 12, flexWrap: "wrap", alignItems: "center" }}>
            <div className="ds-filtro-seg"><SegmentedControl label="Subárea" options={subareas} value={subarea} onChange={mudarSubarea} /></div>
            <Select aria-label="Gerente" className="ds-control acomp-gerente" value={gerente} onChange={(e) => { setGerente(e.target.value); setStatusFiltro(null); setDados(null); setProjetoAberto(null); }} style={{ width: "auto", minWidth: 190 }}>
              <option value="">Todos os gerentes</option>
              {gerentes.filter((g) => g.email).map((g) => <option key={g.email} value={g.email!}>{g.nome}</option>)}
              <option value="sem">Sem gerente</option>
            </Select>
          </div>
        }
      />

      {erro && <ErrorNotice>{erro}</ErrorNotice>}
      {!dados && !erro && <p role="status" style={{ margin: 0, color: ds.muted }}>Carregando...</p>}
      {dados && carregando && <p role="status" style={{ margin: 0, fontSize: 12.5, color: ds.muted }}>Atualizando...</p>}

      {dados && k && (
        k.projetos === 0 ? <EmptyState>{gerente ? "Nenhum projeto com este filtro." : "Nenhum projeto nesta subárea."}</EmptyState> : (
          <>
            <div role="tablist" aria-label="Visão" className="acomp-tabs">
              {([["projetos", "Projetos"], ["indicadores", "Indicadores e metas"], ["gerentes", "Por gerente"], ["operacionais", "Por operacional"], ["ritos", "Ritos"]] as const).filter(([v]) => v !== "ritos" || subarea === "dados" || subarea === "todos").map(([v, r]) => (
                <button key={v} type="button" role="tab" aria-selected={visao === v} className="acomp-tab" onClick={() => setVisao(v)}>{r}</button>
              ))}
            </div>
            {visao === "indicadores" ? <Indicadores dados={dados} projetos={projetos} onAbrir={setProjetoAberto} /> : visao === "ritos" ? <PainelRitos ids={projetos.map((p) => p.id)} /> : visao === "operacionais" ? (
              <PorOperacional subarea={subarea} gerente={gerente} onAbrir={setProjetoAberto} />
            ) : visao === "gerentes" ? (
              <section aria-labelledby="acomp-por-gerente" style={{ display: "flex", flexDirection: "column", gap: 16 }}>
                <h2 id="acomp-por-gerente" style={{ margin: 0, fontSize: 17, fontWeight: 600, color: ds.white }}>Por gerente</h2>
                <PorGerente projetos={projetos} onFiltrar={filtrarPorGerente} />
              </section>
            ) : <>
            {kpis}
            <p style={{ margin: 0, fontSize: 14.5, lineHeight: 1.7, color: ds.muted, maxWidth: "75ch" }}>
              {carteira.pct != null
                ? <>Nas sprints atuais, {forte(`${Math.round(carteira.pct)}%`)} dos pontos planejados já foram concluídos ({pts(carteira.conc)} de {pts(carteira.prev)}).</>
                : "Nenhuma sprint atual com tasks planejadas."}{" "}
              {forte(carteira.travadas)} {carteira.travadas === 1 ? "task travada" : "tasks travadas"}, {forte(carteira.aguardando)} aguardando aprovação
              {" "}e {forte(carteira.semMeta)} {carteira.semMeta === 1 ? "projeto sem meta" : "projetos sem meta"}.
              {k.metas_fechadas > 0 ? <> Metas batidas na última sprint fechada: {forte(`${k.metas_batidas} de ${k.metas_fechadas}`)}.</> : null}
            </p>

            <section aria-label="Projetos" style={painel}>
              <Abas contagem={contagem} total={k.projetos} ativo={statusFiltro} onMudar={setStatusFiltro} />
              {visiveis.length === 0 ? (
                <p style={{ margin: 0, padding: "28px 24px", fontSize: 14, color: ds.muted }}>Nenhum projeto com este status.</p>
              ) : (
                <ul className="acomp-lista">
                  <li aria-hidden="true" className="acomp-cols acomp-cabecalho">
                    <span>Projeto</span><span>Sprint atual</span><span>Escopo × prazo</span><span>Ritmo</span><span>Próxima ação</span>
                  </li>
                  {visiveis.map((p) => <ProjetoLinha key={p.id} p={p} mostrarSubarea={subarea === "todos"} onAbrir={() => setProjetoAberto(p.id)} />)}
                </ul>
              )}
            </section>

            </>}

            <section style={{ ...painel, padding: "18px 24px" }}><Legenda /></section>
          </>
        )
      )}

      {projetoAberto && <ProjetoDetalhePainel projetoId={projetoAberto} subarea={subareaDoAberto} onClose={() => setProjetoAberto(null)} onMetaSalva={() => { void carregar(); }} />}
    </>
  );
}
