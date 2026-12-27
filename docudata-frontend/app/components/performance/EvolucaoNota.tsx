"use client";

import { ds, labelStyle } from "../../lib/ds";
import { evolucaoDe, textoVariacao, type PontoEvolucao } from "../../lib/filtrosDashboard";
import type { PerformanceProjeto, ReguaPerformance } from "../../lib/api";

function fmt(n: number): string {
  return n.toLocaleString("pt-BR", { maximumFractionDigits: 2 });
}

const nomeSprint = (p: PontoEvolucao) => (p.numero != null ? `Sprint ${p.numero}` : "Sprint sem número");

const ALTURA = 112;
const y = (nota: number) => 20 + (1 - Math.max(0, Math.min(100, nota)) / 100) * 64;

/** Linha das notas (0 a 100). Coordenadas em % para caber na largura sem encolher o texto. */
function Grafico({ pontos }: { pontos: PontoEvolucao[] }) {
  const x = (i: number) => `${((i + 0.5) / pontos.length) * 100}%`;
  // Com muitas sprints os rótulos se encostariam no celular: pula alguns, sempre com a última à mostra.
  const passo = Math.ceil(pontos.length / 8);
  const rotulado = (i: number) => (pontos.length - 1 - i) % passo === 0;
  const resumo = pontos.map((p) => `${nomeSprint(p)}: ${p.nota != null ? fmt(p.nota) : "sem nota"}`).join("; ");
  return (
    <svg role="img" aria-label={`Evolução da nota. ${resumo}`} width="100%" height={ALTURA} style={{ display: "block", fontFamily: ds.fontMono }}>
      {pontos.map((p, i) => {
        const antes = pontos[i - 1];
        // Só liga duas sprints seguidas, com nota e na mesma regra.
        return antes?.nota != null && p.nota != null && !p.regraDiferente
          ? <line key={`l-${p.sprint_id}`} x1={x(i - 1)} y1={y(antes.nota)} x2={x(i)} y2={y(p.nota)} stroke={ds.green} strokeWidth={2} />
          : null;
      })}
      {pontos.map((p, i) => (
        <g key={p.sprint_id}>
          {p.nota != null && <circle cx={x(i)} cy={y(p.nota)} r={3.5} fill={ds.green} />}
          {rotulado(i) && <text x={x(i)} y={p.nota != null ? y(p.nota) - 8 : 56} textAnchor="middle" fontSize={11} fill={p.nota != null ? ds.white : ds.dim}>
            {p.nota != null ? p.nota.toLocaleString("pt-BR", { maximumFractionDigits: 1 }) : "—"}
          </text>}
          {rotulado(i) && <text x={x(i)} y={ALTURA - 6} textAnchor="middle" fontSize={11} fill={ds.muted}>{p.numero != null ? `S${p.numero}` : "S?"}</text>}
        </g>
      ))}
    </svg>
  );
}

export default function EvolucaoNota({ id, projeto, email, visao }: {
  id: string; projeto: PerformanceProjeto; email: string; visao: ReguaPerformance;
}) {
  const pontos = evolucaoDe(projeto.sprints, email);
  const comNota = pontos.filter((p) => p.nota != null).length;
  return (
    <div id={id} style={{ display: "flex", flexDirection: "column", gap: 12, padding: "20px clamp(14px, 4vw, 28px) 24px", borderTop: `1px solid ${ds.border}` }}>
      <span style={labelStyle}>Evolução da nota · Visão {visao}</span>
      {comNota < 2 && <p style={{ margin: 0, fontSize: 14, color: ds.muted }}>Ainda não há o que comparar: só há nota em uma sprint.</p>}
      <Grafico pontos={pontos} />
      <ul style={{ listStyle: "none", margin: 0, padding: 0 }}>
        {pontos.map((p) => (
          <li key={p.sprint_id} style={{ display: "flex", flexWrap: "wrap", gap: 12, alignItems: "baseline", padding: "8px 0", borderTop: `1px solid ${ds.border}`, fontSize: 14, color: ds.text2 }}>
            <span style={{ flex: "1 1 120px" }}>{nomeSprint(p)}</span>
            <span style={{ fontFamily: ds.fontMono, fontWeight: 600, color: p.nota != null ? ds.white : ds.dim }}>{p.nota != null ? fmt(p.nota) : "sem nota"}</span>
            <span style={{ minWidth: 104, textAlign: "right", fontFamily: ds.fontMono, fontSize: 13, color: p.variacao == null || p.variacao === 0 ? ds.muted : p.variacao > 0 ? ds.green : ds.red }}>
              {p.regraDiferente ? "regra diferente" : p.variacao != null ? textoVariacao(p.variacao) : ""}
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}
