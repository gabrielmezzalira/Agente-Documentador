# Cronograma do projeto: linha do tempo em etapas e calendário de eventos

Data: 2026-12-08 · Pedido de uma gerente de Produto, inspirado num "Caderno do PTA" feito à mão (fotos IMG_5347 e IMG_5349).

## Objetivo

Dar ao projeto uma visão no tempo que o DocuData não tem hoje:

- onde cada sprint começou e terminou de fato;
- quais marcos e reuniões aconteceram e quais vêm pela frente;
- o que cada sprint planejou e o que realmente aconteceu nela.

Isso sem obrigar ninguém a cravar datas de sprint, porque sprint se estende.

## Escopo

**Fase 1 e 2 (esta spec):** aba Cronograma com duas visões, Etapas e Calendário, mais os eventos cadastrados à mão.

**Fase 3 (spec própria, depois):** importar eventos do Google Calendar.
- Cada pessoa conecta a própria conta @citi.org.br por um app OAuth interno do Workspace, sem a verificação do Google.
- Ela marca quais eventos da agenda são do projeto.
- Esta fase já deixa as colunas `origem` e `google_event_id` prontas.

**Fora:** projetos PTA. A aba não aparece quando `projects.subarea = 'pta'`, e as rotas devolvem 404 nesse caso.

## Decisões do usuário (2026-12-08)

| Tema | Decisão |
|---|---|
| Ordem | Linha do tempo e calendário agora; Google Calendar depois |
| Google | Workspace citi.org.br, app OAuth interno (fase 3) |
| Lugar | Aba nova "Cronograma" ao lado da Visão geral, com o seletor "Etapas \| Calendário". A Visão geral ganha só a linha "Próximo marco" |
| Acesso | Todos do projeto veem; só a gestão (gerente, líder, owner) cria, edita e apaga eventos e o nome ou objetivo da sprint |
| Cards | Planejado e Aconteceu saem automaticamente do escopo e dos eventos |
| Nome da sprint | Nome e objetivo opcionais, editáveis no card. O objetivo vem pré-preenchido com a descrição da planning |
| Datas de sprint | Nada rígido: as datas são inferidas da atividade, ninguém digita |

## Datas das sprints (inferidas)

Para cada sprint **iniciada**:

- **Início** é a data mais antiga entre:
  - `periodo_inicio` das plannings da sprint (`ingestions.extracted_content.campos_planning.periodo_inicio`, `tipo_documentacao='planning'`);
  - `created_at` da primeira ingestão ou do primeiro `generated_docs` com aquele `sprint_number`;
  - `baseline_locked_at` da sprint, se houver.
- **Se não houver atividade nenhuma:** o início é o `created_at` da sprint.
- **Monotonia:** o início de N nunca fica antes do início de N−1. Se ficar, assume o início de N−1.
- **Fim** é o dia anterior ao início da próxima sprint iniciada.
- **Sprint atual** (a maior iniciada): o fim é `max(hoje, último evento já ocorrido ligado a ela)`, e a resposta leva `em_aberto: true`.

Sprints planejadas (`iniciada = false`) não têm datas. Aparecem como "Próximas", depois do "hoje".

As colunas `sprints.data_inicio` e `data_fim` continuam sem uso.

## Modelo de dados (migração v26, manual)

```sql
CREATE TABLE IF NOT EXISTS eventos_projeto (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id      uuid NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    titulo          text NOT NULL,
    tipo            text NOT NULL CHECK (tipo IN ('cliente','interna','entrega','marco','feriado')),
    data            date NOT NULL,
    hora            time,
    link            text,
    descricao       text,
    origem          text NOT NULL DEFAULT 'manual' CHECK (origem IN ('manual','google')),
    google_event_id text,
    criado_por      uuid REFERENCES pessoa(id) ON DELETE SET NULL,
    created_at      timestamptz DEFAULT now(),
    updated_at      timestamptz DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_eventos_projeto_project_data ON eventos_projeto(project_id, data);
CREATE UNIQUE INDEX IF NOT EXISTS uq_eventos_projeto_google ON eventos_projeto(project_id, google_event_id) WHERE google_event_id IS NOT NULL;

ALTER TABLE sprints ADD COLUMN IF NOT EXISTS nome     text;
ALTER TABLE sprints ADD COLUMN IF NOT EXISTS objetivo text;
```

Cada evento pertence à sprint cuja faixa contém a sua data. Isso é calculado na leitura e não fica guardado, porque as faixas mudam quando a sprint se estende.

## API

Todas as rotas exigem acesso ao projeto e devolvem 404 para projeto PTA.

| Método | Rota | Quem | O que faz |
|---|---|---|---|
| GET | `/projects/{id}/cronograma` | todos do projeto | Devolve, de uma vez: `sprints[]`, `eventos[]`, `hoje` e `proximo_marco` |
| POST | `/projects/{id}/eventos` | gestão | Cria um evento |
| PATCH | `/eventos/{evento_id}` | gestão | Edita um evento |
| DELETE | `/eventos/{evento_id}` | gestão | Apaga um evento |
| PATCH | `/sprints/{sprint_id}/identidade` | gestão | Edita `nome` e `objetivo`; string vazia vira null |

Campos de cada item de `sprints[]`:
- `id`, `numero`, `nome`, `objetivo`;
- `objetivo_sugerido`: `resumo` da planning mais recente;
- `inicio`, `fim`, `em_aberto`;
- `status`: `concluida`, `em_andamento` ou `proxima`;
- `planejado[]` e `aconteceu[]`, cada item no formato `{texto, data?, origem: 'funcionalidade'|'evento'}`;
- `progresso`: aprovadas ÷ planejadas entre as funcionalidades com aquela sprint alvo, ou `null`.

Como se montam as listas:
- **Planejado:** funcionalidades com `sprint_alvo` = número da sprint, mais os eventos `entrega` e `marco` dentro da faixa.
- **Aconteceu:** funcionalidades aprovadas (`aprovada_em`) dentro da faixa, mais os eventos já passados dentro da faixa.

Campos de `proximo_marco`: o primeiro evento `entrega` ou `marco`, ou na falta deles qualquer evento `cliente`, com `data ≥ hoje`. O formato é `{titulo, data, tipo, dias}`, ou `null`.

Para o Calendário, a mesma resposta leva `docs_por_dia`: um mapa `YYYY-MM-DD → [{id, doc_type, sprint_number}]`, montado a partir de `generated_docs.created_at`. Ele só cobre o intervalo pedido por `?de=&ate=`; sem esses parâmetros, cobre o mês corrente.

**Validação dos eventos:**
- `titulo` não vazio, até 200 caracteres;
- `tipo` dentro do enum;
- `data` válida;
- `link` vazio ou começando com http(s).

Um evento com `origem='google'` pode ser editado, mas a fase 3 vai sobrescrever o título e a hora na próxima sincronização.

## UI

**Aba "Cronograma"**
- Fica entre Visão geral e Tasks. Fica oculta em PTA.
- No topo: o seletor "Etapas | Calendário", que lembra a última escolha no localStorage com try/catch, e o botão "+ Evento", só para a gestão.

**Etapas**
- **Faixa horizontal no topo:**
  - um bloco por sprint iniciada, com "Sprint N · nome" e o intervalo em dd/mm;
  - as próximas sprints aparecem esmaecidas depois do hoje, com largura fixa e o rótulo "Próxima".
- **Linha de marcos:**
  - um ponto por evento, colorido pelo tipo, com a etiqueta alternando acima e abaixo da linha para não colidir;
  - evento passado aparece com ✓, evento futuro como um anel vazio;
  - a régua de dias fica embaixo e a linha tracejada marca o HOJE.
- **Rolagem:** a faixa rola na horizontal dentro do próprio contêiner. A página não ganha rolagem horizontal, porque no celular a régua fica larga.
- **Cards por sprint** (grade de 3 colunas no desktop, 1 no celular):
  - cabeçalho com "Sprint N", as datas e o chip de status;
  - nome e objetivo editáveis em linha (só gestão; o objetivo sugerido aparece como placeholder);
  - barra de progresso;
  - duas colunas, PLANEJADO (○) e ACONTECEU (✓ com a data);
  - quando Aconteceu está vazio, o texto "Ainda não aconteceu".
- **Rodapé:** "Próximo marco: título · dd/mm".

**Calendário**
- Grade do mês, de segunda a domingo, com navegação ‹ › entre meses e o botão "Hoje".
- **Cada dia mostra:**
  - o número do dia;
  - o chip da sprint no primeiro dia dela;
  - até 3 eventos (hora + título, com a cor do tipo) e "+N" se houver mais;
  - um ícone com a contagem de documentos do dia.
- **Clicar no dia** abre uma gaveta (usar o `Drawer` do ds) com:
  - a data por extenso e a sprint;
  - a lista de eventos (para a gestão: editar e apagar);
  - "Documentos do dia", com links que abrem o documento;
  - "+ Evento neste dia", para a gestão.
- Feriado deixa o dia hachurado.

**Modal de evento** (usar o `Modal` do ds):
- campos: título, tipo em segmented control, data, hora (opcional), link (opcional) e descrição (opcional);
- validação em linha;
- botão "Apagar" com confirmação inline, sem `window.confirm`.

**Visão geral:** um cartão fino "Próximo marco: Entrega 2 · 09/12 · em 2 dias · Ver cronograma →". Ele some quando não há marco.

**Estados**
- **Carregando:** skeleton da faixa e dos cards.
- **Sem eventos:** o texto "Nenhum evento ainda. Cadastre reuniões com o cliente, entregas e marcos para ver o projeto no tempo." e o botão "+ Evento", para a gestão.
- **Sem sprint iniciada:** só os cards "Próxima" e o texto explicando que a linha do tempo começa quando a primeira sprint for iniciada.
- **Erro:** mensagem e botão "Tentar de novo".

**Cores dos tipos** (tokens já existentes no ds):
- cliente: laranja/âmbar;
- interna: azul;
- entrega: verde;
- marco: roxo;
- feriado: cinza.

## Testes

**Backend (pytest com FakeClient)**
- **Datas inferidas:**
  - início pela planning;
  - início pelo primeiro documento;
  - sprint sem atividade usa o `created_at`;
  - monotonia;
  - a sprint atual é em aberto e se estende até o último evento;
  - as sprints planejadas não têm datas.
- **Listas:**
  - Planejado e Aconteceu: a funcionalidade aprovada cai na sprint da data de aprovação;
  - o evento cai na sprint da faixa.
- **`proximo_marco`:** a prioridade de tipos e o caso `null`.
- **Rotas:**
  - CRUD de evento com a validação;
  - o operacional recebe 403 ao escrever e 200 ao ler;
  - projeto PTA dá 404;
  - projeto alheio dá 403.
- **`/sprints/{id}/identidade`:** string vazia vira null.
- **`docs_por_dia`:** respeita o intervalo.

**Frontend:** teste `node --test` por leitura de fonte, no mesmo padrão dos existentes, mais o `tsc`.

## Riscos

- **Sprint antiga sem atividade nenhuma:** cai no `created_at`, que pode ser o dia em que foi criada em lote. É aceitável; a monotonia evita que a faixa fique invertida.
- **Projetos com muitos eventos:** a faixa de etapas pode ficar poluída. A etiqueta alternada resolve até uns 30 eventos. Acima disso, o rótulo da etiqueta é truncado e aparece inteiro no hover.
