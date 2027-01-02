"use client";

import { useCallback, useEffect, useState } from "react";
import { oportunidadesApi, type MapaOportunidades, type Oportunidade } from "../../lib/api";

/** As oportunidades que a pessoa pode ver neste projeto. `mapa` fica nulo enquanto carrega ou se o servidor ainda não as tem. */
export function useOportunidades(projectId: string, ligado = true) {
  const [mapa, setMapa] = useState<MapaOportunidades | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [aviso, setAviso] = useState("");

  const carregar = useCallback(async () => {
    if (!ligado) return;
    try {
      setMapa(await oportunidadesApi.listar(projectId));
      setErro(null);
    } catch (e) {
      if (![403, 404, 503].includes((e as { status?: number }).status ?? 0)) setErro((e as Error).message);
    }
  }, [projectId, ligado]);
  useEffect(() => { void carregar(); }, [carregar]);

  useEffect(() => {
    if (!aviso) return;
    const t = setTimeout(() => setAviso(""), 5000);
    return () => clearTimeout(t);
  }, [aviso]);

  /** A resposta já traz a oportunidade nova: aparece na hora, e a lista é buscada de novo para acertar as contagens. */
  const mudou = useCallback((o: Oportunidade, mensagem: string) => {
    setMapa((m) => m && { ...m, itens: m.itens.some((x) => x.id === o.id) ? m.itens.map((x) => (x.id === o.id ? o : x)) : [o, ...m.itens] });
    setAviso(mensagem);
    void carregar();
  }, [carregar]);

  return { mapa, erro, aviso, carregar, mudou };
}

export type Oportunidades = ReturnType<typeof useOportunidades>;
