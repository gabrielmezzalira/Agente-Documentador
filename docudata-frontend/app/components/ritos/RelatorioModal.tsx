"use client";
import { useEffect, useState } from "react";
import { getRelatorioSprint, salvarRelatorioSprint, type DestinoRelatorio, type PessoaRelatorio, type RelatorioSprint } from "../../lib/api";
import { ds } from "../../lib/ds";
import { Button, ErrorNotice, Field, Modal, Textarea } from "../ds";
import Indicadores from "./Indicadores";
import { quandoFoi, ritosDesligados } from "./visual";

type Campo = "forte" | "melhorar" | "acao" | "lideranca";
const CAMPOS: { campo: Campo; label: string; dica: string; obrigatorio?: boolean }[] = [
  { campo: "forte", label: "O que foi bem", dica: "Com um exemplo da sprint.", obrigatorio: true },
  { campo: "melhorar", label: "O que melhorar", dica: "Com um exemplo da sprint. Vale também para quem foi muito bem.", obrigatorio: true },
  { campo: "acao", label: "Próxima ação", dica: "Pode ficar para depois da call de ondas." },
  { campo: "lideranca", label: "Só para a liderança", dica: "O operacional nunca vê este campo." },
];

/** O gerente escreve e envia; depois da call de ondas, ajusta e envia para o operacional. A liderança só lê. */
export default function RelatorioModal({ projectId, sprint, onClose, onSalvo }: {
  projectId: string; sprint: number; onClose: () => void; onSalvo?: () => void;
}) {
  const [dados, setDados] = useState<RelatorioSprint | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [aviso, setAviso] = useState<string | null>(null);
  const [ocupado, setOcupado] = useState<DestinoRelatorio | "rascunho" | null>(null);
  const [confirmar, setConfirmar] = useState(false);
  const [desligado, setDesligado] = useState(false);

  useEffect(() => {
    getRelatorioSprint(projectId, sprint).then(setDados)
      .catch((e) => { if (ritosDesligados(e)) setDesligado(true); else setErro((e as Error).message); });
  }, [projectId, sprint]);

  if (desligado) return null;
  const pode = !!dados?.pode_escrever;
  const falta = !dados || dados.pessoas.some((p) => !p.forte.trim() || !p.melhorar.trim());
  const mudar = (d: RelatorioSprint) => { setDados(d); setAviso(null); setConfirmar(false); };
  const mudarPessoa = (id: string, campo: Campo, v: string) =>
    mudar({ ...dados!, pessoas: dados!.pessoas.map((p) => (p.id === id ? { ...p, [campo]: v } : p)) });

  const salvar = async (enviar: DestinoRelatorio | null) => {
    if (!dados) return;
    setOcupado(enviar ?? "rascunho"); setErro(null); setAviso(null); setConfirmar(false);
    try {
      const r = await salvarRelatorioSprint(projectId, sprint, dados, enviar);
      const agora = new Date().toISOString();
      setDados({ ...dados, ...(enviar === "lideranca" ? { enviado_lideranca_em: agora } : enviar ? { enviado_operacional_em: agora } : {}) });
      setAviso(enviar === null ? "Rascunho salvo." : enviar === "lideranca" ? "Enviado para a liderança."
        : `Enviado para cada operacional.${r.sem_email.length ? ` Sem e-mail no cadastro, não recebe: ${r.sem_email.join(", ")}.` : ""}`);
      onSalvo?.();
    } catch (e) { setErro((e as Error).message); }
    setOcupado(null);
  };

  const rodape = !pode ? <Button onClick={onClose}>Fechar</Button> : confirmar ? (
    <>
      <span style={{ flex: "1 1 220px", fontSize: 13.5, color: ds.text2, alignSelf: "center" }}>Cada pessoa vai receber só o próprio relatório, com os números da sprint. Enviar?</span>
      <Button onClick={() => setConfirmar(false)}>Voltar</Button>
      <Button variant="primary" onClick={() => void salvar("operacional")}>Enviar agora</Button>
    </>
  ) : (
    <>
      <Button variant="ghost" disabled={!dados || !!ocupado} onClick={() => void salvar(null)}>{ocupado === "rascunho" ? "Salvando..." : "Salvar rascunho"}</Button>
      <Button variant={dados?.enviado_lideranca_em ? "secondary" : "primary"} disabled={!!ocupado || falta || !dados?.texto.trim()} onClick={() => void salvar("lideranca")}>
        {ocupado === "lideranca" ? "Enviando..." : "Enviar para a liderança"}
      </Button>
      <Button variant={dados?.enviado_lideranca_em ? "primary" : "secondary"} disabled={!!ocupado || falta || !dados?.avaliada || !dados.pessoas.length} onClick={() => setConfirmar(true)}
        title={dados && !dados.avaliada ? "Confirme a avaliação semanal antes" : undefined}>
        {ocupado === "operacional" ? "Enviando..." : "Enviar para o operacional"}
      </Button>
    </>
  );
  const enviado = (rotulo: string, em: string | null | undefined) => em ? `${rotulo}: ${quandoFoi({ inicio: em })}` : "";
  const envios = dados ? [enviado("Enviado para a liderança", dados.enviado_lideranca_em), enviado("Enviado para o operacional", dados.enviado_operacional_em)].filter(Boolean).join(" · ") : "";

  const bloco = (p: PessoaRelatorio) => (
    <section key={p.id} aria-label={p.nome} style={{ display: "flex", flexDirection: "column", gap: 14, paddingTop: 18, borderTop: `1px solid ${ds.border}` }}>
      <h3 style={{ margin: 0, fontSize: 15, fontWeight: 600, color: ds.white }}>{p.nome}</h3>
      <Indicadores itens={p.indicadores} />
      {pode ? CAMPOS.map((c) => (
        <Field key={c.campo} label={c.label} htmlFor={`rel-${p.id}-${c.campo}`} required={c.obrigatorio} hint={c.dica}>
          <Textarea id={`rel-${p.id}-${c.campo}`} rows={2} value={p[c.campo]} onChange={(e) => mudarPessoa(p.id, c.campo, e.target.value)} />
        </Field>
      )) : <Textos pessoa={p} />}
    </section>
  );
  return (
    <Modal title={`Relatório da Sprint ${sprint}`} width={680} onClose={() => { if (!ocupado) onClose(); }} footer={rodape}>
      <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
        {!dados && !erro && <p role="status" style={{ margin: 0, color: ds.muted }}>Carregando...</p>}
        {envios && <p style={{ margin: 0, fontSize: 13, color: ds.muted }}>{envios}. Mudou algo depois? Envie de novo.</p>}
        {dados && !pode && !dados.enviado_lideranca_em && <p style={{ margin: 0, color: ds.muted }}>O gerente ainda não enviou este relatório.</p>}
        {dados && pode && (
          <Field label="Boletim da sprint" htmlFor="rel-sprint" required hint="O que avançou, o que travou e o que precisa de decisão. Só a liderança lê.">
            <Textarea id="rel-sprint" rows={6} value={dados.texto} onChange={(e) => mudar({ ...dados, texto: e.target.value })} />
          </Field>
        )}
        {dados && !pode && dados.texto && <p style={{ margin: 0, fontSize: 14, lineHeight: 1.6, color: ds.text2, whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>{dados.texto}</p>}
        {dados && pode && !dados.avaliada && <p style={{ margin: 0, fontSize: 13, color: ds.muted }}>Os números de cada pessoa e o envio para o operacional entram depois de confirmar a avaliação semanal.</p>}
        {dados?.pessoas.map(bloco)}
        {aviso && <p role="status" style={{ margin: 0, fontSize: 13.5, color: ds.green }}>{aviso}</p>}
        {erro && <ErrorNotice>{erro}</ErrorNotice>}
      </div>
    </Modal>
  );
}

/** Leitura do que foi escrito sobre uma pessoa. */
export function Textos({ pessoa }: { pessoa: Partial<Record<Campo, string>> }) {
  return (
    <>
      {CAMPOS.filter((c) => pessoa[c.campo]).map((c) => (
        <div key={c.campo}>
          <div style={{ fontSize: 12.5, fontWeight: 600, color: ds.muted }}>{c.label}</div>
          <p style={{ margin: "4px 0 0", fontSize: 14, lineHeight: 1.6, color: ds.text2, whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>{pessoa[c.campo]}</p>
        </div>
      ))}
    </>
  );
}
