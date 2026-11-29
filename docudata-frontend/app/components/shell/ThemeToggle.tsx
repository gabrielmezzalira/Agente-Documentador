"use client";

import { useEffect, useState } from "react";
import Icon from "./Icon";
import styles from "./shell.module.css";

type Tema = "dark" | "light";
const CHAVE = "dd-theme";

/** Alterna entre tema escuro e claro. A escolha fica no navegador; o script do layout aplica antes da primeira pintura. */
export default function ThemeToggle() {
  const [tema, setTema] = useState<Tema>("dark");

  useEffect(() => {
    setTema(document.documentElement.dataset.theme === "light" ? "light" : "dark");
  }, []);

  function alternar() {
    const novo: Tema = tema === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = novo;
    try { localStorage.setItem(CHAVE, novo); } catch { /* navegação privada: o tema vale só nesta sessão */ }
    setTema(novo);
  }

  return (
    <button type="button" className={styles.iconBtn} onClick={alternar} aria-label="Alternar tema claro e escuro" title="Tema claro / escuro">
      <Icon name={tema === "dark" ? "sun" : "moon"} />
    </button>
  );
}
