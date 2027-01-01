"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useMemo, useState, type CSSProperties, type ReactNode } from "react";
import { PENDENCIAS, STATUS_INFO, TOM_STATUS } from "../../../components/acompanhamento/visual";
import { Chip, EmptyState, ErrorNotice } from "../../../components/ds";
import {
  csAgente, getDetalheProjeto, getProject, listCsDocumentos, listDocumentosContrato, listFuncionalidades, listIngestions, listSprints, listSprintsHomologacao, marcarHomologacao,
  type AcompDetalheResponse, type CsDocumento, type CsReuniao, type DocumentoContrato, type FuncionalidadeResponse, type Ingestion, type Project, type SprintWithStatus,
} from "../../../lib/api";
import { cardStyle, ds } from "../../../lib/ds";
import { SUBAREA_LABEL } from "../../useCarteira";
import { AnexadosNoProjeto, SecaoDocumentos } from "./DocumentosCs";
import EditarCliente from "./EditarCliente";
import { AnaliseDoAgente, Cronologia, DefinicaoDeSucesso, SituacaoDoAgente } from "./PainelAgente";
import AVista from "./AVista";
import AbaOportunidades from "./Oportunidades";
import { useOportunidades } from "../../../components/oportunidades/useOportunidades";
import { useAgente, type Agente } from "./useAgente";
import { useSomenteLeitura } from "../../../components/AuthGuard";
import {
  aVista, dataBr, documentacao, execucao, linhaDoTempo, registrosDoSquad, sprintsDeHomologacao, sprintsIniciadas, validacao, type MarcoLinha,
} from "./visaoCs";

const mono: CSSProperties = { fontFamily: ds.fontMono, fontVariantNumeric: "tabular-nums" };
const muted: CSSProperties = { fontSize: 13, color: ds.muted };
const etiqueta: CSSProperties = { ...mono, fontSize: 11, color: ds.muted, letterSpacing: "0.02em" };

interface Dados {
  projeto: Project;
  detalhe: AcompDetalheResponse | null;
  sprints: SprintWithStatus[];
  ingestions: Ingestion[];
  funcs: FuncionalidadeResponse[];
  /** Documentos do CS e sprints marcadas. `csIndisponivel`: as rotas /cs ainda não estão no servidor. */
  csDocs: CsDocumento[];
  /** Contrato e PRD em vigor, anexados na página do projeto. Aqui só dá para abrir e baixar. */
  docsProjeto: DocumentoContrato[];
  homologMarcadas: number[];
  csIndisponivel: boolean;
  /** Calculada no backend, a mesma que o agente usa; "—" se a rota ainda não existe. */
  fase: string;
  /** null: a rota ainda não existe no servidor. */
  reuniao: CsReuniao | null;
}

interface Acoes {
  setCsDocs: (f: (atual: CsDocumento[]) => CsDocumento[]) => void;
  alternarHomologacao: (sprintId: string, numero: number, marcar: boolean) => Promise<void>;
}

function Painel({ titulo, fonte, children, style }: { titulo: string; fonte?: ReactNode; children: ReactNode; style?: CSSProperties }) {
  return (
    <section aria-label={titulo} style={{ ...cardStyle, padding: 24, display: "flex", flexDirection: "column", gap: 16, minWidth: 0, ...style }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
        <h2 style={{ fontSize: 18, fontWeight: 600, color: ds.white }}>{titulo}</h2>
        {fonte && <span style={etiqueta}>{fonte}</span>}
      </div>
      {children}
    </section>
  );
}

/** Bloco tracejado: informação que ainda não chega ao DocuData. */
function Tracejado({ titulo, texto, fonte }: { titulo: string; texto: string; fonte?: string }) {
  return (
    <div style={{ padding: "14px 16px", borderRadius: 12, border: `1.5px dashed ${ds.borderStrong}`, display: "flex", flexDirection: "column", gap: 4 }}>
      <div style={{ display: "flex", justifyContent: "space-between", gap: 12, flexWrap: "wrap" }}>
        <span style={{ fontWeight: 600, color: ds.white }}>{titulo}</span>
        {fonte && <span style={etiqueta}>{fonte}</span>}
      </div>
      <span style={muted}>{texto}</span>
    </div>
  );
}

function Indicador({ rotulo, valor, detalhe, cor }: { rotulo: string; valor: string; detalhe: string; cor?: string }) {
  return (
    <div style={{ padding: "14px 16px", borderRadius: 12, background: ds.surface2, border: `1px solid ${ds.border}` }}>
      <div style={muted}>{rotulo}</div>
      <div style={{ fontSize: 24, fontWeight: 700, letterSpacing: "-0.02em", color: cor ?? ds.white }}>{valor}</div>
      <div style={{ fontSize: 12, color: ds.muted }}>{detalhe}</div>
    </div>
  );
}

function pct(v: number | null | undefined): string {
  return v == null ? "—" : `${Math.round(v)}%`;
}

function corDoMarco(tom: MarcoLinha["tom"]): CSSProperties {
  if (tom === "hoje") return { width: 16, height: 16, borderRadius: "50%", background: ds.greenFill, border: `3px solid ${ds.greenSoft}`, boxSizing: "border-box", marginTop: 2 };
  if (tom === "futuro") return { width: 12, height: 12, borderRadius: "50%", border: `2px solid ${ds.borderStrong}`, boxSizing: "border-box", marginTop: 4 };
  return { width: 12, height: 12, borderRadius: "50%", background: tom === "atencao" ? ds.amber : ds.green, marginTop: 4 };
}

function VisaoGeral({ dados, hoje, acoes, agente }: { dados: Dados; hoje: Date; acoes: Acoes; agente: Agente }) {
  const { projeto: p, detalhe: d, sprints, ingestions, funcs, csDocs } = dados;
  const homolog = sprintsDeHomologacao(dados.homologMarcadas, csDocs);
  const somenteLeitura = useSomenteLeitura();
  const [marcando, setMarcando] = useState<string | null>(null);
  const [erroMarcar, setErroMarcar] = useState<string | null>(null);
  const exe = execucao(d);
  const val = validacao(funcs);
  const docs = documentacao(p, d, sprints, ingestions, csDocs, agente.dados?.campos.definicao_sucesso?.valor);
  const okDocs = docs.filter((x) => x.ok).length;
  const pctDocs = Math.round((okDocs / docs.length) * 100);
  const marcos = linhaDoTempo(p, d, sprints, hoje, dados.fase, homolog);
  const soPorTranscricao = (n: number) => !dados.homologMarcadas.includes(n) && homolog.has(n);

  async function alternar(m: MarcoLinha) {
    if (!m.sprintId || m.sprintNumero == null) return;
    const numero = m.sprintNumero;
    setMarcando(m.sprintId);
    setErroMarcar(null);
    try {
      await acoes.alternarHomologacao(m.sprintId, numero, !dados.homologMarcadas.includes(numero));
    } catch (e) {
      setErroMarcar((e as Error).message);
    } finally {
      setMarcando(null);
    }
  }
  const pendencias = aVista(p, d, funcs, hoje, (codigo, texto) => PENDENCIAS[codigo]?.titulo(texto) ?? texto);
  const [verDocs, setVerDocs] = useState(false);
  const spi = d?.numeros.spi_ultima_fechada ?? null;
  const raio = 46;
  const volta = 2 * Math.PI * raio;
  const discrepancia = exe.pct != null && val.pct != null && exe.pct - val.pct >= 20;

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
      <Painel titulo="Situação atual" fonte={agente.dados?.situacao.retrato ? "agente · DocuData" : "DocuData · Acompanhamento"}>
        <SituacaoDoAgente projectId={p.id} agente={agente} alternativa={d?.diagnostico} />
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(190px, 1fr))", gap: 12 }}>
          <Indicador rotulo="Prazo" valor={pct(d?.numeros.pct_prazo)} detalhe={p.data_inicio && p.data_fim_contratada ? `${dataBr(p.data_inicio)} a ${dataBr(p.data_fim_contratada)}` : "sem datas do contrato"} />
          <Indicador rotulo="Execução" valor={pct(exe.pct)} detalhe={exe.previsto ? `${exe.feito} de ${exe.previsto} pts concluídos` : "sem pontos previstos"} />
          <Indicador rotulo="Validação" valor={pct(val.pct)} detalhe={val.total ? `${val.aprovadas} de ${val.total} funcionalidades aprovadas` : "sem escopo cadastrado"} cor={discrepancia ? ds.amber : undefined} />
          <Indicador rotulo="Ritmo da última sprint" valor={spi == null ? "—" : `SPI ${spi.toFixed(2).replace(".", ",")}`} detalhe="pontos entregues ÷ previstos" cor={spi != null && spi < 0.9 ? ds.amber : undefined} />
        </div>
        {discrepancia && (
          <span style={{ fontSize: 13, color: ds.amber }}>
            A execução está {Math.round(exe.pct! - val.pct!)} pontos percentuais à frente da validação: muita coisa feita ainda não foi aprovada pelo cliente.
          </span>
        )}
        {agente.dados?.situacao.retrato && <AnaliseDoAgente retrato={agente.dados.situacao.retrato} />}
      </Painel>

      <div style={{ display: "flex", flexWrap: "wrap", gap: 20, alignItems: "flex-start" }}>
        <div style={{ flex: "999 1 560px", minWidth: 0, display: "flex", flexDirection: "column", gap: 20 }}>
          <AVista agente={agente} reuniao={dados.reuniao} projeto={p} pendencias={pendencias} hoje={hoje} />

          <Painel titulo="Sobre o projeto">
            <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
              <div style={{ display: "flex", justifyContent: "space-between", gap: 12, flexWrap: "wrap" }}>
                <span style={{ fontWeight: 600, color: ds.white }}>Resumo</span>
                {!p.description?.trim() && <span style={{ ...etiqueta, color: ds.amber }}>descrição vazia</span>}
              </div>
              <p style={{ color: ds.text2 }}>{p.description?.trim() || "O gerente ainda não preencheu a descrição do projeto."}</p>
            </div>
            <DefinicaoDeSucesso projectId={p.id} agente={agente}
              vazio={<Tracejado titulo="Definição de sucesso" texto="Sai da transcrição do onboarding: o que o cliente considera sucesso e como vai medir." fonte="transcrição do onboarding" />} />
          </Painel>

          <Painel titulo="Documentação do squad" fonte={p.gerente_nome ? `Cobrar ${p.gerente_nome}` : undefined}>
            <div style={{ display: "flex", alignItems: "center", gap: 20, flexWrap: "wrap" }}>
              <div style={{ position: "relative", width: 112, height: 112, flex: "none" }}>
                <svg width="112" height="112" viewBox="0 0 112 112" role="img" aria-label={`${pctDocs}% documentado`}>
                  <circle cx="56" cy="56" r={raio} fill="none" stroke={ds.border} strokeWidth="10" />
                  <circle cx="56" cy="56" r={raio} fill="none" stroke={ds.greenFill} strokeWidth="10" strokeLinecap="round"
                    strokeDasharray={`${(pctDocs / 100) * volta} ${volta}`} transform="rotate(-90 56 56)" />
                </svg>
                <span style={{ position: "absolute", inset: 0, display: "flex", alignItems: "center", justifyContent: "center", fontSize: 26, fontWeight: 700, color: ds.white }}>{pctDocs}%</span>
              </div>
              <div style={{ flex: 1, minWidth: 200, display: "flex", flexDirection: "column", gap: 10, alignItems: "flex-start" }}>
                <span style={{ fontSize: 15, fontWeight: 600, color: ds.white }}>{okDocs} de {docs.length} itens registrados no DocuData</span>
                <span style={muted}>Faltam: {docs.filter((x) => !x.ok && !x.informativo).map((x) => x.rotulo.toLowerCase()).join(", ") || "nada"}.</span>
                <button type="button" onClick={() => setVerDocs((v) => !v)} aria-expanded={verDocs}
                  style={{ padding: "8px 14px", minHeight: 36, borderRadius: 10, border: `1px solid ${ds.borderStrong}`, background: "transparent", font: "inherit", fontSize: 13, fontWeight: 600, color: ds.text, cursor: "pointer" }}>
                  {verDocs ? "Ocultar detalhes" : "Ver detalhes"}
                </button>
              </div>
            </div>
            {verDocs && (
              <>
                <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(240px, 1fr))", gap: "8px 24px", fontSize: 13, paddingTop: 16, borderTop: `1px solid ${ds.border}` }}>
                  {docs.map((x) => (
                    <div key={x.rotulo} style={{ display: "flex", gap: 8 }}>
                      <span role="img" aria-label={x.ok ? "Registrado" : x.informativo ? "Informativo" : "Faltando"} style={{ color: x.ok ? ds.green : x.informativo ? ds.muted : ds.red, fontWeight: 700 }}>{x.ok ? "✓" : x.informativo ? "•" : "✕"}</span>
                      <span style={{ color: ds.text }}>{x.rotulo} <span style={{ color: ds.muted }}>· {x.detalhe}</span></span>
                    </div>
                  ))}
                </div>
                <span style={{ fontSize: 12, color: ds.muted }}>Cada item vale igual. Dailys ficam de fora por serem opcionais.</span>
              </>
            )}
          </Painel>
        </div>

        <Painel titulo="Linha do tempo" fonte="DocuData" style={{ flex: "1 1 340px" }}>
          <ol style={{ listStyle: "none", margin: 0, padding: 0, display: "flex", flexDirection: "column" }}>
            {marcos.map((m, i) => (
              <li key={i} style={{ display: "flex", gap: 14 }}>
                <div style={{ display: "flex", flexDirection: "column", alignItems: "center" }}>
                  <span style={corDoMarco(m.tom)} />
                  {i < marcos.length - 1 && <span style={{ width: 2, flex: 1, background: m.tom === "hoje" || m.tom === "futuro" ? ds.border : ds.greenLine }} />}
                </div>
                <div style={{ paddingBottom: 18 }}>
                  <div style={{ ...etiqueta, color: m.tom === "hoje" ? ds.green : ds.muted }}>{m.etiqueta}</div>
                  <div style={{ fontWeight: 600, color: m.tom === "futuro" ? ds.text2 : ds.white }}>{m.titulo}</div>
                  {m.detalhe && <div style={muted}>{m.detalhe}</div>}
                  {m.sprintId && m.sprintNumero != null && !dados.csIndisponivel && (() => {
                    const numero = m.sprintNumero!;
                    if (soPorTranscricao(numero)) return <div style={{ fontSize: 12, color: ds.muted, marginTop: 4 }}>Homologação pela transcrição anexada</div>;
                    const marcada = dados.homologMarcadas.includes(numero);
                    if (somenteLeitura) return marcada ? <div style={{ fontSize: 12, color: ds.green, marginTop: 4 }}>Sprint de homologação ✓</div> : null;
                    return (
                      <button type="button" onClick={() => alternar(m)} disabled={marcando === m.sprintId} aria-pressed={marcada}
                        style={{ marginTop: 6, padding: "4px 10px", minHeight: 32, borderRadius: 8, border: `1px solid ${marcada ? ds.greenLine : ds.borderStrong}`, background: marcada ? ds.greenSoft : "transparent", font: "inherit", fontSize: 12, fontWeight: 600, color: marcada ? ds.green : ds.text2, cursor: "pointer" }}>
                        {marcando === m.sprintId ? "Salvando…" : marcada ? "Sprint de homologação ✓" : "Marcar como homologação"}
                      </button>
                    );
                  })()}
                </div>
              </li>
            ))}
          </ol>
          {erroMarcar && <span role="alert" style={{ fontSize: 13, color: ds.red }}>{erroMarcar}</span>}
        </Painel>
      </div>
    </div>
  );
}

function Documentos({ dados, acoes, agente }: { dados: Dados; acoes: Acoes; agente: Agente }) {
  const numeros = sprintsIniciadas(dados.sprints).map((s) => s.numero);
  const anexado = (doc: CsDocumento) => {
    acoes.setCsDocs((atual) => [doc, ...atual]);
    void agente.carregar(); // a leitura do documento já começou
  };
  const extracoes = agente.dados?.extracoes;
  const removido = (id: string) => acoes.setCsDocs((atual) => atual.filter((x) => x.id !== id));
  const reg = useMemo(() => registrosDoSquad(dados.ingestions), [dados.ingestions]);
  const [verRegistros, setVerRegistros] = useState(false);
  const somenteLeitura = useSomenteLeitura();
  return (
    <div style={{ display: "flex", flexWrap: "wrap", gap: 20, alignItems: "flex-start" }}>
      <div style={{ flex: "999 1 560px", minWidth: 0, display: "flex", flexDirection: "column", gap: 20 }}>
        <Painel titulo="Cronologia do projeto" fonte="agente">
          {agente.dados
            ? <Cronologia projectId={dados.projeto.id} nome={dados.projeto.name} versao={agente.dados.situacao.retrato?.id ?? null} vazio={<Tracejado titulo="Ainda não gerada" texto="O agente da cronologia vai escrever aqui um retrato da situação a cada novo registro, guardando como estava o projeto em cada fase." />} />
            : <Tracejado titulo="Ainda não gerada" texto="O agente da cronologia vai escrever aqui um retrato da situação a cada novo registro, guardando como estava o projeto em cada fase." />}
        </Painel>

        <Painel titulo="Registros do squad" fonte="DocuData">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 16, flexWrap: "wrap" }}>
            <div style={{ display: "flex", flexDirection: "column", gap: 2 }}>
              <span style={{ fontWeight: 600, color: ds.white }}>{reg.total} {reg.total === 1 ? "registro" : "registros"} em {reg.grupos.length} {reg.grupos.length === 1 ? "sprint" : "sprints"}</span>
              <span style={muted}>{reg.ultimo ? `Último em ${dataBr(reg.ultimo)}` : "Nenhum rito registrado ainda"}</span>
            </div>
            {reg.total > 0 && (
              <button type="button" onClick={() => setVerRegistros((v) => !v)} aria-expanded={verRegistros}
                style={{ padding: "8px 14px", minHeight: 36, borderRadius: 10, border: `1px solid ${ds.borderStrong}`, background: "transparent", font: "inherit", fontSize: 13, fontWeight: 600, color: ds.text, cursor: "pointer" }}>
                {verRegistros ? "Ocultar detalhes" : "Ver detalhes"}
              </button>
            )}
          </div>
          {verRegistros && (
            <div style={{ display: "flex", flexDirection: "column", borderTop: `1px solid ${ds.border}` }}>
              {reg.grupos.map((g) => (
                <div key={g.sprint}>
                  <div style={{ padding: "12px 0 6px" }}><span style={etiqueta}>SPRINT {g.sprint}</span></div>
                  {g.itens.map((it, i) => (
                    <div key={i} style={{ display: "flex", justifyContent: "space-between", gap: 12, padding: "8px 0", borderTop: `1px solid ${ds.border}`, color: ds.text }}>
                      <span>{it.tipo}</span><span style={{ ...mono, fontSize: 12, color: ds.muted }}>{dataBr(it.data)}</span>
                    </div>
                  ))}
                </div>
              ))}
            </div>
          )}
        </Painel>
      </div>

      <div style={{ flex: "1 1 340px", minWidth: 0, display: "flex", flexDirection: "column", gap: 20 }}>
        <Painel titulo="Transcrições">
          <span style={{ ...muted, marginTop: -8 }}>Toda conversa com o cliente: onboarding, reviews, homologação e as calls de feedback do CS.</span>
          <SecaoDocumentos projectId={dados.projeto.id} categoria="transcricao" docs={dados.csDocs} sprints={numeros} indisponivel={dados.csIndisponivel}
            vazio="Nenhuma transcrição anexada." rotuloBotao="Anexar transcrição" onAnexado={anexado} onRemovido={removido} extracoes={extracoes} />
        </Painel>
        <Painel titulo="Guardados pelo CS">
          <span style={{ ...muted, marginTop: -8 }}>{somenteLeitura ? "Documentos de referência do projeto: contrato, proposta, PRD e outros." : "Documentos de referência que você anexa quando achar pertinente: contrato, proposta, PRD e outros."}</span>
          <AnexadosNoProjeto projectId={dados.projeto.id} docs={dados.docsProjeto} />
          <SecaoDocumentos projectId={dados.projeto.id} categoria="referencia" docs={dados.csDocs} sprints={numeros} indisponivel={dados.csIndisponivel}
            vazio="Nenhum documento guardado." rotuloBotao="Anexar documento" onAnexado={anexado} onRemovido={removido} extracoes={extracoes} />
        </Painel>
      </div>
    </div>
  );
}

export default function CsProjetoPage() {
  const { id } = useParams<{ id: string }>();
  const [dados, setDados] = useState<Dados | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [aba, setAba] = useState<"geral" | "oportunidades" | "docs">("geral");
  const somenteLeituraPagina = useSomenteLeitura();
  const hoje = useMemo(() => new Date(), []);
  const agente = useAgente(id);
  const oportunidades = useOportunidades(id);
  const abertas = oportunidades.mapa?.itens.filter((o) => o.estado !== "descartada").length ?? 0;

  useEffect(() => {
    let ativo = true;
    Promise.all([
      getProject(id),
      getDetalheProjeto(id).catch(() => null),
      listSprints(id).catch(() => [] as SprintWithStatus[]),
      listIngestions(id).catch(() => [] as Ingestion[]),
      listFuncionalidades(id).catch(() => [] as FuncionalidadeResponse[]),
      // As rotas /cs são novas: se o servidor ainda não as tem, a página funciona sem os anexos.
      Promise.all([listCsDocumentos(id), listSprintsHomologacao(id)]).catch(() => null),
      csAgente.fase(id).catch(() => ({ fase: "—" })),
      csAgente.reuniao(id).catch(() => null),
      listDocumentosContrato(id).catch(() => [] as DocumentoContrato[]),
    ])
      .then(([projeto, detalhe, sprints, ingestions, funcs, cs, { fase }, reuniao, docsProjeto]) => {
        if (!ativo) return;
        setDados({
          projeto, detalhe, sprints, ingestions, funcs,
          csDocs: cs?.[0] ?? [], docsProjeto: docsProjeto.filter((x) => x.atual), homologMarcadas: (cs?.[1] ?? []).map((x) => x.sprint_numero), csIndisponivel: cs === null, fase, reuniao,
        });
      })
      .catch((e: Error) => { if (ativo) setErro(e.message || "Não foi possível abrir o projeto."); });
    return () => { ativo = false; };
  }, [id]);

  if (erro) return <ErrorNotice>{erro}</ErrorNotice>;
  if (!dados) return <EmptyState>Carregando o projeto…</EmptyState>;

  const { projeto: p, detalhe: d } = dados;
  const nRegistros = registrosDoSquad(dados.ingestions).total + dados.csDocs.length + dados.docsProjeto.length;
  const acoes: Acoes = {
    setCsDocs: (f) => setDados((atual) => (atual ? { ...atual, csDocs: f(atual.csDocs) } : atual)),
    alternarHomologacao: async (sprintId, numero, marcar) => {
      await marcarHomologacao(sprintId, marcar);
      const nova = await csAgente.fase(id).catch(() => null);
      setDados((atual) => atual ? {
        ...atual,
        homologMarcadas: marcar ? [...atual.homologMarcadas, numero] : atual.homologMarcadas.filter((n) => n !== numero),
        fase: nova?.fase ?? atual.fase,
      } : atual);
    },
  };
  const abaStyle = (ativa: boolean): CSSProperties => ({
    background: "none", border: 0, padding: "10px 0", marginBottom: -1, font: "inherit", fontSize: 14, cursor: "pointer",
    display: "flex", alignItems: "center", gap: 6, color: ativa ? ds.white : ds.muted, fontWeight: ativa ? 600 : 400,
    borderBottom: `2px solid ${ativa ? ds.greenFill : "transparent"}`,
  });

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
      <Link href="/cs/carteira" style={{ color: ds.muted, fontSize: 13 }}>‹ Carteira</Link>

      <section style={{ display: "flex", flexWrap: "wrap", alignItems: "flex-end", justifyContent: "space-between", gap: 16 }}>
        <div style={{ display: "flex", flexDirection: "column", gap: 8, minWidth: 0 }}>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
            {p.is_delivered ? <Chip tone="neutral">Entregue</Chip> : d && <Chip tone={TOM_STATUS[d.status]} dot>{STATUS_INFO[d.status].nome}</Chip>}
            <Chip tone="green">Fase: {dados.fase}</Chip>
            <Chip tone="neutral">{SUBAREA_LABEL[p.subarea]}</Chip>
          </div>
          <h1 style={{ fontSize: 30, fontWeight: 700, letterSpacing: "-0.035em", color: ds.white }}>{p.name}</h1>
          <div style={{ color: ds.muted, display: "flex", flexWrap: "wrap", alignItems: "center", gap: 6 }}>
            <EditarCliente projectId={p.id} cliente={p.client} podeEditar={!dados.csIndisponivel && !somenteLeituraPagina}
              onSalvo={(novo) => setDados((atual) => (atual ? { ...atual, projeto: { ...atual.projeto, client: novo } } : atual))} />
            {p.gerente_nome && <> · Gerente <b style={{ color: ds.white }}>{p.gerente_nome}</b></>}
          </div>
        </div>
        <Link href={`/${p.subarea}/projects/${p.id}`}
          style={{ padding: "10px 16px", borderRadius: 10, background: ds.greenFill, color: ds.onGreen, fontWeight: 600 }}>
          Abrir no DocuData
        </Link>
      </section>

      <div role="tablist" aria-label="Seções do projeto" style={{ display: "flex", gap: 24, borderBottom: `1px solid ${ds.border}` }}>
        <button type="button" role="tab" aria-selected={aba === "geral"} onClick={() => setAba("geral")} style={abaStyle(aba === "geral")}>Visão geral</button>
        {p.subarea !== "pta" && (
          <button type="button" role="tab" aria-selected={aba === "oportunidades"} onClick={() => setAba("oportunidades")} style={abaStyle(aba === "oportunidades")}>
            Oportunidades <span style={{ ...mono, fontSize: 11, padding: "1px 6px", borderRadius: 6, background: ds.surface2, color: ds.text2 }}>{abertas}</span>
          </button>
        )}
        <button type="button" role="tab" aria-selected={aba === "docs"} onClick={() => setAba("docs")} style={abaStyle(aba === "docs")}>
          Documentos <span style={{ ...mono, fontSize: 11, padding: "1px 6px", borderRadius: 6, background: ds.surface2, color: ds.text2 }}>{nRegistros}</span>
        </button>
      </div>

      {aba === "geral" ? <VisaoGeral dados={dados} hoje={hoje} acoes={acoes} agente={agente} />
        : aba === "oportunidades" ? <AbaOportunidades projectId={p.id} oportunidades={oportunidades} />
        : <Documentos dados={dados} acoes={acoes} agente={agente} />}
    </div>
  );
}
