"use client";

import { useEffect, useRef, useState, type CSSProperties } from "react";
import { buttonClass, buttonStyle } from "./ds";
import ReactMarkdown from "react-markdown";
import {
  enrichPlanningComCorrelacoes,
  submitPlanning,
  createSprintFuncionalidades,
  getRascunho,
  type BacklogTask,
  confirmarPlanning,
  type FuncionalidadeResponse,
  type TaskCorrelacao,
  type SprintDocResponse,
  type EnrichResult,
  type OperacionalResponse,
} from "../lib/api";

interface Props {
  open: boolean;
  onClose: () => void;
  projetoId: string;
  sprintNumero: number;
  sprintId: string;
  /** Semana desta planning dentro da sprint (sprint longa tem uma por semana). 1 = a primeira. */
  semana?: number;
  funcionalidades: FuncionalidadeResponse[];
  operacionais?: OperacionalResponse[];
  onSubmitted?: (response: SprintDocResponse) => void;
}

type Step = "input" | "importar" | "correlacoes" | "form" | "gerando" | "manual_text" | "doc";
type InputTab = "texto" | "arquivo";

// ---------- styles ----------

// Planning registrada depois da sprint começar lista as tasks da foto do
// início, que já podem ter andado de coluna.
const COLUNA_LABEL: Record<string, string> = {
  planejado: "planejado",
  em_andamento: "em andamento",
  pendente_aprovacao: "aguardando",
  concluida: "concluída",
};

const overlay: CSSProperties = {
  position: "fixed",
  inset: 0,
  background: "rgba(15, 23, 42, 0.55)",
  display: "flex",
  alignItems: "center",
  justifyContent: "center",
  zIndex: 1000,
  padding: 16,
};

const modal: CSSProperties = {
  background: "var(--ds-modal-bg)",
  borderRadius: 16,
  width: "100%",
  maxWidth: 640,
  maxHeight: "92vh",
  overflowY: "auto",
  padding: 28,
  boxShadow: "0 20px 60px rgba(15, 23, 42, 0.25)",
};

const heading: CSSProperties = {
  fontSize: 20,
  fontWeight: 800,
  color: "var(--ds-text)",
  margin: "0 0 4px",
  letterSpacing: "-0.02em",
};

const sub: CSSProperties = {
  fontSize: 13,
  color: "var(--ds-muted)",
  margin: "0 0 20px",
};

const lbl: CSSProperties = {
  display: "flex",
  alignItems: "center",
  gap: 6,
  fontSize: 13,
  fontWeight: 600,
  color: "var(--ds-text-2)",
  marginBottom: 6,
  marginTop: 14,
};

const aiBadge: CSSProperties = {
  fontSize: 10,
  fontWeight: 700,
  background: "rgb(var(--ds-violet-rgb) / 0.10)",
  color: "var(--ds-violet)",
  borderRadius: 4,
  padding: "1px 5px",
  letterSpacing: "0.04em",
};

const inp: CSSProperties = {
  width: "100%",
  border: "1px solid var(--ds-inner-border)",
  borderRadius: 8,
  padding: "8px 10px",
  fontSize: 13,
  outline: "none",
  background: "var(--ds-modal-bg)",
  boxSizing: "border-box",
};

const ta: CSSProperties = {
  ...inp,
  resize: "vertical",
  minHeight: 72,
  fontFamily: "inherit",
};

const tabBtnStyle = (active: boolean): CSSProperties => ({
  padding: "8px 16px",
  fontSize: 13,
  fontWeight: 600,
  borderRadius: 8,
  border: "1px solid",
  cursor: "pointer",
  background: active ? "var(--ds-green)" : "var(--ds-inner)",
  color: active ? "var(--ds-white)" : "var(--ds-text-2)",
  borderColor: active ? "rgb(var(--ds-fg-rgb) / 0.14)" : "rgb(var(--ds-accent-rgb) / 0.2)",
});

const btnPrimary: CSSProperties = buttonStyle("primary");

const btnSecondary: CSSProperties = buttonStyle("secondary");

const banner = (color: "yellow" | "green"): CSSProperties => ({
  background: color === "yellow" ? "rgb(var(--ds-amber-rgb) / 0.10)" : "rgb(var(--ds-accent-rgb) / 0.12)",
  border: `1px solid ${color === "yellow" ? "rgb(var(--ds-amber-rgb) / 0.30)" : "rgb(var(--ds-accent-rgb) / 0.35)"}`,
  borderRadius: 10,
  padding: "12px 16px",
  marginBottom: 16,
  fontSize: 13,
  color: color === "yellow" ? "var(--ds-amber)" : "var(--ds-green)",
});

const tableHeader: CSSProperties = {
  display: "grid",
  gridTemplateColumns: "1fr 1fr 36px",
  gap: 8,
  padding: "8px 0",
  borderBottom: "1px solid rgb(var(--ds-fg-rgb) / 0.08)",
  fontWeight: 700,
  fontSize: 12,
  color: "var(--ds-muted)",
  textTransform: "uppercase",
  letterSpacing: "0.05em",
};

const tableRow: CSSProperties = {
  display: "grid",
  gridTemplateColumns: "1fr 1fr 36px",
  gap: 8,
  alignItems: "center",
  padding: "8px 0",
  borderBottom: "1px solid rgb(var(--ds-fg-rgb) / 0.08)",
};

const cellText: CSSProperties = {
  fontSize: 13,
  color: "var(--ds-text)",
  lineHeight: 1.4,
};

const sel: CSSProperties = {
  width: "100%",
  border: "1px solid var(--ds-inner-border)",
  borderRadius: 8,
  padding: "7px 10px",
  fontSize: 13,
  background: "var(--ds-modal-bg)",
  outline: "none",
};

const tinyBtn: CSSProperties = {
  background: "transparent",
  border: "none",
  color: "var(--ds-muted)",
  fontSize: 16,
  cursor: "pointer",
  lineHeight: 1,
  padding: 4,
};

const mdContainer: CSSProperties = {
  marginTop: 16,
  background: "var(--ds-inner)",
  border: "1px solid var(--ds-inner-border)",
  borderRadius: 10,
  padding: "16px 20px",
  lineHeight: 1.7,
  color: "var(--ds-text-2)",
  fontSize: 13,
  maxHeight: 400,
  overflowY: "auto",
};

const dropZone = (dragging: boolean): CSSProperties => ({
  border: `2px dashed ${dragging ? "rgb(var(--ds-accent-rgb) / 0.35)" : "rgb(var(--ds-fg-rgb) / 0.14)"}`,
  borderRadius: 10,
  padding: "28px 16px",
  textAlign: "center",
  cursor: "pointer",
  background: dragging ? "rgb(var(--ds-accent-rgb) / 0.12)" : "var(--ds-inner)",
  transition: "all 0.15s",
  marginTop: 8,
});

const listRow: CSSProperties = {
  display: "flex",
  gap: 8,
  alignItems: "center",
  marginBottom: 6,
};

const addBtn: CSSProperties = {
  background: "transparent",
  border: "1px dashed rgb(var(--ds-fg-rgb) / 0.14)",
  borderRadius: 8,
  padding: "6px 12px",
  fontSize: 12,
  color: "var(--ds-muted)",
  cursor: "pointer",
  marginTop: 6,
};

const sectionDivider: CSSProperties = {
  borderTop: "1px solid rgb(var(--ds-fg-rgb) / 0.08)",
  marginTop: 20,
  paddingTop: 4,
};

// ---------- helpers ----------

type DepsItem = { item: string; prazo: string; consequencia: string; confianca: string };
type RiscoItem = { risco: string; consequencia: string };
type CarryItem = { item: string; causa_raiz: string };

function initFromEnrich(e: EnrichResult) {
  return {
    descricao: e.descricao ?? "",
    periodoInicio: e.periodo_inicio ?? "",
    periodoFim: e.periodo_fim ?? "",
    horasDisponiveis: e.horas_disponiveis != null ? String(e.horas_disponiveis) : "",
    horasEstimadas: e.horas_estimadas != null ? String(e.horas_estimadas) : "",
    dependencias: (e.dependencias_items ?? []).map((d) => ({
      item: d.item,
      prazo: d.prazo,
      consequencia: d.consequencia,
      confianca: d.confianca,
    })),
    riscos: (e.riscos_items ?? []).map((r) => ({ risco: r.risco, consequencia: r.consequencia })),
    carryOver: (e.carry_over_items ?? []).map((c) => ({ item: c.item, causa_raiz: c.causa_raiz })),
  };
}

// ---------- component ----------

export default function PlanningModal({
  open,
  onClose,
  projetoId,
  sprintNumero,
  sprintId,
  semana = 1,
  funcionalidades,
  operacionais = [],
  onSubmitted,
}: Props) {
  const [step, setStep] = useState<Step>("input");
  const [inputTab, setInputTab] = useState<InputTab>("arquivo");
  const [texto, setTexto] = useState("");
  const [arquivo, setArquivo] = useState<File | null>(null);
  const [dragging, setDragging] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  // correlações
  const [correlacoes, setCorrelacoes] = useState<TaskCorrelacao[]>([]);
  const [semFuncionalidades, setSemFuncionalidades] = useState(false);
  const [newTask, setNewTask] = useState("");

  // formulário de planning
  const [descricao, setDescricao] = useState("");
  const [periodoInicio, setPeriodoInicio] = useState("");
  const [periodoFim, setPeriodoFim] = useState("");
  const [horasDisponiveis, setHorasDisponiveis] = useState("");
  const [horasEstimadas, setHorasEstimadas] = useState("");
  const [dependencias, setDependencias] = useState<DepsItem[]>([]);
  const [riscos, setRiscos] = useState<RiscoItem[]>([]);
  const [carryOver, setCarryOver] = useState<CarryItem[]>([]);
  const [squad, setSquad] = useState("");
  const [semDependencias, setSemDependencias] = useState(false);
  const [semRiscos, setSemRiscos] = useState(false);
  const [semCarryOver, setSemCarryOver] = useState(false);
  const [aiFilledFields, setAiFilledFields] = useState<Set<string>>(new Set());

  // manual path
  const [manualMarkdown, setManualMarkdown] = useState("");
  const [manualSaving, setManualSaving] = useState(false);

  // tasks que já estão no Kanban desta sprint, e contexto escrito à mão
  const [tasksDaSprint, setTasksDaSprint] = useState<BacklogTask[]>([]);
  const [carregandoTasks, setCarregandoTasks] = useState(false);
  const [contextoLivre, setContextoLivre] = useState("");

  // doc gerado
  const [docContent, setDocContent] = useState("");
  const [copied, setCopied] = useState(false);

  const fileRef = useRef<HTMLInputElement>(null);
  const recomendadas = funcionalidades.filter((f) => f.status === "em_andamento");

  useEffect(() => {
    if (!open) {
      setStep("input");
      setTexto("");
      setArquivo(null);
      setError("");
      setCorrelacoes([]);
      setNewTask("");
      setDescricao("");
      setPeriodoInicio("");
      setPeriodoFim("");
      setHorasDisponiveis("");
      setHorasEstimadas("");
      setDependencias([]);
      setRiscos([]);
      setCarryOver([]);
      setSquad("");
      setSemDependencias(false);
      setSemRiscos(false);
      setSemCarryOver(false);
      setAiFilledFields(new Set());
      setManualMarkdown("");
      setManualSaving(false);
      setTasksDaSprint([]);
      setContextoLivre("");
      setDocContent("");
      setCopied(false);
    }
  }, [open]);

  useEffect(() => {
    if (!open) return;
    setCarregandoTasks(true);
    getRascunho(projetoId, sprintNumero)
      .then((r) => setTasksDaSprint(r.backlog_tasks ?? []))
      .catch(() => setTasksDaSprint([]))
      .finally(() => setCarregandoTasks(false));
  }, [open, projetoId, sprintNumero]);

  useEffect(() => {
    if (!open) return;
    const ativos = operacionais.filter((o) => o.ativo);
    if (ativos.length === 0) return;
    const prefill = ativos.map((o) => (o.papel ? `${o.nome} (${o.papel})` : o.nome)).join(", ");
    setSquad(prefill);
  }, [open, operacionais]);

  if (!open) return null;

  // ── helpers ──────────────────────────────────────────────────────────────

  function handleFile(file: File) {
    setArquivo(file);
    setError("");
  }

  async function handleAnalisar() {
    if (inputTab === "arquivo" && !arquivo) {
      setError("Selecione um arquivo antes de analisar.");
      return;
    }
    if (inputTab === "texto" && !texto.trim()) {
      setError("Cole o texto das tasks antes de analisar.");
      return;
    }
    setError("");
    setLoading(true);
    try {
      const result = await enrichPlanningComCorrelacoes(projetoId, {
        texto: inputTab === "texto" ? texto : undefined,
        arquivo: inputTab === "arquivo" ? (arquivo ?? undefined) : undefined,
      });
      setCorrelacoes(result.correlacoes);
      setSemFuncionalidades(result.sem_funcionalidades);

      // Pré-preenche formulário com o que a IA extraiu
      const f = initFromEnrich(result.enriquecimento);
      setDescricao(f.descricao);
      setPeriodoInicio(f.periodoInicio);
      setPeriodoFim(f.periodoFim);
      setHorasDisponiveis(f.horasDisponiveis);
      setHorasEstimadas(f.horasEstimadas);
      setDependencias(f.dependencias);
      setRiscos(f.riscos);
      setCarryOver(f.carryOver);

      // Marca quais campos a IA realmente preencheu
      const filled = new Set<string>();
      if (f.descricao) filled.add("descricao");
      if (f.periodoInicio || f.periodoFim) filled.add("periodo");
      if (f.horasDisponiveis || f.horasEstimadas) filled.add("horas");
      if (f.dependencias.length > 0) filled.add("dependencias");
      if (f.riscos.length > 0) filled.add("riscos");
      if (f.carryOver.length > 0) filled.add("carryOver");
      setAiFilledFields(filled);

      setStep("correlacoes");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Erro ao analisar conteúdo.");
    } finally {
      setLoading(false);
    }
  }

  function updateCorrelacaoFunc(idx: number, funcId: string | null) {
    const func = funcionalidades.find((f) => f.id === funcId);
    setCorrelacoes((prev) =>
      prev.map((c, i) =>
        i === idx
          ? { ...c, funcionalidade_id: funcId, funcionalidade_titulo: func?.titulo ?? null }
          : c
      )
    );
  }

  function removeCorrelacao(idx: number) {
    setCorrelacoes((prev) => prev.filter((_, i) => i !== idx));
  }

  function addManualTask() {
    if (!newTask.trim()) return;
    setCorrelacoes((prev) => [
      ...prev,
      { task: newTask.trim(), funcionalidade_id: null, funcionalidade_titulo: null },
    ]);
    setNewTask("");
  }

  function handleContinuarComKanban() {
    // O usuário está seguindo direto com as tasks que já existem no Kanban desta
    // sprint (sem passar pelo fluxo de importar/analisar com IA). Sem isso,
    // `correlacoes` fica vazio e o backlog enviado ao gerar a planning também
    // fica vazio, mesmo com tasks visíveis na tela.
    if (correlacoes.length === 0 && tasksDaSprint.length > 0) {
      setCorrelacoes(
        tasksDaSprint.map((t) => {
          const func = funcionalidades.find((f) => f.id === t.funcionalidade_id);
          return {
            task: t.titulo,
            funcionalidade_id: t.funcionalidade_id,
            funcionalidade_titulo: func?.titulo ?? null,
          };
        })
      );
    }
    setStep("form");
  }

  async function handleGerar() {
    if (correlacoes.length === 0 && !descricao.trim()) {
      setError("Preencha ao menos o objetivo da sprint.");
      return;
    }
    const cleanDependencias = dependencias.filter((d) => d.item.trim());
    const cleanRiscos = riscos.filter((r) => r.risco.trim());
    const cleanCarryOver = carryOver.filter((c) => c.item.trim());
    if (!squad.trim()) { setError("Squad é obrigatório."); return; }
    if (!periodoInicio || !periodoFim) { setError("Período da sprint é obrigatório."); return; }
    if (!horasDisponiveis || !horasEstimadas) { setError("Horas disponíveis e estimadas são obrigatórias."); return; }
    if (!cleanDependencias.length && !semDependencias) { setError("Preencha ao menos uma dependência, ou confirme que não há nenhuma."); return; }
    if (!cleanRiscos.length && !semRiscos) { setError("Preencha ao menos um risco, ou confirme que não há nenhum."); return; }
    if (!cleanCarryOver.length && !semCarryOver) { setError("Preencha ao menos um item de carry-over, ou confirme que não há nenhum."); return; }
    setError("");
    setStep("gerando");

    try {
      const itensBacklog = correlacoes.map((c) => {
        // Se a task já está no Kanban desta sprint, aproveita o que já existe lá
        // em vez de mandar tudo em branco: o operacional vinculado vira o
        // responsável, e o checklist da task vira o critério de pronto (DoD).
        const kanbanTask = tasksDaSprint.find((t) => t.titulo === c.task);
        const operacional = kanbanTask?.operacional_id
          ? operacionais.find((o) => o.id === kanbanTask.operacional_id)
          : undefined;
        const checklistTextos = (kanbanTask?.checklist ?? [])
          .map((it) => it.texto?.trim())
          .filter((t): t is string => !!t);
        return {
          item: c.task,
          responsavel: operacional?.nome ?? "",
          // Todo item do backlog é, por definição, devido até o fim da sprint.
          prazo: periodoFim || "",
          criterio: checklistTextos.join("; "),
        };
      });

      const [docResponse] = await Promise.all([
        submitPlanning({
          projetoId,
          sprintNumero,
          descricao: descricao || (semana > 1 ? `Planning da Sprint ${sprintNumero} · semana ${semana}` : `Planning da Sprint ${sprintNumero}`),
          contextoLivre,
          squad,
          itensBacklog,
          periodoInicio,
          periodoFim,
          horasDisponiveis: Number(horasDisponiveis),
          horasEstimadas: Number(horasEstimadas),
          dependenciasItems: cleanDependencias.map((d) => ({
            item: d.item, prazo: d.prazo, consequencia: d.consequencia, confianca: d.confianca,
          })),
          riscosItems: cleanRiscos.map((r) => ({
            risco: r.risco, consequencia: r.consequencia,
          })),
          carryOverItems: cleanCarryOver.map((c) => ({
            item: c.item, causa_raiz: c.causa_raiz,
          })),
          semDependencias,
          semRiscos,
          semCarryOver,
        }),
        (() => {
          const byFunc = new Map<string | null, string[]>();
          correlacoes.forEach((c) => {
            const key = c.funcionalidade_id ?? null;
            if (!byFunc.has(key)) byFunc.set(key, []);
            byFunc.get(key)!.push(c.task);
          });
          const payload = Array.from(byFunc.entries())
            .filter(([funcId]) => funcId !== null)
            .map(([funcId, tasks]) => ({
              funcionalidade_id: funcId,
              tasks: tasks.map((t) => ({ texto: t })),
            }));
          if (payload.length === 0) return Promise.resolve(null);
          return createSprintFuncionalidades(sprintId, payload);
        })(),
      ]);

      setDocContent(docResponse.content);
      setStep("doc");
      onSubmitted?.(docResponse);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Erro ao gerar planning.");
      setStep("form");
    }
  }

  async function handleEnterManual() {
    setError("");
    setLoading(true);
    try {
      await getRascunho(projetoId, sprintNumero);
      setStep("manual_text");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Erro ao inicializar planning.");
    } finally {
      setLoading(false);
    }
  }

  async function handleSaveManual() {
    if (!manualMarkdown.trim()) {
      setError("Digite o conteúdo do planning antes de salvar.");
      return;
    }
    setError("");
    setManualSaving(true);
    try {
      await confirmarPlanning(projetoId, sprintNumero, manualMarkdown);
      setDocContent(manualMarkdown);
      setStep("doc");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Erro ao salvar planning.");
    } finally {
      setManualSaving(false);
    }
  }

  function handleCopy() {
    navigator.clipboard.writeText(docContent);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  }

  // ── step indicator helpers ─────────────────────────────────────────────────

  const STEPS: Step[] = ["input", "correlacoes", "form", "doc"];
  const stepIndex =
    step === "gerando" ? 3
    : step === "manual_text" ? 1
    : step === "importar" ? 0
    : STEPS.indexOf(step);

  // ── render ────────────────────────────────────────────────────────────────

  return (
    <div style={overlay} onClick={(e) => e.target === e.currentTarget && onClose()}>
      <div style={modal}>
        {/* Header */}
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", marginBottom: 4 }}>
          <div>
            <h2 style={heading}>Planning — Sprint {sprintNumero}{semana > 1 ? ` · semana ${semana}` : ""}</h2>
            <p style={sub}>
              {step === "input" && "Confira as tasks da sprint e conte o contexto que só você sabe."}
              {step === "importar" && "Suba o print do kanban ou cole as tasks para a IA extrair e correlacionar."}
              {step === "correlacoes" && "Revise a correlação de cada task com a funcionalidade — corrija onde a IA errou."}
              {step === "form" && "Revise e complemente os campos da planning antes de gerar."}
              {step === "gerando" && "Gerando documentação da sprint…"}
              {step === "manual_text" && "Escreva o planning do seu jeito, sem IA e sem formatação obrigatória."}
              {step === "doc" && "Planning gerado com sucesso."}
            </p>
            {step === "input" && (
              <p style={{ ...sub, marginTop: 6, color: "var(--ds-text-2)" }}>
                {semana > 1
                  ? `Esta é a planning da semana ${semana}. As anteriores continuam na sprint; aqui entram só o que muda nesta semana.`
                  : "Sprint com mais de uma semana? Faça uma planning por semana. Depois desta, o card da sprint mostra o botão “+ Planning da semana 2”."}
              </p>
            )}
          </div>
          <button onClick={onClose} style={{ ...tinyBtn, fontSize: 20, color: "var(--ds-muted)" }}>×</button>
        </div>

        {/* Step indicator */}
        <div style={{ display: "flex", gap: 6, marginBottom: 20 }}>
          {STEPS.map((_, i) => (
            <div key={i} style={{
              height: 4,
              flex: 1,
              borderRadius: 4,
              background: i <= stepIndex ? "var(--ds-green)" : "rgb(var(--ds-fg-rgb) / 0.08)",
              transition: "background 0.2s",
            }} />
          ))}
        </div>

        {/* ── STEP: INPUT ── */}
        {step === "input" && (
          <>
            <button
              onClick={() => setStep("importar")}
              style={{
                background: "none", border: "none", padding: 0, marginBottom: 14,
                fontSize: 12, color: "var(--ds-violet)", cursor: "pointer", textDecoration: "underline",
              }}
            >
              As tasks desta sprint estão em outro lugar (Notion, planilha, print)?
            </button>

            {sprintNumero > 1 && recomendadas.length > 0 && (
              <div style={banner("yellow")}>
                <strong>
                  {recomendadas.length}{" "}
                  {recomendadas.length === 1 ? "funcionalidade em andamento" : "funcionalidades em andamento"} da sprint anterior:
                </strong>
                <ul style={{ margin: "6px 0 0 16px", padding: 0 }}>
                  {recomendadas.map((f) => (
                    <li key={f.id} style={{ lineHeight: 1.5 }}>{f.id_funcional} — {f.titulo}</li>
                  ))}
                </ul>
              </div>
            )}

            <span style={lbl}>Tasks desta sprint no Kanban</span>
            {carregandoTasks ? (
              <p style={{ fontSize: 13, color: "var(--ds-muted)", margin: "6px 0 16px" }}>Carregando…</p>
            ) : tasksDaSprint.length === 0 ? (
              <div style={{ ...banner("yellow"), marginTop: 6 }}>
                <strong>Nenhuma task cadastrada nesta sprint ainda.</strong> Vá na aba{" "}
                <strong>Kanban</strong> e crie as tasks, ou use o link acima se elas estiverem
                fora do DocuData. Dá para seguir mesmo assim, mas o planning sai sem backlog.
              </div>
            ) : (
              <div style={{
                border: "1px solid var(--ds-inner-border)", borderRadius: 8, marginTop: 6, marginBottom: 16,
                maxHeight: 220, overflowY: "auto",
              }}>
                {tasksDaSprint.map((t) => (
                  <div key={t.id} style={{
                    display: "flex", alignItems: "center", gap: 8,
                    padding: "8px 12px", borderBottom: "1px solid rgb(var(--ds-fg-rgb) / 0.08)", fontSize: 13,
                  }}>
                    <span style={{
                      fontSize: 10, fontWeight: 700, textTransform: "uppercase",
                      color: t.coluna_kanban === "em_andamento" ? "var(--ds-amber)" : "var(--ds-muted)",
                      minWidth: 84,
                    }}>
                      {COLUNA_LABEL[t.coluna_kanban] ?? "planejado"}
                    </span>
                    <span style={{ flex: 1, color: "var(--ds-text-2)" }}>{t.titulo}</span>
                    {t.bloqueado && (
                      <span style={{ fontSize: 11, color: "var(--ds-red)", fontWeight: 700 }}>bloqueada</span>
                    )}
                    <span style={{ fontSize: 12, color: "var(--ds-muted)", fontWeight: 600 }}>{t.pontos}pt</span>
                  </div>
                ))}
              </div>
            )}

            <span style={lbl}>Contexto da sprint (opcional)</span>
            <p style={{ fontSize: 12, color: "var(--ds-muted)", margin: "2px 0 6px" }}>
              Escreva do seu jeito, sem formatação. O que você contar aqui entra como
              insumo para a IA montar o documento: o porquê da sprint, o que mudou com o
              cliente, o que preocupa. É o que o Kanban não consegue dizer sozinho.
            </p>
            <textarea
              style={ta}
              rows={5}
              placeholder="Ex: essa sprint é curta porque temos feriado na quinta. O cliente pediu para adiantar o dashboard, então o modelo de churn ficou para a próxima. A Ana entra agora e vai pegar as tasks menores para se ambientar."
              value={contextoLivre}
              onChange={(e) => setContextoLivre(e.target.value)}
            />

            {error && <p style={{ color: "var(--ds-red)", fontSize: 13, marginTop: 10 }}>{error}</p>}

            <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", gap: 10, marginTop: 20 }}>
              <button
                className={buttonClass("ghost")} style={buttonStyle("ghost", "sm")}
                onClick={handleEnterManual}
                disabled={loading}
              >
                Escrever sem IA
              </button>
              <div style={{ display: "flex", flexWrap: "wrap", gap: 10 }}>
                <button className={buttonClass("secondary")} style={btnSecondary} onClick={onClose}>Cancelar</button>
                <button className={buttonClass("primary")} style={btnPrimary} onClick={handleContinuarComKanban}>
                  Continuar →
                </button>
              </div>
            </div>
          </>
        )}

        {/* ── STEP: INPUT ── */}
        {step === "importar" && (
          <>
            {sprintNumero > 1 && recomendadas.length > 0 && (
              <div style={banner("yellow")}>
                <strong>
                  {recomendadas.length}{" "}
                  {recomendadas.length === 1 ? "funcionalidade em andamento" : "funcionalidades em andamento"} da sprint anterior:
                </strong>
                <ul style={{ margin: "6px 0 0 16px", padding: 0 }}>
                  {recomendadas.map((f) => (
                    <li key={f.id} style={{ lineHeight: 1.5 }}>{f.id_funcional} — {f.titulo}</li>
                  ))}
                </ul>
              </div>
            )}

            <div style={{ display: "flex", gap: 8, marginBottom: 16 }}>
              <button style={tabBtnStyle(inputTab === "arquivo")} onClick={() => setInputTab("arquivo")}>
                Arquivo / Kanban
              </button>
              <button style={tabBtnStyle(inputTab === "texto")} onClick={() => setInputTab("texto")}>
                Texto
              </button>
            </div>

            {inputTab === "arquivo" && (
              <>
                <div
                  style={dropZone(dragging)}
                  onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
                  onDragLeave={() => setDragging(false)}
                  onDrop={(e) => {
                    e.preventDefault();
                    setDragging(false);
                    const f = e.dataTransfer.files[0];
                    if (f) handleFile(f);
                  }}
                  onClick={() => fileRef.current?.click()}
                >
                  {arquivo ? (
                    <p style={{ margin: 0, fontSize: 13, color: "var(--ds-green)", fontWeight: 600 }}>
                      ✓ {arquivo.name}
                    </p>
                  ) : (
                    <>
                      <p style={{ margin: 0, fontSize: 13, color: "var(--ds-muted)" }}>
                        Arraste o print do kanban aqui, ou clique para selecionar
                      </p>
                      <p style={{ margin: "4px 0 0", fontSize: 11, color: "var(--ds-muted)" }}>
                        PNG, JPG, PDF, DOCX, TXT, MD
                      </p>
                    </>
                  )}
                </div>
                <input
                  ref={fileRef}
                  type="file"
                  accept=".png,.jpg,.jpeg,.webp,.pdf,.docx,.txt,.md"
                  style={{ display: "none" }}
                  onChange={(e) => { const f = e.target.files?.[0]; if (f) handleFile(f); }}
                />
              </>
            )}

            {inputTab === "texto" && (
              <>
                <span style={lbl}>Cole aqui as tasks da sprint</span>
                <textarea
                  style={ta}
                  rows={6}
                  placeholder={"Ex:\n- Criar modelo de ML para previsão de churn — Responsável: Ana\n- Dashboard de métricas semanais — Responsável: Bruno"}
                  value={texto}
                  onChange={(e) => setTexto(e.target.value)}
                />
              </>
            )}

            {error && <p style={{ color: "var(--ds-red)", fontSize: 13, marginTop: 10 }}>{error}</p>}

            <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", gap: 10, marginTop: 20 }}>
              <button
                className={buttonClass("ghost")} style={buttonStyle("ghost", "sm")}
                onClick={() => setStep("input")}
                disabled={loading}
              >
                ← Voltar
              </button>
              <div style={{ display: "flex", flexWrap: "wrap", gap: 10 }}>
                <button className={buttonClass("secondary")} style={btnSecondary} onClick={onClose}>Cancelar</button>
                <button
                  className={buttonClass("primary")} style={{ ...btnPrimary, opacity: loading ? 0.7 : 1 }}
                  onClick={handleAnalisar}
                  disabled={loading}
                >
                  {loading ? "Analisando…" : "Analisar com IA →"}
                </button>
              </div>
            </div>
          </>
        )}

        {/* ── STEP: CORRELAÇÕES ── */}
        {step === "correlacoes" && (
          <>
            {semFuncionalidades && (
              <div style={{ ...banner("yellow"), marginBottom: 16 }}>
                <strong>Projeto sem funcionalidades cadastradas.</strong> Vá à aba <strong>Planejamento</strong> para
                importar do contrato ou adicionar manualmente.
                As tasks ficarão sem funcionalidade associada.
              </div>
            )}

            <div style={tableHeader}>
              <span>Task</span>
              <span>Funcionalidade</span>
              <span />
            </div>

            {correlacoes.map((c, idx) => (
              <div key={idx} style={tableRow}>
                <span style={cellText}>{c.task}</span>
                <select
                  style={sel}
                  value={c.funcionalidade_id ?? ""}
                  onChange={(e) => updateCorrelacaoFunc(idx, e.target.value || null)}
                >
                  <option value="">Sem funcionalidade</option>
                  {funcionalidades.map((f) => (
                    <option key={f.id} value={f.id}>
                      {f.id_funcional} — {f.titulo}
                    </option>
                  ))}
                </select>
                <button style={tinyBtn} onClick={() => removeCorrelacao(idx)} title="Remover task">✕</button>
              </div>
            ))}

            {correlacoes.length === 0 && (
              <p style={{ fontSize: 13, color: "var(--ds-muted)", padding: "12px 0", textAlign: "center" }}>
                Nenhuma task extraída. Adicione manualmente abaixo.
              </p>
            )}

            <div style={{ display: "flex", gap: 8, marginTop: 14, alignItems: "center" }}>
              <input
                style={{ ...sel, flex: 1 }}
                placeholder="Adicionar task manualmente…"
                value={newTask}
                onChange={(e) => setNewTask(e.target.value)}
                onKeyDown={(e) => e.key === "Enter" && addManualTask()}
              />
              <button className={buttonClass("secondary")} style={btnSecondary} onClick={addManualTask}>+ Add</button>
            </div>

            {error && <p style={{ color: "var(--ds-red)", fontSize: 13, marginTop: 10 }}>{error}</p>}

            <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", gap: 10, marginTop: 20 }}>
              <button className={buttonClass("secondary")} style={btnSecondary} onClick={() => setStep("input")}>← Voltar</button>
              <button className={buttonClass("primary")} style={btnPrimary} onClick={() => setStep("form")}>
                Próximo: preencher campos →
              </button>
            </div>
          </>
        )}

        {/* ── STEP: FORMULÁRIO ── */}
        {step === "form" && (
          <>
            {/* Objetivo */}
            <span style={lbl}>
              Objetivo da sprint {aiFilledFields.has("descricao") && <span style={aiBadge}>IA</span>}
            </span>
            <textarea
              style={ta}
              rows={3}
              placeholder="Descreva o objetivo principal da sprint…"
              value={descricao}
              onChange={(e) => setDescricao(e.target.value)}
            />

            {/* Squad */}
            <div style={sectionDivider} />
            <span style={{ ...lbl, marginTop: 16 }}>Squad (membros e papéis)</span>
            <input
              style={inp}
              placeholder="Ex: Gabriel (Gerente), Ana (Analista), João (Analista)"
              value={squad}
              onChange={(e) => setSquad(e.target.value)}
            />

            {/* Período */}
            <div style={sectionDivider} />
            <span style={{ ...lbl, marginTop: 16 }}>Período da sprint {aiFilledFields.has("periodo") && <span style={aiBadge}>IA</span>}</span>
            <div style={{ display: "flex", gap: 10 }}>
              <div style={{ flex: 1 }}>
                <div style={{ fontSize: 11, color: "var(--ds-muted)", marginBottom: 4 }}>Início</div>
                <input type="date" style={inp} value={periodoInicio} onChange={(e) => setPeriodoInicio(e.target.value)} />
              </div>
              <div style={{ flex: 1 }}>
                <div style={{ fontSize: 11, color: "var(--ds-muted)", marginBottom: 4 }}>Fim</div>
                <input type="date" style={inp} value={periodoFim} onChange={(e) => setPeriodoFim(e.target.value)} />
              </div>
            </div>

            {/* Horas */}
            <div style={sectionDivider} />
            <span style={{ ...lbl, marginTop: 16 }}>Capacidade da sprint {aiFilledFields.has("horas") && <span style={aiBadge}>IA</span>}</span>
            <div style={{ display: "flex", gap: 10 }}>
              <div style={{ flex: 1 }}>
                <div style={{ fontSize: 11, color: "var(--ds-muted)", marginBottom: 4 }}>Horas disponíveis</div>
                <input
                  type="number" style={inp} min={0}
                  placeholder="Ex: 80"
                  value={horasDisponiveis}
                  onChange={(e) => setHorasDisponiveis(e.target.value)}
                />
              </div>
              <div style={{ flex: 1 }}>
                <div style={{ fontSize: 11, color: "var(--ds-muted)", marginBottom: 4 }}>Horas estimadas</div>
                <input
                  type="number" style={inp} min={0}
                  placeholder="Ex: 72"
                  value={horasEstimadas}
                  onChange={(e) => setHorasEstimadas(e.target.value)}
                />
              </div>
            </div>

            {/* Dependências */}
            <div style={sectionDivider} />
            <span style={{ ...lbl, marginTop: 16 }}>Dependências externas {aiFilledFields.has("dependencias") && <span style={aiBadge}>IA</span>}</span>
            {dependencias.map((d, i) => (
              <div key={i} style={listRow}>
                <input
                  style={{ ...inp, flex: 2 }}
                  placeholder="Dependência"
                  value={d.item}
                  onChange={(e) => setDependencias((prev) => prev.map((x, j) => j === i ? { ...x, item: e.target.value } : x))}
                />
                <input
                  style={{ ...inp, flex: 1 }}
                  placeholder="Prazo"
                  value={d.prazo}
                  onChange={(e) => setDependencias((prev) => prev.map((x, j) => j === i ? { ...x, prazo: e.target.value } : x))}
                />
                <button style={tinyBtn} onClick={() => setDependencias((prev) => prev.filter((_, j) => j !== i))}>✕</button>
              </div>
            ))}
            <button style={addBtn} onClick={() => setDependencias((prev) => [...prev, { item: "", prazo: "", consequencia: "", confianca: "" }])} disabled={semDependencias}>
              + Adicionar dependência
            </button>
            <label style={{ display: "flex", alignItems: "center", gap: 6, marginTop: 8, fontSize: 13, color: "var(--ds-text-2)" }}>
              <input type="checkbox" checked={semDependencias} onChange={(e) => setSemDependencias(e.target.checked)} />
              Nenhuma dependência externa identificada nesta sprint
            </label>

            {/* Riscos */}
            <div style={sectionDivider} />
            <span style={{ ...lbl, marginTop: 16 }}>Riscos identificados {aiFilledFields.has("riscos") && <span style={aiBadge}>IA</span>}</span>
            {riscos.map((r, i) => (
              <div key={i} style={listRow}>
                <input
                  style={{ ...inp, flex: 2 }}
                  placeholder="Risco"
                  value={r.risco}
                  onChange={(e) => setRiscos((prev) => prev.map((x, j) => j === i ? { ...x, risco: e.target.value } : x))}
                />
                <input
                  style={{ ...inp, flex: 1 }}
                  placeholder="Consequência"
                  value={r.consequencia}
                  onChange={(e) => setRiscos((prev) => prev.map((x, j) => j === i ? { ...x, consequencia: e.target.value } : x))}
                />
                <button style={tinyBtn} onClick={() => setRiscos((prev) => prev.filter((_, j) => j !== i))}>✕</button>
              </div>
            ))}
            <button style={addBtn} onClick={() => setRiscos((prev) => [...prev, { risco: "", consequencia: "" }])} disabled={semRiscos}>
              + Adicionar risco
            </button>
            <label style={{ display: "flex", alignItems: "center", gap: 6, marginTop: 8, fontSize: 13, color: "var(--ds-text-2)" }}>
              <input type="checkbox" checked={semRiscos} onChange={(e) => setSemRiscos(e.target.checked)} />
              Nenhum risco identificado nesta sprint
            </label>

            {/* Carry-over */}
            <div style={sectionDivider} />
            <span style={{ ...lbl, marginTop: 16 }}>Itens carry-over (sprint anterior) {aiFilledFields.has("carryOver") && <span style={aiBadge}>IA</span>}</span>
            {carryOver.map((c, i) => (
              <div key={i} style={listRow}>
                <input
                  style={{ ...inp, flex: 2 }}
                  placeholder="Item não entregue"
                  value={c.item}
                  onChange={(e) => setCarryOver((prev) => prev.map((x, j) => j === i ? { ...x, item: e.target.value } : x))}
                />
                <input
                  style={{ ...inp, flex: 1 }}
                  placeholder="Causa raiz"
                  value={c.causa_raiz}
                  onChange={(e) => setCarryOver((prev) => prev.map((x, j) => j === i ? { ...x, causa_raiz: e.target.value } : x))}
                />
                <button style={tinyBtn} onClick={() => setCarryOver((prev) => prev.filter((_, j) => j !== i))}>✕</button>
              </div>
            ))}
            <button style={addBtn} onClick={() => setCarryOver((prev) => [...prev, { item: "", causa_raiz: "" }])} disabled={semCarryOver}>
              + Adicionar carry-over
            </button>
            <label style={{ display: "flex", alignItems: "center", gap: 6, marginTop: 8, fontSize: 13, color: "var(--ds-text-2)" }}>
              <input type="checkbox" checked={semCarryOver} onChange={(e) => setSemCarryOver(e.target.checked)} />
              Nenhum item de carry-over da sprint anterior
            </label>

            {error && <p style={{ color: "var(--ds-red)", fontSize: 13, marginTop: 12 }}>{error}</p>}

            <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", gap: 10, marginTop: 24 }}>
              <button className={buttonClass("secondary")} style={btnSecondary} onClick={() => setStep("correlacoes")}>← Voltar</button>
              <button className={buttonClass("primary")} style={btnPrimary} onClick={handleGerar}>
                Gerar planning →
              </button>
            </div>
          </>
        )}

        {/* ── STEP: GERANDO ── */}
        {step === "gerando" && (
          <div style={{ textAlign: "center", padding: "40px 0" }}>
            <p style={{ color: "var(--ds-muted)", fontSize: 14 }}>Gerando documentação da sprint…</p>
          </div>
        )}

        {/* ── STEP: MANUAL TEXT ── */}
        {step === "manual_text" && (
          <>
            <div style={{ background: "var(--ds-inner)", border: "1px solid var(--ds-inner-border)", borderRadius: 8, padding: "10px 14px", marginBottom: 16, fontSize: 12, color: "var(--ds-muted)" }}>
              Escreva do jeito que preferir. Não precisa de formatação nenhuma: o texto é
              salvo como o planning desta sprint exatamente como você escrever. Se quiser
              que a IA organize e formate para você, volte e use o caminho normal.
            </div>
            <textarea
              style={{ ...ta, minHeight: 320 }}
              placeholder={`Objetivo da sprint ${sprintNumero}\n\nO que vamos entregar, por quê, e o que ficou de fora.\n\nQuem está em quê, prazos combinados, o que depende do cliente, o que pode dar errado.`}
              value={manualMarkdown}
              onChange={(e) => setManualMarkdown(e.target.value)}
            />
            {error && <p style={{ color: "var(--ds-red)", fontSize: 13, marginTop: 8 }}>{error}</p>}
            <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", gap: 10, marginTop: 20 }}>
              <button className={buttonClass("secondary")} style={btnSecondary} onClick={() => setStep("input")}>← Voltar</button>
              <button
                className={buttonClass("primary")} style={{ ...btnPrimary, opacity: manualSaving ? 0.7 : 1 }}
                onClick={handleSaveManual}
                disabled={manualSaving}
              >
                {manualSaving ? "Salvando…" : "Salvar planning →"}
              </button>
            </div>
          </>
        )}

        {/* ── STEP: DOC ── */}
        {step === "doc" && (
          <>
            <div style={{ ...banner("green"), display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <span>✓ Planning gerado e salvo com sucesso.</span>
              <button
                className={buttonClass("secondary")} style={buttonStyle("secondary", "sm")}
                onClick={handleCopy}
              >
                {copied ? "Copiado!" : "Copiar markdown"}
              </button>
            </div>
            <div style={mdContainer}>
              <ReactMarkdown>{docContent}</ReactMarkdown>
            </div>
            <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "flex-end", marginTop: 16 }}>
              <button className={buttonClass("primary")} style={btnPrimary} onClick={onClose}>Fechar</button>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
