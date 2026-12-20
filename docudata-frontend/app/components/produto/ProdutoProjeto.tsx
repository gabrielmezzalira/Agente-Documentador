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
import Agenda from "./Agenda";
import Documentos from "./Documentos";
import Sprints from "./Sprints";
import TasksProduto from "./TasksProduto";
import Tecnologias from "./Tecnologias";
import VisaoGeral from "./VisaoGeral";
import type { AbaProduto } from "./perfil";
import { visaoSemServidor } from "./semServidor";
import { Adicionar, CampoEditavel, EdicaoContexto, botao, botaoLink, botaoPrimario, entrada, useEdicao, type Edicao } from "./edicao";
import { APreencher } from "./ui";

const NOME_LINK = { figjam: "FigJam", prototipo: "Protótipo", business_case: "Business Case", drive: "Drive" } as const;

/** Links fixos (só os que existem; sem nenhum, "+ Adicionar link") e pontos focais do cliente. */
function Cabecalho({ visao }: { visao: ProdutoVisao }) {
  const { pode, projectId, executar } = useEdicao();
  const [tipo, setTipo] = useState<keyof typeof NOME_LINK>("figjam");
  const [url, setUrl] = useState("");
  return (
    <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: "8px 18px", fontSize: 13, color: "var(--ds-muted)" }}>
      <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
        Pontos focais{" "}
        <CampoEditavel rotulo="pontos focais" valor={visao.projeto.pontos_focais} largura={280}
          mostrar={<b style={{ color: "var(--ds-text-2)", fontWeight: 500 }}>{visao.projeto.pontos_focais}</b>}
          onSalvar={(v) => produtoApi.projeto(projectId, { pontos_focais: v })} />
      </span>
      <span style={{ display: "inline-flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
        {visao.links.map((l) => (
          <span key={l.id} style={{ display: "inline-flex", alignItems: "center", gap: 4 }}>
            <a href={l.url} target="_blank" rel="noopener noreferrer"
               style={{ color: "var(--ds-green)", textDecoration: "none", border: "1px solid var(--ds-border)", borderRadius: 8, padding: "3px 9px", fontSize: 12.5 }}>
              {NOME_LINK[l.tipo]} ↗
            </a>
            {pode && <button type="button" aria-label={`Remover link ${NOME_LINK[l.tipo]}`} style={{ ...botaoLink, color: "var(--ds-muted)" }}
              onClick={() => void executar(() => produtoApi.apagarLink(l.id))}>×</button>}
          </span>
        ))}
        {!visao.links.length && <span>Nenhum link cadastrado</span>}
        {pode ? (
          <Adicionar rotulo="Adicionar link">
            {(fechar) => (
              <>
                <select aria-label="Tipo de link" value={tipo} onChange={(e) => setTipo(e.target.value as keyof typeof NOME_LINK)} style={entrada}>
                  {Object.entries(NOME_LINK).map(([k, n]) => <option key={k} value={k}>{n}</option>)}
                </select>
                <input aria-label="Endereço do link" type="url" placeholder="https://" value={url} onChange={(e) => setUrl(e.target.value)} style={{ ...entrada, width: 260 }} />
                <button type="button" style={botaoPrimario} onClick={async () => {
                  if (await executar(() => produtoApi.definirLink(projectId, tipo, url.trim()))) { setUrl(""); fechar(); }
                }}>Salvar</button>
                <button type="button" style={botao} onClick={fechar}>Cancelar</button>
              </>
            )}
          </Adicionar>
        ) : !visao.links.length && <APreencher>+ Adicionar link</APreencher>}
      </span>
    </div>
  );
}

export interface ProdutoProjetoProps {
  project: Project;
  aba: AbaProduto;
  onAba: (aba: AbaProduto) => void;
  sprints: SprintWithStatus[];
  funcionalidades: FuncionalidadeResponse[];
  operacionais: OperacionalResponse[];
  docs: GeneratedDoc[];
  /** Linha de documento gerado da tela de sempre (abrir, editar, exportar, PDF). */
  renderDoc: (doc: GeneratedDoc) => ReactNode;
  /** Gestão do projeto (gerente vinculado, líder, owner). */
  podeGerir: boolean;
}

function hojeLocal(): string {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

export default function ProdutoProjeto(props: ProdutoProjetoProps) {
  const { project, aba, onAba, sprints, funcionalidades, operacionais, docs, renderDoc, podeGerir } = props;
  const [visao, setVisao] = useState<ProdutoVisao | null>(null);
  const [tasks, setTasks] = useState<TaskKanbanResponse[]>([]);
  const [erro, setErro] = useState<string | null>(null);
  const [carregando, setCarregando] = useState(true);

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
    ativo: !!visao?.ativo,
    projectId: project.id,
    executar: async (fn) => {
      setErro(null);
      try { await fn(); await carregar(); return true; }
      catch (e) { setErro((e as Error).message || "Não foi possível salvar"); return false; }
    },
  }), [podeGerir, visao?.ativo, project.id, carregar]);

  if (carregando) return <p style={{ color: "var(--ds-muted)", fontSize: 13 }}>Carregando…</p>;
  if (!visao) return <ErrorNotice>{erro ?? "Não foi possível carregar o projeto."}</ErrorNotice>;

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
      <Cabecalho visao={visao} />
      {aba === "p_visao" && <VisaoGeral visao={visao} tasks={tasks} onAba={onAba} />}
      {aba === "p_sprints" && <Sprints visao={visao} />}
      {aba === "p_tasks" && <TasksProduto visao={visao} tasks={tasks} operacionais={operacionais} funcionalidades={funcionalidades} sprints={sprints} project={project} onMudou={carregar} />}
      {aba === "p_agenda" && <Agenda visao={visao} />}
      {aba === "p_tecnologias" && <Tecnologias visao={visao} clienteNome={project.client} />}
      {aba === "p_documentos" && <Documentos visao={visao} projectId={project.id} projectName={project.name} docs={docs} renderDoc={renderDoc} />}
    </div>
    </EdicaoContexto.Provider>
  );
}
