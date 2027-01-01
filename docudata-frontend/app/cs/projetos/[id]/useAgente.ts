"use client";

import { useCallback, useEffect, useState } from "react";
import { csAgente, ErroHttp, type CsCampos, type CsExtracaoResumo, type CsOportunidades, type CsPergunta, type CsSituacao, type CsUltimos } from "../../../lib/api";

export interface DadosAgente { situacao: CsSituacao; campos: CsCampos; perguntas: CsPergunta[]; extracoes: CsExtracaoResumo[]; oportunidades: CsOportunidades }

/** Trabalhando, confere a cada 8 s; parado, a cada minuto: um registro novo aparece sem recarregar a página. */
const TRABALHANDO = 8_000, PARADO = 60_000;

/**
 * O que o agente da cronologia já produziu. `inativo`: o servidor ainda não tem o agente, ou o projeto é de PTA;
 * a tela segue como era.
 */
export function useAgente(projectId: string) {
  const [dados, setDados] = useState<DadosAgente | null>(null);
  const [inativo, setInativo] = useState(false);
  const [erro, setErro] = useState<string | null>(null);

  const carregar = useCallback(async () => {
    try {
      const [situacao, campos, perguntas, extracoes, oportunidades] = await Promise.all([
        csAgente.situacao(projectId), csAgente.campos(projectId), csAgente.perguntas(projectId), csAgente.extracoes(projectId),
        csAgente.oportunidades(projectId),
      ]);
      setDados({ situacao, campos, perguntas, extracoes, oportunidades });
      setErro(null);
    } catch (e) {
      if (e instanceof ErroHttp && [404, 409, 503].includes(e.status)) setInativo(true);
      else setErro((e as Error).message);
    }
  }, [projectId]);

  useEffect(() => { void carregar(); }, [carregar]);

  const processando = dados?.situacao.estado === "processando";
  useEffect(() => {
    if (inativo) return;
    const t = setInterval(() => { if (!document.hidden) void carregar(); }, processando ? TRABALHANDO : PARADO);
    return () => clearInterval(t);
  }, [processando, inativo, carregar]);

  const mudar = useCallback((f: (atual: DadosAgente) => DadosAgente) => setDados((atual) => (atual ? f(atual) : atual)), []);
  // Não depende do agente: aparece mesmo com ele inativo, e é buscado de novo quando a situação muda.
  const [ultimos, setUltimos] = useState<CsUltimos | null>(null);
  useEffect(() => { csAgente.ultimos(projectId).then(setUltimos).catch(() => {}); }, [projectId, dados]);

  return { dados, ultimos, inativo, erro, carregar, mudar };
}

export type Agente = ReturnType<typeof useAgente>;
