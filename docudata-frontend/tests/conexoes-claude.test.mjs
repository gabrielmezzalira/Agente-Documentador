import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const ler = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");

test("api: conexões com o Claude", () => {
  const api = ler("app/lib/api.ts");
  for (const t of ["export interface ConexaoClaude", "export async function verPedidoClaude", "export async function consentirClaude",
    "export async function recusarClaude", "export async function listarConexoesClaude", "export async function desconectarClaude",
    "`${API}/mcp-oauth/pedido/${encodeURIComponent(pedido)}`", "`${API}/mcp-oauth/conexoes/${encodeURIComponent(clientId)}`",
    "export function voltarSeguro"]) {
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
