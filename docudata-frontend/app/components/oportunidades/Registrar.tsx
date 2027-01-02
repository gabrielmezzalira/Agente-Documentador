"use client";

import { useState } from "react";
import { oportunidadesApi, type CamposOportunidade, type MapaOportunidades, type Oportunidade } from "../../lib/api";
import { ds } from "../../lib/ds";
import { Button, Modal } from "../ds";
import Campos, { incompleto, VAZIO } from "./Campos";

/** Formulário de registro manual. Projeto, autor, origem e data o servidor preenche. */
export default function Registrar({ projectId, perfil, onRegistrada, onClose }: {
  projectId: string; perfil: MapaOportunidades["perfil"]; onRegistrada: (o: Oportunidade, aviso: string) => void; onClose: () => void;
}) {
  const [campos, setCampos] = useState<CamposOportunidade>(VAZIO);
  const [conferir, setConferir] = useState(false);
  const [enviando, setEnviando] = useState(false);
  const [erro, setErro] = useState<string | null>(null);
  const op = perfil.operacional;
  const destino = !op ? (perfil.gerente ? "Entra já validada e vai direto para o CS." : "Entra já validada.")
    : perfil.tem_gerente ? "Vai para o gerente validar antes de chegar ao CS." : "Vai para o CS validar: este projeto não tem gerente vinculado.";

  async function registrar() {
    setConferir(true);
    setErro(null);
    if (incompleto(campos, op)) return;
    setEnviando(true);
    try {
      const o = await oportunidadesApi.registrar(projectId, campos);
      onRegistrada(o, op ? (perfil.tem_gerente ? "Oportunidade registrada. O gerente vai avaliar." : "Oportunidade registrada. O CS vai avaliar.") : "Oportunidade registrada.");
      onClose();
    } catch (e) {
      setErro((e as Error).message);
      setEnviando(false);
    }
  }

  return (
    <Modal title="Registrar oportunidade" width={640} onClose={onClose} footer={
      <>
        {erro || (conferir && incompleto(campos, op))
          ? <span role="alert" style={{ flex: "1 1 200px", fontSize: 13, color: ds.red, alignSelf: "center" }}>{erro ?? "Complete os campos marcados."}</span>
          : <span style={{ flex: "1 1 200px", fontSize: 13, color: ds.text2, alignSelf: "center" }}>{destino}</span>}
        <Button onClick={onClose} disabled={enviando}>Cancelar</Button>
        <Button variant="primary" onClick={registrar} disabled={enviando}>{enviando ? "Registrando…" : "Registrar"}</Button>
      </>
    }>
      <Campos valor={campos} onMudar={setCampos} conferir={conferir} podeNaoSaber={op} prefixo="reg" />
    </Modal>
  );
}
