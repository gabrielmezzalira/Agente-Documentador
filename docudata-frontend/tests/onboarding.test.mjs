import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const ler = (p) => readFileSync(new URL(p, import.meta.url), "utf-8");
const PAGE = ler("../app/[subarea]/projects/[id]/page.tsx");
const ABA = ler("../app/components/OnboardingTab.tsx");

test("aba Onboarding em Tech e PTA, visível ao operacional e fora de Produto", () => {
  assert.match(PAGE, /OPERACIONAL_TABS = new Set<string>\(\[[^\]]*"onboarding"/);
  assert.match(PAGE, /const validas: TabId\[\] = \[[^\]]*"onboarding"/);
  assert.match(PAGE, /activeTab === "onboarding" && project && !visaoProduto/);
});

test("tipos de link iguais aos do servidor", () => {
  const front = [...ler("../app/components/produto/links.ts").matchAll(/tipo: "(\w+)"/g)].map((m) => m[1]);
  const back = ler("../../docudata-backend/services/produto/links.py").match(/TipoLink = Literal\[([^\]]+)\]/)[1];
  assert.deepEqual(front, [...back.matchAll(/"(\w+)"/g)].map((m) => m[1]));
});

test("aba não faz fetch direto e abre links sem expor a página de origem", () => {
  assert.doesNotMatch(ABA, /\bfetch\(/);
  assert.match(ABA, /target="_blank" rel="noopener noreferrer"/);
});
