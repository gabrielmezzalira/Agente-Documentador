"use client";

import { useEffect, useState, type CSSProperties, type ReactNode } from "react";
import { Button, Chip, Modal, Textarea } from "../../../components/ds";
import DocSheet from "../../../components/docs/DocSheet";
import { useSomenteLeitura } from "../../../components/AuthGuard";
import { csAgente, type CsCampo, type CsFonte, type CsItemComFonte, type CsItemCronologia, type CsPergunta, type CsRetrato } from "../../../lib/api";
import { ds, type Tone } from "../../../lib/ds";
import type { Agente } from "./useAgente";
import { cronologiaMd, dataBr, EIXOS, momentoBr, nomeGatilho, ROTULO_EIXO } from "./visaoCs";

const muted: CSSProperties = { fontSize: 13, color: ds.muted };
const fonteMono: CSSProperties = { fontFamily: ds.fontMono, fontVariantNumeric: "tabular-nums", fontSize: 11, color: ds.muted, letterSpacing: "0.02em" };
const TOM_EIXO: Record<string, Tone> = { verde: "green", amarelo: "amber", vermelho: "red", sem_dados: "neutral" };

function Alerta({ children }: { children: ReactNode }) {
  return <span role="alert" style={{ fontSize: 13, color: ds.red }}>{children}</span>;
}

function nomeDaFonte(f: CsFonte): string {
  return f.data ? `${f.rotulo} · ${dataBr(f.data)}` : f.rotulo;
}

/** Texto do último retrato, quando foi escrito e o botão para pedir outro. */
export function SituacaoDoAgente({ projectId, agente, alternativa }: { projectId: string; agente: Agente; alternativa?: string | null }) {
  const somenteLeitura = useSomenteLeitura();
  const [pedindo, setPedindo] = useState(false);
  const [erro, setErro] = useState<string | null>(null);
  const s = agente.dados?.situacao;
  const texto = s?.retrato?.situacao_atual ?? alternativa;
  const processando = s?.estado === "processando" || pedindo;

  async function atualizar() {
    setPedindo(true);
    setErro(null);
    try {
      await csAgente.atualizar(projectId);
      await agente.carregar();
    } catch (e) {
      setErro((e as Error).message);
    } finally {
      setPedindo(false);
    }
  }

  return (
    <>
      {texto && <p style={{ fontSize: 16, lineHeight: 1.6, color: ds.text, maxWidth: 900 }}>{texto}</p>}
      {agente.ultimos && (
        <span style={{ fontSize: 13, color: ds.text2 }}>
          {agente.ultimos.registro
            ? <><b style={{ color: ds.white }}>Último registro:</b> {momentoBr(agente.ultimos.registro.data)}, {agente.ultimos.registro.rotulo}</>
            : "Nenhum registro no projeto ainda."}
        </span>
      )}
      {s && (
        <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: "8px 14px" }}>
          <span style={fonteMono}>
            {s.retrato ? `Retrato de ${momentoBr(s.retrato.gerado_em)} · ${nomeGatilho(s.retrato.gatilho)}` : "Ainda sem retrato do agente"}
          </span>
          <span aria-live="polite" style={{ fontSize: 13, color: ds.amber }}>
            {processando ? "O agente está lendo o projeto…" : s.estado === "falhou"
              ? s.erro_codigo === "sem_chave" ? "A chave Gemini não está configurada." : "A última leitura falhou. O que aparece aqui é o retrato anterior." : ""}
          </span>
          {!somenteLeitura && (
            <Button size="sm" onClick={atualizar} disabled={processando || s.atualizacoes_restantes === 0}
              title={s.atualizacoes_restantes === 0 ? "O limite de hoje acabou" : `Restam ${s.atualizacoes_restantes} hoje`}>
              Atualizar agora
            </Button>
          )}
        </div>
      )}
      {(erro || agente.erro) && <Alerta>{erro ?? agente.erro}</Alerta>}
    </>
  );
}

function Bloco({ titulo, children }: { titulo: string; children: ReactNode }) {
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 8, minWidth: 0 }}>
      <h3 style={{ fontSize: 14, fontWeight: 600, color: ds.white }}>{titulo}</h3>
      {children}
    </div>
  );
}

function ListaComFonte({ titulo, itens }: { titulo: string; itens: CsItemComFonte[] }) {
  if (!itens.length) return null;
  return (
    <Bloco titulo={titulo}>
      <ul style={{ listStyle: "none", margin: 0, padding: 0, display: "flex", flexDirection: "column", gap: 10 }}>
        {itens.map((i, n) => (
          <li key={n} style={{ display: "flex", flexDirection: "column", gap: 2 }}>
            <span style={{ fontSize: 14, color: ds.text }}>{i.texto}</span>
            {i.evidencia && <span style={muted}>{i.evidencia}</span>}
            {i.quem_cobrar && <span style={muted}>Cobrar: {i.quem_cobrar}</span>}
            <span style={fonteMono}>{nomeDaFonte(i.fonte)}</span>
          </li>
        ))}
      </ul>
    </Bloco>
  );
}

function ListaSimples({ titulo, itens }: { titulo: string; itens: string[] }) {
  if (!itens.length) return null;
  return (
    <Bloco titulo={titulo}>
      <ul style={{ margin: 0, paddingLeft: 18, display: "flex", flexDirection: "column", gap: 6, fontSize: 14, color: ds.text }}>
        {itens.map((t, n) => <li key={n}>{t}</li>)}
      </ul>
    </Bloco>
  );
}

/** "Ver análise": eixos, o que mudou, o que reconhecer e cobrar, e o que falta registrar. */
export function AnaliseDoAgente({ retrato: r }: { retrato: CsRetrato }) {
  const [aberta, setAberta] = useState(false);
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
      <Button onClick={() => setAberta((v) => !v)} aria-expanded={aberta} style={{ alignSelf: "flex-start" }}>{aberta ? "Ocultar análise" : "Ver análise"}</Button>
      {aberta && (
        <>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(210px, 1fr))", gap: 16 }}>
            {EIXOS.map(([chave, nome]) => {
              const e = r.eixos[chave];
              return (
                <div key={chave} style={{ display: "flex", flexDirection: "column", gap: 6, alignItems: "flex-start" }}>
                  <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
                    <span style={{ fontSize: 14, fontWeight: 600, color: ds.white }}>{nome}</span>
                    <Chip tone={TOM_EIXO[e.estado]} dot>{ROTULO_EIXO[e.estado]}</Chip>
                  </div>
                  {e.motivo && <span style={{ fontSize: 13, color: ds.text2 }}>{e.motivo}</span>}
                  {e.fontes.length > 0 && <span style={fonteMono}>{e.fontes.map(nomeDaFonte).join(" | ")}</span>}
                </div>
              );
            })}
          </div>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(300px, 1fr))", gap: 24 }}>
            <ListaSimples titulo="Pontos de atenção para a próxima reunião" itens={r.pontos_de_atencao} />
            <ListaComFonte titulo="O que mudou" itens={r.o_que_mudou} />
            <ListaComFonte titulo="O que reconhecer no squad" itens={r.reconhecer} />
            <ListaComFonte titulo="O que precisa melhorar" itens={r.melhorar} />
            <ListaSimples titulo="Informações que se contradizem" itens={r.divergencias} />
            <ListaSimples titulo="O que falta registrar" itens={r.lacunas} />
          </div>
        </>
      )}
    </div>
  );
}

function Pergunta({ p, onRespondida }: { p: CsPergunta; onRespondida: (id: string) => void }) {
  const somenteLeitura = useSomenteLeitura();
  const [observacao, setObservacao] = useState("");
  const [comentando, setComentando] = useState(false);
  const [enviando, setEnviando] = useState(false);
  const [erro, setErro] = useState<string | null>(null);

  async function responder(resposta: "confirmada" | "descartada") {
    setEnviando(true);
    setErro(null);
    try {
      await csAgente.responder(p.id, resposta, observacao.trim());
      onRespondida(p.id);
    } catch (e) {
      setErro((e as Error).message);
      setEnviando(false);
    }
  }

  return (
    <li style={{ display: "flex", flexDirection: "column", gap: 8, padding: "12px 0", borderTop: `1px solid ${ds.border}` }}>
      <span style={{ fontWeight: 600, color: ds.white }}>{p.pergunta}</span>
      {p.evidencia && <span style={muted}>{p.evidencia}</span>}
      {!somenteLeitura && (
        <>
          {comentando && (
            <Textarea aria-label="Observação" placeholder="Observação (opcional)" maxLength={1000} rows={2} value={observacao} onChange={(e) => setObservacao(e.target.value)} />
          )}
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            <Button size="sm" variant="primary" disabled={enviando} onClick={() => responder("confirmada")}>Confirmar</Button>
            <Button size="sm" disabled={enviando} onClick={() => responder("descartada")}>Descartar</Button>
            {!comentando && <Button size="sm" variant="ghost" onClick={() => setComentando(true)}>Comentar</Button>}
          </div>
        </>
      )}
      {erro && <Alerta>{erro}</Alerta>}
    </li>
  );
}

export function PerguntasDoAgente({ agente }: { agente: Agente }) {
  const perguntas = agente.dados?.perguntas ?? [];
  const respondida = (id: string) => {
    agente.mudar((a) => ({ ...a, perguntas: a.perguntas.filter((p) => p.id !== id) }));
    void agente.carregar(); // a resposta pode mudar a definição de sucesso ou o tipo de um documento
  };
  return (
    <ul style={{ listStyle: "none", margin: 0, padding: 0 }}>
      {perguntas.map((p) => <Pergunta key={p.id} p={p} onRespondida={respondida} />)}
    </ul>
  );
}

function origemDoCampo(c: CsCampo): string {
  if (c.origem === "cs") return "editado por você";
  const fonte = c.fonte_tipo === "cs_documento" ? "transcrição" : "registro";
  return `preenchido pelo agente${c.fonte_data ? ` · ${fonte} de ${dataBr(c.fonte_data)?.slice(0, 5)}` : ""}`;
}

/** Espaço fixo da definição de sucesso: não faz parte dos retratos e a edição do CS vale para sempre. */
export function DefinicaoDeSucesso({ projectId, agente, vazio }: { projectId: string; agente: Agente; vazio: ReactNode }) {
  const somenteLeitura = useSomenteLeitura();
  const [texto, setTexto] = useState<string | null>(null);
  const [salvando, setSalvando] = useState(false);
  const [erro, setErro] = useState<string | null>(null);
  const campos = agente.dados?.campos;
  if (!campos) return <>{vazio}</>;
  const c = campos.definicao_sucesso;

  async function gravar(acao: () => ReturnType<typeof csAgente.campos>) {
    setSalvando(true);
    setErro(null);
    try {
      const novos = await acao();
      agente.mudar((a) => ({ ...a, campos: novos }));
      setTexto(null);
    } catch (e) {
      setErro((e as Error).message);
    } finally {
      setSalvando(false);
    }
  }

  const complementos = ([["Como medir", campos.como_medir], ["Reuniões combinadas", campos.cadencia_reunioes]] as const).filter(([, x]) => x?.valor);
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
      {texto !== null ? (
        <>
          <label htmlFor={`sucesso-${projectId}`} style={{ fontWeight: 600, color: ds.white }}>Definição de sucesso</label>
          <Textarea id={`sucesso-${projectId}`} autoFocus rows={4} maxLength={2000} value={texto} onChange={(e) => setTexto(e.target.value)} />
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            <Button size="sm" variant="primary" disabled={salvando} onClick={() => gravar(() => csAgente.editarCampos(projectId, { definicao_sucesso: texto }))}>{salvando ? "Salvando…" : "Salvar"}</Button>
            <Button size="sm" disabled={salvando} onClick={() => { setTexto(null); setErro(null); }}>Cancelar</Button>
          </div>
        </>
      ) : (
        <>
          {c?.valor ? (
            <>
              <div style={{ display: "flex", justifyContent: "space-between", gap: 12, flexWrap: "wrap" }}>
                <span style={{ fontWeight: 600, color: ds.white }}>Definição de sucesso</span>
                <span style={fonteMono}>{origemDoCampo(c)}</span>
              </div>
              <p style={{ color: ds.text2, whiteSpace: "pre-wrap" }}>{c.valor}</p>
            </>
          ) : vazio}
          {!somenteLeitura && (
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              <Button size="sm" onClick={() => setTexto(c?.valor ?? "")}>{c?.valor ? "Editar" : "Escrever"}</Button>
              {c?.origem === "cs" && (
                <Button size="sm" variant="ghost" disabled={salvando} onClick={() => gravar(() => csAgente.devolverCampo(projectId, "definicao_sucesso"))}>Deixar o agente preencher</Button>
              )}
            </div>
          )}
        </>
      )}
      {complementos.map(([nome, x]) => (
        <span key={nome} style={{ fontSize: 13, color: ds.text2 }}><b style={{ color: ds.white }}>{nome}:</b> {x!.valor}</span>
      ))}
      {erro && <Alerta>{erro}</Alerta>}
    </div>
  );
}

const POR_PAGINA = 100;

/** Os retratos guardados, do mais novo para o mais antigo, e o documento com a cronologia inteira. */
export function Cronologia({ projectId, nome, versao, vazio }: { projectId: string; nome: string; versao: string | null; vazio: ReactNode }) {
  const [itens, setItens] = useState<CsItemCronologia[] | null>(null);
  const [aberto, setAberto] = useState(false);
  const [erro, setErro] = useState<string | null>(null);

  // Um retrato novo muda a versão, e a lista é buscada de novo.
  useEffect(() => {
    let ativo = true;
    (async () => {
      const todos: CsItemCronologia[] = [];
      for (let mais = true; mais && ativo;) {
        const pagina = await csAgente.cronologia(projectId, todos.length, POR_PAGINA);
        todos.push(...pagina.itens);
        mais = pagina.tem_mais && pagina.itens.length > 0;
      }
      if (ativo) { setItens(todos); setErro(null); }
    })().catch((e: Error) => { if (ativo) setErro(e.message); });
    return () => { ativo = false; };
  }, [projectId, versao]);

  const retratos = (itens ?? []).flatMap((i) => (i.tipo === "retrato" ? [i.retrato] : []));
  if (erro) return <Alerta>{erro}</Alerta>;
  if (itens === null) return <span style={muted}>Carregando a cronologia…</span>;
  if (itens.length === 0) return <>{vazio}</>;
  return (
    <>
      <ul style={{ listStyle: "none", margin: 0, padding: 0 }}>
        {retratos.slice(0, 10).map((r) => (
          <li key={r.id} style={{ display: "flex", flexDirection: "column", gap: 4, padding: "12px 0", borderTop: `1px solid ${ds.border}` }}>
            <span style={fonteMono}>{momentoBr(r.gerado_em)} · {r.fase} · {nomeGatilho(r.gatilho)}</span>
            <span style={{ fontSize: 14, color: ds.text, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{r.situacao_atual}</span>
          </li>
        ))}
      </ul>
      <div style={{ display: "flex", flexWrap: "wrap", gap: 12, alignItems: "center" }}>
        <Button onClick={() => setAberto(true)}>Abrir documento</Button>
        <span style={muted}>{retratos.length} {retratos.length === 1 ? "retrato guardado" : "retratos guardados"}</span>
      </div>
      {aberto && (
        <Modal title="Cronologia do projeto" width={960} onClose={() => setAberto(false)}>
          <DocSheet content={cronologiaMd(nome, itens)} />
        </Modal>
      )}
    </>
  );
}
