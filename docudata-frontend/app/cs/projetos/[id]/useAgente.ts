"use client";

import { useCallback, useEffect, useState } from "react";
import { csAgente, ErroHttp, type CsCampos, type CsExtracaoResumo, type CsPergunta, type CsSituacao } from "../../../lib/api";

export interface DadosAgente { situacao: CsSituacao; campos: CsCampos; perguntas: CsPergunta[]; extracoes: CsExtracaoResumo[] }

const INTERVALO = 8_000;

/**
 * O que o agente da cronologia já produziu. `inativo`: o servidor ainda não tem o agente, ou o projeto é de PTA;
 * a tela segue como era. Enquanto ele trabalha, consulta de novo até terminar.
 */
export function useAgente(projectId: string) {
  const [dados, setDados] = useState<DadosAgente | null>(null);
  const [inativo, setInativo] = useState(false);
  const [erro, setErro] = useState<string | null>(null);

  const carregar = useCallback(async () => {
    try {
      const [situacao, campos, perguntas, extracoes] = await Promise.all([
        csAgente.situacao(projectId), csAgente.campos(projectId), csAgente.perguntas(projectId), csAgente.extracoes(projectId),
      ]);
      setDados({ situacao, campos, perguntas, extracoes });
      setErro(null);
    } catch (e) {
      if (e instanceof ErroHttp && [404, 409, 503].includes(e.status)) setInativo(true);
      else setErro((e as Error).message);
    }
  }, [projectId]);

  useEffect(() => { void carregar(); }, [carregar]);

  const processando = dados?.situacao.estado === "processando";
  useEffect(() => {
    if (!processando) return;
    const t = setInterval(() => { void carregar(); }, INTERVALO);
    return () => clearInterval(t);
  }, [processando, carregar]);

  const mudar = useCallback((f: (atual: DadosAgente) => DadosAgente) => setDados((atual) => (atual ? f(atual) : atual)), []);
  return { dados, inativo, erro, carregar, mudar };
}

export type Agente = ReturnType<typeof useAgente>;
