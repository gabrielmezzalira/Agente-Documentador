"use client";
// Tela do projeto de Produto: carrega a visão do servidor (ou monta a de reserva
// com o que já existe) e desenha a aba pedida. Métricas e Configurações não
// passam por aqui: são as de sempre, no page.tsx.
import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";
import {
  getProdutoVisao, listTasksKanban, produtoApi,
  type FuncionalidadeResponse, type GeneratedDoc, type OperacionalResponse, type ProdutoVisao,
  type Project, type SprintWithStatus, type TaskKanbanResponse,
} from "../../lib/api";
import { ErrorNotice } from "../ds";
import { useSomenteLeitura } from "../AuthGuard";
import Agenda from "./Agenda";
import Documentos from "./Documentos";
import DocumentacaoInicial from "../DocumentacaoInicial";
import ListaLinks from "./ListaLinks";
import Sprints from "./Sprints";
import TasksProduto from "./TasksProduto";
import Tecnologias from "./Tecnologias";
import VisaoGeral from "./VisaoGeral";
import type { AbaProduto } from "./perfil";
import { visaoSemServidor } from "./semServidor";
import Cabecalho from "./Cabecalho";
import { EdicaoContexto, type Edicao } from "./edicao";

export interface ProdutoProjetoProps {
  project: Project;
  /** Aba de Produto aberta; null nas abas comuns (Escopo, Métricas, Configurações): aí só o cabeçalho. */
  aba: AbaProduto | null;
  /** Número da sprint do selo no topo da tela, para mostrar o nome dela ao lado. */
  sprintNumero: number | null;
  onAba: (aba: AbaProduto) => void;
  sprints: SprintWithStatus[];
  funcionalidades: FuncionalidadeResponse[];
  operacionais: OperacionalResponse[];
  docs: GeneratedDoc[];
  /** Linha de documento gerado da tela de sempre (abrir, editar, exportar, PDF). */
  renderDoc: (doc: GeneratedDoc) => ReactNode;
  onDocCriado: (doc: GeneratedDoc) => void;
  /** Gestão do projeto (gerente vinculado, líder, owner). */
  podeGerir: boolean;
}

function hojeLocal(): string {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

export default function ProdutoProjeto(props: ProdutoProjetoProps) {
  const { project, aba, sprintNumero, onAba, sprints, funcionalidades, operacionais, docs, renderDoc, onDocCriado, podeGerir } = props;
  const [visao, setVisao] = useState<ProdutoVisao | null>(null);
  const [tasks, setTasks] = useState<TaskKanbanResponse[]>([]);
  const [erro, setErro] = useState<string | null>(null);
  const [carregando, setCarregando] = useState(true);
  const somenteLeitura = useSomenteLeitura();

  const carregar = useCallback(async () => {
    setErro(null);
    try {
      const [v, ts] = await Promise.all([
        getProdutoVisao(project.id).catch((e: Error) => { setErro(e.message); return null; }),
        listTasksKanban({ project_id: project.id }),
      ]);
      setTasks(ts);
      setVisao(v ?? visaoSemServidor(sprints, funcionalidades, ts, operacionais, hojeLocal()));
    } catch {
      setErro("Não foi possível carregar as tasks do projeto.");
    } finally {
      setCarregando(false);
    }
  }, [project.id, sprints, funcionalidades, operacionais]);

  useEffect(() => { void carregar(); }, [carregar]);

  const edicao = useMemo<Edicao>(() => ({
    pode: podeGerir && !!visao?.ativo,
    ativo: !!visao?.ativo && !somenteLeitura,
    projectId: project.id,
    executar: async (fn) => {
      setErro(null);
      try { await fn(); await carregar(); return true; }
      catch (e) { setErro((e as Error).message || "Não foi possível salvar"); return false; }
    },
  }), [podeGerir, visao?.ativo, somenteLeitura, project.id, carregar]);

  if (carregando) return aba ? <p style={{ color: "var(--ds-muted)", fontSize: 13 }}>Carregando…</p> : null;
  if (!visao) return aba ? <ErrorNotice>{erro ?? "Não foi possível carregar o projeto."}</ErrorNotice> : null;
  const cabecalho = <Cabecalho visao={visao} sprintNumero={sprintNumero} />;
  if (!aba) return <EdicaoContexto.Provider value={edicao}>{cabecalho}</EdicaoContexto.Provider>;

  return (
    <EdicaoContexto.Provider value={edicao}>
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      {!visao.ativo && (
        <div role="status" style={{ padding: "10px 14px", borderRadius: 10, fontSize: 12.5, color: "var(--ds-text-2)", border: "1px dashed var(--ds-border-strong)", background: "rgb(var(--ds-fg-rgb) / 0.03)" }}>
          Campos de Produto ainda não ativados no servidor. A tela mostra o que o DocuData já tem; semanas das sprints,
          prazos, agenda, Drive e combinados aparecem como “[a preencher]”.
        </div>
      )}
      {erro && <ErrorNotice>{erro}</ErrorNotice>}
      {podeGerir && !visao.ativo && (
        <p style={{ margin: 0, fontSize: 12, color: "var(--ds-muted)" }}>A edição aparece quando o servidor novo for publicado.</p>
      )}
      {cabecalho}
      {aba === "p_visao" && <VisaoGeral visao={visao} tasks={tasks} onAba={onAba} />}
      {aba === "p_sprints" && <Sprints visao={visao} />}
      {aba === "p_tasks" && <TasksProduto visao={visao} tasks={tasks} operacionais={operacionais} funcionalidades={funcionalidades} sprints={sprints} project={project} onMudou={carregar} />}
      {aba === "p_agenda" && <Agenda visao={visao} />}
      {aba === "p_tecnologias" && <Tecnologias visao={visao} clienteNome={project.client} />}
      {aba === "p_documentos" && <Documentos visao={visao} projectId={project.id} projectName={project.name} docs={docs} renderDoc={renderDoc} />}
      {aba === "p_links" && (
        <ListaLinks links={visao.links} documento={<DocumentacaoInicial projectId={project.id} docs={docs} renderDoc={renderDoc} onCriado={onDocCriado} podeGerir={podeGerir} />}
          definir={(tipo, url) => produtoApi.definirLink(project.id, tipo, url)} apagar={produtoApi.apagarLink} />
      )}
    </div>
    </EdicaoContexto.Provider>
  );
}
