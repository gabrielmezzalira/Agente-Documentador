"use client";
import { PessoaComFoto } from "../components/Avatar";

import { useEffect, useMemo, useState } from "react";
import FiltroSubarea from "../components/FiltroSubarea";
import SeletoresFiltro from "../components/SeletoresFiltro";
import { useAuth } from "../components/AuthGuard";
import { ehObservador, veLideranca } from "../lib/cargos";
import { Button, Card, EmptyState, ErrorNotice, Field, Modal, PageHeader, Textarea } from "../components/ds";
import { ds, labelStyle } from "../lib/ds";
import {
  editarAvaliacao,
  getEdicoesAvaliacao,
  getHistoricoAvaliacoes,
  type AvaliacaoEdicaoItem,
  type AvaliacaoHistoricoItem,
} from "../lib/api";
import {
  FACETAS_AVALIACAO, agruparAvaliacoes, ajustarSelecao, filtrarPorFacetas, noEscopo, opcoesDaFaceta,
  type Area, type Escopo, type FiltroAvaliacao, type Selecao,
} from "../lib/filtrosDashboard";
import { CAMPOS_RESPOSTA, ROTULO_NAO_SE_APLICOU, aceitaNaoSeAplicou, mediaGerente100, perguntas, type Notas } from "../lib/perguntasAvaliacao";

function notasDe(a: AvaliacaoHistoricoItem): Notas {
  return {
    resposta_1: a.resposta_1,
    resposta_2: a.resposta_2,
    resposta_3: a.resposta_3,
    resposta_4: a.resposta_4,
    resposta_5: a.resposta_5,
    resposta_7: a.resposta_7,
  };
}

function formatData(iso: string): string {
  return new Date(iso).toLocaleDateString("pt-BR", { day: "2-digit", month: "2-digit", year: "numeric" });
}

const SEM_FILTRO: Selecao<FiltroAvaliacao> = { projeto: "", sprint: "", avaliador: "", operacional: "" };

export default function AvaliacoesPage() {
  const auth = useAuth();
  const [itens, setItens] = useState<AvaliacaoHistoricoItem[] | null>(null);
  const [erro, setErro] = useState("");
  const [escopo, setEscopo] = useState<Escopo>("citi");
  const [area, setArea] = useState<Area>("todos");
  const [selecao, setSelecao] = useState(SEM_FILTRO);
  // Só o que a pessoa abriu ou fechou à mão; sobrevive à edição de uma nota.
  const [abertos, setAbertos] = useState<Record<string, boolean>>({});
  const [editando, setEditando] = useState<AvaliacaoHistoricoItem | null>(null);
  const [vendoHistorico, setVendoHistorico] = useState<AvaliacaoHistoricoItem | null>(null);

  const bloqueado = !!auth && !veLideranca(auth.cargo);
  const somenteLeitura = ehObservador(auth?.cargo);

  useEffect(() => {
    if (!auth || bloqueado) return;
    getHistoricoAvaliacoes()
      .then(setItens)
      .catch((e: Error) => setErro(e.message));
  }, [auth, bloqueado]);

  const base = useMemo(() => (itens ?? []).filter((i) => noEscopo(i.subarea, escopo, area)), [itens, escopo, area]);
  const filtro = useMemo(() => {
    if (!itens) return selecao;
    const s = ajustarSelecao(base, FACETAS_AVALIACAO, selecao);
    return s.sprint && !s.projeto ? { ...s, sprint: "" } : s;
  }, [itens, base, selecao]);
  useEffect(() => {
    if (filtro !== selecao) setSelecao(filtro);
  }, [filtro, selecao]);
  const filtrados = useMemo(() => filtrarPorFacetas(base, FACETAS_AVALIACAO, filtro), [base, filtro]);
  const grupos = useMemo(() => agruparAvaliacoes(filtrados), [filtrados]);
  const temFiltro = escopo === "pta" || area !== "todos" || Object.values(filtro).some(Boolean);

  function trocarEscopo(e: Escopo) {
    setEscopo(e);
    setArea("todos");
    setSelecao(SEM_FILTRO);
  }

  const seletor = (chave: FiltroAvaliacao, rotulo: string) => ({
    rotulo,
    valor: filtro[chave],
    opcoes: opcoesDaFaceta(base, FACETAS_AVALIACAO, filtro, chave),
    onChange: (valor: string) => setSelecao({ ...filtro, [chave]: valor }),
  });
  // A sprint depende do projeto; as mais novas primeiro.
  const sprint = seletor("sprint", "Sprint");
  const seletores = [
    { ...seletor("projeto", "Projeto"), onChange: (projeto: string) => setSelecao({ ...filtro, projeto, sprint: "" }) },
    { ...sprint, todos: "Todas", disabled: !filtro.projeto, opcoes: filtro.projeto ? [...sprint.opcoes].reverse() : [] },
    seletor("avaliador", "Avaliador"),
    seletor("operacional", "Operacional"),
  ];

  function onSalvo(atualizada: AvaliacaoHistoricoItem) {
    setItens((prev) => (prev ?? []).map((i) => (i.id === atualizada.id ? atualizada : i)));
    setEditando(null);
  }

  if (bloqueado) return <ErrorNotice>Acesso restrito a Líder e Owner.</ErrorNotice>;

  return (
    <>
      <PageHeader eyebrow="Gestão de pessoas" title="Avaliações do gerente" subtitle={somenteLeitura ? "Notas da avaliação semanal por operacional e sprint." : "Notas da avaliação semanal por operacional e sprint. Corrigir uma nota atualiza o ranking."}
        actions={<FiltroSubarea escopo={escopo} onEscopo={trocarEscopo} area={area} onArea={setArea} semPta={somenteLeitura} />}
      />

      <SeletoresFiltro seletores={seletores} />

      {erro && <ErrorNotice>{erro}</ErrorNotice>}
      {!itens && !erro && <p role="status" style={{ margin: 0, color: ds.muted }}>Carregando...</p>}
      {itens && filtrados.length === 0 && (
        <EmptyState>Nenhuma avaliação registrada{temFiltro ? " para este filtro" : " ainda"}.</EmptyState>
      )}

      {grupos.map((g) => {
        const aberto = abertos[g.chave] ?? g.abertoPorPadrao;
        const regiaoId = `avaliacoes-${g.chave}`;
        const textos = perguntas(g.linhas[0].modo_trabalho);
        const colunas = `minmax(0,1.6fr) minmax(0,1.3fr) repeat(${textos.length}, 48px) 80px 150px`;
        return (
          <section key={g.chave} aria-label={`${g.projeto} · Sprint ${g.sprint ?? "—"}`} style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            <h2 style={{ margin: 0 }}>
              <button
                type="button"
                aria-expanded={aberto}
                aria-controls={regiaoId}
                onClick={() => setAbertos((m) => ({ ...m, [g.chave]: !aberto }))}
                style={{ display: "flex", alignItems: "center", flexWrap: "wrap", gap: 10, width: "100%", minHeight: 44, padding: 0, background: "none", border: "none", cursor: "pointer", fontFamily: "inherit", textAlign: "left" }}
              >
                <span aria-hidden="true" style={{ width: 14, fontSize: 13, color: ds.muted }}>{aberto ? "▾" : "▸"}</span>
                <span style={{ fontSize: 19, fontWeight: 700, letterSpacing: "-0.02em", color: ds.white }}>{g.projeto}</span>
                <span style={{ fontSize: 15, fontWeight: 400, color: ds.muted }}>· Sprint {g.sprint ?? "—"}</span>
                <span style={{ fontFamily: ds.fontMono, fontSize: 12, fontWeight: 400, color: ds.muted }}>{g.linhas.length} {g.linhas.length === 1 ? "avaliação" : "avaliações"}</span>
              </button>
            </h2>
            {aberto && <Card id={regiaoId} style={{ overflowX: "auto" }}>
              <div role="table" className="ds-aval-tabela" style={{ display: "flex", flexDirection: "column", minWidth: 760 }}>
                <div role="row" className="ds-aval-cabecalho" style={{ display: "grid", gridTemplateColumns: colunas, gap: 12, padding: "10px 16px", borderBottom: `1px solid ${ds.border}` }}>
                  <span role="columnheader" style={labelStyle}>Operacional</span>
                  <span role="columnheader" style={labelStyle}>Avaliador</span>
                  {textos.map((texto, idx) => <span key={idx} role="columnheader" title={texto} style={{ ...labelStyle, cursor: "help" }}>P{idx + 1}</span>)}
                  <span role="columnheader" style={labelStyle}>Média</span>
                  <span role="columnheader" style={srOnly}>Ações</span>
                </div>
                {g.linhas.map((a, i) => (
                  <div key={a.id} role="row" className="ds-aval-linha" style={{ display: "grid", gridTemplateColumns: colunas, gap: 12, alignItems: "center", padding: "14px 16px", borderTop: i > 0 ? `1px solid ${ds.border}` : "none", fontSize: 14, color: ds.text2 }}>
                    <span role="cell" className="ds-aval-larga" style={{ display: "flex", flexDirection: "column", gap: 4, minWidth: 0 }}>
                      <PessoaComFoto nome={a.operacional_nome}><span style={{ color: ds.white, fontWeight: 600 }}>{a.operacional_nome}</span></PessoaComFoto>
                      {a.total_edicoes > 0 && a.ultima_edicao_em && (
                        <span style={{ fontSize: 11.5, color: ds.amber }}>editada por {a.ultima_edicao_por} em {formatData(a.ultima_edicao_em)}</span>
                      )}
                    </span>
                    <span role="cell" className="ds-aval-larga">{a.avaliador_nome}</span>
                    {CAMPOS_RESPOSTA.map((c, idx) => <span key={c} role="cell"><span aria-hidden="true" className="ds-aval-rotulo">P{idx + 1}</span><NotaCelula valor={a[c]} pergunta={textos[idx]} /></span>)}
                    <span role="cell" className="ds-aval-larga" data-rotulo="Média " style={{ fontFamily: ds.fontMono, fontSize: 15, fontWeight: 700, color: ds.white }}>{mediaGerente100(notasDe(a)) ?? "—"}</span>
                    <span role="cell" className="ds-aval-larga ds-aval-acoes" style={{ display: "flex", gap: 10, justifyContent: "flex-end", whiteSpace: "nowrap" }}>
                      {!somenteLeitura && <button type="button" onClick={() => setEditando(a)} style={btnLinkStyle}>Editar</button>}
                      {a.total_edicoes > 0 && (
                        <button type="button" onClick={() => setVendoHistorico(a)} style={{ ...btnLinkStyle, color: ds.text2 }}>Histórico ({a.total_edicoes})</button>
                      )}
                    </span>
                  </div>
                ))}
              </div>
            </Card>}
          </section>
        );
      })}

      {editando && <EditarModal avaliacao={editando} onClose={() => setEditando(null)} onSalvo={onSalvo} />}
      {vendoHistorico && <HistoricoModal avaliacao={vendoHistorico} onClose={() => setVendoHistorico(null)} />}
    </>
  );
}

/** Nota 0–5 numa célula de calor: quanto maior, mais verde (protótipo 11). Zero fica apagado. */
function NotaCelula({ valor, pergunta }: { valor: number | null | undefined; pergunta?: string }) {
  const v = valor ?? 0;
  return (
    <span
      title={pergunta ? `${pergunta}: ${valor ?? ROTULO_NAO_SE_APLICOU.toLowerCase()}` : undefined}
      style={{
        display: "inline-flex", alignItems: "center", justifyContent: "center", width: 30, height: 30, borderRadius: 8,
        fontFamily: ds.fontMono, fontSize: 13, fontWeight: 600,
        background: v > 0 ? `rgba(62,224,111,${(0.055 * v).toFixed(3)})` : "rgb(var(--ds-fg-rgb) / 0.03)",
        color: v > 0 ? ds.white : ds.dim,
      }}
    >
      {valor ?? "n/a"}
    </span>
  );
}

function EditarModal({
  avaliacao, onClose, onSalvo,
}: {
  avaliacao: AvaliacaoHistoricoItem;
  onClose: () => void;
  onSalvo: (a: AvaliacaoHistoricoItem) => void;
}) {
  const originais = notasDe(avaliacao);
  const [notas, setNotas] = useState<Notas>(originais);
  const [motivo, setMotivo] = useState("");
  const [salvando, setSalvando] = useState(false);
  const [erro, setErro] = useState("");

  const mudou = CAMPOS_RESPOSTA.some((c) => notas[c] !== originais[c]);
  const podeSalvar = mudou && motivo.trim().length > 0 && !salvando;

  async function salvar() {
    setSalvando(true);
    setErro("");
    try {
      // 1 a 4 sempre têm nota (o formulário não oferece "não se aplicou" nelas).
      onSalvo(await editarAvaliacao(avaliacao.id, {
        resposta_1: notas.resposta_1 ?? 0,
        resposta_2: notas.resposta_2 ?? 0,
        resposta_3: notas.resposta_3 ?? 0,
        resposta_4: notas.resposta_4 ?? 0,
        resposta_5: notas.resposta_5,
        resposta_7: notas.resposta_7,
        motivo: motivo.trim(),
      }));
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Erro ao salvar");
    } finally {
      setSalvando(false);
    }
  }

  return (
    <Modal
      title={`Corrigir nota · ${avaliacao.operacional_nome}`}
      onClose={onClose}
      width={560}
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>Cancelar</Button>
          <Button variant="primary" onClick={salvar} disabled={!podeSalvar}>{salvando ? "Salvando…" : "Salvar correção"}</Button>
        </>
      }
    >
      <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
        <p style={{ margin: 0, fontSize: 13, color: ds.muted }}>
          {avaliacao.projeto_nome} · Sprint {avaliacao.sprint_numero ?? "—"} · avaliado por {avaliacao.avaliador_nome}
        </p>
        {perguntas(avaliacao.modo_trabalho).map((texto, idx) => {
          const campo = CAMPOS_RESPOSTA[idx];
          return (
            <fieldset key={campo} style={{ border: "none", padding: 0, margin: 0, display: "flex", flexDirection: "column", gap: 8 }}>
              <legend style={{ fontSize: 13.5, color: ds.text, fontWeight: 600, marginBottom: 8, padding: 0 }}>
                {idx + 1}. {texto}
              </legend>
              <div style={{ display: "flex", gap: 6 }}>
                {[0, 1, 2, 3, 4, 5, ...(aceitaNaoSeAplicou(campo) ? [null] : [])].map((n) => {
                  const ativo = notas[campo] === n;
                  return (
                    <button
                      key={n ?? "na"}
                      type="button"
                      aria-pressed={ativo}
                      aria-label={n == null ? ROTULO_NAO_SE_APLICOU : `Nota ${n}`}
                      onClick={() => setNotas((prev) => ({ ...prev, [campo]: n }))}
                      style={{
                        width: n == null ? "auto" : 36, padding: n == null ? "0 12px" : 0, height: 36, borderRadius: 8,
                        fontFamily: n == null ? "inherit" : ds.fontMono, fontSize: n == null ? 12.5 : 14, fontWeight: 600, cursor: "pointer",
                        border: `1px solid ${ativo ? ds.green : ds.innerBorder}`,
                        background: ativo ? ds.greenSoft : ds.inner,
                        color: ativo ? ds.green : ds.text2,
                      }}
                    >
                      {n ?? ROTULO_NAO_SE_APLICOU}
                    </button>
                  );
                })}
              </div>
            </fieldset>
          );
        })}
        <Field label="Motivo da correção" htmlFor="motivo-correcao" required error={erro || null}>
          <Textarea
            id="motivo-correcao"
            value={motivo}
            onChange={(e) => setMotivo(e.target.value)}
            rows={3}
            placeholder="Ex.: nota lançada errada, conversei com o gerente"
          />
        </Field>
      </div>
    </Modal>
  );
}

function HistoricoModal({ avaliacao, onClose }: { avaliacao: AvaliacaoHistoricoItem; onClose: () => void }) {
  const [edicoes, setEdicoes] = useState<AvaliacaoEdicaoItem[] | null>(null);
  const [erro, setErro] = useState("");
  const textos = perguntas(avaliacao.modo_trabalho);

  useEffect(() => {
    getEdicoesAvaliacao(avaliacao.id).then(setEdicoes).catch((e: Error) => setErro(e.message));
  }, [avaliacao.id]);

  return (
    <Modal title={`Histórico · ${avaliacao.operacional_nome}`} onClose={onClose} width={560}>
      {erro && <ErrorNotice>{erro}</ErrorNotice>}
      {!edicoes && !erro && <p role="status" style={{ margin: 0, color: ds.muted }}>Carregando...</p>}
      {edicoes?.map((e, i) => (
        <div key={e.id} style={{ borderTop: i > 0 ? `1px solid ${ds.border}` : "none", padding: "12px 0" }}>
          <p style={{ fontFamily: ds.fontMono, fontSize: 12, color: ds.muted, margin: "0 0 6px" }}>
            {e.editor_nome} · {formatData(e.criado_em)}
          </p>
          <ul style={{ margin: "0 0 6px", paddingLeft: 18, fontSize: 13, color: ds.text }}>
            {CAMPOS_RESPOSTA.map((c, idx) =>
              e.antes[c] !== e.depois[c] ? (
                <li key={c} title={textos[idx]}>P{idx + 1}: {e.antes[c] ?? "n/a"} → {e.depois[c] ?? "n/a"}</li>
              ) : null
            )}
          </ul>
          <p style={{ fontSize: 13, color: ds.text2, margin: 0 }}>“{e.motivo}”</p>
        </div>
      ))}
    </Modal>
  );
}

const btnLinkStyle: React.CSSProperties = { background: "none", border: "none", color: "var(--ds-green)", fontSize: 13.5, fontWeight: 600, cursor: "pointer", padding: 0, fontFamily: "inherit" };
const srOnly: React.CSSProperties = { position: "absolute", width: 1, height: 1, overflow: "hidden", clip: "rect(0 0 0 0)" };
