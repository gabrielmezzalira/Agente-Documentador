"use client";

import { useState, type CSSProperties } from "react";
import { Button, Chip, ErrorNotice } from "../../../components/ds";
import { dataCurta, ESTADOS, nomesImpactados, nomeTipo } from "../../../components/oportunidades/comum";
import Detalhe from "../../../components/oportunidades/Detalhe";
import Registrar from "../../../components/oportunidades/Registrar";
import type { Oportunidades } from "../../../components/oportunidades/useOportunidades";
import { cardStyle, ds } from "../../../lib/ds";

const muted: CSSProperties = { fontSize: 13, color: ds.muted };
const celula: CSSProperties = { padding: "13px 18px", textAlign: "left", verticalAlign: "middle", borderBottom: `1px solid ${ds.border}` };
const dias = (iso: string) => Math.max(0, Math.floor((Date.now() - Date.parse(iso)) / 86_400_000));

/** Aba Oportunidades do CS: lista enxuta, com os detalhes só no clique. O que o gerente ainda não validou aparece só como contagem. */
export default function AbaOportunidades({ projectId, oportunidades }: { projectId: string; oportunidades: Oportunidades }) {
  const { mapa, mudou, aviso, erro } = oportunidades;
  const [aberta, setAberta] = useState<string | null>(null);
  const [registrando, setRegistrando] = useState(false);
  const [verDescartadas, setVerDescartadas] = useState(false);
  if (!mapa) {
    return erro ? <ErrorNotice>{erro}</ErrorNotice>
      : <div style={{ padding: "14px 16px", borderRadius: 12, border: `1.5px dashed ${ds.borderStrong}`, ...muted }}>As oportunidades ainda não estão disponíveis para este projeto.</div>;
  }
  const { perfil, aguardando } = mapa;
  const descartadas = mapa.itens.filter((o) => o.estado === "descartada");
  const linhas = verDescartadas ? mapa.itens : mapa.itens.filter((o) => o.estado !== "descartada");
  const sel = mapa.itens.find((o) => o.id === aberta);
  const espera = aguardando.mais_antiga ? dias(aguardando.mais_antiga) : 0;
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
      <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", justifyContent: "space-between", gap: 12 }}>
        <span style={{ fontSize: 14, color: aguardando.total ? ds.amber : ds.muted }}>
          {aguardando.total === 0 ? "Nenhuma sugestão aguardando validação."
            : perfil.tem_gerente ? `${aguardando.total} ${aguardando.total === 1 ? "sugestão aguarda" : "sugestões aguardam"} o gerente${aguardando.total === 1 ? "," : ", a mais antiga"} ${espera === 0 ? "desde hoje" : `há ${espera} ${espera === 1 ? "dia" : "dias"}`}`
              : `Projeto sem gerente vinculado: ${aguardando.total} ${aguardando.total === 1 ? "sugestão aguarda" : "sugestões aguardam"} a validação do CS`}
        </span>
        <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center" }}>
          <span role="status" style={{ fontSize: 13, color: ds.green, marginRight: aviso ? 10 : 0 }}>{aviso}</span>
          {perfil.registra && <Button variant="primary" onClick={() => setRegistrando(true)}>Registrar oportunidade</Button>}
        </div>
      </div>
      {linhas.length === 0 ? (
        <div style={{ ...cardStyle, padding: 24, ...muted }}>Nenhuma oportunidade validada neste projeto ainda.</div>
      ) : (
        <div style={{ ...cardStyle, padding: 0, overflowX: "auto" }}>
          <table aria-label="Oportunidades" style={{ width: "100%", minWidth: 680, borderCollapse: "separate", borderSpacing: 0, fontSize: 14, color: ds.text }}>
            <thead><tr>{[["Oportunidade", "40%"], ["Tipo", "13%"], ["Status", "22%"], ["Próximo passo", "25%"]].map(([t, w]) => <th key={t} scope="col" style={{ ...celula, width: w, fontSize: 13, fontWeight: 500, color: ds.muted }}>{t}</th>)}</tr></thead>
            <tbody>
              {linhas.map((o) => (
                <tr key={o.id}>
                  <td style={celula}>
                    <button type="button" onClick={() => setAberta(o.id)} style={{ minHeight: 32, padding: 0, border: 0, background: "none", font: "inherit", fontSize: 15, fontWeight: 600, color: ds.white, textAlign: "left", cursor: "pointer" }}>{o.titulo}</button>
                    <div style={muted}>Impacta: {nomesImpactados(o)}</div>
                    {(o.projetos?.length ?? 0) > 1 && <div style={{ fontSize: 13, color: ds.violet }}>Vale para {o.projetos!.length} projetos do cliente</div>}
                  </td>
                  <td style={celula}>{nomeTipo(o.tipo ?? o.tipo_sugerido)}</td>
                  <td style={celula}><Chip tone={ESTADOS[o.estado][1]}>{o.estado === "sugerida" ? "Aguardando o CS" : ESTADOS[o.estado][0]}</Chip></td>
                  <td style={celula}>{o.estado === "descartada" ? <span style={muted}>Encerrada</span> : o.proximo_passo || <span style={muted}>A definir</span>}{o.prazo && o.estado !== "descartada" && <div style={muted}>até {dataCurta(o.prazo)}</div>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {descartadas.length > 0 && (
        <Button size="sm" variant="ghost" aria-expanded={verDescartadas} style={{ alignSelf: "flex-end" }} onClick={() => setVerDescartadas((v) => !v)}>
          {verDescartadas ? "Ocultar descartadas" : `Ver descartadas (${descartadas.length})`}
        </Button>
      )}
      {registrando && <Registrar projectId={projectId} perfil={perfil} onRegistrada={mudou} onClose={() => setRegistrando(false)} />}
      {sel && <Detalhe key={`${sel.id}-${sel.versao}`} o={sel} onMudou={mudou} onClose={() => setAberta(null)} />}
    </div>
  );
}
