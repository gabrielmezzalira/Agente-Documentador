"use client";
// Aba Onboarding (Tech e PTA): o que o time precisa para entender o projeto que recebeu.
// Os links são os mesmos que Produto cadastra na aba Links dele.
import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";
import { getOnboarding, onboardingApi, type GeneratedDoc, type Onboarding, type Project } from "../lib/api";
import DocumentacaoInicial from "./DocumentacaoInicial";
import { ErrorNotice } from "./ds";
import { EdicaoContexto, type Edicao } from "./produto/edicao";
import ListaLinks from "./produto/ListaLinks";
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

export default function OnboardingTab({ project, docs, renderDoc, onDocCriado, podeGerir }: {
  project: Project;
  docs: GeneratedDoc[];
  renderDoc: (doc: GeneratedDoc) => ReactNode;
  onDocCriado: (doc: GeneratedDoc) => void;
  podeGerir: boolean;
}) {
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

        <ListaLinks links={dados.links} ocultar={project.subarea === "dados" ? ["business_case"] : []}
          documento={<DocumentacaoInicial projectId={project.id} docs={docs} renderDoc={renderDoc} onCriado={onDocCriado} podeGerir={podeGerir} />}
          definir={(tipo, url) => onboardingApi.definirLink(project.id, tipo, url)} apagar={onboardingApi.apagarLink} />
      </div>
    </EdicaoContexto.Provider>
  );
}
