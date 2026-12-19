# Visão de Projeto de Produto

Data: 2026-12-19 · Branch: `feat/produto-visao-projeto` · Migration: **v30**

Fontes, nesta ordem de prioridade:
1. `AGENTS.md`.
2. Documento de regras "DocuData Produto: melhorias da versão TERA2 para padronizar os projetos" (regras 1 a 21).
3. Os protótipos. O Discovery TERA2 é a referência, seguido de Softvalle e US Radioproteção. Os três usam o mesmo código; só os dados mudam.
4. As decisões do usuário de 2026-12-19, registradas abaixo.

## Contexto

- **"Produto" na tela é a subárea `dev` no código** (v22: Tech = `dados`, Produto = `dev`). O valor `produto` da Spec 11 (Discovery, requisitos, encaminhamento) fica como está e não entra aqui.
- Hoje um projeto `dev` abre a mesma tela de Tech: Sprints · Escopo · Visão geral · Tasks · Métricas · Tecnologias · Documentos · Configurações. A tela tem Planning, Review, Retro, Dailys e Avaliação.
- Os gerentes de Produto montaram à mão, em três protótipos, a tela que precisam. Esta spec leva essa tela para o DocuData sem mexer em Tech e PTA.

## Decisões já tomadas (não reabrir)

| Tema | Decisão |
|---|---|
| Arquitetura | Uma regra única diz o que cada subárea tem: `services/perfil_projeto.py`. O que é só de Produto fica em tabelas próprias, ligadas às comuns. `sprints`, `tasks` e `projects` não ganham colunas só de Produto. Backend em `routers/produto.py` e `services/produto/`; frontend em `app/components/produto/`. |
| Ponto de troca | Um único ponto em `app/[subarea]/projects/[id]/page.tsx`, decidido pelo que o servidor devolve do projeto, nunca pela URL. |
| Tech e PTA | Não mudam em nada. |
| Abas | Visão geral · Sprints · Tasks · Agenda · Métricas · Tecnologias · Documentos · Configurações. Sem Kanban de Sprint na Visão geral. Sem Planning, Review, Retrospectiva, Avaliação nem Dailys. Métricas e Configurações são as que já existem. |
| Sprints (regras 1, 2, 5) | Feitas de semanas, com duração livre (padrão 2). O recesso não conta como semana. Início e fim saem das semanas. Cada sprint tem entregáveis, o checklist "Antes de enviar" e o aceite do cliente. |
| Tasks (regras 3, 4, 6, 7) | Prazo próprio; "Depende do cliente" com filtro; "Travada"; vários responsáveis só em Produto (`task_responsaveis`, com `tasks.operacional_id` como responsável principal). Pontos divididos em inteiros, com o resto para a 1ª pessoa; sem "valor cheio". |
| Pontuação | Pontuação, extrato e performance leem a parte de cada pessoa nos projetos de Produto. WIP, travamento e o resto ficam para depois. |
| Agenda | Só cadastro manual. Google Calendar, com a conta produto@citi, é melhoria futura. |
| Documentos | Navegação real na pasta do projeto no Drive com a conta da subárea (`GOOGLE_REFRESH_TOKEN_DEV`). O ID da pasta fica numa tabela de Produto e só é aceito depois que o servidor o confere. Embaixo vêm os arquivos ligados aos entregáveis. |
| Cabeçalho | Links FigJam, Protótipo, Business Case e Drive, só os que existem; sem nenhum, "+ Adicionar link". Sempre `https://`. |
| Campo vazio | "[a preencher]", com borda tracejada. |
| Recesso | **Um** recesso por projeto (início e fim). |
| Entregável | Prazo e prioridade como campos simples. A prioridade já existe em `funcionalidades.prioridade` (must/should); o prazo é novo. |
| Combinados, checkpoint, aceite, "Precisa de atenção" | Em tabelas de Produto, preenchidos à mão; a Agenda gera o resto a partir deles. |
| Regra 18 (nº de sprints do contrato) | Entraria só se houvesse contrato anexado lido direto pelo sistema. Hoje o projeto guarda apenas as datas do contrato (`data_inicio`, `data_fim_contratada`), sem arquivo. **Fica de fora** (ver "Melhorias futuras"). |

## Decisões sobre o que esbarrava no código (2026-12-19)

1. **Travada** = `(travado_automatico AND NOT travado_override) OR bloqueado`. No TERA2, as 8 tasks travadas do protótipo estão com `bloqueado = false` e `travado_automatico = true`. É só leitura: nada muda no travamento. *Aprovado.*
2. **"Depende do cliente"** fica guardado à parte, em `produto_tasks.depende_cliente`, sem tocar em `tasks.bloqueio_tipo`.
   - `bloqueio_tipo = 'cliente'` só vale junto com `bloqueado_manual`: é um bloqueio que tira a task dos pontos alocados no fechamento e pausa o travamento.
   - A etiqueta do documento vale também para task concluída e em andamento, sem efeito em pontos.
   - O bloqueio por cliente que já existe continua disponível para quando a task estiver de fato parada esperando o cliente.
   - *Recomendação mantida; o usuário perguntou se não daria para reutilizar `bloqueio_tipo`.*
3. **Fechar sprint de Produto.** O detalhe da sprint ganha "Fechar sprint", só para a gestão. O botão roda o mesmo cálculo de pontuação, sem o questionário do gerente; a conta aparece como a Régua B (Entrega + retrabalho). A parte (d) confere esse caminho no código antes de mudar qualquer coisa. *Aprovado.*
4. **Preview.** Segue o modelo da `feat/cs`: o preview da Vercel usa o backend de produção, e a tela mostra "ainda não ativado no servidor" nas partes que dependem do backend novo. *Aprovado.*
5. **Regra 18.** O contrato pode ser anexado depois: a `feat/cs` já traz `cs_documentos` com tipo `contrato`. Ler o número de sprints desse arquivo é melhoria futura.

## Escopo

### Backend

**`services/perfil_projeto.py`.** É a única função que compara subárea. Recebe a subárea carregada do banco e devolve:

```python
@dataclass(frozen=True)
class PerfilProjeto:
    visao: Literal["tech", "produto", "pta"]
    abas: tuple[str, ...]            # ids das abas, na ordem da tela
    varios_responsaveis: bool        # só produto
    tem_cerimonias: bool             # planning/review/retro/dailys/avaliação
    tem_semanas_de_sprint: bool      # só produto
```

- `dev` → produto, `dados` → tech, `pta` → pta. Subárea desconhecida → tech, sem quebrar a tela.
- `GET /projects/{id}` e a lista de projetos passam a devolver `perfil` (campo novo, opcional, aditivo).
- O código novo pergunta ao perfil, nunca à subárea. As comparações que já existem em Tech e PTA (por exemplo, `dailyObrigatoria={subarea === "pta"}` e `_get_services` do Google) ficam como estão, porque Tech e PTA não mudam. Migrá-las para o perfil é limpeza futura.

**`services/produto/`**
- `semanas.py`: funções puras, com testes.
  - Gera as semanas do contrato, de segunda a sexta, do `data_inicio` ao `data_fim_contratada`. A semana toda em recesso sai; a semana com recesso só em parte fica e marca os dias de recesso.
  - Distribui as semanas pelas sprints na ordem do `numero`, usando `qtd_semanas`.
  - Devolve início (segunda da 1ª semana) e fim (sexta da última) de cada sprint e as semanas que sobram.
- `pontos.py`: `dividir(pontos, n)`, em inteiros, com o resto para a 1ª pessoa (3 entre 2 → `[2, 1]`; 1 entre 2 → `[1, 0]`). Também `partes_da_task(task, responsaveis)`, que devolve `[(operacional_id, pontos)]`.
- `visao.py`: monta a resposta única de leitura (abaixo). Calcula "Atrasada", "Travada", "Sem responsável", a data de conclusão (`task_transicoes` com `campo='coluna_kanban'` e `para='concluida'`, a mais recente), "Próxima entrega", "Precisa de atenção" automático e os itens da Agenda gerados sozinhos.
- `drive.py`: lista a pasta e confere IDs com `services/google_docs._get_services(subarea)`.
  - Projeção mínima de campos: `id, name, mimeType, modifiedTime, lastModifyingUser(displayName), webViewLink`, com `supportsAllDrives` e `includeItemsFromAllDrives`.
  - Não registra token nem resposta integral.

**`routers/produto.py`**, registrado em `main.py`:
- Toda rota carrega o projeto no servidor e valida o acesso (`require_project_access`).
- As rotas de escrita exigem gestão (`require_not_operacional`).
- Projeto cujo perfil não é produto → 404.
- Rota por ID filho (sprint, task, funcionalidade, evento…) resolve o `project_id` antes de validar.
- Tabela da v30 ausente → 503 "Visão de Produto ainda não ativada no servidor", no padrão das migrations anteriores.

| Método | Rota | Quem | Parte |
|---|---|---|---|
| GET | `/produto/projetos/{id}` | todos do projeto | b |
| GET | `/produto/projetos/{id}/drive?pasta=` | todos do projeto | b |
| PUT | `/produto/projetos/{id}/drive` `{link}` | gestão | c |
| PATCH | `/produto/projetos/{id}` (pontos focais, recesso, combinado de aceite, checkpoint, acessos e lacunas) | gestão | c |
| PATCH | `/produto/sprints/{sprint_id}` (nome, `qtd_semanas`, enviada em, prazo de aceite, aceita em) | gestão | c |
| POST, PATCH, DELETE | `/produto/sprints/{sprint_id}/checklist[/{item_id}]` | gestão; marcar e desmarcar: todos do projeto | c |
| PATCH | `/produto/entregaveis/{funcionalidade_id}` (prazo, link do arquivo) | gestão | c |
| PATCH | `/produto/tasks/{task_id}` (prazo, depende do cliente) | gestão | c |
| POST, PATCH, DELETE | `/produto/projetos/{id}/eventos`, `…/links`, `…/combinados`, `…/sistemas`, `…/atencao` | gestão | c |
| PUT | `/produto/tasks/{task_id}/responsaveis` `[operacional_id, …]` em ordem | gestão | d |
| POST | `/produto/sprints/{sprint_id}/fechar` | gestão | d (depende do ponto 3) |

**Resposta de `GET /produto/projetos/{id}`.** Uma chamada só, montada no servidor:
- `projeto`: campos de `produto_projetos`, mais as datas de contrato de `projects`.
- `contrato`: semanas do contrato, semanas livres e "x de y semanas usadas".
- `sprints[]`, cada uma com:
  - número, nome, status (atual, futura ou fechada), semanas, início, fim;
  - entregáveis (`funcionalidades` com `sprint_alvo` = número): código, título, critério de pronto (`criterios_aceite`), responsável, status, prioridade, prazo, link e contagem de tasks;
  - checklist e aceite.
- `tasks{}`: por `task_id`, com prazo, origem do prazo, depende do cliente, responsáveis em ordem com a parte de cada um, travada, atrasada e concluída em.
- `eventos[]`, `links[]`, `combinados[]`, `sistemas[]`, `atencao[]`: os manuais seguidos dos gerados.
- `agenda`: as semanas do contrato, com a sprint de cada uma e os itens gerados (fim de sprint, checkpoint fora do recesso, tasks que vencem e que foram concluídas no dia, com 3 ou mais virando um item só).
- `proxima_entrega`: dias até o fim da sprint atual, ou dias de atraso em vermelho.

As tasks em si (título, coluna, pontos, sprint) continuam vindo de `GET /tasks`. O quadro move cards pelas rotas que já existem (`/tasks/{id}/mover` e as outras).

**Pontuação (parte d).** Num só lugar, em `services/pontuacao.py`. Onde hoje se lê `task.operacional_id` para Entrega, alocados, volume e o extrato (`pontuacao_eventos`), o código passa a usar `partes_da_task` quando o perfil do projeto aceita vários responsáveis. Cada pessoa recebe a sua parte em inteiros, e o extrato ganha uma linha por pessoa. Tech e PTA seguem o caminho atual, byte a byte. A Performance lê `pontuacao_operacional_sprint`, então herda a divisão. Se houver leitura ao vivo de tasks na Performance, ela usa o mesmo helper. As colunas de pontos continuam `int`.

### Banco: migration v30

Só acréscimos. Está em `supabase_schema.sql`, em bloco comentado, com preflight, conferência e rollback. A branch `feat/cs` usa a v29, por isso este bloco é a **v30**.

```sql
-- Preflight (somente leitura): todas devem voltar NULL
-- SELECT to_regclass('public.produto_projetos'), to_regclass('public.produto_sprints'), ...

produto_projetos     (project_id PK → projects ON DELETE CASCADE,
                      pontos_focais text, recesso_inicio date, recesso_fim date,
                      aceite_quem text, aceite_dias_uteis smallint CHECK (>= 0),
                      checkpoint_dia smallint CHECK (1..5), checkpoint_hora time,
                      checkpoint_com_quem text, checkpoint_desde date,
                      drive_pasta_id text, drive_pasta_nome text, drive_conferida_em timestamptz,
                      tec_acessos text, tec_lacunas text, updated_at timestamptz,
                      CHECK (recesso_fim IS NULL OR recesso_fim >= recesso_inicio))
produto_sprints      (sprint_id PK → sprints ON DELETE CASCADE, project_id → projects,
                      nome text, qtd_semanas smallint CHECK (0..52),
                      aceite_enviada_em date, aceite_prazo date, aceite_aceita_em date,
                      fechada_em timestamptz, updated_at timestamptz)
produto_sprint_checklist (id uuid PK, sprint_id → sprints CASCADE, project_id,
                      texto text CHECK (1..300 chars), feito boolean DEFAULT false, ordem int)
produto_entregaveis  (funcionalidade_id PK → funcionalidades CASCADE, project_id,
                      prazo date, link_arquivo text CHECK (NULL OR LIKE 'https://%'))
produto_tasks        (task_id PK → tasks CASCADE, project_id,
                      prazo date, prazo_origem text CHECK IN ('manual','planning','entregavel'),
                      depende_cliente boolean NOT NULL DEFAULT false)
task_responsaveis    (task_id → tasks CASCADE, operacional_id → operacionais CASCADE,
                      project_id, ordem smallint NOT NULL CHECK (>= 1),
                      PRIMARY KEY (task_id, operacional_id), UNIQUE (task_id, ordem))
produto_eventos      (id uuid PK, project_id CASCADE, data date NOT NULL, hora time,
                      tipo text CHECK IN ('cliente','interna','entrega','prazo','marco'),
                      titulo text CHECK (1..200), detalhe text, criado_por → pessoa SET NULL,
                      created_at, updated_at)
produto_links        (id uuid PK, project_id CASCADE,
                      tipo text CHECK IN ('figjam','prototipo','business_case','drive'),
                      url text NOT NULL CHECK (url LIKE 'https://%'), UNIQUE (project_id, tipo))
produto_combinados   (id uuid PK, project_id CASCADE, titulo text, texto text, ordem int)
produto_sistemas     (id uuid PK, project_id CASCADE, nome text NOT NULL, o_que_se_sabe text,
                      situacao text, situacao_tom text CHECK IN ('and','ok','cli','ni'),
                      produto_stack text, ordem int)
produto_atencao      (id uuid PK, project_id CASCADE,
                      tipo text CHECK IN ('cli','ent','risco'), titulo text NOT NULL,
                      detalhe text, resolvido_em timestamptz)
-- Índices: (project_id) em cada tabela; produto_eventos (project_id, data).
-- RLS habilitado em todas (o backend usa a service key; RLS é defesa extra).
-- Conferir: SELECT count(*) FROM produto_projetos; ... (todas 0 logo depois)
-- Rollback: DROP TABLE das 11 tabelas, na ordem inversa. Apaga só o que é de Produto.
--   Atenção: com task_responsaveis apagada, a pontuação volta ao responsável principal.
```

`tasks.operacional_id` continua sendo o responsável principal e é sempre a 1ª pessoa de `task_responsaveis`. A rota `PUT …/responsaveis` grava os dois numa função RPC transacional (`produto_definir_responsaveis`), que faz parte da v30, para não deixar estado partido.

### Frontend

- **`app/lib/api.ts`**: tipos e chamadas de `/produto/...`, e `perfil?: PerfilProjeto` em `Project`.
- **Ponto único de troca** em `page.tsx`. Se `perfilDoProjeto(project).visao === "produto"`:
  - a lista de abas vira a de Produto;
  - Visão geral, Sprints, Tasks, Agenda, Tecnologias e Documentos renderizam `app/components/produto/*`;
  - Métricas e Configurações renderizam o que já existe.
- **`perfilDoProjeto`** fica em `app/components/produto/perfil.ts` e usa o `project.perfil` devolvido pelo servidor. Se o servidor ainda não devolver `perfil` (backend antigo, como no preview), cai no `project.subarea` que veio do servidor. Esse é o único lugar do frontend que olha a subárea para isso.
- **Componentes** em `app/components/produto/`:
  - `ProdutoProjeto.tsx`, com o cabeçalho de links e quem é quem;
  - `VisaoGeral.tsx`, `Sprints.tsx`, `TasksProduto.tsx` (Quadro e Por pessoa, com filtros e editor), `Agenda.tsx`, `Tecnologias.tsx` e `Documentos.tsx`;
  - `APreencher.tsx`, para o campo vazio tracejado.
- O estilo segue o inline/CSS-in-JS atual e os tokens `--ds-*`, como no protótipo.
- **Operacional vê:** Sprints, Tasks, Agenda, Tecnologias e Documentos, no mesmo espírito do `OPERACIONAL_TABS` de hoje.
- **Implementação (parte b):** o cálculo fica todo no backend (`services/produto/visao.py`, com pytest), porque o CI do frontend roda em Node 20 e não testa TypeScript. A reserva do frontend (`app/components/produto/semServidor.ts`) só reorganiza o que as rotas antigas já devolvem, sem calcular semanas, prazos ou agenda.
- **Se `/produto/...` responde 404 ou 503:** a tela de Produto aparece com o que vem das rotas que já existem (sprints, funcionalidades, tasks), com "[a preencher]" nos campos novos e o aviso "Campos de Produto ainda não ativados no servidor". Esse é o caso do preview enquanto o backend novo não for publicado.

## Fora do escopo

- Google Calendar na Agenda (melhoria futura, com a conta produto@citi).
- Regra 18 (número de sprints lido do contrato anexado): o DocuData não guarda o arquivo do contrato.
- Regra 19 (bloquear o início de uma segunda sprint atual). A tela mostra "Iniciada em dd/mm" e a "Próxima entrega" usa a mais antiga, mas nada é bloqueado.
- Regra 20, em parte: os marcos múltiplos do entregável e a sugestão de semanas a partir do prazo. Entram só o prazo e a prioridade, como campos simples.
- Regra 21 (itens da planning sem task).
- WIP, travamento e régua considerando vários responsáveis.
- Formulário de criação de projeto de Produto com a tabela "Padrão de preenchimento". Os campos ficam editáveis depois de criado.
- Criar entregáveis pela aba Sprints. Nesta versão eles continuam sendo as funcionalidades do Escopo; criar e editar task (título, pontos, responsável) segue no quadro de sempre, aberto pelo botão "Criar e editar tasks" da aba Tasks.
- Migrar as comparações de subárea que já existem em Tech e PTA para o perfil.
- Upload de arquivos para o Drive a partir do DocuData (a aba só navega).
- Qualquer mudança em Tech, PTA, CS ou no valor `produto` da Spec 11.

## Riscos

- **Preview ligado ao backend de produção.** As rotas `/produto` e a v30 só funcionam depois de publicar o backend novo, levando-o para a `main` ou criando um Railway separado para a branch. Antes disso, o preview mostra a tela de Produto só com o que já existe, sem gravar nada novo.
- **Pontuação.** Um erro na divisão afeta a Performance. Mitigação: helper único, testes com 1, 2 e 3 pessoas, menos pontos que pessoas, e um teste que prova que Tech e PTA não mudam.
- **Drive.** Navegar por ID vindo do navegador permitiria sair da pasta do projeto. Mitigação: toda subpasta pedida é conferida no servidor, que sobe pelos `parents` até a pasta guardada do projeto (no máximo 10 níveis). O que não estiver dentro dela → 404.
- **Conflito com a `feat/cs`** em `api.ts`, `main.py` e `supabase_schema.sql`. Só acréscimos, em trechos diferentes; a migration é a v30.

## Ações manuais do usuário

1. Rodar a v30 no SQL Editor do Supabase (preflight, bloco e conferência), depois de revisar.
2. Publicar o backend da branch (main ou Railway separado), decisão com o Gabriel — **só depois de tudo pronto e validado pelo usuário no preview da Vercel**.
3. Drive de Produto (decisão 2026-12-19: a conta é **produto@citi**; o teste real com o link da pasta fica para depois):
   - gerar um refresh token novo com `get_google_token.py` na conta produto@citi e trocar `GOOGLE_REFRESH_TOKEN_DEV` no Railway;
   - pôr as pastas dos projetos num Drive compartilhado em que essa conta seja membro;
   - conferir que o app OAuth está como "Interno".
4. Dar o ok para a carga de dados dos três projetos, depois de ver a lista do que será criado ou alterado.

## Testes

Backend, com `python -m pytest`, Supabase e Google em mock e nenhuma chamada ao Gemini:
- `test_perfil_projeto.py`: `dev`, `dados`, `pta` e desconhecida.
- `test_produto_semanas.py`:
  - TERA2: 07/12 a 15/01, recesso de 19/12 a 03/01 → 4 semanas, Sprint 1 de 07/12 a 18/12;
  - US Rad: recesso de qua 23/12 a dom 03/01 → a semana de 21/12 conta, a de 28/12 não;
  - "− Semana" na Sprint 1 empurra as seguintes;
  - sprint sem semanas.
- `test_produto_pontos.py`: 3/2 → 2+1, 4/2 → 2+2, 1/2 → 1+0, 5/3 → 3+1+1.
- `test_produto_rotas.py`:
  - 404 em projeto Tech e PTA;
  - operacional não escreve;
  - ID filho de outro projeto → 403/404;
  - link sem `https://` → 422;
  - 503 sem as tabelas.
- `test_produto_drive.py`: pasta fora da árvore do projeto → 404; link de arquivo (não pasta) é recusado; o ID só é gravado depois de conferido.
- `test_pontuacao_varios_responsaveis.py`: o extrato tem uma linha por pessoa com a sua parte, e um projeto Tech produz exatamente o mesmo resultado de antes.

Frontend: `npm run build`.

## Critérios de aceite

**(a) Tabelas e perfil**
1. O bloco v30 está no `supabase_schema.sql`, comentado, idempotente, com preflight, conferência e rollback, sem alterar tabela existente.
2. `perfil_projeto` é o único arquivo novo que compara subárea; `GET /projects/{id}` devolve `perfil`.
3. Pytest verde.

**(b) Leitura**
4. Um projeto `dev` abre com as 8 abas de Produto; Tech e PTA abrem como antes.
5. Sprints: lista à esquerda e detalhe à direita, com semanas, início, fim, entregáveis (critério de pronto, responsável, status, link), checklist e aceite; sprint sem semanas mostra "início e fim [a preencher]".
6. Visão geral: sem Kanban de Sprint, com Próxima entrega, linha do tempo com recesso, "Precisa de atenção" (automático + manual) e próximos eventos.
7. Tasks:
   - Quadro de 4 colunas e visão Por pessoa;
   - filtros por pessoa, Sem responsável, Travadas e Depende do cliente;
   - etiquetas Atrasada, Travada e Cliente;
   - concluída mostra a data, ou "concluída em [a preencher]".
8. Agenda: semana a semana pelo contrato, com a sprint de cada semana, recesso hachurado, fim de sprint, checkpoint, tasks do dia, eventos manuais e combinados recolhíveis.
9. Tecnologias mostra o ecossistema do cliente, com acessos e lacunas à parte.
10. Documentos navega na pasta do Drive conferida (subpastas e arquivos com título, tipo, data e autor) e lista os arquivos dos entregáveis.
11. Cabeçalho: só os links que existem, ou "+ Adicionar link".
12. Todo campo vazio aparece como "[a preencher]", tracejado.
13. Sem a v30 ou com o backend antigo, a tela abre sem erro e mostra o aviso.

**(c) Edição**
14. A gestão edita:
    - "+ Semana" e "− Semana", com as sprints seguintes andando;
    - o aceite (enviada em, prazo e aceita em) e o checklist;
    - eventos, links (recusa o que não é `https://`) e combinados;
    - sistemas, acessos e lacunas;
    - prazo da task (com a origem "herdado") e "Depende do cliente";
    - prazo e link do entregável;
    - recesso, checkpoint e pontos focais;
    - a pasta do Drive (só gravada depois de conferida).
15. O operacional não vê os controles de edição, e o servidor recusa a escrita dele.

**(d) Vários responsáveis**
16. O editor escolhe pessoas em ordem (1ª, 2ª…), mostra a divisão e avisa "menos pontos que pessoas". O card mostra "3pt · 2 + 1".
17. `tasks.operacional_id` é sempre a 1ª pessoa.
18. Pontuação, extrato e Performance dão a cada pessoa a sua parte num projeto de Produto; Tech e PTA ficam idênticos (teste).
19. O fechamento de sprint de Produto funciona conforme a decisão do ponto 3.

## Rollout

1. Merge desta branch só com o ok do usuário. Ela não faz merge sozinha.
2. Rodar a v30 no Supabase **antes** de publicar o backend novo. Mesmo assim, o backend responde 503 nas rotas `/produto` se a v30 faltar.
3. Publicar o backend e depois o frontend. O frontend novo funciona com o backend antigo, mostrando só o que já existe.
4. Trocar o token do Drive e cadastrar as pastas.
5. Carga dos três projetos pela API, depois do ok, com a lista do que será criado ou alterado.

## Rollback

- Frontend: reverter o deploy da Vercel. A tela de `dev` volta à de Tech; nenhum dado se perde.
- Backend: reverter o deploy do Railway. As tabelas `produto_*` ficam paradas e inofensivas; a pontuação volta a usar só `tasks.operacional_id`.
- Banco: o rollback da v30 apaga só as tabelas de Produto e `task_responsaveis`. Antes, conferir se alguma sprint de Produto já foi fechada com pontos divididos. Essas linhas ficam gravadas em `pontuacao_operacional_sprint` e não são recalculadas.

## Melhorias futuras

- Agenda integrada ao Google Calendar com a conta produto@citi.
- Número de sprints lido do contrato anexado (regra 18).
- Uma sprint atual por vez, com bloqueio (regra 19).
- Marcos múltiplos e sugestão de semanas pelo prazo do entregável (regra 20).
- Itens da planning sem task no detalhe da sprint (regra 21).
- WIP e travamento com vários responsáveis.
- Formulário de criação de projeto de Produto com o "Padrão de preenchimento".
