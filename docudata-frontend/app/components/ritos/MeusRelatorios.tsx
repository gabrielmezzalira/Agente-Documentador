"use client";
import { useEffect, useState } from "react";
import { getMeusRelatorios, type MeuRelatorio } from "../../lib/api";
import { cardStyle, ds } from "../../lib/ds";
import { EmptyState, ErrorNotice } from "../ds";
import Indicadores from "./Indicadores";
import { Textos } from "./RelatorioModal";
import { quandoFoi, ritosDesligados } from "./visual";

const PERGUNTAS: [string, string, string][] = [
  ["Entregou o que se comprometeu?", "quase nada do previsto", "tudo no prazo"],
  ["A entrega precisou de pouca correção?", "foi refeita quase toda", "entrou limpa"],
  ["Destravou sem depender do gerente?", "dependeu o tempo todo", "resolveu por conta própria"],
  ["A comunicação foi clara?", "foi preciso decifrar", "deu para entender de primeira"],
  ["Ajudou ou ensinou outra pessoa?", "não interagiu", "foi apoio do squad"],
  ["Trouxe algo além do pedido?", "fez o mínimo", "antecipou um problema ou propôs melhoria"],
];

const COR = { pos: ds.green, neg: ds.red, neutro: ds.muted } as Record<string, string>;

/** O que o gerente enviou para a própria pessoa, da sprint mais recente para a mais antiga. */
export default function MeusRelatorios() {
  const [lista, setLista] = useState<MeuRelatorio[] | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  useEffect(() => {
    getMeusRelatorios().then((d) => setLista(d.relatorios)).catch((e) => { if (ritosDesligados(e)) setLista([]); else setErro((e as Error).message); });
  }, []);
  if (erro) return <ErrorNotice>{erro}</ErrorNotice>;
  if (!lista) return <p role="status" style={{ margin: 0, color: ds.muted }}>Carregando seus relatórios…</p>;
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <details>
        <summary style={{ cursor: "pointer", fontSize: 13.5, fontWeight: 600, color: ds.text2 }}>O que o gerente avalia em cada sprint</summary>
        <p style={{ margin: "10px 0", fontSize: 13.5, color: ds.muted }}>São seis perguntas, de 0 a 5. O 3 é quem fez o combinado.</p>
        <ul style={{ margin: 0, paddingLeft: 18, display: "flex", flexDirection: "column", gap: 6, fontSize: 13.5, lineHeight: 1.5, color: ds.text2 }}>
          {PERGUNTAS.map(([p, zero, cinco]) => <li key={p}><strong>{p}</strong> 0: {zero}. 5: {cinco}.</li>)}
        </ul>
      </details>
      {lista.length === 0 && <EmptyState>Você ainda não recebeu nenhum relatório de sprint.</EmptyState>}
      {lista.map((r, i) => (
        <article key={`${r.projeto}-${r.sprint}`} style={{ ...cardStyle, padding: 20, display: "flex", flexDirection: "column", gap: 16 }}>
          <div>
            <h2 style={{ margin: 0, fontSize: 16, fontWeight: 600, color: ds.white, overflowWrap: "anywhere" }}>Sprint {r.sprint} · {r.projeto}</h2>
            <span style={{ fontSize: 12.5, color: ds.muted }}>Enviado em {quandoFoi({ inicio: r.enviado_em })}. Só você e a gestão veem.</span>
          </div>
          <Textos pessoa={r} />
          <Indicadores itens={r.indicadores} />
          {r.tasks.length > 0 && (
            <details open={i === 0 && r.tasks.length <= 6}>
              <summary style={{ cursor: "pointer", fontSize: 13.5, fontWeight: 600, color: ds.text2 }}>Tasks que explicam os números ({r.tasks.length})</summary>
              <ul style={{ listStyle: "none", margin: "8px 0 0", padding: 0 }}>
                {r.tasks.map((t, n) => (
                  <li key={n} style={{ display: "flex", flexWrap: "wrap", gap: "2px 12px", justifyContent: "space-between", padding: "8px 0", borderTop: `1px solid ${ds.border}`, fontSize: 13.5, color: ds.text2 }}>
                    <span style={{ overflowWrap: "anywhere" }}>{t.titulo}</span>
                    <span style={{ color: COR[t.tom] ?? ds.muted }}>{t.o_que}{t.efeito ? ` · ${t.efeito}` : ""}</span>
                  </li>
                ))}
              </ul>
            </details>
          )}
        </article>
      ))}
    </div>
  );
}
