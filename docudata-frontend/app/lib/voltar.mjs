/**
 * Só aceita caminho do próprio site. Resolve contra uma origem fixa para pegar
 * truques que o parser de URL normaliza (ex.: "/\evil.com", "/<tab>/evil.com").
 * @param {string | null} valor
 * @returns {string}
 */
export function voltarSeguro(valor) {
  if (!valor || !valor.startsWith("/")) return "/";
  try {
    const u = new URL(valor, "http://x.invalid");
    return u.origin === "http://x.invalid" ? u.pathname + u.search + u.hash : "/";
  } catch {
    return "/";
  }
}
