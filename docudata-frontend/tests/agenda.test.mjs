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
  assert.deepEqual(filtros("FILTROS"), ["geral", "projetos", "membros"]);
  assert.match(ABA, /aria-pressed=\{ativo\} onClick=\{\(\) => alternar\(i\.id\)\}/);
});

test("Meu backlog tem quadro e agenda, só com a agenda da pessoa", () => {
  const backlog = ler("../app/backlog/page.tsx");
  assert.match(backlog, /aba === "agenda" && logado && <Agenda voltar="\/backlog\?aba=agenda" \/>/);
  assert.match(ABA, /getMinhaAgenda\(\.\.\.periodo\.current\)/);
  assert.match(ABA, /\{projectId && <SegmentedControl/);
  assert.match(ABA, /\{projectId && \(\s*<Legenda/);
});

test("ordem das abas em Tech e PTA", () => {
  const lista = PAGE.slice(PAGE.indexOf("<Tabs"), PAGE.indexOf("active={activeTab}"));
  assert.deepEqual([...lista.matchAll(/\{ id: "(\w+)"/g)].map((m) => m[1]),
    ["sprints", "onboarding", "painel", "tasks", "agenda", "documentos", "escopo", "metricas", "tecnologias", "config"]);
});

test("Pedir sala abre o pedido, em Tech e Produto, para quem trabalha no projeto", () => {
  assert.match(PAGE, /pedirSala=\{project\.subarea === "dados" && !somenteLeitura\}/);
  assert.match(ABA, /\{pedirSala && projectId && <BotaoPedirSala projectId=\{projectId\} \/>\}/);
  assert.match(ler("../app/components/produto/Agenda.tsx"), /cargo && !ehObservador\(cargo\) && \([\s\S]{0,200}<BotaoPedirSala projectId=\{projectId\} \/>/);
  const botao = ler("../app/components/salas/BotaoPedirSala.tsx");
  assert.match(botao, /<PedirSalaModal projetoFixo=\{projectId\}/);
  assert.match(botao, /href="\/salas"/);
});

test("login e cadastro com Google ou com e-mail e senha", () => {
  const login = ler("../app/login/page.tsx"), cadastro = ler("../app/cadastro/page.tsx");
  assert.match(login, /<BotaoGoogle voltar=\{voltarSeguro\(/);
  assert.match(login, /autoComplete="username"[\s\S]+autoComplete="current-password"/);
  assert.match(cadastro, /!confirmado && \([\s\S]+<BotaoGoogle>/);
  assert.equal(cadastro.match(/value=\{confirmado \?\? email\} readOnly=\{!!confirmado\}/g).length, 2);
  assert.equal(cadastro.match(/confirmado \? undefined : email/g).length, 2);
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
