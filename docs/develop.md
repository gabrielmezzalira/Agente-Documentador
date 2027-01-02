# Branch `develop`: fluxo e pendências para a produção

A `main` é o deploy (Railway e Vercel) e só recebe código com o aval de Gabriel.
A `develop` junta e testa as entregas antes disso.

> **IMPORTANTE:** antes do merge na `main`, Gabriel precisa responder a **todas** as perguntas de
> [`perguntas-antes-da-main.md`](perguntas-antes-da-main.md). Uma sem resposta impede o merge.
> Toda entrega nova que depender de uma decisão dele acrescenta a pergunta lá.

**Próxima etapa:** as respostas que faltam e o aval de Antonio para o merge (PR 29). Tudo o que foi entregue já está na `develop`.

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

As migrações vão em ordem crescente. A próxima livre é a **v47**.

| Migração | O que muda | Requer | Sem ela | Rollback | Local | Produção |
|---|---|---|---|---|---|---|
| v32 | Coluna `backlog_pessoal.checklist` (`jsonb`, obrigatória, padrão `[]`) | v18 | Backlog funciona; salvar checklist responde 503 | Remove a coluna e apaga os checklists salvos | aplicada em 2026-12-26 | aplicada em 2026-12-29 |
| v33 | Amplia os tipos aceitos em `produto_links` (`prd`, `discovery`, `claude`) | v30 | Aba Onboarding abre e os tipos antigos funcionam; salvar um tipo novo responde 503 | Apaga os links dos três tipos novos e volta a regra antiga | aplicada em 2026-12-26 | aplicada em 2026-12-29 |
| v34 | Tabela `google_agenda_conexoes` (conexão de cada pessoa com o Google Calendar) | tabela `pessoa` | Aba Agenda abre sem o Google; conectar responde 503 | Apaga as conexões; todos conectam de novo. Nada muda no Google | aplicada em 2026-12-26 | aplicada em 2026-12-29 |
| v35 | Coluna `google_agenda_conexoes.agenda_liberada_em` (permissão para mostrar a agenda à equipe) | v34 | Como sem a v34: a Agenda abre sem o Google | Remove a coluna; cada um precisa permitir de novo | aplicada em 2026-12-26 | aplicada em 2026-12-29 |
| v36 | Fecha `backlog_pessoal` para as chaves públicas do Supabase (RLS e `REVOKE`) | v18 | Tudo funciona, mas quem tiver a chave anon lê o backlog de todos | Volta a expor a tabela | aplicada em 2026-12-26 | aplicada em 2026-12-29 |
| v37 | Fecha todas as tabelas e views para as chaves públicas do Supabase, inclusive as que forem criadas depois | v36 | Tudo funciona, mas quem tiver a chave anon lê e altera quase tudo | Reabre tabela por tabela | aplicada em 2026-12-26 | **pendente** |
| v38 | Colunas `tech_lead` e `builder_experiente` em `operacionais` | — | O perfil funciona sem essas duas medalhas; marcar a função no squad responde 503 | Remove as colunas e apaga as marcações | aplicada em 2026-12-27 | aplicada em 2026-12-29 |
| v39 | Tabela `conquistas_vistas` e coluna `pessoa.conquistas_iniciadas_em` | — | O perfil funciona, mas nenhum aviso de conquista aparece | Remove a tabela e a coluna; ao refazer, todos recomeçam sem avisos antigos | aplicada em 2026-12-27 | aplicada em 2026-12-29 |
| v40 | `pessoa.cargo` aceita `cto`, `coo` e `operacoes`; tabela `operacoes_projetos` | — | Tudo o que existe funciona; a aba Operações e a troca para cargo novo respondem 503 | Quem está nos cargos novos volta a operacional; apaga os projetos liberados | aplicada em 2026-12-27 | aplicada em 2026-12-29 |
| v41 | Tabela `pedidos_sala` | — | Tudo o que existe funciona; a tela Salas responde 503 | Apaga todos os pedidos e reservas | aplicada em 2026-12-27 | aplicada em 2026-12-29 |
| v42 | Em `pedidos_sala`: projeto opcional, situação `cancelado`, colunas `cancelado_em`, `evento_id` e `sala_chave`, e uma reserva aprovada por sala e horário (extensão `btree_gist`) | v41 | A tela Salas responde 503; o resto funciona | Apaga os pedidos sem projeto e os cancelados | aplicada em 2026-12-27 | aplicada em 2026-12-29 |
| v43 | Tabela `projeto_documentos_contrato`, função `vincular_documentos_contrato` e colunas `origem` e `origem_documento_id` em `funcionalidades` | — | Tudo o que existe funciona; anexar contrato e PRD e criar projeto de Tech ou Produto pelo formulário novo respondem 503 | Apaga o registro e o texto dos contratos e PRDs e a origem das funcionalidades; os arquivos ficam no bucket | **pendente** | no ar: rotas de leitura conferidas em 2027-01-01 |
| v44 | Tabelas `projeto_ritos` e `sprint_relatorios` e coluna `projects.codigo_agenda` (ritos dos projetos de Tech) | v34 e v35 para ler a agenda | As telas de ritos não aparecem e as rotas respondem 503; o resto funciona | Apaga o registro de todas as reuniões, os relatórios das sprints e os códigos; as atas e os eventos do Google ficam | pendente | no ar: rotas de leitura conferidas em 2027-01-01 |
| v45 | `cs_documentos.tipo` aceita `csat` | v29 | Anexar resposta de CSAT/NPS responde erro | Exige apagar ou retipar os anexos de CSAT/NPS antes | pendente | a conferir |
| v46 | Tabelas `cs_extracoes`, `cs_projeto_campos`, `cs_retratos`, `cs_perguntas_agente`, `cs_agente_chamadas`, `cs_agente_estado`, `cs_drive_arquivos`, `projeto_origens`, `cs_oportunidades`, `cs_oportunidades_analises` e `projeto_documentos_dispensados`; `cs_documentos.tipo` aceita `prd`, `repasse_feedback` e `csat` | v29, v43, v44 e v45 | Tudo o que existe funciona; as rotas do agente respondem 503, a tela de CS segue como era e anexar um PRD pelo CS falha | Apaga a cronologia, as extrações, a definição de sucesso (inclusive a editada) as respostas do CS, a leitura da pasta do Drive, todas as oportunidades e a ligação entre projetos de Produto e Tech (os arquivos do Drive ficam) | testada num Postgres descartável em 2027-01-01 | **pendente** |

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
  /agenda/eventos/{evento}`, `POST .../eventos/{evento}/projeto`; conta em `POST /agenda/google/conectar`,
  `GET /agenda/google/callback`, `GET` e `DELETE /agenda/google`, `POST` e `DELETE /agenda/google/permissao`.
- **Código:** `docudata-backend/routers/agenda.py`, `services/agenda_equipe.py` e `services/google_agenda.py`;
  `docudata-frontend/app/components/agenda/`.
- **Também muda em Produto:** apagar o título, a data ou o tipo de um evento pela API responde 422, em vez de 500.
- **Testado:** com um Google simulado e, no ambiente local, pelo usuário com conta real.

**Configurar o Google (uma vez, por alguém com conta do CITi)**
1. No [Google Cloud Console](https://console.cloud.google.com), criar ou abrir um projeto da organização
   `citi.org.br` e ativar a **Google Calendar API**.
2. Em **Google Auth Platform**, preencher os dados do app e, em **Público-alvo**, escolher **Interno**. Assim só
   contas do CITi conectam, sem a verificação do Google.
3. Em **Clientes**, criar um do tipo **Aplicativo da Web**, com os URIs de redirecionamento autorizados
   `http://localhost:3000/api/agenda/google/callback` e `http://localhost:3000/api/auth/google/callback`. Para a
   produção, os mesmos dois caminhos com o endereço do frontend.
4. No `.env` do backend, preencher `GOOGLE_CALENDAR_CLIENT_ID` e `GOOGLE_CALENDAR_CLIENT_SECRET`, e conferir se
   `FRONTEND_URL` é o endereço do frontend. Reiniciar o backend.

Se a opção Interno não aparecer, o projeto não está na organização. Dá para testar com **Externo** em modo de
teste, incluindo cada conta em **Usuários de teste**; nesse modo a conexão expira em 7 dias.

**Testar com contas reais no ambiente local:** as contas do banco local têm e-mail `@teste.local`, que não existe.
Conectar a conta real das duas pessoas antes de marcar algo no projeto, para o convite ir ao e-mail certo. Os
convites são de verdade.

### Conta Google no perfil (2026-12-26)

- **Branch:** `feat/conta-google-no-perfil`. **Migração:** v35.
- **Meu perfil** (`/perfil`): página nova, aberta pelo nome no menu. Mostra os dados da pessoa e conecta a conta
  Google do CITi. Conectar ali não mostra nada aos colegas.
- **Na Agenda:** quem já conectou clica em "Permitir acesso"; quem não conectou conecta ali, e isso já permite. O
  aviso do que os colegas verão vem antes das duas opções.
- **Retirar:** "Parar de mostrar minha agenda" mantém a conta conectada; "Desconectar", no perfil, apaga a conexão.
- **Só contas do CITi:** o servidor recusa e-mails fora de `GOOGLE_CALENDAR_DOMINIO` (padrão `citi.org.br`).
- **Trocar de conta** pede a permissão de novo; reconectar a mesma mantém.

### Agenda no Meu backlog (2026-12-26)

- **Branch:** `feat/agenda-meu-backlog`. **Migração:** nenhuma nova; usa a v34 e a mesma configuração do Google.
- **O que faz:** o Meu backlog ganha a visão **Agenda**, ao lado do **Quadro**. Junta os compromissos de todos os
  projetos em que a pessoa é gerente ou está na equipe. Projetos entregues ficam de fora.
- **Quem vê:** Gerente, Líder e Owner, como o resto do Meu backlog. Líder e Owner só veem ali os projetos em que
  trabalham; sem nenhum, a agenda mostra só a deles.
- **Filtros:** Minha agenda (padrão), Meus projetos, Equipe (colegas desses projetos) e Geral. Projetos e colegas
  podem ser marcados um a um. O calendário dos colegas só é lido quando o filtro precisa dele.
- **Marcar:** escolhendo um projeto, convida a equipe dele; sem projeto, fica só na agenda da pessoa.
- **Projetos de Produto:** os eventos cadastrados lá aparecem só para leitura, e não dá para marcar neles por aqui.
- **API:** `GET /agenda/minha?de=&ate=&equipe=` e `POST /agenda/eventos` (compromisso pessoal). Editar e apagar
  passaram a `PATCH` e `DELETE /agenda/eventos/{evento}`, sem o projeto no endereço.
- **Código:** a tela é a mesma da aba do projeto, em `docudata-frontend/app/components/agenda/Agenda.tsx`.

### Ajustes da agenda, login pelo Google e segurança (2026-12-26)

- **Branch:** `feat/agenda-ajustes`. **Migração:** nenhuma. **Precisa de um URI novo no Google:**
  `{endereço do frontend}/api/auth/google/callback` (ver "Configurar o Google").
- **Meu backlog:** a Agenda mostra só a da própria pessoa, sem filtros. Substitui os filtros da entrega anterior.
  `GET /agenda/minha` não aceita mais `equipe` e nunca lê o calendário de colegas.
- **Abas em Tech e PTA:** Sprints, Onboarding, Visão geral, Tasks, Agenda, Documentos, Escopo, Métricas, Tecnologias e
  Configurações.
- **Pedir sala:** botão bloqueado na Agenda do projeto, visível só para o gerente dele.
- **Login:** "Entrar com o Google do CITi" abre a escolha de contas do navegador. E-mail e senha continuam. Entra
  quem já tem conta com aquele e-mail; quem não tem vai para o cadastro. Não dá acesso ao Calendar: isso segue sendo
  pedido no perfil ou na Agenda.
- **Cadastro:** exigia confirmar o e-mail pelo Google do CITi. **Mudou em 2026-12-29:** ver "Cadastro sem exigir o Google".
- **API:** `GET /auth/google/entrar`, `GET /auth/google/callback` e `GET /auth/google/cadastro`. As rotas de cadastro
  não recebiam mais `email` (voltaram a receber em 2026-12-29).

**Segurança das credenciais do Google**

| Ponto | Situação |
|---|---|
| Senha do Google | Nunca passa pelo DocuData: é digitada só na página do Google |
| Chave de acesso ao Calendar | Cifrada no banco, nunca enviada ao navegador; tabela fechada para as chaves públicas do Supabase |
| Alcance | **Reduzido** de `calendar.events` para `calendar.events.owned`: só agendas da própria pessoa. Quem conectou antes precisa desconectar e conectar para reduzir |
| Contas aceitas | **Reforçado:** confere o Workspace (`hd`) no token do Google, além do final do e-mail |
| Sessão | **Corrigido:** o cookie ia em pedidos de outros sites (`SameSite=None`), que poderiam liberar a agenda de alguém logado. Agora é `Lax` |
| Cadastro com o e-mail de outra pessoa | **Em aberto por decisão de 2026-12-29:** o Google voltou a ser opcional no cadastro |

Pendente, antes da produção:

- **Contas antigas:** foram criadas sem confirmar o e-mail. Um Owner deve conferir a lista em **Pessoas**.
- **`DOCUDATA_SECRETS_KEY`:** a da produção precisa ser própria, diferente da local. Quem tiver a chave e o banco lê
  as agendas. Se já for própria, não trocar: ela também protege a chave Gemini, que teria de ser cadastrada de novo.
- **Senha:** o mínimo é de 6 caracteres, e redefini-la não encerra sessões abertas, que duram até 8 horas.
- **Tabelas abertas às chaves públicas:** resolvido no código pela v37; falta aplicar na produção.
- **CSP:** ainda só registra violações, sem bloquear.

### Meu backlog para o operacional (2026-12-26)

- **Branch:** `feat/backlog-operacional`. **Migração:** v36.
- **O que faz:** o operacional passa a ter o **Meu backlog**, com o Quadro e a Agenda. A lista é individual: cada
  pessoa só vê e altera os próprios itens, e nem gerente, líder ou owner vê a dos outros. A Agenda ali também é só a
  da pessoa.
- **Privacidade:** a tabela não tinha RLS. A v36 fecha o acesso pelas chaves públicas do Supabase.

### Tabelas fechadas para as chaves públicas (2026-12-26)

- **Branch:** `feat/fechar-tabelas`. **Migração:** v37. Nenhuma tela ou rota muda.
- **O problema:** no banco local, a chave anon do Supabase lia 67 das 69 tabelas e views, inclusive `pessoa`, com o
  hash das senhas. O frontend não usa essa chave, então o risco era ela vazar.
- **O que faz:** liga a RLS nas tabelas que faltavam, retira o acesso das chaves públicas a tudo e faz as tabelas novas
  nascerem fechadas. O backend usa a service_role e não é afetado.
- **Antes da produção:** conferir se algum outro sistema lê o banco direto, com a chave anon. Se houver, ele para.
- **Tabela nova:** ligar a RLS na migração que a cria. O teste `test_schema_rls.py` cobra isso.

### Troféus, medalhas e projetos no Meu perfil (2026-12-27)

- **Branch:** `feat/perfil-conquistas`. **Migração:** v38. Usa também `projeto_encaminhamentos`, da v8.
- **O que faz:** Meu perfil mostra os projetos da pessoa, com papel e situação, e 11 conquistas em 18 peças. A aba
  Certificados aparece bloqueada, "em breve".
- **Quem vê:** só quem conectou a conta Google do CITi, e cada um só o próprio perfil. Conexão expirada continua valendo.
- **Regras e desenhos:** cada peça está em [`TROFEUS-E-MEDALHAS.md`](../TROFEUS-E-MEDALHAS.md). Os SVGs entram em
  `docudata-frontend/public/conquistas/`; se um falhar, a tela mostra um provisório.
- **Calculadas, não gravadas:** desfazer uma entrega ou reabrir uma avaliação corrige as conquistas.
- **PTA** não conta. Quem saiu antes do fim ganha o troféu do projeto.
- **Tech lead e builder experiente:** a gestão marca em Configurações do projeto, na lista de operacionais.
- **Top performance:** maior nota do squad (visão A) a cada duas sprints fechadas do projeto, na ordem: 1ª e 2ª, 3ª e
  4ª. Exige duas pessoas com nota; empate premia todos. Só a quantidade de vezes sai do servidor.
- **Mudança de área:** passar o projeto entre Produto e Tech agora guarda a data, a origem e quem mudou. Quem estava no
  projeto antes e depois conta nas duas áreas.
- **Limites:** passagens anteriores a esta entrega não têm registro. Projeto excluído e gerente desvinculado somem do
  perfil, porque o vínculo é apagado do banco.
- **API:** `GET /perfil/conquistas`; `PATCH /operacionais/{id}` aceita `tech_lead` e `builder_experiente`.
- **Código:** `docudata-backend/services/conquistas.py`, `docudata-frontend/app/components/conquistas/`.

### Aviso de conquista (2026-12-27)

- **Branch:** `feat/conquistas-animadas`. **Migração:** v39.
- **O que faz:** os 18 desenhos definitivos entram no Meu perfil (96 px nos cards, 48 px na lista de projetos), e a
  pessoa vê uma animação quando ganha uma peça, uma de cada vez. Fecha no botão, no Esc ou clicando fora.
- **Uma única vez por pessoa:** `conquistas_vistas` guarda cada aviso quando ele abre. Projeto em andamento e finalizado
  contam por projeto; as peças com nível, por nível. Perder e ganhar de novo não repete.
- **Quem já tinha conquistas:** no primeiro acesso depois da v39, tudo o que a pessoa já tem fica como visto, sem aviso.
  Vale também sem a conta Google conectada. Conta criada depois da v39 recebe todos os avisos.
- **Quando aparece:** em qualquer tela. A consulta é feita ao abrir o app, no máximo uma vez por hora em cada navegador,
  e sempre ao abrir Meu perfil. Espera a pessoa fechar outra janela ou parar de digitar. Com "reduzir movimento" ligado
  no aparelho, mostra a peça parada.
- **Simular no local:** com a conta Google conectada, abrir Meu perfil uma vez, apagar as linhas da pessoa em
  `conquistas_vistas` e recarregar. Os avisos do que ela já tem aparecem de novo.
- **Limite:** o que a pessoa ganhar entre a v39 e o primeiro acesso dela também fica como visto, sem aviso.
- **API:** `GET /perfil/conquistas` traz `novas`; `POST /perfil/conquistas/vistas` guarda o que já apareceu.
- **Código:** `docudata-frontend/app/components/conquistas/AvisoConquista.tsx`; `ganhas` e `novas` em
  `docudata-backend/services/conquistas.py`.

### Uso no celular (2026-12-27)

- **Branch:** `feat/celular`. **Migração:** nenhuma. **Backend:** sem mudança.
- **O problema:** a barra superior era mais larga que o celular e encolhia todas as telas internas para cerca de metade
  da largura. O menu lateral sumia abaixo de 1024 px, sem nada no lugar. Os quadros só moviam cards arrastando, o que o
  navegador não faz com o dedo.
- **Menu:** abaixo de 1024 px abre pelo botão da barra superior, com as mesmas telas, a troca de área, o perfil e o Sair.
- **Mover sem arrastar:** Meu backlog, Tasks e Kanban de Sprint têm um seletor de coluna em cada card; onde há ordem, também
  setas de subir e descer. Aparecem só em tela de toque ou estreita; com mouse continua só o arrasto. As confirmações e
  permissões são as mesmas. Componente: `app/components/MoverCard.tsx`.
- **Agenda:** no celular abre no Dia, com Semana e Mês à mão.
- **Formulários:** campos com 16 px, para o iPhone não aproximar a tela, e um campo por linha nas tabelas de Planning,
  Review e Retrospectiva (`app/components/LinhaForm.tsx`).
- **Conferido:** todas as telas em 375 px e as principais em 320, 768 e 1280 px, no Chromium emulando toque. O teste em
  aparelho de verdade, principalmente iPhone, fica para depois do deploy (decisão do time em 2026-12-27).
- **Ainda rola para o lado:** as tabelas de Pessoas, Avaliações, Tecnologias e Classificador, dentro do próprio quadro.
- **Certificados:** a aba continua bloqueada; quando existir, precisa nascer testada no celular.
- **Aparelho real com o ambiente local:** pelo IP da rede o login não funciona, porque o cookie de sessão exige HTTPS.
  No Android, use o encaminhamento de porta do Chrome (`chrome://inspect`) e abra `localhost:3000`.

### Perfis de CTO, COO e Operações (2026-12-27)

- **Branch:** `feat/perfis-diretoria-operacoes`. **Migração:** v40.
- **O que faz:** três cargos que acompanham sem alterar nada. `cto` e `coo` leem o que o líder lê em Tech e Produto,
  inclusive CS. `operacoes` lê todos os projetos de Tech e Produto (desde 2026-12-31): situação, escopo, métricas, tasks e notas. Nenhum dos três vê o
  PTA. Operacional, gerente, líder e owner não mudam.
- **Trava de escrita:** fica em `services/auth.py` (`get_current_pessoa`). Qualquer método que não seja leitura responde
  403 para esses cargos, salvo a lista `ESCRITAS_DE_OBSERVADOR` (backlog e foto próprios, avisos de conquista, a própria
  conta Google e compromissos pessoais, conexões do Claude). Rota nova nasce bloqueada.
- **Quem gerencia cargos:** só o Owner, em Pessoas. Quem está no squad de um projeto não entregue sai dele antes de ir para Operações.
- **Hierarquia:** operacional → gerente do projeto → líder → CTO. Só conta como operacional quem está em algum projeto.
- **Troca de cargo:** vale quando a pessoa recarrega a página (`GET /auth/me` renova a sessão).

### Filtros e operacionais nos dashboards (2026-12-27)

- **Branch:** `feat/dashboards-filtros`. **Migração:** nenhuma.
- **O que faz:** em Performance, filtros de subárea, projeto, gerente e operacional, evolução da nota por pessoa e visão
  da nota recolhida. Em Avaliações, filtros de subárea, projeto, sprint, avaliador e operacional, com as sprints
  anteriores recolhidas. No Acompanhamento, seletor com "Todos" (Tech e Produto, nunca o PTA), aba Por operacional e a
  aba Time do detalhe com feito de previsto e as tasks de cada pessoa. Nenhum cálculo de nota, SPI, status ou piso mudou.
- **API:** só campos novos em `GET /performance`, `GET /avaliacoes/historico` e `GET /acompanhamento` (e no detalhe do
  projeto), mais a rota `GET /acompanhamento/operacionais`, com o mesmo controle de acesso do Acompanhamento.

### Pedido de salas (2026-12-27)

- **Branch:** `feat/salas`. **Migração:** v41.
- **O que faz:** tela **Salas** e botão **Pedir sala** na Agenda do projeto (Tech e Produto). Para todos menos Operações.
- **Caminho:** operacional → gerente do projeto → CTO ou COO. Gerente daquele projeto, líder e Owner pulam a primeira
  etapa. Em cada etapa vale a primeira resposta. Projeto sem gerente: líder ou Owner responde a primeira; o Owner também
  pode responder pela diretoria.
- **Antecedência:** 3 dias corridos em data de Brasília; com menos, só como urgente. Mais de 3 horas só avisa.
- **Aceite:** a diretoria informa a sala e o horário. A reserva entra no Google Calendar de quem pediu, se a conta estiver
  conectada e permitida. Os ajustes abaixo (v42) mudaram o que acontece com sala ocupada.
- **Hierarquia:** operacional → gerente do projeto → líder → CTO.
- **Fora:** PTA, Operações e projeto entregue.
- **E-mails:** gerentes do projeto, CTO e COO (sem nenhuma, os Owners) e quem pediu. Dependem do Resend configurado.
- **API:** `GET /salas`, `POST /salas/pedidos` e `POST /salas/pedidos/{id}/encaminhar`, `/recusar` e `/aprovar`.
  `recusar` e `aprovar` entram em `ESCRITAS_DE_OBSERVADOR`.
- **Código:** `docudata-backend/routers/salas.py` e `services/salas.py`; `docudata-frontend/app/salas/`.

### Ajustes das salas e de Operações (2026-12-27)

- **Branch:** `feat/salas-ajustes`. **Migração:** v42.
- **Projeto opcional:** quem pode pedir sala pede sem projeto, mesmo sem estar em nenhum, e o pedido vai direto para CTO ou
  COO. Com menos de 3 dias, a liderança direta do aviso é "CTO ou COO". Decisão do usuário: a opção vale para todos, inclusive
  quem está em um projeto. Veem o pedido: quem pediu, líder, Owner, CTO e COO.
- **Uma sala, uma reserva:** o banco impede duas reservas aprovadas da mesma sala em horários que se cruzam; encostar não é
  conflito. Não existe mais "reservar mesmo assim": o segundo pedido continua aguardando, e a diretoria troca a sala ou o
  horário, ou recusa (409 `sala_ocupada`).
- **Cancelamento:** só quem pediu, com o pedido aguardando ou aprovado antes de o horário reservado começar. É final, libera
  a sala e apaga o evento do Google Calendar de quem pediu; se o Google falhar, o cancelamento vale mesmo assim.
- **E-mails novos:** confirmação do resultado só a quem respondeu na diretoria (o gerente que encaminhou não recebe); no
  cancelamento, aviso a quem estava com o pedido. Quem pediu não recebe essas duas mensagens.
- **API:** `GET /salas` devolve `pode_pedir`; `project_id` é opcional; rota nova `POST /salas/pedidos/{id}/cancelar`;
  o pedido traz `cancelado_em` e `posso_cancelar`; `mesmo_ocupada` saiu.
- **Reserva direta da CTO e da COO** (branch `feat/salas-reserva-diretoria`, sem migração): as duas marcam uma sala para
  si, que nasce aprovada, sem etapa de resposta. Informam título, sala, dia, início, fim e motivo opcional; não há projeto,
  horário alternativo, urgência nem a regra dos 3 dias. A regra de uma sala, uma reserva vale igual (409 `sala_ocupada`).
  A reserva entra no Google Calendar de quem reservou, sai um único e-mail, para essa pessoa, e só ela cancela, antes de
  começar. Os demais cargos seguem pelo pedido. Rota `POST /salas/reservas`; `GET /salas` devolve `pode_reservar`; o pedido
  traz `reserva_direta` (quem pediu é quem respondeu pela diretoria, o que inclui o Owner que aprova o próprio pedido).
  `reservas` e `cancelar` entram em `ESCRITAS_DE_OBSERVADOR`.
- **Telas:** evolução da nota em gráfico de barras.
- **Limite:** reservas aprovadas antes da v42 não têm o evento registrado; ao cancelar, o
  compromisso fica na agenda.

### Cadastro sem exigir o Google (2026-12-29)

- **Branch:** `feat/cadastro-sem-google`. **Migração:** nenhuma.
- **Por quê:** candidatos do PTA não têm conta do CITi. Decisão tomada pelo time, com as decisões delegadas por Gabriel.
- **O que muda:** dá para criar conta com e-mail e senha, como já era na produção. O Google do CITi continua como opção
  e, nela, o e-mail vem confirmado e não pode ser trocado.
- **Onde o Google continua obrigatório:** na conexão com a Agenda (projeto e Meu backlog) e nas conquistas do perfil.
- **Sem as credenciais do Google no servidor:** login e cadastro funcionam com e-mail e senha.
- **Limite aceito:** o e-mail digitado não é confirmado, e a lista de operacionais sem conta volta a aparecer antes do login.
- **API:** `POST /auth/signup/claim` e `/auth/signup/novo` aceitam `email`; o confirmado no Google vale sobre o enviado.

### Contrato e PRD do projeto (2026-12-31)

- **Branch:** `feat/contrato-prd-projeto`. **Migração:** v43.
- **O que faz:** a criação do projeto pede contrato e PRD e guarda os arquivos (bucket privado `projeto-contratos`), com
  histórico de versões. "Importar do contrato" lê os anexos, e as funcionalidades guardam a origem.
- **Obrigatório para criar (decisão de Gabriel):** Tech, os dois; Produto, só o contrato; PTA, nada. A regra fica em
  `documentos_obrigatorios`, em `services/perfil_projeto.py`. Projetos antigos só recebem um aviso.
- **Envio:** cada arquivo (até 4 MB) sobe antes, como rascunho, e o projeto é criado por último. Rascunho abandonado é apagado
  no primeiro envio da mesma pessoa depois de 24 h.
- **Texto extraído:** fica no banco (`texto`), sem segredos conhecidos, e nunca sai nas listagens. PDF escaneado não tem texto;
  em PDF misto, a página escaneada fica marcada no texto.
- **Acesso:** anexam gerente, líder e Owner; leem também CTO, COO e Operações (projetos liberados). Operacional, nunca.
- **API:** `POST /projects/documentos-rascunho`, `POST /projects/com-documentos`, `GET` e `POST /projects/{id}/documentos-contrato`,
  `GET /projects/{id}/documentos-contrato/{doc_id}/arquivo` e `POST /funcionalidades/importar/anexo`. `POST /projects` continua
  aceitando criação sem documentos. `POST /funcionalidades/importar/arquivo` passa a guardar o arquivo.
- **Importação por partes:** contrato e PRD são lidos inteiros, em várias chamadas ao Gemini (30 mil caracteres ou 4 páginas
  escaneadas cada, 6 ao mesmo tempo), em `services/importacao_escopo.py`. Uma chamada final aponta repetidas. O limite é o tempo:
  o proxy do Vercel corta em 120 s, então o que não terminar em 85 s sai no aviso da tela.
- **Ordem:** migração v43, backend e, por último, frontend.
### Operações vê tudo, sem aba própria (2026-12-31)

- **Branch:** `feat/operacoes-ve-tudo`. **Migração:** nenhuma.
- **O que faz:** a aba Operações e as rotas `/operacoes` saíram. Quem tem o cargo Operações lê todas as pessoas e projetos de
  Tech e Produto, sem escolher projeto por pessoa. Continua sem alterar nada e sem ver o PTA. Decisão de Gabriel.
- **Consequência:** a COO não coloca nem tira mais ninguém de Operações; só o Owner, em Pessoas.
- **Banco:** a tabela `operacoes_projetos` (v40) fica sem uso e não é apagada, para permitir voltar atrás.
### Ritos dos projetos de Tech pela agenda (2026-12-31)

- **Branch:** `feat/ritos-projeto`. **Migração:** v44. Só Tech (`subarea = 'dados'`); Produto e PTA não mudam.
- **O que entra:** evento do Google com a marca do projeto (marcado no DocuData ou em "É deste projeto") ou com o código do
  projeto no começo do título, como `[VENDAS] Daily`, na agenda de alguém da equipe. O resto é descartado e não é guardado.
- **Quando lê:** ao abrir a aba Agenda e de hora em hora, de 7 dias atrás a 30 à frente. Rito passado não some se apagarem o
  evento; rito futuro desmarcado some só quando a agenda de toda a equipe foi lida.
- **Itens cobrados por sprint:** planning, review, working day presencial, ata das reuniões com cliente e, em até 24 h do fim da
  sprint, avaliação semanal, relatório para a liderança e ata da sprint para o cliente (o repasse semanal); em até 7
  dias, relatório para o operacional. O que faltou na sprint
  anterior continua aparecendo depois que a seguinte começa. Retrospectiva não é cobrada. **Daily é opcional:** não gera cobrança nem aviso.
- **Registro (24 h):** online pede a transcrição e gera a Ata de Reunião pelo mesmo caminho da tela Sprints; presencial pede um
  resumo ou arquivo; não aconteceu pede o motivo. Sem transcrição, vale um resumo, sinalizado. Planning e review só
  contam como feitas com o documento gerado.
- **Relatório da sprint:** o gerente escreve o boletim e, de cada pessoa, o que foi bem, o que melhorar, a próxima ação e um
  recado só para a liderança. Dois botões: **Enviar para a liderança** (antes da call de ondas) e **Enviar para o
  operacional** (depois; exige a avaliação semanal confirmada). Cada envio guarda a sua versão, e editar não muda o que já
  foi enviado. O operacional lê em **Meu perfil > Relatórios das sprints** só o que é dele, com Entrega, Qualidade, média
  da avaliação do gerente e as tasks; nunca boletim, recado, nota final, ranking ou dado de colega. A média da Tech só
  aparece com 5 pessoas ou mais. Para a liderança há um alerta quando Entrega e avaliação do gerente divergem (80 ou mais
  com média abaixo de 3, ou menos de 60 com média 4 ou mais). Os e-mails levam só o link. Operações não lê.
- **Avisos:** e-mail aos gerentes do projeto uma hora depois da reunião e outro quando passa de 24 h, no máximo dois.
- **Liderança:** visão **Ritos** no Acompanhamento, com destaque para reunião sem registro há mais de 3 semanas.
- **API:** `GET /projects/{id}/ritos?sincronizar=`, `PUT .../ritos/codigo`, `PATCH .../ritos/{rito}/tipo`,
  `POST .../ritos/{rito}/registro`, `GET` e `PUT /projects/{id}/sprints/{numero}/relatorio`, `GET /perfil/relatorios` e `GET /acompanhamento/ritos`.
- **Limite:** reunião que só está na agenda de quem não permitiu o acesso não aparece; a tela diz de quem falta.

### Agente da cronologia do CS (2027-01-01)

- **Branch:** `feat/agente-cronologia-cs`. **Migração:** v46, depois da v45 (CSAT/NPS). Nenhuma variável nova.
- **O que faz:** lê o que existe sobre o projeto, preenche a definição de sucesso pelo onboarding, guarda um retrato da
  situação a cada mudança e pergunta à Head de CS o que parece fora do escopo. Só escreve nas tabelas da v46; a exceção é
  `cs_documentos.tipo`, quando ela confirma que o tipo está errado.
- **Decisões (2027-01-01):** PTA não é atendido, nem pelo botão; a fase é calculada só no backend (`GET /cs/projetos/{id}/fase`);
  o texto das transcrições fica guardado sem segredos conhecidos; os dados de Produto entram no contexto; a agenda pessoal da Head de CS não é lida.
- **Quando roda:** os gatilhos marcam o projeto em `cs_agente_estado` e uma rotina de um em um minuto processa. Registros próximos
  (3 min) viram um retrato só. Anexo do CS e "Atualizar agora" rodam na hora. Às 3h17 passa por todos os projetos acompanhados.
- **Sem mudança, sem custo:** o `hash_entrada` decide. Ele ignora o que muda sozinho com os dias: a porcentagem do prazo conta de 10 em 10.
- **Limites por projeto e dia:** 10 chamadas automáticas (retrato e escopo) e 5 manuais. Transcrição: 300 mil caracteres.
- **Custo:** uma linha por chamada em `cs_agente_chamadas`. O preço do modelo fica em `services/cs_agente/modelo.py` e muda junto com ele.
- **O modelo não decide sozinho:** afirmação sem fonte válida é descartada; fase, faltas, próximas reuniões e divergência de saúde entram por código.
  A avaliação do gerente só entra como média do squad, com 3 pessoas ou mais.
- **Tasks paradas ou reabertas:** entram com descrição, orientação do gerente, checklist, funcionalidade e a leitura das imagens anexadas
  (uma vez por imagem, até 10 por rodada). Parada sem motivo registrado vira lacuna.
- **Documentos do tipo "outro" e reuniões internas:** repasse de feedback e passagem de gerência rendem o que o cliente elogiou, teme e pediu,
  riscos, pendências e decisões. Entram no retrato e na cronologia, no dia do fato. Imagem dentro de DOCX não é lida e
  link dentro de documento não é aberto; o retrato diz quantos ficaram de fora. Título e conteúdo de acordo corrigem o tipo "outro" sem perguntar.
- **Pasta do Drive (Produto):** obrigatória para criar e para entregar o projeto. De hora em hora, e antes de cada retrato, o agente lista a pasta e as
  subpastas (até 300 arquivos e 6 níveis) e lê o que entrou ou mudou: Google Docs, Slides, Planilhas (só a primeira aba), PDF, DOCX, TXT, MD, VTT e SRT,
  até 20 MB e 15 arquivos por rodada; o retrato sai quando todos foram lidos. Vídeo, áudio e imagem viram lacuna. Usa a conta de `GOOGLE_REFRESH_TOKEN_DEV`, que precisa enxergar a pasta.
- **Exportar de Produto:** ao criar um projeto de Tech, a gestão escolhe o de Produto e o PRD é copiado da pasta (`GET /produto/exportar`,
  `GET /produto/exportar/{id}`, `POST /produto/exportar/{id}/prd`). Quem cria vê nome e cliente de todos os projetos de Produto e só os arquivos com PRD no nome.
  O que já foi lido em Produto entra no projeto de Tech como história, nunca como situação atual (`projeto_origens`).
- **À vista:** mostra a próxima reunião com o cliente (`GET /cs/projetos/{id}/reuniao`, sem depender da v46), o que perguntar nela, as
  perguntas do agente, o que pede ação e as datas seguintes.
- **Último registro e último contato do CS:** `GET /cs/projetos/{id}/ultimos`, sem depender da v46. Contato é call de feedback, o repasse dela
  (tipo novo `repasse_feedback`, com a data da call) ou CSAT/NPS; amarelo com 15 dias, vermelho com 30, aqui e na Carteira.
  Nos últimos 15 dias do projeto, ou depois do prazo, e sem CSAT/NPS respondido nesse período, sugere juntar o contato com a
  reunião de encerramento. A pesquisa do meio do projeto conta como contato, mas não como a final.
- **Leitura do contrato:** `extracao.contrato` guarda a modalidade do escopo (`fechado`, `aberto` ou `nao_identificado`), vigência, duração e o trecho.
  O código confere: sem trecho que exista no contrato vira `nao_identificado`, e data ou duração que não está escrita sai. Com escopo aberto, o agente não pergunta
  se item novo é mudança de escopo.
  Sem contrato guardado, a modalidade e o período saem da descrição do projeto (`origem = descricao_projeto`), lida de novo só quando muda. Essa leitura é só
  do agente: não aparece em tela nem sai nas rotas.
- **Documentos do CS:** mostra também o contrato e o PRD em vigor anexados no projeto ("Anexado no projeto"), só para abrir e baixar, pelas mesmas rotas e permissões.
  Não há cópia. O servidor continua respondendo como download; "Abrir" (PDF, TXT e MD) usa uma cópia temporária no navegador.
- **Oportunidades:** ver "Mapa de oportunidades", abaixo.
- **Data dos arquivos do Drive:** vale a que está no nome (`18-12-2026`, `2026-12-18`, `18.12`); sem ela, a da modificação.
- **Automático:** nenhum registro depende de clique. A página aberta se atualiza a cada minuto. "Atualizar agora" serve só para não esperar.
- **Código:** `docudata-backend/services/cs_agente/`, `routers/cs_agente.py`, `models/cs_agente.py` e `docudata-frontend/app/cs/projetos/[id]/`.
- **Ordem:** migração v46, backend e, por último, frontend.

### Mapa de oportunidades (2027-01-01)

- **Branch:** `feat/mapa-oportunidades`. **Migração:** dentro da v46, que ainda não rodou em nenhum ambiente. Uma tabela só: `cs_oportunidades`.
- **Objetivo:** gerar receita da base. O squad e o agente levantam dores do cliente, o gerente filtra e o CS conduz até a negociação.
- **Quem faz o quê** (decidido em `services/mapa_oportunidades.py`; a tela só desenha o que o servidor permite):

| Perfil | Vê | Faz |
|---|---|---|
| Operacional | só as que registrou, com status e motivo do descarte | registra; não edita depois |
| Gerente vinculado | todas as do projeto | registra (já validada), completa e valida, descarta com motivo, recupera as que descartou |
| CS (líder e owner) | as validadas e quantas aguardam o gerente | registra (já validada), muda status, próximo passo, prazo e valor fechado, descarta e recupera |
| CTO e COO | o mesmo que o CS | nada |
| Operações | nada: não acessa a área de CS | nada |

- **Sem gerente vinculado** (ou só com vínculo de quem perdeu o cargo), a sugestão vai direto para o CS validar. Líder ou owner vinculado como gerente valida, só naquele projeto. PTA fica fora.
- **Registro:** botão no cabeçalho do projeto (Tech e Produto) e na aba Oportunidades do CS. Dor e ganho pedem 80 caracteres, conferidos ao registrar e ao validar, na tela, no servidor e no banco.
- **Tipo:** `tipo_sugerido` é do agente ou do operacional; `tipo` é o que o gerente ou o CS definiu.
- **Status:** `sugerida` > `validada` > `apresentada` > `qualificada` > `negociacao`, ou `descartada` a qualquer momento. O CS pode voltar ou pular etapas. Sair de
  `negociacao` apaga o valor fechado, para ele não somar na receita. Cada mudança fica em `historico` com data e responsável: é a base do Dashboard.
- **Duas pessoas ao mesmo tempo:** `versao` impede que uma tela velha sobrescreva a mudança de outra pessoa (409).
- **Review (só Tech; Produto não tem Review):** cada item da tabela "Pedidos fora do escopo" vira uma sugestão. O texto livre não conta. O que já estava numa Review anterior da
  mesma sprint é ignorado, então reenviar não duplica nem importa Review antiga. Redação diferente conta como pedido novo. Vale também para a Review enviada pelo Claude (MCP).
- **Vários projetos:** um registro só. `projetos_base` guarda todos os que a sustentam, e ela aparece em cada um depois de validada. `project_id` é o que tem mais fatos (no
  empate, em andamento e mais recente), e o gerente dele valida. Cada fato mostra
  a fonte com "Abrir documento" (`GET /oportunidades/{id}/fontes/{ref}`): vale para quem julga ou conduz a oportunidade, mesmo que o documento seja de outro projeto, só para os
  documentos citados nela, e cada abertura fica na auditoria. CS, contrato e PRD abrem o arquivo; do Drive e dos registros sai o texto. O operacional não abre.
- **Agente:** `services/cs_agente/oportunidades.py`. Cruza os projetos do cliente (mesma regra de nome da Carteira, mais o de Produto de origem; até 12), sugere até 3 e não repete nenhuma
  conhecida, de qualquer origem. Roda depois do retrato, uma vez por dia por cliente e só com registro novo. No dia 1º, às 4h23, passa pelos clientes que só têm projetos entregues.
  Projeto sem contrato de um cliente com contrato de escopo aberto em outro projeto é avisado como possível iniciativa dele.
- **Conferências do agente:** sugestão sem fonte real, incompleta, com número fora dos registros ou parecida com uma conhecida é descartada. `decisor` e `empresa_toda` pedem um fato
  que os sustente, e cargo fora dos registros sai.
- **API:** `GET` e `POST /projects/{id}/oportunidades`; `POST /oportunidades/{id}/validar`, `/descartar` e `/recuperar`; `PATCH /oportunidades/{id}/andamento`.
- **Fica para depois:** a visão de todas as contas, no Dashboard. A Carteira não muda.
- **Ordem:** migração v46, backend e, por último, frontend. Sem a v46, os botões não aparecem e a Review segue como era.

### Projeto sem contrato ou PRD (2027-01-01)

- **Branch:** `feat/documento-dispensado-e-fontes`. **Migração:** dentro da v46 (`projeto_documentos_dispensados`).
- A gestão marca "Este projeto não tem PRD" (ou contrato) no formulário de criação, no aviso do topo ou na aba Documentos. O aviso some e o agente para de registrar a falta.
  "Voltar a cobrar" desfaz, e anexar depois continua possível.
- **API:** `GET`, `PUT` e `DELETE /projects/{id}/documentos-dispensados/{tipo}`; `sem_contrato` e `sem_prd` em `POST /projects/com-documentos`.
- Sem a v46, o aviso segue como era e marcar responde 503.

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
