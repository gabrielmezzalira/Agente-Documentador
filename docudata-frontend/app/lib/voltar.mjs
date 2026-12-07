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
    const destino = u.pathname + u.search + u.hash;
    // A normalização pode deixar "//" no começo (ex.: "/.//evil.com"), que viraria outro site.
    return u.origin === "http://x.invalid" && !destino.startsWith("//") ? destino : "/";
  } catch {
    return "/";
  }
}
