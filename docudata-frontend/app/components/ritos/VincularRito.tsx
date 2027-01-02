"use client";
// Marcar um rito agora ou aproveitar uma reunião que a pessoa já criou no próprio Google Calendar.
import { useCallback, useEffect, useId, useRef, useState } from "react";
import { agendaApi, getMeuCalendario, vincularRito, type EventoParaVincular, type MeuCalendario, type TipoRito } from "../../lib/api";
import { ds } from "../../lib/ds";
import ContaGoogle from "../agenda/ContaGoogle";
import { diaDe, periodo, somarDias, somarMinutos } from "../agenda/datas";
import { Button, Chip, ErrorNotice, Field, Input, Modal, SegmentedControl, Select } from "../ds";
import { TIPOS_RITO } from "./visual";

type Modo = "existente" | "novo";
const MODOS: { value: Modo; label: string }[] = [
  { value: "existente", label: "Já está no meu Google Calendar" }, { value: "novo", label: "Marcar agora" },
];
const nomeDo = (t: TipoRito) => TIPOS_RITO.find((x) => x.value === t)!.label;
const semAcento = (s: string) => s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();

function Novo({ projectId, tipo, onPronto }: { projectId: string; tipo: TipoRito; onPronto: () => void }) {
  const id = useId();
  const amanha = `${somarDias(diaDe(new Date()), 1)}T14:00`;
  // Nulo = a pessoa não mexeu: acompanha o rito escolhido acima.
  const [titulo, setTitulo] = useState<string | null>(null);
  const [meetEscolhido, setMeet] = useState<boolean | null>(null);
  const [inicio, setInicio] = useState(amanha);
  const [fim, setFim] = useState(somarMinutos(amanha, 60));
  const [salvando, setSalvando] = useState(false);
  const [erro, setErro] = useState<string | null>(null);
  // Se marcar deu certo e vincular não, tentar de novo não pode criar outra reunião.
  const criado = useRef<string | null>(null);
  const meet = meetEscolhido ?? tipo !== "working_day";
  const nome = titulo ?? nomeDo(tipo);

  async function marcar(e: React.FormEvent) {
    e.preventDefault();
    if (!nome.trim()) { setErro("Dê um título à reunião."); return; }
    if (!inicio || !fim || fim <= inicio) { setErro("O fim precisa ser depois do início."); return; }
    setSalvando(true);
    setErro(null);
    try {
      criado.current ??= (await agendaApi.criar(projectId, {
        titulo: nome.trim(), inicio, fim, dia_inteiro: false, descricao: null, meet, repeticao: null, repetir_ate: null,
      })).id;
      await vincularRito(projectId, criado.current, tipo);
      onPronto();
    } catch (err) {
      setErro(criado.current ? `A reunião foi marcada, mas não entrou nos ritos: ${(err as Error).message}` : (err as Error).message);
      setSalvando(false);
    }
  }

  const travado = salvando || !!criado.current;
  return (
    <form onSubmit={marcar} style={{ display: "flex", flexDirection: "column", gap: 14 }}>
      <Field label="Título" htmlFor={`${id}-t`}>
        <Input id={`${id}-t`} maxLength={200} disabled={travado} value={nome} onChange={(e) => setTitulo(e.target.value)} />
      </Field>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))", gap: 12 }}>
        <Field label="Início" htmlFor={`${id}-i`}>
          <Input id={`${id}-i`} type="datetime-local" disabled={travado} value={inicio}
            onChange={(e) => { setInicio(e.target.value); if (e.target.value) setFim(somarMinutos(e.target.value, 60)); }} />
        </Field>
        <Field label="Fim" htmlFor={`${id}-f`}>
          <Input id={`${id}-f`} type="datetime-local" disabled={travado} value={fim} onChange={(e) => setFim(e.target.value)} />
        </Field>
      </div>
      <label style={{ display: "flex", gap: 8, alignItems: "center", fontSize: 13.5, color: ds.text2 }}>
        <input type="checkbox" disabled={travado} checked={meet} onChange={(e) => setMeet(e.target.checked)} /> Chamada do Google Meet
      </label>
      <p style={{ margin: 0, fontSize: 12.5, color: ds.muted }}>Entra no seu Google Calendar, e a equipe do projeto é convidada.</p>
      {erro && <ErrorNotice>{erro}</ErrorNotice>}
      <div><Button type="submit" variant="primary" disabled={salvando}>{salvando ? "Marcando…" : criado.current ? "Tentar vincular de novo" : "Marcar reunião"}</Button></div>
    </form>
  );
}

function Existentes({ eventos, vinculando, onVincular }: { eventos: EventoParaVincular[]; vinculando: string | null; onVincular: (e: EventoParaVincular) => void }) {
  const [busca, setBusca] = useState("");
  const achados = eventos.filter((e) => semAcento(e.titulo).includes(semAcento(busca.trim())));
  return (
    <>
      <Input aria-label="Buscar pelo título" placeholder="Buscar pelo título" value={busca} onChange={(e) => setBusca(e.target.value)} />
      <p style={{ margin: 0, fontSize: 12.5, lineHeight: 1.5, color: ds.muted }}>
        Só você vê esta lista. Ao vincular, a equipe do projeto é convidada para a reunião.
      </p>
      {achados.length === 0 ? (
        <p style={{ margin: 0, fontSize: 13.5, color: ds.text2 }}>
          {eventos.length ? "Nenhuma reunião com esse título." : "Nenhuma reunião criada por você na última semana nem nos próximos 30 dias. Se outra pessoa marcou, só ela consegue vincular."}
        </p>
      ) : (
        <ul style={{ listStyle: "none", margin: 0, padding: 0, display: "flex", flexDirection: "column", gap: 8 }}>
          {achados.map((e) => (
            <li key={e.id} style={{ display: "flex", alignItems: "center", gap: 12, padding: "10px 12px", borderRadius: 12, border: `1px solid ${ds.border}` }}>
              <div style={{ flex: 1, minWidth: 0 }}>
                <div style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center", fontSize: 13.5, fontWeight: 600, color: ds.white, overflowWrap: "anywhere" }}>
                  {e.titulo}{e.do_projeto && <Chip>Já é do projeto</Chip>}
                </div>
                <div style={{ fontSize: 12.5, color: ds.muted }}>{periodo(e)}{e.recorrente ? " · vale para todas as repetições" : ""}</div>
              </div>
              <Button size="sm" variant="primary" disabled={vinculando !== null} aria-label={`Vincular ${e.titulo}`} onClick={() => onVincular(e)}>
                {vinculando === e.id ? "Vinculando…" : "Vincular"}
              </Button>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}

export default function VincularRito({ projectId, inicial, voltar, onClose, onPronto }: {
  projectId: string;
  /** O rito em que a pessoa clicou. */
  inicial: TipoRito;
  /** Para onde o Google devolve quem for conectar a conta. */
  voltar: string;
  onClose: () => void;
  onPronto: () => void;
}) {
  const [tipo, setTipo] = useState<TipoRito>(inicial);
  const [modo, setModo] = useState<Modo>("existente");
  const [dados, setDados] = useState<MeuCalendario | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [vinculando, setVinculando] = useState<string | null>(null);

  const carregar = useCallback(async () => {
    setErro(null);
    try { setDados(await getMeuCalendario(projectId)); } catch (e) { setErro((e as Error).message); }
  }, [projectId]);
  useEffect(() => { void carregar(); }, [carregar]);

  async function vincular(e: EventoParaVincular) {
    setVinculando(e.id);
    setErro(null);
    try { await vincularRito(projectId, e.id, tipo); onPronto(); } catch (err) { setErro((err as Error).message); setVinculando(null); }
  }

  const conectado = dados?.conta.estado === "conectado";
  return (
    <Modal title="Marcar ou vincular um rito" width={600} onClose={onClose}>
      <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
        {erro && <ErrorNotice>{erro}</ErrorNotice>}
        {!dados ? (erro ? <div><Button onClick={() => void carregar()}>Tentar de novo</Button></div> : <p role="status" style={{ margin: 0, fontSize: 13.5, color: ds.muted }}>Lendo seu calendário…</p>)
          : !dados.configurado ? <p style={{ margin: 0, fontSize: 13.5, color: ds.text2 }}>O Google Calendar ainda não está ativado no servidor.</p>
          : !conectado ? <ContaGoogle conta={dados.conta} voltar={voltar} onMudou={() => void carregar()} />
          : (
            <>
              <Field label="Rito" htmlFor="vincular-tipo">
                <Select id="vincular-tipo" value={tipo} onChange={(e) => setTipo(e.target.value as TipoRito)}>
                  {TIPOS_RITO.map((t) => <option key={t.value} value={t.value}>{t.label}</option>)}
                </Select>
              </Field>
              <SegmentedControl label="Como incluir a reunião" options={MODOS} value={modo} onChange={setModo} />
              {modo === "existente"
                ? <Existentes eventos={dados.eventos} vinculando={vinculando} onVincular={(e) => void vincular(e)} />
                : <Novo projectId={projectId} tipo={tipo} onPronto={onPronto} />}
            </>
          )}
      </div>
    </Modal>
  );
}
