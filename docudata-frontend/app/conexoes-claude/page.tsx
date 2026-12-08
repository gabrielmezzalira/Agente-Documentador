"use client";

import { useEffect, useState } from "react";
import { useAuth } from "../components/AuthGuard";
import { Button, Card, EmptyState, ErrorNotice, PageHeader, SectionLabel } from "../components/ds";
import { ds } from "../lib/ds";
import { desconectarClaude, listarConexoesClaude, type ConexaoClaude } from "../lib/api";

const URL_MCP = process.env.NEXT_PUBLIC_MCP_URL ?? "";

// App do Claude para computador: o mcp-remote roda na máquina da pessoa e repassa tudo ao conector,
// com o mesmo login OAuth. Não depende de administrador da organização e não leva segredo nenhum.
const CONFIG_LOCAL = JSON.stringify(
  { mcpServers: { docudata: { command: "npx", args: ["-y", "mcp-remote@0.18.0", URL_MCP] } } }, null, 2);

const EXEMPLOS: Record<string, string[]> = {
  operacional: ["quais tasks estão comigo?", "move a task X para em andamento", "o que foi feito na daily de ontem do projeto Y?"],
  gerente: ["registra a daily de hoje do projeto Y com isto: …", "quem ainda não foi avaliado nesta sprint?",
    "quais tasks estão aguardando aprovação no projeto Y?"],
};

function quando(iso: string | null): string {
  return iso ? new Date(iso).toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" }) : "ainda não usou";
}

export default function ConexoesClaudePage() {
  const pessoa = useAuth();
  const [conexoes, setConexoes] = useState<ConexaoClaude[] | null>(null);
  const [erro, setErro] = useState("");
  const [copiado, setCopiado] = useState<"" | "url-ok" | "config-ok" | "falhou">("");

  function carregar() {
    setErro("");
    listarConexoesClaude().then(setConexoes).catch((e: Error) => { setErro(e.message); setConexoes([]); });
  }
  // Sem URL o conector está desligado e o backend nem monta /mcp-oauth: buscar daria 404.
  useEffect(() => { if (URL_MCP) carregar(); }, []);

  async function desconectar(clientId: string) {
    setErro("");
    try {
      await desconectarClaude(clientId);
      carregar();
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Não foi possível desconectar");
    }
  }

  async function copiar(texto: string, ok: "url-ok" | "config-ok") {
    try {
      await navigator.clipboard.writeText(texto);
      setCopiado(ok);
    } catch {
      setCopiado("falhou");
    }
    setTimeout(() => setCopiado(""), 3000);
  }

  function baixarConfig() {
    const url = URL.createObjectURL(new Blob([CONFIG_LOCAL + "\n"], { type: "application/json" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = "claude_desktop_config.json";
    a.click();
    URL.revokeObjectURL(url);
  }

  const exemplos = pessoa?.cargo === "operacional" ? EXEMPLOS.operacional : [...EXEMPLOS.gerente, ...EXEMPLOS.operacional.slice(0, 1)];
  const passo = { color: ds.text2, lineHeight: 1.7 } as const;
  const subtitulo = { color: ds.white, fontSize: 15, fontWeight: 600, margin: "6px 0 0" } as const;

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 28 }}>
      <PageHeader title="Conexões com o Claude"
        subtitle="Use o DocuData de dentro do Claude, com a sua conta: ele vê e faz só o que você vê e faz no site." />

      <Card style={{ padding: 20, display: "flex", flexDirection: "column", gap: 14 }}>
        <SectionLabel>Como conectar</SectionLabel>
        {URL_MCP ? (
          <>
            <h3 style={subtitulo}>Opção 1 · Conector (site, app e celular)</h3>
            <ol style={{ ...passo, paddingLeft: 20, margin: 0 }}>
              <li>No Claude, abra <b>Configurações → Conectores</b> e procure o <b>DocuData</b> na lista.</li>
              <li>Se ele não estiver na lista: na conta do CITi só um proprietário da organização no Claude adiciona
                conectores. Peça a ele para adicionar um <b>conector personalizado</b> chamado &ldquo;DocuData&rdquo; com a URL abaixo
                (é uma vez só, para todo mundo). Numa conta pessoal você mesmo adiciona, pelo mesmo caminho.</li>
              <li>Clique em <b>Conectar</b>. Vai abrir esta tela do DocuData: entre com a sua conta e clique em <b>Permitir</b>.</li>
              <li>Pronto. Em uma conversa, ative o DocuData no menu de ferramentas e peça o que precisar.</li>
            </ol>
            <div style={{ display: "flex", gap: 12, alignItems: "center", flexWrap: "wrap" }}>
              <code style={{ background: ds.inner, padding: "8px 12px", borderRadius: 8, color: ds.text, wordBreak: "break-all" }}>{URL_MCP}</code>
              <Button onClick={() => copiar(URL_MCP, "url-ok")}>Copiar URL</Button>
            </div>

            <h3 style={subtitulo}>Opção 2 · App do Claude para computador (sem precisar de administrador)</h3>
            <ol style={{ ...passo, paddingLeft: 20, margin: 0 }}>
              <li>Instale o <b>Node.js</b> (versão LTS) em <a href="https://nodejs.org" target="_blank" rel="noreferrer"
                style={{ color: ds.green }}>nodejs.org</a>, se ainda não tiver.</li>
              <li>No app do Claude, abra <b>Configurações → Desenvolvedor → Editar configuração</b>. Isso abre a pasta com o
                arquivo <code>claude_desktop_config.json</code>.</li>
              <li>Se o arquivo estiver vazio ou não existir, troque pelo arquivo baixado abaixo. Se já tiver outros servidores
                dentro de <code>&quot;mcpServers&quot;</code>, acrescente só o bloco <code>&quot;docudata&quot;</code> ao lado deles.</li>
              <li>Feche o Claude por completo (<b>⌘Q</b> no Mac, ou Sair na bandeja do Windows) e abra de novo.</li>
              <li>Vai abrir o navegador nesta tela do DocuData: entre com a sua conta e clique em <b>Permitir</b>.</li>
              <li>Pronto. Na conversa, o DocuData aparece em <b>+ → Conectores</b>.</li>
            </ol>
            <pre style={{ background: ds.inner, padding: "12px 14px", borderRadius: 8, color: ds.text, margin: 0,
              fontSize: 13, overflowX: "auto" }}>{CONFIG_LOCAL}</pre>
            <div style={{ display: "flex", gap: 12, alignItems: "center", flexWrap: "wrap" }}>
              <Button onClick={baixarConfig}>Baixar arquivo de configuração</Button>
              <Button onClick={() => copiar(CONFIG_LOCAL, "config-ok")}>Copiar configuração</Button>
            </div>
            <p style={{ ...passo, fontSize: 13.5, margin: 0 }}>
              Não abriu o navegador ou o DocuData não aparece? Confira se o Node.js está instalado (abra o Terminal e rode
              <code> npx -v</code>) e se o arquivo continua um JSON válido, sem vírgula sobrando. O arquivo não guarda
              senha nem chave: o acesso é sempre o da sua conta.
            </p>
            <span aria-live="polite" style={{ fontSize: 13, color: copiado === "falhou" ? ds.red : ds.text2 }}>
              {copiado === "url-ok" ? "URL copiada" : copiado === "config-ok" ? "Configuração copiada"
                : copiado === "falhou" ? "Não foi possível copiar; selecione o texto e copie." : ""}
            </span>

            <SectionLabel>Exemplos de pedido</SectionLabel>
            <ul style={{ ...passo, paddingLeft: 20, margin: 0 }}>
              {exemplos.map((e) => <li key={e}>&ldquo;{e}&rdquo;</li>)}
            </ul>
            <p style={{ ...passo, fontSize: 13.5 }}>
              Ações que mexem em nota ou apagam algo (rejeitar task, avaliação semanal, apagar task) sempre mostram uma
              prévia e só acontecem depois que você confirmar na conversa.
            </p>
          </>
        ) : (
          <p style={{ ...passo, margin: 0 }}>O conector ainda não está disponível. Assim que for liberado, o passo a passo aparece aqui.</p>
        )}
      </Card>

      {URL_MCP && <Card style={{ padding: 20, display: "flex", flexDirection: "column", gap: 14 }}>
        <SectionLabel>Conexões ativas</SectionLabel>
        {erro && <ErrorNotice>{erro}</ErrorNotice>}
        {conexoes && conexoes.length === 0 && !erro && <EmptyState>Nenhum Claude conectado à sua conta.</EmptyState>}
        {conexoes?.map((c) => (
          <div key={c.client_id} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 16 }}>
            <div style={{ color: ds.text2, fontSize: 14 }}>
              <b style={{ color: ds.white }}>{c.nome}</b> · conectado em {quando(c.criado_em)} · Último uso: {quando(c.ultimo_uso_em)}
            </div>
            <Button aria-label={`Desconectar ${c.nome}`} onClick={() => desconectar(c.client_id)}>Desconectar</Button>
          </div>
        ))}
      </Card>}
    </div>
  );
}
