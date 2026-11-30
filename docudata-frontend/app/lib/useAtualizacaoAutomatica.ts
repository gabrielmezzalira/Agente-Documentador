"use client";

import { useEffect, useRef } from "react";

/**
 * Chama `atualizar` a cada `intervaloMs` enquanto a aba está visível, e logo que
 * ela volta a ficar visível. Assim o que outra pessoa mudou aparece sem F5.
 * Com `pausado` (arrastando um card, modal aberto) não atualiza, para não mexer
 * na tela no meio de uma ação.
 */
export function useAtualizacaoAutomatica(atualizar: () => void, { pausado = false, intervaloMs = 15000 } = {}) {
  const ref = useRef(atualizar);
  const pausadoRef = useRef(pausado);
  ref.current = atualizar;
  pausadoRef.current = pausado;

  useEffect(() => {
    const tentar = () => {
      if (document.visibilityState === "visible" && !pausadoRef.current) ref.current();
    };
    const id = window.setInterval(tentar, intervaloMs);
    document.addEventListener("visibilitychange", tentar);
    return () => {
      window.clearInterval(id);
      document.removeEventListener("visibilitychange", tentar);
    };
  }, [intervaloMs]);
}
