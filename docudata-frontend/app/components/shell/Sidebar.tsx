"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { AvatarEditavel } from "../Avatar";
import { logout, type MeResponse } from "../../lib/api";
import Brand from "./Brand";
import Icon from "./Icon";
import AreaSwitch from "./AreaSwitch";
import { CARGO_LABEL, navGroupsFor, navItemsFor, subareaFromPath, type AreaSlug, type SubareaSlug } from "./navItems";
import styles from "./shell.module.css";

/**
 * Menu lateral de 244px: marca, subárea, navegação por seção e cartão do usuário no rodapé.
 * Abaixo de 1024px fica escondido e abre por cima da tela, pelo botão da barra superior.
 */
export default function Sidebar({ pessoa, subarea, area, includeProjects, aberta, onFechar }: { pessoa: MeResponse; subarea: SubareaSlug; area: AreaSlug; includeProjects: boolean; aberta: boolean; onFechar: () => void }) {
  const pathname = usePathname();
  const [loggingOut, setLoggingOut] = useState(false);
  const grupos = navGroupsFor(navItemsFor(pessoa.cargo, subarea, includeProjects, area));
  // O Acompanhamento tem seletor de subárea próprio; o da lateral levaria para a lista de projetos.
  const seletorProprio = pathname.startsWith("/acompanhamento");

  const fecharRef = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (!aberta) return;
    const antes = document.activeElement as HTMLElement | null;
    fecharRef.current?.focus();
    document.body.style.overflow = "hidden";
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") onFechar(); };
    // Girar o tablet para a largura em que o menu é fixo não pode deixar a página travada.
    const larga = window.matchMedia("(min-width: 1024px)");
    larga.addEventListener("change", onFechar);
    window.addEventListener("keydown", onKey);
    return () => {
      document.body.style.overflow = "";
      larga.removeEventListener("change", onFechar);
      window.removeEventListener("keydown", onKey);
      antes?.focus();
    };
  }, [aberta, onFechar]);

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
    <>
    {aberta && <div className={styles.menuScrim} onClick={onFechar} aria-hidden="true" />}
    <aside id="menu-lateral" className={`${styles.sidebar} ${aberta ? styles.sidebarAberta : ""}`} aria-label="Menu lateral"
      onClick={(e) => { if ((e.target as HTMLElement).closest("a")) onFechar(); }}>
      <div className={styles.sidebarTopo}>
        <Link href="/" className={styles.brandLink} aria-label="DocuData — início">
          <Brand />
        </Link>
        <button ref={fecharRef} type="button" className={`${styles.iconBtn} ${styles.menuBtn}`} onClick={onFechar} aria-label="Fechar menu">
          <Icon name="close" size={20} />
        </button>
      </div>

      {!seletorProprio && <AreaSwitch area={area} cargo={pessoa.cargo} />}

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
        <Link href="/perfil" className={styles.meWho} title="Abrir meu perfil">
          <b>{pessoa.nome}</b>
          <small>{CARGO_LABEL[pessoa.cargo] ?? pessoa.cargo}</small>
          <small style={{ color: "var(--ds-green)" }}>Meu perfil</small>
        </Link>
        <button type="button" className={styles.iconBtn} onClick={handleLogout} disabled={loggingOut} aria-label="Sair" title="Sair e trocar de conta">
          <Icon name="logout" size={15} />
        </button>
      </div>
    </aside>
    </>
  );
}

export { subareaFromPath };
