import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const ler = (p) => readFileSync(new URL(`../app/${p}`, import.meta.url), "utf8");
const form = ler("[subarea]/projects/new/page.tsx");
const pagina = ler("[subarea]/projects/[id]/page.tsx");
const escopo = ler("components/EscopoTab.tsx");
const regras = ler("lib/contrato.ts");

test("formulário só envia com os documentos obrigatórios da área", () => {
  assert.match(regras, /dados: \["contrato", "prd"\]/);
  assert.match(regras, /dev: \["contrato"\]/);
  assert.match(regras, /pta: \[\]/);
  assert.match(form, /TIPOS_CONTRATO\.some\(faltaDocumento\)\) return;/);
});

test("arquivos sobem antes de criar o projeto, e tentar de novo não reenvia", () => {
  assert.ok(form.indexOf("await enviarDocumentoRascunho") < form.indexOf("await createProjectComDocumentos"));
  assert.match(form, /enviados\.current\[t\]\?\.arquivo !== arquivo/);
});

test("aviso de pendência só para quem gere; operacional não busca os documentos", () => {
  assert.match(pagina, /podeGerir\(cargo\) && \(\s*<AvisoContratoPendente/);
  assert.match(pagina, /const podeVerContrato = !!project && \(podeGerir\(cargo\) \|\| ehObservador\(cargo\)\);/);
  assert.match(pagina, /podeVerContrato && docsContrato && \(activeTab === "documentos" \|\| activeTab === "p_documentos"\)/);
});

test("importação começa pelos anexos quando eles existem", () => {
  assert.match(escopo, /anexos\.length \? \["anexo", "arquivo", "texto"\] : \["arquivo", "texto"\]/);
  assert.match(escopo, /importarFuncionalidadesAnexo\(projectId\)/);
});
