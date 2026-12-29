"use client";

import { useEffect, useState } from "react";
import { getMetricasSpi, updateContrato, type BlocoD, type SpiPoint, type PainelData, type Project } from "../../lib/api";
import { useSomenteLeitura } from "../AuthGuard";
import { ds } from "../../lib/ds";
import { Button, ErrorNotice, Field, InfoTip, Input, ProgressBar, Select } from "../ds";
import { BigNumber, CardTextAction, Metric, Muted, PanelCard, fmtNum } from "./PanelCard";

/** Explicação de cada métrica do Painel, mostrada no "i" ao lado dela. */
const INFO = {
  tempoEscopo: "Quanto do escopo total já foi entregue, ao lado de quanto do prazo do contrato já passou. Com o escopo distribuído nas sprints, o desvio é a parte do escopo que já venceu e não foi entregue; sem isso, é o prazo consumido menos o escopo concluído. Acima da tolerância do projeto, o painel acusa desvio.",
  prazo: "Dias desde o início do projeto ÷ dias totais até o fim contratado.",
  escopo: "Funcionalidades aprovadas pelo gerente ÷ total de funcionalidades do projeto. Cada funcionalidade pesa igual.",
  atencao: "Funcionalidades em andamento há mais de 7 dias sem mudar de status. Precisam de atenção ou desbloqueio.",
  fluxo: "Como o trabalho anda: quanto está aberto agora, quanto sai por semana e quanto tempo cada funcionalidade leva.",
  wip: "Funcionalidades em andamento ou em ajuste agora. Muitas abertas ao mesmo tempo espalham o time e atrasam as entregas.",
  throughput: "Funcionalidades concluídas por semana, contando desde a criação da primeira funcionalidade do projeto.",
  cycleTime: "Tempo de uma funcionalidade entre entrar em andamento e ser concluída. Mediana: metade das funcionalidades levou até esse tempo. 85% em até: só 15% demoraram mais que isso.",
  fases: "Quanto tempo as funcionalidades passaram em cada etapa: a média e o tempo em que 85% delas já tinham saído da etapa. Clique numa etapa para ver cada funcionalidade.",
  eficiencia: "Parte do tempo de vida de uma funcionalidade em que ela esteve em andamento, na média do projeto. 100% seria uma funcionalidade que começou no dia em que foi criada e terminou sem nenhuma espera. Times reais costumam ficar entre 15% e 40%.",
};

const ROTULO_FASE: Record<string, string> = {
  nao_iniciada: "Não iniciada",
  em_andamento: "Em andamento",
  em_ajuste: "Em ajuste",
  concluida: "Concluída",
};

/** Nome legível da fase; fase desconhecida vira "Texto com espaços". */
function rotuloFase(fase: string): string {
  const conhecido = ROTULO_FASE[fase];
  if (conhecido) return conhecido;
  const texto = fase.replace(/_/g, " ");
  return texto.charAt(0).toUpperCase() + texto.slice(1);
}

/** Bloco A — Escopo concluído (e prazo consumido), com o formulário de datas do contrato. */
export function TempoEscopoCard({
  bloco, project, onSaved,
}: {
  bloco: PainelData["bloco_a"];
  project: Project;
  onSaved?: (updated: Project) => void;
}) {
  const somenteLeitura = useSomenteLeitura();
  const [editing, setEditing] = useState(false);
  const [dataInicio, setDataInicio] = useState(project.data_inicio ?? "");
  const [dataFim, setDataFim] = useState(project.data_fim_contratada ?? "");
  const [tolerancia, setTolerancia] = useState(project.tolerancia_desvio_pontos != null ? String(project.tolerancia_desvio_pontos) : "");
  const [arquetipo, setArquetipo] = useState<"padrao" | "consultoria_discovery">(project.arquetipo ?? "padrao");
  const [saving, setSaving] = useState(false);
  const [err, setErr] = useState("");

  async function handleSave(e: React.FormEvent) {
    e.preventDefault();
    if (!dataInicio || !dataFim) { setErr("Preencha as duas datas."); return; }
    setSaving(true);
    setErr("");
    try {
      const updated = await updateContrato(project.id, {
        data_inicio: dataInicio,
        data_fim_contratada: dataFim,
        tolerancia_desvio_pontos: tolerancia !== "" ? Number(tolerancia) : null,
        arquetipo,
      });
      onSaved?.(updated);
      setEditing(false);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Erro ao salvar.");
    } finally {
      setSaving(false);
    }
  }

  const action = !somenteLeitura && (editing || !bloco.sem_dados)
    ? <CardTextAction expanded={editing} onClick={() => { setEditing((v) => !v); setErr(""); }}>{editing ? "Cancelar" : "Editar"}</CardTextAction>
    : undefined;

  return (
    <PanelCard label="Escopo concluído" info={INFO.tempoEscopo} action={action}>
      {editing ? (
        <form onSubmit={handleSave} style={{ display: "flex", flexDirection: "column", gap: 14 }}>
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }}>
            <Field label="Início do projeto" htmlFor="contrato-inicio" required>
              <Input id="contrato-inicio" type="date" value={dataInicio} onChange={(e) => setDataInicio(e.target.value)} required />
            </Field>
            <Field label="Fim contratado" htmlFor="contrato-fim" required>
              <Input id="contrato-fim" type="date" value={dataFim} onChange={(e) => setDataFim(e.target.value)} required />
            </Field>
          </div>
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }}>
            <Field label="Tolerância (pontos)" htmlFor="contrato-tolerancia" hint="Opcional">
              <Input id="contrato-tolerancia" type="number" min={0} value={tolerancia} onChange={(e) => setTolerancia(e.target.value)} placeholder="ex: 5" />
            </Field>
            <Field label="Arquétipo" htmlFor="contrato-arquetipo">
              <Select id="contrato-arquetipo" value={arquetipo} onChange={(e) => setArquetipo(e.target.value as "padrao" | "consultoria_discovery")}>
                <option value="padrao">Padrão</option>
                <option value="consultoria_discovery">Consultoria / Discovery</option>
              </Select>
            </Field>
          </div>
          {err && <ErrorNotice>{err}</ErrorNotice>}
          <div>
            <Button type="submit" variant="primary" disabled={saving}>{saving ? "Salvando..." : "Salvar datas"}</Button>
          </div>
        </form>
      ) : bloco.sem_dados ? (
        <>
          {somenteLeitura ? (
            <Muted>As datas do contrato ainda não foram cadastradas, então não há como comparar prazo e escopo.</Muted>
          ) : (
            <>
              <Muted>Defina as datas do contrato para comparar o prazo consumido com o escopo aprovado pelo cliente.</Muted>
              <div>
                <Button variant="secondary" onClick={() => setEditing(true)}>Configurar datas</Button>
              </div>
            </>
          )}
        </>
      ) : (
        <>
          {/* Cartão estreito (4 por linha): o escopo é o destaque e o prazo vira contexto, sem dois números grandes lado a lado. */}
          <div style={{ display: "flex", alignItems: "baseline", gap: 12, flexWrap: "wrap" }}>
            <span style={{ fontSize: 44, fontWeight: 700, letterSpacing: "-0.03em", lineHeight: 1, color: ds.green }}>
              {fmtNum(bloco.pct_escopo_concluido ?? 0)}%
            </span>
            <span style={{ fontSize: 13, color: ds.muted, display: "inline-flex", alignItems: "center", gap: 6 }}>
              do escopo total <InfoTip text={INFO.escopo} />
            </span>
          </div>
          <span style={{ fontSize: 13, color: ds.text2, display: "inline-flex", alignItems: "center", gap: 6 }}>
            {fmtNum(bloco.pct_prazo_consumido ?? 0)}% do prazo consumido <InfoTip text={INFO.prazo} />
          </span>
          <div
            role="img"
            aria-label={`Escopo concluído ${fmtNum(bloco.pct_escopo_concluido ?? 0)}% e prazo consumido ${fmtNum(bloco.pct_prazo_consumido ?? 0)}%`}
            style={{ position: "relative", height: 8, borderRadius: 999, background: "rgb(var(--ds-fg-rgb) / 0.08)" }}
          >
            <span style={{ position: "absolute", left: 0, top: 0, bottom: 0, width: `${Math.min(100, bloco.pct_escopo_concluido ?? 0)}%`, borderRadius: "inherit", background: ds.greenFill }} />
            <span style={{ position: "absolute", top: -4, bottom: -4, width: 2, borderRadius: 2, background: ds.amber, left: `${Math.min(100, bloco.pct_prazo_consumido ?? 0)}%` }} />
          </div>
          {bloco.desvio_detectado ? (
            <p role="status" style={{ margin: 0, display: "flex", alignItems: "center", gap: 8, fontSize: 13, color: ds.amber }}>
              <span aria-hidden="true" style={{ width: 6, height: 6, borderRadius: "50%", background: ds.amber }} />
              {bloco.ritmo?.previstas
                ? `${fmtNum(bloco.desvio_pontos ?? 0)}% do escopo vencido e não entregue, acima da tolerância`
                : `Desvio de ${bloco.desvio_pontos} pts acima da tolerância`}
            </p>
          ) : (
            <Muted small>{bloco.ritmo?.previstas ? "Entregas vencidas dentro da tolerância." : "Prazo e escopo dentro da tolerância."}</Muted>
          )}
        </>
      )}
    </PanelCard>
  );
}

/** Bloco B — Itens em atenção (funcionalidades travadas). */
export function ItensAtencaoCard({ bloco }: { bloco: PainelData["bloco_b"] }) {
  const n = bloco.travadas.length;
  return (
    <PanelCard label="Itens em atenção" info={INFO.atencao}>
      <BigNumber value={n} unit={n === 1 ? "travada" : "travadas"} color={n === 0 ? ds.green : ds.red} />
      {n === 0 ? (
        <Muted>Nenhuma funcionalidade travada.</Muted>
      ) : (
        <div style={{ display: "flex", flexDirection: "column" }}>
          {bloco.travadas.map((f, i) => (
            <div key={f.id} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, padding: "10px 0", borderTop: i > 0 ? `1px solid ${ds.border}` : "none" }}>
              <span style={{ fontSize: 14, fontWeight: 500, color: ds.white }}>{f.titulo}</span>
              <span style={{ fontFamily: ds.fontMono, fontSize: 12, color: ds.red, flexShrink: 0 }}>{f.dias} dias</span>
            </div>
          ))}
        </div>
      )}
    </PanelCard>
  );
}

/** Bloco C — Métricas de fluxo (WIP, throughput e cycle time). */
export function MetricasFluxoCard({ bloco }: { bloco: PainelData["bloco_c"] }) {
  return (
    <PanelCard label="Métricas de fluxo" info={INFO.fluxo}>
      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 20 }}>
        <Metric caption="WIP agora" info={INFO.wip} value={bloco.wip} unit="funcionalidades" />
        <Metric caption="Throughput" info={INFO.throughput} value={fmtNum(bloco.throughput_por_semana ?? 0)} unit="/ semana" />
      </div>
      <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
        <Muted small>
          {bloco.total_concluidas === 0
            ? "Nenhuma funcionalidade concluída · cycle time indisponível"
            : bloco.cycle_time_p50_dias == null
              ? `${bloco.total_concluidas} concluída${bloco.total_concluidas === 1 ? "" : "s"} · cycle time indisponível (sem registro de quando entraram em andamento)`
              : `Cycle time: mediana ${fmtNum(bloco.cycle_time_p50_dias)} dias · 85% em até ${fmtNum(bloco.cycle_time_p85_dias)} dias`}
        </Muted>
        <InfoTip text={INFO.cycleTime} align="left" />
      </div>
    </PanelCard>
  );
}

/** Bloco D — Tempo por fase e eficiência de fluxo. */
export function TempoPorFaseCard({ bloco }: { bloco: BlocoD }) {
  const [expandedFase, setExpandedFase] = useState<string | null>(null);
  const fases = Object.entries(bloco.fases_resumo);
  const eficiencia = bloco.eficiencia_fluxo_pct;

  return (
    <PanelCard label="Tempo por fase" info={INFO.fases}>
      <Metric caption="Eficiência de fluxo" info={INFO.eficiencia} value={eficiencia != null ? `${fmtNum(eficiencia)}%` : "—"} color={ds.green} />
      {eficiencia != null && <ProgressBar pct={eficiencia} label="Eficiência de fluxo" />}
      {fases.length === 0 ? (
        <Muted small>Sem transições de status registradas ainda.</Muted>
      ) : (
        <div style={{ display: "flex", flexDirection: "column" }}>
          {fases.map(([fase, resumo]) => {
            const aberta = expandedFase === fase;
            const detalhes = bloco.detalhe_por_funcionalidade.filter((d) => d.tempos_por_fase[fase] != null);
            return (
              <div key={fase} style={{ borderTop: `1px solid ${ds.border}` }}>
                <button
                  type="button"
                  className="ds-row-link"
                  aria-expanded={aberta}
                  onClick={() => setExpandedFase(aberta ? null : fase)}
                  style={{
                    width: "100%", display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12,
                    padding: "12px 0", background: "none", border: "none", cursor: "pointer", fontFamily: "inherit", fontSize: 13, textAlign: "left",
                  }}
                >
                  <span style={{ color: ds.white }}>{rotuloFase(fase)}</span>
                  <span style={{ color: ds.text2 }}>
                    média {fmtNum(resumo.media_dias)} dias · 85% em até {fmtNum(resumo.p85_dias)} dias <span aria-hidden="true" style={{ color: ds.muted }}>{aberta ? "▴" : "▾"}</span>
                  </span>
                </button>
                {aberta && (
                  <div style={{ padding: "0 0 12px", display: "flex", flexDirection: "column", gap: 6 }}>
                    {detalhes.length === 0 ? (
                      <Muted small>Sem dados de duração para esta fase.</Muted>
                    ) : detalhes.map((d) => (
                      <div key={d.id} style={{ display: "flex", justifyContent: "space-between", gap: 12, fontSize: 12.5 }}>
                        <span style={{ color: ds.text2 }}>{d.titulo}</span>
                        <span style={{ fontFamily: ds.fontMono, color: ds.muted }}>{fmtNum(d.tempos_por_fase[fase])} dias</span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </PanelCard>
  );
}

const INFO_SPI = "Para a gestão interna: pontos realizados ÷ pontos previstos na sprint (a foto do início da sprint mais o que surgiu depois). Reinicia a cada sprint. Abaixo de 0,7 é crítico; de 0,7 a 0,9, atenção.";

const INFO_COMBINADO = "Para o cliente: das funcionalidades cuja sprint alvo já passou, quantas foram entregues (concluídas e aprovadas pelo gerente). Vai de 0 a 1 e não reinicia a cada sprint: a sprint em andamento só é cobrada quando a próxima começar. Entregar adiantado não compensa um atraso. Abaixo de 0,7 é crítico; de 0,7 a 0,9, atenção.";

const corDoIndice = (v: number | null) => (v == null ? ds.muted : v < 0.7 ? ds.red : v < 0.9 ? ds.amber : ds.green);
const tomDoIndice = (v: number | null): "green" | "amber" | "red" => (v == null || v >= 0.9 ? "green" : v >= 0.7 ? "amber" : "red");
const fmtIndice = (v: number) => v.toLocaleString("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

/** No ritmo do combinado · o número para o cliente, contra o planejamento do escopo por sprint. */
export function RitmoCombinadoCard({ ritmo }: { ritmo: PainelData["bloco_a"]["ritmo"] }) {
  const indice = ritmo?.indice ?? null;
  return (
    <PanelCard label="No ritmo do combinado" info={INFO_COMBINADO}>
      {ritmo == null ? (
        <Muted>Distribua o escopo nas sprints (sprint alvo) e inicie a primeira para medir o ritmo.</Muted>
      ) : indice == null ? (
        <Muted>
          Sprint {ritmo.sprint_atual} em andamento: nenhuma entrega venceu ainda. O ritmo começa a contar quando a próxima sprint iniciar.
          {ritmo.adiantadas > 0 && ` ${ritmo.adiantadas} já entregue${ritmo.adiantadas > 1 ? "s" : ""} adiantado.`}
        </Muted>
      ) : (
        <>
          <div style={{ display: "flex", alignItems: "baseline", gap: 12 }}>
            <span style={{ fontSize: 44, fontWeight: 700, letterSpacing: "-0.03em", lineHeight: 1, color: corDoIndice(indice) }}>{fmtIndice(indice)}</span>
            <span style={{ fontSize: 13, color: ds.muted }}>{indice >= 0.9 ? "no combinado" : indice >= 0.7 ? "atenção" : "atrasado"}</span>
          </div>
          <ProgressBar pct={indice * 100} tone={tomDoIndice(indice)} label="No ritmo do combinado" />
          <Muted small>
            {ritmo.entregues} de {ritmo.previstas} entregáveis previstos até a sprint {ritmo.sprint_atual - 1}
            {ritmo.adiantadas > 0 ? ` · +${ritmo.adiantadas} adiantado${ritmo.adiantadas > 1 ? "s" : ""}` : ""}
          </Muted>
        </>
      )}
    </PanelCard>
  );
}

/** Como as sprints anteriores terminaram (retrato do fechamento quando existe). */
export function SpiAnteriores({ pontos }: { pontos: SpiPoint[] }) {
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 6, borderTop: `1px solid ${ds.border}`, paddingTop: 12 }}>
      <span style={{ fontSize: 12, color: ds.muted }}>Sprints anteriores · como terminaram</span>
      <ul style={{ listStyle: "none", margin: 0, padding: 0, display: "flex", flexDirection: "column", gap: 4 }}>
        {pontos.map((p) => (
          <li key={p.sprint_numero} style={{ display: "flex", alignItems: "baseline", gap: 10, fontSize: 13 }}>
            <span style={{ color: ds.text2, minWidth: 64 }}>Sprint {p.sprint_numero}</span>
            <span style={{ fontWeight: 700, color: corDoIndice(p.spi), minWidth: 40 }}>{fmtIndice(p.spi as number)}</span>
            <span style={{ color: ds.muted }}>
              {fmtNum(p.pontos_realizados)}/{fmtNum(p.pontos_previstos)} pts{p.fechada && !p.retrato ? " · recalculado" : ""}
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** SPI da sprint mais recente com pontos previstos (gestão interna). */
export function RitmoSpiCard({ projectId }: { projectId: string }) {
  const [pontos, setPontos] = useState<SpiPoint[] | null>(null);
  useEffect(() => {
    getMetricasSpi(projectId).then(setPontos).catch(() => setPontos([]));
  }, [projectId]);

  const comPrevisto = (pontos ?? []).filter((p) => p.spi != null && (p.pontos_previstos ?? 0) > 0);
  // A sprint em curso é a mais recente ainda não fechada; sem ela, a última com SPI.
  const atual = [...comPrevisto].reverse().find((p) => !p.fechada) ?? comPrevisto[comPrevisto.length - 1];
  const anteriores = comPrevisto.filter((p) => p !== atual && p.sprint_numero < (atual?.sprint_numero ?? 0)).reverse();
  const spi = atual?.spi ?? null;
  const cor = corDoIndice(spi);
  const tom = tomDoIndice(spi);

  return (
    <PanelCard label="SPI da sprint · gestão" info={INFO_SPI}>
      {pontos == null ? (
        <Muted>Carregando…</Muted>
      ) : atual == null ? (
        <Muted>Ainda não há sprint com pontos previstos para calcular o ritmo.</Muted>
      ) : (
        <>
          <div style={{ display: "flex", alignItems: "baseline", gap: 12 }}>
            <span style={{ fontSize: 44, fontWeight: 700, letterSpacing: "-0.03em", lineHeight: 1, color: cor }}>{fmtIndice(spi as number)}</span>
            <span style={{ fontSize: 13, color: ds.muted }}>sprint {atual.sprint_numero}</span>
          </div>
          <ProgressBar pct={Math.min(100, (spi as number) * 100)} tone={tom} label="SPI da sprint" />
          <Muted small>{fmtNum(atual.pontos_realizados)} de {fmtNum(atual.pontos_previstos)} pontos · crítico abaixo de 0,7</Muted>
          {anteriores.length > 0 && <SpiAnteriores pontos={anteriores} />}
        </>
      )}
    </PanelCard>
  );
}
