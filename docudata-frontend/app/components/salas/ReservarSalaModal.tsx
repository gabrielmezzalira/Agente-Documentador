"use client";
// Reserva direta da CTO e da COO: já nasce confirmada, sem etapa de resposta.
import { useId, useState } from "react";
import { reservarSala, type PainelSalas } from "../../lib/api";
import { ds } from "../../lib/ds";
import { passaDoMaximo } from "../../lib/salas";
import { Button, ErrorNotice, Field, Input, Modal, Textarea } from "../ds";
import { CamposDeHorario, completo, VAZIO } from "./PedirSalaModal";

const toque = { minHeight: 44 } as const;

export default function ReservarSalaModal({ dados, onReservado, onClose }: {
  dados: PainelSalas;
  onReservado: () => void;
  onClose: () => void;
}) {
  const id = useId();
  const [titulo, setTitulo] = useState("");
  const [sala, setSala] = useState("");
  const [horario, setHorario] = useState(VAZIO);
  const [motivo, setMotivo] = useState("");
  const [ocupada, setOcupada] = useState("");
  const [erro, setErro] = useState("");
  const [enviando, setEnviando] = useState(false);

  const inicio = `${horario.dia}T${horario.inicio}`, fim = `${horario.dia}T${horario.fim}`;
  const pronto = !!titulo.trim() && !!sala.trim() && completo(horario);

  async function reservar() {
    if (!pronto || enviando) return;
    setEnviando(true);
    setErro("");
    setOcupada("");
    try {
      await reservarSala({ titulo: titulo.trim(), sala: sala.trim(), inicio, fim, descricao: motivo.trim() });
      onReservado();
    } catch (e) {
      const { message, codigo } = e as Error & { codigo?: string };
      if (codigo === "sala_ocupada") setOcupada(message);
      else setErro(message);
      setEnviando(false);
    }
  }

  return (
    <Modal title="Reservar sala" width={560} onClose={onClose}
      footer={
        <>
          <Button variant="ghost" onClick={onClose} style={toque}>Cancelar</Button>
          <Button variant="primary" type="submit" form={`${id}-form`} disabled={!pronto || enviando || !!ocupada} style={toque}>{enviando ? "Reservando…" : "Reservar"}</Button>
        </>
      }>
      <form id={`${id}-form`} onSubmit={(e) => { e.preventDefault(); void reservar(); }} style={{ display: "flex", flexDirection: "column", gap: 16 }}>
        <Field label="Título" htmlFor={`${id}-titulo`} required>
          <Input id={`${id}-titulo`} required maxLength={200} value={titulo} onChange={(e) => setTitulo(e.target.value)} style={toque} />
        </Field>
        <Field label="Sala" htmlFor={`${id}-sala`} required>
          <Input id={`${id}-sala`} required list={`${id}-salas`} maxLength={100} value={sala} style={toque}
            onChange={(e) => { setOcupada(""); setSala(e.target.value); }} />
          <datalist id={`${id}-salas`}>{dados.salas_usadas.map((s) => <option key={s} value={s} />)}</datalist>
        </Field>
        <CamposDeHorario id={id} sufixo="" min={dados.hoje} v={horario} onChange={(h) => { setOcupada(""); setHorario(h); }} />
        {completo(horario) && passaDoMaximo(inicio, fim, dados.max_horas) && (
          <p role="status" style={{ margin: 0, fontSize: 13.5, color: ds.amber }}>A reserva passa de {dados.max_horas} horas. Você ainda pode reservar.</p>
        )}
        <Field label="Motivo (opcional)" htmlFor={`${id}-motivo`}>
          <Textarea id={`${id}-motivo`} rows={3} maxLength={4000} value={motivo} onChange={(e) => setMotivo(e.target.value)} />
        </Field>
        {ocupada && <ErrorNotice>{ocupada}</ErrorNotice>}
        {erro && <ErrorNotice>{erro}</ErrorNotice>}
      </form>
    </Modal>
  );
}
