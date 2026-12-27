"use client";
// Mover um card sem arrastar. O arrasto do navegador não funciona com o dedo, então estes controles
// aparecem só em telas de toque ou estreitas (classe ds-mover, em globals.css); com mouse, segue o arrasto.
import { Select } from "./ds";
import { ds } from "../lib/ds";

const BOTAO = {
  width: 44, height: 44, flex: "none", borderRadius: 10, border: `1px solid ${ds.border}`, background: "transparent",
  color: ds.text2, fontFamily: "inherit", fontSize: 16, cursor: "pointer",
} as const;

export default function MoverCard<T extends string>({ titulo, coluna, colunas, onMover, onSubir, onDescer }: {
  titulo: string;
  coluna: T;
  colunas: { id: T; label: string }[];
  onMover: (destino: T) => void;
  /** Trocar de posição na própria coluna. Sem as duas, a coluna não tem ordem para mudar. */
  onSubir?: () => void;
  onDescer?: () => void;
}) {
  return (
    <div className="ds-mover" role="group" aria-label={`Mover ${titulo}`}>
      <Select aria-label={`Coluna de ${titulo}`} value={coluna} onChange={(e) => onMover(e.target.value as T)} style={{ height: 44, flex: 1, minWidth: 0, width: "auto" }}>
        {colunas.map((c) => <option key={c.id} value={c.id}>{c.label}</option>)}
      </Select>
      {(onSubir || onDescer) && (
        <>
          <button type="button" className="ds-btn" aria-label={`Subir ${titulo}`} disabled={!onSubir} onClick={onSubir} style={BOTAO}>↑</button>
          <button type="button" className="ds-btn" aria-label={`Descer ${titulo}`} disabled={!onDescer} onClick={onDescer} style={BOTAO}>↓</button>
        </>
      )}
    </div>
  );
}
