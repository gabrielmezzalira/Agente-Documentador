"use client";

import { useEffect, useId, useMemo, useState, type CSSProperties } from "react";
import { PessoaComFoto } from "../Avatar";
import SeletoresFiltro from "../SeletoresFiltro";
import { Card, Chip, EmptyState, ErrorNotice, ProgressBar } from "../ds";
import { COLUNAS_KANBAN, pts } from "./visual";
import { ds } from "../../lib/ds";
import { nomeCurto } from "../../lib/nome";
import { ajustarSelecao, filtrarPorFacetas, opcoesDaFaceta, totaisDaPessoa, type Facetas, type Selecao } from "../../lib/filtrosDashboard";
import { getAcompanhamentoOperacionais, type AcompPessoa, type AcompPessoaProjeto, type AcompSubarea } from "../../lib/api";

type Filtro = "projeto" | "operacional";

const FACETAS: Facetas<AcompPessoa, Filtro> = {
  projeto: (p) => p.projetos.map((x) => ({ valor: x.projeto_id, rotulo: x.nome ?? "Projeto" })),
  operacional: (p) => [{ valor: p.chave, rotulo: p.nome }],
};
const SEM_FILTRO: Selecao<Filtro> = { projeto: "", operacional: "" };

const mono: CSSProperties = { fontFamily: ds.fontMono, fontVariantNumeric: "tabular-nums" };
const botaoLink: CSSProperties = { background: "none", border: "none", padding: 0, minHeight: 44, cursor: "pointer", fontFamily: "inherit", fontSize: 13.5, fontWeight: 600, textAlign: "left" };

function TasksDoProjeto({ projeto, onAbrir }: { projeto: AcompPessoaProjeto; onAbrir: (id: string) => void }) {
  return (
    <div>
      <button type="button" onClick={() => onAbrir(projeto.projeto_id)} aria-label={`Abrir ${projeto.nome ?? "projeto"}`} style={{ ...botaoLink, color: ds.white, textDecoration: "underline", textUnderlineOffset: 3 }}>
        {projeto.nome ?? "Projeto"}
      </button>
      {projeto.tasks.length === 0 ? (
        <p style={{ margin: 0, fontSize: 13, color: ds.muted }}>Sem task na sprint atual</p>
      ) : (
        <ul style={{ listStyle: "none", margin: 0, padding: 0 }}>
          {projeto.tasks.map((t) => {
            const col = COLUNAS_KANBAN.find((c) => c.chave === t.coluna) ?? COLUNAS_KANBAN[0];
            return (
              <li key={t.id} style={{ display: "flex", flexWrap: "wrap", gap: "4px 12px", alignItems: "center", padding: "9px 0", borderTop: `1px solid ${ds.border}` }}>
                <span style={{ flex: "1 1 180px", minWidth: 0, fontSize: 13.5, color: t.coluna === "concluida" ? ds.muted : ds.text, overflowWrap: "anywhere" }}>{t.titulo ?? "(sem título)"}</span>
                <span style={{ fontSize: 12, color: ds.muted }}>{pts(t.pontos)} pt{t.pontos === 1 ? "" : "s"}{t.extra ? " · extra" : ""}</span>
                {t.travada && <Chip tone="red">travada</Chip>}
                {t.fora_da_sprint && <Chip tone="amber">de outra sprint</Chip>}
                <span style={{ display: "inline-flex", alignItems: "center", gap: 6, fontSize: 12, color: ds.text2 }}>
                  <span aria-hidden="true" style={{ width: 7, height: 7, borderRadius: "50%", background: col.cor }} />{col.nome}
                </span>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}

/** `projetos` já vem recortado pelo filtro: os números são só do que está à mostra. */
function Pessoa({ nome, projetos, onAbrir }: { nome: string; projetos: AcompPessoaProjeto[]; onAbrir: (id: string) => void }) {
  const [aberto, setAberto] = useState(false);
  const id = useId();
  const t = totaisDaPessoa(projetos);
  return (
    <li>
      <Card style={{ display: "flex", flexDirection: "column", gap: 10, padding: "16px clamp(14px, 4vw, 20px)" }}>
        <div style={{ display: "flex", flexWrap: "wrap", gap: "8px 16px", alignItems: "center" }}>
          <PessoaComFoto nome={nome} size={32}><span title={nome} style={{ fontSize: 15, fontWeight: 600, color: ds.white }}>{nomeCurto(nome)}</span></PessoaComFoto>
          {t.travadas > 0 && <Chip tone="red">{t.travadas} {t.travadas === 1 ? "travada" : "travadas"}</Chip>}
          <span style={{ ...mono, marginLeft: "auto", fontSize: 13, color: ds.text2 }}>{pts(t.concluidos)} de {pts(t.previstos)} pts</span>
        </div>
        <ProgressBar pct={t.previstos > 0 ? (t.concluidos / t.previstos) * 100 : 0} label={`Pontos concluídos de ${nome}`} />
        <span style={{ fontSize: 12.5, color: ds.muted, overflowWrap: "anywhere" }}>{projetos.map((p) => p.nome ?? "Projeto").join(" · ")}</span>
        {t.tasksTotal === 0 && <span style={{ fontSize: 13, color: ds.muted }}>Sem task na sprint atual</span>}
        {t.tasks > 0 && (
          <button type="button" aria-expanded={aberto} aria-controls={id} aria-label={`${aberto ? "Esconder" : "Ver"} as tasks de ${nome}`} onClick={() => setAberto((a) => !a)} style={{ ...botaoLink, alignSelf: "flex-start", fontWeight: 400, fontSize: 13, color: ds.text2, textDecoration: "underline", textUnderlineOffset: 2 }}>
            {aberto ? "Esconder tasks" : `Ver tasks (${t.tasks})`}
          </button>
        )}
        {aberto && (
          <div id={id} style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            {projetos.filter((p) => p.tasks.length > 0).map((p) => <TasksDoProjeto key={p.projeto_id} projeto={p} onAbrir={onAbrir} />)}
          </div>
        )}
      </Card>
    </li>
  );
}

/** Aba "Por operacional": só busca quando aberta, e de novo ao mudar subárea ou gerente. */
export default function PorOperacional({ subarea, gerente, onAbrir }: { subarea: AcompSubarea; gerente: string; onAbrir: (id: string) => void }) {
  const [pessoas, setPessoas] = useState<AcompPessoa[] | null>(null);
  const [erro, setErro] = useState("");
  const [selecao, setSelecao] = useState(SEM_FILTRO);

  useEffect(() => {
    let ignore = false; // resposta antiga é descartada
    setPessoas(null);
    setErro("");
    getAcompanhamentoOperacionais(subarea, gerente || undefined)
      .then((r) => { if (!ignore) setPessoas(r.pessoas); })
      .catch((e: Error) => { if (!ignore) setErro(e.message); });
    return () => { ignore = true; };
  }, [subarea, gerente]);

  const base = useMemo(() => pessoas ?? [], [pessoas]);
  const filtro = useMemo(() => (pessoas ? ajustarSelecao(base, FACETAS, selecao) : selecao), [pessoas, base, selecao]);
  useEffect(() => {
    if (filtro !== selecao) setSelecao(filtro);
  }, [filtro, selecao]);
  const visiveis = useMemo(() => filtrarPorFacetas(base, FACETAS, filtro), [base, filtro]);

  const seletor = (chave: Filtro, rotulo: string) => ({
    rotulo,
    valor: filtro[chave],
    opcoes: opcoesDaFaceta(base, FACETAS, filtro, chave),
    onChange: (valor: string) => setSelecao({ ...filtro, [chave]: valor }),
  });

  return (
    <section aria-labelledby="acomp-por-operacional" style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <h2 id="acomp-por-operacional" style={{ margin: 0, fontSize: 17, fontWeight: 600, color: ds.white }}>Por operacional</h2>
      <SeletoresFiltro seletores={[seletor("projeto", "Projeto"), seletor("operacional", "Operacional")]} />
      {erro && <ErrorNotice>{erro}</ErrorNotice>}
      {!pessoas && !erro && <p role="status" style={{ margin: 0, color: ds.muted }}>Carregando...</p>}
      {pessoas && visiveis.length === 0 && <EmptyState>Nenhum operacional nesta carteira.</EmptyState>}
      <ul style={{ listStyle: "none", margin: 0, padding: 0, display: "flex", flexDirection: "column", gap: 10 }}>
        {visiveis.map((p) => (
          <Pessoa key={p.chave} nome={p.nome} onAbrir={onAbrir} projetos={filtro.projeto ? p.projetos.filter((x) => x.projeto_id === filtro.projeto) : p.projetos} />
        ))}
      </ul>
    </section>
  );
}
