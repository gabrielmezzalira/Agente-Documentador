import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const ler = (p) => readFileSync(new URL(p, import.meta.url), "utf-8");
const CATALOGO = ler("../app/components/conquistas/catalogo.ts");
const PERFIL = ler("../app/perfil/page.tsx");
const SERVIDOR = ler("../../docudata-backend/services/conquistas.py");
const LISTA = ler("../../TROFEUS-E-MEDALHAS.md");

const doServidor = [...SERVIDOR.matchAll(/_peca\("([\w-]+)"/g)].map((m) => m[1]);
const pecas = CATALOGO.slice(CATALOGO.indexOf("export const PECAS"), CATALOGO.indexOf("/** O que mostrar"));
const doCatalogo = [...pecas.matchAll(/^ {2}"?([\w-]+)"?: \{/gm)].map((m) => m[1]);
const niveisDe = (id) => {
  const bloco = pecas.slice(pecas.search(new RegExp(`^ {2}"?${id}"?: \\{`, "m")));
  return [...bloco.slice(0, bloco.search(/\},\r?\n {2}"?[\w-]+"?: \{|\r?\n\};/)).matchAll(/valor: (\d+)/g)].map((m) => Number(m[1]));
};

test("servidor e tela conhecem as mesmas 11 peças", () => {
  assert.equal(doServidor.length, 11);
  assert.deepEqual([...doCatalogo].sort(), [...doServidor].sort());
});

test("os níveis da tela são os do servidor", () => {
  for (const [id, constante] of [["entregas", "NIVEIS_ENTREGAS"], ["task-limpa", "NIVEIS_TASK_LIMPA"], ["top-performance", "NIVEIS_TOP"]]) {
    const servidor = SERVIDOR.match(new RegExp(`${constante} = \\(([^)]+)\\)`))[1].split(",").map(Number);
    assert.deepEqual(niveisDe(id), servidor, id);
  }
});

test("a lista de desenhos traz os 18 arquivos que a tela procura", () => {
  const esperados = doCatalogo.flatMap((id) => { const n = niveisDe(id); return n.length ? n.map((v) => `${id}-${v}.svg`) : [`${id}.svg`]; });
  const naLista = new Set([...LISTA.matchAll(/`([\w-]+\.svg)`/g)].map((m) => m[1]));
  assert.equal(esperados.length, 18);
  assert.deepEqual([...naLista].sort(), esperados.sort());
});

test("Certificados aparece bloqueado, em breve", () => {
  assert.match(PERFIL, /label: "Certificados · em breve", disabled: true/);
  assert.match(ler("../app/components/ds/SegmentedControl.tsx"), /disabled=\{o\.disabled\}/);
});

test("sem a conta do CITi, o perfil só convida a conectar", () => {
  assert.match(PERFIL, /perfil\.liberado\s*\? <Conquistas/);
});

test("o gerente marca tech lead e builder no squad", () => {
  const pagina = ler("../app/[subarea]/projects/[id]/page.tsx");
  assert.match(pagina, /campo: "tech_lead", label: "Tech lead"/);
  assert.match(pagina, /campo: "builder_experiente", label: "Builder experiente"/);
});
