import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const ler = (caminho) => readFileSync(new URL(caminho, import.meta.url), "utf-8");
const PERGUNTAS = ler("../app/lib/perguntasAvaliacao.ts");
const MODAL = ler("../app/components/AvaliacaoSemanalModal.tsx");
const PROJETO = ler("../app/[subarea]/projects/[id]/page.tsx");
const PERFORMANCE = ler("../app/performance/page.tsx");
const EXPLICACAO = ler("../app/components/performance/ExplicacaoNota.tsx");
const API = ler("../app/lib/api.ts");

test("só as perguntas 5 e 7 aceitam 'não se aplicou', e ele fica fora da média", () => {
  assert.match(PERGUNTAS, /CAMPOS_OPCIONAIS: readonly CampoResposta\[\] = \["resposta_5", "resposta_7"\]/);
  assert.match(PERGUNTAS, /filter\(\(n\): n is number => n != null\)/);
  assert.match(MODAL, /aceitaNaoSeAplicou\(CAMPOS_RESPOSTA\[i\]\)/);
});

test("A e B são visões da tela de Performance, não configuração do projeto", () => {
  assert.doesNotMatch(PROJETO, /ReguaNotaSection|ReguaPerformance|regua-performance/);
  assert.doesNotMatch(API, /regua-performance/);
  assert.match(API, /\/performance\?escopo=\$\{escopo\}&regua=\$\{regua\}/);
  assert.match(PERFORMANCE, /<VisaoNota value=\{visao\} onChange=\{trocarVisao\} \/>/);
  assert.match(PERFORMANCE, /getPerformance\(escopo, visao\)/);
});

test("o teto da nota relativa não é mais editável no projeto", () => {
  assert.doesNotMatch(PROJETO, /project-pull-teto/);
});

test("a conta e o histórico seguem a visão escolhida", () => {
  assert.match(EXPLICACAO, /function rotuloRegua/);
  assert.match(EXPLICACAO, /A visão B não tem bônus\./);
  assert.match(EXPLICACAO, /getPerformanceHistorico\(projetoId, chaveIds\.split\(","\), sprintId, visao\)/);
  assert.match(EXPLICACAO, /repeat\(\$\{dimensoes\.length \+ 1\}/);
});
