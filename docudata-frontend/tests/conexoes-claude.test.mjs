import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { voltarSeguro } from "../app/lib/voltar.mjs";

const ler = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");

test("api: conexões com o Claude", () => {
  const api = ler("app/lib/api.ts");
  for (const t of ["export interface ConexaoClaude", "export async function verPedidoClaude", "export async function consentirClaude",
    "export async function recusarClaude", "export async function listarConexoesClaude", "export async function desconectarClaude",
    "`${API}/mcp-oauth/pedido/${encodeURIComponent(pedido)}`", "`${API}/mcp-oauth/conexoes/${encodeURIComponent(clientId)}`",
    "export { voltarSeguro } from \"./voltar.mjs\""]) {
    assert.ok(api.includes(t), t);
  }
});

test("login volta para onde a pessoa estava, só caminho relativo", () => {
  const login = ler("app/login/page.tsx");
  assert.ok(login.includes("useSearchParams"));
  assert.ok(login.includes("voltarSeguro("));
  const guard = ler("app/components/AuthGuard.tsx");
  assert.ok(guard.includes("/login?voltar="));
});

test("voltarSeguro bloqueia redirecionamento para fora", () => {
  for (const ruim of ["//evil.com", "/\\evil.com", "/\t/evil.com", "/\n/evil.com", "https://x", "/.//evil.com", "/a/..//evil.com", "/%2e//evil.com", "/./\\evil.com", "javascript:alert(1)", null, ""]) {
    assert.equal(voltarSeguro(ruim), "/", JSON.stringify(ruim));
  }
  assert.equal(voltarSeguro("/projects/1?a=b#c"), "/projects/1?a=b#c");
});

test("tela de consentimento", () => {
  const c = ler("app/conectar-claude/page.tsx");
  for (const t of ["Conectar o Claude à sua conta", "Permitir", "Cancelar", "o mesmo que você faz no site",
    "consentirClaude(", "recusarClaude(", "window.location.href = ", "Suspense", "você volta para"]) {
    assert.ok(c.includes(t), t);
  }
});

test("página de conexões: tutorial, exemplos por papel, lista e desconectar", () => {
  const c = ler("app/conexoes-claude/page.tsx");
  for (const t of ["Conexões com o Claude", "Copiar URL", "NEXT_PUBLIC_MCP_URL", "Conectores", "Adicionar conector personalizado",
    "quais tasks estão comigo?", "registra a daily de hoje", "quem ainda não foi avaliado nesta sprint?",
    "Desconectar", "listarConexoesClaude(", "desconectarClaude(", "Último uso", "Não foi possível copiar", "aria-live"]) {
    assert.ok(c.includes(t), t);
  }
  const nav = ler("app/components/shell/navItems.ts");
  assert.ok(nav.includes('href: "/conexoes-claude"'));
  assert.ok(nav.includes('{ prefixo: "/conexoes-claude", titulo: "Conexões com o Claude" }'));
  assert.ok(ler("app/components/shell/Icon.tsx").includes("plug:"));
});
