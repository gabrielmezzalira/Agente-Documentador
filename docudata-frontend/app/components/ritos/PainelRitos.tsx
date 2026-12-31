"use client";
import { useEffect, useState } from "react";
import { getPainelRitos, type RitosNoPainel } from "../../lib/api";
import { useAuth } from "../AuthGuard";
import { cardStyle, ds } from "../../lib/ds";
import { ButtonLink, Chip, EmptyState, ErrorNotice } from "../ds";
import Indicadores from "./Indicadores";
import { Textos } from "./RelatorioModal";
import { STATUS_RITO } from "./visual";

/** Liderança: quais ritos cada projeto de Tech fez, deixou de marcar ou não registrou. */
export default function PainelRitos({ ids }: { /** Projetos que passaram nos filtros da página. */ ids: string[] }) {
  // Operações não tem a aba Agenda do projeto.
  const vaiAoProjeto = useAuth()?.cargo !== "operacoes";
  const [todos, setProjetos] = useState<RitosNoPainel[] | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  useEffect(() => { getPainelRitos().then((d) => setProjetos(d.projetos)).catch((e) => setErro((e as Error).message)); }, []);

  const projetos = todos?.filter((p) => ids.includes(p.id));
  if (erro) return <ErrorNotice>{erro}</ErrorNotice>;
  if (!projetos) return <p role="status" style={{ margin: 0, color: ds.muted }}>Carregando...</p>;
  if (!projetos.length) return <EmptyState>Nenhum projeto de Tech em andamento com este filtro.</EmptyState>;
  return (
    <section aria-labelledby="painel-ritos" style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <div>
        <h2 id="painel-ritos" style={{ margin: 0, fontSize: 17, fontWeight: 600, color: ds.white }}>Ritos dos projetos de Tech</h2>
        <p style={{ margin: "6px 0 0", fontSize: 13, color: ds.muted }}>Sprint atual de cada projeto. A daily é opcional e não entra na conta. A agenda é lida a cada hora.</p>
      </div>
      {projetos.map((p) => (
        <article key={p.id} style={{ ...cardStyle, padding: 18, display: "flex", flexDirection: "column", gap: 12 }}>
          <div style={{ display: "flex", flexWrap: "wrap", gap: "8px 12px", alignItems: "center" }}>
            <h3 style={{ margin: 0, fontSize: 15, fontWeight: 600, color: ds.white, overflowWrap: "anywhere" }}>{p.nome}</h3>
            <span style={{ fontSize: 12.5, color: ds.muted }}>{p.gerentes.join(", ") || "sem gerente"}{p.sprint ? ` · Sprint ${p.sprint}` : ""}</span>
            {p.tres_semanas && <Chip tone="red">Sem registro há mais de 3 semanas</Chip>}
            {vaiAoProjeto && <span style={{ marginLeft: "auto" }}><ButtonLink size="sm" href={`/dados/projects/${p.id}?tab=agenda`}>Ver ritos</ButtonLink></span>}
          </div>
          {p.itens.length > 0 ? (
            <ul style={{ listStyle: "none", margin: 0, padding: 0, display: "flex", flexWrap: "wrap", gap: "8px 18px" }}>
              {p.itens.map((i, n) => (
                <li key={n} title={i.detalhe ?? undefined} style={{ display: "inline-flex", alignItems: "center", gap: 8, fontSize: 13, color: ds.text2 }}>
                  {i.nome}<Chip tone={STATUS_RITO[i.status].tom}>{STATUS_RITO[i.status].nome}</Chip>
                </li>
              ))}
            </ul>
          ) : <span style={{ fontSize: 13, color: ds.dim }}>Nenhuma sprint iniciada.</span>}
          {p.relatorio && (
            <details>
              <summary style={{ cursor: "pointer", fontSize: 13.5, fontWeight: 600, color: ds.text2 }}>Relatório da Sprint {p.relatorio.sprint}</summary>
              <div style={{ display: "flex", flexDirection: "column", gap: 10, padding: "10px 0 0", fontSize: 13.5, lineHeight: 1.6, color: ds.text2, whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>
                <p style={{ margin: 0 }}>{p.relatorio.texto}</p>
                {p.relatorio.pessoas.map((x) => (
                  <section key={x.id} aria-label={x.nome} style={{ display: "flex", flexDirection: "column", gap: 10, paddingTop: 12, borderTop: `1px solid ${ds.border}` }}>
                    <span style={{ display: "flex", flexWrap: "wrap", gap: 10, alignItems: "center" }}>
                      <strong style={{ color: ds.white }}>{x.nome}</strong>{x.divergencia && <Chip tone="amber">{x.divergencia}</Chip>}
                    </span>
                    <Indicadores itens={x.indicadores} />
                    <Textos pessoa={x} />
                  </section>
                ))}
              </div>
            </details>
          )}
          <span style={{ fontSize: 12.5, color: ds.muted }}>
            {p.sem_registro === 0 ? "Nenhuma reunião sem registro" : p.sem_registro === 1 ? "1 reunião sem registro" : `${p.sem_registro} reuniões sem registro`}
            {p.no_prazo_pct != null ? ` · ${p.no_prazo_pct}% registradas em até 24 h nos últimos 30 dias` : ""}
          </span>
        </article>
      ))}
    </section>
  );
}
