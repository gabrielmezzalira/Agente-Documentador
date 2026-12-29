---
quick_id: 261227-saj
branch: feat/salas-ajustes
migration: v42
implementa: Sonnet 5.6 (backend e frontend em paralelo)
revisa: Opus 5.6
---

# Ajustes pedidos pelo usuário após testar as salas

## Regras
1. **Projeto opcional.** Quem pode pedir (operacional, gerente, líder, owner) pede sem projeto, mesmo sem estar em nenhum. Sem projeto, vai direto para CTO/COO. Com projeto, o caminho continua o mesmo. Com projeto, seguem valendo PTA fora, projeto entregue e acesso ao projeto.
2. Sem projeto e com menos de 3 dias, a liderança direta do aviso é "CTO ou COO" (para qualquer cargo).
3. Pedido sem projeto é visto por quem pediu, líder, owner, CTO e COO. Outro gerente não vê.
4. **Uma sala, uma reserva.** Duas reservas aprovadas da mesma sala em horários que se cruzam nunca coexistem, garantido pelo banco. **Acaba o "reservar mesmo assim"** (`mesmo_ocupada` sai do contrato). O segundo pedido continua aguardando: a diretoria troca a sala ou o horário, ou recusa. Encostar não é conflito.
5. **Cancelamento.** Só quem pediu cancela: pedido aguardando (qualquer etapa) ou aprovado cujo horário reservado ainda não começou. Cancelado é final e libera a sala. Recusado, cancelado ou já começado: 409 com texto claro.
6. Cancelar um aprovado apaga o evento do Google Calendar de quem pediu. Se o Google falhar, o cancelamento vale mesmo assim e o e-mail não promete que saiu da agenda.
7. **E-mails** (em segundo plano, falha registrada nunca derruba a resposta; uma mensagem por pessoa, sem duplicar):
   - pedido aguardando gerente → gerentes do projeto (já existe);
   - pedido na diretoria → CTO e COO (já existe);
   - recusado pelo gerente → quem pediu (já existe);
   - aprovado ou recusado pela diretoria → quem pediu (já existe) **e, novo, confirmação do resultado a quem respondeu na diretoria e ao gerente que encaminhou**. Quem pediu nunca recebe a segunda versão;
   - cancelado → quem estava com o pedido: aguardando gerente, os gerentes; aguardando diretoria, CTO e COO e o gerente que encaminhou; aprovado, quem aprovou e o gerente que encaminhou.
8. **Operações:** botão "Tirar de Operações" vermelho; o clique abre a pergunta de confirmação.
9. **Evolução da nota** vira gráfico de barras.
10. Cargos: nada muda. Owner atribui todos em Pessoas; Operações também pela COO.

## Migração v42 (bloco comentado, mesmo formato da v41: preflight, comandos em transação, conferência, rollback com aviso; idempotente)
- `project_id` deixa de ser NOT NULL.
- Status aceita `cancelado` (constraint `pedidos_sala_status_check`, recriada); coluna `cancelado_em timestamptz`.
- Coluna `evento_id text` (evento no Google de quem pediu).
- Coluna `sala_chave text`: nome normalizado por `nome_de_sala`, gravado pelo servidor no aceite. Preencher as linhas aprovadas antigas com minúsculas e espaços simples.
- `CREATE EXTENSION IF NOT EXISTS btree_gist WITH SCHEMA extensions;` e `CONSTRAINT pedidos_sala_sem_choque EXCLUDE USING gist (sala_chave WITH =, tsrange(sala_inicio, sala_fim) WITH &&) WHERE (status = 'aprovado')`.
- CHECK `pedidos_sala_chave_check`: aprovado exige `sala_chave` (senão o EXCLUDE não vale).
- Preflight mostra pares aprovados em choque, que precisam ser resolvidos antes.
- Rollback: diz o que se perde (não dá para voltar o NOT NULL com pedidos sem projeto; cancelados).
- `exigir_v41` passa a exigir a v42 (coluna `sala_chave`), 503 com texto citando v41 e v42.

## Contrato da API
- `GET /salas` ganha `pode_pedir: bool` (cargo em PEDEM). `projetos` pode vir vazio e a pessoa ainda pede.
- `Pedido`: `projeto_id`, `projeto_nome` e `subarea` podem ser null; `status` inclui `cancelado`; novos `cancelado_em: iso|null` e `posso_cancelar: bool` (calculado no servidor).
- `POST /salas/pedidos`: `project_id` opcional ou null.
- `POST /salas/pedidos/{id}/aprovar` `{sala, inicio, fim}`. Choque: 409 `{"codigo":"sala_ocupada","mensagem"}`, dizendo quem reservou, quando, e que é preciso escolher outra sala ou horário. A leitura prévia dá o texto; a violação do banco (código `23P01`) cai no mesmo 409.
- `POST /salas/pedidos/{id}/cancelar` sem corpo → Pedido. Quem vê mas não pediu: 403. Gravação condicional ao status lido.
- Cancelar e o aceite em segundo plano podem se cruzar: depois de criar o evento, gravar `evento_id`/`na_agenda` só se ainda estiver `aprovado`; se não estiver, apagar o evento criado.

## Frontend
- Modal: Projeto opcional, primeira opção "Sem projeto" (já escolhida), com texto curto dizendo para onde o pedido vai (diretoria, ou gerência do projeto pelo nome). Na agenda de um projeto, continua fixo. Botão "Pedir sala" em `/salas` depende de `pode_pedir`.
- Cartão: sem projeto mostra "Sem projeto"; situação Cancelado; botão "Cancelar pedido" quando `posso_cancelar`, sempre com confirmação em modal (aprovado: avisar que a sala é liberada).
- Resposta: tira "Reservar mesmo assim"; `sala_ocupada` mostra a mensagem e deixa trocar sala ou horário.
- Filtro de situação ganha Cancelado. Alvos de 44 px, 375 px sem rolagem, dois temas.
- Barras de 0 a 100, com valor em cima e sprint embaixo; sprint sem nota sem barra e com "—"; regra diferente continua marcada na lista; legível com 12 ou mais sprints em 375 px; `role="img"` com o resumo.
