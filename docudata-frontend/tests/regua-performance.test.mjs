import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const ler = (caminho) => readFileSync(new URL(caminho, import.meta.url), "utf-8");
const PERGUNTAS = ler("../app/lib/perguntasAvaliacao.ts");
const MODAL = ler("../app/components/AvaliacaoSemanalModal.tsx");
const PROJETO = ler("../app/[subarea]/projects/[id]/page.tsx");
const EXPLICACAO = ler("../app/components/performance/ExplicacaoNota.tsx");
const API = ler("../app/lib/api.ts");

test("só as perguntas 5 e 7 aceitam 'não se aplicou', e ele fica fora da média", () => {
  assert.match(PERGUNTAS, /CAMPOS_OPCIONAIS: readonly CampoResposta\[\] = \["resposta_5", "resposta_7"\]/);
  assert.match(PERGUNTAS, /filter\(\(n\): n is number => n != null\)/);
  assert.match(MODAL, /aceitaNaoSeAplicou\(CAMPOS_RESPOSTA\[i\]\)/);
});

test("configuração do projeto: régua A/B só o líder troca, e o teto não é mais editável", () => {
  assert.match(PROJETO, /<ReguaNotaSection projectId=\{projectId\} podeTrocar=\{podeTrocarRegua\} \/>/);
  assert.match(PROJETO, /podeTrocarRegua=\{auth\?\.cargo === "lider" \|\| auth\?\.cargo === "owner"\}/);
  assert.doesNotMatch(PROJETO, /project-pull-teto/);
  assert.match(API, /export async function updateReguaPerformance/);
});

test("a conta da nota explica a régua da sprint", () => {
  assert.match(EXPLICACAO, /function rotuloRegua/);
  assert.match(EXPLICACAO, /A régua B não tem bônus\./);
  assert.match(EXPLICACAO, /repeat\(\$\{dimensoes\.length \+ 1\}/);
});
