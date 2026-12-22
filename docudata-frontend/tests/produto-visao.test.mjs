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
  // Montado em todas as abas de um projeto de Produto: nas comuns (Escopo, Métricas, Configurações) só desenha o cabeçalho.
  assert.match(PAGE, /visaoProduto && \(\s*<ProdutoProjeto/);
  assert.match(PAGE, /aba=\{ehAbaProduto\(activeTab\) \? activeTab : null\}/);
});

test("cabeçalho de Produto: Cliente · Ver descrição · Decisor · Ponto focal; LINKS abaixo da descrição", () => {
  const cab = COMPONENTES.find(([n]) => n === "Cabecalho.tsx")[1];
  for (const slot of ["SLOT_SPRINT", "SLOT_PESSOAS", "SLOT_LINKS"]) assert.match(PAGE, new RegExp(`id=\\{${slot}\\}`));
  // a fileira de links vem depois do parágrafo da descrição
  assert.ok(PAGE.indexOf("id={SLOT_LINKS}") > PAGE.indexOf("{project.description}</p>"));
  // ordem da linha: Cliente · Ver descrição · Decisor · Ponto focal
  assert.ok(PAGE.indexOf("Cliente <b") < PAGE.indexOf("Ver descrição"));
  assert.ok(PAGE.indexOf("Ver descrição") < PAGE.indexOf("id={SLOT_PESSOAS}"));
  assert.ok(cab.indexOf("Decisor") < cab.indexOf("rotuloPontosFocais(p.pontos_focais)"));
  assert.doesNotMatch(cab, /Gerente/);
  assert.match(cab, /LINKS/);
  assert.match(cab, /produtoApi\.projeto\(projectId, \{ decisor: v \}\)/);
});

test("só perfil.ts compara a subárea dentro de components/produto", () => {
  for (const [nome, src] of COMPONENTES) {
    if (nome === "perfil.ts") continue;
    assert.doesNotMatch(src, /subarea\s*[!=]==|["']dev["']|["']dados["']|["']pta["']/, nome);
  }
});

test("edição só aparece para a gestão e com o servidor ativo; checklist para todos do projeto", () => {
  const ed = COMPONENTES.find(([n]) => n === "edicao.tsx")[1];
  const pp = COMPONENTES.find(([n]) => n === "ProdutoProjeto.tsx")[1];
  assert.match(pp, /pode: podeGerir && !!visao\?\.ativo/);
  assert.match(ed, /if \(!pode\) return null;/);
  const sp = COMPONENTES.find(([n]) => n === "Sprints.tsx")[1];
  assert.match(sp, /role="checkbox"[^>]*disabled=\{!ativo\}/);
});

test("criar e editar tasks reaproveita o quadro de sempre, sem mudança", () => {
  const tp = COMPONENTES.find(([n]) => n === "TasksProduto.tsx")[1];
  assert.match(tp, /dynamic\(\(\) => import\("\.\.\/TasksKanbanTab"\)/);
});

test("componentes de Produto não fazem fetch direto", () => {
  for (const [nome, src] of COMPONENTES) assert.doesNotMatch(src, /\bfetch\(/, nome);
});

test("abas de Produto: as do documento mais Escopo, sem Planning/Review", () => {
  const perfil = COMPONENTES.find(([n]) => n === "perfil.ts")[1];
  const rotulos = [...perfil.matchAll(/label: "([^"]+)"/g)].map((m) => m[1]);
  assert.deepEqual(rotulos, ["Visão geral", "Sprints", "Escopo", "Tasks", "Agenda", "Métricas", "Tecnologias", "Documentos", "Configurações"]);
});

test("campo vazio aparece como [a preencher] tracejado", () => {
  const ui = COMPONENTES.find(([n]) => n === "ui.tsx")[1];
  assert.match(ui, /children = "\[a preencher\]"/);
  assert.match(ui, /1px dashed/);
});

test("api.ts trata /produto ausente no servidor como null (preview com backend antigo)", () => {
  assert.match(API, /export async function getProdutoVisao[\s\S]*?if \(res\.status === 404\) return null;/);
});

test("divisão de pontos no editor segue a mesma regra do backend", () => {
  const ui = COMPONENTES.find(([n]) => n === "ui.tsx")[1];
  assert.match(ui, /base \+ \(i === 0 \? resto : 0\)/);
  const tp = COMPONENTES.find(([n]) => n === "TasksProduto.tsx")[1];
  assert.match(tp, /menos pontos que pessoas: quem vem depois fica com 0 pt/);
  assert.match(tp, /produtoApi\.responsaveis\(t\.id, quem\)/);
  assert.doesNotMatch(tp, /valor cheio/i);
});
