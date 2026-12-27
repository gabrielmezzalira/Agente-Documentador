"use client";
// Aba "Projetos e conquistas" do Meu perfil. Só chega aqui o que é da própria pessoa.
import { useState } from "react";
import type { ConquistaDoPerfil, ProjetoDoPerfil } from "../../lib/api";
import { ds } from "../../lib/ds";
import { Card, Chip, EmptyState, ProgressBar, SectionLabel } from "../ds";
import Icon, { type IconName } from "../shell/Icon";
import { apresentar } from "./catalogo";

/** Desenho de `public/conquistas/{arquivo}.svg`; enquanto ele não existe, um provisório. */
function Desenho({ arquivo, icone, cor, trofeu, ganhou }: { arquivo: string; icone: IconName; cor: string; trofeu: boolean; ganhou: boolean }) {
  const [falta, setFalta] = useState(false);
  const estilo = { width: 96, height: 96, flex: "none", filter: ganhou ? undefined : "grayscale(1)", opacity: ganhou ? 1 : 0.35 } as const;
  // eslint-disable-next-line @next/next/no-img-element
  if (!falta) return <img src={`/conquistas/${arquivo}.svg`} alt="" width={96} height={96} onError={() => setFalta(true)} style={estilo} />;
  return (
    <span aria-hidden="true" style={{ ...estilo, display: "grid", placeItems: "center" }}>
      <span style={{
        width: 80, height: 80, display: "grid", placeItems: "center", color: cor, background: `color-mix(in srgb, ${cor} 16%, transparent)`,
        border: `3px solid ${cor}`, borderRadius: trofeu ? "16px 16px 40px 40px" : "50%",
      }}>
        <Icon name={icone} size={36} />
      </span>
    </span>
  );
}

function Conquista({ c }: { c: ConquistaDoPerfil }) {
  const p = apresentar(c);
  if (!p) return null;
  return (
    <li style={{ listStyle: "none" }}>
      <Card style={{ height: "100%" }}>
        <div style={{ padding: 16, display: "flex", flexDirection: "column", alignItems: "center", gap: 8, textAlign: "center" }}>
          <Desenho key={p.arquivo} arquivo={p.arquivo} icone={p.icone} cor={p.cor} trofeu={p.trofeu} ganhou={p.ganhou} />
          <b style={{ fontSize: 14, color: p.ganhou ? ds.text : ds.muted }}>{p.nome}</b>
          {p.ganhou ? p.total && <Chip tone="green">{p.total}</Chip> : <Chip>Ainda não conquistada</Chip>}
          <span style={{ fontSize: 12.5, lineHeight: 1.45, color: ds.muted }}>{p.comoGanha}</span>
          {p.progresso && (
            <div style={{ width: "100%", display: "flex", flexDirection: "column", gap: 5 }}>
              <ProgressBar pct={p.progresso.pct} label={`Próximo nível de ${p.nome}`} />
              <span style={{ fontSize: 12, color: ds.muted }}>Próximo nível: {p.progresso.texto}</span>
            </div>
          )}
        </div>
      </Card>
    </li>
  );
}

const AREA = { tech: "Tech", produto: "Produto" } as const;

export default function Conquistas({ projetos, conquistas }: { projetos: ProjetoDoPerfil[]; conquistas: ConquistaDoPerfil[] }) {
  return (
    <>
      <SectionLabel>Troféus e medalhas</SectionLabel>
      <ul className="ds-conquistas" style={{ margin: 0, padding: 0, display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(200px, 1fr))", gap: 14 }}>
        {conquistas.map((c) => <Conquista key={c.id} c={c} />)}
      </ul>
      <SectionLabel>Projetos</SectionLabel>
      {projetos.length === 0 ? <EmptyState>Você ainda não está em nenhum projeto de Tech ou Produto.</EmptyState> : (
        <Card>
          <ul style={{ margin: 0, padding: 0 }}>
            {projetos.map((p, i) => (
              <li key={p.id} style={{ listStyle: "none", padding: "14px 18px", display: "flex", alignItems: "center", gap: 12, flexWrap: "wrap", borderTop: i ? `1px solid ${ds.border}` : "none" }}>
                <span style={{ flex: 1, minWidth: 180, display: "flex", flexDirection: "column", gap: 2 }}>
                  <b style={{ fontSize: 14, color: ds.text, overflowWrap: "anywhere" }}>{p.nome}</b>
                  <span style={{ fontSize: 12.5, color: ds.muted }}>{[AREA[p.area], ...p.papeis].join(" · ")}</span>
                </span>
                {p.saiu && <Chip>Você saiu do projeto</Chip>}
                <Chip tone={p.finalizado ? "green" : "neutral"} dot>{p.finalizado ? "Finalizado" : "Em andamento"}</Chip>
              </li>
            ))}
          </ul>
        </Card>
      )}
    </>
  );
}
