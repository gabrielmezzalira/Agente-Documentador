"use client";

import { useEffect, useState, type ReactNode } from "react";
import { useAuth } from "../components/AuthGuard";
import { ehObservador } from "../lib/cargos";
import { Button, Card, EmptyState, ErrorNotice, PageHeader, SectionLabel, SegmentedControl } from "../components/ds";
import { ds } from "../lib/ds";
import { desconectarClaude, listarConexoesClaude, type ConexaoClaude } from "../lib/api";
import { quadrosComputador, quadrosConector } from "./cenas";
import TutorialVideo from "./TutorialVideo";

const URL_MCP = process.env.NEXT_PUBLIC_MCP_URL ?? "";

// App do Claude para computador: o mcp-remote roda na máquina da pessoa e repassa tudo ao conector,
// com o mesmo login OAuth. Não depende de administrador da organização e não leva segredo nenhum.
const CONFIG_LOCAL = JSON.stringify(
  { mcpServers: { docudata: { command: "npx", args: ["-y", "mcp-remote@0.18.0", URL_MCP] } } }, null, 2);

const EXEMPLOS: Record<string, string[]> = {
  operacional: ["quais tasks estão comigo?", "move a task X para em andamento", "o que foi feito na daily de ontem do projeto Y?"],
  gerente: ["registra a daily de hoje do projeto Y com isto: …", "quem ainda não foi avaliado nesta sprint?",
    "quais tasks estão aguardando aprovação no projeto Y?"],
  observador: ["quais tasks estão aguardando aprovação no projeto Y?", "como está o ritmo da sprint atual do projeto Y?", "quais tasks estão travadas?"],
};

/** O mesmo passo a passo do vídeo, por escrito, para quem prefere ler ou copiar. */
function PassoAPasso({ passos }: { passos: { titulo: string; detalhe: ReactNode }[] }) {
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
      <span style={{ color: ds.white, fontWeight: 600, fontSize: 15 }}>Passo a passo por escrito</span>
      <ol style={{ color: ds.text2, lineHeight: 1.7, paddingLeft: 20, margin: 0, fontSize: 14.5 }}>
        {passos.map((p) => <li key={p.titulo}><b style={{ color: ds.text }}>{p.titulo}.</b> {p.detalhe}</li>)}
      </ol>
    </div>
  );
}

function quando(iso: string | null): string {
  return iso ? new Date(iso).toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" }) : "ainda não usou";
}

export default function ConexoesClaudePage() {
  const pessoa = useAuth();
  const [conexoes, setConexoes] = useState<ConexaoClaude[] | null>(null);
  const [erro, setErro] = useState("");
  const [modo, setModo] = useState<"computador" | "conector">("computador");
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

  const exemplos = ehObservador(pessoa?.cargo) ? EXEMPLOS.observador
    : pessoa?.cargo === "operacional" ? EXEMPLOS.operacional : [...EXEMPLOS.gerente, ...EXEMPLOS.operacional.slice(0, 1)];
  const passo = { color: ds.text2, lineHeight: 1.7 } as const;

  const cenasComputador = [
    { ...quadrosComputador.node, titulo: "Instale o Node.js",
      detalhe: <>Baixe a versão LTS em <a href="https://nodejs.org" target="_blank" rel="noreferrer" style={{ color: ds.green }}>nodejs.org</a> e
        instale. Se já tiver, pule este passo.</> },
    { ...quadrosComputador.arquivo, titulo: "Baixe o arquivo de configuração",
      detalhe: <>Use o botão <b>Baixar arquivo de configuração</b> nesta página, logo abaixo do passo a passo.</> },
    { ...quadrosComputador.desenvolvedor, titulo: "Abra Configurações → Desenvolvedor",
      detalhe: <>No app do Claude, clique em <b>Editar configuração</b>. Abre a pasta com o arquivo <code>claude_desktop_config.json</code>.</> },
    { ...quadrosComputador.colar, titulo: "Troque ou complete o arquivo",
      detalhe: <>Vazio ou inexistente: troque pelo arquivo baixado. Já tem outros servidores em <code>&quot;mcpServers&quot;</code>:
        acrescente só o bloco <code>&quot;docudata&quot;</code> ao lado deles.</> },
    { ...quadrosComputador.reiniciar, titulo: "Feche o Claude por completo e abra de novo",
      detalhe: <><b>⌘Q</b> no Mac, ou <b>Sair</b> pelo ícone da bandeja no Windows. Só fechar a janela não basta.</> },
    { ...quadrosComputador.permitir, titulo: "Entre e clique em Permitir",
      detalhe: <>O navegador abre no DocuData. Entre com a sua conta e clique em <b>Permitir</b>.</> },
    { ...quadrosComputador.usar, titulo: "Use na conversa",
      detalhe: <>Em <b>+ → Conectores</b>, deixe o <b>docudata</b> ligado e peça o que precisar.</> },
  ];
  const cenasConector = [
    { ...quadrosConector.abrir, titulo: "Abra Configurações → Conectores",
      detalhe: <>No Claude (site, app ou celular), procure o <b>DocuData</b> na lista.</> },
    { ...quadrosConector.admin, titulo: "Não aparece? Um proprietário adiciona",
      detalhe: <>Na conta do CITi só um proprietário da organização no Claude adiciona um <b>conector personalizado</b>,
        uma vez para todo mundo, com o nome &ldquo;DocuData&rdquo; e a URL abaixo. Numa conta pessoal, você mesmo adiciona.</> },
    { ...quadrosConector.conectar, titulo: "Clique em Conectar e Permita",
      detalhe: <>Abre esta tela do DocuData: entre com a sua conta e clique em <b>Permitir</b>.</> },
    { ...quadrosConector.usar, titulo: "Use na conversa",
      detalhe: <>Ative o DocuData no menu de ferramentas e peça o que precisar.</> },
  ];

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 28 }}>
      <PageHeader title="Conexões com o Claude"
        subtitle="Use o DocuData de dentro do Claude, com a sua conta: ele vê e faz só o que você vê e faz no site." />

      {URL_MCP ? (
        <>
          <Card style={{ padding: 24, display: "flex", flexDirection: "column", gap: 20 }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 16, flexWrap: "wrap" }}>
              <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                <SectionLabel>Como conectar</SectionLabel>
                <span style={{ ...passo, fontSize: 14 }}>
                  {modo === "computador"
                    ? "Funciona com a conta do CITi sem pedir nada a ninguém. Leva uns 3 minutos."
                    : "Vale no site, no app e no celular. Na conta do CITi, um proprietário da organização precisa adicionar antes."}
                </span>
              </div>
              <SegmentedControl label="Onde você usa o Claude" value={modo} onChange={setModo}
                options={[{ value: "computador", label: "App do computador" }, { value: "conector", label: "Site, app e celular" }]} />
            </div>

            {modo === "computador" ? (
              <>
                <TutorialVideo key="computador" rotulo="Vídeo: conectar o DocuData no app do Claude para computador" cenas={cenasComputador} />
                <PassoAPasso passos={cenasComputador} />

                <div style={{ display: "flex", flexDirection: "column", gap: 12, padding: 16, borderRadius: 12, background: ds.inner,
                  border: `1px solid ${ds.innerBorder}` }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
                    <span style={{ color: ds.white, fontWeight: 600, fontSize: 14 }}>claude_desktop_config.json</span>
                    <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                      <Button onClick={() => copiar(CONFIG_LOCAL, "config-ok")}>Copiar configuração</Button>
                      <Button variant="primary" onClick={baixarConfig}>Baixar arquivo de configuração</Button>
                    </div>
                  </div>
                  <pre style={{ margin: 0, fontSize: 13, lineHeight: 1.6, overflowX: "auto", color: ds.text, fontFamily: ds.fontMono }}>{CONFIG_LOCAL}</pre>
                </div>

                <details style={{ ...passo, fontSize: 14 }}>
                  <summary style={{ cursor: "pointer", color: ds.white, fontWeight: 600 }}>Não funcionou?</summary>
                  <ul style={{ paddingLeft: 20, margin: "8px 0 0" }}>
                    <li>O navegador não abriu: confira se o Node.js está instalado. No Terminal, <code>npx -v</code> tem que mostrar um número.</li>
                    <li>O DocuData não aparece em Conectores: o arquivo pode ter ficado com uma vírgula sobrando ou faltando. Copie de novo daqui.</li>
                    <li>Mudou alguma coisa no arquivo: feche o Claude por completo de novo, ele só lê o arquivo ao abrir.</li>
                  </ul>
                  <p style={{ margin: "8px 0 0" }}>O arquivo não guarda senha nem chave: o acesso é sempre o da sua conta, e você pode desconectar aqui embaixo.</p>
                </details>
              </>
            ) : (
              <>
                <TutorialVideo key="conector" rotulo="Vídeo: conectar o DocuData pelo conector do Claude" cenas={cenasConector} />
                <PassoAPasso passos={cenasConector} />
                <div style={{ display: "flex", gap: 12, alignItems: "center", flexWrap: "wrap", padding: 16, borderRadius: 12,
                  background: ds.inner, border: `1px solid ${ds.innerBorder}` }}>
                  <code style={{ color: ds.text, wordBreak: "break-all", flex: "1 1 260px", fontFamily: ds.fontMono, fontSize: 13 }}>{URL_MCP}</code>
                  <Button onClick={() => copiar(URL_MCP, "url-ok")}>Copiar URL</Button>
                </div>
              </>
            )}
            <span aria-live="polite" style={{ fontSize: 13, color: copiado === "falhou" ? ds.red : ds.green, minHeight: 18 }}>
              {copiado === "url-ok" ? "URL copiada" : copiado === "config-ok" ? "Configuração copiada"
                : copiado === "falhou" ? "Não foi possível copiar; selecione o texto e copie." : ""}
            </span>
          </Card>

          <Card style={{ padding: 24, display: "flex", flexDirection: "column", gap: 12 }}>
            <SectionLabel>O que pedir</SectionLabel>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              {exemplos.map((e) => (
                <span key={e} style={{ fontSize: 13.5, padding: "7px 12px", borderRadius: 999, background: ds.surface3,
                  border: `1px solid ${ds.border}`, color: ds.text }}>&ldquo;{e}&rdquo;</span>
              ))}
            </div>
            <p style={{ ...passo, fontSize: 13.5, margin: 0 }}>
              Ações que mexem em nota, escopo ou apagam algo (rejeitar task, avaliação semanal, editar projeto ou funcionalidade,
              apagar task) sempre mostram uma prévia e só acontecem depois que você confirmar na conversa.
            </p>
          </Card>
        </>
      ) : (
        <Card style={{ padding: 24 }}>
          <SectionLabel>Como conectar</SectionLabel>
          <p style={{ ...passo, margin: "8px 0 0" }}>O conector ainda não está disponível. Assim que for liberado, o passo a passo aparece aqui.</p>
        </Card>
      )}

      {URL_MCP && <Card style={{ padding: 24, display: "flex", flexDirection: "column", gap: 14 }}>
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
