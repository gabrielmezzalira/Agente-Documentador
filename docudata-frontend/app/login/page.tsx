"use client";

import { Suspense, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { login, voltarSeguro } from "../lib/api";
import AuthBrand from "../components/shell/AuthBrand";

function LoginForm() {
  const router = useRouter();
  const params = useSearchParams();
  const [email, setEmail] = useState("");
  const [senha, setSenha] = useState("");
  const [err, setErr] = useState("");
  const [loading, setLoading] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setLoading(true);
    setErr("");
    try {
      await login(email, senha);
      router.push(voltarSeguro(params.get("voltar")));
      router.refresh();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Erro ao fazer login");
    } finally {
      setLoading(false);
    }
  }

  return (
    <main style={{ minHeight: "100vh", display: "flex", alignItems: "center", justifyContent: "center", padding: 24 }}>
      <div style={{ width: "100%", maxWidth: 380 }}>
        <AuthBrand title="Entrar" />

        <div style={cardStyle}>
          <form onSubmit={handleSubmit} style={{ display: "flex", flexDirection: "column", gap: 14 }}>
            <div>
              <label style={labelStyle}>Email</label>
              <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required style={inputStyle} placeholder="voce@citi.org.br" />
            </div>
            <div>
              <label style={labelStyle}>Senha</label>
              <input type="password" value={senha} onChange={(e) => setSenha(e.target.value)} required style={inputStyle} />
              <div style={{ textAlign: "right", marginTop: 6 }}>
                <a href="/esqueci-senha" style={{ fontSize: 12, color: "var(--ds-muted)" }}>Esqueci minha senha</a>
              </div>
            </div>
            {err && <p style={{ color: "var(--ds-red)", fontSize: 13 }}>{err}</p>}
            <button type="submit" disabled={loading} style={btnPrimary}>
              {loading ? "Entrando..." : "Entrar"}
            </button>
          </form>
        </div>

        <div style={{ textAlign: "center", marginTop: 20 }}>
          <span style={{ fontSize: 13, color: "var(--ds-muted)" }}>Ainda não tem conta? </span>
          <a href="/cadastro" style={{ fontSize: 13, fontWeight: 700, color: "var(--ds-green)" }}>
            Cadastre-se
          </a>
        </div>
      </div>
    </main>
  );
}

const cardStyle: React.CSSProperties = {
  background: "linear-gradient(180deg, var(--ds-card-top) 0%, var(--ds-card-bottom) 100%)",
  border: "1px solid var(--ds-inner-border)",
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
  background: "var(--ds-inner)",
  border: "1px solid var(--ds-inner-border)",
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
  fontFamily: "inherit",
  cursor: "pointer",
  marginTop: 4,
};

export default function LoginPage() {
  return (
    <Suspense fallback={null}>
      <LoginForm />
    </Suspense>
  );
}
