import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const ler = (p) => readFileSync(new URL(`../app/${p}`, import.meta.url), "utf8");
const campos = ler("components/oportunidades/Campos.tsx");
const detalhe = ler("components/oportunidades/Detalhe.tsx");
const noProjeto = ler("components/oportunidades/NoProjeto.tsx");
const comum = ler("components/oportunidades/comum.ts");
const aba = ler("cs/projetos/[id]/Oportunidades.tsx");
const cs = ler("cs/projetos/[id]/page.tsx");
const projeto = ler("[subarea]/projects/[id]/page.tsx");
const review = ler("components/SprintDocModal.tsx");

test("o mínimo de 80 caracteres só aparece ao enviar, sem contador", () => {
  assert.match(comum, /Registro muito curto\. Descreva com pelo menos 80 caracteres\./);
  assert.equal(campos.match(/conferir && curto\(/g).length, 2);
  assert.doesNotMatch(campos, /\.length\}|caracteres/);
});

test("só o operacional pode responder Ainda não sei", () => {
  assert.match(campos, /podeNaoSaber \? \[\.\.\.TIPOS, \["a_definir", "Ainda não sei"/);
  assert.match(detalhe, /incompleto\(campos, false\)/);
});

test("o que dá para fazer vem do servidor, e não do cargo na tela", () => {
  for (const x of ["pode_validar", "pode_conduzir", "pode_recuperar"]) assert.match(detalhe, new RegExp(`o\\.${x} &&`));
  for (const f of [detalhe, noProjeto, aba]) assert.doesNotMatch(f, /useAuth|cargo/);
  assert.match(noProjeto, /if \(!perfil\.gerente \|\| !pendentes\.length\) return null/);
});

test("página do CS: abas na ordem pedida e nada de oportunidades na Visão geral", () => {
  const ordem = ["Visão geral</button>", "Oportunidades <span", "Documentos <span"].map((t) => cs.indexOf(t));
  assert.ok(ordem[0] > 0 && ordem[0] < ordem[1] && ordem[1] < ordem[2]);
  const geral = cs.slice(cs.indexOf("function VisaoGeral"), cs.indexOf("function Documentos"));
  assert.doesNotMatch(geral, /Oportunidade/);
  assert.match(aba, /perfil\.registra && <Button variant="primary" onClick=\{\(\) => setRegistrando\(true\)\}>Registrar oportunidade/);
});

test("projeto: botão no cabeçalho, sem aba nova", () => {
  assert.match(projeto, /<OportunidadesNoProjeto projectId=\{id\} oportunidades=\{oportunidades\} parte="botoes" \/>/);
  assert.doesNotMatch(projeto, /id: "oportunidades"/);
  assert.match(projeto, /project\.subarea !== "pta" && !somenteLeitura/);
});

test("Review: lembrete com atalho, e Esc no registro não fecha a Review", () => {
  assert.match(review, /Percebeu alguma dor que o projeto não resolve\?/);
  assert.match(review, /onClose=\{registrando \? \(\) => \{\} : onClose\}/);
});

test("valor em reais", async () => {
  const fonte = comum.slice(comum.indexOf("export function lerValor")).replace("export function lerValor(texto: string): number | null | undefined", "return function lerValor(texto)");
  const lerValor = new Function(fonte)();
  for (const [t, v] of [["12.500,50", 12500.5], ["12500.5", 12500.5], ["12.500", 12500], ["R$ 1.000.000,00", 1000000], ["800", 800], ["", null], ["abc", undefined], ["1,234", undefined]]) assert.equal(lerValor(t), v, t);
});

test("a fonte do fato abre o documento, e o arquivo nunca executa nada", () => {
  const api = ler("lib/api.ts");
  assert.match(detalhe, /x\.ref && <AbrirFonte/);
  assert.match(api, /pdf \? "application\/pdf" : texto \? "text\/plain;charset=utf-8" : "application\/octet-stream"/);
});
