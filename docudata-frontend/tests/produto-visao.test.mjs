import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";

const ler = (p) => readFileSync(new URL(p, import.meta.url), "utf-8");
const PAGE = ler("../app/[subarea]/projects/[id]/page.tsx");
const API = ler("../app/lib/api.ts");
const DIR = new URL("../app/components/produto/", import.meta.url);
const COMPONENTES = readdirSync(DIR).map((f) => [f, readFileSync(new URL(f, DIR), "utf-8")]);

test("page.tsx decide a visão de Produto pelo projeto do servidor, num ponto só", () => {
  assert.match(PAGE, /const visaoProduto = project \? perfilDoProjeto\(project\) === "produto" : false;/);
  assert.equal((PAGE.match(/perfilDoProjeto\(/g) ?? []).length, 1);
  assert.match(PAGE, /visaoProduto && ehAbaProduto\(activeTab\) && \(\s*<ProdutoProjeto/);
});

test("só perfil.ts olha a subárea dentro de components/produto", () => {
  for (const [nome, src] of COMPONENTES) {
    if (nome === "perfil.ts") continue;
    assert.doesNotMatch(src, /subarea/, nome);
  }
});

test("componentes de Produto não fazem fetch direto", () => {
  for (const [nome, src] of COMPONENTES) assert.doesNotMatch(src, /\bfetch\(/, nome);
});

test("abas de Produto: as oito do documento, sem Planning/Review/Escopo", () => {
  const perfil = COMPONENTES.find(([n]) => n === "perfil.ts")[1];
  const rotulos = [...perfil.matchAll(/label: "([^"]+)"/g)].map((m) => m[1]);
  assert.deepEqual(rotulos, ["Visão geral", "Sprints", "Tasks", "Agenda", "Métricas", "Tecnologias", "Documentos", "Configurações"]);
});

test("campo vazio aparece como [a preencher] tracejado", () => {
  const ui = COMPONENTES.find(([n]) => n === "ui.tsx")[1];
  assert.match(ui, /children = "\[a preencher\]"/);
  assert.match(ui, /1px dashed/);
});

test("api.ts trata /produto ausente no servidor como null (preview com backend antigo)", () => {
  assert.match(API, /export async function getProdutoVisao[\s\S]*?if \(res\.status === 404\) return null;/);
});
