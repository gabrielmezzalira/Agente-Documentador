"use client";
// Confirmação do cancelamento por quem pediu ou reservou. Cancelado não volta.
import { useState } from "react";
import { cancelarPedidoSala, type PedidoSala } from "../../lib/api";
import { ds } from "../../lib/ds";
import { Button, ErrorNotice, Modal } from "../ds";

const toque = { minHeight: 44 } as const;

export default function CancelarSalaModal({ pedido, onCancelado, onDesatualizado, onClose }: {
  pedido: PedidoSala;
  onCancelado: () => void;
  /** O pedido mudou enquanto a tela estava aberta: a lista precisa ser recarregada. */
  onDesatualizado: () => void;
  onClose: () => void;
}) {
  const [enviando, setEnviando] = useState(false);
  const acao = pedido.reserva_direta ? "Cancelar reserva" : "Cancelar pedido";
  const [encerrado, setEncerrado] = useState(false);
  const [erro, setErro] = useState("");

  async function cancelar() {
    setEnviando(true);
    setErro("");
    try {
      await cancelarPedidoSala(pedido.id);
      onCancelado();
    } catch (e) {
      const { message, status } = e as Error & { status?: number };
      setErro(message);
      if (status === 409) { setEncerrado(true); onDesatualizado(); }
      setEnviando(false);
    }
  }

  return (
    <Modal title={acao} width={440} onClose={onClose}
      footer={encerrado ? <Button onClick={onClose} style={toque}>Fechar</Button> : (
        <div style={{ display: "flex", justifyContent: "flex-end", gap: 10, flexWrap: "wrap" }}>
          <Button variant="ghost" onClick={onClose} disabled={enviando} style={toque}>Voltar</Button>
          <Button variant="danger" onClick={() => void cancelar()} disabled={enviando} style={toque}>{enviando ? "Cancelando…" : acao}</Button>
        </div>
      )}>
      <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
        <p style={{ margin: 0, fontSize: 14, lineHeight: 1.6, color: ds.text2, overflowWrap: "anywhere" }}>
          Quer mesmo cancelar {pedido.reserva_direta ? "a reserva" : "o pedido"} “{pedido.titulo}”?{" "}
          {pedido.reserva_direta ? `A sala ${pedido.sala} será liberada.`
            : pedido.status === "aprovado" ? `A reserva da sala ${pedido.sala} será desfeita e a sala será liberada.` : "Ele deixa de esperar resposta."}{" "}
          Não dá para reabrir: se precisar, será {pedido.reserva_direta ? "uma nova reserva" : "um novo pedido"}.
        </p>
        {erro && <ErrorNotice>{erro}</ErrorNotice>}
      </div>
    </Modal>
  );
}
