"use client";
// "Pedir sala" nas agendas de projeto (Tech e Produto): abre o modal com o projeto fixo.
import Link from "next/link";
import { useState } from "react";
import { ds } from "../../lib/ds";
import { Button } from "../ds";
import PedirSalaModal from "./PedirSalaModal";

export default function BotaoPedirSala({ projectId }: { projectId: string }) {
  const [aberto, setAberto] = useState(false);
  const [enviado, setEnviado] = useState(false);
  return (
    <>
      <Button onClick={() => { setEnviado(false); setAberto(true); }} style={{ minHeight: 44 }}>Pedir sala</Button>
      {enviado && (
        <p role="status" style={{ margin: 0, flexBasis: "100%", fontSize: 13.5, color: ds.text2 }}>
          Pedido de sala enviado.{" "}
          <Link href="/salas" style={{ display: "inline-flex", alignItems: "center", minHeight: 44, color: ds.green, fontWeight: 600 }}>Acompanhar em Salas</Link>
        </p>
      )}
      {aberto && <PedirSalaModal projetoFixo={projectId} onClose={() => setAberto(false)} onEnviado={() => { setAberto(false); setEnviado(true); }} />}
    </>
  );
}
