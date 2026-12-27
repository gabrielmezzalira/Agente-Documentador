"use client";

import { useId } from "react";
import { Field, Select } from "./ds";
import type { Opcao } from "../lib/filtrosDashboard";

export interface Seletor {
  rotulo: string;
  valor: string;
  opcoes: Opcao[];
  onChange: (valor: string) => void;
  todos?: string;
  disabled?: boolean;
}

/** Linha de seletores dos dashboards; no celular, um por linha. */
export default function SeletoresFiltro({ seletores }: { seletores: Seletor[] }) {
  const id = useId();
  return (
    <div className="ds-filtros">
      {seletores.map((s, i) => (
        <Field key={s.rotulo} label={s.rotulo} htmlFor={`${id}-${i}`}>
          <Select id={`${id}-${i}`} value={s.valor} disabled={s.disabled} onChange={(e) => s.onChange(e.target.value)} style={{ height: 44, fontSize: 13.5 }}>
            <option value="">{s.todos ?? "Todos"}</option>
            {s.opcoes.map((o) => <option key={o.valor} value={o.valor}>{o.rotulo}</option>)}
          </Select>
        </Field>
      ))}
    </div>
  );
}
