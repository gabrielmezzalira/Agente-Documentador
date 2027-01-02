"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import Link from "next/link";
import {
  createProject, createProjectComDocumentos, enviarDocumentoRascunho, getCandidatosNovoProjeto,
  type CandidatoGerente, type OperacionalDisponivel, type OperacionalNovoProjeto, type Subarea, type TipoDocumentoContrato,
} from "../../../lib/api";
import { OBRIGATORIOS_NA_CRIACAO, ROTULO_CONTRATO, TIPOS_CONTRATO } from "../../../lib/contrato";
import { ds } from "../../../lib/ds";
import { useAuth } from "../../../components/AuthGuard";
import BuscaPessoa, { normalizar } from "../../../components/BuscaPessoa";
import CampoArquivo from "../../../components/CampoArquivo";
import ExportarDeProduto, { type OrigemProduto } from "./ExportarDeProduto";
import { Button, Card, Chip, ErrorNotice, Field, Input, Textarea } from "../../../components/ds";

const LABEL: Record<Subarea, string> = { dados: "Tech", dev: "Produto", pta: "PTA" };

const chave = (p: { nome: string; email?: string | null }) => (p.email ?? "").trim().toLowerCase() || normalizar(p.nome);

export default function NewProject() {
  const router = useRouter();
  const auth = useAuth();
  const { subarea } = useParams<{ subarea: Subarea }>();
  const [name, setName] = useState("");
  const [client, setClient] = useState("");
  const [description, setDescription] = useState("");
  const [gerentes, setGerentes] = useState<CandidatoGerente[]>([]);
  const [disponiveis, setDisponiveis] = useState<OperacionalDisponivel[]>([]);
  const [gerente, setGerente] = useState<CandidatoGerente | null>(null);
  const [squad, setSquad] = useState<OperacionalNovoProjeto[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [tentou, setTentou] = useState(false);
  const [arquivos, setArquivos] = useState<Partial<Record<TipoDocumentoContrato, File>>>({});
  const [errosArquivo, setErrosArquivo] = useState<Partial<Record<TipoDocumentoContrato, string>>>({});
  const [origem, setOrigem] = useState<OrigemProduto | null>(null);
  const [semDocumento, setSemDocumento] = useState<Partial<Record<TipoDocumentoContrato, boolean>>>({});
  const [pasta, setPasta] = useState("");
  const [etapa, setEtapa] = useState("");
  // Arquivo que já subiu: se a criação falhar, tentar de novo não reenvia.
  const enviados = useRef<Partial<Record<TipoDocumentoContrato, { arquivo: File; id: string }>>>({});
  const obrigatorios = OBRIGATORIOS_NA_CRIACAO[subarea] ?? [];
  const pedeDocumentos = obrigatorios.length > 0;
  const pedePasta = subarea === "dev";
  const podeExportar = subarea === "dados";
  const subareaLabel = LABEL[subarea] ?? "Tech";

  useEffect(() => {
    getCandidatosNovoProjeto()
      .then((c) => { setGerentes(c.gerentes); setDisponiveis(c.operacionais); })
      .catch((e: Error) => setError(e.message));
  }, []);

  // Quem cria já vem sugerido como gerente (dá para trocar).
  useEffect(() => {
    if (gerente || !auth) return;
    const eu = gerentes.find((g) => (g.email ?? "").toLowerCase() === auth.email.toLowerCase());
    if (eu) setGerente(eu);
  }, [auth, gerentes, gerente]);

  const opcoesGerente = useMemo(
    () => gerentes.map((g) => ({ ...g, chave: g.pessoa_id, detalhe: g.email })),
    [gerentes],
  );
  const noSquad = new Set(squad.map(chave));
  const opcoesSquad = useMemo(
    () => disponiveis
      .filter((p) => !noSquad.has(chave(p)))
      .map((p) => ({ ...p, chave: chave(p), detalhe: [p.email, p.papel].filter(Boolean).join(" · ") || null })),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [disponiveis, squad],
  );

  const faltaGerente = !gerente;
  const faltaSquad = squad.length === 0;
  const faltaDocumento = (t: TipoDocumentoContrato) => obrigatorios.includes(t) && !semDocumento[t] && !arquivos[t] && !(t === "prd" && origem?.prd);
  const faltaPasta = pedePasta && !/^https:\/\/drive\.google\.com\//.test(pasta.trim());

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setTentou(true);
    setError("");
    if (faltaGerente || faltaSquad || faltaPasta || TIPOS_CONTRATO.some(faltaDocumento)) return;
    setLoading(true);
    try {
      const dados = { name, client, subarea, description, gerente_pessoa_id: gerente!.pessoa_id, operacionais: squad };
      const ids: Partial<Record<TipoDocumentoContrato, string>> = {};
      if (pedeDocumentos) {
        // Um por vez: os dois juntos podem passar do limite do proxy.
        for (const t of TIPOS_CONTRATO) {
          const arquivo = arquivos[t];
          if (t === "prd" && origem?.prd) { ids.prd = origem.prd.id; continue; }
          if (!arquivo || semDocumento[t]) continue;
          if (enviados.current[t]?.arquivo !== arquivo) {
            setEtapa(`Enviando ${t === "prd" ? "PRD" : "contrato"}…`);
            enviados.current[t] = { arquivo, id: (await enviarDocumentoRascunho(t, arquivo)).id };
          }
          ids[t] = enviados.current[t]!.id;
        }
      }
      setEtapa("Criando…");
      const project = pedeDocumentos
        ? await createProjectComDocumentos({ ...dados, contrato_id: ids.contrato, prd_id: ids.prd, drive_link: pedePasta ? pasta.trim() : undefined, origem_produto_id: origem?.projeto.id,
            sem_contrato: !!semDocumento.contrato, sem_prd: !!semDocumento.prd && !ids.prd })
        : await createProject(dados);
      router.push(`/${subarea}/projects/${project.id}`);
    } catch (err) {
      // 409: o rascunho venceu ou já foi usado; a próxima tentativa envia os arquivos de novo.
      if ((err as { status?: number }).status === 409) { enviados.current = {}; setOrigem((o) => o && { ...o, prd: null }); }
      setError(err instanceof Error ? err.message : "Erro ao criar projeto");
    } finally {
      setLoading(false);
    }
  }

  const pilula = { display: "inline-flex", alignItems: "center", gap: 6, padding: "5px 6px 5px 12px", borderRadius: 999, background: "var(--ds-green-soft)", color: "var(--ds-text)", fontSize: 13, fontWeight: 600 } as const;
  const remover = { border: 0, background: "transparent", color: "var(--ds-muted)", cursor: "pointer", fontSize: 15, lineHeight: 1, padding: "0 4px" } as const;

  return (
    <div style={{ maxWidth: 640, display: "flex", flexDirection: "column", gap: 24 }}>
      <Link href={`/${subarea}`} style={{ fontSize: 13, color: ds.muted }}>← Projetos</Link>

      <div style={{ display: "flex", flexDirection: "column", gap: 12, alignItems: "flex-start" }}>
        <Chip tone="green" dot>Subárea de {subareaLabel}</Chip>
        <h1 style={{ fontSize: 38, lineHeight: 1.05, fontWeight: 700, letterSpacing: "-0.03em", color: ds.white }}>Novo projeto de {subareaLabel}</h1>
        <p style={{ fontSize: 14.5, lineHeight: 1.6, color: ds.muted }}>
          {`O projeto será cadastrado automaticamente em ${subareaLabel}. Você poderá alterar essa classificação nas configurações do projeto.`}
        </p>
      </div>

      <Card style={{ padding: "26px 28px" }}>
        <form onSubmit={handleSubmit} style={{ display: "flex", flexDirection: "column", gap: 22 }}>
          <Field label="Nome do projeto" htmlFor="np-name" required>
            <Input id="np-name" value={name} onChange={(e) => setName(e.target.value)} placeholder="Ex: Pipeline de Vendas" required />
          </Field>
          <Field label="Cliente" htmlFor="np-client" required>
            <Input id="np-client" value={client} onChange={(e) => setClient(e.target.value)} placeholder="Ex: Empresa XYZ" required />
          </Field>

          <Field label="Gerente do projeto" htmlFor="np-gerente" required>
            {gerente ? (
              <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                <span style={pilula}>
                  {gerente.nome}{gerente.email && <span style={{ fontWeight: 400, color: "var(--ds-muted)" }}>{gerente.email}</span>}
                  <button type="button" aria-label={`Trocar o gerente ${gerente.nome}`} style={remover} onClick={() => setGerente(null)}>×</button>
                </span>
              </div>
            ) : (
              <BuscaPessoa id="np-gerente" rotulo="Gerente do projeto" opcoes={opcoesGerente}
                placeholder="Digite o nome do gerente" vazio="Ninguém com esse nome entre os gerentes, líderes e owners."
                onEscolher={(g) => setGerente(g)} />
            )}
            {tentou && faltaGerente && <p role="alert" style={{ margin: "6px 0 0", fontSize: 12, color: "var(--ds-red)" }}>Escolha o gerente do projeto.</p>}
          </Field>

          <Field label="Operacionais do squad" htmlFor="np-squad" required>
            {squad.length > 0 && (
              <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginBottom: 8 }}>
                {squad.map((p) => (
                  <span key={chave(p)} style={pilula}>
                    {p.nome}
                    {!p.email && <span style={{ fontWeight: 400, color: "var(--ds-amber)" }} title="Sem e-mail: complete depois em Configurações">sem e-mail</span>}
                    <button type="button" aria-label={`Tirar ${p.nome} do squad`} style={remover}
                      onClick={() => setSquad((s) => s.filter((x) => chave(x) !== chave(p)))}>×</button>
                  </span>
                ))}
              </div>
            )}
            <BuscaPessoa id="np-squad" rotulo="Operacionais do squad" opcoes={opcoesSquad}
              placeholder="Digite o nome de quem vai trabalhar no projeto"
              onEscolher={(p) => setSquad((s) => [...s, { nome: p.nome, email: p.email, papel: p.papel, github_login: p.github_login, github_email: p.github_email }])}
              onNova={(nome) => setSquad((s) => [...s, { nome }])} />
            <p style={{ margin: "6px 0 0", fontSize: 12, color: "var(--ds-muted)" }}>
              Quem você escolhe entra na equipe do projeto e já aparece para receber tasks. Dá para mudar depois em Configurações.
            </p>
            {tentou && faltaSquad && <p role="alert" style={{ margin: "6px 0 0", fontSize: 12, color: "var(--ds-red)" }}>Escolha pelo menos uma pessoa do squad.</p>}
          </Field>

          {pedeDocumentos && (
            <fieldset style={{ border: 0, padding: 0, margin: 0, display: "flex", flexDirection: "column", gap: 16 }}>
              <legend style={{ padding: 0, marginBottom: 6, fontSize: 15, fontWeight: 700, color: ds.white }}>Contrato e PRD</legend>
              <p style={{ margin: 0, fontSize: 12.5, lineHeight: 1.5, color: ds.muted }}>
                Ficam guardados no projeto e servem para importar as funcionalidades. Operacionais não têm acesso.
              </p>
              {podeExportar && (
                <ExportarDeProduto valor={origem} disabled={loading}
                  onMudar={(o) => { setOrigem(o); if (o && !client.trim()) setClient(o.projeto.cliente); }} />
              )}
              {TIPOS_CONTRATO.filter((t) => !(t === "prd" && origem?.prd)).map((t) => (
                <Field key={t} label={obrigatorios.includes(t) ? ROTULO_CONTRATO[t] : `${ROTULO_CONTRATO[t]} (opcional)`} htmlFor={`np-${t}`} required={obrigatorios.includes(t) && !semDocumento[t]}
                  error={errosArquivo[t] || (tentou && faltaDocumento(t) ? `Anexe o ${t === "prd" ? "PRD" : "contrato"} do projeto.` : null)}>
                  {!semDocumento[t] && <CampoArquivo id={`np-${t}`} rotulo={ROTULO_CONTRATO[t]} compacto disabled={loading} arquivo={arquivos[t] ?? null}
                    onArquivo={(f) => setArquivos((a) => ({ ...a, [t]: f }))}
                    onErro={(m) => setErrosArquivo((e) => ({ ...e, [t]: m }))} />}
                  {obrigatorios.includes(t) && (
                    <label style={{ display: "flex", alignItems: "center", gap: 8, minHeight: 32, fontSize: 13, color: ds.text2, cursor: "pointer" }}>
                      <input type="checkbox" checked={!!semDocumento[t]} disabled={loading}
                        onChange={(e) => { const sem = e.target.checked; setSemDocumento((s) => ({ ...s, [t]: sem })); setErrosArquivo((x) => ({ ...x, [t]: undefined })); }} />
                      Este projeto não tem {t === "prd" ? "PRD" : "contrato"}
                    </label>
                  )}
                </Field>
              ))}
            </fieldset>
          )}

          {pedePasta && (
            <Field label="Pasta do projeto no Google Drive" htmlFor="np-pasta" required
              error={tentou && faltaPasta ? "Cole o link da pasta do projeto no Google Drive." : null}>
              <Input id="np-pasta" type="url" value={pasta} onChange={(e) => setPasta(e.target.value)} placeholder="https://drive.google.com/drive/folders/…" />
              <p style={{ margin: "6px 0 0", fontSize: 12, color: "var(--ds-muted)" }}>
                Guarde nela as transcrições e os entregáveis. O agente do CS lê os documentos da pasta e das subpastas; vídeo, áudio e imagem ele só cita pelo nome.
              </p>
            </Field>
          )}

          <Field label="Descrição (opcional)" htmlFor="np-desc">
            <Textarea id="np-desc" rows={4} value={description} onChange={(e) => setDescription(e.target.value)} placeholder="Breve descrição do escopo…" />
          </Field>

          {error && <ErrorNotice>{error}</ErrorNotice>}

          <div>
            <Button type="submit" variant="primary" disabled={loading}>{loading ? etapa || "Criando…" : "Criar projeto"}</Button>
          </div>
        </form>
      </Card>
    </div>
  );
}
