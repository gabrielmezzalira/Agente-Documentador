"use client";
// Aviso de conquista: aparece em qualquer tela, uma peça por vez, e uma única vez por pessoa (o banco guarda o que já viu).
import { usePathname } from "next/navigation";
import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { getMinhasConquistas, marcarConquistasVistas, type ConquistaNova } from "../../lib/api";
import { ds } from "../../lib/ds";
import { Button, Modal } from "../ds";
import { apresentarNova } from "./catalogo";
import { Desenho } from "./Conquistas";

const CHAVE_CONSULTA = "docudata:conquistas";
const INTERVALO = 60 * 60 * 1000; // o cálculo é pesado: fora do Meu perfil, no máximo uma vez por hora
const TAMANHO = 288;

const AvisarContext = createContext<(novas: ConquistaNova[]) => void>(() => {});
/** Põe na fila de avisos o que veio em `novas`; o que já entrou nela é ignorado. */
export const useAvisarConquistas = () => useContext(AvisarContext);

function consultouHaPouco(email: string) {
  try {
    const { quem, quando } = JSON.parse(localStorage.getItem(CHAVE_CONSULTA) ?? "{}");
    return quem === email && Date.now() - quando < INTERVALO;
  } catch { return false; }
}

/** Não interrompe quem está digitando ou com outra janela aberta, nem gasta a animação numa aba escondida. */
function ocupado() {
  return document.hidden || !!document.querySelector('[role="dialog"]')
    || !!document.activeElement?.matches("input, textarea, select, [contenteditable='true']");
}

function Aviso({ nova, restantes, onFechar }: { nova: ConquistaNova; restantes: number; onFechar: () => void }) {
  // Um valor por aviso: se mudasse a cada render, a animação recomeçaria.
  const [t] = useState(() => Date.now());
  // Com "reduzir movimento" no aparelho, ou se a animação falhar, mostra a peça parada.
  const [parada, setParada] = useState(() => matchMedia("(prefers-reduced-motion: reduce)").matches);
  const peca = apresentarNova(nova)!;

  // Se não der para guardar, o aviso volta no próximo acesso.
  useEffect(() => { void marcarConquistasVistas([nova.chave]).catch(() => {}); }, [nova.chave]);

  return (
    <Modal title="Você ganhou uma conquista" onClose={onFechar} width={420}
      footer={<Button variant="primary" onClick={onFechar}>{restantes ? "Ver a próxima" : "Fechar"}</Button>}>
      <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 10, textAlign: "center" }}>
        {parada ? <Desenho {...peca} tamanho={192} /> : (
          // eslint-disable-next-line @next/next/no-img-element
          <img src={`/conquistas/ganhou/${peca.arquivo}-ganhou.svg?t=${t}`} alt={`Conquista: ${peca.nome}`} width={TAMANHO} height={TAMANHO}
            onError={() => setParada(true)} style={{ width: TAMANHO, maxWidth: "100%", height: "auto", aspectRatio: "1" }} />
        )}
        <b style={{ fontSize: 18, color: ds.text }}>{peca.nome}</b>
        <span style={{ fontSize: 14, lineHeight: 1.5, color: ds.muted, overflowWrap: "anywhere" }}>{peca.comoGanhou}</span>
        {restantes > 0 && <span style={{ fontSize: 12.5, color: ds.muted }}>{restantes === 1 ? "Mais 1 conquista" : `Mais ${restantes} conquistas`}</span>}
      </div>
    </Modal>
  );
}

export function AvisoConquistasProvider({ email, children }: { email: string; children: ReactNode }) {
  const pathname = usePathname();
  const [fila, setFila] = useState<ConquistaNova[]>([]);
  const [aberto, setAberto] = useState(false);
  const jaNaFila = useRef(new Set<string>());

  const avisar = useCallback((novas: ConquistaNova[]) => {
    const ineditas = novas.filter((n) => !jaNaFila.current.has(n.chave) && apresentarNova(n));
    ineditas.forEach((n) => jaNaFila.current.add(n.chave));
    if (ineditas.length) setFila((f) => [...f, ...ineditas]);
  }, []);

  // O Meu perfil faz a própria consulta.
  const noPerfil = pathname === "/perfil";
  useEffect(() => {
    if (noPerfil || consultouHaPouco(email)) return;
    getMinhasConquistas().then(({ novas }) => {
      avisar(novas);
      // Com avisos pendentes não espera a hora: se a pessoa sair no meio da fila, o resto vem no próximo acesso.
      if (!novas.length) localStorage.setItem(CHAVE_CONSULTA, JSON.stringify({ quem: email, quando: Date.now() }));
    }).catch(() => { /* sem aviso agora; o Meu perfil mostra o erro */ });
  }, [email, noPerfil, avisar]);

  const temFila = fila.length > 0;
  useEffect(() => {
    if (!temFila || aberto) return;
    const abrir = () => { if (!ocupado()) setAberto(true); };
    abrir();
    const espera = setInterval(abrir, 1000);
    return () => clearInterval(espera);
  }, [temFila, aberto]);

  const fechar = () => {
    if (fila.length === 1) setAberto(false);
    setFila((f) => f.slice(1));
  };

  return (
    <AvisarContext.Provider value={avisar}>
      {children}
      {aberto && temFila && <Aviso key={fila[0].chave} nova={fila[0]} restantes={fila.length - 1} onFechar={fechar} />}
    </AvisarContext.Provider>
  );
}
