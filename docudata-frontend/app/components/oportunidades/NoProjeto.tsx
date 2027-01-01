"use client";

import { useState } from "react";
import type { Oportunidade } from "../../lib/api";
import { ds } from "../../lib/ds";
import { Button, Drawer, ErrorNotice } from "../ds";
import { dataCurta, nomeTipo, origem } from "./comum";
import Detalhe from "./Detalhe";
import Registrar from "./Registrar";
import type { Oportunidades } from "./useOportunidades";

/** Botões do cabeçalho do projeto e, para o gerente, o aviso do que espera a validação dele. Quem só observa não vê nada aqui. */
export default function OportunidadesNoProjeto({ projectId, oportunidades, parte }: { projectId: string; oportunidades: Oportunidades; parte: "botoes" | "aviso" }) {
  const [tela, setTela] = useState<"lista" | "registrar" | null>(null);
  const [aberta, setAberta] = useState<string | null>(null);
  const { mapa, mudou, aviso, erro } = oportunidades;
  if (!mapa?.perfil.registra) return null;
  const { perfil, itens } = mapa;
  const op = perfil.operacional;
  const pendentes = itens.filter((o) => o.pode_validar);
  const sel = itens.find((o) => o.id === aberta);
  const grupos: [string, Oportunidade[]][] = [
    [op ? (perfil.tem_gerente ? "Com o gerente" : "Com o CS") : "Aguardando a sua validação", itens.filter((o) => o.estado === "sugerida")],
    ["Com o CS", itens.filter((o) => !["sugerida", "descartada"].includes(o.estado))],
    ["Descartadas", itens.filter((o) => o.estado === "descartada")],
  ];
  const fechar = () => { setTela(null); setAberta(null); };

  const paineis = (
    <>
      {tela === "registrar" && <Registrar projectId={projectId} perfil={perfil} onRegistrada={mudou} onClose={fechar} />}
      {tela === "lista" && !sel && (
        <Drawer title={op ? "Minhas sugestões" : "Oportunidades deste projeto"} onClose={fechar} header={
          <div style={{ paddingBottom: 16 }}>
            <div style={{ fontSize: 18, fontWeight: 600, color: ds.white }}>{op ? "Minhas sugestões" : "Oportunidades deste projeto"}</div>
            <div style={{ fontSize: 13, color: ds.muted }}>{op ? "Só as que você registrou neste projeto" : "Sugestões do agente, do squad e da Review"}</div>
          </div>
        }>
          <div style={{ display: "flex", flexDirection: "column", gap: 24 }}>
            {erro && <ErrorNotice>{erro}</ErrorNotice>}
            {itens.length === 0 && <span style={{ fontSize: 14, color: ds.muted }}>{op ? "Você ainda não registrou oportunidades neste projeto." : "Nenhuma oportunidade neste projeto ainda."}</span>}
            {grupos.filter(([, l]) => l.length).map(([nome, lista]) => (
              <div key={nome} style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                <span style={{ fontSize: 13, fontWeight: 600, color: ds.text2 }}>{nome}</span>
                {lista.map((o) => (
                  <button key={o.id} type="button" onClick={() => setAberta(o.id)}
                    style={{ display: "flex", alignItems: "center", gap: 14, width: "100%", padding: "14px 16px", borderRadius: 12, border: `1px solid ${ds.border}`, background: ds.surface2, font: "inherit", textAlign: "left", cursor: "pointer" }}>
                    <span style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column", gap: 3 }}>
                      <span style={{ fontSize: 15, fontWeight: 600, color: ds.white, overflowWrap: "anywhere" }}>{o.titulo}</span>
                      <span style={{ fontSize: 13, color: ds.muted }}>{nomeTipo(o.tipo ?? o.tipo_sugerido)} · {origem(o)} · {dataCurta(o.created_at)}</span>
                    </span>
                    <span aria-hidden style={{ color: ds.green, fontSize: 18 }}>›</span>
                  </button>
                ))}
              </div>
            ))}
          </div>
        </Drawer>
      )}
      {tela === "lista" && sel && <Detalhe key={`${sel.id}-${sel.versao}`} o={sel} onMudou={mudou} onClose={fechar} onVoltar={() => setAberta(null)} />}
    </>
  );

  if (parte === "aviso") {
    if (!perfil.gerente || !pendentes.length) return null;
    return (
      <>
        <div role="status" style={{ display: "flex", flexWrap: "wrap", alignItems: "center", justifyContent: "space-between", gap: 14, padding: "14px 18px", margin: "0 0 18px", borderRadius: 12, border: `1px solid ${ds.greenLine}`, background: ds.greenSoft }}>
          <div style={{ minWidth: 0 }}>
            <div style={{ fontWeight: 600, color: ds.white }}>{pendentes.length === 1 ? "1 oportunidade aguarda a sua validação" : `${pendentes.length} oportunidades aguardam a sua validação`}</div>
            <div style={{ fontSize: 13, color: ds.text2 }}>Valide ou descarte. O CS só vê o que você validar.</div>
          </div>
          <Button onClick={() => setTela("lista")}>Revisar</Button>
        </div>
        {paineis}
      </>
    );
  }
  return (
    <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: "10px 0" }}>
      <span role="status" style={{ fontSize: 13, color: ds.green, marginRight: aviso ? 10 : 0 }}>{aviso}</span>
      {itens.length > 0 && <Button style={{ marginRight: 10 }} onClick={() => setTela("lista")}>{op ? "Minhas sugestões" : "Oportunidades"} ({itens.length})</Button>}
      <Button variant="primary" onClick={() => setTela("registrar")}>Registrar oportunidade</Button>
      {paineis}
    </div>
  );
}
