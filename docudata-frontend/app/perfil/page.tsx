"use client";

import { useCallback, useEffect, useState } from "react";
import { ContaGooglePerfil, useRetornoGoogle } from "../components/agenda/ContaGoogle";
import { useAuth } from "../components/AuthGuard";
import { AvatarEditavel } from "../components/Avatar";
import { Card, Chip, ErrorNotice, PageHeader } from "../components/ds";
import { CARGO_LABEL } from "../components/shell/navItems";
import { getContaGoogle } from "../lib/api";
import { ds } from "../lib/ds";

export default function PerfilPage() {
  const pessoa = useAuth();
  const [google, setGoogle] = useState<Awaited<ReturnType<typeof getContaGoogle>> | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const retorno = useRetornoGoogle();

  const carregar = useCallback(async () => {
    try { setGoogle(await getContaGoogle()); } catch (e) { setErro((e as Error).message); }
  }, []);
  useEffect(() => { void carregar(); }, [carregar]);

  if (!pessoa) return null;
  return (
    <>
      <PageHeader eyebrow="Sua conta" title="Meu perfil" subtitle="Sua foto e a conta Google do CITi." />
      {retorno && <ErrorNotice>{retorno}</ErrorNotice>}
      {erro && <ErrorNotice>{erro}</ErrorNotice>}
      <Card>
        <div style={{ padding: 18, display: "flex", gap: 16, alignItems: "center", flexWrap: "wrap" }}>
          <AvatarEditavel nome={pessoa.nome} size={56} onErro={setErro} />
          <div style={{ display: "flex", flexDirection: "column", gap: 4, minWidth: 0 }}>
            <b style={{ fontSize: 16, color: ds.text }}>{pessoa.nome}</b>
            <span style={{ fontSize: 13.5, color: ds.muted, overflowWrap: "anywhere" }}>{pessoa.email}</span>
          </div>
          <Chip tone="green">{CARGO_LABEL[pessoa.cargo] ?? pessoa.cargo}</Chip>
        </div>
      </Card>
      {google && <ContaGooglePerfil configurado={google.configurado} conta={google.conta} onMudou={() => void carregar()} />}
    </>
  );
}
