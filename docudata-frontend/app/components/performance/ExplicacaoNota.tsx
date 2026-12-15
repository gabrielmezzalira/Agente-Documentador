"use client";

import { useEffect, useState } from "react";
import { Chip, ErrorNotice } from "../ds";
import { ds, labelStyle } from "../../lib/ds";
import { CAMPOS_RESPOSTA, ROTULO_NAO_SE_APLICOU, perguntas } from "../../lib/perguntasAvaliacao";
import {
  getPerformanceHistorico,
  type EventoHistorico,
  type PerformanceExplicacao,
  type PerformanceHistorico,
  type ReguaNota,
} from "../../lib/api";

type Dimensao = PerformanceExplicacao["dimensoes"][number];
type Metrica = Dimensao["key"] | "bonus";

const NOME: Record<Metrica, string> = {
  entrega: "Entrega",
  gerente: "Gerente",
  qualidade: "Qualidade",
  autonomia: "Autonomia",
  bonus: "Bônus",
};

function fmt(n: number | null | undefined): string {
  if (n == null) return "—";
  return n.toLocaleString("pt-BR", { maximumFractionDigits: 2 });
}

function pct(n: number): string {
  return `${(n * 100).toLocaleString("pt-BR", { maximumFractionDigits: 1 })}%`;
}

function sinal(n: number): string {
  return n > 0 ? `+${fmt(n)}` : fmt(n);
}

function data(iso: string | null, comHora = true): string {
  if (!iso) return "";
  return new Date(iso).toLocaleString("pt-BR", {
    day: "2-digit", month: "2-digit", ...(comHora ? { hour: "2-digit", minute: "2-digit" } : {}),
  });
}

function num(d: Record<string, unknown>, k: string): number | null {
  const v = d[k];
  return typeof v === "number" ? v : null;
}

function lista(d: Record<string, unknown>, k: string): number[] {
  const v = d[k];
  return Array.isArray(v) ? v.filter((x): x is number => typeof x === "number") : [];
}

/** Sprint fechada na régua 2 (extras na Entrega, teto fixo). */
function regua2(regua: ReguaNota | undefined): boolean {
  return (regua?.versao ?? 1) >= 2;
}

function rotuloRegua(regua: ReguaNota | undefined): string {
  if (!regua) return "Visão A, na conta antiga (sprint fechada antes da régua nova)";
  if (regua.tipo === "B") {
    return regua2(regua) ? "Visão B · só o que foi entregue" : "Visão B · só o que foi entregue (sprint fechada antes da régua nova)";
  }
  return "Visão A · gerente, entrega e qualidade";
}

/** A conta da métrica escolhida, em frases. Sem `regua`, é a conta antiga (visão A de sprint da régua 1). */
function conta(dim: Dimensao, regua: ReguaNota | undefined): string[] {
  const d = dim.detalhe;
  if (dim.valor == null) return ["Sem dado nesta sprint. O peso desta métrica foi dividido entre as outras."];
  if (dim.key === "entrega") {
    const linhas: string[] = [];
    if (regua2(regua)) linhas.push("Tasks extras concluídas contam como qualquer task, e a nota relativa tem teto de 1,5 × a média do time.");
    else if (regua) linhas.push("Sprint fechada antes da régua nova: a Entrega guardada não inclui as tasks extras.");
    if (d.modo !== "PONTOS_RELATIVO") {
      const penal = num(d, "penalizados") ?? 0;
      const volume = num(d, "nota_volume");
      const pontos = volume != null ? num(d, "nota_pontos") : dim.valor;
      linhas.push(
        `Pontos: ${fmt(num(d, "concluidos"))} pts concluídos${penal > 0 ? ` − ${fmt(penal)} de desconto por atraso = ${fmt(num(d, "efetivos"))}` : ""} de ${fmt(num(d, "alocados"))} pts que eram da pessoa = ${fmt(pontos)}.`,
      );
      if (volume != null) {
        linhas.push(`Volume: ${fmt(num(d, "tasks_concluidas"))} de ${fmt(num(d, "tasks_alocadas"))} tasks concluídas, cada uma valendo 1 = ${fmt(volume)}.`);
        linhas.push(`Pontos e volume valem metade cada: ${fmt(dim.valor)}.`);
      }
    }
    const notas = lista(d, "notas_relativas");
    if (notas.length) {
      const comVolume = lista(d, "denominadores_tasks").length > 0;
      linhas.push(
        comVolume
          ? `Modo Pull: em cada sprint, metade pelos pontos e metade pelo número de tasks, os dois comparados à média do time (${notas.map(fmt).join("; ")}), em média.`
          : `Modo Pull: nota relativa à média do time em cada sprint (${notas.map(fmt).join("; ")}), em média.`,
      );
    }
    return linhas;
  }
  if (dim.key === "gerente") {
    if (regua) {
      return [`Média das perguntas que o gerente respondeu, incluindo a 3 (destravou sozinha); "${ROTULO_NAO_SE_APLICOU.toLowerCase()}" fica fora: ${fmt(num(d, "media"))} de 5, vezes 20 = ${fmt(dim.valor)}.`];
    }
    return [`Média das perguntas do gerente, sem a 3 (que conta em Autonomia): ${fmt(num(d, "media"))} de 5, vezes 20 = ${fmt(dim.valor)}.`];
  }
  if (dim.key === "qualidade") {
    const linhas: string[] = [];
    const retrabalho = num(d, "retrabalho_score");
    const commit = num(d, "commit_score");
    linhas.push(
      retrabalho != null
        ? `Retrabalho: ${fmt(num(d, "reaberturas"))} reabertura(s) em ${fmt(num(d, "tasks_concluidas"))} task(s) concluída(s) no fechamento = ${fmt(retrabalho)}.`
        : "Retrabalho: nenhuma task estava concluída no fechamento, então essa parte ficou de fora.",
    );
    if (regua) {
      linhas.push("A nota dos commits não entra na Qualidade nesta régua: ela não separava ninguém.");
      return linhas;
    }
    linhas.push(
      commit != null
        ? `Commits: nota média ${fmt(num(d, "commit_media"))} de 10 = ${fmt(commit)}.`
        : "Commits: nenhum commit avaliado no período, então essa parte ficou de fora.",
    );
    if (retrabalho != null && commit != null) linhas.push(`Commits pesam ${pct(num(d, "peso_commit") ?? 0.5)} e retrabalho o resto: ${fmt(dim.valor)}.`);
    return linhas;
  }
  const linhas: string[] = [];
  const bloqueio = num(d, "bloqueio_score");
  const p3 = num(d, "pergunta3_score");
  linhas.push(
    bloqueio != null
      ? `Bloqueios: resolveu sozinha ${fmt(num(d, "bloqueios_resolvidos"))} de ${fmt(num(d, "bloqueios_totais"))} = ${fmt(bloqueio)}.`
      : "Bloqueios: nenhum bloqueio na sprint, então essa parte ficou de fora.",
  );
  linhas.push(
    p3 != null
      ? `Pergunta 3 do gerente: ${lista(d, "pergunta3_notas").map(fmt).join("; ")} de 5, vezes 20 = ${fmt(p3)}.`
      : "Pergunta 3 do gerente: sem resposta na sprint.",
  );
  if (bloqueio != null && p3 != null) linhas.push(`A pergunta 3 pesa ${pct(num(d, "peso_pergunta3") ?? 0.5)} e os bloqueios o resto: ${fmt(dim.valor)}.`);
  return linhas;
}

function contaBonus(b: PerformanceExplicacao["bonus"], regua: ReguaNota | undefined): string[] {
  if (regua?.tipo === "B") return ["A visão B não tem bônus."];
  if (regua) {
    if (b.bruto === 0) return ["Sem proposta de melhoria aprovada na sprint. Task extra conta na Entrega, não no bônus."];
    return [
      `${fmt(b.pontos_inovacao)} pts de proposta de melhoria × ${fmt(b.fator_inovacao)} = ${fmt(b.bruto)}. Task extra conta na Entrega, não no bônus.`,
      b.bruto > b.teto ? `O bônus tem teto de ${fmt(b.teto)}, então entra ${sinal(b.aplicado)} na nota.` : `Entra ${sinal(b.aplicado)} na nota (teto ${fmt(b.teto)}).`,
    ];
  }
  if (b.bruto === 0) return ["Sem task extra nem proposta de melhoria aprovada na sprint."];
  return [
    `${fmt(b.pontos_extra)} pts de task extra + ${fmt(b.pontos_inovacao)} pts de proposta de melhoria × ${fmt(b.fator_inovacao)} = ${fmt(b.bruto)}.`,
    b.bruto > b.teto ? `O bônus tem teto de ${fmt(b.teto)}, então entra ${sinal(b.aplicado)} na nota.` : `Entra ${sinal(b.aplicado)} na nota (teto ${fmt(b.teto)}).`,
  ];
}

function MetricaTile({ nome, valor, sub, ativo, onClick, controla }: {
  nome: string; valor: string; sub: string; ativo: boolean; onClick: () => void; controla: string;
}) {
  return (
    <button
      type="button"
      className="ds-perf-metrica"
      aria-pressed={ativo}
      aria-controls={controla}
      onClick={onClick}
      style={{
        display: "flex", flexDirection: "column", alignItems: "flex-start", gap: 6, padding: "14px 16px",
        borderRadius: 12, cursor: "pointer", textAlign: "left", font: "inherit", color: "inherit",
        background: ativo ? ds.greenSoft : ds.inner,
        border: `1px solid ${ativo ? ds.greenLine : ds.innerBorder}`,
      }}
    >
      <span style={labelStyle}>{nome}</span>
      <span style={{ fontFamily: ds.fontMono, fontSize: 22, fontWeight: 600, color: ativo ? ds.green : ds.white }}>{valor}</span>
      <span style={{ fontSize: 12.5, color: ds.muted }}>{sub}</span>
    </button>
  );
}

function Efeito({ ev }: { ev: EventoHistorico }) {
  if (!ev.efeito) return null;
  const cor = !ev.conta ? ds.muted : ev.tom === "pos" ? ds.green : ev.tom === "neg" ? ds.red : ds.text2;
  return (
    <span style={{ fontFamily: ds.fontMono, fontSize: 13, fontWeight: 600, color: cor, whiteSpace: "nowrap", textDecoration: ev.conta ? undefined : "line-through" }}>
      {ev.efeito}
    </span>
  );
}

function Respostas({ respostas, modo }: { respostas: Record<string, number | null>; modo: "ATRIBUICAO" | "PULL" }) {
  const textos = perguntas(modo);
  return (
    <ol style={{ margin: "8px 0 0", padding: 0, listStyle: "none", display: "flex", flexDirection: "column", gap: 4 }}>
      {CAMPOS_RESPOSTA.map((campo, i) => (
        <li key={campo} style={{ display: "grid", gridTemplateColumns: "minmax(0,1fr) auto", gap: 12, fontSize: 13, color: ds.text2 }}>
          <span>{i + 1}. {textos[i]}</span>
          <span style={{ fontFamily: ds.fontMono, color: ds.white }}>
            {respostas[campo] == null ? ROTULO_NAO_SE_APLICOU.toLowerCase() : `${respostas[campo]} de 5`}
          </span>
        </li>
      ))}
    </ol>
  );
}

function LinhaEvento({ ev, modo }: { ev: EventoHistorico; modo: "ATRIBUICAO" | "PULL" }) {
  return (
    <li style={{ display: "grid", gridTemplateColumns: "92px minmax(0,1fr) auto", gap: 16, alignItems: "baseline", padding: "10px 0", borderTop: `1px solid ${ds.border}` }}>
      <span style={{ fontFamily: ds.fontMono, fontSize: 12.5, color: ds.muted }}>{ev.quando ? data(ev.quando) : "fim da sprint"}</span>
      <span style={{ minWidth: 0 }}>
        <span style={{ fontSize: 14, fontWeight: 500, color: ev.conta ? ds.white : ds.muted }}>{ev.titulo}</span>
        <span style={{ display: "block", fontSize: 13, color: ds.text2, marginTop: 2 }}>{ev.o_que}</span>
        {ev.nota && <span style={{ display: "block", fontSize: 12.5, color: ds.muted, marginTop: 2 }}>{ev.nota}</span>}
        {!ev.conta && <span style={{ display: "inline-block", marginTop: 6 }}><Chip tone="amber">Não entrou na conta</Chip></span>}
        {ev.respostas && <Respostas respostas={ev.respostas} modo={modo} />}
      </span>
      <Efeito ev={ev} />
    </li>
  );
}

function LinhaDoTempo({ historico, metrica }: { historico: PerformanceHistorico; metrica: Metrica }) {
  const eventos = historico[metrica];
  if (historico.sprints.length === 0) return <p style={{ margin: 0, color: ds.muted, fontSize: 14 }}>Sprint sem registro fechado.</p>;
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
      {historico.sprints.map((s) => {
        const daSprint = eventos.filter((e) => e.sprint_id === s.sprint_id);
        return (
          <div key={s.sprint_id}>
            <div style={{ display: "flex", justifyContent: "space-between", gap: 12, flexWrap: "wrap", paddingBottom: 6 }}>
              <span style={{ fontSize: 14, fontWeight: 600, color: ds.white }}>{s.numero != null ? `Sprint ${s.numero}` : "Sprint"}</span>
              <span style={{ fontFamily: ds.fontMono, fontSize: 12.5, color: ds.muted }}>
                {s.inicio ? `${data(s.inicio, false)} a ` : "até "}{data(s.fim, false)}
              </span>
            </div>
            {daSprint.length === 0 ? (
              <p style={{ margin: 0, padding: "10px 0", fontSize: 13.5, color: ds.muted, borderTop: `1px solid ${ds.border}` }}>Nada registrado nesta sprint.</p>
            ) : (
              <ul style={{ listStyle: "none", margin: 0, padding: 0 }}>
                {daSprint.map((ev, i) => <LinhaEvento key={`${ev.titulo}-${ev.o_que}-${ev.quando}-${i}`} ev={ev} modo={s.modo_trabalho} />)}
              </ul>
            )}
          </div>
        );
      })}
    </div>
  );
}

export function ExplicacaoNota({
  id, explicacao, projetoId, operacionalIds, sprintId,
}: {
  id: string;
  explicacao: PerformanceExplicacao | null | undefined;
  projetoId: string;
  operacionalIds: string[];
  sprintId: string;
}) {
  const [historico, setHistorico] = useState<PerformanceHistorico | null>(null);
  const [erro, setErro] = useState("");
  const [metrica, setMetrica] = useState<Metrica | null>(null);
  const chaveIds = operacionalIds.join(",");
  const painelId = `${id}-metrica`;
  const visao = explicacao?.regua?.tipo ?? "A";

  useEffect(() => {
    if (!chaveIds) return;
    let ignore = false;
    setHistorico(null);
    setErro("");
    getPerformanceHistorico(projetoId, chaveIds.split(","), sprintId, visao)
      .then((d) => { if (!ignore) setHistorico(d); })
      .catch((e: Error) => { if (!ignore) setErro(e.message); });
    return () => { ignore = true; };
  }, [projetoId, chaveIds, sprintId, visao]);

  if (!explicacao) {
    return <div id={id} style={{ padding: "0 28px 24px", color: ds.muted, fontSize: 14 }}>Detalhe indisponível para esta nota.</div>;
  }

  const { dimensoes, base, bonus, score_final, regua } = explicacao;
  const dimSel = metrica && metrica !== "bonus" ? dimensoes.find((d) => d.key === metrica) : undefined;
  const linhasConta = metrica === "bonus" ? contaBonus(bonus, regua) : dimSel ? conta(dimSel, regua) : [];

  return (
    <div id={id} style={{ display: "flex", flexDirection: "column", gap: 24, padding: "24px 28px 28px", borderTop: `1px solid ${ds.border}` }}>
      <p style={{ margin: 0, fontSize: 15, color: ds.text, lineHeight: 1.6 }}>
        Média ponderada das métricas <strong style={{ fontFamily: ds.fontMono, color: ds.white }}>{fmt(base)}</strong>
        {" "}+ bônus <strong style={{ fontFamily: ds.fontMono, color: ds.white }}>{fmt(bonus.aplicado)}</strong>
        {" "}= nota <strong style={{ fontFamily: ds.fontMono, color: ds.green }}>{fmt(score_final)}</strong>
        {explicacao.limitado_a_100 && <span style={{ color: ds.muted }}> (limitada a 100)</span>}
        <span style={{ display: "block", fontSize: 13, color: ds.muted }}>
          {rotuloRegua(regua)}. Escolha uma métrica para ver tudo que aconteceu e quando.
        </span>
      </p>

      <div className="ds-perf-metricas" style={{ display: "grid", gridTemplateColumns: `repeat(${dimensoes.length + 1}, minmax(0, 1fr))`, gap: 12 }}>
        {dimensoes.map((d) => (
          <MetricaTile
            key={d.key}
            nome={NOME[d.key]}
            valor={fmt(d.valor)}
            sub={d.valor == null ? "sem dado" : `peso ${pct(d.peso_efetivo)} · soma ${fmt(d.contribuicao)}`}
            ativo={metrica === d.key}
            controla={painelId}
            onClick={() => setMetrica((m) => (m === d.key ? null : d.key))}
          />
        ))}
        <MetricaTile
          nome={NOME.bonus}
          valor={sinal(bonus.aplicado)}
          sub={`teto ${fmt(bonus.teto)}`}
          ativo={metrica === "bonus"}
          controla={painelId}
          onClick={() => setMetrica((m) => (m === "bonus" ? null : "bonus"))}
        />
      </div>

      {metrica && (
        <section id={painelId} aria-label={`Histórico de ${NOME[metrica]}`} style={{ display: "flex", flexDirection: "column", gap: 16 }}>
          <div style={{ display: "flex", flexDirection: "column", gap: 4, padding: "14px 16px", borderRadius: 12, background: ds.inner, border: `1px solid ${ds.innerBorder}` }}>
            <span style={labelStyle}>Como chegou em {metrica === "bonus" ? sinal(bonus.aplicado) : fmt(dimSel?.valor)}</span>
            {linhasConta.map((l) => <span key={l} style={{ fontSize: 14, color: ds.text2, lineHeight: 1.5 }}>{l}</span>)}
          </div>
          {erro ? (
            <ErrorNotice>{erro}</ErrorNotice>
          ) : historico == null ? (
            <p role="status" style={{ margin: 0, color: ds.muted, fontSize: 14 }}>Carregando o que aconteceu...</p>
          ) : (
            <LinhaDoTempo historico={historico} metrica={metrica} />
          )}
        </section>
      )}
    </div>
  );
}
