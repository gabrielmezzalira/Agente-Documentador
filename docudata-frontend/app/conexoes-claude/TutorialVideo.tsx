"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";
import { ds } from "../lib/ds";

/** Ponto do cursor na cena: `at` vai de 0 a 1 dentro da cena; coordenadas no palco de 640×400. */
export interface PontoCursor {
  at: number;
  x: number;
  y: number;
  clique?: boolean;
}

export interface Cena {
  titulo: string;
  detalhe: ReactNode;
  duracao: number;
  cursor: PontoCursor[];
  /** p vai de 0 a 1 ao longo da cena. */
  render: (p: number) => ReactNode;
}

const LARGURA = 640;
const ALTURA = 400;

const suave = (x: number) => (x < 0.5 ? 4 * x * x * x : 1 - (-2 * x + 2) ** 3 / 2);

function posicaoCursor(pontos: PontoCursor[], p: number) {
  if (!pontos.length) return null;
  if (p <= pontos[0].at) return pontos[0];
  for (let i = 1; i < pontos.length; i++) {
    const a = pontos[i - 1];
    const b = pontos[i];
    if (p <= b.at) {
      const k = suave((p - a.at) / Math.max(b.at - a.at, 0.0001));
      return { at: p, x: a.x + (b.x - a.x) * k, y: a.y + (b.y - a.y) * k };
    }
  }
  return pontos[pontos.length - 1];
}

function cliqueAtivo(pontos: PontoCursor[], p: number) {
  const c = pontos.find((k) => k.clique && p >= k.at && p <= k.at + 0.07);
  return c ? (p - c.at) / 0.07 : null;
}

/**
 * Vídeo de tutorial feito em código: cada cena desenha a tela no instante p, um cursor anda entre os
 * pontos e a lista ao lado acompanha o passo. Com "reduzir movimento" não toca sozinho e mostra o
 * quadro final de cada passo.
 */
export default function TutorialVideo({ cenas, rotulo }: { cenas: Cena[]; rotulo: string }) {
  const total = cenas.reduce((s, c) => s + c.duracao, 0);
  const [t, setT] = useState(0);
  const [tocando, setTocando] = useState(false);
  const [reduzido, setReduzido] = useState(false);
  const [escala, setEscala] = useState(1);
  const palco = useRef<HTMLDivElement>(null);
  const caixa = useRef<HTMLDivElement>(null);
  const tRef = useRef(0);
  tRef.current = t;

  useEffect(() => {
    const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
    setReduzido(mq.matches);
    if (mq.matches) return;
    // Só começa quando o vídeo aparece na tela.
    const el = caixa.current;
    if (!el || typeof IntersectionObserver === "undefined") { setTocando(true); return; }
    const io = new IntersectionObserver(([e]) => { if (e.isIntersecting) { setTocando(true); io.disconnect(); } }, { threshold: 0.4 });
    io.observe(el);
    return () => io.disconnect();
  }, []);

  useEffect(() => {
    const el = palco.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => setEscala(e.contentRect.width / LARGURA));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  useEffect(() => {
    if (!tocando) return;
    let quadro = 0;
    let antes = performance.now();
    const passo = (agora: number) => {
      const novo = Math.min(tRef.current + (agora - antes), total);
      antes = agora;
      setT(novo);
      if (novo >= total) { setTocando(false); return; }
      quadro = requestAnimationFrame(passo);
    };
    quadro = requestAnimationFrame(passo);
    return () => cancelAnimationFrame(quadro);
  }, [tocando, total]);

  let inicio = 0;
  let indice = cenas.length - 1;
  for (let i = 0; i < cenas.length; i++) {
    if (t < inicio + cenas[i].duracao || i === cenas.length - 1) { indice = i; break; }
    inicio += cenas[i].duracao;
  }
  const cena = cenas[indice];
  const p = reduzido && !tocando ? 1 : Math.min((t - inicio) / cena.duracao, 1);
  const cursor = reduzido && !tocando ? null : posicaoCursor(cena.cursor, p);
  const clique = cursor ? cliqueAtivo(cena.cursor, p) : null;
  const acabou = t >= total;

  function irPara(i: number) {
    const ini = cenas.slice(0, i).reduce((s, c) => s + c.duracao, 0);
    setT(ini);
    if (!reduzido) setTocando(true);
  }

  function alternar() {
    if (acabou) { setT(0); setTocando(true); return; }
    setTocando((v) => !v);
  }

  return (
    <div ref={caixa} style={{ display: "flex", gap: 20, flexWrap: "wrap", alignItems: "flex-start" }}>
      <figure style={{ flex: "1 1 460px", minWidth: 0, margin: 0, display: "flex", flexDirection: "column", gap: 10 }}>
        <div ref={palco} role="img" aria-label={`${rotulo}. Passo ${indice + 1} de ${cenas.length}: ${cena.titulo}`}
          style={{ position: "relative", width: "100%", aspectRatio: `${LARGURA} / ${ALTURA}`, overflow: "hidden",
            borderRadius: 14, border: `1px solid ${ds.border}`, background: ds.surface }}>
          <div style={{ position: "absolute", left: 0, top: 0, width: LARGURA, height: ALTURA, transform: `scale(${escala})`,
            transformOrigin: "0 0", fontFamily: ds.fontSans, color: ds.text }}>
            {cena.render(p)}
            {cursor && (
              <div aria-hidden style={{ position: "absolute", left: cursor.x, top: cursor.y, pointerEvents: "none", zIndex: 50 }}>
                {clique !== null && (
                  <span style={{ position: "absolute", left: -14, top: -14, width: 28, height: 28, borderRadius: 999,
                    border: `2px solid ${ds.greenFill}`, opacity: 1 - clique, transform: `scale(${0.6 + clique})` }} />
                )}
                <svg width="18" height="22" viewBox="0 0 18 22" style={{ display: "block", filter: "drop-shadow(0 2px 3px rgb(0 0 0 / .45))",
                  transform: clique !== null && clique < 0.5 ? "scale(.88)" : "none", transformOrigin: "0 0" }}>
                  <path d="M1 1 L1 17 L5.5 13 L8.6 20 L11.4 18.8 L8.4 12 L14.5 12 Z" fill="#fff" stroke="#111" strokeWidth="1.4" strokeLinejoin="round" />
                </svg>
              </div>
            )}
          </div>
          <div style={{ position: "absolute", left: 12, right: 12, bottom: 10, display: "flex", justifyContent: "center", pointerEvents: "none" }}>
            <span style={{ background: "rgb(0 0 0 / .72)", color: "#fff", fontSize: 13, padding: "5px 12px", borderRadius: 8, lineHeight: 1.4 }}>
              {indice + 1}. {cena.titulo}
            </span>
          </div>
        </div>
        <figcaption style={{ display: "flex", alignItems: "center", gap: 10 }}>
          <button type="button" onClick={alternar} aria-label={acabou ? "Ver de novo" : tocando ? "Pausar" : "Tocar"}
            style={{ width: 34, height: 34, borderRadius: 999, border: `1px solid ${ds.greenLine}`, background: ds.greenSoft,
              color: ds.green, cursor: "pointer", display: "grid", placeItems: "center", flexShrink: 0 }}>
            {acabou ? (
              <svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="2"><path d="M2.5 8a5.5 5.5 0 1 0 1.6-3.9" /><path d="M2 2v3.5h3.5" /></svg>
            ) : tocando ? (
              <svg width="12" height="12" viewBox="0 0 12 12" fill="currentColor"><rect x="1.5" y="1" width="3" height="10" rx="1" /><rect x="7.5" y="1" width="3" height="10" rx="1" /></svg>
            ) : (
              <svg width="12" height="12" viewBox="0 0 12 12" fill="currentColor"><path d="M2.5 1.2v9.6L10.5 6z" /></svg>
            )}
          </button>
          <div style={{ display: "flex", gap: 4, flex: 1 }}>
            {cenas.map((c, i) => {
              const ini = cenas.slice(0, i).reduce((s, x) => s + x.duracao, 0);
              const cheio = Math.max(0, Math.min((t - ini) / c.duracao, 1));
              return (
                <button key={c.titulo} type="button" onClick={() => irPara(i)} aria-label={`Ir para o passo ${i + 1}: ${c.titulo}`}
                  style={{ flex: c.duracao, height: 14, padding: "5px 0", border: "none", background: "transparent", cursor: "pointer" }}>
                  <span style={{ display: "block", height: 4, borderRadius: 4, background: ds.surface3, overflow: "hidden" }}>
                    <span style={{ display: "block", height: "100%", width: `${cheio * 100}%`, background: ds.greenFill }} />
                  </span>
                </button>
              );
            })}
          </div>
        </figcaption>
      </figure>

      <ol style={{ flex: "1 1 280px", listStyle: "none", margin: 0, padding: 0, display: "flex", flexDirection: "column", gap: 6 }}>
        {cenas.map((c, i) => {
          const ativo = i === indice;
          return (
            <li key={c.titulo} aria-current={ativo ? "step" : undefined}
              style={{ padding: "10px 12px", borderRadius: 10, border: `1px solid ${ativo ? ds.greenLine : "transparent"}`,
                background: ativo ? ds.greenSoft : "transparent", transition: "background .2s, border-color .2s" }}>
              <button type="button" onClick={() => irPara(i)}
                style={{ width: "100%", textAlign: "left", display: "flex", alignItems: "center", gap: 12, padding: 0,
                  border: "none", background: "transparent", cursor: "pointer", fontFamily: "inherit", fontSize: 14,
                  fontWeight: 600, color: ds.white }}>
                <span style={{ width: 22, height: 22, borderRadius: 999, flexShrink: 0, display: "grid", placeItems: "center",
                  fontSize: 12, fontWeight: 700, background: ativo ? ds.greenFill : ds.surface3, color: ativo ? ds.onGreen : ds.muted }}>
                  {i + 1}
                </span>
                {c.titulo}
              </button>
              <div style={{ paddingLeft: 34, marginTop: 3, fontSize: 14, lineHeight: 1.55, color: ds.text2 }}>{c.detalhe}</div>
            </li>
          );
        })}
      </ol>
    </div>
  );
}
