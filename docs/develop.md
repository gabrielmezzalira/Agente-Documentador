# Branch `develop`: fluxo e pendências para a produção

A `main` é o deploy (Railway e Vercel) e só recebe código com o aval de Gabriel.
A `develop` junta e testa as entregas antes disso.

**Próxima etapa:** agenda no Meu backlog. O ponto de partida está em [Agenda no Meu backlog](#agenda-no-meu-backlog).

## Fluxo de cada entrega

1. Criar a branch a partir da `develop` atualizada.
2. Implementar, documentar aqui e testar a branch (**pré-merge**).
3. `git merge --no-ff` na `develop`, sem PR por enquanto.
4. Repetir os testes na `develop` (**pós-merge**) e só então fazer o push dela.
5. Criar a próxima branch a partir da `develop`.

Testes: `pytest -q` no backend; `npm test` e `npm run build` no frontend. Se houver
migração, ela também é aplicada no Supabase local antes do merge.

## Banco de dados

O SQL fica em `docudata-backend/supabase_schema.sql`, em blocos comentados, e **não roda
sozinho**. Para levar à produção, com o aval de Gabriel, no SQL Editor do Supabase:

1. rodar o preflight do bloco (somente leitura) e conferir o resultado esperado;
2. rodar os comandos da migração, sem o `-- ` do início das linhas e sem o rollback;
3. rodar a conferência;
4. só depois publicar o código e marcar a tabela abaixo.

As migrações vão em ordem crescente. A próxima livre é a **v35**.

| Migração | O que muda | Requer | Sem ela | Rollback | Local | Produção |
|---|---|---|---|---|---|---|
| v32 | Coluna `backlog_pessoal.checklist` (`jsonb`, obrigatória, padrão `[]`) | v18 | Backlog funciona; salvar checklist responde 503 | Remove a coluna e apaga os checklists salvos | aplicada em 2026-12-26 | **pendente** |
| v33 | Amplia os tipos aceitos em `produto_links` (`prd`, `discovery`, `claude`) | v30 | Aba Onboarding abre e os tipos antigos funcionam; salvar um tipo novo responde 503 | Apaga os links dos três tipos novos e volta a regra antiga | aplicada em 2026-12-26 | **pendente** |
| v34 | Tabela `google_agenda_conexoes` (conexão de cada pessoa com o Google Calendar) | tabela `pessoa` | Aba Agenda abre sem o Google; conectar responde 503 | Apaga as conexões; todos conectam de novo. Nada muda no Google | aplicada em 2026-12-26 | **pendente** |

Esta tabela começa na v32. Ela não diz se as anteriores estão em produção: confira com o
preflight de cada bloco.

## Entregas na `develop`

### Checklist no Meu backlog (2026-12-26)

- **Branch:** `feat/backlog-checklist`. **Migração:** v32.
- **O que faz:** cada item aceita até 50 passos de até 300 caracteres, marcados direto no card.
  Checklist incompleto não impede concluir o item.
- **API:** `POST /backlog` e `PATCH /backlog/{id}` aceitam `checklist: [{texto, done}]`. No
  `PATCH` vai a lista inteira, e a lista vazia apaga o checklist. As respostas sempre trazem o campo.
- **Código:** `docudata-backend/routers/backlog.py`, `docudata-frontend/app/backlog/`.
- **Detalhes:** `.planning/quick/261226-o7p-checklist-nos-itens-do-meu-backlog/`.

### Dependências do frontend com falha de segurança (2026-12-26)

- **Branch:** `fix/deps-frontend`. **Migração:** nenhuma.
- **O que muda:** `next` 15.5.28 → 15.5.31, `es-toolkit` 1.52.0 → 1.54.0 (gravidade alta) e
  `semver` 7.8.5 → 7.8.6. O `npm audit` de produção volta a zero.
- **Pendente:** `pillow` 13.0.0 (backend); ver a exceção abaixo.

### Aba Onboarding (2026-12-26)

- **Branch:** `feat/onboarding-links`. **Migração:** v33.
- **O que faz:** projetos de Tech e PTA ganham a aba Onboarding, com descrição, cliente, decisor,
  pontos focais, pasta do Drive e os links do projeto. Produto cadastra os links na aba Links.
- **Produto para Tech:** os links são do projeto, então seguem com ele ao mudar de subárea. Nada é copiado.
- **Se precisar voltar o código:** rode antes o `DELETE` do rollback da v33 (e copie os links).
  O backend anterior não conhece os tipos novos e a tela de Produto do projeto deixa de carregar.
- **Acesso:** todo o time do projeto lê; só a gestão grava. O PRD é um link, não um texto no DocuData.
- **API:** `GET /onboarding/projetos/{id}`, `PUT /onboarding/projetos/{id}/links` com `{tipo, url}`
  (um link por tipo, só `https://`) e `DELETE /onboarding/links/{id}`.
- **Código:** `docudata-backend/routers/onboarding.py`, `docudata-backend/services/produto/links.py`,
  `docudata-frontend/app/components/OnboardingTab.tsx` e `components/produto/links.ts`.
- **Detalhes:** `.planning/quick/261226-onb-aba-onboarding/`.

### Aba Links em Produto (2026-12-26)

- **Branch:** `feat/produto-aba-links`. **Migração:** nenhuma nova; usa a v33.
- **O que muda:** os links saem do topo do projeto de Produto e ficam na aba Links, com uma linha
  para cada acesso. Nenhum é obrigatório. A aba só existe em Produto, e o operacional a vê sem editar.
- **Tech e PTA:** continuam vendo os mesmos links na aba Onboarding.
- **Código:** `docudata-frontend/app/components/produto/ListaLinks.tsx`, usado pelas duas abas.

### Documentação inicial e Passagem de projeto (2026-12-26)

> O lugar na tela e a geração por IA mudaram na entrega seguinte, "Documentação Inicial só por arquivo".

- **Branch:** `feat/documentacao-inicial`. **Migração:** nenhuma. O documento fica em `generated_docs`,
  com `doc_type = 'documentacao_inicial'`, e segue com o projeto quando ele muda de subárea.
- **O que faz:** explica contexto, problema, regras de negócio, achados do discovery, escopo inicial e
  pontos em aberto. Pode ser gerada por IA (1 a 5 arquivos) ou ser um arquivo pronto, sem IA.
- **Onde:** aba Documentos em Produto; aba Onboarding em Tech e PTA. Só a gestão cria; o time todo lê.
- **Fonte:** o texto inteiro dos arquivos, inclusive tabelas do DOCX, com segredos conhecidos removidos.
  Até 300 mil caracteres somados; acima disso recusa, em vez de cortar. O arquivo original não é guardado.
- **Renomeado:** o documento "Onboarding" passa a se chamar "Passagem de Projeto". O valor no banco
  continua `onboarding`, então os documentos já gerados não mudam. No painel, o rótulo também muda.
- **API:** `POST /onboarding/projetos/{id}/documentacao-inicial`, multipart com `modo` (`gerar` ou
  `pronto`), `arquivos` e `observacoes`.
- **Código:** `docudata-backend/services/documentacao_inicial.py` e
  `docudata-frontend/app/components/DocumentacaoInicial.tsx`.

### Documentação Inicial só por arquivo (2026-12-26)

Ajusta a entrega anterior. **Branch:** `feat/documentacao-inicial-ajustes`. **Migração:** nenhuma.

- **Envio:** a gestão envia um arquivo pronto. Antes, a tela lista as seis seções que ele deve conter;
  o sistema não confere o conteúdo.
- **Lugar:** em "Materiais do projeto", com os links: aba Links em Produto, aba Onboarding em Tech e PTA.
  Saiu das listas da aba Documentos.
- **Nome fixo:** a API recusa trocar o nome ou a sprint, e recusa criá-la como documento manual.
- **Business Case:** não aparece no Onboarding de Tech. O link não é apagado e continua em Produto e PTA.

### Exceção do `pillow` na auditoria do CI (2026-12-26)

- **Branch:** `fix/pip-audit-pillow`. **Migração:** nenhuma. **Para o Gabriel conferir.**
- **O que muda:** o `pip-audit` do CI ignora só a CVE-2026-137940. Qualquer outra falha continua reprovando.
- **Por quê:** não há versão corrigida (a 13.0.0 é a mais recente e é afetada). A falha derruba o programa em
  divisões do `ImageMath`, que nem o nosso código nem as bibliotecas do backend usam.
- **Proteção:** `docudata-backend/tests/test_pillow_imagemath.py` reprova se o código do backend passar a usar o `ImageMath`.
- **Quando remover:** ao sair uma versão acima da 13.0.0 com a correção, atualizar o `requirements.txt`,
  tirar o `--ignore-vuln` de `.github/workflows/ci.yml` e apagar o teste.

### Aba Agenda em Tech e PTA, com Google Calendar (2026-12-26)

- **Branches:** `feat/agenda-tech-pta` (aba e eventos à mão, substituídos) e `feat/agenda-google-calendar`.
  **Migração:** v34. **Precisa de configuração no Google:** ver abaixo.
- **O que faz:** espelha o Google Calendar da equipe do projeto, em dia, semana ou mês. Cada pessoa conecta a
  própria conta. Atualiza a cada minuto enquanto a aba está aberta.
- **Filtros:** Geral (projeto e todos os membros), Projeto, e Membros (um ou vários, marcados um a um).
- **Compromisso do projeto:** vira um evento no Google de quem marcou, com toda a equipe convidada, então aparece
  na agenda de todos, inclusive de quem não conectou a conta. O Google envia o convite por e-mail.
- **Recursos:** clicar no horário para criar, arrastar, esticar, repetição, dia inteiro e link do Meet.
- **Quem marca:** todo o time do projeto. Cada um só edita e apaga o que criou, inclusive a gestão.
- **Evento criado direto no Google:** entra no filtro Projeto quando o dono clica em "É deste projeto", o que
  também convida a equipe. Quem entra na equipe depois é chamado em "Convidar quem falta".
- **Equipe:** operacionais ativos e gerentes do projeto. Líder e owner veem a agenda, mas não são convidados.
- **Privacidade:** os colegas veem só o título e o horário dos compromissos pessoais. "Particular" aparece como
  "Ocupado". A tela avisa isso antes de conectar. Os compromissos não são gravados no DocuData.
- **Chave de acesso:** o refresh token fica criptografado com `DOCUDATA_SECRETS_KEY`. Trocar essa chave obriga
  todos a conectar de novo.
- **Eventos de Produto:** quando o projeto muda de subárea, os eventos cadastrados lá aparecem só para leitura. A
  agenda de Produto não usa o Google e segue como estava.
- **Limites:** só a agenda principal de cada conta; na série, dá para mudar um compromisso ou todos, não "este e os
  seguintes".
- **Dependências novas:** `@fullcalendar/*` 6 (licença MIT), carregado só na aba.
- **API:** `GET /agenda/projetos/{id}?de=&ate=` (até 45 dias), `POST .../eventos`, `PATCH` e `DELETE
  .../eventos/{evento}`, `POST .../eventos/{evento}/projeto`; conta em `POST /agenda/google/conectar`,
  `GET /agenda/google/callback` e `DELETE /agenda/google`.
- **Código:** `docudata-backend/routers/agenda.py`, `services/agenda_equipe.py` e `services/google_agenda.py`;
  `docudata-frontend/app/components/AgendaTab.tsx` e `components/agenda/`.
- **Também muda em Produto:** apagar o título, a data ou o tipo de um evento pela API responde 422, em vez de 500.
- **Testado até aqui:** com um Google simulado. **Falta testar com contas reais do Google.**

**Configurar o Google (uma vez, por quem administra o Google Cloud do CITi)**
1. No Google Cloud Console, em um projeto da organização `citi.org.br`, ativar a **Google Calendar API**.
2. Na tela de consentimento OAuth, escolher o tipo **Interno**. Assim só contas do CITi conectam, sem a
   verificação do Google.
3. Criar uma credencial OAuth do tipo **Aplicativo da Web**, com os URIs de redirecionamento
   `http://localhost:3000/api/agenda/google/callback` e `{endereço do frontend}/api/agenda/google/callback`.
4. No backend, preencher `GOOGLE_CALENDAR_CLIENT_ID` e `GOOGLE_CALENDAR_CLIENT_SECRET`, e conferir se
   `FRONTEND_URL` é o endereço do frontend.

## Próxima etapa

### Agenda no Meu backlog

Ainda não começou. Criar a branch a partir da `develop`; se precisar de migração, é a v35.

**O que foi pedido**
- Agenda semanal também no Meu backlog, com a agenda dos projetos da pessoa e a da equipe.

**Decidido**
- Tasks de Tech e PTA não terão prazo; a agenda mostra só eventos.
- "Equipe" são os colegas dos mesmos projetos.
- Os compromissos vêm do Google Calendar, com as mesmas regras de privacidade da aba Agenda.

**Em aberto (perguntar antes de implementar)**
- Se o Meu backlog ainda precisa de agenda, já que a aba do projeto passou a mostrar a da equipe.

**Cuidado**
- A spec `docs/superpowers/specs/2026-12-08-cronograma-projeto-design.md` trata de um tema próximo, mas não foi
  implementada. Ela propõe outra tabela (`eventos_projeto`) e deixa PTA de fora.

## Para depois

### Gerar a Documentação Inicial com IA

Está pronta no servidor e bloqueada. Na tela, a opção aparece sem poder ser escolhida; a API responde 403.

**Decisões já tomadas**
- Usa só os arquivos enviados (1 a 5: DOCX, PDF com texto, TXT ou MD), nunca registros de sprint ou commits.
- Lê o texto inteiro, sem a extração em seis campos, que perderia regras de negócio.
- Mesmas seis seções do aviso. O que faltar vira "Não informado no material enviado."
- Orientações opcionais do gerente; segredos conhecidos são removidos antes de ir para a IA.
- Recusa material acima de 300 mil caracteres e resposta cortada, em vez de salvar incompleto.

**Para liberar**
1. `GERACAO_IA_LIBERADA = True` em `docudata-backend/services/documentacao_inicial.py`.
2. Devolver à tela o envio de vários arquivos e as orientações. A versão pronta está no commit `4cc6e4b`,
   em `DocumentacaoInicial.tsx` e em `criarDocumentacaoInicial` (`lib/api.ts`).
3. Avaliar a qualidade com um PRD real: até aqui a IA só foi testada com resposta simulada.
