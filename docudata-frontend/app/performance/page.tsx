"use client";
import { PessoaComFoto } from "../components/Avatar";

import { useEffect, useId, useMemo, useState } from "react";
import FiltroSubarea from "../components/FiltroSubarea";
import SeletoresFiltro from "../components/SeletoresFiltro";
import EvolucaoNota from "../components/performance/EvolucaoNota";
import { ExplicacaoNota } from "../components/performance/ExplicacaoNota";
import { useAuth } from "../components/AuthGuard";
import { ehObservador, veLideranca } from "../lib/cargos";
import { Button, Card, Chip, EmptyState, ErrorNotice, PageHeader, SegmentedControl, Select } from "../components/ds";
import { ds, labelStyle } from "../lib/ds";
import {
  FACETAS_PERFORMANCE, ajustarSelecao, filtrarPorFacetas, noEscopo, opcoesDaFaceta, ranking,
  type Area, type FiltroPerformance, type Selecao,
} from "../lib/filtrosDashboard";
import {
  getPerformance,
  type EscopoPerformance,
  type PerformanceOperacional,
  type PerformanceProjeto,
  type PerformanceResponse,
  type ReguaPerformance,
} from "../lib/api";

const SEM_FILTRO: Selecao<FiltroPerformance> = { projeto: "", gerente: "", operacional: "" };

/** As duas visões da nota (services/regua_performance.py). Os pesos da A são os do arquétipo padrão. */
const VISOES: { value: ReguaPerformance; titulo: string; pesos: string; texto: string }[] = [
  {
    value: "A",
    titulo: "A · Gerente, entrega e qualidade",
    pesos: "Gerente 54% · Entrega 28% · Qualidade 18% · + bônus de inovação",
    texto: "A nota padrão. Junta a avaliação do gerente (todas as perguntas, com a 3) com o que a pessoa entregou e o retrabalho.",
  },
  {
    value: "B",
    titulo: "B · Só o que foi entregue",
    pesos: "Entrega 80% · Qualidade 20% · sem bônus",
    texto: "Deixa a avaliação do gerente de fora. Serve para comparar quando o gerente avaliou pouco ou com um critério diferente dos outros.",
  },
];

const CHAVE_VISAO = "docudata.performance.regua";

function lerVisao(): ReguaPerformance {
  try {
    return window.localStorage.getItem(CHAVE_VISAO) === "B" ? "B" : "A";
  } catch {
    return "A";
  }
}

function guardarVisao(v: ReguaPerformance) {
  try {
    window.localStorage.setItem(CHAVE_VISAO, v);
  } catch {
    // Sem storage (aba privada, iframe): a escolha vale só nesta visita.
  }
}

/** Escolha da visão. Recolhida, um seletor A/B; aberta, a diferença entre as duas, e os cartões também escolhem. */
function VisaoNota({ value, onChange }: { value: ReguaPerformance; onChange: (v: ReguaPerformance) => void }) {
  const [aberta, setAberta] = useState(false);
  const textoId = useId();
  return (
    <Card style={{ display: "flex", flexDirection: "column", gap: 14, padding: "14px clamp(14px, 4vw, 24px)" }}>
      <div style={{ display: "flex", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
        <span style={labelStyle}>Visão da nota</span>
        <div className="ds-filtro-seg">
          <SegmentedControl label="Visão da nota" options={VISOES.map((v) => ({ value: v.value, label: `Visão ${v.value}` }))} value={value} onChange={onChange} />
        </div>
        <Button variant="ghost" aria-expanded={aberta} aria-controls={textoId} onClick={() => setAberta((a) => !a)} style={{ minHeight: 44, marginLeft: "auto" }}>
          {aberta ? "Recolher" : "Explicar"}
        </Button>
      </div>
      {aberta && <div id={textoId} style={{ display: "flex", flexDirection: "column", gap: 14 }}>
        <p style={{ margin: 0, fontSize: 14, color: ds.text2, lineHeight: 1.55, maxWidth: 860 }}>
          As duas notas são calculadas da mesma sprint. Trocar aqui só muda o que você vê: nada é gravado e ninguém
          é avaliado de outro jeito.
        </p>
      <div role="radiogroup" aria-label="Visão da nota, com explicação" className="ds-perf-visoes" style={{ display: "grid", gridTemplateColumns: "repeat(2, minmax(0, 1fr))", gap: 12 }}>
        {VISOES.map((v) => {
          const ativo = v.value === value;
          return (
            <button
              key={v.value}
              type="button"
              role="radio"
              aria-checked={ativo}
              onClick={() => onChange(v.value)}
              style={{
                display: "flex", flexDirection: "column", gap: 6, padding: "14px 16px", borderRadius: 12, textAlign: "left",
                cursor: "pointer", font: "inherit", color: "inherit",
                border: `1px solid ${ativo ? ds.greenLine : ds.border}`,
                background: ativo ? ds.greenSoft : "transparent",
              }}
            >
              <span style={{ fontSize: 15, fontWeight: 700, color: ativo ? ds.green : ds.white }}>{v.titulo}</span>
              <span style={{ fontFamily: ds.fontMono, fontSize: 12, color: ds.text2 }}>{v.pesos}</span>
              <span style={{ fontSize: 13, color: ds.muted, lineHeight: 1.5 }}>{v.texto}</span>
            </button>
          );
        })}
      </div>
      <p style={{ margin: 0, fontSize: 12.5, color: ds.muted, lineHeight: 1.55, maxWidth: 860 }}>
        Nas duas, Entrega compara os pontos e o número de tasks concluídas com a média do time (tasks extras contam) e
        Qualidade é o retrabalho (tasks reabertas). Sprints fechadas antes da régua nova seguem a conta antiga na visão A.
      </p>
      </div>}
    </Card>
  );
}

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

function PessoaCard({ op, posicao, projeto, sprintId, visao }: {
  op: PerformanceOperacional; posicao: number; projeto: PerformanceProjeto; sprintId: string; visao: ReguaPerformance;
}) {
  const primeiro = posicao === 1;
  const [aberto, setAberto] = useState(false);
  const [verEvolucao, setVerEvolucao] = useState(false);
  const evolucaoId = useId();
  // Na régua 2 a nota tem menos métricas (sem Autonomia; a visão B também sem Gerente):
  // mostra só as que entraram na conta desta sprint.
  const chaves = op.explicacao?.dimensoes.map((d) => d.key);
  const dimensoes = chaves ? DIMENSOES.filter((d) => chaves.includes(d.key)) : DIMENSOES;
  const detalheId = useId();
  return (
    <Card style={primeiro ? { borderColor: ds.greenLine } : undefined}>
      <div
        className="ds-perf-row"
        style={{ display: "grid", gridTemplateColumns: "52px 250px minmax(0,1fr) 120px", gap: 24, alignItems: "center", padding: "22px 28px" }}
      >
        <span style={{ fontFamily: ds.fontMono, fontSize: 22, fontWeight: 600, color: primeiro ? ds.green : ds.dim }}>{String(posicao).padStart(2, "0")}</span>
        <div style={{ display: "flex", flexDirection: "column", alignItems: "flex-start", gap: 8, minWidth: 0 }}>
          <button
            type="button"
            aria-expanded={verEvolucao}
            aria-controls={evolucaoId}
            aria-label={`${op.nome}. ${verEvolucao ? "Esconder" : "Ver"} evolução`}
            onClick={() => setVerEvolucao((v) => !v)}
            style={{ ...botaoLimpo, display: "flex", flexDirection: "column", alignItems: "flex-start", justifyContent: "center", gap: 4, minHeight: 44, maxWidth: "100%", textAlign: "left" }}
          >
            <PessoaComFoto nome={op.nome} size={36}>
              <span style={{ fontSize: 17, fontWeight: 600, color: ds.white, overflowWrap: "anywhere", textDecoration: "underline", textDecorationColor: ds.borderStrong, textUnderlineOffset: 4 }}>{op.nome}</span>
            </PessoaComFoto>
            <span style={{ fontSize: 12.5, color: ds.muted }}>{verEvolucao ? "Esconder ▴" : "Ver evolução ▾"}</span>
          </button>
          {primeiro && <Chip tone="green" dot>Maior contribuição</Chip>}
        </div>
        <div className="ds-perf-dims" style={{ display: "grid", gridTemplateColumns: `repeat(${dimensoes.length}, minmax(0, 1fr))`, gap: 20 }}>
          {dimensoes.map((d) => <Dimensao key={d.key} label={d.label} valor={op[d.key]} />)}
        </div>
        <button
          type="button"
          aria-expanded={aberto}
          aria-controls={detalheId}
          aria-label={`${op.nome}, nota ${fmt(op.score_final)}. ${aberto ? "Esconder" : "Ver"} como a nota foi calculada`}
          onClick={() => setAberto((v) => !v)}
          style={{ ...botaoLimpo, display: "flex", flexDirection: "column", alignItems: "flex-end", gap: 4, minHeight: 44, minWidth: 44 }}
        >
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
        </button>
      </div>
      {verEvolucao && <EvolucaoNota id={evolucaoId} projeto={projeto} email={op.email} visao={visao} />}
      {aberto && (
        <ExplicacaoNota
          id={detalheId}
          explicacao={op.explicacao}
          projetoId={projeto.projeto_id}
          operacionalIds={op.operacional_ids ?? []}
          sprintId={sprintId}
        />
      )}
    </Card>
  );
}

const botaoLimpo: React.CSSProperties = { background: "none", border: 0, padding: 0, color: "inherit", font: "inherit", cursor: "pointer" };

/** Um projeto: escolhe a sprint e mostra a nota de cada pessoa só naquela sprint. */
function ProjetoSecao({ projeto, operacional, visao }: { projeto: PerformanceProjeto; operacional: string; visao: ReguaPerformance }) {
  const [sprintId, setSprintId] = useState(projeto.sprints[0]?.sprint_id ?? "");
  const seletorId = useId();
  const sprint = projeto.sprints.find((s) => s.sprint_id === sprintId) ?? projeto.sprints[0];
  const lista: PerformanceOperacional[] = sprint?.pessoas ?? [];
  const visiveis = ranking(lista, operacional);
  const total = `${lista.length} ${lista.length === 1 ? "pessoa" : "pessoas"}`;
  return (
    <section aria-label={projeto.projeto_nome} style={{ display: "flex", flexDirection: "column", gap: 12 }}>
      <div style={{ display: "flex", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
        <h2 style={{ margin: 0, fontSize: 22, fontWeight: 700, letterSpacing: "-0.02em", color: ds.white }}>{projeto.projeto_nome}</h2>
        <span style={{ fontFamily: ds.fontMono, fontSize: 12, color: ds.muted }}>{operacional ? `${visiveis.length} de ${total}` : total}</span>
        <label htmlFor={seletorId} style={{ ...labelStyle, marginLeft: "auto" }}>Sprint</label>
        <Select id={seletorId} className="ds-control ds-perf-sprint" value={sprint?.sprint_id ?? ""} onChange={(e) => setSprintId(e.target.value)} style={{ width: "auto", minWidth: 150 }}>
          {projeto.sprints.map((s, i) => (
            <option key={s.sprint_id} value={s.sprint_id}>
              {s.numero != null ? `Sprint ${s.numero}` : "Sprint sem número"}{i === 0 ? " (mais recente)" : ""}
            </option>
          ))}
        </Select>
      </div>
      {lista.length === 0
        ? <EmptyState>Nenhum operacional com dado suficiente nesta sprint.</EmptyState>
        : visiveis.length === 0
        ? <EmptyState>Sem nota desta pessoa na sprint escolhida.</EmptyState>
        : visiveis.map(({ op, posicao }) => <PessoaCard key={op.email} op={op} posicao={posicao} projeto={projeto} sprintId={sprint.sprint_id} visao={visao} />)}
    </section>
  );
}

export default function PerformancePage() {
  const auth = useAuth();
  const [dados, setDados] = useState<PerformanceResponse | null>(null);
  const [erro, setErro] = useState("");
  const [escopo, setEscopo] = useState<EscopoPerformance>("citi");
  const [visao, setVisao] = useState<ReguaPerformance | null>(null);
  const [area, setArea] = useState<Area>("todos");
  const [selecao, setSelecao] = useState(SEM_FILTRO);

  // A escolha fica no navegador; até ler, não busca (evita carregar a A e trocar para a B).
  useEffect(() => setVisao(lerVisao()), []);

  function trocarVisao(v: ReguaPerformance) {
    setVisao(v);
    guardarVisao(v);
  }

  useEffect(() => {
    if (!auth || !(veLideranca(auth.cargo) || auth.cargo === "operacoes") || !visao) return;
    setDados(null);
    setErro("");
    let ignore = false;
    getPerformance(escopo, visao)
      .then((d) => {
        if (!ignore) setDados(d);
      })
      .catch((e: Error) => {
        if (!ignore) setErro(e.message);
      });
    return () => {
      ignore = true;
    };
  }, [auth, escopo, visao]);

  const somenteLeitura = ehObservador(auth?.cargo);
  const base = useMemo(() => (dados?.projetos ?? []).filter((p) => escopo === "pta" || noEscopo(p.subarea, escopo, area)), [dados, escopo, area]);
  // Enquanto carrega não há base para julgar a escolha: ela se mantém.
  const filtro = useMemo(() => (dados ? ajustarSelecao(base, FACETAS_PERFORMANCE, selecao) : selecao), [dados, base, selecao]);
  useEffect(() => {
    if (filtro !== selecao) setSelecao(filtro);
  }, [filtro, selecao]);
  const projetos = useMemo(() => filtrarPorFacetas(base, FACETAS_PERFORMANCE, filtro), [base, filtro]);

  if (auth && !veLideranca(auth.cargo) && auth.cargo !== "operacoes") {
    return <ErrorNotice>Acesso restrito a Líder e Owner.</ErrorNotice>;
  }

  function trocarEscopo(e: EscopoPerformance) {
    setEscopo(e);
    setArea("todos");
    setSelecao(SEM_FILTRO);
  }

  const seletor = (chave: FiltroPerformance, rotulo: string) => ({
    rotulo,
    valor: filtro[chave],
    opcoes: opcoesDaFaceta(base, FACETAS_PERFORMANCE, filtro, chave),
    onChange: (valor: string) => setSelecao({ ...filtro, [chave]: valor }),
  });

  return (
    <>
      <PageHeader
        eyebrow={somenteLeitura ? "Somente leitura" : "Leitura restrita a líderes"}
        title="Performance"
        subtitle="Nota de cada pessoa em uma sprint, por projeto. Escolha a sprint em cada projeto. Dimensão sem dado fica indisponível e não vira zero."
        actions={<FiltroSubarea escopo={escopo} onEscopo={trocarEscopo} area={area} onArea={setArea} semPta={somenteLeitura} rotuloEscopo="Escopo do ranking" />}
      />

      <SeletoresFiltro seletores={[seletor("projeto", "Projeto"), seletor("gerente", "Gerente"), seletor("operacional", "Operacional")]} />

      {visao && <VisaoNota value={visao} onChange={trocarVisao} />}

      {erro && <ErrorNotice>{erro}</ErrorNotice>}
      {!dados && !erro && <p role="status" style={{ margin: 0, color: ds.muted }}>Carregando...</p>}
      {dados && projetos.length === 0 && <EmptyState>{dados.projetos.length === 0 ? "Nenhum projeto com sprint fechada ainda." : "Nenhum projeto com este filtro."}</EmptyState>}

      {visao && projetos.map((projeto) => <ProjetoSecao key={projeto.projeto_id} projeto={projeto} operacional={filtro.operacional} visao={visao} />)}
    </>
  );
}
