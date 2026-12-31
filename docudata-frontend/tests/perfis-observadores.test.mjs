import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";

const ler = (p) => readFileSync(new URL(`../app/${p}`, import.meta.url), "utf8").replaceAll("\r\n", "\n");
const CARGOS = ler("lib/cargos.ts");
// As funções de cargo rodam de verdade: tira só os tipos do TypeScript.
const cargos = new Function(`${CARGOS.replace(/^import .*$/m, "").replaceAll("export const", "const").replaceAll("(cargo?: Cargo)", "(cargo)")}
  return { ehDiretoria, ehObservador, veLideranca, podeGerir };`)();

test("cada cargo cai no grupo certo", () => {
  const de = (f) => ["owner", "lider", "gerente", "operacional", "cto", "coo", "operacoes"].filter(cargos[f]);
  assert.deepEqual(de("veLideranca"), ["owner", "lider", "cto", "coo"]);
  assert.deepEqual(de("podeGerir"), ["owner", "lider", "gerente"]);
  assert.deepEqual(de("ehObservador"), ["cto", "coo", "operacoes"]);
  assert.deepEqual(de("ehDiretoria"), ["cto", "coo"]);
});

test("nenhuma tela trata 'não é operacional' como gestão", () => {
  const raiz = new URL("../app/", import.meta.url);
  const arquivos = readdirSync(raiz, { recursive: true }).map((p) => String(p).replaceAll("\\", "/")).filter((p) => /\.tsx?$/.test(p));
  for (const p of arquivos) assert.doesNotMatch(ler(p), /cargo !== "operacional"/, p);
});

test("menu: sem aba Operações, nomes dos cargos e PTA fora para observadores", () => {
  const nav = ler("components/shell/navItems.ts");
  assert.doesNotMatch(nav, /\/operacoes/);
  for (const s of ['cto: "CTO"', 'coo: "COO"', 'operacoes: "Operações"']) assert.ok(nav.includes(s), s);
  assert.match(nav, /s\.slug !== "pta" \|\| !ehObservador\(cargo\)/);
  assert.match(ler("components/shell/AreaSwitch.tsx"), /subareasDe\(/);
  assert.match(ler("[subarea]/GuardaObservador.tsx"), /useSomenteLeitura\(\)/);
});

test("observador não vê botões de escrita", () => {
  for (const p of [
    "components/TasksKanbanTab.tsx", "components/EscopoTab.tsx", "components/docs/DocRow.tsx",
    "components/painel/SprintKanbanBoard.tsx", "components/painel/IndicadoresCards.tsx", "classificador/page.tsx",
    "cs/projetos/[id]/page.tsx", "cs/projetos/[id]/DocumentosCs.tsx",
  ]) assert.match(ler(p), /useSomenteLeitura\(\)/, p);
  assert.match(ler("components/SprintCard.tsx"), /somenteLeitura = ehObservador\(cargo\)/);
  assert.match(ler("avaliacoes/page.tsx"), /!somenteLeitura && <button.*setEditando/);
  assert.match(ler("settings/page.tsx"), /somenteLeitura \? null : showForm/);
  assert.match(ler("[subarea]/projects/[id]/page.tsx"), /ehObservador\(cargo\)/);
});

test("projeto: Operações não tem Agenda e ganha painel, escopo e métricas", () => {
  const p = ler("[subarea]/projects/[id]/page.tsx");
  assert.match(p, /a !== "agenda"\)\.concat\("painel", "escopo", "metricas"\)/);
  assert.match(p, /a !== "p_agenda"\)\.concat\("p_visao", "escopo", "metricas"\)/);
});

test("Pessoas: busca por nome e cargos novos; agenda cita CTO e COO", () => {
  const p = ler("pessoas/page.tsx");
  assert.ok(p.includes('aria-label="Buscar pessoa pelo nome"'));
  for (const s of ['valor: "cto"', 'valor: "coo"', 'valor: "operacoes"']) assert.ok(p.includes(s), s);
  assert.ok(ler("components/agenda/ContaGoogle.tsx").includes("líderes, CTO, COO e owners"));
});
