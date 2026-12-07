# MCP do DocuData por pessoa

Data: 2026-12-06 · Pedido do usuário: "eu preciso criar uma versao do mcp tanto pros gerentes quantos pros operacionais, mas so com o acesso que eles tem dentro do docudata, tipo, se a pessoa é gerente em um projeto, mas operacional em outro, de o devido acesso" e "tem que ser apenas oq a pessoa consegue fazer dentro do docudata normal".

## Decisões do usuário

| Tema | Decisão |
|---|---|
| Ações | Permitidas, não só leitura. |
| Hospedagem | A mais fácil para quem usa: conector na nuvem, adicionado no Claude por URL. |
| Ações da v1 | Kanban, registros da sprint, aprovação e avaliação, propostas e solicitações. |
| Proteção | Prévia + confirmação nas ações que mexem em nota ou apagam algo. |
| Arquitetura | Opção A: MCP dentro do backend FastAPI, chamando as rotas existentes com a sessão da pessoa. |
| Tutorial | Uma página no DocuData explicando como conectar. |
| MCP atual (`docudata-mcp/`) | Continua igual, local, com acesso total, só do dono. |

## Decisões tomadas por mim (rulings)

- **Sem `consultar` nem `tabelas`.** SQL livre ignoraria as regras de acesso.
- **O papel vem sempre do banco**, nunca do token do conector. Se a pessoa mudar de cargo ou sair de um projeto, a próxima chamada já reflete isso.
- **Ferramentas de líder não aparecem** na lista de quem não é líder ou owner. Para gerente e operacional, as ferramentas de gestão aparecem, e a recusa por projeto vem da própria rota (mesma mensagem do site).
- **Fora da v1:** anexos de task, criar, iniciar ou apagar sprint, importar funcionalidades de contrato.
- **Código de confirmação assinado** (HMAC), sem tabela. Vale 10 minutos e só para a mesma pessoa, ferramenta e argumentos.
- **Interruptor `MCP_HABILITADO`** no Railway. Desligado: `/mcp` e as rotas OAuth respondem 404.

## Arquitetura

```
Claude (conector) ──HTTP──▶ backend /mcp  (MCP streamable HTTP, SDK mcp)
                               │  valida access token (tabela mcp_tokens)
                               │  monta JWT de sessão da pessoa (criar_jwt)
                               ▼
                    chamada in-process (ASGI) às rotas atuais
                    com cookie docudata_session = JWT da pessoa
                               ▼
                    services/acesso.py decide (papel_no_projeto etc.)
```

- **Onde:** módulo novo `docudata-backend/mcp_remoto/`, montado no `main.py` em `/mcp` só quando `MCP_HABILITADO=true`.
- **Chamada às rotas:** `httpx.AsyncClient(transport=ASGITransport(app=app))` com o cookie `docudata_session`. As ferramentas não acessam o Supabase direto, então toda regra do site vale sem ser reescrita.
- **Dependência nova:** `mcp` (SDK 2.x) no `requirements.txt` do backend.
- **Rastro:** onde a rota aceita `autor` (tasks e funcionalidades), a ferramenta manda `"<nome> (via Claude)"`.
- **Rate limit:** cada pessoa tem o próprio balde (`client=("mcp:<pessoa_id>", 0)` no transporte).

## Login (OAuth)

Usa o provedor OAuth do SDK (`OAuthAuthorizationServerProvider`): registro dinâmico de cliente, `/authorize`, `/token`, renovação e revogação.

1. A pessoa adiciona a URL `https://<backend>/mcp` como conector no Claude.
2. O Claude se registra e abre `/authorize`, que redireciona para a página do frontend **"Conectar o Claude à sua conta"** (`/conectar-claude`).
3. A página pede login normal se não houver sessão, mostra quem está conectando e o que o Claude vai poder fazer ("o mesmo que você faz no site"), e tem os botões **Permitir** e **Cancelar**.
4. Permitir chama `POST /mcp-oauth/consentir` (com a sessão do site), que gera o código de autorização e devolve a URL de retorno do Claude.
5. O Claude troca o código por tokens em `/token`.

**Tokens:** o access token vale 1 hora e o refresh token vale 30 dias. Os dois são guardados só como hash SHA-256.

### Migração v23 (manual)

```sql
CREATE TABLE IF NOT EXISTS mcp_clientes (
    client_id     text PRIMARY KEY,
    dados         jsonb NOT NULL,          -- metadados do registro dinâmico
    criado_em     timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS mcp_tokens (
    id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    pessoa_id     uuid REFERENCES pessoa(id) ON DELETE CASCADE,
    client_id     text NOT NULL,
    tipo          text NOT NULL CHECK (tipo IN ('pedido', 'codigo', 'access', 'refresh')),
    token_hash    text NOT NULL UNIQUE,
    expira_em     timestamptz NOT NULL,
    dados         jsonb,                   -- code_challenge, redirect_uri, escopos
    nome_conexao  text,                    -- ex.: "Claude"
    criado_em     timestamptz NOT NULL DEFAULT now(),
    ultimo_uso_em timestamptz,
    revogado_em   timestamptz
);
CREATE INDEX IF NOT EXISTS mcp_tokens_pessoa_idx ON mcp_tokens (pessoa_id);
```

O pedido aberto pelo `/authorize` fica como `tipo = 'pedido'` (10 minutos, sem pessoa) até o consentimento.

O código de autorização fica na mesma tabela (`tipo = 'codigo'`, vale 5 minutos, uso único).

## Página "Conexões com o Claude"

Rota `/conexoes-claude`, com link no menu do usuário. Ela tem três partes:

- **Tutorial:**
  - passo a passo para adicionar o conector no Claude (web e desktop);
  - botão "Copiar URL";
  - exemplos de pedido por papel. Operacional: "quais tasks estão comigo?" e "move a task X para em andamento". Gerente: "registra a daily de hoje do projeto Y com isto: …" e "quem ainda não foi avaliado nesta sprint?".
- **Conexões ativas:** nome, data de criação e último uso.
- **Desconectar:** revoga todos os tokens daquela conexão.

Rotas: `GET /mcp-oauth/conexoes` e `DELETE /mcp-oauth/conexoes/{client_id}`. Só valem para a pessoa logada.

## Ferramentas

Cada ferramenta chama a rota que o site usa para a mesma coisa. Projeto e sprint aceitam nome ou id.

### Leitura (todos)

| Ferramenta | O que traz |
|---|---|
| `meus_projetos` | Projetos visíveis, com o papel da pessoa em cada um. |
| `resumo_projeto` | Painel, escopo e sprint atual. |
| `tasks` | Tasks do projeto, com filtros por sprint e coluna e `minhas=true`. |
| `funcionalidades` | Funcionalidades e status. |
| `metricas` | Métricas que o site mostra para o papel. |
| `documentacao`, `documento` | Dailies, planning, review, retro, atas e documentos gerados. |
| `discovery` | Requisitos e discovery do projeto. |
| `propostas` | Propostas de melhoria e status. |
| `metodologia` | Texto da metodologia. |

### Leitura (gerente no projeto)

`extrato_pontos` (SPI e extrato por operacional), `transcricao_reuniao`, `pendencias_avaliacao`.

### Leitura (só líder/owner, escondidas dos outros)

`performance`, `historico_pessoa`, `acompanhamento`, `historico_avaliacoes`.

### Ações

⚠️ = prévia + confirmação.

| Grupo | Ferramentas |
|---|---|
| Kanban | `criar_task`, `editar_task`, `mover_task`, `puxar_task`, `devolver_task`, `apagar_task` ⚠️ |
| Registros da sprint | `registrar_daily`, `registrar_planning`, `registrar_review`, `registrar_retro`, `registrar_ata`, `gerar_documento` |
| Aprovação e avaliação | `aprovar_task`, `rejeitar_task` ⚠️, `concluir_funcionalidade`, `reabrir_funcionalidade` ⚠️, `avaliar_operacional` ⚠️, `confirmar_avaliacoes_da_sprint` ⚠️ |
| Propostas e solicitações | `propor_melhoria`, `decidir_proposta`, `pedir_task_extra`, `responder_sugestao` |

Ferramentas de ação levam a anotação `destructiveHint` quando têm ⚠️ e `readOnlyHint` nas de leitura.

## Prévia e confirmação

1. A primeira chamada de uma ferramenta ⚠️ **não altera nada**. Ela devolve:
   - o que vai acontecer;
   - o impacto, por exemplo "rejeitar conta como reabertura na Qualidade de Fulano" ou "a avaliação entra na nota da semana";
   - um `codigo_confirmacao`.
2. O Claude mostra a prévia e só chama de novo com `confirmacao=<código>` depois que a pessoa aceitar.
3. O código é `HMAC(segredo, pessoa_id | ferramenta | argumentos normalizados | expira_em)` e vale 10 minutos. Argumento diferente, pessoa diferente ou código vencido é recusado, com a mensagem "a confirmação não bate com o pedido; peça a prévia de novo".

## Erros

| Resposta da rota | O que a ferramenta devolve |
|---|---|
| 401 | "Sua conexão expirou; reconecte o DocuData no Claude." |
| 403 | A mesma mensagem do site (ex.: "Você não tem acesso a este projeto"). |
| 404 | "Não encontrei <coisa> com esse nome/id." |
| 409 / 422 | A mensagem do campo, sem alteração. |
| 500 | "Deu erro no DocuData; confira no site antes de tentar de novo." |

Nome ambíguo (dois projetos ou duas tasks batem) devolve as opções em vez de escolher uma.

## Testes

Seguem o padrão do backend, com `FakeClient` e `pytest`.

- **OAuth:**
  - registro, consentimento e troca de código;
  - código usado duas vezes é recusado;
  - renovação funciona;
  - token vencido e token revogado recebem 401.
- **Acesso:**
  - operacional chamando `aprovar_task` recebe o 403 da rota;
  - pessoa gerente no projeto A e operacional no B aprova no A e é recusada no B;
  - `performance` não aparece na lista de ferramentas de gerente nem de operacional.
- **Confirmação:**
  - a prévia não grava nada;
  - o código só vale com os mesmos argumentos;
  - código vencido é recusado.
- **Rastro:** uma ação via MCP grava " (via Claude)" no autor.
- **Nada vaza:**
  - nenhuma resposta contém `senha_hash`, tokens ou colunas que o site não mostra;
  - nenhuma ferramenta faz `select` direto no Supabase.
- **Interruptor:** com `MCP_HABILITADO` desligado, `/mcp` responde 404.

## Lançamento

1. Deploy com `MCP_HABILITADO=false` e a migração v23 aplicada.
2. Liga a variável e faz um piloto: o dono, 1 gerente e 1 operacional por alguns dias.
3. Libera para todos. O tutorial já está na página "Conexões com o Claude".

## Fora de escopo

- Anexos, sprints (criar, iniciar, apagar) e importação de contrato.
- SQL livre.
- Mudanças no MCP local `docudata-mcp/`.
