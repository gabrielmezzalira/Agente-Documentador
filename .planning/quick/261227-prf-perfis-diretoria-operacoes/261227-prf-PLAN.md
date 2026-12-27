---
quick_id: 261227-prf
description: Perfis de CTO, COO e Operações (só observam) e aba Operações da COO
date: 2026-12-27
branch: feat/perfis-diretoria-operacoes
---

# Entrega 1: perfis de CTO, COO e Operações

Implementa: Sonnet 5.6. Revisa: Opus 5.6. As entregas 2 (dashboards) e 3 (salas) ficam fora daqui.

## Regras decididas
- Cargos novos em `pessoa.cargo`: `cto`, `coo`, `operacoes`. Os três são **observadores**: leem, não alteram projeto nenhum.
- `cto` e `coo` leem tudo o que o `lider` lê em Tech (`dados`) e Produto (`dev`), inclusive CS. `coo` tem também a aba Operações.
- `operacoes` lê só os projetos liberados em `operacoes_projetos`: situação, métricas, tasks e notas. Não abre Avaliações, Pessoas,
  Classificador, CS, Configurações, documento restrito da metodologia nem a agenda do projeto (tem compromissos pessoais da equipe).
- Nenhum observador vê o PTA (`subarea = 'pta'`): nem lista, nem id direto, nem nome em listagem.
- `gerente` e `operacional` não ganham nem perdem nada. `lider` e `owner` também não.
- Owner define qualquer cargo em Pessoas. A COO só troca `operacional` ↔ `operacoes`.
- O vínculo de Operações nunca usa a tabela `operacionais`: a pessoa não entra em squad, ranking, avaliação, convite nem agenda.
- Hierarquia (documentar): operacional → gerente do projeto → líder → CTO. Só conta operacional que está em projeto.

## Backend

### 1. Migração v40 (`supabase_schema.sql`, comentada, no padrão da v38/v39: preflight, comandos, conferência, rollback)
- `pessoa_cargo_check` passa a aceitar também `cto`, `coo`, `operacoes`.
- `operacoes_projetos(pessoa_id uuid → pessoa ON DELETE CASCADE, project_id uuid → projects ON DELETE CASCADE,
  criado_por uuid → pessoa ON DELETE SET NULL, criado_em timestamptz default now(), PRIMARY KEY (pessoa_id, project_id))`,
  índice em `project_id`, RLS ligado e `REVOKE ALL ... FROM PUBLIC, anon, authenticated`.
- O rollback precisa devolver quem ficou nos cargos novos para `operacional` antes de voltar a constraint, e avisar isso.
- Sem a v40: tudo o que existe hoje funciona; as rotas de `/operacoes` e a troca para cargo novo respondem 503 com mensagem clara.

### 2. Núcleo (`services/auth.py`, `services/acesso.py`)
- `nivel()`: `cto` e `coo` equivalem a `lider`; `operacoes` equivale a `operacional`. Cargo desconhecido continua -1.
- Constantes em `services/acesso.py`: `OBSERVADORES`, `DIRETORIA = ("cto", "coo")`, `GESTAO = ("gerente", "lider", "owner")`.
- **Trava central de escrita** em `get_current_pessoa` (recebe o `Request`): observador com método diferente de GET/HEAD/OPTIONS leva 403
  ("Seu perfil só acompanha os projetos, sem alterar nada."), salvo lista fechada de rotas pessoais. A lista casa método e caminho
  **exatos** (regex ancorada), nunca prefixo solto: backlog pessoal, `/perfil/conquistas/vistas`, foto própria, `/agenda/google*`,
  `/agenda/eventos` pessoais, consentimento e conexões do conector do Claude e `/operacoes/*`. Rota nova nasce bloqueada.
  Conferir em `routers/agenda.py` se alterar/apagar em `/agenda/eventos/{id}` alcança evento de projeto; se alcançar, recusar ao observador.
- `require_not_operacional` passa a recusar também `operacoes` (seguro por padrão). Novo `require_leitura_gestao`: gestão, diretoria e
  `operacoes`; usado só em leitura e sempre com checagem de projeto.
- `require_role("lider")` aceita `cto`/`coo` pela equivalência; como a escrita já está travada, só a leitura passa.
- `projetos_visiveis`: diretoria = conjunto dos projetos fora do PTA (nunca `None`); `operacoes` = vínculos de `operacoes_projetos` fora do PTA;
  tabela ausente = conjunto vazio com aviso no log. `tem_acesso` faz consulta pontual para esses cargos, sem varrer tudo.
- `papel_no_projeto` devolve o próprio cargo para observadores.
- `GET /auth/me`: se o cargo do banco for diferente do cargo da sessão, reemite o cookie com o cargo do banco (a troca feita pela COO
  ou pelo Owner vale ao recarregar a página).

### 3. Revisar TODA comparação de cargo
Rodar `grep -rnE "cargo|require_role|require_not_operacional" routers services mcp_remoto main.py` e decidir uma a uma. `cargo != "operacional"`
não pode mais significar gestão. Pontos já conhecidos:
- `projects.py`: lista (`GET /projects` tem ramo por cargo; observador usa `projetos_visiveis`), criação, `_CARGOS_GERENCIAVEIS` (não muda).
- `fotos.py`: observador só troca a própria foto. `metodologia.py`: `operacoes` não vê documento restrito.
- `tasks.py` (362, 724, 939, 981, 1019, 1394, 1490, 1494), `sprints.py:132`, `propostas.py`, `produto.py:217`, `discovery_requisitos.py`,
  `status_funcionalidade.py:117`, `conquistas.py:101`.
- `main.py`: `metricas`, `painel` passam a `require_leitura_gestao`; `avaliacoes`, `settings`, `github_integration` e os dois `/check` continuam
  fechados para `operacoes`. `pontuacao.py`: leituras de SPI e extrato abrem para `operacoes` com acesso ao projeto.
- `acompanhamento.py`: abre para `operacoes`. Observador: `subarea=pta` = 403; `operacoes` recebe só os projetos liberados, e **KPIs, grupos por
  gerente, lista de gerentes e fila são calculados só sobre eles** (filtrar em `carregar_projetos`, não na resposta); detalhe exige acesso.
- `performance.py`: abre para `operacoes`, filtrando por `projetos_visiveis` antes do cálculo; `escopo=pta` = 403 para observador; `/historico`
  exige acesso ao projeto.
- `avaliacoes.py`, `classificador.py`, `cs.py`, `metas.py`, `search.py`, `boletins.py`: diretoria não alcança PTA por id nem por listagem. No classificador, filtrar as
  listas que mostram task ou projeto (`revisao`, `baixa-confianca`, alertas e excluídas do `resumo`, `tasks/{id}`); as médias globais ficam.
- `pessoas.py`: diretoria lista pessoas sem os projetos do PTA.
- `agenda.py`: `GET /agenda/projetos/{id}` recusa `operacoes`; diretoria vê como o líder.
- `operacionais.py`: não deixa pôr no squad quem tem conta com cargo observador (409 com mensagem clara).
- MCP (`mcp_remoto/`): diretoria lista as ferramentas de liderança; `operacoes` lista `performance`, `historico_pessoa` e `acompanhamento`, não
  `historico_avaliacoes`. Para observadores, esconder as ferramentas de ação, menos as do backlog pessoal.

### 4. Rotas novas (`routers/operacoes.py`, prefixo `/operacoes`, só cargo `coo` ou `owner`, cargo exato e não por nível)
| Rota | Resposta |
|---|---|
| `GET /operacoes` | `{pessoas: [{id, nome, email, projetos: [{id, nome, subarea, entregue}]}], projetos: [{id, nome, subarea}]}`; `projetos` = não entregues, fora do PTA, por nome |
| `GET /operacoes/candidatos` | `[{id, nome, email, projetos_ativos: [nome]}]`, contas com cargo `operacional` |
| `POST /operacoes/pessoas` `{pessoa_id}` | 201 com a pessoa. 404 se não existe; 409 se não for `operacional`; 409 dizendo os projetos se estiver ativa em squad de projeto não entregue |
| `DELETE /operacoes/pessoas/{id}` | 204: apaga os vínculos e volta para `operacional`. 409 se não for `operacoes` |
| `PUT /operacoes/pessoas/{id}/projetos` `{project_ids}` | substitui os liberados e devolve a pessoa; 422 para projeto inexistente ou do PTA; 409 se a pessoa não for `operacoes` |
- Update de cargo condicionado ao cargo anterior (`.eq("cargo", ...)`), para dois cliques ao mesmo tempo não se atropelarem. E-mail comparado sem
  diferenciar maiúsculas. Tudo passa por `registrar_auditoria`.
- `PATCH /pessoas/{id}/cargo` (owner): aceita os cargos novos; ao virar `operacoes` vale a mesma regra do squad; ao sair de `operacoes` apaga os vínculos.

### 5. Testes
- `tests/test_perfis_observadores.py`: percorre **todas** as rotas de `app.routes` com método de escrita que dependem de `get_current_pessoa` e confere
  403 para os três cargos fora da lista liberada; a lista liberada é escrita por extenso no teste, para uma rota nova obrigar a decidir.
- Leitura: diretoria alcança Tech/Produto e não PTA (id direto, lista, busca, performance, acompanhamento, avaliações, classificador, CS);
  `operacoes` só o liberado, com KPIs recalculados; nada muda para os quatro cargos atuais.
- `tests/test_operacoes.py`: cada resposta da tabela, permissão por cargo, 503 sem a v40, limpeza de vínculos.

### 6. Documentação
- `docs/develop.md`: linha da v40 na tabela (Local: "—" até eu aplicar), próxima livre v41, seção da entrega e a hierarquia.
- `docudata-backend/docs/biblia-do-docudata.md` e `guia-do-sistema.md`: cargos novos, quem vê o quê, aba Operações.
- `docs/perguntas-antes-da-main.md`: pergunta 21 (cargos CTO/COO/Operações, notas visíveis para Operações e agenda da equipe visível à diretoria).

## Frontend
- `app/lib/api.ts`: `Cargo` ganha `cto`, `coo`, `operacoes`; tipos e funções das rotas de `/operacoes`.
- Novo `app/lib/cargos.ts`: `ehObservador`, `veLideranca` (owner, líder, cto, coo), `podeGerir` (owner, líder, gerente), `ehDiretoria`. **Toda** comparação de
  cargo do frontend passa por ele ou é revista; `cargo !== "operacional"` não pode mais significar gestão.
- `CARGO_LABEL`: CTO, COO, Operações. Menu: diretoria vê o mesmo que o líder; COO vê também **Operações** no grupo Trabalho; `operacoes` vê Projetos,
  Acompanhamento, Performance, Meu backlog, Documentos, Conexões. PTA some do seletor de subárea, da escolha inicial, do Acompanhamento, da
  Performance (CITi/PTA) e da busca para observadores; abrir `/pta` direto mostra aviso de sem acesso.
- Só leitura: somem todos os botões e formulários de criar, editar, mover, aprovar, gerar, importar, enviar e apagar em projeto (abas Tech e Produto),
  arrastar no Kanban, "Com você", "Definir meta", "Vincular gerente", corrigir avaliação, ações do Classificador, do CS e a chave em Configurações.
  Abrir detalhe, filtrar, exportar PDF e copiar continuam. O que sobra não pode deixar cabeçalho vazio nem texto mandando fazer algo que a pessoa não pode.
- `operacoes` no projeto: abas de quem está na equipe mais Métricas/painel, sem Agenda. Diretoria: as abas do líder.
- Tela `app/operacoes/page.tsx` (COO; owner também abre): buscar pessoa pelo nome com `BuscaPessoa` e pôr em Operações; cartão por pessoa com os projetos
  liberados e a escolha de projetos separada por Tech e Produto, com salvar explícito; "Tirar de Operações" com confirmação no `Modal` do projeto (nunca
  `window.confirm`); estados de carregando, vazio e erro; candidato em squad ativo aparece com o motivo do bloqueio.
- `app/pessoas/page.tsx`: cargos novos no filtro e no seletor do owner, com descrição; busca por nome.
- `ContaGoogle.tsx`: o texto de permissão passa a citar CTO e COO entre quem vê a agenda.
- Celular: 375 px sem rolagem lateral, alvos de toque de 44 px, seguindo os padrões de `tests/celular.test.mjs`.
- Testes: `tests/perfis-observadores.test.mjs`; e os dois testes que falham no Windows por CRLF (`fotos-perfil` e `criação continua mandando operacional_id`)
  passam a normalizar a quebra de linha na leitura, sem mudar o que verificam.

## Aceite
- `pytest -q`, `npm test`, `npx tsc --noEmit` e `npm run build` verdes; revisão do Opus em código, acesso e telas (1280 e 375 px).
- Nada na `main`; nenhuma migração em produção.
