"use client";

import { Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { useAuth } from "../components/AuthGuard";
import { Button, Card, ErrorNotice, PageHeader } from "../components/ds";
import { ds } from "../lib/ds";
import { consentirClaude, recusarClaude, verPedidoClaude } from "../lib/api";

function Consentimento() {
  const pessoa = useAuth();
  const pedido = useSearchParams().get("pedido") ?? "";
  const [info, setInfo] = useState<{ cliente: string; destino: string } | null>(null);
  const [erro, setErro] = useState("");
  const [enviando, setEnviando] = useState(false);

  useEffect(() => {
    if (!pedido) { setErro("Link de conexão incompleto. Volte ao Claude e conecte de novo."); return; }
    verPedidoClaude(pedido).then(setInfo).catch((e: Error) => setErro(e.message));
  }, [pedido]);

  async function decidir(permitir: boolean) {
    setEnviando(true);
    setErro("");
    try {
      const { redirect } = permitir ? await consentirClaude(pedido) : await recusarClaude(pedido);
      let protocolo = "";
      try { protocolo = new URL(redirect).protocol; } catch { /* endereço inválido cai no erro abaixo */ }
      if (protocolo !== "https:" && protocolo !== "http:") {
        throw new Error("Endereço de retorno inválido. Volte ao Claude e conecte de novo.");
      }
      window.location.href = redirect;
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Não foi possível concluir");
      setEnviando(false);
    }
  }

  return (
    <div style={{ maxWidth: 560, margin: "48px auto", display: "flex", flexDirection: "column", gap: 24 }}>
      <PageHeader title="Conectar o Claude à sua conta" />
      {erro && <ErrorNotice>{erro}</ErrorNotice>}
      {info && pessoa && (
        <Card style={{ display: "flex", flexDirection: "column", gap: 16 }}>
          <p style={{ color: ds.text2, lineHeight: 1.6 }}>
            O <b style={{ color: ds.white }}>{info.cliente}</b> vai acessar o DocuData como{" "}
            <b style={{ color: ds.white }}>{pessoa.nome}</b> ({pessoa.email}).
          </p>
          <p style={{ color: ds.text, lineHeight: 1.6, background: ds.amberSoft, border: `1px solid ${ds.amberLine}`, borderRadius: 8, padding: "10px 14px" }}>
            Depois de permitir, você volta para <b style={{ color: ds.white }}>{info.destino}</b>. Só continue se você
            mesmo pediu essa conexão no Claude.
          </p>
          <p style={{ color: ds.text2, lineHeight: 1.6 }}>
            Ele vai poder ver e fazer o mesmo que você faz no site, com o seu papel em cada projeto. Ações que mexem em
            nota ou apagam algo sempre pedem a sua confirmação antes. Você pode desconectar quando quiser em
            &ldquo;Conexões com o Claude&rdquo;.
          </p>
          <div style={{ display: "flex", gap: 12, justifyContent: "flex-end" }}>
            <Button variant="secondary" onClick={() => decidir(false)} disabled={enviando}>Cancelar</Button>
            <Button variant="primary" onClick={() => decidir(true)} disabled={enviando}>Permitir</Button>
          </div>
        </Card>
      )}
    </div>
  );
}

export default function ConectarClaudePage() {
  return (
    <Suspense fallback={null}>
      <Consentimento />
    </Suspense>
  );
}
