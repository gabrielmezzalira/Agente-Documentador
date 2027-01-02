import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const ler = (p) => readFileSync(new URL(p, import.meta.url), "utf-8");
const PAGE = ler("../app/[subarea]/projects/[id]/page.tsx");
const RITOS = ler("../app/components/ritos/RitosProjeto.tsx");
const MODAL = ler("../app/components/ritos/RegistroModal.tsx");
const VISUAL = ler("../app/components/ritos/visual.ts");
const SERVIDOR = ler("../../docudata-backend/services/ritos.py");

test("ritos só em Tech, e o lembrete só para quem gere", () => {
  assert.match(PAGE, /project\.subarea === "dados" && \(podeGerir\(cargo\) \|\| somenteLeitura\) && <RitosProjeto/);
  assert.match(PAGE, /project\?\.subarea === "dados" && podeGerir\(cargo\) && activeTab !== "agenda" && \(\s*<AvisoRitos/);
  assert.match(PAGE, /abrirNoProjeto=\{project\.subarea === "dados"\}/);
});

test("os tipos da tela são os mesmos do servidor", () => {
  const tela = [...VISUAL.matchAll(/value: "(\w+)"/g)].map((m) => m[1]).sort();
  const servidor = [...SERVIDOR.match(/^TIPOS = \(([^)]+)\)/m)[1].matchAll(/"(\w+)"/g)].map((m) => m[1]).sort();
  assert.deepEqual(tela, servidor);
});

test("registro separa online, presencial e não aconteceu", () => {
  for (const v of ["online", "presencial", "nao_aconteceu"]) assert.match(MODAL, new RegExp(`value: "${v}"`));
  assert.match(MODAL, /A chamada não foi transcrita/);
  assert.match(RITOS, /if \(desligado\) return null/);
});

test("relatório da sprint abre depois da avaliação, só em Tech", () => {
  assert.match(PAGE, /if \(project\?\.subarea === "dados"\) setRelatorioSprint\(avaliacaoModal\.sprintNumero\)/);
  assert.match(RITOS, /i\.tipo === "relatorio"/);
});

test("relatório tem um botão para a liderança e outro para o operacional", () => {
  const modal = ler("../app/components/ritos/RelatorioModal.tsx");
  assert.match(modal, /salvar\("lideranca"\)/);
  assert.match(modal, /salvar\("operacional"\)/);
  assert.match(modal, /O operacional nunca vê este campo/);
  assert.match(ler("../app/perfil/page.tsx"), /aba === "relatorios" \? <MeusRelatorios/);
});

test("painel de ritos no Acompanhamento só com Tech na tela", () => {
  assert.match(ler("../app/acompanhamento/page.tsx"), /v !== "ritos" \|\| subarea === "dados" \|\| subarea === "todos"/);
});

test("rito não marcado abre a janela de marcar ou vincular, só para quem gere", () => {
  const modal = ler("../app/components/ritos/VincularRito.tsx");
  assert.match(RITOS, /pode && i\.status === "nao_marcado" && <Button/);
  assert.match(modal, /Já está no meu Google Calendar/);
  assert.match(modal, /Só você vê esta lista/);
  assert.match(modal, /criado\.current \?\?=/); // tentar de novo não cria outra reunião
});
