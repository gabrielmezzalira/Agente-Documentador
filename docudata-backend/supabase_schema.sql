-- DocuData — Supabase schema
-- Todo o arquivo é idempotente (CREATE TABLE/INDEX IF NOT EXISTS, ALTER TABLE
-- ADD COLUMN IF NOT EXISTS, DROP VIEW IF EXISTS + CREATE) — pode ser colado e
-- executado por inteiro no SQL Editor do Supabase a qualquer momento, mesmo
-- que parte já esteja aplicada. Nunca roda sozinho (sem CI/CD de schema).

CREATE TABLE IF NOT EXISTS projects (
    id              uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    name            text        NOT NULL,
    client          text        NOT NULL,
    description     text,
    squad           text,           -- membros e papéis do squad do projeto
    budget_usd      float,          -- NULL = sem limite; valor em USD
    gemini_api_key  text,           -- chave por projeto; nunca exposta na API
    is_delivered    boolean     NOT NULL DEFAULT false,
    created_at      timestamptz DEFAULT now()
);

CREATE TABLE IF NOT EXISTS ingestions (
    id                uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id        uuid        REFERENCES projects(id) ON DELETE CASCADE,
    sprint_number     int         NOT NULL,
    file_name         text,
    file_type         text,
    tipo_documentacao text        CHECK (tipo_documentacao IS NULL OR tipo_documentacao IN ('planning','daily','review','retrospectiva','commit','outro')),
    extracted_content jsonb,
    input_tokens      int         DEFAULT 0,
    output_tokens     int         DEFAULT 0,
    cost_usd          float       DEFAULT 0,
    created_at        timestamptz DEFAULT now()
);

-- Se as tabelas já existem, rode apenas os ALTERs abaixo:
-- ALTER TABLE projects ADD COLUMN IF NOT EXISTS is_delivered boolean NOT NULL DEFAULT false;
-- ALTER TABLE projects ADD COLUMN IF NOT EXISTS budget_usd float;
-- ALTER TABLE projects ADD COLUMN IF NOT EXISTS squad text;
-- ALTER TABLE projects ADD COLUMN IF NOT EXISTS gemini_api_key text;
-- ALTER TABLE generated_docs ADD COLUMN IF NOT EXISTS input_tokens int DEFAULT 0;
-- ALTER TABLE generated_docs ADD COLUMN IF NOT EXISTS output_tokens int DEFAULT 0;
-- ALTER TABLE generated_docs ADD COLUMN IF NOT EXISTS cost_usd float DEFAULT 0;
-- ALTER TABLE ingestions ADD COLUMN IF NOT EXISTS input_tokens int DEFAULT 0;
-- ALTER TABLE ingestions ADD COLUMN IF NOT EXISTS output_tokens int DEFAULT 0;
-- ALTER TABLE ingestions ADD COLUMN IF NOT EXISTS cost_usd float DEFAULT 0;
-- ALTER TABLE ingestions ADD COLUMN IF NOT EXISTS tipo_documentacao text;
-- ALTER TABLE ingestions ADD CONSTRAINT ingestions_tipo_documentacao_check
--   CHECK (tipo_documentacao IS NULL OR tipo_documentacao IN ('planning','daily','review','outro'));

-- Migration v2: adicionar 'retrospectiva' e 'commit' ao tipo_documentacao
-- ALTER TABLE ingestions DROP CONSTRAINT ingestions_tipo_documentacao_check;
-- ALTER TABLE ingestions ADD CONSTRAINT ingestions_tipo_documentacao_check
--   CHECK (tipo_documentacao IS NULL OR tipo_documentacao IN ('planning','daily','review','retrospectiva','commit','outro'));

CREATE TABLE IF NOT EXISTS generated_docs (
    id            uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id    uuid        REFERENCES projects(id) ON DELETE CASCADE,
    doc_type      text        NOT NULL,
    sprint_number int,
    content       text        NOT NULL,
    input_tokens  int         DEFAULT 0,
    output_tokens int         DEFAULT 0,
    cost_usd      float       DEFAULT 0,
    created_at    timestamptz DEFAULT now()
);

-- Phase 7: Funcionalidades, Transições de Status e campos de contrato em projects
CREATE TABLE IF NOT EXISTS funcionalidades (
    id                      uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id              uuid        REFERENCES projects(id) ON DELETE CASCADE,
    id_funcional            text        NOT NULL,
    titulo                  text        NOT NULL,
    descricao               text,
    criterios_aceite        text[]      NOT NULL DEFAULT '{}',
    prioridade              text        NOT NULL DEFAULT 'should',
    status                  text        NOT NULL DEFAULT 'nao_iniciada',
    -- ORFA desde set/2026: as tres colunas abaixo (status_cliente,
    -- data_aprovacao_cliente, testes_e2e) faziam parte da trilha de
    -- acompanhamento do cliente, removida do codigo. Nenhum endpoint le ou
    -- escreve nelas hoje. Ficam no banco de proposito, para nao destruir dado.
    status_cliente          text        NOT NULL DEFAULT 'nao_enviado',
    data_aprovacao_cliente  date,
    responsavel             text,
    sprint_alvo             text,
    testes_e2e              text[]      NOT NULL DEFAULT '{}',
    created_at              timestamptz DEFAULT now()
);

CREATE TABLE IF NOT EXISTS transicoes_status (
    id                              uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    funcionalidade_id               uuid        REFERENCES funcionalidades(id) ON DELETE CASCADE,
    campo                           text        NOT NULL,
    de                              text        NOT NULL,
    para                            text        NOT NULL,
    autor                           text,
    timestamp                       timestamptz DEFAULT now(),
    motivo                          text,
    duracao_fase_anterior_segundos  integer
);

ALTER TABLE projects ADD COLUMN IF NOT EXISTS data_inicio              date;
ALTER TABLE projects ADD COLUMN IF NOT EXISTS data_fim_contratada      date;
ALTER TABLE projects ADD COLUMN IF NOT EXISTS tolerancia_desvio_pontos integer DEFAULT 20;
ALTER TABLE projects ADD COLUMN IF NOT EXISTS periodo_garantia_dias    integer DEFAULT 30;

-- v1.1 — Sprint como entidade + semáforo de saúde
CREATE TABLE IF NOT EXISTS sprints (
    id              uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id      uuid        NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    numero          int         NOT NULL,
    status_saude    text        CHECK (status_saude IS NULL OR status_saude IN ('verde','amarelo','vermelho')),
    plano_correcao  text,
    created_at      timestamptz DEFAULT now(),
    updated_at      timestamptz DEFAULT now(),
    UNIQUE (project_id, numero)
);

-- Backfill — cria uma sprint para cada (project_id, sprint_number) já presente em ingestions
INSERT INTO sprints (project_id, numero)
SELECT DISTINCT project_id, sprint_number FROM ingestions
ON CONFLICT (project_id, numero) DO NOTHING;

-- Phase 9: Revisor Diário
CREATE TABLE IF NOT EXISTS revisoes_diarias (
    id                  uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id          uuid        NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    data_revisao        date        NOT NULL,
    achados             jsonb       NOT NULL DEFAULT '[]',
    relatorio_gerente   text        NOT NULL DEFAULT '',
    relatorio_tecnico   text        NOT NULL DEFAULT '',
    commits_analisados  int         NOT NULL DEFAULT 0,
    diff_chars_total    int         NOT NULL DEFAULT 0,
    created_at          timestamptz DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_revisoes_diarias_project_created
    ON revisoes_diarias (project_id, created_at DESC);

-- Se a tabela já existe, rode:
-- CREATE TABLE IF NOT EXISTS revisoes_diarias ( ... );
-- CREATE INDEX IF NOT EXISTS idx_revisoes_diarias_project_created ON revisoes_diarias (project_id, created_at DESC);

-- Se as tabelas já existem, rode também:
-- CREATE TABLE IF NOT EXISTS sprints (
--     id              uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
--     project_id      uuid        NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
--     numero          int         NOT NULL,
--     status_saude    text        CHECK (status_saude IS NULL OR status_saude IN ('verde','amarelo','vermelho')),
--     plano_correcao  text,
--     created_at      timestamptz DEFAULT now(),
--     updated_at      timestamptz DEFAULT now(),
--     UNIQUE (project_id, numero)
-- );
-- INSERT INTO sprints (project_id, numero)
-- SELECT DISTINCT project_id, sprint_number FROM ingestions
-- ON CONFLICT (project_id, numero) DO NOTHING;

-- Phase 10: Composer de Planning
CREATE TABLE IF NOT EXISTS planning_rascunhos (
    id            uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id    uuid        NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    sprint_numero int         NOT NULL,
    step_atual    int         NOT NULL DEFAULT 1,
    dados_json    jsonb       NOT NULL DEFAULT '{}',
    created_at    timestamptz DEFAULT now(),
    updated_at    timestamptz DEFAULT now(),
    UNIQUE (project_id, sprint_numero)
);

-- Se a tabela já existe, rode apenas:
-- CREATE TABLE IF NOT EXISTS planning_rascunhos (
--     id            uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
--     project_id    uuid        NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
--     sprint_numero int         NOT NULL,
--     step_atual    int         NOT NULL DEFAULT 1,
--     dados_json    jsonb       NOT NULL DEFAULT '{}',
--     created_at    timestamptz DEFAULT now(),
--     updated_at    timestamptz DEFAULT now(),
--     UNIQUE (project_id, sprint_numero)
-- );

-- Phase 11: Suíte de Verificação de Aceite
-- Migration incremental: executar no Supabase SQL Editor
-- ORFA desde set/2026: a tabela execucoes_aceite e seus indices ficaram sem
-- codigo que os leia ou escreva — a trilha de acompanhamento do cliente foi
-- removida do back-end. Mantidos no banco de proposito, sem migracao
-- destrutiva. As colunas github_token / github_repo de projects continuam em
-- uso pelas outras integracoes de GitHub (ingestao de commits e revisor).

CREATE TABLE IF NOT EXISTS execucoes_aceite (
    id                uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    funcionalidade_id uuid        NOT NULL REFERENCES funcionalidades(id) ON DELETE CASCADE,
    project_id        uuid        NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    commit_sha        text        NOT NULL,
    gates             jsonb       NOT NULL DEFAULT '[]'::jsonb,
    disparado_em      timestamptz NOT NULL DEFAULT now(),
    concluido_em      timestamptz
);

CREATE INDEX IF NOT EXISTS idx_execucoes_aceite_project
    ON execucoes_aceite (project_id, disparado_em DESC);

CREATE INDEX IF NOT EXISTS idx_execucoes_aceite_func
    ON execucoes_aceite (funcionalidade_id, disparado_em DESC);

ALTER TABLE projects
    ADD COLUMN IF NOT EXISTS github_token text,
    ADD COLUMN IF NOT EXISTS github_repo  text;

ALTER TABLE funcionalidades
    ADD COLUMN IF NOT EXISTS testes_e2e text[] NOT NULL DEFAULT '{}';

-- Se as tabelas já existem, rode os ALTERs acima individualmente no SQL Editor.

-- Phase 12: Boletim de Aceite, Encerramento e Resumo Semanal
-- Migration incremental: executar no Supabase SQL Editor
-- ORFA desde set/2026: a tabela boletins_aceite e seu indice ficaram sem
-- codigo que os leia ou escreva. O resumo semanal continua existindo e grava
-- em generated_docs; so o boletim de aceite saiu. Tabela mantida no banco de
-- proposito, sem migracao destrutiva.

CREATE TABLE IF NOT EXISTS boletins_aceite (
    id                  uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id          uuid        NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    sprint_numero       int,
    funcionalidade_ids  text[]      NOT NULL DEFAULT '{}',
    status              text        NOT NULL DEFAULT 'rascunho'
                                    CHECK (status IN ('rascunho', 'enviado', 'aprovado', 'ajuste')),
    retorno_tipo        text        CHECK (retorno_tipo IS NULL OR retorno_tipo IN ('bug', 'mudanca_escopo')),
    conteudo            text        NOT NULL DEFAULT '',
    criado_em           timestamptz NOT NULL DEFAULT now(),
    enviado_em          timestamptz,
    retorno_em          timestamptz
);

CREATE INDEX IF NOT EXISTS idx_boletins_aceite_project
    ON boletins_aceite (project_id, criado_em DESC);

-- Planning Redesign: sprint_funcionalidades
-- Vincula funcionalidades a sprints com tasks e status de conclusão.
-- Migration incremental: executar no Supabase SQL Editor

CREATE TABLE IF NOT EXISTS sprint_funcionalidades (
    id                uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    sprint_id         uuid        NOT NULL REFERENCES sprints(id) ON DELETE CASCADE,
    funcionalidade_id uuid        NOT NULL REFERENCES funcionalidades(id) ON DELETE CASCADE,
    status            text        NOT NULL DEFAULT 'em_andamento'
                                  CHECK (status IN ('em_andamento', 'concluida')),
    tasks             jsonb       NOT NULL DEFAULT '[]',
    created_at        timestamptz DEFAULT now(),
    UNIQUE (sprint_id, funcionalidade_id)
);

CREATE INDEX IF NOT EXISTS idx_sprint_funcionalidades_sprint
    ON sprint_funcionalidades (sprint_id);

CREATE INDEX IF NOT EXISTS idx_sprint_funcionalidades_func
    ON sprint_funcionalidades (funcionalidade_id);

-- ── Wave: Kanban de Tasks, Operacionais, SPI ─────────────────────────────────

CREATE TABLE IF NOT EXISTS operacionais (
    id          uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id  uuid        NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    nome        text        NOT NULL,
    email       text,
    papel       text,
    ativo       boolean     NOT NULL DEFAULT true,
    created_at  timestamptz DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_operacionais_project_nome ON operacionais(project_id, nome);
ALTER TABLE operacionais ADD COLUMN IF NOT EXISTS github_login text;

CREATE TABLE IF NOT EXISTS tasks (
    id                  uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id          uuid        NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    funcionalidade_id   uuid        REFERENCES funcionalidades(id) ON DELETE SET NULL,
    sprint_id           uuid        REFERENCES sprints(id) ON DELETE CASCADE,
    operacional_id      uuid        REFERENCES operacionais(id) ON DELETE SET NULL,
    titulo              text        NOT NULL,
    descricao           text,
    pontos              int         NOT NULL CHECK (pontos > 0),
    coluna_kanban       text        NOT NULL DEFAULT 'planejado'
                            CHECK (coluna_kanban IN ('planejado','em_andamento','pendente_aprovacao','concluida')),
    requer_aprovacao    boolean     NOT NULL DEFAULT false,
    bloqueado           boolean     NOT NULL DEFAULT false,
    motivo_bloqueio     text,
    checklist           jsonb       NOT NULL DEFAULT '[]',
    ordem               int         NOT NULL DEFAULT 0,
    created_at          timestamptz DEFAULT now(),
    updated_at          timestamptz DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_tasks_project_kanban ON tasks(project_id, coluna_kanban);
CREATE INDEX IF NOT EXISTS idx_tasks_sprint ON tasks(sprint_id);
CREATE INDEX IF NOT EXISTS idx_tasks_operacional ON tasks(operacional_id);

CREATE TABLE IF NOT EXISTS task_transicoes (
    id                              uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    task_id                         uuid        NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    campo                           text        NOT NULL,
    de                              text,
    para                            text,
    autor                           text,
    timestamp                       timestamptz DEFAULT now(),
    motivo                          text,
    duracao_fase_anterior_segundos  int
);
CREATE INDEX IF NOT EXISTS idx_task_transicoes_task ON task_transicoes(task_id, timestamp);

CREATE TABLE IF NOT EXISTS task_sugestoes (
    id                  uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    task_id             uuid        NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    acao                text        NOT NULL,
    motivo              text,
    origem_ingestion_id uuid        REFERENCES ingestions(id) ON DELETE SET NULL,
    aceita              boolean,
    criado_em           timestamptz DEFAULT now()
);

-- Baseline e faturamento por sprint
ALTER TABLE sprints ADD COLUMN IF NOT EXISTS pontos_previstos       int;
ALTER TABLE sprints ADD COLUMN IF NOT EXISTS faturamento_previsto   numeric(10,2);
ALTER TABLE sprints ADD COLUMN IF NOT EXISTS baseline_locked_at     timestamptz;
ALTER TABLE sprints ADD COLUMN IF NOT EXISTS pontos_orcamento int CHECK (pontos_orcamento IS NULL OR pontos_orcamento >= 0);
ALTER TABLE sprints ADD COLUMN IF NOT EXISTS data_inicio            date;
ALTER TABLE sprints ADD COLUMN IF NOT EXISTS data_fim               date;

-- WIP config e valor por ponto no projeto
ALTER TABLE projects ADD COLUMN IF NOT EXISTS wip_config       jsonb DEFAULT '{"por_pessoa": null, "por_coluna_em_andamento": null}';
ALTER TABLE projects ADD COLUMN IF NOT EXISTS valor_por_ponto  numeric(10,2);
ALTER TABLE projects ADD COLUMN IF NOT EXISTS valor_projeto numeric(10,2);

-- View de SPI por sprint
-- DROP + CREATE em vez de CREATE OR REPLACE: Postgres recusa reordenar/renomear
-- colunas de uma view existente via REPLACE (erro 42P16); um DROP explícito é
-- seguro aqui porque é só uma view calculada, sem dado próprio armazenado.
DROP VIEW IF EXISTS sprint_spi;
CREATE VIEW sprint_spi AS
SELECT
    s.id,
    s.project_id,
    s.numero,
    s.pontos_previstos,
    s.baseline_locked_at,
    COALESCE(SUM(t.pontos) FILTER (WHERE t.coluna_kanban = 'concluida'), 0) AS pontos_realizados,
    CASE
        WHEN s.pontos_previstos IS NOT NULL AND s.pontos_previstos > 0
        THEN ROUND(
            COALESCE(SUM(t.pontos) FILTER (WHERE t.coluna_kanban = 'concluida'), 0)::numeric
            / s.pontos_previstos, 3
        )
        ELSE NULL
    END AS spi
FROM sprints s
LEFT JOIN tasks t ON t.sprint_id = s.id
GROUP BY s.id;

-- Phase 14: Confirmação de Transição + Reabertura + Bloqueio Manual
CREATE TABLE IF NOT EXISTS task_reaberturas (
    id              uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    task_id         uuid        NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    transicao_id    uuid        REFERENCES task_transicoes(id) ON DELETE SET NULL,
    operacional_id  uuid        REFERENCES operacionais(id) ON DELETE SET NULL,
    motivo          text,
    timestamp       timestamptz DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_task_reaberturas_task ON task_reaberturas(task_id);

ALTER TABLE tasks ADD COLUMN IF NOT EXISTS contador_reaberturas int NOT NULL DEFAULT 0;

-- Bloqueio manual (dado de Autonomia) — antecipado aqui para não editar este arquivo de
-- novo na Task 3; as colunas já existem a partir desta migration.
ALTER TABLE tasks ADD COLUMN IF NOT EXISTS bloqueado_manual boolean NOT NULL DEFAULT false;
ALTER TABLE tasks ADD COLUMN IF NOT EXISTS bloqueado_em timestamptz;
ALTER TABLE tasks ADD COLUMN IF NOT EXISTS bloqueado_por text;
ALTER TABLE tasks ADD COLUMN IF NOT EXISTS bloqueado_resolvido_por text
    CHECK (bloqueado_resolvido_por IS NULL OR bloqueado_resolvido_por IN ('operacional', 'gerente'));
ALTER TABLE tasks ADD COLUMN IF NOT EXISTS bloqueado_resolvido_em timestamptz;

-- Phase 15: Travamento Automático por Tempo (Parte 4 do SDD — ALERT-01/02/03)
ALTER TABLE tasks ADD COLUMN IF NOT EXISTS entrou_em_andamento_em timestamptz;
ALTER TABLE tasks ADD COLUMN IF NOT EXISTS travado_automatico boolean NOT NULL DEFAULT false;
ALTER TABLE tasks ADD COLUMN IF NOT EXISTS travado_override boolean NOT NULL DEFAULT false;
ALTER TABLE tasks ADD COLUMN IF NOT EXISTS travado_override_por text;
ALTER TABLE tasks ADD COLUMN IF NOT EXISTS travado_override_em timestamptz;

-- Phase 16: RBAC — Login Leve e Papéis de Acesso (RBAC-01..05)
CREATE TABLE IF NOT EXISTS pessoa (
    id           uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    email        text        NOT NULL UNIQUE,
    nome         text        NOT NULL,
    senha_hash   text        NOT NULL,
    cargo        text        NOT NULL CHECK (cargo IN ('lider','gerente','operacional')),
    created_at   timestamptz DEFAULT now()
);

CREATE TABLE IF NOT EXISTS audit_log (
    id            uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    pessoa_id     uuid        REFERENCES pessoa(id),
    pessoa_email  text        NOT NULL,
    rota          text        NOT NULL,
    acao          text        NOT NULL,
    created_at    timestamptz DEFAULT now()
);

-- Phase 17: Avaliação do Gerente (AVAL-01..05)
CREATE TABLE IF NOT EXISTS avaliacoes_gerente (
    id                uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    operacional_id    uuid        NOT NULL REFERENCES operacionais(id) ON DELETE CASCADE,
    gerente_id        uuid        NOT NULL REFERENCES pessoa(id),
    sprint_id         uuid        NOT NULL REFERENCES sprints(id) ON DELETE CASCADE,
    resposta_1        int         NOT NULL CHECK (resposta_1 BETWEEN 0 AND 5),
    resposta_2        int         NOT NULL CHECK (resposta_2 BETWEEN 0 AND 5),
    resposta_3        int         NOT NULL CHECK (resposta_3 BETWEEN 0 AND 5),
    resposta_4        int         NOT NULL CHECK (resposta_4 BETWEEN 0 AND 5),
    resposta_5        int         NOT NULL CHECK (resposta_5 BETWEEN 0 AND 5),
    resposta_6        int         NOT NULL CHECK (resposta_6 BETWEEN 0 AND 5),
    resposta_7        int         NOT NULL CHECK (resposta_7 BETWEEN 0 AND 5),
    reaproveitada_de  uuid        REFERENCES avaliacoes_gerente(id),
    criado_em         timestamptz NOT NULL DEFAULT now(),
    editavel_ate      timestamptz NOT NULL,
    UNIQUE (operacional_id, sprint_id)
);
CREATE INDEX IF NOT EXISTS idx_avaliacoes_gerente_sprint ON avaliacoes_gerente(sprint_id);

ALTER TABLE sprints ADD COLUMN IF NOT EXISTS avaliacao_completa_em timestamptz;

-- Migration: tasks.sprint_id passa de ON DELETE SET NULL para ON DELETE CASCADE.
-- Sem isso, apagar uma sprint deixava tasks órfãs (sprint_id NULL) que continuavam
-- aparecendo em /metricas/{id}/cycle-time e /performance-operacional (consultam
-- tasks por project_id, sem passar por sprints), gerando dashboard inconsistente.
-- O nome da constraint abaixo é o default gerado pelo Postgres para a FK declarada
-- inline em CREATE TABLE tasks (schema anterior); confirme com \d tasks se divergir.
ALTER TABLE tasks DROP CONSTRAINT IF EXISTS tasks_sprint_id_fkey;
ALTER TABLE tasks ADD CONSTRAINT tasks_sprint_id_fkey
    FOREIGN KEY (sprint_id) REFERENCES sprints(id) ON DELETE CASCADE;

-- ═══════════════════════════════════════════════════════════════
-- Phase 18: Motor de Score — Dado Bruto por Sprint + SPI do
-- Operacional + Baseline de Evolução (SCORE-01..05)
-- ═══════════════════════════════════════════════════════════════

-- Snapshot do operacional no momento de cada transição — permite saber
-- "quem estava com a task" em qualquer ponto do histórico, mesmo após
-- reatribuição posterior (necessário pro cálculo de entrega_pontos_concluidos).
ALTER TABLE task_transicoes ADD COLUMN IF NOT EXISTS operacional_id uuid REFERENCES operacionais(id) ON DELETE SET NULL;

CREATE TABLE IF NOT EXISTS pontuacao_operacional_sprint (
    id                                      uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    operacional_id                          uuid        NOT NULL REFERENCES operacionais(id) ON DELETE CASCADE,
    sprint_id                               uuid        NOT NULL REFERENCES sprints(id) ON DELETE CASCADE,
    projeto_id                              uuid        NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    sprint_fim                              timestamptz NOT NULL,
    gerente_media                           numeric(4,2),
    gerente_pergunta6                       int,
    entrega_pontos_concluidos               int         NOT NULL DEFAULT 0,
    entrega_pontos_alocados                 int         NOT NULL DEFAULT 0,
    qualidade_reaberturas                   int         NOT NULL DEFAULT 0,
    qualidade_tasks_concluidas              int         NOT NULL DEFAULT 0,
    autonomia_bloqueios_resolvidos_proprio  int         NOT NULL DEFAULT 0,
    autonomia_bloqueios_totais              int         NOT NULL DEFAULT 0,
    arquetipo                               text,
    finalizado_em                           timestamptz NOT NULL DEFAULT now(),
    UNIQUE (operacional_id, sprint_id)
);
CREATE INDEX IF NOT EXISTS idx_pontuacao_operacional_sprint_sprint ON pontuacao_operacional_sprint(sprint_id);
CREATE INDEX IF NOT EXISTS idx_pontuacao_operacional_sprint_operacional ON pontuacao_operacional_sprint(operacional_id);

CREATE TABLE IF NOT EXISTS baseline_evolucao (
    id              uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    operacional_id  uuid        NOT NULL REFERENCES operacionais(id) ON DELETE CASCADE,
    ciclo           text        NOT NULL,
    data_snapshot   timestamptz NOT NULL DEFAULT now(),
    nota_inicial    numeric(5,2),
    observacoes     text
);

-- Ledger desacoplado para eventos de qualidade/autonomia ocorridos numa task
-- cujo sprint de origem já fechou (pontuacao_operacional_sprint travada).
-- Existe pra não precisar reatribuir task.sprint_id (usado por outras telas)
-- nem tratar bloqueio como histórico repetível (hoje é campo único na task).
CREATE TABLE IF NOT EXISTS eventos_pontuacao_tardios (
    id              uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    operacional_id  uuid        NOT NULL REFERENCES operacionais(id) ON DELETE CASCADE,
    sprint_id_alvo  uuid        NOT NULL REFERENCES sprints(id) ON DELETE CASCADE,
    dimensao        text        NOT NULL CHECK (dimensao IN (
                        'qualidade_reaberturas',
                        'autonomia_bloqueios_totais',
                        'autonomia_bloqueios_resolvidos_proprio'
                    )),
    task_id         uuid        REFERENCES tasks(id) ON DELETE SET NULL,
    criado_em       timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_eventos_pontuacao_tardios_sprint_alvo ON eventos_pontuacao_tardios(sprint_id_alvo);

-- ═══════════════════════════════════════════════════════════════
-- Phase 19: Peso por Arquétipo + Área de Performance e Ranking
-- (PERF-01..06)
-- ═══════════════════════════════════════════════════════════════

ALTER TABLE projects ADD COLUMN IF NOT EXISTS arquetipo text NOT NULL DEFAULT 'padrao'
    CHECK (arquetipo IN ('padrao', 'consultoria_discovery'));

CREATE TABLE IF NOT EXISTS pesos_arquetipo (
    arquetipo               text        PRIMARY KEY CHECK (arquetipo IN ('padrao', 'consultoria_discovery')),
    peso_gerente            numeric(3,2) NOT NULL DEFAULT 0.35,
    peso_entrega            numeric(3,2) NOT NULL DEFAULT 0.20,
    peso_qualidade          numeric(3,2) NOT NULL DEFAULT 0.20,
    peso_autonomia          numeric(3,2) NOT NULL DEFAULT 0.15,
    peso_evolucao           numeric(3,2) NOT NULL DEFAULT 0.10,
    peso_commit_qualidade   numeric(3,2) NOT NULL DEFAULT 0.50
);
INSERT INTO pesos_arquetipo (arquetipo) VALUES ('padrao'), ('consultoria_discovery')
    ON CONFLICT (arquetipo) DO NOTHING;

CREATE TABLE IF NOT EXISTS commit_qualidade (
    id              uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    commit_hash     text        NOT NULL,
    task_id         uuid        REFERENCES tasks(id) ON DELETE SET NULL,
    operacional_id  uuid        REFERENCES operacionais(id) ON DELETE SET NULL,
    projeto_id      uuid        NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    nota            int         NOT NULL CHECK (nota BETWEEN 0 AND 10),
    evidencia       text,
    criado_em       timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_commit_qualidade_operacional ON commit_qualidade(operacional_id);
CREATE INDEX IF NOT EXISTS idx_commit_qualidade_projeto ON commit_qualidade(projeto_id);

ALTER TABLE pontuacao_operacional_sprint ADD COLUMN IF NOT EXISTS qualidade_commit_media numeric(4,2);

-- ═══════════════════════════════════════════════════════════════
-- Revisão da metodologia de performance (2026-09-07)
--   1. Travamento automático deixa de ser só alerta e passa a
--      penalizar a dimensão Entrega.
--   2. Pergunta 6 sai da média do gerente e vira exclusiva de
--      Evolução (mudança de código, sem mudança de schema).
-- ═══════════════════════════════════════════════════════════════

-- Cada travamento automático vira um evento com timestamp — mesmo padrão de
-- task_reaberturas — pra que o cutoff do fechamento evite dupla contagem.
-- `dispensado` é marcado quando o gerente dá override no alerta: travamento
-- dispensado não penaliza ninguém.
CREATE TABLE IF NOT EXISTS task_travamentos (
    id              uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    task_id         uuid        NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    operacional_id  uuid        REFERENCES operacionais(id) ON DELETE SET NULL,
    pontos          int         NOT NULL DEFAULT 0,
    dispensado      boolean     NOT NULL DEFAULT false,
    timestamp       timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_task_travamentos_task ON task_travamentos(task_id);
CREATE INDEX IF NOT EXISTS idx_task_travamentos_operacional ON task_travamentos(operacional_id);

-- Pontos de entrega descontados por travamento automático no período.
ALTER TABLE pontuacao_operacional_sprint
    ADD COLUMN IF NOT EXISTS entrega_pontos_penalizados int NOT NULL DEFAULT 0;

-- 2026-11-29: o desconto por atraso deixou de ser o valor cheio da task (25% a 50%
-- dos pontos, subindo com o tempo travada), então passa a ter casas decimais.
-- APLICAR ANTES DO DEPLOY do backend.
ALTER TABLE pontuacao_operacional_sprint
    ALTER COLUMN entrega_pontos_penalizados TYPE numeric(7,2);
ALTER TABLE pontuacao_eventos
    ALTER COLUMN pontos TYPE numeric(7,2);

-- ═══════════════════════════════════════════════════════════════
-- Revisão 2 da metodologia de performance (2026-09-07)
--   1. Task extra sob demanda: o operacional pede mais trabalho, o
--      gerente concede, e os pontos entram como bônus fora do
--      orçamento da sprint.
--   2. Autonomia passa a combinar bloqueio (agora marcado pelo
--      operacional) com a pergunta 3 do gerente.
--   3. Consultoria/discovery ganha pesos próprios, com o gerente
--      valendo 50%.
-- ═══════════════════════════════════════════════════════════════

-- Pedido de task extra. O operacional só consegue abrir quando não tem mais
-- nada em aberto; o gerente recebe por e-mail e decide se concede.
CREATE TABLE IF NOT EXISTS solicitacoes_task (
    id              uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id      uuid        NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    sprint_id       uuid        REFERENCES sprints(id) ON DELETE SET NULL,
    operacional_id  uuid        NOT NULL REFERENCES operacionais(id) ON DELETE CASCADE,
    status          text        NOT NULL DEFAULT 'pendente'
                                CHECK (status IN ('pendente', 'atendida', 'recusada')),
    criado_em       timestamptz NOT NULL DEFAULT now(),
    respondido_em   timestamptz
);
CREATE INDEX IF NOT EXISTS idx_solicitacoes_task_projeto ON solicitacoes_task(project_id, status);

-- Task extra: concedida depois que a pessoa fechou tudo que tinha. Não consome
-- o orçamento de pontos da sprint e vira bônus no score, não Entrega.
ALTER TABLE tasks ADD COLUMN IF NOT EXISTS extra boolean NOT NULL DEFAULT false;

ALTER TABLE pontuacao_operacional_sprint
    ADD COLUMN IF NOT EXISTS gerente_pergunta3 int,
    ADD COLUMN IF NOT EXISTS bonus_pontos_extra int NOT NULL DEFAULT 0;

-- Peso da pergunta 3 dentro de Autonomia. O resto vem dos bloqueios marcados.
ALTER TABLE pesos_arquetipo
    ADD COLUMN IF NOT EXISTS peso_pergunta3_autonomia numeric(3,2) NOT NULL DEFAULT 0.50;

-- Consultoria/discovery deixa de ter os mesmos pesos de projeto com código:
-- sem sinal de commit, a leitura do gerente passa a valer 50%.
UPDATE pesos_arquetipo SET
    peso_gerente   = 0.50,
    peso_entrega   = 0.20,
    peso_qualidade = 0.10,
    peso_autonomia = 0.12,
    peso_evolucao  = 0.08
WHERE arquetipo = 'consultoria_discovery';

UPDATE pesos_arquetipo SET
    peso_gerente   = 0.35,
    peso_entrega   = 0.20,
    peso_qualidade = 0.20,
    peso_autonomia = 0.15,
    peso_evolucao  = 0.10
WHERE arquetipo = 'padrao';

-- ═══════════════════════════════════════════════════════════════
-- Cargo Owner + painel de pessoas (2026-09-07)
-- ═══════════════════════════════════════════════════════════════

-- 'owner' fica acima de 'lider': mesmo acesso, mais a gestão dos cargos das
-- pessoas. É o único cargo que pode promover ou rebaixar alguém.
ALTER TABLE pessoa DROP CONSTRAINT IF EXISTS pessoa_cargo_check;
ALTER TABLE pessoa ADD CONSTRAINT pessoa_cargo_check
    CHECK (cargo IN ('owner','lider','gerente','operacional'));

-- ═══════════════════════════════════════════════════════════════
-- GitHub no cadastro do operacional (2026-09-07)
-- ═══════════════════════════════════════════════════════════════

-- Usuário do GitHub coletado no momento do cadastro/login, antes mesmo de a
-- pessoa ser vinculada a um projeto como operacional. Quando um gerente
-- adiciona essa pessoa a um projeto depois, o cadastro do operacional é
-- pré-preenchido a partir daqui se o gerente não informar o campo à mão.
ALTER TABLE pessoa ADD COLUMN IF NOT EXISTS github_login text;

-- ═══════════════════════════════════════════════════════════════
-- Email do GitHub separado do email de login (2026-09-07)
-- ═══════════════════════════════════════════════════════════════

-- A pessoa pode logar com qualquer email, mas o que casa commit é o email que
-- o Git usa localmente (git config user.email), que costuma ser o email da
-- conta do GitHub — nem sempre igual ao email de login do CITi.
ALTER TABLE operacionais ADD COLUMN IF NOT EXISTS github_email text;
ALTER TABLE pessoa ADD COLUMN IF NOT EXISTS github_email text;

-- ═══════════════════════════════════════════════════════════════
-- Sprint planejada vs. sprint iniciada (2026-09-08)
-- ═══════════════════════════════════════════════════════════════

-- Sprint criada na aba Planejamento (pra reservar orçamento de pontos com
-- antecedência) não deve aparecer na aba Sprints, com Planning/Daily/Review/
-- Avaliação Semanal, até a semana realmente começar. Mesma linha o tempo
-- todo — tasks e pontuação continuam usando o mesmo sprint_id sem migração
-- nenhuma — só um campo que esconde da aba de execução até ser iniciada.
-- Default true: sprints já existentes (todas criadas pela aba Sprints até
-- aqui) continuam aparecendo normalmente.
ALTER TABLE sprints ADD COLUMN IF NOT EXISTS iniciada boolean NOT NULL DEFAULT true;

-- ═══════════════════════════════════════════════════════════════
-- Sugestão de task no pedido de task extra (2026-09-09)
-- ═══════════════════════════════════════════════════════════════

-- Texto livre opcional que o operacional escreve ao pedir mais trabalho,
-- descrevendo o que ele acha que seria útil fazer. Vai junto no email pro
-- gerente — é só um contexto a mais, não substitui o gerente decidir.
ALTER TABLE solicitacoes_task ADD COLUMN IF NOT EXISTS sugestao text;

-- ═══════════════════════════════════════════════════════════════
-- Migrations incrementais do fluxo multi-subárea e configurações
-- Executar manualmente no Supabase SQL Editor. A aplicação não as executa.
-- ═══════════════════════════════════════════════════════════════

-- O DEFAULT preserva todos os projetos existentes como projetos de Dados.
-- Migration v3: subárea do projeto (dados | dev)
-- ALTER TABLE projects ADD COLUMN IF NOT EXISTS subarea text NOT NULL DEFAULT 'dados';
-- ALTER TABLE projects ADD CONSTRAINT projects_subarea_check
--   CHECK (subarea IN ('dados','dev'));

-- Migration v4: configuração global e criptografada da chave Gemini
-- Não há policy para acesso pelo browser; somente o backend usa a service role.
-- CREATE TABLE IF NOT EXISTS app_settings (
--     key             text        PRIMARY KEY,
--     encrypted_value text        NOT NULL,
--     display_hint    text,
--     updated_at      timestamptz NOT NULL DEFAULT now()
-- );
-- ALTER TABLE app_settings ENABLE ROW LEVEL SECURITY;

-- ═══════════════════════════════════════════════════════════════
-- Modos de Trabalho e de Avaliação — Entrega 1: Base (spec
-- docs/superpowers/specs/2026-09-20-modos-trabalho-avaliacao-design.md)
-- Só schema desta entrega: config de modo por projeto, histórico de
-- mudança de modo, congelamento de modo por sprint, e o extrato de
-- pontos (ledger). Nenhuma coluna de fila/pull/elegibilidade (Entrega 2).
-- ═══════════════════════════════════════════════════════════════

ALTER TABLE projects ADD COLUMN IF NOT EXISTS modo_trabalho text NOT NULL DEFAULT 'ATRIBUICAO'
    CHECK (modo_trabalho IN ('ATRIBUICAO','PULL'));
ALTER TABLE projects ADD COLUMN IF NOT EXISTS modo_avaliacao text NOT NULL DEFAULT 'PONTOS_ATRIBUIDOS'
    CHECK (modo_avaliacao IN ('PONTOS_ATRIBUIDOS','PONTOS_RELATIVO'));
ALTER TABLE projects ADD COLUMN IF NOT EXISTS pull_exigir_hidratacao boolean NOT NULL DEFAULT true;
ALTER TABLE projects ADD COLUMN IF NOT EXISTS pull_piso_pontos numeric(6,2) NOT NULL DEFAULT 1;
ALTER TABLE projects ADD COLUMN IF NOT EXISTS pull_teto numeric(4,2) NOT NULL DEFAULT 1.5;

CREATE TABLE IF NOT EXISTS configuracao_historico (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id      uuid NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    campo           text NOT NULL CHECK (campo IN ('modo_trabalho','modo_avaliacao')),
    valor_anterior  text,
    valor_novo      text NOT NULL,
    usuario_email   text NOT NULL,
    criado_em       timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_configuracao_historico_project ON configuracao_historico(project_id, criado_em DESC);

ALTER TABLE sprints ADD COLUMN IF NOT EXISTS modo_trabalho text;
ALTER TABLE sprints ADD COLUMN IF NOT EXISTS modo_avaliacao text;
ALTER TABLE sprints ADD COLUMN IF NOT EXISTS hibrida boolean NOT NULL DEFAULT false;

CREATE TABLE IF NOT EXISTS pontuacao_eventos (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    operacional_id  uuid NOT NULL REFERENCES operacionais(id) ON DELETE CASCADE,
    sprint_id       uuid NOT NULL REFERENCES sprints(id) ON DELETE CASCADE,
    projeto_id      uuid NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    task_id         uuid REFERENCES tasks(id) ON DELETE SET NULL,
    tipo            text NOT NULL CHECK (tipo IN
        ('entrega_concluida','travamento_penalidade','devolucao_penalidade','bonus_extra','reabertura')),
    pontos          int NOT NULL DEFAULT 0,
    descricao       text,
    criado_em       timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_pontuacao_eventos_operacional ON pontuacao_eventos(operacional_id, sprint_id);
CREATE INDEX IF NOT EXISTS idx_pontuacao_eventos_sprint ON pontuacao_eventos(sprint_id);

-- Congela o modo de avaliação vigente em cada linha travada (mesma lógica de
-- congelamento de services/pontuacao.py::calcular_e_travar_pontuacao), pra
-- comparar ATRIBUICAO x PULL mesmo que o projeto troque de modo depois.
ALTER TABLE pontuacao_operacional_sprint ADD COLUMN IF NOT EXISTS entrega_modo text;

-- ═══════════════════════════════════════════════════════════════
-- Modos de Trabalho e de Avaliação — Entrega 2: Elegibilidade
-- temporal e métricas comparativas (spec
-- docs/superpowers/specs/2026-09-21-modos-trabalho-avaliacao-entrega2-design.md)
-- Colunas simples (sem tabela de histórico) — 1 vínculo mais recente por
-- pessoa, sem suporte a múltiplos ciclos de entrada/saída no mesmo projeto.
-- ═══════════════════════════════════════════════════════════════

ALTER TABLE operacionais ADD COLUMN IF NOT EXISTS data_entrada timestamptz;
ALTER TABLE operacionais ADD COLUMN IF NOT EXISTS data_saida timestamptz;

-- Backfill: quem já existia recebe a mesma data de criação como entrada.
UPDATE operacionais SET data_entrada = created_at WHERE data_entrada IS NULL;

ALTER TABLE operacionais ALTER COLUMN data_entrada SET NOT NULL;
ALTER TABLE operacionais ALTER COLUMN data_entrada SET DEFAULT now();

-- ═══════════════════════════════════════════════════════════════
-- Modos de Trabalho e de Avaliação — Entrega 3, Onda A: fórmula
-- PONTOS_RELATIVO (spec
-- docs/superpowers/specs/2026-09-21-modos-trabalho-avaliacao-entrega3-design.md §2)
-- ═══════════════════════════════════════════════════════════════

ALTER TABLE pontuacao_operacional_sprint ADD COLUMN IF NOT EXISTS entrega_pontos_pessoa numeric(10,2);
ALTER TABLE pontuacao_operacional_sprint ADD COLUMN IF NOT EXISTS entrega_denominador numeric(10,2);
ALTER TABLE pontuacao_operacional_sprint ADD COLUMN IF NOT EXISTS entrega_nota_relativa numeric(6,2);

-- ═══════════════════════════════════════════════════════════════
-- Modos de Trabalho e de Avaliação — Entrega 3, Ondas B/C: fila
-- real (hidratação, pull, devolução) e migração estruturada de modo
-- (spec docs/superpowers/specs/2026-09-21-modos-trabalho-avaliacao-entrega3-design.md §3/§4)
-- ═══════════════════════════════════════════════════════════════

ALTER TABLE tasks ADD COLUMN IF NOT EXISTS entrou_na_fila_em timestamptz;
ALTER TABLE tasks ADD COLUMN IF NOT EXISTS pull_em timestamptz;
ALTER TABLE tasks ADD COLUMN IF NOT EXISTS atribuida_manualmente boolean NOT NULL DEFAULT false;
ALTER TABLE tasks ADD COLUMN IF NOT EXISTS motivo_atribuicao_manual text;
ALTER TABLE tasks ADD COLUMN IF NOT EXISTS rascunho boolean NOT NULL DEFAULT false;
ALTER TABLE tasks ADD COLUMN IF NOT EXISTS motivo_rascunho text;
ALTER TABLE tasks ADD COLUMN IF NOT EXISTS ordem_fila int;
ALTER TABLE tasks ADD COLUMN IF NOT EXISTS requer_aprovacao boolean NOT NULL DEFAULT false;

-- Entrega "Pendente de aprovação": coluna_kanban ganha um 4º valor válido.
-- DROP + ADD porque é um CHECK sem nome próprio — Postgres nomeou
-- automaticamente como <tabela>_<coluna>_check na criação da tabela.
ALTER TABLE tasks DROP CONSTRAINT IF EXISTS tasks_coluna_kanban_check;
ALTER TABLE tasks ADD CONSTRAINT tasks_coluna_kanban_check
    CHECK (coluna_kanban IN ('planejado','em_andamento','pendente_aprovacao','concluida'));

CREATE TABLE IF NOT EXISTS migracoes_modo (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id      uuid NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    de_modo         text NOT NULL,
    para_modo       text NOT NULL,
    contagem        jsonb NOT NULL,
    aplicado_por    uuid REFERENCES pessoa(id),
    created_at      timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_migracoes_modo_project ON migracoes_modo(project_id, created_at DESC);

-- Entrega "Peso do gerente 50% + remoção da Evolução" (2026-09-23): sobe
-- peso_gerente pra 0.50 nos dois arquétipos, zera peso_evolucao (a dimensão
-- deixa de existir no motor de cálculo — services/performance.py), e
-- redistribui o que sobrou de Entrega/Qualidade/Autonomia mantendo a
-- proporção relativa que já existia entre elas. Ver
-- docs/superpowers/specs/2026-09-23-avaliacao-peso-gerente-evolucao-ranking-design.md §2.1.
UPDATE pesos_arquetipo SET
    peso_gerente = 0.50,
    peso_entrega = 0.18,
    peso_qualidade = 0.18,
    peso_autonomia = 0.14,
    peso_evolucao = 0.00
WHERE arquetipo = 'padrao';

UPDATE pesos_arquetipo SET
    peso_gerente = 0.50,
    peso_entrega = 0.24,
    peso_qualidade = 0.12,
    peso_autonomia = 0.14,
    peso_evolucao = 0.00
WHERE arquetipo = 'consultoria_discovery';

-- A pergunta 6 do questionário semanal ("Evoluiu em relação a onde estava no
-- começo do ciclo?") sai do formulário — resposta_6 deixa de ser exigida.
-- Coluna não é removida (dado histórico continua legível, mesma convenção
-- não-destrutiva de toda migração deste projeto). O CHECK existente já
-- permite NULL, não precisa recriar a constraint.
ALTER TABLE avaliacoes_gerente ALTER COLUMN resposta_6 DROP NOT NULL;

-- Entrega "Dependência do cliente" (2026-09-23): bloqueio manual ganha tipo.
-- 'cliente' = task parada esperando o cliente — no fechamento da sprint ela
-- sai dos pontos alocados (não zera a Entrega de ninguém), não conta em
-- Autonomia e pausa o relógio de travamento. NULL/'interno' = comportamento
-- de sempre. Só o gerente marca (operacional já não mexe em bloqueio).
ALTER TABLE tasks ADD COLUMN IF NOT EXISTS bloqueio_tipo text
    CHECK (bloqueio_tipo IN ('interno','cliente'));

-- Correção retroativa (2026-09-23): sprint PULL já fechada sem nenhuma task
-- regular (só extra, ou vazia) gravou Entrega 0 pra todo mundo. Passa a ser
-- "sem dado" — o ranking recalcula ao vivo no próximo GET /performance.
-- Idempotente: rodar de novo não muda nada.
UPDATE pontuacao_operacional_sprint p
SET entrega_nota_relativa = NULL,
    entrega_denominador = NULL
WHERE p.entrega_modo = 'PONTOS_RELATIVO'
  AND NOT EXISTS (
      SELECT 1 FROM tasks t
      WHERE t.sprint_id = p.sprint_id
        AND COALESCE(t.extra, false) = false
  );

-- Correção retroativa de task que esperava o cliente numa sprint JÁ FECHADA
-- (rodar à mão, uma task por vez). 1) Achar candidatas:
--
-- SELECT pr.name AS projeto, s.numero AS sprint, o.nome AS operacional,
--        t.id AS task_id, t.titulo, t.pontos, t.coluna_kanban, t.motivo_bloqueio,
--        p.entrega_modo, p.entrega_pontos_concluidos, p.entrega_pontos_alocados,
--        p.entrega_nota_relativa
-- FROM pontuacao_operacional_sprint p
-- JOIN tasks t        ON t.sprint_id = p.sprint_id AND t.operacional_id = p.operacional_id
-- JOIN sprints s      ON s.id = p.sprint_id
-- JOIN projects pr    ON pr.id = p.projeto_id
-- JOIN operacionais o ON o.id = p.operacional_id
-- WHERE t.coluna_kanban <> 'concluida'
--   AND COALESCE(t.extra, false) = false
-- ORDER BY pr.name, s.numero, o.nome;
--
-- 2) Aplicar pra uma task (troque <TASK_ID>). Idempotente: só desconta se a
--    task ainda não estiver marcada como cliente.
--
-- WITH alvo AS (
--     SELECT id, sprint_id, operacional_id, pontos FROM tasks
--     WHERE id = '<TASK_ID>' AND bloqueio_tipo IS DISTINCT FROM 'cliente'
-- )
-- UPDATE pontuacao_operacional_sprint p
-- SET entrega_pontos_alocados = GREATEST(p.entrega_pontos_alocados - alvo.pontos, 0),
--     entrega_nota_relativa = CASE
--         WHEN p.entrega_modo = 'PONTOS_RELATIVO' AND p.entrega_pontos_concluidos = 0 THEN NULL
--         ELSE p.entrega_nota_relativa END,
--     entrega_denominador = CASE
--         WHEN p.entrega_modo = 'PONTOS_RELATIVO' AND p.entrega_pontos_concluidos = 0 THEN NULL
--         ELSE p.entrega_denominador END
-- FROM alvo
-- WHERE p.sprint_id = alvo.sprint_id AND p.operacional_id = alvo.operacional_id;
--
-- UPDATE tasks SET bloqueio_tipo = 'cliente' WHERE id = '<TASK_ID>';

-- Histórico e correção de avaliações do gerente (2026-09-25). Toda edição
-- feita pela tela /avaliacoes grava antes/depois e motivo — a tela é aberta
-- a qualquer gerente/líder, então o log é o que dá rastreabilidade.
CREATE TABLE IF NOT EXISTS avaliacoes_gerente_edicoes (
    id            uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    avaliacao_id  uuid        NOT NULL REFERENCES avaliacoes_gerente(id) ON DELETE CASCADE,
    editor_id     uuid        NOT NULL REFERENCES pessoa(id),
    antes         jsonb       NOT NULL,
    depois        jsonb       NOT NULL,
    motivo        text        NOT NULL CHECK (length(trim(motivo)) > 0),
    criado_em     timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_aval_edicoes_avaliacao ON avaliacoes_gerente_edicoes(avaliacao_id);

-- Correção retroativa (2026-09-25): o snapshot de gerente era congelado no
-- fechamento e avaliação criada/editada depois disso nunca chegava ao
-- ranking. Ressincroniza todo snapshot com a avaliação atual. Idempotente.
UPDATE pontuacao_operacional_sprint p
SET gerente_media = ROUND((a.resposta_1 + a.resposta_2 + a.resposta_3 + a.resposta_4 + a.resposta_5 + a.resposta_7)::numeric / 6, 2),
    gerente_pergunta3 = a.resposta_3,
    gerente_pergunta6 = a.resposta_6
FROM avaliacoes_gerente a
WHERE a.sprint_id = p.sprint_id
  AND a.operacional_id = p.operacional_id;

-- Migration v5: integração aditiva com repositórios GitHub (Dados e Dev)
-- Validar em staging e aplicar com backup/ponto de restauração antes do rollout.
-- CREATE TABLE IF NOT EXISTS project_repositories (
--     id                       uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
--     project_id               uuid        NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
--     github_repository_id     bigint      NOT NULL UNIQUE,
--     installation_id          bigint      NOT NULL,
--     full_name                text        NOT NULL,
--     html_url                 text        NOT NULL,
--     default_branch           text,
--     active                   boolean     NOT NULL DEFAULT true,
--     inactive_reason          text,
--     connected_at             timestamptz NOT NULL DEFAULT now(),
--     updated_at               timestamptz NOT NULL DEFAULT now()
-- );
-- CREATE INDEX IF NOT EXISTS project_repositories_project_id_idx
--     ON project_repositories (project_id);
-- CREATE INDEX IF NOT EXISTS project_repositories_installation_id_idx
--     ON project_repositories (installation_id);
--
-- ALTER TABLE ingestions ADD COLUMN IF NOT EXISTS source_repository_id uuid
--     REFERENCES project_repositories(id);
-- ALTER TABLE ingestions ADD COLUMN IF NOT EXISTS source_repository_full_name text;
-- ALTER TABLE ingestions ADD COLUMN IF NOT EXISTS source_commit_sha text;
-- ALTER TABLE ingestions ADD COLUMN IF NOT EXISTS source_branch text;
-- ALTER TABLE ingestions ADD COLUMN IF NOT EXISTS source_url text;
-- ALTER TABLE ingestions ADD COLUMN IF NOT EXISTS source_diff_stat text;
-- CREATE UNIQUE INDEX IF NOT EXISTS ingestions_repository_commit_unique_idx
--     ON ingestions (source_repository_id, source_commit_sha)
--     WHERE source_commit_sha IS NOT NULL;
--
-- CREATE TABLE IF NOT EXISTS github_webhook_deliveries (
--     delivery_id text        PRIMARY KEY,
--     event       text        NOT NULL,
--     status      text        NOT NULL,
--     attempts    int         NOT NULL DEFAULT 1,
--     last_error  text,
--     created_at  timestamptz NOT NULL DEFAULT now(),
--     updated_at  timestamptz NOT NULL DEFAULT now()
-- );
--
-- CREATE TABLE IF NOT EXISTS github_connection_sessions (
--     id                    uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
--     project_id            uuid        NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
--     state_hash            text        NOT NULL UNIQUE,
--     connection_token_hash text        UNIQUE,
--     installation_id       bigint,
--     status                text        NOT NULL DEFAULT 'pending',
--     expires_at            timestamptz NOT NULL,
--     created_at            timestamptz NOT NULL DEFAULT now(),
--     updated_at            timestamptz NOT NULL DEFAULT now()
-- );
-- CREATE INDEX IF NOT EXISTS github_connection_sessions_project_id_idx
--     ON github_connection_sessions (project_id);

-- ---------------------------------------------------------------------------
-- Migration v6: índices aditivos de leitura (Spec 09)
-- ---------------------------------------------------------------------------
-- Nenhum destes índices é requisito funcional: o código roda igual sem eles.
-- São só custo de leitura. Por isso NÃO são aplicados por deploy nem por
-- agente — aplicar manualmente, um por vez, em janela compatível com o volume
-- real da tabela, e usar CREATE INDEX CONCURRENTLY (fora de transação) quando
-- a tabela já for grande o bastante para o lock incomodar.
--
-- Cada índice abaixo está amarrado à query que o justifica hoje:
--
-- projects (subarea, created_at DESC)
--   GET /projects?subarea=... — .eq("subarea").order("created_at", desc=True)
--   em routers/projects.py::list_projects. É a consulta da home das duas
--   subáreas e hoje não tem índice nenhum.
-- CREATE INDEX IF NOT EXISTS idx_projects_subarea_created
--     ON projects (subarea, created_at DESC);
--
-- ingestions (project_id, created_at DESC)
--   GET /ingestions/{projeto_id} e o cálculo de last_ingestion_at da listagem
--   de projetos (agora restrito por .in_("project_id", ids da página)).
-- CREATE INDEX IF NOT EXISTS idx_ingestions_project_created
--     ON ingestions (project_id, created_at DESC);
--
-- ingestions (project_id, sprint_number, created_at DESC)
--   GET /ingestions/{projeto_id}/{sprint}, o delete em cascata de sprint
--   (routers/sprints.py) e a busca de contexto do grafo de geração.
--   O índice anterior é prefixo deste, mas só este serve o filtro por sprint.
-- CREATE INDEX IF NOT EXISTS idx_ingestions_project_sprint_created
--     ON ingestions (project_id, sprint_number, created_at DESC);
--
-- generated_docs (project_id, sprint_number, created_at DESC)
--   GET /docs/{projeto_id} (listagem ordenada por data) e as consultas por
--   sprint em routers/generate.py e routers/sprints.py.
-- CREATE INDEX IF NOT EXISTS idx_generated_docs_project_sprint_created
--     ON generated_docs (project_id, sprint_number, created_at DESC);
--
-- funcionalidades (project_id)
--   GET /funcionalidades/{project_id}, carregado em toda abertura de projeto
--   e no modal de status pós-review.
-- CREATE INDEX IF NOT EXISTS idx_funcionalidades_project
--     ON funcionalidades (project_id);
--
-- operacionais (email, ativo)
--   Filtro de vínculo do operacional em list_projects e em
--   services/auth.py::require_project_access — roda em toda navegação de quem
--   tem cargo operacional. Já existe idx_operacionais_project_nome, mas ele é
--   (project_id, nome) e não atende este filtro.
-- CREATE INDEX IF NOT EXISTS idx_operacionais_email_ativo
--     ON operacionais (email, ativo);
--
-- pontuacao_operacional_sprint (operacional_id, sprint_fim DESC)
--   services/performance.py::_sequencia_pessoal —
--   .in_("operacional_id", ...).order("sprint_fim", desc=True), base do
--   ranking de pessoas. Torna idx_pontuacao_operacional_sprint_operacional
--   redundante, mas remover índice não faz parte desta spec.
-- CREATE INDEX IF NOT EXISTS idx_pontuacao_operacional_sprint_fim
--     ON pontuacao_operacional_sprint (operacional_id, sprint_fim DESC);

-- =============================================================================
-- Migration v8: subárea produto + encaminhamento (Spec 11)
-- NÃO RODA SOZINHA. Cole no SQL Editor do Supabase, bloco a bloco, depois do preflight.
-- =============================================================================

-- Preflight (somente leitura): distribuição atual e definição da constraint
-- SELECT subarea, count(*) FROM projects GROUP BY subarea ORDER BY 1;
-- SELECT conname, pg_get_constraintdef(oid) FROM pg_constraint WHERE conname = 'projects_subarea_check';

-- v8.1 — alarga o conjunto permitido (nenhum dado existente muda)
-- ALTER TABLE projects DROP CONSTRAINT IF EXISTS projects_subarea_check;
-- ALTER TABLE projects ADD CONSTRAINT projects_subarea_check
--   CHECK (subarea IN ('dados','dev','produto'));

-- v8.2 — registro dos encaminhamentos Produto -> Dados/Dev
-- CREATE TABLE IF NOT EXISTS projeto_encaminhamentos (
--   id                    uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
--   project_id            uuid        NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
--   origem                text        NOT NULL,
--   destino               text        NOT NULL,
--   motivo                text,
--   autor                 text        NOT NULL,
--   requisitos_promovidos int         NOT NULL DEFAULT 0,
--   created_at            timestamptz NOT NULL DEFAULT now()
-- );
-- CREATE INDEX IF NOT EXISTS idx_encaminhamentos_project
--   ON projeto_encaminhamentos (project_id, created_at DESC);

-- v8.3 — função atômica: troca a subárea e grava o registro na mesma transação
-- CREATE OR REPLACE FUNCTION encaminhar_projeto(
--   p_project_id uuid, p_destino text, p_motivo text, p_autor text, p_promovidos int
-- ) RETURNS projects
-- LANGUAGE plpgsql AS $$
-- DECLARE v_proj projects;
-- BEGIN
--   IF p_destino NOT IN ('dados','dev') THEN RAISE EXCEPTION 'destino_invalido'; END IF;
--   SELECT * INTO v_proj FROM projects WHERE id = p_project_id FOR UPDATE;
--   IF NOT FOUND THEN RAISE EXCEPTION 'projeto_inexistente'; END IF;
--   IF v_proj.subarea <> 'produto' THEN RAISE EXCEPTION 'origem_invalida'; END IF;
--   UPDATE projects SET subarea = p_destino WHERE id = p_project_id RETURNING * INTO v_proj;
--   INSERT INTO projeto_encaminhamentos
--     (project_id, origem, destino, motivo, autor, requisitos_promovidos)
--     VALUES (p_project_id, 'produto', p_destino, p_motivo, p_autor, p_promovidos);
--   RETURN v_proj;
-- END $$;
-- Só o backend (service role) chama a função; ninguém mais pode executá-la via PostgREST:
-- REVOKE EXECUTE ON FUNCTION encaminhar_projeto(uuid, text, text, text, int) FROM PUBLIC, anon, authenticated;

-- Rollback (só se NENHUM projeto tiver subarea = 'produto'):
-- ALTER TABLE projects DROP CONSTRAINT IF EXISTS projects_subarea_check;
-- ALTER TABLE projects ADD CONSTRAINT projects_subarea_check CHECK (subarea IN ('dados','dev'));
-- (o REVOKE some junto com a função; para só reabrir a execução: GRANT EXECUTE ON FUNCTION encaminhar_projeto(uuid, text, text, text, int) TO PUBLIC;)
-- DROP FUNCTION IF EXISTS encaminhar_projeto(uuid, text, text, text, int);
-- (a tabela projeto_encaminhamentos é aditiva e pode ficar; removê-la é decisão do time)

-- =============================================================================
-- Migration v9: Discovery — reuniões, transcrições, requisitos (Spec 12)
-- NÃO RODA SOZINHA. Cole no SQL Editor do Supabase depois da v8 e do preflight.
-- Tudo é por PROJETO (não por subárea): o contexto acompanha o projeto no encaminhamento.
-- =============================================================================

-- Preflight (somente leitura): nada deve existir ainda
-- SELECT to_regclass('discovery_reunioes'), to_regclass('requisitos'), to_regclass('requisito_evidencias');

-- CREATE TABLE IF NOT EXISTS discovery_reunioes (
--   id                   uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
--   project_id           uuid        NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
--   tipo                 text        NOT NULL CHECK (tipo IN ('contexto_empresa','entrevista_tecnica','validacao','outra')),
--   origem               text        NOT NULL DEFAULT 'agente_diagnostico' CHECK (origem IN ('agente_diagnostico','manual')),
--   fonte_session_id     text,
--   ocorrida_em          timestamptz,
--   conteudo_estruturado jsonb       NOT NULL DEFAULT '{}'::jsonb,
--   analise_status       text        NOT NULL DEFAULT 'pendente' CHECK (analise_status IN ('pendente','ok','falhou')),
--   analise_erro         text,
--   analise_iniciada_em  timestamptz,  -- reserva da análise (compare-and-swap): impede execução dupla
--   created_at           timestamptz NOT NULL DEFAULT now()
-- );
-- CREATE UNIQUE INDEX IF NOT EXISTS uq_discovery_reunioes_fonte
--   ON discovery_reunioes (fonte_session_id) WHERE fonte_session_id IS NOT NULL;
-- CREATE INDEX IF NOT EXISTS idx_discovery_reunioes_projeto
--   ON discovery_reunioes (project_id, ocorrida_em DESC);

-- CREATE TABLE IF NOT EXISTS discovery_transcricoes (
--   reuniao_id uuid        PRIMARY KEY REFERENCES discovery_reunioes(id) ON DELETE CASCADE,
--   conteudo   text        NOT NULL,
--   tamanho    int         NOT NULL,
--   redigida   boolean     NOT NULL DEFAULT false,
--   expira_em  timestamptz,
--   created_at timestamptz NOT NULL DEFAULT now()
-- );

-- CREATE TABLE IF NOT EXISTS requisitos (
--   id                    uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
--   project_id            uuid        NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
--   codigo                text        NOT NULL,
--   titulo                text        NOT NULL,
--   descricao             text,
--   tipo                  text        NOT NULL DEFAULT 'funcional'
--                         CHECK (tipo IN ('funcional','dados','integracao','nao_funcional','regra_negocio')),
--   lente                 text        CHECK (lente IS NULL OR lente IN ('produto','dados')),
--   criterios_aceite      text[]      NOT NULL DEFAULT '{}',
--   prioridade_sugerida   text        NOT NULL DEFAULT 'should' CHECK (prioridade_sugerida IN ('must','should','could','wont')),
--   justificativa         text,
--   status                text        NOT NULL DEFAULT 'proposto'
--                         CHECK (status IN ('proposto','em_revisao','validado','rejeitado')),
--   motivo_decisao        text,
--   possivel_duplicata_de uuid        REFERENCES requisitos(id) ON DELETE SET NULL,
--   conflito              boolean     NOT NULL DEFAULT false,
--   revisado_por          text,
--   validado_por          text,
--   funcionalidade_id     uuid        REFERENCES funcionalidades(id) ON DELETE SET NULL,
--   created_at            timestamptz NOT NULL DEFAULT now(),
--   updated_at            timestamptz NOT NULL DEFAULT now(),
--   UNIQUE (project_id, codigo)
-- );
-- CREATE INDEX IF NOT EXISTS idx_requisitos_projeto_status ON requisitos (project_id, status);

-- CREATE TABLE IF NOT EXISTS requisito_evidencias (
--   id           uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
--   requisito_id uuid        NOT NULL REFERENCES requisitos(id) ON DELETE CASCADE,
--   reuniao_id   uuid        NOT NULL REFERENCES discovery_reunioes(id) ON DELETE CASCADE,
--   trecho       text        NOT NULL,
--   speaker      text,
--   confianca    numeric     CHECK (confianca IS NULL OR (confianca >= 0 AND confianca <= 1)),
--   created_at   timestamptz NOT NULL DEFAULT now(),
--   UNIQUE (requisito_id, reuniao_id, trecho)
-- );
-- CREATE INDEX IF NOT EXISTS idx_requisito_evidencias_requisito ON requisito_evidencias (requisito_id);

-- CREATE TABLE IF NOT EXISTS requisito_transicoes (
--   id           uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
--   requisito_id uuid        NOT NULL REFERENCES requisitos(id) ON DELETE CASCADE,
--   campo        text        NOT NULL,
--   de           text        NOT NULL,
--   para         text        NOT NULL,
--   autor        text,
--   motivo       text,
--   timestamp    timestamptz NOT NULL DEFAULT now()
-- );

-- RLS ligada e sem policy: o browser não lê nada; o backend usa a service role, que ignora RLS
-- (mesmo padrão de app_settings na v4).
-- ALTER TABLE discovery_reunioes ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE discovery_transcricoes ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE requisitos ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE requisito_evidencias ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE requisito_transicoes ENABLE ROW LEVEL SECURITY;

-- Rollback (aditivo; só se não houver dado que importe):
-- (as políticas de RLS somem junto com as tabelas; para só desligar: ALTER TABLE <tabela> DISABLE ROW LEVEL SECURITY;)
-- DROP TABLE IF EXISTS requisito_transicoes, requisito_evidencias, requisitos, discovery_transcricoes, discovery_reunioes;

-- ═══════════════════════════════════════════════════════════════
-- Rodada A1 (2026-10-22): régua única 1/2/3/5, aprovação de
-- funcionalidade pelo gerente e previsto da sprint (foto do início +
-- o que surgiu). Spec: docs/superpowers/specs/2026-10-22-regua-aprovacao-previsto-design.md
-- Aplicar imediatamente ANTES do deploy do backend desta rodada.
-- Idempotente: pode ser reaplicada sem alterar dados já convertidos.
-- ═══════════════════════════════════════════════════════════════

ALTER TABLE tasks ADD COLUMN IF NOT EXISTS pontos_legado int;

-- Espelha services/regua.py::converter_pontos_legado. Concluídas ficam como
-- estão: o fechamento das sprints já registrou os números delas.
UPDATE tasks
SET pontos_legado = pontos,
    pontos = CASE
        WHEN pontos <= 1 THEN 1
        WHEN pontos = 2 THEN 2
        WHEN pontos <= 4 THEN 3
        ELSE 5
    END
WHERE coluna_kanban <> 'concluida' AND pontos NOT IN (1, 2, 3, 5);

ALTER TABLE tasks DROP CONSTRAINT IF EXISTS tasks_pontos_check;
ALTER TABLE tasks ADD CONSTRAINT tasks_pontos_check
    CHECK (pontos IN (1, 2, 3, 5) OR coluna_kanban = 'concluida');

ALTER TABLE funcionalidades ADD COLUMN IF NOT EXISTS aprovada_em  timestamptz;
ALTER TABLE funcionalidades ADD COLUMN IF NOT EXISTS aprovada_por uuid REFERENCES pessoa(id) ON DELETE SET NULL;

ALTER TABLE tasks ADD COLUMN IF NOT EXISTS prevista_no_inicio boolean NOT NULL DEFAULT false;
ALTER TABLE tasks ADD COLUMN IF NOT EXISTS surgiu_na_sprint   boolean NOT NULL DEFAULT false;

-- Aproximação: sprints já iniciadas não têm registro de quais tasks estavam
-- lá no começo; as tasks atuais (não extras) viram a foto.
UPDATE tasks t
SET prevista_no_inicio = true
FROM sprints s
WHERE t.sprint_id = s.id AND s.iniciada = true AND t.extra = false AND t.surgiu_na_sprint = false
  AND t.prevista_no_inicio = false;

COMMENT ON COLUMN sprints.pontos_orcamento IS 'ORFA desde 2026-10-22 (rodada A1): orçamento de 100 pontos removido; previsto vem de services/previsto_sprint.py';
COMMENT ON COLUMN projects.valor_por_ponto  IS 'ORFA desde 2026-10-22 (rodada A1): pontos são só dificuldade';
COMMENT ON COLUMN projects.valor_projeto    IS 'ORFA desde 2026-10-22 (rodada A1): campo saiu da tela';

-- ═══════════════════════════════════════════════════════════════
-- Rodada A2 (2026-10-23): classificador do nível da task.
-- Spec: docs/superpowers/specs/2026-10-23-classificador-nivel-design.md
-- Idempotente. Aplicar ANTES do deploy do backend desta rodada.
-- ═══════════════════════════════════════════════════════════════

CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS task_embeddings (
    task_id       uuid PRIMARY KEY REFERENCES tasks(id) ON DELETE CASCADE,
    embedding     vector(768) NOT NULL,
    modelo        text NOT NULL,
    hash_texto    text NOT NULL,
    atualizado_em timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_task_embeddings_hnsw
    ON task_embeddings USING hnsw (embedding vector_cosine_ops);

CREATE TABLE IF NOT EXISTS task_classificacoes (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    task_id             uuid NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    tipo                text NOT NULL CHECK (tipo IN ('criacao','reclassificacao')),
    criado_por          uuid REFERENCES pessoa(id) ON DELETE SET NULL,
    criado_em           timestamptz NOT NULL DEFAULT now(),
    versao_regua        text NOT NULL,
    modelo              text,
    sinais              jsonb,
    nivel_sinais        int,
    parecidas           jsonb,
    nivel_parecidas     int,
    nivel_geral         int,
    justificativa_geral text,
    opiniao_gerente     int CHECK (opiniao_gerente IS NULL OR opiniao_gerente IN (1,2,3,5)),
    nivel_combinado     int,
    ajuste_tempo        int NOT NULL DEFAULT 0 CHECK (ajuste_tempo IN (-1,0,1)),
    nivel_final         int NOT NULL CHECK (nivel_final IN (1,2,3,5)),
    status              text NOT NULL CHECK (status IN ('aplicada','em_revisao','provisoria','resolvida')),
    motivo_revisao      text,
    resolvido_por       uuid REFERENCES pessoa(id) ON DELETE SET NULL,
    resolvido_em        timestamptz,
    parametros          jsonb
);
CREATE INDEX IF NOT EXISTS idx_task_classificacoes_task ON task_classificacoes(task_id, criado_em DESC);
CREATE INDEX IF NOT EXISTS idx_task_classificacoes_status ON task_classificacoes(status);

CREATE TABLE IF NOT EXISTS task_aprendizado (
    task_id             uuid PRIMARY KEY REFERENCES tasks(id) ON DELETE CASCADE,
    classificacao_id    uuid REFERENCES task_classificacoes(id) ON DELETE SET NULL,
    nivel_sugerido      int NOT NULL,
    operacional_id      uuid,
    gerente_id          uuid,
    sinais              jsonb,
    tempo_bruto_s       int,
    tempo_limpo_s       int,
    ritmo_usado         numeric,
    tempo_normalizado_s numeric,
    reaberta            boolean NOT NULL DEFAULT false,
    nivel_pelo_tempo    int,
    opiniao_operacional int CHECK (opiniao_operacional IS NULL OR opiniao_operacional IN (1,2,3,5)),
    nivel_real          int,
    alerta              boolean NOT NULL DEFAULT false,
    excluida            boolean NOT NULL DEFAULT false,
    excluida_por        uuid REFERENCES pessoa(id) ON DELETE SET NULL,
    excluida_em         timestamptz,
    motivo_exclusao     text,
    concluida_em        timestamptz NOT NULL,
    atualizado_em       timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_task_aprendizado_concluida ON task_aprendizado(concluida_em);

CREATE TABLE IF NOT EXISTS classificador_parametros (
    tipo          text NOT NULL,
    chave         text NOT NULL,
    valor         numeric NOT NULL,
    n_amostras    int NOT NULL DEFAULT 0,
    atualizado_em timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tipo, chave)
);

CREATE TABLE IF NOT EXISTS classificador_parametros_hist (
    id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tipo       text NOT NULL,
    chave      text NOT NULL,
    valor      numeric NOT NULL,
    n_amostras int NOT NULL DEFAULT 0,
    criado_em  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_classificador_hist ON classificador_parametros_hist(tipo, chave, criado_em);

ALTER TABLE tasks ADD COLUMN IF NOT EXISTS nivel_travado_em timestamptz;

-- Tipo de cada trecho bloqueado, gravado a partir da A2. Trecho antigo sem
-- tipo conta como interno (não é descontado do tempo limpo).
ALTER TABLE task_transicoes ADD COLUMN IF NOT EXISTS bloqueio_tipo text
    CHECK (bloqueio_tipo IS NULL OR bloqueio_tipo IN ('interno','cliente'));

CREATE OR REPLACE FUNCTION buscar_tasks_parecidas(consulta vector(768), n int)
RETURNS TABLE(task_id uuid, similaridade float8)
LANGUAGE sql STABLE AS $$
    SELECT e.task_id, 1 - (e.embedding <=> consulta) AS similaridade
    FROM task_embeddings e
    JOIN task_aprendizado a ON a.task_id = e.task_id
    WHERE a.excluida = false AND a.nivel_real IS NOT NULL
    ORDER BY e.embedding <=> consulta
    LIMIT n
$$;

-- ═══════════════════════════════════════════════════════════════
-- Rodada B1 (2026-10-28): painel de acompanhamento — metas de funcionalidades por sprint.
-- Spec: docs/superpowers/specs/2026-10-28-acompanhamento-projetos-design.md
-- Aplicar manualmente no SQL Editor do Supabase ANTES do deploy do backend.
CREATE TABLE IF NOT EXISTS sprint_meta_funcionalidades (
    sprint_id          uuid NOT NULL REFERENCES sprints(id) ON DELETE CASCADE,
    funcionalidade_id  uuid NOT NULL REFERENCES funcionalidades(id) ON DELETE CASCADE,
    incluida_por       uuid REFERENCES pessoa(id) ON DELETE SET NULL,
    incluida_em        timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (sprint_id, funcionalidade_id)
);
CREATE INDEX IF NOT EXISTS idx_sprint_meta_funcionalidades_func ON sprint_meta_funcionalidades(funcionalidade_id);

CREATE TABLE IF NOT EXISTS sprint_meta_eventos (
    id                 uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    sprint_id          uuid NOT NULL REFERENCES sprints(id) ON DELETE CASCADE,
    funcionalidade_id  uuid REFERENCES funcionalidades(id) ON DELETE SET NULL,
    acao               text NOT NULL CHECK (acao IN ('incluiu','retirou')),
    pessoa_id          uuid REFERENCES pessoa(id) ON DELETE SET NULL,
    criado_em          timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_sprint_meta_eventos_sprint ON sprint_meta_eventos(sprint_id, criado_em);

-- =============================================================================
-- Migration v10 (2026-11-17): configuracao_historico guarda o WIP por pessoa de antes de Pull
-- NÃO RODA SOZINHA. Cole no SQL Editor do Supabase ANTES do deploy do backend
-- (sem ela, o insert de campo='wip_por_pessoa' ao entrar em Pull falha na migração de modo).
-- =============================================================================

-- Preflight (somente leitura): definição atual da constraint
-- SELECT conname, pg_get_constraintdef(oid) FROM pg_constraint WHERE conname = 'configuracao_historico_campo_check';

-- v10.1 — alarga o conjunto permitido (nenhum dado existente muda)
-- ALTER TABLE configuracao_historico DROP CONSTRAINT IF EXISTS configuracao_historico_campo_check;
-- ALTER TABLE configuracao_historico ADD CONSTRAINT configuracao_historico_campo_check
--   CHECK (campo IN ('modo_trabalho','modo_avaliacao','wip_por_pessoa'));

-- Rollback (só depois de apagar as linhas novas):
-- DELETE FROM configuracao_historico WHERE campo = 'wip_por_pessoa';
-- ALTER TABLE configuracao_historico DROP CONSTRAINT IF EXISTS configuracao_historico_campo_check;
-- ALTER TABLE configuracao_historico ADD CONSTRAINT configuracao_historico_campo_check
--   CHECK (campo IN ('modo_trabalho','modo_avaliacao'));

-- =============================================================================
-- Migration v11 (2026-11-17): subárea PTA (processo seletivo do CITi)
-- Spec: docs/superpowers/specs/2026-11-17-pta-nivel-gerente-design.md §1
-- NÃO RODA SOZINHA. Cole no SQL Editor do Supabase ANTES do deploy do backend.
-- =============================================================================

-- Preflight (somente leitura)
-- SELECT subarea, count(*) FROM projects GROUP BY subarea ORDER BY 1;
-- SELECT conname, pg_get_constraintdef(oid) FROM pg_constraint WHERE conname = 'projects_subarea_check';

-- v11.1 — alarga o conjunto permitido (nenhum dado existente muda)
-- ALTER TABLE projects DROP CONSTRAINT IF EXISTS projects_subarea_check;
-- ALTER TABLE projects ADD CONSTRAINT projects_subarea_check
--   CHECK (subarea IN ('dados','dev','produto','pta'));

-- Rollback (só se NENHUM projeto tiver subarea = 'pta'):
-- ALTER TABLE projects DROP CONSTRAINT IF EXISTS projects_subarea_check;
-- ALTER TABLE projects ADD CONSTRAINT projects_subarea_check
--   CHECK (subarea IN ('dados','dev','produto'));

-- =============================================================================
-- Migration v12 (2026-11-17): status manual em task_classificacoes (nível escolhido pelo gerente)
-- Spec: docs/superpowers/specs/2026-11-17-pta-nivel-gerente-design.md §3
-- NÃO RODA SOZINHA. Cole no SQL Editor do Supabase ANTES do deploy do backend.
-- =============================================================================

-- Preflight (somente leitura): nome real da constraint e distribuição atual
-- SELECT conname, pg_get_constraintdef(oid) FROM pg_constraint
--   WHERE conrelid = 'task_classificacoes'::regclass AND contype = 'c';
-- SELECT status, count(*) FROM task_classificacoes GROUP BY 1 ORDER BY 1;

-- v12.1 — recria o CHECK com o status novo (nenhum dado existente muda).
-- A constraint inline foi criada sem nome: o Postgres a chama task_classificacoes_status_check
-- (confirme no preflight; se o nome for outro, use-o no DROP).
-- ALTER TABLE task_classificacoes DROP CONSTRAINT IF EXISTS task_classificacoes_status_check;
-- ALTER TABLE task_classificacoes ADD CONSTRAINT task_classificacoes_status_check
--   CHECK (status IN ('aplicada','em_revisao','provisoria','resolvida','manual'));

-- Rollback (só se NENHUMA linha tiver status = 'manual'; senão converta-as antes):
-- ALTER TABLE task_classificacoes DROP CONSTRAINT IF EXISTS task_classificacoes_status_check;
-- ALTER TABLE task_classificacoes ADD CONSTRAINT task_classificacoes_status_check
--   CHECK (status IN ('aplicada','em_revisao','provisoria','resolvida'));

-- =============================================================================
-- Migration v13 (2026-11-17): frente da task (software, mobile, dados, ia)
-- NÃO RODA SOZINHA. Cole no SQL Editor do Supabase. O backend funciona antes dela
-- (criar e editar task não gravam `frente`); só a classificação em segundo plano
-- e o override do gerente dependem das colunas.
-- =============================================================================

-- Preflight (somente leitura): as colunas ainda não devem existir
-- SELECT column_name FROM information_schema.columns
--   WHERE table_name = 'tasks' AND column_name IN ('frente','frente_definida_por');

-- v13.1 — colunas novas, nulas (nenhum dado existente muda)
-- ALTER TABLE tasks ADD COLUMN IF NOT EXISTS frente text NULL
--   CHECK (frente IS NULL OR frente IN ('software','mobile','dados','ia'));
-- ALTER TABLE tasks ADD COLUMN IF NOT EXISTS frente_definida_por text NULL
--   CHECK (frente_definida_por IS NULL OR frente_definida_por IN ('ia','gerente'));

-- Rollback:
-- ALTER TABLE tasks DROP COLUMN IF EXISTS frente_definida_por;
-- ALTER TABLE tasks DROP COLUMN IF EXISTS frente;

-- =============================================================================
-- Migration v14 (2026-11-18): propostas de melhoria (PTA)
-- NÃO RODA SOZINHA. Cole no SQL Editor do Supabase. O fechamento de sprint funciona
-- antes dela (a leitura de propostas_melhoria é tolerante a falha e a coluna nova só
-- entra no payload quando há bônus); só as rotas de propostas dependem da tabela.
-- =============================================================================

-- Preflight (somente leitura): a tabela e as colunas ainda não devem existir
-- SELECT to_regclass('propostas_melhoria');
-- SELECT column_name FROM information_schema.columns
--   WHERE (table_name = 'tasks' AND column_name = 'inovacao')
--      OR (table_name = 'pontuacao_operacional_sprint' AND column_name = 'bonus_pontos_inovacao');
-- SELECT conname, pg_get_constraintdef(oid) FROM pg_constraint
--   WHERE conrelid = 'pontuacao_eventos'::regclass AND contype = 'c';

-- v14.1 — tabela de propostas
-- CREATE TABLE IF NOT EXISTS propostas_melhoria (
--     id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
--     project_id      uuid NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
--     operacional_id  uuid NOT NULL REFERENCES operacionais(id) ON DELETE CASCADE,
--     titulo          text NOT NULL,
--     valor_cliente   text NOT NULL,
--     esforco         int  NOT NULL CHECK (esforco IN (1,2,3,5)),
--     status          text NOT NULL DEFAULT 'pendente'
--                     CHECK (status IN ('pendente','aprovada','recusada','adiada')),
--     motivo          text,
--     decidido_por    uuid REFERENCES pessoa(id) ON DELETE SET NULL,
--     decidido_em     timestamptz,
--     task_id         uuid REFERENCES tasks(id) ON DELETE SET NULL,
--     sprint_id       uuid REFERENCES sprints(id) ON DELETE SET NULL,
--     criado_em       timestamptz NOT NULL DEFAULT now()
-- );
-- CREATE INDEX IF NOT EXISTS idx_propostas_melhoria_projeto_status ON propostas_melhoria(project_id, status);

-- v14.2 — colunas novas (nenhum dado existente muda)
-- ALTER TABLE tasks ADD COLUMN IF NOT EXISTS inovacao boolean NOT NULL DEFAULT false;
-- ALTER TABLE pontuacao_operacional_sprint ADD COLUMN IF NOT EXISTS bonus_pontos_inovacao int NOT NULL DEFAULT 0;

-- v14.3 — recria o CHECK do extrato com o tipo novo (a constraint inline foi criada sem nome:
-- o Postgres a chama pontuacao_eventos_tipo_check; confirme no preflight)
-- ALTER TABLE pontuacao_eventos DROP CONSTRAINT IF EXISTS pontuacao_eventos_tipo_check;
-- ALTER TABLE pontuacao_eventos ADD CONSTRAINT pontuacao_eventos_tipo_check
--   CHECK (tipo IN ('entrega_concluida','travamento_penalidade','devolucao_penalidade','bonus_extra','reabertura','bonus_inovacao'));

-- Rollback (só depois de apagar as linhas novas):
-- DELETE FROM pontuacao_eventos WHERE tipo = 'bonus_inovacao';
-- ALTER TABLE pontuacao_eventos DROP CONSTRAINT IF EXISTS pontuacao_eventos_tipo_check;
-- ALTER TABLE pontuacao_eventos ADD CONSTRAINT pontuacao_eventos_tipo_check
--   CHECK (tipo IN ('entrega_concluida','travamento_penalidade','devolucao_penalidade','bonus_extra','reabertura'));
-- ALTER TABLE pontuacao_operacional_sprint DROP COLUMN IF EXISTS bonus_pontos_inovacao;
-- ALTER TABLE tasks DROP COLUMN IF EXISTS inovacao;
-- DROP TABLE IF EXISTS propostas_melhoria;

-- ============================================================
-- v15 (2026-11-19): task_transicoes.operacional_id sem ON DELETE barrava
-- excluir projeto/operacional com histórico (23503). O código já solta o
-- vínculo antes de apagar; esta migração acerta o banco.
-- ============================================================
-- BEGIN;
-- ALTER TABLE task_transicoes DROP CONSTRAINT IF EXISTS task_transicoes_operacional_id_fkey;
-- ALTER TABLE task_transicoes ADD CONSTRAINT task_transicoes_operacional_id_fkey
--   FOREIGN KEY (operacional_id) REFERENCES operacionais(id) ON DELETE SET NULL;
-- COMMIT;

-- ============================================================
-- v16 (2026-11-19): vínculo gerente <-> projeto. Gerente só acessa projetos
-- vinculados aqui; owner/líder veem todos. Antes desta migração o backend
-- trata gerente como "vê tudo" (com aviso no log).
-- ============================================================
-- BEGIN;
-- CREATE TABLE IF NOT EXISTS projeto_gerentes (
--     id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
--     project_id  uuid NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
--     pessoa_id   uuid NOT NULL REFERENCES pessoa(id) ON DELETE CASCADE,
--     criado_por  uuid REFERENCES pessoa(id) ON DELETE SET NULL,
--     criado_em   timestamptz NOT NULL DEFAULT now(),
--     UNIQUE (project_id, pessoa_id)
-- );
-- CREATE INDEX IF NOT EXISTS idx_projeto_gerentes_pessoa ON projeto_gerentes(pessoa_id);
-- -- backfill pelo e-mail de lembrete
-- INSERT INTO projeto_gerentes (project_id, pessoa_id)
-- SELECT p.id, pe.id FROM projects p JOIN pessoa pe ON lower(pe.email) = lower(p.gerente_email)
-- WHERE pe.cargo = 'gerente'
-- ON CONFLICT (project_id, pessoa_id) DO NOTHING;
-- COMMIT;
-- Rollback: DROP TABLE IF EXISTS projeto_gerentes;

-- ============================================================
-- v17 (2026-11-25): material de apoio da task. Texto em markdown escrito pelo gerente
-- para o operacional ver (o enunciado fica em `descricao`, que alimenta o classificador;
-- o material de apoio fica de fora dele). As imagens da task vão para o Supabase Storage
-- (bucket `task-anexos`, criado pelo backend) e não precisam de SQL.
-- Antes desta migração tudo funciona; só salvar material de apoio responde 503.
-- ============================================================
-- ALTER TABLE tasks ADD COLUMN IF NOT EXISTS material_apoio text;
-- Rollback: ALTER TABLE tasks DROP COLUMN IF EXISTS material_apoio;

-- ============================================================
-- v18 (2026-11-26): backlog pessoal do Owner (página /backlog). Cada linha pertence a
-- uma pessoa e o backend só devolve as dela, e só para o cargo owner.
-- Antes desta migração tudo funciona; só a página /backlog responde 503.
-- ============================================================
-- CREATE TABLE IF NOT EXISTS backlog_pessoal (
--     id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
--     pessoa_id     uuid NOT NULL REFERENCES pessoa(id) ON DELETE CASCADE,
--     titulo        text NOT NULL,
--     notas         text,
--     prioridade    text NOT NULL DEFAULT 'media' CHECK (prioridade IN ('alta','media','baixa')),
--     feito         boolean NOT NULL DEFAULT false,
--     concluido_em  timestamptz,
--     criado_em     timestamptz NOT NULL DEFAULT now()
-- );
-- CREATE INDEX IF NOT EXISTS idx_backlog_pessoal_pessoa ON backlog_pessoal(pessoa_id);
-- Rollback: DROP TABLE IF EXISTS backlog_pessoal;

-- ============================================================
-- v19 (2026-11-27): backlog pessoal vira quadro (Planejado / Em andamento / Concluído) e passa
-- a existir também para gerente e líder. Cada pessoa continua vendo só as próprias linhas.
-- Requer a v18. Antes desta migração a página /backlog responde 503.
-- ============================================================
-- ALTER TABLE backlog_pessoal ADD COLUMN IF NOT EXISTS status text NOT NULL DEFAULT 'planejado'
--     CHECK (status IN ('planejado','andamento','concluido'));
-- UPDATE backlog_pessoal SET status = 'concluido' WHERE feito = true;
-- Rollback: ALTER TABLE backlog_pessoal DROP COLUMN IF EXISTS status;

-- ============================================================
-- v20 (2026-11-27): ordem manual dos cards do backlog pessoal (arrastar para cima/baixo).
-- Requer a v18. Antes desta migração só o reordenamento responde 503; o resto funciona.
-- ============================================================
-- ALTER TABLE backlog_pessoal ADD COLUMN IF NOT EXISTS ordem integer NOT NULL DEFAULT 0;
-- Rollback: ALTER TABLE backlog_pessoal DROP COLUMN IF EXISTS ordem;

-- ============================================================
-- v21 (2026-11-29): troca de modo de trabalho agendada para o início de uma sprint
-- (ex.: Pull só a partir da Sprint 2). Aplique ANTES do deploy: sem as colunas, a tela de
-- agendamento responde 503 e o início de sprint só avisa no log (não quebra).
-- ============================================================
-- ALTER TABLE projects ADD COLUMN IF NOT EXISTS modo_agendado text
--     CHECK (modo_agendado IN ('ATRIBUICAO','PULL'));
-- ALTER TABLE projects ADD COLUMN IF NOT EXISTS modo_agendado_sprint integer;
-- Rollback: ALTER TABLE projects DROP COLUMN IF EXISTS modo_agendado_sprint, DROP COLUMN IF EXISTS modo_agendado;

-- ============================================================
-- v22 (2026-12-06): Dados e Dev viram uma subárea só, "Tech". No código, Tech
-- continua sendo o valor 'dados' e "Produto" é o valor 'dev' (só o rótulo da
-- tela mudou), então basta passar os projetos de dev para dados.
-- ============================================================
-- CREATE TABLE IF NOT EXISTS projects_subarea_backup_v22 AS
--     SELECT id, subarea, now() AS salvo_em FROM projects WHERE subarea = 'dev';
-- UPDATE projects SET subarea = 'dados' WHERE subarea = 'dev';
-- Conferir: SELECT subarea, count(*) FROM projects GROUP BY subarea ORDER BY 1;
-- Rollback: UPDATE projects p SET subarea = b.subarea FROM projects_subarea_backup_v22 b WHERE p.id = b.id;

-- ===== v23 — MCP do DocuData por pessoa (conector do Claude) =====
-- Rodar à mão no SQL Editor do Supabase antes de ligar MCP_HABILITADO.
-- CREATE TABLE IF NOT EXISTS mcp_clientes (
--     client_id     text PRIMARY KEY,
--     dados         jsonb NOT NULL,
--     criado_em     timestamptz NOT NULL DEFAULT now()
-- );
-- CREATE TABLE IF NOT EXISTS mcp_tokens (
--     id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
--     pessoa_id     uuid REFERENCES pessoa(id) ON DELETE CASCADE,  -- nulo só em 'pedido'
--     client_id     text NOT NULL,
--     tipo          text NOT NULL CHECK (tipo IN ('pedido', 'codigo', 'access', 'refresh')),
--     token_hash    text NOT NULL UNIQUE,
--     expira_em     timestamptz NOT NULL,
--     dados         jsonb,
--     criado_em     timestamptz NOT NULL DEFAULT now(),
--     ultimo_uso_em timestamptz,
--     revogado_em   timestamptz
-- );
-- CREATE INDEX IF NOT EXISTS mcp_tokens_pessoa_idx ON mcp_tokens (pessoa_id);
-- ALTER TABLE mcp_clientes ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE mcp_tokens ENABLE ROW LEVEL SECURITY;
-- Rollback: DROP TABLE mcp_tokens; DROP TABLE mcp_clientes;

-- ===== v24 — Retrato do SPI no fechamento da sprint =====
-- Rodar à mão no SQL Editor do Supabase. Sem ela tudo funciona, mas sprint fechada mostra o SPI recalculado.
-- Ao confirmar a avaliação, o backend guarda aqui como a sprint terminou; reabrir a avaliação limpa.
-- ALTER TABLE sprints ADD COLUMN IF NOT EXISTS spi_fechamento numeric(6,3);
-- ALTER TABLE sprints ADD COLUMN IF NOT EXISTS pontos_previstos_fechamento int;
-- ALTER TABLE sprints ADD COLUMN IF NOT EXISTS pontos_realizados_fechamento int;
-- Sprints já fechadas: o retrato possível é o valor de hoje (mesma conta de routers/metricas.get_spi).
-- UPDATE sprints s SET
--     pontos_previstos_fechamento = c.previsto,
--     pontos_realizados_fechamento = c.realizado,
--     spi_fechamento = CASE WHEN c.previsto > 0 THEN round(c.realizado::numeric / c.previsto, 3) END
-- FROM (
--     SELECT sprint_id,
--            COALESCE(sum(pontos) FILTER (WHERE NOT COALESCE(extra, false) AND (COALESCE(prevista_no_inicio, false) OR COALESCE(surgiu_na_sprint, false))), 0) AS previsto,
--            COALESCE(sum(pontos) FILTER (WHERE NOT COALESCE(extra, false) AND coluna_kanban = 'concluida'), 0) AS realizado
--     FROM tasks GROUP BY sprint_id
-- ) c
-- WHERE c.sprint_id = s.id AND s.avaliacao_completa_em IS NOT NULL AND s.pontos_previstos_fechamento IS NULL;
-- Rollback: ALTER TABLE sprints DROP COLUMN spi_fechamento, DROP COLUMN pontos_previstos_fechamento, DROP COLUMN pontos_realizados_fechamento;

-- ===== v25 — Entrega pesa mais que o gerente (2026-12-08) =====
-- Gerente desce 10 pontos e Entrega sobe 10, nos dois tipos de projeto. A nota nunca é
-- guardada (é calculada na hora a partir desta tabela), então todas as avaliações
-- passadas já aparecem com os pesos novos assim que isto rodar.
-- UPDATE pesos_arquetipo SET peso_gerente = 0.40, peso_entrega = 0.28 WHERE arquetipo = 'padrao';
-- UPDATE pesos_arquetipo SET peso_gerente = 0.40, peso_entrega = 0.34 WHERE arquetipo = 'consultoria_discovery';
-- Rollback:
-- UPDATE pesos_arquetipo SET peso_gerente = 0.50, peso_entrega = 0.18 WHERE arquetipo = 'padrao';
-- UPDATE pesos_arquetipo SET peso_gerente = 0.50, peso_entrega = 0.24 WHERE arquetipo = 'consultoria_discovery';

-- ===== v26 — Entrega meio pontos, meio volume (2026-12-14) =====
-- Rodar à mão no SQL Editor do Supabase. Sem ela tudo funciona só em pontos, como antes.
-- Metade da Entrega passa a ser a quantidade de tasks (cada uma vale 1, sem o peso).
-- Sprints fechadas antes ficam sem as contagens e continuam só em pontos; a última
-- sprint fechada de cada projeto ganha as contagens na próxima leitura de Performance.
-- ALTER TABLE pontuacao_operacional_sprint ADD COLUMN IF NOT EXISTS entrega_tasks_concluidas int;
-- ALTER TABLE pontuacao_operacional_sprint ADD COLUMN IF NOT EXISTS entrega_tasks_alocadas int;
-- ALTER TABLE pontuacao_operacional_sprint ADD COLUMN IF NOT EXISTS entrega_denominador_tasks numeric(7,2);
-- Rollback: ALTER TABLE pontuacao_operacional_sprint DROP COLUMN entrega_tasks_concluidas, DROP COLUMN entrega_tasks_alocadas, DROP COLUMN entrega_denominador_tasks;

-- ===== v27 — Nome editável do documento (2026-12-14) =====
-- Rodar à mão no SQL Editor do Supabase. Sem ela os documentos aparecem com o nome do
-- tipo, como antes; só renomear falha. Nulo = usa o nome do tipo (Planning, Ata...).
-- ALTER TABLE generated_docs ADD COLUMN IF NOT EXISTS title text;
-- Rollback: ALTER TABLE generated_docs DROP COLUMN title;

-- ===== v28 — Régua da Performance por sprint e por projeto (2026-12-14) =====
-- Rodar à mão no SQL Editor do Supabase ANTES do deploy do backend e do frontend.
-- O que muda:
--   * cada linha de pontuacao_operacional_sprint guarda a régua com que foi fechada
--     (regua_versao 2 = extras na Entrega, teto 1,5, Qualidade só retrabalho, sem
--     Autonomia; regua_tipo A = Gerente + Entrega + Qualidade, B = só Entrega e
--     retrabalho). Linha sem versão continua sendo lida como a régua de antes.
--   * projeto escolhe a régua (A por padrão; só o Líder troca).
--   * perguntas 5 e 7 da avaliação semanal aceitam "não se aplicou" (null). Sem esta
--     migração, salvar "não se aplicou" falha no NOT NULL.
--   * o histórico de configuração aceita a troca de régua.
-- Sem a migração o backend fecha sprints sem a versão da régua (lidas como régua 1),
-- a troca de régua responde 503 e o histórico da troca não é gravado.
-- Preflight (somente leitura):
-- SELECT column_name FROM information_schema.columns
--  WHERE table_name IN ('pontuacao_operacional_sprint', 'projects')
--    AND column_name IN ('regua_versao', 'regua_tipo', 'regua_performance');
-- SELECT column_name, is_nullable FROM information_schema.columns
--  WHERE table_name = 'avaliacoes_gerente' AND column_name IN ('resposta_5', 'resposta_7');
-- SELECT pg_get_constraintdef(oid) FROM pg_constraint WHERE conname = 'configuracao_historico_campo_check';
--
-- ALTER TABLE pontuacao_operacional_sprint ADD COLUMN IF NOT EXISTS regua_versao smallint;
-- ALTER TABLE pontuacao_operacional_sprint ADD COLUMN IF NOT EXISTS regua_tipo text
--     CHECK (regua_tipo IN ('A', 'B'));
-- ALTER TABLE projects ADD COLUMN IF NOT EXISTS regua_performance text NOT NULL DEFAULT 'A'
--     CHECK (regua_performance IN ('A', 'B'));
-- ALTER TABLE avaliacoes_gerente ALTER COLUMN resposta_5 DROP NOT NULL;
-- ALTER TABLE avaliacoes_gerente ALTER COLUMN resposta_7 DROP NOT NULL;
-- ALTER TABLE configuracao_historico DROP CONSTRAINT IF EXISTS configuracao_historico_campo_check;
-- ALTER TABLE configuracao_historico ADD CONSTRAINT configuracao_historico_campo_check
--   CHECK (campo IN ('modo_trabalho', 'modo_avaliacao', 'wip_por_pessoa', 'regua_performance'));
--
-- Rollback (as respostas null precisam virar número antes de voltar o NOT NULL):
-- DELETE FROM configuracao_historico WHERE campo = 'regua_performance';
-- ALTER TABLE configuracao_historico DROP CONSTRAINT IF EXISTS configuracao_historico_campo_check;
-- ALTER TABLE configuracao_historico ADD CONSTRAINT configuracao_historico_campo_check
--   CHECK (campo IN ('modo_trabalho', 'modo_avaliacao', 'wip_por_pessoa'));
-- UPDATE avaliacoes_gerente SET resposta_5 = 0 WHERE resposta_5 IS NULL;
-- UPDATE avaliacoes_gerente SET resposta_7 = 0 WHERE resposta_7 IS NULL;
-- ALTER TABLE avaliacoes_gerente ALTER COLUMN resposta_5 SET NOT NULL;
-- ALTER TABLE avaliacoes_gerente ALTER COLUMN resposta_7 SET NOT NULL;
-- ALTER TABLE projects DROP COLUMN IF EXISTS regua_performance;
-- ALTER TABLE pontuacao_operacional_sprint DROP COLUMN IF EXISTS regua_tipo, DROP COLUMN IF EXISTS regua_versao;

-- ===== v28 — nota de 2026-12-15 (nada a rodar) =====
-- A e B viraram uma escolha de visualização na tela de Performance (as duas contas
-- saem da mesma sprint), não mais uma configuração do projeto. Ficaram sem uso:
-- pontuacao_operacional_sprint.regua_tipo, projects.regua_performance e o valor
-- 'regua_performance' em configuracao_historico_campo_check. Ficam no banco sem
-- DROP (inofensivos); `regua_versao` continua em uso.

-- ===== v29 — Área de CS: documentos do CS e sprints de homologação (2026-12-19) =====
-- Só ACRESCENTA: duas tabelas novas, usadas apenas pelas rotas /cs (líder/owner).
-- Nenhuma tabela existente é alterada; a operação dos squads não lê nem escreve aqui.
-- O bucket privado `cs-documentos` é criado pelo backend no primeiro upload.
--
-- Preflight (somente leitura) — as duas devem voltar vazias antes de rodar:
-- SELECT to_regclass('public.cs_documentos'), to_regclass('public.cs_sprints_homologacao');
--
-- CREATE TABLE IF NOT EXISTS cs_documentos (
--     id             uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
--     project_id     uuid        NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
--     categoria      text        NOT NULL CHECK (categoria IN ('transcricao', 'referencia')),
--     tipo           text        CHECK (tipo IS NULL OR tipo IN (
--                                  'onboarding', 'review_cliente', 'homologacao', 'feedback_cs', 'outra',
--                                  'contrato', 'proposta', 'outro')),
--     titulo         text        NOT NULL CHECK (char_length(titulo) BETWEEN 1 AND 160),
--     data_reuniao   date,
--     sprint_numero  int         CHECK (sprint_numero IS NULL OR sprint_numero >= 1),
--     extensao       text        NOT NULL CHECK (extensao IN ('pdf', 'docx', 'txt', 'md')),
--     tamanho        int         NOT NULL CHECK (tamanho > 0),
--     criado_por     uuid        REFERENCES pessoa(id) ON DELETE SET NULL,
--     created_at     timestamptz NOT NULL DEFAULT now()
-- );
-- CREATE INDEX IF NOT EXISTS idx_cs_documentos_project ON cs_documentos(project_id, created_at DESC);
-- ALTER TABLE cs_documentos ENABLE ROW LEVEL SECURITY;
--
-- CREATE TABLE IF NOT EXISTS cs_sprints_homologacao (
--     sprint_id      uuid        PRIMARY KEY REFERENCES sprints(id) ON DELETE CASCADE,
--     project_id     uuid        NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
--     sprint_numero  int         NOT NULL,
--     marcado_por    uuid        REFERENCES pessoa(id) ON DELETE SET NULL,
--     created_at     timestamptz NOT NULL DEFAULT now()
-- );
-- CREATE INDEX IF NOT EXISTS idx_cs_sprints_homologacao_project ON cs_sprints_homologacao(project_id);
-- ALTER TABLE cs_sprints_homologacao ENABLE ROW LEVEL SECURITY;
--
-- Sem a migração, as rotas /cs de documentos e homologação respondem erro e a tela de CS
-- mostra o aviso "ainda não ativado"; o resto do DocuData não é afetado.
--
-- Rollback (apaga só o que é do CS; o bucket `cs-documentos` pode ser removido no painel do Supabase):
-- DROP TABLE IF EXISTS cs_sprints_homologacao;
-- DROP TABLE IF EXISTS cs_documentos;

-- ===== v30 — Visão de Projeto de Produto (2026-12-19) =====
-- Spec: docs/superpowers/specs/2026-12-19-produto-visao-projeto-design.md
-- Rodar à mão no SQL Editor do Supabase, ANTES de publicar o backend com /produto.
-- Só ACRESCENTA tabelas novas, todas ligadas às comuns. Nenhuma coluna de projects,
-- sprints, tasks ou funcionalidades muda. "Produto" é a subárea 'dev' (v22).
-- Sem a migração, as rotas /produto respondem 503 e a tela de Produto mostra o aviso
-- "ainda não ativado no servidor"; Tech, PTA e o resto do DocuData não são afetados.
-- (A v29 é da branch feat/cs: área de CS. Este bloco não depende dela.)
--
-- Preflight (somente leitura): todas devem voltar NULL antes de rodar.
-- SELECT to_regclass('public.produto_projetos'), to_regclass('public.produto_sprints'),
--        to_regclass('public.produto_sprint_checklist'), to_regclass('public.produto_entregaveis'),
--        to_regclass('public.produto_tasks'), to_regclass('public.task_responsaveis'),
--        to_regclass('public.produto_eventos'), to_regclass('public.produto_links'),
--        to_regclass('public.produto_combinados'), to_regclass('public.produto_sistemas'),
--        to_regclass('public.produto_atencao');
--
-- -- Dados do projeto que só Produto usa (um recesso por projeto; pasta do Drive conferida pelo servidor).
-- CREATE TABLE IF NOT EXISTS produto_projetos (
--     project_id          uuid        PRIMARY KEY REFERENCES projects(id) ON DELETE CASCADE,
--     pontos_focais       text,
--     recesso_inicio      date,
--     recesso_fim         date,
--     aceite_quem         text,
--     aceite_dias_uteis   smallint    CHECK (aceite_dias_uteis IS NULL OR aceite_dias_uteis >= 0),
--     checkpoint_dia      smallint    CHECK (checkpoint_dia IS NULL OR checkpoint_dia BETWEEN 1 AND 5),
--     checkpoint_hora     time,
--     checkpoint_com_quem text,
--     checkpoint_desde    date,
--     drive_pasta_id      text,
--     drive_pasta_nome    text,
--     drive_conferida_em  timestamptz,
--     tec_acessos         text,
--     tec_lacunas         text,
--     updated_at          timestamptz NOT NULL DEFAULT now(),
--     CHECK (recesso_fim IS NULL OR recesso_inicio IS NULL OR recesso_fim >= recesso_inicio)
-- );
--
-- -- Sprint de produto: feita de semanas (qtd_semanas nulo = ainda sem semanas) e aceite do cliente.
-- CREATE TABLE IF NOT EXISTS produto_sprints (
--     sprint_id          uuid        PRIMARY KEY REFERENCES sprints(id) ON DELETE CASCADE,
--     project_id         uuid        NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
--     nome               text        CHECK (nome IS NULL OR char_length(nome) <= 120),
--     qtd_semanas        smallint    CHECK (qtd_semanas IS NULL OR qtd_semanas BETWEEN 0 AND 52),
--     aceite_enviada_em  date,
--     aceite_prazo       date,
--     aceite_aceita_em   date,
--     fechada_em         timestamptz,
--     updated_at         timestamptz NOT NULL DEFAULT now()
-- );
-- CREATE INDEX IF NOT EXISTS idx_produto_sprints_project ON produto_sprints(project_id);
--
-- -- Checklist "Antes de enviar" de cada sprint.
-- CREATE TABLE IF NOT EXISTS produto_sprint_checklist (
--     id          uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
--     sprint_id   uuid        NOT NULL REFERENCES sprints(id) ON DELETE CASCADE,
--     project_id  uuid        NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
--     texto       text        NOT NULL CHECK (char_length(texto) BETWEEN 1 AND 300),
--     feito       boolean     NOT NULL DEFAULT false,
--     ordem       int         NOT NULL DEFAULT 0,
--     created_at  timestamptz NOT NULL DEFAULT now()
-- );
-- CREATE INDEX IF NOT EXISTS idx_produto_sprint_checklist_sprint ON produto_sprint_checklist(sprint_id, ordem);
--
-- -- Entregável = funcionalidade do Escopo. A prioridade já existe em funcionalidades.prioridade.
-- CREATE TABLE IF NOT EXISTS produto_entregaveis (
--     funcionalidade_id uuid        PRIMARY KEY REFERENCES funcionalidades(id) ON DELETE CASCADE,
--     project_id        uuid        NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
--     prazo             date,
--     link_arquivo      text        CHECK (link_arquivo IS NULL OR link_arquivo LIKE 'https://%'),
--     updated_at        timestamptz NOT NULL DEFAULT now()
-- );
-- CREATE INDEX IF NOT EXISTS idx_produto_entregaveis_project ON produto_entregaveis(project_id);
--
-- -- Prazo próprio da task e a etiqueta "Depende do cliente" (sem efeito em pontos;
-- -- não confundir com tasks.bloqueio_tipo = 'cliente', que é um bloqueio).
-- CREATE TABLE IF NOT EXISTS produto_tasks (
--     task_id          uuid        PRIMARY KEY REFERENCES tasks(id) ON DELETE CASCADE,
--     project_id       uuid        NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
--     prazo            date,
--     prazo_origem     text        CHECK (prazo_origem IS NULL OR prazo_origem IN ('manual', 'planning', 'entregavel')),
--     depende_cliente  boolean     NOT NULL DEFAULT false,
--     updated_at       timestamptz NOT NULL DEFAULT now()
-- );
-- CREATE INDEX IF NOT EXISTS idx_produto_tasks_project ON produto_tasks(project_id);
--
-- -- Vários responsáveis (só Produto). tasks.operacional_id continua sendo o principal = ordem 1.
-- CREATE TABLE IF NOT EXISTS task_responsaveis (
--     task_id         uuid        NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
--     operacional_id  uuid        NOT NULL REFERENCES operacionais(id) ON DELETE CASCADE,
--     project_id      uuid        NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
--     ordem           smallint    NOT NULL CHECK (ordem >= 1),
--     created_at      timestamptz NOT NULL DEFAULT now(),
--     PRIMARY KEY (task_id, operacional_id),
--     UNIQUE (task_id, ordem)
-- );
-- CREATE INDEX IF NOT EXISTS idx_task_responsaveis_project ON task_responsaveis(project_id);
-- CREATE INDEX IF NOT EXISTS idx_task_responsaveis_operacional ON task_responsaveis(operacional_id);
--
-- -- Grava a lista em ordem e o responsável principal na mesma transação.
-- CREATE OR REPLACE FUNCTION produto_definir_responsaveis(p_task_id uuid, p_operacionais uuid[])
-- RETURNS void LANGUAGE plpgsql AS $$
-- DECLARE v_project uuid;
-- BEGIN
--     SELECT project_id INTO v_project FROM tasks WHERE id = p_task_id FOR UPDATE;
--     IF v_project IS NULL THEN RAISE EXCEPTION 'task inexistente'; END IF;
--     IF EXISTS (SELECT 1 FROM unnest(p_operacionais) o
--                WHERE NOT EXISTS (SELECT 1 FROM operacionais x WHERE x.id = o AND x.project_id = v_project)) THEN
--         RAISE EXCEPTION 'operacional de outro projeto';
--     END IF;
--     DELETE FROM task_responsaveis WHERE task_id = p_task_id;
--     INSERT INTO task_responsaveis (task_id, operacional_id, project_id, ordem)
--         SELECT p_task_id, o, v_project, i::smallint
--         FROM unnest(p_operacionais) WITH ORDINALITY AS t(o, i);
--     UPDATE tasks SET operacional_id = p_operacionais[1], updated_at = now() WHERE id = p_task_id;
-- END $$;
-- REVOKE ALL ON FUNCTION produto_definir_responsaveis(uuid, uuid[]) FROM PUBLIC, anon, authenticated;
--
-- -- Agenda: só cadastro manual nesta versão (Google Calendar é melhoria futura).
-- CREATE TABLE IF NOT EXISTS produto_eventos (
--     id          uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
--     project_id  uuid        NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
--     data        date        NOT NULL,
--     hora        time,
--     tipo        text        NOT NULL CHECK (tipo IN ('cliente', 'interna', 'entrega', 'prazo', 'marco')),
--     titulo      text        NOT NULL CHECK (char_length(titulo) BETWEEN 1 AND 200),
--     detalhe     text,
--     criado_por  uuid        REFERENCES pessoa(id) ON DELETE SET NULL,
--     created_at  timestamptz NOT NULL DEFAULT now(),
--     updated_at  timestamptz NOT NULL DEFAULT now()
-- );
-- CREATE INDEX IF NOT EXISTS idx_produto_eventos_project_data ON produto_eventos(project_id, data);
--
-- -- Links fixos do cabeçalho (só os que existem aparecem). Sempre https://.
-- CREATE TABLE IF NOT EXISTS produto_links (
--     id          uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
--     project_id  uuid        NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
--     tipo        text        NOT NULL CHECK (tipo IN ('figjam', 'prototipo', 'business_case', 'drive')),
--     url         text        NOT NULL CHECK (url LIKE 'https://%' AND char_length(url) <= 2000),
--     created_at  timestamptz NOT NULL DEFAULT now(),
--     UNIQUE (project_id, tipo)
-- );
--
-- -- Combinados com o cliente (canal, horários, aceite, entrevistas...).
-- CREATE TABLE IF NOT EXISTS produto_combinados (
--     id          uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
--     project_id  uuid        NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
--     titulo      text        NOT NULL CHECK (char_length(titulo) BETWEEN 1 AND 120),
--     texto       text,
--     ordem       int         NOT NULL DEFAULT 0,
--     created_at  timestamptz NOT NULL DEFAULT now()
-- );
-- CREATE INDEX IF NOT EXISTS idx_produto_combinados_project ON produto_combinados(project_id, ordem);
--
-- -- Aba Tecnologias de Produto: ecossistema digital do cliente (não a stack do CITi).
-- CREATE TABLE IF NOT EXISTS produto_sistemas (
--     id            uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
--     project_id    uuid        NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
--     nome          text        NOT NULL CHECK (char_length(nome) BETWEEN 1 AND 160),
--     o_que_se_sabe text,
--     situacao      text,
--     situacao_tom  text        CHECK (situacao_tom IS NULL OR situacao_tom IN ('and', 'ok', 'cli', 'ni')),
--     produto_stack text,
--     ordem         int         NOT NULL DEFAULT 0,
--     created_at    timestamptz NOT NULL DEFAULT now()
-- );
-- CREATE INDEX IF NOT EXISTS idx_produto_sistemas_project ON produto_sistemas(project_id, ordem);
--
-- -- Itens manuais do "Precisa de atenção" (atrasadas, travadas e sem dono saem sozinhos das tasks).
-- CREATE TABLE IF NOT EXISTS produto_atencao (
--     id            uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
--     project_id    uuid        NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
--     tipo          text        NOT NULL CHECK (tipo IN ('cli', 'ent', 'risco')),
--     titulo        text        NOT NULL CHECK (char_length(titulo) BETWEEN 1 AND 200),
--     detalhe       text,
--     resolvido_em  timestamptz,
--     created_at    timestamptz NOT NULL DEFAULT now()
-- );
-- CREATE INDEX IF NOT EXISTS idx_produto_atencao_project ON produto_atencao(project_id);
--
-- ALTER TABLE produto_projetos ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE produto_sprints ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE produto_sprint_checklist ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE produto_entregaveis ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE produto_tasks ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE task_responsaveis ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE produto_eventos ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE produto_links ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE produto_combinados ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE produto_sistemas ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE produto_atencao ENABLE ROW LEVEL SECURITY;
--
-- Conferir (logo depois de rodar, tudo 0 e a função existe):
-- SELECT (SELECT count(*) FROM produto_projetos) AS projetos, (SELECT count(*) FROM produto_sprints) AS sprints,
--        (SELECT count(*) FROM task_responsaveis) AS responsaveis, (SELECT count(*) FROM produto_eventos) AS eventos,
--        to_regprocedure('produto_definir_responsaveis(uuid, uuid[])') AS funcao;
--
-- Rollback (apaga só o que é de Produto). Antes, confira se alguma sprint de Produto já foi
-- fechada com pontos divididos: essas linhas de pontuacao_operacional_sprint ficam como estão.
-- Sem task_responsaveis, a pontuação volta a usar só tasks.operacional_id.
-- DROP FUNCTION IF EXISTS produto_definir_responsaveis(uuid, uuid[]);
-- DROP TABLE IF EXISTS produto_atencao;
-- DROP TABLE IF EXISTS produto_sistemas;
-- DROP TABLE IF EXISTS produto_combinados;
-- DROP TABLE IF EXISTS produto_links;
-- DROP TABLE IF EXISTS produto_eventos;
-- DROP TABLE IF EXISTS task_responsaveis;
-- DROP TABLE IF EXISTS produto_tasks;
-- DROP TABLE IF EXISTS produto_entregaveis;
-- DROP TABLE IF EXISTS produto_sprint_checklist;
-- DROP TABLE IF EXISTS produto_sprints;
-- DROP TABLE IF EXISTS produto_projetos;

-- ===== v31 — Decisor separado dos pontos focais em Produto (2026-12-22) =====
-- O cabeçalho do projeto de Produto mostra "Decisor" (quem aprova) e "Pontos focais"
-- (quem participa das entrevistas e do dia a dia) separados. Aditiva e idempotente.
-- Sem ela, o DocuData segue funcionando: o decisor aparece como "[a preencher]" e
-- salvar o decisor responde que o campo ainda não está ativado.
--
-- Preflight (somente leitura): a 1ª deve voltar o nome da tabela (v30 aplicada) e a 2ª, 0.
-- SELECT to_regclass('public.produto_projetos');
-- SELECT count(*) FROM information_schema.columns
--  WHERE table_schema = 'public' AND table_name = 'produto_projetos' AND column_name = 'decisor';
--
-- ALTER TABLE produto_projetos
--     ADD COLUMN IF NOT EXISTS decisor text CHECK (decisor IS NULL OR char_length(decisor) <= 200);
--
-- Conferir (deve voltar 1):
-- SELECT count(*) FROM information_schema.columns
--  WHERE table_schema = 'public' AND table_name = 'produto_projetos' AND column_name = 'decisor';
--
-- Rollback: ALTER TABLE produto_projetos DROP COLUMN IF EXISTS decisor;

-- ===== v32 — Checklist nos itens do Meu backlog (2026-12-26) =====
-- Rodar à mão no SQL Editor do Supabase. Requer a v18. Aditiva e idempotente.
-- Mesmo formato do checklist das tasks: [{"texto": "...", "done": false}].
-- Itens que já existem ficam com lista vazia; nenhum outro dado muda.
-- Sem ela o Meu backlog funciona como antes; só salvar checklist responde 503.
--
-- Preflight (somente leitura): a 1ª deve voltar o nome da tabela (v18 aplicada) e a 2ª, 0.
-- SELECT to_regclass('public.backlog_pessoal');
-- SELECT count(*) FROM information_schema.columns
--  WHERE table_schema = 'public' AND table_name = 'backlog_pessoal' AND column_name = 'checklist';
--
-- ALTER TABLE backlog_pessoal ADD COLUMN IF NOT EXISTS checklist jsonb NOT NULL DEFAULT '[]';
--
-- Conferir (deve voltar jsonb | NO):
-- SELECT data_type, is_nullable FROM information_schema.columns
--  WHERE table_schema = 'public' AND table_name = 'backlog_pessoal' AND column_name = 'checklist';
--
-- Rollback (apaga os checklists salvos): ALTER TABLE backlog_pessoal DROP COLUMN IF EXISTS checklist;

-- ===== v33 — Links do Onboarding: PRD, Discovery e projeto do Claude (2026-12-26) =====
-- Rodar à mão no SQL Editor do Supabase. Requer a v30. Idempotente; nenhuma linha muda.
-- Só amplia a lista de tipos aceitos em produto_links. Os links são do projeto, então
-- continuam nele quando passa de Produto para Tech, na aba Onboarding.
-- Sem ela a aba abre e os tipos antigos funcionam; salvar um dos três novos responde 503.
-- Se voltar o backend para antes desta entrega, rode também o DELETE do rollback: o código
-- antigo não conhece os tipos novos e a tela de Produto do projeto deixa de carregar.
--
-- Preflight (somente leitura): a 1ª deve voltar o nome da tabela (v30 aplicada); a 2ª, só
-- figjam, prototipo, business_case e drive (ou nenhuma linha).
-- SELECT to_regclass('public.produto_links');
-- SELECT tipo, count(*) FROM produto_links GROUP BY tipo;
--
-- ALTER TABLE produto_links
--     DROP CONSTRAINT IF EXISTS produto_links_tipo_check,
--     ADD CONSTRAINT produto_links_tipo_check CHECK (tipo IN
--         ('prd', 'discovery', 'figjam', 'prototipo', 'business_case', 'drive', 'claude'));
--
-- Conferir (a definição deve citar os sete tipos):
-- SELECT pg_get_constraintdef(oid) FROM pg_constraint
--  WHERE conrelid = 'public.produto_links'::regclass AND conname = 'produto_links_tipo_check';
--
-- Rollback (apaga os links dos três tipos novos; copie-os antes):
-- DELETE FROM produto_links WHERE tipo IN ('prd', 'discovery', 'claude');
-- ALTER TABLE produto_links
--     DROP CONSTRAINT IF EXISTS produto_links_tipo_check,
--     ADD CONSTRAINT produto_links_tipo_check CHECK (tipo IN ('figjam', 'prototipo', 'business_case', 'drive'));

-- ===== v34 — Google Calendar por pessoa na aba Agenda (2026-12-26) =====
-- Rodar à mão no SQL Editor do Supabase. Aditiva e idempotente; nenhum dado existente muda.
-- Guarda só a conexão de cada pessoa (e-mail do Google e a chave de acesso, criptografada com
-- DOCUDATA_SECRETS_KEY). Os compromissos não ficam aqui: são lidos do Google a cada abertura.
-- Sem ela a aba Agenda abre sem o Google, e conectar a conta responde 503.
--
-- Preflight (somente leitura): a 1ª deve voltar pessoa e a 2ª, vazio.
-- SELECT to_regclass('public.pessoa');
-- SELECT to_regclass('public.google_agenda_conexoes');
--
-- CREATE TABLE IF NOT EXISTS google_agenda_conexoes (
--     pessoa_id     uuid        PRIMARY KEY REFERENCES pessoa(id) ON DELETE CASCADE,
--     google_email  text        NOT NULL,
--     token_cifrado text        NOT NULL,
--     conectado_em  timestamptz NOT NULL DEFAULT now(),
--     expirada_em   timestamptz
-- );
-- ALTER TABLE google_agenda_conexoes ENABLE ROW LEVEL SECURITY;
-- REVOKE ALL ON google_agenda_conexoes FROM PUBLIC, anon, authenticated;
--
-- Conferir (deve voltar true):
-- SELECT relrowsecurity FROM pg_class WHERE oid = 'public.google_agenda_conexoes'::regclass;
--
-- Rollback (todos precisam conectar a conta de novo; os eventos no Google não mudam):
-- DROP TABLE IF EXISTS google_agenda_conexoes;

-- ===== v35 — Permissão para mostrar a agenda do Google à equipe (2026-12-26) =====
-- Rodar à mão no SQL Editor do Supabase, depois da v34. Aditiva e idempotente.
-- Conectar a conta (no Perfil) não mostra nada a ninguém: a agenda só aparece para os colegas
-- depois que a pessoa permite. Vazio = não permitiu; quem conectou antes precisa permitir.
-- Sem ela, a Agenda abre sem o Google, e conectar a conta responde 503.
--
-- Preflight (somente leitura): a 1ª deve voltar google_agenda_conexoes e a 2ª, vazio.
-- SELECT to_regclass('public.google_agenda_conexoes');
-- SELECT column_name FROM information_schema.columns WHERE table_name = 'google_agenda_conexoes' AND column_name = 'agenda_liberada_em';
--
-- ALTER TABLE google_agenda_conexoes ADD COLUMN IF NOT EXISTS agenda_liberada_em timestamptz;
--
-- Conferir (deve voltar timestamp with time zone):
-- SELECT data_type FROM information_schema.columns WHERE table_name = 'google_agenda_conexoes' AND column_name = 'agenda_liberada_em';
--
-- Rollback (apaga as permissões dadas; as contas continuam conectadas):
-- ALTER TABLE google_agenda_conexoes DROP COLUMN IF EXISTS agenda_liberada_em;

-- ===== v36 — Meu backlog fechado para as chaves públicas (2026-12-26) =====
-- Rodar à mão no SQL Editor do Supabase. Requer a v18. Idempotente; nenhuma linha muda.
-- Sem ela, a página funciona igual, mas quem tiver a chave anon do projeto lê o backlog de todos.
-- O backend usa a service_role, que não é afetada.
--
-- Preflight (somente leitura): deve voltar backlog_pessoal.
-- SELECT to_regclass('public.backlog_pessoal');
--
-- ALTER TABLE backlog_pessoal ENABLE ROW LEVEL SECURITY;
-- REVOKE ALL ON backlog_pessoal FROM PUBLIC, anon, authenticated;
--
-- Conferir (deve voltar true | false):
-- SELECT relrowsecurity, has_table_privilege('anon', oid, 'select') FROM pg_class WHERE oid = 'public.backlog_pessoal'::regclass;
--
-- Rollback (volta a expor a tabela às chaves públicas):
-- ALTER TABLE backlog_pessoal DISABLE ROW LEVEL SECURITY;
-- GRANT ALL ON backlog_pessoal TO anon, authenticated;

-- ===== v37 — Fecha todas as tabelas para as chaves públicas (2026-12-26) =====
-- Rodar à mão no SQL Editor do Supabase, depois da v36. Idempotente; nenhuma linha muda.
-- Sem ela, quem tiver a chave anon do projeto lê e altera quase tudo, inclusive `pessoa`.
-- O DocuData só usa a service_role, no backend, que ignora a RLS e mantém os acessos dela.
-- Tabela nova: já nasce sem acesso público; ligar a RLS na própria migração.
--
-- Antes de rodar: confirmar que a SUPABASE_SERVICE_KEY do backend é a service_role (ou sb_secret_), e que
-- nenhum outro sistema lê este banco com a chave anon ou com login do Supabase. Se algum ler, ele para.
--
-- Preflight (somente leitura):
-- 1) O que está aberto hoje. Guardar o resultado: é a lista do que o rollback reabriria.
-- SELECT relname, relkind, relrowsecurity FROM pg_class WHERE relnamespace = 'public'::regnamespace
--   AND relkind IN ('r','v','m','p','f') AND (has_table_privilege('anon', oid, 'select') OR has_table_privilege('authenticated', oid, 'select')) ORDER BY 1;
-- 2) Deve voltar vazio. Uma política aqui indica que alguém usa as chaves públicas: investigar antes.
-- SELECT tablename, policyname, roles FROM pg_policies WHERE schemaname = 'public';
-- 3) Deve voltar vazio. Se voltar algo, a service_role perderia acesso: não rodar.
-- SELECT relname FROM pg_class c WHERE relnamespace = 'public'::regnamespace AND relkind IN ('r','v','m','p','f')
--   AND NOT EXISTS (SELECT 1 FROM aclexplode(c.relacl) a WHERE a.grantee = 'service_role'::regrole AND a.privilege_type = 'SELECT');
--
-- BEGIN;
-- SET LOCAL lock_timeout = '5s';
-- ALTER TABLE IF EXISTS audit_log ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE IF EXISTS avaliacoes_gerente ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE IF EXISTS avaliacoes_gerente_edicoes ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE IF EXISTS baseline_evolucao ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE IF EXISTS boletins_aceite ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE IF EXISTS classificador_parametros ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE IF EXISTS classificador_parametros_hist ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE IF EXISTS commit_qualidade ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE IF EXISTS configuracao_historico ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE IF EXISTS eventos_pontuacao_tardios ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE IF EXISTS execucoes_aceite ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE IF EXISTS funcionalidades ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE IF EXISTS generated_docs ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE IF EXISTS github_connection_sessions ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE IF EXISTS github_webhook_deliveries ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE IF EXISTS ingestions ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE IF EXISTS migracoes_modo ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE IF EXISTS operacionais ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE IF EXISTS pesos_arquetipo ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE IF EXISTS pessoa ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE IF EXISTS planning_rascunhos ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE IF EXISTS pontuacao_eventos ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE IF EXISTS pontuacao_operacional_sprint ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE IF EXISTS project_repositories ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE IF EXISTS projects ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE IF EXISTS projects_subarea_backup_v22 ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE IF EXISTS projeto_encaminhamentos ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE IF EXISTS projeto_gerentes ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE IF EXISTS propostas_melhoria ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE IF EXISTS revisoes_diarias ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE IF EXISTS solicitacoes_task ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE IF EXISTS sprint_funcionalidades ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE IF EXISTS sprint_meta_eventos ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE IF EXISTS sprint_meta_funcionalidades ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE IF EXISTS sprint_notifications ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE IF EXISTS sprints ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE IF EXISTS task_aprendizado ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE IF EXISTS task_classificacoes ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE IF EXISTS task_embeddings ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE IF EXISTS task_reaberturas ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE IF EXISTS task_sugestoes ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE IF EXISTS task_transicoes ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE IF EXISTS task_travamentos ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE IF EXISTS tasks ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE IF EXISTS transicoes_status ENABLE ROW LEVEL SECURITY;
-- REVOKE ALL ON ALL TABLES IN SCHEMA public FROM PUBLIC, anon, authenticated;
-- REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM PUBLIC, anon, authenticated;
-- REVOKE ALL ON FUNCTION buscar_tasks_parecidas(vector, integer) FROM PUBLIC, anon, authenticated;
-- ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON TABLES FROM anon, authenticated;
-- ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON SEQUENCES FROM anon, authenticated;
-- COMMIT;
--
-- Conferir (as duas devem voltar vazio; a 1ª também mostra tabela que existe só na produção e ficou sem RLS):
-- SELECT relname FROM pg_class WHERE relnamespace = 'public'::regnamespace AND relkind IN ('r','p') AND NOT relrowsecurity;
-- SELECT relname FROM pg_class WHERE relnamespace = 'public'::regnamespace AND relkind IN ('r','v','m','p','f')
--   AND (has_table_privilege('anon', oid, 'select') OR has_table_privilege('authenticated', oid, 'select') OR NOT has_table_privilege('service_role', oid, 'select'));
-- Depois, entrar no DocuData e abrir um projeto.
--
-- Rollback, só para a tabela que outro sistema precisar (volta a expô-la):
-- ALTER TABLE <tabela> DISABLE ROW LEVEL SECURITY;
-- GRANT SELECT ON <tabela> TO anon;

-- ===== v38 — Tech lead e builder experiente no squad (2026-12-27) =====
-- Rodar à mão no SQL Editor do Supabase. Aditiva e idempotente; ninguém começa marcado.
-- O gerente marca a função no squad do projeto, e ela aparece como medalha no perfil da pessoa.
-- Sem ela, o perfil funciona sem essas duas medalhas, e marcar a função responde 503.
-- A passagem de Produto para Tech é gravada em `projeto_encaminhamentos`, da v8: conferir se ela existe.
-- Sem a tabela da v8, a troca de área funciona, mas as medalhas de Tech e Produto não a enxergam.
--
-- Preflight (somente leitura): a 1ª deve voltar projeto_encaminhamentos e a 2ª, vazio.
-- SELECT to_regclass('public.projeto_encaminhamentos');
-- SELECT column_name FROM information_schema.columns WHERE table_name = 'operacionais' AND column_name IN ('tech_lead', 'builder_experiente');
--
-- ALTER TABLE operacionais ADD COLUMN IF NOT EXISTS tech_lead boolean NOT NULL DEFAULT false;
-- ALTER TABLE operacionais ADD COLUMN IF NOT EXISTS builder_experiente boolean NOT NULL DEFAULT false;
--
-- Conferir (deve voltar duas linhas):
-- SELECT column_name FROM information_schema.columns WHERE table_name = 'operacionais' AND column_name IN ('tech_lead', 'builder_experiente');
--
-- Rollback (apaga as marcações feitas):
-- ALTER TABLE operacionais DROP COLUMN IF EXISTS tech_lead, DROP COLUMN IF EXISTS builder_experiente;

-- ===== v39 — Conquistas que a pessoa já viu (2026-12-27) =====
-- Rodar à mão no SQL Editor do Supabase, antes de publicar o código. Aditiva e idempotente.
-- Cada linha é um aviso de conquista já mostrado, para ele aparecer uma única vez por pessoa. A `chave` leva o projeto
-- (`projeto-finalizado:<id>`) ou o nível (`task-limpa-30`) quando a peça conta por projeto ou por nível.
-- `conquistas_iniciadas_em` fica vazia para quem já tem conta: no primeiro acesso, o servidor marca como visto tudo o que
-- a pessoa já ganhou e preenche a data. Conta criada depois já nasce com a data e recebe todos os avisos.
-- Sem ela, o perfil funciona e nenhum aviso aparece.
--
-- Preflight (somente leitura): deve voltar nulo e depois vazio.
-- SELECT to_regclass('public.conquistas_vistas');
-- SELECT column_name FROM information_schema.columns WHERE table_name = 'pessoa' AND column_name = 'conquistas_iniciadas_em';
--
-- CREATE TABLE IF NOT EXISTS conquistas_vistas (
--     pessoa_id  uuid        NOT NULL REFERENCES pessoa(id) ON DELETE CASCADE,
--     chave      text        NOT NULL,
--     vista_em   timestamptz NOT NULL DEFAULT now(),
--     PRIMARY KEY (pessoa_id, chave)
-- );
-- ALTER TABLE conquistas_vistas ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE pessoa ADD COLUMN IF NOT EXISTS conquistas_iniciadas_em timestamptz;
-- ALTER TABLE pessoa ALTER COLUMN conquistas_iniciadas_em SET DEFAULT now();
--
-- Conferir (todas as contas atuais vazias: os dois números devem ser iguais):
-- SELECT count(*), count(*) FILTER (WHERE conquistas_iniciadas_em IS NULL) FROM pessoa;
--
-- Rollback (apaga o registro do que já foi visto; ao refazer, todos recomeçam sem avisos antigos):
-- DROP TABLE IF EXISTS conquistas_vistas;
-- ALTER TABLE pessoa DROP COLUMN IF EXISTS conquistas_iniciadas_em;

-- ===== v40 — CTO, COO e Operações: perfis que só acompanham (2026-12-27) =====
-- Rodar à mão no SQL Editor do Supabase, antes de publicar o código. Aditiva e idempotente.
-- Os cargos `cto`, `coo` e `operacoes` leem e não alteram projeto. `operacoes_projetos` guarda o que cada pessoa de
-- Operações acompanha; ela nunca vira linha em `operacionais`.
-- Sem ela, o que existe hoje funciona; a aba Operações e a troca para um cargo novo respondem 503.
--
-- Preflight (somente leitura): deve voltar nulo e depois a regra com os quatro cargos atuais.
-- SELECT to_regclass('public.operacoes_projetos');
-- SELECT pg_get_constraintdef(oid) FROM pg_constraint WHERE conname = 'pessoa_cargo_check';
--
-- BEGIN;
-- ALTER TABLE pessoa DROP CONSTRAINT IF EXISTS pessoa_cargo_check;
-- ALTER TABLE pessoa ADD CONSTRAINT pessoa_cargo_check
--     CHECK (cargo IN ('owner','lider','gerente','operacional','cto','coo','operacoes'));
-- CREATE TABLE IF NOT EXISTS operacoes_projetos (
--     pessoa_id   uuid        NOT NULL REFERENCES pessoa(id) ON DELETE CASCADE,
--     project_id  uuid        NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
--     criado_por  uuid        REFERENCES pessoa(id) ON DELETE SET NULL,
--     criado_em   timestamptz NOT NULL DEFAULT now(),
--     PRIMARY KEY (pessoa_id, project_id)
-- );
-- CREATE INDEX IF NOT EXISTS idx_operacoes_projetos_projeto ON operacoes_projetos (project_id);
-- ALTER TABLE operacoes_projetos ENABLE ROW LEVEL SECURITY;
-- REVOKE ALL ON TABLE operacoes_projetos FROM PUBLIC, anon, authenticated;
-- COMMIT;
--
-- Conferir (a regra com sete cargos e a tabela vazia):
-- SELECT pg_get_constraintdef(oid) FROM pg_constraint WHERE conname = 'pessoa_cargo_check';
-- SELECT count(*) FROM operacoes_projetos;
--
-- Rollback. ATENÇÃO: quem estiver como CTO, COO ou Operações vira `operacional` (perde o acesso de acompanhamento) e os
-- projetos liberados a Operações são apagados. Anote antes: SELECT email, cargo FROM pessoa WHERE cargo IN ('cto','coo','operacoes');
-- BEGIN;
-- UPDATE pessoa SET cargo = 'operacional' WHERE cargo IN ('cto','coo','operacoes');
-- ALTER TABLE pessoa DROP CONSTRAINT IF EXISTS pessoa_cargo_check;
-- ALTER TABLE pessoa ADD CONSTRAINT pessoa_cargo_check CHECK (cargo IN ('owner','lider','gerente','operacional'));
-- DROP TABLE IF EXISTS operacoes_projetos;
-- COMMIT;

-- ===== v41 — Pedido de salas (2026-12-27) =====
-- Rodar à mão no SQL Editor do Supabase, antes de publicar o código. Aditiva e idempotente.
-- Cada linha é um pedido de sala de um projeto de Tech ou Produto: gerente do projeto, depois CTO ou COO.
-- Os horários são `timestamp` sem fuso, em horário de Brasília.
-- Sem ela, o que existe hoje funciona; a tela Salas responde 503.
--
-- Preflight (somente leitura): deve voltar nulo.
-- SELECT to_regclass('public.pedidos_sala');
--
-- BEGIN;
-- CREATE TABLE IF NOT EXISTS pedidos_sala (
--     id              uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
--     project_id      uuid        NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
--     solicitante_id  uuid        NOT NULL REFERENCES pessoa(id) ON DELETE CASCADE,
--     titulo          text        NOT NULL,
--     descricao       text        NOT NULL,
--     inicio          timestamp   NOT NULL,
--     fim             timestamp   NOT NULL,
--     alt_inicio      timestamp,
--     alt_fim         timestamp,
--     urgente         boolean     NOT NULL DEFAULT false,
--     status          text        NOT NULL
--                     CHECK (status IN ('aguardando_gerente','aguardando_diretoria','recusado','aprovado')),
--     gerente_id      uuid        REFERENCES pessoa(id) ON DELETE SET NULL,
--     gerente_em      timestamptz,
--     diretoria_id    uuid        REFERENCES pessoa(id) ON DELETE SET NULL,
--     diretoria_em    timestamptz,
--     motivo_recusa   text,
--     sala            text,
--     sala_inicio     timestamp,
--     sala_fim        timestamp,
--     na_agenda       boolean,
--     criado_em       timestamptz NOT NULL DEFAULT now(),
--     CONSTRAINT pedidos_sala_periodo_check CHECK (fim > inicio),
--     CONSTRAINT pedidos_sala_alternativo_check CHECK (
--         (alt_inicio IS NULL AND alt_fim IS NULL)
--         OR (alt_inicio IS NOT NULL AND alt_fim IS NOT NULL AND alt_fim > alt_inicio)),
--     CONSTRAINT pedidos_sala_reserva_check CHECK (
--         (sala_inicio IS NULL AND sala_fim IS NULL)
--         OR (sala_inicio IS NOT NULL AND sala_fim IS NOT NULL AND sala_fim > sala_inicio)),
--     CONSTRAINT pedidos_sala_aprovado_check CHECK (
--         status <> 'aprovado' OR (sala IS NOT NULL AND sala_inicio IS NOT NULL AND sala_fim IS NOT NULL)),
--     CONSTRAINT pedidos_sala_recusado_check CHECK (status <> 'recusado' OR motivo_recusa IS NOT NULL)
-- );
-- CREATE INDEX IF NOT EXISTS idx_pedidos_sala_status ON pedidos_sala (status);
-- CREATE INDEX IF NOT EXISTS idx_pedidos_sala_projeto ON pedidos_sala (project_id);
-- CREATE INDEX IF NOT EXISTS idx_pedidos_sala_solicitante ON pedidos_sala (solicitante_id);
-- ALTER TABLE pedidos_sala ENABLE ROW LEVEL SECURITY;
-- REVOKE ALL ON TABLE pedidos_sala FROM PUBLIC, anon, authenticated;
-- COMMIT;
--
-- Conferir (a tabela vazia e a RLS ligada):
-- SELECT count(*) FROM pedidos_sala;
-- SELECT relrowsecurity FROM pg_class WHERE oid = 'public.pedidos_sala'::regclass;
--
-- Rollback. ATENÇÃO: apaga todos os pedidos e reservas registrados. Os compromissos já criados no Google ficam.
-- DROP TABLE IF EXISTS pedidos_sala;

-- ===== v42 — Salas: projeto opcional, cancelamento e uma reserva por sala (2026-12-27) =====
-- Rodar à mão no SQL Editor do Supabase, depois da v41 e antes de publicar o código. Idempotente.
-- O pedido pode não ter projeto; quem pediu pode cancelar; o banco impede duas reservas aprovadas
-- da mesma sala em horários que se cruzam (encostar não conta).
-- Sem ela, a tela Salas responde 503; o resto funciona.
--
-- Preflight (somente leitura): pares aprovados em choque. Deve voltar zero linhas.
-- Se voltar algum, troque a sala ou o horário de um dos dois antes de continuar.
-- WITH a AS (
--     SELECT id, sala, sala_inicio, sala_fim,
--            translate(lower(btrim(regexp_replace(sala, '\s+', ' ', 'g'))),
--                      'áàâãäéèêëíìîïóòôõöúùûüçñ', 'aaaaaeeeeiiiiooooouuuucn') AS chave
--     FROM pedidos_sala WHERE status = 'aprovado'
-- )
-- SELECT x.id, y.id, x.sala, x.sala_inicio, x.sala_fim, y.sala_inicio, y.sala_fim
-- FROM a x JOIN a y ON x.chave = y.chave AND x.id < y.id
--     AND x.sala_inicio < y.sala_fim AND x.sala_fim > y.sala_inicio;
--
-- BEGIN;
-- CREATE EXTENSION IF NOT EXISTS btree_gist WITH SCHEMA extensions;
-- ALTER TABLE pedidos_sala ALTER COLUMN project_id DROP NOT NULL;
-- ALTER TABLE pedidos_sala ADD COLUMN IF NOT EXISTS cancelado_em timestamptz;
-- ALTER TABLE pedidos_sala ADD COLUMN IF NOT EXISTS evento_id text;
-- ALTER TABLE pedidos_sala ADD COLUMN IF NOT EXISTS sala_chave text;
-- ALTER TABLE pedidos_sala DROP CONSTRAINT IF EXISTS pedidos_sala_status_check;
-- ALTER TABLE pedidos_sala ADD CONSTRAINT pedidos_sala_status_check
--     CHECK (status IN ('aguardando_gerente','aguardando_diretoria','recusado','aprovado','cancelado'));
-- UPDATE pedidos_sala
--     SET sala_chave = translate(lower(btrim(regexp_replace(sala, '\s+', ' ', 'g'))),
--                                'áàâãäéèêëíìîïóòôõöúùûüçñ', 'aaaaaeeeeiiiiooooouuuucn')
--     WHERE status = 'aprovado' AND sala_chave IS NULL;
-- ALTER TABLE pedidos_sala DROP CONSTRAINT IF EXISTS pedidos_sala_chave_check;
-- ALTER TABLE pedidos_sala ADD CONSTRAINT pedidos_sala_chave_check
--     CHECK (status <> 'aprovado' OR sala_chave IS NOT NULL);
-- ALTER TABLE pedidos_sala DROP CONSTRAINT IF EXISTS pedidos_sala_sem_choque;
-- ALTER TABLE pedidos_sala ADD CONSTRAINT pedidos_sala_sem_choque
--     EXCLUDE USING gist (sala_chave WITH =, tsrange(sala_inicio, sala_fim) WITH &&)
--     WHERE (status = 'aprovado');
-- COMMIT;
--
-- Conferir (devem aparecer as três restrições e project_id aceitando nulo):
-- SELECT conname FROM pg_constraint WHERE conrelid = 'public.pedidos_sala'::regclass
--     AND conname IN ('pedidos_sala_status_check','pedidos_sala_chave_check','pedidos_sala_sem_choque');
-- SELECT is_nullable FROM information_schema.columns
--     WHERE table_name = 'pedidos_sala' AND column_name = 'project_id';
--
-- Rollback. ATENÇÃO: não há como voltar o NOT NULL com pedidos sem projeto nem a situação antiga com
-- pedidos cancelados, então os dois são APAGADOS. Também se perdem os identificadores dos eventos do
-- Google. Volte o código junto. A extensão btree_gist fica instalada.
-- BEGIN;
-- DELETE FROM pedidos_sala WHERE project_id IS NULL OR status = 'cancelado';
-- ALTER TABLE pedidos_sala DROP CONSTRAINT IF EXISTS pedidos_sala_sem_choque;
-- ALTER TABLE pedidos_sala DROP CONSTRAINT IF EXISTS pedidos_sala_chave_check;
-- ALTER TABLE pedidos_sala DROP CONSTRAINT IF EXISTS pedidos_sala_status_check;
-- ALTER TABLE pedidos_sala ADD CONSTRAINT pedidos_sala_status_check
--     CHECK (status IN ('aguardando_gerente','aguardando_diretoria','recusado','aprovado'));
-- ALTER TABLE pedidos_sala ALTER COLUMN project_id SET NOT NULL;
-- ALTER TABLE pedidos_sala DROP COLUMN IF EXISTS sala_chave;
-- ALTER TABLE pedidos_sala DROP COLUMN IF EXISTS evento_id;
-- ALTER TABLE pedidos_sala DROP COLUMN IF EXISTS cancelado_em;
-- COMMIT;

-- ===== v43 — Contrato e PRD do projeto e origem das funcionalidades (2026-12-31) =====
-- Rodar à mão no SQL Editor do Supabase, antes de publicar o código. Aditiva e idempotente.
-- Guarda os arquivos de contrato e PRD com histórico de versões. `project_id` nulo é rascunho: o arquivo sobe antes
-- de o projeto existir e a função liga os dois. `texto` é o texto extraído, sem segredos conhecidos (nulo em PDF
-- escaneado). `funcionalidades.origem` nula significa desconhecida: as linhas antigas não são preenchidas.
-- O bucket `projeto-contratos` (privado) é criado pelo backend no primeiro envio.
-- Sem ela, o que existe hoje funciona; as rotas de contrato e PRD e a criação pelo formulário novo respondem 503.
--
-- Preflight (somente leitura): deve voltar nulo, nulo e zero linhas.
-- SELECT to_regclass('public.projeto_documentos_contrato'), to_regproc('public.vincular_documentos_contrato');
-- SELECT column_name FROM information_schema.columns
--     WHERE table_schema = 'public' AND table_name = 'funcionalidades' AND column_name IN ('origem','origem_documento_id');
--
-- BEGIN;
-- CREATE TABLE IF NOT EXISTS projeto_documentos_contrato (
--     id               uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
--     project_id       uuid        REFERENCES projects(id) ON DELETE CASCADE,
--     tipo             text        NOT NULL CHECK (tipo IN ('contrato','prd')),
--     nome_original    text        NOT NULL,
--     extensao         text        NOT NULL CHECK (extensao IN ('pdf','docx','txt','md')),
--     tamanho          integer     NOT NULL,
--     caminho          text        NOT NULL,
--     sha256           text        NOT NULL,
--     texto            text,
--     atual            boolean     NOT NULL DEFAULT false,
--     substituido_por  uuid        REFERENCES projeto_documentos_contrato(id) ON DELETE SET NULL,
--     criado_por       uuid        REFERENCES pessoa(id) ON DELETE SET NULL,
--     created_at       timestamptz NOT NULL DEFAULT now(),
--     CONSTRAINT projeto_documentos_contrato_rascunho_check CHECK (project_id IS NOT NULL OR NOT atual)
-- );
-- CREATE UNIQUE INDEX IF NOT EXISTS uq_projeto_documentos_contrato_atual
--     ON projeto_documentos_contrato (project_id, tipo) WHERE atual;
-- CREATE INDEX IF NOT EXISTS idx_projeto_documentos_contrato_projeto
--     ON projeto_documentos_contrato (project_id, created_at DESC);
-- ALTER TABLE projeto_documentos_contrato ENABLE ROW LEVEL SECURITY;
-- REVOKE ALL ON TABLE projeto_documentos_contrato FROM PUBLIC, anon, authenticated;
-- ALTER TABLE funcionalidades ADD COLUMN IF NOT EXISTS origem text
--     CHECK (origem IS NULL OR origem IN ('importada_contrato','manual'));
-- ALTER TABLE funcionalidades ADD COLUMN IF NOT EXISTS origem_documento_id uuid
--     REFERENCES projeto_documentos_contrato(id) ON DELETE SET NULL;
-- CREATE OR REPLACE FUNCTION vincular_documentos_contrato(
--   p_project_id uuid, p_doc_ids uuid[], p_pessoa_id uuid
-- ) RETURNS int
-- LANGUAGE plpgsql AS $$
-- DECLARE v_doc record; v_total int := 0;
-- BEGIN
--   PERFORM 1 FROM projects WHERE id = p_project_id FOR UPDATE;
--   IF NOT FOUND THEN RAISE EXCEPTION 'projeto_inexistente'; END IF;
--   FOR v_doc IN
--     SELECT id, tipo FROM projeto_documentos_contrato
--     WHERE id = ANY(p_doc_ids) AND project_id IS NULL AND criado_por = p_pessoa_id
--     FOR UPDATE
--   LOOP
--     UPDATE projeto_documentos_contrato SET atual = false, substituido_por = v_doc.id
--       WHERE project_id = p_project_id AND tipo = v_doc.tipo AND atual;
--     UPDATE projeto_documentos_contrato SET project_id = p_project_id, atual = true, created_at = now()
--       WHERE id = v_doc.id;
--     v_total := v_total + 1;
--   END LOOP;
--   IF v_total <> cardinality(p_doc_ids) THEN RAISE EXCEPTION 'rascunho_indisponivel'; END IF;
--   RETURN v_total;
-- END $$;
-- Só o backend (service role) chama a função:
-- REVOKE EXECUTE ON FUNCTION vincular_documentos_contrato(uuid, uuid[], uuid) FROM PUBLIC, anon, authenticated;
-- GRANT EXECUTE ON FUNCTION vincular_documentos_contrato(uuid, uuid[], uuid) TO service_role;
-- NOTIFY pgrst, 'reload schema';
-- COMMIT;
--
-- Conferir (tabela vazia, RLS ligada e todas as funcionalidades antigas sem origem):
-- SELECT count(*) FROM projeto_documentos_contrato;
-- SELECT relrowsecurity FROM pg_class WHERE oid = 'public.projeto_documentos_contrato'::regclass;
-- SELECT count(*), count(*) FILTER (WHERE origem IS NULL) FROM funcionalidades;
--
-- Rollback. ATENÇÃO: apaga o registro e o texto de todos os contratos e PRDs e a origem das funcionalidades. Volte o
-- código antes. Os arquivos continuam no bucket `projeto-contratos`: baixe o que precisar e apague pelo painel.
-- BEGIN;
-- DROP FUNCTION IF EXISTS vincular_documentos_contrato(uuid, uuid[], uuid);
-- ALTER TABLE funcionalidades DROP COLUMN IF EXISTS origem_documento_id;
-- ALTER TABLE funcionalidades DROP COLUMN IF EXISTS origem;
-- DROP TABLE IF EXISTS projeto_documentos_contrato;
-- ===== v44 — Ritos dos projetos de Tech pela agenda (2026-12-31) =====
-- Rodar à mão no SQL Editor do Supabase, antes de publicar o código. Aditiva e idempotente. Não depende da v43.
-- Guarda só as reuniões do projeto lidas do Google Calendar (com a marca do DocuData ou o código no título) e o
-- registro que o gerente faz de cada uma, e o relatório que ele escreve por sprint (`sprint_relatorios`: a sprint e
-- cada pessoa). `codigo_agenda` é o código do título, como em "[VENDAS] Daily".
-- Sem ela, tudo o que existe funciona; as telas de ritos não aparecem e as rotas respondem 503.
--
-- Preflight (somente leitura): deve voltar nulos e zero linhas.
-- SELECT to_regclass('public.projeto_ritos'), to_regclass('public.sprint_relatorios');
-- SELECT column_name FROM information_schema.columns
--     WHERE table_schema = 'public' AND table_name = 'projects' AND column_name = 'codigo_agenda';
--
-- BEGIN;
-- CREATE TABLE IF NOT EXISTS projeto_ritos (
--     id               uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
--     project_id       uuid        NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
--     chave            text        NOT NULL,
--     serie            text,
--     titulo           text        NOT NULL,
--     tipo             text        NOT NULL DEFAULT 'outro'
--         CHECK (tipo IN ('planning','review','working_day','cliente','daily','outro')),
--     tipo_manual      boolean     NOT NULL DEFAULT false,
--     inicio           timestamptz NOT NULL,
--     fim              timestamptz NOT NULL,
--     dia_inteiro      boolean     NOT NULL DEFAULT false,
--     online           boolean     NOT NULL DEFAULT false,
--     cancelado        boolean     NOT NULL DEFAULT false,
--     situacao         text        CHECK (situacao IS NULL OR situacao IN ('online','presencial','nao_aconteceu')),
--     registro         text,
--     sem_transcricao  boolean     NOT NULL DEFAULT false,
--     ingestion_id     uuid        REFERENCES ingestions(id) ON DELETE SET NULL,
--     registrado_por   uuid        REFERENCES pessoa(id) ON DELETE SET NULL,
--     registrado_em    timestamptz,
--     avisos           smallint    NOT NULL DEFAULT 0,
--     created_at       timestamptz NOT NULL DEFAULT now(),
--     updated_at       timestamptz NOT NULL DEFAULT now(),
--     UNIQUE (project_id, chave)
-- );
-- ALTER TABLE projeto_ritos ENABLE ROW LEVEL SECURITY;
-- REVOKE ALL ON TABLE projeto_ritos FROM PUBLIC, anon, authenticated;
-- CREATE TABLE IF NOT EXISTS sprint_relatorios (
--     id             uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
--     project_id     uuid        NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
--     sprint_number  integer     NOT NULL,
--     texto          text        NOT NULL DEFAULT '',
--     pessoas        jsonb       NOT NULL DEFAULT '[]'::jsonb,
--     escrito_por    uuid        REFERENCES pessoa(id) ON DELETE SET NULL,
--     created_at     timestamptz NOT NULL DEFAULT now(),
--     updated_at     timestamptz NOT NULL DEFAULT now(),
--     UNIQUE (project_id, sprint_number)
-- );
-- -- O que foi enviado a cada um fica separado do rascunho (texto e pessoas).
-- ALTER TABLE sprint_relatorios ADD COLUMN IF NOT EXISTS lideranca jsonb;
-- ALTER TABLE sprint_relatorios ADD COLUMN IF NOT EXISTS enviado_lideranca_em timestamptz;
-- ALTER TABLE sprint_relatorios ADD COLUMN IF NOT EXISTS operacionais jsonb;
-- ALTER TABLE sprint_relatorios ADD COLUMN IF NOT EXISTS enviado_operacional_em timestamptz;
-- ALTER TABLE sprint_relatorios ENABLE ROW LEVEL SECURITY;
-- REVOKE ALL ON TABLE sprint_relatorios FROM PUBLIC, anon, authenticated;
-- ALTER TABLE projects ADD COLUMN IF NOT EXISTS codigo_agenda text
--     CHECK (codigo_agenda IS NULL OR codigo_agenda ~ '^[A-Z0-9-]{2,20}$');
-- CREATE UNIQUE INDEX IF NOT EXISTS uq_projects_codigo_agenda ON projects (codigo_agenda) WHERE codigo_agenda IS NOT NULL;
-- NOTIFY pgrst, 'reload schema';
-- COMMIT;
--
-- Conferir (duas linhas, as duas com true):
-- SELECT relname, relrowsecurity FROM pg_class WHERE relname IN ('projeto_ritos', 'sprint_relatorios');
--
-- Rollback. ATENÇÃO: apaga o registro de todas as reuniões, os relatórios das sprints e os códigos dos projetos. As atas geradas e os eventos
-- do Google não mudam. Volte o código antes.
-- BEGIN;
-- DROP TABLE IF EXISTS projeto_ritos;
-- DROP TABLE IF EXISTS sprint_relatorios;
-- DROP INDEX IF EXISTS uq_projects_codigo_agenda;
-- ALTER TABLE projects DROP COLUMN IF EXISTS codigo_agenda;
-- COMMIT;

-- ===== v45 — CS: resposta de CSAT/NPS anexada no projeto (2027-01-01) =====
-- Rodar à mão no SQL Editor do Supabase. Só alarga os tipos aceitos em cs_documentos; nenhum dado muda.
-- Sem ela, o resto funciona; anexar "Resposta de CSAT/NPS" responde erro e o arquivo não é guardado.
--
-- Preflight (somente leitura): mostra a regra atual de tipo (deve ter o nome cs_documentos_tipo_check).
-- SELECT conname, pg_get_constraintdef(oid) FROM pg_constraint
--  WHERE conrelid = 'public.cs_documentos'::regclass AND contype = 'c';
--
-- BEGIN;
-- ALTER TABLE cs_documentos DROP CONSTRAINT IF EXISTS cs_documentos_tipo_check;
-- ALTER TABLE cs_documentos ADD CONSTRAINT cs_documentos_tipo_check CHECK (tipo IS NULL OR tipo IN (
--     'onboarding', 'review_cliente', 'homologacao', 'feedback_cs', 'outra',
--     'contrato', 'proposta', 'csat', 'outro'));
-- COMMIT;
--
-- Rollback (só sem nenhum documento 'csat' gravado): recriar a mesma regra sem 'csat'.

-- ===== v46 — Agente da cronologia do CS (2027-01-01) =====
-- Rodar à mão no SQL Editor do Supabase, depois da v45 e antes de publicar o código. Aditiva e idempotente.
-- Guarda o que o agente produz por projeto: a extração de cada documento, os campos do onboarding, os retratos da
-- situação (histórico: nunca editados nem apagados), as perguntas para a Head de CS, o custo de cada chamada ao Gemini
-- e a fila de processamento. O agente só lê as tabelas da operação: nenhuma coluna delas muda.
-- `cs_extracoes.texto` é o texto da transcrição sem segredos conhecidos; nunca sai nas rotas. O contrato e o PRD da
-- criação já têm o texto na v43, então aqui fica nulo.
-- Sem ela, tudo o que existe funciona: as rotas do agente respondem 503 e a tela de CS segue como era.
--
-- Preflight (somente leitura): a primeira deve voltar onze nulos; a segunda, os dois nomes (v43 e v44 aplicadas); a
-- terceira mostra a regra atual de `tipo`; a quarta deve voltar zero linhas (tipos que a regra nova não aceitaria).
-- SELECT to_regclass('public.cs_extracoes'), to_regclass('public.cs_projeto_campos'), to_regclass('public.cs_retratos'),
--        to_regclass('public.cs_perguntas_agente'), to_regclass('public.cs_agente_chamadas'), to_regclass('public.cs_agente_estado'),
--        to_regclass('public.cs_drive_arquivos'), to_regclass('public.projeto_origens'),
--        to_regclass('public.cs_oportunidades'), to_regclass('public.cs_oportunidades_analises'), to_regclass('public.projeto_documentos_dispensados');
-- SELECT to_regclass('public.projeto_documentos_contrato'), to_regclass('public.projeto_ritos');
-- SELECT conname, pg_get_constraintdef(oid) FROM pg_constraint
--     WHERE conrelid = 'public.cs_documentos'::regclass AND contype = 'c';
-- SELECT DISTINCT tipo FROM cs_documentos WHERE tipo IS NOT NULL AND tipo NOT IN
--     ('onboarding','review_cliente','homologacao','feedback_cs','outra','contrato','proposta','prd','repasse_feedback','csat','outro');
--
-- BEGIN;
-- CREATE TABLE IF NOT EXISTS cs_extracoes (
--     id                     uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
--     project_id             uuid        NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
--     origem                 text        NOT NULL CHECK (origem IN ('cs_documento','contrato_projeto','ingestion','discovery_reuniao','task_anexo','drive_arquivo','descricao_projeto')),
--     documento_id           uuid        NOT NULL,
--     -- Repetem documento_id só para o banco apagar a extração (e o texto) junto com o documento.
--     cs_documento_id        uuid        REFERENCES cs_documentos(id) ON DELETE CASCADE,
--     contrato_documento_id  uuid        REFERENCES projeto_documentos_contrato(id) ON DELETE CASCADE,
--     estado                 text        NOT NULL DEFAULT 'processando' CHECK (estado IN ('processando','pronto','falhou','sem_texto')),
--     texto                  text,
--     texto_chars            integer     NOT NULL DEFAULT 0,
--     truncado               boolean     NOT NULL DEFAULT false,
--     extracao               jsonb,
--     extracao_onboarding    jsonb,
--     modelo                 text,
--     input_tokens           integer     NOT NULL DEFAULT 0,
--     output_tokens          integer     NOT NULL DEFAULT 0,
--     cost_usd               numeric(12,6) NOT NULL DEFAULT 0,
--     tentativas             smallint    NOT NULL DEFAULT 0,
--     erro_codigo            text,
--     extraido_em            timestamptz,
--     aviso_sem_texto_em     timestamptz,
--     aviso_sem_texto_para   text,
--     created_at             timestamptz NOT NULL DEFAULT now(),
--     UNIQUE (origem, documento_id)
-- );
-- CREATE INDEX IF NOT EXISTS idx_cs_extracoes_projeto ON cs_extracoes (project_id, created_at DESC);
-- CREATE TABLE IF NOT EXISTS cs_projeto_campos (
--     project_id      uuid        NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
--     campo           text        NOT NULL CHECK (campo IN ('definicao_sucesso','como_medir','cadencia_reunioes')),
--     valor           text,
--     origem          text        NOT NULL DEFAULT 'agente' CHECK (origem IN ('agente','cs')),
--     fonte_tipo      text,
--     fonte_id        uuid,
--     fonte_data      date,
--     atualizado_em   timestamptz NOT NULL DEFAULT now(),
--     atualizado_por  uuid        REFERENCES pessoa(id) ON DELETE SET NULL,
--     PRIMARY KEY (project_id, campo)
-- );
-- CREATE TABLE IF NOT EXISTS cs_retratos (
--     id             uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
--     project_id     uuid        NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
--     gatilho        text        NOT NULL,
--     gerado_em      timestamptz NOT NULL DEFAULT now(),
--     fase           text        NOT NULL,
--     retrato        jsonb       NOT NULL,
--     hash_entrada   text        NOT NULL,
--     anterior_id    uuid,
--     modelo         text        NOT NULL,
--     input_tokens   integer     NOT NULL DEFAULT 0,
--     output_tokens  integer     NOT NULL DEFAULT 0,
--     cost_usd       numeric(12,6) NOT NULL DEFAULT 0
-- );
-- CREATE INDEX IF NOT EXISTS idx_cs_retratos_projeto ON cs_retratos (project_id, gerado_em DESC);
-- -- Uma retentativa não duplica o retrato. Com `anterior_id`, um projeto que volta a uma situação antiga ganha o seu.
-- CREATE UNIQUE INDEX IF NOT EXISTS uq_cs_retratos_automatico ON cs_retratos
--     (project_id, hash_entrada, COALESCE(anterior_id, '00000000-0000-0000-0000-000000000000'::uuid)) WHERE gatilho <> 'manual';
-- CREATE TABLE IF NOT EXISTS cs_perguntas_agente (
--     id               uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
--     project_id       uuid        NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
--     tipo             text        NOT NULL CHECK (tipo IN ('possivel_fora_escopo','revisar_definicao_sucesso','outra')),
--     referencia_tipo  text        NOT NULL CHECK (referencia_tipo IN ('funcionalidade','task','cs_documento','ingestion','discovery_reuniao','drive_arquivo')),
--     referencia_id    uuid        NOT NULL,
--     pergunta         text        NOT NULL,
--     evidencia        text        NOT NULL DEFAULT '',
--     -- O que o "sim" faz: {"classificar_como": "contrato"} ou {"definicao_sucesso": "..."}.
--     proposta         jsonb,
--     estado           text        NOT NULL DEFAULT 'pendente' CHECK (estado IN ('pendente','confirmada','descartada')),
--     respondida_por   uuid        REFERENCES pessoa(id) ON DELETE SET NULL,
--     respondida_em    timestamptz,
--     observacao       text,
--     created_at       timestamptz NOT NULL DEFAULT now(),
--     UNIQUE (project_id, tipo, referencia_id)
-- );
-- -- Uma linha por chamada ao Gemini: o custo por projeto e a conta do teto diário.
-- CREATE TABLE IF NOT EXISTS cs_agente_chamadas (
--     id             uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
--     project_id     uuid        NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
--     tipo           text        NOT NULL CHECK (tipo IN ('extracao','classificacao','escopo','retrato','oportunidades')),
--     manual         boolean     NOT NULL DEFAULT false,
--     ok             boolean     NOT NULL DEFAULT false,
--     modelo         text        NOT NULL,
--     input_tokens   integer     NOT NULL DEFAULT 0,
--     output_tokens  integer     NOT NULL DEFAULT 0,
--     cost_usd       numeric(12,6) NOT NULL DEFAULT 0,
--     created_at     timestamptz NOT NULL DEFAULT now()
-- );
-- CREATE INDEX IF NOT EXISTS idx_cs_agente_chamadas_projeto ON cs_agente_chamadas (project_id, created_at DESC);
-- -- Fila e situação do processamento, uma linha por projeto. `agendado_para` nulo: nada a fazer.
-- CREATE TABLE IF NOT EXISTS cs_agente_estado (
--     project_id      uuid        PRIMARY KEY REFERENCES projects(id) ON DELETE CASCADE,
--     agendado_para   timestamptz,
--     gatilho         text,
--     iniciado_em     timestamptz,
--     resultado       text        CHECK (resultado IS NULL OR resultado IN ('pronto','falhou')),
--     tentativas      smallint    NOT NULL DEFAULT 0,
--     erro_codigo     text,
--     escopo_base     text,
--     escopo_vistos   jsonb       NOT NULL DEFAULT '[]'::jsonb,
--     updated_at      timestamptz NOT NULL DEFAULT now()
-- );
-- CREATE INDEX IF NOT EXISTS idx_cs_agente_estado_fila ON cs_agente_estado (agendado_para) WHERE agendado_para IS NOT NULL;
-- -- Arquivos da pasta do projeto no Google Drive. O conteúdo lido fica em cs_extracoes.
-- CREATE TABLE IF NOT EXISTS cs_drive_arquivos (
--     id             uuid        PRIMARY KEY,
--     project_id     uuid        NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
--     drive_id       text        NOT NULL,
--     nome           text        NOT NULL,
--     caminho        text        NOT NULL DEFAULT '',
--     mime           text        NOT NULL,
--     legivel        boolean     NOT NULL DEFAULT false,
--     modificado_em  timestamptz,
--     link           text,
--     removido_em    timestamptz,
--     UNIQUE (project_id, drive_id)
-- );
-- -- De qual projeto de Produto um projeto de Tech nasceu (botão "Exportar de Produto").
-- CREATE TABLE IF NOT EXISTS projeto_origens (
--     project_id         uuid        PRIMARY KEY REFERENCES projects(id) ON DELETE CASCADE,
--     origem_project_id  uuid        NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
--     criado_por         uuid        REFERENCES pessoa(id) ON DELETE SET NULL,
--     created_at         timestamptz NOT NULL DEFAULT now(),
--     CHECK (project_id <> origem_project_id)
-- );
-- -- Mapa de oportunidades: uma linha por dor do cliente, venha do agente, de um registro manual ou da Review.
-- CREATE TABLE IF NOT EXISTS cs_oportunidades (
--     id                   uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
--     -- O projeto cujo gerente valida. Na do agente, o que tem mais fatos.
--     project_id           uuid        NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
--     -- Todos os projetos que a sustentam: o mesmo registro aparece em cada um, sem cópia.
--     projetos_base        uuid[]      NOT NULL DEFAULT '{}',
--     origem               text        NOT NULL CHECK (origem IN ('agente','manual','review')),
--     autor_id             uuid        REFERENCES pessoa(id) ON DELETE SET NULL,
--     titulo               text        NOT NULL,
--     dor                  text        NOT NULL DEFAULT '',
--     ganho                text        NOT NULL DEFAULT '',
--     impactados           jsonb       NOT NULL DEFAULT '[]'::jsonb,
--     quem_impacta         text,
--     cliente_falou        boolean     NOT NULL DEFAULT false,
--     -- `tipo_sugerido`: do agente ou do operacional. `tipo`: o que o gerente (ou o CS) definiu.
--     tipo_sugerido        text        CHECK (tipo_sugerido IN ('projeto','aditivo','renovacao','retainer','a_definir')),
--     tipo                 text        CHECK (tipo IN ('projeto','aditivo','renovacao','retainer')),
--     -- Só o agente preenche.
--     fatos                jsonb       NOT NULL DEFAULT '[]'::jsonb,
--     padrao               smallint    CHECK (padrao BETWEEN 1 AND 4),
--     interpretacao        text,
--     oportunidade         text,
--     pergunta_ao_cliente  text,
--     confianca            text        CHECK (confianca IN ('alta','media','baixa')),
--     -- validada: pelo gerente. qualificada: o cliente disse que a dor existe.
--     estado               text        NOT NULL DEFAULT 'sugerida' CHECK (estado IN ('sugerida','validada','apresentada','qualificada','negociacao','descartada')),
--     estado_anterior      text,
--     motivo_descarte      text,
--     proximo_passo        text,
--     prazo                date,
--     valor_fechado        numeric(12,2) CHECK (valor_fechado >= 0),
--     validada_em          timestamptz,
--     -- Cada mudança: {"em", "por", "de", "para", "mudou"}. É daqui que o Dashboard vai contar.
--     historico            jsonb       NOT NULL DEFAULT '[]'::jsonb,
--     versao               integer     NOT NULL DEFAULT 1,
--     review_chave         text,
--     created_at           timestamptz NOT NULL DEFAULT now(),
--     CHECK (origem <> 'agente' OR (padrao IS NOT NULL AND interpretacao IS NOT NULL AND pergunta_ao_cliente IS NOT NULL AND confianca IS NOT NULL)),
--     CHECK (estado <> 'descartada' OR motivo_descarte IS NOT NULL),
--     CHECK (valor_fechado IS NULL OR estado IN ('negociacao','descartada')),
--     CHECK (estado IN ('sugerida','descartada') OR (validada_em IS NOT NULL AND tipo IS NOT NULL AND jsonb_array_length(impactados) > 0
--         AND char_length(dor) >= 80 AND char_length(ganho) >= 80))
-- );
-- CREATE INDEX IF NOT EXISTS idx_cs_oportunidades_projeto ON cs_oportunidades (project_id, created_at DESC);
-- CREATE INDEX IF NOT EXISTS idx_cs_oportunidades_base ON cs_oportunidades USING gin (projetos_base);
-- -- Reenviar a Review não duplica o pedido.
-- CREATE UNIQUE INDEX IF NOT EXISTS uq_cs_oportunidades_review ON cs_oportunidades (project_id, review_chave) WHERE review_chave IS NOT NULL;
-- -- Cada vez que o agente procurou, mesmo sem achar nada.
-- CREATE TABLE IF NOT EXISTS cs_oportunidades_analises (
--     id             uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
--     project_id     uuid        NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
--     gerado_em      timestamptz NOT NULL DEFAULT now(),
--     hash_entrada   text        NOT NULL,
--     lacunas        jsonb       NOT NULL DEFAULT '[]'::jsonb,
--     modelo         text        NOT NULL,
--     input_tokens   integer     NOT NULL DEFAULT 0,
--     output_tokens  integer     NOT NULL DEFAULT 0,
--     cost_usd       numeric(12,6) NOT NULL DEFAULT 0
-- );
-- CREATE INDEX IF NOT EXISTS idx_cs_oportunidades_analises_projeto ON cs_oportunidades_analises (project_id, gerado_em DESC);
-- ALTER TABLE cs_oportunidades ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE cs_oportunidades_analises ENABLE ROW LEVEL SECURITY;
-- -- "Este projeto não tem PRD" (ou contrato): a gestão marca e o aviso de pendência some.
-- CREATE TABLE IF NOT EXISTS projeto_documentos_dispensados (
--     project_id      uuid        NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
--     tipo            text        NOT NULL CHECK (tipo IN ('contrato','prd')),
--     dispensado_por  uuid        REFERENCES pessoa(id) ON DELETE SET NULL,
--     dispensado_em   timestamptz NOT NULL DEFAULT now(),
--     PRIMARY KEY (project_id, tipo)
-- );
-- ALTER TABLE projeto_documentos_dispensados ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE cs_drive_arquivos ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE projeto_origens ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE cs_extracoes ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE cs_projeto_campos ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE cs_retratos ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE cs_perguntas_agente ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE cs_agente_chamadas ENABLE ROW LEVEL SECURITY;
-- ALTER TABLE cs_agente_estado ENABLE ROW LEVEL SECURITY;
-- REVOKE ALL ON TABLE cs_extracoes, cs_projeto_campos, cs_retratos, cs_perguntas_agente, cs_agente_chamadas, cs_agente_estado,
--     cs_drive_arquivos, projeto_origens, cs_oportunidades, cs_oportunidades_analises, projeto_documentos_dispensados
--     FROM PUBLIC, anon, authenticated;
-- -- Troca da regra de `tipo` por uma mais larga: entram 'prd' e 'repasse_feedback'. O resto fica como na v45.
-- ALTER TABLE cs_documentos DROP CONSTRAINT IF EXISTS cs_documentos_tipo_check;
-- ALTER TABLE cs_documentos ADD CONSTRAINT cs_documentos_tipo_check CHECK (tipo IS NULL OR tipo IN (
--     'onboarding','review_cliente','homologacao','feedback_cs','outra','contrato','proposta','prd','repasse_feedback','csat','outro'));
-- NOTIFY pgrst, 'reload schema';
-- COMMIT;
--
-- Conferir (onze linhas com true, e a regra com 'prd'):
-- SELECT relname, relrowsecurity FROM pg_class WHERE relname IN ('cs_extracoes','cs_projeto_campos','cs_retratos',
--     'cs_perguntas_agente','cs_agente_chamadas','cs_agente_estado','cs_drive_arquivos','projeto_origens',
--     'cs_oportunidades','cs_oportunidades_analises','projeto_documentos_dispensados') AND relkind = 'r';
-- SELECT pg_get_constraintdef(oid) FROM pg_constraint WHERE conname = 'cs_documentos_tipo_check';
--
-- Rollback. ATENÇÃO: apaga a cronologia, as extrações, a definição de sucesso (inclusive a editada pelo CS) as respostas e as oportunidades.
-- Volte o código antes. A regra antiga de `tipo` só volta se não houver documento 'prd' ou 'repasse_feedback' guardado.
-- BEGIN;
-- DROP TABLE IF EXISTS projeto_documentos_dispensados;
-- DROP TABLE IF EXISTS cs_oportunidades_analises;
-- DROP TABLE IF EXISTS cs_oportunidades;
-- DROP TABLE IF EXISTS projeto_origens;
-- DROP TABLE IF EXISTS cs_drive_arquivos;
-- DROP TABLE IF EXISTS cs_agente_estado;
-- DROP TABLE IF EXISTS cs_agente_chamadas;
-- DROP TABLE IF EXISTS cs_perguntas_agente;
-- DROP TABLE IF EXISTS cs_retratos;
-- DROP TABLE IF EXISTS cs_projeto_campos;
-- DROP TABLE IF EXISTS cs_extracoes;
-- ALTER TABLE cs_documentos DROP CONSTRAINT IF EXISTS cs_documentos_tipo_check;
-- ALTER TABLE cs_documentos ADD CONSTRAINT cs_documentos_tipo_check CHECK (tipo IS NULL OR tipo IN (
--     'onboarding','review_cliente','homologacao','feedback_cs','outra','contrato','proposta','csat','outro'));
-- COMMIT;
