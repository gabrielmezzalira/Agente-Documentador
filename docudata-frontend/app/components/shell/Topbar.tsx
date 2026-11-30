"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import Brand from "./Brand";
import Icon from "./Icon";
import ThemeToggle from "./ThemeToggle";
import { SUBAREAS, TITULO_DA_TELA, type SubareaSlug } from "./navItems";
import styles from "./shell.module.css";

function migalhas(pathname: string, subarea: SubareaSlug): { rotulo: string; href?: string }[] {
  const rotuloSubarea = SUBAREAS.find((s) => s.slug === subarea)?.label ?? "";
  const tela = TITULO_DA_TELA.find((t) => pathname.startsWith(t.prefixo));
  if (tela) return [{ rotulo: tela.titulo }];
  const partes = [{ rotulo: rotuloSubarea, href: `/${subarea}` }, { rotulo: "Projetos", href: `/${subarea}` }];
  if (pathname.includes("/projects/new")) return [...partes, { rotulo: "Novo projeto" }];
  if (pathname.includes("/projects/")) return [...partes, { rotulo: "Projeto" }];
  return [{ rotulo: rotuloSubarea }, { rotulo: "Projetos" }];
}

/** Barra superior: migalhas, busca rápida (⌘K), tema e ação primária. */
export default function Topbar({ subarea, onBuscar }: { subarea: SubareaSlug; onBuscar: () => void }) {
  const pathname = usePathname();
  const trilha = migalhas(pathname, subarea);

  return (
    <header className={styles.topbar}>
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

      {/* Em telas estreitas a lateral some; o seletor de subárea passa para cá. */}
      {!pathname.startsWith("/acompanhamento") && (
        <div className={`${styles.seg} ${styles.segMobile}`} role="group" aria-label="Subárea">
          {SUBAREAS.map((s) => (
            <Link key={s.slug} href={`/${s.slug}`} aria-pressed={s.slug === subarea} className={styles.segBtn}>
              {s.label}
            </Link>
          ))}
        </div>
      )}

      <button type="button" className={styles.searchBtn} onClick={onBuscar}>
        <Icon name="search" size={15} />
        <span>Buscar projeto, tecnologia ou tela</span>
        <kbd className={styles.kbd}>⌘K</kbd>
      </button>
      <ThemeToggle />
    </header>
  );
}
