"use client";
// Documentação inicial: contexto, regras de negócio e achados do discovery. Aparece em
// Documentos (Produto) e em Onboarding (Tech e PTA); é o mesmo documento, ligado ao projeto.
import { useRef, useState, type ReactNode } from "react";
import { onboardingApi, type GeneratedDoc } from "../lib/api";
import { ErrorNotice } from "./ds";
import { botao, botaoPrimario, entrada } from "./produto/edicao";
import { caixa, rotuloSecao } from "./produto/ui";

const MAX_ARQUIVOS = 5;
type Modo = "gerar" | "pronto";

const MODOS: { valor: Modo; nome: string; ajuda: string }[] = [
  { valor: "gerar", nome: "Gerar com IA", ajuda: `Envie até ${MAX_ARQUIVOS} arquivos, como PRD, relatório ou transcrição do discovery. A IA usa só o que estiver neles.` },
  { valor: "pronto", nome: "Usar o arquivo como está", ajuda: "Envie o documento já pronto. O texto é guardado sem passar pela IA, mas sem imagens nem a formatação original." },
];

export default function DocumentacaoInicial({ projectId, docs, renderDoc, onCriado, podeGerir }: {
  projectId: string;
  docs: GeneratedDoc[];
  renderDoc: (doc: GeneratedDoc) => ReactNode;
  onCriado: (doc: GeneratedDoc) => void;
  podeGerir: boolean;
}) {
  const [aberto, setAberto] = useState(false);
  const [modo, setModo] = useState<Modo>("gerar");
  const [arquivos, setArquivos] = useState<File[]>([]);
  const [observacoes, setObservacoes] = useState("");
  const [enviando, setEnviando] = useState(false);
  const [erro, setErro] = useState<string | null>(null);
  const campo = useRef<HTMLInputElement>(null);

  const versoes = docs.filter((d) => d.doc_type === "documentacao_inicial")
    .sort((a, b) => b.created_at.localeCompare(a.created_at));
  const [atual, ...anteriores] = versoes;

  function limparArquivos() {
    setArquivos([]);
    if (campo.current) campo.current.value = "";
  }

  function fechar() {
    setAberto(false); setErro(null); setObservacoes(""); limparArquivos();
  }

  async function enviar() {
    setErro(null);
    if (modo === "gerar" && arquivos.length > MAX_ARQUIVOS) { setErro(`Envie até ${MAX_ARQUIVOS} arquivos.`); return; }
    setEnviando(true);
    try {
      onCriado(await onboardingApi.criarDocumentacaoInicial(projectId, modo, arquivos, modo === "gerar" ? observacoes : ""));
      fechar();
    } catch (e) {
      setErro((e as Error).message);
    } finally {
      setEnviando(false);
    }
  }

  return (
    <section style={caixa} aria-label="Documentação inicial">
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 12, flexWrap: "wrap" }}>
        <div>
          <h2 style={{ ...rotuloSecao, marginBottom: 4 }}>Documentação inicial</h2>
          <p style={{ margin: 0, fontSize: 12.5, color: "var(--ds-muted)" }}>Contexto do projeto, regras de negócio e o que foi descoberto no discovery.</p>
        </div>
        {podeGerir && !aberto && (
          <button type="button" style={atual ? botao : botaoPrimario} onClick={() => setAberto(true)}>
            {atual ? "Criar nova versão" : "Criar documentação inicial"}
          </button>
        )}
      </div>

      {aberto && (
        <div style={{ marginTop: 14, display: "flex", flexDirection: "column", gap: 12, maxWidth: 640 }}>
          <fieldset disabled={enviando} style={{ border: 0, margin: 0, padding: 0, display: "flex", flexDirection: "column", gap: 8 }}>
            <legend style={{ padding: 0, marginBottom: 6, fontSize: 13, color: "var(--ds-text-2)" }}>Como criar</legend>
            {MODOS.map((m) => (
              <label key={m.valor} style={{ display: "flex", gap: 8, alignItems: "flex-start", cursor: "pointer" }}>
                <input type="radio" name={`modo-doc-inicial-${projectId}`} checked={modo === m.valor}
                  onChange={() => { setModo(m.valor); setErro(null); limparArquivos(); }} style={{ marginTop: 3, accentColor: "var(--ds-green)" }} />
                <span>
                  <span style={{ display: "block", fontSize: 13.5, fontWeight: 600, color: "var(--ds-text)" }}>{m.nome}</span>
                  <span style={{ fontSize: 12.5, color: "var(--ds-muted)" }}>{m.ajuda}</span>
                </span>
              </label>
            ))}
          </fieldset>
          <label style={{ fontSize: 13, color: "var(--ds-text-2)", display: "flex", flexDirection: "column", gap: 6 }}>
            {modo === "gerar" ? "Arquivos" : "Arquivo"} (DOCX, PDF com texto, TXT ou MD)
            <input ref={campo} type="file" multiple={modo === "gerar"} accept=".docx,.pdf,.txt,.md" disabled={enviando}
              onChange={(e) => { setErro(null); setArquivos(Array.from(e.target.files ?? [])); }}
              style={{ fontSize: 13, color: "var(--ds-text)", fontFamily: "inherit" }} />
          </label>
          {modo === "gerar" && (
            <label style={{ fontSize: 13, color: "var(--ds-text-2)", display: "flex", flexDirection: "column", gap: 6 }}>
              Orientações para a IA (opcional)
              <textarea rows={2} maxLength={2000} value={observacoes} disabled={enviando} onChange={(e) => setObservacoes(e.target.value)}
                style={{ ...entrada, height: "auto", padding: 8 }} />
            </label>
          )}
          {erro && <ErrorNotice>{erro}</ErrorNotice>}
          <div style={{ display: "flex", gap: 8 }}>
            <button type="button" style={{ ...botaoPrimario, opacity: enviando || !arquivos.length ? 0.55 : 1 }} disabled={enviando || !arquivos.length} onClick={() => void enviar()}>
              {enviando ? (modo === "gerar" ? "Gerando…" : "Salvando…") : modo === "gerar" ? "Gerar documento" : "Salvar documento"}
            </button>
            <button type="button" style={botao} disabled={enviando} onClick={fechar}>Cancelar</button>
          </div>
        </div>
      )}

      <div style={{ marginTop: 14 }}>
        {atual ? renderDoc(atual) : !aberto && <p style={{ margin: 0, fontSize: 13, color: "var(--ds-muted)" }}>Ainda não foi criada.</p>}
        {anteriores.length > 0 && (
          <details style={{ marginTop: 10 }}>
            <summary style={{ cursor: "pointer", fontSize: 12.5, color: "var(--ds-muted)" }}>Versões anteriores · {anteriores.length}</summary>
            <div style={{ display: "flex", flexDirection: "column", gap: 8, marginTop: 8 }}>{anteriores.map((d) => renderDoc(d))}</div>
          </details>
        )}
      </div>
    </section>
  );
}
