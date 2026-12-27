"use client";

import { ds, labelStyle } from "../../lib/ds";
import { evolucaoDe, textoVariacao, type PontoEvolucao } from "../../lib/filtrosDashboard";
import type { PerformanceProjeto, ReguaPerformance } from "../../lib/api";

function fmt(n: number): string {
  return n.toLocaleString("pt-BR", { maximumFractionDigits: 2 });
}

const nomeSprint = (p: PontoEvolucao) => (p.numero != null ? `Sprint ${p.numero}` : "Sprint sem número");

const ALTURA_BARRA = 120; // altura de uma nota 100

/** Barras das notas (0 a 100), em HTML para caber na largura sem encolher o texto. */
function Grafico({ pontos }: { pontos: PontoEvolucao[] }) {
  // Com muitas sprints os rótulos se encostariam no celular: pula alguns, sempre com a última à mostra.
  const passo = Math.ceil(pontos.length / 8);
  const rotulado = (i: number) => (pontos.length - 1 - i) % passo === 0;
  const resumo = pontos.map((p) => `${nomeSprint(p)}: ${p.nota != null ? fmt(p.nota) : "sem nota"}`).join("; ");
  const rotulo = { height: 16, lineHeight: "16px", whiteSpace: "nowrap" } as const;
  return (
    <div role="img" aria-label={`Evolução da nota. ${resumo}`} style={{ display: "flex", fontFamily: ds.fontMono, fontSize: 11 }}>
      {pontos.map((p, i) => (
        <div key={p.sprint_id} style={{ flex: "1 1 0", minWidth: 0, maxWidth: 80, display: "flex", flexDirection: "column", alignItems: "center" }}>
          <div style={{ alignSelf: "stretch", height: ALTURA_BARRA + 20, display: "flex", flexDirection: "column", justifyContent: "flex-end", alignItems: "center", gap: 4, borderBottom: `1px solid ${ds.borderStrong}` }}>
            <span style={{ ...rotulo, color: p.nota != null ? ds.white : ds.dim }}>
              {rotulado(i) && (p.nota != null ? p.nota.toLocaleString("pt-BR", { maximumFractionDigits: 1 }) : "—")}
            </span>
            {/* Altura mínima: a nota 0 aparece como um filete, diferente de "sem nota", que não tem barra. */}
            {p.nota != null && <span style={{ width: "70%", maxWidth: 40, height: Math.max(3, (Math.min(100, p.nota) / 100) * ALTURA_BARRA), background: ds.greenFill, borderRadius: "4px 4px 0 0" }} />}
          </div>
          <span style={{ ...rotulo, marginTop: 4, color: ds.muted }}>{rotulado(i) && (p.numero != null ? `S${p.numero}` : "S?")}</span>
        </div>
      ))}
    </div>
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
