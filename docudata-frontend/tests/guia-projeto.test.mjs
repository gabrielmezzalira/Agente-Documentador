import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const ler = (p) => readFileSync(new URL(`../app/${p}`, import.meta.url), "utf8");
const guia = ler("components/GuiaProjeto.tsx");
const pagina = ler("[subarea]/projects/[id]/page.tsx");

test("guia só para quem gere, em projeto novo de Tech ou PTA", () => {
  assert.match(guia, /podeGerir && !visaoProduto && !project\.is_delivered/);
  assert.match(guia, /DIAS_DE_GUIA = 30;/);
  assert.match(pagina, /podeGerir: podeGerir\(cargo\), visaoProduto/);
});

test("com o guia aberto, os avisos que pedem a mesma coisa esperam", () => {
  for (const aviso of ["AvisoContratoPendente", "PendenciasPlanejamento"]) {
    assert.match(pagina, new RegExp(`!guia\\.ocupaOTopo && podeGerir\\(cargo\\) && \\(\\s*<${aviso}`));
  }
  assert.match(pagina, /!guia\.ocupaOTopo && githubVisible/);
});

test("fechar e pular ficam guardados no navegador e dá para voltar", () => {
  assert.match(guia, /localStorage\.setItem\(chave\(id!\)/);
  assert.match(guia, /Continuar a configuração/);
  assert.match(guia, /Pular por enquanto/);
});
