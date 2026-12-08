"use client";
import { PessoaComFoto } from "./Avatar";

import { useEffect, useId, useState } from "react";
import TutorialBanner from "./TutorialBanner";
import { ResponsiveContainer, AreaChart, Area, XAxis, YAxis, CartesianGrid, Tooltip } from "recharts";
import { ds, labelStyle } from "../lib/ds";
import { Chip, InfoTip, SegmentedControl, Select } from "./ds";
import { BigNumber, PanelCard, fmtNum } from "./painel/PanelCard";
import { SpiAnteriores } from "./painel/IndicadoresCards";
import { BarGroups, ChartEmpty, ChartLegend } from "./metricas/Charts";
import {
  getMetricasSpi,
  getMetricasThroughput,
  getMetricasCycleTime,
  getMetricasCfd,
  getMetricasPerformanceOperacional,
  getSpiDoProjeto,
  getMetricasCycleTimeStats,
  type SpiPoint,
  type ThroughputPoint,
  type CycleTimePoint,
  type CfdPoint,
  type PerformanceOperacionalPoint,
  type SpiPorOperacionalDoProjeto,
  type CycleTimeStats,
} from "../lib/api";

interface Props {
  projectId: string;
  modoTrabalho?: "ATRIBUICAO" | "PULL";
}

const TOOLTIPS: Record<string, string> = {
  spi: "SPI = pontos concluídos ÷ pontos previstos na sprint (as tasks que estavam nela quando começou + as que surgiram depois; extras ficam de fora). 1,0 = entregou o previsto. ≥0,9 saudável (verde) · 0,7–0,9 atenção (amarelo) · <0,7 crítico (vermelho).",
  throughput: "Quantas tasks foram finalizadas por sprint. Mede o ritmo de entrega da equipe. Requer tasks cadastradas e associadas a sprints.",
  cycletime: "Tempo que uma task ficou em 'Em andamento' antes de ir para 'Concluída'. Detecta gargalos — tasks que demoram muito indicam bloqueios ou escopo grande demais. Requer tasks concluídas com histórico de transições.",
  cfd: "Foto do estado das tasks em cada sprint: quantas estão em Planejado, Em andamento e Concluída. Mostra se o trabalho está fluindo ou acumulando em uma coluna.",
  spievol: "Vale para as sprints já avaliadas e acompanha as tasks da última sprint fechada: task concluída depois da avaliação sobe a Entrega; task pendente levada para outra sprint ou passada para outra pessoa continua contando como não entregue para quem a tinha. É o mesmo dado que alimenta o acompanhamento de performance. Entrega = (pontos concluídos − pontos perdidos por atraso) ÷ pontos alocados × 100, limitada entre 0 e 100. Pontos perdidos por atraso vêm de task que travou por ficar parada tempo demais (salvo se o gerente dispensou o alerta): perde de 25% a 50% dos pontos da task, e quanto mais tempo ela demora a fechar, mais perde. Task concluída com atraso ainda vale mais que task não concluída.",
  perfop: "SPI estimado por operacional — soma de todos os pontos já atribuídos ao operacional (qualquer coluna) dividida pelos pontos realizados. É um proxy interino, recomputado ao vivo, não um baseline travado por operacional.",
};

function InfoTooltip({ id }: { id: string }) {
  return <InfoTip text={TOOLTIPS[id]} />;
}

function spiColor(spi: number | null): string {
  if (spi === null) return ds.muted;
  if (spi >= 0.9) return ds.green;
  if (spi >= 0.7) return ds.amber;
  return ds.red;
}

function _cfdLabel(v: string): string {
  if (v === "concluida") return "Concluída";
  if (v === "pendente_aprovacao") return "Pendente de aprovação";
  if (v === "em_andamento") return "Em andamento";
  return "Planejado";
}

type Unidade = "pontos" | "tasks";
const UNIDADES: { value: Unidade; label: string }[] = [
  { value: "pontos", label: "Pontos" },
  { value: "tasks", label: "Tasks" },
];

/** Vinculados x realizados por pessoa, em todas as sprints ou numa só, contando pontos ou tasks. */
function SpiPorOperacional({ projectId, inicial, sprints, labelVinculados, vazio }: {
  projectId: string;
  inicial: PerformanceOperacionalPoint[];
  sprints: number[];
  labelVinculados: string;
  vazio: string;
}) {
  const [sprint, setSprint] = useState<number | null>(null);
  const [unidade, setUnidade] = useState<Unidade>("pontos");
  const [dados, setDados] = useState(inicial);
  const [erro, setErro] = useState("");
  const seletorId = useId();

  useEffect(() => {
    if (sprint === null) {
      setDados(inicial);
      setErro("");
      return;
    }
    let ignore = false;
    getMetricasPerformanceOperacional(projectId, sprint)
      .then((d) => { if (!ignore) { setDados(d); setErro(""); } })
      .catch((e: Error) => { if (!ignore) setErro(e.message); });
    return () => { ignore = true; };
  }, [projectId, sprint, inicial]);

  const emTasks = unidade === "tasks";
  const vinculados = dados.map((p) => (emTasks ? p.tasks_atribuidas : p.pontos_atribuidos));
  const realizados = dados.map((p) => (emTasks ? p.tasks_concluidas : p.pontos_realizados));
  const realizadosLabel = emTasks ? "Concluídas" : "Realizados";
  const ordenadas = [...new Set(sprints)].sort((a, b) => b - a);
  return (
    <PanelCard label="SPI por operacional · estimado" action={<InfoTooltip id="perfop" />}>
      <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
        <label htmlFor={seletorId} style={labelStyle}>Sprint</label>
        <Select
          id={seletorId}
          value={sprint === null ? "" : String(sprint)}
          onChange={(e) => setSprint(e.target.value === "" ? null : Number(e.target.value))}
          style={{ width: "auto", minWidth: 150 }}
        >
          <option value="">Todas as sprints</option>
          {ordenadas.map((n) => <option key={n} value={n}>Sprint {n}</option>)}
        </Select>
        <SegmentedControl label="Contar por" options={UNIDADES} value={unidade} onChange={setUnidade} />
      </div>
      {erro ? (
        <p role="alert" style={{ color: ds.red, fontSize: 13, margin: 0 }}>{erro}</p>
      ) : dados.every((p) => p.tasks_atribuidas === 0) ? (
        <ChartEmpty>{vazio}{sprint === null ? " ainda" : " nesta sprint"}.</ChartEmpty>
      ) : (
        <>
          <BarGroups
            label={`${emTasks ? "Tasks" : "Pontos"} ${labelVinculados.toLowerCase()} e ${realizadosLabel.toLowerCase()} por operacional`}
            categories={dados.map((p) => p.operacional_nome)}
            series={[
              { key: "vinc", label: labelVinculados, color: ds.chartGrey, values: vinculados },
              { key: "real", label: realizadosLabel, color: ds.green, values: realizados },
            ]}
          />
          <ChartLegend items={[{ label: labelVinculados, color: ds.chartGrey }, { label: realizadosLabel, color: ds.green }]} />
        </>
      )}
    </PanelCard>
  );
}

export default function MetricasTab({ projectId, modoTrabalho = "ATRIBUICAO" }: Props) {
  const labelPontosVinculados = modoTrabalho === "PULL" ? "Puxados" : "Atribuídos";
  const [spi, setSpi] = useState<SpiPoint[]>([]);
  const [throughput, setThroughput] = useState<ThroughputPoint[]>([]);
  const [cycleTime, setCycleTime] = useState<CycleTimePoint[]>([]);
  const [cfd, setCfd] = useState<CfdPoint[]>([]);
  const [perfOp, setPerfOp] = useState<PerformanceOperacionalPoint[]>([]);
  const [spiPorPessoa, setSpiPorPessoa] = useState<SpiPorOperacionalDoProjeto[]>([]);
  const [ctStats, setCtStats] = useState<CycleTimeStats | null>(null);
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState("");

  useEffect(() => {
    setLoading(true);
    Promise.all([
      getMetricasSpi(projectId),
      getMetricasThroughput(projectId),
      getMetricasCycleTime(projectId),
      getMetricasCfd(projectId),
      getMetricasPerformanceOperacional(projectId),
      getMetricasCycleTimeStats(projectId),
      getSpiDoProjeto(projectId).catch(() => [] as SpiPorOperacionalDoProjeto[]),
    ])
      .then(([s, t, ct, c, po, cts, se]) => {
        setSpi(s);
        setThroughput(t);
        setCycleTime(ct);
        setCfd(c);
        setPerfOp(po);
        setCtStats(cts);
        setSpiPorPessoa(se);
        setErr("");
      })
      .catch((e) => setErr(e instanceof Error ? e.message : "Erro ao carregar métricas"))
      .finally(() => setLoading(false));
  }, [projectId]);

  if (loading) return <p role="status" style={{ color: ds.muted, fontSize: 13, margin: 0 }}>Carregando métricas...</p>;
  if (err) return <p role="alert" style={{ color: ds.red, fontSize: 13, margin: 0 }}>{err}</p>;

  const tutorialSteps = [
    { title: "Pontos por task", body: "Cada task vale 1, 2, 3 ou 5 pontos, conforme o tamanho. O previsto de cada sprint é a soma dos pontos das tasks que estavam nela quando começou, mais as que surgiram depois." },
    { title: "SPI — Schedule Performance Index", body: "Mede se você está entregando o que planejou por sprint. SPI = pontos concluídos ÷ pontos previstos (planejadas + surgiram na sprint). ≥ 0,9 = saudável (verde) · 0,7–0,89 = atenção (amarelo) · < 0,7 = crítico (vermelho)." },
    { title: "Throughput", body: "Quantas tasks foram concluídas por sprint. Mede o ritmo de entrega da equipe. Se o throughput cai de uma sprint pra outra, pode ser sinal de tasks muito grandes ou bloqueios." },
    { title: "Cycle-time", body: "Tempo que cada task ficou em 'Em andamento' antes de ser concluída. Tasks com mais de 3 dias merecem atenção — geralmente indicam bloqueio, escopo grande demais ou dependência externa. Requer tasks que passaram por 'Em andamento' antes de 'Concluída'." },
    { title: "CFD — Cumulative Flow Diagram", body: "Foto do estado das tasks por sprint: quantas estão em Planejado, Em andamento e Concluída. Se a coluna 'Em andamento' cresce sprint a sprint sem que 'Concluída' cresça junto, há gargalo de fluxo." },
    { title: "SPI por operacional (estimado)", body: "Proxy calculado ao vivo sobre as tasks vinculadas a cada pessoa (atribuídas ou puxadas), em qualquer coluna, de todas as sprints ou só da sprint escolhida, em pontos ou em quantidade de tasks. Serve para ver quem está sobrecarregado agora; não é o número que alimenta o acompanhamento de performance." },
    { title: "Entrega por pessoa", body: "Só entram sprints já avaliadas; a última sprint fechada acompanha as tasks (concluir depois da avaliação sobe a Entrega). É o mesmo que alimenta o acompanhamento de performance. Entrega = (pontos concluídos − pontos perdidos por atraso) ÷ pontos alocados × 100, limitada entre 0 e 100, somando todas as sprints avaliadas. Mostra também quantas sprints já foram avaliadas, e quantos pontos ela perdeu por atraso. Use na conversa de feedback." },
  ];

  // Cycle-time — distribuição por faixas de horas
  const ctBuckets: { faixa: string; tasks: number }[] = [
    { faixa: "< 8h", tasks: cycleTime.filter((c) => c.cycle_time_horas < 8).length },
    { faixa: "8–24h", tasks: cycleTime.filter((c) => c.cycle_time_horas >= 8 && c.cycle_time_horas < 24).length },
    { faixa: "1–3d", tasks: cycleTime.filter((c) => c.cycle_time_horas >= 24 && c.cycle_time_horas < 72).length },
    { faixa: "3–7d", tasks: cycleTime.filter((c) => c.cycle_time_horas >= 72 && c.cycle_time_horas < 168).length },
    { faixa: "> 7d", tasks: cycleTime.filter((c) => c.cycle_time_horas >= 168).length },
  ].filter((b) => b.tasks > 0);

  const avgCT = cycleTime.length
    ? Math.round(cycleTime.reduce((s, c) => s + c.cycle_time_horas, 0) / cycleTime.length)
    : null;

  const chartGrey = ds.chartGrey;
  const fmtHoras = (h: number) => (h < 24 ? `${fmtNum(h)}h` : `${Math.round(h / 24)}d`);
  const spiComBaseline = spi.filter((s) => s.pontos_previstos !== null);
  // O card mostra só a última sprint com SPI; a comparação entre sprints fica no Throughput.
  const ultimaSprintSpi = [...spiComBaseline].reverse().find((s) => s.spi !== null) ?? null;
  const ultimoSpi = ultimaSprintSpi?.spi ?? null;
  const lentas = [...cycleTime].sort((a, b) => b.cycle_time_horas - a.cycle_time_horas).slice(0, 5);
  const corLenta = (h: number) => (h >= 120 ? ds.red : h >= 72 ? ds.amber : ds.text2);

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <TutorialBanner heading="Métricas" steps={tutorialSteps} />

      <div className="ds-painel-grid" style={{ display: "grid", gridTemplateColumns: "1fr 1.4fr", gap: 16 }}>
        <PanelCard label="SPI · Schedule Performance Index" action={<InfoTooltip id="spi" />}>
          {spiComBaseline.length === 0 ? (
            <ChartEmpty>
              O SPI aparece quando a sprint começa com tasks dentro dela.
            </ChartEmpty>
          ) : (
            <>
              {ultimaSprintSpi && ultimoSpi !== null && (
                <>
                  <BigNumber value={fmtNum(ultimoSpi)} unit={`SPI da última sprint (S${ultimaSprintSpi.sprint_numero})`} color={spiColor(ultimoSpi)} />
                  <BarGroups
                    label="Pontos previstos e realizados por sprint"
                    categories={spiComBaseline.map((p) => `S${p.sprint_numero}`)}
                    series={[
                      { key: "prev", label: "Previstos", color: chartGrey, values: spiComBaseline.map((p) => p.pontos_previstos ?? 0) },
                      { key: "real", label: "Realizados", color: ds.green, values: spiComBaseline.map((p) => p.pontos_realizados ?? 0) },
                    ]}
                  />
                  {spiComBaseline.filter((p) => p.spi != null).length > 1 && (
                    <SpiAnteriores pontos={spiComBaseline.filter((p) => p.spi != null && p !== ultimaSprintSpi).reverse()} />
                  )}
                </>
              )}
            </>
          )}
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            <Chip tone="green">≥ 0,9 saudável</Chip>
            <Chip tone="amber">0,7 a 0,9 atenção</Chip>
            <Chip tone="red">&lt; 0,7 crítico</Chip>
          </div>
        </PanelCard>

        <PanelCard
          label="Throughput · tasks concluídas por sprint"
          action={<ChartLegend items={[{ label: "Concluídas", color: ds.green }, { label: "Total", color: chartGrey }]} />}
        >
          {throughput.filter((t) => t.tasks_total > 0).length === 0 ? (
            <ChartEmpty>Nenhuma task registrada ainda.</ChartEmpty>
          ) : (
            <BarGroups
              label="Tasks totais e concluídas por sprint"
              categories={throughput.map((t) => `S${t.sprint_numero}`)}
              series={[
                { key: "total", label: "Total", color: chartGrey, values: throughput.map((t) => t.tasks_total) },
                { key: "conc", label: "Concluídas", color: ds.green, values: throughput.map((t) => t.tasks_concluidas) },
              ]}
            />
          )}
        </PanelCard>
      </div>

      <PanelCard label="Cycle time · distribuição" action={<InfoTooltip id="cycletime" />}>
        {cycleTime.length === 0 ? (
          <ChartEmpty>Nenhuma task concluída com histórico de transições ainda.</ChartEmpty>
        ) : (
          <>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              {avgCT !== null && <Chip>Média {fmtHoras(avgCT)}</Chip>}
              {ctStats?.p50_horas != null && <Chip>mediana {fmtNum(ctStats.p50_horas)}h</Chip>}
              {ctStats?.p85_horas != null && <Chip>85% em até {fmtNum(ctStats.p85_horas)}h</Chip>}
              <Chip>{cycleTime.length} task{cycleTime.length !== 1 ? "s" : ""} com histórico</Chip>
            </div>
            <div className="ds-painel-grid" style={{ display: "grid", gridTemplateColumns: "1.2fr 1fr", gap: 36, alignItems: "start", paddingTop: 10 }}>
              <BarGroups
                label="Quantidade de tasks por faixa de cycle time"
                categories={ctBuckets.map((b) => b.faixa)}
                series={[{ key: "tasks", label: "Tasks", color: ds.green, values: ctBuckets.map((b) => b.tasks) }]}
              />
              <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                <span style={{ fontSize: 14, fontWeight: 600, color: ds.white, paddingBottom: 8 }}>Tasks mais lentas</span>
                {lentas.map((ct, i) => (
                  <div key={i} style={{ display: "grid", gridTemplateColumns: "28px minmax(0,1fr) auto 36px", gap: 10, alignItems: "center", padding: "9px 0", borderTop: `1px solid ${ds.border}`, fontSize: 13 }}>
                    <span style={{ fontFamily: ds.fontMono, color: ds.dim }}>#{i + 1}</span>
                    <span style={{ color: ds.text2, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{ct.task_titulo}</span>
                    <span style={{ color: ds.violet, fontSize: 12 }}>{ct.operacional_nome ?? ""}</span>
                    <span style={{ fontFamily: ds.fontMono, fontWeight: 600, color: corLenta(ct.cycle_time_horas), textAlign: "right" }}>{fmtHoras(ct.cycle_time_horas)}</span>
                  </div>
                ))}
              </div>
            </div>
          </>
        )}
      </PanelCard>

      <div className="ds-painel-grid" style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 16 }}>
        <PanelCard label="CFD · tasks por coluna e sprint" action={<InfoTooltip id="cfd" />}>
          {cfd.length === 0 ? (
            <ChartEmpty>Nenhuma sprint com tasks ainda.</ChartEmpty>
          ) : (
            <>
              <ResponsiveContainer width="100%" height={190}>
                <AreaChart data={cfd} margin={{ top: 8, right: 4, left: -24, bottom: 0 }}>
                  <CartesianGrid stroke="rgb(var(--ds-fg-rgb) / 0.06)" vertical={false} />
                  <XAxis dataKey="sprint_numero" tickFormatter={(v) => `S${v}`} tick={{ fontSize: 11.5, fill: ds.muted, fontFamily: ds.fontMono }} axisLine={{ stroke: ds.borderStrong }} tickLine={false} />
                  <YAxis tick={{ fontSize: 10.5, fill: ds.dim, fontFamily: ds.fontMono }} axisLine={false} tickLine={false} allowDecimals={false} />
                  <Tooltip
                    contentStyle={{ background: ds.cardTop, border: `1px solid ${ds.greenLine}`, borderRadius: 10, color: ds.text, fontSize: 12.5 }}
                    labelStyle={{ color: ds.text2 }}
                    labelFormatter={(l) => `Sprint ${l}`}
                    formatter={(v, n) => [v, _cfdLabel(String(n))]}
                  />
                  <Area type="monotone" dataKey="concluida" stackId="1" stroke={ds.green} fill="rgb(var(--ds-accent-rgb) / 0.20)" />
                  <Area type="monotone" dataKey="pendente_aprovacao" stackId="1" stroke={ds.violet} fill="rgb(var(--ds-violet-rgb) / 0.16)" />
                  <Area type="monotone" dataKey="em_andamento" stackId="1" stroke={ds.amber} fill="rgb(var(--ds-amber-rgb) / 0.16)" />
                  <Area type="monotone" dataKey="planejado" stackId="1" stroke={chartGrey} fill="rgba(74,85,80,0.25)" />
                </AreaChart>
              </ResponsiveContainer>
              <ChartLegend items={[
                { label: "Concluída", color: ds.green },
                { label: "Em andamento", color: ds.amber },
                { label: "Pendente de aprovação", color: ds.violet },
                { label: "Planejado", color: chartGrey },
              ]} />
            </>
          )}
        </PanelCard>

        <SpiPorOperacional
          projectId={projectId}
          inicial={perfOp}
          sprints={spi.map((p) => p.sprint_numero)}
          labelVinculados={labelPontosVinculados}
          vazio={`Nenhum operacional com tasks ${modoTrabalho === "PULL" ? "puxadas" : "atribuídas"}`}
        />
      </div>

      <PanelCard label="Entrega por pessoa" action={<Chip tone="amber">Leitura restrita a líderes e gerentes</Chip>}>
        <p style={{ margin: 0, fontSize: 13, lineHeight: 1.55, color: ds.muted }}>
          Entrega = (pontos concluídos − pontos perdidos por atraso) ÷ pontos alocados × 100, limitada entre 0 e 100. Atualiza conforme as tasks da última sprint avaliada são concluídas. Use na conversa de feedback. <InfoTooltip id="spievol" />
        </p>
        {spiPorPessoa.length === 0 ? (
          <ChartEmpty>Nenhum operacional cadastrado neste projeto.</ChartEmpty>
        ) : (
          <div role="table" style={{ display: "flex", flexDirection: "column" }}>
            <div role="row" style={{ display: "grid", gridTemplateColumns: "1.3fr 1.4fr 1fr 1.2fr", gap: 12, padding: "10px 16px", borderBottom: `1px solid ${ds.border}` }}>
              {["Pessoa", "Entrega", "Sprints avaliadas", "Pontos perdidos por atraso"].map((c) => <span key={c} role="columnheader" style={labelStyle}>{c}</span>)}
            </div>
            {spiPorPessoa.map((op, i) => {
              const cor = op.spi === null ? ds.muted : spiColor(op.spi / 100);
              return (
                <div key={op.operacional_id} role="row" style={{ display: "grid", gridTemplateColumns: "1.3fr 1.4fr 1fr 1.2fr", gap: 12, alignItems: "center", padding: "14px 16px", borderTop: i > 0 ? `1px solid ${ds.border}` : "none", fontSize: 14, color: ds.text2 }}>
                  <span role="cell"><PessoaComFoto nome={op.nome} /></span>
                  <span role="cell" style={{ display: "flex", alignItems: "center", gap: 10 }} title={op.spi === null && op.sprints_avaliadas > 0 ? "Sem task alocada nesta sprint: score calculado com o restante das dimensões (avaliação do gerente, autonomia)" : undefined}>
                    <span style={{ fontFamily: ds.fontMono, fontWeight: 600, color: cor, width: 52 }}>{op.spi === null ? "—" : fmtNum(op.spi)}</span>
                    {op.spi !== null && (
                      <span aria-hidden="true" style={{ flex: 1, maxWidth: 140, height: 5, borderRadius: 3, background: "rgb(var(--ds-fg-rgb) / 0.07)", overflow: "hidden", display: "block" }}>
                        <span style={{ display: "block", width: `${Math.min(100, op.spi)}%`, height: "100%", background: cor }} />
                      </span>
                    )}
                  </span>
                  <span role="cell">{op.sprints_avaliadas}</span>
                  <span role="cell" style={{ color: op.pontos_penalizados > 0 ? ds.red : ds.muted }}>{op.pontos_penalizados ? Number(op.pontos_penalizados.toFixed(1)) : "—"}</span>
                </div>
              );
            })}
          </div>
        )}
      </PanelCard>
    </div>
  );
}
