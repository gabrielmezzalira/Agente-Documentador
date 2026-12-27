"use client";
// Resposta a um pedido: o gerente encaminha ou recusa; a diretoria aprova (com a sala) ou recusa.
import { useId, useState } from "react";
import { aprovarPedidoSala, encaminharPedidoSala, recusarPedidoSala, type PedidoSala } from "../../lib/api";
import { ds } from "../../lib/ds";
import { horarioPorExtenso } from "../../lib/salas";
import { Button, ErrorNotice, Field, Input, Modal, Textarea } from "../ds";

const toque = { minHeight: 44 } as const;
const horarioDe = (inicio: string, fim: string) => ({ dia: inicio.slice(0, 10), inicio: inicio.slice(11, 16), fim: fim.slice(11, 16) });

export default function ResponderSalaModal({ pedido, salasUsadas, onRespondido, onDesatualizado, onClose }: {
  pedido: PedidoSala;
  salasUsadas: string[];
  onRespondido: (aviso: string) => void;
  /** Outra pessoa respondeu antes: a lista precisa ser recarregada. */
  onDesatualizado: () => void;
  onClose: () => void;
}) {
  const id = useId();
  const diretoria = pedido.respondo_como === "diretoria";
  const [recusando, setRecusando] = useState(false);
  const [motivo, setMotivo] = useState("");
  const [sala, setSala] = useState("");
  const [h, setH] = useState(() => horarioDe(pedido.inicio, pedido.fim));
  const [ocupada, setOcupada] = useState("");
  const [erro, setErro] = useState("");
  const [enviando, setEnviando] = useState(false);
  const [encerrado, setEncerrado] = useState(false);

  // Mudou a reserva, o conflito anterior não vale mais.
  const mudarHorario = (m: Partial<typeof h>) => { setOcupada(""); setH((a) => ({ ...a, ...m })); };

  async function responder(acao: () => Promise<unknown>, aviso: string) {
    if (enviando) return;
    setEnviando(true);
    setErro("");
    setOcupada("");
    try {
      await acao();
      onRespondido(aviso);
    } catch (e) {
      const { message, status, codigo } = e as Error & { status?: number; codigo?: string };
      if (codigo === "sala_ocupada") setOcupada(message);
      else {
        setErro(message);
        if (status === 409) { setEncerrado(true); onDesatualizado(); }
      }
      setEnviando(false);
    }
  }

  const aprovavel = !!sala.trim() && !!h.dia && !!h.inicio && h.fim > h.inicio;
  const aprovar = (mesmoOcupada: boolean) => responder(
    () => aprovarPedidoSala(pedido.id, { sala: sala.trim(), inicio: `${h.dia}T${h.inicio}`, fim: `${h.dia}T${h.fim}`, mesmo_ocupada: mesmoOcupada }),
    "Pedido aprovado.",
  );
  const travado = enviando || encerrado;
  const confirmar = () => {
    if (travado) return;
    if (recusando) { if (motivo.trim()) void responder(() => recusarPedidoSala(pedido.id, motivo.trim()), "Pedido recusado."); }
    else if (!diretoria) void responder(() => encaminharPedidoSala(pedido.id), "Pedido encaminhado à diretoria.");
    else if (aprovavel && !ocupada) void aprovar(false);
  };

  return (
    <Modal title={recusando ? "Recusar pedido" : "Responder pedido"} width={560} onClose={onClose}
      footer={encerrado ? <Button onClick={onClose} style={toque}>Fechar</Button> : (
        <>
          {recusando
            ? <Button key="voltar" variant="ghost" onClick={() => { setRecusando(false); setErro(""); }} disabled={enviando} style={toque}>Voltar</Button>
            : <Button key="recusar" variant="danger" onClick={() => { setRecusando(true); setErro(""); setOcupada(""); }} disabled={enviando} style={{ ...toque, marginRight: "auto" }}>Recusar</Button>}
          {ocupada
            ? <Button variant="primary" onClick={() => void aprovar(true)} disabled={travado || !aprovavel} style={toque}>Reservar mesmo assim</Button>
            : (
              <Button key={recusando ? "confirmar-recusa" : "confirmar"} variant={recusando ? "danger" : "primary"} type="submit" form={`${id}-form`} style={toque}
                disabled={travado || (recusando ? !motivo.trim() : diretoria && !aprovavel)}>
                {enviando ? "Enviando…" : recusando ? "Recusar pedido" : diretoria ? "Aprovar" : "Encaminhar à diretoria"}
              </Button>
            )}
        </>
      )}>
      <form id={`${id}-form`} onSubmit={(e) => { e.preventDefault(); confirmar(); }} style={{ display: "flex", flexDirection: "column", gap: 16 }}>
        <div style={{ display: "flex", flexDirection: "column", gap: 4, fontSize: 14, color: ds.text2, overflowWrap: "anywhere" }}>
          <strong style={{ color: ds.white }}>{pedido.titulo}</strong>
          <span>{pedido.projeto_nome} · pedido por {pedido.solicitante}</span>
          <span>Sugerido: {horarioPorExtenso(pedido.inicio, pedido.fim)}</span>
          {pedido.alt_inicio && pedido.alt_fim && <span>Alternativo: {horarioPorExtenso(pedido.alt_inicio, pedido.alt_fim)}</span>}
        </div>

        {recusando ? (
          <Field label="Motivo da recusa" htmlFor={`${id}-motivo`} hint="Quem pediu vai ler." required>
            <Textarea id={`${id}-motivo`} required autoFocus rows={3} maxLength={1000} value={motivo} onChange={(e) => setMotivo(e.target.value)} />
          </Field>
        ) : diretoria && (
          <>
            <Field label="Sala" htmlFor={`${id}-sala`} required>
              <Input id={`${id}-sala`} required list={`${id}-salas`} maxLength={100} value={sala} style={toque}
                onChange={(e) => { setOcupada(""); setSala(e.target.value); }} />
              <datalist id={`${id}-salas`}>{salasUsadas.map((s) => <option key={s} value={s} />)}</datalist>
            </Field>
            <div className="ds-sala-horario">
              <Field label="Dia" htmlFor={`${id}-dia`} required>
                <Input id={`${id}-dia`} type="date" required value={h.dia} onChange={(e) => mudarHorario({ dia: e.target.value })} style={toque} />
              </Field>
              <Field label="Início" htmlFor={`${id}-inicio`} required>
                <Input id={`${id}-inicio`} type="time" required value={h.inicio} onChange={(e) => mudarHorario({ inicio: e.target.value })} style={toque} />
              </Field>
              <Field label="Fim" htmlFor={`${id}-fim`} required error={h.inicio && h.fim && h.fim <= h.inicio ? "O fim precisa ser depois do início" : null}>
                <Input id={`${id}-fim`} type="time" required value={h.fim} onChange={(e) => mudarHorario({ fim: e.target.value })} style={toque} />
              </Field>
            </div>
            {pedido.alt_inicio && pedido.alt_fim && (
              <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                <Button onClick={() => mudarHorario(horarioDe(pedido.alt_inicio!, pedido.alt_fim!))} style={toque}>Usar o alternativo</Button>
                <Button variant="ghost" onClick={() => mudarHorario(horarioDe(pedido.inicio, pedido.fim))} style={toque}>Usar o sugerido</Button>
              </div>
            )}
          </>
        )}
        {ocupada && <ErrorNotice>{ocupada}</ErrorNotice>}
        {erro && <ErrorNotice>{erro}</ErrorNotice>}
      </form>
    </Modal>
  );
}
