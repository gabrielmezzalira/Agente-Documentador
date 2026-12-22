import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const ler = (p) => readFileSync(new URL(p, import.meta.url), "utf-8");
const NOVO = ler("../app/[subarea]/projects/new/page.tsx");
const PAGE = ler("../app/[subarea]/projects/[id]/page.tsx");
const BUSCA = ler("../app/components/BuscaPessoa.tsx");
const PERFIL = ler("../app/components/produto/perfil.ts");

test("criar projeto pede gerente e squad, escolhidos pela busca, sem texto livre de squad", () => {
  assert.doesNotMatch(NOVO, /Squad \(opcional\)/);
  assert.match(NOVO, /label="Gerente do projeto"[^>]*required/);
  assert.match(NOVO, /label="Operacionais do squad"[^>]*required/);
  assert.match(NOVO, /gerente_pessoa_id: gerente!\.pessoa_id, operacionais: squad/);
  assert.match(NOVO, /if \(faltaGerente \|\| faltaSquad\) return;/);
});

test("busca filtra enquanto digita, sem acento e sem maiúscula", () => {
  assert.match(BUSCA, /normalize\("NFD"\)/);
  assert.match(BUSCA, /partes\.every\(\(p\) => alvo\.includes\(p\)\)/);
  assert.match(BUSCA, /role="combobox"/);
});

test("Configurações usa a busca para gerente e operacionais", () => {
  assert.doesNotMatch(PAGE, /Selecione um gerente/);
  assert.doesNotMatch(PAGE, /Já trabalha em outro projeto\?/);
  assert.match(PAGE, /rotulo="Gerente a vincular"/);
  assert.match(PAGE, /rotulo="Buscar pessoa no DocuData"/);
});

test("Produto não mostra GitHub: decidido pelo perfil", () => {
  assert.match(PAGE, /const comRepositorios = project \? temRepositorios\(project\) : false;/);
  assert.match(PAGE, /if \(!comRepositorios\) return;/);
  assert.match(PERFIL, /project\.perfil\.tem_repositorios/);
});
