import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const ler = (p) => readFileSync(new URL(p, import.meta.url), "utf-8");
const PAGE = ler("../app/[subarea]/projects/[id]/page.tsx");
const ABA = ler("../app/components/AgendaTab.tsx");
const PECAS = ler("../app/components/produto/SemanaAgenda.tsx");

test("aba Agenda em Tech e PTA, visível ao operacional e fora de Produto", () => {
  assert.match(PAGE, /OPERACIONAL_TABS = new Set<string>\(\[[^\]]*"agenda"/);
  assert.match(PAGE, /const validas: TabId\[\] = \[[^\]]*"agenda"/);
  assert.match(PAGE, /activeTab === "agenda" && project && !visaoProduto/);
});

test("tipos de evento iguais aos do servidor", () => {
  const front = [...PECAS.match(/TIPOS_EVENTO = \[(.+)\] as const/)[1].matchAll(/\["(\w+)"/g)].map((m) => m[1]);
  const back = ler("../../docudata-backend/services/produto/eventos.py").match(/TipoEvento = Literal\[([^\]]+)\]/)[1];
  assert.deepEqual(front, [...back.matchAll(/"(\w+)"/g)].map((m) => m[1]));
});

test("a aba usa as rotas próprias e só a gestão edita", () => {
  assert.doesNotMatch(ABA, /\bfetch\(|produtoApi/);
  assert.match(ABA, /pode = podeGerir && !!semana\?\.ativo/);
  assert.match(ABA, /onEditar=\{pode \?/);
});

test("Produto e Tech usam as mesmas peças da semana", () => {
  for (const tela of [ABA, ler("../app/components/produto/Agenda.tsx")]) assert.match(tela, /<GradeSemana /);
});
