"use client";
// Aba Onboarding (Tech e PTA): o que o time precisa para entender o projeto que recebeu.
// Os links são os mesmos que Produto cadastra no cabeçalho dele.
import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";
import { getOnboarding, onboardingApi, type Onboarding, type Project } from "../lib/api";
import { ErrorNotice } from "./ds";
import { CampoEditavel, EdicaoContexto, type Edicao } from "./produto/edicao";
import { LINKS_PROJETO } from "./produto/links";
import { caixa, rotuloSecao } from "./produto/ui";

function Dado({ rotulo, children }: { rotulo: string; children: ReactNode }) {
  return (
    <div>
      <dt style={{ fontSize: 12, color: "var(--ds-muted)" }}>{rotulo}</dt>
      <dd style={{ margin: "2px 0 0", fontSize: 14, color: "var(--ds-text)", overflowWrap: "anywhere" }}>{children}</dd>
    </div>
  );
}

function Abrir({ url, children }: { url: string; children: ReactNode }) {
  return (
    <a href={url} target="_blank" rel="noopener noreferrer" style={{ color: "var(--ds-green)", fontWeight: 600, fontSize: 13.5 }}>
      {children} <span aria-hidden>↗</span>
    </a>
  );
}

export default function OnboardingTab({ project, podeGerir }: { project: Project; podeGerir: boolean }) {
  const [dados, setDados] = useState<Onboarding | null>(null);
  const [erro, setErro] = useState<string | null>(null);

  const carregar = useCallback(async () => {
    try { setDados(await getOnboarding(project.id)); }
    catch (e) { setErro((e as Error).message); }
  }, [project.id]);

  useEffect(() => { setErro(null); void carregar(); }, [carregar]);

  const edicao = useMemo<Edicao>(() => ({
    pode: podeGerir && !!dados?.ativo,
    ativo: !!dados?.ativo,
    projectId: project.id,
    executar: async (fn) => {
      setErro(null);
      try { await fn(); await carregar(); return true; }
      catch (e) { setErro((e as Error).message || "Não foi possível salvar"); return false; }
    },
  }), [podeGerir, dados?.ativo, project.id, carregar]);

  if (!dados) return erro ? <ErrorNotice>{erro}</ErrorNotice> : <p style={{ color: "var(--ds-muted)", fontSize: 13 }}>Carregando…</p>;

  return (
    <EdicaoContexto.Provider value={edicao}>
      <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
        {erro && <ErrorNotice>{erro}</ErrorNotice>}

        <section style={caixa}>
          <h2 style={rotuloSecao}>Sobre o projeto</h2>
          <p style={{ margin: "0 0 14px", fontSize: 14, lineHeight: 1.6, color: "var(--ds-text-2)", maxWidth: 720, whiteSpace: "pre-wrap" }}>
            {project.description || "Este projeto ainda não tem descrição."}
          </p>
          <dl style={{ margin: 0, display: "flex", flexWrap: "wrap", gap: "12px 32px" }}>
            <Dado rotulo="Cliente">{project.client}</Dado>
            {dados.decisor && <Dado rotulo="Decisor">{dados.decisor}</Dado>}
            {dados.pontos_focais && <Dado rotulo="Pontos focais">{dados.pontos_focais}</Dado>}
            {dados.pasta_drive && (
              <Dado rotulo="Pasta do projeto no Drive">
                <Abrir url={dados.pasta_drive.url}>{dados.pasta_drive.nome || "Abrir pasta"}</Abrir>
              </Dado>
            )}
          </dl>
        </section>

        <section style={caixa}>
          <h2 style={rotuloSecao}>Materiais do projeto</h2>
          <ul style={{ listStyle: "none", margin: 0, padding: 0 }}>
            {LINKS_PROJETO.map(({ tipo, nome, paraQue }, i) => {
              const link = dados.links.find((l) => l.tipo === tipo);
              return (
                <li key={tipo} style={{ display: "flex", flexWrap: "wrap", alignItems: "center", justifyContent: "space-between", gap: "6px 16px", padding: "11px 0", borderTop: i ? "1px solid var(--ds-border)" : 0 }}>
                  <div>
                    <div style={{ fontSize: 14, fontWeight: 600, color: "var(--ds-text)" }}>{nome}</div>
                    <div style={{ fontSize: 12.5, color: "var(--ds-muted)" }}>{paraQue}</div>
                  </div>
                  <CampoEditavel
                    rotulo={`link ${nome}`} tipo="link" largura={280} valor={link?.url}
                    mostrar={link && <Abrir url={link.url}>Abrir</Abrir>}
                    onSalvar={async (url) => {
                      // Campo esvaziado remove o link.
                      if (url) await onboardingApi.definirLink(project.id, tipo, url);
                      else if (link) await onboardingApi.apagarLink(link.id);
                    }}
                  />
                </li>
              );
            })}
          </ul>
        </section>
      </div>
    </EdicaoContexto.Provider>
  );
}
