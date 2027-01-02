"use client";
// Ritos do projeto de Tech: o que a sprint pede, o que está sem registro e o que vem na agenda.
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { definirCodigoRitos, getRitos, mudarTipoRito, type Rito, type RitosDoProjeto, type TipoRito } from "../../lib/api";
import { cardStyle, ds, labelStyle } from "../../lib/ds";
import { Button, Chip, ErrorNotice, Field, Input, Modal, Select } from "../ds";
import RegistroModal from "./RegistroModal";
import RelatorioModal from "./RelatorioModal";
import VincularRito from "./VincularRito";
import { STATUS_RITO, TIPOS_RITO, quandoFoi, ritosDesligados } from "./visual";

const ANTERIORES = 10;

function Linha({ rito, pode, onTipo, onRegistrar }: { rito: Rito; pode: boolean; onTipo: (t: TipoRito) => void; onRegistrar: () => void }) {
  const s = STATUS_RITO[rito.status];
  const aberto = rito.status === "pendente" || rito.status === "atrasado" || rito.status === "opcional";
  return (
    <li style={{ display: "flex", flexWrap: "wrap", gap: "8px 12px", alignItems: "center", padding: "12px 0", borderTop: `1px solid ${ds.border}` }}>
      <div style={{ flex: "1 1 220px", minWidth: 0 }}>
        <div style={{ fontSize: 14, fontWeight: 600, color: ds.white, overflowWrap: "anywhere" }}>{rito.titulo}</div>
        <div style={{ fontSize: 12.5, color: ds.muted, overflowWrap: "anywhere" }}>
          {quandoFoi(rito)}{rito.situacao === "online" ? " · online" : rito.situacao === "presencial" ? " · presencial" : ""}
          {rito.sem_transcricao ? " · sem transcrição" : ""}{rito.registro ? ` · ${rito.registro}` : ""}
        </div>
      </div>
      {pode
        ? (
          <Select aria-label={`Tipo de ${rito.titulo}`} title={rito.recorrente ? "Vale para todas as repetições desta reunião" : undefined}
            value={rito.tipo} onChange={(e) => onTipo(e.target.value as TipoRito)} style={{ width: "auto", height: 32, fontSize: 13 }}>
            {TIPOS_RITO.map((t) => <option key={t.value} value={t.value}>{t.label}</option>)}
          </Select>
        )
        : <span style={{ fontSize: 13, color: ds.text2 }}>{rito.tipo_nome}</span>}
      <Chip tone={s.tom}>{s.nome}</Chip>
      {pode && (
        <Button size="sm" variant={rito.status === "pendente" || rito.status === "atrasado" ? "primary" : "secondary"} onClick={onRegistrar}>
          {aberto ? "Registrar" : rito.status === "marcado" ? "Não vai acontecer" : "Corrigir"}
        </Button>
      )}
    </li>
  );
}

function CodigoModal({ projectId, atual, onClose, onSalvo }: { projectId: string; atual: string | null; onClose: () => void; onSalvo: () => void }) {
  const [codigo, setCodigo] = useState(atual ?? "");
  const [erro, setErro] = useState<string | null>(null);
  const [salvando, setSalvando] = useState(false);
  const salvar = async () => {
    setSalvando(true);
    try { await definirCodigoRitos(projectId, codigo.trim() || null); onSalvo(); } catch (e) { setErro((e as Error).message); setSalvando(false); }
  };
  return (
    <Modal title="Código do projeto na agenda" width={480} onClose={onClose}
      footer={<><Button onClick={onClose}>Cancelar</Button><Button variant="primary" disabled={salvando} onClick={() => void salvar()}>Salvar</Button></>}>
      <Field label="Código" htmlFor="rito-codigo" error={erro}
        hint={`Reunião criada direto no Google entra no projeto quando o título começa com o código: "[${(codigo.trim() || "VENDAS").toUpperCase()}] Review".`}>
        <Input id="rito-codigo" maxLength={20} value={codigo} onChange={(e) => { setCodigo(e.target.value.toUpperCase()); setErro(null); }} placeholder="VENDAS" />
      </Field>
    </Modal>
  );
}

export default function RitosProjeto({ projectId, pode, voltar, onMudou }: {
  projectId: string; pode: boolean;
  /** Para onde o Google devolve quem conectar a conta a partir daqui. */
  voltar: string;
  /** Um rito foi marcado ou vinculado: a agenda abaixo também muda. */
  onMudou?: () => void;
}) {
  const [dados, setDados] = useState<RitosDoProjeto | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [desligado, setDesligado] = useState(false);
  const [lendo, setLendo] = useState(true);
  const [aberto, setAberto] = useState<Rito | null>(null);
  const [codigo, setCodigo] = useState(false);
  const [vincular, setVincular] = useState<TipoRito | null>(null);
  const [relatorio, setRelatorio] = useState<number | null>(null);
  const pedido = useRef(0);

  const carregar = useCallback(async (sincronizar: boolean) => {
    const n = ++pedido.current;
    setLendo(true);
    try {
      const d = await getRitos(projectId, sincronizar);
      // Sem ir ao Google não se sabe quem ficou de fora: mantém o que a última leitura disse.
      if (n === pedido.current) { setDados((antes) => (sincronizar ? d : { ...d, sem_acesso: antes?.sem_acesso ?? [] })); setErro(null); }
    } catch (e) {
      if (n !== pedido.current) return;
      if (ritosDesligados(e)) setDesligado(true); else setErro((e as Error).message);
    } finally {
      if (n === pedido.current) setLendo(false);
    }
  }, [projectId]);

  useEffect(() => { void carregar(true); }, [carregar]);

  if (desligado) return null;
  const agora = Date.now();
  const ritos = dados?.ritos ?? [];
  const semRegistro = ritos.filter((r) => r.status === "pendente" || r.status === "atrasado");
  const proximos = ritos.filter((r) => r.status === "marcado");
  const anteriores = ritos.filter((r) => !semRegistro.includes(r) && !proximos.includes(r) && new Date(r.inicio).getTime() <= agora).reverse().slice(0, ANTERIORES);
  const tipo = async (r: Rito, t: TipoRito) => {
    try { await mudarTipoRito(projectId, r.id, t); await carregar(false); } catch (e) { setErro((e as Error).message); }
  };
  const lista = (itens: Rito[]) => (
    <ul style={{ listStyle: "none", margin: 0, padding: 0 }}>
      {itens.map((r) => <Linha key={r.id} rito={r} pode={pode} onTipo={(t) => void tipo(r, t)} onRegistrar={() => setAberto(r)} />)}
    </ul>
  );
  const dobra = (titulo: string, itens: Rito[]): ReactNode => itens.length > 0 && (
    <details>
      <summary style={{ cursor: "pointer", fontSize: 13.5, fontWeight: 600, color: ds.text2, padding: "4px 0" }}>{titulo} ({itens.length})</summary>
      {lista(itens)}
    </details>
  );

  return (
    <section aria-labelledby="ritos-titulo" style={{ ...cardStyle, padding: 20, display: "flex", flexDirection: "column", gap: 16 }}>
      <div style={{ display: "flex", flexWrap: "wrap", gap: 12, alignItems: "center", justifyContent: "space-between" }}>
        <h2 id="ritos-titulo" style={{ margin: 0, fontSize: 16, fontWeight: 600, color: ds.white }}>Ritos do projeto{dados?.sprint ? ` · Sprint ${dados.sprint}` : ""}</h2>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
          {lendo && <span role="status" style={{ fontSize: 12.5, color: ds.muted }}>Lendo a agenda...</span>}
          {pode && dados && <Button size="sm" variant="primary" onClick={() => setVincular((dados.itens.find((i) => i.status === "nao_marcado")?.tipo ?? "planning") as TipoRito)}>Marcar ou vincular rito</Button>}
          {pode && dados && <Button size="sm" onClick={() => setCodigo(true)}>{dados.codigo ? `Código: [${dados.codigo}]` : "Definir código"}</Button>}
          <Button size="sm" disabled={lendo} onClick={() => void carregar(true)}>Atualizar</Button>
        </div>
      </div>
      {erro && <ErrorNotice>{erro}</ErrorNotice>}
      {dados && (dados.google_falhou || dados.sem_acesso.length > 0) && (
        <p style={{ margin: 0, fontSize: 13, color: ds.muted }}>
          {dados.google_falhou ? "O Google não respondeu; este é o que já estava guardado." : `Sem acesso agora à agenda de: ${dados.sem_acesso.join(", ")}. Reunião que só está na agenda dessas pessoas não aparece.`}
        </p>
      )}

      {dados && (dados.itens.length > 0 ? (
        <ul aria-label="O que a sprint pede" style={{ listStyle: "none", margin: 0, padding: 0, display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(min(100%, 220px), 1fr))", gap: 10 }}>
          {dados.itens.map((i, n) => (
            <li key={n} style={{ display: "flex", flexDirection: "column", alignItems: "flex-start", gap: 6, padding: 12, borderRadius: 10, background: ds.surface2 }}>
              <span style={{ fontSize: 13.5, fontWeight: 600, color: ds.white }}>{i.nome}</span>
              <Chip tone={STATUS_RITO[i.status].tom}>{STATUS_RITO[i.status].nome}</Chip>
              {(i.detalhe || i.quando) && <span style={{ fontSize: 12.5, lineHeight: 1.45, color: ds.muted, overflowWrap: "anywhere" }}>{i.detalhe}{i.detalhe && i.quando ? " · " : ""}{i.quando ? quandoFoi({ inicio: i.quando }) : ""}</span>}
              {pode && i.status === "nao_marcado" && <Button size="sm" aria-label={`Marcar ou vincular ${i.nome}`} onClick={() => setVincular(i.tipo as TipoRito)}>Marcar ou vincular</Button>}
              {(i.tipo === "relatorio" || i.tipo === "devolutiva") && (i.status === "feito" || pode) && <Button size="sm" onClick={() => setRelatorio(i.sprint!)}>{i.status !== "feito" && pode ? "Abrir relatório" : "Ver"}</Button>}
            </li>
          ))}
        </ul>
      ) : <p style={{ margin: 0, fontSize: 13.5, color: ds.muted }}>Inicie uma sprint para acompanhar os ritos dela.</p>)}

      {semRegistro.length > 0 && <div><span style={labelStyle}>Sem registro</span>{lista(semRegistro)}</div>}
      {dobra("Próximas reuniões", proximos)}
      {dobra("Anteriores", anteriores)}
      {dados && !lendo && ritos.length === 0 && (
        <p style={{ margin: 0, fontSize: 13.5, lineHeight: 1.6, color: ds.muted }}>
          Nenhuma reunião do projeto na agenda. Use &quot;Marcar ou vincular rito&quot;, ou ponha o código do projeto no título da reunião.
        </p>
      )}

      {aberto && <RegistroModal projectId={projectId} rito={aberto} onClose={() => setAberto(null)} onRegistrado={() => { setAberto(null); void carregar(false); }} />}
      {vincular && <VincularRito projectId={projectId} inicial={vincular} voltar={voltar} onClose={() => setVincular(null)}
        onPronto={() => { setVincular(null); void carregar(true); onMudou?.(); }} />}
      {relatorio !== null && <RelatorioModal projectId={projectId} sprint={relatorio} onClose={() => setRelatorio(null)} onSalvo={() => void carregar(false)} />}
      {codigo && dados && <CodigoModal projectId={projectId} atual={dados.codigo} onClose={() => setCodigo(false)} onSalvo={() => { setCodigo(false); void carregar(true); }} />}
    </section>
  );
}
