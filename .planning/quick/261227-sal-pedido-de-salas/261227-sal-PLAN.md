---
quick_id: 261227-sal
branch: feat/salas
migration: v41
implementa: Sonnet 5.6 (backend e frontend em paralelo)
revisa: Opus 5.6
---

# Entrega 3: pedido de salas

## Regras de negócio
1. Quem trabalha em um projeto de Tech ou Produto pede uma sala: título, descrição (o motivo), dia, início, fim e, se quiser, um horário alternativo.
2. **Caminho:** operacional → gerente do projeto → Júlia (CTO) ou Marcela (COO). Quem é gerente **daquele projeto**, líder ou owner pula a primeira etapa. Gerente que está em outro projeto só como operacional é operacional ali (`papel_no_projeto`).
3. **Em cada etapa vale a primeira resposta.** As seguintes recebem 409 dizendo quem já respondeu.
4. **Antecedência:** 3 dias corridos, em data de Brasília (pedido na segunda vale para quinta em diante). Conta o mais próximo entre o sugerido e o alternativo. Com menos, só segue marcado como **urgente**; sem isso não é enviado, e a pessoa é orientada a falar com a liderança direta: operacional → gerente do projeto (pelo nome), gerente → líder, líder → CTO.
5. Mais de 3 horas: só avisa.
6. **Recusa** exige motivo, nas duas etapas.
7. **Aceite:** a diretoria escreve o nome da sala e confirma dia, início e fim (já preenchidos com o sugerido; um toque troca para o alternativo). O pedido mostra se foi no horário sugerido, no alternativo ou em outro.
8. Mesma sala já aprovada em horário que se cruza: avisa quem e quando, e só grava se a pessoa confirmar. Encostar (um termina às 15h, outro começa às 15h) não é conflito.
9. Projeto sem gerente vinculado: líder ou owner responde a primeira etapa. Owner também pode responder no lugar da diretoria, como já faz na aba Operações.
10. **PTA fica fora** (a diretoria não o vê). Operações não pede nem vê pedidos. Projeto entregue não pede.
11. Não há cancelamento nesta entrega.

## Migração v41 (`supabase_schema.sql`, bloco comentado como a v40: preflight, comandos, conferência, rollback com aviso)
Tabela `pedidos_sala`: `id uuid pk default gen_random_uuid()`, `project_id` FK projects cascade, `solicitante_id` FK pessoa cascade, `titulo text`, `descricao text`, `inicio`, `fim`, `alt_inicio`, `alt_fim` (`timestamp` sem fuso, horário de Brasília), `urgente boolean default false`, `status text` com CHECK, `gerente_id`/`diretoria_id` FK pessoa SET NULL, `gerente_em`/`diretoria_em timestamptz`, `motivo_recusa text`, `sala text`, `sala_inicio`, `sala_fim`, `na_agenda boolean` (nulo = ainda não se sabe), `criado_em timestamptz default now()`.
CHECKs: fim > início nos três pares; alternativo com os dois ou nenhum; aprovado exige sala e horário; recusado exige motivo. Índices em `status`, `project_id`, `solicitante_id`. RLS ligado e REVOKE como na v40.
Sem a tabela: `/salas` responde 503 com texto claro e nada mais muda.

## Contrato da API (`routers/salas.py`, regras em `services/salas.py`)
Datas sempre `"YYYY-MM-DDTHH:MM"`, horário de Brasília. Erros com `detail` texto, salvo onde indicado.

**GET /salas**
```
{ "hoje": "YYYY-MM-DD", "antecedencia_dias": 3, "max_horas": 3,
  "projetos": [{"id","nome","subarea","gerentes":[str],"vai_direto":bool}],   # onde posso pedir; [] = não pede
  "pedidos": [Pedido], "salas_usadas": [str] }                                # salas_usadas só para quem responde como diretoria; senão []
Pedido = { "id","projeto_id","projeto_nome","subarea","titulo","descricao",
  "solicitante": str, "meu": bool,
  "inicio","fim","alt_inicio"|null,"alt_fim"|null, "urgente": bool, "criado_em": iso,
  "status": "aguardando_gerente"|"aguardando_diretoria"|"recusado"|"aprovado",
  "respondo_como": "gerente"|"diretoria"|null,       # calculado no servidor, só enquanto a etapa espera resposta
  "gerente": {"nome","em"}|null, "diretoria": {"nome","em"}|null,
  "recusado_por": "gerente"|"diretoria"|null, "motivo_recusa": str|null,
  "sala": str|null, "sala_inicio"|null, "sala_fim"|null,
  "horario": "sugerido"|"alternativo"|"outro"|null, "na_agenda": bool|null }
```
Quem vê: operacional, os próprios; gerente, os próprios e os dos projetos que gerencia; líder, owner, CTO e COO, todos. Nunca PTA. Operações: 403. Vêm todos os que esperam resposta e os respondidos com menos de 90 dias ou com horário ainda por vir; mais novos primeiro.

**POST /salas/pedidos** `{project_id, titulo, descricao, inicio, fim, alt_inicio?, alt_fim?, urgente}` → 201 Pedido. 422: horário no passado, fim fora do dia, menos de 3 dias sem urgente (texto com a liderança direta). 403: sem acesso ao projeto, PTA, observador. 409: projeto entregue.
**POST /salas/pedidos/{id}/encaminhar** → Pedido. Aceite do gerente; vai para a diretoria.
**POST /salas/pedidos/{id}/recusar** `{motivo}` → Pedido. Vale para a etapa em que o pedido está.
**POST /salas/pedidos/{id}/aprovar** `{sala, inicio, fim, mesmo_ocupada: bool=false}` → Pedido. Conflito: 409 com `detail = {"codigo":"sala_ocupada","mensagem": str}`. Passado: 422.
Gravação sempre condicional ao status lido (`.eq("status", ...)`); nenhuma linha alterada = 409 com quem respondeu.
Pedido que a pessoa não pode ver: 404. Vê mas não responde: 403.

## Backend
- `ESCRITAS_DE_OBSERVADOR` libera `recusar` e `aprovar`; a rota confere o cargo exato. CTO/COO não pedem nem encaminham.
- Nomes de sala comparados sem acento, maiúsculas nem espaços repetidos.
- **E-mails** em segundo plano, no padrão de `routers/solicitacoes.py`; falha registrada, nunca derruba a resposta. Todo texto de pessoa passa por `escape`; assunto sem quebra de linha. Modelos em `email_service.py`, com link para `/salas` (`endereco_do_site()`):
  - pedido novo de operacional → todos os gerentes do projeto (`emails_da_gerencia`);
  - pedido que chegou à diretoria → contas `cto` e `coo` (sem nenhuma, os owners);
  - recusado → quem pediu, com o motivo e quem recusou;
  - aprovado → quem pediu, com sala, dia, horário, se mudou, e se já está na agenda ou se falta conectar a conta.
- **Google Calendar** no aceite, antes do e-mail e também em segundo plano: se quem pediu tem conexão válida e `agenda_liberada_em`, cria o compromisso só na agenda dessa pessoa, com `location` = sala. Reaproveitar `services/google_agenda.py` e `agenda_equipe.corpo_novo`. Grava `na_agenda`. Google não configurado, sem v34 ou com falha = `false`, com o e-mail coerente.
- Sem consulta por pedido na listagem: ler projetos, pessoas e vínculos em lote.
- `registrar_auditoria` nas respostas. Não mexer no `mcp_remoto`.
- Testes: cada regra acima; os sete cargos em cada rota; PTA; gerente de outro projeto; gerente operacional em outro; duas respostas seguidas; limite exato de 3 dias (2 x 3) e virada do dia em Brasília x UTC; conflito com nome escrito diferente e horários encostados; e-mail com HTML no título; falha do e-mail e do Google; tabela ausente.

## Frontend
- **Tela `/salas`** e item **Salas** no menu (Trabalho, depois de Meu backlog), para todos menos Operações. Também em `ChooserHeader` e nos títulos.
  - Botão **Pedir sala** se `projetos` não é vazio.
  - **Para responder** (tem `respondo_como`), urgentes primeiro e depois o horário mais próximo. **Meus pedidos.** Para quem vê os de outros, **Outros pedidos**, com filtro por situação. Um pedido aparece em um só bloco. Vazio com texto útil.
  - Cartão: título, projeto, quem pediu, dia e horário por extenso em pt-BR, alternativo, descrição, etiqueta Urgente, etapa atual em palavras, resposta (quem, sala, horário confirmado e se mudou, ou o motivo). Horário já passado sem resposta fica indicado. Aprovado com `na_agenda` falso, do próprio: sugerir conectar a conta em Meu perfil.
- **Modal de pedido** (`components/salas/PedirSalaModal.tsx`): projeto (escondido se já definido), título, descrição, dia, início, fim, alternativo opcional que se abre. Com menos de 3 dias, aviso e a caixa **É urgente**; sem marcar, o envio fica bloqueado e o texto orienta a falar com a liderança direta (nome dos gerentes; se `vai_direto`, o líder). Mais de 3 h: aviso. "Hoje" é o `hoje` do servidor.
- **Modal de resposta:** encaminhar (gerente) e recusar com motivo; aprovar (diretoria) com sala (sugestões de `salas_usadas` em `datalist`), dia, início, fim e botão "Usar o alternativo". Em `sala_ocupada`, mostra a mensagem e o botão "Reservar mesmo assim". Em 409 comum, mostra o texto e recarrega.
- **Agenda do projeto:** o botão bloqueado vira **Pedir sala**, para operacional, gerente, líder e owner em Tech; e também na agenda de Produto (`produto/Agenda.tsx`). Nunca em PTA nem para observadores. Abre o mesmo modal com o projeto fixo, busca `GET /salas` ao abrir, e no fim mostra um aviso com link para `/salas`.
- Regras puras (antecedência, duração, ordem, textos de horário) em `app/lib/salas.ts`, testadas de verdade como em `tests/filtros-dashboard.test.mjs`.
- 375 px sem rolagem lateral, alvos de 44 px, `components/ds`, tema claro e escuro, foco e leitor de tela.

## Documentos (backend)
`docs/develop.md`: tirar "Pedir sala" de "Para depois", nova seção da entrega com a v41, e a hierarquia operacional → gerente do projeto → líder → CTO, com a nota de que o caso do operacional sem projeto não é tratado (decisão do usuário). Bíblia, guia e a pergunta 22 em `docs/perguntas-antes-da-main.md` (aprovar o fluxo das salas, os e-mails que ele dispara e a v41), com "_sem resposta_".

## Regras para quem implementa
- Não commitar, não trocar de branch, não subir nem parar servidores, não rodar `npm run build`, não tocar em `.env`, no banco nem em `ambiente-local/`.
- Depois de `npx tsc --noEmit`, rodar `git checkout -- docudata-frontend/tsconfig.tsbuildinfo`.
- Backend mexe só em `docudata-backend/` e `docs/`. Frontend, só em `docudata-frontend/`.
- Português com acentos na interface e nos comentários; comentários curtos, só onde a regra não é óbvia.
