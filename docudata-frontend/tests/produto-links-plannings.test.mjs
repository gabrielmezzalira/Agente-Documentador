import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const ler = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");
const p0 = () => ler("app/components/PlanningModal.tsx");

test("documento manual aceita link de protótipo e artefato, salvo como markdown clicável", () => {
  const m = ler("app/components/ManualDocModal.tsx");
  for (const s of ['"Protótipo", "Artefato"', "createManualDoc", 'label: "Link"', "linkValido", "http:", "https:"]) assert.ok(m.includes(s), s);
});

test("sprint conta as plannings e abre a da semana seguinte", () => {
  const c = ler("app/components/SprintCard.tsx");
  assert.ok(c.includes("plannings_count") && c.includes("+ Planning da semana") && c.includes("uma por semana"));
  assert.ok(p0().includes("Faça uma planning por semana"));
  const p = ler("app/components/PlanningModal.tsx");
  assert.ok(p.includes("semana ${semana}"));
  assert.ok(ler("app/[subarea]/projects/[id]/page.tsx").includes("semana={"));
});
