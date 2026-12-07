"use client";

import { useEffect, useState } from "react";
import { useAuth } from "../components/AuthGuard";
import { Button, Card, EmptyState, ErrorNotice, PageHeader, SectionLabel } from "../components/ds";
import { ds } from "../lib/ds";
import { desconectarClaude, listarConexoesClaude, type ConexaoClaude } from "../lib/api";

const URL_MCP = process.env.NEXT_PUBLIC_MCP_URL ?? "";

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
  const [copiado, setCopiado] = useState<"" | "ok" | "falhou">("");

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

  async function copiar() {
    try {
      await navigator.clipboard.writeText(URL_MCP);
      setCopiado("ok");
    } catch {
      setCopiado("falhou");
    }
    setTimeout(() => setCopiado(""), 3000);
  }

  const exemplos = pessoa?.cargo === "operacional" ? EXEMPLOS.operacional : [...EXEMPLOS.gerente, ...EXEMPLOS.operacional.slice(0, 1)];
  const passo = { color: ds.text2, lineHeight: 1.7 } as const;

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 28 }}>
      <PageHeader title="Conexões com o Claude"
        subtitle="Use o DocuData de dentro do Claude, com a sua conta: ele vê e faz só o que você vê e faz no site." />

      <Card style={{ padding: 20, display: "flex", flexDirection: "column", gap: 14 }}>
        <SectionLabel>Como conectar</SectionLabel>
        {URL_MCP ? (
          <>
            <ol style={{ ...passo, paddingLeft: 20, margin: 0 }}>
              <li>No Claude (site ou app), abra <b>Configurações → Conectores</b>.</li>
              <li>Clique em <b>Adicionar conector personalizado</b>, dê o nome &ldquo;DocuData&rdquo; e cole a URL abaixo.</li>
              <li>Clique em <b>Conectar</b>. Vai abrir esta tela do DocuData: entre com a sua conta e clique em <b>Permitir</b>.</li>
              <li>Pronto. Em uma conversa, ative o DocuData no menu de ferramentas e peça o que precisar.</li>
            </ol>
            <div style={{ display: "flex", gap: 12, alignItems: "center", flexWrap: "wrap" }}>
              <code style={{ background: ds.inner, padding: "8px 12px", borderRadius: 8, color: ds.text, wordBreak: "break-all" }}>{URL_MCP}</code>
              <Button onClick={copiar}>Copiar URL</Button>
              <span aria-live="polite" style={{ fontSize: 13, color: copiado === "falhou" ? ds.red : ds.text2 }}>
                {copiado === "ok" ? "Copiado" : copiado === "falhou" ? "Não foi possível copiar; selecione a URL e copie." : ""}
              </span>
            </div>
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
