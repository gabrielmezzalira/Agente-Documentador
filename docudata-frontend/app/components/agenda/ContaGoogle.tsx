"use client";
// Conexão da conta do Google: o aviso do que os colegas verão vem antes de conectar.
import { useState } from "react";
import { agendaApi, type AgendaEquipe } from "../../lib/api";
import { ds } from "../../lib/ds";
import { Button, Card, ErrorNotice } from "../ds";

export default function ContaGoogle({ conta, voltar, onMudou }: {
  conta: AgendaEquipe["conta"];
  /** Endereço interno para onde o Google devolve a pessoa. */
  voltar: string;
  onMudou: () => void;
}) {
  const [erro, setErro] = useState<string | null>(null);
  const [ocupado, setOcupado] = useState(false);
  const [confirmar, setConfirmar] = useState(false);

  const fazer = async (acao: () => Promise<void>) => {
    setErro(null); setOcupado(true);
    try { await acao(); } catch (e) { setErro((e as Error).message); }
    setOcupado(false);
  };
  const conectar = () => fazer(async () => {
    const { url } = await agendaApi.conectar(voltar);
    window.location.assign(url);
  });
  const desconectar = () => fazer(async () => { await agendaApi.desconectar(); setConfirmar(false); onMudou(); });

  if (conta.estado === "conectado" || conta.estado === "indisponivel") {
    return (
      <div style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap", fontSize: 12.5, color: ds.muted }}>
        {erro && <ErrorNotice>{erro}</ErrorNotice>}
        <span>Google Calendar conectado: {conta.email}</span>
        {confirmar ? (
          <>
            <span style={{ color: ds.text2 }}>Seus compromissos somem desta agenda. No Google, nada muda.</span>
            <Button size="sm" variant="danger" disabled={ocupado} onClick={() => void desconectar()}>Desconectar</Button>
            <Button size="sm" variant="ghost" onClick={() => setConfirmar(false)}>Cancelar</Button>
          </>
        ) : <Button size="sm" variant="ghost" onClick={() => setConfirmar(true)}>Desconectar</Button>}
      </div>
    );
  }
  return (
    <Card>
      <div style={{ padding: 18, display: "flex", flexDirection: "column", gap: 10, fontSize: 14, color: ds.text2, lineHeight: 1.6 }}>
        <b style={{ color: ds.text, fontSize: 15 }}>
          {conta.estado === "expirada" ? "Sua conexão com o Google expirou" : "Conecte seu Google Calendar"}
        </b>
        <span>Com a conta conectada, você marca compromissos por aqui e a equipe enxerga sua agenda. Antes de conectar, saiba o que os outros verão:</span>
        <ul style={{ margin: 0, paddingLeft: 20 }}>
          <li>Quem está nos mesmos projetos que você, os líderes e os owners veem o <b>título e o horário</b> de todos os compromissos da sua agenda principal, inclusive os pessoais.</li>
          <li>Um compromisso marcado como <b>Particular</b> no Google aparece só como “Ocupado”.</li>
          <li>Nos compromissos do projeto, a equipe também vê descrição, local, convidados e link da chamada.</li>
          <li>O DocuData não guarda seus compromissos, e você pode desconectar quando quiser.</li>
        </ul>
        {erro && <ErrorNotice>{erro}</ErrorNotice>}
        <div><Button variant="primary" disabled={ocupado} onClick={() => void conectar()}>{ocupado ? "Abrindo o Google…" : "Entendi, conectar"}</Button></div>
      </div>
    </Card>
  );
}
