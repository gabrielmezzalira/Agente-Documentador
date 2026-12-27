import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const MODAL = readFileSync(new URL("../app/components/AvaliacaoSemanalModal.tsx", import.meta.url), "utf-8");
const API = readFileSync(new URL("../app/lib/api.ts", import.meta.url), "utf-8");
const METRICAS = readFileSync(new URL("../app/components/MetricasTab.tsx", import.meta.url), "utf-8");
const PERFORMANCE_PAGE = readFileSync(new URL("../app/performance/page.tsx", import.meta.url), "utf-8");

test("questionário semanal não pergunta mais sobre evolução", () => {
  assert.doesNotMatch(MODAL, /Evoluiu em relação a onde estava/);
  // Seis perguntas; cada resposta é número ou null ("não se aplicou", só na 5 e na 7).
  assert.match(MODAL, /Respostas = \[Resposta, Resposta, Resposta, Resposta, Resposta, Resposta\]/);
});

test("api.ts não expõe mais evolucao nem spi-evolucao", () => {
  // evolucao_medias/_acuracia/_pesos são campos do classificador, não a dimensão Evolução removida.
  assert.doesNotMatch(API, /(?<!d)evolucao(?!_(medias|acuracia|pesos)\b)/i);
  assert.doesNotMatch(API, /spi-evolucao/);
  assert.match(API, /export async function getSpiDoProjeto/);
  assert.match(API, /projetos: PerformanceProjeto\[\]/);
});

test("MetricasTab não mostra mais a coluna Evolução", () => {
  assert.doesNotMatch(METRICAS, />Evolução</);
  assert.match(METRICAS, /Entrega por pessoa/);
});

test("performance/page.tsx renderiza uma seção por projeto", () => {
  assert.match(PERFORMANCE_PAGE, /projeto\.projeto_nome/);
  assert.match(PERFORMANCE_PAGE, /projetos\.map/);
  // A evolução da nota no tempo existe; o que não volta é a dimensão "Evolução".
  assert.doesNotMatch(PERFORMANCE_PAGE, /key: "evolucao"|op\.evolucao/i);
});
