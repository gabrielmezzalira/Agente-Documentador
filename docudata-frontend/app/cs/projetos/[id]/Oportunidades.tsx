"use client";

import { useState, type CSSProperties, type ReactNode } from "react";
import { useSomenteLeitura } from "../../../components/AuthGuard";
import { Button, Chip } from "../../../components/ds";
import { csAgente, type CsContrato, type CsEstadoOportunidade, type CsOportunidade } from "../../../lib/api";
import { cardStyle, ds, type Tone } from "../../../lib/ds";
import type { Agente } from "./useAgente";
import { dataBr, momentoBr } from "./visaoCs";

const muted: CSSProperties = { fontSize: 13, color: ds.muted };
const PADRAO: Record<number, string> = { 1: "Padrão entre projetos", 2: "Dor resolvida pela metade", 3: "Risco não percebido", 4: "Pedido do cliente" };
const CONFIANCA = { alta: "Confiança alta", media: "Confiança média", baixa: "Confiança baixa" };
const TIPO: Record<CsOportunidade["tipo_sugerido"], string> = {
  projeto: "Projeto: nova frente", aditivo: "Aditivo: amplia o contrato atual", renovacao: "Renovação: estende por mais um período", retainer: "Retainer: acompanhamento contínuo", a_definir: "A definir",
};
const IMPACTADO: Record<CsOportunidade["impactados"][number], string> = { equipe_operacional: "Equipe operacional", departamento: "Departamento", decisor: "Decisor", empresa_toda: "Empresa toda" };
const ESTADO: Record<CsEstadoOportunidade, [string, Tone]> = {
  sugerida: ["Hipótese do agente", "amber"], validada: ["Validada pelo gerente", "violet"], confirmada: ["Confirmada pelo cliente", "green"], descartada: ["Descartada", "neutral"],
};
const MODALIDADE: Record<CsContrato["modalidade_escopo"], string> = {
  fechado: "Escopo fechado: há uma lista definida de entregas", aberto: "Escopo aberto: as entregas são combinadas ao longo do período", nao_identificado: "Não está claro se o escopo é aberto ou fechado",
};

/** Como o contrato, ou a descrição quando não há contrato, define o escopo, com o trecho que sustenta a leitura. */
export function ContratoDoProjeto({ agente }: { agente: Agente }) {
  const c = agente.dados?.oportunidades.contrato;
  if (!c) return null;
  const vigencia = c.vigencia_inicio || c.vigencia_fim
    ? [c.vigencia_inicio && `de ${dataBr(c.vigencia_inicio)}`, c.vigencia_fim && `até ${dataBr(c.vigencia_fim)}`].filter(Boolean).join(" ") : null;
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
      <span style={{ fontWeight: 600, color: ds.white }}>{c.fonte_tipo === "descricao_projeto" ? "Escopo pela descrição do projeto (sem contrato)" : "Contrato"}</span>
      <span style={{ color: ds.text2 }}>{MODALIDADE[c.modalidade_escopo]}.</span>
      {(vigencia || c.duracao_meses) && <span style={muted}>{[vigencia && `Vigência ${vigencia}`, c.duracao_meses && `${c.duracao_meses} ${c.duracao_meses === 1 ? "mês" : "meses"}`].filter(Boolean).join(" · ")}</span>}
      {c.trecho_evidencia && <span style={muted}>“{c.trecho_evidencia}”</span>}
    </div>
  );
}

function Campo({ nome, children }: { nome: string; children: ReactNode }) {
  return <div style={{ fontSize: 14, color: ds.text }}><b style={{ color: ds.white }}>{nome}:</b> {children}</div>;
}

function Item({ o, agente }: { o: CsOportunidade; agente: Agente }) {
  const somenteLeitura = useSomenteLeitura();
  const [aberta, setAberta] = useState(false);
  const [salvando, setSalvando] = useState(false);
  const [erro, setErro] = useState<string | null>(null);
  const [rotulo, tom] = ESTADO[o.estado];

  async function marcar(estado: CsEstadoOportunidade) {
    setSalvando(true);
    setErro(null);
    try {
      const nova = await csAgente.responderOportunidade(o.id, estado);
      agente.mudar((a) => ({ ...a, oportunidades: { ...a.oportunidades, itens: a.oportunidades.itens.map((x) => (x.id === o.id ? nova : x)) } }));
    } catch (e) { setErro((e as Error).message); }
    finally { setSalvando(false); }
  }

  return (
    <li style={{ display: "flex", flexDirection: "column", gap: 10, padding: "16px 0", borderTop: `1px solid ${ds.border}` }}>
      <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 8 }}>
        <span style={{ fontSize: 16, fontWeight: 600, color: ds.white }}>{o.titulo}</span>
        <Chip tone={tom} dot>{rotulo}</Chip>
      </div>
      <span style={muted}>{[PADRAO[o.padrao], CONFIANCA[o.confianca], o.origem === "pedido_do_cliente" && o.padrao !== 4 && "Dito pelo cliente"].filter(Boolean).join(" · ")}</span>
      <span style={{ fontSize: 14, color: ds.text }}>{o.oportunidade}</span>
      <Campo nome="Tipo sugerido">{TIPO[o.tipo_sugerido]}</Campo>
      {o.impactados.length > 0 && <Campo nome="Impacta">{o.impactados.map((i) => IMPACTADO[i]).join(", ")}{o.quem_impacta ? ` (${o.quem_impacta})` : ""}</Campo>}
      <Campo nome="Perguntar ao cliente">{o.pergunta_ao_cliente}</Campo>
      {aberta && (
        <div style={{ display: "flex", flexDirection: "column", gap: 10, padding: 16, borderRadius: 12, background: ds.surface2 }}>
          <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
            <b style={{ fontSize: 14, color: ds.white }}>O que está registrado</b>
            <ul style={{ margin: 0, paddingLeft: 18, display: "flex", flexDirection: "column", gap: 6 }}>
              {o.fatos.map((f, i) => (
                <li key={i} style={{ fontSize: 14, color: ds.text }}>
                  {f.texto}<div style={{ fontSize: 12, color: ds.muted }}>{f.fontes.map((x) => (x.data ? `${x.rotulo}, ${dataBr(x.data)}` : x.rotulo)).join(" | ")}</div>
                </li>
              ))}
            </ul>
          </div>
          <Campo nome="Interpretação do agente">{o.interpretacao}</Campo>
          <Campo nome="Dor">{o.dor}</Campo>
          <Campo nome="Ganho para o cliente">{o.ganho}</Campo>
        </div>
      )}
      <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
        <Button size="sm" aria-expanded={aberta} onClick={() => setAberta((v) => !v)}>{aberta ? "Ocultar base" : "Ver em que se baseia"}</Button>
        {!somenteLeitura && o.estado === "sugerida" && <Button size="sm" variant="primary" disabled={salvando} onClick={() => marcar("validada")}>Gerente validou</Button>}
        {!somenteLeitura && o.estado === "validada" && <Button size="sm" variant="primary" disabled={salvando} onClick={() => marcar("confirmada")}>Cliente confirmou</Button>}
        {!somenteLeitura && (o.estado === "descartada"
          ? <Button size="sm" variant="ghost" disabled={salvando} onClick={() => marcar("sugerida")}>Recuperar</Button>
          : <Button size="sm" variant="ghost" disabled={salvando} onClick={() => marcar("descartada")}>Descartar</Button>)}
      </div>
      {erro && <span role="alert" style={{ fontSize: 13, color: ds.red }}>{erro}</span>}
    </li>
  );
}

/** Hipóteses do agente a partir de todos os projetos do cliente. A lista é a mesma em qualquer projeto dele. */
export default function Oportunidades({ agente }: { agente: Agente }) {
  const [verDescartadas, setVerDescartadas] = useState(false);
  const d = agente.dados?.oportunidades;
  if (!d) return null;
  const vivas = d.itens.filter((o) => o.estado !== "descartada");
  const descartadas = d.itens.filter((o) => o.estado === "descartada");
  const varios = d.projetos.length > 1;
  const lista = (itens: CsOportunidade[]) => (
    <ul style={{ listStyle: "none", margin: 0, padding: 0 }}>{itens.map((o) => <Item key={o.id} o={o} agente={agente} />)}</ul>
  );
  return (
    <section aria-label="Oportunidades" style={{ ...cardStyle, padding: 24, display: "flex", flexDirection: "column", gap: 16, minWidth: 0 }}>
      <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
        <h2 style={{ fontSize: 18, fontWeight: 600, color: ds.white }}>Oportunidades</h2>
        <span style={muted}>
          {d.analisado_em ? `Analisado em ${momentoBr(d.analisado_em)}` : "O agente ainda não procurou"}{varios ? ` · cruza ${d.projetos.length} projetos: ${d.projetos.join(", ")}` : ""}
        </span>
      </div>
      {vivas.length > 0 ? lista(vivas) : d.analisado_em && <span style={{ fontSize: 14, color: ds.text2 }}>Nenhuma oportunidade com base suficiente nos registros.</span>}
      {d.lacunas.length > 0 && (
        <details>
          <summary style={{ cursor: "pointer", fontSize: 13, color: ds.text2 }}>O que falta para analisar melhor ({d.lacunas.length})</summary>
          <ul style={{ margin: "8px 0 0", paddingLeft: 18, fontSize: 13, color: ds.text2, display: "flex", flexDirection: "column", gap: 4 }}>{d.lacunas.map((l, i) => <li key={i}>{l}</li>)}</ul>
        </details>
      )}
      {descartadas.length > 0 && (
        <>
          <Button size="sm" variant="ghost" aria-expanded={verDescartadas} style={{ alignSelf: "flex-start" }} onClick={() => setVerDescartadas((v) => !v)}>
            {verDescartadas ? "Ocultar descartadas" : `Ver descartadas (${descartadas.length})`}
          </Button>
          {verDescartadas && lista(descartadas)}
        </>
      )}
    </section>
  );
}
