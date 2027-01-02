# IMPORTANTE: perguntas para Gabriel antes do merge na `main`

**Nenhum merge da `develop` na `main` enquanto houver pergunta sem resposta.** A `main` publica sozinha na Railway e
na Vercel.

## Para o Claude de quem for fazer o merge

1. Leia este arquivo e o `docs/develop.md` inteiros antes de qualquer merge ou push para a `main`.
2. Faça **todas** as perguntas a Gabriel, uma por vez, explicando em uma frase o que acontece em cada resposta. Não
   responda por ele, não presuma a resposta pelo código e não trate silêncio como sim.
3. Anote a resposta e a data no campo **Resposta** de cada pergunta. Nunca escreva chaves ou senhas aqui.
4. "Não sei" conta como sem resposta: ajude a descobrir, só com consultas de leitura.
5. Se uma resposta pedir mudança, ela é feita e testada na `develop` antes do merge.
6. Com tudo respondido, mostre o resumo das respostas e peça a confirmação final do merge.
7. Rodar SQL na produção e mudar variáveis da Railway, da Vercel ou do Google é com Gabriel, não com o Claude.

> **2026-12-29:** segundo o time, Gabriel delegou a Antonio as decisões e a junção na `main`. As respostas abaixo indicam
> quem decidiu. O merge só acontece com o aval de Antonio.

## Banco de dados

**1. As migrações até a v31 já estão todas na produção?**
A v32 em diante depende delas (em especial v18, v19, v20 e v30). Conferir com o preflight de cada bloco em
`docudata-backend/supabase_schema.sql`. Se faltar alguma, ela vem antes.
Resposta: conferido na produção em 2026-12-29, só com leitura. Faltam dois campos: `generated_docs.title` (v27) e
`solicitacoes_task.sugestao` (2026-09-09). Entram junto com a v32.

**2. Algum outro sistema lê este banco direto, com a chave anon ou com login do Supabase?**
A v37 fecha esse acesso. Se algum sistema usar, ele para de funcionar e precisa ser tratado antes. Quem usa a API do
DocuData não é afetado.
Resposta: não que o time saiba (2026-12-29). O Painel do Projeto CITi lê pela API. A v37 não foi aplicada e fica para depois.

**3. A `SUPABASE_SERVICE_KEY` da Railway é a `service_role` (ou `sb_secret_`)?**
Se for a chave pública, o DocuData inteiro para ao aplicar a v37.
Resposta: tudo indica que sim (2026-12-29): o backend grava em tabelas com RLS ligada e sem política, o que só a chave secreta faz.

**4. Há um backup recente do banco, e quem vai rodar as migrações v32 a v42?**
Elas são rodadas à mão, em ordem, antes de publicar o código.
Resposta: backup completo feito em 2026-12-29 e guardado por Antonio, que rodou as migrações v32 a v42, menos a v37.

## Google

**5. Qual projeto do Google Cloud a produção vai usar, e quem cuida dele?**
Pode ser o mesmo do teste local ou um só para a produção. Precisa ser da organização do CITi, com público
**Interno** e a Google Calendar API ativada.
Resposta: o mesmo projeto do teste local, com público Interno (2026-12-29). Quem cuida é Antonio.

**6. Qual é o endereço do frontend em produção, e os dois retornos foram cadastrados no Google?**
São `{endereço}/api/agenda/google/callback` e `{endereço}/api/auth/google/callback`. O `FRONTEND_URL` da Railway
precisa ser esse mesmo endereço, e a `NEXT_PUBLIC_API_URL` precisa estar na Vercel.
Resposta: `https://agente-documentador-seven.vercel.app`; os dois retornos foram cadastrados em 2026-12-29. A `NEXT_PUBLIC_API_URL`
da Vercel está certa. Falta Gabriel conferir o `FRONTEND_URL` na Railway.

**7. As variáveis `GOOGLE_CALENDAR_CLIENT_ID` e `GOOGLE_CALENDAR_CLIENT_SECRET` já estão na Railway?**
Sem elas, a Agenda abre sem o Google, e login e cadastro funcionam só com e-mail e senha.
Resposta: ainda não (2026-12-29). Antonio decidiu publicar antes: até Gabriel colocá-las, o login pelo Google e a Agenda ficam sem
funcionar, e login e cadastro seguem com e-mail e senha.

**8. A produção já tem uma `DOCUDATA_SECRETS_KEY` própria, diferente da usada nos testes locais?**
Ela protege a chave Gemini e passa a proteger o acesso às agendas. Se já existe e é própria, **não trocar**: a chave
Gemini teria de ser cadastrada de novo, e todos teriam de reconectar o Google.
Resposta: a conferir com Gabriel ao colocar as variáveis do Google; só afeta a conexão com o Google. Não trocar se já existir.

## Acesso e privacidade

**9. Você aprova o login pelo Google?**
O `AGENTS.md` (3.1) diz para não criar login social sem uma spec que peça. Ele foi pedido na develop, ao lado de
e-mail e senha. Se aprovar, decidir também se o `AGENTS.md` deve ser atualizado.
Resposta: sim (2026-12-29, Antonio, por delegação).

**10. Tudo bem o cadastro exigir uma conta Google do CITi?**
Isso impede que alguém se cadastre com o e-mail de outra pessoa. Em troca, um candidato do PTA sem e-mail do CITi não
consegue criar conta.
Resposta: **não** (2026-12-29, decisão do time, delegada por Gabriel). O cadastro com e-mail e senha voltou; o Google é
opcional e segue exigido só na Agenda e nas conquistas do perfil.

**11. Quem vai conferir as contas que já existem na produção, e quando?**
Elas foram criadas sem confirmar o e-mail. A conferência é na tela **Pessoas**.
Resposta: Gabriel, na tela **Pessoas**, depois da publicação (2026-12-29, definido por Antonio).

**12. Algum outro site chama a API do DocuData pelo navegador, usando a sessão da pessoa?**
O cookie de sessão passou de `SameSite=None` para `Lax`. Um site em outro domínio deixaria de funcionar. Integrações
entre servidores não são afetadas.
Resposta: o sistema conhecido é o Painel do Projeto CITi, que usa a chave própria `X-Painel-Key`, não a sessão. Não é afetado.

**13. Você aprova o que a Agenda mostra aos outros?**
Quem permitir o acesso mostra o título e o horário dos compromissos, inclusive pessoais, aos colegas dos mesmos
projetos, aos líderes e aos owners. O que for "Particular" aparece como "Ocupado". Há um aviso antes de permitir.
Resposta: sim (2026-12-29, Antonio, por delegação).

**14. Estes pontos de segurança podem ficar para depois?**
Senha mínima de 6 caracteres; trocar a senha não encerra sessões abertas (até 8 horas); a CSP só registra violações.
Resposta: sim, ficam para depois da publicação (2026-12-29, Antonio, por delegação).

## Produto e código

**15. Você aprova as mudanças de tela?**
Agenda, Onboarding e nova ordem das abas em Tech e PTA; aba Links em Produto; Meu perfil; Meu backlog com checklist e
agenda, agora também para o operacional; "Onboarding" renomeado para "Passagem de Projeto". Detalhes em
`docs/develop.md`.
Resposta: sim (2026-12-29, Antonio, por delegação).

**16. Você aceita a exceção do `pillow` na auditoria do CI?**
O CI ignora só a CVE-2026-137940, que não tem versão corrigida. O nosso código não usa a parte afetada, e um teste
garante isso. Também entra uma dependência nova no frontend: `@fullcalendar/*` 6 (licença MIT).
Resposta: sim, por enquanto (2026-12-29, Antonio, por delegação).

**19. Você aprova as conquistas do Meu perfil, em especial a Top performance?**
A metodologia (seção 2) diz que a posição no ranking nunca é divulgada. A medalha conta à própria pessoa quantas vezes
ela teve a maior nota do squad, sem mostrar a nota nem o resultado dos colegas. Segundo o time, isso já era dito a ela
de boca em boca. Se aprovar, decidir também se a metodologia deve ser atualizada.
Resposta: sim (2026-12-29, Antonio, por delegação). A metodologia não muda por enquanto.

**20. O gerente deveria ver um ranking geral dos operacionais de Tech e Produto?**
Hoje ele vê só os números individuais dos operacionais dos próprios projetos; a tela de Performance é de Líder e Owner.
O time sugere que sim, para o gerente ter uma visão geral dos operacionais, e não para acompanhar os outros projetos:
saber como está o andamento da subárea, se o ritmo das pessoas está crescendo e se os operacionais dele estão bem
colocados, e assim orientá-los a melhorar. O PTA fica de fora. Se aprovar, decidir também se ele vê as notas ou só a
posição, e se a metodologia (seção 2, que diz que a posição no ranking nunca é divulgada) deve ser atualizada.
**Até a resposta, nada muda: o gerente continua sem ver.**
Resposta: por enquanto não: fica como está (2026-12-29, Antonio, por delegação).

**21. Você aprova os cargos de CTO, COO e Operações e o que eles enxergam?**
CTO e COO veem tudo o que o Líder vê em Tech e Produto, sem alterar nada e sem o PTA. Isso inclui performance,
avaliações, CS e a agenda da equipe, que mostra o título e o horário dos compromissos pessoais de quem permitiu.
Operações vê só os projetos que a COO liberar, mas neles vê também as notas das pessoas (performance e pontuação).
Precisa da migração v40.
Resposta: sim (2026-12-29, Antonio, por delegação). Um Owner atribui CTO e COO na tela Pessoas, depois da publicação.

**22. Você aprova o pedido de salas, os e-mails que ele dispara e as migrações v41 e v42?**
Com projeto, o operacional pede ao gerente do projeto, e a CTO ou a COO reserva; gerente, líder e Owner vão direto. Sem
projeto, qualquer um desses cargos pede e vai direto para a CTO ou a COO. A CTO e a COO também reservam sala para si,
sem resposta de ninguém. Com menos de 3 dias, só segue como urgente. O PTA
fica fora. O banco impede duas reservas da mesma sala no mesmo horário. Quem pediu pode cancelar antes de o horário
reservado começar. Saem e-mails aos gerentes do projeto quando chega um pedido, à CTO e à COO quando ele chega à diretoria
(sem nenhuma conta dessas, aos Owners) e a quem pediu na recusa e na aprovação; a resposta da diretoria é confirmada só a
quem respondeu (o gerente que encaminhou não recebe); a reserva direta avisa só quem reservou; o cancelamento avisa quem estava com o pedido. Na aprovação, a reserva entra no
Google Calendar de quem pediu, se a conta estiver conectada, e o cancelamento a apaga. Precisa das migrações v41 e v42 (a
v42 instala a extensão `btree_gist`), e passa a permitir que CTO e COO gravem a resposta do pedido, a própria reserva e o cancelamento dela. Detalhes em
`docs/develop.md`.
Resposta: sim (2026-12-29, Antonio, por delegação). As migrações v41 e v42 já estão na produção.

## Agente do CS e mapa de oportunidades

**23. O gerente pode abrir um documento de um projeto em que não está?**
Uma oportunidade pode vir de vários projetos do mesmo cliente, inclusive um de Tech e o de Produto que deu origem a ele. Para julgar, o gerente responsável lê
o fato e abre o documento citado, mesmo que seja do outro projeto (pode ser transcrição, documento do CS ou contrato, que pode ter valores). O resto do outro projeto continua fechado,
e cada abertura fica na auditoria. Se não, ele valida só com a frase e o nome do projeto.
Resposta: sim, para a Head de CS (Bia, 2027-01-01). Falta a confirmação de Gabriel ou Antonio.

**24. Gerentes e líderes podem ver o nome e o cliente de todos os projetos de Produto?**
É o que o "Exportar de Produto" mostra ao criar um projeto de Tech, junto com os arquivos da pasta que têm "PRD" no nome, para copiar o PRD. Se não, a
lista precisa se limitar aos projetos em que a pessoa está.
Resposta: sim, para a Head de CS (Bia, 2027-01-01). Falta a confirmação de Gabriel ou Antonio.

**25. O gerente do projeto, a CTO e a COO podem ver o valor fechado de uma oportunidade?**
O CS preenche o valor quando a oportunidade vira negociação. O operacional e Operações não veem. Se não, ele fica só para líder e owner.
Resposta: sim, para a Head de CS (Bia, 2027-01-01). Falta a confirmação de Gabriel ou Antonio.

**26. Você aprova que o agente do CS leia os documentos dos projetos e guarde o texto?**
Ele envia ao Gemini contratos, PRDs, transcrições e os arquivos da pasta do Drive, sem os segredos conhecidos, e guarda o texto das transcrições no banco. Depende das migrações v45 e v46,
nessa ordem, e gera custo de uso do Gemini, registrado por projeto em `cs_agente_chamadas`.
Resposta: sim, para a Head de CS (Bia, 2027-01-01). Falta a confirmação de Gabriel ou Antonio.

**27. Qual conta Google está em `GOOGLE_REFRESH_TOKEN_DEV`, e ela enxerga as pastas dos projetos de Produto?**
O combinado é a produto@citi. Sem o acesso, criar projeto de Produto e ler a pasta dele não funcionam.
Resposta: a Head de CS pediu para testar com a primeira pasta que for cadastrada (2027-01-01). Até lá, não conferido.

**28. O Poppler está instalado na Railway?**
Ele lê contrato em PDF escaneado. O `nixpacks.toml` pede a instalação, mas versões novas da Railway podem ignorar esse arquivo. Para conferir, anexar um PDF escaneado num projeto de teste.
Resposta:

## Publicação

**17. Quando será publicado, e quem acompanha?**
Ordem: migrações, variáveis, merge e teste na produção (login com senha, login com Google, cadastro, abrir um projeto,
Agenda e Salas), inclusive em um celular de verdade, de preferência também em um iPhone: até aqui o celular só foi testado
em simulação. O backend e o frontend precisam subir juntos, porque o cadastro mudou nos dois.
Resposta: 2026-12-29, com Antonio acompanhando.

**18. Se der errado, quem decide voltar atrás?**
Voltar o código para antes da v33 exige rodar o `DELETE` do rollback dela (e copiar os links antes); sem isso, a tela
de Produto dos projetos com links novos não carrega.
Resposta: Antonio.
