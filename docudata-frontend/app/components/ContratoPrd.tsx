"use client";

import { useRef, useState } from "react";
import { anexarDocumentoContrato, documentoContratoUrl, type DocumentoContrato, type TipoDocumentoContrato } from "../lib/api";
import { ARQUIVO_TIPOS, ROTULO_CONTRATO, TIPOS_CONTRATO, erroDoArquivo, tamanhoArquivo } from "../lib/contrato";
import { cardStyle, ds } from "../lib/ds";
import { Button } from "./ds";

const detalhes = (d: DocumentoContrato) => [
  `${d.extensao.toUpperCase()} · ${tamanhoArquivo(d.tamanho)}`,
  d.created_at ? `anexado em ${new Date(d.created_at).toLocaleDateString("pt-BR")}` : null,
  d.criado_por_nome ? `por ${d.criado_por_nome}` : null,
].filter(Boolean).join(" · ");

function Baixar({ projectId, doc }: { projectId: string; doc: DocumentoContrato }) {
  return (
    <a href={documentoContratoUrl(projectId, doc.id)} download aria-label={`Baixar ${doc.nome_original}`}
      style={{ color: ds.green, fontSize: 13, fontWeight: 600 }}>Baixar</a>
  );
}

function Linha({ projectId, tipo, versoes, obrigatorio, podeAnexar, onMudou, semPrd, onSemPrd }: {
  projectId: string; tipo: TipoDocumentoContrato; versoes: DocumentoContrato[]; obrigatorio: boolean;
  podeAnexar: boolean; onMudou: () => Promise<void>;
  /** Só na linha do PRD: o projeto foi marcado como sem PRD. */
  semPrd: boolean; onSemPrd: (sem: boolean) => Promise<void>;
}) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [enviando, setEnviando] = useState(false);
  const [pct, setPct] = useState<number | null>(null);
  const [erro, setErro] = useState("");
  const [aberto, setAberto] = useState(false);
  const atual = versoes.find((d) => d.atual);
  const anteriores = versoes.filter((d) => !d.atual);
  const rotulo = ROTULO_CONTRATO[tipo];

  async function enviar(f: File | undefined) {
    if (!f) return;
    const invalido = erroDoArquivo(f);
    if (invalido) { setErro(invalido); return; }
    setEnviando(true);
    setErro("");
    setPct(null);
    try {
      await anexarDocumentoContrato(projectId, tipo, f, setPct);
      await onMudou();
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Não foi possível anexar o documento");
    } finally {
      setEnviando(false);
    }
  }

  async function marcarSemPrd(sem: boolean) {
    setEnviando(true);
    setErro("");
    try { await onSemPrd(sem); } catch (e) { setErro(e instanceof Error ? e.message : "Não foi possível salvar"); } finally { setEnviando(false); }
  }

  return (
    <li style={{ display: "flex", flexDirection: "column", gap: 10, padding: "14px 0", borderTop: `1px solid ${ds.border}` }}>
      <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: "8px 14px" }}>
        <div style={{ flex: "1 1 220px", minWidth: 0, display: "flex", flexDirection: "column", gap: 3 }}>
          <span style={{ fontSize: 12.5, color: ds.muted }}>{rotulo}</span>
          {atual ? (
            <>
              <span style={{ fontSize: 14.5, fontWeight: 600, color: ds.white, overflowWrap: "anywhere" }}>{atual.nome_original}</span>
              <span style={{ fontSize: 12.5, color: ds.muted }}>{detalhes(atual)}</span>
            </>
          ) : semPrd ? (
            <span style={{ fontSize: 14, color: ds.text2 }}>Este projeto não tem PRD</span>
          ) : (
            <span style={{ fontSize: 14, color: obrigatorio ? ds.amber : ds.text2 }}>{obrigatorio ? "Pendente" : "Não anexado (opcional)"}</span>
          )}
        </div>
        {atual && <Baixar projectId={projectId} doc={atual} />}
        {podeAnexar && semPrd && !atual && <Button size="sm" disabled={enviando} onClick={() => void marcarSemPrd(false)}>Agora tem PRD</Button>}
        {podeAnexar && tipo === "prd" && obrigatorio && !atual && !semPrd && (
          <Button size="sm" variant="ghost" disabled={enviando} onClick={() => void marcarSemPrd(true)}>Não tem PRD</Button>
        )}
        {podeAnexar && (atual || !semPrd) && (
          <>
            <input ref={inputRef} type="file" accept={ARQUIVO_TIPOS} hidden aria-label={`Arquivo do ${rotulo}`}
              onChange={(e) => { void enviar(e.target.files?.[0]); e.target.value = ""; }} />
            <Button size="sm" variant={atual ? "secondary" : "primary"} disabled={enviando} onClick={() => inputRef.current?.click()}>
              {enviando ? `Enviando…${pct === null ? "" : ` ${pct}%`}` : atual ? "Trocar arquivo" : `Anexar ${rotulo}`}
            </Button>
          </>
        )}
      </div>
      {erro && <span role="alert" style={{ fontSize: 12.5, color: ds.red }}>{erro}</span>}
      {anteriores.length > 0 && (
        <div style={{ display: "flex", flexDirection: "column", gap: 8, alignItems: "flex-start" }}>
          <button type="button" aria-expanded={aberto} onClick={() => setAberto((v) => !v)}
            style={{ background: "none", border: 0, padding: 0, cursor: "pointer", fontFamily: "inherit", fontSize: 12.5, fontWeight: 600, color: ds.muted }}>
            {aberto ? "Ocultar versões anteriores" : `Ver versões anteriores (${anteriores.length})`}
          </button>
          {aberto && (
            <ul style={{ listStyle: "none", margin: 0, padding: "0 0 0 14px", borderLeft: `1px solid ${ds.border}`, display: "flex", flexDirection: "column", gap: 10, width: "100%" }}>
              {anteriores.map((d) => (
                <li key={d.id} style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: "4px 14px" }}>
                  <span style={{ flex: "1 1 200px", minWidth: 0, fontSize: 13, color: ds.text2, overflowWrap: "anywhere" }}>
                    {d.nome_original} <span style={{ color: ds.muted }}>· {detalhes(d)}</span>
                  </span>
                  <Baixar projectId={projectId} doc={d} />
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </li>
  );
}

/** Seção da aba Documentos. Quem é operacional não recebe os dados nem vê a seção. */
export default function ContratoPrd({ projectId, documentos, obrigatorios, podeAnexar, onMudou, semPrd, onSemPrd }: {
  projectId: string; documentos: DocumentoContrato[]; obrigatorios: TipoDocumentoContrato[];
  podeAnexar: boolean; onMudou: () => Promise<void>;
  semPrd: boolean; onSemPrd: (sem: boolean) => Promise<void>;
}) {
  return (
    <section aria-label="Contrato e PRD" style={{ ...cardStyle, boxShadow: "none", padding: "18px 20px 6px", margin: "0 0 16px" }}>
      <h2 style={{ margin: "0 0 4px", fontSize: 16, fontWeight: 700, color: ds.white }}>Contrato e PRD</h2>
      <p style={{ margin: "0 0 12px", fontSize: 13, lineHeight: 1.5, color: ds.muted }}>
        A importação de funcionalidades lê a versão atual. Trocar um arquivo mantém o anterior no histórico. Operacionais não veem esta seção.
      </p>
      <ul style={{ listStyle: "none", margin: 0, padding: 0 }}>
        {TIPOS_CONTRATO.map((tipo) => (
          <Linha key={tipo} projectId={projectId} tipo={tipo} versoes={documentos.filter((d) => d.tipo === tipo)}
            obrigatorio={obrigatorios.includes(tipo)} podeAnexar={podeAnexar} onMudou={onMudou} semPrd={semPrd && tipo === "prd"} onSemPrd={onSemPrd} />
        ))}
      </ul>
    </section>
  );
}

/** Aviso no topo do projeto. Não bloqueia nada e some sozinho quando não faltar documento. */
export function AvisoContratoPendente({ pendentes, onAnexar, onSemPrd }: {
  pendentes: TipoDocumentoContrato[]; onAnexar: () => void; onSemPrd: () => Promise<void>;
}) {
  const [erro, setErro] = useState("");
  if (pendentes.length === 0) return null;
  return (
    <section role="status" aria-label="Contrato e PRD pendentes"
      style={{ display: "flex", alignItems: "center", justifyContent: "space-between", flexWrap: "wrap", gap: 12, padding: "18px 20px", margin: "-8px 0 18px", borderRadius: 12, border: `1px solid ${ds.amberLine}`, background: ds.amberSoft }}>
      <div style={{ display: "flex", flexDirection: "column", gap: 4, flex: "1 1 260px" }}>
        <strong style={{ fontSize: 14.5, color: ds.white }}>
          {pendentes.map((t) => ROTULO_CONTRATO[t]).join(" e ")} {pendentes.length > 1 ? "pendentes" : "pendente"}
        </strong>
        <span style={{ fontSize: 13, lineHeight: 1.5, color: ds.text2 }}>
          Anexe para guardar a fonte oficial do escopo e importar as funcionalidades sem subir o arquivo de novo.
        </span>
        {erro && <span role="alert" style={{ fontSize: 12.5, color: ds.red }}>{erro}</span>}
      </div>
      <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
        {pendentes.includes("prd") && (
          <Button size="sm" variant="ghost" onClick={() => { setErro(""); onSemPrd().catch((e: Error) => setErro(e.message)); }}>Este projeto não tem PRD</Button>
        )}
        <Button size="sm" variant="secondary" onClick={onAnexar}>Anexar</Button>
      </div>
    </section>
  );
}
