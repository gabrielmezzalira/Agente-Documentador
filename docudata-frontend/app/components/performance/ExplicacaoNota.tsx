"use client";

import { useEffect, useState } from "react";
import { ErrorNotice } from "../ds";
import { ds, labelStyle } from "../../lib/ds";
import {
  getPerformanceTasks,
  type PerformanceExplicacao,
  type PerformanceSprintTasks,
  type TipoEventoPontos,
} from "../../lib/api";

type Janela = "sprint" | "quinzenal" | "mensal";
type Dimensao = PerformanceExplicacao["dimensoes"][number];

const NOME_DIMENSAO: Record<Dimensao["key"], string> = {
  entrega: "Entrega",
  gerente: "Gerente",
  qualidade: "Qualidade",
  autonomia: "Autonomia",
};

const TIPO_EVENTO: Record<TipoEventoPontos, string> = {
  entrega_concluida: "Concluída",
  travamento_penalidade: "Desconto por atraso (travou)",
  devolucao_penalidade: "Desconto por devolução",
  bonus_extra: "Task extra, vira bônus",
  bonus_inovacao: "Proposta de melhoria, vira bônus",
  reabertura: "Reaberta, conta na Qualidade",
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

function num(d: Record<string, unknown>, k: string): number | null {
  const v = d[k];
  return typeof v === "number" ? v : null;
}

function lista(d: Record<string, unknown>, k: string): number[] {
  const v = d[k];
  return Array.isArray(v) ? v.filter((x): x is number => typeof x === "number") : [];
}

/** A frase que diz de onde veio o valor de cada dimensão. */
function insumo(dim: Dimensao): string[] {
  const d = dim.detalhe;
  if (dim.valor == null) return ["Sem dado nesta janela. O peso dela foi dividido entre as outras dimensões."];
  if (dim.key === "entrega") {
    const linhas: string[] = [];
    if (d.modo !== "PONTOS_RELATIVO") {
      const penal = num(d, "penalizados") ?? 0;
      linhas.push(
        `${fmt(num(d, "concluidos"))} pts concluídos${penal > 0 ? ` − ${fmt(penal)} de desconto por atraso = ${fmt(num(d, "efetivos"))}` : ""} de ${fmt(num(d, "alocados"))} pts que eram da pessoa.`,
      );
    }
    const notas = lista(d, "notas_relativas");
    if (notas.length) linhas.push(`Modo Pull: nota relativa à média do time em cada sprint (${notas.map(fmt).join("; ")}), em média.`);
    return linhas;
  }
  if (dim.key === "gerente") {
    const notas = lista(d, "notas");
    return [`Média da avaliação do gerente: ${fmt(num(d, "media"))} de 5${notas.length > 1 ? ` (sprints: ${notas.map(fmt).join("; ")})` : ""}, vezes 20.`];
  }
  if (dim.key === "qualidade") {
    const linhas: string[] = [];
    const retrabalho = num(d, "retrabalho_score");
    const commit = num(d, "commit_score");
    if (retrabalho != null) linhas.push(`${fmt(num(d, "reaberturas"))} reabertura(s) em ${fmt(num(d, "tasks_concluidas"))} task(s) concluída(s): ${fmt(retrabalho)}.`);
    if (commit != null) linhas.push(`Nota média dos commits: ${fmt(num(d, "commit_media"))} de 10: ${fmt(commit)}.`);
    if (retrabalho != null && commit != null) linhas.push(`Commits pesam ${pct(num(d, "peso_commit") ?? 0.5)} e o retrabalho o resto.`);
    return linhas;
  }
  const linhas: string[] = [];
  const bloqueio = num(d, "bloqueio_score");
  const p3 = num(d, "pergunta3_score");
  if (bloqueio != null) linhas.push(`Resolveu sozinha ${fmt(num(d, "bloqueios_resolvidos"))} de ${fmt(num(d, "bloqueios_totais"))} bloqueio(s): ${fmt(bloqueio)}.`);
  else linhas.push("Nenhum bloqueio marcado na janela.");
  if (p3 != null) linhas.push(`Pergunta 3 do gerente ("destravou sozinha?"): ${lista(d, "pergunta3_notas").map(fmt).join("; ")} de 5: ${fmt(p3)}.`);
  if (bloqueio != null && p3 != null) linhas.push(`A pergunta 3 pesa ${pct(num(d, "peso_pergunta3") ?? 0.5)} e os bloqueios o resto.`);
  return linhas;
}

function Secao({ titulo, children }: { titulo: string; children: React.ReactNode }) {
  return (
    <section style={{ display: "flex", flexDirection: "column", gap: 12 }}>
      <h3 style={{ ...labelStyle, margin: 0 }}>{titulo}</h3>
      {children}
    </section>
  );
}

function Pontos({ valor }: { valor: number }) {
  const cor = valor > 0 ? ds.green : valor < 0 ? ds.red : ds.muted;
  return <span style={{ fontFamily: ds.fontMono, fontSize: 13, fontWeight: 600, color: cor, whiteSpace: "nowrap" }}>{valor === 0 ? "0" : sinal(valor)}</span>;
}

function LinhaTask({ titulo, rotulo, pontos, apagada }: { titulo: string; rotulo: string; pontos: React.ReactNode; apagada?: boolean }) {
  return (
    <li style={{ display: "grid", gridTemplateColumns: "minmax(0,1fr) auto", gap: 16, alignItems: "baseline", padding: "8px 0", borderTop: `1px solid ${ds.border}` }}>
      <span style={{ minWidth: 0 }}>
        <span style={{ fontSize: 14, color: apagada ? ds.muted : ds.text }}>{titulo}</span>
        <span style={{ display: "block", fontSize: 12.5, color: ds.muted, marginTop: 2 }}>{rotulo}</span>
      </span>
      {pontos}
    </li>
  );
}

function SprintTasks({ s }: { s: PerformanceSprintTasks }) {
  const vazio = s.itens.length === 0 && s.pendentes.length === 0 && s.ajuste_concluidos === 0;
  return (
    <div style={{ display: "flex", flexDirection: "column" }}>
      <div style={{ display: "flex", justifyContent: "space-between", gap: 12, flexWrap: "wrap", paddingBottom: 6 }}>
        <span style={{ fontSize: 14, fontWeight: 600, color: ds.white }}>{s.numero != null ? `Sprint ${s.numero}` : "Sprint"}</span>
        <span style={{ fontFamily: ds.fontMono, fontSize: 12.5, color: ds.muted }}>
          {fmt(s.concluidos)} de {fmt(s.alocados)} pts concluídos{s.penalizados > 0 ? ` · −${fmt(s.penalizados)} por atraso` : ""}
        </span>
      </div>
      {vazio ? (
        <p style={{ margin: 0, padding: "8px 0", fontSize: 13.5, color: ds.muted, borderTop: `1px solid ${ds.border}` }}>Nenhuma task da pessoa nesta sprint.</p>
      ) : (
        <ul style={{ listStyle: "none", margin: 0, padding: 0 }}>
          {s.itens.map((i, k) => (
            <LinhaTask
              key={`${i.task_id}-${i.tipo}-${k}`}
              titulo={i.titulo ?? "Task removida"}
              rotulo={TIPO_EVENTO[i.tipo] ?? i.tipo}
              pontos={<Pontos valor={i.pontos} />}
            />
          ))}
          {s.ajuste_concluidos !== 0 && (
            <LinhaTask
              titulo={s.ajuste_concluidos > 0 ? "Concluídas depois do fechamento" : "Concluídas que saíram da conta"}
              rotulo="A Entrega da última sprint acompanha o Kanban depois do fechamento"
              pontos={<Pontos valor={s.ajuste_concluidos} />}
            />
          )}
          {s.pendentes.map((p) => (
            <LinhaTask
              key={p.task_id}
              titulo={p.titulo ?? "Task"}
              rotulo="Não concluída: conta como ponto que faltou"
              pontos={<span style={{ fontFamily: ds.fontMono, fontSize: 13, color: ds.muted, whiteSpace: "nowrap" }}>{fmt(p.pontos)} pts</span>}
              apagada
            />
          ))}
        </ul>
      )}
    </div>
  );
}

export function ExplicacaoNota({
  id, explicacao, projetoId, operacionalIds, janela,
}: {
  id: string;
  explicacao: PerformanceExplicacao | null | undefined;
  projetoId: string;
  operacionalIds: string[];
  janela: Janela;
}) {
  const [sprints, setSprints] = useState<PerformanceSprintTasks[] | null>(null);
  const [erro, setErro] = useState("");
  const chaveIds = operacionalIds.join(",");

  useEffect(() => {
    if (!chaveIds) return;
    let ignore = false;
    setSprints(null);
    setErro("");
    getPerformanceTasks(projetoId, chaveIds.split(","), janela)
      .then((d) => { if (!ignore) setSprints(d); })
      .catch((e: Error) => { if (!ignore) setErro(e.message); });
    return () => { ignore = true; };
  }, [projetoId, chaveIds, janela]);

  if (!explicacao) {
    return <div id={id} style={{ padding: "0 28px 24px", color: ds.muted, fontSize: 14 }}>Detalhe indisponível para esta nota.</div>;
  }

  const { dimensoes, base, bonus, score_final } = explicacao;
  const redistribuiu = dimensoes.some((d) => d.valor == null);

  return (
    <div id={id} style={{ display: "flex", flexDirection: "column", gap: 28, padding: "24px 28px 28px", borderTop: `1px solid ${ds.border}` }}>
      <p style={{ margin: 0, fontSize: 15, color: ds.text, lineHeight: 1.6 }}>
        Média ponderada das dimensões <strong style={{ fontFamily: ds.fontMono, color: ds.white }}>{fmt(base)}</strong>
        {" "}+ bônus <strong style={{ fontFamily: ds.fontMono, color: ds.white }}>{fmt(bonus.aplicado)}</strong>
        {" "}= nota <strong style={{ fontFamily: ds.fontMono, color: ds.green }}>{fmt(score_final)}</strong>
        {explicacao.limitado_a_100 && <span style={{ color: ds.muted }}> (limitada a 100)</span>}
        <span style={{ display: "block", fontSize: 13, color: ds.muted }}>
          {explicacao.sprints === 1 ? "Conta feita sobre 1 sprint fechada." : `Conta feita sobre ${explicacao.sprints} sprints fechadas.`}
        </span>
      </p>

      <Secao titulo="Dimensões">
        <div style={{ overflowX: "auto" }}>
          <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 14 }}>
            <thead>
              <tr style={{ textAlign: "left", color: ds.muted, fontSize: 12.5 }}>
                <th scope="col" style={{ fontWeight: 500, padding: "0 12px 8px 0" }}>Dimensão</th>
                <th scope="col" style={{ fontWeight: 500, padding: "0 12px 8px", textAlign: "right" }}>Valor</th>
                <th scope="col" style={{ fontWeight: 500, padding: "0 12px 8px", textAlign: "right" }}>Peso</th>
                <th scope="col" style={{ fontWeight: 500, padding: "0 12px 8px", textAlign: "right" }}>Soma na nota</th>
                <th scope="col" style={{ fontWeight: 500, padding: "0 0 8px 12px" }}>De onde veio</th>
              </tr>
            </thead>
            <tbody>
              {dimensoes.map((d) => (
                <tr key={d.key} style={{ borderTop: `1px solid ${ds.border}`, verticalAlign: "top" }}>
                  <th scope="row" style={{ textAlign: "left", fontWeight: 600, color: ds.white, padding: "10px 12px 10px 0", whiteSpace: "nowrap" }}>{NOME_DIMENSAO[d.key]}</th>
                  <td style={{ fontFamily: ds.fontMono, textAlign: "right", padding: "10px 12px", color: d.valor == null ? ds.dim : ds.text }}>{fmt(d.valor)}</td>
                  <td style={{ fontFamily: ds.fontMono, textAlign: "right", padding: "10px 12px", color: ds.text, whiteSpace: "nowrap" }}>
                    {d.valor == null ? "—" : pct(d.peso_efetivo)}
                    {redistribuiu && d.valor != null && d.peso_efetivo !== d.peso && (
                      <span style={{ display: "block", fontSize: 11.5, color: ds.muted }}>era {pct(d.peso)}</span>
                    )}
                  </td>
                  <td style={{ fontFamily: ds.fontMono, textAlign: "right", padding: "10px 12px", color: ds.white, fontWeight: 600 }}>{fmt(d.contribuicao)}</td>
                  <td style={{ padding: "10px 0 10px 12px", color: ds.text2, lineHeight: 1.5, minWidth: 260 }}>
                    {insumo(d).map((l) => <span key={l} style={{ display: "block" }}>{l}</span>)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Secao>

      <Secao titulo="Bônus">
        <p style={{ margin: 0, fontSize: 14, color: ds.text2, lineHeight: 1.6 }}>
          {bonus.bruto === 0
            ? "Sem task extra nem proposta de melhoria aprovada na janela."
            : <>
                {fmt(bonus.pontos_extra)} pts de task extra + {fmt(bonus.pontos_inovacao)} pts de proposta de melhoria × {fmt(bonus.fator_inovacao)} = {fmt(bonus.bruto)}.
                {bonus.bruto > bonus.teto ? ` O bônus tem teto de ${fmt(bonus.teto)}, então entra ${sinal(bonus.aplicado)}.` : ` Entra ${sinal(bonus.aplicado)} (teto ${fmt(bonus.teto)}).`}
              </>}
        </p>
      </Secao>

      <Secao titulo="Tasks por sprint">
        {erro ? (
          <ErrorNotice>{erro}</ErrorNotice>
        ) : sprints == null ? (
          <p role="status" style={{ margin: 0, color: ds.muted, fontSize: 14 }}>Carregando tasks...</p>
        ) : sprints.length === 0 ? (
          <p style={{ margin: 0, color: ds.muted, fontSize: 14 }}>Nenhuma sprint fechada nesta janela.</p>
        ) : (
          <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
            {sprints.map((s) => <SprintTasks key={s.sprint_id} s={s} />)}
          </div>
        )}
      </Secao>
    </div>
  );
}
