# Hub de Projetos: o painel do cliente dentro do DocuData

Data: 2027-01-02 · Branch da spec: `docs/spec-hub-do-cliente` · Situação: **proposta, nenhum código escrito**

Fontes: decisões de Gabriel (02/01/2027), proposta final de Head e candidatura a CTO, código e specs 01 a 13 de
`CITi-UFPE/painel-citi` (feito pela Júlia), código da `main` e da `develop` deste repositório.

## 1. Decidido, sugerido e em aberto

**Decidido por Gabriel**
- O painel vem para este repositório, com o visual da Júlia no design system do DocuData.
- A primeira versão cobre tudo o que o painel atual faz e o substitui de uma vez.
- O gerente não preenche o que o DocuData já sabe.

- Cliente que não valida no prazo: o sistema avisa, espera e registra o tempo ("avisa e espera, porem o tempo é registrado").
  Não há aprovação automática.

**Em aberto**
- Se o tempo de espera pela validação também empurra a data final, ou se fica só registrado (seção 6.4).
- Como um projeto encerra quando o cliente nunca valida (seção 6.4).
- Destino dos PRs #63, #64, #85 e #86 do painel atual e data de congelamento, a combinar com a Júlia.

O resto deste documento é sugestão até a aprovação.

**Leitura adotada de "tudo":** tudo o que o **cliente** consegue fazer hoje. As telas do **gerente** não são portadas:
são refeitas sobre os dados do DocuData. O assistente não entra, porque no painel atual ele só mostra "Em breve".

## 2. Princípios

1. O Hub é uma leitura do DocuData. Campo que já existe aqui não é digitado de novo.
2. Existe uma unidade de validação: a funcionalidade. Entrega, caso de homologação e ajuste deixam de ser três sistemas.
3. O cliente nunca lê rascunho. Texto só aparece depois do ok do gerente.
4. Cliente não é cargo. Identidade, sessão e rotas são separadas das internas.
5. Nada é aprovado no lugar do cliente. O CITi vê a tela dele, mas não marca por ele.

## 3. Destino de cada função do painel atual

| Função hoje | No Hub | Muda para o gerente |
|---|---|---|
| Login, convite, recuperar e trocar senha | Mantida, com identidade própria (seção 5) | Convida pela aba Cliente do projeto |
| Login Google do CITi | Sai: o CITi entra pelo DocuData | Um login a menos |
| Andamento (anel, situação, plano previa, semana) | Mantido, calculado de tasks, sprints e datas | Nada a digitar |
| Resumo da semana | Mantido, vindo do Repasse Semanal | Revisa e publica |
| Depende de vocês | Mantido, vindo da task "Aguardando cliente" ou de registro avulso | Informa a data necessária |
| Cronograma por fases | Mantido; cada sprint ou grupo de sprints com suas funcionalidades | Nada; pode renomear o grupo |
| Entregas e detalhe da entrega | Mantidos; a entrega é a funcionalidade | Monta o pacote com rascunho da IA |
| Tipos visual, back-end e documento | Viram blocos opcionais do pacote (prints, antes e agora, como funciona, documento) | Usa só o que fizer sentido |
| Aprovar, pedir ajustes, desfazer em 24 h, histórico | Mantidos | Nada |
| Objetivos | Mantidos, vindos de `cs_projeto_campos` (PR #31) | Confere uma vez |
| Documentos do projeto | Mantidos, ocultos por padrão | Liga "Cliente vê" |
| Homologação por perfil e caso | Casos de teste ligados à funcionalidade; perfil opcional | Nada no caso simples; planilha quando precisar |
| Importar roteiro por planilha | Mantido, mesmo formato da skill `kit-homologacao` | Igual |
| Sessões assistidas | Mantidas | Registra o resultado |
| Fora desta entrega | Mantido | Lista curta, opcional |
| Widget dentro do sistema do cliente | Mantido, com a mesma API de sessão, eventos e marcações | Informa o endereço de teste |
| Aceite, dossiê em PDF e verificação pública | Mantidos | Nada |
| Ajustes em cinco etapas, "Funcionou?" e ideias para a próxima fase | Mantidos; mesma lista na garantia | Classifica e move a etapa |
| Fases Desenvolvimento, Ajustes e Encerrado | Mantidas | Muda com um botão |
| Conta com vários projetos, pausado, papel leitor | Mantidos | Associa o projeto à conta |
| Ligar e desligar seções; ver como o cliente vê | Mantidos | Aba Cliente |
| Editor semanal de oito seções | Sai | Publica junto do Repasse |
| Lista de projetos do gerente | Sai: já existe no DocuData | Nada |
| Assistente | Não entra (não funciona hoje) | Nada |

## 4. Como fica a rotina do gerente

| Momento | O que faz | Onde |
|---|---|---|
| Ligar o painel | Confere o que veio pronto, convida o cliente, vê a prévia e liga | Aba **Cliente** do projeto |
| Toda sprint | Revisa o Repasse e clica em "Publicar para o cliente" | Card da sprint, depois do Repasse |
| Algo depende do cliente | Bloqueia a task como "Aguardando cliente", como já faz, e informa a data necessária | Kanban |
| Entrega pronta | Confere o pacote e envia | Escopo, na funcionalidade |
| Cliente responde | Classifica como correção ou mudança, ou responde a dúvida | Aba Cliente, lista única |

Para ligar o painel o projeto precisa de início e fim, ao menos uma funcionalidade com critério de aceite e um aprovador
do cliente. Projeto sem PRD cadastra a lista mínima à mão. Só Tech (`subarea = 'dados'`) na primeira versão.

O motivo do bloqueio é escrito para o time. Ele **nunca** vai direto ao cliente: vira sugestão de texto, e a pendência só
aparece depois que o gerente confirma.

## 5. Acesso do cliente

- Tabela própria (`hub_clientes`), fora de `pessoa`. Cookie próprio (`hub_session`, `HttpOnly`, `Secure`,
  `SameSite=Lax`), segredo de JWT próprio e `aud` próprio. Um token não vale no outro lado.
- Todas as rotas do cliente ficam em `routers/hub.py`, sob `/hub`, com uma dependência que resolve o projeto pelo acesso da
  pessoa. Projeto de outro cliente responde 404.
- As respostas saem de modelos Pydantic fechados. Nunca se devolve a linha do banco.
- **Fora de qualquer resposta:** SPI, pontos, notas, avaliações, custos, valores, motivo interno de bloqueio, commits,
  e-mail de operacionais, transcrições e observações internas.
- Papéis: `aprovador` (decide e aceita) e `leitor` (marca pendência e caso de teste). Quem acessa pela conta só lê.
- Convite: 7 dias, uso único, guardado como hash. Troca de senha derruba as outras sessões (`sessao_versao`).
- Limite de tentativas por e-mail e IP no login; mesma resposta exista ou não a conta.
- Endereço: subdomínio próprio no mesmo projeto da Vercel, para o navegador do cliente não dividir origem com a área
  interna. Em outro host, `/hub` responde 404.
- **Pré-requisito de produção: migração v37.** Hoje quem tiver a chave pública do banco lê e altera quase tudo.

## 6. Regras

### 6.1 Publicação
`hub_publicacoes` guarda uma cópia do que foi publicado e só recebe inclusão. Andamento, resumo, cronograma e objetivos
saem da última publicação. Pendências, dúvidas, decisões, ajustes, fase e documentos são lidos ao vivo. A tela mostra a data da
última publicação. Em Ajustes e Encerrado a publicação semanal não é cobrada.

### 6.2 Funcionalidade e validação
- Estados para o cliente: Planejada, Em andamento, Esperando vocês, Com ajuste, Aprovada.
- O status interno não muda por decisão do cliente. Ela é gravada à parte; "Concluído" continua sendo do gerente.
- As colunas órfãs `status_cliente` e `data_aprovacao_cliente` não são reaproveitadas: uma funcionalidade pode ter mais de um
  caso e mais de uma rodada.
- Todo pacote enviado tem ao menos um caso. Sem roteiro próprio, o caso padrão nasce dos critérios de aceite. A
  funcionalidade é aprovada quando todos os casos obrigatórios da versão atual estão aprovados.
- Mudar o roteiro de um caso já marcado cria nova versão e devolve o caso para "Não testado", com o histórico mantido.
- Desfazer vale por 24 h, só para a última decisão e antes de o gerente classificar.
- Problema classificado como **correção** mantém a funcionalidade aberta. Classificado como **mudança**, sai das obrigatórias
  e vai para "Ideias para uma próxima fase". Dúvida não bloqueia e recebe resposta em texto.
- O Head vê os pacotes enviados e pode devolver com motivo. Na primeira versão isso não segura o envio.

### 6.3 Data prevista
Data prevista = `data_fim_contratada` + dias corridos em que o projeto esperou o cliente depois da data necessária. Esperas
que se sobrepõem contam uma vez: duas pendências atrasadas no mesmo dia somam um dia, não dois. A data contratada nunca é
alterada, e as duas aparecem juntas. Só entra na conta a pendência marcada como "trava o projeto". Esta regra vem
da proposta final de Head e vale para dependências; a espera por validação está em aberto (6.4).

### 6.4 Prazo de validação sem resposta
**Decidido:** o sistema avisa e espera, nada é aprovado por silêncio e o tempo de espera é registrado.

- Sugerido: prazo de 14 dias por pacote, com aviso no meio, dois dias antes do fim e um por semana depois de vencido.
- O registro guarda envio, fim do prazo, avisos e resposta. Os dias além do prazo aparecem para o gerente, o Head e o cliente.
- **Em aberto:** se esses dias também entram na data prevista da seção 6.3. O dado gravado serve aos dois casos. Empurrar a data
  precisa de cláusula no contrato.
- **Em aberto:** o encerramento quando a resposta nunca vem. Até haver regra, o projeto fica em Ajustes e a garantia não começa.
- A proposta final de Head diz que o silêncio valida no prazo e precisa mudar.

### 6.5 Ajustes, garantia e aceite
Lista única, nas etapas Recebido, Em análise, Em correção, Esperando vocês e Resolvido. Só o cliente leva a Resolvido. Nota do
gerente é obrigatória ao pedir validação. O aceite exige todas as obrigatórias aprovadas e nenhuma correção aberta, gera o dossiê
e leva o projeto a Encerrado. A garantia conta de `encerrado_em` por `projects.periodo_garantia_dias`.

## 7. Dados

Migração aditiva, com RLS e `REVOKE` para as chaves públicas em todas as tabelas. **Número:** a v46 da `develop` (PR #31) repete
a v46 da `main`. O PR #31 precisa ser renumerado primeiro; o Hub usa a próxima livre depois dele. Conferir na hora de criar.

| Tabela | Guarda |
|---|---|
| `hub_clientes`, `hub_convites` | Pessoa externa, senha em hash, versão da sessão, convite |
| `hub_contas`, `hub_acessos` | Grupo de projetos; acesso por projeto ou por conta, com papel |
| `hub_projetos` | Ligado, fase, datas de ajuste e encerramento, seções visíveis, pausa, endereço de teste |
| `hub_publicacoes` | Cópia publicada (`jsonb`), sprint, autor e hora; só inclusão |
| `hub_pendencias` | Texto para o cliente, task de origem, data necessária, trava, enviada, confirmada |
| `hub_pacotes` | Funcionalidade, rodada, resumo, link, vídeo, limitações, blocos opcionais, prazo |
| `hub_casos`, `hub_caso_versoes` | Perfil opcional, situação, passos, obrigatório, versão |
| `hub_marcacoes` | Aprovou, problema ou dúvida; quem, quando, onde; desfeita em; chave de repetição |
| `hub_itens`, `hub_item_eventos` | Problema, dúvida ou pedido novo; classificação, etapa, respostas; eventos só de inclusão |
| `hub_sessoes_assistidas` | Data, participantes, resultado por caso |
| `hub_aceites` | Quem aceitou, resumo aceito, hash e código do dossiê |
| `hub_documentos`, `hub_anexos` | O que o cliente vê e os arquivos do Hub |
| `hub_testador_sessoes`, `hub_testador_eventos` | Token em hash e passos vistos pelo widget |

**Arquivos:** manter o bucket S3 do Railway que o painel já usa, e não o Supabase Storage, por causa da cota. Vídeo só por link.
Print até 5 MB, PNG, JPEG ou WebP, com o conteúdo conferido no servidor.

## 8. Onde fica no código

- Backend: `routers/hub.py` (cliente), `routers/hub_gestao.py` (gerente), `routers/hub_widget.py` e `services/hub/`. Os cálculos
  de `services/painel_leitura.py` são reaproveitados.
- Frontend: `app/hub/` (cliente), `app/components/hub/` (aba Cliente e prévia), chamadas em `app/lib/api.ts`.
- As funções de tela da Júlia (`src/features/*/view-model.ts`) e seus testes são a base a portar. Prisma, Server Actions e
  Better Auth não vêm.
- **Widget:** o CORS do backend aceita uma lista fixa de origens. O widget precisa de origem por projeto, então `/hub/widget`
  trata o próprio CORS, sem cookie e só com Bearer.
- Avisos entram no agendador que já roda no backend, com registro do que foi enviado para não repetir.
- E-mail usa o Resend com modelo próprio do Hub, sem citar DocuData. Falta conferir se `RESEND_FROM` usa domínio verificado: o
  valor padrão do código não serve para escrever a clientes.

**Visual:** layout, hierarquia, animações e raios da Júlia; cores, Geist e componentes `app/components/ds`. Verde no lugar do roxo.
A Instrument Serif fica só nos títulos do lado do cliente. Temas claro e escuro, alvo de 44 px e `prefers-reduced-motion`.

## 9. Ordem de construção

Cada etapa entra na `develop` com o Hub desligado. O cliente só vê no fim.

1. **Acesso.** Identidade, convite, sessão, papéis, isolamento entre projetos e aba Cliente vazia.
2. **Leitura.** Página inicial, publicação pelo Repasse, cronograma, objetivos, documentos e prévia.
3. **Conversa.** Pendências, data prevista, dúvidas e e-mails.
4. **Validação.** Pacote, casos, decisões, desfazer, classificação, avisos, planilha e sessões assistidas.
5. **Fim do projeto.** Fases, ajustes, garantia, aceite, dossiê e verificação.
6. **Complementos.** Conta com vários projetos e widget.
7. **Troca.** Migração dos dados, ensaio, mudança de endereço e desligamento do painel antigo.

**Ensaio antes da troca:** ao fim da etapa 3, um gerente usa a aba Cliente e a prévia com um projeto real por duas sprints, sem
cliente. Se ele não publicar sozinho, a tela muda antes de construir a validação. É a defesa contra repetir o problema atual,
já que a troca será de uma vez.

## 10. Migração do painel antigo

1. Inventário de projetos, clientes e homologações ativas. Ainda não foi feito: falta acesso ao banco do Railway.
2. Ligar cada projeto ao `project_id` do DocuData. Projeto sem par é tratado um a um.
3. Importar publicações, decisões, casos, marcações, ajustes, aceites e dossiês, mantendo datas, autores e códigos de verificação.
   O que não couber no modelo novo vai como histórico de leitura.
4. Senhas não migram. Cada cliente recebe convite novo.
5. O endereço antigo redireciona. `homologa/v1.js` continua respondendo nele até os sistemas dos clientes trocarem a linha.
6. Painel antigo em leitura por 30 dias e, depois, desligado com backup.

## 11. Critérios de aceite

- [ ] Cliente de um projeto recebe 404 em toda rota de outro, e token do Hub é recusado em toda rota interna, e vice-versa.
- [ ] Teste compara cada resposta do Hub com a lista de campos permitidos.
- [ ] Nada sem publicação ou confirmação do gerente aparece para o cliente.
- [ ] Ligar o painel de um projeto com contrato e escopo cadastrados não pede nenhum dado que o DocuData já tem.
- [ ] Publicar a sprint leva até 10 minutos no ensaio, medidos com o gerente (meta sugerida).
- [ ] Esperas sobrepostas contam uma vez na data prevista.
- [ ] Nenhum caminho grava aprovação sem ação do cliente.
- [ ] Dossiê antigo continua sendo verificado pelo mesmo código.
- [ ] Telas conferidas a 1440 e 390 px, nos dois temas.
- [ ] A bíblia do DocuData e `docs/develop.md` atualizados em cada etapa.

## 12. Riscos

| Risco | Tratamento |
|---|---|
| Troca de uma vez só descobre o problema no fim | Ensaio ao fim da etapa 3 |
| Cota do Supabase, com restrição a partir de 19/01/2027 | Resolver antes; arquivos fora do Supabase |
| Dois painéis durante a construção | Projetos atuais seguem no antigo; função nova só no Hub |
| Texto interno chegar ao cliente | Confirmação do gerente em todo texto e lista fechada de campos |
| Status desatualizado no DocuData virar informação ao cliente | Prévia com alertas antes de publicar |
| Widget e planilha custarem mais do que são usados | Medir o uso atual no inventário antes da etapa 6 |
