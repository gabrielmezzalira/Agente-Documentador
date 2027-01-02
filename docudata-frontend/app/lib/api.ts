// Sempre relativo (mesma origem do frontend): o Next.js reescreve /api/* para
// o backend (ver `rewrites()` em next.config.ts). Chamar o backend direto
// (domínio diferente) faria do cookie de sessão um cookie de terceiro, que o
// Safari — desktop e iOS — bloqueia por padrão desde 2020.
export const API = "/api";

// Leituras que mudam pouco e são pedidas por várias telas ao mesmo tempo (shell,
// paleta ⌘K, página). Chamadas iguais em andamento viram uma só e o resultado
// vale por 30 s. Qualquer escrita (POST/PATCH/PUT/DELETE) esvazia o cache, então
// o que o usuário acabou de salvar nunca aparece defasado.
const CACHEAVEIS = [/^\/api\/auth\/me$/, /^\/api\/projects\?/, /^\/api\/metodologia/];
const TTL_CACHE_MS = 30_000;
const cacheGet = new Map<string, { t: number; p: Promise<Response> }>();

export function apiFetch(input: string, init?: RequestInit): Promise<Response> {
  const metodo = (init?.method ?? "GET").toUpperCase();
  const cacheavel = metodo === "GET" && !init?.body && CACHEAVEIS.some((r) => r.test(input));
  if (metodo !== "GET") cacheGet.clear();
  if (cacheavel) {
    const e = cacheGet.get(input);
    if (e && Date.now() - e.t < TTL_CACHE_MS) return e.p.then((r) => r.clone());
  }
  const p = requisitar(input, init);
  if (cacheavel) {
    cacheGet.set(input, { t: Date.now(), p });
    p.then((r) => { if (!r.ok) cacheGet.delete(input); }, () => cacheGet.delete(input));
    return p.then((r) => r.clone());
  }
  return p.finally(() => { if (metodo !== "GET") cacheGet.clear(); });
}

function requisitar(input: string, init?: RequestInit): Promise<Response> {
  return globalThis.fetch(input, { ...init, credentials: "include" }).then((res) => {
    // Sessão expira em 8h. Sem isso, a aba continua parecendo logada (o badge
    // de usuário vem do estado carregado na abertura da página) e toda ação
    // falha com "Erro ao salvar" genérico, sem explicar o motivo — confunde
    // gerente achando que é bug do formulário, não sessão vencida.
    if (res.status === 401 && typeof window !== "undefined") {
      const path = window.location.pathname;
      if (!["/login", "/cadastro", "/esqueci-senha", "/redefinir-senha"].includes(path)) {
        window.location.href = "/login";
      }
    }
    return res;
  });
}

export type Cargo = "owner" | "lider" | "gerente" | "operacional" | "cto" | "coo" | "operacoes";

export interface MeResponse {
  nome: string;
  email: string;
  cargo: Cargo;
}

export interface LoginResponse {
  nome: string;
  cargo: Cargo;
}

export interface OperacionalSemConta {
  operacional_id: string;
  nome: string;
  project_id: string;
  project_name: string;
}

export async function login(email: string, senha: string): Promise<LoginResponse> {
  const res = await apiFetch(`${API}/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, senha }),
  });
  if (res.status === 401) throw new Error("Email ou senha inválidos");
  if (!res.ok) throw new Error("Erro ao fazer login");
  return res.json();
}

export async function forgotPassword(email: string): Promise<{ message: string }> {
  const res = await apiFetch(`${API}/auth/forgot-password`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email }),
  });
  if (!res.ok) throw new Error("Erro ao solicitar redefinição de senha");
  return res.json();
}

export async function resetPassword(token: string, novaSenha: string): Promise<{ message: string }> {
  const res = await apiFetch(`${API}/auth/reset-password`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ token, nova_senha: novaSenha }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error((err as { detail?: string }).detail ?? "Erro ao redefinir senha");
  }
  return res.json();
}

export async function logout(): Promise<void> {
  await apiFetch(`${API}/auth/logout`, { method: "POST" });
}

export async function getMe(): Promise<MeResponse> {
  const res = await apiFetch(`${API}/auth/me`);
  if (!res.ok) throw new Error("Não autenticado");
  return res.json();
}

export async function listOperacionaisSemConta(): Promise<OperacionalSemConta[]> {
  const res = await apiFetch(`${API}/auth/operacionais-sem-conta`);
  if (!res.ok) throw new Error("Erro ao buscar operacionais");
  return res.json();
}

/** E-mail que a pessoa acabou de confirmar no Google, ou null. O Google é opcional no cadastro. */
export async function getEmailConfirmado(): Promise<{ email: string; nome: string } | null> {
  const res = await apiFetch(`${API}/auth/google/cadastro`);
  return res.ok ? res.json() : null;
}

export async function signupClaim(
  operacional_id: string,
  email: string | undefined, // undefined = usa o confirmado no Google
  senha: string,
  github_login?: string,
  github_email?: string,
): Promise<LoginResponse> {
  const res = await apiFetch(`${API}/auth/signup/claim`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      operacional_id, email, senha,
      github_login: github_login || undefined,
      github_email: github_email || undefined,
    }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error((err as { detail?: string }).detail ?? "Erro ao criar conta");
  }
  return res.json();
}

export async function signupNovo(
  nome: string,
  email: string | undefined, // undefined = usa o confirmado no Google
  senha: string,
  github_login?: string,
  github_email?: string,
): Promise<LoginResponse> {
  const res = await apiFetch(`${API}/auth/signup/novo`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      nome, email, senha,
      github_login: github_login || undefined,
      github_email: github_email || undefined,
    }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error((err as { detail?: string }).detail ?? "Erro ao criar conta");
  }
  return res.json();
}

export interface ValidationError422 {
  tipo_detectado: string;
  tipo_esperado: string;
  mensagem: string;
  pode_forcar: boolean;
}

export class ValidationError extends Error {
  readonly detail: ValidationError422;
  constructor(detail: ValidationError422) {
    super(detail.mensagem);
    this.name = "ValidationError";
    this.detail = detail;
  }
}

export interface Project {
  id: string;
  name: string;
  client: string;
  subarea: Subarea;
  description?: string;
  is_delivered: boolean;
  created_at: string;
  last_ingestion_at?: string | null;
  data_inicio?: string | null;
  data_fim_contratada?: string | null;
  tolerancia_desvio_pontos?: number | null;
  periodo_garantia_dias?: number | null;
  arquetipo?: "padrao" | "consultoria_discovery";
  gerente_email?: string | null;
  modo_trabalho: "ATRIBUICAO" | "PULL";
  modo_avaliacao: "PONTOS_ATRIBUIDOS" | "PONTOS_RELATIVO";
  pull_piso_pontos: number;
  pull_teto: number;
  wip_config?: { por_pessoa?: number | null; por_coluna_em_andamento?: number | null } | null;
  /** Só na lista de projetos: sprint atual e gerente vinculado (o gerente não vem para operacional). */
  sprint_atual?: number | null;
  gerente_nome?: string | null;
  /** Papel da pessoa neste projeto: gerente só onde está vinculado; onde é só da equipe, "operacional". */
  meu_papel?: Cargo | null;
  /** O que a tela do projeto tem, decidido pelo servidor a partir da subárea guardada.
   * Ausente quando o backend publicado ainda é anterior à visão de Produto. */
  perfil?: PerfilProjeto;
}

export type Subarea = "dados" | "dev" | "pta";

export interface PerfilProjeto {
  visao: "tech" | "produto" | "pta";
  abas: string[];
  varios_responsaveis: boolean;
  tem_cerimonias: boolean;
  tem_semanas_de_sprint: boolean;
  /** GitHub: commits no contexto. Produto não tem repositório. Ausente em backend antigo. */
  tem_repositorios?: boolean;
  /** Contrato e PRD exigidos nesta área. Ausente em backend antigo: nada é cobrado. */
  documentos_obrigatorios?: TipoDocumentoContrato[];
}

export interface GeminiApiKeyStatus {
  configured: boolean;
  key_hint: string | null;
  updated_at: string | null;
}

export interface GitHubCapabilities {
  enabled: boolean;
  configured: boolean;
  subareas: Subarea[];
  app_slug: string | null;
}

export interface GitHubRepositoryCandidate {
  github_repository_id: number;
  full_name: string;
  html_url: string;
  default_branch: string | null;
  pushed_at: string | null;
  private: boolean;
  connection_status: "available" | "connected_here" | "unavailable";
}

export interface GitHubRepositorySelection {
  repositories: GitHubRepositoryCandidate[];
  manage_url: string | null;
  repository_scope: "all" | "selected" | "unknown";
  has_more: boolean;
}

export interface ProjectRepository {
  id: string;
  project_id: string;
  github_repository_id: number;
  full_name: string;
  html_url: string;
  default_branch: string | null;
  active: boolean;
  permission_status: "active" | "revoked" | "disconnected";
  connected_at: string;
  updated_at: string;
}

export interface StackSearchResult {
  project_id: string;
  project_name: string;
  client: string;
  sprints: number[];
  sample_context: string;
}

export interface StackSearchResponse {
  query: string;
  results: StackSearchResult[];
}

export interface Ingestion {
  id: string;
  project_id: string;
  sprint_number: number;
  file_name?: string;
  file_type?: string;
  tipo_documentacao?: "planning" | "daily" | "review" | "outro" | "commit" | null;
  extracted_content?: {
    resumo?: string;
    tarefas?: string[];
    decisoes?: string[];
    problemas?: string[];
    contexto_cliente?: string;
    proximos_passos?: string[];
    tecnologias?: string[];
    tecnologias_removidas?: string[];
    _meta_autor?: string;
    _meta_data_commit?: string;
    _meta_commit_msg?: string;
    _meta_branch?: string;
    _meta_repository?: string;
    _meta_commit_sha?: string;
    _meta_commit_url?: string;
    _meta_autor_login?: string;
    _meta_autor_email?: string;
    _meta_committer?: string;
    _meta_committer_login?: string;
    _meta_pusher?: string;
    _meta_sender?: string;
  };
  input_tokens?: number;
  output_tokens?: number;
  cost_usd?: number;
  source_repository_id?: string | null;
  source_repository_full_name?: string | null;
  source_commit_sha?: string | null;
  source_branch?: string | null;
  source_url?: string | null;
  source_diff_stat?: string | null;
  created_at: string;
}

export interface GeneratedDoc {
  id: string;
  doc_type: string;
  /** Nome dado pelo gerente; nulo = nome do tipo. */
  title?: string | null;
  sprint_number?: number;
  content: string;
  created_at: string;
}

export interface Sprint {
  id: string;
  project_id: string;
  numero: number;
  iniciada: boolean;
  /** Saúde marcada pelo gerente na sprint (o backend já devolve; a visão de CS usa na linha do tempo). */
  status_saude?: "verde" | "amarelo" | "vermelho" | null;
  created_at: string;
  updated_at: string;
}

/** Retorno do GET /projects/{id}/sprints — Sprint + agregados de mínimo obrigatório. */
export interface SprintWithStatus extends Sprint {
  tem_planning: boolean;
  /** Sprint de mais de uma semana tem uma planning por semana. */
  plannings_count?: number;
  tem_review: boolean;
  dailys_count: number;
  ingestions_count: number;
  docs_gerados_count: number;
  pendencias: string[];          // subset de ['planning','review']
  previsto: number;
  planejado_no_inicio: number;
  surgiu_na_sprint: number;
  avaliacao_completa_em?: string | null;
  avaliados_count: number;
  elegiveis_avaliacao_count: number;
}

export interface AvaliacaoAnterior {
  avaliacao_id: string;
  project_name: string;
  criado_em: string;
  resposta_1: number;
  resposta_2: number;
  resposta_3: number;
  resposta_4: number;
  resposta_5: number | null;
  resposta_6: number | null;
  resposta_7: number | null;
}

export interface PendenciaAvaliacao {
  operacional_id: string;
  nome: string;
  ultima_avaliacao_outro_projeto: AvaliacaoAnterior | null;
}

export interface AvaliacaoGerente {
  id: string;
  operacional_id: string;
  gerente_id: string;
  sprint_id: string;
  resposta_1: number;
  resposta_2: number;
  resposta_3: number;
  resposta_4: number;
  resposta_5: number | null;
  resposta_6: number | null;
  resposta_7: number | null;
  reaproveitada_de: string | null;
  criado_em: string;
  editavel_ate: string;
}

export interface TechTimelineEntry {
  tecnologia: string;
  introduzida_em: number;
  abandonada_em: number | null;   // null = ainda em uso
}

export interface TechTimeline {
  em_uso_atual: string[];
  timeline: TechTimelineEntry[];
}

export type SprintDocType = "planning" | "daily" | "review";

export interface SprintDocResponse {
  ingestion_id: string;
  doc_id: string;
  doc_type: SprintDocType;
  sprint_number: number;
  content: string;
  created_at: string;
}

export async function listProjects(subarea: Subarea): Promise<Project[]> {
  const res = await apiFetch(`${API}/projects?subarea=${encodeURIComponent(subarea)}`);
  if (!res.ok) throw new Error("Erro ao buscar projetos");
  return res.json();
}

export async function getProject(id: string): Promise<Project> {
  const res = await apiFetch(`${API}/projects/${id}`);
  if (!res.ok) {
    const body = await res.json().catch(() => null);
    const detail = typeof body?.detail === "string" ? body.detail : "Projeto não encontrado";
    throw Object.assign(new Error(detail), { status: res.status });
  }
  return res.json();
}

export interface GerenteProjeto {
  pessoa_id: string;
  nome: string;
  email: string | null;
  criado_em?: string | null;
}

export interface CandidatoGerente {
  pessoa_id: string;
  nome: string;
  email: string | null;
  cargo?: string | null;
}

async function erroApi(res: Response, fallback: string): Promise<Error> {
  const body = await res.json().catch(() => null);
  const detail = typeof body?.detail === "string" ? body.detail : fallback;
  return Object.assign(new Error(detail), { status: res.status });
}

export async function listGerentesProjeto(projectId: string): Promise<GerenteProjeto[]> {
  const res = await apiFetch(`${API}/projects/${projectId}/gerentes`);
  if (!res.ok) throw await erroApi(res, "Erro ao buscar gerentes do projeto");
  return res.json();
}

export async function listCandidatosGerente(projectId: string): Promise<CandidatoGerente[]> {
  const res = await apiFetch(`${API}/projects/${projectId}/gerentes/candidatos`);
  if (!res.ok) throw await erroApi(res, "Erro ao buscar candidatos a gerente");
  return res.json();
}

export async function vincularGerente(projectId: string, pessoaId: string): Promise<GerenteProjeto[]> {
  const res = await apiFetch(`${API}/projects/${projectId}/gerentes`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ pessoa_id: pessoaId }),
  });
  if (!res.ok) throw await erroApi(res, "Erro ao vincular gerente");
  return res.json();
}

export async function desvincularGerente(projectId: string, pessoaId: string): Promise<void> {
  const res = await apiFetch(`${API}/projects/${projectId}/gerentes/${pessoaId}`, { method: "DELETE" });
  if (!res.ok) throw await erroApi(res, "Erro ao remover gerente");
}

export async function updateContrato(
  projectId: string,
  data: {
    data_inicio?: string | null;
    data_fim_contratada?: string | null;
    tolerancia_desvio_pontos?: number | null;
    periodo_garantia_dias?: number | null;
    arquetipo?: "padrao" | "consultoria_discovery";
  }
): Promise<Project> {
  const res = await apiFetch(`${API}/projects/${projectId}/contrato`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error((err as { detail?: string }).detail ?? "Erro ao atualizar dados de contrato");
  }
  return res.json();
}

export async function updateGerenteEmail(projectId: string, email: string | null): Promise<Project> {
  const res = await apiFetch(`${API}/projects/${projectId}/gerente-email`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ gerente_email: email || null }),
  });
  if (!res.ok) throw new Error("Erro ao atualizar email do gerente");
  return res.json();
}

export async function updateProjectSubarea(
  projectId: string,
  subarea: Subarea,
): Promise<Project> {
  const res = await apiFetch(`${API}/projects/${projectId}/subarea`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ subarea }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error((err as { detail?: string }).detail ?? "Erro ao alterar subárea do projeto");
  }
  return res.json();
}

export interface ConfiguracaoHistoricoEntry {
  id: string;
  project_id: string;
  campo: "modo_trabalho" | "modo_avaliacao" | "wip_por_pessoa";
  valor_anterior: string | null;
  valor_novo: string;
  usuario_email: string;
  criado_em: string;
}

export interface ModosProjetoInput {
  pull_piso_pontos?: number;
  pull_teto?: number;
}

export async function updateProjectModos(projectId: string, data: ModosProjetoInput): Promise<Project> {
  const res = await apiFetch(`${API}/projects/${projectId}/modos`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error((err as { detail?: string }).detail ?? "Erro ao atualizar modos do projeto");
  }
  return res.json();
}

export interface MigracaoPreview {
  entrando_na_fila: number;
  mantem_responsavel: number;
  sem_alteracao: number;
}

export async function previewMigrarModo(
  projectId: string,
  para: "ATRIBUICAO" | "PULL"
): Promise<MigracaoPreview> {
  const res = await apiFetch(`${API}/projects/${projectId}/migrar-modo/preview?para=${para}`);
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error((err as { detail?: string }).detail ?? "Erro ao calcular preview da migração");
  }
  return res.json();
}

export async function aplicarMigrarModo(
  projectId: string,
  para: "ATRIBUICAO" | "PULL"
): Promise<{ de_modo: string; para_modo: string; contagem: MigracaoPreview }> {
  const res = await apiFetch(`${API}/projects/${projectId}/migrar-modo`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ para }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error((err as { detail?: string }).detail ?? "Erro ao aplicar migração de modo");
  }
  return res.json();
}

export interface AgendamentoModo {
  para: "ATRIBUICAO" | "PULL" | null;
  a_partir_da_sprint: number | null;
}

async function respostaAgendamento(res: Response, padrao: string): Promise<AgendamentoModo> {
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error((err as { detail?: string }).detail ?? padrao);
  }
  return res.json();
}

export async function getAgendamentoModo(projectId: string): Promise<AgendamentoModo> {
  const res = await apiFetch(`${API}/projects/${projectId}/agendamento-modo`);
  return respostaAgendamento(res, "Erro ao carregar agendamento de modo");
}

export async function agendarModo(
  projectId: string,
  para: "ATRIBUICAO" | "PULL",
  aPartirDaSprint: number
): Promise<AgendamentoModo> {
  const res = await apiFetch(`${API}/projects/${projectId}/agendamento-modo`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ para, a_partir_da_sprint: aPartirDaSprint }),
  });
  return respostaAgendamento(res, "Erro ao agendar troca de modo");
}

export async function cancelarAgendamentoModo(projectId: string): Promise<AgendamentoModo> {
  const res = await apiFetch(`${API}/projects/${projectId}/agendamento-modo`, { method: "DELETE" });
  return respostaAgendamento(res, "Erro ao cancelar agendamento de modo");
}

export async function getModosHistorico(projectId: string): Promise<ConfiguracaoHistoricoEntry[]> {
  const res = await apiFetch(`${API}/projects/${projectId}/modos-historico`);
  if (!res.ok) throw new Error("Erro ao buscar histórico de configuração");
  return res.json();
}

export async function updateWipConfig(
  projectId: string,
  data: { por_pessoa?: number; por_coluna_em_andamento?: number }
): Promise<Project> {
  const res = await apiFetch(`${API}/projects/${projectId}/wip-config`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error((err as { detail?: string }).detail ?? "Erro ao atualizar limite de WIP");
  }
  return res.json();
}

export interface PontuacaoEvento {
  id: string;
  operacional_id: string;
  sprint_id: string;
  projeto_id: string;
  task_id: string | null;
  tipo: "entrega_concluida" | "travamento_penalidade" | "devolucao_penalidade" | "bonus_extra" | "bonus_inovacao" | "reabertura";
  pontos: number;
  descricao: string | null;
  criado_em: string;
}

export async function getExtratoPontos(operacionalId: string, sprintId?: string): Promise<PontuacaoEvento[]> {
  const qs = sprintId ? `?sprint_id=${sprintId}` : "";
  const res = await apiFetch(`${API}/operacionais/${operacionalId}/extrato${qs}`);
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error((err as { detail?: string }).detail ?? "Erro ao buscar extrato de pontos");
  }
  return res.json();
}

export interface OperacionalNovoProjeto {
  nome: string;
  email?: string | null;
  papel?: string | null;
  github_login?: string | null;
  github_email?: string | null;
}

export async function createProject(data: {
  name: string;
  client: string;
  subarea: Subarea;
  description?: string;
  squad?: string;
  /** Gerente escolhido pela busca (conta de gerente, líder ou owner). */
  gerente_pessoa_id?: string;
  /** Squad escolhido pela busca: entra direto na equipe do projeto. */
  operacionais?: OperacionalNovoProjeto[];
}): Promise<Project> {
  const res = await apiFetch(`${API}/projects`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
  if (!res.ok) throw await erroApi(res, "Erro ao criar projeto");
  return res.json();
}

// ---------------------------------------------------------------------------
// Contrato e PRD do projeto
// ---------------------------------------------------------------------------

export type TipoDocumentoContrato = "contrato" | "prd";

export interface DocumentoContrato {
  id: string;
  tipo: TipoDocumentoContrato;
  nome_original: string;
  extensao: string;
  tamanho: number;
  atual: boolean;
  substituido_por?: string | null;
  criado_por_nome?: string | null;
  created_at?: string | null;
}

function formDocumento(tipo: TipoDocumentoContrato, arquivo: File): FormData {
  const form = new FormData();
  form.append("tipo", tipo);
  form.append("arquivo", arquivo);
  return form;
}

/** Sobe um arquivo antes de o projeto existir; o id devolvido vai em `createProjectComDocumentos`. */
export async function enviarDocumentoRascunho(tipo: TipoDocumentoContrato, arquivo: File): Promise<{ id: string }> {
  const res = await apiFetch(`${API}/projects/documentos-rascunho`, { method: "POST", body: formDocumento(tipo, arquivo) });
  if (!res.ok) throw await erroApi(res, "Não foi possível enviar o arquivo");
  return res.json();
}

export async function createProjectComDocumentos(
  data: Parameters<typeof createProject>[0] & { contrato_id?: string; prd_id?: string; drive_link?: string; origem_produto_id?: string; sem_contrato?: boolean; sem_prd?: boolean },
): Promise<Project> {
  const res = await apiFetch(`${API}/projects/com-documentos`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
  if (!res.ok) throw await erroApi(res, "Erro ao criar projeto");
  return res.json();
}

export interface ProjetoDeProduto { id: string; nome: string; cliente: string; entregue: boolean }
export interface PrdDeProduto { id: string; nome: string; modificado_em: string | null }

/** Projetos de Produto que podem dar origem a um projeto de Tech. */
export async function getProjetosDeProduto(): Promise<ProjetoDeProduto[]> {
  const res = await apiFetch(`${API}/produto/exportar`);
  if (!res.ok) throw await erroApi(res, "Não foi possível buscar os projetos de Produto");
  return res.json();
}

/** PRDs encontrados na pasta do projeto de Produto. `pasta` é falso quando ela não foi cadastrada. */
export async function getPrdsDeProduto(projectId: string): Promise<{ pasta: boolean; arquivos: PrdDeProduto[] }> {
  const res = await apiFetch(`${API}/produto/exportar/${encodeURIComponent(projectId)}`);
  if (!res.ok) throw await erroApi(res, "Não foi possível procurar o PRD");
  return res.json();
}

/** Copia o PRD do Drive para um rascunho; o id vai em `createProjectComDocumentos` como `prd_id`. */
export async function exportarPrdDeProduto(projectId: string, arquivoId: string): Promise<{ id: string; nome_original: string }> {
  const res = await apiFetch(`${API}/produto/exportar/${encodeURIComponent(projectId)}/prd`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ arquivo_id: arquivoId }),
  });
  if (!res.ok) throw await erroApi(res, "Não foi possível copiar o PRD");
  return res.json();
}

/** Versões atuais e anteriores, da mais nova para a mais antiga. */
export async function listDocumentosContrato(projectId: string): Promise<DocumentoContrato[]> {
  const res = await apiFetch(`${API}/projects/${projectId}/documentos-contrato`);
  if (!res.ok) throw await erroApi(res, "Erro ao buscar o contrato e o PRD");
  return res.json();
}

export async function anexarDocumentoContrato(projectId: string, tipo: TipoDocumentoContrato, arquivo: File): Promise<DocumentoContrato> {
  const res = await apiFetch(`${API}/projects/${projectId}/documentos-contrato`, { method: "POST", body: formDocumento(tipo, arquivo) });
  if (!res.ok) throw await erroApi(res, "Não foi possível anexar o documento");
  return res.json();
}

export function documentoContratoUrl(projectId: string, docId: string): string {
  return `${API}/projects/${projectId}/documentos-contrato/${docId}/arquivo`;
}

/** O que a gestão marcou que este projeto não tem. */
export async function listDocumentosDispensados(projectId: string): Promise<TipoDocumentoContrato[]> {
  const res = await apiFetch(`${API}/projects/${projectId}/documentos-dispensados`);
  if (!res.ok) throw await erroApi(res, "Erro ao buscar o contrato e o PRD");
  return res.json();
}

/** "Este projeto não tem PRD" (ou contrato): o aviso de pendência some. `naoTem` falso volta a cobrar. */
export async function marcarDocumentoDispensado(projectId: string, tipo: TipoDocumentoContrato, naoTem: boolean): Promise<void> {
  const res = await apiFetch(`${API}/projects/${projectId}/documentos-dispensados/${tipo}`, { method: naoTem ? "PUT" : "DELETE" });
  if (!res.ok) throw await erroApi(res, "Não foi possível salvar. Tente de novo.");
}

/** O servidor sempre responde como download; para abrir no navegador, o arquivo vem como dado e ganha um tipo que nunca executa nada. */
export async function documentoContratoParaAbrir(projectId: string, doc: DocumentoContrato): Promise<Blob> {
  const res = await apiFetch(documentoContratoUrl(projectId, doc.id));
  if (!res.ok) throw await erroApi(res, "Não foi possível abrir o documento");
  return new Blob([await res.arrayBuffer()], { type: doc.extensao === "pdf" ? "application/pdf" : "text/plain;charset=utf-8" });
}

async function githubError(res: Response, fallback: string): Promise<Error> {
  const body = await res.json().catch(() => ({}));
  return new Error(typeof body.detail === "string" ? body.detail : fallback);
}

export async function getGitHubCapabilities(): Promise<GitHubCapabilities> {
  const res = await apiFetch(`${API}/integrations/github/capabilities`);
  if (!res.ok) throw await githubError(res, "Integração com GitHub indisponível.");
  return res.json();
}

export async function startGitHubConnection(projectId: string): Promise<{
  install_url: string | null;
  connection_token: string | null;
}> {
  const res = await apiFetch(`${API}/projects/${projectId}/repositories/github/session`, { method: "POST" });
  if (!res.ok) throw await githubError(res, "Não foi possível iniciar a conexão com o GitHub.");
  return res.json();
}

export async function listAvailableGitHubRepositories(
  connectionToken: string,
  search = "",
): Promise<GitHubRepositorySelection> {
  const params = new URLSearchParams({ connection_token: connectionToken });
  if (search.trim()) params.set("search", search.trim());
  const res = await apiFetch(`${API}/integrations/github/repositories?${params}`);
  if (!res.ok) throw await githubError(res, "Não foi possível consultar o GitHub agora. Tente novamente.");
  return res.json();
}

export async function connectProjectRepositories(
  projectId: string,
  connectionToken: string,
  repositoryIds: number[]
): Promise<ProjectRepository[]> {
  const res = await apiFetch(`${API}/projects/${projectId}/repositories`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ connection_token: connectionToken, repository_ids: repositoryIds }),
  });
  if (!res.ok) throw await githubError(res, "Não foi possível conectar os repositórios.");
  return res.json();
}

export async function listProjectRepositories(projectId: string): Promise<ProjectRepository[]> {
  const res = await apiFetch(`${API}/projects/${projectId}/repositories`);
  if (!res.ok) throw await githubError(res, "Não foi possível listar os repositórios.");
  return res.json();
}

export async function disconnectProjectRepository(projectId: string, repositoryId: string): Promise<void> {
  const res = await apiFetch(`${API}/projects/${projectId}/repositories/${repositoryId}`, { method: "DELETE" });
  if (!res.ok) throw await githubError(res, "Não foi possível desconectar o repositório.");
}

/** Tira da lista um repositório já desconectado; os commits ingeridos continuam. */
export async function removeProjectRepository(projectId: string, repositoryId: string): Promise<void> {
  const res = await apiFetch(`${API}/projects/${projectId}/repositories/${repositoryId}?remover=true`, { method: "DELETE" });
  if (!res.ok) throw await githubError(res, "Não foi possível remover o repositório.");
}

export async function getGeminiApiKeyStatus(): Promise<GeminiApiKeyStatus> {
  const res = await apiFetch(`${API}/settings/gemini`);
  if (!res.ok) throw new Error("Erro ao consultar configuração do Gemini");
  return res.json();
}

export async function updateGeminiApiKey(apiKey: string): Promise<GeminiApiKeyStatus> {
  const res = await apiFetch(`${API}/settings/gemini/api-key`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ api_key: apiKey }),
  });
  if (!res.ok) throw new Error("Erro ao salvar chave do Gemini");
  return res.json();
}

export async function ingestFile(
  projectId: string,
  sprintNumber: number,
  file: File,
  force?: boolean
): Promise<{ status: string; sprint: number; tentativas: number }> {
  const form = new FormData();
  form.append("arquivo", file);
  form.append("sprint_numero", String(sprintNumber));
  form.append("projeto_id", projectId);
  if (force) form.append("force", "true");

  const res = await apiFetch(`${API}/ingest`, { method: "POST", body: form });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    if (res.status === 422 && err.detail && typeof err.detail === "object" && err.detail.tipo_detectado) {
      throw new ValidationError(err.detail as ValidationError422);
    }
    throw new Error(typeof err.detail === "string" ? err.detail : "Erro ao processar arquivo");
  }
  return res.json();
}

export async function listIngestions(projectId: string): Promise<Ingestion[]> {
  const res = await apiFetch(`${API}/ingestions/${projectId}`);
  if (!res.ok) throw new Error("Erro ao buscar ingestões");
  return res.json();
}

export async function deleteProject(id: string): Promise<void> {
  const res = await apiFetch(`${API}/projects/${id}`, { method: "DELETE" });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error((err as { detail?: string }).detail ?? "Erro ao excluir projeto");
  }
}

export async function listDocs(projectId: string): Promise<GeneratedDoc[]> {
  const res = await apiFetch(`${API}/docs/${projectId}`);
  if (!res.ok) throw new Error("Erro ao buscar documentos");
  return res.json();
}

export async function deleteDoc(docId: string): Promise<void> {
  const res = await apiFetch(`${API}/docs/${docId}`, { method: "DELETE" });
  if (!res.ok) throw new Error("Erro ao excluir documento");
}

export async function toggleDelivered(projectId: string): Promise<Project> {
  const res = await apiFetch(`${API}/projects/${projectId}/delivered`, { method: "PATCH" });
  if (!res.ok) throw await erroApi(res, "Erro ao atualizar status do projeto.");
  return res.json();
}

export async function searchStack(query: string, subarea: Subarea): Promise<StackSearchResponse> {
  const res = await apiFetch(
    `${API}/search?q=${encodeURIComponent(query)}&subarea=${encodeURIComponent(subarea)}`
  );
  if (!res.ok) throw new Error("Erro ao buscar stack");
  return res.json();
}

export async function listSprints(projectId: string): Promise<SprintWithStatus[]> {
  const res = await apiFetch(`${API}/projects/${projectId}/sprints`);
  if (!res.ok) throw new Error("Erro ao buscar sprints");
  return res.json();
}

export async function listPendenciasAvaliacao(sprintId: string): Promise<PendenciaAvaliacao[]> {
  const res = await apiFetch(`${API}/avaliacoes/${sprintId}/pendencias`);
  if (!res.ok) throw new Error("Erro ao buscar pendências de avaliação");
  return res.json();
}

export async function submitAvaliacao(data: {
  operacional_id: string;
  sprint_id: string;
  resposta_1: number;
  resposta_2: number;
  resposta_3: number;
  resposta_4: number;
  resposta_5: number | null;
  resposta_6?: number;
  resposta_7: number | null;
  reaproveitada_de?: string;
}): Promise<AvaliacaoGerente> {
  const res = await apiFetch(`${API}/avaliacoes`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error((err as { detail?: string }).detail ?? "Erro ao salvar avaliação");
  }
  return res.json();
}

export async function confirmarAvaliacaoSemanal(sprintId: string): Promise<{ sprint_id: string; avaliacao_completa_em: string }> {
  const res = await apiFetch(`${API}/avaliacoes/${sprintId}/confirmar`, { method: "POST" });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error((err as { detail?: string }).detail ?? "Ainda há avaliações pendentes");
  }
  return res.json();
}

export interface AvaliacaoHistoricoItem {
  id: string;
  operacional_id: string;
  operacional_nome: string;
  sprint_id: string;
  sprint_numero: number | null;
  projeto_id: string | null;
  projeto_nome: string;
  modo_trabalho: "ATRIBUICAO" | "PULL";
  subarea: string | null;
  avaliador_id: string | null;
  /** A mesma pessoa em projetos diferentes (e-mail normalizado; sem e-mail, o operacional_id). */
  operacional_chave: string;
  avaliador_nome: string;
  resposta_1: number;
  resposta_2: number;
  resposta_3: number;
  resposta_4: number;
  resposta_5: number | null;
  resposta_6: number | null;
  resposta_7: number | null;
  criado_em: string;
  total_edicoes: number;
  ultima_edicao_em: string | null;
  ultima_edicao_por: string | null;
}

export interface AvaliacaoEdicaoItem {
  id: string;
  editor_nome: string;
  antes: Record<string, number | null>;
  depois: Record<string, number | null>;
  motivo: string;
  criado_em: string;
}

export async function getHistoricoAvaliacoes(
  filtros: { project_id?: string; sprint_id?: string } = {}
): Promise<AvaliacaoHistoricoItem[]> {
  const q = new URLSearchParams();
  if (filtros.project_id) q.set("project_id", filtros.project_id);
  if (filtros.sprint_id) q.set("sprint_id", filtros.sprint_id);
  const res = await apiFetch(`${API}/avaliacoes/historico?${q}`);
  if (!res.ok) throw new Error("Erro ao carregar avaliações");
  return res.json();
}

export async function editarAvaliacao(
  id: string,
  body: {
    resposta_1: number;
    resposta_2: number;
    resposta_3: number;
    resposta_4: number;
    resposta_5: number | null;
    resposta_7: number | null;
    motivo: string;
  }
): Promise<AvaliacaoHistoricoItem> {
  const res = await apiFetch(`${API}/avaliacoes/${id}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    const detail = (err as { detail?: unknown }).detail;
    throw new Error(typeof detail === "string" ? detail : "Erro ao salvar a edição");
  }
  return res.json();
}

export async function getEdicoesAvaliacao(id: string): Promise<AvaliacaoEdicaoItem[]> {
  const res = await apiFetch(`${API}/avaliacoes/${id}/edicoes`);
  if (!res.ok) throw new Error("Erro ao carregar histórico de edições");
  return res.json();
}

export async function renumberSprint(sprintId: string, numero: number): Promise<Sprint> {
  const res = await apiFetch(`${API}/sprints/${sprintId}/numero`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ numero }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(typeof err.detail === "string" ? err.detail : "Erro ao renomear sprint");
  }
  return res.json();
}

export async function deleteSprint(sprintId: string): Promise<void> {
  const res = await apiFetch(`${API}/sprints/${sprintId}`, { method: "DELETE" });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail ?? "Erro ao excluir sprint");
  }
}

export async function createSprint(projectId: string, numero?: number, iniciada = true): Promise<Sprint> {
  const res = await apiFetch(`${API}/projects/${projectId}/sprints`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ numero: numero ?? null, iniciada }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail ?? "Erro ao criar sprint");
  }
  return res.json();
}

export async function iniciarSprint(sprintId: string): Promise<Sprint> {
  const res = await apiFetch(`${API}/sprints/${sprintId}/iniciar`, { method: "PATCH" });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail ?? "Erro ao iniciar sprint");
  }
  return res.json();
}

export async function getTechnologies(projectId: string): Promise<TechTimeline> {
  const res = await apiFetch(`${API}/projects/${projectId}/technologies`);
  if (!res.ok) throw new Error("Erro ao buscar tecnologias do projeto");
  return res.json();
}


async function _postSprintDoc(path: string, form: FormData): Promise<SprintDocResponse> {
  const res = await apiFetch(`${API}/sprint-docs/${path}`, { method: "POST", body: form });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    if (res.status === 422 && err.detail && typeof err.detail === "object" && err.detail.tipo_detectado) {
      throw new ValidationError(err.detail as ValidationError422);
    }
    throw new Error(typeof err.detail === "string" ? err.detail : "Erro ao registrar documento de sprint");
  }
  return res.json();
}

export async function submitPlanning(input: {
  projetoId: string;
  sprintNumero: number;
  descricao: string;
  itensBacklog: { item: string; responsavel?: string; prazo?: string; criterio?: string }[];
  squad: string;
  periodoInicio: string;
  periodoFim: string;
  horasDisponiveis: number;
  horasEstimadas: number;
  contextoLivre: string;
  dependenciasItems: { item: string; prazo?: string; consequencia?: string; confianca?: string }[];
  riscosItems: { risco: string; consequencia?: string }[];
  carryOverItems: { item: string; causa_raiz?: string }[];
  semDependencias: boolean;
  semRiscos: boolean;
  semCarryOver: boolean;
  anexo?: File | null;
  force?: boolean;
}): Promise<SprintDocResponse> {
  const form = new FormData();
  form.append("projeto_id", input.projetoId);
  form.append("sprint_numero", String(input.sprintNumero));
  form.append("descricao", input.descricao);
  form.append("itens_backlog", JSON.stringify(input.itensBacklog));
  form.append("squad", input.squad);
  form.append("periodo_inicio", input.periodoInicio);
  form.append("periodo_fim", input.periodoFim);
  form.append("horas_disponiveis", String(input.horasDisponiveis));
  form.append("horas_estimadas", String(input.horasEstimadas));
  form.append("contexto_livre", input.contextoLivre);
  form.append("dependencias_items", JSON.stringify(input.dependenciasItems));
  form.append("riscos_items", JSON.stringify(input.riscosItems));
  form.append("carry_over_items", JSON.stringify(input.carryOverItems));
  form.append("sem_dependencias", String(input.semDependencias));
  form.append("sem_riscos", String(input.semRiscos));
  form.append("sem_carry_over", String(input.semCarryOver));
  if (input.anexo) form.append("anexo", input.anexo);
  if (input.force) form.append("force", "true");
  return _postSprintDoc("planning", form);
}

export async function getPlanejadoVsEntregue(input: {
  projetoId: string;
  sprintNumero: number;
}): Promise<{ item: string; entregue: string; motivo_nao: string; causa_raiz_num: string }[]> {
  const params = new URLSearchParams({
    projeto_id: input.projetoId,
    sprint_numero: String(input.sprintNumero),
  });
  const res = await apiFetch(`${API}/sprint-docs/review/planejado-entregue?${params}`);
  if (!res.ok) return [];
  const body = await res.json();
  return body.itens_planejados_entregues ?? [];
}

export async function submitDaily(input: {
  projetoId: string;
  sprintNumero: number;
  data: string;            // YYYY-MM-DD
  feito: string;
  proximo: string;
  impedimentos?: string;
  anexo?: File | null;
  force?: boolean;
}): Promise<SprintDocResponse> {
  const form = new FormData();
  form.append("projeto_id", input.projetoId);
  form.append("sprint_numero", String(input.sprintNumero));
  form.append("data", input.data);
  form.append("feito", input.feito);
  form.append("proximo", input.proximo);
  if (input.impedimentos) form.append("impedimentos", input.impedimentos);
  if (input.anexo) form.append("anexo", input.anexo);
  if (input.force) form.append("force", "true");
  return _postSprintDoc("daily", form);
}

export async function submitReview(input: {
  projetoId: string;
  sprintNumero: number;
  observacoes: string;
  percepcaoCliente: string;
  sinalSatisfacao: string;
  pedidosForaEscopo?: string;
  // Template 2 CITi
  squad: string;
  periodoInicio: string;
  periodoFim: string;
  subarea: string;
  itensPlanejadasEntregues: { item: string; entregue: string; motivo_nao: string; causa_raiz_num: string }[];
  percentualItensProntos: string;
  pedidosForaEscopoItens: { data: string; descricao: string; status: string }[];
  itensProximaSprint: { item: string; causa_raiz_num: string }[];
  semPedidosForaEscopo: boolean;
  semItensProximaSprint: boolean;
  anexo?: File | null;
  force?: boolean;
}): Promise<SprintDocResponse> {
  const form = new FormData();
  form.append("projeto_id", input.projetoId);
  form.append("sprint_numero", String(input.sprintNumero));
  form.append("observacoes", input.observacoes);
  form.append("percepcao_cliente", input.percepcaoCliente);
  form.append("sinal_satisfacao", input.sinalSatisfacao);
  if (input.pedidosForaEscopo) form.append("pedidos_fora_escopo", input.pedidosForaEscopo);
  form.append("squad", input.squad);
  form.append("periodo_inicio", input.periodoInicio);
  form.append("periodo_fim", input.periodoFim);
  form.append("subarea", input.subarea);
  form.append("itens_planejados_entregues", JSON.stringify(input.itensPlanejadasEntregues));
  form.append("percentual_itens_prontos", input.percentualItensProntos);
  form.append("pedidos_fora_escopo_itens", JSON.stringify(input.pedidosForaEscopoItens));
  form.append("itens_proxima_sprint", JSON.stringify(input.itensProximaSprint));
  form.append("sem_pedidos_fora_escopo", String(input.semPedidosForaEscopo));
  form.append("sem_itens_proxima_sprint", String(input.semItensProximaSprint));
  if (input.anexo) form.append("anexo", input.anexo);
  if (input.force) form.append("force", "true");
  return _postSprintDoc("review", form);
}

export async function submitRetrospectiva(input: {
  projetoId: string;
  sprintNumero: number;
  observacoes?: string;
  pedidoForaEscopoStatus?: string;
  // Template 3 CITi
  squad?: string;
  periodoInicio?: string;
  periodoFim?: string;
  subarea?: string;
  oQueFuncionou?: string[];
  oQueNaoFuncionou?: string[];
  causaRaizImpacto?: { causa_raiz_num: string; impacto: string }[];
  acoesMelhoria?: { acao: string; responsavel: string; prazo: string }[];
  houvePedidoForaEscopo?: string;
  statusPedidoForaEscopo?: string;
  anexo?: File | null;
  force?: boolean;
}): Promise<SprintDocResponse> {
  const form = new FormData();
  form.append("projeto_id", input.projetoId);
  form.append("sprint_numero", String(input.sprintNumero));
  if (input.observacoes) form.append("observacoes", input.observacoes);
  if (input.pedidoForaEscopoStatus) form.append("pedido_fora_escopo_status", input.pedidoForaEscopoStatus);
  if (input.squad) form.append("squad", input.squad);
  if (input.periodoInicio) form.append("periodo_inicio", input.periodoInicio);
  if (input.periodoFim) form.append("periodo_fim", input.periodoFim);
  if (input.subarea) form.append("subarea", input.subarea);
  if (input.oQueFuncionou?.length) form.append("o_que_funcionou", JSON.stringify(input.oQueFuncionou));
  if (input.oQueNaoFuncionou?.length) form.append("o_que_nao_funcionou", JSON.stringify(input.oQueNaoFuncionou));
  if (input.causaRaizImpacto?.length) form.append("causa_raiz_impacto", JSON.stringify(input.causaRaizImpacto));
  if (input.acoesMelhoria?.length) form.append("acoes_melhoria", JSON.stringify(input.acoesMelhoria));
  if (input.houvePedidoForaEscopo) form.append("houve_pedido_fora_escopo", input.houvePedidoForaEscopo);
  if (input.statusPedidoForaEscopo) form.append("status_pedido_fora_escopo", input.statusPedidoForaEscopo);
  if (input.anexo) form.append("anexo", input.anexo);
  if (input.force) form.append("force", "true");
  return _postSprintDoc("retrospectiva", form);
}

export async function submitAtaUpload(input: {
  projetoId: string;
  sprintNumero: number;
  anexo: File;       // obrigatório — PDF da transcrição
  force?: boolean;
}): Promise<SprintDocResponse> {
  const form = new FormData();
  form.append("projeto_id", input.projetoId);
  form.append("sprint_numero", String(input.sprintNumero));
  form.append("anexo", input.anexo);
  if (input.force) form.append("force", "true");
  return _postSprintDoc("ata", form);
}

export async function createManualDoc(input: {
  projetoId: string;
  docType: string;
  sprintNumero?: number | null;
  content: string;
}): Promise<GeneratedDoc> {
  const res = await apiFetch(`${API}/docs/manual`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      projeto_id: input.projetoId,
      doc_type: input.docType,
      sprint_numero: input.sprintNumero ?? null,
      content: input.content,
    }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail ?? "Erro ao criar documento manual");
  }
  return res.json();
}

export async function uploadManualDocPdf(input: {
  projetoId: string;
  docType: string;
  sprintNumero?: number | null;
  arquivo: File;
}): Promise<GeneratedDoc> {
  const form = new FormData();
  form.append("projeto_id", input.projetoId);
  form.append("doc_type", input.docType);
  if (input.sprintNumero != null) form.append("sprint_numero", String(input.sprintNumero));
  form.append("arquivo", input.arquivo);
  const res = await apiFetch(`${API}/docs/manual/upload`, { method: "POST", body: form });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail ?? "Erro ao subir PDF do documento manual");
  }
  return res.json();
}

export async function exportToGdocs(docId: string): Promise<{ url: string }> {
  const res = await apiFetch(`${API}/docs/${docId}/export-gdocs`, { method: "POST" });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail ?? "Erro ao exportar para Google Docs");
  }
  return res.json();
}

export async function listIngestionsBySprint(projetoId: string, sprint: number): Promise<Ingestion[]> {
  const res = await apiFetch(`${API}/ingestions/${projetoId}/${sprint}`);
  if (!res.ok) throw new Error("Erro ao buscar ingestões da sprint");
  return res.json();
}

export interface EnrichResult {
  // planning
  descricao?: string;
  itens_backlog?: { item: string; responsavel: string; prazo: string; criterio: string }[];
  horas_disponiveis?: number | null;
  horas_estimadas?: number | null;
  periodo_inicio?: string | null;
  periodo_fim?: string | null;
  dependencias_items?: { item: string; prazo: string; consequencia: string; confianca: string }[];
  riscos_items?: { risco: string; consequencia: string }[];
  carry_over_items?: { item: string; causa_raiz: string }[];
  // daily
  data?: string | null;
  feito?: string;
  proximo?: string;
  impedimentos?: string | null;
  // review — campos base
  observacoes?: string | null;
  percepcao_cliente?: string | null;
  sinal_satisfacao?: string | null;
  pedidos_fora_escopo?: string | null;
  // review — Template 2 CITi
  squad?: string | null;
  subarea?: string | null;
  itens_planejados_entregues?: { item: string; entregue: string; motivo_nao: string; causa_raiz_num: string }[];
  percentual_itens_prontos?: string | null;
  pedidos_fora_escopo_itens?: { data: string; descricao: string; status: string }[];
  itens_proxima_sprint?: { item: string; causa_raiz_num: string }[];
  // retrospectiva — campos base
  pedido_fora_escopo_status?: string | null;
  // retrospectiva — Template 3 CITi
  o_que_funcionou?: string[];
  o_que_nao_funcionou?: string[];
  causa_raiz_impacto?: { causa_raiz_num: string; impacto: string }[];
  acoes_melhoria?: { acao: string; responsavel: string; prazo: string }[];
  houve_pedido_fora_escopo?: string | null;
  status_pedido_fora_escopo?: string | null;
}

export async function enrichContent(input: {
  projetoId: string;
  docType: string;
  texto?: string;
  arquivo?: File | null;
}): Promise<EnrichResult> {
  const form = new FormData();
  form.append("projeto_id", input.projetoId);
  form.append("doc_type", input.docType);
  if (input.texto) form.append("texto", input.texto);
  if (input.arquivo) form.append("arquivo", input.arquivo);
  const res = await apiFetch(`${API}/enrich`, { method: "POST", body: form });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail ?? "Erro ao analisar conteúdo");
  }
  return res.json();
}

export async function deleteIngestion(ingestionId: string): Promise<void> {
  const res = await apiFetch(`${API}/ingestions/${ingestionId}`, { method: "DELETE" });
  if (!res.ok) throw new Error("Erro ao excluir ingestão");
}

export async function moveIngestion(ingestionId: string, sprintNumber: number): Promise<Ingestion> {
  const res = await apiFetch(`${API}/ingestions/${ingestionId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ sprint_number: sprintNumber }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail ?? "Erro ao mover ingestão");
  }
  return res.json();
}

export async function moveDoc(docId: string, sprintNumber: number | null): Promise<GeneratedDoc> {
  const res = await apiFetch(`${API}/docs/${docId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ sprint_number: sprintNumber }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail ?? "Erro ao mover documento");
  }
  return res.json();
}

export async function updateDocContent(docId: string, content: string): Promise<GeneratedDoc> {
  const res = await apiFetch(`${API}/docs/${docId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ content }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail ?? "Erro ao salvar edição do documento");
  }
  return res.json();
}

/** Título vazio volta ao nome do tipo do documento. */
export async function updateDocTitle(docId: string, title: string): Promise<GeneratedDoc> {
  const res = await apiFetch(`${API}/docs/${docId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ title }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail ?? "Erro ao renomear documento");
  }
  return res.json();
}

export async function getDocPdf(docId: string): Promise<Blob> {
  const res = await apiFetch(`${API}/docs/${docId}/pdf`);
  if (!res.ok) throw new Error("Erro ao gerar o PDF");
  return res.blob();
}

export async function generateDoc(
  projectId: string,
  tipoDoc: string,
  sprintNumero?: number,
  ingestionId?: string,
  observacoes?: string
): Promise<GeneratedDoc> {
  const res = await apiFetch(`${API}/generate`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      projeto_id: projectId,
      tipo_doc: tipoDoc,
      sprint_numero: sprintNumero ?? null,
      ingestion_id: ingestionId ?? null,
      observacoes: observacoes || null,
    }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail ?? "Erro ao gerar documento");
  }
  return res.json();
}

export interface FuncionalidadeResponse {
  id: string;
  project_id: string;
  id_funcional: string;
  titulo: string;
  descricao?: string;
  criterios_aceite: string[];
  prioridade: string;
  status: "nao_iniciada" | "em_andamento" | "em_ajuste" | "concluida";
  tem_tasks?: boolean;
  meta_sprints?: number[];
  responsavel?: string | null;
  sprint_alvo?: string | null;
  aprovada_em?: string | null;
  aprovada_por?: string | null;
  aprovada_por_nome?: string | null;
  /** Nula nas funcionalidades antigas: origem desconhecida. */
  origem?: "importada_contrato" | "manual" | null;
  origem_documento_id?: string | null;
  created_at: string;
}

/** No ritmo do combinado: das funcionalidades com sprint alvo anterior à sprint atual, quantas foram entregues. */
export interface RitmoCombinado {
  indice: number | null;
  previstas: number;
  entregues: number;
  adiantadas: number;
  sprint_atual: number;
}

export interface BlocoA {
  sem_dados: boolean;
  pct_prazo_consumido?: number;
  pct_escopo_concluido?: number;
  desvio_detectado?: boolean;
  desvio_pontos?: number;
  ritmo?: RitmoCombinado | null;
}

export interface BlocoB {
  travadas: Array<{ id: string; titulo: string; dias: number }>;
}

export interface BlocoC {
  throughput_por_semana: number | null;
  wip: number;
  cycle_time_p50_dias: number | null;
  cycle_time_p85_dias: number | null;
  total_concluidas: number;
}

export interface FaseResumo {
  media_dias: number;
  p85_dias: number | null;
  amostras: number;
}

export interface BlocoD {
  fases_resumo: Record<string, FaseResumo>;
  eficiencia_fluxo_pct: number | null;
  detalhe_por_funcionalidade: Array<{
    id: string;
    titulo: string;
    tempos_por_fase: Record<string, number>;
  }>;
}

export interface PainelData {
  bloco_a: BlocoA;
  bloco_b: BlocoB;
  bloco_c: BlocoC;
  bloco_d: BlocoD;
}

export async function getPainel(projectId: string): Promise<PainelData> {
  const res = await apiFetch(`${API}/projects/${projectId}/painel`);
  if (!res.ok) throw new Error("Erro ao buscar painel");
  return res.json();
}

export async function listFuncionalidades(projectId: string): Promise<FuncionalidadeResponse[]> {
  const res = await apiFetch(`${API}/funcionalidades?project_id=${projectId}`);
  if (!res.ok) throw new Error("Erro ao buscar funcionalidades");
  return res.json();
}

export interface FuncionalidadeProposta {
  id_funcional: string;
  titulo: string;
  descricao?: string;
  criterios_aceite: string[];
  prioridade: string;
  /** Contrato ou PRD de onde a proposta veio; o servidor confere de novo ao confirmar. */
  origem_documento_id?: string | null;
}

export interface ResultadoImportacao {
  propostas: FuncionalidadeProposta[];
  /** Vazio quando o texto foi colado ou o servidor ainda não guarda os documentos. */
  documentos: { id: string; tipo: TipoDocumentoContrato; nome_original: string }[];
  aviso: string | null;
}

async function resultadoImportacao(res: Response): Promise<ResultadoImportacao> {
  const data = await res.json();
  return { propostas: data.propostas, documentos: data.documentos ?? [], aviso: data.aviso ?? null };
}

/** Lê o contrato e o PRD já anexados ao projeto: nenhum arquivo é enviado. */
export async function importarFuncionalidadesAnexo(projectId: string): Promise<ResultadoImportacao> {
  const res = await apiFetch(`${API}/funcionalidades/importar/anexo`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ project_id: projectId }),
  });
  if (!res.ok) throw await erroApi(res, "Erro ao importar dos documentos anexados");
  return resultadoImportacao(res);
}

export async function importarFuncionalidades(
  projectId: string,
  textoContrato: string,
): Promise<ResultadoImportacao> {
  const res = await apiFetch(`${API}/funcionalidades/importar`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ project_id: projectId, texto_contrato: textoContrato }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail ?? "Erro ao importar funcionalidades");
  }
  return resultadoImportacao(res);
}

export async function importarFuncionalidadesArquivo(
  projectId: string,
  arquivo: File,
  tipo: TipoDocumentoContrato = "contrato",
): Promise<ResultadoImportacao> {
  const form = new FormData();
  form.append("project_id", projectId);
  form.append("arquivo", arquivo);
  form.append("tipo", tipo);
  const res = await apiFetch(`${API}/funcionalidades/importar/arquivo`, { method: "POST", body: form });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail ?? "Erro ao importar arquivo");
  }
  return resultadoImportacao(res);
}

export async function updateFuncionalidade(
  id: string,
  data: {
    titulo?: string;
    descricao?: string;
    criterios_aceite?: string[];
    prioridade?: string;
    responsavel?: string;
    id_funcional?: string;
    status?: string;
    sprint_alvo?: string;
  },
): Promise<FuncionalidadeResponse> {
  const res = await apiFetch(`${API}/funcionalidades/${id}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail ?? "Erro ao atualizar funcionalidade");
  }
  return res.json();
}

export async function aprovarFuncionalidade(id: string): Promise<FuncionalidadeResponse> {
  const res = await apiFetch(`${API}/funcionalidades/${id}/aprovar`, { method: "POST" });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error((err as { detail?: string }).detail ?? "Erro ao aprovar funcionalidade");
  }
  return res.json();
}

export async function desfazerAprovacaoFuncionalidade(id: string): Promise<FuncionalidadeResponse> {
  const res = await apiFetch(`${API}/funcionalidades/${id}/aprovacao`, { method: "DELETE" });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error((err as { detail?: string }).detail ?? "Erro ao desfazer aprovação");
  }
  return res.json();
}

export async function deleteFuncionalidade(id: string): Promise<void> {
  const res = await apiFetch(`${API}/funcionalidades/${id}`, { method: "DELETE" });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail ?? "Erro ao excluir funcionalidade");
  }
}

export async function createFuncionalidade(data: {
  project_id: string;
  id_funcional: string;
  titulo: string;
  descricao?: string;
  criterios_aceite: string[];
  prioridade: string;
  responsavel?: string;
  sprint_alvo: string;
}): Promise<FuncionalidadeResponse> {
  const res = await apiFetch(`${API}/funcionalidades`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail ?? "Erro ao criar funcionalidade");
  }
  return res.json();
}

export async function confirmarImportacao(
  projectId: string,
  itens: { proposta: FuncionalidadeProposta; confirmed: boolean; sprint_alvo?: string }[],
): Promise<FuncionalidadeResponse[]> {
  const res = await apiFetch(`${API}/funcionalidades/importar/confirmar`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ project_id: projectId, itens }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail ?? "Erro ao confirmar importação");
  }
  return res.json();
}

// ---------------------------------------------------------------------------
// Composer de Planning — interfaces e funções
// ---------------------------------------------------------------------------

export interface DadosJson {
  funcionalidades_selecionadas: string[];
  recortes: Record<string, number[]>;
  alocacoes: Record<string, string>;
  transbordos: string[];
  detalhes?: Record<string, string>;
  objetivo_sprint?: string;
}

export interface RascunhoData {
  id: string;
  project_id: string;
  sprint_numero: number;
  step_atual: number;
  dados_json: DadosJson;
  created_at: string;
  updated_at: string;
}

export interface TransbordoItem {
  id: string;
  titulo: string;
  sprint_alvo: string;
  status: string;
  criterios_aceite: string[];
}

export interface BacklogTask {
  id: string;
  titulo: string;
  pontos: number;
  coluna_kanban: string;
  operacional_id: string | null;
  funcionalidade_id: string | null;
  bloqueado: boolean;
  checklist?: { texto: string; done: boolean }[];
}

export interface GetRascunhoResponse {
  rascunho: RascunhoData;
  throughput_ref: number | null;
  transbordos: TransbordoItem[];
  backlog_tasks: BacklogTask[];
}

export interface GerarResponse {
  markdown: string;
}

export interface ConfirmarResponse {
  doc_id: string;
  content: string;
  created_at: string;
}

export async function getRascunho(
  projectId: string,
  sprintNumero: number
): Promise<GetRascunhoResponse> {
  const res = await apiFetch(`${API}/composer/rascunho/${projectId}/${sprintNumero}`);
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error((err as { detail?: string }).detail ?? "Erro ao buscar rascunho");
  }
  return res.json();
}

export async function patchRascunho(
  projectId: string,
  sprintNumero: number,
  payload: { step_atual: number; dados_json: DadosJson }
): Promise<RascunhoData> {
  const res = await apiFetch(`${API}/composer/rascunho/${projectId}/${sprintNumero}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error((err as { detail?: string }).detail ?? "Erro ao salvar rascunho");
  }
  return res.json();
}

export async function gerarPlanning(
  projectId: string,
  sprintNumero: number
): Promise<GerarResponse> {
  const res = await apiFetch(`${API}/composer/gerar`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ project_id: projectId, sprint_numero: sprintNumero }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error((err as { detail?: string }).detail ?? "Erro ao gerar planning");
  }
  return res.json();
}

export async function confirmarPlanning(
  projectId: string,
  sprintNumero: number,
  markdown: string
): Promise<ConfirmarResponse> {
  const res = await apiFetch(`${API}/composer/confirmar`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ project_id: projectId, sprint_numero: sprintNumero, markdown }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error((err as { detail?: string }).detail ?? "Erro ao confirmar planning");
  }
  return res.json();
}

// ---------------------------------------------------------------------------
// Suíte de Aceite — interfaces e funções
export async function gerarResumoSemanal(projectId: string): Promise<{ content: string }> {
  const res = await apiFetch(`${API}/boletins/resumo_semanal`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ project_id: projectId }),
  });
  if (!res.ok) throw new Error(await res.text());
  return res.json();
}

// ---------------------------------------------------------------------------
// Sprint Funcionalidades — planning redesign

export interface TaskItem {
  texto: string;
  responsavel?: string;
}

export interface Correlacao {
  funcionalidade_id: string | null;
  tasks: TaskItem[];
}

export interface SprintFuncionalidade {
  id: string;
  sprint_id: string;
  funcionalidade_id: string;
  status: "em_andamento" | "concluida";
  tasks: TaskItem[];
  created_at: string;
  funcionalidades?: {
    id: string;
    id_funcional: string;
    titulo: string;
    status: string;
    prioridade: string;
  };
}

export interface TaskCorrelacao {
  task: string;
  funcionalidade_id: string | null;
  funcionalidade_titulo: string | null;
}

export interface PlanningComCorrelacoes {
  enriquecimento: EnrichResult;
  correlacoes: TaskCorrelacao[];
  sem_funcionalidades: boolean;
}

export async function enrichPlanningComCorrelacoes(
  projetoId: string,
  { texto, arquivo }: { texto?: string; arquivo?: File }
): Promise<PlanningComCorrelacoes> {
  const fd = new FormData();
  fd.append("projeto_id", projetoId);
  if (texto) fd.append("texto", texto);
  if (arquivo) fd.append("arquivo", arquivo);

  const res = await apiFetch(`${API}/enrich/planning-correlacoes`, { method: "POST", body: fd });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error((err as { detail?: string }).detail ?? "Erro ao analisar conteúdo");
  }
  return res.json();
}

export async function createSprintFuncionalidades(
  sprintId: string,
  correlacoes: Correlacao[]
): Promise<{ created: number; sprint_funcionalidades: SprintFuncionalidade[] }> {
  const res = await apiFetch(`${API}/sprint-funcionalidades`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ sprint_id: sprintId, correlacoes }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error((err as { detail?: string }).detail ?? "Erro ao salvar funcionalidades");
  }
  return res.json();
}

export async function getSprintFuncionalidades(sprintId: string): Promise<SprintFuncionalidade[]> {
  const res = await apiFetch(`${API}/sprint-funcionalidades/sprint/${sprintId}`);
  if (!res.ok) throw new Error("Erro ao buscar funcionalidades da sprint");
  return res.json();
}

export async function updateSprintFuncionalidade(
  sfId: string,
  data: { status?: "em_andamento" | "concluida"; tasks?: TaskItem[] }
): Promise<SprintFuncionalidade> {
  const res = await apiFetch(`${API}/sprint-funcionalidades/${sfId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error((err as { detail?: string }).detail ?? "Erro ao atualizar");
  }
  return res.json();
}

export async function getFuncionalidadesRecomendadas(
  projectId: string
): Promise<Pick<FuncionalidadeResponse, "id" | "id_funcional" | "titulo" | "status" | "sprint_alvo">[]> {
  const res = await apiFetch(`${API}/sprint-funcionalidades/recomendadas/${projectId}`);
  if (!res.ok) throw new Error("Erro ao buscar recomendações");
  return res.json();
}

// ---------------------------------------------------------------------------
// Operacionais

export interface OperacionalResponse {
  id: string;
  project_id: string;
  nome: string;
  email?: string | null;
  papel?: string | null;
  ativo: boolean;
  github_login?: string | null;
  github_email?: string | null;
  created_at: string;
  tech_lead?: boolean;
  builder_experiente?: boolean;
}

export async function listOperacionais(projectId: string): Promise<OperacionalResponse[]> {
  // ativo=false faz o backend não aplicar o filtro de ativo (ver Query(default=True) em
  // routers/operacionais.py) — retorna TODOS os operacionais, ativos e inativos, para que
  // Configurações consiga exibir e gerenciar (reativar/excluir) mesmo os desativados.
  const res = await apiFetch(`${API}/operacionais/projects/${projectId}?ativo=false`);
  if (!res.ok) throw new Error("Erro ao buscar operacionais");
  return res.json();
}

export async function createOperacional(data: {
  project_id: string;
  nome: string;
  email?: string;
  papel?: string;
  github_login?: string;
  github_email?: string;
}): Promise<OperacionalResponse> {
  const res = await apiFetch(`${API}/operacionais`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
  if (!res.ok) throw new Error("Erro ao criar operacional");
  return res.json();
}

export async function updateOperacional(
  id: string,
  data: {
    nome?: string; email?: string; papel?: string; ativo?: boolean; github_login?: string; github_email?: string;
    tech_lead?: boolean; builder_experiente?: boolean;
  }
): Promise<OperacionalResponse> {
  const res = await apiFetch(`${API}/operacionais/${id}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    const detail = (err as { detail?: unknown }).detail;
    throw new Error(typeof detail === "string" ? detail : "Erro ao atualizar operacional");
  }
  return res.json();
}

export async function deleteOperacional(id: string): Promise<void> {
  const res = await apiFetch(`${API}/operacionais/${id}`, { method: "DELETE" });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error((err as { detail?: string }).detail ?? "Erro ao excluir operacional");
  }
}

// ---------------------------------------------------------------------------
// Tasks (kanban de tasks — distinto de TaskItem do planning)

export interface TaskKanbanResponse {
  id: string;
  project_id: string;
  funcionalidade_id?: string | null;
  sprint_id?: string | null;
  operacional_id?: string | null;
  titulo: string;
  descricao?: string | null;
  /** Markdown escrito pelo gerente para o operacional; não passa pelo classificador. */
  material_apoio?: string | null;
  pontos: number;
  coluna_kanban: "planejado" | "em_andamento" | "pendente_aprovacao" | "concluida";
  bloqueado: boolean;
  motivo_bloqueio?: string | null;
  checklist: { texto: string; done: boolean }[];
  ordem: number;
  contador_reaberturas: number;
  bloqueado_manual: boolean;
  bloqueado_em?: string | null;
  bloqueado_por?: string | null;
  bloqueado_resolvido_por?: string | null;
  bloqueado_resolvido_em?: string | null;
  bloqueio_tipo?: "interno" | "cliente" | null;
  entrou_em_andamento_em?: string | null;
  travado_automatico: boolean;
  travado_override: boolean;
  travado_override_por?: string | null;
  travado_override_em?: string | null;
  extra: boolean;
  inovacao?: boolean;
  entrou_na_fila_em?: string | null;
  pull_em?: string | null;
  atribuida_manualmente: boolean;
  motivo_atribuicao_manual?: string | null;
  ordem_fila?: number | null;
  requer_aprovacao: boolean;
  pontos_legado?: number | null;
  nivel_travado_em?: string | null;
  classificacao_status?: "aplicada" | "em_revisao" | "provisoria" | "resolvida" | "manual" | null;
  motivo_revisao?: string | null;
  justificativa_nivel?: string | null;
  frente?: "software" | "mobile" | "dados" | "ia" | null;
  frente_definida_por?: "ia" | "gerente" | null;
  created_at: string;
  updated_at: string;
}

export interface TaskTransicaoKanban {
  id: string;
  task_id: string;
  campo: string;
  de?: string | null;
  para?: string | null;
  autor?: string | null;
  timestamp: string;
  motivo?: string | null;
  duracao_fase_anterior_segundos?: number | null;
}

export async function listTasksKanban(params: {
  project_id: string;
  sprint_id?: string;
  operacional_id?: string;
  funcionalidade_id?: string;
  coluna?: string;
}): Promise<TaskKanbanResponse[]> {
  const q = new URLSearchParams({ project_id: params.project_id });
  if (params.sprint_id) q.set("sprint_id", params.sprint_id);
  if (params.operacional_id) q.set("operacional_id", params.operacional_id);
  if (params.funcionalidade_id) q.set("funcionalidade_id", params.funcionalidade_id);
  if (params.coluna) q.set("coluna", params.coluna);
  const res = await apiFetch(`${API}/tasks?${q}`);
  if (!res.ok) throw new Error("Erro ao buscar tasks");
  return res.json();
}

export async function createTaskKanban(data: {
  project_id: string;
  titulo: string;
  sprint_id?: string;
  operacional_id?: string;
  funcionalidade_id?: string;
  descricao?: string;
  material_apoio?: string;
  coluna_kanban?: string;
  extra?: boolean;
  checklist?: { texto: string; done: boolean }[];
  requer_aprovacao?: boolean;
  opiniao_nivel?: number;
  nivel_gerente?: number;
}): Promise<TaskKanbanResponse> {
  const res = await apiFetch(`${API}/tasks`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
  if (res.status === 422) {
    const err = await res.json().catch(() => ({}));
    const detail = (err as { detail?: unknown }).detail;
    if (detail && typeof detail === "object" && !Array.isArray(detail) && Array.isArray((detail as { faltando?: unknown }).faltando)) {
      throw Object.assign(new Error("Texto insuficiente"), {
        status: 422,
        faltando: (detail as { faltando: string[] }).faltando,
      });
    }
    throw new Error(typeof detail === "string" ? detail : "Erro ao criar task");
  }
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error((err as { detail?: string }).detail ?? "Erro ao criar task");
  }
  return res.json();
}

export interface ReclassificarResponse {
  task_id: string;
  nivel_final: number;
  status: string;
  justificativa_nivel?: string | null;
  motivo_revisao?: string | null;
}

async function erroDetail(res: Response, padrao: string): Promise<Error> {
  const err = await res.json().catch(() => ({}));
  const detail = (err as { detail?: unknown }).detail;
  return new Error(typeof detail === "string" ? detail : padrao);
}

export async function reclassificarTask(id: string): Promise<ReclassificarResponse> {
  const res = await apiFetch(`${API}/tasks/${id}/reclassificar`, { method: "POST" });
  if (!res.ok) throw await erroDetail(res, "Erro ao reclassificar task");
  return res.json();
}

export async function resolverRevisaoNivel(id: string, nivel: number, motivo: string): Promise<ReclassificarResponse> {
  const res = await apiFetch(`${API}/tasks/${id}/revisao-nivel`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ nivel, motivo }),
  });
  if (!res.ok) throw await erroDetail(res, "Erro ao resolver revisão de nível");
  return res.json();
}

export async function definirNivelGerente(id: string, nivel: number): Promise<TaskKanbanResponse> {
  const res = await apiFetch(`${API}/tasks/${id}/nivel-gerente`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ nivel }),
  });
  if (!res.ok) throw await erroDetail(res, "Erro ao definir o nível da task");
  return res.json();
}

export async function opinarNivelTask(id: string, nivel: number): Promise<void> {
  const res = await apiFetch(`${API}/tasks/${id}/opiniao-nivel`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ nivel }),
  });
  if (!res.ok) throw await erroDetail(res, "Erro ao registrar opinião");
}

// Classificador de nível — tela de acompanhamento (líder/owner)

export interface ClassificadorMedia {
  nivel: number;
  media_s: number;
  media_sem_excluidas_s: number;
  n: number;
  n_total: number;
}

export interface ClassificadorAlerta {
  task_id: string;
  titulo: string | null;
  projeto: string | null;
  operacional: string | null;
  tempo_normalizado_s: number | null;
  media_nivel_s: number;
  nivel_real: number;
}

export interface ClassificadorExcluida {
  task_id: string;
  titulo: string | null;
  motivo_exclusao: string | null;
  excluida_em: string | null;
}

export interface ClassificadorAcuracia {
  n: number;
  exata: number;
  mais_menos_um: number;
  erro_medio_degraus: number;
  /** matriz[sugerido][real] = contagem (chaves JSON, sempre string). */
  matriz: Record<string, Record<string, number>>;
  por_nivel: Record<string, { precisao: number | null; cobertura: number | null }>;
}

export interface ClassificadorOpiniao {
  pessoa_id: string;
  nome: string | null;
  peso: number;
  acuracia: number;
  n: number;
}

export interface ClassificadorResumo {
  medias: ClassificadorMedia[];
  evolucao_medias: { semana: string; nivel: number; media_s: number }[];
  alertas: ClassificadorAlerta[];
  excluidas: ClassificadorExcluida[];
  acuracia: ClassificadorAcuracia;
  evolucao_acuracia: { mes: string; mais_menos_um: number; n: number }[];
  pesos_sinais: { sinal: string; peso: number }[];
  evolucao_pesos: { data: string; sinal: string; peso: number }[];
  vies_gerentes: { gerente_id: string; nome: string | null; vies: number; n: number }[];
  opinioes: { gerentes: ClassificadorOpiniao[]; operacionais: ClassificadorOpiniao[] };
  ritmos: { pessoa_id: string; nome: string | null; ritmo: number; n: number }[];
  gerentes: { id: string; nome: string | null }[];
}

export interface ClassificadorRevisaoItem {
  task_id: string;
  titulo: string | null;
  projeto: string | null;
  status: string;
  nivel_final: number | null;
  motivo_revisao: string | null;
  criado_em: string;
}

export interface ClassificadorParecida {
  task_id: string;
  titulo: string | null;
  similaridade: number;
  nivel_real: number;
  tempo_normalizado_s: number | null;
}

export interface ClassificadorClassificacao {
  id: string;
  task_id: string;
  tipo: string;
  criado_em: string;
  sinais: Record<string, { nota: number; evidencia: string }> | null;
  nivel_sinais: number | null;
  parecidas: ClassificadorParecida[] | null;
  nivel_parecidas: number | null;
  nivel_geral: number | null;
  justificativa_geral: string | null;
  opiniao_gerente: number | null;
  nivel_combinado: number | null;
  ajuste_tempo: number;
  nivel_final: number;
  status: string;
  motivo_revisao: string | null;
}

export interface ClassificadorTaskDetalhe {
  classificacao: ClassificadorClassificacao;
  aprendizado: Record<string, unknown> | null;
}

export async function getClassificadorResumo(periodo: "30" | "90" | "tudo", gerenteId?: string): Promise<ClassificadorResumo> {
  const q = new URLSearchParams({ periodo });
  if (gerenteId) q.set("gerente_id", gerenteId);
  const res = await apiFetch(`${API}/classificador/resumo?${q}`);
  if (!res.ok) throw await erroDetail(res, "Erro ao buscar resumo do classificador");
  return res.json();
}

export async function getClassificadorRevisao(): Promise<ClassificadorRevisaoItem[]> {
  const res = await apiFetch(`${API}/classificador/revisao`);
  if (!res.ok) throw await erroDetail(res, "Erro ao buscar fila de revisão");
  return res.json();
}

export async function getClassificadorBaixaConfianca(): Promise<ClassificadorRevisaoItem[]> {
  const res = await apiFetch(`${API}/classificador/baixa-confianca`);
  if (!res.ok) throw await erroDetail(res, "Erro ao buscar tasks de baixa confiança");
  return res.json();
}

export async function reclassificarGrupoRevisao(status: string, motivo_revisao: string | null): Promise<{ enfileiradas: number }> {
  const res = await apiFetch(`${API}/classificador/revisao/reclassificar`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ status, motivo_revisao }),
  });
  if (!res.ok) throw await erroDetail(res, "Erro ao reclassificar o grupo");
  return res.json();
}

export async function getClassificadorTask(id: string): Promise<ClassificadorTaskDetalhe> {
  const res = await apiFetch(`${API}/classificador/tasks/${id}`);
  if (!res.ok) throw await erroDetail(res, "Erro ao buscar classificação da task");
  return res.json();
}

export async function definirExclusaoAprendizado(taskId: string, excluida: boolean, motivo?: string): Promise<void> {
  const res = await apiFetch(`${API}/classificador/aprendizado/${taskId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ excluida, motivo: motivo ?? null }),
  });
  if (!res.ok) throw await erroDetail(res, "Erro ao atualizar exclusão da contagem");
}

export const FRENTES = [
  { value: "software", label: "Software" },
  { value: "mobile", label: "Mobile" },
  { value: "dados", label: "Dados" },
  { value: "ia", label: "IA" },
] as const;

export function rotuloFrente(f?: string | null): string {
  return FRENTES.find((x) => x.value === f)?.label ?? "";
}

export async function patchTaskKanban(
  id: string,
  data: {
    titulo?: string;
    descricao?: string;
    /** Texto vazio apaga o material de apoio. */
    material_apoio?: string;
    coluna_kanban?: string;
    operacional_id?: string | null;
    sprint_id?: string;
    funcionalidade_id?: string;
    bloqueado?: boolean;
    motivo_bloqueio?: string;
    checklist?: { texto: string; done: boolean }[];
    autor?: string;
    motivo?: string;
    bloqueado_manual?: boolean;
    bloqueado_por?: string;
    bloqueado_resolvido_por?: string;
    bloqueio_tipo?: "interno" | "cliente";
    extra?: boolean;
    requer_aprovacao?: boolean;
    frente?: "software" | "mobile" | "dados" | "ia";
  }
): Promise<TaskKanbanResponse> {
  const res = await apiFetch(`${API}/tasks/${id}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
  if (res.status === 409) {
    const err = await res.json().catch(() => ({}));
    throw Object.assign(new Error((err as { detail?: string }).detail ?? "WIP atingido"), { status: 409 });
  }
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    const detail = (err as { detail?: unknown }).detail;
    throw new Error(typeof detail === "string" ? detail : "Erro ao atualizar task");
  }
  return res.json();
}

/** Imagem anexada a uma task (fica no Storage; o download passa pelo backend, que confere o acesso). */
export interface TaskAnexo { nome: string; url: string; tamanho: number | null; criado_em: string | null }

export const TASK_ANEXO_MAX_BYTES = 4 * 1024 * 1024; // o proxy do Vercel aceita até 4,5 MB no corpo
export const TASK_ANEXO_TIPOS = "image/png,image/jpeg,image/webp,image/gif";

export function taskAnexoSrc(taskId: string, nome: string): string {
  return `${API}/tasks/${taskId}/anexos/${nome}`;
}

async function erroDoAnexo(res: Response, padrao: string): Promise<Error> {
  const err = await res.json().catch(() => ({}));
  const detail = (err as { detail?: unknown }).detail;
  return new Error(typeof detail === "string" ? detail : padrao);
}

export async function listTaskAnexos(taskId: string): Promise<TaskAnexo[]> {
  const res = await apiFetch(`${API}/tasks/${taskId}/anexos`);
  if (!res.ok) throw await erroDoAnexo(res, "Não foi possível carregar as imagens");
  return res.json();
}

export async function uploadTaskAnexo(taskId: string, arquivo: File): Promise<TaskAnexo> {
  const form = new FormData();
  form.append("arquivo", arquivo);
  const res = await apiFetch(`${API}/tasks/${taskId}/anexos`, { method: "POST", body: form });
  if (!res.ok) throw await erroDoAnexo(res, "Não foi possível enviar a imagem");
  return res.json();
}

export async function deleteTaskAnexo(taskId: string, nome: string): Promise<void> {
  const res = await apiFetch(`${API}/tasks/${taskId}/anexos/${nome}`, { method: "DELETE" });
  if (!res.ok) throw await erroDoAnexo(res, "Não foi possível remover a imagem");
}

/** Foto de perfil das pessoas. A chave vem do nome (igual à do backend), então o mesmo nome usa a mesma foto em todo lugar. */
export function chaveFoto(nome: string | null | undefined): string {
  return (nome ?? "")
    .normalize("NFKD")
    .replace(/[^\x00-\x7f]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 80);
}

export function fotoSrc(chave: string, versao: string): string {
  return `${API}/fotos/${chave}?v=${encodeURIComponent(versao)}`;
}

/** Foto inteira (sem o recorte quadrado do avatar), para ampliar ao clicar. */
export function fotoCompletaSrc(chave: string, versao: string): string {
  return `${API}/fotos/${chave}?tam=completa&v=${encodeURIComponent(versao)}`;
}

export async function listFotos(): Promise<Record<string, string>> {
  const res = await apiFetch(`${API}/fotos`);
  if (!res.ok) throw await erroDoAnexo(res, "Não foi possível carregar as fotos");
  return res.json();
}

export async function uploadFoto(nome: string, arquivo: Blob): Promise<void> {
  const form = new FormData();
  form.append("nome", nome);
  form.append("arquivo", arquivo, "foto");
  const res = await apiFetch(`${API}/fotos`, { method: "PUT", body: form });
  if (!res.ok) throw await erroDoAnexo(res, "Não foi possível enviar a foto");
}

export async function deleteFoto(chave: string): Promise<void> {
  const res = await apiFetch(`${API}/fotos/${chave}`, { method: "DELETE" });
  if (!res.ok) throw await erroDoAnexo(res, "Não foi possível remover a foto");
}

export async function moverTaskKanban(
  id: string,
  coluna_destino: string,
  autor?: string,
  motivo?: string
): Promise<TaskKanbanResponse> {
  const q = new URLSearchParams({ coluna_destino });
  if (autor) q.set("autor", autor);
  if (motivo) q.set("motivo", motivo);
  const res = await apiFetch(`${API}/tasks/${id}/mover?${q}`, { method: "POST" });
  if (res.status === 409) {
    const err = await res.json().catch(() => ({}));
    throw Object.assign(new Error((err as { detail?: string }).detail ?? "WIP atingido"), { status: 409 });
  }
  if (!res.ok) {
    // Arrastar o card é o caminho principal pros gates de pendente_aprovacao
    // (422: "requer aprovação do gerente" / "só sai via /aprovar ou
    // /rejeitar"). Antes só o 409 tinha a mensagem do backend lida — todo o
    // resto virava "Erro ao mover task" e a explicação se perdia.
    const err = await res.json().catch(() => ({}));
    throw Object.assign(new Error((err as { detail?: string }).detail ?? "Erro ao mover task"), { status: res.status });
  }
  return res.json();
}

/** Grava a nova ordem (prioridade) de tasks de uma coluna. */
export async function reordenarTasks(itens: { id: string; ordem: number }[]): Promise<void> {
  const res = await apiFetch(`${API}/tasks/reordenar/batch`, {
    method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify(itens),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error((err as { detail?: string }).detail ?? "Não foi possível reordenar");
  }
}

export async function overrideTravamentoTask(id: string, autor?: string): Promise<TaskKanbanResponse> {
  const q = new URLSearchParams();
  if (autor) q.set("autor", autor);
  const res = await apiFetch(`${API}/tasks/${id}/travado/override?${q}`, { method: "POST" });
  if (res.status === 409) {
    const err = await res.json().catch(() => ({}));
    throw Object.assign(new Error((err as { detail?: string }).detail ?? "Task não está em Em Andamento"), { status: 409 });
  }
  if (!res.ok) throw new Error("Erro ao suprimir alerta de travamento");
  return res.json();
}

export async function aprovarTask(id: string, autor?: string): Promise<TaskKanbanResponse> {
  const q = new URLSearchParams();
  if (autor) q.set("autor", autor);
  const res = await apiFetch(`${API}/tasks/${id}/aprovar?${q}`, { method: "POST" });
  if (res.status === 409) {
    const err = await res.json().catch(() => ({}));
    throw Object.assign(new Error((err as { detail?: string }).detail ?? "Task não está em Pendente de aprovação"), { status: 409 });
  }
  if (!res.ok) throw new Error("Erro ao aprovar task");
  return res.json();
}

export async function rejeitarTask(id: string, motivo: string, autor?: string): Promise<TaskKanbanResponse> {
  const res = await apiFetch(`${API}/tasks/${id}/rejeitar`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ motivo, autor }),
  });
  if (res.status === 409) {
    const err = await res.json().catch(() => ({}));
    throw Object.assign(new Error((err as { detail?: string }).detail ?? "Task não está em Pendente de aprovação"), { status: 409 });
  }
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error((err as { detail?: string }).detail ?? "Erro ao rejeitar task");
  }
  return res.json();
}

export async function deleteTaskKanban(id: string): Promise<void> {
  const res = await apiFetch(`${API}/tasks/${id}`, { method: "DELETE" });
  if (!res.ok) throw new Error("Erro ao excluir task");
}

export async function listTaskTransicoesKanban(taskId: string): Promise<TaskTransicaoKanban[]> {
  const res = await apiFetch(`${API}/tasks/${taskId}/transicoes`);
  if (!res.ok) throw new Error("Erro ao buscar histórico da task");
  return res.json();
}

// ── Task sugestões ────────────────────────────────────────────────────────────

export interface TaskSugestaoResponse {
  id: string;
  task_id: string;
  task_titulo: string;
  acao: string;
  motivo: string | null;
  origem_ingestion_id: string | null;
  aceita: boolean | null;
  criado_em: string;
  task_coluna_atual?: string | null;
}

export async function listTaskSugestoes(projectId: string): Promise<TaskSugestaoResponse[]> {
  const res = await apiFetch(`${API}/tasks/sugestoes?project_id=${encodeURIComponent(projectId)}`);
  if (!res.ok) throw new Error("Erro ao buscar sugestões");
  return res.json();
}

export async function resolveTaskSugestao(
  sugestaoId: string,
  aceita: boolean
): Promise<TaskSugestaoResponse> {
  const res = await apiFetch(`${API}/tasks/sugestoes/${sugestaoId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ aceita }),
  });
  if (!res.ok) throw new Error("Erro ao resolver sugestão");
  return res.json();
}

// ── Métricas ──────────────────────────────────────────────────────────────────

export interface SpiPoint {
  sprint_numero: number;
  pontos_previstos: number | null;
  pontos_realizados: number;
  spi: number | null;
  /** Avaliação da sprint confirmada. */
  fechada?: boolean;
  /** Valores guardados no fechamento (como a sprint terminou), não recalculados. */
  retrato?: boolean;
}

export interface ThroughputPoint {
  sprint_numero: number;
  tasks_total: number;
  tasks_concluidas: number;
  pontos_concluidos: number;
}

export interface CycleTimePoint {
  task_titulo: string;
  sprint_numero: number | null;
  cycle_time_horas: number;
  operacional_nome: string | null;
}

export interface CfdPoint {
  sprint_numero: number;
  planejado: number;
  em_andamento: number;
  pendente_aprovacao: number;
  concluida: number;
}

export async function getMetricasSpi(projectId: string): Promise<SpiPoint[]> {
  const res = await apiFetch(`${API}/metricas/${projectId}/spi`);
  if (!res.ok) throw new Error("Erro ao buscar SPI");
  return res.json();
}

export async function getMetricasThroughput(projectId: string): Promise<ThroughputPoint[]> {
  const res = await apiFetch(`${API}/metricas/${projectId}/throughput`);
  if (!res.ok) throw new Error("Erro ao buscar throughput");
  return res.json();
}

export async function getMetricasCycleTime(projectId: string): Promise<CycleTimePoint[]> {
  const res = await apiFetch(`${API}/metricas/${projectId}/cycle-time`);
  if (!res.ok) throw new Error("Erro ao buscar cycle-time");
  return res.json();
}

export async function getMetricasCfd(projectId: string): Promise<CfdPoint[]> {
  const res = await apiFetch(`${API}/metricas/${projectId}/cfd`);
  if (!res.ok) throw new Error("Erro ao buscar CFD");
  return res.json();
}

export interface PerformanceOperacionalPoint {
  operacional_id: string;
  operacional_nome: string;
  pontos_atribuidos: number;
  pontos_realizados: number;
  tasks_atribuidas: number;
  tasks_concluidas: number;
  spi: number | null;
}

export interface CycleTimeStats {
  p50_horas: number | null;
  p85_horas: number | null;
}

/** Sem `sprintNumero`, todas as sprints do projeto. */
export async function getMetricasPerformanceOperacional(projectId: string, sprintNumero?: number): Promise<PerformanceOperacionalPoint[]> {
  const qs = sprintNumero != null ? `?sprint_numero=${sprintNumero}` : "";
  const res = await apiFetch(`${API}/metricas/${projectId}/performance-operacional${qs}`);
  if (!res.ok) throw new Error("Erro ao buscar performance por operacional");
  return res.json();
}

export async function getMetricasCycleTimeStats(projectId: string): Promise<CycleTimeStats> {
  const res = await apiFetch(`${API}/metricas/${projectId}/cycle-time/stats`);
  if (!res.ok) throw new Error("Erro ao buscar estatísticas de cycle-time");
  return res.json();
}

// ---------------------------------------------------------------------------
// Performance — ranking de operacionais (líder)

export interface PerformanceOperacional {
  email: string;
  nome: string;
  score_final: number;
  entrega?: number | null;
  gerente?: number | null;
  qualidade?: number | null;
  autonomia?: number | null;
  janela_parcial: boolean;
  arquetipo_usado: string;
  explicacao?: PerformanceExplicacao | null;
  operacional_ids?: string[];
}

export type DimensaoPerformance = "entrega" | "gerente" | "qualidade" | "autonomia";

/** Visão da nota na tela de Performance: A (gerente, entrega e qualidade) ou B (só entrega e retrabalho). */
export type ReguaPerformance = "A" | "B";

/** Régua da conta (services/regua_performance.py): versão com que a sprint foi
 *  fechada e visão escolhida na tela. Ausente = régua 1 vista pela A. */
export interface ReguaNota {
  versao: number;
  tipo: ReguaPerformance;
}

/** A conta que gerou a nota (services/performance.py::_explicar). */
export interface PerformanceExplicacao {
  regua?: ReguaNota;
  dimensoes: {
    key: DimensaoPerformance;
    valor: number | null;
    peso: number;
    peso_efetivo: number;
    contribuicao: number | null;
    detalhe: Record<string, unknown>;
  }[];
  base: number | null;
  bonus: { pontos_extra: number; pontos_inovacao: number; fator_inovacao: number; bruto: number; teto: number; aplicado: number };
  score_final: number | null;
  limitado_a_100: boolean;
  sprints: number;
}

export interface EventoHistorico {
  quando: string | null;
  sprint_id: string;
  titulo: string;
  o_que: string;
  pontos: number | null;
  efeito: string | null;
  tom: "pos" | "neg" | "neutro";
  /** false quando o evento aconteceu mas ficou fora da conta (ex.: depois do fechamento). */
  conta: boolean;
  nota: string | null;
  respostas?: Record<string, number | null>;
}

export interface PerformanceHistorico {
  sprints: { sprint_id: string; numero: number | null; inicio: string | null; fim: string | null; modo_trabalho: "ATRIBUICAO" | "PULL" }[];
  entrega: EventoHistorico[];
  gerente: EventoHistorico[];
  qualidade: EventoHistorico[];
  autonomia: EventoHistorico[];
  bonus: EventoHistorico[];
}

export async function getPerformanceHistorico(
  projetoId: string, operacionalIds: string[], sprintId: string, regua: ReguaPerformance = "A",
): Promise<PerformanceHistorico> {
  const qs = new URLSearchParams({ operacional_ids: operacionalIds.join(","), sprint_id: sprintId, regua });
  const res = await apiFetch(`${API}/performance/${projetoId}/historico?${qs}`);
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error((err as { detail?: string }).detail ?? "Erro ao buscar o histórico da nota");
  }
  return res.json();
}

export interface PerformanceSprint {
  sprint_id: string;
  numero: number | null;
  pessoas: PerformanceOperacional[];
}

export interface PerformanceProjeto {
  projeto_id: string;
  projeto_nome: string;
  subarea: string | null;
  gerentes: { nome: string; email: string }[];
  /** Sprints fechadas, da mais recente para a mais antiga; nota isolada de cada uma. */
  sprints: PerformanceSprint[];
}

export interface PerformanceResponse {
  projetos: PerformanceProjeto[];
}

export type EscopoPerformance = "citi" | "pta";

export async function getPerformance(
  escopo: EscopoPerformance = "citi", regua: ReguaPerformance = "A",
): Promise<PerformanceResponse> {
  const res = await apiFetch(`${API}/performance?escopo=${escopo}&regua=${regua}`);
  if (!res.ok) throw new Error("Erro ao buscar ranking de performance");
  return res.json();
}

// Metodologia — documento interno (Líder e Gerente; bloqueado para operacional)

export interface MetodologiaResponse {
  titulo: string;
  conteudo: string;
  restrito: boolean;
}

export interface MetodologiaItem {
  slug: string;
  titulo: string;
  resumo: string;
}

export async function listMetodologia(): Promise<MetodologiaItem[]> {
  const res = await apiFetch(`${API}/metodologia`);
  if (!res.ok) throw new Error("Erro ao carregar os documentos");
  return res.json();
}

export async function getMetodologia(slug: string): Promise<MetodologiaResponse> {
  const res = await apiFetch(`${API}/metodologia/${slug}`);
  if (res.status === 403) throw new Error("Acesso restrito a Gerente e Líder");
  if (!res.ok) throw new Error("Erro ao carregar o documento");
  return res.json();
}

/** Pacote .zip com o PDF de todos os documentos que a pessoa pode abrir. */
export async function exportMetodologia(): Promise<Blob> {
  const res = await apiFetch(`${API}/metodologia/export`);
  if (!res.ok) throw new Error("Erro ao exportar os documentos");
  return res.blob();
}

export async function getMetodologiaPdf(slug: string): Promise<Blob> {
  const res = await apiFetch(`${API}/metodologia/${slug}/pdf`);
  if (!res.ok) throw new Error("Erro ao gerar o PDF");
  return res.blob();
}

// Painel de pessoas com acesso ao sistema

export interface PessoaResponse {
  id: string;
  nome: string;
  email: string;
  cargo: Cargo;
  projetos: string[];
  created_at: string | null;
}

export async function listPessoas(): Promise<PessoaResponse[]> {
  const res = await apiFetch(`${API}/pessoas`);
  if (res.status === 403) throw new Error("Acesso restrito a Líder e Owner");
  if (!res.ok) throw new Error("Erro ao carregar as pessoas");
  return res.json();
}

export async function alterarCargoPessoa(id: string, cargo: Cargo): Promise<PessoaResponse> {
  const res = await apiFetch(`${API}/pessoas/${id}/cargo`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ cargo }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error((err as { detail?: string }).detail ?? "Erro ao alterar o cargo");
  }
  return res.json();
}

const comCorpo = (method: string, corpo: unknown): RequestInit => ({
  method,
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(corpo),
});

// SPI travado por operacional do projeto (Líder e Gerente)

export interface SpiPorOperacionalDoProjeto {
  operacional_id: string;
  nome: string;
  spi: number | null;
  sprints_avaliadas: number;
  pontos_penalizados: number;
}

export async function getSpiDoProjeto(projectId: string): Promise<SpiPorOperacionalDoProjeto[]> {
  const res = await apiFetch(`${API}/projects/${projectId}/spi`);
  if (!res.ok) throw new Error("Erro ao buscar SPI por operacional");
  return res.json();
}

// Pessoas já cadastradas em outros projetos, para vincular sem redigitar

export interface OperacionalDisponivel {
  nome: string;
  email: string | null;
  papel: string | null;
  github_login: string | null;
  github_email: string | null;
  projetos: string[];
}

export async function listOperacionaisDisponiveis(projectId: string): Promise<OperacionalDisponivel[]> {
  const res = await apiFetch(`${API}/operacionais/disponiveis/${projectId}`);
  if (!res.ok) throw new Error("Erro ao buscar operacionais de outros projetos");
  return res.json();
}

// Pedido de task extra, reabertura de fechamento, redistribuição de pontos

export interface SolicitacaoTask {
  id: string;
  project_id: string;
  sprint_id: string | null;
  operacional_id: string;
  operacional_nome?: string | null;
  sugestao?: string | null;
  status: "pendente" | "atendida" | "recusada";
  criado_em: string;
  respondido_em: string | null;
}

export async function criarSolicitacaoTask(operacionalId: string, sugestao?: string): Promise<SolicitacaoTask> {
  const res = await apiFetch(`${API}/solicitacoes-task`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ operacional_id: operacionalId, sugestao: sugestao?.trim() || undefined }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error((err as { detail?: string }).detail ?? "Erro ao pedir nova task");
  }
  return res.json();
}

export async function listSolicitacoesTask(projectId: string): Promise<SolicitacaoTask[]> {
  const res = await apiFetch(`${API}/solicitacoes-task/projects/${projectId}`);
  if (!res.ok) throw new Error("Erro ao buscar pedidos de task");
  return res.json();
}

export async function resolverSolicitacaoTask(
  id: string,
  status: "atendida" | "recusada",
): Promise<SolicitacaoTask> {
  const res = await apiFetch(`${API}/solicitacoes-task/${id}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ status }),
  });
  if (!res.ok) throw new Error("Erro ao responder o pedido");
  return res.json();
}

export async function reabrirAvaliacaoSemanal(sprintId: string): Promise<void> {
  const res = await apiFetch(`${API}/avaliacoes/${sprintId}/confirmar`, { method: "DELETE" });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error((err as { detail?: string }).detail ?? "Erro ao reabrir o fechamento");
  }
}

export async function removerOperacionalDoProjeto(id: string): Promise<OperacionalResponse> {
  const res = await apiFetch(`${API}/operacionais/${id}/remover-do-projeto`, { method: "POST" });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error((err as { detail?: string }).detail ?? "Erro ao remover do projeto");
  }
  return res.json();
}

// ---------------------------------------------------------------------------
// Elegibilidade (Entrega 2)
// ---------------------------------------------------------------------------

export interface ElegivelPonto {
  operacional_id: string;
  nome: string;
  tasks_na_sprint: number;
  avaliado: boolean;
}

export async function getElegiveis(sprintId: string): Promise<ElegivelPonto[]> {
  const res = await apiFetch(`${API}/avaliacoes/${sprintId}/elegiveis`);
  if (!res.ok) throw new Error("Erro ao buscar elegíveis da sprint");
  return res.json();
}

export async function puxarTask(taskId: string): Promise<TaskKanbanResponse> {
  const res = await apiFetch(`${API}/tasks/${taskId}/puxar`, { method: "POST" });
  if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail ?? "Erro ao puxar task");
  return res.json();
}

export async function devolverTask(taskId: string): Promise<TaskKanbanResponse> {
  const res = await apiFetch(`${API}/tasks/${taskId}/devolver`, { method: "POST" });
  if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail ?? "Erro ao devolver task");
  return res.json();
}

// ---------------------------------------------------------------------------
// Acompanhamento dos projetos e metas por sprint (Rodada B1)
// ---------------------------------------------------------------------------

export interface AcompSprintRef { id: string; numero: number; fechada: boolean }
export interface AcompFuncionalidade {
  id: string;
  id_funcional: string | null;
  titulo: string | null;
  status: string | null;
  aprovada: boolean;
  pct_tasks: number | null;
  planejada_na_sprint: boolean;
}
export interface AcompMeta {
  total: number;
  entregues: number;
  batida: boolean | null;
  funcionalidades: AcompFuncionalidade[];
}
export interface AcompForaDaMeta { id: string; id_funcional: string | null; titulo: string | null }
export type AcompStatus = "critico" | "atencao" | "sem_dados" | "saudavel";
export interface AcompGerente { nome: string; email: string | null }
export interface AcompKpis {
  projetos: number;
  criticos: number;
  atencao: number;
  sem_dados: number;
  saudaveis: number;
  features_entregues: number | null;
  features_entregues_var: number | null;
  spi_medio: number | null;
  spi_medio_var: number | null;
  metas_batidas: number;
  metas_fechadas: number;
  projetos_sem_meta: number;
  tasks_travadas: number;
}
export interface AcompFilaItem { projeto_id: string; nome: string | null; gerente: string; status: AcompStatus; motivos: string[] }
export interface AcompMapaSprint {
  rel: number;
  numero: number | null;
  spi: number | null;
  meta_total: number;
  meta_entregues: number;
  meta_batida: boolean | null;
  parcial?: boolean; // sprint atual ainda aberta: o SPI é parcial
}
export interface AcompMapaProjeto { projeto_id: string; nome: string | null; sprints: AcompMapaSprint[] }
export interface AcompPonto { projeto_id: string; nome: string | null; pct_prazo: number; pct_escopo: number; travadas: number; status: AcompStatus }
export interface AcompDispersao { pontos: AcompPonto[]; sem_datas: number; sem_funcionalidades?: number }
export interface AcompPorGerente {
  nome: string;
  email: string | null;
  projetos: number;
  criticos: number;
  atencao: number;
  metas_batidas: number;
  metas_fechadas: number;
}
export interface AcompProgresso {
  pts_previstos: number;
  pts_concluidos: number;
  pct: number | null;
  tasks_total: number;
  tasks_planejadas: number;
  tasks_em_andamento: number;
  tasks_aguardando: number;
  tasks_concluidas: number;
  extras: number;
  travadas: number;
}
export interface AcompTendencia { numero: number; spi: number | null; parcial: boolean; meta_batida: boolean | null }
export interface AcompProjetoStatus {
  id: string;
  nome: string | null;
  subarea: Subarea;
  cliente: string | null;
  gerente: string | null;
  status: AcompStatus;
  motivos: string[];
  diagnostico: string;
  sinais: AcompSinal[];
  sprint_atual: AcompSprintRef | null;
  proximas_sprints: number;
  progresso: AcompProgresso | null;
  funcs_planejadas: number;
  funcs_planejadas_entregues: number;
  meta_total: number;
  meta_entregues: number;
  meta_funcionalidades: { id: string; id_funcional: string | null; titulo: string | null; aprovada: boolean; pct_tasks: number | null }[];
  pct_prazo: number | null;
  pct_escopo: number | null;
  travadas: number;
  tendencia: AcompTendencia[];
}
export interface AcompPlanejadaFunc {
  id: string;
  id_funcional: string | null;
  titulo: string | null;
  status: string | null;
  aprovada: boolean;
  na_meta: boolean;
  tasks_total: number;
  tasks_concluidas: number;
  pts_total: number;
  pts_concluidos: number;
}
export interface AcompTaskSprint {
  id: string;
  titulo: string | null;
  coluna: "planejado" | "em_andamento" | "pendente_aprovacao" | "concluida" | string;
  pontos: number;
  responsavel: string | null;
  operacional_id: string | null;
  funcionalidade: string | null;
  extra: boolean;
  travada: boolean;
}
export interface AcompanhamentoResponse {
  subarea: string;
  filtro_gerente: string | null;
  gerentes: AcompGerente[];
  kpis: AcompKpis;
  fila: AcompFilaItem[];
  mapa: AcompMapaProjeto[];
  dispersao: AcompDispersao;
  por_gerente: AcompPorGerente[];
  projetos: AcompProjetoStatus[];
}
export interface AcompSinal { codigo: string; texto: string }
export interface AcompDetalheResponse {
  projeto: { id: string; nome: string | null; cliente: string | null; gerente: string | null };
  progresso: AcompProgresso | null;
  planejamento: AcompPlanejadaFunc[];
  tasks: AcompTaskSprint[];
  status: AcompStatus;
  diagnostico: string;
  sinais: AcompSinal[];
  numeros: {
    spi_atual: number | null;
    spi_ultima_fechada?: number | null;
    sem_funcionalidades?: boolean;
    pct_prazo: number | null;
    pct_escopo: number | null;
    prazo_sem_dados: boolean;
    travadas: number;
    p85_horas: number | null;
  };
  sprint_atual: AcompSprintRef | null;
  proximas_sprints: AcompSprintRef[];
  meta: AcompMeta;
  planejadas_fora_da_meta: AcompForaDaMeta[];
  sprints: { numero: number; previsto: number; realizado: number; spi: number | null; meta_batida: boolean | null }[];
  time: {
    sprint_numero: number | null;
    mediana_squad: number | null;
    mediana_subarea: number | null;
    pessoas: { operacional_id: string; nome: string | null; realizado: number; previsto: number; tasks_total: number; tasks_concluidas: number; piso: number | null; abaixo: boolean | null }[];
  };
}
export interface MetaSprint { sprint_id: string; funcionalidade_ids: string[] }
export interface MetaEvento {
  funcionalidade_id: string | null;
  titulo: string | null;
  acao: string;
  pessoa_nome: string | null;
  criado_em: string;
}

async function erroDoBackend(res: Response, padrao: string): Promise<Error> {
  const err = await res.json().catch(() => ({}));
  const detail = (err as { detail?: unknown }).detail;
  return new Error(typeof detail === "string" ? detail : padrao);
}

/** "todos" = Tech e Produto; PTA nunca entra. */
export type AcompSubarea = Subarea | "todos";

export interface AcompPessoaTask {
  id: string;
  titulo: string | null;
  coluna: AcompTaskSprint["coluna"];
  pontos: number;
  extra: boolean;
  travada: boolean;
  fora_da_sprint: boolean;
}
export interface AcompPessoaProjeto {
  projeto_id: string;
  nome: string | null;
  subarea: Subarea;
  sprint_numero: number | null;
  pts_previstos: number;
  pts_concluidos: number;
  tasks_total: number;
  tasks_concluidas: number;
  travadas: number;
  tasks: AcompPessoaTask[];
}
export interface AcompPessoa { chave: string; nome: string; projetos: AcompPessoaProjeto[] }
export interface AcompOperacionaisResponse { subarea: string; pessoas: AcompPessoa[] }

export async function getAcompanhamentoOperacionais(subarea: AcompSubarea, gerenteEmail?: string): Promise<AcompOperacionaisResponse> {
  const q = new URLSearchParams({ subarea });
  if (gerenteEmail) q.set("gerente_email", gerenteEmail);
  const res = await apiFetch(`${API}/acompanhamento/operacionais?${q.toString()}`);
  if (!res.ok) throw await erroDoBackend(res, "Erro ao buscar os operacionais");
  return res.json();
}

/** `gerenteEmail`: e-mail do gerente, ou "sem" para projetos sem gerente. */
export async function getAcompanhamento(subarea: AcompSubarea, gerenteEmail?: string): Promise<AcompanhamentoResponse> {
  const q = new URLSearchParams({ subarea });
  if (gerenteEmail) q.set("gerente_email", gerenteEmail);
  const res = await apiFetch(`${API}/acompanhamento?${q.toString()}`);
  if (!res.ok) throw await erroDoBackend(res, "Erro ao buscar o acompanhamento");
  return res.json();
}

export async function getDetalheProjeto(id: string): Promise<AcompDetalheResponse> {
  const res = await apiFetch(`${API}/acompanhamento/projetos/${id}`);
  if (!res.ok) throw await erroDoBackend(res, "Erro ao buscar o detalhe do projeto");
  return res.json();
}

export async function getMetaSprint(sprintId: string): Promise<MetaSprint> {
  const res = await apiFetch(`${API}/sprints/${sprintId}/meta`);
  if (!res.ok) throw await erroDoBackend(res, "Erro ao buscar a meta da sprint");
  return res.json();
}

export async function definirMetaSprint(sprintId: string, funcionalidadeIds: string[]): Promise<MetaSprint> {
  const res = await apiFetch(`${API}/sprints/${sprintId}/meta`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ funcionalidade_ids: funcionalidadeIds }),
  });
  if (!res.ok) throw await erroDoBackend(res, "Erro ao salvar a meta da sprint");
  return res.json();
}

export async function getEventosMeta(sprintId: string): Promise<MetaEvento[]> {
  const res = await apiFetch(`${API}/sprints/${sprintId}/meta/eventos`);
  if (!res.ok) throw await erroDoBackend(res, "Erro ao buscar o histórico da meta");
  return res.json();
}

// Propostas de melhoria (PTA)

export type StatusProposta = "pendente" | "aprovada" | "recusada" | "adiada";

export interface PropostaMelhoria {
  id: string;
  project_id: string;
  operacional_id: string;
  operacional_nome?: string | null;
  titulo: string;
  valor_cliente: string;
  esforco: number;
  status: StatusProposta;
  motivo?: string | null;
  decidido_por?: string | null;
  decidido_em?: string | null;
  task_id?: string | null;
  sprint_id?: string | null;
  criado_em: string;
}

/** O detail do FastAPI pode ser string ou lista de erros de validação (422). */
function detalheProposta(err: unknown, padrao: string): string {
  const d = (err as { detail?: unknown }).detail;
  if (typeof d === "string") return d;
  if (Array.isArray(d) && d.length > 0) {
    const msg = (d[0] as { msg?: string }).msg;
    if (msg) return msg.replace(/^Value error, /, "");
  }
  return padrao;
}

export async function criarProposta(
  projectId: string,
  dados: { titulo: string; valor_cliente: string; esforco: number },
): Promise<PropostaMelhoria> {
  const res = await apiFetch(`${API}/projects/${projectId}/propostas`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(dados),
  });
  if (!res.ok) throw new Error(detalheProposta(await res.json().catch(() => ({})), "Erro ao enviar a proposta"));
  return res.json();
}

export async function listarPropostas(projectId: string): Promise<PropostaMelhoria[]> {
  const res = await apiFetch(`${API}/projects/${projectId}/propostas`);
  if (!res.ok) throw new Error(detalheProposta(await res.json().catch(() => ({})), "Erro ao buscar propostas"));
  return res.json();
}

export async function decidirProposta(
  id: string,
  acao: "aprovar" | "recusar" | "adiar",
  motivo?: string,
): Promise<PropostaMelhoria> {
  const res = await apiFetch(`${API}/propostas/${id}/decisao`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ acao, motivo: motivo?.trim() || undefined }),
  });
  if (!res.ok) throw new Error(detalheProposta(await res.json().catch(() => ({})), "Erro ao decidir a proposta"));
  return res.json();
}

// ── Backlog pessoal (todos os cargos) ─────────────────────────────────────────────────

export type BacklogPrioridade = "alta" | "media" | "baixa";

export type BacklogStatus = "planejado" | "andamento" | "concluido";

/** Um passo do checklist; mesmo formato do checklist das tasks. */
export interface PassoChecklist { texto: string; done: boolean }

export interface BacklogItem {
  id: string;
  titulo: string;
  notas: string | null;
  prioridade: BacklogPrioridade;
  status: BacklogStatus;
  /** Posição manual dentro da coluna (migração v20); ausente em linhas antigas. */
  ordem?: number;
  checklist: PassoChecklist[];
  feito: boolean;
  concluido_em: string | null;
  criado_em: string;
}

async function erroDoBacklog(res: Response, padrao: string): Promise<Error> {
  const err = await res.json().catch(() => ({}));
  const detail = (err as { detail?: unknown }).detail;
  return new Error(typeof detail === "string" ? detail : padrao);
}

export async function listBacklog(): Promise<BacklogItem[]> {
  const res = await apiFetch(`${API}/backlog`);
  if (!res.ok) throw await erroDoBacklog(res, "Não foi possível carregar o backlog");
  return res.json();
}

export async function createBacklogItem(data: { titulo: string; notas?: string; prioridade: BacklogPrioridade; status?: BacklogStatus; checklist?: PassoChecklist[] }): Promise<BacklogItem> {
  const res = await apiFetch(`${API}/backlog`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) });
  if (!res.ok) throw await erroDoBacklog(res, "Não foi possível criar o item");
  return res.json();
}

export async function updateBacklogItem(
  id: string,
  data: Partial<{ titulo: string; notas: string; prioridade: BacklogPrioridade; status: BacklogStatus; checklist: PassoChecklist[] }>,
): Promise<BacklogItem> {
  const res = await apiFetch(`${API}/backlog/${id}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) });
  if (!res.ok) throw await erroDoBacklog(res, "Não foi possível atualizar o item");
  return res.json();
}

/** Grava a ordem final de uma coluna; um card vindo de outra coluna muda de status junto. */
export async function reordenarBacklog(status: BacklogStatus, ids: string[]): Promise<BacklogItem[]> {
  const res = await apiFetch(`${API}/backlog/reordenar`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ status, ids }) });
  if (!res.ok) throw await erroDoBacklog(res, "Não foi possível reordenar");
  return res.json();
}

export async function deleteBacklogItem(id: string): Promise<void> {
  const res = await apiFetch(`${API}/backlog/${id}`, { method: "DELETE" });
  if (!res.ok) throw await erroDoBacklog(res, "Não foi possível apagar o item");
}

// ---------- Conexões com o Claude (MCP por pessoa) ----------

export interface ConexaoClaude {
  client_id: string;
  nome: string;
  criado_em: string;
  ultimo_uso_em: string | null;
}

export { voltarSeguro } from "./voltar.mjs";

async function jsonOuErro<T>(res: Response, padrao: string): Promise<T> {
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error((err as { detail?: string }).detail ?? padrao);
  }
  return res.json();
}

export async function verPedidoClaude(pedido: string): Promise<{ cliente: string; destino: string }> {
  return jsonOuErro(await apiFetch(`${API}/mcp-oauth/pedido/${encodeURIComponent(pedido)}`), "Pedido de conexão inválido");
}

export async function consentirClaude(pedido: string): Promise<{ redirect: string }> {
  const res = await apiFetch(`${API}/mcp-oauth/consentir`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ pedido }),
  });
  return jsonOuErro(res, "Não foi possível conectar");
}

export async function recusarClaude(pedido: string): Promise<{ redirect: string }> {
  const res = await apiFetch(`${API}/mcp-oauth/recusar`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ pedido }),
  });
  return jsonOuErro(res, "Não foi possível cancelar");
}

export async function listarConexoesClaude(): Promise<ConexaoClaude[]> {
  return jsonOuErro(await apiFetch(`${API}/mcp-oauth/conexoes`), "Conexões com o Claude indisponíveis");
}

export async function desconectarClaude(clientId: string): Promise<void> {
  const res = await apiFetch(`${API}/mcp-oauth/conexoes/${encodeURIComponent(clientId)}`, { method: "DELETE" });
  if (!res.ok) throw new Error("Não foi possível desconectar");
}

// ---------------------------------------------------------------------------
// Visão de Projeto de Produto (spec 2026-12-19). Tudo calculado no backend;
// a tela só desenha. `null` = o servidor publicado ainda não tem /produto.

export type ProdutoStatusEntregavel = "ok" | "and" | "ni";
export type ProdutoStatusSprint = "atual" | "aberta" | "futura" | "fechada";
export type ProdutoTipoEvento = "cliente" | "interna" | "entrega" | "prazo" | "marco" | "task";

export interface ProdutoEntregavel {
  id: string;
  codigo: string;
  titulo: string;
  criterios: string[];
  prioridade?: string | null;
  status: ProdutoStatusEntregavel;
  responsavel: string | null;
  pessoas_das_tasks: string[];
  aprovada_em: string | null;
  prazo: string | null;
  link: string | null;
  tasks_total: number;
  tasks_concluidas: number;
}

export interface ProdutoSprint {
  id: string;
  numero: number;
  nome: string | null;
  status: ProdutoStatusSprint;
  qtd_semanas: number | null;
  inicio: string | null;
  fim: string | null;
  semanas: { segunda: string; sexta: string; tem_recesso: boolean }[];
  aceite: { enviada_em: string | null; prazo: string | null; aceita_em: string | null };
  checklist: { id: string; texto: string; feito: boolean }[];
  entregaveis: ProdutoEntregavel[];
}

export interface ProdutoTaskExtra {
  prazo: string | null;
  prazo_origem: "manual" | "planning" | "entregavel" | null;
  depende_cliente: boolean;
  responsaveis: { operacional_id: string; nome: string; pontos: number }[];
  travada: boolean;
  atrasada: boolean;
  concluida_em: string | null;
}

export interface ProdutoItemAgenda {
  tipo: ProdutoTipoEvento;
  hora: string | null;
  titulo: string;
  detalhe: string | null;
  gerado?: string;
  evento_id?: string;
}

export interface ProdutoSemanaAgenda {
  segunda: string;
  rotulo: string;
  sprint: string;
  dias: { data: string; dia: string; recesso: boolean; itens: ProdutoItemAgenda[] }[];
}

/** Tipos de link do projeto (prd, discovery e claude vieram na migração v33). */
export type TipoLinkProjeto = "prd" | "discovery" | "figjam" | "prototipo" | "business_case" | "drive" | "claude";
export interface LinkProjeto { id: string; tipo: TipoLinkProjeto; url: string }

export interface ProdutoVisao {
  ativo: boolean;
  hoje: string;
  projeto: {
    /** Quem aprova (v31). decisor_ativo=false: o banco ainda não tem o campo. */
    decisor?: string | null;
    decisor_ativo?: boolean;
    pontos_focais: string | null;
    contrato_inicio: string | null;
    contrato_fim: string | null;
    recesso_inicio: string | null;
    recesso_fim: string | null;
    aceite_quem: string | null;
    aceite_dias_uteis: number | null;
    checkpoint: { dia: number; hora: string | null; com_quem: string | null; desde: string | null } | null;
    drive: { pasta_id: string; pasta_nome: string | null } | null;
    tec_acessos: string | null;
    tec_lacunas: string | null;
  };
  links: LinkProjeto[];
  semanas: { total: number; usadas: number; livres: number };
  sprints: ProdutoSprint[];
  tasks: Record<string, ProdutoTaskExtra>;
  proxima_entrega: { sprint_numero: number; fim: string | null; dias: number | null } | null;
  atencao_auto: { tipo: "late" | "trav" | "sem"; quantidade: number; detalhe: string }[];
  atencao: { id: string; tipo: "cli" | "ent" | "risco"; titulo: string; detalhe: string | null }[];
  eventos: { id: string; data: string; hora: string | null; tipo: ProdutoTipoEvento; titulo: string; detalhe: string | null }[];
  combinados: { id: string; titulo: string; texto: string | null; ordem: number }[];
  sistemas: {
    id: string; nome: string; o_que_se_sabe: string | null; situacao: string | null;
    situacao_tom: "and" | "ok" | "cli" | "ni" | null; produto_stack: string | null; ordem: number;
  }[];
  agenda: ProdutoSemanaAgenda[];
}

export interface ProdutoDrive {
  configurada: boolean;
  ativo: boolean;
  caminho?: { id: string; nome: string }[];
  itens?: {
    id: string; nome: string; pasta: boolean; tipo: string;
    modificado_em: string | null; autor: string | null; link: string | null;
  }[];
}

/** null quando o backend publicado ainda não tem a visão de Produto (404 da rota). */
export async function getProdutoVisao(projectId: string): Promise<ProdutoVisao | null> {
  const res = await apiFetch(`${API}/produto/projetos/${encodeURIComponent(projectId)}`);
  if (res.status === 404) return null;
  if (!res.ok) throw new Error("Não foi possível carregar o projeto");
  return res.json();
}

export async function getProdutoDrive(projectId: string, pasta?: string): Promise<ProdutoDrive | null> {
  const q = pasta ? `?pasta=${encodeURIComponent(pasta)}` : "";
  const res = await apiFetch(`${API}/produto/projetos/${encodeURIComponent(projectId)}/drive${q}`);
  if (res.status === 404) {
    const corpo = await res.json().catch(() => ({}));
    // 404 com mensagem própria = pasta fora do projeto; sem mensagem nossa = rota ainda não publicada.
    const detail = (corpo as { detail?: string }).detail;
    if (detail && detail !== "Not Found") throw new Error(detail);
    return null;
  }
  if (!res.ok) throw new Error("Não foi possível ler a pasta no Google Drive");
  return res.json();
}

// ---- edição da visão de Produto (parte c). Só a gestão; o servidor confere de novo.

async function produtoEnviar<T>(url: string, metodo: string, corpo?: unknown, base = "/produto"): Promise<T> {
  const res = await apiFetch(`${API}${base}${url}`, {
    method: metodo,
    headers: corpo === undefined ? undefined : { "Content-Type": "application/json" },
    body: corpo === undefined ? undefined : JSON.stringify(corpo),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    const detail = (err as { detail?: unknown }).detail;
    const msg = typeof detail === "string" ? detail
      : Array.isArray(detail) ? String((detail[0] as { msg?: string })?.msg ?? "Dados inválidos").replace(/^Value error, /, "")
      : "Não foi possível salvar";
    throw new Error(msg);
  }
  return (res.status === 204 ? undefined : await res.json()) as T;
}

export type ProdutoProjetoCampos = Partial<{
  decisor: string | null; pontos_focais: string | null; recesso_inicio: string | null; recesso_fim: string | null;
  aceite_quem: string | null; aceite_dias_uteis: number | null; checkpoint_dia: number | null;
  checkpoint_hora: string | null; checkpoint_com_quem: string | null; checkpoint_desde: string | null;
  tec_acessos: string | null; tec_lacunas: string | null;
}>;

export const produtoApi = {
  projeto: (projectId: string, campos: ProdutoProjetoCampos) =>
    produtoEnviar(`/projetos/${encodeURIComponent(projectId)}`, "PATCH", campos),
  definirDrive: (projectId: string, link: string) =>
    produtoEnviar(`/projetos/${encodeURIComponent(projectId)}/drive`, "PUT", { link }),
  removerDrive: (projectId: string) => produtoEnviar(`/projetos/${encodeURIComponent(projectId)}/drive`, "DELETE"),
  sprint: (sprintId: string, campos: Partial<{ nome: string | null; qtd_semanas: number; aceite_enviada_em: string | null; aceite_prazo: string | null; aceite_aceita_em: string | null }>) =>
    produtoEnviar(`/sprints/${encodeURIComponent(sprintId)}`, "PATCH", campos),
  novoChecklist: (sprintId: string, texto: string) =>
    produtoEnviar(`/sprints/${encodeURIComponent(sprintId)}/checklist`, "POST", { texto }),
  checklist: (itemId: string, campos: Partial<{ texto: string; feito: boolean }>) =>
    produtoEnviar(`/checklist/${encodeURIComponent(itemId)}`, "PATCH", campos),
  apagarChecklist: (itemId: string) => produtoEnviar(`/checklist/${encodeURIComponent(itemId)}`, "DELETE"),
  entregavel: (funcionalidadeId: string, campos: Partial<{ prazo: string | null; link_arquivo: string | null }>) =>
    produtoEnviar(`/entregaveis/${encodeURIComponent(funcionalidadeId)}`, "PATCH", campos),
  task: (taskId: string, campos: Partial<{ prazo: string | null; depende_cliente: boolean }>) =>
    produtoEnviar(`/tasks/${encodeURIComponent(taskId)}`, "PATCH", campos),
  definirLink: (projectId: string, tipo: TipoLinkProjeto, url: string) =>
    produtoEnviar(`/projetos/${encodeURIComponent(projectId)}/links`, "PUT", { tipo, url }),
  apagarLink: (linkId: string) => produtoEnviar(`/links/${encodeURIComponent(linkId)}`, "DELETE"),
  criar: (lista: "eventos" | "combinados" | "sistemas" | "atencao", projectId: string, corpo: Record<string, unknown>) =>
    produtoEnviar(`/projetos/${encodeURIComponent(projectId)}/${lista}`, "POST", corpo),
  editar: (lista: "eventos" | "combinados" | "sistemas" | "atencao", itemId: string, corpo: Record<string, unknown>) =>
    produtoEnviar(`/${lista}/${encodeURIComponent(itemId)}`, "PATCH", corpo),
  apagar: (lista: "eventos" | "combinados" | "sistemas" | "atencao", itemId: string) =>
    produtoEnviar(`/${lista}/${encodeURIComponent(itemId)}`, "DELETE"),
  /** Vários responsáveis, na ordem escolhida (a 1ª pessoa vira o responsável principal). */
  responsaveis: (taskId: string, operacionais: string[]) =>
    produtoEnviar(`/tasks/${encodeURIComponent(taskId)}/responsaveis`, "PUT", { operacionais }),
  /** Fecha a sprint de Produto (sem Avaliação) e trava a pontuação. */
  fecharSprint: (sprintId: string) => produtoEnviar(`/sprints/${encodeURIComponent(sprintId)}/fechar`, "POST"),
};

// Aba Onboarding: o que Produto cadastrou, visível em qualquer subárea.
// ---------------------------------------------------------------------------

export interface Onboarding {
  /** false: o banco ainda não tem as tabelas de Produto (v30). */
  ativo: boolean;
  links: LinkProjeto[];
  decisor: string | null;
  pontos_focais: string | null;
  pasta_drive: { nome: string | null; url: string } | null;
}

export async function getOnboarding(projectId: string): Promise<Onboarding> {
  const res = await apiFetch(`${API}/onboarding/projetos/${encodeURIComponent(projectId)}`);
  if (!res.ok) throw new Error("Não foi possível carregar o onboarding");
  return res.json();
}

export const onboardingApi = {
  /** Guarda o texto do arquivo, sem IA. */
  criarDocumentacaoInicial: async (projectId: string, arquivo: File): Promise<GeneratedDoc> => {
    const form = new FormData();
    form.append("modo", "pronto");
    form.append("arquivos", arquivo);
    const res = await apiFetch(`${API}/onboarding/projetos/${encodeURIComponent(projectId)}/documentacao-inicial`, { method: "POST", body: form });
    if (!res.ok) {
      const detail = ((await res.json().catch(() => ({}))) as { detail?: unknown }).detail;
      throw new Error(typeof detail === "string" ? detail : "Não foi possível criar a Documentação inicial");
    }
    return res.json();
  },
  definirLink: (projectId: string, tipo: TipoLinkProjeto, url: string) =>
    produtoEnviar(`/projetos/${encodeURIComponent(projectId)}/links`, "PUT", { tipo, url }, "/onboarding"),
  apagarLink: (linkId: string) => produtoEnviar(`/links/${encodeURIComponent(linkId)}`, "DELETE", undefined, "/onboarding"),
};

// Agenda (aba de Tech e PTA e Meu backlog): espelho do Google Calendar da equipe.
// ---------------------------------------------------------------------------

/** sem_permissao: conectou a conta, mas ainda não deixou mostrar a agenda. */
export type EstadoAgenda = "conectado" | "sem_permissao" | "sem_conexao" | "expirada" | "indisponivel";

export interface AgendaMembro {
  id: string; nome: string; eu: boolean; estado: EstadoAgenda;
  /** false: sem e-mail no cadastro, não dá para convidar. */
  recebe_convite: boolean;
}

/** Horários de Brasília, sem fuso. No dia inteiro, `fim` é o último dia. */
export interface AgendaEvento {
  chave: string;
  /** Só vem em compromisso que a própria pessoa criou. */
  id: string | null;
  titulo: string; inicio: string; fim: string; dia_inteiro: boolean;
  ocupado: boolean;
  /** Projeto da tela a que o compromisso pertence; null no pessoal. */
  projeto: string | null;
  membros: string[]; recorrente: boolean; pode_editar: boolean;
  origem: "google" | "docudata";
  descricao: string | null; local: string | null; meet: string | null; link: string | null;
  convidados: { nome: string; resposta: "accepted" | "declined" | "tentative" | "needsAction" }[];
  faltam_convites: number;
}

export interface AgendaProjeto {
  id: string; nome: string;
  /** false em Produto, que tem agenda própria, sem o Google. */
  marca_no_google: boolean;
}

export interface ContaGoogle { estado: EstadoAgenda; email: string | null }

export interface AgendaEquipe {
  /** false: faltam as credenciais do Google ou as migrações v34 e v35. */
  configurado: boolean;
  conta: ContaGoogle;
  projetos: AgendaProjeto[];
  membros: AgendaMembro[];
  eventos: AgendaEvento[];
}

export type AgendaEscopo = "esta" | "todas";
export type AgendaPeriodo = { inicio: string; fim: string; dia_inteiro: boolean };
export type AgendaMudanca = Partial<AgendaPeriodo & { titulo: string; descricao: string; meet: boolean }>;
export type AgendaNovo = AgendaPeriodo & {
  titulo: string; descricao: string | null; meet: boolean;
  repeticao: string | null; repetir_ate: string | null;
};

export async function getAgenda(projectId: string, de: string, ate: string): Promise<AgendaEquipe> {
  const res = await apiFetch(`${API}/agenda/projetos/${encodeURIComponent(projectId)}?de=${de}&ate=${ate}`);
  if (!res.ok) throw new Error("Não foi possível carregar a agenda");
  return res.json();
}

/** Agenda do Meu backlog: só a da pessoa. */
export async function getMinhaAgenda(de: string, ate: string): Promise<AgendaEquipe> {
  const res = await apiFetch(`${API}/agenda/minha?de=${de}&ate=${ate}`);
  if (!res.ok) throw new Error("Não foi possível carregar a agenda");
  return res.json();
}

/** Conta do Google conectada, para o Perfil. */
export async function getContaGoogle(): Promise<{ configurado: boolean; conta: ContaGoogle }> {
  const res = await apiFetch(`${API}/agenda/google`);
  if (!res.ok) throw new Error("Não foi possível carregar a conta do Google");
  return res.json();
}

export interface ProjetoDoPerfil {
  id: string;
  nome: string;
  area: "tech" | "produto";
  papeis: string[];
  finalizado: boolean;
  /** Já não está no squad. */
  saiu: boolean;
}

export interface ConquistaDoPerfil {
  id: string;
  total: number;
  niveis: number[];
  /** Maior nível alcançado; `null` se ainda não ganhou. */
  nivel: number | null;
  proximo: number | null;
}

/** Conquista cujo aviso a pessoa ainda não viu. */
export interface ConquistaNova {
  /** Identifica o aviso; volta em `marcarConquistasVistas`. */
  chave: string;
  id: string;
  nivel: number;
  /** Nome do projeto, nas peças que contam por projeto. */
  projeto: string | null;
}

export interface MinhasConquistas {
  liberado: boolean;
  projetos: ProjetoDoPerfil[];
  conquistas: ConquistaDoPerfil[];
  novas: ConquistaNova[];
}

/** Projetos e conquistas da pessoa logada. `liberado` é falso sem a conta Google do CITi conectada. */
export async function getMinhasConquistas(): Promise<MinhasConquistas> {
  const res = await apiFetch(`${API}/perfil/conquistas`);
  if (!res.ok) throw new Error("Não foi possível carregar suas conquistas");
  return { novas: [], ...(await res.json()) }; // o backend pode subir depois do frontend
}

/** Guarda que o aviso já apareceu, para não se repetir em outro aparelho. */
export const marcarConquistasVistas = (chaves: string[]) =>
  produtoEnviar<void>("/conquistas/vistas", "POST", { chaves }, "/perfil");

const projetoDaAgenda = (projectId: string) => `/projetos/${encodeURIComponent(projectId)}/eventos`;

export const agendaApi = {
  /** Endereço do Google em que a pessoa autoriza o acesso. */
  conectar: (voltar: string, liberar: boolean) =>
    produtoEnviar<{ url: string }>("/google/conectar", "POST", { voltar, liberar }, "/agenda"),
  permitir: () => produtoEnviar("/google/permissao", "POST", undefined, "/agenda"),
  retirarPermissao: () => produtoEnviar("/google/permissao", "DELETE", undefined, "/agenda"),
  desconectar: () => produtoEnviar("/google", "DELETE", undefined, "/agenda"),
  /** Com projeto, convida a equipe dele; sem, fica só na agenda da pessoa. */
  criar: (projectId: string | null, evento: AgendaNovo) =>
    produtoEnviar(projectId ? projetoDaAgenda(projectId) : "/eventos", "POST", evento, "/agenda"),
  editar: (id: string, mudanca: AgendaMudanca, escopo: AgendaEscopo) =>
    produtoEnviar(`/eventos/${encodeURIComponent(id)}`, "PATCH", { ...mudanca, escopo }, "/agenda"),
  apagar: (id: string, escopo: AgendaEscopo) =>
    produtoEnviar(`/eventos/${encodeURIComponent(id)}?escopo=${escopo}`, "DELETE", undefined, "/agenda"),
  /** Marca como do projeto e convida quem da equipe ainda não está no evento. */
  tornarDoProjeto: (projectId: string, id: string) =>
    produtoEnviar(`${projetoDaAgenda(projectId)}/${encodeURIComponent(id)}/projeto`, "POST", undefined, "/agenda"),
};

// Área de CS: documentos do CS e sprints de homologação (só líder/owner)
// ---------------------------------------------------------------------------

export type CsCategoria = "transcricao" | "referencia";
export type CsTipoTranscricao = "onboarding" | "review_cliente" | "homologacao" | "feedback_cs" | "outra";
export type CsTipoReferencia = "contrato" | "proposta" | "prd" | "repasse_feedback" | "csat" | "outro";

export interface CsDocumento {
  id: string;
  project_id: string;
  categoria: CsCategoria;
  tipo: CsTipoTranscricao | CsTipoReferencia | null;
  titulo: string;
  data_reuniao: string | null;
  sprint_numero: number | null;
  extensao: "pdf" | "docx" | "txt" | "md";
  tamanho: number;
  created_at: string;
}

export interface CsNovoDocumento {
  categoria: CsCategoria;
  tipo: string;
  titulo: string;
  arquivo: File;
  data_reuniao?: string;
  sprint_numero?: number;
}

/** Erro com o status HTTP, para a tela distinguir "ainda não ativado no servidor" de uma falha comum. */
export class ErroHttp extends Error {
  constructor(public status: number, mensagem: string) { super(mensagem); }
}

async function erroHttp(res: Response, padrao: string): Promise<ErroHttp> {
  const body = await res.json().catch(() => ({}));
  const detail = (body as { detail?: unknown }).detail;
  return new ErroHttp(res.status, typeof detail === "string" ? detail : padrao);
}

export async function listCsDocumentos(projectId: string): Promise<CsDocumento[]> {
  const res = await apiFetch(`${API}/cs/projetos/${projectId}/documentos`);
  if (!res.ok) throw await erroHttp(res, "Erro ao buscar os documentos do CS");
  return res.json();
}

export async function anexarCsDocumento(projectId: string, novo: CsNovoDocumento): Promise<CsDocumento> {
  const form = new FormData();
  form.append("arquivo", novo.arquivo);
  form.append("categoria", novo.categoria);
  form.append("tipo", novo.tipo);
  form.append("titulo", novo.titulo);
  if (novo.data_reuniao) form.append("data_reuniao", novo.data_reuniao);
  if (novo.sprint_numero) form.append("sprint_numero", String(novo.sprint_numero));
  const res = await apiFetch(`${API}/cs/projetos/${projectId}/documentos`, { method: "POST", body: form });
  if (!res.ok) throw await erroHttp(res, "Não foi possível anexar o documento");
  return res.json();
}

export async function removerCsDocumento(docId: string): Promise<void> {
  const res = await apiFetch(`${API}/cs/documentos/${docId}`, { method: "DELETE" });
  if (!res.ok) throw await erroHttp(res, "Não foi possível remover o documento");
}

export function csDocumentoUrl(docId: string): string {
  return `${API}/cs/documentos/${docId}/arquivo`;
}

export async function listSprintsHomologacao(projectId: string): Promise<{ sprint_id: string; sprint_numero: number }[]> {
  const res = await apiFetch(`${API}/cs/projetos/${projectId}/homologacao`);
  if (!res.ok) throw await erroHttp(res, "Erro ao buscar as sprints de homologação");
  return res.json();
}

// Agente da cronologia do CS. 503: ainda não ativado (v46); 409: projeto de PTA, que ele não atende.

export type CsEstadoAgente = "processando" | "pronto" | "falhou";
export type CsEstadoEixo = "verde" | "amarelo" | "vermelho" | "sem_dados";
export type CsNomeCampo = "definicao_sucesso" | "como_medir" | "cadencia_reunioes";

export interface CsFonte { tipo: string; id: string | null; data: string | null; rotulo: string }
export interface CsItemComFonte { texto: string; evidencia?: string; quem_cobrar?: string; fonte: CsFonte }
export interface CsRetrato {
  id: string;
  gatilho: string;
  gerado_em: string;
  fase: string;
  situacao_atual: string;
  eixos: Record<"prazo" | "escopo" | "dependencias" | "relacionamento", { estado: CsEstadoEixo; motivo: string; fontes: CsFonte[] }>;
  o_que_mudou: CsItemComFonte[];
  reconhecer: CsItemComFonte[];
  melhorar: CsItemComFonte[];
  pontos_de_atencao: string[];
  divergencias: string[];
  lacunas: string[];
  fontes_usadas: CsFonte[];
}
export interface CsSituacao { retrato: CsRetrato | null; estado: CsEstadoAgente; erro_codigo: string | null; atualizacoes_restantes: number }
export interface CsCampo { valor: string | null; origem: "agente" | "cs"; fonte_tipo: string | null; fonte_data: string | null; atualizado_em: string }
export type CsCampos = Record<CsNomeCampo, CsCampo | null>;
export interface CsPergunta {
  id: string;
  tipo: "possivel_fora_escopo" | "revisar_definicao_sucesso" | "outra";
  pergunta: string;
  evidencia: string;
  estado: "pendente" | "confirmada" | "descartada";
  observacao: string | null;
}
export interface CsExtracaoResumo { documento_id: string; estado: "processando" | "pronto" | "falhou" | "sem_texto"; truncado: boolean }
/** O que vale destacar de uma transcrição ou de um documento, com os mesmos nomes para os dois. */
export interface CsDestaques { sinal_satisfacao: string | null; elogios: string[]; preocupacoes: string[]; pedidos: string[]; pendencias: string[]; decisoes: string[] }
export interface CsUltimos {
  registro: { data: string; rotulo: string } | null;
  contato: { data: string | null; origem: string | null; dias: number | null; situacao: "em_dia" | "atencao" | "atrasado" | "sem_registro" };
  /** Projeto perto do fim (ou já encerrado) e sem o CSAT/NPS final; o do meio do projeto não conta. `faltam` é negativo depois da data. */
  encerramento?: { fim: string; faltam: number } | null;
}
/** `cobertura`: "sem_codigo" quando o projeto de Tech ainda não tem o código que liga a agenda a ele. */
export interface CsReuniao { cobertura: "agenda" | "sem_codigo"; reuniao: { titulo: string; tipo: "cliente" | "review"; inicio: string; online: boolean; dia_inteiro: boolean } | null }
/** Transcrição e documento de referência dividem a mesma resposta: cada um preenche os seus campos. */
export interface CsExtracao extends CsExtracaoResumo {
  extracao: {
    resumo: string;
    compromissos?: { quem: string; o_que: string; prazo: string | null }[];
    itens_de_escopo?: { descricao: string }[];
    imagens_nao_lidas?: number;
  } | null;
  destaques?: CsDestaques;
}
export type CsItemCronologia = { data: string } & (
  | { tipo: "retrato"; retrato: CsRetrato }
  | { tipo: "extracao"; extracao: { documento_id: string; titulo: string; categoria: CsCategoria; resumo: string | null } & CsDestaques }
  | { tipo: "pergunta"; pergunta: CsPergunta }
);

async function csJson<T>(caminho: string, erro: string, metodo = "GET", corpo?: unknown): Promise<T> {
  const res = await apiFetch(`${API}/cs${caminho}`, corpo === undefined
    ? { method: metodo }
    : { method: metodo, headers: { "Content-Type": "application/json" }, body: JSON.stringify(corpo) });
  if (!res.ok) throw await erroHttp(res, erro);
  return res.json();
}

export const csAgente = {
  fase: (id: string) => csJson<{ fase: string }>(`/projetos/${id}/fase`, "Erro ao buscar a fase do projeto"),
  reuniao: (id: string) => csJson<CsReuniao>(`/projetos/${id}/reuniao`, "Erro ao buscar a próxima reunião"),
  ultimos: (id: string) => csJson<CsUltimos>(`/projetos/${id}/ultimos`, "Erro ao buscar o último contato"),
  situacao: (id: string) => csJson<CsSituacao>(`/projetos/${id}/situacao`, "Erro ao buscar a situação do projeto"),
  atualizar: (id: string) => csJson<{ estado: CsEstadoAgente }>(`/projetos/${id}/situacao/atualizar`, "Não foi possível atualizar agora", "POST"),
  cronologia: (id: string, inicio: number, limite: number) =>
    csJson<{ itens: CsItemCronologia[]; tem_mais: boolean }>(`/projetos/${id}/cronologia?inicio=${inicio}&limite=${limite}`, "Erro ao buscar a cronologia"),
  campos: (id: string) => csJson<CsCampos>(`/projetos/${id}/campos`, "Erro ao buscar a definição de sucesso"),
  editarCampos: (id: string, campos: Partial<Record<CsNomeCampo, string>>) => csJson<CsCampos>(`/projetos/${id}/campos`, "Não foi possível salvar", "PATCH", campos),
  devolverCampo: (id: string, campo: CsNomeCampo) => csJson<CsCampos>(`/projetos/${id}/campos/${campo}/agente`, "Não foi possível devolver ao agente", "POST"),
  perguntas: (id: string) => csJson<CsPergunta[]>(`/projetos/${id}/perguntas?estado=pendente`, "Erro ao buscar as perguntas do agente"),
  responder: (perguntaId: string, resposta: "confirmada" | "descartada", observacao: string) =>
    csJson<CsPergunta>(`/perguntas/${perguntaId}/responder`, "Não foi possível responder", "POST", { resposta, observacao: observacao || null }),
  extracoes: (id: string) => csJson<CsExtracaoResumo[]>(`/projetos/${id}/extracoes`, "Erro ao buscar a leitura dos documentos"),
  extracao: (docId: string) => csJson<CsExtracao>(`/documentos/${docId}/extracao`, "Erro ao buscar a leitura do documento"),
};

// Mapa de oportunidades. O servidor decide o que cada perfil vê e pode fazer em cada projeto.

export type TipoOportunidade = "projeto" | "aditivo" | "renovacao" | "retainer";
export type Impactado = "equipe_operacional" | "departamento" | "decisor" | "empresa_toda";
export type EstadoOportunidade = "sugerida" | "validada" | "apresentada" | "qualificada" | "negociacao" | "descartada";
export interface CamposOportunidade {
  titulo: string;
  dor: string;
  ganho: string;
  impactados: Impactado[];
  quem_impacta: string | null;
  cliente_falou: boolean;
  /** "a_definir" é o "Ainda não sei" do operacional. */
  tipo: TipoOportunidade | "a_definir" | null;
}
/** O operacional recebe só até `created_at`: o resto é da gestão. */
export interface Oportunidade extends Omit<CamposOportunidade, "tipo"> {
  id: string;
  versao: number;
  origem: "agente" | "manual" | "review";
  projeto: string | null;
  minha: boolean;
  /** Definido pelo gerente ou pelo CS. O sugerido (agente ou operacional) fica separado. */
  tipo: TipoOportunidade | null;
  tipo_sugerido: TipoOportunidade | "a_definir" | null;
  estado: EstadoOportunidade;
  motivo_descarte: string | null;
  pode_validar: boolean;
  pode_conduzir: boolean;
  pode_recuperar: boolean;
  created_at: string;
  padrao?: number | null;
  interpretacao?: string | null;
  oportunidade?: string | null;
  pergunta_ao_cliente?: string | null;
  confianca?: "alta" | "media" | "baixa" | null;
  proximo_passo?: string | null;
  prazo?: string | null;
  valor_fechado?: number | null;
  /** `ref` abre o documento de origem; nulo quando a fonte não tem documento. */
  fatos?: { texto: string; fontes: { rotulo: string; data: string | null; tipo: string | null; ref: string | null }[] }[];
  projetos?: string[];
  autor?: string | null;
  historico?: { em: string; por: string | null; de: EstadoOportunidade | null; para: EstadoOportunidade }[];
}
export interface MapaOportunidades {
  perfil: { registra: boolean; gerente: boolean; valida: boolean; cs: boolean; operacional: boolean; tem_gerente: boolean };
  aguardando: { total: number; mais_antiga: string | null };
  itens: Oportunidade[];
}

async function opJson<T>(caminho: string, erro: string, metodo = "GET", corpo?: unknown): Promise<T> {
  const res = await apiFetch(`${API}${caminho}`, corpo === undefined
    ? { method: metodo }
    : { method: metodo, headers: { "Content-Type": "application/json" }, body: JSON.stringify(corpo) });
  if (!res.ok) throw await erroHttp(res, erro);
  return res.json();
}

const NAO_SALVOU = "Não foi possível salvar a oportunidade";
/** `versao` evita que uma tela velha sobrescreva a mudança de outra pessoa (409). */
export const oportunidadesApi = {
  listar: (projectId: string) => opJson<MapaOportunidades>(`/projects/${projectId}/oportunidades`, "Não foi possível buscar as oportunidades"),
  registrar: (projectId: string, c: CamposOportunidade) => opJson<Oportunidade>(`/projects/${projectId}/oportunidades`, NAO_SALVOU, "POST", c),
  validar: (o: Oportunidade, c: CamposOportunidade) => opJson<Oportunidade>(`/oportunidades/${o.id}/validar`, NAO_SALVOU, "POST", { ...c, versao: o.versao }),
  descartar: (o: Oportunidade, motivo: string) => opJson<Oportunidade>(`/oportunidades/${o.id}/descartar`, NAO_SALVOU, "POST", { motivo, versao: o.versao }),
  /** O documento de origem. PDF e texto abrem no navegador, com um tipo que nunca executa nada; o resto baixa. */
  fonte: async (oportunidadeId: string, ref: string): Promise<{ blob: Blob; nome: string; abre: boolean }> => {
    const res = await apiFetch(`${API}/oportunidades/${oportunidadeId}/fontes/${ref}`);
    if (!res.ok) throw await erroHttp(res, "Não foi possível abrir o documento");
    const mime = res.headers.get("content-type") ?? "", pdf = mime.startsWith("application/pdf"), texto = mime.startsWith("text/");
    return {
      blob: new Blob([await res.arrayBuffer()], { type: pdf ? "application/pdf" : texto ? "text/plain;charset=utf-8" : "application/octet-stream" }),
      nome: /filename="([^"]+)"/.exec(res.headers.get("content-disposition") ?? "")?.[1] ?? "documento", abre: pdf || texto,
    };
  },
  recuperar: (o: Oportunidade) => opJson<Oportunidade>(`/oportunidades/${o.id}/recuperar`, NAO_SALVOU, "POST", { versao: o.versao }),
  conduzir: (o: Oportunidade, x: { estado: EstadoOportunidade; proximo_passo: string; prazo: string | null; valor_fechado?: number | null }) =>
    opJson<Oportunidade>(`/oportunidades/${o.id}/andamento`, NAO_SALVOU, "PATCH", { ...x, versao: o.versao }),
};

export async function marcarHomologacao(sprintId: string, homologacao: boolean): Promise<void> {
  const res = await apiFetch(`${API}/cs/sprints/${sprintId}/homologacao`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ homologacao }),
  });
  if (!res.ok) throw await erroHttp(res, "Não foi possível marcar a sprint");
}

export interface CsContato { data: string; origem: "feedback_cs" | "repasse_feedback" | "csat" }

/** Último contato de CS por id de projeto. */
export async function getCsContatos(): Promise<Record<string, CsContato>> {
  const res = await apiFetch(`${API}/cs/contatos`);
  if (!res.ok) throw await erroHttp(res, "Erro ao buscar os últimos contatos");
  return res.json();
}

/** Corrige o cliente do projeto (o nome da conta na Carteira). Só líder/owner. */
export async function editarClienteCs(projectId: string, cliente: string): Promise<string> {
  const res = await apiFetch(`${API}/cs/projetos/${projectId}/cliente`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ cliente }),
  });
  if (!res.ok) throw await erroHttp(res, "Não foi possível salvar o cliente");
  return ((await res.json()) as { client: string }).client;
}


/** Gerentes e operacionais que podem entrar num projeto que ainda vai ser criado. */
export async function getCandidatosNovoProjeto(): Promise<{ gerentes: CandidatoGerente[]; operacionais: OperacionalDisponivel[] }> {
  const res = await apiFetch(`${API}/operacionais/candidatos-novo-projeto`);
  if (!res.ok) throw await erroApi(res, "Não foi possível carregar as pessoas do DocuData");
  return res.json();
}

// Pedido de salas: operacional → gerente do projeto → diretoria (CTO ou COO)

export interface ProjetoSala {
  id: string;
  nome: string;
  subarea: Subarea;
  gerentes: string[];
  vai_direto: boolean;
}

export interface PedidoSala {
  id: string;
  /** null nos três: pedido sem projeto. */
  projeto_id: string | null;
  projeto_nome: string | null;
  subarea: Subarea | null;
  titulo: string;
  descricao: string;
  solicitante: string;
  meu: boolean;
  inicio: string;
  fim: string;
  alt_inicio: string | null;
  alt_fim: string | null;
  urgente: boolean;
  criado_em: string;
  status: "aguardando_gerente" | "aguardando_diretoria" | "recusado" | "aprovado" | "cancelado";
  cancelado_em: string | null;
  posso_cancelar: boolean;
  /** Reserva direta: quem pediu é quem reservou (CTO e COO). */
  reserva_direta: boolean;
  /** Calculado no servidor, só enquanto a etapa espera resposta. */
  respondo_como: "gerente" | "diretoria" | null;
  gerente: { nome: string; em: string } | null;
  diretoria: { nome: string; em: string } | null;
  recusado_por: "gerente" | "diretoria" | null;
  motivo_recusa: string | null;
  sala: string | null;
  sala_inicio: string | null;
  sala_fim: string | null;
  horario: "sugerido" | "alternativo" | "outro" | null;
  na_agenda: boolean | null;
}

export interface PainelSalas {
  hoje: string;
  antecedencia_dias: number;
  max_horas: number;
  pode_pedir: boolean;
  /** CTO e COO reservam direto, sem pedido. */
  pode_reservar: boolean;
  projetos: ProjetoSala[];
  pedidos: PedidoSala[];
  salas_usadas: string[];
}

export interface NovoPedidoSala {
  project_id: string | null;
  titulo: string;
  descricao: string;
  inicio: string;
  fim: string;
  alt_inicio?: string;
  alt_fim?: string;
  urgente: boolean;
}

async function chamarSalas(caminho: string, erroPadrao: string, init?: RequestInit): Promise<Response> {
  const res = await apiFetch(`${API}/salas${caminho}`, init);
  if (!res.ok) {
    const { detail } = (await res.json().catch(() => ({}))) as { detail?: string | { codigo?: string; mensagem?: string } };
    const mensagem = typeof detail === "string" ? detail : detail?.mensagem ?? erroPadrao;
    throw Object.assign(new Error(mensagem), { status: res.status, codigo: typeof detail === "object" ? detail?.codigo : undefined });
  }
  return res;
}

export async function getSalas(): Promise<PainelSalas> {
  return (await chamarSalas("", "Erro ao carregar os pedidos de sala")).json();
}

export async function pedirSala(pedido: NovoPedidoSala): Promise<PedidoSala> {
  return (await chamarSalas("/pedidos", "Não foi possível enviar o pedido", comCorpo("POST", pedido))).json();
}

export async function reservarSala(
  reserva: { titulo: string; sala: string; inicio: string; fim: string; descricao?: string },
): Promise<PedidoSala> {
  return (await chamarSalas("/reservas", "Não foi possível reservar a sala", comCorpo("POST", reserva))).json();
}

export async function encaminharPedidoSala(id: string): Promise<PedidoSala> {
  return (await chamarSalas(`/pedidos/${id}/encaminhar`, "Não foi possível encaminhar o pedido", { method: "POST" })).json();
}

export async function recusarPedidoSala(id: string, motivo: string): Promise<PedidoSala> {
  return (await chamarSalas(`/pedidos/${id}/recusar`, "Não foi possível recusar o pedido", comCorpo("POST", { motivo }))).json();
}

export async function aprovarPedidoSala(
  id: string,
  reserva: { sala: string; inicio: string; fim: string },
): Promise<PedidoSala> {
  return (await chamarSalas(`/pedidos/${id}/aprovar`, "Não foi possível aprovar o pedido", comCorpo("POST", reserva))).json();
}

export async function cancelarPedidoSala(id: string): Promise<PedidoSala> {
  return (await chamarSalas(`/pedidos/${id}/cancelar`, "Não foi possível cancelar o pedido", { method: "POST" })).json();
}

// ── Ritos do projeto pela agenda (só Tech) ──

export type TipoRito = "planning" | "review" | "working_day" | "cliente" | "daily" | "outro";
export type StatusRito = "nao_marcado" | "marcado" | "pendente" | "atrasado" | "feito" | "nao_aconteceu" | "opcional" | "no_fim";
export type SituacaoRito = "online" | "presencial" | "nao_aconteceu";

export interface Rito {
  id: string;
  titulo: string;
  tipo: TipoRito;
  tipo_nome: string;
  inicio: string;
  fim: string;
  dia_inteiro: boolean;
  online: boolean;
  recorrente: boolean;
  status: StatusRito;
  situacao: SituacaoRito | null;
  registro: string | null;
  sem_transcricao: boolean;
  registrado_por_nome: string | null;
}

export interface ItemDaSprint {
  tipo: TipoRito | "ata_sprint" | "avaliacao" | "relatorio" | "devolutiva";
  /** Só nos itens de fim de sprint; pode ser a anterior, se ficou devendo. */
  sprint?: number;
  nome: string;
  status: StatusRito;
  detalhe: string | null;
  quando?: string;
}

export interface ResumoRitos {
  sprint: number | null;
  itens: ItemDaSprint[];
  sem_registro: number;
  /** Dos últimos 30 dias, sem a daily. null quando nada venceu ainda. */
  no_prazo_pct: number | null;
  tres_semanas: boolean;
}

export interface RitosDoProjeto extends ResumoRitos {
  codigo: string | null;
  /** Quem é da equipe e o DocuData não conseguiu ler agora. */
  sem_acesso: string[];
  google_falhou: boolean;
  ritos: Rito[];
}

export interface RitosNoPainel extends ResumoRitos {
  id: string;
  nome: string;
  gerentes: string[];
  /** O mais recente já enviado. null também para quem não pode ler. */
  relatorio: { sprint: number; enviado_em: string; texto: string; pessoas: PessoaRelatorio[] } | null;
}

export type DestinoRelatorio = "lideranca" | "operacional";
export interface IndicadorSprint { nome: string; valor: number | null; maximo: number; /** null com menos de 5 pessoas. */ media: number | null }

export interface PessoaRelatorio {
  id: string;
  nome: string;
  forte: string;
  melhorar: string;
  acao: string;
  /** Nunca chega ao operacional. */
  lideranca: string;
  indicadores: IndicadorSprint[];
  divergencia: string | null;
}

export interface RelatorioSprint {
  sprint: number;
  pode_escrever: boolean;
  /** Avaliação semanal confirmada: já há números travados. */
  avaliada: boolean;
  enviado_lideranca_em: string | null;
  enviado_operacional_em: string | null;
  texto: string;
  pessoas: PessoaRelatorio[];
}

export interface MeuRelatorio {
  projeto: string;
  sprint: number;
  enviado_em: string;
  forte: string;
  melhorar: string;
  acao: string;
  indicadores: IndicadorSprint[];
  tasks: { titulo: string; o_que: string; efeito: string | null; tom: string }[];
}

const ritosDe = (projectId: string) => `${API}/projects/${encodeURIComponent(projectId)}/ritos`;

export async function getRitos(projectId: string, sincronizar = false): Promise<RitosDoProjeto> {
  const res = await apiFetch(`${ritosDe(projectId)}${sincronizar ? "?sincronizar=true" : ""}`);
  if (!res.ok) throw await erroApi(res, "Não foi possível carregar os ritos");
  return res.json();
}

export async function definirCodigoRitos(projectId: string, codigo: string | null): Promise<void> {
  const res = await apiFetch(`${ritosDe(projectId)}/codigo`, {
    method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ codigo }),
  });
  if (!res.ok) throw await erroApi(res, "Use de 2 a 20 letras, números ou hífen");
}

export async function mudarTipoRito(projectId: string, ritoId: string, tipo: TipoRito): Promise<void> {
  const res = await apiFetch(`${ritosDe(projectId)}/${encodeURIComponent(ritoId)}/tipo`, {
    method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ tipo }),
  });
  if (!res.ok) throw await erroApi(res, "Não foi possível mudar o tipo");
}

/** Lança `ValidationError` quando o arquivo não parece uma reunião; aí dá para repetir com `force`. */
export async function registrarRito(projectId: string, ritoId: string, d: {
  situacao: SituacaoRito; registro: string; semTranscricao: boolean; arquivo: File | null; force?: boolean;
}): Promise<{ documento_id: string | null }> {
  const form = new FormData();
  form.append("situacao", d.situacao);
  form.append("registro", d.registro);
  if (d.semTranscricao) form.append("sem_transcricao", "true");
  if (d.arquivo) form.append("arquivo", d.arquivo);
  if (d.force) form.append("force", "true");
  const res = await apiFetch(`${ritosDe(projectId)}/${encodeURIComponent(ritoId)}/registro`, { method: "POST", body: form });
  if (!res.ok) {
    const err = await res.clone().json().catch(() => null);
    if (res.status === 422 && err?.detail?.tipo_detectado !== undefined) throw new ValidationError(err.detail as ValidationError422);
    throw await erroApi(res, "Não foi possível registrar a reunião");
  }
  return res.json();
}

const relatorioDe = (projectId: string, sprint: number) => `${API}/projects/${encodeURIComponent(projectId)}/sprints/${sprint}/relatorio`;

export async function getRelatorioSprint(projectId: string, sprint: number): Promise<RelatorioSprint> {
  const res = await apiFetch(relatorioDe(projectId, sprint));
  if (!res.ok) throw await erroApi(res, "Não foi possível carregar o relatório");
  return res.json();
}

/** Salva o rascunho; com `enviar`, também manda para a liderança ou para cada operacional. */
export async function salvarRelatorioSprint(
  projectId: string, sprint: number, d: RelatorioSprint, enviar: DestinoRelatorio | null,
): Promise<{ avisados: number; sem_email: string[] }> {
  const res = await apiFetch(relatorioDe(projectId, sprint), {
    method: "PUT", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ texto: d.texto, enviar, pessoas: d.pessoas.map(({ id, forte, melhorar, acao, lideranca }) => ({ id, forte, melhorar, acao, lideranca })) }),
  });
  if (!res.ok) throw await erroApi(res, "Não foi possível salvar o relatório");
  return res.json();
}

export async function getMeusRelatorios(): Promise<{ relatorios: MeuRelatorio[] }> {
  const res = await apiFetch(`${API}/perfil/relatorios`);
  if (!res.ok) throw await erroApi(res, "Não foi possível carregar seus relatórios");
  return res.json();
}

export async function getPainelRitos(): Promise<{ projetos: RitosNoPainel[] }> {
  const res = await apiFetch(`${API}/acompanhamento/ritos`);
  if (!res.ok) throw await erroApi(res, "Não foi possível carregar os ritos");
  return res.json();
}
