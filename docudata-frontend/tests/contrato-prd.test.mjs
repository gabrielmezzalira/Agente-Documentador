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

test("projeto marcado como sem PRD não é cobrado, e o contrato continua exigido", () => {
  assert.match(regras, /!\(semPrd && t === "prd"\) && !docs\.some/);
  assert.match(form, /!\(semPrd && t === "prd"\)/);
  assert.match(form, /sem_prd: semPrd/);
  assert.match(pagina, /documentosPendentes\(project, docsContrato, semPrd\)/);
});

test("arquivo grande vai em partes que cabem no proxy, com o limite igual ao do servidor", () => {
  const api = ler("lib/api.ts");
  assert.match(api, /const PARTE_BYTES = 4 \* 1024 \* 1024;/);
  assert.match(api, /documentos-partes\/\$\{envio\}\/\$\{n\}/);
  const servidor = readFileSync(new URL("../../docudata-backend/services/projeto_contrato.py", import.meta.url), "utf8");
  assert.equal(regras.match(/ARQUIVO_MAX_MB = (\d+)/)[1], servidor.match(/^MAX_MB = (\d+)/m)[1]);
  assert.match(ler("components/CampoArquivo.tsx"), /até \{ARQUIVO_MAX_MB\} MB/);
});

test("aba Escopo mostra o contrato anexado e extrai direto dele", () => {
  assert.match(escopo, /funcList\.length === 0 && anexos\.length > 0/);
  assert.match(escopo, /handleAnalisar\("anexo"\)/);
});
