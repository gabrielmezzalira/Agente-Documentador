import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const ler = (p) => readFileSync(new URL(`../app/${p}`, import.meta.url), "utf8").replaceAll("\r\n", "\n");

test("no celular o menu lateral abre pela barra superior, em vez de sumir", () => {
  const css = ler("components/shell/shell.module.css");
  assert.doesNotMatch(css, /\.sidebar \{ display: none/);
  assert.match(css, /\.sidebarAberta \{ visibility: visible/);
  assert.match(ler("components/shell/Topbar.tsx"), /aria-label="Abrir menu" aria-expanded=\{menuAberto\}/);
  assert.match(ler("components/shell/Sidebar.tsx"), /e\.key === "Escape"/);
});

test("todo quadro de arrastar também move sem arrastar", () => {
  for (const p of ["backlog/page.tsx", "components/TasksKanbanTab.tsx", "components/painel/SprintKanbanBoard.tsx"]) {
    const s = ler(p);
    assert.match(s, /onDrop=/, p);
    assert.match(s, /<MoverCard/, p);
  }
  const css = ler("globals.css");
  assert.match(css, /\.ds-mover \{ display: none; \}/);
  assert.match(css, /@media \(hover: none\), \(max-width: 860px\) \{\n  \.ds-mover \{ display: flex/);
});

test("mover pelo controle passa pela mesma confirmação e permissão do arrasto nas tasks", () => {
  const s = ler("components/TasksKanbanTab.tsx");
  assert.match(s, /onMover=\{\(destino\) => pedirMovimento\(t, destino\)\}/);
  assert.match(s, /function pedirMovimento[\s\S]{0,200}podeArrastar\(task\)[\s\S]{0,700}setPendingMove/);
});

test("campos têm 16px no celular, para o iPhone não aproximar a tela", () => {
  assert.match(ler("globals.css"), /@media \(max-width: 700px\) \{[\s\S]*?font-size: 16px !important/);
});

test("linhas de formulário dos documentos têm um rótulo por campo", () => {
  for (const p of ["components/SprintDocModal.tsx", "components/RetroModal.tsx"]) {
    const s = ler(p);
    assert.equal(s.match(/className="ds-linha-cabecalho"/g).length, s.match(/<LinhaForm key/g).length, p);
  }
});
