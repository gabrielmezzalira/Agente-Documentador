"use client";

import { useCallback, useEffect, useState } from "react";
import { ContaGooglePerfil, useRetornoGoogle } from "../components/agenda/ContaGoogle";
import { useAuth } from "../components/AuthGuard";
import { AvatarEditavel } from "../components/Avatar";
import { useAvisarConquistas } from "../components/conquistas/AvisoConquista";
import Conquistas from "../components/conquistas/Conquistas";
import MeusRelatorios from "../components/ritos/MeusRelatorios";
import { Card, Chip, EmptyState, ErrorNotice, PageHeader, SegmentedControl } from "../components/ds";
import { CARGO_LABEL } from "../components/shell/navItems";
import { getContaGoogle, getMinhasConquistas } from "../lib/api";
import { ds } from "../lib/ds";

type Aba = "conquistas" | "relatorios" | "certificados";
const ABAS: { value: Aba; label: string; disabled?: boolean }[] = [
  { value: "conquistas", label: "Projetos e conquistas" },
  { value: "relatorios", label: "Relatórios das sprints" },
  { value: "certificados", label: "Certificados · em breve", disabled: true },
];

export default function PerfilPage() {
  const pessoa = useAuth();
  const [google, setGoogle] = useState<Awaited<ReturnType<typeof getContaGoogle>> | null>(null);
  const [perfil, setPerfil] = useState<Awaited<ReturnType<typeof getMinhasConquistas>> | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [erroConquistas, setErroConquistas] = useState<string | null>(null);
  const [aba, setAba] = useState<Aba>("conquistas");
  const retorno = useRetornoGoogle();
  const avisar = useAvisarConquistas();

  const carregar = useCallback(async () => {
    setErroConquistas(null);
    await Promise.all([
      getContaGoogle().then(setGoogle).catch((e: Error) => setErro(e.message)),
      getMinhasConquistas().then((p) => { setPerfil(p); avisar(p.novas); }).catch((e: Error) => setErroConquistas(e.message)),
    ]);
  }, [avisar]);
  useEffect(() => { void carregar(); }, [carregar]);

  // Link do e-mail do relatório da sprint.
  useEffect(() => { if (new URLSearchParams(window.location.search).get("aba") === "relatorios") setAba("relatorios"); }, []);

  if (!pessoa) return null;
  return (
    <>
      <PageHeader eyebrow="Sua conta" title="Meu perfil" subtitle="Sua foto, a conta Google do CITi, suas conquistas e os relatórios das sprints." />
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
      <SegmentedControl label="Seções do perfil" options={ABAS} value={aba} onChange={setAba} />
      {aba === "relatorios" ? <MeusRelatorios /> : <>
      {erroConquistas && <ErrorNotice>{erroConquistas}</ErrorNotice>}
      {!perfil && !erroConquistas && <p role="status" style={{ margin: 0, color: ds.muted }}>Carregando suas conquistas…</p>}
      {perfil && !erroConquistas && (perfil.liberado
        ? <Conquistas projetos={perfil.projetos} conquistas={perfil.conquistas} />
        : <EmptyState>Conecte sua conta Google do CITi para ver seus projetos, troféus e medalhas.</EmptyState>)}
      </>}
    </>
  );
}
