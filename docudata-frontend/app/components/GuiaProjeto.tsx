"use client";
// Guia de configuração do projeto novo (Tech e PTA). Cada passo se marca sozinho quando o projeto tem o que ele pede.
import { useCallback, useEffect, useState, type ReactNode } from "react";
import { getContaGoogle, getRitos, updateContrato, type ContaGoogle as Conta, type Project, type RitosDoProjeto, type SprintWithStatus, type TipoDocumentoContrato } from "../lib/api";
import { ROTULO_CONTRATO } from "../lib/contrato";
import { cardStyle, ds } from "../lib/ds";
import ContaGoogle from "./agenda/ContaGoogle";
import { Button, Chip, Input, ProgressBar } from "./ds";

const DIAS_DE_GUIA = 30;
const RITOS_DO_GUIA = ["planning", "review", "working_day"];

type Passo = { id: string; titulo: string; texto: string; feito: boolean };
type Escolhas = { fechado: boolean; pulados: string[] };
type Aba = "documentos" | "escopo" | "sprints" | "agenda" | "config";

const chave = (projectId: string) => `docudata:guia:${projectId}`;

/** Fica no navegador: fechar o guia é escolha de cada pessoa. Sem acesso ao armazenamento, vale até recarregar. */
function lerEscolhas(projectId: string): Escolhas {
  try {
    const v = JSON.parse(localStorage.getItem(chave(projectId)) ?? "{}");
    return { fechado: v.fechado === true, pulados: Array.isArray(v.pulados) ? v.pulados : [] };
  } catch {
    return { fechado: false, pulados: [] };
  }
}

export function useGuiaProjeto({ project, podeGerir, visaoProduto, releitura, sprints, temFuncionalidades, docsCarregados, docsPendentes, github }: {
  project: Project | null;
  podeGerir: boolean;
  visaoProduto: boolean;
  /** Muda quando os ritos podem ter mudado: troca de aba ou rito vinculado. */
  releitura: string;
  sprints: SprintWithStatus[];
  temFuncionalidades: boolean;
  docsCarregados: boolean;
  docsPendentes: TipoDocumentoContrato[];
  /** Nulo quando a integração com o GitHub não está ativa. */
  github: { conectado: boolean } | null;
}) {
  const [agora] = useState(() => Date.now());
  const id = project?.id ?? null;
  const tech = project?.subarea === "dados";
  const vale = !!project && podeGerir && !visaoProduto && !project.is_delivered
    && agora - new Date(project.created_at).getTime() < DIAS_DE_GUIA * 86_400_000;

  const [escolhas, setEscolhas] = useState<Escolhas | null>(null);
  useEffect(() => { setEscolhas(id ? lerEscolhas(id) : null); }, [id]);
  const guardar = (nova: Escolhas) => {
    setEscolhas(nova);
    try { localStorage.setItem(chave(id!), JSON.stringify(nova)); } catch { /* vale só nesta visita */ }
  };

  // undefined = carregando; null = não ativado no servidor (o passo não aparece).
  const [conta, setConta] = useState<Conta | null | undefined>(undefined);
  const [ritos, setRitos] = useState<RitosDoProjeto | null | undefined>(undefined);
  const carregar = useCallback(async () => {
    if (!vale || !id) return;
    await Promise.all([
      getContaGoogle().then((c) => setConta(c.configurado ? c.conta : null)).catch(() => setConta((antes) => antes ?? null)),
      tech ? getRitos(id).then(setRitos).catch(() => setRitos((antes) => antes ?? null)) : setRitos(null),
    ]);
  }, [vale, id, tech]);
  useEffect(() => { void carregar(); }, [carregar, releitura, sprints]);

  const passos: Passo[] = !project ? [] : [
    { id: "datas", titulo: "Datas do projeto", texto: "O início e o fim do contrato. É com elas que o DocuData compara prazo e escopo.",
      feito: !!project.data_inicio && !!project.data_fim_contratada },
    ...(tech && docsCarregados ? [{ id: "documentos", titulo: "Contrato e PRD", feito: docsPendentes.length === 0,
      texto: `Ficam guardados no projeto e servem para montar o escopo. Falta: ${docsPendentes.map((t) => ROTULO_CONTRATO[t]).join(" e ")}.` }] : []),
    { id: "escopo", titulo: "Escopo", feito: temFuncionalidades,
      texto: tech ? "A IA lê o contrato e o PRD e propõe as funcionalidades. Você revisa e informa a sprint alvo de cada uma."
        : "As funcionalidades do projeto, com a sprint alvo de cada uma. Dá para criar à mão ou pedir à IA que leia um documento." },
    { id: "sprint", titulo: "Planejamento da primeira sprint", feito: sprints.some((s) => s.iniciada && s.tem_planning),
      texto: "Inicie a sprint e faça a planning no card dela. As tasks da sprint entram sozinhas no documento." },
    ...(conta ? [{ id: "google", titulo: "Google Calendar", feito: conta.estado === "conectado" || conta.estado === "indisponivel",
      texto: "Com a sua conta conectada, você marca as reuniões por aqui e a equipe é convidada." }] : []),
    ...(ritos ? [{ id: "ritos", titulo: "Ritos da sprint",
      feito: ritos.sprint !== null && ritos.itens.every((i) => i.status !== "nao_marcado" || !RITOS_DO_GUIA.includes(i.tipo)),
      texto: ritos.sprint === null ? "Planning, review e working day da sprint. Aparecem na Agenda depois que a primeira sprint for iniciada."
        : "Planning, review e working day da sprint. Na Agenda, clique no rito para marcar agora ou vincular uma reunião que já está no seu Google Calendar." }] : []),
    ...(github ? [{ id: "github", titulo: "GitHub", feito: github.conectado, texto: "Com o repositório conectado, os commits entram no contexto dos documentos." }] : []),
  ];
  const carregando = vale && (escolhas === null || conta === undefined || ritos === undefined);
  const completo = passos.every((p) => p.feito);
  const pulados = escolhas?.pulados ?? [];
  return {
    passos, conta: conta ?? null, pulados, recarregar: carregar,
    aberto: vale && !carregando && !completo && !escolhas!.fechado,
    /** Dá para abrir de novo depois de fechar. */
    fechado: vale && !carregando && !completo && escolhas!.fechado,
    /** Os outros avisos do topo esperam: o guia já pede as mesmas coisas. */
    ocupaOTopo: vale && (carregando || (!completo && !escolhas!.fechado)),
    fechar: () => guardar({ fechado: true, pulados }),
    abrir: () => guardar({ fechado: false, pulados: [] }),
    pular: (passo: string) => guardar({ fechado: false, pulados: [...pulados, passo] }),
  };
}

type Guia = ReturnType<typeof useGuiaProjeto>;

function FormDatas({ project, onProjectUpdated }: { project: Project; onProjectUpdated: (p: Project) => void }) {
  const [inicio, setInicio] = useState(project.data_inicio ?? "");
  const [fim, setFim] = useState(project.data_fim_contratada ?? "");
  const [salvando, setSalvando] = useState(false);
  const [erro, setErro] = useState("");

  async function salvar(e: React.FormEvent) {
    e.preventDefault();
    if (!inicio || !fim) { setErro("Preencha o início e o fim."); return; }
    if (fim < inicio) { setErro("O fim não pode ser antes do início."); return; }
    setSalvando(true);
    setErro("");
    try {
      onProjectUpdated(await updateContrato(project.id, { data_inicio: inicio, data_fim_contratada: fim }));
    } catch (err) {
      setErro(err instanceof Error ? err.message : "Não foi possível salvar as datas.");
    } finally {
      setSalvando(false);
    }
  }
  const rotulo = { display: "flex", flexDirection: "column", gap: 6, fontSize: 12.5, color: ds.muted } as const;
  return (
    <form onSubmit={salvar} style={{ display: "flex", alignItems: "flex-end", gap: 10, flexWrap: "wrap" }}>
      <label style={rotulo}>Início<Input type="date" value={inicio} onChange={(e) => setInicio(e.target.value)} style={{ width: 170 }} /></label>
      <label style={rotulo}>Fim contratado<Input type="date" value={fim} onChange={(e) => setFim(e.target.value)} style={{ width: 170 }} /></label>
      <Button variant="primary" type="submit" disabled={salvando}>{salvando ? "Salvando…" : "Salvar datas"}</Button>
      {erro && <span role="alert" style={{ flexBasis: "100%", fontSize: 12.5, color: ds.red }}>{erro}</span>}
    </form>
  );
}

export default function GuiaProjeto({ guia, project, voltar, prdPendente, onSemPrd, onAba, onProjectUpdated }: {
  guia: Guia;
  project: Project;
  /** Para onde o Google devolve quem conectar a conta. */
  voltar: string;
  prdPendente: boolean;
  onSemPrd: () => Promise<void>;
  onAba: (aba: Aba) => void;
  onProjectUpdated: (p: Project) => void;
}) {
  const [escolhido, setEscolhido] = useState<string | null>(null);
  const [erro, setErro] = useState("");
  const { passos, pulados } = guia;
  const prontos = passos.filter((p) => p.feito).length;
  const aberto = passos.find((p) => p.id === escolhido && !p.feito) ?? passos.find((p) => !p.feito && !pulados.includes(p.id));

  if (guia.fechado) {
    return (
      <div style={{ display: "flex", justifyContent: "flex-end", margin: "-8px 0 14px" }}>
        <Button size="sm" variant="ghost" onClick={guia.abrir}>Continuar a configuração ({prontos} de {passos.length})</Button>
      </div>
    );
  }
  if (!guia.aberto) return null;

  const ir = (aba: Aba, texto: string) => <Button variant="primary" onClick={() => onAba(aba)}>{texto}</Button>;
  const acoes: Record<string, ReactNode> = {
    datas: <FormDatas project={project} onProjectUpdated={onProjectUpdated} />,
    documentos: (
      <>
        {ir("documentos", "Anexar em Documentos")}
        {prdPendente && <Button onClick={() => { setErro(""); onSemPrd().catch((e: Error) => setErro(e.message)); }}>Este projeto não tem PRD</Button>}
      </>
    ),
    escopo: ir("escopo", "Abrir Escopo"),
    sprint: ir("sprints", "Abrir Sprints"),
    google: guia.conta && <ContaGoogle conta={guia.conta} voltar={voltar} onMudou={() => void guia.recarregar()} />,
    ritos: ir("agenda", "Abrir Agenda"),
    github: ir("config", "Conectar repositório"),
  };

  return (
    <section aria-label="Configure o projeto" style={{ ...cardStyle, padding: 20, margin: "0 0 24px", display: "flex", flexDirection: "column", gap: 16 }}>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12 }}>
        <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
          <h2 style={{ margin: 0, fontSize: 16, fontWeight: 700, color: ds.white }}>Configure o projeto</h2>
          <span style={{ fontSize: 13.5, color: ds.muted }}>{prontos} de {passos.length} passos prontos</span>
        </div>
        <Button size="sm" variant="ghost" onClick={guia.fechar}>Fechar guia</Button>
      </div>
      <ProgressBar pct={(100 * prontos) / passos.length} height={4} label="Passos prontos" />
      <ol style={{ listStyle: "none", margin: 0, padding: 0, display: "flex", flexDirection: "column" }}>
        {passos.map((p, n) => {
          const ativo = p === aberto;
          const pulado = !p.feito && !ativo && pulados.includes(p.id);
          return (
            <li key={p.id} aria-current={ativo ? "step" : undefined} style={{ display: "flex", gap: 12, padding: "10px 12px", borderRadius: 10, background: ativo ? ds.surface2 : "transparent" }}>
              <span aria-hidden style={{
                flex: "none", width: 24, height: 24, borderRadius: 999, display: "inline-flex", alignItems: "center", justifyContent: "center", fontSize: 12, fontWeight: 700,
                border: `1px solid ${p.feito ? ds.greenLine : ds.borderStrong}`, background: p.feito ? ds.greenSoft : "transparent", color: p.feito ? ds.green : ds.text2,
              }}>{p.feito ? "✓" : n + 1}</span>
              <div style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column", gap: 10 }}>
                <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 10, minHeight: 24 }}>
                  {p.feito || ativo
                    ? <span style={{ fontSize: 14, fontWeight: ativo ? 700 : 500, color: ativo ? ds.white : ds.text2 }}>{p.titulo}</span>
                    : (
                      <button type="button" onClick={() => setEscolhido(p.id)}
                        style={{ flex: 1, textAlign: "left", background: "none", border: 0, padding: 0, cursor: "pointer", fontFamily: "inherit", fontSize: 14, fontWeight: 500, color: ds.text2 }}>
                        {p.titulo}
                      </button>
                    )}
                  {p.feito ? <Chip tone="green">Pronto</Chip> : pulado && <Chip>Pulado</Chip>}
                </div>
                {ativo && (
                  <>
                    <p style={{ margin: 0, maxWidth: 640, fontSize: 13.5, lineHeight: 1.6, color: ds.text2 }}>{p.texto}</p>
                    <div style={{ display: "flex", flexWrap: "wrap", alignItems: "flex-end", gap: 10 }}>
                      {acoes[p.id]}
                      <Button variant="ghost" onClick={() => { setEscolhido(null); guia.pular(p.id); }}>Pular por enquanto</Button>
                    </div>
                    {erro && <span role="alert" style={{ fontSize: 12.5, color: ds.red }}>{erro}</span>}
                  </>
                )}
              </div>
            </li>
          );
        })}
      </ol>
    </section>
  );
}
