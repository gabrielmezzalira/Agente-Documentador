/* Quadros do vídeo de tutorial: telas simplificadas desenhadas num palco de 640×400. */
import type { CSSProperties, ReactNode } from "react";
import { ds } from "../lib/ds";

/** Progresso de 0 a 1 de um trecho [a, b] dentro da cena. */
export const entre = (p: number, a: number, b: number) => Math.max(0, Math.min((p - a) / (b - a), 1));

const absoluto = (x: number, y: number, w: number, h: number): CSSProperties => ({ position: "absolute", left: x, top: y, width: w, height: h });

export function Janela({ titulo, x = 20, y = 16, w = 600, h = 340, children, opacidade = 1 }: {
  titulo: string; x?: number; y?: number; w?: number; h?: number; children: ReactNode; opacidade?: number;
}) {
  return (
    <div style={{ ...absoluto(x, y, w, h), borderRadius: 12, overflow: "hidden", background: ds.bg, border: `1px solid ${ds.borderStrong}`,
      boxShadow: "0 12px 30px rgb(0 0 0 / .25)", opacity: opacidade, transform: `scale(${0.96 + 0.04 * opacidade})` }}>
      <div style={{ height: 28, display: "flex", alignItems: "center", gap: 6, padding: "0 12px", background: ds.surface2,
        borderBottom: `1px solid ${ds.border}` }}>
        {["#ff5f57", "#febc2e", "#28c840"].map((c) => <span key={c} style={{ width: 9, height: 9, borderRadius: 9, background: c }} />)}
        <span style={{ flex: 1, textAlign: "center", fontSize: 11, color: ds.muted, marginRight: 40 }}>{titulo}</span>
      </div>
      <div style={{ position: "relative", height: h - 28 }}>{children}</div>
    </div>
  );
}

export function Botao({ children, primario, ativo, style }: { children: ReactNode; primario?: boolean; ativo?: boolean; style?: CSSProperties }) {
  return (
    <span style={{ display: "inline-flex", alignItems: "center", height: 30, padding: "0 14px", borderRadius: 8, fontSize: 12.5, fontWeight: 600,
      background: primario ? ds.greenFill : ativo ? ds.greenSoft : ds.surface3, color: primario ? ds.onGreen : ativo ? ds.green : ds.text,
      border: `1px solid ${primario ? "transparent" : ativo ? ds.greenLine : ds.border}`, ...style }}>
      {children}
    </span>
  );
}

function Aviso({ children, p }: { children: ReactNode; p: number }) {
  return (
    <div style={{ position: "absolute", right: 34, bottom: 58, display: "flex", alignItems: "center", gap: 8, padding: "8px 12px",
      borderRadius: 10, background: ds.surface2, border: `1px solid ${ds.greenLine}`, fontSize: 12, color: ds.text,
      opacity: p, transform: `translateY(${(1 - p) * 10}px)`, boxShadow: "0 8px 20px rgb(0 0 0 / .25)", zIndex: 20 }}>
      <span style={{ color: ds.green, fontWeight: 700 }}>✓</span>{children}
    </div>
  );
}

function Campo({ rotulo, valor, w = 260 }: { rotulo: string; valor: string; w?: number }) {
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 4, width: w }}>
      <span style={{ fontSize: 11, color: ds.muted }}>{rotulo}</span>
      <span style={{ height: 30, borderRadius: 7, border: `1px solid ${ds.border}`, background: ds.inner, padding: "0 10px",
        display: "flex", alignItems: "center", fontSize: 12, color: ds.text, overflow: "hidden", whiteSpace: "nowrap" }}>
        {valor}<span style={{ width: 1, height: 14, background: valor ? "transparent" : ds.muted }} />
      </span>
    </div>
  );
}

const digitar = (texto: string, k: number) => texto.slice(0, Math.round(texto.length * k));

// ---------- Cenas compartilhadas ----------

const MENU_CONFIG = ["Geral", "Conta", "Conectores", "Desenvolvedor"];

function ClaudeConfig({ selecionado, children }: { selecionado: string | null; children?: ReactNode }) {
  return (
    <Janela titulo="Claude · Configurações">
      <div style={{ position: "absolute", left: 0, top: 0, bottom: 0, width: 150, borderRight: `1px solid ${ds.border}`, padding: 12,
        display: "flex", flexDirection: "column", gap: 4 }}>
        {MENU_CONFIG.map((m) => (
          <span key={m} style={{ fontSize: 12.5, padding: "7px 10px", borderRadius: 7, color: m === selecionado ? ds.green : ds.text2,
            background: m === selecionado ? ds.greenSoft : "transparent", fontWeight: m === selecionado ? 600 : 400 }}>{m}</span>
        ))}
      </div>
      <div style={{ position: "absolute", left: 170, top: 16, right: 18, bottom: 16 }}>{children}</div>
    </Janela>
  );
}

export function consentimento(p: number, comLogin: boolean) {
  const emailK = comLogin ? entre(p, 0.08, 0.28) : 1;
  const senhaK = comLogin ? entre(p, 0.3, 0.4) : 1;
  const logado = !comLogin || p > 0.48;
  const permitido = p > (comLogin ? 0.8 : 0.62);
  return (
    <Janela titulo="docudata · Conectar ao Claude">
      <div style={{ position: "absolute", left: 170, top: 30, width: 260, display: "flex", flexDirection: "column", gap: 14, alignItems: "stretch" }}>
        <span style={{ fontSize: 16, fontWeight: 700, color: ds.white }}>{permitido ? "Conectado" : logado ? "Permitir acesso?" : "Entrar no DocuData"}</span>
        {permitido ? (
          <span style={{ fontSize: 12.5, color: ds.text2, lineHeight: 1.6 }}>
            <span style={{ color: ds.green, fontWeight: 700 }}>✓ </span>Pode voltar para o Claude. Ele usa o DocuData com a sua conta.
          </span>
        ) : logado ? (
          <>
            <span style={{ fontSize: 12.5, color: ds.text2, lineHeight: 1.6 }}>O Claude vai ver e fazer só o que você vê e faz no site.</span>
            <div style={{ display: "flex", gap: 8 }}><Botao>Cancelar</Botao><Botao primario>Permitir</Botao></div>
          </>
        ) : (
          <>
            <Campo rotulo="E-mail" valor={digitar("voce@citi.org.br", emailK)} />
            <Campo rotulo="Senha" valor={"•".repeat(Math.round(8 * senhaK))} />
            <Botao primario style={{ justifyContent: "center" }}>Entrar</Botao>
          </>
        )}
      </div>
    </Janela>
  );
}

const CURSOR_CONSENT_LOGIN = [
  { at: 0, x: 520, y: 330 }, { at: 0.06, x: 320, y: 150, clique: true }, { at: 0.29, x: 320, y: 213, clique: true },
  { at: 0.44, x: 320, y: 258, clique: true }, { at: 0.6, x: 420, y: 300 }, { at: 0.76, x: 322, y: 182, clique: true }, { at: 1, x: 360, y: 240 },
];

export function chat(p: number) {
  const menu = p > 0.18 && p < 0.52;
  const ligado = p > 0.42;
  const pergunta = digitar("quais tasks estão comigo?", entre(p, 0.55, 0.78));
  const enviou = p > 0.82;
  return (
    <Janela titulo="Claude">
      <div style={{ position: "absolute", left: 60, right: 60, top: 20, display: "flex", flexDirection: "column", gap: 10 }}>
        {enviou && (
          <>
            <span style={{ alignSelf: "flex-end", background: ds.surface3, padding: "8px 12px", borderRadius: 10, fontSize: 12.5 }}>quais tasks estão comigo?</span>
            <span style={{ fontSize: 12.5, color: ds.text2, lineHeight: 1.6, opacity: entre(p, 0.86, 0.95) }}>
              <span style={{ color: ds.green }}>● docudata</span> · Você tem 3 tasks em andamento no projeto…
            </span>
          </>
        )}
      </div>
      <div style={{ position: "absolute", left: 60, right: 60, bottom: 22, height: 48, borderRadius: 12, border: `1px solid ${ds.borderStrong}`,
        background: ds.surface, display: "flex", alignItems: "center", gap: 10, padding: "0 10px" }}>
        <span style={{ width: 26, height: 26, borderRadius: 7, display: "grid", placeItems: "center", background: menu ? ds.greenSoft : ds.surface3,
          color: menu ? ds.green : ds.text, fontSize: 16 }}>+</span>
        <span style={{ fontSize: 12.5, color: pergunta && !enviou ? ds.text : ds.muted }}>{enviou ? "Responder…" : pergunta || "Como posso ajudar?"}</span>
      </div>
      {menu && (
        <div style={{ position: "absolute", left: 60, bottom: 78, width: 230, borderRadius: 10, background: ds.surface2, border: `1px solid ${ds.border}`,
          padding: 6, boxShadow: "0 10px 24px rgb(0 0 0 / .3)", opacity: entre(p, 0.18, 0.24) }}>
          <span style={{ display: "block", fontSize: 11, color: ds.muted, padding: "4px 8px" }}>Conectores</span>
          {["Google Drive", "docudata"].map((n) => {
            const on = n !== "docudata" || ligado;
            return (
              <span key={n} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", padding: "7px 8px", borderRadius: 7,
                fontSize: 12.5, background: n === "docudata" ? ds.surface3 : "transparent" }}>
                {n}
                <span style={{ width: 28, height: 16, borderRadius: 16, background: on ? ds.greenFill : ds.borderStrong, position: "relative", transition: "background .2s" }}>
                  <span style={{ position: "absolute", top: 2, left: on ? 14 : 2, width: 12, height: 12, borderRadius: 12, background: "#fff", transition: "left .2s" }} />
                </span>
              </span>
            );
          })}
        </div>
      )}
    </Janela>
  );
}

const CURSOR_CHAT = [
  { at: 0, x: 400, y: 200 }, { at: 0.14, x: 105, y: 310, clique: true }, { at: 0.38, x: 280, y: 255, clique: true },
  { at: 0.52, x: 300, y: 312, clique: true }, { at: 1, x: 330, y: 300 },
];

// ---------- App do computador (mcp-remote) ----------

export const quadrosComputador = {
  node: {
    duracao: 4500,
    cursor: [{ at: 0, x: 520, y: 330 }, { at: 0.45, x: 133, y: 198, clique: true }, { at: 1, x: 260, y: 270 }],
    render: (p: number) => (
      <>
        <Janela titulo="nodejs.org">
          <div style={{ position: "absolute", left: 40, top: 50, display: "flex", flexDirection: "column", gap: 14 }}>
            <span style={{ fontSize: 26, fontWeight: 800, color: ds.white }}>Node.js</span>
            <span style={{ fontSize: 13, color: ds.text2 }}>Baixe a versão LTS para o seu sistema.</span>
            <div style={{ display: "flex", gap: 10 }}><Botao primario ativo={p > 0.45}>Baixar Node.js (LTS)</Botao><Botao>Outras versões</Botao></div>
          </div>
        </Janela>
        <Aviso p={entre(p, 0.55, 0.65)}>Instalador baixado. Abra e clique em Continuar até o fim.</Aviso>
      </>
    ),
  },
  arquivo: {
    duracao: 4500,
    cursor: [{ at: 0, x: 520, y: 120 }, { at: 0.45, x: 157, y: 242, clique: true }, { at: 1, x: 200, y: 300 }],
    render: (p: number) => (
      <>
        <Janela titulo="DocuData · Conexões com o Claude">
          <div style={{ position: "absolute", left: 30, top: 24, right: 30, display: "flex", flexDirection: "column", gap: 12 }}>
            <span style={{ fontSize: 16, fontWeight: 700, color: ds.white }}>App do Claude para computador</span>
            <pre style={{ margin: 0, padding: 12, borderRadius: 8, background: ds.inner, fontSize: 11, color: ds.text2, fontFamily: ds.fontMono }}>
              {'{\n  "mcpServers": {\n    "docudata": { "command": "npx", … }\n  }\n}'}
            </pre>
            <div style={{ display: "flex", gap: 10 }}><Botao primario>Baixar arquivo de configuração</Botao><Botao>Copiar configuração</Botao></div>
          </div>
        </Janela>
        <Aviso p={entre(p, 0.55, 0.65)}>claude_desktop_config.json em Downloads</Aviso>
      </>
    ),
  },
  desenvolvedor: {
    duracao: 5500,
    cursor: [{ at: 0, x: 420, y: 300 }, { at: 0.3, x: 88, y: 185, clique: true }, { at: 0.62, x: 263, y: 137, clique: true }, { at: 1, x: 320, y: 200 }],
    render: (p: number) => (
      <>
        <ClaudeConfig selecionado={p > 0.3 ? "Desenvolvedor" : "Geral"}>
          {p > 0.3 ? (
            <div style={{ display: "flex", flexDirection: "column", gap: 10, opacity: entre(p, 0.3, 0.38) }}>
              <span style={{ fontSize: 14, fontWeight: 700, color: ds.white }}>Servidores MCP locais</span>
              <span style={{ fontSize: 12, color: ds.text2 }}>Nenhum servidor configurado.</span>
              <span><Botao ativo={p > 0.62}>Editar configuração</Botao></span>
            </div>
          ) : (
            <span style={{ fontSize: 14, fontWeight: 700, color: ds.white }}>Geral</span>
          )}
        </ClaudeConfig>
        {p > 0.7 && (
          <Janela titulo="Claude (pasta)" x={250} y={150} w={340} h={180} opacidade={entre(p, 0.7, 0.8)}>
            <div style={{ position: "absolute", left: 24, top: 22, display: "flex", flexDirection: "column", alignItems: "center", gap: 6, width: 110 }}>
              <span style={{ width: 40, height: 50, borderRadius: 6, background: ds.surface3, border: `1px solid ${ds.border}`, display: "grid",
                placeItems: "center", fontSize: 10, color: ds.green, fontFamily: ds.fontMono }}>{"{ }"}</span>
              <span style={{ fontSize: 10.5, textAlign: "center", color: ds.text2 }}>claude_desktop_config.json</span>
            </div>
          </Janela>
        )}
      </>
    ),
  },
  colar: {
    duracao: 5500,
    cursor: [],
    render: (p: number) => {
      const json = '{\n  "mcpServers": {\n    "docudata": {\n      "command": "npx",\n      "args": ["-y", "mcp-remote@0.18.0",\n        "https://…/mcp"]\n    }\n  }\n}';
      return (
        <>
          <Janela titulo="claude_desktop_config.json">
            <pre style={{ margin: 0, padding: "18px 24px", fontSize: 13, lineHeight: 1.6, fontFamily: ds.fontMono, color: ds.text }}>
              {digitar(json, entre(p, 0.05, 0.7))}<span style={{ color: ds.green }}>▍</span>
            </pre>
          </Janela>
          <Aviso p={entre(p, 0.78, 0.88)}>Salvo (⌘S no Mac, Ctrl+S no Windows)</Aviso>
        </>
      );
    },
  },
  reiniciar: {
    duracao: 4200,
    cursor: [],
    render: (p: number) => {
      const apertado = p > 0.15 && p < 0.4;
      const aberto = p < 0.4 || p > 0.75;
      const tecla = (t: string) => (
        <span style={{ minWidth: 46, height: 46, borderRadius: 10, display: "grid", placeItems: "center", fontSize: 18, fontWeight: 700,
          background: apertado ? ds.greenSoft : ds.surface3, color: apertado ? ds.green : ds.text, border: `1px solid ${apertado ? ds.greenLine : ds.border}`,
          transform: apertado ? "translateY(2px)" : "none", boxShadow: apertado ? "none" : `0 3px 0 ${ds.borderStrong}` }}>{t}</span>
      );
      return (
        <>
          <Janela titulo="Claude" opacidade={aberto ? (p > 0.75 ? entre(p, 0.75, 0.88) : 1 - entre(p, 0.32, 0.4)) : 0}>
            <span style={{ position: "absolute", left: 30, top: 24, fontSize: 13, color: ds.text2 }}>
              {p > 0.75 ? "Claude aberto de novo, com o DocuData carregado." : "Fechando o Claude por completo…"}
            </span>
          </Janela>
          <div style={{ position: "absolute", left: 0, right: 0, top: 160, display: "flex", justifyContent: "center", gap: 10,
            opacity: p < 0.5 ? 1 : 1 - entre(p, 0.5, 0.6) }}>
            {tecla("⌘")}{tecla("Q")}
          </div>
          <div style={{ position: "absolute", left: 270, bottom: 22, width: 100, height: 46, borderRadius: 12, background: ds.surface2,
            border: `1px solid ${ds.border}`, display: "grid", placeItems: "center" }}>
            <span style={{ width: 30, height: 30, borderRadius: 8, background: "#d97757", display: "grid", placeItems: "center", color: "#fff",
              fontWeight: 800, transform: `translateY(${p > 0.55 && p < 0.75 ? -Math.abs(Math.sin((p - 0.55) * 31)) * 10 : 0}px)` }}>✳</span>
          </div>
        </>
      );
    },
  },
  permitir: { duracao: 5500, cursor: CURSOR_CONSENT_LOGIN, render: (p: number) => consentimento(p, true) },
  usar: { duracao: 5500, cursor: CURSOR_CHAT, render: chat },
};

// ---------- Conector (site, app e celular) ----------

export const quadrosConector = {
  abrir: {
    duracao: 4800,
    cursor: [{ at: 0, x: 420, y: 300 }, { at: 0.3, x: 80, y: 148, clique: true }, { at: 1, x: 300, y: 200 }],
    render: (p: number) => (
      <ClaudeConfig selecionado={p > 0.3 ? "Conectores" : "Geral"}>
        {p > 0.3 ? (
          <div style={{ display: "flex", flexDirection: "column", gap: 8, opacity: entre(p, 0.3, 0.38) }}>
            <Campo rotulo="Procurar" valor={digitar("docudata", entre(p, 0.45, 0.65))} w={380} />
            {p > 0.68 && (
              <span style={{ display: "flex", justifyContent: "space-between", alignItems: "center", padding: "10px 12px", borderRadius: 8,
                background: ds.surface2, border: `1px solid ${ds.border}`, fontSize: 13, opacity: entre(p, 0.68, 0.76) }}>
                <span><b>DocuData</b> <span style={{ color: ds.muted, fontSize: 11.5 }}>· adicionado pela organização</span></span>
                <Botao>Conectar</Botao>
              </span>
            )}
          </div>
        ) : <span style={{ fontSize: 14, fontWeight: 700, color: ds.white }}>Geral</span>}
      </ClaudeConfig>
    ),
  },
  admin: {
    duracao: 6500,
    cursor: [{ at: 0, x: 420, y: 300 }, { at: 0.18, x: 160, y: 110, clique: true }, { at: 0.3, x: 320, y: 187, clique: true },
      { at: 0.55, x: 320, y: 250, clique: true }, { at: 0.82, x: 427, y: 292, clique: true }, { at: 1, x: 470, y: 310 }],
    render: (p: number) => {
      const modal = p > 0.2 && p < 0.86;
      return (
        <>
          <Janela titulo="Claude · Configurações da organização">
            <div style={{ position: "absolute", left: 24, top: 20, right: 24, display: "flex", flexDirection: "column", gap: 10 }}>
              <span style={{ fontSize: 14, fontWeight: 700, color: ds.white }}>Conectores da organização</span>
              <span><Botao ativo={p > 0.18 && p < 0.3}>Adicionar conector personalizado</Botao></span>
              {p > 0.86 && (
                <span style={{ fontSize: 13, padding: "10px 12px", borderRadius: 8, background: ds.surface2, border: `1px solid ${ds.greenLine}`,
                  opacity: entre(p, 0.86, 0.92) }}>
                  <span style={{ color: ds.green, fontWeight: 700 }}>✓ </span><b>DocuData</b> disponível para todos os membros
                </span>
              )}
            </div>
          </Janela>
          {modal && (
            <div style={{ position: "absolute", left: 150, top: 100, width: 340, padding: 18, borderRadius: 12, background: ds.surface2,
              border: `1px solid ${ds.borderStrong}`, display: "flex", flexDirection: "column", gap: 12, boxShadow: "0 16px 34px rgb(0 0 0 / .35)",
              opacity: entre(p, 0.2, 0.26) }}>
              <span style={{ fontSize: 13.5, fontWeight: 700, color: ds.white }}>Conector personalizado</span>
              <Campo rotulo="Nome" valor={digitar("DocuData", entre(p, 0.32, 0.45))} w={304} />
              <Campo rotulo="URL do servidor MCP" valor={digitar("https://…railway.app/mcp", entre(p, 0.57, 0.75))} w={304} />
              <span style={{ alignSelf: "flex-end" }}><Botao primario>Adicionar</Botao></span>
            </div>
          )}
        </>
      );
    },
  },
  conectar: {
    duracao: 5000,
    cursor: [{ at: 0, x: 420, y: 300 }, { at: 0.2, x: 545, y: 145, clique: true }, { at: 0.4, x: 420, y: 300 },
      { at: 0.54, x: 322, y: 182, clique: true }, { at: 1, x: 360, y: 240 }],
    render: (p: number) => (p < 0.3 ? quadrosConector.abrir.render(1) : consentimento(p, false)),
  },
  usar: { duracao: 5500, cursor: CURSOR_CHAT, render: chat },
};
