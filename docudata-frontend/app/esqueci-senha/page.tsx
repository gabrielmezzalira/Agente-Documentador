"use client";

import { useState } from "react";
import { forgotPassword } from "../lib/api";
import AuthBrand from "../components/shell/AuthBrand";

export default function EsqueciSenhaPage() {
  const [email, setEmail] = useState("");
  const [enviado, setEnviado] = useState(false);
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState("");

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setLoading(true);
    setErr("");
    try {
      await forgotPassword(email);
      setEnviado(true);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Erro ao solicitar redefinição");
    } finally {
      setLoading(false);
    }
  }

  return (
    <main style={{ minHeight: "100vh", display: "flex", alignItems: "center", justifyContent: "center", padding: 24 }}>
      <div style={{ width: "100%", maxWidth: 380 }}>
        <AuthBrand title="Esqueci minha senha" />

        <div style={cardStyle}>
          {enviado ? (
            <p style={{ fontSize: 14, color: "var(--ds-text-2)", lineHeight: 1.6 }}>
              Se o e-mail existir, você vai receber um link de redefinição em instantes. O link expira em 30 minutos.
            </p>
          ) : (
            <form onSubmit={handleSubmit} style={{ display: "flex", flexDirection: "column", gap: 14 }}>
              <div>
                <label style={labelStyle}>Email</label>
                <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required style={inputStyle} placeholder="voce@citi.org.br" />
              </div>
              {err && <p style={{ color: "var(--ds-red)", fontSize: 13 }}>{err}</p>}
              <button type="submit" disabled={loading} style={btnPrimary}>
                {loading ? "Enviando..." : "Enviar link de redefinição"}
              </button>
            </form>
          )}
        </div>

        <div style={{ textAlign: "center", marginTop: 20 }}>
          <a href="/login" style={{ fontSize: 13, fontWeight: 700, color: "var(--ds-green)" }}>
            Voltar para o login
          </a>
        </div>
      </div>
    </main>
  );
}

const cardStyle: React.CSSProperties = {
  background: "linear-gradient(180deg, var(--ds-card-top) 0%, var(--ds-card-bottom) 100%)",
  border: "1px solid rgb(var(--ds-accent-rgb) / 0.2)",
  borderRadius: 16,
  boxShadow: "inset 0 1px 0 rgb(var(--ds-accent-rgb) / 0.12), 0 12px 32px rgba(0,0,0,0.45)",
  padding: "28px 26px",
};

const labelStyle: React.CSSProperties = {
  display: "block",
  fontFamily: "'Geist Mono', ui-monospace, monospace",
  fontSize: 11,
  fontWeight: 500,
  marginBottom: 8,
  color: "var(--ds-muted)",
  letterSpacing: "0.16em",
  textTransform: "uppercase",
};

const inputStyle: React.CSSProperties = {
  width: "100%",
  height: 42,
  padding: "0 14px",
  background: "rgb(var(--ds-accent-rgb) / 0.055)",
  border: "1px solid rgb(var(--ds-accent-rgb) / 0.17)",
  borderRadius: 10,
  fontSize: 14,
  outline: "none",
  color: "var(--ds-text)",
  fontFamily: "inherit",
};

const btnPrimary: React.CSSProperties = {
  background: "var(--ds-green-fill)",
  color: "var(--ds-on-green)",
  border: "1px solid var(--ds-green)",
  borderRadius: 10,
  padding: "11px 18px",
  fontSize: 14,
  fontWeight: 600,
  boxShadow: "0 0 24px rgb(var(--ds-accent-rgb) / 0.25)",
  fontFamily: "inherit",
  cursor: "pointer",
  marginTop: 4,
};
