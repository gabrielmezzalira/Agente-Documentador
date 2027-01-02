"use client";

import { Fragment, useEffect, useState, type CSSProperties, type FormEvent } from "react";
import { anexarCsDocumento, csAgente, csDocumentoUrl, documentoContratoParaAbrir, documentoContratoUrl, removerCsDocumento, type CsCategoria, type CsDocumento, type CsExtracao, type CsExtracaoResumo, type DocumentoContrato } from "../../../lib/api";
import { ds } from "../../../lib/ds";
import { dataBr, DESTAQUES } from "./visaoCs";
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
  { valor: "prd", rotulo: "PRD" },
  { valor: "repasse_feedback", rotulo: "Repasse de call de feedback" },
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

const ESTADO_LEITURA: Record<CsExtracaoResumo["estado"] | "na_fila", { texto: string; cor: string }> = {
  na_fila: { texto: "aguardando a leitura do agente", cor: ds.muted },
  processando: { texto: "o agente está lendo", cor: ds.amber },
  pronto: { texto: "lido pelo agente", cor: ds.green },
  falhou: { texto: "a leitura falhou", cor: ds.red },
  sem_texto: { texto: "sem texto legível: anexe uma versão com texto", cor: ds.red },
};

/** O que o agente tirou do documento; só busca quando a pessoa abre. */
function Leitura({ docId }: { docId: string }) {
  const [dados, setDados] = useState<CsExtracao | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  useEffect(() => {
    let ativo = true;
    csAgente.extracao(docId).then((d) => { if (ativo) setDados(d); }).catch((e: Error) => { if (ativo) setErro(e.message); });
    return () => { ativo = false; };
  }, [docId]);
  if (erro) return <span role="alert" style={{ fontSize: 13, color: ds.red }}>{erro}</span>;
  if (!dados) return <span style={{ fontSize: 13, color: ds.muted }}>Carregando a leitura…</span>;
  const e = dados.extracao;
  if (!e) return <span style={{ fontSize: 13, color: ds.muted }}>Ainda não há leitura deste documento.</span>;
  const lista = (titulo: string, itens: string[]) => itens.length > 0 && (
    <div>
      <b style={{ color: ds.white }}>{titulo}</b>
      <ul style={{ margin: "4px 0 0", paddingLeft: 18 }}>{itens.map((t, i) => <li key={i}>{t}</li>)}</ul>
    </div>
  );
  return (
    <div style={{ flexBasis: "100%", display: "flex", flexDirection: "column", gap: 10, padding: 14, borderRadius: 10, background: ds.surface2, fontSize: 13, color: ds.text2 }}>
      <span>{e.resumo}</span>
      {dados.destaques?.sinal_satisfacao && <span><b style={{ color: ds.white }}>Sinal do cliente:</b> {dados.destaques.sinal_satisfacao}</span>}
      {DESTAQUES.map(([chave, nome]) => <Fragment key={chave}>{lista(nome, dados.destaques?.[chave] ?? [])}</Fragment>)}
      {lista("Compromissos", (e.compromissos ?? []).map((c) => `${c.quem}: ${c.o_que}${c.prazo ? ` (${c.prazo})` : ""}`))}
      {lista("Itens de escopo", (e.itens_de_escopo ?? []).map((i) => i.descricao))}
      {!!e.imagens_nao_lidas && <span style={{ color: ds.amber }}>Há {e.imagens_nao_lidas} {e.imagens_nao_lidas === 1 ? "imagem" : "imagens"} no arquivo que o agente não lê.</span>}
      {dados.truncado && <span style={{ color: ds.amber }}>O documento é muito longo: só o começo foi lido.</span>}
    </div>
  );
}

/** Linha de um documento: título, tipo, data, baixar e remover (com confirmação na própria linha). */
function LinhaDocumento({ doc, leitura, onRemovido }: { doc: CsDocumento; leitura?: CsExtracaoResumo["estado"] | "na_fila"; onRemovido: (id: string) => void }) {
  const somenteLeitura = useSomenteLeitura();
  const [lendo, setLendo] = useState(false);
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
        {leitura && <span style={{ fontSize: 12.5, color: ESTADO_LEITURA[leitura].cor }}>{ESTADO_LEITURA[leitura].texto}</span>}
        {erro && <span role="alert" style={{ fontSize: 12.5, color: ds.red }}>{erro}</span>}
      </div>
      {leitura === "pronto" && (
        <button type="button" onClick={() => setLendo((v) => !v)} aria-expanded={lendo} style={botao}>{lendo ? "Ocultar resumo" : "Ver resumo"}</button>
      )}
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
      {lendo && <Leitura docId={doc.id} />}
    </li>
  );
}

/** Contrato e PRD que o gerente anexou na página do projeto: o mesmo arquivo, sem cópia. Trocar ou remover é lá. */
export function AnexadosNoProjeto({ projectId, docs }: { projectId: string; docs: DocumentoContrato[] }) {
  const [abrindo, setAbrindo] = useState<string | null>(null);
  const [erro, setErro] = useState<string | null>(null);

  async function abrir(doc: DocumentoContrato) {
    setErro(null);
    setAbrindo(doc.id);
    const aba = window.open("", "_blank"); // antes de buscar: depois, o navegador bloqueia a aba
    try {
      const url = URL.createObjectURL(await documentoContratoParaAbrir(projectId, doc));
      if (aba) { aba.opener = null; aba.location.href = url; } else setErro("O navegador bloqueou a nova aba. Use Baixar.");
      setTimeout(() => URL.revokeObjectURL(url), 60_000);
    } catch (e) {
      aba?.close();
      setErro((e as Error).message);
    } finally {
      setAbrindo(null);
    }
  }

  if (docs.length === 0) return null;
  return (
    <>
      <ul aria-label="Anexados no projeto" style={{ listStyle: "none", margin: 0, padding: 0 }}>
        {docs.map((d) => (
          <li key={d.id} style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: "8px 12px", padding: "12px 0", borderTop: `1px solid ${ds.border}` }}>
            <div style={{ flex: "1 1 200px", minWidth: 0, display: "flex", flexDirection: "column", gap: 2 }}>
              <span style={{ fontWeight: 600, color: ds.white, overflowWrap: "anywhere" }}>{d.nome_original}</span>
              <span style={{ fontSize: 12.5, color: ds.muted }}>{d.tipo === "prd" ? "PRD" : "Contrato"} · {d.extensao.toUpperCase()} · {tamanho(d.tamanho)}</span>
              <span style={{ fontSize: 12.5, color: ds.text2 }}>Anexado no projeto{d.criado_por_nome?.trim() ? ` por ${d.criado_por_nome.trim()}` : ""}</span>
            </div>
            {d.extensao !== "docx" && (
              <button type="button" onClick={() => abrir(d)} disabled={abrindo !== null} aria-label={`Abrir ${d.nome_original}`} style={botao}>{abrindo === d.id ? "Abrindo…" : "Abrir"}</button>
            )}
            <a href={documentoContratoUrl(projectId, d.id)} download aria-label={`Baixar ${d.nome_original}`} style={{ color: ds.green, fontSize: 13, fontWeight: 600 }}>Baixar</a>
          </li>
        ))}
      </ul>
      {erro && <span role="alert" style={{ fontSize: 13, color: ds.red }}>{erro}</span>}
    </>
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
  // O repasse resume uma call: sem a data dela, o último contato do CS contaria o dia do anexo.
  const pedeData = transcricao || tipo === "repasse_feedback" || tipo === "csat";
  const prefixo = `${categoria}-${projectId}`;

  async function enviar(e: FormEvent) {
    e.preventDefault();
    if (!arquivo) { setErro("Escolha o arquivo."); return; }
    setEnviando(true);
    setErro(null);
    try {
      const doc = await anexarCsDocumento(projectId, {
        categoria, tipo, titulo, arquivo,
        data_reuniao: pedeData && data ? data : undefined,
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
        {pedeData && (
          <label style={rotulo} htmlFor={`${prefixo}-data`}>
            {transcricao ? "Data da reunião" : tipo === "csat" ? "Data da resposta" : "Data da call"}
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
export function SecaoDocumentos({ projectId, categoria, docs, sprints, indisponivel, vazio, rotuloBotao, extracoes, onAnexado, onRemovido }: {
  projectId: string; categoria: CsCategoria; docs: CsDocumento[]; sprints: number[]; indisponivel: boolean;
  vazio: string; rotuloBotao: string; extracoes?: CsExtracaoResumo[]; onAnexado: (d: CsDocumento) => void; onRemovido: (id: string) => void;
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
          {meus.map((d) => <LinhaDocumento key={d.id} doc={d} onRemovido={onRemovido}
            leitura={extracoes && (extracoes.find((x) => x.documento_id === d.id)?.estado ?? "na_fila")} />)}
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
