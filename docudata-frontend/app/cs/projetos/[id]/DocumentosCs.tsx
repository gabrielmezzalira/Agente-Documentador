"use client";

import { useState, type CSSProperties, type FormEvent } from "react";
import { anexarCsDocumento, csDocumentoUrl, removerCsDocumento, type CsCategoria, type CsDocumento } from "../../../lib/api";
import { ds } from "../../../lib/ds";
import { dataBr } from "./visaoCs";
import { useSomenteLeitura } from "../../../components/AuthGuard";

export const TIPOS_TRANSCRICAO: { valor: string; rotulo: string }[] = [
  { valor: "onboarding", rotulo: "Onboarding" },
  { valor: "review_cliente", rotulo: "Review com o cliente" },
  { valor: "homologacao", rotulo: "Homologação" },
  { valor: "feedback_cs", rotulo: "Call de feedback do CS" },
  { valor: "outra", rotulo: "Outra reunião" },
];
export const TIPOS_REFERENCIA: { valor: string; rotulo: string }[] = [
  { valor: "contrato", rotulo: "Contrato" },
  { valor: "proposta", rotulo: "Proposta comercial" },
  { valor: "csat", rotulo: "Resposta de CSAT/NPS" },
  { valor: "outro", rotulo: "Outro documento" },
];
const ROTULO_TIPO = Object.fromEntries([...TIPOS_TRANSCRICAO, ...TIPOS_REFERENCIA].map((t) => [t.valor, t.rotulo]));

const campo: CSSProperties = {
  width: "100%", minHeight: 40, padding: "8px 12px", borderRadius: 10, border: `1px solid ${ds.borderStrong}`,
  background: ds.surface, color: ds.text, font: "inherit", fontSize: 14, boxSizing: "border-box",
};
const rotulo: CSSProperties = { display: "flex", flexDirection: "column", gap: 6, fontSize: 13, color: ds.text2, fontWeight: 500 };
const botao: CSSProperties = {
  padding: "8px 14px", minHeight: 40, borderRadius: 10, border: `1px solid ${ds.borderStrong}`, background: "transparent",
  font: "inherit", fontSize: 13, fontWeight: 600, color: ds.text, cursor: "pointer",
};
const botaoPrimario: CSSProperties = { ...botao, border: 0, background: ds.greenFill, color: ds.onGreen };

function tamanho(bytes: number): string {
  return bytes < 1024 * 1024 ? `${Math.max(1, Math.round(bytes / 1024))} KB` : `${(bytes / (1024 * 1024)).toFixed(1).replace(".", ",")} MB`;
}

/** Linha de um documento: título, tipo, data, baixar e remover (com confirmação na própria linha). */
function LinhaDocumento({ doc, onRemovido }: { doc: CsDocumento; onRemovido: (id: string) => void }) {
  const somenteLeitura = useSomenteLeitura();
  const [confirmando, setConfirmando] = useState(false);
  const [removendo, setRemovendo] = useState(false);
  const [erro, setErro] = useState<string | null>(null);
  const detalhes = [
    doc.tipo ? ROTULO_TIPO[doc.tipo] : null,
    doc.data_reuniao ? `${doc.tipo === "csat" ? "resposta" : "reunião"} em ${dataBr(doc.data_reuniao)}` : null,
    doc.sprint_numero ? `sprint ${doc.sprint_numero}` : null,
    `${doc.extensao.toUpperCase()} · ${tamanho(doc.tamanho)}`,
  ].filter(Boolean).join(" · ");

  async function remover() {
    setRemovendo(true);
    setErro(null);
    try {
      await removerCsDocumento(doc.id);
      onRemovido(doc.id);
    } catch (e) {
      setErro((e as Error).message);
      setRemovendo(false);
    }
  }

  return (
    <li style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: "8px 12px", padding: "12px 0", borderTop: `1px solid ${ds.border}` }}>
      <div style={{ flex: "1 1 200px", minWidth: 0, display: "flex", flexDirection: "column", gap: 2 }}>
        <span style={{ fontWeight: 600, color: ds.white, overflowWrap: "anywhere" }}>{doc.titulo}</span>
        <span style={{ fontSize: 12.5, color: ds.muted }}>{detalhes}</span>
        {erro && <span role="alert" style={{ fontSize: 12.5, color: ds.red }}>{erro}</span>}
      </div>
      <a href={csDocumentoUrl(doc.id)} download style={{ color: ds.green, fontSize: 13, fontWeight: 600 }}>Baixar</a>
      {somenteLeitura ? null : confirmando ? (
        <>
          <button type="button" onClick={remover} disabled={removendo} style={{ ...botao, color: ds.red, borderColor: ds.redLine }}>
            {removendo ? "Removendo…" : "Confirmar remoção"}
          </button>
          <button type="button" onClick={() => setConfirmando(false)} disabled={removendo} style={botao}>Cancelar</button>
        </>
      ) : (
        <button type="button" onClick={() => setConfirmando(true)} style={{ ...botao, color: ds.muted }} aria-label={`Remover ${doc.titulo}`}>Remover</button>
      )}
    </li>
  );
}

/** Formulário de anexo. Transcrição pede tipo de reunião e data; homologação pode dizer a sprint. */
function FormAnexo({ projectId, categoria, sprints, onAnexado, onFechar }: {
  projectId: string; categoria: CsCategoria; sprints: number[]; onAnexado: (d: CsDocumento) => void; onFechar: () => void;
}) {
  const transcricao = categoria === "transcricao";
  const tipos = transcricao ? TIPOS_TRANSCRICAO : TIPOS_REFERENCIA;
  const [titulo, setTitulo] = useState("");
  const [tipo, setTipo] = useState(tipos[0].valor);
  const [data, setData] = useState("");
  const [sprint, setSprint] = useState("");
  const [arquivo, setArquivo] = useState<File | null>(null);
  const [enviando, setEnviando] = useState(false);
  const [erro, setErro] = useState<string | null>(null);
  const prefixo = `${categoria}-${projectId}`;

  async function enviar(e: FormEvent) {
    e.preventDefault();
    if (!arquivo) { setErro("Escolha o arquivo."); return; }
    setEnviando(true);
    setErro(null);
    try {
      const doc = await anexarCsDocumento(projectId, {
        categoria, tipo, titulo, arquivo,
        data_reuniao: (transcricao || tipo === "csat") && data ? data : undefined,
        sprint_numero: transcricao && tipo === "homologacao" && sprint ? Number(sprint) : undefined,
      });
      onAnexado(doc);
      onFechar();
    } catch (err) {
      setErro((err as Error).message);
    } finally {
      setEnviando(false);
    }
  }

  return (
    <form onSubmit={enviar} style={{ display: "flex", flexDirection: "column", gap: 12, padding: 16, borderRadius: 12, background: ds.surface2, border: `1px solid ${ds.border}` }}>
      <label style={rotulo} htmlFor={`${prefixo}-titulo`}>
        Título
        <input id={`${prefixo}-titulo`} required maxLength={160} value={titulo} onChange={(e) => setTitulo(e.target.value)} style={campo}
          placeholder={transcricao ? "Ex.: Onboarding com a diretoria" : "Ex.: Contrato assinado"} />
      </label>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(150px, 1fr))", gap: 12 }}>
        <label style={rotulo} htmlFor={`${prefixo}-tipo`}>
          {transcricao ? "Tipo de reunião" : "Tipo"}
          <select id={`${prefixo}-tipo`} value={tipo} onChange={(e) => setTipo(e.target.value)} style={campo}>
            {tipos.map((t) => <option key={t.valor} value={t.valor}>{t.rotulo}</option>)}
          </select>
        </label>
        {(transcricao || tipo === "csat") && (
          <label style={rotulo} htmlFor={`${prefixo}-data`}>
            {transcricao ? "Data da reunião" : "Data da resposta"}
            <input id={`${prefixo}-data`} type="date" value={data} onChange={(e) => setData(e.target.value)} style={campo} />
          </label>
        )}
        {transcricao && tipo === "homologacao" && sprints.length > 0 && (
          <label style={rotulo} htmlFor={`${prefixo}-sprint`}>
            Sprint homologada
            <select id={`${prefixo}-sprint`} value={sprint} onChange={(e) => setSprint(e.target.value)} style={campo}>
              <option value="">Não ligar a uma sprint</option>
              {sprints.map((n) => <option key={n} value={n}>Sprint {n}</option>)}
            </select>
          </label>
        )}
      </div>
      <label style={rotulo} htmlFor={`${prefixo}-arquivo`}>
        Arquivo (PDF, DOCX, TXT ou MD, até 4 MB)
        <input id={`${prefixo}-arquivo`} type="file" required accept=".pdf,.docx,.txt,.md,application/pdf,text/plain,text/markdown"
          onChange={(e) => setArquivo(e.target.files?.[0] ?? null)} style={{ fontSize: 13, color: ds.text2 }} />
      </label>
      {erro && <span role="alert" style={{ fontSize: 13, color: ds.red }}>{erro}</span>}
      <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
        <button type="submit" disabled={enviando} style={botaoPrimario}>{enviando ? "Anexando…" : "Anexar"}</button>
        <button type="button" onClick={onFechar} disabled={enviando} style={botao}>Cancelar</button>
      </div>
    </form>
  );
}

/** Uma seção de documentos do CS (Transcrições ou Guardados pelo CS). */
export function SecaoDocumentos({ projectId, categoria, docs, sprints, indisponivel, vazio, rotuloBotao, onAnexado, onRemovido }: {
  projectId: string; categoria: CsCategoria; docs: CsDocumento[]; sprints: number[]; indisponivel: boolean;
  vazio: string; rotuloBotao: string; onAnexado: (d: CsDocumento) => void; onRemovido: (id: string) => void;
}) {
  const somenteLeitura = useSomenteLeitura();
  const [abrindo, setAbrindo] = useState(false);
  const meus = docs.filter((d) => d.categoria === categoria);

  if (indisponivel) {
    return (
      <div style={{ padding: "14px 16px", borderRadius: 12, border: `1.5px dashed ${ds.borderStrong}`, fontSize: 13, color: ds.muted }}>
        Os anexos do CS ainda não estão ativados no servidor.
      </div>
    );
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
      {meus.length === 0 ? (
        <div style={{ padding: "14px 16px", borderRadius: 12, border: `1.5px dashed ${ds.borderStrong}`, fontSize: 13, color: ds.muted }}>{vazio}</div>
      ) : (
        <ul style={{ listStyle: "none", margin: 0, padding: 0 }}>
          {meus.map((d) => <LinhaDocumento key={d.id} doc={d} onRemovido={onRemovido} />)}
        </ul>
      )}
      {somenteLeitura ? null : abrindo ? (
        <FormAnexo projectId={projectId} categoria={categoria} sprints={sprints} onAnexado={onAnexado} onFechar={() => setAbrindo(false)} />
      ) : (
        <button type="button" onClick={() => setAbrindo(true)}
          style={{ padding: 10, minHeight: 44, borderRadius: 10, border: 0, background: ds.surface2, font: "inherit", fontSize: 13, fontWeight: 600, color: ds.text2, cursor: "pointer" }}>
          + {rotuloBotao}
        </button>
      )}
    </div>
  );
}
