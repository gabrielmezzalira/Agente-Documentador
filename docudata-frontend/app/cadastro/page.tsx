"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { getEmailConfirmado, listOperacionaisSemConta, signupClaim, signupNovo, type OperacionalSemConta } from "../lib/api";
import AuthBrand from "../components/shell/AuthBrand";
import BotaoGoogle from "../components/BotaoGoogle";

export default function CadastroPage() {
  const router = useRouter();
  const [modo, setModo] = useState<"lista" | "claim" | "novo">("lista");
  const [operacionais, setOperacionais] = useState<OperacionalSemConta[]>([]);
  const [selecionado, setSelecionado] = useState<OperacionalSemConta | null>(null);
  const [nome, setNome] = useState("");
  // Confirmado no Google (opcional): undefined = ainda buscando; null = a pessoa digita o e-mail.
  const [confirmado, setConfirmado] = useState<string | null>();
  const [email, setEmail] = useState("");
  const [senha, setSenha] = useState("");
  const [githubLogin, setGithubLogin] = useState("");
  const [githubEmail, setGithubEmail] = useState("");
  const [err, setErr] = useState("");
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    getEmailConfirmado().then((c) => {
      setConfirmado(c?.email ?? null);
      if (c) setNome(c.nome);
    }).catch(() => setConfirmado(null));
    listOperacionaisSemConta().then(setOperacionais).catch(() => setOperacionais([]));
  }, []);

  async function handleClaim(e: React.FormEvent) {
    e.preventDefault();
    if (!selecionado) return;
    setLoading(true);
    setErr("");
    try {
      await signupClaim(selecionado.operacional_id, confirmado ? undefined : email, senha, githubLogin, githubEmail);
      router.push("/");
      router.refresh();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Erro ao criar conta");
    } finally {
      setLoading(false);
    }
  }

  async function handleNovo(e: React.FormEvent) {
    e.preventDefault();
    setLoading(true);
    setErr("");
    try {
      await signupNovo(nome, confirmado ? undefined : email, senha, githubLogin, githubEmail);
      router.push("/");
      router.refresh();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Erro ao criar conta");
    } finally {
      setLoading(false);
    }
  }

  return (
    <main style={{ minHeight: "100vh", display: "flex", alignItems: "center", justifyContent: "center", padding: 24 }}>
      <div style={{ width: "100%", maxWidth: 420 }}>
        <AuthBrand title="Criar conta" />

        <div style={cardStyle}>
          {confirmado !== undefined && modo === "lista" && (
            <div>
              {!confirmado && (
                <>
                  <BotaoGoogle>Continuar com o Google do CITi</BotaoGoogle>
                  <p style={{ fontSize: 12.5, color: "var(--ds-muted)", lineHeight: 1.5, margin: "10px 0 18px" }}>
                    É opcional. Sem e-mail do CITi, como no processo seletivo, siga abaixo com o seu e-mail.
                  </p>
                </>
              )}
              <p style={{ fontSize: 13, color: "var(--ds-muted)", marginBottom: 14 }}>Você já é operacional em algum projeto?</p>
              <div style={{ display: "flex", flexDirection: "column", gap: 8, maxHeight: 260, overflowY: "auto" }}>
                {operacionais.map((op) => (
                  <button
                    key={op.operacional_id}
                    onClick={() => { setSelecionado(op); setModo("claim"); }}
                    style={pickBtnStyle}
                  >
                    <span style={{ fontWeight: 600, color: "var(--ds-text)" }}>{op.nome}</span>
                    <span style={{ color: "var(--ds-muted)", fontSize: 12, marginLeft: 8 }}>{op.project_name}</span>
                  </button>
                ))}
                {operacionais.length === 0 && (
                  <p style={{ fontSize: 13, color: "var(--ds-dim)" }}>Nenhum operacional pendente de conta no momento.</p>
                )}
              </div>
              <button onClick={() => setModo("novo")} style={destaqueBtnStyle}>
                Não me encontrei na lista, sou novo
              </button>
            </div>
          )}

          {modo === "claim" && selecionado && (
            <form onSubmit={handleClaim} style={{ display: "flex", flexDirection: "column", gap: 14 }}>
              <p style={{ fontSize: 13, color: "var(--ds-text-2)" }}>
                Criando conta para <strong>{selecionado.nome}</strong> no projeto <strong>{selecionado.project_name}</strong>
              </p>
              <div>
                <label style={labelStyle}>Seu email</label>
                <input
                  type="email" autoComplete="username" required value={confirmado ?? email} readOnly={!!confirmado}
                  onChange={(e) => setEmail(e.target.value)}
                  style={confirmado ? { ...inputStyle, color: "var(--ds-muted)" } : inputStyle}
                />
              </div>
              <div>
                <label style={labelStyle}>Crie uma senha</label>
                <input type="password" autoComplete="new-password" value={senha} onChange={(e) => setSenha(e.target.value)} required minLength={6} style={inputStyle} />
              </div>
              <div>
                <label style={labelStyle}>Usuário do GitHub</label>
                <input value={githubLogin} onChange={(e) => setGithubLogin(e.target.value)} required style={inputStyle} placeholder="ex: joaosilva" />
              </div>
              <div>
                <label style={labelStyle}>Email do GitHub</label>
                <input type="email" value={githubEmail} onChange={(e) => setGithubEmail(e.target.value)} required style={inputStyle} placeholder="pode ser diferente do email de login" />
                <p style={{ marginTop: 6, fontSize: 12, color: "var(--ds-dim)", lineHeight: 1.5 }}>
                  O que conta para reconhecer seus commits é o email que o Git usa no seu
                  computador, informado aqui.
                </p>
              </div>
              {err && <p style={{ color: "var(--ds-red)", fontSize: 13 }}>{err}</p>}
              <button type="submit" disabled={loading} style={btnPrimary}>{loading ? "Criando..." : "Criar conta"}</button>
              <button type="button" onClick={() => setModo("lista")} style={btnGhost}>Voltar</button>
            </form>
          )}

          {modo === "novo" && (
            <form onSubmit={handleNovo} style={{ display: "flex", flexDirection: "column", gap: 14 }}>
              <div>
                <label style={labelStyle}>Seu nome</label>
                <input value={nome} onChange={(e) => setNome(e.target.value)} required style={inputStyle} />
              </div>
              <div>
                <label style={labelStyle}>Seu email</label>
                <input
                  type="email" autoComplete="username" required value={confirmado ?? email} readOnly={!!confirmado}
                  onChange={(e) => setEmail(e.target.value)}
                  style={confirmado ? { ...inputStyle, color: "var(--ds-muted)" } : inputStyle}
                />
              </div>
              <div>
                <label style={labelStyle}>Crie uma senha</label>
                <input type="password" autoComplete="new-password" value={senha} onChange={(e) => setSenha(e.target.value)} required minLength={6} style={inputStyle} />
              </div>
              <div>
                <label style={labelStyle}>Usuário do GitHub</label>
                <input value={githubLogin} onChange={(e) => setGithubLogin(e.target.value)} required style={inputStyle} placeholder="ex: joaosilva" />
              </div>
              <div>
                <label style={labelStyle}>Email do GitHub</label>
                <input type="email" value={githubEmail} onChange={(e) => setGithubEmail(e.target.value)} required style={inputStyle} placeholder="pode ser diferente do email de login" />
                <p style={{ marginTop: 6, fontSize: 12, color: "var(--ds-dim)", lineHeight: 1.5 }}>
                  O que conta para reconhecer seus commits é o email que o Git usa no seu
                  computador, informado aqui.
                </p>
              </div>
              {err && <p style={{ color: "var(--ds-red)", fontSize: 13 }}>{err}</p>}
              <button type="submit" disabled={loading} style={btnPrimary}>{loading ? "Criando..." : "Criar conta"}</button>
              <button type="button" onClick={() => setModo("lista")} style={btnGhost}>Voltar</button>
            </form>
          )}
        </div>

        <div style={{ textAlign: "center", marginTop: 20 }}>
          <span style={{ fontSize: 13, color: "var(--ds-muted)" }}>Já tem conta? </span>
          <a href="/login" style={{ fontSize: 13, fontWeight: 700, color: "var(--ds-green)" }}>
            Entrar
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
};

const btnGhost: React.CSSProperties = {
  fontSize: 13,
  background: "none",
  border: "none",
  color: "var(--ds-muted)",
  cursor: "pointer",
  padding: 0,
};

const pickBtnStyle: React.CSSProperties = {
  textAlign: "left",
  padding: "10px 14px",
  border: "1px solid var(--ds-inner-border)",
  borderRadius: 8,
  background: "var(--ds-modal-bg)",
  cursor: "pointer",
  fontSize: 13,
};

const destaqueBtnStyle: React.CSSProperties = {
  marginTop: 18,
  width: "100%",
  textAlign: "center",
  padding: "11px 14px",
  borderRadius: 8,
  border: "1px solid rgb(var(--ds-accent-rgb) / 0.35)",
  background: "rgb(var(--ds-accent-rgb) / 0.12)",
  color: "var(--ds-green)",
  fontSize: 13,
  fontWeight: 700,
  cursor: "pointer",
};
