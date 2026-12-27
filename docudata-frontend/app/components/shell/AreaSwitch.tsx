"use client";

import Link from "next/link";
import type { Cargo } from "../../lib/api";
import { AREA_CS, podeAcessarCs, subareasDe, type AreaSlug } from "./navItems";
import styles from "./shell.module.css";

/**
 * Seletor do topo do menu: CS à esquerda de Tech, Produto e PTA.
 * Abaixo de líder, CS aparece mas não abre. O bloqueio de verdade fica no backend
 * (as rotas usadas pela área de CS exigem líder); aqui é só a sinalização.
 */
export default function AreaSwitch({ area, cargo, className }: { area: AreaSlug; cargo?: Cargo; className?: string }) {
  const liberado = podeAcessarCs(cargo);
  return (
    <div className={`${styles.seg} ${className ?? ""}`} role="group" aria-label="Área">
      {liberado ? (
        <Link href="/cs" aria-pressed={area === "cs"} className={styles.segBtn}>
          {AREA_CS.label}
        </Link>
      ) : (
        <span aria-disabled="true" className={styles.segBtn} title="Restrito a líderes">
          {AREA_CS.label}
        </span>
      )}
      {subareasDe(cargo).map((s) => (
        <Link key={s.slug} href={`/${s.slug}`} aria-pressed={s.slug === area} className={styles.segBtn}>
          {s.label}
        </Link>
      ))}
    </div>
  );
}
