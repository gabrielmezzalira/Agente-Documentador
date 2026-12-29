import { Button, Input } from "../components/ds";
import { ds, labelStyle } from "../lib/ds";
import type { PassoChecklist } from "../lib/api";

// Mesmos limites de routers/backlog.py.
const MAX_PASSOS = 50;
const MAX_TEXTO = 300;

/** Checklist em edição: `novo` é o texto digitado que ainda não virou passo. */
export interface RascunhoChecklist { passos: PassoChecklist[]; novo: string }

export const CHECKLIST_VAZIO: RascunhoChecklist = { passos: [], novo: "" };

/** O que será salvo: sem passos em branco e com o texto que ficou digitado no campo. */
export function passosDoRascunho({ passos, novo }: RascunhoChecklist): PassoChecklist[] {
  return [...passos, { texto: novo, done: false }]
    .map((p) => ({ texto: p.texto.trim(), done: p.done }))
    .filter((p) => p.texto);
}

export function mesmoChecklist(a: PassoChecklist[], b: PassoChecklist[]): boolean {
  return a.length === b.length && a.every((p, n) => p.texto === b[n].texto && p.done === b[n].done);
}

export function ChecklistEditor({ rascunho, onChange }: { rascunho: RascunhoChecklist; onChange: (r: RascunhoChecklist) => void }) {
  const { passos, novo } = rascunho;
  // O texto ainda no campo também vira passo ao salvar, então conta para o limite.
  const cheio = passos.length >= MAX_PASSOS;
  const trocar = (n: number, campos: Partial<PassoChecklist>) =>
    onChange({ passos: passos.map((p, i) => (i === n ? { ...p, ...campos } : p)), novo });
  const adicionar = () => { if (novo.trim() && !cheio) onChange({ passos: passosDoRascunho(rascunho), novo: "" }); };

  return (
    <div role="group" aria-label="Checklist" style={{ display: "flex", flexDirection: "column", gap: 8 }}>
      <span style={labelStyle}>Checklist</span>
      {passos.map((p, n) => (
        <div key={n} style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <input type="checkbox" aria-label={`Passo ${n + 1} feito`} checked={p.done} onChange={(e) => trocar(n, { done: e.target.checked })} />
          <Input aria-label={`Passo ${n + 1}`} value={p.texto} maxLength={MAX_TEXTO} onChange={(e) => trocar(n, { texto: e.target.value })} style={{ height: 34, flex: 1, minWidth: 0, fontSize: 13 }} />
          <button
            type="button" aria-label={`Remover passo ${n + 1}`} title="Remover"
            onClick={() => onChange({ passos: passos.filter((_, i) => i !== n), novo })}
            style={{ background: "none", border: "none", cursor: "pointer", color: ds.red, fontSize: 16, padding: "0 4px" }}
          >
            ×
          </button>
        </div>
      ))}
      {cheio ? (
        <span style={{ fontSize: 12.5, color: ds.muted }}>Limite de {MAX_PASSOS} passos.</span>
      ) : (
        <div style={{ display: "flex", gap: 8 }}>
          <Input
            aria-label="Novo passo do checklist" placeholder="Novo passo" value={novo} maxLength={MAX_TEXTO}
            onChange={(e) => onChange({ passos, novo: e.target.value })}
            onKeyDown={(e) => { if (e.key === "Enter" && novo.trim()) { e.preventDefault(); adicionar(); } }}
            style={{ height: 34, flex: 1, minWidth: 0, fontSize: 13 }}
          />
          <Button type="button" variant="secondary" size="sm" aria-label="Adicionar passo" disabled={!novo.trim()} onClick={adicionar}>+</Button>
        </div>
      )}
    </div>
  );
}

/** Passos no card fechado: marcar salva na hora. */
export function ChecklistDoCard({ passos, onMarcar }: { passos: PassoChecklist[]; onMarcar: (n: number) => void }) {
  return (
    <div role="group" aria-label="Checklist" style={{ display: "flex", flexDirection: "column", gap: 6 }}>
      {passos.map((p, n) => (
        <label key={n} style={{ display: "flex", alignItems: "flex-start", gap: 8, cursor: "pointer", fontSize: 13, lineHeight: 1.45 }}>
          <input type="checkbox" checked={p.done} onChange={() => onMarcar(n)} style={{ marginTop: 3, flexShrink: 0 }} />
          <span style={{ minWidth: 0, overflowWrap: "anywhere", color: p.done ? ds.muted : ds.text, textDecoration: p.done ? "line-through" : "none" }}>{p.texto}</span>
        </label>
      ))}
    </div>
  );
}
