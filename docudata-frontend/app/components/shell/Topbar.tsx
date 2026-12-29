"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import Brand from "./Brand";
import Icon from "./Icon";
import ThemeToggle from "./ThemeToggle";
import type { Cargo } from "../../lib/api";
import AreaSwitch from "./AreaSwitch";
import { SUBAREAS, TITULO_DA_TELA, isCsPath, type AreaSlug, type SubareaSlug } from "./navItems";
import styles from "./shell.module.css";

function migalhas(pathname: string, subarea: SubareaSlug): { rotulo: string; href?: string }[] {
  if (isCsPath(pathname)) {
    if (pathname.startsWith("/cs/projetos/")) return [{ rotulo: "CS", href: "/cs" }, { rotulo: "Carteira", href: "/cs/carteira" }, { rotulo: "Projeto" }];
    return [{ rotulo: "CS", href: "/cs" }, { rotulo: pathname.startsWith("/cs/carteira") ? "Carteira" : "Dashboard" }];
  }
  const rotuloSubarea = SUBAREAS.find((s) => s.slug === subarea)?.label ?? "";
  const tela = TITULO_DA_TELA.find((t) => pathname.startsWith(t.prefixo));
  if (tela) return [{ rotulo: tela.titulo }];
  const partes = [{ rotulo: rotuloSubarea, href: `/${subarea}` }, { rotulo: "Projetos", href: `/${subarea}` }];
  if (pathname.includes("/projects/new")) return [...partes, { rotulo: "Novo projeto" }];
  if (pathname.includes("/projects/")) return [...partes, { rotulo: "Projeto" }];
  return [{ rotulo: rotuloSubarea }, { rotulo: "Projetos" }];
}

/** Barra superior: migalhas, busca rápida (⌘K), tema e ação primária. */
export default function Topbar({ subarea, area, cargo, onBuscar, menuAberto, onMenu }: { subarea: SubareaSlug; area: AreaSlug; cargo?: Cargo; onBuscar: () => void; menuAberto: boolean; onMenu: () => void }) {
  const pathname = usePathname();
  const trilha = migalhas(pathname, subarea);

  return (
    <header className={styles.topbar}>
      <button type="button" className={`${styles.iconBtn} ${styles.menuBtn}`} onClick={onMenu} aria-label="Abrir menu" aria-expanded={menuAberto} aria-controls="menu-lateral">
        <Icon name="menu" size={20} />
      </button>
      <Link href="/" className={styles.mobileLogo} aria-label="DocuData — início">
        <Brand />
      </Link>

      <nav className={styles.crumbs} aria-label="Você está em">
        {trilha.map((m, i) => {
          const ultimo = i === trilha.length - 1;
          return (
            <span key={`${m.rotulo}-${i}`} style={{ display: "contents" }}>
              {i > 0 && <span className={styles.crumbSep}>/</span>}
              {ultimo ? <b aria-current="page">{m.rotulo}</b> : m.href ? <Link href={m.href}>{m.rotulo}</Link> : <span>{m.rotulo}</span>}
            </span>
          );
        })}
      </nav>

      <div className={styles.spacer} />

      {/* No tablet a lateral vira menu; o seletor de subárea aparece aqui. No celular ele fica só no menu. */}
      {!pathname.startsWith("/acompanhamento") && (
        <AreaSwitch area={area} cargo={cargo} className={styles.segMobile} />
      )}

      <button type="button" className={styles.searchBtn} onClick={onBuscar} aria-label="Buscar projeto, tecnologia ou tela">
        <Icon name="search" size={15} />
        <span>Buscar projeto, tecnologia ou tela</span>
        <kbd className={styles.kbd}>⌘K</kbd>
      </button>
      <ThemeToggle />
    </header>
  );
}
