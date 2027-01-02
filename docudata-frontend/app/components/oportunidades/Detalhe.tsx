"use client";

import { useState, type ReactNode } from "react";
import { oportunidadesApi, type CamposOportunidade, type Oportunidade } from "../../lib/api";
import { ds } from "../../lib/ds";
import { Button, Chip, Drawer, Field, Input, Textarea } from "../ds";
import Campos, { incompleto } from "./Campos";
import { dataCurta, ESTADOS, ETAPAS, lerValor, nomesImpactados, nomeTipo, origem, PADRAO } from "./comum";

function Leitura({ nome, children }: { nome: string; children: ReactNode }) {
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
      <span style={{ fontSize: 13, fontWeight: 500, color: ds.text2 }}>{nome}</span>
      <div style={{ fontSize: 15, lineHeight: 1.55, color: ds.text, overflowWrap: "anywhere" }}>{children}</div>
    </div>
  );
}

/** "Abrir documento" ao lado da fonte. Só aparece quando a fonte tem um documento guardado. */
function AbrirFonte({ oportunidadeId, referencia, rotulo }: { oportunidadeId: string; referencia: string; rotulo: string }) {
  const [abrindo, setAbrindo] = useState(false);
  const [erro, setErro] = useState<string | null>(null);

  async function abrir() {
    setAbrindo(true);
    setErro(null);
    const aba = window.open("", "_blank"); // antes de buscar: depois, o navegador bloqueia a aba
    try {
      const { blob, nome, abre } = await oportunidadesApi.fonte(oportunidadeId, referencia);
      const url = URL.createObjectURL(blob);
      if (abre && aba) { aba.opener = null; aba.location.href = url; }
      else {
        aba?.close();
        Object.assign(document.createElement("a"), { href: url, download: nome }).click();
      }
      setTimeout(() => URL.revokeObjectURL(url), 60_000);
    } catch (e) {
      aba?.close();
      setErro((e as Error).message);
    } finally {
      setAbrindo(false);
    }
  }
  return (
    <>
      <button type="button" onClick={abrir} disabled={abrindo} aria-label={`Abrir documento: ${rotulo}`}
        style={{ border: 0, background: "none", padding: "2px 0", font: "inherit", fontSize: 12.5, fontWeight: 600, color: ds.green, cursor: "pointer" }}>{abrindo ? "Abrindo…" : "Abrir documento"}</button>
      {erro && <span role="alert" style={{ color: ds.red }}>{erro}</span>}
    </>
  );
}

function PorQue({ o }: { o: Oportunidade }) {
  if (!o.fatos?.length) return null;
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 10, padding: "16px 18px", borderRadius: 12, background: ds.violetSoft }}>
      <span style={{ fontSize: 13, fontWeight: 600, color: ds.violet }}>Por que o agente sugeriu{o.padrao ? `: ${PADRAO[o.padrao]}` : ""}</span>
      {o.fatos.map((f, i) => (
        <div key={i} style={{ fontSize: 14, color: ds.text }}>
          {f.texto}
          {f.fontes.map((x, j) => (
            <div key={j} style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: "2px 10px", fontSize: 12.5, color: ds.text2 }}>
              <span>Fonte: {[x.rotulo, x.tipo, x.data && dataCurta(x.data)].filter(Boolean).join(" · ")}</span>
              {x.ref && <AbrirFonte oportunidadeId={o.id} referencia={x.ref} rotulo={x.rotulo} />}
            </div>
          ))}
        </div>
      ))}
      {o.interpretacao && <div style={{ fontSize: 14, color: ds.text, paddingTop: 10, borderTop: `1px solid ${ds.violetLine}` }}><b>Interpretação:</b> {o.interpretacao}</div>}
    </div>
  );
}

/** Painel lateral com uma oportunidade. O que dá para fazer vem do servidor (`pode_validar`, `pode_conduzir`, `pode_recuperar`). */
export default function Detalhe({ o, onMudou, onClose, onVoltar }: { o: Oportunidade; onMudou: (o: Oportunidade, aviso: string) => void; onClose: () => void; onVoltar?: () => void }) {
  const [campos, setCampos] = useState<CamposOportunidade>({
    titulo: o.titulo, dor: o.dor, ganho: o.ganho, impactados: o.impactados, quem_impacta: o.quem_impacta ?? "", cliente_falou: o.cliente_falou,
    tipo: o.tipo ?? (o.tipo_sugerido === "a_definir" ? null : o.tipo_sugerido),
  });
  const [conferir, setConferir] = useState(false);
  const [estado, setEstado] = useState(o.estado);
  const [passo, setPasso] = useState(o.proximo_passo ?? "");
  const [prazo, setPrazo] = useState(o.prazo ?? "");
  const [valor, setValor] = useState(o.valor_fechado == null ? "" : o.valor_fechado.toLocaleString("pt-BR", { minimumFractionDigits: 2 }));
  const [motivo, setMotivo] = useState<string | null>(null);
  const [ocupado, setOcupado] = useState(false);
  const [erro, setErro] = useState<string | null>(null);
  const valorLido = lerValor(valor);

  async function fazer(acao: () => Promise<Oportunidade>, aviso: string) {
    setOcupado(true);
    setErro(null);
    try {
      onMudou(await acao(), aviso);
      (onVoltar ?? onClose)();
    } catch (e) {
      setErro((e as Error).message);
      setOcupado(false);
    }
  }

  function validar() {
    setConferir(true);
    if (!incompleto(campos, false)) void fazer(() => oportunidadesApi.validar(o, campos), "Oportunidade validada. Já aparece para o CS.");
  }
  function salvar() {
    if (estado === "negociacao" && valorLido === undefined) { setErro("Escreva o valor só com números, como 12.500,00."); return; }
    void fazer(() => oportunidadesApi.conduzir(o, {
      estado: estado as (typeof ETAPAS)[number], proximo_passo: passo, prazo: prazo || null, ...(estado === "negociacao" ? { valor_fechado: valorLido } : {}),
    }), "Alterações salvas.");
  }
  function descartar() {
    if (motivo === null) { setMotivo(""); return; }
    if (!motivo.trim()) { setErro("Diga por que está descartando."); return; }
    void fazer(() => oportunidadesApi.descartar(o, motivo), "Oportunidade descartada. O agente não sugere de novo.");
  }

  const podeDescartar = o.pode_validar || o.pode_conduzir;
  const [nomeEstado, tom] = ESTADOS[o.estado];
  return (
    <Drawer title={o.titulo} onClose={onClose}
      header={
        <div style={{ display: "flex", flexDirection: "column", alignItems: "flex-start", gap: 8, paddingBottom: 16 }}>
          {onVoltar && <button type="button" onClick={onVoltar} style={{ border: 0, background: "none", padding: "4px 0", font: "inherit", fontSize: 13, color: ds.green, cursor: "pointer" }}>‹ Voltar à lista</button>}
          <span style={{ fontSize: 20, lineHeight: 1.25, fontWeight: 600, color: ds.white }}>{o.titulo}</span>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}><Chip tone={tom} dot>{nomeEstado}</Chip><Chip>{origem(o)}</Chip></div>
          {(o.projetos?.length ?? 0) > 1 && <span style={{ fontSize: 13, color: ds.muted }}>Vale para {o.projetos!.length} projetos do cliente: {o.projetos!.join(", ")}</span>}
        </div>
      }
      footer={podeDescartar || o.pode_recuperar ? (
        <>
          {/* No rodapé, para aparecer mesmo com o painel rolado. */}
          {(erro || (conferir && incompleto(campos, false))) && <span role="alert" style={{ flex: "1 1 200px", alignSelf: "center", fontSize: 13, color: ds.red }}>{erro ?? "Complete os campos marcados para validar."}</span>}
          {podeDescartar && <Button variant="danger" disabled={ocupado} onClick={descartar}>{motivo === null ? "Descartar" : "Confirmar descarte"}</Button>}
          {o.pode_validar && <Button variant="primary" disabled={ocupado} onClick={validar}>Validar e enviar ao CS</Button>}
          {o.pode_conduzir && <Button variant="primary" disabled={ocupado} onClick={salvar}>Salvar</Button>}
          {o.pode_recuperar && <Button disabled={ocupado} onClick={() => fazer(() => oportunidadesApi.recuperar(o), "Oportunidade recuperada.")}>Recuperar</Button>}
        </>
      ) : undefined}>
      <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
        {o.motivo_descarte && <div style={{ padding: "14px 18px", borderRadius: 12, background: ds.redSoft, color: ds.text }}><b style={{ color: ds.red }}>Motivo do descarte:</b> {o.motivo_descarte}</div>}

        {o.pode_conduzir && (
          <>
            <div role="group" aria-label="Status" style={{ display: "flex", flexDirection: "column", gap: 2 }}>
              <span style={{ fontSize: 13, fontWeight: 500, color: ds.text2, marginBottom: 4 }}>Status</span>
              {ETAPAS.map((e, i) => {
                const atual = estado === e, feita = ETAPAS.indexOf(estado as (typeof ETAPAS)[number]) > i;
                return (
                  <button key={e} type="button" aria-pressed={atual} onClick={() => setEstado(e)}
                    style={{ display: "flex", alignItems: "center", gap: 12, minHeight: 42, padding: "0 12px", border: 0, borderRadius: 10, background: atual ? ds.greenSoft : "transparent", color: atual ? ds.green : feita ? ds.text : ds.muted, font: "inherit", fontSize: 14, fontWeight: atual ? 600 : 500, textAlign: "left", cursor: "pointer" }}>
                    <span aria-hidden style={{ width: 20, height: 20, boxSizing: "border-box", borderRadius: "50%", border: `2px solid ${atual || feita ? ds.green : ds.borderStrong}`, background: feita ? ds.green : "transparent", color: "var(--ds-surface)", fontSize: 12, lineHeight: "16px", textAlign: "center" }}>{feita ? "✓" : ""}</span>
                    {ESTADOS[e][0]}
                  </button>
                );
              })}
            </div>
            <div style={{ display: "flex", flexWrap: "wrap", gap: 14 }}>
              <div style={{ flex: "2 1 240px" }}><Field label="Próximo passo" htmlFor="op-passo"><Input id="op-passo" maxLength={300} value={passo} onChange={(e) => setPasso(e.target.value)} placeholder="Ex.: levar à próxima call" /></Field></div>
              <div style={{ flex: "1 1 150px" }}><Field label="Até quando" htmlFor="op-prazo"><Input id="op-prazo" type="date" value={prazo} onChange={(e) => setPrazo(e.target.value)} /></Field></div>
            </div>
            {estado === "negociacao" && (
              <Field label="Valor fechado, quando houver (R$)" htmlFor="op-valor"><Input id="op-valor" inputMode="decimal" value={valor} onChange={(e) => setValor(e.target.value)} placeholder="Ex.: 12.500,00" /></Field>
            )}
          </>
        )}

        <PorQue o={o} />
        {o.pode_validar ? (
          <>
            {o.tipo_sugerido && o.tipo_sugerido !== "a_definir" && (
              <span style={{ fontSize: 13, color: ds.text2 }}>Tipo sugerido {o.origem === "agente" ? "pelo agente" : "por quem registrou"}: <b>{nomeTipo(o.tipo_sugerido)}</b>. Você pode mudar.</span>
            )}
            <Campos valor={campos} onMudar={setCampos} conferir={conferir} prefixo="val" />
          </>
        ) : (
          <>
            <Leitura nome="Dor do cliente">{o.dor}</Leitura>
            <Leitura nome="O que o negócio ganha">{o.ganho || "Ainda não preenchido"}</Leitura>
            <Leitura nome="Quem é impactado">{nomesImpactados(o)}</Leitura>
            <Leitura nome="Tipo">{nomeTipo(o.tipo ?? o.tipo_sugerido)}{o.tipo && o.tipo_sugerido && o.tipo_sugerido !== "a_definir" && o.tipo !== o.tipo_sugerido ? ` (sugerido: ${nomeTipo(o.tipo_sugerido)})` : ""}</Leitura>
          </>
        )}
        {o.oportunidade && <Leitura nome="O que o agente propõe">{o.oportunidade}</Leitura>}
        {o.pergunta_ao_cliente && <Leitura nome="Pergunta para confirmar com o cliente">“{o.pergunta_ao_cliente}”</Leitura>}
        {(o.historico?.length ?? 0) > 0 && (
          <Leitura nome="Histórico">
            <ul style={{ listStyle: "none", margin: 0, padding: 0, fontSize: 13, color: ds.text2 }}>
              {o.historico!.map((h, i) => <li key={i}>{dataCurta(h.em)} · {ESTADOS[h.para][0]}{h.por ? ` · ${h.por}` : o.origem === "agente" && i === 0 ? " · agente" : ""}</li>)}
            </ul>
          </Leitura>
        )}
        {motivo !== null && (
          <Field label="Por que descartar?" htmlFor="op-motivo" required>
            <Textarea id="op-motivo" autoFocus rows={2} maxLength={1000} value={motivo} onChange={(e) => setMotivo(e.target.value)} placeholder="Ex.: cabe no período atual do contrato" />
          </Field>
        )}
      </div>
    </Drawer>
  );
}
