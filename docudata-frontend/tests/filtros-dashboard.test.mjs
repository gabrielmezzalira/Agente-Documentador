import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import ts from "typescript";

// O CI roda em Node 20, que não importa .ts: transpila em memória e roda o módulo de verdade.
const ler = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");
const js = ts.transpileModule(ler("app/lib/filtrosDashboard.ts"), { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 } }).outputText;
const f = await import(`data:text/javascript;base64,${Buffer.from(js).toString("base64")}`);

const nota = (email, score_final, versao) => ({
  email, nome: email.split("@")[0], score_final,
  explicacao: versao ? { regua: { versao, tipo: "A" } } : null,
});
const sprint = (numero, ...pessoas) => ({ sprint_id: `s${numero}`, numero, pessoas });
const projetos = [
  { projeto_id: "p1", projeto_nome: "Alfa", subarea: "dados", gerentes: [{ nome: "Gil", email: "gil@x" }, { nome: "Lia", email: "lia@x" }],
    sprints: [sprint(2, nota("ana@x", 80), nota("bia@x", 70)), sprint(1, nota("caio@x", 60))] },
  { projeto_id: "p2", projeto_nome: "Beta", subarea: "dev", gerentes: [{ nome: "Lia", email: "lia@x" }], sprints: [sprint(1, nota("bia@x", 90))] },
];
const vazio = { projeto: "", gerente: "", operacional: "" };

test("PTA nunca entra em Todos, e a subárea não vale em PTA", () => {
  assert.equal(f.noEscopo("pta", "citi", "todos"), false);
  assert.equal(f.noEscopo("dados", "citi", "todos"), true);
  assert.equal(f.noEscopo("dev", "citi", "dados"), false);
  assert.equal(f.noEscopo("pta", "pta", "dev"), true);
});

test("opções respeitam os outros seletores; qualquer um dos gerentes vale", () => {
  const sel = { ...vazio, gerente: "gil@x" };
  assert.deepEqual(f.filtrarPorFacetas(projetos, f.FACETAS_PERFORMANCE, sel).map((p) => p.projeto_id), ["p1"]);
  assert.deepEqual(f.filtrarPorFacetas(projetos, f.FACETAS_PERFORMANCE, { ...vazio, gerente: "lia@x" }).length, 2);
  assert.deepEqual(f.opcoesDaFaceta(projetos, f.FACETAS_PERFORMANCE, sel, "projeto").map((o) => o.rotulo), ["Alfa"]);
  // O próprio seletor não se restringe.
  assert.deepEqual(f.opcoesDaFaceta(projetos, f.FACETAS_PERFORMANCE, sel, "gerente").map((o) => o.rotulo), ["Gil", "Lia"]);
});

test("valor que deixou de existir volta para Todos, sem derrubar os outros", () => {
  const sel = { projeto: "p1", gerente: "lia@x", operacional: "" };
  assert.equal(f.ajustarSelecao(projetos, f.FACETAS_PERFORMANCE, sel), sel);
  // Só Beta na base (subárea Produto): o projeto some, o gerente continua.
  assert.deepEqual(f.ajustarSelecao([projetos[1]], f.FACETAS_PERFORMANCE, sel), { projeto: "", gerente: "lia@x", operacional: "" });
});

test("a posição é a do ranking completo mesmo filtrando a pessoa", () => {
  const r = f.ranking(projetos[0].sprints[0].pessoas, "bia@x");
  assert.deepEqual(r.map((x) => [x.op.email, x.posicao]), [["bia@x", 2]]);
});

test("evolução: da mais antiga para a mais nova, sem zerar sprint sem nota nem comparar réguas diferentes", () => {
  const sprints = [sprint(4, nota("a@x", 70, 2)), sprint(3, nota("a@x", 71.5)), sprint(2), sprint(1, nota("a@x", 68.3))];
  const r = f.evolucaoDe(sprints, "a@x");
  assert.deepEqual(r.map((p) => p.nota), [68.3, null, 71.5, 70]);
  assert.deepEqual(r.map((p) => p.variacao), [null, null, 3.2, null]);
  assert.deepEqual(r.map((p) => p.regraDiferente), [false, false, false, true]);
  assert.equal(f.textoVariacao(3.2), "+3,2");
  assert.equal(f.textoVariacao(-1.5), "−1,5");
  assert.equal(f.textoVariacao(0), "igual");
});

test("avaliações: a sprint mais recente entre as filtradas abre em cada projeto", () => {
  const a = (id, projeto_id, sprint_numero) => ({ id, projeto_id, projeto_nome: projeto_id, sprint_id: `${projeto_id}-${sprint_numero}`, sprint_numero });
  const itens = [a("1", "p1", 3), a("2", "p1", 3), a("3", "p1", 2), a("4", "p2", 1)];
  const g = f.agruparAvaliacoes(itens);
  assert.deepEqual(g.map((x) => [x.chave, x.linhas.length, x.abertoPorPadrao]), [["p1:p1-3", 2, true], ["p1:p1-2", 1, false], ["p2:p2-1", 1, true]]);
  assert.equal(f.agruparAvaliacoes([itens[2]])[0].abertoPorPadrao, true);
});

test("totais da pessoa somam só os projetos à mostra", () => {
  const p = (pts_previstos, pts_concluidos, travadas) => ({ pts_previstos, pts_concluidos, tasks_total: 2, tasks_concluidas: 1, travadas, tasks: [{}] });
  assert.deepEqual(f.totaisDaPessoa([p(0.1, 0.1, 1), p(0.2, 0.2, 0)]), { previstos: 0.3, concluidos: 0.3, tasksTotal: 4, tasksConcluidas: 2, travadas: 1, tasks: 2 });
});

test("telas: aba por operacional, evolução e conta em botões separados", () => {
  const acomp = ler("app/acompanhamento/page.tsx");
  for (const s of ['{ value: "todos", label: "Todos" }', "Por operacional", "subarea={subareaDoAberto}"]) assert.ok(acomp.includes(s), s);
  const aba = ler("app/components/acompanhamento/PorOperacional.tsx");
  for (const s of ["getAcompanhamentoOperacionais", "if (!ignore)", "Sem task na sprint atual", "de outra sprint"]) assert.ok(aba.includes(s), s);
  const perf = ler("app/performance/page.tsx");
  for (const s of ["aria-expanded={verEvolucao}", "aria-expanded={aberto}", "Explicar", "Recolher"]) assert.ok(perf.includes(s), s);
  assert.match(ler("app/avaliacoes/page.tsx"), /aria-expanded=\{aberto\}/);
});

test("evolução da nota em barras: resumo acessível e nota 0 diferente de sem nota", () => {
  const g = readFileSync(new URL("../app/components/performance/EvolucaoNota.tsx", import.meta.url), "utf8");
  for (const t of ['role="img"', "Evolução da nota. ${resumo}", "p.nota != null && <span", "Math.max(3,", "maxWidth: 40", "ds.greenFill", '"—"']) assert.ok(g.includes(t), t);
  assert.doesNotMatch(g, /<line|<circle|<svg|#[0-9a-fA-F]{3,6}\b/);
});
