"use client";
// Documentação Inicial: um dos materiais do projeto, enviado pronto pela gestão. Aparece na
// aba Links (Produto) e no Onboarding (Tech e PTA); é o mesmo documento, ligado ao projeto.
import { useState, type ReactNode } from "react";
import { onboardingApi, type GeneratedDoc } from "../lib/api";
import { ErrorNotice } from "./ds";
import { botao, botaoPrimario } from "./produto/edicao";

const SECOES = [
  "Contexto do projeto e do cliente",
  "Problema e objetivo",
  "Regras de negócio",
  "O que foi descoberto no discovery",
  "Escopo inicial",
  "Pontos em aberto",
];

const opcao = { display: "flex", gap: 8, alignItems: "flex-start" } as const;
const ajuda = { fontSize: 12.5, color: "var(--ds-muted)" } as const;

export default function DocumentacaoInicial({ projectId, docs, renderDoc, onCriado, podeGerir }: {
  projectId: string;
  docs: GeneratedDoc[];
  renderDoc: (doc: GeneratedDoc) => ReactNode;
  onCriado: (doc: GeneratedDoc) => void;
  podeGerir: boolean;
}) {
  const [aberto, setAberto] = useState(false);
  const [arquivo, setArquivo] = useState<File | null>(null);
  const [enviando, setEnviando] = useState(false);
  const [erro, setErro] = useState<string | null>(null);

  const [atual, ...anteriores] = docs.filter((d) => d.doc_type === "documentacao_inicial")
    .sort((a, b) => b.created_at.localeCompare(a.created_at));

  function fechar() {
    setAberto(false); setErro(null); setArquivo(null);
  }

  async function enviar() {
    if (!arquivo) return;
    setErro(null); setEnviando(true);
    try {
      onCriado(await onboardingApi.criarDocumentacaoInicial(projectId, arquivo));
      fechar();
    } catch (e) {
      setErro((e as Error).message);
    } finally {
      setEnviando(false);
    }
  }

  return (
    <div>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "6px 16px", flexWrap: "wrap" }}>
        <div>
          <div style={{ fontSize: 14, fontWeight: 600, color: "var(--ds-text)" }}>Documentação Inicial</div>
          <div style={ajuda}>Contexto, regras de negócio e o que foi descoberto no discovery</div>
        </div>
        {!aberto && (
          <div style={{ display: "flex", gap: 10, alignItems: "center" }}>
            {!atual && <span style={{ fontSize: 12.5, color: "var(--ds-dim)" }}>Não adicionada</span>}
            {podeGerir && (
              <button type="button" style={botao} onClick={() => setAberto(true)}>{atual ? "Enviar nova versão" : "Adicionar arquivo"}</button>
            )}
          </div>
        )}
      </div>

      {aberto && (
        <div style={{ margin: "14px 0 6px", display: "flex", flexDirection: "column", gap: 14, maxWidth: 640 }}>
          <fieldset style={{ border: 0, margin: 0, padding: 0, display: "flex", flexDirection: "column", gap: 8 }}>
            <legend style={{ padding: 0, marginBottom: 6, fontSize: 13, color: "var(--ds-text-2)" }}>Como adicionar</legend>
            <label style={opcao}>
              <input type="radio" name={`doc-inicial-${projectId}`} checked readOnly style={{ marginTop: 3, accentColor: "var(--ds-green)" }} />
              <span>
                <span style={{ display: "block", fontSize: 13.5, fontWeight: 600, color: "var(--ds-text)" }}>Enviar o documento pronto</span>
                <span style={ajuda}>É guardado o texto do arquivo, sem imagens nem a formatação original.</span>
              </span>
            </label>
            <label style={{ ...opcao, cursor: "not-allowed" }}>
              <input type="radio" disabled name={`doc-inicial-${projectId}`} style={{ marginTop: 3 }} />
              <span>
                <span style={{ display: "block", fontSize: 13.5, fontWeight: 600, color: "var(--ds-muted)" }}><span aria-hidden>🔒 </span>Gerar com IA</span>
                <span style={ajuda}>Bloqueado por enquanto. Ainda não dá para escolher esta opção.</span>
              </span>
            </label>
          </fieldset>

          <div role="note" style={{ padding: "12px 14px", borderRadius: 10, border: "1px solid var(--ds-border)", background: "rgb(var(--ds-fg-rgb) / 0.04)", fontSize: 13, color: "var(--ds-text-2)" }}>
            <strong style={{ color: "var(--ds-text)" }}>Antes de enviar, confira se o documento tem estas seções:</strong>
            <ul style={{ margin: "8px 0 0", paddingLeft: 18, lineHeight: 1.7 }}>
              {SECOES.map((s) => <li key={s}>{s}</li>)}
            </ul>
          </div>

          <label style={{ fontSize: 13, color: "var(--ds-text-2)", display: "flex", flexDirection: "column", gap: 6 }}>
            Arquivo (DOCX, PDF com texto, TXT ou MD)
            <input type="file" accept=".docx,.pdf,.txt,.md" disabled={enviando}
              onChange={(e) => { setErro(null); setArquivo(e.target.files?.[0] ?? null); }}
              style={{ fontSize: 13, color: "var(--ds-text)", fontFamily: "inherit" }} />
          </label>
          {erro && <ErrorNotice>{erro}</ErrorNotice>}
          <div style={{ display: "flex", gap: 8 }}>
            <button type="button" style={{ ...botaoPrimario, opacity: enviando || !arquivo ? 0.55 : 1 }} disabled={enviando || !arquivo} onClick={() => void enviar()}>
              {enviando ? "Salvando…" : "Salvar documento"}
            </button>
            <button type="button" style={botao} disabled={enviando} onClick={fechar}>Cancelar</button>
          </div>
        </div>
      )}

      {atual && <div style={{ marginTop: 10 }}>{renderDoc(atual)}</div>}
      {anteriores.length > 0 && (
        <details style={{ marginTop: 10 }}>
          <summary style={{ cursor: "pointer", ...ajuda }}>Versões anteriores · {anteriores.length}</summary>
          <div style={{ display: "flex", flexDirection: "column", gap: 8, marginTop: 8 }}>{anteriores.map((d) => renderDoc(d))}</div>
        </details>
      )}
    </div>
  );
}
