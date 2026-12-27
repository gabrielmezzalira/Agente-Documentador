"use client";
// Criar, ver, editar e apagar um compromisso. Só quem criou edita; os outros veem os detalhes.
import { useId, useState, type ReactNode } from "react";
import type { AgendaEscopo, AgendaEvento, AgendaMudanca, AgendaNovo, AgendaPeriodo } from "../../lib/api";
import { ds } from "../../lib/ds";
import { Button, ErrorNotice, Field, Input, Modal, Select, Textarea } from "../ds";
import { periodo, somarMinutos } from "./datas";

const REPETICOES = [
  ["", "Não se repete"], ["diaria", "Todos os dias"], ["dias_uteis", "Dias úteis (segunda a sexta)"],
  ["semanal", "Toda semana"], ["quinzenal", "A cada duas semanas"], ["mensal", "Todo mês"],
] as const;

const RESPOSTAS = { accepted: "vai", declined: "não vai", tentative: "talvez", needsAction: "sem resposta" };

function Marcar({ marcado, onMudar, children }: { marcado: boolean; onMudar: (v: boolean) => void; children: ReactNode }) {
  return (
    <label style={{ display: "flex", gap: 8, alignItems: "center", fontSize: 14, color: ds.text, cursor: "pointer" }}>
      <input type="checkbox" checked={marcado} onChange={(e) => onMudar(e.target.checked)} /> {children}
    </label>
  );
}

/** Em compromisso que se repete, pergunta se a mudança vale só para este ou para a série. */
export function EscolherEscopo({ titulo, onEscolher, onClose }: {
  titulo: string; onEscolher: (e: AgendaEscopo) => void; onClose: () => void;
}) {
  return (
    <Modal title={titulo} onClose={onClose} width={420}>
      <p style={{ margin: "0 0 16px", fontSize: 14, color: ds.text2 }}>Este compromisso se repete.</p>
      <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
        <Button variant="primary" onClick={() => onEscolher("esta")}>Só este</Button>
        <Button onClick={() => onEscolher("todas")}>Todos da série</Button>
        <Button variant="ghost" onClick={onClose}>Cancelar</Button>
      </div>
    </Modal>
  );
}

type Rascunho = AgendaPeriodo & {
  titulo: string; descricao: string; meet: boolean; do_projeto: boolean; repeticao: string; repetir_ate: string;
};

/** Sem `evento`, cria. As ações devolvem a mensagem de erro, ou null se deu certo. */
export function CompromissoForm({ evento, inicial, onCriar, onEditar, onApagar, onTornarDoProjeto, onClose }: {
  evento?: AgendaEvento;
  inicial: AgendaPeriodo;
  onCriar: (v: AgendaNovo) => Promise<string | null>;
  onEditar: (m: AgendaMudanca, escopo: AgendaEscopo) => Promise<string | null>;
  onApagar: (escopo: AgendaEscopo) => Promise<string | null>;
  onTornarDoProjeto: () => Promise<string | null>;
  onClose: () => void;
}) {
  const id = useId();
  const [antes] = useState<Rascunho>({
    ...inicial, titulo: evento?.titulo ?? "", descricao: evento?.descricao ?? "", meet: !!evento?.meet,
    do_projeto: evento?.do_projeto ?? true, repeticao: "", repetir_ate: "",
  });
  const [v, setV] = useState(antes);
  const [erro, setErro] = useState<string | null>(null);
  const [enviando, setEnviando] = useState(false);
  const [perguntar, setPerguntar] = useState<"salvar" | "apagar" | null>(null);
  const [confirmarApagar, setConfirmarApagar] = useState(false);
  const mudar = (m: Partial<Rascunho>) => setV((a) => ({ ...a, ...m }));

  /** Mexer no início leva o fim junto, mantendo a duração. */
  const mudarInicio = (inicio: string) => {
    if (!inicio) return;
    const minutos = Math.max(0, (new Date(v.fim).getTime() - new Date(v.inicio).getTime()) / 60000);
    mudar({ inicio, fim: somarMinutos(inicio, minutos) });
  };
  const mudarDiaInteiro = (dia_inteiro: boolean) => {
    if (dia_inteiro) return mudar({ dia_inteiro, inicio: `${v.inicio.slice(0, 10)}T00:00`, fim: `${v.fim.slice(0, 10)}T00:00` });
    const inicio = `${v.inicio.slice(0, 10)}T09:00`;
    mudar({ dia_inteiro, inicio, fim: somarMinutos(inicio, 60) });
  };

  const fazer = async (acao: () => Promise<string | null>) => {
    setPerguntar(null); setErro(null); setEnviando(true);
    const e = await acao();
    setEnviando(false);
    if (e) setErro(e); else onClose();
  };

  const mudancas = (): AgendaMudanca => ({
    ...(v.titulo.trim() !== antes.titulo && { titulo: v.titulo.trim() }),
    ...(v.descricao !== antes.descricao && { descricao: v.descricao.trim() }),
    ...(v.meet !== antes.meet && { meet: v.meet }),
    ...((v.inicio !== antes.inicio || v.fim !== antes.fim || v.dia_inteiro !== antes.dia_inteiro)
      && { inicio: v.inicio, fim: v.fim, dia_inteiro: v.dia_inteiro }),
  });
  const salvar = () => {
    if (!evento) {
      return void fazer(() => onCriar({
        titulo: v.titulo.trim(), inicio: v.inicio, fim: v.fim, dia_inteiro: v.dia_inteiro, descricao: v.descricao.trim() || null,
        meet: v.meet, do_projeto: v.do_projeto, repeticao: v.repeticao || null, repetir_ate: (v.repeticao && v.repetir_ate) || null,
      }));
    }
    if (!Object.keys(mudancas()).length) return onClose();
    if (evento.recorrente) return setPerguntar("salvar");
    void fazer(() => onEditar(mudancas(), "esta"));
  };
  const invalido = !v.titulo.trim() || (v.dia_inteiro ? v.fim < v.inicio : v.fim <= v.inicio);

  if (perguntar) {
    return (
      <EscolherEscopo titulo={perguntar === "salvar" ? "Salvar alterações" : "Apagar compromisso"} onClose={() => setPerguntar(null)}
        onEscolher={(e) => void fazer(() => (perguntar === "salvar" ? onEditar(mudancas(), e) : onApagar(e)))} />
    );
  }

  const tipo = v.dia_inteiro ? "date" : "datetime-local";
  const corte = v.dia_inteiro ? 10 : 16;
  const completar = (s: string) => (v.dia_inteiro ? `${s}T00:00` : s);
  return (
    <Modal title={evento ? "Editar compromisso" : "Novo compromisso"} onClose={onClose} width={560}
      footer={
        <>
          {evento && (confirmarApagar && !evento.recorrente
            ? <Button variant="danger" disabled={enviando} style={{ marginRight: "auto" }} onClick={() => void fazer(() => onApagar("esta"))}>Confirmar: apagar</Button>
            : <Button variant="danger" disabled={enviando} style={{ marginRight: "auto" }}
                onClick={() => (evento.recorrente ? setPerguntar("apagar") : setConfirmarApagar(true))}>Apagar</Button>)}
          <Button onClick={onClose}>Cancelar</Button>
          <Button variant="primary" type="submit" form={`${id}-form`} disabled={enviando || invalido}>{enviando ? "Salvando…" : "Salvar"}</Button>
        </>
      }>
      <form id={`${id}-form`} onSubmit={(e) => { e.preventDefault(); if (!invalido && !enviando) salvar(); }}
        style={{ display: "flex", flexDirection: "column", gap: 16 }}>
        {erro && <ErrorNotice>{erro}</ErrorNotice>}
        <Field label="Título" htmlFor={`${id}-titulo`} required>
          <Input id={`${id}-titulo`} value={v.titulo} maxLength={200} onChange={(e) => mudar({ titulo: e.target.value })} />
        </Field>
        <Marcar marcado={v.dia_inteiro} onMudar={mudarDiaInteiro}>Dia inteiro</Marcar>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))", gap: 12 }}>
          <Field label="Início" htmlFor={`${id}-inicio`} required>
            <Input id={`${id}-inicio`} type={tipo} value={v.inicio.slice(0, corte)} onChange={(e) => e.target.value && mudarInicio(completar(e.target.value))} />
          </Field>
          <Field label="Fim" htmlFor={`${id}-fim`} required error={v.titulo && invalido ? "O fim precisa ser depois do início" : null}>
            <Input id={`${id}-fim`} type={tipo} value={v.fim.slice(0, corte)} onChange={(e) => e.target.value && mudar({ fim: completar(e.target.value) })} />
          </Field>
        </div>
        {!evento && (
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))", gap: 12 }}>
            <Field label="Repetição" htmlFor={`${id}-rep`}>
              <Select id={`${id}-rep`} value={v.repeticao} onChange={(e) => mudar({ repeticao: e.target.value })}>
                {REPETICOES.map(([k, n]) => <option key={k} value={k}>{n}</option>)}
              </Select>
            </Field>
            {v.repeticao && (
              <Field label="Repetir até" htmlFor={`${id}-ate`} hint="Vazio: sem data para acabar.">
                <Input id={`${id}-ate`} type="date" min={v.inicio.slice(0, 10)} value={v.repetir_ate} onChange={(e) => mudar({ repetir_ate: e.target.value })} />
              </Field>
            )}
          </div>
        )}
        <Field label="Descrição" htmlFor={`${id}-desc`}>
          <Textarea id={`${id}-desc`} rows={3} maxLength={4000} value={v.descricao} onChange={(e) => mudar({ descricao: e.target.value })} />
        </Field>
        <Marcar marcado={v.meet} onMudar={(meet) => mudar({ meet })}>Chamada do Google Meet</Marcar>
        {!evento ? (
          <Marcar marcado={v.do_projeto} onMudar={(do_projeto) => mudar({ do_projeto })}>
            Compromisso do projeto: convida toda a equipe
          </Marcar>
        ) : (!evento.do_projeto || evento.faltam_convites > 0) && (
          <div style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap", fontSize: 13, color: ds.text2 }}>
            <Button size="sm" disabled={enviando} onClick={() => void fazer(onTornarDoProjeto)}>
              {evento.do_projeto ? "Convidar quem falta" : "É deste projeto"}
            </Button>
            {evento.do_projeto
              ? `${evento.faltam_convites} da equipe ainda sem convite.`
              : `Convida toda a equipe${evento.recorrente ? ", em todas as repetições" : ""}.`}
          </div>
        )}
        {evento && <Convidados evento={evento} />}
        {evento?.link && <Fora url={evento.link}>Abrir no Google Calendar</Fora>}
      </form>
    </Modal>
  );
}

function Fora({ url, children }: { url: string; children: ReactNode }) {
  if (!url.startsWith("https://")) return null;
  return <a href={url} target="_blank" rel="noopener noreferrer" style={{ color: ds.green, fontWeight: 600, fontSize: 13.5 }}>{children} <span aria-hidden>↗</span></a>;
}

function Convidados({ evento }: { evento: AgendaEvento }) {
  if (!evento.convidados.length) return null;
  return (
    <div>
      <div style={{ fontSize: 12.5, color: ds.muted, marginBottom: 4 }}>Convidados</div>
      <ul style={{ margin: 0, padding: 0, listStyle: "none", fontSize: 13.5, color: ds.text2, display: "flex", flexDirection: "column", gap: 2 }}>
        {evento.convidados.map((c, i) => <li key={i}>{c.nome} <span style={{ color: ds.muted }}>· {RESPOSTAS[c.resposta] ?? "sem resposta"}</span></li>)}
      </ul>
    </div>
  );
}

/** Compromisso de outra pessoa, ou cadastrado em Produto: só leitura. */
export function CompromissoDetalhe({ evento, nomes, onClose }: { evento: AgendaEvento; nomes: string[]; onClose: () => void }) {
  return (
    <Modal title={evento.titulo} onClose={onClose} width={480}>
      <div style={{ display: "flex", flexDirection: "column", gap: 12, fontSize: 14, color: ds.text }}>
        <div>{periodo(evento)}{evento.recorrente ? " · se repete" : ""}</div>
        {nomes.length > 0 && <div style={{ color: ds.text2 }}>Na agenda de {nomes.join(", ")}</div>}
        {evento.local && <div style={{ color: ds.text2 }}>{evento.local}</div>}
        {evento.descricao && <p style={{ margin: 0, whiteSpace: "pre-wrap", overflowWrap: "anywhere", color: ds.text2 }}>{evento.descricao}</p>}
        {evento.meet && <Fora url={evento.meet}>Entrar no Google Meet</Fora>}
        <Convidados evento={evento} />
        {evento.link && <Fora url={evento.link}>Abrir no Google Calendar</Fora>}
        {evento.origem === "docudata" && <div style={{ color: ds.muted, fontSize: 13 }}>Cadastrado em Produto. Não está no Google Calendar.</div>}
      </div>
    </Modal>
  );
}
