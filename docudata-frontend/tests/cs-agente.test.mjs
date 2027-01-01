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

const avista = ler("cs/projetos/[id]/AVista.tsx");
const novo = ler("[subarea]/projects/new/page.tsx");
const exportar = ler("[subarea]/projects/new/ExportarDeProduto.tsx");

test("com 15 dias avisa para fazer contato e, no fim do projeto, sugere o encerramento com CSAT/NPS", () => {
  assert.match(ler("cs/contato.tsx"), /DIAS_ATENCAO = 15/);
  assert.match(avista, /: "Contato com o cliente";/);
  assert.match(avista, /reunião de encerramento e já enviar o CSAT\/NPS/);
  assert.doesNotMatch(avista, /Marcar call de feedback/);
});

test("Produto exige a pasta do Drive e Tech pode trazer o PRD de Produto", () => {
  assert.match(novo, /const pedePasta = subarea === "dev"/);
  assert.match(novo, /faltaSquad \|\| faltaPasta/);
  assert.match(novo, /origem_produto_id: origem\?\.projeto\.id/);
  assert.match(novo, /!\(t === "prd" && origem\?\.prd\)/);
  assert.doesNotMatch(exportar, /fetch\(/);
});

const oport = ler("cs/projetos/[id]/Oportunidades.tsx");

test("oportunidade aparece como hipótese, separa fato de interpretação e tem gerente e cliente no caminho", () => {
  for (const t of ["Hipótese do agente", "O que está registrado", "Interpretação do agente", "Gerente validou", "Cliente confirmou", "Descartar"]) assert.ok(oport.includes(t), t);
  assert.match(oport, /!somenteLeitura && o\.estado === "sugerida"/);
  assert.match(pagina, /<Oportunidades agente=\{agente\} \/>/);
});

test("a leitura do contrato é só do agente: nem a tela nem a API mostram", () => {
  for (const f of [pagina, oport, ler("lib/api.ts")]) assert.doesNotMatch(f, /ContratoDoProjeto|modalidade_escopo/);
});

test("contrato e PRD do projeto aparecem em Documentos só para abrir e baixar", () => {
  const bloco = documentos.slice(documentos.indexOf("export function AnexadosNoProjeto"), documentos.indexOf("/** Formulário de anexo"));
  assert.match(bloco, /Anexado no projeto/);
  assert.match(bloco, /documentoContratoUrl\(projectId, d\.id\)/);
  assert.doesNotMatch(bloco, /remover|FormAnexo|anexarCsDocumento/i);
  assert.match(pagina, /docsProjeto\.filter\(\(x\) => x\.atual\)/);
});

test("cada oportunidade mostra o tipo sugerido e quem ela impacta", () => {
  assert.match(oport, /TIPO\[o\.tipo_sugerido\]/);
  assert.match(oport, /o\.quem_impacta \?/);
});
