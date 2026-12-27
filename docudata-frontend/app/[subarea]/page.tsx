"use client";

import { Suspense, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import { listProjects, searchStack, type Project, type StackSearchResult, type Subarea } from "../lib/api";
import { ds, innerStyle } from "../lib/ds";
import { ButtonLink, Card, EmptyState, ErrorNotice, PageHeader, StatusDot } from "../components/ds";
import Icon from "../components/shell/Icon";
import { useAuth, useSomenteLeitura } from "../components/AuthGuard";
import ProjectListCard, { ProjectMiniRow, isStale } from "../components/projects/ProjectListCard";

const SUBAREA_COPY: Record<Subarea, { label: string; description: string }> = {
  dados: { label: "Tech", description: "Acompanhe sprints, decisões e documentação dos projetos de tecnologia em um só lugar." },
  dev: { label: "Produto", description: "Centralize o contexto, as decisões e a documentação dos projetos de produto." },
  pta: { label: "PTA", description: "Acompanhe sprints, decisões e documentação dos projetos do processo seletivo do CITi." },
};

function SubareaHome() {
  const { subarea } = useParams<{ subarea: Subarea }>();
  const queryFromUrl = (useSearchParams().get("q") ?? "").trim();
  const [projects, setProjects] = useState<Project[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const somenteLeitura = useSomenteLeitura();
  const emOperacoes = useAuth()?.cargo === "operacoes";

  const [searchQuery, setSearchQuery] = useState(queryFromUrl);
  const [searchResults, setSearchResults] = useState<StackSearchResult[] | null>(null);
  const [searching, setSearching] = useState(false);
  const debounceRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    setLoading(true);
    listProjects(subarea)
      .then(setProjects)
      .catch(() => setError("Não foi possível carregar os projetos."))
      .finally(() => setLoading(false));

    // Voltar pelo navegador (o Safari restaura a página inteira do cache) ou
    // retornar à aba mostrava a lista antiga: um projeto recém-criado só
    // aparecia depois de recarregar. Busca de novo, em silêncio, nesses casos.
    const recarregar = () => {
      listProjects(subarea).then(setProjects).catch(() => {});
    };
    const aoMostrar = (e: PageTransitionEvent) => { if (e.persisted) recarregar(); };
    const aoVoltarAba = () => { if (document.visibilityState === "visible") recarregar(); };
    window.addEventListener("pageshow", aoMostrar);
    document.addEventListener("visibilitychange", aoVoltarAba);
    return () => {
      window.removeEventListener("pageshow", aoMostrar);
      document.removeEventListener("visibilitychange", aoVoltarAba);
    };
  }, [subarea]);

  function runSearch(value: string, delay: number) {
    setSearchQuery(value);
    if (debounceRef.current) clearTimeout(debounceRef.current);
    if (!value.trim()) { setSearchResults(null); return; }
    debounceRef.current = setTimeout(async () => {
      setSearching(true);
      try {
        const res = await searchStack(value.trim(), subarea);
        setSearchResults(res.results);
      } catch { setSearchResults([]); }
      finally { setSearching(false); }
    }, delay);
  }

  // A busca da barra superior leva até aqui com ?q=: dispara a mesma busca por tecnologia.
  useEffect(() => {
    if (queryFromUrl) runSearch(queryFromUrl, 0);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [queryFromUrl, subarea]);

  function clearSearch() {
    if (debounceRef.current) clearTimeout(debounceRef.current);
    setSearchQuery("");
    setSearchResults(null);
    setSearching(false);
  }

  const copy = SUBAREA_COPY[subarea] ?? SUBAREA_COPY.dados;
  const activeProjects = projects.filter((p) => !p.is_delivered).length;
  const deliveredProjects = projects.filter((p) => p.is_delivered).length;
  const attentionProjects = projects.filter(isStale).length;
  const ativos = projects.filter((p) => !p.is_delivered);
  const entregues = projects.filter((p) => p.is_delivered);
  const statValue = (value: number) => (loading ? "—" : String(value));

  const stats = [
    { value: activeProjects, label: "Projetos ativos", tone: "green" as const },
    { value: deliveredProjects, label: "Entregues", tone: "neutral" as const },
    { value: attentionProjects, label: "Pedem atenção", tone: "red" as const },
  ];

  return (
    <>
      <PageHeader
        eyebrow="Visão geral"
        title={`Projetos de ${copy.label}`}
        subtitle={copy.description}
        actions={somenteLeitura ? undefined : <ButtonLink href={`/${subarea}/projects/new`} variant="primary"><Icon name="plus" size={15} /> Novo projeto</ButtonLink>}
      />

      <Card>
        <div role="group" aria-label="Resumo dos projetos" aria-live="polite" style={{ display: "grid", gridTemplateColumns: "repeat(3, minmax(0, 1fr))" }}>
          {stats.map((stat, i) => (
            <div key={stat.label} style={{ borderLeft: i > 0 ? `1px solid ${ds.border}` : "none", padding: "22px 24px", display: "flex", alignItems: "center", gap: 16 }}>
              <StatusDot tone={stat.tone} />
              <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                <span style={{ fontSize: 32, fontWeight: 700, letterSpacing: "-0.03em", color: ds.white, lineHeight: 1 }}>{statValue(stat.value)}</span>
                <span style={{ fontSize: 13, color: ds.muted }}>{stat.label}</span>
              </div>
            </div>
          ))}
        </div>
      </Card>

      {/* BUSCA CROSS-PROJETO */}
      <section aria-labelledby="search-title" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", gap: 16, flexWrap: "wrap" }}>
          <strong id="search-title" style={{ fontSize: 15, fontWeight: 600, color: ds.white }}>Busca entre projetos</strong>
          <span style={{ fontSize: 13, color: ds.muted }}>Encontre tecnologias utilizadas nesta subárea</span>
        </div>
        <div style={{ background: "var(--ds-surface)", border: "1px solid var(--ds-card-line)", borderRadius: 10, height: 42, display: "flex", alignItems: "center", gap: 10, padding: "0 12px", color: ds.muted }}>
          <Icon name="search" size={15} />
          <label htmlFor="project-search" style={{ position: "absolute", width: 1, height: 1, overflow: "hidden", clip: "rect(0 0 0 0)" }}>Buscar tecnologia nos projetos</label>
          <input
            id="project-search"
            type="text"
            placeholder="Busque por Python, Spark, React…"
            value={searchQuery}
            onChange={(e) => runSearch(e.target.value, 400)}
            style={{ flex: 1, minWidth: 0, background: "transparent", border: "none", outline: "none", color: ds.text2, fontSize: 13.5, fontFamily: "inherit" }}
          />
          {searching && <span style={{ fontSize: 12, color: ds.muted }}>Buscando…</span>}
          {searchQuery && (
            <button type="button" onClick={clearSearch} aria-label="Limpar busca" style={{ background: "none", border: "none", color: ds.muted, fontSize: 20, cursor: "pointer", lineHeight: 1 }}>×</button>
          )}
        </div>

        {searchQuery.trim() && searchResults !== null && (
          <Card style={{ overflow: "hidden" }}>
            {searchResults.length === 0 ? (
              <p style={{ padding: "16px 20px", color: ds.muted, fontSize: 14 }}>Nenhum projeto encontrou &quot;{searchQuery}&quot; na stack.</p>
            ) : (
              <>
                <p style={{ padding: "12px 20px 8px", fontFamily: ds.fontMono, fontSize: 11, letterSpacing: "0.16em", textTransform: "uppercase", color: ds.muted, borderBottom: `1px solid ${ds.border}` }}>
                  {searchResults.length} projeto{searchResults.length !== 1 ? "s" : ""} com &quot;{searchQuery}&quot;
                </p>
                {searchResults.map((r) => (
                  <Link key={r.project_id} href={`/${subarea}/projects/${r.project_id}`} className="ds-row-link" style={{ display: "block", padding: "14px 20px", borderBottom: `1px solid ${ds.border}` }}>
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "start", gap: 12 }}>
                      <div>
                        <span style={{ fontWeight: 600, fontSize: 14, color: ds.text }}>{r.project_name}</span>
                        <span style={{ marginLeft: 8, fontSize: 13, color: ds.green, fontWeight: 500 }}>{r.client}</span>
                      </div>
                      <div style={{ display: "flex", gap: 4, flexWrap: "wrap", justifyContent: "flex-end" }}>
                        {r.sprints.map((s) => (
                          <span key={s} style={{ background: ds.greenSoft, color: ds.green, borderRadius: 4, padding: "2px 8px", fontSize: 11, fontWeight: 600 }}>Sprint {s}</span>
                        ))}
                      </div>
                    </div>
                    {r.sample_context && (
                      <p style={{ marginTop: 6, fontSize: 13, color: ds.muted, lineHeight: 1.5, display: "-webkit-box", WebkitLineClamp: 2, WebkitBoxOrient: "vertical", overflow: "hidden" }}>
                        {r.sample_context}
                      </p>
                    )}
                  </Link>
                ))}
              </>
            )}
          </Card>
        )}
      </section>

      {loading && <p style={{ color: ds.muted }}>Carregando…</p>}
      {error && <ErrorNotice>{error}</ErrorNotice>}
      {!loading && !error && projects.length === 0 && <EmptyState>{emOperacoes ? "Nenhum projeto liberado para você nesta subárea." : somenteLeitura ? "Nenhum projeto nesta subárea ainda." : "Nenhum projeto ainda. Crie o primeiro projeto para começar."}</EmptyState>}

      {ativos.length > 0 && (
        <section style={{ display: "flex", flexDirection: "column", gap: 12 }} aria-label="Projetos em andamento">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline" }}>
            <h2 style={{ fontSize: 17, fontWeight: 600, color: ds.white }}>Em andamento</h2>
            <span style={{ fontSize: 12.5, color: ds.muted }}>{ativos.length} projeto{ativos.length !== 1 ? "s" : ""}</span>
          </div>
          {ativos.map((p) => <ProjectListCard key={p.id} project={p} subarea={subarea} />)}
        </section>
      )}

      {entregues.length > 0 && (
        <section style={{ display: "flex", flexDirection: "column", gap: 10 }} aria-label="Projetos entregues">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline" }}>
            <h2 style={{ fontSize: 15, fontWeight: 600, color: ds.text2 }}>Entregues</h2>
            <span style={{ fontSize: 12.5, color: ds.muted }}>{entregues.length} projeto{entregues.length !== 1 ? "s" : ""}</span>
          </div>
          <div className="ds-plmini-wrap">
            {entregues.map((p) => <ProjectMiniRow key={p.id} project={p} subarea={subarea} />)}
          </div>
        </section>
      )}
    </>
  );
}

export default function Home() {
  return (
    <Suspense fallback={null}>
      <SubareaHome />
    </Suspense>
  );
}

