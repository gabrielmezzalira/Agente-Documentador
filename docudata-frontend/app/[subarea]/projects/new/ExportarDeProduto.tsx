"use client";

import { useEffect, useState } from "react";
import { Button, Field } from "../../../components/ds";
import { exportarPrdDeProduto, getPrdsDeProduto, getProjetosDeProduto, type PrdDeProduto, type ProjetoDeProduto } from "../../../lib/api";
import { ds } from "../../../lib/ds";

export interface OrigemProduto { projeto: ProjetoDeProduto; prd: { id: string; nome: string } | null }

const seletor = { width: "100%", minHeight: 44, padding: "10px 12px", borderRadius: 10, border: `1px solid ${ds.border}`, background: ds.surface2, color: ds.text, fontSize: 14 } as const;
const nota = { margin: 0, fontSize: 12.5, lineHeight: 1.5, color: ds.muted } as const;

/** Liga o projeto de Tech ao de Produto do mesmo cliente e copia o PRD de lá, sem baixar e anexar de novo. */
export default function ExportarDeProduto({ valor, onMudar, disabled }: {
  valor: OrigemProduto | null; onMudar: (v: OrigemProduto | null) => void; disabled?: boolean;
}) {
  const [projetos, setProjetos] = useState<ProjetoDeProduto[] | null>(null);
  const [prds, setPrds] = useState<{ pasta: boolean; arquivos: PrdDeProduto[] } | null>(null);
  const [arquivo, setArquivo] = useState("");
  const [ocupado, setOcupado] = useState(false);
  const [erro, setErro] = useState("");
  const origem = valor?.projeto.id;

  useEffect(() => {
    getProjetosDeProduto().then(setProjetos).catch((e: Error) => { setProjetos([]); setErro(e.message); });
  }, []);

  useEffect(() => {
    setPrds(null); setArquivo(""); setErro("");
    if (!origem) return;
    let vale = true;
    getPrdsDeProduto(origem)
      .then((r) => { if (vale) { setPrds(r); setArquivo(r.arquivos[0]?.id ?? ""); } })
      .catch((e: Error) => { if (vale) setErro(e.message); });
    return () => { vale = false; };
  }, [origem]);

  async function copiar() {
    if (!valor || !arquivo) return;
    setOcupado(true); setErro("");
    try {
      const r = await exportarPrdDeProduto(valor.projeto.id, arquivo);
      onMudar({ ...valor, prd: { id: r.id, nome: r.nome_original } });
    } catch (e) { setErro(e instanceof Error ? e.message : "Não foi possível copiar o PRD"); }
    finally { setOcupado(false); }
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 12, padding: 16, borderRadius: 12, border: `1px solid ${ds.border}`, background: ds.surface2 }}>
      <Field label="Exportar de Produto (opcional)" htmlFor="np-origem">
        <select id="np-origem" style={seletor} value={origem ?? ""} disabled={disabled || ocupado || !projetos}
          onChange={(e) => { const p = projetos?.find((x) => x.id === e.target.value); onMudar(p ? { projeto: p, prd: null } : null); }}>
          <option value="">{projetos ? "Este projeto não veio de Produto" : "Carregando projetos…"}</option>
          {projetos?.map((p) => <option key={p.id} value={p.id}>{p.nome} · {p.cliente}{p.entregue ? " (entregue)" : ""}</option>)}
        </select>
      </Field>
      {!origem && <p style={nota}>Escolha o projeto de Produto do mesmo cliente para trazer o PRD sem anexar de novo.</p>}
      {origem && valor?.prd && <p role="status" style={{ ...nota, color: ds.text }}>PRD copiado: <strong>{valor.prd.nome}</strong></p>}
      {origem && !valor?.prd && !prds && !erro && <p role="status" style={nota}>Procurando o PRD na pasta do projeto…</p>}
      {origem && !valor?.prd && prds && prds.arquivos.length === 0 && (
        <p style={nota}>
          {prds.pasta ? "Não encontrei um arquivo com PRD no nome na pasta desse projeto." : "Esse projeto de Produto ainda não tem a pasta do Drive cadastrada."} Os dois projetos ficam ligados, e você anexa o PRD abaixo.
        </p>
      )}
      {origem && !valor?.prd && prds && prds.arquivos.length > 0 && (
        <div style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center" }}>
          <select aria-label="Arquivo do PRD" style={{ ...seletor, flex: "1 1 220px", width: "auto", minWidth: 0 }} value={arquivo} disabled={disabled || ocupado} onChange={(e) => setArquivo(e.target.value)}>
            {prds.arquivos.map((a) => <option key={a.id} value={a.id}>{a.nome}</option>)}
          </select>
          <Button type="button" variant="secondary" disabled={disabled || ocupado} onClick={copiar}>{ocupado ? "Copiando…" : "Usar este PRD"}</Button>
        </div>
      )}
      {erro && <p role="alert" style={{ ...nota, color: "var(--ds-red)" }}>{erro}</p>}
    </div>
  );
}
