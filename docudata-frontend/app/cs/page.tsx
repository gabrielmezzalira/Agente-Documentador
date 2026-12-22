"use client";

import Link from "next/link";
import { useEffect, useState, type CSSProperties } from "react";
import { Chip, EmptyState, ErrorNotice, PageHeader } from "../components/ds";
import { getCsContatos, listSprints, type CsContato } from "../lib/api";
import { cardStyle, ds } from "../lib/ds";
import { SUBAREA_LABEL, useCarteira, type ProjetoAtual } from "./useCarteira";

// Piso de contato: a partir de 14 dias chama atenção, a partir de 30 é atraso.
const DIAS_ATENCAO = 14;
const DIAS_ATRASO = 30;

const ORIGEM = { feedback_cs: "call de feedback", csat: "CSAT/NPS" } as const;
const mono: CSSProperties = { fontFamily: ds.fontMono, fontVariantNumeric: "tabular-nums" };

function diaLocal(d: Date): string {
  const p = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
}

function diasEntre(de: string, ate: string): number {
  return Math.round((Date.parse(ate) - Date.parse(de)) / 86_400_000);
}

function dataBr(iso: string): string {
  const [a, m, d] = iso.slice(0, 10).split("-");
  return `${d}/${m}/${a}`;
}

function Linha({ p, contato, entrega, hoje }: { p: ProjetoAtual; contato?: CsContato; entrega?: string | null; hoje: string }) {
  const dias = contato ? diasEntre(contato.data, hoje) : null;
  const tom = dias === null ? "neutral" : dias >= DIAS_ATRASO ? "red" : dias >= DIAS_ATENCAO ? "amber" : "green";
  const falta = entrega ? diasEntre(hoje, entrega) : null;
  return (
    <li style={{ borderTop: `1px solid ${ds.border}` }}>
      <Link href={`/cs/projetos/${p.id}`} style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: "10px 20px", padding: "14px 0", color: "inherit" }}>
        <span style={{ flex: "1 1 240px", display: "flex", flexDirection: "column", gap: 2, minWidth: 0 }}>
          <span style={{ fontWeight: 600, color: ds.white }}>{p.cliente || p.nome}</span>
          <span style={{ fontSize: 13, color: ds.muted }}>{p.nome} · {SUBAREA_LABEL[p.subarea]}</span>
        </span>
        <span style={{ minWidth: 150 }}>
          <Chip tone={tom} dot>{dias === null ? "Sem registro" : dias === 0 ? "Hoje" : `${dias} ${dias === 1 ? "dia" : "dias"}`}</Chip>
        </span>
        <span style={{ fontSize: 13, color: ds.muted, minWidth: 210 }}>
          {contato ? <>Último: <span style={mono}>{dataBr(contato.data)}</span> · {ORIGEM[contato.origem]}</> : "Nenhuma call ou CSAT anexado"}
        </span>
        <span style={{ fontSize: 13, color: ds.text2, minWidth: 210 }}>
          {entrega && falta !== null
            ? <>Fim da sprint: <span style={mono}>{dataBr(entrega)}</span> {falta < 0 ? "(passou)" : falta === 0 ? "(hoje)" : `(em ${falta} d)`}</>
            : "Sem data de fim de sprint"}
        </span>
      </Link>
    </li>
  );
}

/** Dashboard de CS: há quantos dias não falamos com cada cliente, ao lado da próxima entrega. */
export default function CsDashboardPage() {
  const { contas, erro, falhas } = useCarteira();
  const [contatos, setContatos] = useState<Record<string, CsContato> | null>(null);
  const [erroContatos, setErroContatos] = useState<string | null>(null);
  const [entregas, setEntregas] = useState<Record<string, string | null>>({});
  const hoje = diaLocal(new Date());

  useEffect(() => {
    let ativo = true;
    getCsContatos()
      .then((c) => { if (ativo) setContatos(c); })
      .catch((e: Error) => { if (ativo) setErroContatos(e.message); });
    return () => { ativo = false; };
  }, []);

  useEffect(() => {
    if (!contas) return;
    let ativo = true;
    const atuais = contas.flatMap((c) => c.atuais).filter((p) => p.sprint_atual);
    Promise.all(atuais.map(async (p) => {
      const sprints = await listSprints(p.id).catch(() => []);
      return [p.id, sprints.find((s) => s.id === p.sprint_atual!.id)?.data_fim ?? null] as const;
    })).then((pares) => { if (ativo) setEntregas(Object.fromEntries(pares)); });
    return () => { ativo = false; };
  }, [contas]);

  // Sem registro vem primeiro; depois quem está há mais tempo sem contato.
  const projetos = (contas ?? []).flatMap((c) => c.atuais)
    .sort((a, b) => (contatos?.[a.id]?.data ?? "").localeCompare(contatos?.[b.id]?.data ?? ""));

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 24 }}>
      <PageHeader eyebrow="CS" title="Dashboard"
        subtitle={`Dias desde a última call de feedback ou resposta de CSAT/NPS anexada ao projeto. Amarelo a partir de ${DIAS_ATENCAO} dias, vermelho a partir de ${DIAS_ATRASO}.`} />
      {erro && <ErrorNotice>{erro}</ErrorNotice>}
      {erroContatos && <ErrorNotice>{erroContatos}</ErrorNotice>}
      {falhas.length > 0 && !erro && <ErrorNotice>Não foi possível carregar {falhas.map((s) => SUBAREA_LABEL[s]).join(" e ")}.</ErrorNotice>}
      {!erro && !erroContatos && (contas === null || contatos === null) && <EmptyState>Carregando os contatos…</EmptyState>}
      {contas !== null && contatos !== null && !erro && (
        projetos.length === 0 ? <EmptyState>Nenhum projeto em andamento.</EmptyState> : (
          <section style={{ ...cardStyle, padding: "8px 22px" }} aria-label="Último contato por projeto">
            <ul style={{ listStyle: "none", margin: 0, padding: 0 }}>
              {projetos.map((p) => <Linha key={p.id} p={p} contato={contatos[p.id]} entrega={entregas[p.id]} hoje={hoje} />)}
            </ul>
          </section>
        )
      )}
    </div>
  );
}
