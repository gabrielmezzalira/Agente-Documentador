---
quick_id: 261227-dsh
branch: feat/dashboards-filtros
migration: nenhuma
implementa: Sonnet 5.6 (backend e frontend em paralelo)
revisa: Opus 5.6
---

# Entrega 2: melhorias nos dashboards que já existem

Valem para líder, owner, CTO, COO e (Performance e Acompanhamento) Operações. **Nenhum cálculo de nota, SPI, status ou piso muda.** Sem tela nova, sem migração. PTA nunca entra em "Todos".

Recusado pelo usuário, não fazer: filtro "Em atraso" no Acompanhamento e perguntas P1 a P6 visíveis em Avaliações.

## Contrato (campos novos; nada é removido ou renomeado)

**GET /performance** — cada item de `projetos`:
- `subarea: str | null` (`dados` = Tech, `dev` = Produto, `pta`)
- `gerentes: [{nome, email}]`: os vinculados (`gerentes_por_projeto`); sem vínculo, o `projects.gerente_email` antigo; sem nenhum, `[]`

**GET /avaliacoes/historico** (e o retorno do PATCH, que usa a mesma montagem) — cada item:
- `subarea: str | null`
- `avaliador_id: str | null` (`gerente_id`)
- `operacional_chave: str`: e-mail do operacional em minúsculas e sem espaços; sem e-mail, o `operacional_id`. É a mesma pessoa em projetos diferentes.

**GET /acompanhamento** — `subarea` aceita também `todos` = `dados` + `dev`. Cada item de `projetos` ganha `subarea: str`.

**GET /acompanhamento/operacionais?subarea=&gerente_email=** (nova; mesmos valores, mesmo controle de acesso e mesmo 403 de PTA de `GET /acompanhamento`):
```
{ "subarea": str,
  "pessoas": [ {
    "chave": str,               # operacional_id da primeira linha (ordem de id); nunca o e-mail
    "nome": str,
    "projetos": [ {
      "projeto_id": str, "nome": str|null, "subarea": str,
      "sprint_numero": int|null,          # sprint atual do projeto
      "pts_previstos": float, "pts_concluidos": float,
      "tasks_total": int, "tasks_concluidas": int,   # só da sprint atual
      "travadas": int,
      "tasks": [ {"id","titulo","coluna","pontos","extra","travada","fora_da_sprint"} ]
    } ] } ] }
```

**GET /acompanhamento/projetos/{id}**
- `time.pessoas[]` ganha `previsto: float`, `tasks_total: int`, `tasks_concluidas: int`
- `tasks[]` ganha `operacional_id: str | null`

## Backend

- `carregar_projetos` recebe `todos` e lê `in_("subarea", ["dados","dev"])`. Extrair para uma função a escolha dos projetos da carteira (subárea, visíveis, não entregues, gerente do vínculo, filtro de gerente), usada também pela rota nova. Não copiar a regra.
- Rota nova em `services/acompanhamento_pessoas.py`, leve: não chamar `carregar_projetos` (que lê o histórico todo). Ler em lote: projetos da carteira, sprints, `escolher_sprints` para a atual, tasks da sprint atual, tasks travadas e não concluídas de qualquer sprint do projeto (as de outra sprint vêm com `fora_da_sprint: true`, contam em `travadas` e em `tasks`, nunca em pontos nem em `tasks_total`), operacionais dos projetos. Leitura paginada (`ler_tudo`, `_em_lote`), sem uma consulta por projeto.
- Quem entra: operacional ativo, mesmo sem task (aparece com zeros), e inativo só se tiver task na sprint atual ou travada. Junta por e-mail normalizado; sem e-mail, cada linha é uma pessoa. Ordena por nome. Projetos da pessoa ordenados por nome. Tasks: travadas primeiro, depois a mesma ordem de colunas do detalhe.
- **Previsto por pessoa** (rota nova e aba Time): função pura única. Se `previsto_de(sprint inteira) > 0`, a pessoa usa `previsto_de(tasks dela)`; se não, a soma das tasks normais dela. A decisão é da sprint, não da pessoa: assim a soma das pessoas mais as tasks sem responsável bate com `progresso.pts_previstos`. Extra fica fora dos pontos.
- Task dividida em Produto conta só para `tasks.operacional_id` (decisão do usuário). Não usar `divisao_de_pontos` aqui.
- Observador: `visiveis` filtra antes de qualquer conta. Operações com zero projetos recebe `pessoas: []`.
- `mcp_remoto` não muda.
- Testes: contrato de cada campo; `todos` sem PTA para líder; 403 de PTA para observador na rota nova; Operações só vê pessoas e projetos liberados, inclusive de quem está também em projeto não liberado; soma das pessoas igual ao total do projeto, com e sem foto do início; pessoa em dois projetos vira uma; homônimos com e-mails diferentes não se juntam; task dividida; travada de outra sprint; gerente operacional comum continua 403.

## Frontend

**Peça comum** `app/components/FiltroSubarea.tsx`: CITi/PTA (some quando `semPta`) e, ao lado, **Todos · Tech · Produto** (some em PTA). Usa `SegmentedControl`. Performance e Avaliações usam a mesma.

**Performance**
- `FiltroSubarea` nas ações do cabeçalho. Abaixo do cabeçalho, seletores Projeto, Gerente e Operacional. Tudo no navegador, sem nova busca.
- As opções de cada seletor respeitam a subárea e os outros seletores. Valor que deixou de existir volta para "Todos". Trocar CITi/PTA limpa os filtros.
- Gerente: o projeto entra se a pessoa for qualquer um dos gerentes dele. Operacional pelo `email` do item.
- **A posição e o "Maior contribuição" são os do ranking completo do projeto naquela sprint**, mesmo com filtro de operacional. Contagem vira "1 de 3 pessoas". Projeto aparece se a pessoa tem nota em alguma sprint; sem nota na sprint escolhida, dizer isso.
- O cartão deixa de ser um botão só. O **nome** (com a foto) é um botão que abre a evolução; a área da nota, com "Ver conta", é outro que abre a conta. Os dois com `aria-expanded`, alvo de 44 px e independentes. O nome precisa parecer clicável (sublinhado leve ou "Ver evolução").
- `app/components/performance/EvolucaoNota.tsx`: usa só `projeto.sprints`, já carregado. Da sprint mais antiga para a mais nova: gráfico de linha pequeno em SVG, com rótulo de cada valor, e a lista com sprint, nota e a variação contra a nota anterior ("+3,2", "−1,5", "igual"). Sprint sem nota aparece como "sem nota" e não vira zero. Se a versão da régua (`explicacao.regua.versao`, ausente = 1) mudou entre as duas, não mostrar variação e dizer "regra diferente". Uma sprint só: dizer que ainda não há o que comparar. Diz qual visão (A ou B) está na tela.
- **Visão da nota** recolhida por padrão: rótulo, seletor A/B compacto e botão **Explicar**. Aberta, mostra o conteúdo de hoje, inteiro e no mesmo tamanho; o botão vira "Recolher".

**Avaliações**
- `FiltroSubarea` no cabeçalho (padrão CITi). Seletores Projeto, Sprint (continua dependendo do projeto), Avaliador (`avaliador_id`) e Operacional (`operacional_chave`), com a mesma regra de opções.
- Em cada projeto, a sprint mais recente **entre as filtradas** fica aberta e as outras recolhidas. O título do grupo é um botão com `aria-expanded`, mostra quantas avaliações há, e o que a pessoa abriu ou fechou à mão se mantém depois de editar uma nota.

**Acompanhamento**
- Seletor **Todos · Tech · Produto · PTA** (PTA some para observador), abrindo em Todos. Em Todos, a linha do projeto mostra a subárea.
- "Abrir projeto" do detalhe usa a `subarea` do projeto, nunca `todos`.
- Aba **Por operacional**, ao lado de "Por gerente", que só busca quando aberta e refaz a busca ao mudar subárea ou gerente (resposta antiga descartada). Seletores Projeto e Operacional. Cada pessoa: nome com foto, pontos feitos e previstos com barra, travadas, projetos. Botão para ver as tasks, agrupadas por projeto; nome do projeto abre o detalhe. Com filtro de projeto, os números da pessoa são só dele. Sem task: "Sem task na sprint atual". Task de outra sprint marcada como tal.
- Aba Time do detalhe: feito de previsto, tasks concluídas de total, e as tasks da pessoa ao expandir (por `operacional_id`). O piso continua. Tasks sem responsável aparecem em uma linha própria no fim.

**Geral**
- 375 px: seletores ocupam a largura, nada com rolagem lateral, alvos de 44 px.
- `useMemo` e funções puras de filtro em `app/lib/filtrosDashboard.ts`, para testar de verdade em `node --test` e não só por texto do código. Se o projeto não consegue importar `.ts` nos testes, seguir o padrão que já existe.
- Reaproveitar `components/ds`, `Avatar`, `nomeCurto`. Sem biblioteca nova.

## Documentos
Backend atualiza `docs/develop.md` (seção da entrega, sem migração) e a Bíblia (2.9, 5.4 e as seções das três telas) e o guia.

## Regras para quem implementa
- Não commitar, não trocar de branch, não subir nem parar servidores, não rodar `npm run build`, não tocar em `.env`, no banco nem em `ambiente-local/`.
- Depois de `npx tsc --noEmit`, rodar `git checkout -- docudata-frontend/tsconfig.tsbuildinfo`.
- Backend mexe só em `docudata-backend/` e `docs/`. Frontend, só em `docudata-frontend/`.
- Português com acentos na interface e nos comentários; comentários curtos, só onde a regra não é óbvia.
