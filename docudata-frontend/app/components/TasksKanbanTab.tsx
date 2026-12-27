"use client";

import { useEffect, useRef, useState, useCallback } from "react";
import { useAtualizacaoAutomatica } from "../lib/useAtualizacaoAutomatica";
import ReactMarkdown from "react-markdown";
import TutorialBanner from "./TutorialBanner";
import PropostasMelhoria from "./PropostasMelhoria";
import { Button as DsButton, buttonClass, buttonStyle, Select as DsSelect, ErrorNotice, Chip } from "./ds";
import { useAuth, useSomenteLeitura } from "./AuthGuard";
import { ehDiretoria, podeGerir } from "../lib/cargos";
import { NIVEIS, rotuloNivel } from "../lib/regua";
import { nomeCurto } from "../lib/nome";
import { MaterialApoioEditor, MaterialApoioLeitura } from "./MaterialApoio";
import MoverCard from "./MoverCard";
import Avatar, { PessoaComFoto } from "./Avatar";
import ModoTrabalhoAviso from "./ModoTrabalhoAviso";
import {
  listTasksKanban,
  createTaskKanban,
  uploadTaskAnexo,
  patchTaskKanban,
  moverTaskKanban,
  reordenarTasks,
  deleteTaskKanban,
  listTaskTransicoesKanban,
  listTaskSugestoes,
  resolveTaskSugestao,
  overrideTravamentoTask,
  criarSolicitacaoTask,
  listSolicitacoesTask,
  resolverSolicitacaoTask,
  puxarTask,
  devolverTask,
  aprovarTask,
  rejeitarTask,
  reclassificarTask,
  definirNivelGerente,
  FRENTES,
  rotuloFrente,
  opinarNivelTask,
  getClassificadorTask,
  type ClassificadorClassificacao,
  type ClassificadorParecida,
  type SolicitacaoTask,
  type Subarea,
  type TaskKanbanResponse,
  type TaskTransicaoKanban,
  type TaskSugestaoResponse,
  type OperacionalResponse,
  type FuncionalidadeResponse,
  type SprintWithStatus,
} from "../lib/api";

interface Props {
  projectId: string;
  sprints: SprintWithStatus[];
  operacionais: OperacionalResponse[];
  funcionalidades: FuncionalidadeResponse[];
  modoTrabalho: "ATRIBUICAO" | "PULL";
  subarea?: Subarea;
}

type Coluna = "planejado" | "em_andamento" | "pendente_aprovacao" | "concluida";

const COLUNAS: { id: Coluna; label: string; color: string; bg: string }[] = [
  { id: "planejado", label: "Planejado", color: "var(--ds-muted)", bg: "rgb(var(--ds-fg-rgb) / 0.06)" },
  { id: "em_andamento", label: "Em andamento", color: "var(--ds-amber)", bg: "rgb(var(--ds-amber-rgb) / 0.10)" },
  { id: "pendente_aprovacao", label: "Pendente de aprovação", color: "var(--ds-violet)", bg: "rgb(var(--ds-violet-rgb) / 0.10)" },
  { id: "concluida", label: "Concluída", color: "var(--ds-green)", bg: "rgb(var(--ds-accent-rgb) / 0.12)" },
];

/** Quantas tasks concluídas aparecem antes do "+ N tasks concluídas" (protótipo 06). */
const CONCLUIDAS_VISIVEIS = 4;

const card: React.CSSProperties = {
  background: "var(--ds-inner)",
  border: "1px solid var(--ds-inner-border)",
  borderRadius: 12,
  padding: 16,
  cursor: "pointer",
  display: "flex",
  flexDirection: "column",
  gap: 12,
  textAlign: "left",
  width: "100%",
  fontFamily: "inherit",
};

const chip: React.CSSProperties = {
  display: "inline-flex",
  alignItems: "center",
  gap: 6,
  padding: "4px 10px",
  borderRadius: 999,
  fontSize: 12,
  fontWeight: 600,
  whiteSpace: "nowrap",
  border: "1px solid rgb(var(--ds-fg-rgb) / 0.08)",
};

const inputSt: React.CSSProperties = {
  padding: "10px 14px",
  border: "1px solid var(--ds-inner-border)",
  borderRadius: 10,
  fontSize: 14,
  color: "var(--ds-text)",
  background: "var(--ds-inner)",
  width: "100%",
  boxSizing: "border-box",
  fontFamily: "inherit",
};

const btnPrimary: React.CSSProperties = buttonStyle("primary");

const btnGhost: React.CSSProperties = buttonStyle("secondary", "sm");
const btnDanger: React.CSSProperties = buttonStyle("danger");
const btnActive: React.CSSProperties = buttonStyle("active");

// ---------------------------------------------------------------------------
// Modal centralizado de task, com botão para expandir a visualização

const painelOverlayStyle: React.CSSProperties = {
  position: "fixed", inset: 0, background: "rgba(0,0,0,0.35)",
  display: "flex", alignItems: "center", justifyContent: "center", zIndex: 1000,
};

function painelStyle(expandido: boolean): React.CSSProperties {
  return {
    position: "relative", background: "var(--ds-modal-bg)", borderRadius: 16, padding: "28px 32px",
    width: "100%", maxWidth: expandido ? "min(1000px, calc(100vw - 32px))" : 520,
    maxHeight: expandido ? "94vh" : "90vh", overflowY: "auto",
    boxShadow: "0 20px 60px rgba(0,0,0,0.18)",
    transition: "max-width 0.2s ease",
  };
}

function BotaoExpandirPainel({ expandido, onToggle }: { expandido: boolean; onToggle: () => void }) {
  return (
    <button
      type="button"
      onClick={onToggle}
      aria-label={expandido ? "Reduzir painel" : "Expandir painel"}
      title={expandido ? "Reduzir painel" : "Expandir painel"}
      style={{
        position: "absolute", top: 12, right: 16, background: "transparent",
        border: "1px solid rgb(var(--ds-fg-rgb) / 0.12)", borderRadius: 8, color: "var(--ds-muted)",
        width: 30, height: 30, cursor: "pointer", fontSize: 14, lineHeight: 1,
      }}
    >
      {expandido ? "⤡" : "⤢"}
    </button>
  );
}

// ---------------------------------------------------------------------------
// Modal Nova/Editar Task

interface TaskModalProps {
  mode: "create" | "edit";
  task?: TaskKanbanResponse;
  projectId: string;
  sprints: SprintWithStatus[];
  operacionais: OperacionalResponse[];
  funcionalidades: FuncionalidadeResponse[];
  defaultSprintId?: string;
  modoTrabalho: "ATRIBUICAO" | "PULL";
  onClose: () => void;
  onSaved: (t: TaskKanbanResponse, criada?: boolean) => void;
  /** Atualiza a task na lista sem fechar o modal (preserva edições não salvas). */
  onTaskUpdated?: (t: TaskKanbanResponse) => void;
  onReclassified?: () => void;
  onDeleted?: (id: string) => void;
}

/** Chip de pontos: amarelo enquanto o nível não foi confirmado, verde quando o classificador (ou o gerente) fechou. */
function estiloPontos(status?: string | null): React.CSSProperties {
  const pendente = status === "provisoria" || status === "em_revisao";
  return pendente
    ? { background: "rgb(var(--ds-amber-rgb) / 0.14)", color: "var(--ds-amber)" }
    : { background: "rgb(var(--ds-accent-rgb) / 0.14)", color: "var(--ds-green)" };
}

function tituloPontos(task: TaskKanbanResponse): string {
  const base = `${rotuloNivel(task.pontos)} · ${origemNivel(task.classificacao_status)}`;
  if (task.classificacao_status === "em_revisao") return `${rotuloNivel(task.pontos)} · em revisão${task.motivo_revisao ? `: ${task.motivo_revisao}` : ""}`;
  if (task.classificacao_status === "provisoria") return `${rotuloNivel(task.pontos)} · provisório: o classificador ainda não respondeu`;
  return base;
}

function origemNivel(status?: string | null): string {
  return status === "manual" ? "definido pelo gerente" : "definido pelo classificador";
}

const ROTULO_SINAL: Record<string, string> = {
  partes: "Partes", novidade: "Novidade", incerteza: "Incerteza",
  dependencia: "Dependência", tamanho: "Tamanho", risco: "Risco",
};

function PorQueNivel({ taskId }: { taskId: string }) {
  const [aberto, setAberto] = useState(false);
  const [carregando, setCarregando] = useState(false);
  const [erro, setErro] = useState("");
  const [classificacao, setClassificacao] = useState<ClassificadorClassificacao | null>(null);
  const [parecidas, setParecidas] = useState<ClassificadorParecida[]>([]);

  async function alternar() {
    const abrir = !aberto;
    setAberto(abrir);
    if (!abrir || classificacao) return;
    setCarregando(true);
    setErro("");
    try {
      const d = await getClassificadorTask(taskId);
      setClassificacao(d.classificacao);
      setParecidas(d.classificacao.parecidas ?? []);
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Erro ao buscar a classificação");
    } finally {
      setCarregando(false);
    }
  }

  const sinais = classificacao?.sinais ? Object.entries(classificacao.sinais) : [];
  return (
    <div>
      <button type="button" onClick={alternar} aria-expanded={aberto} className={buttonClass("secondary")} style={btnGhost}>
        {aberto ? "Ocultar justificativa" : "Por que esse nível?"}
      </button>
      {aberto && (
        <div style={{ marginTop: 10, fontSize: 12.5, color: "var(--ds-text-2)", lineHeight: 1.5, display: "flex", flexDirection: "column", gap: 10 }}>
          {carregando && <span style={{ color: "var(--ds-muted)" }}>Carregando…</span>}
          {erro && <span style={{ color: "var(--ds-red)" }}>{erro}</span>}
          {classificacao && (
            <>
              {classificacao.motivo_revisao && (
                <p style={{ margin: 0 }}><strong>Motivo da revisão:</strong> {classificacao.motivo_revisao}</p>
              )}
              <p style={{ margin: 0 }}>
                <strong>Justificativa:</strong> {classificacao.justificativa_geral || "o classificador não registrou justificativa para esta classificação."}
              </p>
              {sinais.length > 0 && (
                <div>
                  <strong>Sinais (nota de 0 a 2)</strong>
                  <ul style={{ margin: "4px 0 0", paddingLeft: 18 }}>
                    {sinais.map(([nome, s]) => (
                      <li key={nome}>
                        {ROTULO_SINAL[nome] ?? nome}: {s.nota}
                        {s.evidencia ? <span style={{ color: "var(--ds-muted)" }}> — “{s.evidencia}”</span> : <span style={{ color: "var(--ds-muted)" }}> — sem trecho que comprove</span>}
                      </li>
                    ))}
                  </ul>
                </div>
              )}
              {parecidas.length > 0 && (
                <div>
                  <strong>Tasks parecidas</strong>
                  <ul style={{ margin: "4px 0 0", paddingLeft: 18 }}>
                    {parecidas.map((p) => (
                      <li key={p.task_id}>{p.titulo ?? "task removida"} — nível {p.nivel_real}</li>
                    ))}
                  </ul>
                </div>
              )}
            </>
          )}
        </div>
      )}
    </div>
  );
}

function TaskModal({
  mode, task, projectId, sprints, operacionais, funcionalidades,
  defaultSprintId, modoTrabalho, onClose, onSaved, onTaskUpdated, onReclassified, onDeleted,
}: TaskModalProps) {
  const [expandido, setExpandido] = useState(false);
  const [titulo, setTitulo] = useState(task?.titulo ?? "");
  const [descricao, setDescricao] = useState(task?.descricao ?? "");
  const [material, setMaterial] = useState(task?.material_apoio ?? "");
  const [imagensPendentes, setImagensPendentes] = useState<File[]>([]);
  const auth = useAuth();
  const ehLider = auth?.cargo === "lider" || auth?.cargo === "owner";
  const ehGerente = podeGerir(auth?.cargo);
  const [nivelProprio, setNivelProprio] = useState(false);
  const [nivelGerente, setNivelGerente] = useState("");
  const [opiniao, setOpiniao] = useState("");
  const [faltando, setFaltando] = useState<string[]>([]);
  const [reclassificando, setReclassificando] = useState(false);
  const [frenteAtual, setFrenteAtual] = useState(task?.frente ?? "");
  const [frenteOrigem, setFrenteOrigem] = useState(task?.frente_definida_por ?? null);
  const [salvandoFrente, setSalvandoFrente] = useState(false);
  const [novoNivel, setNovoNivel] = useState("");
  const [mudandoNivel, setMudandoNivel] = useState(false);
  const [sprintId, setSprintId] = useState(task?.sprint_id ?? defaultSprintId ?? "");
  const [operacionalId, setOperacionalId] = useState(task?.operacional_id ?? "");
  const [funcId, setFuncId] = useState(task?.funcionalidade_id ?? "");
  const [bloqueado, setBloqueado] = useState(task?.bloqueado ?? false);
  const [motivoBloqueio, setMotivoBloqueio] = useState(task?.motivo_bloqueio ?? "");
  const [bloqueadoPor, setBloqueadoPor] = useState(task?.bloqueado_por ?? "");
  const [bloqueadoResolvidoPor, setBloqueadoResolvidoPor] = useState("");
  const jaEstavaBloqueadoManual = task?.bloqueado_manual ?? false;
  const eraBloqueioCliente = jaEstavaBloqueadoManual && task?.bloqueio_tipo === "cliente";
  const [bloqueioTipo, setBloqueioTipo] = useState<"interno" | "cliente">(
    task?.bloqueio_tipo === "cliente" ? "cliente" : "interno"
  );
  const [extra, setExtra] = useState(task?.extra ?? false);
  const [requerAprovacao, setRequerAprovacao] = useState(task?.requer_aprovacao ?? false);
  const [travadoOverridePor, setTravadoOverridePor] = useState("");
  const [overridingTravamento, setOverridingTravamento] = useState(false);
  const [checklist, setChecklist] = useState<{ texto: string; done: boolean }[]>(
    task?.checklist ?? []
  );
  const [novoItem, setNovoItem] = useState("");
  const [transicoes, setTransicoes] = useState<TaskTransicaoKanban[]>([]);
  const [loadingHist, setLoadingHist] = useState(false);
  const [showHist, setShowHist] = useState(false);
  const [saving, setSaving] = useState(false);
  const [err, setErr] = useState("");

  useEffect(() => {
    if (mode === "edit" && task && showHist) {
      setLoadingHist(true);
      listTaskTransicoesKanban(task.id)
        .then(setTransicoes)
        .catch(() => setTransicoes([]))
        .finally(() => setLoadingHist(false));
    }
  }, [showHist, task?.id, mode]);

  const tituloMudou = mode === "edit" && titulo !== (task?.titulo ?? "");
  const descricaoMudou = mode === "edit" && descricao !== (task?.descricao ?? "");
  const materialMudou = mode === "edit" && material.trim() !== (task?.material_apoio ?? "").trim();
  const checklistMudou = mode === "edit" && JSON.stringify(checklist.map((i) => [i.texto, i.done])) !== JSON.stringify((task?.checklist ?? []).map((i) => [i.texto, i.done]));
  const edicaoPendente = tituloMudou || descricaoMudou || checklistMudou;
  const textoMudou = tituloMudou || descricaoMudou
    || (mode === "edit" && JSON.stringify(checklist.map((i) => i.texto)) !== JSON.stringify((task?.checklist ?? []).map((i) => i.texto)));

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!titulo.trim()) { setErr("Título obrigatório."); return; }
    if (mode === "create" && !funcId) { setErr("Escolha a funcionalidade da task."); return; }
    if (mode === "create" && modoTrabalho !== "PULL" && !operacionalId) { setErr("Escolha o responsável da task."); return; }
    if (mode === "create" && nivelProprio && !nivelGerente) { setErr("Escolha o nível da task."); return; }
    if (jaEstavaBloqueadoManual && !eraBloqueioCliente && !bloqueado && !bloqueadoResolvidoPor) {
      setErr("Informe quem resolveu o bloqueio.");
      return;
    }
    setSaving(true);
    setErr("");
    setFaltando([]);
    const operacionalMudou = modoTrabalho !== "PULL" && operacionalId !== (task?.operacional_id ?? "");
    try {
      let saved: TaskKanbanResponse;
      if (mode === "create") {
        saved = await createTaskKanban({
          project_id: projectId,
          titulo: titulo.trim(),
          descricao: descricao.trim() || undefined,
          ...(ehGerente && material.trim() ? { material_apoio: material.trim() } : {}),
          sprint_id: sprintId || undefined,
          operacional_id: operacionalId || undefined,
          funcionalidade_id: funcId || undefined,
          extra,
          requer_aprovacao: requerAprovacao,
          checklist,
          ...(nivelProprio && nivelGerente
            ? { nivel_gerente: Number(nivelGerente) }
            : opiniao ? { opiniao_nivel: Number(opiniao) } : {}),
        });
      } else {
        // O backend trata qualquer diferença de texto como mudança de escopo
        // (null != ""), então titulo/descricao/checklist só vão no payload se
        // realmente mudaram em relação à task carregada.
        saved = await patchTaskKanban(task!.id, {
          ...(tituloMudou ? { titulo: titulo.trim() } : {}),
          ...(descricaoMudou ? { descricao: descricao.trim() } : {}),
          ...(materialMudou ? { material_apoio: material.trim() } : {}),
          ...(checklistMudou ? { checklist } : {}),
          sprint_id: sprintId || undefined,
          ...(operacionalMudou ? { operacional_id: operacionalId || null } : {}),
          funcionalidade_id: funcId || undefined,
          bloqueado,
          motivo_bloqueio: bloqueado ? motivoBloqueio.trim() || undefined : undefined,
          bloqueado_manual: bloqueado,
          bloqueio_tipo: bloqueado ? bloqueioTipo : undefined,
          bloqueado_por: (bloqueado && !jaEstavaBloqueadoManual) ? (bloqueadoPor.trim() || undefined) : undefined,
          bloqueado_resolvido_por: (!bloqueado && jaEstavaBloqueadoManual && !eraBloqueioCliente) ? bloqueadoResolvidoPor : undefined,
          extra,
          requer_aprovacao: requerAprovacao,
        });
      }
      if (mode === "create" && imagensPendentes.length > 0) {
        const falhas: string[] = [];
        for (const img of imagensPendentes) {
          try { await uploadTaskAnexo(saved.id, img); } catch (e) { falhas.push(`${img.name}: ${e instanceof Error ? e.message : "erro"}`); }
        }
        if (falhas.length > 0) {
          alert(`A task foi criada, mas ${falhas.length === 1 ? "1 imagem não subiu" : `${falhas.length} imagens não subiram`}:\n${falhas.join("\n")}\n\nAbra a task e use Editar para anexar de novo.`);
        }
      }
      onSaved(saved, mode === "create");
      onClose();
    } catch (e) {
      const f = (e as { status?: number; faltando?: string[] }).faltando;
      if (mode === "create" && (e as { status?: number }).status === 422 && Array.isArray(f)) {
        setFaltando(f);
        return;
      }
      const msg = e instanceof Error ? e.message : "Erro";
      setErr(msg);
    } finally {
      setSaving(false);
    }
  }

  async function handleMudarFrente(valor: string) {
    if (!task || !valor || valor === frenteAtual) return;
    setSalvandoFrente(true);
    setErr("");
    try {
      const atualizada = await patchTaskKanban(task.id, { frente: valor as (typeof FRENTES)[number]["value"] });
      setFrenteAtual(atualizada.frente ?? valor);
      setFrenteOrigem(atualizada.frente_definida_por ?? "gerente");
      onTaskUpdated?.(atualizada);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Erro ao mudar a frente");
    } finally {
      setSalvandoFrente(false);
    }
  }

  async function handleMudarNivel() {
    if (!task || !novoNivel) return;
    setMudandoNivel(true);
    setErr("");
    try {
      const atualizada = await definirNivelGerente(task.id, Number(novoNivel));
      onTaskUpdated?.(atualizada);
      setNovoNivel("");
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Erro ao mudar o nível");
    } finally {
      setMudandoNivel(false);
    }
  }

  async function handleReclassificar() {
    if (!task) return;
    setReclassificando(true);
    setErr("");
    try {
      await reclassificarTask(task.id);
      onReclassified?.();
      onClose();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Erro ao reclassificar");
    } finally {
      setReclassificando(false);
    }
  }

  async function handleDelete() {
    if (!task || !confirm(`Excluir "${task.titulo}"?`)) return;
    setSaving(true);
    try {
      await deleteTaskKanban(task.id);
      onDeleted?.(task.id);
      onClose();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Erro ao excluir");
      setSaving(false);
    }
  }

  async function handleOverrideTravamento() {
    if (!task) return;
    setOverridingTravamento(true);
    setErr("");
    try {
      const updated = await overrideTravamentoTask(task.id, travadoOverridePor.trim() || undefined);
      onSaved(updated);
      onClose();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Erro ao suprimir alerta");
    } finally {
      setOverridingTravamento(false);
    }
  }

  const [rejeitando, setRejeitando] = useState(false);
  const [motivoRejeicao, setMotivoRejeicao] = useState("");
  const [aprovando, setAprovando] = useState(false);

  async function handleAprovar() {
    if (!task) return;
    setAprovando(true);
    setErr("");
    try {
      const updated = await aprovarTask(task.id);
      onSaved(updated);
      onClose();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Erro ao aprovar");
    } finally {
      setAprovando(false);
    }
  }

  async function handleRejeitar() {
    if (!task || !motivoRejeicao.trim()) { setErr("Informe o motivo da rejeição."); return; }
    setAprovando(true);
    setErr("");
    try {
      const updated = await rejeitarTask(task.id, motivoRejeicao.trim());
      onSaved(updated);
      onClose();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Erro ao rejeitar");
    } finally {
      setAprovando(false);
    }
  }

  function addChecklistItem() {
    if (!novoItem.trim()) return;
    setChecklist((prev) => [...prev, { texto: novoItem.trim(), done: false }]);
    setNovoItem("");
  }

  return (
    <div style={painelOverlayStyle}
      onClick={(e) => { if (e.target === e.currentTarget) onClose(); }}
    >
      <div style={painelStyle(expandido)}>
        <BotaoExpandirPainel expandido={expandido} onToggle={() => setExpandido((v) => !v)} />
        <h3 style={{ fontSize: 20, fontWeight: 700, letterSpacing: "-0.02em", color: "var(--ds-white)", margin: "0 0 20px" }}>
          {mode === "create" ? "Nova task" : "Editar task"}
        </h3>

        <form onSubmit={handleSubmit} style={{ display: "flex", flexDirection: "column", gap: 14 }}>
          {faltando.length > 0 && (
            <ErrorNotice>
              <strong>O classificador precisa de mais detalhes</strong>
              <ul style={{ margin: "6px 0 0", paddingLeft: 18 }}>
                {faltando.map((f, i) => <li key={i}>{f}</li>)}
              </ul>
            </ErrorNotice>
          )}
          <div>
            <label style={labelSt}>Título *</label>
            <input value={titulo} onChange={(e) => setTitulo(e.target.value)} style={inputSt} required />
          </div>

          {mode === "edit" && task && (
            <p style={{ fontSize: 12.5, color: "var(--ds-text-2)", margin: 0 }}>
              nível {task.pontos} · {task.classificacao_status === "provisoria" ? "provisório" : task.classificacao_status === "em_revisao" ? "em revisão" : origemNivel(task.classificacao_status)}
            </p>
          )}

          {mode === "edit" && task && ehLider && task.classificacao_status !== "manual" && (
            <PorQueNivel taskId={task.id} />
          )}

          <div>
            <label htmlFor="task-descricao" style={labelSt}>Descrição</label>
            <textarea
              id="task-descricao"
              value={descricao}
              onChange={(e) => setDescricao(e.target.value)}
              rows={4}
              aria-describedby="task-descricao-ajuda"
              style={{ ...inputSt, resize: "vertical" }}
            />
            <p id="task-descricao-ajuda" style={{ fontSize: 12, color: "var(--ds-muted)", margin: "6px 0 0" }}>
              Descreva o que precisa ser feito, quais partes do sistema mexe e o que ainda não está claro. O nível é definido a partir disso.
            </p>
          </div>

          {ehGerente && (
            <MaterialApoioEditor
              taskId={mode === "edit" ? task!.id : null}
              texto={material}
              onTexto={setMaterial}
              pendentes={imagensPendentes}
              onPendentes={setImagensPendentes}
            />
          )}

          {/* Checklist */}
          <div>
            <label style={labelSt}>Checklist</label>
            {checklist.map((item, i) => (
              <div key={i} style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 6 }}>
                <input
                  type="checkbox"
                  checked={item.done}
                  onChange={(e) => {
                    const copy = [...checklist];
                    copy[i] = { ...copy[i], done: e.target.checked };
                    setChecklist(copy);
                  }}
                />
                <span style={{ flex: 1, fontSize: 13, color: item.done ? "var(--ds-muted)" : "var(--ds-text)", textDecoration: item.done ? "line-through" : "none" }}>
                  {item.texto}
                </span>
                <button
                  type="button"
                  onClick={() => setChecklist((prev) => prev.filter((_, j) => j !== i))}
                  style={{ background: "none", border: "none", cursor: "pointer", color: "var(--ds-red)", fontSize: 14, padding: 0 }}
                >
                  ×
                </button>
              </div>
            ))}
            <div style={{ display: "flex", gap: 8, marginTop: 4 }}>
              <input
                value={novoItem}
                onChange={(e) => setNovoItem(e.target.value)}
                onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); addChecklistItem(); } }}
                placeholder="Novo item..."
                style={{ ...inputSt, flex: 1 }}
              />
              <button type="button" onClick={addChecklistItem} className={buttonClass("secondary")} style={{ ...btnGhost, padding: "7px 12px" }}>+</button>
            </div>
          </div>

          {mode === "edit" && textoMudou && (
            <p role="status" style={{ fontSize: 12, color: "var(--ds-amber)", margin: 0 }}>
              Editar o texto não muda o nível. Se a task mudou de escopo, peça reclassificação a um líder.
            </p>
          )}

          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", gap: 14, padding: 14, border: "1px solid var(--ds-border)", borderRadius: 12, background: "rgb(var(--ds-fg-rgb) / 0.03)" }}>
          <div>
            <label style={labelSt} htmlFor="task-funcionalidade">Funcionalidade *</label>
            {funcionalidades.length === 0 ? (
              <p style={{ margin: 0, fontSize: 13, color: "var(--ds-amber)", lineHeight: 1.5 }}>
                Este projeto ainda não tem funcionalidades. Cadastre o escopo na aba Planejamento antes de criar tasks.
              </p>
            ) : (
              <select id="task-funcionalidade" required={mode === "create"} value={funcId} onChange={(e) => setFuncId(e.target.value)} style={inputSt}>
                {(mode === "create" || !task?.funcionalidade_id) && <option value="" disabled={mode === "create"}>{mode === "create" ? "Escolha a funcionalidade" : "Sem funcionalidade"}</option>}
                {funcionalidades.map((f) => (
                  <option key={f.id} value={f.id}>{f.id_funcional} — {f.titulo}</option>
                ))}
              </select>
            )}
          </div>

          <div>
            <label style={labelSt}>Sprint</label>
            <select value={sprintId} onChange={(e) => setSprintId(e.target.value)} style={inputSt}>
              <option value="">Sem sprint</option>
              {sprints.map((s) => (
                <option key={s.id} value={s.id}>Sprint {s.numero}</option>
              ))}
            </select>
          </div>

          {modoTrabalho === "PULL" ? (
            <div>
              <label style={labelSt}>Operacional</label>
              <p style={{ fontSize: 12, color: "var(--ds-muted)", margin: "4px 0 0", padding: "8px 10px", background: "var(--ds-inner)", borderRadius: 8 }}>
                {mode === "create" || !task?.operacional_id
                  ? "Atribuição via fila de puxar — não é definida manualmente em modo Pull."
                  : `Responsável atual: ${operacionais.find((o) => o.id === task.operacional_id)?.nome ?? "—"} (somente leitura em modo Pull).`}
              </p>
            </div>
          ) : (
            <div>
              <label style={labelSt} htmlFor="task-responsavel">{mode === "create" ? "Responsável *" : "Responsável"}</label>
              <select
                id="task-responsavel" value={operacionalId} required={mode === "create"} aria-describedby="task-responsavel-ajuda"
                onChange={(e) => setOperacionalId(e.target.value)} style={inputSt}
              >
                {mode === "create"
                  ? <option value="" disabled>Escolha quem vai fazer a task</option>
                  : <option value="">Sem responsável</option>}
                {operacionais.filter((o) => o.ativo).map((o) => (
                  <option key={o.id} value={o.id}>{o.nome}{o.papel ? ` — ${o.papel}` : ""}</option>
                ))}
              </select>
              <p id="task-responsavel-ajuda" style={{ fontSize: 12, lineHeight: 1.5, margin: "6px 0 0", color: operacionais.some((o) => o.ativo) ? "var(--ds-muted)" : "var(--ds-amber)" }}>
                {operacionais.some((o) => o.ativo)
                  ? "Neste projeto o modo é Atribuição: toda task precisa de um responsável, definido por você ao criar."
                  : "Este projeto não tem ninguém ativo no time. Cadastre as pessoas em Configurações do projeto antes de criar tasks."}
              </p>
            </div>
          )}

          </div>

          <div style={{ background: extra ? "rgb(var(--ds-accent-rgb) / 0.12)" : "var(--ds-inner)", border: `1px solid ${extra ? "rgb(var(--ds-accent-rgb) / 0.35)" : "var(--ds-inner-border)"}`, borderRadius: 8, padding: "10px 12px" }}>
            <label style={{ display: "flex", alignItems: "center", gap: 10, cursor: "pointer" }}>
              <input type="checkbox" checked={extra} onChange={(e) => setExtra(e.target.checked)} />
              <span style={{ fontSize: 13, fontWeight: 600, color: "var(--ds-text-2)" }}>Task extra</span>
            </label>
            <p style={{ fontSize: 11, color: "var(--ds-muted)", margin: "6px 0 0" }}>
              Trabalho concedido além do que a pessoa já tinha. Não entra no previsto
              da sprint e, se concluída antes do fechamento, vira bônus.
            </p>
          </div>

          <div style={{ background: requerAprovacao ? "rgb(var(--ds-violet-rgb) / 0.10)" : "var(--ds-inner)", border: `1px solid ${requerAprovacao ? "rgb(var(--ds-violet-rgb) / 0.30)" : "var(--ds-inner-border)"}`, borderRadius: 8, padding: "10px 12px" }}>
            <label style={{ display: "flex", alignItems: "center", gap: 10, cursor: "pointer" }}>
              <input type="checkbox" checked={requerAprovacao} onChange={(e) => setRequerAprovacao(e.target.checked)} />
              <span style={{ fontSize: 13, fontWeight: 600, color: "var(--ds-text-2)" }}>Requer aprovação do gerente</span>
            </label>
            <p style={{ fontSize: 11, color: "var(--ds-muted)", margin: "6px 0 0" }}>
              A task não pode ir direto de Em andamento pra Concluída — precisa passar por
              Pendente de aprovação primeiro.
            </p>
          </div>

          {mode === "create" && ehGerente && (
            <div>
              <label style={{ display: "flex", alignItems: "center", gap: 10, cursor: "pointer" }}>
                <input
                  id="task-nivel-proprio"
                  type="checkbox"
                  checked={nivelProprio}
                  onChange={(e) => { setNivelProprio(e.target.checked); if (!e.target.checked) setNivelGerente(""); }}
                />
                <span style={{ fontSize: 13, fontWeight: 600, color: "var(--ds-text-2)" }}>Definir o nível eu mesmo</span>
              </label>
              {nivelProprio && (
                <div style={{ marginTop: 8 }}>
                  <label htmlFor="task-nivel-gerente" style={labelSt}>Nível da task</label>
                  <DsSelect id="task-nivel-gerente" value={nivelGerente} onChange={(e) => setNivelGerente(e.target.value)}>
                    <option value="">escolha o nível</option>
                    {NIVEIS.map((n) => (
                      <option key={n} value={n}>{rotuloNivel(n)}</option>
                    ))}
                  </DsSelect>
                  <p style={{ fontSize: 12, color: "var(--ds-muted)", margin: "6px 0 0" }}>
                    O classificador não é consultado: o nível fica como você escolheu.
                  </p>
                </div>
              )}
            </div>
          )}

          {mode === "create" && !nivelProprio && (
            <div>
              <label htmlFor="task-opiniao" style={labelSt}>Sua opinião sobre o nível (opcional)</label>
              <DsSelect id="task-opiniao" value={opiniao} onChange={(e) => setOpiniao(e.target.value)}>
                <option value="">sem opinião</option>
                {NIVEIS.map((n) => (
                  <option key={n} value={n}>{rotuloNivel(n)}</option>
                ))}
              </DsSelect>
              <p style={{ fontSize: 12, color: "var(--ds-muted)", margin: "6px 0 0" }}>
                Não define o nível. É usada pelo classificador como mais uma referência.
              </p>
            </div>
          )}

          {mode === "edit" && task && ehLider && (
            task.nivel_travado_em ? (
              <p style={{ fontSize: 12, color: "var(--ds-muted)", margin: 0 }}>
                nível travado desde {new Date(task.nivel_travado_em).toLocaleDateString("pt-BR", { day: "2-digit", month: "2-digit" })}
              </p>
            ) : (
              task.classificacao_status !== "manual" && (
                <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                  <button type="button" onClick={handleReclassificar} disabled={reclassificando || saving || edicaoPendente} className={buttonClass("secondary")} style={btnGhost}>
                    {reclassificando ? "Reclassificando…" : "Reclassificar"}
                  </button>
                  {edicaoPendente && <span style={{ fontSize: 12, color: "var(--ds-muted)" }}>Salve antes de reclassificar</span>}
                </div>
              )
            )
          )}

          {mode === "edit" && task && ehGerente && (!task.nivel_travado_em || task.coluna_kanban === "planejado") && task.coluna_kanban !== "concluida" && (
            <div>
              <label htmlFor="task-mudar-nivel" style={labelSt}>Escolher o nível eu mesmo</label>
              <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                <DsSelect id="task-mudar-nivel" value={novoNivel} onChange={(e) => setNovoNivel(e.target.value)}>
                  <option value="">escolha o nível</option>
                  {NIVEIS.map((n) => (
                    <option key={n} value={n}>{rotuloNivel(n)}</option>
                  ))}
                </DsSelect>
                <button type="button" onClick={handleMudarNivel} disabled={!novoNivel || mudandoNivel || saving || edicaoPendente} className={buttonClass("secondary")} style={btnGhost}>
                  {mudandoNivel ? "Salvando…" : "Mudar nível"}
                </button>
              </div>
              {edicaoPendente && <p style={{ fontSize: 12, color: "var(--ds-muted)", margin: "6px 0 0" }}>Salve as edições antes de mudar o nível</p>}
            </div>
          )}

          {mode === "edit" && task && ehGerente && (
            <div>
              <label htmlFor="task-frente" style={labelSt}>Frente</label>
              <DsSelect
                id="task-frente"
                value={frenteAtual}
                disabled={salvandoFrente}
                aria-busy={salvandoFrente}
                onChange={(e) => handleMudarFrente(e.target.value)}
              >
                {!frenteAtual && <option value="" disabled>Identificando…</option>}
                {FRENTES.map((f) => (
                  <option key={f.value} value={f.value}>{f.label}</option>
                ))}
              </DsSelect>
              {frenteOrigem && (
                <p style={{ fontSize: 12, color: "var(--ds-muted)", margin: "6px 0 0" }}>
                  {frenteOrigem === "gerente" ? "definida pelo gerente" : "definida pela IA"}
                </p>
              )}
            </div>
          )}

          {mode === "edit" && (
            <>
              {/* Bloqueado */}
              <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                <input
                  type="checkbox"
                  id="bloqueado"
                  checked={bloqueado}
                  onChange={(e) => setBloqueado(e.target.checked)}
                />
                <label htmlFor="bloqueado" style={{ fontSize: 13, fontWeight: 600, color: "var(--ds-text-2)", cursor: "pointer" }}>
                  Bloqueada
                </label>
              </div>
              {bloqueado && (
                <>
                <div>
                  <label htmlFor="bloqueio-tipo" style={labelSt}>Tipo do bloqueio</label>
                  <select
                    id="bloqueio-tipo"
                    value={bloqueioTipo}
                    onChange={(e) => setBloqueioTipo(e.target.value as "interno" | "cliente")}
                    style={inputSt}
                  >
                    <option value="interno">Interno (equipe, acesso, outra task)</option>
                    <option value="cliente">Dependência do cliente</option>
                  </select>
                  {bloqueioTipo === "cliente" && (
                    <p style={{ fontSize: 12, color: "var(--ds-muted)", margin: "6px 0 0" }}>
                      Se a sprint fechar com a task ainda esperando o cliente, ela não conta na Entrega de ninguém e o relógio de atraso fica pausado.
                    </p>
                  )}
                </div>
                <div style={{ display: "grid", gridTemplateColumns: jaEstavaBloqueadoManual ? "1fr" : "1fr 1fr", gap: 10 }}>
                  <div>
                    <label style={labelSt}>Motivo do bloqueio</label>
                    <input
                      value={motivoBloqueio}
                      onChange={(e) => setMotivoBloqueio(e.target.value)}
                      placeholder="Descreva o bloqueio..."
                      style={inputSt}
                    />
                  </div>
                  {!jaEstavaBloqueadoManual && (
                    <div>
                      <label style={labelSt}>Quem bloqueou?</label>
                      <input
                        value={bloqueadoPor}
                        onChange={(e) => setBloqueadoPor(e.target.value)}
                        placeholder="Nome de quem bloqueou..."
                        style={inputSt}
                      />
                    </div>
                  )}
                </div>
                </>
              )}
              {jaEstavaBloqueadoManual && !eraBloqueioCliente && !bloqueado && (
                <div>
                  <label style={labelSt}>Quem resolveu? *</label>
                  <select
                    value={bloqueadoResolvidoPor}
                    onChange={(e) => setBloqueadoResolvidoPor(e.target.value)}
                    style={inputSt}
                    required
                  >
                    <option value="">Selecione...</option>
                    <option value="operacional">Operacional</option>
                    <option value="gerente">Gerente</option>
                  </select>
                </div>
              )}

              {/* Travamento automático — ALERT-03: alerta, nunca pontuação */}
              {task?.travado_automatico && !task?.travado_override && (
                <div style={{ background: "rgb(var(--ds-amber-rgb) / 0.10)", border: "1px solid rgb(var(--ds-amber-rgb) / 0.30)", borderRadius: 8, padding: 10 }}>
                  <p style={{ fontSize: 12, color: "var(--ds-amber)", margin: "0 0 8px", fontWeight: 600 }}>
                    ⏱ Task parada além do limiar esperado para {task.pontos} ponto(s)
                    (~{Math.round(task.pontos * 1.5)} dias).
                  </p>
                  <div style={{ display: "flex", gap: 8 }}>
                    <input
                      value={travadoOverridePor}
                      onChange={(e) => setTravadoOverridePor(e.target.value)}
                      placeholder="Seu nome (gerente)..."
                      style={{ ...inputSt, flex: 1 }}
                    />
                    <button
                      type="button"
                      onClick={handleOverrideTravamento}
                      disabled={overridingTravamento}
                      className={buttonClass("secondary")} style={{ ...btnGhost, opacity: overridingTravamento ? 0.6 : 1 }}
                    >
                      {overridingTravamento ? "Suprimindo..." : "Suprimir alerta"}
                    </button>
                  </div>
                </div>
              )}

              {task?.coluna_kanban === "pendente_aprovacao" && (
                <div style={{ background: "rgb(var(--ds-violet-rgb) / 0.10)", border: "1px solid rgb(var(--ds-violet-rgb) / 0.30)", borderRadius: 8, padding: 12 }}>
                  <p style={{ fontSize: 12, color: "var(--ds-violet)", margin: "0 0 10px", fontWeight: 600 }}>
                    Esta task está esperando aprovação.
                  </p>
                  {!rejeitando ? (
                    <div style={{ display: "flex", gap: 8 }}>
                      <button
                        type="button"
                        onClick={handleAprovar}
                        disabled={aprovando}
                        className={buttonClass("primary")} style={{ ...btnPrimary, opacity: aprovando ? 0.6 : 1 }}
                      >
                        {aprovando ? "Aprovando..." : "Aprovar"}
                      </button>
                      <button
                        type="button"
                        onClick={() => setRejeitando(true)}
                        disabled={aprovando}
                        className={buttonClass("secondary")} style={btnGhost}
                      >
                        Rejeitar
                      </button>
                    </div>
                  ) : (
                    <div>
                      <label style={labelSt}>Motivo da rejeição *</label>
                      <textarea
                        value={motivoRejeicao}
                        onChange={(e) => setMotivoRejeicao(e.target.value)}
                        rows={2}
                        placeholder="O que precisa ser corrigido?"
                        style={{ ...inputSt, resize: "vertical", marginBottom: 8 }}
                      />
                      <div style={{ display: "flex", gap: 8 }}>
                        <button
                          type="button"
                          onClick={handleRejeitar}
                          disabled={aprovando}
                          className={buttonClass("danger")} style={{ ...btnDanger, opacity: aprovando ? 0.6 : 1 }}
                        >
                          {aprovando ? "Rejeitando..." : "Confirmar rejeição"}
                        </button>
                        <button type="button" onClick={() => setRejeitando(false)} disabled={aprovando} className={buttonClass("secondary")} style={btnGhost}>
                          Cancelar
                        </button>
                      </div>
                    </div>
                  )}
                </div>
              )}

              {/* Histórico */}
              <div>
                <button
                  type="button"
                  onClick={() => setShowHist((v) => !v)}
                  style={{ background: "none", border: "none", fontSize: 12, color: "var(--ds-muted)", cursor: "pointer", textDecoration: "underline", padding: 0 }}
                >
                  {showHist ? "Ocultar histórico" : "Ver histórico de transições"}
                </button>
                {showHist && (
                  <div style={{ marginTop: 10 }}>
                    {loadingHist ? (
                      <p style={{ fontSize: 12, color: "var(--ds-muted)" }}>Carregando...</p>
                    ) : transicoes.length === 0 ? (
                      <p style={{ fontSize: 12, color: "var(--ds-muted)" }}>Sem transições registradas.</p>
                    ) : (
                      <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 11 }}>
                        <thead>
                          <tr style={{ color: "var(--ds-muted)" }}>
                            <th style={{ textAlign: "left", padding: "4px 6px" }}>Campo</th>
                            <th style={{ textAlign: "left", padding: "4px 6px" }}>De → Para</th>
                            <th style={{ textAlign: "left", padding: "4px 6px" }}>Quem</th>
                            <th style={{ textAlign: "left", padding: "4px 6px" }}>Quando</th>
                            <th style={{ textAlign: "left", padding: "4px 6px" }}>Tempo anterior</th>
                          </tr>
                        </thead>
                        <tbody>
                          {transicoes.map((t) => {
                            const resolverValor = (v: string | null | undefined) => {
                              if (t.campo !== "operacional_id") return v ?? "—";
                              if (!v) return "—";
                              return operacionais.find((o) => o.id === v)?.nome ?? v;
                            };
                            return (
                            <tr key={t.id} style={{ borderTop: "1px solid rgb(var(--ds-fg-rgb) / 0.08)" }}>
                              <td style={{ padding: "4px 6px", color: "var(--ds-text-2)" }}>{t.campo}</td>
                              <td style={{ padding: "4px 6px", color: "var(--ds-text)" }}>{resolverValor(t.de)} → {resolverValor(t.para)}</td>
                              <td style={{ padding: "4px 6px", color: "var(--ds-text-2)" }}>{t.autor ?? "—"}</td>
                              <td style={{ padding: "4px 6px", color: "var(--ds-muted)" }}>
                                {t.timestamp ? new Date(t.timestamp).toLocaleString("pt-BR") : "—"}
                              </td>
                              <td style={{ padding: "4px 6px", color: "var(--ds-muted)" }}>
                                {t.duracao_fase_anterior_segundos != null
                                  ? formatDuration(t.duracao_fase_anterior_segundos)
                                  : "—"}
                              </td>
                            </tr>
                            );
                          })}
                        </tbody>
                      </table>
                    )}
                  </div>
                )}
              </div>
            </>
          )}

          {err && <p style={{ fontSize: 12, color: "var(--ds-red)", margin: 0 }}>{err}</p>}

          <div style={{ display: "flex", flexWrap: "wrap", gap: 10, justifyContent: "space-between", marginTop: 4 }}>
            {mode === "edit" && (
              <button type="button" onClick={handleDelete} disabled={saving}
                style={{ background: "none", border: "none", fontSize: 12, color: "var(--ds-red)", cursor: "pointer", padding: 0, textDecoration: "underline" }}>
                Excluir
              </button>
            )}
            <div style={{ display: "flex", gap: 10, marginLeft: "auto" }}>
              <button type="button" onClick={onClose} className={buttonClass("secondary")} style={btnGhost}>Cancelar</button>
              <button type="submit" disabled={saving} className={buttonClass("primary")} style={{ ...btnPrimary, opacity: saving ? 0.6 : 1 }}>
                {saving ? (mode === "create" ? "Classificando…" : "Salvando…") : mode === "create" ? "Criar" : "Salvar"}
              </button>
            </div>
          </div>
        </form>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Modal de visualização — usado por operacionais: só leitura, exceto o
// checklist (cada marcação salva na hora, sem botão de Salvar separado).

function TaskViewModal({
  task, sprints, funcionalidades, operacionais, onClose, onSaved, modoTrabalho, meuOperacionalId, onEditar, onReclassified,
}: {
  task: TaskKanbanResponse;
  sprints: SprintWithStatus[];
  funcionalidades: FuncionalidadeResponse[];
  operacionais: OperacionalResponse[];
  onClose: () => void;
  onSaved: (t: TaskKanbanResponse) => void;
  modoTrabalho: "ATRIBUICAO" | "PULL";
  meuOperacionalId: string | null;
  /** Só gerente/líder: quando presente, mostra o botão "Editar task" e esconde as ações de operacional. */
  onEditar?: () => void;
  /** Chamado depois de reclassificar com sucesso (recarrega a lista e fecha). */
  onReclassified?: () => void;
}) {
  const [expandido, setExpandido] = useState(false);
  const auth = useAuth();
  const ehLider = auth?.cargo === "lider" || auth?.cargo === "owner";
  const somenteLeitura = useSomenteLeitura();
  const [checklist, setChecklist] = useState(task.checklist);
  const [saving, setSaving] = useState(false);
  const [err, setErr] = useState("");
  const [reclassificando, setReclassificando] = useState(false);
  const precisaReclassificar = !!onEditar && ehLider && !task.nivel_travado_em
    && (task.classificacao_status === "provisoria" || task.classificacao_status === "em_revisao");

  async function reclassificar() {
    setReclassificando(true);
    setErr("");
    try {
      await reclassificarTask(task.id);
      onReclassified?.();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Erro ao reclassificar");
    } finally {
      setReclassificando(false);
    }
  }

  const sprint = sprints.find((s) => s.id === task.sprint_id);
  const funcionalidade = funcionalidades.find((f) => f.id === task.funcionalidade_id);
  const done = checklist.filter((i) => i.done).length;

  async function toggleItem(i: number) {
    const anterior = checklist;
    const atualizado = checklist.map((item, j) => (j === i ? { ...item, done: !item.done } : item));
    setChecklist(atualizado);
    setSaving(true);
    setErr("");
    try {
      const saved = await patchTaskKanban(task.id, { checklist: atualizado });
      onSaved(saved);
    } catch (e) {
      setChecklist(anterior);
      setErr(e instanceof Error ? e.message : "Erro ao salvar checklist");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div style={painelOverlayStyle}
      onClick={(e) => { if (e.target === e.currentTarget) onClose(); }}
    >
      <div style={painelStyle(expandido)}>
        <BotaoExpandirPainel expandido={expandido} onToggle={() => setExpandido((v) => !v)} />
        <div style={{ display: "flex", gap: 6, flexWrap: "wrap", marginBottom: 12 }}>
          <span style={{ ...chip, background: "rgb(var(--ds-fg-rgb) / 0.07)", color: "var(--ds-text-2)" }}>{labelForColuna(task.coluna_kanban)}</span>
          <span style={{ ...chip, ...estiloPontos(task.classificacao_status) }} title={tituloPontos(task)}>{task.pontos}pt</span>
          {sprint && <span style={{ ...chip, background: "rgb(var(--ds-violet-rgb) / 0.10)", color: "var(--ds-violet)" }}>Sprint {sprint.numero}</span>}
          {task.extra && <span style={{ ...chip, background: "rgb(var(--ds-accent-rgb) / 0.12)", color: "var(--ds-green)" }}>+ extra</span>}
          {task.bloqueado && (
            <span style={{ ...chip, background: "rgb(var(--ds-red-rgb) / 0.10)", color: "var(--ds-red)" }}>
              {task.bloqueio_tipo === "cliente" ? "Aguardando cliente" : "Bloqueada"}{task.motivo_bloqueio ? `: ${task.motivo_bloqueio}` : ""}
            </span>
          )}
        </div>

        <h3 style={{ fontSize: 20, fontWeight: 700, letterSpacing: "-0.02em", color: "var(--ds-white)", margin: "0 0 14px" }}>{task.titulo}</h3>

        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(150px, 1fr))", gap: 14, padding: 14, margin: "0 0 20px", border: "1px solid var(--ds-border)", borderRadius: 12, background: "rgb(var(--ds-fg-rgb) / 0.03)" }}>
          {[
            ["Responsável", task.operacional_id ? (operacionais.find((o) => o.id === task.operacional_id)?.nome ?? "—") : "Sem responsável"],
            ["Funcionalidade", funcionalidade ? `${funcionalidade.id_funcional} — ${funcionalidade.titulo}` : "—"],
            ["Sprint", sprint ? `Sprint ${sprint.numero}` : "—"],
            ["Pontos", String(task.pontos)],
          ].map(([rotulo, valor]) => (
            <div key={rotulo} style={{ minWidth: 0 }}>
              <div style={{ ...labelSt, marginBottom: 4 }}>{rotulo}</div>
              <div style={{ fontSize: 13, color: "var(--ds-text)", overflowWrap: "anywhere" }}>{valor}</div>
            </div>
          ))}
        </div>

        {task.descricao && (
          <div style={{ fontSize: 13, color: "var(--ds-text-2)", lineHeight: 1.6, marginBottom: 20 }}>
            <ReactMarkdown>{task.descricao}</ReactMarkdown>
          </div>
        )}

        <MaterialApoioLeitura taskId={task.id} texto={task.material_apoio} />

        <div>
          <label style={labelSt}>Checklist{checklist.length > 0 ? ` (${done}/${checklist.length})` : ""}</label>
          {checklist.length === 0 ? (
            <p style={{ fontSize: 13, color: "var(--ds-muted)", margin: 0 }}>Sem itens de checklist nesta task.</p>
          ) : (
            checklist.map((item, i) => (
              <label key={i} style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 6, cursor: "pointer" }}>
                <input type="checkbox" checked={item.done} disabled={saving || somenteLeitura} onChange={() => toggleItem(i)} />
                <span style={{ flex: 1, fontSize: 13, color: item.done ? "var(--ds-muted)" : "var(--ds-text)", textDecoration: item.done ? "line-through" : "none" }}>
                  {item.texto}
                </span>
              </label>
            ))
          )}
        </div>

        {err && <p style={{ fontSize: 12, color: "var(--ds-red)", marginTop: 10 }}>{err}</p>}

        {precisaReclassificar && (
          <div style={{ marginTop: 16, display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
            <button type="button" onClick={reclassificar} disabled={reclassificando} className={buttonClass("secondary")} style={btnGhost}>
              {reclassificando ? "Reclassificando…" : "Reclassificar"}
            </button>
            <span style={{ fontSize: 12, color: "var(--ds-muted)" }}>O nível desta task ainda não foi confirmado pelo classificador.</span>
          </div>
        )}

        {(onEditar || somenteLeitura) && task.classificacao_status === "em_revisao" && (
          <p style={{ fontSize: 12.5, color: "var(--ds-amber)", margin: "10px 0 0", lineHeight: 1.5 }}>
            <strong>Em revisão:</strong> {task.motivo_revisao || "motivo não registrado."}
          </p>
        )}
        {(onEditar || somenteLeitura) && task.classificacao_status === "provisoria" && (
          <p style={{ fontSize: 12.5, color: "var(--ds-amber)", margin: "10px 0 0", lineHeight: 1.5 }}>
            <strong>Provisório:</strong> o classificador não respondeu. O sistema tenta de novo a cada 10 minutos.
          </p>
        )}

        {((onEditar && ehLider) || ehDiretoria(auth?.cargo)) && task.classificacao_status !== "manual" && (
          <div style={{ marginTop: 12 }}><PorQueNivel taskId={task.id} /></div>
        )}

        {!onEditar && !somenteLeitura && modoTrabalho === "PULL" && !task.operacional_id && (
          <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "flex-end", marginTop: 12 }}>
            <button
              type="button"
              onClick={async () => {
                const atualizada = await puxarTask(task.id);
                onSaved(atualizada);
              }}
              className={buttonClass("primary")} style={btnPrimary}
            >
              Puxar esta task
            </button>
          </div>
        )}
        {/* Task em Pendente de aprovação só sai via Aprovar/Rejeitar (o backend
            devolve 409 em /devolver) — esconder o botão evita oferecer uma ação
            que só pode dar erro. */}
        {!onEditar && !somenteLeitura && modoTrabalho === "PULL" && task.coluna_kanban !== "pendente_aprovacao" && task.operacional_id && (meuOperacionalId === task.operacional_id) && (
          <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "flex-end", marginTop: 12 }}>
            <button
              type="button"
              onClick={async () => {
                const atualizada = await devolverTask(task.id);
                onSaved(atualizada);
              }}
              className={buttonClass("danger")} style={btnDanger}
            >
              Devolver à fila
            </button>
          </div>
        )}

        <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "flex-end", gap: 10, marginTop: 20 }}>
          {onEditar && <button type="button" onClick={onEditar} className={buttonClass("secondary")} style={btnGhost}>Editar task</button>}
          <button type="button" onClick={onClose} className={buttonClass("primary")} style={btnPrimary}>Fechar</button>
        </div>
      </div>
    </div>
  );
}

function modoPendingMove(m: { de: string; para: string }): "mover" | "aprovar" | "rejeitar" {
  if (m.de !== "pendente_aprovacao") return "mover";
  return m.para === "concluida" ? "aprovar" : "rejeitar";
}

function labelForColuna(c: string): string {
  return COLUNAS.find((col) => col.id === c)?.label ?? c;
}

// ---------------------------------------------------------------------------
// Modal de confirmação de transição — usado pelo drag-and-drop e pelo aceite
// do banner de sugestão da IA. Cancelar não chama nenhuma API.

function ConfirmTransicaoModal({
  taskTitulo, de, para, onConfirm, onCancel, confirming, motivo, onMotivoChange, modo = "mover",
}: {
  taskTitulo: string;
  de: string;
  para: string;
  onConfirm: () => void;
  onCancel: () => void;
  confirming: boolean;
  motivo?: string;
  onMotivoChange?: (v: string) => void;
  // Saída de pendente_aprovacao não é um "mover": vira aprovação (-> concluida)
  // ou rejeição (volta pra planejado, motivo obrigatório).
  modo?: "mover" | "aprovar" | "rejeitar";
}) {
  // Reabertura (TRANS-03): concluida -> em_andamento aceita um motivo opcional.
  const isReabertura = modo === "mover" && de === "concluida" && para === "em_andamento";
  const isRejeicao = modo === "rejeitar";
  const semMotivo = isRejeicao && !(motivo ?? "").trim();

  return (
    <div style={{
      position: "fixed", inset: 0, background: "rgba(0,0,0,0.35)",
      display: "flex", alignItems: "center", justifyContent: "center", zIndex: 1000,
    }}
      onClick={(e) => { if (e.target === e.currentTarget) onCancel(); }}
    >
      <div style={{
        background: "var(--ds-modal-bg)", borderRadius: 16, padding: "28px 32px",
        width: "100%", maxWidth: 420,
        boxShadow: "0 20px 60px rgba(0,0,0,0.18)",
      }}>
        <h3 style={{ fontSize: 17, fontWeight: 800, color: "var(--ds-text)", margin: "0 0 14px" }}>
          {modo === "aprovar" ? "Aprovar task" : isRejeicao ? "Rejeitar task" : "Confirmar mudança de status"}
        </h3>
        <p style={{ fontSize: 14, color: "var(--ds-text-2)", margin: "0 0 20px", lineHeight: 1.5 }}>
          {modo === "aprovar" ? (
            <>Aprovar <strong>{taskTitulo}</strong> e mover para <strong>{labelForColuna("concluida")}</strong>?</>
          ) : isRejeicao ? (
            <>Rejeitar <strong>{taskTitulo}</strong>? Ela volta para <strong>{labelForColuna("planejado")}</strong> sem responsável, e o operacional recebe o motivo.</>
          ) : (
            <>Mover <strong>{taskTitulo}</strong> de <strong>{labelForColuna(de)}</strong> para{" "}
            <strong>{labelForColuna(para)}</strong>?</>
          )}
        </p>
        {isRejeicao && onMotivoChange && (
          <div style={{ marginBottom: 20 }}>
            <label style={labelSt}>Motivo da rejeição</label>
            <textarea
              value={motivo ?? ""}
              onChange={(e) => onMotivoChange(e.target.value)}
              rows={3}
              placeholder="O que precisa ser ajustado?"
              style={{ ...inputSt, resize: "vertical" }}
              autoFocus
            />
          </div>
        )}
        {isReabertura && onMotivoChange && (
          <div style={{ marginBottom: 20 }}>
            <label style={labelSt}>Motivo da reabertura (opcional)</label>
            <textarea
              value={motivo ?? ""}
              onChange={(e) => onMotivoChange(e.target.value)}
              rows={2}
              placeholder="Por que essa task voltou para Em andamento?"
              style={{ ...inputSt, resize: "vertical" }}
            />
          </div>
        )}
        <div style={{ display: "flex", gap: 10, justifyContent: "flex-end" }}>
          <button type="button" onClick={onCancel} disabled={confirming} className={buttonClass("secondary")} style={btnGhost}>
            Cancelar
          </button>
          <button
            type="button"
            onClick={onConfirm}
            disabled={confirming || semMotivo}
            className={buttonClass("primary")} style={{ ...btnPrimary, opacity: confirming || semMotivo ? 0.6 : 1 }}
          >
            {modo === "aprovar"
              ? (confirming ? "Aprovando…" : "Aprovar")
              : isRejeicao
                ? (confirming ? "Rejeitando…" : "Rejeitar")
                : (confirming ? "Movendo…" : "Confirmar")}
          </button>
        </div>
      </div>
    </div>
  );
}

const labelSt: React.CSSProperties = {
  display: "block",
  fontSize: 11,
  fontWeight: 700,
  color: "var(--ds-muted)",
  letterSpacing: "0.06em",
  textTransform: "uppercase",
  marginBottom: 4,
};

function formatDuration(sec: number): string {
  if (sec < 60) return `${sec}s`;
  if (sec < 3600) return `${Math.round(sec / 60)}min`;
  const h = Math.floor(sec / 3600);
  const m = Math.round((sec % 3600) / 60);
  return m > 0 ? `${h}h ${m}min` : `${h}h`;
}

// ---------------------------------------------------------------------------
// Task card

function TaskCard({
  task, operacionais, arrastavel, onDragStart, onDragEnd, onClick, prioridade, soltarAqui, soltarAbaixo, onDragOverCard,
}: {
  task: TaskKanbanResponse;
  arrastavel: boolean;
  operacionais: OperacionalResponse[];
  onDragStart: () => void;
  onDragEnd: () => void;
  onClick: () => void;
  /** Posição no backlog (Planejado): 1 é a mais prioritária. */
  prioridade?: number;
  /** Marca onde o card arrastado vai entrar (acima deste). */
  soltarAqui?: boolean;
  /** Último card: a task arrastada vai para o fim do backlog. */
  soltarAbaixo?: boolean;
  onDragOverCard?: (e: React.DragEvent) => void;
}) {
  const op = operacionais.find((o) => o.id === task.operacional_id);
  const done = task.checklist.filter((i) => i.done).length;
  const total = task.checklist.length;

  return (
    <button
      type="button"
      draggable={arrastavel}
      onDragStart={onDragStart}
      onDragEnd={onDragEnd}
      onDragOver={onDragOverCard}
      onClick={onClick}
      className="ds-task-card"
      style={{
        ...card,
        ...(task.bloqueado ? { borderColor: "rgb(var(--ds-red-rgb) / 0.30)", background: "rgb(var(--ds-red-rgb) / 0.06)" } : null),
        ...(soltarAqui ? { boxShadow: "0 -3px 0 0 var(--ds-green)" } : soltarAbaixo ? { boxShadow: "0 3px 0 0 var(--ds-green)" } : null),
      }}
    >
      <span style={{ fontSize: 14, fontWeight: 600, color: "var(--ds-white)", lineHeight: 1.35 }}>
        {prioridade !== undefined && (
          <span title="Prioridade no backlog: arraste para mudar" style={{ fontFamily: "'Geist Mono', monospace", fontSize: 11, fontWeight: 600, color: "var(--ds-muted)", marginRight: 6 }}>#{prioridade}</span>
        )}
        {task.titulo}
      </span>

      <span style={{ display: "flex", gap: 6, flexWrap: "wrap", alignItems: "center" }}>
        <span style={{ ...chip, ...estiloPontos(task.classificacao_status) }} title={tituloPontos(task)}>{task.pontos}pt</span>

        {task.classificacao_status === "manual" && <Chip tone="green">nível do gerente</Chip>}

        {task.frente && <Chip>{rotuloFrente(task.frente)}</Chip>}

        {op && (
          <span style={{ ...chip, background: "rgb(var(--ds-violet-rgb) / 0.14)", color: "var(--ds-violet)", borderColor: "rgb(var(--ds-violet-rgb) / 0.3)" }} title={op.nome}><span style={{ display: "inline-flex", alignItems: "center", gap: 5 }}><Avatar nome={op.nome} size={16} />{nomeCurto(op.nome)}</span></span>
        )}

        {/* Fora da fila, task sem dono é anomalia (ninguém recebe o crédito): tem que aparecer. */}
        {!task.operacional_id && task.coluna_kanban !== "planejado" && (
          <span style={{ ...chip, background: "rgb(var(--ds-amber-rgb) / 0.10)", color: "var(--ds-amber)", borderColor: "rgb(var(--ds-amber-rgb) / 0.30)" }}>Sem responsável</span>
        )}

        {task.extra && (
          <span style={{ ...chip, background: "rgb(var(--ds-accent-rgb) / 0.12)", color: "var(--ds-green)", borderColor: "rgb(var(--ds-accent-rgb) / 0.35)" }}>+ extra</span>
        )}

        {task.inovacao && <Chip tone="green">inovação</Chip>}

        {task.bloqueado && (
          <span style={{ ...chip, background: "rgb(var(--ds-red-rgb) / 0.10)", color: "var(--ds-red)", borderColor: "rgb(var(--ds-red-rgb) / 0.30)" }}>{task.bloqueio_tipo === "cliente" ? "Aguardando cliente" : "Bloqueada"}</span>
        )}

        {task.travado_automatico && !task.travado_override && (
          <span style={{ ...chip, background: "rgb(var(--ds-amber-rgb) / 0.10)", color: "var(--ds-amber)", borderColor: "rgb(var(--ds-amber-rgb) / 0.30)" }}>Travada</span>
        )}

        {total > 0 && (
          <span style={{
            ...chip,
            background: done === total ? "rgb(var(--ds-accent-rgb) / 0.12)" : "rgb(var(--ds-fg-rgb) / 0.05)",
            color: done === total ? "var(--ds-green)" : "var(--ds-muted)",
            borderColor: done === total ? "rgb(var(--ds-accent-rgb) / 0.35)" : "rgb(var(--ds-fg-rgb) / 0.08)",
          }}>
            {done}/{total} ✓
          </span>
        )}
      </span>
    </button>
  );
}

// ---------------------------------------------------------------------------
// Main component

/** Container rolável mais próximo (a página do app rola dentro de um elemento, não na janela). */
function ancestralRolavel(el: HTMLElement | null): HTMLElement | null {
  for (let n = el?.parentElement ?? null; n; n = n.parentElement) {
    const o = getComputedStyle(n).overflowY;
    if ((o === "auto" || o === "scroll") && n.scrollHeight > n.clientHeight) return n;
  }
  return null;
}

/** Enquanto um card é arrastado, rola a tela quando o ponteiro chega perto da borda de cima ou de baixo
 * (o arrasto nativo não faz isso de forma confiável e as outras colunas ficam fora de vista). */
function useAutoScrollDuranteArrasto(ativo: boolean, ref: React.RefObject<HTMLElement | null>) {
  useEffect(() => {
    if (!ativo) return;
    const MARGEM = 110;
    const VEL_MAX = 26;
    let y = -1;
    let raf = 0;
    const onOver = (e: DragEvent) => { y = e.clientY; };
    const passo = () => {
      const alvo = ancestralRolavel(ref.current);
      const topo = alvo ? alvo.getBoundingClientRect().top : 0;
      const base = alvo ? alvo.getBoundingClientRect().bottom : window.innerHeight;
      if (y >= 0) {
        let dy = 0;
        if (y < topo + MARGEM) dy = -Math.ceil(VEL_MAX * Math.min(1, (topo + MARGEM - y) / MARGEM));
        else if (y > base - MARGEM) dy = Math.ceil(VEL_MAX * Math.min(1, (y - (base - MARGEM)) / MARGEM));
        if (dy !== 0) (alvo ?? document.scrollingElement)?.scrollBy({ top: dy });
      }
      raf = requestAnimationFrame(passo);
    };
    window.addEventListener("dragover", onOver);
    raf = requestAnimationFrame(passo);
    return () => { window.removeEventListener("dragover", onOver); cancelAnimationFrame(raf); };
  }, [ativo, ref]);
}

export default function TasksKanbanTab({ projectId, sprints, operacionais, funcionalidades, modoTrabalho, subarea }: Props) {
  const [concluidasAbertas, setConcluidasAbertas] = useState(false);
  const [tasks, setTasks] = useState<TaskKanbanResponse[]>([]);
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState("");

  // filters
  const sortedSprints = [...sprints].sort((a, b) => a.numero - b.numero);
  // Começa na sprint em andamento (a iniciada mais recente); sem nenhuma iniciada, cai na última.
  const lastSprint = [...sortedSprints].reverse().find((s) => s.iniciada) ?? sortedSprints[sortedSprints.length - 1];
  const [filterSprintId, setFilterSprintId] = useState<string>(lastSprint?.id ?? "");
  const [filterOpId, setFilterOpId] = useState("");
  const [filterFuncId, setFilterFuncId] = useState("");

  // drag
  const [dragId, setDragId] = useState<string | null>(null);
  // Reordenar o backlog: card sobre o qual a task arrastada vai entrar (null = fim da coluna).
  const [alvoReordem, setAlvoReordem] = useState<string | null>(null);
  const gradeRef = useRef<HTMLDivElement>(null);
  useAutoScrollDuranteArrasto(dragId !== null, gradeRef);
  const [wipError, setWipError] = useState("");

  // pedido de task extra
  const auth = useAuth();
  const [solicitacoes, setSolicitacoes] = useState<SolicitacaoTask[]>([]);
  const [pedindoTask, setPedindoTask] = useState(false);
  const [avisoPedido, setAvisoPedido] = useState("");
  const [sugestaoTask, setSugestaoTask] = useState("");

  const ehOperacional = auth?.cargo === "operacional";
  const somenteLeitura = useSomenteLeitura();
  // Quem conduz o quadro: nem o operacional nem quem só observa.
  const gerencia = !ehOperacional && !somenteLeitura;
  const meuOperacional = ehOperacional
    ? operacionais.find((o) => o.ativo && o.email && auth?.email && o.email.toLowerCase() === auth.email.toLowerCase())
    : undefined;
  const minhasTasksAbertas = meuOperacional
    ? tasks.filter((t) => t.operacional_id === meuOperacional.id && t.coluna_kanban !== "concluida").length
    : 0;
  const jaPediu = meuOperacional
    ? solicitacoes.some((s) => s.operacional_id === meuOperacional.id)
    : false;

  // Operacional só arrasta a própria task, ou puxa da fila em Pull (task sem dono em Planejado).
  function podeArrastar(t: TaskKanbanResponse): boolean {
    if (somenteLeitura) return false;
    if (!ehOperacional) return true;
    if (!meuOperacional) return false;
    if (t.operacional_id === meuOperacional.id) return true;
    return modoTrabalho === "PULL" && !t.operacional_id && t.coluna_kanban === "planejado";
  }

  const carregarSolicitacoes = useCallback(() => {
    listSolicitacoesTask(projectId).then(setSolicitacoes).catch(() => setSolicitacoes([]));
  }, [projectId]);

  useEffect(() => { carregarSolicitacoes(); }, [carregarSolicitacoes]);

  async function handlePedirTask() {
    if (!meuOperacional) return;
    setPedindoTask(true);
    setAvisoPedido("");
    try {
      await criarSolicitacaoTask(meuOperacional.id, sugestaoTask);
      setAvisoPedido("Pedido enviado. O gerente foi avisado por e-mail.");
      setSugestaoTask("");
      carregarSolicitacoes();
    } catch (e) {
      setAvisoPedido(e instanceof Error ? e.message : "Erro ao pedir nova task");
    } finally {
      setPedindoTask(false);
    }
  }

  async function handleResolverPedido(id: string, status: "atendida" | "recusada") {
    try {
      await resolverSolicitacaoTask(id, status);
      setSolicitacoes((prev) => prev.filter((s) => s.id !== id));
    } catch {
      setWipError("Erro ao responder o pedido.");
    }
  }

  // aviso pós-criação (classificador) e opinião do operacional na conclusão
  const [avisoCriacao, setAvisoCriacao] = useState<{ nivel: number; justificativa: string | null } | null>(null);
  const [mostrarPorque, setMostrarPorque] = useState(false);
  const [opiniaoTaskId, setOpiniaoTaskId] = useState<string | null>(null);

  async function escolherOpiniao(nivel: number | null) {
    const id = opiniaoTaskId;
    setOpiniaoTaskId(null);
    if (id && nivel !== null) {
      try { await opinarNivelTask(id, nivel); } catch { /* opinião é opcional */ }
    }
  }

  // modals
  const [createModal, setCreateModal] = useState<{ defaultSprintId?: string } | null>(null);
  const [editModal, setEditModal] = useState<TaskKanbanResponse | null>(null);
  // Gerente/líder abre a task na visão de leitura (a mesma do operacional); o botão "Editar task" troca para o formulário.
  const [editando, setEditando] = useState(false);

  // sugestões
  const [sugestoes, setSugestoes] = useState<TaskSugestaoResponse[]>([]);
  const [resolvingId, setResolvingId] = useState<string | null>(null);

  // confirmação de transição — drag-and-drop e aceite de sugestão passam por aqui
  // antes de qualquer chamada de API (TRANS-01/TRANS-02)
  const [pendingMove, setPendingMove] = useState<{ taskId: string; taskTitulo: string; de: Coluna; para: Coluna } | null>(null);
  const [pendingSugestao, setPendingSugestao] = useState<TaskSugestaoResponse | null>(null);
  const [confirming, setConfirming] = useState(false);
  const [motivoReabertura, setMotivoReabertura] = useState("");

  const buscarTasks = useCallback(() => listTasksKanban({
    project_id: projectId,
    sprint_id: filterSprintId || undefined,
    operacional_id: filterOpId || undefined,
    funcionalidade_id: filterFuncId || undefined,
  }), [projectId, filterSprintId, filterOpId, filterFuncId]);

  const load = useCallback(() => {
    setLoading(true);
    buscarTasks()
      .then((data) => { setTasks(data); setErr(""); })
      .catch((e) => setErr(e instanceof Error ? e.message : "Erro"))
      .finally(() => setLoading(false));
  }, [buscarTasks]);

  useEffect(() => { load(); }, [load]);

  const carregarSugestoes = useCallback(() => {
    listTaskSugestoes(projectId)
      .then(setSugestoes)
      .catch(() => {});
  }, [projectId]);

  useEffect(() => { carregarSugestoes(); }, [carregarSugestoes]);

  // O que outra pessoa mexeu aparece sem F5; em silêncio (sem "carregando") e nunca no meio de um arraste ou confirmação.
  useAtualizacaoAutomatica(() => {
    buscarTasks().then((data) => { setTasks(data); setErr(""); }).catch(() => {});
    carregarSugestoes();
    carregarSolicitacoes();
  }, { pausado: !!dragId || !!pendingMove || !!pendingSugestao || confirming });

  async function handleResolveSugestao(id: string, aceita: boolean) {
    setResolvingId(id);
    try {
      await resolveTaskSugestao(id, aceita);
      setSugestoes((prev) => prev.filter((s) => s.id !== id));
      if (aceita) load();
    } catch {
      // silently ignore
    } finally {
      setResolvingId(null);
    }
  }

  // Backlog (Planejado) em ordem de prioridade: o gerente arrasta dentro da coluna para reordenar.
  const reordenaBacklog = (t?: TaskKanbanResponse) => gerencia && t?.coluna_kanban === "planejado";

  async function reordenarBacklog(arrastadaId: string, antesDeId: string | null) {
    const atuais = byColuna("planejado");
    const semArrastada = atuais.filter((t) => t.id !== arrastadaId);
    const arrastada = atuais.find((t) => t.id === arrastadaId);
    if (!arrastada) return;
    const pos = antesDeId ? semArrastada.findIndex((t) => t.id === antesDeId) : semArrastada.length;
    const nova = [...semArrastada.slice(0, pos < 0 ? semArrastada.length : pos), arrastada, ...semArrastada.slice(pos < 0 ? semArrastada.length : pos)];
    if (nova.every((t, i) => t.id === atuais[i].id)) return;
    // Reaproveita os valores de ordem já usados pelas tasks visíveis, para não embaralhar
    // as que o filtro esconde; se houver empate, numera em sequência.
    const slots = atuais.map((t) => t.ordem).sort((a, b) => a - b);
    const usar = slots.every((v, i) => i === 0 || v > slots[i - 1]) ? slots : slots.map((_, i) => (slots[0] ?? 0) + i);
    const itens = nova.map((t, i) => ({ id: t.id, ordem: usar[i] }));
    const anterior = tasks;
    const porId = new Map(itens.map((i) => [i.id, i.ordem]));
    setTasks((prev) => prev.map((t) => (porId.has(t.id) ? { ...t, ordem: porId.get(t.id)! } : t)));
    try {
      await reordenarTasks(itens.filter((i) => atuais.find((t) => t.id === i.id)?.ordem !== i.ordem));
    } catch (e) {
      setTasks(anterior);
      alert(e instanceof Error ? e.message : "Não foi possível reordenar");
    }
  }

  function handleDrop(coluna: Coluna) {
    if (!dragId) return;
    const task = tasks.find((t) => t.id === dragId);
    setDragId(null);
    if (task && coluna === "planejado" && reordenaBacklog(task)) {
      reordenarBacklog(task.id, alvoReordem);
      setAlvoReordem(null);
      return;
    }
    if (task) pedirMovimento(task, coluna);
  }

  function pedirMovimento(task: TaskKanbanResponse, coluna: Coluna) {
    if (task.coluna_kanban === coluna) return;
    if (!podeArrastar(task)) return;
    // Saída de Pendente de aprovação só por aprovar/rejeitar, que são
    // gerente/líder-only no backend — operacional nem abre o modal.
    if (task.coluna_kanban === "pendente_aprovacao" && ehOperacional) {
      alert("Esta task está esperando aprovação. Só o gerente ou líder pode aprová-la ou rejeitá-la.");
      return;
    }
    // Nenhuma chamada de API ainda — apenas abre o modal de confirmação.
    // Cancelar depois não deixa rastro nenhum (TRANS-01).
    setMotivoReabertura("");
    setPendingMove({ taskId: task.id, taskTitulo: task.titulo, de: task.coluna_kanban, para: coluna });
  }

  async function confirmPendingMove() {
    if (!pendingMove) return;
    setConfirming(true);
    setWipError("");
    try {
      const modo = modoPendingMove(pendingMove);
      const updated =
        modo === "aprovar"
          ? await aprovarTask(pendingMove.taskId, auth?.nome)
          : modo === "rejeitar"
            ? await rejeitarTask(pendingMove.taskId, motivoReabertura.trim(), auth?.nome)
            : await moverTaskKanban(
                pendingMove.taskId,
                pendingMove.para,
                auth?.nome,
                motivoReabertura.trim() || undefined
              );
      setTasks((prev) => prev.map((t) => (t.id === updated.id ? updated : t)));
      if (ehOperacional && updated.coluna_kanban === "concluida") setOpiniaoTaskId(updated.id);
      setPendingMove(null);
    } catch (e) {
      const msg = e instanceof Error ? e.message : "Erro ao mover";
      if ((e as { status?: number }).status === 409) {
        setWipError(msg);
      } else {
        alert(msg);
      }
      setPendingMove(null);
    } finally {
      setConfirming(false);
      setMotivoReabertura("");
    }
  }

  function cancelPendingMove() {
    // Nenhuma chamada de API — fecha o modal sem alterar nenhum estado.
    setPendingMove(null);
    setMotivoReabertura("");
  }

  async function confirmPendingSugestao() {
    if (!pendingSugestao) return;
    setConfirming(true);
    try {
      await handleResolveSugestao(pendingSugestao.id, true);
    } finally {
      setPendingSugestao(null);
      setConfirming(false);
    }
  }

  function cancelPendingSugestao() {
    // Nenhuma chamada de API — fecha o modal sem resolver a sugestão.
    setPendingSugestao(null);
  }

  function upsertTask(t: TaskKanbanResponse) {
    setTasks((prev) => {
      const idx = prev.findIndex((x) => x.id === t.id);
      if (idx >= 0) { const copy = [...prev]; copy[idx] = t; return copy; }
      return [...prev, t];
    });
  }

  const byColuna = (col: Coluna) => {
    const lista = tasks.filter((t) => t.coluna_kanban === col);
    return col === "planejado" ? [...lista].sort((a, b) => a.ordem - b.ordem) : lista;
  };

  const tasksSteps = [
    { title: "Tasks vs Funcionalidades", body: "Funcionalidades (aba Planejamento) são entregas de alto nível para o cliente. Tasks são o trabalho técnico interno: 'Criar endpoint de login', 'Estilizar header', etc. Uma funcionalidade geralmente envolve várias tasks." },
    { title: "Criar uma task", body: "Clique em '+ Nova task'. Informe título e descrição (o classificador define o nível a partir deles), e opcionalmente sprint, operacional, funcionalidade e checklist. O checklist já aparece na criação: são os itens que precisam estar prontos para a task poder ir para Concluída." },
    { title: "Pontos da task", body: "Os pontos são o nível de dificuldade da task, numa régua única para todos os projetos: 1 (simples), 2 (moderada), 3 (complexa) e 5 (muito complexa). Não existe total de pontos do projeto; os pontos só são somados dentro de uma sprint, para comparar o que foi entregue com o que estava previsto." },
    { title: "Checklist e Definition of Done", body: "Dentro da task você monta uma lista de itens e vai marcando conforme fica pronto. O card mostra o progresso no formato '3/5'. Se sobrar item aberto, o sistema recusa mover a task para Concluída. Task sem checklist não trava nada: a regra só vale se você criou a lista." },
    { title: "Sprint obrigatória para iniciar (DoR)", body: "Para mover uma task para 'Em andamento', ela precisa estar vinculada a uma sprint. Sem sprint não existe a quem creditar aquele trabalho quando a semana fechar." },
    { title: "WIP — limite de tasks simultâneas", body: "Cada operacional tem um limite de tasks em 'Em andamento' ao mesmo tempo, e o projeto também. Se o limite for atingido, o sistema bloqueia novos movimentos. Configure em Configurações." },
    { title: "Bloqueio: quem marca é quem trava", body: "Quando o trabalho para por algo que não depende de você (esperando cliente, acesso, outra task, uma decisão), marque a caixa 'Bloqueada' na task e escreva o motivo. O card ganha borda vermelha e o gerente vê no quadro. Ao destravar, alguém informa quem resolveu: Operacional ou Gerente. Essa resposta é o que alimenta a leitura de autonomia. Se o motivo for o cliente, o gerente escolhe 'Dependência do cliente': se a sprint fechar com a task ainda esperando, ela sai da conta de Entrega de todo mundo, não conta na Autonomia e o relógio de atraso fica pausado." },
    { title: "Task travada por tempo", body: "O relógio conta desde que a task está ativa — Planejado ou Em andamento, tanto faz — e a sprint dela já começou. Se passar de um dia e meio por ponto (uma de 2 pontos, 3 dias; uma de 4 pontos, 6 dias), ela ganha a etiqueta amarela 'Travada'. Se for concluída depois disso, os pontos dela são descontados da entrega. Mover a task pra uma sprint futura pausa o relógio; o gerente também pode suprimir o alerta dentro da task quando o atraso não é culpa de quem estava nela, e aí não há desconto." },
    { title: "Task extra", body: "Quando alguém termina tudo que tinha, aparece no Kanban dela o botão 'Quero mais uma task' e você recebe um e-mail. Ao criar a task para essa pessoa, marque a caixa 'Task extra': ela não entra no previsto da sprint e, se concluída antes do fechamento, vira bônus. Recusar o pedido é uma resposta válida; deixar sem resposta é a única errada." },
    { title: "Kanban alimenta Planning e Review", body: "Ao gerar um Planning ou Review pela aba Sprints, a IA captura o estado atual do kanban dessa sprint — cada task com coluna, pontos e se está bloqueada entra automaticamente no contexto. O que você vê aqui é exatamente o que a IA usa para escrever os documentos." },
    { title: "Sugestões automáticas do Review", body: "Quando um review é registrado na aba Sprints, o DocuData analisa o texto e detecta quais tasks foram mencionadas como concluídas. Sugestões aparecem no banner amarelo acima do kanban — você aceita ou ignora cada uma." },
    { title: "Mover tasks entre colunas", body: "Arraste a task para mudar a coluna. No celular, escolha a coluna no seletor abaixo dela. Planejado → Em andamento → Concluída. Cada transição é registrada com quem estava na task naquele momento, e é isso que define quem recebe os pontos da entrega." },
  ];

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
      <TutorialBanner heading="Tasks e Kanban" steps={tasksSteps} />
      <ModoTrabalhoAviso modo={modoTrabalho} />
      {/* Filters */}
      <div style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap" }}>
        <DsSelect aria-label="Filtrar por sprint" value={filterSprintId} onChange={(e) => setFilterSprintId(e.target.value)} style={{ width: 200, height: 40, fontSize: 13.5 }}>
          <option value="">Todas as sprints</option>
          {sortedSprints.map((s) => (
            <option key={s.id} value={s.id}>Sprint {s.numero}</option>
          ))}
        </DsSelect>

        <DsSelect aria-label="Filtrar por operacional" value={filterOpId} onChange={(e) => setFilterOpId(e.target.value)} style={{ width: 240, height: 40, fontSize: 13.5 }}>
          <option value="">Todos os operacionais</option>
          {operacionais.filter((o) => o.ativo).map((o) => (
            <option key={o.id} value={o.id}>{o.nome}</option>
          ))}
        </DsSelect>

        <DsSelect aria-label="Filtrar por funcionalidade" value={filterFuncId} onChange={(e) => setFilterFuncId(e.target.value)} style={{ flex: "1 1 220px", width: "auto", height: 40, fontSize: 13.5 }}>
          <option value="">Todas as funcionalidades</option>
          {funcionalidades.map((f) => (
            <option key={f.id} value={f.id}>{f.id_funcional} · {f.titulo}</option>
          ))}
        </DsSelect>

        {gerencia && (
          <DsButton variant="primary" onClick={() => setCreateModal({ defaultSprintId: filterSprintId || lastSprint?.id })}>
            + Nova task
          </DsButton>
        )}
      </div>

      {/* Propostas de melhoria — só PTA (o componente se omite nas demais subáreas) */}
      <PropostasMelhoria projectId={projectId} subarea={subarea} onAprovada={load} />

      {/* Pedir nova task — só aparece pro operacional que zerou a fila */}
      {ehOperacional && meuOperacional && minhasTasksAbertas === 0 && (
        <div style={{
          background: "rgb(var(--ds-accent-rgb) / 0.12)", border: "1px solid rgb(var(--ds-accent-rgb) / 0.35)", borderRadius: 10,
          padding: "12px 16px", marginBottom: 14,
        }}>
          <p style={{ fontSize: 13, fontWeight: 700, color: "var(--ds-green)", margin: "0 0 4px" }}>
            Você concluiu tudo que estava com você.
          </p>
          <p style={{ fontSize: 12, color: "var(--ds-green-hover)", margin: "0 0 10px" }}>
            Peça mais trabalho sem precisar puxar conversa. O gerente recebe um e-mail
            e, se tiver algo disponível, te passa uma task extra.
          </p>
          {jaPediu ? (
            <p style={{ fontSize: 12, color: "var(--ds-green-hover)", margin: 0, fontWeight: 600 }}>
              Pedido enviado, aguardando o gerente.
            </p>
          ) : (
            <>
              <textarea
                value={sugestaoTask}
                onChange={(e) => setSugestaoTask(e.target.value)}
                placeholder="Alguma sugestão do que seria útil fazer? (opcional — vai junto no e-mail pro gerente)"
                rows={2}
                style={{ ...inputSt, resize: "vertical", marginBottom: 8 }}
              />
              <button
                onClick={handlePedirTask}
                disabled={pedindoTask}
                className={buttonClass("active")} style={btnActive}
              >
                {pedindoTask ? "Enviando..." : "Quero mais uma task"}
              </button>
            </>
          )}
          {avisoPedido && <p style={{ fontSize: 12, color: "var(--ds-green-hover)", marginTop: 8 }}>{avisoPedido}</p>}
        </div>
      )}

      {/* Pedidos pendentes — visão do gerente */}
      {gerencia && solicitacoes.length > 0 && (
        <div style={{
          background: "rgb(var(--ds-accent-rgb) / 0.12)", border: "1px solid rgb(var(--ds-accent-rgb) / 0.35)", borderRadius: 10,
          padding: "12px 16px", marginBottom: 14,
        }}>
          <p style={{ fontSize: 13, fontWeight: 700, color: "var(--ds-green)", margin: "0 0 8px" }}>
            {solicitacoes.length} pedido{solicitacoes.length > 1 ? "s" : ""} de nova task
          </p>
          <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
            {solicitacoes.map((s) => (
              <div key={s.id} style={{
                display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap",
                background: "var(--ds-modal-bg)", border: "1px solid rgb(var(--ds-accent-rgb) / 0.35)", borderRadius: 7, padding: "8px 12px",
              }}>
                <div style={{ flex: 1, minWidth: 0 }}>
                  <span style={{ fontSize: 13, color: "var(--ds-text-2)" }}>
                    <PessoaComFoto nome={s.operacional_nome ?? ""} size={20}><strong>{s.operacional_nome}</strong></PessoaComFoto> está sem task em aberto e pediu mais trabalho.
                  </span>
                  {s.sugestao && (
                    <p style={{ fontSize: 12, color: "var(--ds-green-hover)", background: "rgb(var(--ds-accent-rgb) / 0.12)", borderRadius: 6, padding: "6px 10px", margin: "6px 0 0" }}>
                      <strong>Sugestão:</strong> {s.sugestao}
                    </p>
                  )}
                </div>
                <button
                  onClick={() => { handleResolverPedido(s.id, "atendida"); setCreateModal({ defaultSprintId: filterSprintId || lastSprint?.id }); }}
                  className={buttonClass("active")} style={{ ...btnActive, height: 30, padding: "0 12px", fontSize: 12 }}
                >
                  Criar task extra
                </button>
                <button
                  onClick={() => handleResolverPedido(s.id, "recusada")}
                  className={buttonClass("secondary")} style={{ ...btnGhost, height: 30, padding: "0 12px", fontSize: 12 }}
                >
                  Nada agora
                </button>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* WIP error banner */}
      {wipError && (
        <div style={{
          background: "rgb(var(--ds-red-rgb) / 0.10)", border: "1px solid rgb(var(--ds-red-rgb) / 0.30)", borderRadius: 8,
          padding: "10px 14px", fontSize: 13, color: "var(--ds-red)", marginBottom: 12,
          display: "flex", justifyContent: "space-between", alignItems: "center",
        }}>
          <span>{wipError}</span>
          <button onClick={() => setWipError("")} style={{ background: "none", border: "none", cursor: "pointer", color: "var(--ds-red)", fontSize: 16, padding: 0 }}>×</button>
        </div>
      )}

      {/* Sugestões do review */}
      {!somenteLeitura && sugestoes.length > 0 && (
        <div style={{
          background: "rgb(var(--ds-amber-rgb) / 0.10)", border: "1px solid rgb(var(--ds-amber-rgb) / 0.30)", borderRadius: 10,
          padding: "12px 16px", marginBottom: 14,
        }}>
          <p style={{ fontSize: 13, fontWeight: 700, color: "var(--ds-amber)", margin: "0 0 8px" }}>
            📋 {sugestoes.length} sugestão{sugestoes.length > 1 ? "ões" : ""} do review — tasks mencionadas como concluídas
          </p>
          <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
            {sugestoes.map((s) => (
              <div key={s.id} style={{
                display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap",
                background: "var(--ds-modal-bg)", border: "1px solid rgb(var(--ds-amber-rgb) / 0.30)", borderRadius: 7, padding: "8px 12px",
              }}>
                <span style={{ fontSize: 13, color: "var(--ds-text-2)", flex: 1, minWidth: 0 }}>
                  <strong>{s.task_titulo}</strong>
                  {s.motivo && <span style={{ color: "var(--ds-muted)", fontWeight: 400 }}> — {s.motivo}</span>}
                </span>
                <button
                  disabled={resolvingId === s.id}
                  onClick={() => setPendingSugestao(s)}
                  className={buttonClass("active")} style={{ ...btnActive, height: 30, padding: "0 12px", fontSize: 12, opacity: resolvingId === s.id ? 0.5 : 1 }}
                >
                  Aceitar
                </button>
                <button
                  disabled={resolvingId === s.id}
                  onClick={() => handleResolveSugestao(s.id, false)}
                  className={buttonClass("secondary")} style={{ ...btnGhost, height: 30, padding: "0 12px", fontSize: 12, opacity: resolvingId === s.id ? 0.5 : 1 }}
                >
                  Ignorar
                </button>
              </div>
            ))}
          </div>
        </div>
      )}

      {err && <p style={{ color: "var(--ds-red)", fontSize: 13 }}>{err}</p>}

      {loading ? (
        <p role="status" style={{ color: "var(--ds-muted)", fontSize: 13, margin: 0 }}>Carregando tasks...</p>
      ) : (
        <div ref={gradeRef} className="ds-tasks-grid" style={{ display: "grid", gridTemplateColumns: "repeat(4, minmax(0, 1fr))", gap: 14, alignItems: "start" }}>
          {COLUNAS.map((col) => {
            const colTasks = byColuna(col.id);
            const recolher = col.id === "concluida" && !concluidasAbertas && colTasks.length > CONCLUIDAS_VISIVEIS;
            const visiveis = recolher ? colTasks.slice(0, CONCLUIDAS_VISIVEIS) : colTasks;
            return (
              <div
                key={col.id}
                onDragOver={(e) => {
                  e.preventDefault();
                  if (col.id === "planejado" && alvoReordem !== null && e.target === e.currentTarget) setAlvoReordem(null);
                }}
                onDrop={() => handleDrop(col.id)}
                style={{
                  display: "flex", flexDirection: "column", gap: 10, minWidth: 0, minHeight: 120,
                  padding: 16, borderRadius: 14, background: "rgb(var(--ds-accent-rgb) / 0.04)", border: "1px solid rgb(var(--ds-accent-rgb) / 0.16)",
                }}
              >
                <div style={{ display: "flex", alignItems: "center", gap: 10, padding: "0 2px 6px" }}>
                  <span aria-hidden="true" style={{ width: 7, height: 7, borderRadius: "50%", background: col.color, flexShrink: 0 }} />
                  <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 11, letterSpacing: "0.14em", textTransform: "uppercase", color: col.color, fontWeight: 600 }}>
                    {col.label}
                  </span>
                  <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 11, padding: "1px 8px", borderRadius: 999, background: "rgb(var(--ds-fg-rgb) / 0.06)", color: "var(--ds-text-2)" }}>
                    {colTasks.length}
                  </span>
                  {gerencia && (
                    <button
                      type="button"
                      className="ds-text-btn"
                      onClick={() => setCreateModal({ defaultSprintId: filterSprintId || lastSprint?.id })}
                      aria-label={`Nova task em ${col.label}`}
                      title="Nova task"
                      style={{ background: "none", border: "none", cursor: "pointer", color: "var(--ds-muted)", fontSize: 16, lineHeight: 1, padding: 0, marginLeft: "auto" }}
                    >
                      +
                    </button>
                  )}
                </div>

                {colTasks.length === 0 ? (
                  <div style={{ padding: "28px 12px", border: "1px dashed rgb(var(--ds-fg-rgb) / 0.14)", borderRadius: 12, textAlign: "center", fontSize: 13, color: "var(--ds-dim)" }}>
                    Nenhuma task
                  </div>
                ) : (
                  visiveis.map((t, i) => {
                    const reordenando = col.id === "planejado" && reordenaBacklog(tasks.find((x) => x.id === dragId));
                    return (
                      <div key={t.id} style={{ display: "flex", flexDirection: "column", gap: 6, minWidth: 0 }}>
                      <TaskCard
                        task={t}
                        operacionais={operacionais}
                        arrastavel={podeArrastar(t)}
                        onDragStart={() => setDragId(t.id)}
                        onDragEnd={() => { setDragId(null); setAlvoReordem(null); }}
                        onClick={() => { setEditando(false); setEditModal(t); }}
                        prioridade={col.id === "planejado" ? i + 1 : undefined}
                        soltarAqui={reordenando && alvoReordem === t.id && dragId !== t.id}
                        soltarAbaixo={reordenando && alvoReordem === null && i === visiveis.length - 1 && dragId !== t.id}
                        onDragOverCard={reordenando ? (e) => {
                          e.preventDefault();
                          e.stopPropagation();
                          // Metade de baixo do card: entra depois dele (antes do próximo).
                          const r = e.currentTarget.getBoundingClientRect();
                          const alvo = e.clientY > r.top + r.height / 2 ? visiveis[i + 1]?.id ?? null : t.id;
                          if (alvo !== alvoReordem) setAlvoReordem(alvo);
                        } : undefined}
                      />
                      {podeArrastar(t) && (
                        <MoverCard titulo={t.titulo} coluna={col.id} colunas={COLUNAS} onMover={(destino) => pedirMovimento(t, destino)}
                          onSubir={reordenaBacklog(t) && i > 0 ? () => void reordenarBacklog(t.id, visiveis[i - 1].id) : undefined}
                          onDescer={reordenaBacklog(t) && i < visiveis.length - 1 ? () => void reordenarBacklog(t.id, visiveis[i + 2]?.id ?? null) : undefined} />
                      )}
                      </div>
                    );
                  })
                )}
                {col.id === "concluida" && colTasks.length > CONCLUIDAS_VISIVEIS && (
                  <button
                    type="button"
                    className="ds-text-btn"
                    aria-expanded={concluidasAbertas}
                    onClick={() => setConcluidasAbertas((v) => !v)}
                    style={{ background: "none", border: "none", cursor: "pointer", fontFamily: "inherit", textAlign: "center", fontSize: 12.5, color: "var(--ds-muted)", padding: 6 }}
                  >
                    {concluidasAbertas ? "Mostrar menos" : `+ ${colTasks.length - CONCLUIDAS_VISIVEIS} tasks concluídas`}
                  </button>
                )}
              </div>
            );
          })}
        </div>
      )}

      {/* Modals */}
      {createModal !== null && (
        <TaskModal
          mode="create"
          projectId={projectId}
          sprints={sprints}
          operacionais={operacionais}
          funcionalidades={funcionalidades}
          defaultSprintId={createModal.defaultSprintId}
          modoTrabalho={modoTrabalho}
          onClose={() => setCreateModal(null)}
          onSaved={(t, criada) => {
            upsertTask(t);
            setCreateModal(null);
            if (criada) { setAvisoCriacao({ nivel: t.pontos, justificativa: t.justificativa_nivel ?? null }); setMostrarPorque(false); }
          }}
        />
      )}

      {editModal !== null && (
        !gerencia || !editando ? (
          <TaskViewModal
            task={editModal}
            sprints={sprints}
            funcionalidades={funcionalidades}
            operacionais={operacionais}
            onClose={() => setEditModal(null)}
            onSaved={(t) => { upsertTask(t); setEditModal(t); }}
            modoTrabalho={modoTrabalho}
            meuOperacionalId={meuOperacional?.id ?? null}
            onEditar={gerencia ? () => setEditando(true) : undefined}
            onReclassified={() => { load(); setEditModal(null); }}
          />
        ) : (
          <TaskModal
            mode="edit"
            task={editModal}
            projectId={projectId}
            sprints={sprints}
            operacionais={operacionais}
            funcionalidades={funcionalidades}
            modoTrabalho={modoTrabalho}
            onClose={() => setEditModal(null)}
            onSaved={(t) => { upsertTask(t); setEditModal(null); }}
            onTaskUpdated={(t) => { upsertTask(t); setEditModal(t); }}
            onReclassified={() => { load(); setEditModal(null); }}
            onDeleted={(id) => { setTasks((prev) => prev.filter((t) => t.id !== id)); setEditModal(null); }}
          />
        )
      )}

      {avisoCriacao && (
        <div role="status" style={{ position: "fixed", bottom: 24, left: "50%", transform: "translateX(-50%)", zIndex: 1100, maxWidth: 480, width: "calc(100% - 32px)", background: "var(--ds-modal-bg)", border: "1px solid rgb(var(--ds-accent-rgb) / 0.35)", borderRadius: 12, padding: "12px 16px", boxShadow: "0 12px 40px rgba(0,0,0,0.4)" }}>
          <div style={{ display: "flex", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
            <span style={{ fontSize: 13.5, color: "var(--ds-text)", fontWeight: 600 }}>
              Task criada · nível {avisoCriacao.nivel} · {rotuloNivel(avisoCriacao.nivel)}
            </span>
            {avisoCriacao.justificativa && (
              <button type="button" onClick={() => setMostrarPorque((v) => !v)} aria-expanded={mostrarPorque} className={buttonClass("secondary")} style={btnGhost}>
                por quê?
              </button>
            )}
            <button type="button" onClick={() => setAvisoCriacao(null)} aria-label="Fechar aviso" style={{ marginLeft: "auto", background: "none", border: "none", color: "var(--ds-muted)", cursor: "pointer", fontSize: 16 }}>×</button>
          </div>
          {mostrarPorque && avisoCriacao.justificativa && (
            <p style={{ fontSize: 12.5, color: "var(--ds-text-2)", margin: "8px 0 0", lineHeight: 1.5 }}>{avisoCriacao.justificativa}</p>
          )}
        </div>
      )}

      {opiniaoTaskId !== null && (
        <div role="dialog" aria-modal="true" aria-labelledby="opiniao-titulo" style={{ position: "fixed", inset: 0, background: "rgba(0,0,0,0.35)", display: "flex", alignItems: "center", justifyContent: "center", zIndex: 1200 }}>
          <div style={{ background: "var(--ds-modal-bg)", borderRadius: 16, padding: "24px 28px", width: "100%", maxWidth: 420, boxShadow: "0 20px 60px rgba(0,0,0,0.18)" }}>
            <h3 id="opiniao-titulo" style={{ fontSize: 16, fontWeight: 800, color: "var(--ds-text)", margin: "0 0 16px" }}>
              Na sua visão, qual era o nível dessa task?
            </h3>
            <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
              <button type="button" className={buttonClass("secondary")} style={btnGhost} onClick={() => escolherOpiniao(1)}>1 · simples</button>
              <button type="button" className={buttonClass("secondary")} style={btnGhost} onClick={() => escolherOpiniao(2)}>2 · moderada</button>
              <button type="button" className={buttonClass("secondary")} style={btnGhost} onClick={() => escolherOpiniao(3)}>3 · complexa</button>
              <button type="button" className={buttonClass("secondary")} style={btnGhost} onClick={() => escolherOpiniao(5)}>5 · muito complexa</button>
              <button type="button" className={buttonClass("ghost")} style={buttonStyle("ghost", "sm")} onClick={() => escolherOpiniao(null)}>Pular</button>
            </div>
          </div>
        </div>
      )}

      {pendingMove !== null && (
        <ConfirmTransicaoModal
          taskTitulo={pendingMove.taskTitulo}
          de={pendingMove.de}
          para={pendingMove.para}
          onConfirm={confirmPendingMove}
          onCancel={cancelPendingMove}
          confirming={confirming}
          motivo={motivoReabertura}
          onMotivoChange={setMotivoReabertura}
          modo={modoPendingMove(pendingMove)}
        />
      )}

      {pendingSugestao !== null && (
        <ConfirmTransicaoModal
          taskTitulo={pendingSugestao.task_titulo}
          de={pendingSugestao.task_coluna_atual ?? "atual"}
          para="concluida"
          onConfirm={confirmPendingSugestao}
          onCancel={cancelPendingSugestao}
          confirming={confirming}
        />
      )}
    </div>
  );
}
