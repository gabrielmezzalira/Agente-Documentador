"use client";

import { usePathname } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";
import type { MeResponse } from "../../lib/api";
import ChooserHeader from "./ChooserHeader";
import Palette from "./Palette";
import Sidebar from "./Sidebar";
import Topbar from "./Topbar";
import { subareaFromPath } from "./navItems";
import styles from "./shell.module.css";

/**
 * Casca das telas autenticadas: menu lateral + barra superior + conteúdo.
 * Na escolha de subárea ("/") a casca é outra: cabeçalho horizontal, sem menu lateral.
 */
export default function AppShell({ pessoa, children }: { pessoa: MeResponse; children: ReactNode }) {
  const pathname = usePathname();
  const subarea = subareaFromPath(pathname) ?? "dados";
  const isChooser = pathname === "/";
  const [buscando, setBuscando] = useState(false);

  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setBuscando(true);
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  if (isChooser) {
    return (
      <div className={styles.chooser}>
        <ChooserHeader pessoa={pessoa} />
        {children}
      </div>
    );
  }

  return (
    <div className={styles.root}>
      <Sidebar pessoa={pessoa} subarea={subarea} includeProjects />
      <div className={styles.main}>
        <Topbar subarea={subarea} onBuscar={() => setBuscando(true)} />
        <main className={styles.content}>{children}</main>
      </div>
      <Palette aberta={buscando} onFechar={() => setBuscando(false)} cargo={pessoa.cargo} subarea={subarea} />
    </div>
  );
}
