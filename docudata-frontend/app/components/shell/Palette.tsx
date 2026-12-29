"use client";

import { useRouter } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";
import { listProjects, type Cargo, type Project } from "../../lib/api";
import Icon, { type IconName } from "./Icon";
import { SUBAREAS, navItemsFor, type SubareaSlug } from "./navItems";
import { ehObservador } from "../../lib/cargos";
import styles from "./shell.module.css";

interface Entrada { rotulo: string; href: string; icone: IconName; grupo: string; detalhe?: string }

/** Busca rápida (⌘K): telas, projetos da subárea e, por último, a busca por tecnologia. */
export default function Palette({ aberta, onFechar, cargo, subarea }: { aberta: boolean; onFechar: () => void; cargo: Cargo; subarea: SubareaSlug }) {
  const router = useRouter();
  const [q, setQ] = useState("");
  const [projetos, setProjetos] = useState<Project[]>([]);
  const [sel, setSel] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (!aberta) return;
    setQ(""); setSel(0);
    inputRef.current?.focus();
    let ativo = true;
    listProjects(subarea).then((p) => { if (ativo) setProjetos(p); }).catch(() => { if (ativo) setProjetos([]); });
    return () => { ativo = false; };
  }, [aberta, subarea]);

  const entradas = useMemo(() => {
    const telas: Entrada[] = navItemsFor(cargo, subarea, true).map((i) => ({ rotulo: i.label, href: i.href, icone: i.icon, grupo: "Telas" }));
    const projs: Entrada[] = projetos.filter((p) => p.subarea !== "pta" || !ehObservador(cargo)).map((p) => ({ rotulo: p.name, href: `/${p.subarea}/projects/${p.id}`, icone: "folder", grupo: "Projetos", detalhe: p.client }));
    const termo = q.trim().toLowerCase();
    const todas = [...projs, ...telas].filter((e) => !termo || e.rotulo.toLowerCase().includes(termo) || e.detalhe?.toLowerCase().includes(termo));
    if (termo) todas.push({ rotulo: `Buscar a tecnologia “${q.trim()}”`, href: `/${subarea}?q=${encodeURIComponent(q.trim())}`, icone: "search", grupo: "Busca" });
    return todas;
  }, [q, projetos, cargo, subarea]);

  if (!aberta) return null;

  function abrir(e: Entrada) {
    onFechar();
    router.push(e.href);
  }

  function aoTeclar(ev: React.KeyboardEvent) {
    if (ev.key === "Escape") onFechar();
    else if (ev.key === "ArrowDown") { ev.preventDefault(); setSel((s) => Math.min(s + 1, entradas.length - 1)); }
    else if (ev.key === "ArrowUp") { ev.preventDefault(); setSel((s) => Math.max(s - 1, 0)); }
    else if (ev.key === "Enter" && entradas[sel]) abrir(entradas[sel]);
  }

  let grupoAtual = "";
  return (
    <>
      <div className={styles.scrim} onClick={onFechar} />
      <div className={styles.palette} role="dialog" aria-label="Buscar" onKeyDown={aoTeclar}>
        <div style={{ position: "relative" }}>
          <span className={styles.paletteIco}><Icon name="search" /></span>
          <input ref={inputRef} className={styles.paletteInput} value={q} onChange={(e) => { setQ(e.target.value); setSel(0); }} placeholder="Buscar projeto, tecnologia ou tela" autoComplete="off" />
        </div>
        <div className={styles.paletteList}>
          {entradas.length === 0 && <div style={{ padding: 14, fontSize: 13, color: "var(--ds-muted)" }}>Nada encontrado</div>}
          {entradas.map((e, i) => {
            const cabeca = e.grupo !== grupoAtual ? <div className={styles.paletteGrp}>{(grupoAtual = e.grupo)}</div> : null;
            return (
              <div key={e.href + e.rotulo}>
                {cabeca}
                <button type="button" className={`${styles.paletteItem} ${i === sel ? styles.paletteSel : ""}`} onMouseEnter={() => setSel(i)} onClick={() => abrir(e)}>
                  <Icon name={e.icone} size={15} />
                  {e.rotulo}
                  {e.detalhe && <small>{e.detalhe}</small>}
                </button>
              </div>
            );
          })}
        </div>
      </div>
    </>
  );
}

export { SUBAREAS };
