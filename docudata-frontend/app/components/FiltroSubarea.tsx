"use client";

import { SegmentedControl } from "./ds";
import type { Area, Escopo } from "../lib/filtrosDashboard";

const ESCOPOS: { value: Escopo; label: string }[] = [
  { value: "citi", label: "CITi" },
  { value: "pta", label: "PTA" },
];

const AREAS: { value: Area; label: string }[] = [
  { value: "todos", label: "Todos" },
  { value: "dados", label: "Tech" },
  { value: "dev", label: "Produto" },
];

/** CITi/PTA e, dentro do CITi, a subárea. Quem não vê a PTA fica só com a subárea. */
export default function FiltroSubarea({ escopo, onEscopo, area, onArea, semPta, rotuloEscopo = "Escopo" }: {
  escopo: Escopo;
  onEscopo: (e: Escopo) => void;
  area: Area;
  onArea: (a: Area) => void;
  semPta: boolean;
  rotuloEscopo?: string;
}) {
  return (
    <div className="ds-filtro-seg">
      {!semPta && <SegmentedControl label={rotuloEscopo} options={ESCOPOS} value={escopo} onChange={onEscopo} />}
      {escopo !== "pta" && <SegmentedControl label="Subárea" options={AREAS} value={area} onChange={onArea} />}
    </div>
  );
}
