"use client";
// Materiais do projeto: a Documentação Inicial e um link por tipo, todos opcionais.
// É a aba Links de Produto e uma seção do Onboarding de Tech e PTA.
import type { ReactNode } from "react";
import type { LinkProjeto, TipoLinkProjeto } from "../../lib/api";
import { CampoEditavel } from "./edicao";
import { LINKS_PROJETO } from "./links";
import { caixa, rotuloSecao } from "./ui";

export default function ListaLinks({ documento, ocultar = [], links, definir, apagar }: {
  documento: ReactNode;
  ocultar?: TipoLinkProjeto[];
  links: LinkProjeto[];
  definir: (tipo: TipoLinkProjeto, url: string) => Promise<unknown>;
  apagar: (linkId: string) => Promise<unknown>;
}) {
  return (
    <section style={caixa}>
      <h2 style={{ ...rotuloSecao, marginBottom: 4 }}>Materiais do projeto</h2>
      <p style={{ margin: "0 0 6px", fontSize: 12.5, color: "var(--ds-muted)" }}>Todos são opcionais.</p>
      <ul style={{ listStyle: "none", margin: 0, padding: 0 }}>
        <li style={{ padding: "11px 0" }}>{documento}</li>
        {LINKS_PROJETO.filter((l) => !ocultar.includes(l.tipo)).map(({ tipo, nome, paraQue }) => {
          const link = links.find((l) => l.tipo === tipo);
          return (
            <li key={tipo} style={{ display: "flex", flexWrap: "wrap", alignItems: "center", justifyContent: "space-between", gap: "6px 16px", padding: "11px 0", borderTop: "1px solid var(--ds-border)" }}>
              <div>
                <div style={{ fontSize: 14, fontWeight: 600, color: "var(--ds-text)" }}>{nome}</div>
                <div style={{ fontSize: 12.5, color: "var(--ds-muted)" }}>{paraQue}</div>
              </div>
              <CampoEditavel
                rotulo={`link ${nome}`} tipo="link" largura={280} valor={link?.url} acaoVazio="adicionar"
                vazio={<span style={{ fontSize: 12.5, color: "var(--ds-dim)" }}>Não cadastrado</span>}
                mostrar={link && (
                  <a href={link.url} target="_blank" rel="noopener noreferrer" aria-label={`Abrir ${nome}`}
                    style={{ color: "var(--ds-green)", fontWeight: 600, fontSize: 13.5 }}>
                    Abrir <span aria-hidden>↗</span>
                  </a>
                )}
                onSalvar={async (url) => {
                  // Campo esvaziado remove o link.
                  if (url) await definir(tipo, url);
                  else if (link) await apagar(link.id);
                }}
              />
            </li>
          );
        })}
      </ul>
    </section>
  );
}
