import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const ler = (p) => readFileSync(new URL(`../app/${p}`, import.meta.url), "utf8");
const pagina = ler("cs/projetos/[id]/page.tsx");
const painel = ler("cs/projetos/[id]/PainelAgente.tsx");
const visao = ler("cs/projetos/[id]/visaoCs.ts");
const documentos = ler("cs/projetos/[id]/DocumentosCs.tsx");
const hook = ler("cs/projetos/[id]/useAgente.ts");

test("fase vem do backend: a tela não tem outra conta", () => {
  assert.doesNotMatch(visao, /export function fase/);
  assert.match(pagina, /csAgente\.fase\(id\)/);
  assert.match(pagina, /Fase: \{dados\.fase\}/);
});

test("sem retrato, a situação mostra o diagnóstico de regras", () => {
  assert.match(pagina, /alternativa=\{d\?\.diagnostico\}/);
  assert.match(painel, /s\?\.retrato\?\.situacao_atual \?\? alternativa/);
});

test("definição de sucesso tem lugar próprio e conta na documentação", () => {
  assert.ok(pagina.indexOf("<DefinicaoDeSucesso") > pagina.indexOf('titulo="Sobre o projeto"'));
  assert.match(visao, /ok: !!definicaoSucesso\?\.trim\(\)/);
});

test("quem só observa não atualiza, não responde e não edita", () => {
  assert.equal(painel.match(/const somenteLeitura = useSomenteLeitura\(\)/g).length, 3);
});

test("sem o agente no servidor a tela segue como era, e com ele a página se atualiza sozinha", () => {
  assert.match(hook, /\[404, 409, 503\]\.includes\(e\.status\)/);
  assert.match(hook, /if \(inativo\) return;/);
  assert.match(hook, /processando \? TRABALHANDO : PARADO/);
  assert.match(pagina, /Ainda não gerada/);
});

test("PRD entra no seletor e cada documento mostra a leitura", () => {
  assert.match(documentos, /valor: "prd", rotulo: "PRD"/);
  for (const estado of ["na_fila", "processando", "pronto", "falhou", "sem_texto"]) assert.match(documentos, new RegExp(`${estado}: \\{ texto`));
});

test("texto do modelo é escapado antes de virar Markdown", () => {
  const corpo = visao.match(/const limpo = \(t: string\) => (.+);/)[1];
  const limpo = new Function("t", `return ${corpo}`);
  assert.equal(limpo("![x](http://a) <b>\n# T"), "\\!\\[x\\](http://a) \\<b\\> \\# T");
});

test("À vista mostra a reunião real e explica quando ela pode estar faltando", () => {
  const vista = ler("cs/projetos/[id]/AVista.tsx");
  assert.doesNotMatch(pagina, /Cronograma do projeto existir/);
  assert.match(vista, /cobertura === "sem_codigo"/);
  const ordem = ["<ProximaReuniao", "O agente precisa da sua resposta", "Pedindo ação agora", "Datas que vêm aí"].map((t) => vista.lastIndexOf(t));
  assert.deepEqual(ordem, [...ordem].sort((a, b) => a - b));
});
