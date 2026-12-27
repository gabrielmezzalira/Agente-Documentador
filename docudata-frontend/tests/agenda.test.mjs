import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const ler = (p) => readFileSync(new URL(p, import.meta.url), "utf-8");
const PAGE = ler("../app/[subarea]/projects/[id]/page.tsx");
const ABA = ler("../app/components/agenda/Agenda.tsx");
const CONTA = ler("../app/components/agenda/ContaGoogle.tsx");
const MODAL = ler("../app/components/agenda/CompromissoModal.tsx");
const SERVIDOR = ler("../../docudata-backend/services/agenda_equipe.py");

test("aba Agenda em Tech e PTA, visível ao operacional e fora de Produto", () => {
  assert.match(PAGE, /OPERACIONAL_TABS = new Set<string>\(\[[^\]]*"agenda"/);
  assert.match(PAGE, /const validas: TabId\[\] = \[[^\]]*"agenda"/);
  assert.match(PAGE, /activeTab === "agenda" && project && !visaoProduto/);
});

test("os três filtros e os membros marcados um a um", () => {
  const filtros = (nome) => [...ABA.match(new RegExp(`${nome}[^=]*= \\[([\\s\\S]+?)\\n\\];`))[1].matchAll(/value: "(\w+)"/g)].map((m) => m[1]);
  assert.deepEqual(filtros("DO_PROJETO"), ["geral", "projetos", "membros"]);
  assert.deepEqual(filtros("DO_BACKLOG"), ["minha", "projetos", "membros", "geral"]);
  assert.match(ABA, /aria-pressed=\{ativo\} onClick=\{\(\) => alternar\(i\.id\)\}/);
});

test("Meu backlog tem quadro e agenda, e não lê os colegas sem precisar", () => {
  const backlog = ler("../app/backlog/page.tsx");
  assert.match(backlog, /aba === "agenda" && liberado && <Agenda voltar="\/backlog\?aba=agenda" \/>/);
  assert.match(ABA, /comEquipe = useRef\(!!projectId\)/);
  assert.match(ABA, /getMinhaAgenda\(\.\.\.periodo\.current, comEquipe\.current\)/);
});

test("repetições iguais às do servidor", () => {
  const front = [...MODAL.match(/REPETICOES = \[([\s\S]+?)\] as const/)[1].matchAll(/\["(\w+)"/g)].map((m) => m[1]);
  const back = [...SERVIDOR.match(/_REGRAS = \{([\s\S]+?)\n\}/)[1].matchAll(/"(\w+)": "FREQ/g)].map((m) => m[1]);
  assert.deepEqual(front, back);
});

test("o aviso do que os colegas verão vem antes do botão de conectar", () => {
  const aviso = CONTA.indexOf("<OQueVeem />");
  assert.ok(aviso > 0 && aviso < CONTA.indexOf("Entendi, permitir acesso") && aviso < CONTA.indexOf("Entendi, conectar"));
  assert.match(CONTA, /título e o horário/);
  assert.match(CONTA, /Particular<\/b> no Google aparece só como “Ocupado”/);
});

test("conectar no perfil não libera a agenda", () => {
  assert.match(CONTA, /conectar\("\/perfil", false\)/);
  assert.match(CONTA, /conectar\(voltar, true\)/);
  assert.match(ler("../app/perfil/page.tsx"), /<ContaGooglePerfil/);
  assert.match(ler("../app/components/shell/Sidebar.tsx"), /href="\/perfil"/);
});

test("só quem criou abre o formulário de edição, e links externos não expõem a origem", () => {
  assert.match(ABA, /aberto\.evento\.pode_editar && \(\s*<CompromissoDetalhe|!aberto\.evento\.pode_editar && \(/);
  assert.match(MODAL, /target="_blank" rel="noopener noreferrer"/);
  for (const f of [ABA, CONTA, MODAL]) assert.doesNotMatch(f, /\bfetch\(|dangerouslySetInnerHTML/);
});
