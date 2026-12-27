"use client";

import dynamic from "next/dynamic";
import { Fragment, useEffect, useMemo, useRef, useState } from "react";
import { useAuth } from "../components/AuthGuard";
import { Button, Card, Chip, ErrorNotice, Input, PageHeader, SegmentedControl, Textarea } from "../components/ds";
import MoverCard from "../components/MoverCard";
import { ds } from "../lib/ds";
import {
  createBacklogItem, deleteBacklogItem, listBacklog, reordenarBacklog, updateBacklogItem,
  type BacklogItem, type BacklogStatus,
} from "../lib/api";
import { CHECKLIST_VAZIO, ChecklistDoCard, ChecklistEditor, mesmoChecklist, passosDoRascunho } from "./Checklist";

const Agenda = dynamic(() => import("../components/agenda/Agenda"), {
  loading: () => <p role="status" style={{ margin: 0, color: ds.muted }}>Carregando...</p>,
});

type Aba = "quadro" | "agenda";
const ABAS: { value: Aba; label: string }[] = [{ value: "quadro", label: "Quadro" }, { value: "agenda", label: "Agenda" }];

// Mesmas colunas e cores do Kanban das tasks, sem "Pendente de aprovação" (aqui não há aprovação).
const COLUNAS: { id: BacklogStatus; label: string; color: string }[] = [
  { id: "planejado", label: "Planejado", color: "var(--ds-muted)" },
  { id: "andamento", label: "Em andamento", color: "var(--ds-amber)" },
  { id: "concluido", label: "Concluído", color: "var(--ds-green)" },
];

function LinhaDeEncaixe({ cor }: { cor: string }) {
  return <div aria-hidden="true" style={{ height: 3, borderRadius: 2, background: cor, margin: "-4px 0" }} />;
}

export default function BacklogPage() {
  const auth = useAuth();
  const logado = !!auth;
  const [itens, setItens] = useState<BacklogItem[] | null>(null);
  const [erro, setErro] = useState("");
  const [titulo, setTitulo] = useState("");
  const [notas, setNotas] = useState("");
  const [checklist, setChecklist] = useState(CHECKLIST_VAZIO);
  const [salvando, setSalvando] = useState(false);
  const [arrastando, setArrastando] = useState<string | null>(null);
  // Onde o card arrastado cairia: coluna e posição (a linha colorida marca o ponto).
  const [alvo, setAlvo] = useState<{ col: BacklogStatus; indice: number } | null>(null);
  const [aberto, setAberto] = useState<string | null>(null);
  const [rascunho, setRascunho] = useState({ titulo: "", notas: "", checklist: CHECKLIST_VAZIO });
  // Cada marcação grava a lista inteira: as gravações vão uma de cada vez, na ordem dos cliques.
  const filaChecklist = useRef<Promise<void>>(Promise.resolve());
  const ultimaMarcacao = useRef(0);

  // A aba fica no endereço: recarregar ou voltar do Google cai no mesmo lugar.
  const [aba, setAba] = useState<Aba>("quadro");
  useEffect(() => { if (new URLSearchParams(window.location.search).get("aba") === "agenda") setAba("agenda"); }, []);
  const trocarAba = (nova: Aba) => {
    setAba(nova);
    window.history.replaceState(null, "", nova === "agenda" ? "/backlog?aba=agenda" : "/backlog");
  };

  useEffect(() => {
    if (!logado) return;
    listBacklog().then(setItens).catch((e: Error) => setErro(e.message));
  }, [logado]);

  const porColuna = useMemo(() => {
    const mapa: Record<BacklogStatus, BacklogItem[]> = { planejado: [], andamento: [], concluido: [] };
    // Backend ainda sem checklist (deploy no meio do caminho): trata como lista vazia.
    for (const i of itens ?? []) mapa[i.status].push({ ...i, checklist: i.checklist ?? [] });
    for (const col of COLUNAS) {
      mapa[col.id].sort((x, y) =>
        (x.ordem ?? 0) - (y.ordem ?? 0) || (col.id === "concluido"
          ? (y.concluido_em ?? "").localeCompare(x.concluido_em ?? "")
          : y.criado_em.localeCompare(x.criado_em)));
    }
    return mapa;
  }, [itens]);

  function trocar(novo: BacklogItem) {
    setItens((atual) => (atual ?? []).map((i) => (i.id === novo.id ? novo : i)));
  }

  async function executar(acao: () => Promise<void>) {
    setErro("");
    try { await acao(); } catch (e) { setErro(e instanceof Error ? e.message : "Algo deu errado"); }
  }

  async function adicionar(e: React.FormEvent) {
    e.preventDefault();
    if (!titulo.trim()) return;
    setSalvando(true);
    await executar(async () => {
      const passos = passosDoRascunho(checklist);
      const novo = await createBacklogItem({
        titulo: titulo.trim(), notas: notas.trim() || undefined, prioridade: "media", ...(passos.length ? { checklist: passos } : {}),
      });
      setItens((atual) => [novo, ...(atual ?? [])]);
      setTitulo(""); setNotas(""); setChecklist(CHECKLIST_VAZIO);
    });
    setSalvando(false);
  }

  /** Põe o card na posição do ponto marcado: já na tela, e desfaz se o servidor recusar. */
  function soltar() {
    const destino = alvo;
    const item = (itens ?? []).find((i) => i.id === arrastando);
    setArrastando(null); setAlvo(null);
    if (item && destino) moverPara(item, destino);
  }

  /** `indice` é contado com o próprio card ainda na lista. */
  function moverPara(item: BacklogItem, destino: { col: BacklogStatus; indice: number }) {
    const coluna = porColuna[destino.col];
    const demais = coluna.filter((i) => i.id !== item.id);
    // O ponto foi medido com o próprio card ainda na lista: ajusta se ele estava antes dele.
    const antes = coluna.findIndex((i) => i.id === item.id);
    const posicao = Math.min(demais.length, antes !== -1 && antes < destino.indice ? destino.indice - 1 : destino.indice);
    const ids = [...demais.slice(0, posicao).map((i) => i.id), item.id, ...demais.slice(posicao).map((i) => i.id)];
    if (item.status === destino.col && ids.every((id, n) => id === coluna[n]?.id)) return;

    const snapshot = itens;
    const ordemNova = new Map(ids.map((id, n) => [id, n]));
    setItens((atual) => (atual ?? []).map((i) => ordemNova.has(i.id)
      ? { ...i, ordem: ordemNova.get(i.id), status: destino.col, feito: destino.col === "concluido" }
      : i));
    void executar(async () => {
      try {
        const salvos = await reordenarBacklog(destino.col, ids);
        setItens((atual) => (atual ?? []).map((i) => salvos.find((x) => x.id === i.id) ?? i));
      } catch (e) { setItens(snapshot); throw e; }
    });
  }

  const apagar = (i: BacklogItem) => {
    if (!confirm(`Apagar "${i.titulo}"?`)) return Promise.resolve();
    return executar(async () => {
      await deleteBacklogItem(i.id);
      setItens((atual) => (atual ?? []).filter((x) => x.id !== i.id));
      setAberto(null);
    });
  };

  /** Marca ou desmarca um passo no card: já na tela, e volta ao que está salvo se o servidor recusar. */
  function marcarPasso(i: BacklogItem, passo: number) {
    const novos = i.checklist.map((p, n) => (n === passo ? { ...p, done: !p.done } : p));
    const vez = ++ultimaMarcacao.current;
    trocar({ ...i, checklist: novos });
    filaChecklist.current = filaChecklist.current.then(() => executar(async () => {
      try {
        const salvo = await updateBacklogItem(i.id, { checklist: novos });
        // Com outra marcação na fila, a tela já está à frente desta resposta.
        if (vez === ultimaMarcacao.current) trocar(salvo);
      } catch (e) { setItens(await listBacklog()); throw e; }
    }));
  }

  function abrir(i: BacklogItem) {
    setAberto(i.id);
    setRascunho({ titulo: i.titulo, notas: i.notas ?? "", checklist: { passos: i.checklist, novo: "" } });
  }

  async function salvarEdicao(i: BacklogItem) {
    const novoTitulo = rascunho.titulo.trim();
    if (!novoTitulo) return;
    const passos = passosDoRascunho(rascunho.checklist);
    const checklistMudou = !mesmoChecklist(passos, i.checklist);
    if (novoTitulo === i.titulo && rascunho.notas.trim() === (i.notas ?? "") && !checklistMudou) { setAberto(null); return; }
    await executar(async () => {
      await filaChecklist.current;
      trocar(await updateBacklogItem(i.id, { titulo: novoTitulo, notas: rascunho.notas, ...(checklistMudou ? { checklist: passos } : {}) }));
      setAberto(null);
    });
  }


  return (
    <>
      <PageHeader eyebrow="Trabalho" title="Meu backlog" subtitle="Suas coisas a fazer. Só você vê esta página." />

      <SegmentedControl label="Visão" options={ABAS} value={aba} onChange={trocarAba} />
      {aba === "agenda" && logado && <Agenda voltar="/backlog?aba=agenda" />}

      {erro && <ErrorNotice>{erro}</ErrorNotice>}

      {aba === "quadro" && <Card>
        <form onSubmit={adicionar} style={{ padding: "18px 20px", display: "flex", flexDirection: "column", gap: 12 }}>
          <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
            <Input aria-label="Novo item" placeholder="O que precisa ser feito?" value={titulo} maxLength={200} onChange={(e) => setTitulo(e.target.value)} style={{ flex: "1 1 320px", width: "auto" }} />
            <Button type="submit" variant="primary" disabled={salvando || !titulo.trim()}>Adicionar</Button>
          </div>
          <Textarea aria-label="Notas" placeholder="Notas (opcional)" rows={2} value={notas} maxLength={5000} onChange={(e) => setNotas(e.target.value)} />
          <ChecklistEditor rascunho={checklist} onChange={setChecklist} />
        </form>
      </Card>}

      {aba === "quadro" && !itens && !erro && <p role="status" style={{ margin: 0, color: ds.muted }}>Carregando...</p>}

      {aba === "quadro" && itens && (
        <div className="ds-backlog-grid" style={{ display: "grid", gridTemplateColumns: "repeat(3, minmax(0, 1fr))", gap: 14, alignItems: "start" }}>
          {COLUNAS.map((col) => {
            const doStatus = porColuna[col.id];
            return (
              <div
                key={col.id}
                onDragOver={(e) => { e.preventDefault(); if (arrastando && alvo?.col !== col.id) setAlvo({ col: col.id, indice: doStatus.length }); }}
                onDragLeave={(e) => { if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setAlvo(null); }}
                onDrop={(e) => { e.preventDefault(); soltar(); }}
                style={{
                  display: "flex", flexDirection: "column", gap: 10, minWidth: 0, minHeight: 140, padding: 16, borderRadius: 14,
                  background: "rgb(var(--ds-accent-rgb) / 0.04)", transition: "border-color 0.15s",
                  border: `1px solid ${alvo?.col === col.id && arrastando ? col.color : "rgb(var(--ds-accent-rgb) / 0.16)"}`,
                }}
              >
                <div style={{ display: "flex", alignItems: "center", gap: 10, padding: "0 2px 6px" }}>
                  <span aria-hidden="true" style={{ width: 7, height: 7, borderRadius: "50%", background: col.color, flexShrink: 0 }} />
                  <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 11, letterSpacing: "0.14em", textTransform: "uppercase", color: col.color, fontWeight: 600 }}>{col.label}</span>
                  <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 11, padding: "1px 8px", borderRadius: 999, background: "rgb(var(--ds-fg-rgb) / 0.06)", color: "var(--ds-text-2)" }}>{doStatus.length}</span>
                </div>

                {doStatus.length === 0 && (
                  <div style={{ padding: "28px 12px", border: "1px dashed rgb(var(--ds-fg-rgb) / 0.14)", borderRadius: 12, textAlign: "center", fontSize: 13, color: "var(--ds-dim)" }}>
                    {arrastando ? "Solte aqui" : "Nada por aqui"}
                  </div>
                )}

                {doStatus.map((i, n) => {
                  // No celular: entra no topo da coluna escolhida; as setas trocam com o vizinho.
                  const mover = (
                    <MoverCard titulo={i.titulo} coluna={col.id} colunas={COLUNAS}
                      onMover={(destino) => moverPara(i, { col: destino, indice: 0 })}
                      onSubir={n > 0 ? () => moverPara(i, { col: col.id, indice: n - 1 }) : undefined}
                      onDescer={n < doStatus.length - 1 ? () => moverPara(i, { col: col.id, indice: n + 2 }) : undefined} />
                  );
                  const feitos = i.checklist.filter((p) => p.done).length;
                  return (
                  <Fragment key={i.id}>
                  {arrastando && alvo?.col === col.id && alvo.indice === n && <LinhaDeEncaixe cor={col.color} />}
                  <article
                    draggable={aberto !== i.id}
                    onDragStart={() => setArrastando(i.id)}
                    onDragEnd={() => { setArrastando(null); setAlvo(null); }}
                    onDragOver={(e) => {
                      if (!arrastando) return;
                      e.preventDefault(); e.stopPropagation();
                      const r = e.currentTarget.getBoundingClientRect();
                      const indice = doStatus.indexOf(i) + (e.clientY > r.top + r.height / 2 ? 1 : 0);
                      if (alvo?.col !== col.id || alvo.indice !== indice) setAlvo({ col: col.id, indice });
                    }}
                    className="ds-task-card"
                    style={{
                      display: "flex", flexDirection: "column", gap: 10, padding: 16, borderRadius: 12, textAlign: "left", width: "100%",
                      background: "var(--ds-inner)", border: "1px solid var(--ds-inner-border)", fontFamily: "inherit",
                      opacity: arrastando === i.id ? 0.4 : 1, cursor: aberto === i.id ? "default" : "grab",
                    }}
                  >
                    {aberto === i.id ? (
                      <>
                        <Input autoFocus aria-label="Título" value={rascunho.titulo} maxLength={200} onChange={(e) => setRascunho({ ...rascunho, titulo: e.target.value })} />
                        <Textarea aria-label="Notas" rows={3} placeholder="Notas (opcional)" value={rascunho.notas} maxLength={5000} onChange={(e) => setRascunho({ ...rascunho, notas: e.target.value })} />
                        <ChecklistEditor rascunho={rascunho.checklist} onChange={(c) => setRascunho({ ...rascunho, checklist: c })} />
                        <div style={{ display: "flex", gap: 8, justifyContent: "space-between", flexWrap: "wrap" }}>
                          <Button type="button" variant="secondary" onClick={() => void apagar(i)} style={{ color: ds.red }}>Apagar</Button>
                          <span style={{ display: "flex", gap: 8 }}>
                            <Button type="button" variant="secondary" onClick={() => setAberto(null)}>Cancelar</Button>
                            <Button type="button" variant="primary" disabled={!rascunho.titulo.trim()} onClick={() => void salvarEdicao(i)}>Salvar</Button>
                          </span>
                        </div>
                      </>
                    ) : (
                      <>
                        <button
                          type="button" onClick={() => abrir(i)} title="Clique para editar"
                          style={{ background: "none", border: "none", padding: 0, textAlign: "left", cursor: "pointer", fontFamily: "inherit", fontSize: 14, fontWeight: 600, lineHeight: 1.35, color: i.status === "concluido" ? ds.muted : ds.white, textDecoration: i.status === "concluido" ? "line-through" : "none", overflowWrap: "anywhere" }}
                        >
                          {i.titulo}
                        </button>
                        {i.notas && <span style={{ fontSize: 13, lineHeight: 1.5, color: ds.muted, whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>{i.notas}</span>}
                        {i.checklist.length > 0 && i.status !== "concluido" && <ChecklistDoCard passos={i.checklist} onMarcar={(n) => marcarPasso(i, n)} />}
                        {(i.checklist.length > 0 || i.status === "concluido") && (
                          <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                            {i.status === "concluido" && <Chip tone="green">Feito</Chip>}
                            {i.checklist.length > 0 && <Chip tone={feitos === i.checklist.length ? "green" : "neutral"}>{feitos}/{i.checklist.length} ✓</Chip>}
                          </div>
                        )}
                        {mover}
                      </>
                    )}
                  </article>
                  </Fragment>
                  );
                })}
                {arrastando && alvo?.col === col.id && alvo.indice >= doStatus.length && doStatus.length > 0 && <LinhaDeEncaixe cor={col.color} />}
              </div>
            );
          })}
        </div>
      )}
    </>
  );
}
