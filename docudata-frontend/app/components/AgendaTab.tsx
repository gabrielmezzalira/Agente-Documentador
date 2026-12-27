"use client";
// Aba Agenda (Tech e PTA): espelho do Google Calendar da equipe, com os compromissos do projeto.
// Em Produto a agenda é outra (produto/Agenda.tsx), montada pelas semanas do contrato.
import { useCallback, useEffect, useRef, useState } from "react";
import { agendaApi, getAgenda, type AgendaEquipe, type AgendaEvento, type AgendaPeriodo } from "../lib/api";
import { ds } from "../lib/ds";
import Calendario from "./agenda/Calendario";
import { CompromissoDetalhe, CompromissoForm, EscolherEscopo } from "./agenda/CompromissoModal";
import ContaGoogle from "./agenda/ContaGoogle";
import { diaDe } from "./agenda/datas";
import { Button, ErrorNotice, SegmentedControl } from "./ds";

type Filtro = "geral" | "projeto" | "membros";
const FILTROS: { value: Filtro; label: string }[] = [
  { value: "geral", label: "Geral" }, { value: "projeto", label: "Projeto" }, { value: "membros", label: "Membros" },
];
const COR_PROJETO = "var(--ds-green)";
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

export default function AgendaTab({ projectId }: { projectId: string }) {
  const [dados, setDados] = useState<AgendaEquipe | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [filtro, setFiltro] = useState<Filtro>("geral");
  const [fora, setFora] = useState<Set<string>>(new Set());  // membros desmarcados
  const [aberto, setAberto] = useState<Aberto | null>(null);
  const periodo = useRef<[string, string] | null>(null);
  const pedido = useRef(0);

  const carregar = useCallback(async () => {
    if (!periodo.current) return;
    const n = ++pedido.current;
    try {
      const d = await getAgenda(projectId, ...periodo.current);
      if (n === pedido.current) { setDados(d); setErro(null); }  // vale a última semana pedida
    } catch (e) {
      if (n === pedido.current) setErro((e as Error).message);
    }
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

  /** Grava, recarrega e devolve a mensagem de erro, se houver. */
  const gravar = async (acao: () => Promise<unknown>): Promise<string | null> => {
    try { await acao(); } catch (e) { return (e as Error).message || "Não foi possível salvar"; }
    await carregar();
    return null;
  };

  const membros = dados?.membros ?? [];
  const cor = new Map(membros.map((m, i) => [m.id, corDoMembro(i)]));
  const nome = new Map(membros.map((m) => [m.id, m.nome]));
  const pode = dados?.conta.estado === "conectado";
  const eventos = (dados?.eventos ?? []).filter((e) =>
    filtro === "geral" || (filtro === "projeto" ? e.do_projeto : e.membros.some((m) => !fora.has(m))));
  const pessoasDe = (e: AgendaEvento) => e.membros
    .filter((m) => filtro !== "membros" || !fora.has(m)).map((m) => ({ nome: nome.get(m) ?? "", cor: cor.get(m) ?? ds.muted }));
  const corDe = (e: AgendaEvento) => (e.do_projeto ? COR_PROJETO : pessoasDe(e)[0]?.cor ?? ds.muted);

  const mover = async (evento: AgendaEvento, p: AgendaPeriodo, escopo: "esta" | "todas", desfazer: () => void) => {
    setAberto(null);
    const e = await gravar(() => agendaApi.editar(projectId, evento.id!, p, escopo));
    if (e) { desfazer(); setErro(e); }
  };
  const fechar = () => setAberto(null);
  const alternar = (id: string) => setFora((a) => { const s = new Set(a); if (!s.delete(id)) s.add(id); return s; });

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
      {retorno && <ErrorNotice>{retorno}</ErrorNotice>}
      {erro && <ErrorNotice>{erro}</ErrorNotice>}
      {dados && !dados.configurado && (
        <p style={{ margin: 0, fontSize: 13.5, color: ds.muted }}>O Google Calendar ainda não está ativado no servidor. Por enquanto, a agenda mostra só o que foi cadastrado em Produto.</p>
      )}
      {dados?.configurado && <ContaGoogle conta={dados.conta} onMudou={() => void carregar()} />}

      <div style={{ display: "flex", gap: 12, alignItems: "center", flexWrap: "wrap" }}>
        <SegmentedControl label="Calendários" options={FILTROS} value={filtro} onChange={setFiltro} />
        {pode && <Button variant="primary" onClick={() => setAberto({ tipo: "novo", periodo: proximaHora() })}>+ Compromisso</Button>}
      </div>

      {membros.length > 0 && (
        <div role="group" aria-label="Membros" style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
          {membros.map((m) => {
            const aviso = !m.recebe_convite ? "sem e-mail no cadastro" : dados?.configurado ? ESTADOS[m.estado] : "";
            const ativo = filtro !== "membros" || !fora.has(m.id);
            const conteudo = (
              <>
                <span aria-hidden style={{ width: 9, height: 9, borderRadius: 3, background: cor.get(m.id) }} />
                {m.nome}{m.eu ? " (você)" : ""}{aviso && <span style={{ color: ds.muted }}>· {aviso}</span>}
              </>
            );
            const estilo = {
              display: "inline-flex", alignItems: "center", gap: 6, height: 28, padding: "0 10px", borderRadius: 999, fontSize: 12.5,
              fontFamily: "inherit", border: `1px solid ${ds.border}`, background: "transparent", color: ds.text2, opacity: ativo ? 1 : 0.45,
            } as const;
            return filtro === "membros"
              ? <button key={m.id} type="button" aria-pressed={ativo} onClick={() => alternar(m.id)} style={{ ...estilo, cursor: "pointer" }}>{conteudo}</button>
              : <span key={m.id} style={estilo}>{conteudo}</span>;
          })}
          {filtro === "membros" && (
            <>
              <Button size="sm" variant="ghost" onClick={() => setFora(new Set())}>Todos</Button>
              <Button size="sm" variant="ghost" onClick={() => setFora(new Set(membros.map((m) => m.id)))}>Nenhum</Button>
            </>
          )}
        </div>
      )}

      <Calendario eventos={eventos} pode={pode} pessoasDe={pessoasDe} corDe={corDe}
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
        <CompromissoDetalhe evento={aberto.evento} nomes={aberto.evento.membros.map((m) => nome.get(m) ?? "").filter(Boolean)} onClose={fechar} />
      )}
      {(aberto?.tipo === "novo" || (aberto?.tipo === "evento" && aberto.evento.pode_editar)) && (
        <CompromissoForm evento={aberto.tipo === "evento" ? aberto.evento : undefined}
          inicial={aberto.tipo === "novo" ? aberto.periodo : { inicio: aberto.evento.inicio, fim: aberto.evento.fim, dia_inteiro: aberto.evento.dia_inteiro }}
          onCriar={(v) => gravar(() => agendaApi.criar(projectId, v))}
          onEditar={(m, escopo) => gravar(() => agendaApi.editar(projectId, (aberto as { evento: AgendaEvento }).evento.id!, m, escopo))}
          onApagar={(escopo) => gravar(() => agendaApi.apagar(projectId, (aberto as { evento: AgendaEvento }).evento.id!, escopo))}
          onTornarDoProjeto={() => gravar(() => agendaApi.tornarDoProjeto(projectId, (aberto as { evento: AgendaEvento }).evento.id!))}
          onClose={fechar} />
      )}
    </div>
  );
}
