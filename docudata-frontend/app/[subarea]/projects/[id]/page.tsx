"use client";
import { AvatarEditavel } from "../../../components/Avatar";

import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import dynamic from "next/dynamic";
import { useParams, useRouter } from "next/navigation";
import Link from "next/link";
import ReactMarkdown from "react-markdown";
import {
  getProject,
  listGerentesProjeto,
  listCandidatosGerente,
  vincularGerente,
  desvincularGerente,
  type GerenteProjeto,
  type CandidatoGerente,
  updateProjectSubarea,
  listIngestions,
  listDocs,
  definirSemPrd,
  listDocumentosContrato,
  listSprints,
  createSprint,
  iniciarSprint,
  deleteSprint,
  generateDoc,
  ingestFile,
  exportToGdocs,
  submitAtaUpload,
  deleteProject,
  deleteDoc,
  deleteIngestion,
  moveIngestion,
  moveDoc,
  updateDocContent,
  updateDocTitle,
  toggleDelivered,
  getGitHubCapabilities,
  startGitHubConnection,
  listAvailableGitHubRepositories,
  connectProjectRepositories,
  listProjectRepositories,
  disconnectProjectRepository,
  renumberSprint,
  removeProjectRepository,
  listFuncionalidades,
  gerarResumoSemanal,
  listOperacionais,
  listOperacionaisDisponiveis,
  removerOperacionalDoProjeto,
  createOperacional,
  type OperacionalDisponivel,
  updateOperacional,
  deleteOperacional,
  type DocumentoContrato,
  type Project,
  type Subarea,
  type Ingestion,
  type GeneratedDoc,
  type SprintWithStatus,
  type SprintDocType,
  type FuncionalidadeResponse,
  type OperacionalResponse,
  type GitHubRepositoryCandidate,
  type ProjectRepository,
  updateProjectModos,
  previewMigrarModo,
  aplicarMigrarModo,
  agendarModo,
  cancelarAgendamentoModo,
  getAgendamentoModo,
  type AgendamentoModo,
  type MigracaoPreview,
  getModosHistorico,
  updateWipConfig,
  type ConfiguracaoHistoricoEntry,
} from "../../../lib/api";
import Tabs from "../../../components/Tabs";
import PendenciasPlanejamento from "../../../components/PendenciasPlanejamento";
import ContratoPrd, { AvisoContratoPendente } from "../../../components/ContratoPrd";
import GuiaProjeto, { useGuiaProjeto } from "../../../components/GuiaProjeto";
import { documentosPendentes } from "../../../lib/contrato";
import BuscaPessoa from "../../../components/BuscaPessoa";
import { ABAS_PRODUTO, ABAS_PRODUTO_OPERACIONAL, ehAbaProduto, perfilDoProjeto, temRepositorios, SLOT_PESSOAS, SLOT_SPRINT } from "../../../components/produto/perfil";
import Icon from "../../../components/shell/Icon";
import { Button as DsButton, Chip, buttonClass, buttonStyle, EmptyState, ErrorNotice, Field as DsField, Select as DsSelect, TabSectionHead, Textarea as DsTextarea } from "../../../components/ds";
import { cardStyle as dsCardStyle } from "../../../lib/ds";
import { PapelNoProjeto, useAuth, useSomenteLeitura } from "../../../components/AuthGuard";
import { ehObservador, podeGerir } from "../../../lib/cargos";
import SprintCard from "../../../components/SprintCard";
import DocTypeCard from "../../../components/DocTypeCard";
import { DocTypeGeneratePanel } from "../../../components/DocTypeCard";
import DocRow from "../../../components/docs/DocRow";
import { PanelCard } from "../../../components/painel/PanelCard";
import TutorialBanner from "../../../components/TutorialBanner";
import { PROJECT_HELP_SLOT_ID } from "../../../components/TutorialBanner";
import { DOC_TYPES, docTypeLabel, type DocTypeKey } from "../../../lib/doc_types";

// A aba Sprints é a que abre por padrão, então Tabs/SprintCard/DocTypeCard
// continuam no bundle inicial. O resto — abas que exigem um clique e modais
// que exigem uma ação — vira chunk sob demanda: antes, o gráfico da aba
// Métricas (recharts) e os seis modais pesavam no First Load de quem só
// queria olhar a lista de sprints.
const placeholderCarregando = (
  <div style={{ padding: "24px 2px", fontSize: 13, color: "var(--ds-muted)" }}>Carregando…</div>
);
const abaCarregando = () => placeholderCarregando;
// Modal não mostra placeholder: aparece direto quando o chunk chega, em vez
// de piscar uma caixa vazia sobre a tela.
const semPlaceholder = () => null;

// Visão de Projeto de Produto (spec 2026-12-19): carregada só em projetos de Produto.
const ProdutoProjeto = dynamic(() => import("../../../components/produto/ProdutoProjeto"), { ssr: false });

const TechnologiesTab = dynamic(() => import("../../../components/TechnologiesTab"), {
  loading: abaCarregando,
});
const PainelTab = dynamic(() => import("../../../components/PainelTab"), {
  loading: abaCarregando,
});
const EscopoTab = dynamic(() => import("../../../components/EscopoTab"), {
  loading: abaCarregando,
});
const TasksKanbanTab = dynamic(() => import("../../../components/TasksKanbanTab"), {
  loading: abaCarregando,
});
const OnboardingTab = dynamic(() => import("../../../components/OnboardingTab"), {
  loading: abaCarregando,
});
const RitosProjeto = dynamic(() => import("../../../components/ritos/RitosProjeto"));
const RelatorioModal = dynamic(() => import("../../../components/ritos/RelatorioModal"));
const AvisoRitos = dynamic(() => import("../../../components/ritos/AvisoRitos"));
const Agenda = dynamic(() => import("../../../components/agenda/Agenda"), {
  loading: abaCarregando,
});
const MetricasTab = dynamic(() => import("../../../components/MetricasTab"), {
  loading: abaCarregando,
});
const SprintDocModal = dynamic(() => import("../../../components/SprintDocModal"), {
  loading: semPlaceholder,
});
const PlanningModal = dynamic(() => import("../../../components/PlanningModal"), {
  loading: semPlaceholder,
});
const FuncionalidadesStatusModal = dynamic(
  () => import("../../../components/FuncionalidadesStatusModal"),
  { loading: semPlaceholder },
);
const ManualDocModal = dynamic(() => import("../../../components/ManualDocModal"), {
  loading: semPlaceholder,
});
const UploadLivreModal = dynamic(() => import("../../../components/UploadLivreModal"), {
  loading: semPlaceholder,
});
const RetroModal = dynamic(() => import("../../../components/RetroModal"), {
  loading: semPlaceholder,
});
const AvaliacaoSemanalModal = dynamic(
  () => import("../../../components/AvaliacaoSemanalModal"),
  { loading: semPlaceholder },
);
const GitHubRepositoryPicker = dynamic(
  () => import("../../../components/GitHubRepositoryPicker"),
  { loading: semPlaceholder },
);

type TabId = "sprints" | "onboarding" | "escopo" | "painel" | "tasks" | "agenda" | "metricas" | "tecnologias" | "documentos" | "config"
  | "p_visao" | "p_sprints" | "p_tasks" | "p_agenda" | "p_tecnologias" | "p_documentos" | "p_links";
const OPERACIONAL_TABS = new Set<string>(["sprints", "onboarding", "tasks", "agenda", "tecnologias", "documentos"]);
/** Operações: as abas de quem está na equipe, sem Agenda, mais painel, Escopo (o negócio do projeto) e Métricas. */
const OPERACOES_TABS = new Set<string>([...OPERACIONAL_TABS].filter((a) => a !== "agenda").concat("painel", "escopo", "metricas"));
const ABAS_PRODUTO_OPERACOES = new Set<string>([...ABAS_PRODUTO_OPERACIONAL].filter((a) => a !== "p_agenda").concat("p_visao", "escopo", "metricas"));

function abaVisivel(id: string, cargo: string, produto = false): boolean {
  if (cargo === "operacional") return (produto ? ABAS_PRODUTO_OPERACIONAL : OPERACIONAL_TABS).has(id);
  if (cargo === "operacoes") return (produto ? ABAS_PRODUTO_OPERACOES : OPERACOES_TABS).has(id);
  return true;
}


function GerentesSection({ projectId }: { projectId: string }) {
  const somenteLeitura = useSomenteLeitura();
  const [gerentes, setGerentes] = useState<GerenteProjeto[]>([]);
  const [candidatos, setCandidatos] = useState<CandidatoGerente[]>([]);
  const [podeGerir, setPodeGerir] = useState(false);
  const [escolhido, setEscolhido] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [carregado, setCarregado] = useState(false);
  const [erroCarga, setErroCarga] = useState("");

  useEffect(() => {
    let ativo = true;
    listGerentesProjeto(projectId)
      .then((g) => { if (ativo) { setGerentes(g); setCarregado(true); setErroCarga(""); } })
      .catch((e) => {
        if (!ativo) return;
        const msg = e instanceof Error ? e.message : "";
        if (msg === "Você não tem acesso a este projeto") return;
        setErroCarga(msg && msg !== "Failed to fetch" ? msg : "Não foi possível carregar os gerentes.");
      });
    if (!somenteLeitura) {
      listCandidatosGerente(projectId)
        .then((c) => { if (ativo) { setCandidatos(c); setPodeGerir(true); } })
        .catch(() => { if (ativo) setPodeGerir(false); });
    }
    return () => { ativo = false; };
  }, [projectId, somenteLeitura]);

  const vinculados = new Set(gerentes.map((g) => g.pessoa_id));
  const disponiveis = candidatos.filter((c) => !vinculados.has(c.pessoa_id));
  const podeRemover = gerentes.length > 1;

  async function handleVincular(pessoaId: string = escolhido) {
    if (!pessoaId) return;
    setBusy(true);
    setErr("");
    try {
      setGerentes(await vincularGerente(projectId, pessoaId));
      setEscolhido("");
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Erro ao vincular gerente.");
    } finally {
      setBusy(false);
    }
  }

  async function handleRemover(g: GerenteProjeto) {
    if (!confirm(`Remover "${g.nome}" como gerente deste projeto?`)) return;
    setErr("");
    try {
      await desvincularGerente(projectId, g.pessoa_id);
      setGerentes((atual) => atual.filter((x) => x.pessoa_id !== g.pessoa_id));
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Erro ao remover gerente.");
    }
  }

  return (
    <section style={{ background: "var(--ds-modal-bg)", border: "1px solid var(--ds-inner-border)", borderRadius: 14, padding: "20px 24px", marginBottom: 16 }}>
      <h2 style={{ fontSize: 14, fontWeight: 700, color: "var(--ds-text)", margin: "0 0 14px" }}>Gerentes do projeto</h2>

      {erroCarga && <p style={{ fontSize: 13, color: "var(--ds-muted)", margin: 0 }}>{erroCarga}</p>}
      {carregado && gerentes.length === 0 && <p style={{ fontSize: 13, color: "var(--ds-muted)", margin: 0 }}>Nenhum gerente vinculado.</p>}

      {gerentes.map((g) => (
        <div key={g.pessoa_id} style={{ display: "flex", alignItems: "center", gap: 10, padding: "8px 0", borderBottom: "1px solid rgb(var(--ds-fg-rgb) / 0.08)" }}>
          <AvatarEditavel nome={g.nome} onErro={(m) => alert(m)} />
          <span style={{ flex: 1, fontSize: 13, fontWeight: 600, color: "var(--ds-text)" }}>
            {g.nome}
            {g.email && <span style={{ fontWeight: 400, color: "var(--ds-muted)", marginLeft: 8 }}>{g.email}</span>}
          </span>
          {podeGerir && podeRemover && (
            <DsButton variant="ghost" size="sm" onClick={() => handleRemover(g)}>
              Remover
            </DsButton>
          )}
        </div>
      ))}

      {podeGerir && (
        <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap", marginTop: 12 }}>
          <div style={{ flex: "1 1 320px", minWidth: 260 }}>
            <BuscaPessoa
              rotulo="Gerente a vincular"
              desabilitado={busy}
              placeholder={disponiveis.length ? "Digite o nome do gerente para vincular" : "Nenhum candidato disponível"}
              vazio="Ninguém com esse nome entre os gerentes, líderes e owners."
              opcoes={disponiveis.map((c) => ({ ...c, chave: c.pessoa_id, detalhe: c.email }))}
              onEscolher={(c) => void handleVincular(c.pessoa_id)}
            />
          </div>
          {busy && <span style={{ fontSize: 12, color: "var(--ds-muted)" }}>Vinculando…</span>}
        </div>
      )}

      {err && <p role="alert" style={{ fontSize: 12, color: "var(--ds-red)", margin: "10px 0 0" }}>{err}</p>}
    </section>
  );
}

/** Funções que o gerente marca no squad; viram medalha no Meu perfil. */
const FUNCOES_DO_SQUAD = [
  { campo: "tech_lead", label: "Tech lead" },
  { campo: "builder_experiente", label: "Builder experiente" },
] as const;

function OperacionaisSection({
  projectId,
  operacionais,
  onUpdated,
}: {
  projectId: string;
  operacionais: OperacionalResponse[];
  onUpdated: (ops: OperacionalResponse[]) => void;
}) {
  const somenteLeitura = useSomenteLeitura();
  const [adding, setAdding] = useState(false);
  const [nome, setNome] = useState("");
  const [email, setEmail] = useState("");
  const [papel, setPapel] = useState("");
  const [githubLogin, setGithubLogin] = useState("");
  const [githubEmail, setGithubEmail] = useState("");
  const [saving, setSaving] = useState(false);
  const [err, setErr] = useState("");
  const [disponiveis, setDisponiveis] = useState<OperacionalDisponivel[]>([]);

  // Pessoas já cadastradas em outros projetos. Redigitar cria a mesma pessoa com
  // e-mail divergente e a parte em duas no ranking, que casa identidade por e-mail.
  useEffect(() => {
    if (!adding) return;
    listOperacionaisDisponiveis(projectId).then(setDisponiveis).catch(() => setDisponiveis([]));
  }, [adding, projectId]);

  function preencherCom(pessoa: OperacionalDisponivel) {
    setNome(pessoa.nome);
    setEmail(pessoa.email ?? "");
    setPapel(pessoa.papel ?? "");
    setGithubLogin(pessoa.github_login ?? "");
    setGithubEmail(pessoa.github_email ?? "");
  }

  function limparForm() {
    setNome(""); setEmail(""); setPapel(""); setGithubLogin(""); setGithubEmail("");
  }

  const inputSm: React.CSSProperties = {
    padding: "6px 10px",
    border: "1px solid var(--ds-inner-border)",
    borderRadius: 7,
    fontSize: 13,
    color: "var(--ds-text)",
    background: "var(--ds-modal-bg)",
  };

  async function handleAdd(e: React.FormEvent) {
    e.preventDefault();
    if (!nome.trim()) return;
    setSaving(true);
    setErr("");
    try {
      const novo = await createOperacional({
        project_id: projectId,
        nome: nome.trim(),
        email: email.trim() || undefined,
        papel: papel.trim() || undefined,
        github_login: githubLogin.trim() || undefined,
        github_email: githubEmail.trim() || undefined,
      });
      onUpdated([...operacionais, novo]);
      limparForm();
      setAdding(false);
    } catch {
      setErr("Erro ao adicionar.");
    } finally {
      setSaving(false);
    }
  }

  async function handleToggleAtivo(op: OperacionalResponse) {
    try {
      const updated = await updateOperacional(op.id, { ativo: !op.ativo });
      onUpdated(operacionais.map((o) => (o.id === updated.id ? updated : o)));
    } catch {
      alert("Erro ao atualizar operacional.");
    }
  }

  async function handleFuncao(op: OperacionalResponse, funcao: "tech_lead" | "builder_experiente") {
    try {
      const updated = await updateOperacional(op.id, { [funcao]: !op[funcao] });
      onUpdated(operacionais.map((o) => (o.id === updated.id ? updated : o)));
    } catch (e) {
      alert(e instanceof Error ? e.message : "Não foi possível marcar a função.");
    }
  }

  async function handleRenomear(op: OperacionalResponse) {
    const novo = prompt(`Novo nome para "${op.nome}":`, op.nome)?.trim();
    if (!novo || novo === op.nome) return;
    try {
      const updated = await updateOperacional(op.id, { nome: novo });
      onUpdated(operacionais.map((o) => (o.id === updated.id ? updated : o)));
    } catch {
      alert("Não foi possível trocar o nome (talvez já exista alguém com esse nome no projeto).");
    }
  }

  async function handleRemover(op: OperacionalResponse) {
    if (!confirm(
      `Remover "${op.nome}" deste projeto?\n\n` +
      `O histórico de pontuação dele é preservado e continua contando no acompanhamento. ` +
      `As tasks ainda não concluídas ficam sem responsável para você redistribuir.\n\n` +
      `Use isso quando a pessoa sai do projeto no meio da execução.`
    )) return;
    try {
      const atualizado = await removerOperacionalDoProjeto(op.id);
      onUpdated(operacionais.map((o) => (o.id === atualizado.id ? atualizado : o)));
    } catch (e) {
      alert(e instanceof Error ? e.message : "Erro ao remover do projeto.");
    }
  }

  async function handleDelete(op: OperacionalResponse) {
    if (!confirm(`Excluir "${op.nome}" permanentemente? Toda a pontuação e o histórico de ranking dele serão APAGADOS e não há como recuperar.\n\nSe a pessoa só saiu do projeto, use "Remover do projeto" para preservar os pontos.`)) return;
    try {
      await deleteOperacional(op.id);
      onUpdated(operacionais.filter((o) => o.id !== op.id));
    } catch (e) {
      alert(e instanceof Error ? e.message : "Erro ao excluir");
    }
  }

  return (
    <section style={{ background: "var(--ds-modal-bg)", border: "1px solid var(--ds-inner-border)", borderRadius: 14, padding: "20px 24px", marginBottom: 16 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 14 }}>
        <h2 style={{ fontSize: 14, fontWeight: 700, color: "var(--ds-text)", margin: 0 }}>Operacionais</h2>
        {!adding && !somenteLeitura && (
          <button
            onClick={() => setAdding(true)}
            style={{ background: "none", border: "none", fontSize: 12, color: "var(--ds-muted)", cursor: "pointer", textDecoration: "underline", padding: 0 }}
          >
            + Adicionar
          </button>
        )}
      </div>

      {operacionais.length === 0 && !adding && (
        <p style={{ fontSize: 13, color: "var(--ds-muted)", margin: 0 }}>Nenhum operacional cadastrado.</p>
      )}

      {operacionais.map((op) => (
        <div key={op.id} style={{
          display: "flex", alignItems: "center", gap: 10,
          padding: "8px 0", borderBottom: "1px solid rgb(var(--ds-fg-rgb) / 0.08)", flexWrap: "wrap",
          opacity: op.ativo ? 1 : 0.5,
        }}>
          <AvatarEditavel nome={op.nome} onErro={(m) => alert(m)} />
          <span style={{ flex: 1, fontSize: 13, fontWeight: 600, color: "var(--ds-text)" }}>
            {op.nome}
            {op.papel && <span style={{ fontWeight: 400, color: "var(--ds-muted)", marginLeft: 8 }}>{op.papel}</span>}
            {op.email
              ? <span style={{ fontWeight: 400, color: "var(--ds-muted)", marginLeft: 8 }}>{op.email}</span>
              : <span style={{ fontWeight: 400, color: "var(--ds-amber)", marginLeft: 8 }} title="Sem e-mail, esta pessoa não é reconhecida entre projetos">sem e-mail</span>}
          </span>
          {somenteLeitura ? FUNCOES_DO_SQUAD.filter((f) => op[f.campo]).map((f) => <Chip key={f.campo} tone="green">{f.label}</Chip>) : (<>
          {FUNCOES_DO_SQUAD.map((f) => (
            <button
              key={f.campo}
              type="button"
              aria-pressed={!!op[f.campo]}
              onClick={() => handleFuncao(op, f.campo)}
              title={op[f.campo] ? `Desmarcar ${f.label} de ${op.nome}` : `Marcar ${op.nome} como ${f.label}. Aparece como medalha no perfil da pessoa.`}
              style={{
                border: `1px solid ${op[f.campo] ? "var(--ds-green-line)" : "var(--ds-inner-border)"}`, borderRadius: 999, padding: "2px 9px",
                background: op[f.campo] ? "var(--ds-green-soft)" : "none", color: op[f.campo] ? "var(--ds-green)" : "var(--ds-muted)",
                fontSize: 11, fontWeight: 600, cursor: "pointer", whiteSpace: "nowrap",
              }}
            >
              {f.label}
            </button>
          ))}
          <button
            onClick={() => handleRenomear(op)}
            title="Corrigir o nome desta pessoa. A foto é ligada ao nome: depois de renomear, coloque a foto de novo."
            style={{ background: "none", border: "none", fontSize: 11, color: "var(--ds-muted)", cursor: "pointer", textDecoration: "underline", padding: 0 }}
          >
            Renomear
          </button>
          <button
            onClick={() => handleToggleAtivo(op)}
            style={{ background: "none", border: "none", fontSize: 11, color: "var(--ds-muted)", cursor: "pointer", textDecoration: "underline", padding: 0 }}
          >
            {op.ativo ? "Desativar" : "Ativar"}
          </button>
          {op.ativo && (
            <button
              onClick={() => handleRemover(op)}
              title="Sai do projeto, mas mantém a pontuação dele no acompanhamento"
              style={{ background: "none", border: "none", fontSize: 11, color: "var(--ds-muted)", cursor: "pointer", textDecoration: "underline", padding: 0 }}
            >
              Remover do projeto
            </button>
          )}
          <button
            onClick={() => handleDelete(op)}
            title="Apaga a pessoa e toda a pontuação dela. Irreversível."
            style={{ background: "none", border: "none", fontSize: 11, color: "var(--ds-red)", cursor: "pointer", padding: 0 }}
          >
            ×
          </button>
          </>)}
        </div>
      ))}

      {adding && (
        <div style={{ marginTop: 12 }}>
          <div style={{ marginBottom: 12 }}>
            <p style={{ fontSize: 12, fontWeight: 700, color: "var(--ds-text-2)", margin: "0 0 6px" }}>
              Buscar no DocuData
            </p>
            <BuscaPessoa
              rotulo="Buscar pessoa no DocuData"
              placeholder="Digite o nome de quem vai entrar no projeto"
              opcoes={disponiveis.map((p) => ({
                ...p,
                chave: p.email || p.nome,
                detalhe: [p.email, p.papel, p.projetos.length ? `em ${p.projetos.join(", ")}` : ""].filter(Boolean).join(" · ") || null,
              }))}
              onEscolher={(p) => preencherCom(p)}
              onNova={(n) => { limparForm(); setNome(n); }}
              vazio="Ninguém com esse nome no DocuData. Preencha os campos abaixo para cadastrar."
            />
            <p style={{ fontSize: 11, color: "var(--ds-muted)", margin: "6px 0 0" }}>
              Escolher alguém da lista reaproveita o cadastro. Redigitar com e-mail diferente faz a
              pessoa contar como duas no acompanhamento.
            </p>
          </div>

          <form onSubmit={handleAdd} style={{ display: "flex", gap: 8, alignItems: "flex-end", flexWrap: "wrap" }}>
            <div>
              <label style={{ display: "block", fontSize: 11, fontWeight: 700, color: "var(--ds-muted)", marginBottom: 3 }}>Nome *</label>
              <input value={nome} onChange={(e) => setNome(e.target.value)} placeholder="Ex: João Silva" style={{ ...inputSm, width: 180 }} required />
            </div>
            <div>
              <label style={{ display: "block", fontSize: 11, fontWeight: 700, color: "var(--ds-muted)", marginBottom: 3 }}>E-mail</label>
              <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="joao@citi.com" style={{ ...inputSm, width: 190 }} />
            </div>
            <div>
              <label style={{ display: "block", fontSize: 11, fontWeight: 700, color: "var(--ds-muted)", marginBottom: 3 }}>Papel</label>
              <input value={papel} onChange={(e) => setPapel(e.target.value)} placeholder="Front, Back, DS…" style={{ ...inputSm, width: 140 }} />
            </div>
            <div>
              <label style={{ display: "block", fontSize: 11, fontWeight: 700, color: "var(--ds-muted)", marginBottom: 3 }}>GitHub username</label>
              <input value={githubLogin} onChange={(e) => setGithubLogin(e.target.value)} placeholder="ex: joaosilva" style={{ ...inputSm, width: 140 }} />
            </div>
            <div>
              <label style={{ display: "block", fontSize: 11, fontWeight: 700, color: "var(--ds-muted)", marginBottom: 3 }}>Email do GitHub</label>
              <input type="email" value={githubEmail} onChange={(e) => setGithubEmail(e.target.value)} placeholder="se for diferente do e-mail" style={{ ...inputSm, width: 170 }} />
            </div>
            <button type="submit" disabled={saving} style={{ background: "var(--ds-green-fill)", color: "var(--ds-on-green)", border: "none", borderRadius: 8, padding: "7px 14px", fontSize: 12, fontWeight: 700, cursor: "pointer" }}>
              {saving ? "…" : "Salvar"}
            </button>
            <button type="button" onClick={() => { setAdding(false); limparForm(); setErr(""); }} style={{ background: "none", border: "1px solid var(--ds-inner-border)", borderRadius: 8, padding: "7px 14px", fontSize: 12, cursor: "pointer", color: "var(--ds-text-2)" }}>
              Cancelar
            </button>
            {err && <span style={{ fontSize: 12, color: "var(--ds-red)" }}>{err}</span>}
          </form>

          <p style={{ fontSize: 11, color: "var(--ds-muted)", marginTop: 8 }}>
            E-mail e GitHub username não são obrigatórios, mas sem eles a pessoa não é
            reconhecida entre projetos e os commits dela não contam na nota de qualidade.
            O email do commit é o que o Git usa localmente — se for diferente do e-mail
            de login, preencha o campo "Email do GitHub" para o commit ser reconhecido.
          </p>
        </div>
      )}
    </section>
  );
}

type ModoTrabalho = "ATRIBUICAO" | "PULL";

function derivarModoAvaliacaoLabel(modoTrabalho: ModoTrabalho): string {
  return modoTrabalho === "PULL" ? "Pontos relativo ao squad" : "Pontos atribuídos";
}

function MigrarModoModal({
  projectId,
  para,
  onClose,
  onMigrado,
}: {
  projectId: string;
  para: ModoTrabalho;
  onClose: () => void;
  onMigrado: () => void;
}) {
  const [preview, setPreview] = useState<MigracaoPreview | null>(null);
  const [loadingPreview, setLoadingPreview] = useState(true);
  const [confirmando, setConfirmando] = useState(false);
  const [err, setErr] = useState("");

  useEffect(() => {
    let cancelado = false;
    setLoadingPreview(true);
    previewMigrarModo(projectId, para)
      .then((p) => { if (!cancelado) setPreview(p); })
      .catch((e) => { if (!cancelado) setErr(e instanceof Error ? e.message : "Erro ao calcular preview"); })
      .finally(() => { if (!cancelado) setLoadingPreview(false); });
    return () => { cancelado = true; };
  }, [projectId, para]);

  async function handleConfirmar() {
    setConfirmando(true);
    setErr("");
    try {
      await aplicarMigrarModo(projectId, para);
      onMigrado();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Erro ao aplicar migração");
      setConfirmando(false);
    }
  }

  return (
    <div style={{
      position: "fixed", inset: 0, background: "rgba(0,0,0,0.35)",
      display: "flex", alignItems: "center", justifyContent: "center", zIndex: 1000,
    }}>
      <div style={{
        background: "var(--ds-modal-bg)", borderRadius: 16, padding: "28px 32px",
        width: "100%", maxWidth: 460, boxShadow: "0 20px 60px rgba(0,0,0,0.18)",
      }}>
        <h3 style={{ fontSize: 17, fontWeight: 800, color: "var(--ds-text)", margin: "0 0 12px" }}>
          Migrar para {para === "PULL" ? "Puxada (pull)" : "Atribuição"}
        </h3>
        <p style={{ fontSize: 13, color: "var(--ds-muted)", margin: "0 0 16px", lineHeight: 1.5 }}>
          O modo de avaliação da Entrega também muda junto, para{" "}
          <strong>{derivarModoAvaliacaoLabel(para)}</strong>.
        </p>
        <p style={{ fontSize: 12, color: "#ffb86b", margin: "0 0 16px", lineHeight: 1.5 }}>
          A troca vale <strong>agora</strong>, inclusive para a sprint em andamento. Para só começar numa
          sprint futura, cancele e use <strong>Agendar troca de modo</strong>.
        </p>

        {loadingPreview ? (
          <p style={{ fontSize: 13, color: "var(--ds-muted)" }}>Calculando impacto...</p>
        ) : preview ? (
          <ul style={{ fontSize: 13, color: "var(--ds-text-2)", lineHeight: 1.8, margin: "0 0 20px", paddingLeft: 20 }}>
            <li>{preview.entrando_na_fila} task(s) entrando na fila de puxar</li>
            <li>{preview.mantem_responsavel} task(s) mantêm o responsável atual</li>
            <li>{preview.sem_alteracao} task(s) sem alteração</li>
          </ul>
        ) : null}

        {err && <p style={{ fontSize: 12, color: "var(--ds-red)", marginBottom: 12 }}>{err}</p>}

        <div style={{ display: "flex", gap: 10, justifyContent: "flex-end" }}>
          <button type="button" onClick={onClose} disabled={confirmando} className={buttonClass("secondary")} style={btnSecondary}>
            Cancelar
          </button>
          <button
            type="button"
            onClick={handleConfirmar}
            disabled={loadingPreview || confirmando || !preview}
            className={buttonClass("primary")} style={{ ...btnPrimary, opacity: confirmando ? 0.6 : 1 }}
          >
            {confirmando ? "Migrando..." : "Confirmar migração"}
          </button>
        </div>
      </div>
    </div>
  );
}

const CAMPO_HISTORICO: Record<string, string> = {
  modo_trabalho: "modo de trabalho",
  modo_avaliacao: "modo de avaliação",
  wip_por_pessoa: "limite de WIP por pessoa",
};

function ModosTrabalhoSection({
  projectId,
  project,
  onProjectUpdated,
}: {
  projectId: string;
  project: Project;
  onProjectUpdated: (updated: Project) => void;
}) {
  const somenteLeitura = useSomenteLeitura();
  const [pisoDestino, setPisoDestino] = useState<string | null>(null);
  const [savingModos, setSavingModos] = useState(false);
  const [modosMsg, setModosMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [migrandoPara, setMigrandoPara] = useState<ModoTrabalho | null>(null);

  const [wipPorPessoaInput, setWipPorPessoaInput] = useState(String(project.wip_config?.por_pessoa ?? ""));
  const [savingWip, setSavingWip] = useState(false);
  const [wipMsg, setWipMsg] = useState<{ ok: boolean; text: string } | null>(null);

  const [agendamento, setAgendamento] = useState<AgendamentoModo | null>(null);
  const [agendarSprint, setAgendarSprint] = useState("");
  const [agendando, setAgendando] = useState(false);
  const [agendaMsg, setAgendaMsg] = useState<{ ok: boolean; text: string } | null>(null);

  const [historico, setHistorico] = useState<ConfiguracaoHistoricoEntry[]>([]);
  const [loadingHistorico, setLoadingHistorico] = useState(true);

  useEffect(() => {
    getAgendamentoModo(projectId).then(setAgendamento).catch(() => setAgendamento(null));
  }, [projectId]);

  useEffect(() => {
    getModosHistorico(projectId)
      .then(setHistorico)
      .catch(() => setHistorico([]))
      .finally(() => setLoadingHistorico(false));
  }, [projectId]);

  const modoTrabalho = project.modo_trabalho;
  const modoAvaliacao = project.modo_avaliacao;
  const piso = pisoDestino ?? String(project.pull_piso_pontos);

  const configMudou = piso !== String(project.pull_piso_pontos);

  async function handleSalvarModos() {
    setSavingModos(true);
    setModosMsg(null);
    try {
      const updated = await updateProjectModos(projectId, {
        pull_piso_pontos: Number(piso),
      });
      onProjectUpdated(updated);
      setModosMsg({ ok: true, text: "Configuração salva." });
      getModosHistorico(projectId).then(setHistorico).catch(() => {});
    } catch (err) {
      setModosMsg({ ok: false, text: err instanceof Error ? err.message : "Erro ao salvar." });
    } finally {
      setSavingModos(false);
    }
  }

  async function handleAgendar() {
    const numero = Number(agendarSprint);
    if (!Number.isInteger(numero) || numero < 1) {
      setAgendaMsg({ ok: false, text: "Informe o número da sprint." });
      return;
    }
    setAgendando(true);
    setAgendaMsg(null);
    try {
      const destino: ModoTrabalho = project.modo_trabalho === "PULL" ? "ATRIBUICAO" : "PULL";
      setAgendamento(await agendarModo(projectId, destino, numero));
      setAgendarSprint("");
      getModosHistorico(projectId).then(setHistorico).catch(() => {});
    } catch (err) {
      setAgendaMsg({ ok: false, text: err instanceof Error ? err.message : "Erro ao agendar." });
    } finally {
      setAgendando(false);
    }
  }

  async function handleCancelarAgendamento() {
    setAgendando(true);
    setAgendaMsg(null);
    try {
      setAgendamento(await cancelarAgendamentoModo(projectId));
    } catch (err) {
      setAgendaMsg({ ok: false, text: err instanceof Error ? err.message : "Erro ao cancelar." });
    } finally {
      setAgendando(false);
    }
  }

  async function handleSalvarWip() {
    setSavingWip(true);
    setWipMsg(null);
    try {
      const valor = Number(wipPorPessoaInput);
      const updated = await updateWipConfig(projectId, {
        por_pessoa: Number.isFinite(valor) && valor > 0 ? valor : undefined,
      });
      onProjectUpdated(updated);
      setWipMsg({ ok: true, text: "Limite de WIP salvo." });
    } catch (err) {
      setWipMsg({ ok: false, text: err instanceof Error ? err.message : "Erro ao salvar." });
    } finally {
      setSavingWip(false);
    }
  }

  const historicoBloco = (
      <div style={{ marginTop: 24, paddingTop: 20, borderTop: "1px solid rgb(var(--ds-fg-rgb) / 0.08)" }}>
        <h3 style={{ fontSize: 13, fontWeight: 700, color: "var(--ds-text)", margin: "0 0 10px" }}>Histórico de configuração</h3>
        {loadingHistorico ? (
          <p style={{ fontSize: 12, color: "var(--ds-muted)" }}>Carregando...</p>
        ) : historico.length === 0 ? (
          <p style={{ fontSize: 12, color: "var(--ds-muted)" }}>Nenhuma troca de modo registrada ainda.</p>
        ) : (
          <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
            {historico.map((h) => (
              <div key={h.id} style={{ fontSize: 12, color: "var(--ds-text-2)" }}>
                <strong>{new Date(h.criado_em).toLocaleString("pt-BR")}</strong> — {h.usuario_email} mudou{" "}
                {CAMPO_HISTORICO[h.campo] ?? h.campo} de{" "}
                <em>{h.valor_anterior ?? "—"}</em> para <em>{h.valor_novo}</em>
              </div>
            ))}
          </div>
        )}
      </div>
  );

  if (somenteLeitura) {
    const wip = modoTrabalho === "PULL" ? 1 : project.wip_config?.por_pessoa;
    return (
      <section style={sectionStyle}>
        <h2 style={sectionTitle}>Modos de Trabalho e de Avaliação</h2>
        <p style={{ fontSize: 13, color: "var(--ds-text-2)", margin: 0, lineHeight: 1.7 }}>
          Modo de trabalho: <strong>{modoTrabalho === "PULL" ? "Puxada (pull)" : "Atribuição"}</strong><br />
          Modo de avaliação da Entrega: <strong>{derivarModoAvaliacaoLabel(modoTrabalho)}</strong><br />
          {modoAvaliacao === "PONTOS_RELATIVO" && <>Piso mínimo (pontos): <strong>{project.pull_piso_pontos}</strong><br /></>}
          Limite de WIP por pessoa: <strong>{wip ?? "sem limite"}</strong>
          {agendamento?.para && agendamento.a_partir_da_sprint ? (
            <><br />Troca para <strong>{agendamento.para === "PULL" ? "Puxada (pull)" : "Atribuição"}</strong> agendada para o início da Sprint {agendamento.a_partir_da_sprint}.</>
          ) : null}
        </p>
        {historicoBloco}
      </section>
    );
  }

  return (
    <section style={sectionStyle}>
      <h2 style={sectionTitle}>Modos de Trabalho e de Avaliação</h2>
      <p style={{ fontSize: 13, color: "var(--ds-muted)", marginTop: 0, marginBottom: 16, lineHeight: 1.5 }}>
        Define como as tasks chegam ao operacional (atribuição direta ou fila de puxada) e
        qual fórmula calcula a dimensão Entrega da pontuação. Trocar o modo de trabalho migra
        as tasks existentes — veja o impacto antes de confirmar.
      </p>

      <div style={{ display: "flex", gap: 20, flexWrap: "wrap", marginBottom: 16 }}>
        <div>
          <label htmlFor="project-modo-trabalho" style={{ display: "block", fontSize: 11, fontWeight: 700, color: "var(--ds-muted)", marginBottom: 4 }}>
            Modo de trabalho
          </label>
          <select
            id="project-modo-trabalho"
            value={modoTrabalho}
            onChange={(e) => setMigrandoPara(e.target.value as ModoTrabalho)}
            disabled={savingModos}
            style={{ ...inputStyle, width: 180, minHeight: 38, background: "var(--ds-modal-bg)", cursor: "pointer" }}
          >
            <option value="ATRIBUICAO">Atribuição</option>
            <option value="PULL">Puxada (pull)</option>
          </select>
        </div>

        <div>
          <span style={{ display: "block", fontSize: 11, fontWeight: 700, color: "var(--ds-muted)", marginBottom: 4 }}>
            Modo de avaliação da Entrega
          </span>
          <div style={{ ...inputStyle, width: 200, minHeight: 38, display: "flex", alignItems: "center", background: "var(--ds-inner)", color: "var(--ds-text-2)" }}>
            {derivarModoAvaliacaoLabel(modoTrabalho)}
          </div>
        </div>
      </div>

      {migrandoPara && migrandoPara !== modoTrabalho && (
        <MigrarModoModal
          projectId={projectId}
          para={migrandoPara}
          onClose={() => setMigrandoPara(null)}
          onMigrado={() => {
            setMigrandoPara(null);
            const modoAvaliacaoNovo = migrandoPara === "PULL" ? "PONTOS_RELATIVO" : "PONTOS_ATRIBUIDOS";
            onProjectUpdated({ ...project, modo_trabalho: migrandoPara, modo_avaliacao: modoAvaliacaoNovo });
            getModosHistorico(projectId).then(setHistorico).catch(() => {});
          }}
        />
      )}

      <div style={{ marginBottom: 16, padding: "12px 14px", borderRadius: 10, border: "1px solid rgba(255,255,255,0.08)" }}>
        <h3 style={{ fontSize: 13, fontWeight: 700, color: "#f2f5f3", margin: "0 0 6px" }}>Agendar troca de modo</h3>
        {agendamento?.para && agendamento.a_partir_da_sprint ? (
          <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
            <span style={{ fontSize: 13, color: "#c3cbc6" }}>
              Troca para <strong>{agendamento.para === "PULL" ? "Puxada (pull)" : "Atribuição"}</strong> agendada
              para o início da <strong>Sprint {agendamento.a_partir_da_sprint}</strong>. Até lá nada muda.
            </span>
            <button
              type="button"
              onClick={handleCancelarAgendamento}
              disabled={agendando}
              className={buttonClass("secondary")} style={{ ...btnSecondary, opacity: agendando ? 0.5 : 1 }}
            >
              Cancelar agendamento
            </button>
          </div>
        ) : (
          <div style={{ display: "flex", alignItems: "flex-end", gap: 10, flexWrap: "wrap" }}>
            <p style={{ fontSize: 12, color: "#8a948e", margin: 0, maxWidth: 360, lineHeight: 1.5 }}>
              Passa para {modoTrabalho === "PULL" ? "Atribuição" : "Puxada (pull)"} só quando a sprint escolhida for
              iniciada. Sprints anteriores não são tocadas.
            </p>
            <div>
              <label htmlFor="project-agendar-sprint" style={{ display: "block", fontSize: 11, fontWeight: 700, color: "#8a948e", marginBottom: 4 }}>
                A partir da sprint
              </label>
              <input
                id="project-agendar-sprint"
                type="number"
                min={1}
                value={agendarSprint}
                onChange={(e) => { setAgendarSprint(e.target.value); setAgendaMsg(null); }}
                disabled={agendando}
                style={{ ...inputStyle, width: 90 }}
              />
            </div>
            <button
              type="button"
              onClick={handleAgendar}
              disabled={agendando || !agendarSprint}
              className={buttonClass("secondary")} style={{ ...btnSecondary, opacity: agendando || !agendarSprint ? 0.5 : 1 }}
            >
              {agendando ? "Agendando..." : "Agendar"}
            </button>
          </div>
        )}
        {agendaMsg && (
          <p style={{ fontSize: 12, color: agendaMsg.ok ? "#3ee06f" : "#ff6b6b", margin: "8px 0 0" }}>{agendaMsg.text}</p>
        )}
      </div>

      {modoAvaliacao === "PONTOS_RELATIVO" && (
        <div style={{ display: "flex", gap: 20, flexWrap: "wrap", marginBottom: 16 }}>
          <div>
            <label htmlFor="project-pull-piso" style={{ display: "block", fontSize: 11, fontWeight: 700, color: "var(--ds-muted)", marginBottom: 4 }}>
              Piso mínimo (pontos)
            </label>
            <input
              id="project-pull-piso"
              type="number"
              min={0}
              step="0.5"
              value={piso}
              onChange={(e) => { setPisoDestino(e.target.value); setModosMsg(null); }}
              disabled={savingModos}
              style={{ ...inputStyle, width: 110 }}
            />
          </div>
          <p style={{ fontSize: 11, color: "var(--ds-muted)", margin: 0, maxWidth: 360, alignSelf: "center" }}>
            Piso padrão 1. O teto da nota relativa é fixo em 1,5 × a média do time, igual em todos os projetos.
          </p>
        </div>
      )}

      <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
        <button
          type="button"
          onClick={handleSalvarModos}
          disabled={savingModos || !configMudou}
          className={buttonClass("secondary")} style={{ ...btnSecondary, opacity: savingModos || !configMudou ? 0.5 : 1, cursor: savingModos || !configMudou ? "not-allowed" : "pointer" }}
        >
          {savingModos ? "Salvando..." : "Salvar"}
        </button>
        {modosMsg && (
          <span style={{ fontSize: 12, color: modosMsg.ok ? "var(--ds-green)" : "var(--ds-red)" }}>{modosMsg.text}</span>
        )}
      </div>


      <div style={{ marginTop: 24, paddingTop: 20, borderTop: "1px solid rgb(var(--ds-fg-rgb) / 0.08)" }}>
        <h3 style={{ fontSize: 13, fontWeight: 700, color: "var(--ds-text)", margin: "0 0 6px" }}>Limite de WIP por pessoa</h3>
        {modoTrabalho === "PULL" ? (
          <p style={{ fontSize: 12, color: "var(--ds-muted)", margin: 0 }}>
            Fixo em <strong>1</strong> — o modo pull opera com uma task em andamento por pessoa. O limite de WIP da coluna inteira continua editável na aba Tasks.
          </p>
        ) : (
          <div style={{ display: "flex", alignItems: "flex-end", gap: 10 }}>
            <div>
              <label htmlFor="project-wip-por-pessoa" style={{ display: "block", fontSize: 11, fontWeight: 700, color: "var(--ds-muted)", marginBottom: 4 }}>
                Limite de WIP por pessoa
              </label>
              <input
                id="project-wip-por-pessoa"
                type="number"
                min={1}
                value={wipPorPessoaInput}
                onChange={(e) => { setWipPorPessoaInput(e.target.value); setWipMsg(null); }}
                disabled={savingWip}
                placeholder="Sem limite"
                style={{ ...inputStyle, width: 100 }}
              />
            </div>
            <button
              type="button"
              onClick={handleSalvarWip}
              disabled={savingWip}
              className={buttonClass("secondary")} style={{ ...btnSecondary, opacity: savingWip ? 0.5 : 1 }}
            >
              {savingWip ? "Salvando..." : "Salvar"}
            </button>
            {wipMsg && <span style={{ fontSize: 12, color: wipMsg.ok ? "var(--ds-green)" : "var(--ds-red)" }}>{wipMsg.text}</span>}
          </div>
        )}
      </div>

      {historicoBloco}
    </section>
  );
}

export default function ProjectDashboard() {
  const { id, subarea } = useParams<{ id: string; subarea: Subarea }>();
  const router = useRouter();

  // ---------- data ----------
  const [project, setProject] = useState<Project | null>(null);
  const [ingestions, setIngestions] = useState<Ingestion[]>([]);
  const [docs, setDocs] = useState<GeneratedDoc[]>([]);
  const [sprints, setSprints] = useState<SprintWithStatus[]>([]);
  // null = automático: aberta quando nenhuma sprint foi iniciada ainda.
  const [planejadasAbertasEscolha, setPlanejadasAbertas] = useState<boolean | null>(null);
  const [funcionalidades, setFuncionalidades] = useState<FuncionalidadeResponse[]>([]);
  const [escopoFiltro, setEscopoFiltro] = useState<string | undefined>(undefined);
  const [operacionais, setOperacionais] = useState<OperacionalResponse[]>([]);
  const [loading, setLoading] = useState(true);

  // ---------- ui ----------
  const [activeTab, setActiveTab] = useState<TabId>("sprints");
  // O filtro "sem sprint" vale só para a ida a partir do aviso; ao sair da aba, volta ao normal.
  useEffect(() => { if (activeTab !== "escopo") setEscopoFiltro(undefined); }, [activeTab]);
  const auth = useAuth();
  // Papel NESTE projeto: o gerente só age como gerente onde está vinculado.
  const cargo = project?.meu_papel ?? auth?.cargo ?? "lider";
  const somenteLeitura = ehObservador(cargo);
  // Contrato e PRD: operacional não busca (o servidor também recusa). Nulo = carregando ou não ativado.
  const [docsContrato, setDocsContrato] = useState<DocumentoContrato[] | null>(null);
  const podeVerContrato = !!project && (podeGerir(cargo) || ehObservador(cargo));
  const recarregarContrato = useCallback(async () => {
    try {
      setDocsContrato(await listDocumentosContrato(id));
    } catch (e) {
      // Falha passageira ao recarregar não some com a seção; 503 é a migração v43 pendente.
      if ((e as { status?: number }).status === 503) setDocsContrato(null);
    }
  }, [id]);
  useEffect(() => { if (podeVerContrato) void recarregarContrato(); }, [podeVerContrato, recarregarContrato]);
  // Fora de `project`: respostas de outras rotas não trazem a marca e a apagariam da tela.
  const [semPrd, setSemPrd] = useState(false);
  const marcarSemPrd = useCallback(async (sem: boolean) => {
    await definirSemPrd(id, sem);
    setSemPrd(sem);
  }, [id]);
  // Rito marcado na Agenda: o calendário logo abaixo relê o Google.
  const [versaoAgenda, setVersaoAgenda] = useState(0);
  const [descOpen, setDescOpen] = useState(false);
  const [docSubTab, setDocSubTab] = useState<"cross_sprint" | "por_sprint">("por_sprint");
  const [docTypeSel, setDocTypeSel] = useState<DocTypeKey | null>(null);

  // ---------- modal sprint-docs ----------
  const [modal, setModal] = useState<{ tipo: SprintDocType; sprintNumero: number; sprintId?: string } | null>(null);

  // ---------- modal status funcionalidades (pós-review) ----------
  const [statusModal, setStatusModal] = useState<{ sprintId: string; sprintNumero: number } | null>(null);

  // ---------- modal doc manual ----------
  const [manualModal, setManualModal] = useState<{ sprintNumero: number | null } | null>(null);

  // ---------- modal upload livre ----------
  const [uploadModal, setUploadModal] = useState<{ sprintNumero: number } | null>(null);

  // ---------- modal retrospectiva ----------
  const [retroModal, setRetroModal] = useState<{ sprintNumero: number } | null>(null);

  // ---------- carry-over prefill ----------
  const [carryOverPrefill, setCarryOverPrefill] = useState("");

  // ---------- modal planning (novo fluxo) ----------
  const [planningModal, setPlanningModal] = useState<{ sprint: SprintWithStatus } | null>(null);
  /** Tech: logo depois de confirmar a avaliação, o relatório da mesma sprint. */
  const [relatorioSprint, setRelatorioSprint] = useState<number | null>(null);
  const [avaliacaoModal, setAvaliacaoModal] = useState<{ sprintId: string; sprintNumero: number } | null>(null);

  // ---------- resumo semanal ----------
  const [resumoSemanal, setResumoSemanal] = useState<string | null>(null);
  const [gerandoResumo, setGerandoResumo] = useState(false);

  // ---------- geração ----------
  const [generatedDoc, setGeneratedDoc] = useState<GeneratedDoc | null>(null);
  const [generating, setGenerating] = useState(false);
  const [generateError, setGenerateError] = useState("");
  const [observacoes, setObservacoes] = useState("");
  const [expandedDocId, setExpandedDocId] = useState<string | null>(null);
  const [exportingDocId, setExportingDocId] = useState<string | null>(null);
  const [exportError, setExportError] = useState<Record<string, string>>({});

  // ---------- repositórios GitHub ----------
  const [githubVisible, setGithubVisible] = useState(false);
  const [githubRepositories, setGithubRepositories] = useState<ProjectRepository[]>([]);
  const [githubCandidates, setGithubCandidates] = useState<GitHubRepositoryCandidate[]>([]);
  const [githubSelected, setGithubSelected] = useState<number[]>([]);
  const [githubSelectedCandidates, setGithubSelectedCandidates] = useState<GitHubRepositoryCandidate[]>([]);
  const [githubConnectionToken, setGithubConnectionToken] = useState("");
  const [githubManageUrl, setGithubManageUrl] = useState<string | null>(null);
  const [githubRepositoryScope, setGithubRepositoryScope] = useState<"all" | "selected" | "unknown">("unknown");
  const [githubHasMore, setGithubHasMore] = useState(false);
  const [githubSearching, setGithubSearching] = useState(false);
  const [githubPickerOpen, setGithubPickerOpen] = useState(false);
  const [githubPreparing, setGithubPreparing] = useState(false);
  const [githubLoading, setGithubLoading] = useState(false);
  const [githubRepositoryActionId, setGithubRepositoryActionId] = useState<string | null>(null);
  const [githubError, setGithubError] = useState("");
  const githubSearchRequestRef = useRef(0);

  const [subareaDestino, setSubareaDestino] = useState<Subarea | null>(null);
  const [savingSubarea, setSavingSubarea] = useState(false);
  const [subareaMsg, setSubareaMsg] = useState<{ ok: boolean; text: string } | null>(null);

  const [semAcesso, setSemAcesso] = useState(false);

  // ---------- bootstrap ----------
  useEffect(() => {
    const projetoReq = getProject(id);
    Promise.all([
      projetoReq,
      listIngestions(id),
      listDocs(id),
      listSprints(id),
      listFuncionalidades(id),
      listOperacionais(id).catch(() => [] as OperacionalResponse[]),
    ])
      .then(([p, ings, d, s, fs, ops]) => {
        setProject(p);
        setSemPrd(p.sem_prd ?? false);
        setSubareaDestino(p.subarea);
        setIngestions(ings);
        setDocs(d);
        setSprints(s);
        setFuncionalidades(fs);
        setOperacionais(ops);
        if (p.subarea !== subarea) {
          // O banco é a fonte de verdade; evita exibir um projeto Dev sob a navegação de Dados e vice-versa.
          router.replace(`/${p.subarea}/projects/${p.id}`);
        }
      })
      .catch(async () => {
        // Outra chamada pode rejeitar antes; o status que importa é o do projeto.
        const e = await projetoReq.then(() => null, (x) => x);
        if ((e as { status?: number } | null)?.status === 403) setSemAcesso(true);
      })
      .finally(() => setLoading(false));
  }, [id, router, subarea]);

  useEffect(() => {
    const solicitada = new URLSearchParams(window.location.search).get("tab") as TabId | null;
    const validas: TabId[] = ["sprints", "onboarding", "escopo", "painel", "tasks", "agenda", "metricas", "tecnologias", "documentos", "config"];
    if (solicitada && validas.includes(solicitada) && !ehAbaProduto(solicitada)) {
      if (abaVisivel(solicitada, cargo)) setActiveTab(solicitada);
    }
  }, [cargo]);

  // Ponto único de troca da visão de Produto: decidido pelo projeto que o servidor
  // devolveu (perfil derivado da subárea guardada), nunca pela URL.
  const visaoProduto = project ? perfilDoProjeto(project) === "produto" : false;
  useEffect(() => {
    if (!visaoProduto) return;
    const solicitada = new URLSearchParams(window.location.search).get("tab") ?? "";
    const permitidas = ABAS_PRODUTO.map((a) => a.id as string)
      .filter((a) => abaVisivel(a, cargo, true));
    setActiveTab((atual) => {
      if (permitidas.includes(atual)) return atual;
      if (permitidas.includes(solicitada)) return solicitada as TabId;
      return permitidas[0] as TabId;
    });
  }, [visaoProduto, cargo]);

  // Produto não tem repositório: sem card de "conecte os repositórios" nas abas
  // e sem a seção de GitHub em Configurações (decidido pelo perfil do servidor).
  const comRepositorios = project ? temRepositorios(project) : false;
  useEffect(() => {
    const subareaProjeto = project?.subarea;
    if (!subareaProjeto) return;
    let active = true;
    setGithubVisible(false);
    if (!comRepositorios) return;
    if (!abaVisivel("config", cargo)) return; // sem Configurações, o servidor recusa a consulta
    getGitHubCapabilities()
      .then(async (capabilities) => {
        if (
          !active ||
          !capabilities.enabled ||
          !capabilities.configured ||
          !capabilities.subareas.includes(subareaProjeto)
        ) return;
        setGithubVisible(true);
        const params = new URLSearchParams(window.location.search);
        const erroCallback = params.get("github_error");
        const token = params.get("github_connection");
        if (params.get("tab") === "config") setActiveTab("config");
        if (erroCallback === "cancelled") {
          setActiveTab("config");
          setGithubError("A conexão com o GitHub foi cancelada.");
        }
        const vinculados = await listProjectRepositories(id);
        if (active) setGithubRepositories(vinculados);
        if (token && active) {
          setActiveTab("config");
          setGithubConnectionToken(token);
          window.history.replaceState({}, "", window.location.pathname + "?tab=config");
          setGithubCandidates([]);
          setGithubSelected([]);
          setGithubSelectedCandidates([]);
          setGithubPickerOpen(true);
        }
      })
      // Backend antigo ou credenciais ausentes mantêm o restante do projeto funcional.
      .catch(() => {});
    return () => { active = false; };
  }, [id, project?.subarea, comRepositorios, cargo]);

  const docsPendentes = project ? documentosPendentes(project, docsContrato, semPrd) : [];
  const guia = useGuiaProjeto({
    project, podeGerir: podeGerir(cargo), visaoProduto, releitura: `${activeTab}-${versaoAgenda}`, sprints, temFuncionalidades: funcionalidades.length > 0,
    docsCarregados: docsContrato !== null, docsPendentes, github: githubVisible ? { conectado: githubRepositories.some((r) => r.active) } : null,
  });
  /** O guia fica acima da aba: rola até o conteúdo dela. */
  const fimDoGuia = useRef<HTMLDivElement>(null);
  function abrirDoGuia(aba: TabId) {
    setActiveTab(aba);
    setTimeout(() => fimDoGuia.current?.scrollIntoView({ behavior: "smooth", block: "start" }), 50);
  }

  function refreshSprints() {
    listSprints(id).then(setSprints).catch(() => {});
  }
  async function refreshAll() {
    const [ings, d, s] = await Promise.all([
      listIngestions(id),
      listDocs(id),
      listSprints(id),
    ]);
    setIngestions(ings);
    setDocs(d);
    setSprints(s);
  }

  // ---------- handlers ----------
  async function handleChangeSubarea() {
    if (!project || !subareaDestino || subareaDestino === project.subarea) return;
    const rotuloSubarea = (sub: Subarea) => (sub === "dev" ? "Produto" : sub === "pta" ? "PTA" : "Tech");
    const origem = rotuloSubarea(project.subarea);
    const destino = rotuloSubarea(subareaDestino);
    const confirmado = confirm(
      `Mover "${project.name}" de ${origem} para ${destino}?\n\n` +
      "Sprints, ingestões, commits, documentos e repositórios conectados serão preservados. " +
      "Novas exportações para o Drive usarão a pasta da subárea de destino."
    );
    if (!confirmado) return;

    setSavingSubarea(true);
    setSubareaMsg(null);
    try {
      const updated = await updateProjectSubarea(id, subareaDestino);
      setProject(updated);
      setSubareaMsg({ ok: true, text: `Projeto movido para ${destino}.` });
      router.replace(`/${updated.subarea}/projects/${id}?tab=config`);
    } catch (err) {
      setSubareaMsg({
        ok: false,
        text: err instanceof Error ? err.message : "Não foi possível alterar a subárea.",
      });
    } finally {
      setSavingSubarea(false);
    }
  }

  async function handleCreateSprint() {
    try {
      // Prioriza destravar a sprint planejada mais antiga (criada em
      // Planejamento) em vez de sempre criar uma nova — só cria do zero
      // quando não sobra nenhuma planejada esperando.
      const planejadas = sprints.filter((s) => !s.iniciada).sort((a, b) => a.numero - b.numero);
      if (planejadas.length > 0) {
        await iniciarSprint(planejadas[0].id);
      } else {
        await createSprint(id);
      }
      refreshSprints();
    } catch (err) {
      alert(err instanceof Error ? err.message : "Erro ao iniciar sprint");
    }
  }

  // Cria a próxima sprint sem iniciar: as tasks criadas nela entram como
  // "planejadas" e viram a foto do início quando a sprint for iniciada.
  async function handlePlanejarSprint() {
    try {
      await createSprint(id, undefined, false);
      setPlanejadasAbertas(true);
      refreshSprints();
    } catch (err) {
      alert(err instanceof Error ? err.message : "Erro ao planejar sprint");
    }
  }

  async function handleRenameSprint(sprintId: string, atual: number) {
    const resposta = prompt(`Novo número da Sprint ${atual}:`, String(atual));
    if (resposta === null) return;
    const novo = Number(resposta.trim());
    if (!Number.isInteger(novo) || novo < 1) {
      alert("Informe um número inteiro maior que zero.");
      return;
    }
    if (novo === atual) return;
    try {
      await renumberSprint(sprintId, novo);
      await refreshAll();
    } catch (err) {
      alert(err instanceof Error ? err.message : "Erro ao renomear sprint");
    }
  }

  async function handleDeleteSprint(sprintId: string) {
    try {
      await deleteSprint(sprintId);
      refreshSprints();
    } catch (err) {
      alert(err instanceof Error ? err.message : "Erro ao excluir sprint");
    }
  }

  async function handleGenerate(
    tipoDoc: string,
    sprintNum?: number,
    ingestionId?: string
  ) {
    setGenerating(true);
    setGeneratedDoc(null);
    setGenerateError("");
    try {
      const doc = await generateDoc(id, tipoDoc, sprintNum, ingestionId, observacoes);
      setGeneratedDoc(doc);
      await refreshAll();
    } catch (err) {
      setGenerateError(err instanceof Error ? err.message : "Erro ao gerar documento");
    } finally {
      setGenerating(false);
    }
  }

  async function handleDeleteProject() {
    if (!confirm(`Excluir o projeto "${project?.name}"? Todas as ingestões e documentos serão removidos.`))
      return;
    try { await deleteProject(id); router.push(`/${subarea}`); }
    catch { alert("Erro ao excluir projeto."); }
  }

  async function handleToggleDelivered() {
    try {
      const updated = await toggleDelivered(id);
      setProject(updated);
    } catch {
      alert("Erro ao atualizar status do projeto.");
    }
  }

  async function handleStartGitHubConnection() {
    // O modal abre antes da consulta externa para dar retorno imediato ao clique.
    setGithubPickerOpen(true);
    setGithubPreparing(true);
    setGithubError("");
    setGithubCandidates([]);
    setGithubSelected([]);
    setGithubSelectedCandidates([]);
    setGithubConnectionToken("");
    setGithubManageUrl(null);
    setGithubRepositoryScope("unknown");
    setGithubHasMore(false);
    try {
      const session = await startGitHubConnection(id);
      if (session.connection_token) {
        setGithubConnectionToken(session.connection_token);
        return;
      }
      if (session.install_url) {
        window.location.assign(session.install_url);
        return;
      }
      throw new Error("O GitHub não retornou uma opção de conexão válida.");
    } catch (err) {
      setGithubError(err instanceof Error ? err.message : "Não foi possível iniciar a conexão com o GitHub.");
    } finally {
      setGithubPreparing(false);
    }
  }

  const handleSearchGitHubRepositories = useCallback(async (search: string) => {
    if (!githubConnectionToken) return;
    const requestId = ++githubSearchRequestRef.current;
    setGithubSearching(true);
    setGithubError("");
    try {
      const selecao = await listAvailableGitHubRepositories(githubConnectionToken, search);
      if (requestId !== githubSearchRequestRef.current) return;
      setGithubCandidates(selecao.repositories);
      setGithubManageUrl(selecao.manage_url);
      setGithubRepositoryScope(selecao.repository_scope);
      setGithubHasMore(selecao.has_more);
    } catch (err) {
      if (requestId === githubSearchRequestRef.current) {
        setGithubError(err instanceof Error ? err.message : "Não foi possível buscar os repositórios.");
      }
    } finally {
      if (requestId === githubSearchRequestRef.current) setGithubSearching(false);
    }
  }, [githubConnectionToken]);

  async function handleConnectRepositories() {
    if (githubSelected.length === 0) {
      setGithubError("Selecione pelo menos um repositório no GitHub.");
      return;
    }
    setGithubLoading(true);
    setGithubError("");
    try {
      await connectProjectRepositories(id, githubConnectionToken, githubSelected);
      setGithubRepositories(await listProjectRepositories(id));
      setGithubCandidates([]);
      setGithubSelectedCandidates([]);
      setGithubConnectionToken("");
      setGithubManageUrl(null);
      setGithubRepositoryScope("unknown");
      setGithubHasMore(false);
      setGithubPickerOpen(false);
      window.history.replaceState({}, "", window.location.pathname + "?tab=config");
    } catch (err) {
      setGithubError(err instanceof Error ? err.message : "Não foi possível conectar os repositórios.");
    } finally {
      setGithubLoading(false);
    }
  }

  async function handleDisconnectRepository(repository: ProjectRepository) {
    if (!confirm(`Desconectar ${repository.full_name}? O histórico de commits já ingerido será preservado.`)) return;
    setGithubLoading(true);
    setGithubRepositoryActionId(repository.id);
    setGithubError("");
    try {
      await disconnectProjectRepository(id, repository.id);
      setGithubRepositories(await listProjectRepositories(id));
    } catch (err) {
      setGithubError(err instanceof Error ? err.message : "Não foi possível desconectar o repositório.");
    } finally {
      setGithubLoading(false);
      setGithubRepositoryActionId(null);
    }
  }

  async function handleRemoveRepository(repository: ProjectRepository) {
    if (!confirm(`Remover ${repository.full_name} da lista? O histórico de commits já ingerido será preservado.`)) return;
    setGithubLoading(true);
    setGithubRepositoryActionId(repository.id);
    setGithubError("");
    try {
      await removeProjectRepository(id, repository.id);
      setGithubRepositories(await listProjectRepositories(id));
    } catch (err) {
      setGithubError(err instanceof Error ? err.message : "Não foi possível remover o repositório.");
    } finally {
      setGithubLoading(false);
      setGithubRepositoryActionId(null);
    }
  }

  async function handleReconnectRepository(repository: ProjectRepository) {
    const confirmado = confirm(
      `Reconectar ${repository.full_name} a este projeto?\n\n` +
      "Os novos commits voltarão a ser ingeridos automaticamente."
    );
    if (!confirmado) return;

    setGithubLoading(true);
    setGithubRepositoryActionId(repository.id);
    setGithubError("");
    try {
      // Revalida a autorização no GitHub antes de reativar o vínculo existente.
      const session = await startGitHubConnection(id);
      if (session.connection_token) {
        await connectProjectRepositories(
          id,
          session.connection_token,
          [repository.github_repository_id],
        );
        setGithubRepositories(await listProjectRepositories(id));
        return;
      }
      if (session.install_url) {
        window.location.assign(session.install_url);
        return;
      }
      throw new Error("O GitHub não retornou uma opção de conexão válida.");
    } catch (err) {
      setGithubError(
        err instanceof Error ? err.message : "Não foi possível reconectar o repositório."
      );
    } finally {
      setGithubLoading(false);
      setGithubRepositoryActionId(null);
    }
  }

  async function handleExportGdocs(docId: string) {
    setExportingDocId(docId);
    setExportError((prev) => { const n = { ...prev }; delete n[docId]; return n; });
    try {
      const { url } = await exportToGdocs(docId);
      window.open(url, "_blank");
    } catch (e) {
      setExportError((prev) => ({ ...prev, [docId]: e instanceof Error ? e.message : "Erro ao exportar" }));
    } finally {
      setExportingDocId(null);
    }
  }

  async function handleDeleteDoc(docId: string) {
    if (!confirm("Excluir este documento?")) return;
    try {
      await deleteDoc(docId);
      setDocs((prev) => prev.filter((d) => d.id !== docId));
      if (generatedDoc?.id === docId) setGeneratedDoc(null);
      if (expandedDocId === docId) setExpandedDocId(null);
    } catch {
      alert("Erro ao excluir documento.");
    }
  }

  async function handleMoveDoc(docId: string, sprintNumber: number | null) {
    try {
      const updated = await moveDoc(docId, sprintNumber);
      setDocs((prev) => prev.map((d) => d.id === docId ? updated : d));
    } catch {
      alert("Erro ao mover documento.");
    }
  }

  async function handleUpdateDocContent(docId: string, content: string) {
    const updated = await updateDocContent(docId, content);
    setDocs((prev) => prev.map((d) => d.id === docId ? updated : d));
    if (generatedDoc?.id === docId) setGeneratedDoc(updated);
  }

  async function handleRenameDoc(docId: string, title: string) {
    const updated = await updateDocTitle(docId, title);
    setDocs((prev) => prev.map((d) => d.id === docId ? updated : d));
    if (generatedDoc?.id === docId) setGeneratedDoc(updated);
  }

  async function handleDeleteIngestion(ingestionId: string) {
    try {
      await deleteIngestion(ingestionId);
      setIngestions((prev) => prev.filter((i) => i.id !== ingestionId));
      refreshSprints();
    } catch {
      alert("Erro ao excluir ingestão.");
    }
  }

  async function handleMoveIngestion(ingestionId: string, sprintNumber: number) {
    try {
      const updated = await moveIngestion(ingestionId, sprintNumber);
      setIngestions((prev) => prev.map((i) => i.id === ingestionId ? updated : i));
      refreshSprints();
    } catch {
      alert("Erro ao mover ingestão.");
    }
  }

  async function handleGerarResumoSemanal() {
    setGerandoResumo(true);
    try {
      const result = await gerarResumoSemanal(id);
      setResumoSemanal(result.content);
    } catch {
      // silently ignore
    } finally {
      setGerandoResumo(false);
    }
  }

  function handleUploadLivre(sprintNumero: number) {
    setUploadModal({ sprintNumero });
  }

  function handleGenerateFromCard(tipoDoc: "repasse_semanal", sprintNumero: number) {
    handleGenerate(tipoDoc, sprintNumero);
  }


  async function handleAtaUpload(sprintNumero: number, file: File) {
    setGenerating(true);
    setGeneratedDoc(null);
    setGenerateError("");
    try {
      const res = await submitAtaUpload({ projetoId: id, sprintNumero, anexo: file });
      // Adapta o SprintDocResponse pro shape do GeneratedDoc
      setGeneratedDoc({
        id: res.doc_id,
        doc_type: res.doc_type,
        sprint_number: res.sprint_number,
        content: res.content,
        created_at: res.created_at,
      });
      await refreshAll();
    } catch (err) {
      setGenerateError(err instanceof Error ? err.message : "Erro ao gerar ata a partir do PDF");
    } finally {
      setGenerating(false);
    }
  }

  // ---------- derived ----------
  const ingestionsBySprint = useMemo(() => {
    const map: Record<number, Ingestion[]> = {};
    for (const ing of ingestions) {
      (map[ing.sprint_number] ??= []).push(ing);
    }
    return map;
  }, [ingestions]);

  const docsBySprint = useMemo(() => {
    const map: Record<number, GeneratedDoc[]> = {};
    for (const d of docs) {
      if (d.sprint_number != null) (map[d.sprint_number] ??= []).push(d);
    }
    return map;
  }, [docs]);

  // Sprints iniciadas da mais recente para a mais antiga: a primeira é a atual (protótipo 03).
  const sprintsIniciadas = useMemo(
    () => sprints.filter((s) => s.iniciada).sort((a, b) => b.numero - a.numero),
    [sprints],
  );
  const sprintsPlanejadas = useMemo(
    () => sprints.filter((s) => !s.iniciada).sort((a, b) => a.numero - b.numero),
    [sprints],
  );
  const planejadasAbertas = planejadasAbertasEscolha ?? sprintsIniciadas.length === 0;
  const sprintAtual = sprintsIniciadas[0] ?? null;

  function renderDocRow(doc: GeneratedDoc) {
    return (
      <DocRow
        key={doc.id}
        doc={doc}
        expanded={expandedDocId === doc.id}
        exporting={exportingDocId === doc.id}
        exportError={exportError[doc.id]}
        onToggleExpand={() => setExpandedDocId(expandedDocId === doc.id ? null : doc.id)}
        onExport={() => handleExportGdocs(doc.id)}
        onDelete={() => handleDeleteDoc(doc.id)}
        onMove={(n) => handleMoveDoc(doc.id, n)}
        onSaveContent={(content) => handleUpdateDocContent(doc.id, content)}
        onRename={(title) => handleRenameDoc(doc.id, title)}
        podeGerir={podeGerir(cargo)}
      />
    );
  }

  if (loading) return <p style={{ padding: 48, color: "var(--ds-muted)" }}>Carregando...</p>;
  if (semAcesso) {
    return (
      <div style={{ padding: 48 }}>
        <p role="alert" style={{ color: "var(--ds-text)", fontSize: 15, margin: "0 0 12px" }}>Você não tem acesso a este projeto.</p>
        <Link href={`/${subarea}`} style={{ color: "var(--ds-green)", fontSize: 13 }}>Voltar para os projetos</Link>
      </div>
    );
  }
  if (!project) return <p style={{ padding: 48, color: "var(--ds-red)" }}>Projeto não encontrado.</p>;

  return (
    <PapelNoProjeto papel={cargo}>
    <div>
      <div style={{ display: "flex", flexDirection: "column", gap: 14, marginBottom: 28 }}>
        <Link href={`/${subarea}`} style={{ fontSize: 13, color: "var(--ds-muted)", display: "inline-flex", alignItems: "center", gap: 4, width: "fit-content" }}>
          <Icon name="chev" size={14} style={{ transform: "rotate(180deg)" }} />Projetos
        </Link>

        {/* HEADER */}
        <div style={{ display: "flex", alignItems: "flex-end", justifyContent: "space-between", gap: 24, flexWrap: "wrap" }}>
          <div style={{ display: "flex", flexDirection: "column", gap: 8, minWidth: 0 }}>
            <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
              {project.is_delivered
                ? <Chip tone="green" dot>Entregue</Chip>
                : <Chip tone="green" dot>Em andamento</Chip>}
              {sprintAtual && <Chip>Sprint {sprintAtual.numero}{visaoProduto && <span id={SLOT_SPRINT} />}</Chip>}
            </div>
            <h1 style={{ fontSize: 30, lineHeight: 1.1, fontWeight: 700, letterSpacing: "-0.035em", color: "var(--ds-white)", margin: 0 }}>
              {project.name}
            </h1>
            <div style={{ display: "flex", alignItems: "center", gap: visaoProduto ? "6px 8px" : 16, fontSize: 13, color: "var(--ds-muted)", flexWrap: "wrap" }}>
              <span>Cliente <b style={{ color: "var(--ds-text-2)", fontWeight: visaoProduto ? 600 : 500 }}>{project.client}</b></span>
              {githubRepositories.find((r) => r.active) && (
                <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>{githubRepositories.find((r) => r.active)!.full_name}</span>
              )}
              {visaoProduto && project.description && <span aria-hidden style={{ color: "var(--ds-dim)" }}>·</span>}
              {project.description && (
                <button
                  type="button"
                  aria-expanded={descOpen}
                  onClick={() => setDescOpen((v) => !v)}
                  style={{ background: "none", border: "none", cursor: "pointer", padding: 0, fontSize: 13, color: "var(--ds-muted)", fontFamily: "inherit" }}
                >
                  {descOpen ? "Ocultar descrição ▴" : "Ver descrição ▾"}
                </button>
              )}
              {/* Produto: "· Decisor · Ponto focal" vêm do cabeçalho de Produto (portal), depois do "Ver descrição". */}
              {visaoProduto && <span id={SLOT_PESSOAS} style={{ display: "contents" }} />}
            </div>
            {descOpen && project.description && (
              <p style={{ color: "var(--ds-muted)", fontSize: 14, lineHeight: 1.6, maxWidth: 640 }}>{project.description}</p>
            )}
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            {/* A pílula "Como usar" da aba ativa é renderizada aqui (TutorialBanner usa portal). */}
            <div id={PROJECT_HELP_SLOT_ID} style={{ display: "flex", alignItems: "center", gap: 8 }} />
          </div>
        </div>
      </div>

      <Tabs
        tabs={visaoProduto
          ? ABAS_PRODUTO.filter((t) => abaVisivel(t.id, cargo, true)).map((t) => ({ id: t.id, label: t.label }))
          : [
          { id: "sprints", label: "Sprints" },
          { id: "onboarding", label: "Onboarding" },
          { id: "painel", label: "Visão geral" },
          { id: "tasks", label: "Tasks" },
          { id: "agenda", label: "Agenda" },
          { id: "documentos", label: "Documentos", badge: docs.length || undefined },
          { id: "escopo", label: "Escopo", badge: funcionalidades.length || undefined },
          { id: "metricas", label: "Métricas" },
          { id: "tecnologias", label: "Tecnologias" },
          { id: "config", label: "Configurações" },
        ]
          .filter((t) => abaVisivel(t.id, cargo))}
        active={activeTab}
        onChange={(t) => setActiveTab(t as TabId)}
      />

      {project && (
        <GuiaProjeto
          guia={guia}
          project={project}
          voltar={`/${subarea}/projects/${project.id}?tab=agenda`}
          prdPendente={docsPendentes.includes("prd")}
          onSemPrd={() => marcarSemPrd(true)}
          onAba={abrirDoGuia}
          onProjectUpdated={setProject}
        />
      )}
      <div ref={fimDoGuia} style={{ scrollMarginTop: 80 }} />

      {project && !guia.ocupaOTopo && podeGerir(cargo) && (
        <AvisoContratoPendente
          pendentes={docsPendentes}
          onSemPrd={() => marcarSemPrd(true)}
          onAnexar={() => setActiveTab(visaoProduto ? "p_documentos" : "documentos")}
        />
      )}

      {project && podeVerContrato && docsContrato && (activeTab === "documentos" || activeTab === "p_documentos") && (
        <ContratoPrd
          projectId={project.id}
          documentos={docsContrato}
          obrigatorios={project.perfil?.documentos_obrigatorios ?? []}
          podeAnexar={podeGerir(cargo)}
          onMudou={recarregarContrato}
          semPrd={semPrd}
          onSemPrd={marcarSemPrd}
        />
      )}

      {project && visaoProduto && (
        <ProdutoProjeto
          project={project}
          aba={ehAbaProduto(activeTab) ? activeTab : null}
          sprintNumero={sprintAtual?.numero ?? null}
          onAba={(a) => setActiveTab(a)}
          sprints={sprints}
          funcionalidades={funcionalidades}
          operacionais={operacionais}
          docs={docs}
          renderDoc={renderDocRow}
          onDocCriado={(doc) => setDocs((prev) => [doc, ...prev])}
          podeGerir={podeGerir(cargo)}
        />
      )}

      {project && !visaoProduto && !guia.ocupaOTopo && podeGerir(cargo) && (
        <PendenciasPlanejamento
          project={project}
          funcionalidades={funcionalidades}
          onVerSemSprint={() => { setEscopoFiltro("sem_sprint"); setActiveTab("escopo"); }}
          onProjectUpdated={setProject}
        />
      )}

      {project?.subarea === "dados" && podeGerir(cargo) && activeTab !== "agenda" && (
        <AvisoRitos projectId={project.id} onVer={() => setActiveTab("agenda")} />
      )}

      {!somenteLeitura && !guia.ocupaOTopo && githubVisible && githubRepositories.every((repo) => !repo.active) && activeTab !== "config" && (
        <div style={{
          display: "flex", justifyContent: "space-between", alignItems: "center", gap: 16,
          padding: "13px 16px", margin: "-8px 0 18px", border: "1px solid rgb(var(--ds-violet-rgb) / 0.30)",
          borderRadius: 12, background: "rgb(var(--ds-violet-rgb) / 0.10)", color: "var(--ds-violet)", fontSize: 13,
        }}>
          <span>Conecte os repositórios deste projeto para incorporar automaticamente os commits ao contexto.</span>
          <button className={buttonClass("secondary")} style={{ ...btnSecondary, color: "var(--ds-violet)", borderColor: "rgb(var(--ds-violet-rgb) / 0.30)" }} onClick={() => setActiveTab("config")}>
            Configurar
          </button>
        </div>
      )}

      {/* ABA: SPRINTS */}
      {activeTab === "sprints" && (
        <div style={{ display: "flex", flexDirection: "column", gap: 28 }}>
          <TutorialBanner heading="Sprints e Documentação" steps={[
            { title: "Criar uma sprint", body: "Clique em '+ Nova sprint'. O número é atribuído automaticamente. Cada sprint representa um ciclo de trabalho (geralmente 1–2 semanas)." },
            { title: "Planning", body: "Clique no chip 'Planning' na sprint. A tela já abre mostrando as tasks que estão no Kanban desta sprint, porque é dali que sai o backlog do documento: coluna, pontos e bloqueios entram no contexto da IA automaticamente. Você não precisa listar nada à mão. Abaixo das tasks tem o campo 'Contexto da sprint', em texto livre e sem formatação, para contar o que o Kanban não diz: por que a sprint é curta, o que mudou com o cliente, o que te preocupa. Se as tasks estiverem fora do DocuData (Notion, planilha, print), use o link no topo da tela para importar. E se preferir escrever o documento inteiro na mão, sem IA, use 'Escrever sem IA'." },
            { title: "Daily", body: "Registre as dailys ao longo da sprint. Cada upload vira um registro no histórico da sprint. Não há mínimo obrigatório, mas quanto mais dailys, mais rica a documentação final e o repasse semanal gerado pela IA." },
            { title: "Review", body: "Ao final da sprint, registre o review preenchendo os campos do formulário (Percepção do cliente, Sinal de satisfação, Pedidos fora do escopo, etc.). O documento gerado captura automaticamente o estado do kanban da sprint no momento da geração — cada task com seu status atual (planejada, em andamento, concluída, bloqueada) é injetada no contexto da IA sem você precisar listar manualmente. Além disso, o DocuData detecta tasks mencionadas no texto e cria sugestões de mover para 'Concluída' na aba Tasks." },
            { title: "Retrospectiva", body: "Após o review, gere a retrospectiva clicando no botão dedicado na sprint. A IA usa planning, dailys, review, uploads e commits da sprint — com autoria e origem — para gerar: O que foi feito, O que funcionou, O que não funcionou e aprendizados." },
            { title: "Previsto da sprint", body: "Quando a sprint começa, as tasks que estão nela viram a foto do planejado. Tasks criadas ou movidas para a sprint depois disso entram como 'surgiram na sprint'. Previsto = planejado + o que surgiu; tasks extras ficam de fora." },
            { title: "Avaliação Semanal", body: "No fim da sprint, o botão 'Avaliação Semanal' abre as sete perguntas sobre cada operacional que teve task na sprint. Só dá para confirmar quando não sobrar ninguém pendente. Confirmar fecha a semana e trava a pontuação: as tasks daquela sprint não podem mais ser excluídas. Antes de confirmar, confira se as tasks estão na coluna certa, se os bloqueios foram resolvidos com o responsável correto, e se as tasks concedidas fora do planejado estão marcadas como extra." },
            { title: "Reabrir um fechamento errado", body: "Se a semana foi fechada com o Kanban desatualizado, o Líder consegue desfazer pelo botão 'Reabrir fechamento' no card da sprint. Ele apaga a pontuação travada e devolve a sprint ao estado aberto, sem apagar as respostas do questionário. É conserto, não rotina." },
            { title: "Pendências", body: "Sprints sem planning ou review são marcadas com 'pend.' no badge da aba. O número total de pendências aparece no topo das abas como lembrete para o gerente." },
          ]} />
          <TabSectionHead
            title="Sprints"
            count={`${sprints.length} ${sprints.length === 1 ? "sprint" : "sprints"}`}
            description={somenteLeitura
              ? "O que foi planejado e registrado em cada sprint."
              : "Cada sprint tem documentação mínima obrigatória (Planning, Review) e recomendada (Dailys). Clique nos chips para registrar, ou use os botões para gerar docs derivadas."}
            actions={somenteLeitura ? undefined : (
              <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                <DsButton variant="secondary" onClick={handlePlanejarSprint}>Planejar próxima sprint</DsButton>
                <DsButton variant="primary" onClick={handleCreateSprint}>Iniciar próxima sprint</DsButton>
              </div>
            )}
          />

          {sprintsIniciadas.length === 0 ? (
            <EmptyState>
              {somenteLeitura
                ? "Nenhuma sprint iniciada."
                : `Nenhuma sprint iniciada. Clique em Iniciar próxima sprint para começar${sprintsPlanejadas.length > 0 ? ", ou inicie uma das sprints planejadas abaixo" : ""}.`}
            </EmptyState>
          ) : (
            sprintsIniciadas.map((s) => (
              <SprintCard
                key={s.id}
                sprint={s}
                isCurrent={s.id === sprintAtual?.id}
                dailyObrigatoria={subarea === "pta"}
                ingestions={ingestionsBySprint[s.numero] ?? []}
                docs={docsBySprint[s.numero] ?? []}
                generating={generating}
                onOpenSprintDoc={(tipo, n) => {
                  const sp = sprints.find((x) => x.numero === n);
                  setModal({ tipo, sprintNumero: n, sprintId: sp?.id });
                }}
                onOpenPlanning={(sprint) => setPlanningModal({ sprint })}
                onUploadLivre={handleUploadLivre}
                onGenerateSprintDoc={handleGenerateFromCard}
                onOpenRetroModal={(n) => setRetroModal({ sprintNumero: n })}
                onAddManualDoc={(n) => setManualModal({ sprintNumero: n })}
                onExportGdocs={handleExportGdocs}
                exportingDocId={exportingDocId}
                papel={cargo}
                onDeleteDoc={handleDeleteDoc}
                onMoveDoc={handleMoveDoc}
                onSaveDocContent={handleUpdateDocContent}
                onDeleteIngestion={handleDeleteIngestion}
                onMoveIngestion={handleMoveIngestion}
                onDeleteSprint={handleDeleteSprint}
                onRenameSprint={handleRenameSprint}
                onSprintUpdated={(updated) => setSprints((prev) => prev.map((s) => s.id === updated.id ? { ...s, ...updated } : s))}
                onOpenAvaliacaoSemanal={(s2) => setAvaliacaoModal({ sprintId: s2.id, sprintNumero: s2.numero })}
              />
            ))
          )}

          {sprintsPlanejadas.length > 0 && (
            <div style={{ ...dsCardStyle }}>
              <button
                type="button"
                className="ds-row-link"
                aria-expanded={planejadasAbertas}
                onClick={() => setPlanejadasAbertas(!planejadasAbertas)}
                style={{
                  display: "flex", alignItems: "center", gap: 12, width: "100%", padding: "18px 28px",
                  background: "none", border: "none", cursor: "pointer", fontFamily: "inherit", borderRadius: 16, textAlign: "left",
                }}
              >
                <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 11, letterSpacing: "0.16em", textTransform: "uppercase", color: "var(--ds-muted)", fontWeight: 500 }}>
                  Planejadas, ainda não iniciadas
                </span>
                <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10.5, padding: "1px 7px", borderRadius: 999, background: "rgb(var(--ds-accent-rgb) / 0.12)", color: "var(--ds-green)" }}>
                  {sprintsPlanejadas.length}
                </span>
                <span style={{ marginLeft: "auto", fontSize: 13, fontWeight: 600, color: "var(--ds-text-2)" }}>{planejadasAbertas ? "Recolher ▴" : "Ver ▾"}</span>
              </button>
              {planejadasAbertas && (
                <div style={{ padding: "0 28px 8px" }}>
                  {sprintsPlanejadas.map((s) => (
                    <div key={s.id} style={{ display: "flex", alignItems: "center", gap: 16, padding: "14px 0", borderTop: "1px solid rgb(var(--ds-fg-rgb) / 0.08)" }}>
                      <span style={{ fontSize: 15, fontWeight: 600, color: "var(--ds-white)" }}>Sprint {s.numero}</span>
                      <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 12, color: "var(--ds-muted)" }}>
                        {`Previsto ${s.previsto} pts`}
                      </span>
                      {!somenteLeitura && <DsButton
                        variant="secondary"
                        size="sm"
                        style={{ marginLeft: "auto" }}
                        onClick={async () => {
                          const atualizado = await iniciarSprint(s.id);
                          setSprints((prev) => prev.map((x) => (x.id === s.id ? { ...x, ...atualizado } : x)));
                        }}
                      >
                        Iniciar sprint
                      </DsButton>}
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {/* ABA: PAINEL */}
      {activeTab === "painel" && project && (
        <PainelTab
          projectId={id}
          sprints={sprints}
          project={project}
          operacionais={operacionais}
          onProjectUpdated={(updated) => setProject(updated)}
        />
      )}

      {/* ABA: TASKS */}
      {activeTab === "tasks" && (
        <TasksKanbanTab
          projectId={id}
          sprints={sprints}
          operacionais={operacionais}
          funcionalidades={funcionalidades}
          modoTrabalho={project?.modo_trabalho ?? "ATRIBUICAO"}
          subarea={project?.subarea}
        />
      )}

      {/* ABA: MÉTRICAS */}
      {activeTab === "metricas" && (
        <MetricasTab projectId={id} modoTrabalho={project?.modo_trabalho ?? "ATRIBUICAO"} />
      )}

      {/* ABA: ONBOARDING (Tech e PTA; em Produto os links ficam na aba Links) */}
      {activeTab === "onboarding" && project && !visaoProduto && (
        <OnboardingTab
          project={project}
          docs={docs}
          renderDoc={renderDocRow}
          onDocCriado={(doc) => setDocs((prev) => [doc, ...prev])}
          podeGerir={podeGerir(cargo)}
        />
      )}

      {/* ABA: AGENDA (Tech e PTA; Produto tem a dele, em p_agenda) */}
      {activeTab === "agenda" && project && !visaoProduto && (
        <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
          {project.subarea === "dados" && (podeGerir(cargo) || somenteLeitura) && <RitosProjeto projectId={project.id} pode={podeGerir(cargo)} voltar={`/${subarea}/projects/${project.id}?tab=agenda`} onMudou={() => setVersaoAgenda((v) => v + 1)} />}
          <Agenda key={versaoAgenda} projectId={project.id} pedirSala={project.subarea === "dados" && !somenteLeitura} abrirNoProjeto={project.subarea === "dados"} voltar={`/${subarea}/projects/${project.id}?tab=agenda`} />
        </div>
      )}

      {/* ABA: TECNOLOGIAS */}
      {activeTab === "tecnologias" && <TechnologiesTab projectId={id} />}

      {/* ABA: DOCUMENTOS */}
      {activeTab === "documentos" && (
        <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
          <div role="tablist" aria-label="Tipo de documento" style={{ ...dsCardStyle, boxShadow: "none", borderRadius: 12, display: "flex", padding: 4, alignSelf: "flex-start" }}>
            {(["por_sprint", "cross_sprint"] as const).map((sub) => {
              const ativo = docSubTab === sub;
              return (
                <button
                  key={sub}
                  type="button"
                  role="tab"
                  aria-selected={ativo}
                  onClick={() => setDocSubTab(sub)}
                  style={{
                    display: "flex", alignItems: "center", height: 34, padding: "0 16px", borderRadius: 9, border: "none",
                    cursor: "pointer", fontFamily: "inherit", fontSize: 13.5, fontWeight: 600,
                    background: ativo ? "rgb(var(--ds-accent-rgb) / 0.12)" : "transparent",
                    color: ativo ? "var(--ds-green)" : "var(--ds-muted)",
                  }}
                >
                  {sub === "por_sprint" ? "Por sprint" : "Cross-sprint"}
                </button>
              );
            })}
          </div>

          {/* Sub-aba: Por sprint */}
          {docSubTab === "por_sprint" && (
            <>
              <TutorialBanner heading="Documentos" steps={[
                { title: "Repasse Semanal", body: "Gerado a partir das dailys e ingestões da sprint. Resume o que foi feito na semana, pontos em andamento e próximos passos. Gere a partir do botão na sprint ou pela aba Sprints." },
                { title: "Retrospectiva", body: "Gerado ao final da sprint com base em planning, dailys, review, uploads e commits. Inclui: O que foi feito, O que funcionou, O que não funcionou e aprendizados. Gere pelo botão 'Retro' na sprint." },
                { title: "Mover documento de sprint", body: "Se um documento foi gerado na sprint errada, use 'Mover sprint' para corrigir sem precisar regerar." },
                { title: "Copiar e exportar", body: "Todo documento gerado pode ser copiado como markdown (para colar em qualquer ferramenta) ou exportado diretamente para o Google Docs." },
              ]} />
              {docs.filter((d) => d.sprint_number != null).length === 0 ? (
                <EmptyState>{somenteLeitura ? "Nenhum documento por sprint ainda." : "Nenhum documento por sprint ainda. Gere Planning, Review, Repasse ou Retrospectiva na aba Sprints."}</EmptyState>
              ) : (
                [...sprints].sort((a, b) => b.numero - a.numero).map((s) => {
                  const sprintDocs = docsBySprint[s.numero] ?? [];
                  if (sprintDocs.length === 0) return null;
                  return (
                    <PanelCard key={s.id} label={`Sprint ${s.numero} · ${sprintDocs.length} ${sprintDocs.length === 1 ? "documento" : "documentos"}`}>
                      {sprintDocs.map((doc) => renderDocRow(doc))}
                    </PanelCard>
                  );
                })
              )}
            </>
          )}

          {/* Sub-aba: Cross-sprint */}
          {docSubTab === "cross_sprint" && (
            <PanelCard label="Cross-sprint">
              <TutorialBanner heading="Documentos" steps={[
                { title: "O que é Cross-sprint", body: "Documentos que cobrem o projeto inteiro: não estão ligados a uma sprint específica. São os entregáveis de documentação final para o cliente ou para novos membros da equipe." },
                { title: "Ata de Reunião", body: "Faça upload de um PDF ou arquivo de ata de reunião (com o cliente, stakeholders, etc). O DocuData gera uma ata formatada com pauta, decisões e próximos passos. Útil para registrar reuniões fora do ciclo de sprint." },
                { title: "Log de Decisões", body: "Compila automaticamente todas as decisões técnicas e de negócio registradas nas ingestões e commits do projeto. Ideal para onboarding de novos membros e auditoria." },
                { title: "Passagem de Projeto", body: "Para quem assume o projeto no meio do caminho: contexto do cliente, stack técnica, decisões tomadas, estado atual. Gerado a partir de todo o histórico de ingestões." },
                { title: "Documentação Final", body: "Documento completo para entrega ao cliente ao final do projeto: visão geral, timeline de sprints, decisões arquiteturais, desafios superados e estado final." },
                { title: "Observações adicionais", body: "O campo de observações permite incluir contexto extra que a IA deve considerar na geração. Use para orientações específicas, tom desejado, ou informações que não estão nos uploads." },
                { title: "Doc manual", body: "Adicione qualquer documento sem custo de IA: cole o texto diretamente. Útil para atas já escritas, contratos, ou qualquer conteúdo que não precisa ser gerado." },
                { title: "Google Docs", body: "Exporte qualquer documento gerado para o Google Docs com um clique. Requer que o projeto tenha uma conta Google configurada." },
              ]} />
              <p style={{ margin: 0, fontSize: 14, lineHeight: 1.55, color: "var(--ds-muted)" }}>Documentos que olham o projeto como um todo.</p>
              {somenteLeitura && !docs.some((d) => d.sprint_number == null && d.doc_type !== "documentacao_inicial") && (
                <EmptyState>Nenhum documento do projeto ainda.</EmptyState>
              )}
              {!somenteLeitura && (<>
              <DsField label="Observações adicionais · opcional" htmlFor="doc-observacoes">
                <DsTextarea
                  id="doc-observacoes"
                  value={observacoes}
                  onChange={(e) => setObservacoes(e.target.value)}
                  placeholder="Contexto extra que deve ser considerado na geração."
                  rows={3}
                />
              </DsField>
              <div className="ds-doctype-grid" style={{ display: "grid", gridTemplateColumns: "repeat(4, minmax(0, 1fr))", gap: 12 }}>
                {(["ata_reuniao", "log_decisoes", "onboarding", "documentacao_final"] as DocTypeKey[]).map((key) => {
                  const ultimo = docs.filter((d) => d.sprint_number == null && d.doc_type === key)
                    .sort((a, b) => b.created_at.localeCompare(a.created_at))[0];
                  return (
                    <DocTypeCard
                      key={key}
                      meta={DOC_TYPES[key]}
                      status={ultimo ? `Gerado em ${new Date(ultimo.created_at).toLocaleDateString("pt-BR")}` : "Não gerado"}
                      selected={docTypeSel === key}
                      onSelect={() => setDocTypeSel(docTypeSel === key ? null : key)}
                    />
                  );
                })}
              </div>
              {docTypeSel && (
                <DocTypeGeneratePanel
                  key={docTypeSel}
                  meta={DOC_TYPES[docTypeSel]}
                  sprints={sprints}
                  ingestions={ingestions}
                  generating={generating}
                  onGenerate={handleGenerate}
                  onUploadAndGenerate={docTypeSel === "ata_reuniao" ? handleAtaUpload : undefined}
                />
              )}
              <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
                <DsButton variant="secondary" onClick={() => setManualModal({ sprintNumero: null })}>+ Adicionar documento manual</DsButton>
                <span style={{ fontSize: 12.5, color: "var(--ds-muted)" }}>Sem custo de IA.</span>
              </div>
              {generating && <p role="status" style={{ margin: 0, color: "var(--ds-muted)", fontSize: 14 }}>Gerando documento com IA...</p>}
              {generateError && <ErrorNotice>{generateError}</ErrorNotice>}
              {generatedDoc && (
                <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12 }}>
                    <span style={{ fontSize: 14, fontWeight: 600, color: "var(--ds-white)" }}>
                      {docTypeLabel(generatedDoc.doc_type)}
                      {generatedDoc.sprint_number ? <span style={{ marginLeft: 10, fontFamily: "'Geist Mono', monospace", fontSize: 12, color: "var(--ds-muted)" }}>Sprint {generatedDoc.sprint_number}</span> : null}
                    </span>
                    <DsButton variant="secondary" size="sm" onClick={() => navigator.clipboard.writeText(generatedDoc.content)}>Copiar markdown</DsButton>
                  </div>
                  <div style={markdownContainer}><ReactMarkdown>{generatedDoc.content}</ReactMarkdown></div>
                </div>
              )}
              </>)}

              {/* Histórico cross-sprint */}
              {(() => {
                const crossSprintDocs = docs.filter((d) => d.sprint_number == null && d.doc_type !== "documentacao_inicial");
                if (crossSprintDocs.length === 0) return null;
                return (
                  <div style={{ display: "flex", flexDirection: "column", gap: 10, paddingTop: 16, borderTop: "1px solid rgb(var(--ds-fg-rgb) / 0.08)" }}>
                    <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 11, letterSpacing: "0.16em", textTransform: "uppercase", color: "var(--ds-muted)" }}>
                      Histórico · {crossSprintDocs.length} {crossSprintDocs.length === 1 ? "documento" : "documentos"}
                    </span>
                    {crossSprintDocs.map((doc) => renderDocRow(doc))}
                  </div>
                );
              })()}
            </PanelCard>
          )}
        </div>
      )}

      {/* ABA: CONFIG */}
      {activeTab === "config" && (
        <>
          {githubVisible && (
            <section style={{ ...sectionStyle, borderColor: "rgb(var(--ds-violet-rgb) / 0.30)" }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 16, marginBottom: 16, flexWrap: "wrap" }}>
                <div style={{ flex: "1 1 320px" }}>
                  <h2 style={{ ...sectionTitle, color: "var(--ds-violet)", marginBottom: 6 }}>Repositórios GitHub</h2>
                  <p style={{ fontSize: 13, color: "var(--ds-muted)", margin: 0, lineHeight: 1.5 }}>
                    Os commits de todos os repositórios conectados alimentam automaticamente o contexto deste projeto.
                  </p>
                </div>
                {!somenteLeitura && <button onClick={handleStartGitHubConnection} disabled={githubLoading || githubPreparing} className={buttonClass("primary")} style={{ ...btnPrimary, opacity: githubLoading || githubPreparing ? 0.6 : 1 }}>
                  {githubLoading || githubPreparing
                    ? "Consultando..."
                    : githubRepositories.length > 0
                      ? "Adicionar repositórios"
                      : "Selecionar repositórios"}
                </button>}
              </div>

              {githubError && (
                <p role="alert" style={{ padding: "10px 12px", borderRadius: 8, background: "rgb(var(--ds-red-rgb) / 0.10)", color: "var(--ds-red)", fontSize: 13 }}>
                  {githubError}
                </p>
              )}

              {githubRepositories.length === 0 ? (
                <div style={{ padding: "18px 0 4px", textAlign: "center" }}>
                  <strong style={{ display: "block", color: "var(--ds-text-2)", fontSize: 14 }}>Nenhum repositório conectado</strong>
                  <span style={{ color: "var(--ds-muted)", fontSize: 12 }}>{somenteLeitura ? "Este projeto ainda não tem repositórios ligados." : "Escolha somente os repositórios que fazem parte deste projeto."}</span>
                </div>
              ) : (
                <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                  {githubRepositories.map((repo) => (
                    <div key={repo.id} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, padding: "11px 12px", border: "1px solid var(--ds-inner-border)", borderRadius: 9, flexWrap: "wrap" }}>
                      <div style={{ minWidth: 0, flex: "1 1 240px" }}>
                        <a href={repo.html_url} target="_blank" rel="noreferrer" style={{ display: "block", color: "var(--ds-violet)", fontWeight: 700, fontSize: 13, textDecoration: "none", overflowWrap: "anywhere" }}>{repo.full_name}</a>
                        <span style={{ display: "block", marginTop: 3, color: "var(--ds-muted)", fontSize: 12 }}>{repo.default_branch ?? "branch padrão não informada"}</span>
                      </div>
                      <div style={{ display: "flex", alignItems: "center", gap: 8, flexShrink: 0, flexWrap: "wrap" }}>
                        <span style={{ ...badgeChip, background: repo.active ? "rgb(var(--ds-accent-rgb) / 0.12)" : "rgb(var(--ds-red-rgb) / 0.10)", color: repo.active ? "var(--ds-green)" : "var(--ds-red)" }}>
                          {repo.active ? "✓ Ativo" : repo.permission_status === "disconnected" ? "Desconectado" : "Permissão revogada"}
                        </span>
                        {!somenteLeitura && (<>
                        {!repo.active && (
                          <button
                            className={buttonClass("danger")} style={{ ...btnDanger, padding: "5px 9px", fontSize: 11, opacity: githubLoading ? 0.6 : 1 }}
                            onClick={() => handleRemoveRepository(repo)}
                            disabled={githubLoading}
                          >
                            Remover
                          </button>
                        )}
                        {repo.active ? (
                          <button
                            className={buttonClass("danger")} style={{ ...btnDanger, padding: "5px 9px", fontSize: 11, opacity: githubLoading ? 0.6 : 1 }}
                            onClick={() => handleDisconnectRepository(repo)}
                            disabled={githubLoading}
                          >
                            {githubRepositoryActionId === repo.id ? "Desconectando..." : "Desconectar"}
                          </button>
                        ) : repo.permission_status === "disconnected" ? (
                          <button
                            className={buttonClass("secondary")} style={{ ...btnSecondary, padding: "5px 9px", fontSize: 11, opacity: githubLoading ? 0.6 : 1 }}
                            onClick={() => handleReconnectRepository(repo)}
                            disabled={githubLoading}
                          >
                            {githubRepositoryActionId === repo.id ? "Reconectando..." : "Reconectar"}
                          </button>
                        ) : (
                          <button
                            className={buttonClass("secondary")} style={{ ...btnSecondary, padding: "5px 9px", fontSize: 11, opacity: githubLoading ? 0.6 : 1 }}
                            onClick={handleStartGitHubConnection}
                            disabled={githubLoading}
                          >
                            Reautorizar
                          </button>
                        )}
                        </>)}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </section>
          )}


          <section style={sectionStyle}>
            <h2 style={sectionTitle}>Status do projeto</h2>
            {somenteLeitura ? (
              <Chip tone="green" dot>{project.is_delivered ? "Entregue" : "Em andamento"}</Chip>
            ) : (
              <button onClick={handleToggleDelivered} className={buttonClass(project.is_delivered ? "active" : "secondary")} style={project.is_delivered ? btnDeliveredActive : btnDelivered}>
                {project.is_delivered ? "✓ Marcado como entregue (desfazer)" : "Marcar como entregue"}
              </button>
            )}
          </section>

          <ModosTrabalhoSection
            projectId={id}
            project={project}
            onProjectUpdated={(updated) => setProject(updated)}
          />

          <GerentesSection projectId={id} />

          <OperacionaisSection
            projectId={id}
            operacionais={operacionais}
            onUpdated={setOperacionais}
          />

          {!somenteLeitura && (<>
          <section style={{ ...sectionStyle, padding: 16 }}>
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 14, flexWrap: "wrap" }}>
              <div style={{ flex: "1 1 220px" }}>
                <h2 style={{ ...sectionTitle, marginBottom: 3 }}>Subárea</h2>
                <span style={{ fontSize: 12, color: "var(--ds-muted)" }}>
                  Altera a lista e o destino das próximas exportações.
                </span>
              </div>
                <div style={{ display: "flex", alignItems: "center", gap: 8, flex: "0 1 auto", flexWrap: "wrap" }}>
                  <label
                    htmlFor="project-subarea"
                    style={{ position: "absolute", width: 1, height: 1, padding: 0, margin: -1, overflow: "hidden", clip: "rect(0, 0, 0, 0)", whiteSpace: "nowrap", border: 0 }}
                  >
                    Subárea do projeto
                  </label>
                  <select
                    id="project-subarea"
                    value={subareaDestino ?? project.subarea}
                    onChange={(event) => {
                      setSubareaDestino(event.target.value as Subarea);
                      setSubareaMsg(null);
                    }}
                    disabled={savingSubarea}
                    style={{ ...inputStyle, width: 130, minHeight: 38, background: "var(--ds-modal-bg)", cursor: "pointer" }}
                  >
                    <option value="dados">Tech</option>
                    <option value="dev">Produto</option>
                    {project.subarea === "pta" && <option value="pta">PTA</option>}
                  </select>
                  <button
                    type="button"
                    onClick={handleChangeSubarea}
                    disabled={savingSubarea || !subareaDestino || subareaDestino === project.subarea}
                    style={{
                      ...btnSecondary,
                      minHeight: 38,
                      opacity: savingSubarea || !subareaDestino || subareaDestino === project.subarea ? 0.5 : 1,
                      cursor: savingSubarea || !subareaDestino || subareaDestino === project.subarea ? "not-allowed" : "pointer",
                    }}
                  >
                    {savingSubarea ? "Salvando..." : "Salvar"}
                  </button>
                </div>
            </div>
            {subareaMsg && (
              <p role="status" style={{ margin: "8px 0 0", color: subareaMsg.ok ? "var(--ds-green)" : "var(--ds-red)", fontSize: 12 }}>
                {subareaMsg.text}
              </p>
            )}
          </section>

          <section style={{ ...sectionStyle, borderColor: "rgb(var(--ds-red-rgb) / 0.30)" }}>
            <h2 style={{ ...sectionTitle, color: "var(--ds-red)" }}>Zona perigosa</h2>
            <p style={{ fontSize: 13, color: "var(--ds-muted)", marginBottom: 14 }}>
              Excluir o projeto remove todas as ingestões, sprints e documentos. Esta ação é irreversível.
            </p>
            <button onClick={handleDeleteProject} className={buttonClass("danger")} style={btnDanger}>Excluir projeto</button>
          </section>
          </>)}
        </>
      )}

      <GitHubRepositoryPicker
        open={githubPickerOpen}
        projectName={project.name}
        repositories={githubCandidates}
        selected={githubSelected}
        selectedRepositories={githubSelectedCandidates}
        busy={githubLoading}
        preparing={githubPreparing}
        ready={Boolean(githubConnectionToken)}
        searching={githubSearching}
        error={githubError}
        manageUrl={githubManageUrl}
        repositoryScope={githubRepositoryScope}
        hasMore={githubHasMore}
        onSearch={handleSearchGitHubRepositories}
        onToggle={(repository) => {
          const repositoryId = repository.github_repository_id;
          setGithubSelected((current) => current.includes(repositoryId)
            ? current.filter((idSelecionado) => idSelecionado !== repositoryId)
            : [...current, repositoryId]);
          setGithubSelectedCandidates((current) => current.some((item) => item.github_repository_id === repositoryId)
            ? current.filter((item) => item.github_repository_id !== repositoryId)
            : [...current, repository]);
        }}
        onClose={() => {
          githubSearchRequestRef.current += 1;
          setGithubPickerOpen(false);
          setGithubCandidates([]);
          setGithubSelected([]);
          setGithubSelectedCandidates([]);
          setGithubConnectionToken("");
          setGithubManageUrl(null);
          setGithubRepositoryScope("unknown");
          setGithubHasMore(false);
          setGithubSearching(false);
          setGithubPreparing(false);
          setGithubError("");
        }}
        onRetry={handleStartGitHubConnection}
        onConfirm={handleConnectRepositories}
      />

      {/* ABA: ESCOPO */}
      {activeTab === "escopo" && (
        <EscopoTab
          projectId={id}
          funcionalidades={funcionalidades}
          // Sprint alvo nova vira sprint planejada no backend: recarrega a lista de sprints.
          onImported={(novas) => { setFuncionalidades((prev) => [...prev, ...novas]); refreshSprints(); }}
          onDeleted={(deletedId) => setFuncionalidades((prev) => prev.filter((f) => f.id !== deletedId))}
          onUpdated={(f) => { setFuncionalidades((prev) => prev.map((x) => (x.id === f.id ? f : x))); refreshSprints(); }}
          filtroInicial={escopoFiltro}
          docsContrato={docsContrato}
          onDocsContratoMudou={() => void recarregarContrato()}
          key={escopoFiltro ?? "todas"}
        />
      )}

      {/* MODAL Planning/Daily/Review */}
      {modal !== null && (
        <SprintDocModal
          open={modal !== null}
          onClose={() => setModal(null)}
          tipo={modal?.tipo ?? "daily"}
          projetoId={id}
          sprintNumero={modal?.sprintNumero ?? 1}
          initialCarryOver={carryOverPrefill}
          onSubmitted={async () => {
            await refreshAll();
            if (modal?.tipo === "review" && modal.sprintId) {
              setStatusModal({ sprintId: modal.sprintId, sprintNumero: modal.sprintNumero });
            }
          }}
        />
      )}

      {/* MODAL Planning — novo fluxo com correlação de funcionalidades */}
      {planningModal && (
        <PlanningModal
          open={planningModal !== null}
          onClose={() => setPlanningModal(null)}
          projetoId={id}
          sprintNumero={planningModal.sprint.numero}
          sprintId={planningModal.sprint.id}
          semana={(planningModal.sprint.plannings_count ?? (planningModal.sprint.tem_planning ? 1 : 0)) + 1}
          funcionalidades={funcionalidades}
          operacionais={operacionais}
          onSubmitted={async () => {
            setPlanningModal(null);
            await refreshAll();
          }}
        />
      )}

      {relatorioSprint !== null && project && (
        <RelatorioModal projectId={project.id} sprint={relatorioSprint} onClose={() => setRelatorioSprint(null)} />
      )}

      {/* MODAL Avaliação Semanal */}
      {avaliacaoModal && (
        <AvaliacaoSemanalModal
          sprintId={avaliacaoModal.sprintId}
          sprintNumero={avaliacaoModal.sprintNumero}
          modoTrabalho={project?.modo_trabalho ?? "ATRIBUICAO"}
          onClose={() => {
            setAvaliacaoModal(null);
            // O chip "Avaliação x/y" vem da listagem de sprints: sem recarregar,
            // ele ficava em 0/N mesmo depois de avaliar todo mundo.
            refreshSprints();
          }}
          onCompleted={() => {
            setSprints((prev) =>
              prev.map((s) =>
                s.id === avaliacaoModal.sprintId ? { ...s, avaliacao_completa_em: new Date().toISOString() } : s
              )
            );
            refreshSprints();
            if (project?.subarea === "dados") setRelatorioSprint(avaliacaoModal.sprintNumero);
          }}
        />
      )}

      {/* MODAL Doc Manual */}
      {manualModal !== null && (
        <ManualDocModal
          open={manualModal !== null}
          onClose={() => setManualModal(null)}
          projetoId={id}
          defaultSprintNumero={manualModal?.sprintNumero ?? null}
          onCreated={async () => {
            await refreshAll();
          }}
        />
      )}

      {/* MODAL Status Funcionalidades — abre após review */}
      {statusModal !== null && (
        <FuncionalidadesStatusModal
          open={statusModal !== null}
          onClose={() => setStatusModal(null)}
          sprintId={statusModal?.sprintId ?? ""}
          sprintNumero={statusModal?.sprintNumero ?? 1}
          onUpdated={() => { setStatusModal(null); listFuncionalidades(id).then(setFuncionalidades).catch(() => {}); }}
        />
      )}

      {/* MODAL Upload Livre */}
      {uploadModal !== null && (
        <UploadLivreModal
          open={uploadModal !== null}
          onClose={() => setUploadModal(null)}
          projetoId={id}
          sprintNumero={uploadModal?.sprintNumero ?? 1}
          onCompleted={async () => {
            await refreshAll();
          }}
        />
      )}

      {/* MODAL Retrospectiva */}
      {retroModal !== null && (
        <RetroModal
          open={retroModal !== null}
          onClose={() => setRetroModal(null)}
          projetoId={id}
          sprintNumero={retroModal?.sprintNumero ?? 1}
          onSubmitted={(doc) => {
            setDocs((prev) => [doc as unknown as GeneratedDoc, ...prev]);
            setRetroModal(null);
          }}
        />
      )}
    </div>
    </PapelNoProjeto>
  );
}

// ---------- styles ----------

const sectionStyle: React.CSSProperties = {
  background: "linear-gradient(180deg, var(--ds-card-top) 0%, var(--ds-card-bottom) 100%)",
  border: "1px solid var(--ds-inner-border)",
  borderRadius: 16,
  boxShadow: "inset 0 1px 0 rgb(var(--ds-accent-rgb) / 0.12), 0 12px 32px rgba(0,0,0,0.45)",
  padding: "24px 26px",
  marginBottom: 16,
};
const sectionTitle: React.CSSProperties = {
  fontFamily: "'Geist Mono', ui-monospace, monospace",
  fontSize: 11,
  fontWeight: 500,
  letterSpacing: "0.16em",
  textTransform: "uppercase",
  marginBottom: 16,
  color: "var(--ds-muted)",
};
const labelStyle: React.CSSProperties = {
  display: "block",
  fontFamily: "'Geist Mono', ui-monospace, monospace",
  fontSize: 11,
  fontWeight: 500,
  marginBottom: 8,
  color: "var(--ds-muted)",
  letterSpacing: "0.16em",
  textTransform: "uppercase",
};
const inputStyle: React.CSSProperties = {
  padding: "10px 14px",
  background: "var(--ds-inner)",
  border: "1px solid var(--ds-inner-border)",
  borderRadius: 10,
  fontSize: 14,
  width: "100%",
  outline: "none",
  color: "var(--ds-text)",
  boxSizing: "border-box",
  fontFamily: "inherit",
};
const btnPrimary: React.CSSProperties = buttonStyle("primary");
const btnSecondary: React.CSSProperties = buttonStyle("secondary");
const btnDanger: React.CSSProperties = buttonStyle("danger");
const markdownContainer: React.CSSProperties = {
  background: "var(--ds-inner)",
  border: "1px solid var(--ds-inner-border)",
  borderRadius: 10,
  padding: "20px 24px",
  lineHeight: 1.8,
  color: "var(--ds-text-2)",
};
const btnDelivered: React.CSSProperties = buttonStyle("secondary");
const btnDeliveredActive: React.CSSProperties = buttonStyle("active");
const alertBox: React.CSSProperties = {
  background: "rgb(var(--ds-red-rgb) / 0.10)",
  border: "1px solid rgb(var(--ds-red-rgb) / 0.30)",
  borderRadius: 12,
  padding: "16px 20px",
  marginBottom: 18,
};
const badgeChip: React.CSSProperties = {
  display: "inline-block",
  padding: "3px 9px",
  borderRadius: 6,
  fontSize: 11,
  fontWeight: 700,
};
