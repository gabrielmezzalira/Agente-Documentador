"use client";
import Avatar from "../Avatar";

import Link from "next/link";
import { useState } from "react";
import { logout, type MeResponse } from "../../lib/api";
import { cardStyle, ds } from "../../lib/ds";
import { Chip } from "../ds";
import Brand from "./Brand";
import ThemeToggle from "./ThemeToggle";
import { CARGO_LABEL, navItemsFor } from "./navItems";

const ORDEM_CHOOSER = ["/metodologia", "/operacoes", "/pessoas", "/performance", "/avaliacoes", "/settings", "/backlog", "/salas"];

/** Cabeçalho da escolha de subárea: logo, acessos globais e identificação do usuário. */
export default function ChooserHeader({ pessoa }: { pessoa: MeResponse }) {
  const [loggingOut, setLoggingOut] = useState(false);
  // Na escolha de subárea a ordem dos acessos segue o protótipo 01 (diferente da sidebar).
  const items = navItemsFor(pessoa.cargo, "dados", false).sort(
    (a, b) => ORDEM_CHOOSER.indexOf(a.href) - ORDEM_CHOOSER.indexOf(b.href),
  );

  async function handleLogout() {
    setLoggingOut(true);
    try {
      await logout();
    } finally {
      window.location.href = "/login";
    }
  }

  return (
    <header style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 20, flexWrap: "wrap" }}>
      <Brand />

      <nav aria-label="Acessos globais" style={{ display: "flex", gap: 4, flexWrap: "wrap" }}>
        {items.map((item) => (
          <Link key={item.href} href={item.href} className="ds-row-link" style={{ padding: "8px 12px", borderRadius: 10, fontSize: 13.5, color: ds.text2, fontWeight: 500 }}>
            {item.label}
          </Link>
        ))}
      </nav>

      <ThemeToggle />
      <div style={{ ...cardStyle, boxShadow: "none", borderRadius: 999, display: "flex", alignItems: "center", gap: 10, padding: "6px 6px 6px 14px" }}>
        <Avatar nome={pessoa.nome} size={26} />
        <Link href="/perfil" title="Abrir meu perfil" style={{ fontSize: 13.5, color: ds.text, fontWeight: 600 }}>{pessoa.nome}</Link>
        <Chip tone="green">{CARGO_LABEL[pessoa.cargo] ?? pessoa.cargo}</Chip>
        <button
          type="button"
          onClick={handleLogout}
          disabled={loggingOut}
          title="Sair e trocar de conta"
          style={{ background: "none", border: "none", fontSize: 13, color: ds.muted, padding: "0 8px", cursor: "pointer", fontFamily: "inherit" }}
        >
          {loggingOut ? "Saindo…" : "Sair"}
        </button>
      </div>
    </header>
  );
}
