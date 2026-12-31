"use client";
import { useState } from "react";
import { registrarRito, ValidationError, type Rito, type SituacaoRito } from "../../lib/api";
import { ds } from "../../lib/ds";
import { Button, ErrorNotice, Field, Modal, SegmentedControl, Textarea } from "../ds";
import { quandoFoi } from "./visual";

/** Acima disso o servidor de publicação recusa o envio. */
const LIMITE_MB = 4;

export default function RegistroModal({ projectId, rito, onClose, onRegistrado }: {
  projectId: string; rito: Rito; onClose: () => void; onRegistrado: () => void;
}) {
  const futuro = new Date(rito.inicio) > new Date();
  const soPresencial = rito.tipo === "working_day";
  const [situacao, setSituacao] = useState<SituacaoRito>(rito.situacao ?? (futuro ? "nao_aconteceu" : rito.online && !soPresencial ? "online" : "presencial"));
  const [registro, setRegistro] = useState(rito.registro ?? "");
  const [arquivo, setArquivo] = useState<File | null>(null);
  const [semTranscricao, setSemTranscricao] = useState(rito.sem_transcricao);
  const [enviando, setEnviando] = useState(false);
  const [erro, setErro] = useState<string | null>(null);
  const [podeForcar, setPodeForcar] = useState(false);

  const naoAconteceu = situacao === "nao_aconteceu";
  const online = situacao === "online";
  const textoOpcional = !naoAconteceu && (!!arquivo || rito.tipo === "daily" || soPresencial);
  const mostraTexto = !online || semTranscricao || rito.tipo === "daily";
  const falta = naoAconteceu ? registro.trim().length < 5
    : online && !arquivo && !semTranscricao && rito.tipo !== "daily" ? true
      : !textoOpcional && registro.trim().length < 20;

  const mudar = (s: SituacaoRito) => { setSituacao(s); setErro(null); setPodeForcar(false); };
  const escolher = (f: File | null) => {
    setPodeForcar(false);
    if (f && f.size > LIMITE_MB * 1024 * 1024) { setArquivo(null); setErro(`O arquivo passa de ${LIMITE_MB} MB. Envie só o texto da transcrição.`); return; }
    setErro(null);
    setArquivo(f);
  };
  const enviar = async (force = false) => {
    setEnviando(true);
    setErro(null);
    try {
      await registrarRito(projectId, rito.id, {
        situacao, registro: mostraTexto ? registro.trim() : "", arquivo: naoAconteceu || (online && semTranscricao) ? null : arquivo,
        semTranscricao: online && semTranscricao, force,
      });
      onRegistrado();
    } catch (e) {
      setPodeForcar(e instanceof ValidationError);
      setErro(e instanceof ValidationError ? "O arquivo não parece a transcrição de uma reunião. Confira se é o certo." : (e as Error).message);
      setEnviando(false);
    }
  };

  const opcoes: { value: SituacaoRito; label: string }[] = [
    ...(futuro || soPresencial ? [] : [{ value: "online" as const, label: "Online" }]),
    ...(futuro ? [] : [{ value: "presencial" as const, label: "Presencial" }]),
    { value: "nao_aconteceu", label: futuro ? "Não vai acontecer" : "Não aconteceu" },
  ];
  return (
    <Modal title={rito.titulo} width={560} onClose={() => { if (!enviando) onClose(); }} footer={(
      <>
        <Button onClick={onClose} disabled={enviando}>Cancelar</Button>
        {podeForcar && <Button onClick={() => void enviar(true)} disabled={enviando}>É a transcrição, enviar assim mesmo</Button>}
        <Button variant="primary" onClick={() => void enviar()} disabled={enviando || falta}>
          {enviando ? (arquivo ? "Gerando a ata..." : "Salvando...") : arquivo && !naoAconteceu ? "Registrar e gerar ata" : "Registrar"}
        </Button>
      </>
    )}>
      <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
        <p style={{ margin: 0, fontSize: 13.5, color: ds.muted }}>{rito.tipo_nome} · {quandoFoi(rito)}</p>
        {!futuro && <SegmentedControl label="Como foi" options={opcoes} value={situacao} onChange={mudar} />}
        {online && !semTranscricao && (
          <Field label="Transcrição da chamada" htmlFor="rito-arquivo" required={rito.tipo !== "daily"} hint={`PDF, DOCX, TXT ou MD, até ${LIMITE_MB} MB. O DocuData gera a ata a partir dela.`}>
            <input id="rito-arquivo" type="file" accept=".pdf,.docx,.txt,.md" onChange={(e) => escolher(e.target.files?.[0] ?? null)} style={{ fontSize: 13.5, color: ds.text2, maxWidth: "100%" }} />
          </Field>
        )}
        {online && rito.tipo !== "daily" && (
          <label style={{ display: "flex", gap: 8, alignItems: "center", fontSize: 13.5, color: ds.text2 }}>
            <input type="checkbox" checked={semTranscricao} onChange={(e) => { setSemTranscricao(e.target.checked); setArquivo(null); setErro(null); }} />
            A chamada não foi transcrita
          </label>
        )}
        {mostraTexto && (
          <Field label={naoAconteceu ? "Motivo" : "O que foi decidido"} htmlFor="rito-registro" required={!textoOpcional}
            hint={naoAconteceu ? undefined : textoOpcional ? "Opcional." : "Duas ou três linhas bastam."}>
            <Textarea id="rito-registro" rows={4} maxLength={5000} value={registro} onChange={(e) => setRegistro(e.target.value)} />
          </Field>
        )}
        {situacao === "presencial" && (
          <Field label="Ata ou anotações em arquivo" htmlFor="rito-ata" hint={`Opcional. PDF, DOCX, TXT ou MD, até ${LIMITE_MB} MB.`}>
            <input id="rito-ata" type="file" accept=".pdf,.docx,.txt,.md" onChange={(e) => escolher(e.target.files?.[0] ?? null)} style={{ fontSize: 13.5, color: ds.text2, maxWidth: "100%" }} />
          </Field>
        )}
        {erro && <ErrorNotice>{erro}</ErrorNotice>}
      </div>
    </Modal>
  );
}
