"use client";
// Agenda que espelha o Google Calendar. Com `projectId`, é a aba Agenda de Tech e PTA; sem, é a do
// Meu backlog: a da pessoa, a dos projetos dela e a dos colegas.
// Em Produto a agenda é outra (produto/Agenda.tsx), montada pelas semanas do contrato.
import { useCallback, useEffect, useRef, useState } from "react";
import { agendaApi, getAgenda, getMinhaAgenda, type AgendaEquipe, type AgendaEvento, type AgendaPeriodo } from "../../lib/api";
import { ds } from "../../lib/ds";
import { Button, ErrorNotice, SegmentedControl } from "../ds";
import Calendario from "./Calendario";
import { CompromissoDetalhe, CompromissoForm, EscolherEscopo } from "./CompromissoModal";
import ContaGoogle from "./ContaGoogle";
import { diaDe } from "./datas";

type Filtro = "minha" | "geral" | "projetos" | "membros";
const DO_PROJETO: { value: Filtro; label: string }[] = [
  { value: "geral", label: "Geral" }, { value: "projetos", label: "Projeto" }, { value: "membros", label: "Membros" },
];
const DO_BACKLOG: { value: Filtro; label: string }[] = [
  { value: "minha", label: "Minha agenda" }, { value: "projetos", label: "Meus projetos" },
  { value: "membros", label: "Equipe" }, { value: "geral", label: "Geral" },
];
const corDoProjeto = (i: number) => (i === 0 ? "var(--ds-green)" : `hsl(${(145 + i * 137.5) % 360} 45% 42%)`);
/** Tons bem separados, iguais no tema claro e no escuro. */
const corDoMembro = (i: number) => `hsl(${(215 + i * 137.5) % 360} 62% 52%)`;
const ESTADOS = { conectado: "", sem_conexao: "não conectou", expirada: "precisa reconectar", indisponivel: "o Google não respondeu" };
const RETORNOS: Record<string, string> = {
  cancelado: "Você cancelou a conexão com o Google.",
  sem_permissao: "Para conectar, deixe marcada a permissão de ver e editar eventos na tela do Google.",
  invalido: "O pedido de conexão expirou. Tente de novo.",
  erro: "Não foi possível conectar ao Google. Tente de novo.",
};
const ATUALIZAR_MS = 60_000;

type Aberto = { tipo: "novo"; periodo: AgendaPeriodo } | { tipo: "evento"; evento: AgendaEvento }
  | { tipo: "mover"; evento: AgendaEvento; periodo: AgendaPeriodo; desfazer: () => void };

function proximaHora(): AgendaPeriodo {
  const d = new Date(), h = Math.min(d.getHours() + 1, 22), dois = (n: number) => String(n).padStart(2, "0");
  return { dia_inteiro: false, inicio: `${diaDe(d)}T${dois(h)}:00`, fim: `${diaDe(d)}T${dois(h + 1)}:00` };
}

/** Legenda de pessoas ou projetos; com `onMudar`, liga e desliga cada um. */
function Legenda({ rotulo, itens, fora, onMudar }: {
  rotulo: string; itens: { id: string; nome: string; cor: string; aviso?: string }[]; fora: Set<string>; onMudar?: (fora: Set<string>) => void;
}) {
  if (!itens.length) return null;
  const alternar = (id: string) => { const s = new Set(fora); if (!s.delete(id)) s.add(id); onMudar?.(s); };
  return (
    <div role="group" aria-label={rotulo} style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
      {itens.map((i) => {
        const ativo = !onMudar || !fora.has(i.id);
        const conteudo = (
          <>
            <span aria-hidden style={{ width: 9, height: 9, borderRadius: 3, background: i.cor }} />
            {i.nome}{i.aviso && <span style={{ color: ds.muted }}>· {i.aviso}</span>}
          </>
        );
        const estilo = {
          display: "inline-flex", alignItems: "center", gap: 6, minHeight: 28, padding: "0 10px", borderRadius: 999, fontSize: 12.5,
          fontFamily: "inherit", border: `1px solid ${ds.border}`, background: "transparent", color: ds.text2, opacity: ativo ? 1 : 0.45,
        } as const;
        return onMudar
          ? <button key={i.id} type="button" aria-pressed={ativo} onClick={() => alternar(i.id)} style={{ ...estilo, cursor: "pointer" }}>{conteudo}</button>
          : <span key={i.id} style={estilo}>{conteudo}</span>;
      })}
      {onMudar && itens.length > 1 && (
        <>
          <Button size="sm" variant="ghost" onClick={() => onMudar(new Set())}>Todos</Button>
          <Button size="sm" variant="ghost" onClick={() => onMudar(new Set(itens.map((i) => i.id)))}>Nenhum</Button>
        </>
      )}
    </div>
  );
}

export default function Agenda({ projectId, voltar }: { projectId?: string; voltar: string }) {
  const [dados, setDados] = useState<AgendaEquipe | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [filtro, setFiltro] = useState<Filtro>(projectId ? "geral" : "minha");
  // Desmarcados na legenda.
  const [foraMembros, setForaMembros] = useState<Set<string>>(new Set());
  const [foraProjetos, setForaProjetos] = useState<Set<string>>(new Set());
  const [buscandoEquipe, setBuscandoEquipe] = useState(false);
  const [aberto, setAberto] = useState<Aberto | null>(null);
  const periodo = useRef<[string, string] | null>(null);
  const pedido = useRef(0);
  // No Meu backlog, o calendário dos colegas só é lido quando um filtro precisa dele.
  const comEquipe = useRef(!!projectId);

  const carregar = useCallback(async () => {
    if (!periodo.current) return;
    const n = ++pedido.current;
    try {
      const d = await (projectId ? getAgenda(projectId, ...periodo.current) : getMinhaAgenda(...periodo.current, comEquipe.current));
      if (n === pedido.current) { setDados(d); setErro(null); }  // vale a última semana pedida
    } catch (e) {
      if (n === pedido.current) setErro((e as Error).message);
    }
    if (n === pedido.current) setBuscandoEquipe(false);
  }, [projectId]);

  // Espelho: o que muda no Google aparece aqui sem recarregar a página.
  useEffect(() => {
    const seVisivel = () => { if (document.visibilityState === "visible") void carregar(); };
    const t = setInterval(seVisivel, ATUALIZAR_MS);
    document.addEventListener("visibilitychange", seVisivel);
    return () => { clearInterval(t); document.removeEventListener("visibilitychange", seVisivel); };
  }, [carregar]);

  const [retorno, setRetorno] = useState<string | null>(null);
  useEffect(() => {
    const url = new URL(window.location.href);
    const r = url.searchParams.get("google");
    if (!r) return;
    setRetorno(RETORNOS[r] ?? null);
    url.searchParams.delete("google");
    window.history.replaceState(null, "", url);
  }, []);

  const trocarFiltro = (f: Filtro) => {
    setFiltro(f);
    if (f === "minha" || comEquipe.current) return;
    comEquipe.current = true;
    setBuscandoEquipe(true);
    void carregar();
  };

  /** Grava, recarrega e devolve a mensagem de erro, se houver. */
  const gravar = async (acao: () => Promise<unknown>): Promise<string | null> => {
    try { await acao(); } catch (e) { return (e as Error).message || "Não foi possível salvar"; }
    await carregar();
    return null;
  };

  const membros = dados?.membros ?? [];
  const projetos = dados?.projetos ?? [];
  const cor = new Map([...membros.map((m, i) => [m.id, corDoMembro(i)] as const), ...projetos.map((p, i) => [p.id, corDoProjeto(i)] as const)]);
  const nome = new Map([...membros, ...projetos].map((x) => [x.id, x.nome]));
  const eu = membros.find((m) => m.eu)?.id;
  const pode = dados?.conta.estado === "conectado";
  const visivel: Record<Filtro, (e: AgendaEvento) => boolean> = {
    geral: () => true,
    minha: (e) => !!eu && e.membros.includes(eu),
    projetos: (e) => !!e.projeto && !foraProjetos.has(e.projeto),
    membros: (e) => e.membros.some((m) => !foraMembros.has(m)),
  };
  const eventos = (dados?.eventos ?? []).filter(visivel[filtro]);
  const pessoasDe = (e: AgendaEvento) => (filtro === "minha" ? [] : e.membros)
    .filter((m) => filtro !== "membros" || !foraMembros.has(m)).map((m) => ({ nome: nome.get(m) ?? "", cor: cor.get(m) ?? ds.muted }));
  const corDe = (e: AgendaEvento) => cor.get(e.projeto ?? (filtro === "minha" ? eu : e.membros.find((m) => filtro !== "membros" || !foraMembros.has(m))) ?? "") ?? ds.muted;
  const projetoDe = (e: AgendaEvento) => (projectId || !e.projeto ? undefined : nome.get(e.projeto));

  const mover = async (evento: AgendaEvento, p: AgendaPeriodo, escopo: "esta" | "todas", desfazer: () => void) => {
    setAberto(null);
    const e = await gravar(() => agendaApi.editar(evento.id!, p, escopo));
    if (e) { desfazer(); setErro(e); }
  };
  const fechar = () => setAberto(null);

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
      {retorno && <ErrorNotice>{retorno}</ErrorNotice>}
      {erro && <ErrorNotice>{erro}</ErrorNotice>}
      {dados && !dados.configurado && (
        <p style={{ margin: 0, fontSize: 13.5, color: ds.muted }}>O Google Calendar ainda não está ativado no servidor. Por enquanto, a agenda mostra só o que foi cadastrado em Produto.</p>
      )}
      {dados?.configurado && <ContaGoogle conta={dados.conta} voltar={voltar} onMudou={() => void carregar()} />}

      <div style={{ display: "flex", gap: 12, alignItems: "center", flexWrap: "wrap" }}>
        <SegmentedControl label="Calendários" options={projectId ? DO_PROJETO : DO_BACKLOG} value={filtro} onChange={trocarFiltro} />
        {pode && <Button variant="primary" onClick={() => setAberto({ tipo: "novo", periodo: proximaHora() })}>+ Compromisso</Button>}
        {buscandoEquipe && <span role="status" style={{ fontSize: 13, color: ds.muted }}>Buscando a agenda da equipe…</span>}
      </div>

      {!projectId && filtro !== "membros" && (
        <Legenda rotulo="Projetos" fora={foraProjetos} onMudar={filtro === "projetos" ? setForaProjetos : undefined}
          itens={projetos.map((p) => ({ id: p.id, nome: p.nome, cor: cor.get(p.id)! }))} />
      )}
      {!projectId && filtro === "projetos" && dados && !projetos.length && (
        <p style={{ margin: 0, fontSize: 13.5, color: ds.muted }}>Você ainda não está em nenhum projeto em andamento.</p>
      )}
      {filtro !== "minha" && (projectId || filtro !== "projetos") && (
        <Legenda rotulo="Membros" fora={foraMembros} onMudar={filtro === "membros" ? setForaMembros : undefined}
          itens={membros.map((m) => ({
            id: m.id, nome: `${m.nome}${m.eu ? " (você)" : ""}`, cor: cor.get(m.id)!,
            aviso: !m.recebe_convite ? "sem e-mail no cadastro" : dados?.configurado ? ESTADOS[m.estado] : "",
          }))} />
      )}

      <Calendario eventos={eventos} pode={pode} pessoasDe={pessoasDe} projetoDe={projetoDe} corDe={corDe}
        onPeriodo={(de, ate) => { periodo.current = [de, ate]; void carregar(); }}
        onNovo={(p) => setAberto({ tipo: "novo", periodo: p })}
        onAbrir={(evento) => setAberto({ tipo: "evento", evento })}
        onMover={(evento, p, desfazer) => (evento.recorrente
          ? setAberto({ tipo: "mover", evento, periodo: p, desfazer }) : void mover(evento, p, "esta", desfazer))} />

      {aberto?.tipo === "mover" && (
        <EscolherEscopo titulo="Remarcar compromisso" onClose={() => { aberto.desfazer(); fechar(); }}
          onEscolher={(escopo) => void mover(aberto.evento, aberto.periodo, escopo, aberto.desfazer)} />
      )}
      {aberto?.tipo === "evento" && !aberto.evento.pode_editar && (
        <CompromissoDetalhe evento={aberto.evento} nomes={aberto.evento.membros.map((m) => nome.get(m) ?? "").filter(Boolean)} projeto={projetoDe(aberto.evento)} onClose={fechar} />
      )}
      {(aberto?.tipo === "novo" || (aberto?.tipo === "evento" && aberto.evento.pode_editar)) && (
        <CompromissoForm projetos={projetos} projetoFixo={projectId} evento={aberto.tipo === "evento" ? aberto.evento : undefined}
          inicial={aberto.tipo === "novo" ? aberto.periodo : { inicio: aberto.evento.inicio, fim: aberto.evento.fim, dia_inteiro: aberto.evento.dia_inteiro }}
          onCriar={(projeto, v) => gravar(() => agendaApi.criar(projeto, v))}
          onEditar={(m, escopo) => gravar(() => agendaApi.editar((aberto as { evento: AgendaEvento }).evento.id!, m, escopo))}
          onApagar={(escopo) => gravar(() => agendaApi.apagar((aberto as { evento: AgendaEvento }).evento.id!, escopo))}
          onTornarDoProjeto={(projeto) => gravar(() => agendaApi.tornarDoProjeto(projeto, (aberto as { evento: AgendaEvento }).evento.id!))}
          onClose={fechar} />
      )}
    </div>
  );
}
