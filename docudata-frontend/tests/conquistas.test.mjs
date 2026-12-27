import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";

const ler = (p) => readFileSync(new URL(p, import.meta.url), "utf-8");
const CATALOGO = ler("../app/components/conquistas/catalogo.ts");
const PERFIL = ler("../app/perfil/page.tsx");
const SERVIDOR = ler("../../docudata-backend/services/conquistas.py");
const LISTA = ler("../../TROFEUS-E-MEDALHAS.md");

const AVISO = ler("../app/components/conquistas/AvisoConquista.tsx");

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

const esperados = doCatalogo.flatMap((id) => { const n = niveisDe(id); return n.length ? n.map((v) => `${id}-${v}.svg`) : [`${id}.svg`]; }).sort();

test("a lista de desenhos traz os 18 arquivos que a tela procura", () => {
  const naLista = new Set([...LISTA.matchAll(/`([\w-]+\.svg)`/g)].map((m) => m[1]));
  assert.equal(esperados.length, 18);
  assert.deepEqual([...naLista].sort(), esperados);
});

test("cada uma das 18 peças tem o desenho e a animação", () => {
  const svgs = (pasta) => readdirSync(new URL(`../public/conquistas/${pasta}`, import.meta.url)).filter((f) => f.endsWith(".svg")).sort();
  assert.deepEqual(svgs(""), esperados);
  assert.deepEqual(svgs("ganhou/"), esperados.map((f) => f.replace(".svg", "-ganhou.svg")).sort());
  for (const f of [...esperados, ...svgs("ganhou/").map((a) => `ganhou/${a}`)])
    assert.doesNotMatch(ler(`../public/conquistas/${f}`), /<script|<foreignObject|\son\w+=|(?:href|src)="(?!#)/i, f);
});

test("o aviso gera o endereço da animação uma vez e guarda que a pessoa já viu", () => {
  assert.match(AVISO, /const \[t\] = useState\(\(\) => Date\.now\(\)\)/);
  assert.match(AVISO, /-ganhou\.svg\?t=\$\{t\}/);
  assert.match(AVISO, /marcarConquistasVistas\(\[nova\.chave\]\)/);
  assert.match(AVISO, /<Aviso key=\{fila\[0\]\.chave\}/);
});

test("toda peça tem o texto do aviso", () => {
  assert.equal(pecas.match(/comoGanhou: \(/g).length, doCatalogo.length);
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
