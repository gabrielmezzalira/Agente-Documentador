"use client";

import { usePathname } from "next/navigation";
import { useCallback, useEffect, useState, type ReactNode } from "react";
import type { MeResponse } from "../../lib/api";
import ChooserHeader from "./ChooserHeader";
import Palette from "./Palette";
import Sidebar from "./Sidebar";
import Topbar from "./Topbar";
import { SUBAREAS, isCsPath, subareaFromPath, type AreaSlug, type SubareaSlug } from "./navItems";
import { ehObservador } from "../../lib/cargos";
import styles from "./shell.module.css";

const CHAVE_SUBAREA = "docudata:subarea";

/**
 * Casca das telas autenticadas: menu lateral + barra superior + conteúdo.
 * Na escolha de subárea ("/") a casca é outra: cabeçalho horizontal, sem menu lateral.
 */
export default function AppShell({ pessoa, children }: { pessoa: MeResponse; children: ReactNode }) {
  const pathname = usePathname();
  const daUrl = subareaFromPath(pathname);
  // Telas sem subárea na URL (Performance, Avaliações…) mantêm a última subárea usada, em vez de cair em Dados.
  const [ultima, setUltima] = useState<SubareaSlug>("dados");
  const escolhida = daUrl ?? ultima;
  // A última subárea usada pode ser a PTA de outra sessão: observadores não a veem.
  const subarea: SubareaSlug = escolhida === "pta" && ehObservador(pessoa.cargo) ? "dados" : escolhida;
  const area: AreaSlug = isCsPath(pathname) ? "cs" : subarea;
  const isChooser = pathname === "/";
  const [buscando, setBuscando] = useState(false);
  const [menuAberto, setMenuAberto] = useState(false);
  const fecharMenu = useCallback(() => setMenuAberto(false), []);

  useEffect(() => { setMenuAberto(false); }, [pathname]);

  useEffect(() => {
    if (daUrl) {
      setUltima(daUrl);
      try { localStorage.setItem(CHAVE_SUBAREA, daUrl); } catch { /* navegação privada: vale só nesta sessão */ }
      return;
    }
    try {
      const salva = localStorage.getItem(CHAVE_SUBAREA);
      const valida = SUBAREAS.find((s) => s.slug === salva)?.slug;
      if (valida) setUltima(valida);
    } catch { /* sem storage: fica a da sessão */ }
  }, [daUrl]);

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
      <Sidebar pessoa={pessoa} subarea={subarea} area={area} includeProjects aberta={menuAberto} onFechar={fecharMenu} />
      <div className={styles.main}>
        <Topbar subarea={subarea} area={area} cargo={pessoa.cargo} onBuscar={() => setBuscando(true)} menuAberto={menuAberto} onMenu={() => setMenuAberto(true)} />
        <main className={styles.content}>{children}</main>
      </div>
      <Palette aberta={buscando} onFechar={() => setBuscando(false)} cargo={pessoa.cargo} subarea={subarea} />
    </div>
  );
}
