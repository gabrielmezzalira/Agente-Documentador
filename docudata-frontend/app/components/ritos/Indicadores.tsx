import type { IndicadorSprint } from "../../lib/api";
import { ds } from "../../lib/ds";

const n1 = (v: number) => v.toLocaleString("pt-BR", { maximumFractionDigits: 1 });

/** Números da pessoa na sprint, com a distância para a média da Tech quando há gente suficiente. */
export default function Indicadores({ itens }: { itens: IndicadorSprint[] }) {
  if (!itens.length) return null;
  return (
    <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(130px, 1fr))", gap: 10 }}>
      {itens.map((i) => {
        const dif = i.valor != null && i.media != null ? Math.round((i.valor - i.media) * 10) / 10 : null;
        return (
          <div key={i.nome} style={{ padding: 12, borderRadius: 10, background: ds.surface2, display: "flex", flexDirection: "column", gap: 4 }}>
            <span style={{ fontSize: 12.5, color: ds.muted }}>{i.nome}</span>
            <span style={{ fontSize: 20, fontWeight: 700, color: ds.white }}>{i.valor == null ? "Sem dado" : n1(i.valor)}{i.valor != null && <small style={{ fontSize: 12.5, fontWeight: 500, color: ds.muted }}> de {i.maximo}</small>}</span>
            {dif != null && <span style={{ fontSize: 12.5, color: ds.muted }}>{dif === 0 ? "na média da Tech" : `${n1(Math.abs(dif))} ${dif > 0 ? "acima" : "abaixo"} da média da Tech`}</span>}
          </div>
        );
      })}
    </div>
  );
}
