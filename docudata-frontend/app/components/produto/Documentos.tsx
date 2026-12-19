"use client";
// Documentos de Produto: a pasta do projeto no Drive no centro (navegação de
// verdade, pela conta da subárea no servidor) e, embaixo, os arquivos ligados
// aos entregáveis e os documentos gerados no DocuData.
import { useCallback, useEffect, useState } from "react";
import { getProdutoDrive, produtoApi, type GeneratedDoc, type ProdutoDrive, type ProdutoVisao } from "../../lib/api";
import { CampoEditavel, botaoLink, useEdicao } from "./edicao";
import { APreencher, Etiqueta, STATUS_ENTREGAVEL, caixa, dm, rotuloSecao } from "./ui";

const NOME_DOC: Record<string, string> = { planning: "Planning", review: "Review", retrospectiva: "Retrospectiva", daily: "Daily", ata: "Ata" };

export default function Documentos({ visao, projectId, projectName, docs }: {
  visao: ProdutoVisao; projectId: string; projectName: string; docs: GeneratedDoc[];
}) {
  const { pode, executar } = useEdicao();
  const [pasta, setPasta] = useState<string | undefined>(undefined);
  const [drive, setDrive] = useState<ProdutoDrive | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [carregando, setCarregando] = useState(false);

  const abrir = useCallback(async (id?: string) => {
    if (!visao.ativo) return;
    setCarregando(true); setErro(null);
    try { setDrive(await getProdutoDrive(projectId, id)); setPasta(id); }
    catch (e) { setErro((e as Error).message); }
    finally { setCarregando(false); }
  }, [projectId, visao.ativo]);

  useEffect(() => { void abrir(undefined); }, [abrir, visao.projeto.drive?.pasta_id]);

  const atual = visao.sprints.findIndex((s) => s.status === "atual");
  const ate = atual < 0 ? visao.sprints.length - 1 : atual;
  const arquivos = visao.sprints.slice(0, ate + 1).flatMap((s) => s.entregaveis.map((e) => ({ ...e, sprint: `Sprint ${s.numero}${s.nome ? ` · ${s.nome}` : ""}` })));

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <section style={caixa} aria-label="Pasta do projeto no Google Drive">
        <h2 style={{ margin: 0, fontSize: 17, color: "var(--ds-white)" }}>{projectName} no Google Drive</h2>
        {!visao.ativo || !drive || !drive.configurada ? (
          <p style={{ margin: "8px 0 0", fontSize: 13, color: "var(--ds-text-2)" }}>
            Uma pasta por projeto, com uma subpasta por tipo de anexo. O DocuData ainda não tem o link desta pasta.{" "}
            <CampoEditavel rotulo="link da pasta no Drive" tipo="link" valor={null} largura={380}
              vazio={<APreencher>pasta [a preencher]</APreencher>}
              onSalvar={(v) => v ? produtoApi.definirDrive(projectId, v) : Promise.resolve()} />
          </p>
        ) : (
          <>
            <nav aria-label="Caminho" style={{ display: "flex", gap: 6, flexWrap: "wrap", fontSize: 12.5, color: "var(--ds-muted)", margin: "8px 0 12px" }}>
              {(drive.caminho ?? []).map((c, i, arr) => (
                <span key={c.id} style={{ display: "inline-flex", gap: 6 }}>
                  {i < arr.length - 1
                    ? <button type="button" onClick={() => abrir(i === 0 ? undefined : c.id)} style={{ background: "none", border: 0, padding: 0, color: "var(--ds-green)", cursor: "pointer", fontFamily: "inherit", fontSize: 12.5 }}>{c.nome}</button>
                    : <b style={{ color: "var(--ds-text-2)", fontWeight: 600 }}>{c.nome}</b>}
                  {i < arr.length - 1 && <span>/</span>}
                </span>
              ))}
            </nav>
            {carregando && <p style={{ fontSize: 12.5, color: "var(--ds-muted)" }}>Carregando…</p>}
            {!carregando && !(drive.itens ?? []).length && <p style={{ fontSize: 13, color: "var(--ds-muted)", margin: 0 }}>Pasta vazia.</p>}
            <ul style={{ listStyle: "none", margin: 0, padding: 0 }}>
              {(drive.itens ?? []).map((f, i) => (
                <li key={f.id} style={{ display: "grid", gridTemplateColumns: "1fr 110px 90px 160px", gap: 10, alignItems: "center", padding: "9px 4px", borderTop: i ? "1px solid var(--ds-border)" : "none", fontSize: 13 }}>
                  {f.pasta
                    ? <button type="button" onClick={() => abrir(f.id)} style={{ textAlign: "left", background: "none", border: 0, padding: 0, color: "var(--ds-text)", cursor: "pointer", fontFamily: "inherit", fontSize: 13 }}>📁 {f.nome}</button>
                    : f.link
                      ? <a href={f.link} target="_blank" rel="noopener noreferrer" style={{ color: "var(--ds-text)", textDecoration: "none" }}>{f.nome} ↗</a>
                      : <span style={{ color: "var(--ds-text)" }}>{f.nome}</span>}
                  <span style={{ color: "var(--ds-muted)" }}>{f.tipo}</span>
                  <span style={{ color: "var(--ds-muted)" }}>{f.modificado_em ? dm(f.modificado_em) : ""}</span>
                  <span style={{ color: "var(--ds-muted)" }}>{f.autor ?? ""}</span>
                </li>
              ))}
            </ul>
            {pasta && <button type="button" onClick={() => abrir(undefined)} style={{ marginTop: 8, background: "none", border: 0, padding: 0, color: "var(--ds-green)", cursor: "pointer", fontFamily: "inherit", fontSize: 12.5 }}>← Voltar à pasta do projeto</button>}
            {pode && (
              <div style={{ marginTop: 10, fontSize: 12, color: "var(--ds-muted)", display: "flex", gap: 10, flexWrap: "wrap" }}>
                <span>Trocar a pasta: <CampoEditavel rotulo="novo link da pasta no Drive" tipo="link" valor={null} largura={380} vazio={null}
                  onSalvar={(v) => v ? produtoApi.definirDrive(projectId, v) : Promise.resolve()} /></span>
                <button type="button" style={{ ...botaoLink, color: "var(--ds-muted)" }} onClick={() => void executar(() => produtoApi.removerDrive(projectId))}>desligar a pasta</button>
              </div>
            )}
          </>
        )}
        {erro && <p role="alert" style={{ margin: "8px 0 0", fontSize: 12.5, color: "var(--ds-red)" }}>{erro}</p>}
      </section>

      <section style={caixa} aria-label="Arquivos dos entregáveis">
        <p style={rotuloSecao}>Arquivos dos entregáveis</p>
        {!arquivos.length && <p style={{ margin: 0, fontSize: 13, color: "var(--ds-muted)" }}>Nenhum entregável até a sprint atual.</p>}
        <ul style={{ listStyle: "none", margin: 0, padding: 0 }}>
          {arquivos.map((a, i) => (
            <li key={a.id} style={{ display: "flex", justifyContent: "space-between", gap: 12, flexWrap: "wrap", padding: "9px 0", borderTop: i ? "1px solid var(--ds-border)" : "none", fontSize: 13 }}>
              <span style={{ color: "var(--ds-text)" }}><b style={{ color: "var(--ds-muted)", marginRight: 6 }}>{a.codigo}</b>{a.titulo}<span style={{ color: "var(--ds-muted)" }}> · {a.sprint}</span></span>
              <span style={{ display: "inline-flex", gap: 8, alignItems: "center" }}>
                <Etiqueta tom={STATUS_ENTREGAVEL[a.status][1]}>{STATUS_ENTREGAVEL[a.status][0]}</Etiqueta>
                {a.link ? <a href={a.link} target="_blank" rel="noopener noreferrer" style={{ color: "var(--ds-green)" }}>abrir ↗</a> : <APreencher>link [a preencher]</APreencher>}
              </span>
            </li>
          ))}
        </ul>
      </section>

      <section style={caixa} aria-label="Gerados no DocuData">
        <p style={rotuloSecao}>Gerados no DocuData · {docs.length}</p>
        {!docs.length && <p style={{ margin: 0, fontSize: 13, color: "var(--ds-muted)" }}>Nenhum documento gerado ainda.</p>}
        <ul style={{ listStyle: "none", margin: 0, padding: 0 }}>
          {docs.map((d, i) => (
            <li key={d.id} style={{ padding: "8px 0", borderTop: i ? "1px solid var(--ds-border)" : "none", fontSize: 13, color: "var(--ds-text)" }}>
              {d.title || NOME_DOC[d.doc_type] || d.doc_type}{d.sprint_number ? ` · Sprint ${d.sprint_number}` : ""}
              <span style={{ color: "var(--ds-muted)" }}> · {dm(d.created_at)}</span>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
