"use client";
import { PessoaComFoto } from "../components/Avatar";

import { useEffect, useId, useState } from "react";
import { ExplicacaoNota } from "../components/performance/ExplicacaoNota";
import { useAuth } from "../components/AuthGuard";
import { Card, Chip, EmptyState, ErrorNotice, PageHeader, SegmentedControl, Select } from "../components/ds";
import { ds, labelStyle } from "../lib/ds";
import { getPerformance, type EscopoPerformance, type PerformanceResponse, type PerformanceOperacional, type PerformanceProjeto } from "../lib/api";

const ESCOPOS: { value: EscopoPerformance; label: string }[] = [
  { value: "citi", label: "CITi" },
  { value: "pta", label: "PTA" },
];

const DIMENSOES = [
  { key: "entrega", label: "Entrega" },
  { key: "gerente", label: "Gerente" },
  { key: "qualidade", label: "Qualidade" },
  { key: "autonomia", label: "Autonomia" },
] as const;

function fmt(n: number): string {
  return n.toLocaleString("pt-BR", { maximumFractionDigits: 2 });
}

/** Dimensão: rótulo mono, valor e barra. Sem dado fica "—" apagado (não vira zero). */
function Dimensao({ label, valor }: { label: string; valor: number | null | undefined }) {
  const tem = valor != null;
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 8, minWidth: 0 }}>
      <span style={labelStyle}>{label}</span>
      <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
        <span style={{ fontFamily: ds.fontMono, fontSize: 15, fontWeight: 600, color: tem ? ds.white : ds.dim, width: 44 }}>{tem ? fmt(valor) : "—"}</span>
        <div aria-hidden="true" style={{ flex: 1, height: 5, borderRadius: 3, background: "rgb(var(--ds-fg-rgb) / 0.07)", overflow: "hidden" }}>
          {tem && <div style={{ width: `${Math.max(0, Math.min(100, valor))}%`, height: "100%", background: ds.greenFill }} />}
        </div>
      </div>
    </div>
  );
}

function PessoaCard({ op, posicao, projetoId, sprintId }: { op: PerformanceOperacional; posicao: number; projetoId: string; sprintId: string }) {
  const primeiro = posicao === 1;
  const [aberto, setAberto] = useState(false);
  // Na régua 2 a nota tem menos métricas (sem Autonomia; a régua B também sem Gerente):
  // mostra só as que entraram na conta desta sprint.
  const chaves = op.explicacao?.dimensoes.map((d) => d.key);
  const dimensoes = chaves ? DIMENSOES.filter((d) => chaves.includes(d.key)) : DIMENSOES;
  const detalheId = useId();
  return (
    <Card style={primeiro ? { borderColor: ds.greenLine } : undefined}>
      <button
        type="button"
        className="ds-perf-row ds-perf-toggle"
        aria-expanded={aberto}
        aria-controls={detalheId}
        aria-label={`${op.nome}, nota ${fmt(op.score_final)}. ${aberto ? "Esconder" : "Ver"} como a nota foi calculada`}
        onClick={() => setAberto((v) => !v)}
        style={{
          display: "grid", gridTemplateColumns: "52px 250px minmax(0,1fr) 120px", gap: 24, alignItems: "center", padding: "22px 28px",
          width: "100%", background: "none", border: 0, color: "inherit", font: "inherit", textAlign: "left", cursor: "pointer", borderRadius: "inherit",
        }}
      >
        <span style={{ fontFamily: ds.fontMono, fontSize: 22, fontWeight: 600, color: primeiro ? ds.green : ds.dim }}>{String(posicao).padStart(2, "0")}</span>
        <div style={{ display: "flex", flexDirection: "column", alignItems: "flex-start", gap: 8, minWidth: 0 }}>
          <PessoaComFoto nome={op.nome} size={36}><span style={{ fontSize: 17, fontWeight: 600, color: ds.white }}>{op.nome}</span></PessoaComFoto>
          {primeiro && <Chip tone="green" dot>Maior contribuição</Chip>}
        </div>
        <div className="ds-perf-dims" style={{ display: "grid", gridTemplateColumns: `repeat(${dimensoes.length}, minmax(0, 1fr))`, gap: 20 }}>
          {dimensoes.map((d) => <Dimensao key={d.key} label={d.label} valor={op[d.key]} />)}
        </div>
        <span style={{ display: "flex", flexDirection: "column", alignItems: "flex-end", gap: 4 }}>
          <span
            aria-hidden="true"
            style={{
              textAlign: "right", fontSize: 36, fontWeight: 700, letterSpacing: "-0.03em",
              color: primeiro ? ds.green : ds.white,
            }}
          >
            {fmt(op.score_final)}
          </span>
          <span aria-hidden="true" style={{ fontSize: 12.5, color: ds.muted, whiteSpace: "nowrap" }}>
            {aberto ? "Esconder conta ▴" : "Ver conta ▾"}
          </span>
        </span>
      </button>
      {aberto && (
        <ExplicacaoNota
          id={detalheId}
          explicacao={op.explicacao}
          projetoId={projetoId}
          operacionalIds={op.operacional_ids ?? []}
          sprintId={sprintId}
        />
      )}
    </Card>
  );
}

/** Um projeto: escolhe a sprint e mostra a nota de cada pessoa só naquela sprint. */
function ProjetoSecao({ projeto }: { projeto: PerformanceProjeto }) {
  const [sprintId, setSprintId] = useState(projeto.sprints[0]?.sprint_id ?? "");
  const seletorId = useId();
  const sprint = projeto.sprints.find((s) => s.sprint_id === sprintId) ?? projeto.sprints[0];
  const lista: PerformanceOperacional[] = sprint?.pessoas ?? [];
  return (
    <section aria-label={projeto.projeto_nome} style={{ display: "flex", flexDirection: "column", gap: 12 }}>
      <div style={{ display: "flex", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
        <h2 style={{ margin: 0, fontSize: 22, fontWeight: 700, letterSpacing: "-0.02em", color: ds.white }}>{projeto.projeto_nome}</h2>
        <span style={{ fontFamily: ds.fontMono, fontSize: 12, color: ds.muted }}>{lista.length} {lista.length === 1 ? "pessoa" : "pessoas"}</span>
        <label htmlFor={seletorId} style={{ ...labelStyle, marginLeft: "auto" }}>Sprint</label>
        <Select id={seletorId} value={sprint?.sprint_id ?? ""} onChange={(e) => setSprintId(e.target.value)} style={{ width: "auto", minWidth: 150 }}>
          {projeto.sprints.map((s, i) => (
            <option key={s.sprint_id} value={s.sprint_id}>
              {s.numero != null ? `Sprint ${s.numero}` : "Sprint sem número"}{i === 0 ? " (mais recente)" : ""}
            </option>
          ))}
        </Select>
      </div>
      {lista.length === 0
        ? <EmptyState>Nenhum operacional com dado suficiente nesta sprint.</EmptyState>
        : lista.map((op, i) => <PessoaCard key={op.email} op={op} posicao={i + 1} projetoId={projeto.projeto_id} sprintId={sprint.sprint_id} />)}
    </section>
  );
}

export default function PerformancePage() {
  const auth = useAuth();
  const [dados, setDados] = useState<PerformanceResponse | null>(null);
  const [erro, setErro] = useState("");
  const [escopo, setEscopo] = useState<EscopoPerformance>("citi");

  useEffect(() => {
    if (!auth || (auth.cargo !== "lider" && auth.cargo !== "owner")) return;
    setDados(null);
    setErro("");
    let ignore = false;
    getPerformance(escopo)
      .then((d) => {
        if (!ignore) setDados(d);
      })
      .catch((e: Error) => {
        if (!ignore) setErro(e.message);
      });
    return () => {
      ignore = true;
    };
  }, [auth, escopo]);

  if (auth && auth.cargo !== "lider" && auth.cargo !== "owner") {
    return <ErrorNotice>Acesso restrito a Líder e Owner.</ErrorNotice>;
  }

  const projetos = dados?.projetos ?? [];

  return (
    <>
      <PageHeader
        eyebrow="Leitura restrita a líderes"
        title="Performance"
        subtitle="Nota de cada pessoa em uma sprint, por projeto. Escolha a sprint em cada projeto. Dimensão sem dado fica indisponível e não vira zero."
        actions={
          <SegmentedControl label="Escopo do ranking" options={ESCOPOS} value={escopo} onChange={setEscopo} />
        }
      />

      {erro && <ErrorNotice>{erro}</ErrorNotice>}
      {!dados && !erro && <p role="status" style={{ margin: 0, color: ds.muted }}>Carregando...</p>}
      {dados && projetos.length === 0 && <EmptyState>Nenhum projeto com sprint fechada ainda.</EmptyState>}

      {projetos.map((projeto) => <ProjetoSecao key={projeto.projeto_id} projeto={projeto} />)}
    </>
  );
}
