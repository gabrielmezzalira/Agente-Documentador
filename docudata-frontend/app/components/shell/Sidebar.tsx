"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";
import { AvatarEditavel } from "../Avatar";
import { logout, type MeResponse } from "../../lib/api";
import Brand from "./Brand";
import Icon from "./Icon";
import { CARGO_LABEL, SUBAREAS, navGroupsFor, navItemsFor, subareaFromPath, type SubareaSlug } from "./navItems";
import styles from "./shell.module.css";

/** Menu lateral de 244px: marca, subárea, navegação por seção e cartão do usuário no rodapé. */
export default function Sidebar({ pessoa, subarea, includeProjects }: { pessoa: MeResponse; subarea: SubareaSlug; includeProjects: boolean }) {
  const pathname = usePathname();
  const [loggingOut, setLoggingOut] = useState(false);
  const grupos = navGroupsFor(navItemsFor(pessoa.cargo, subarea, includeProjects));
  // O Acompanhamento tem seletor de subárea próprio; o da lateral levaria para a lista de projetos.
  const seletorProprio = pathname.startsWith("/acompanhamento");

  async function handleLogout() {
    setLoggingOut(true);
    try {
      await logout();
    } finally {
      // Recarrega em vez de só navegar — zera o estado em memória antes de trocar de conta.
      window.location.href = "/login";
    }
  }

  return (
    <aside className={styles.sidebar} aria-label="Menu lateral">
      <Link href="/" className={styles.brandLink} aria-label="DocuData — início">
        <Brand />
      </Link>

      {!seletorProprio && (
        <div className={styles.seg} role="group" aria-label="Subárea">
          {SUBAREAS.map((s) => (
            <Link key={s.slug} href={`/${s.slug}`} aria-pressed={s.slug === subarea} className={styles.segBtn}>
              {s.label}
            </Link>
          ))}
        </div>
      )}

      <nav aria-label="Principal" className={styles.nav}>
        {grupos.map((g) => (
          <div key={g.group}>
            <div className={styles.navLabel}>{g.group}</div>
            {g.items.map((item) => {
              const active = item.active(pathname);
              return (
                <Link key={item.href} href={item.href} aria-current={active ? "page" : undefined} className={`${styles.navLink} ${active ? styles.navLinkActive : ""}`}>
                  <Icon name={item.icon} />
                  <span>{item.label}</span>
                  {item.lock && <span className={styles.navLock} title="Restrito a líderes"><Icon name="lock" size={15} /></span>}
                </Link>
              );
            })}
          </div>
        ))}
      </nav>

      <div className={styles.me}>
        <AvatarEditavel nome={pessoa.nome} onErro={(m) => alert(m)} />
        <div className={styles.meWho}>
          <b>{pessoa.nome}</b>
          <small>{CARGO_LABEL[pessoa.cargo] ?? pessoa.cargo}</small>
        </div>
        <button type="button" className={styles.iconBtn} onClick={handleLogout} disabled={loggingOut} aria-label="Sair" title="Sair e trocar de conta">
          <Icon name="logout" size={15} />
        </button>
      </div>
    </aside>
  );
}

export { subareaFromPath };
