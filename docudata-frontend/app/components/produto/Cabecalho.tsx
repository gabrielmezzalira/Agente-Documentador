"use client";
// Cabeçalho do projeto de Produto, desenhado nos espaços que o page.tsx reserva no
// topo da tela (portais): nome da sprint no selo, "Decisor · Pontos focais · Gerente"
// na linha do cliente e a fileira de LINKS logo abaixo (desce junto se a descrição abrir).
import { useEffect, useState, type CSSProperties, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { produtoApi, type ProdutoVisao } from "../../lib/api";
import { Adicionar, CampoEditavel, botao, botaoPrimario, entrada, useEdicao } from "./edicao";
import { SLOT_LINKS, SLOT_PESSOAS, SLOT_SPRINT } from "./perfil";
import { APreencher } from "./ui";


export const NOME_LINK = { figjam: "FigJam", prototipo: "Protótipo", business_case: "Business Case", drive: "Drive" } as const;

const forte: CSSProperties = { color: "var(--ds-text-2)", fontWeight: 600 };
const separador = <span aria-hidden style={{ color: "var(--ds-dim)" }}>·</span>;

/** Pílula com borda, como no protótipo. */
export const pilula: CSSProperties = {
  display: "inline-flex", alignItems: "center", gap: 8, padding: "7px 14px", borderRadius: 10,
  border: "1px solid var(--ds-border-strong)", background: "var(--ds-surface, transparent)",
  color: "var(--ds-text-2)", fontSize: 13.5, fontWeight: 500, textDecoration: "none",
  cursor: "pointer", fontFamily: "inherit", lineHeight: 1.2,
};

function Portal({ id, children }: { id: string; children: ReactNode }) {
  const [alvo, setAlvo] = useState<HTMLElement | null>(null);
  // Sem dependências: o espaço pode aparecer depois (o selo da sprint só existe com sprint iniciada).
  useEffect(() => {
    const el = document.getElementById(id);
    if (el !== alvo) setAlvo(el);
  });
  return alvo ? createPortal(children, alvo) : null;
}

/** "Ponto focal" com um nome; "Pontos focais" com vários (vírgula ou "e"). */
export function rotuloPontosFocais(valor: string | null | undefined): string {
  return valor && /,|\se\s/.test(valor) ? "Pontos focais" : "Ponto focal";
}

function Pessoas({ visao, gerente }: { visao: ProdutoVisao; gerente: string | null | undefined }) {
  const { projectId } = useEdicao();
  const p = visao.projeto;
  return (
    <>
      {separador}
      <span style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
        Decisor{" "}
        {p.decisor_ativo
          ? <CampoEditavel rotulo="decisor" valor={p.decisor} largura={200} mostrar={<b style={forte}>{p.decisor}</b>}
              onSalvar={(v) => produtoApi.projeto(projectId, { decisor: v })} />
          : <APreencher />}
      </span>
      {separador}
      <span style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
        {rotuloPontosFocais(p.pontos_focais)}{" "}
        <CampoEditavel rotulo="pontos focais" valor={p.pontos_focais} largura={280} mostrar={<b style={forte}>{p.pontos_focais}</b>}
          onSalvar={(v) => produtoApi.projeto(projectId, { pontos_focais: v })} />
      </span>
      {separador}
      <span style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
        Gerente {gerente ? <b style={forte}>{gerente}</b> : <APreencher />}
      </span>
    </>
  );
}

function Links({ visao }: { visao: ProdutoVisao }) {
  const { pode, projectId, executar } = useEdicao();
  const [tipo, setTipo] = useState<keyof typeof NOME_LINK>("figjam");
  const [url, setUrl] = useState("");
  const [sobre, setSobre] = useState<string | null>(null);
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
      <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 11.5, letterSpacing: "0.12em", color: "var(--ds-muted)", marginRight: 6 }}>
        LINKS
      </span>
      {visao.links.map((l) => (
        <span key={l.id} style={{ position: "relative", display: "inline-flex" }}
          onMouseEnter={() => setSobre(l.id)} onMouseLeave={() => setSobre(null)}>
          <a href={l.url} target="_blank" rel="noopener noreferrer" style={pilula}>
            {NOME_LINK[l.tipo]} <span aria-hidden style={{ color: "var(--ds-muted)" }}>↗</span>
          </a>
          {pode && (
            <button type="button" aria-label={`Remover link ${NOME_LINK[l.tipo]}`} title="Remover link"
              onClick={() => void executar(() => produtoApi.apagarLink(l.id))}
              style={{
                position: "absolute", top: -7, right: -7, width: 18, height: 18, borderRadius: 9, padding: 0,
                border: "1px solid var(--ds-border-strong)", background: "var(--ds-bg, #fff)", color: "var(--ds-muted)",
                fontSize: 11, lineHeight: "16px", cursor: "pointer", opacity: sobre === l.id ? 1 : 0, transition: "opacity .12s",
              }}>×</button>
          )}
        </span>
      ))}
      {pode ? (
        <Adicionar rotulo="Adicionar link" estilo={pilula}>
          {(fechar) => (
            <>
              <select aria-label="Tipo de link" value={tipo} onChange={(e) => setTipo(e.target.value as keyof typeof NOME_LINK)} style={entrada}>
                {Object.entries(NOME_LINK).map(([k, n]) => <option key={k} value={k}>{n}</option>)}
              </select>
              <input aria-label="Endereço do link" type="url" placeholder="https://" value={url} onChange={(e) => setUrl(e.target.value)} style={{ ...entrada, width: 260 }} />
              <button type="button" style={botaoPrimario} onClick={async () => {
                if (await executar(() => produtoApi.definirLink(projectId, tipo, url.trim()))) { setUrl(""); fechar(); }
              }}>Salvar</button>
              <button type="button" style={botao} onClick={fechar}>Cancelar</button>
            </>
          )}
        </Adicionar>
      ) : !visao.links.length && <APreencher>sem links</APreencher>}
    </div>
  );
}

export default function Cabecalho({ visao, gerente, sprintNumero }: {
  visao: ProdutoVisao; gerente: string | null | undefined; sprintNumero: number | null;
}) {
  const nome = sprintNumero != null ? visao.sprints.find((s) => s.numero === sprintNumero)?.nome : null;
  return (
    <>
      {nome && <Portal id={SLOT_SPRINT}><span> · {nome}</span></Portal>}
      <Portal id={SLOT_PESSOAS}><Pessoas visao={visao} gerente={gerente} /></Portal>
      <Portal id={SLOT_LINKS}><Links visao={visao} /></Portal>
    </>
  );
}
