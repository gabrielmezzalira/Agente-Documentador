"use client";

import type { CamposOportunidade } from "../../lib/api";
import { ds } from "../../lib/ds";
import { Field, Input, Textarea } from "../ds";
import { CURTO, curto, IMPACTADOS, TIPOS } from "./comum";

export const VAZIO: CamposOportunidade = { titulo: "", dor: "", ganho: "", impactados: [], quem_impacta: "", cliente_falou: false, tipo: null };

export const incompleto = (c: CamposOportunidade, podeNaoSaber: boolean): boolean =>
  curto(c.dor) || curto(c.ganho) || !c.titulo.trim() || !c.impactados.length || !c.tipo || (c.tipo === "a_definir" && !podeNaoSaber);

function Opcoes<T extends string>({ rotulo, opcoes, ligado, onUsar, obrigatorio, erro, dica }: {
  rotulo: string; opcoes: readonly (readonly [T, string, ...unknown[]])[]; ligado: (v: T) => boolean; onUsar: (v: T) => void; obrigatorio?: boolean; erro?: string | null; dica?: string;
}) {
  return (
    <div role="group" aria-label={rotulo}>
      <Field label={rotulo} required={obrigatorio} error={erro} hint={dica}>
        <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
          {opcoes.map(([v, nome]) => {
            const on = ligado(v);
            return (
              <button key={v} type="button" aria-pressed={on} onClick={() => onUsar(v)}
                style={{ minHeight: 40, padding: "0 14px", borderRadius: 10, font: "inherit", fontSize: 14, fontWeight: on ? 600 : 500, cursor: "pointer", background: on ? ds.greenSoft : "transparent", color: on ? ds.green : ds.text2, border: `1px solid ${on ? ds.greenLine : ds.borderStrong}` }}>
                {nome}
              </button>
            );
          })}
        </div>
      </Field>
    </div>
  );
}

/** Os campos que uma pessoa preenche, no registro e na validação. `conferir` só liga ao enviar. */
export default function Campos({ valor: c, onMudar, conferir, podeNaoSaber = false, prefixo }: {
  valor: CamposOportunidade; onMudar: (c: CamposOportunidade) => void; conferir: boolean; podeNaoSaber?: boolean; prefixo: string;
}) {
  const mudar = (x: Partial<CamposOportunidade>) => onMudar({ ...c, ...x });
  const semTipo = !c.tipo || (c.tipo === "a_definir" && !podeNaoSaber);
  const tipos = podeNaoSaber ? [...TIPOS, ["a_definir", "Ainda não sei", "O gerente define ao validar."] as const] : TIPOS;
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
      <Field label="Qual é a dor do cliente?" htmlFor={`${prefixo}-dor`} required error={conferir && curto(c.dor) ? CURTO : null}>
        <Textarea id={`${prefixo}-dor`} rows={3} maxLength={2000} value={c.dor} onChange={(e) => mudar({ dor: e.target.value })} placeholder="O que acontece hoje, com que frequência e o que isso atrapalha?" />
      </Field>
      <Field label="O que o negócio ganha se isso for resolvido?" htmlFor={`${prefixo}-ganho`} required error={conferir && curto(c.ganho) ? CURTO : null}>
        <Textarea id={`${prefixo}-ganho`} rows={3} maxLength={2000} value={c.ganho} onChange={(e) => mudar({ ganho: e.target.value })} placeholder="Tempo, dinheiro, menos risco ou uma decisão melhor. Explique como." />
      </Field>
      <Opcoes rotulo="Quem é impactado? Pode marcar mais de um" obrigatorio opcoes={IMPACTADOS} ligado={(v) => c.impactados.includes(v)}
        onUsar={(v) => mudar({ impactados: c.impactados.includes(v) ? c.impactados.filter((x) => x !== v) : [...c.impactados, v] })}
        erro={conferir && !c.impactados.length ? "Marque quem é impactado." : null} />
      <Field label="Quem, exatamente?" htmlFor={`${prefixo}-quem`}>
        <Input id={`${prefixo}-quem`} maxLength={200} value={c.quem_impacta ?? ""} onChange={(e) => mudar({ quem_impacta: e.target.value })} placeholder="Ex.: diretoria financeira, analistas do PMO" />
      </Field>
      <Opcoes rotulo="Tipo da oportunidade" obrigatorio opcoes={tipos} ligado={(v) => c.tipo === v} onUsar={(v) => mudar({ tipo: v })}
        erro={conferir && semTipo ? "Defina o tipo." : null} dica={tipos.find(([v]) => v === c.tipo)?.[2] ?? "Escolha o que mais se aproxima."} />
      <Field label="Título curto" htmlFor={`${prefixo}-titulo`} required error={conferir && !c.titulo.trim() ? "Dê um título." : null}>
        <Input id={`${prefixo}-titulo`} maxLength={120} value={c.titulo} onChange={(e) => mudar({ titulo: e.target.value })} placeholder="Ex.: Login único para os sistemas" />
      </Field>
      <label style={{ display: "flex", alignItems: "center", gap: 10, minHeight: 40, fontSize: 14, color: ds.text, cursor: "pointer" }}>
        <input type="checkbox" checked={c.cliente_falou} onChange={(e) => mudar({ cliente_falou: e.target.checked })} style={{ width: 18, height: 18, accentColor: "var(--ds-green)" }} />
        O próprio cliente falou sobre isso
      </label>
    </div>
  );
}
