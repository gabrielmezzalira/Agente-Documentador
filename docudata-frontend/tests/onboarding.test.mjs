import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const ler = (p) => readFileSync(new URL(p, import.meta.url), "utf-8");
const PAGE = ler("../app/[subarea]/projects/[id]/page.tsx");
const ABA = ler("../app/components/OnboardingTab.tsx");
const LISTA = ler("../app/components/produto/ListaLinks.tsx");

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
  assert.match(LISTA, /target="_blank" rel="noopener noreferrer"/);
});

test("aba Links só em Produto, aberta ao operacional, com todos os links opcionais", () => {
  const perfil = ler("../app/components/produto/perfil.ts");
  assert.match(perfil, /ABAS_PRODUTO_OPERACIONAL = new Set<string>\(\[[^\]]*"p_links"/);
  assert.match(ler("../app/components/produto/ProdutoProjeto.tsx"), /aba === "p_links" && \(\s*<ListaLinks/);
  assert.doesNotMatch(PAGE, /id: "(p_)?links"|label: "Links"/);
  assert.match(LISTA, /Não cadastrado/);
  assert.doesNotMatch(LISTA, /APreencher|a preencher|required/);
});

test("Documentação Inicial fica nos materiais do projeto, com nome fixo; o documento antigo virou Passagem de Projeto", () => {
  const tipos = ler("../app/lib/doc_types.ts");
  assert.match(tipos, /key: "onboarding",\s*label: "Passagem de Projeto"/);
  assert.match(tipos, /key: "documentacao_inicial",\s*label: "Documentação Inicial"/);
  for (const tela of [ABA, ler("../app/components/produto/ProdutoProjeto.tsx")]) assert.match(tela, /documento=\{<DocumentacaoInicial /);
  assert.match(ler("../app/components/docs/DocRow.tsx"), /const fixo = doc\.doc_type === "documentacao_inicial"/);
  assert.doesNotMatch(ler("../app/components/ManualDocModal.tsx"), /documentacao_inicial/);
  assert.match(ler("../app/components/DocumentacaoInicial.tsx"), /\{podeGerir && \(\s*<button/);
});

test("geração com IA bloqueada na tela e seções avisadas iguais às do servidor", () => {
  const tela = ler("../app/components/DocumentacaoInicial.tsx");
  assert.match(tela, /<input type="radio" disabled/);
  assert.match(tela, /Bloqueado por enquanto/);
  const servidor = ler("../../docudata-backend/services/documentacao_inicial.py");
  const secoes = [...servidor.matchAll(/^## (.+)$/gm)].map((m) => m[1].trim());
  assert.equal(secoes.length, 6);
  for (const s of secoes) assert.ok(tela.includes(`"${s}"`), s);
});

test("Business Case fica fora do Onboarding de Tech", () => {
  assert.match(ABA, /ocultar=\{project\.subarea === "dados" \? \["business_case"\] : \[\]\}/);
});
