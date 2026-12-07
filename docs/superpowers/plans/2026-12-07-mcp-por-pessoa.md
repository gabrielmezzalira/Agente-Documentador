# MCP do DocuData por pessoa — Plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Conector MCP na nuvem, dentro do backend, em que cada pessoa entra com a própria conta do DocuData e só vê e faz o que o site deixa, com o papel decidido projeto a projeto.

**Architecture:** Módulo novo `docudata-backend/mcp_remoto/`. O SDK `mcp` 2.3.0 (`MCPServer` + `OAuthAuthorizationServerProvider`) cuida do OAuth e do transporte HTTP. Cada ferramenta chama as rotas atuais do backend em processo (`httpx.ASGITransport`) com um JWT de sessão da pessoa, então `services/acesso.py` decide tudo, como no site. Tudo fica atrás da variável `MCP_HABILITADO`.

**Tech Stack:** FastAPI, supabase-py, `mcp==2.3.0`, httpx, pytest + `tests/fake_supabase.FakeClient`; Next.js 15 (inline styles + `app/components/ds`), testes `node --test`.

**Spec:** `docs/superpowers/specs/2026-12-06-mcp-por-pessoa-design.md`

## Global Constraints

- Backend: `cd docudata-backend && .venv/bin/python -m pytest` (o comando `python` não existe nesta máquina).
- Frontend: rodar **as duas** checagens, `npx tsc --noEmit` e `npm test`.
- Migração é manual: o SQL vai como comentário no fim de `docudata-backend/supabase_schema.sql`, com o rótulo v23, e o usuário roda à mão.
- A tabela de pessoas se chama `pessoa` (singular).
- Subáreas internas: `dados` (Tech), `dev` (Produto), `pta`. Não usar o valor legado `produto`.
- Código, comentários e mensagens em português, no estilo dos arquivos vizinhos (comentário só onde explica um porquê).
- Validades: pedido 10 min, código 5 min, access 1 h, refresh 30 dias, confirmação 10 min.
- Nenhuma ferramenta faz `select` de dados de projeto direto no Supabase. Só são permitidas leituras de identidade: a linha da pessoa em `pessoa` e `papel_no_projeto`.
- Commit e push direto na `main` (autorizado). Mensagens terminam com `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Nunca usar opus em subagentes; usar sonnet.

### Ajustes à spec decididos no plano

1. **Pedido de autorização.** O pedido que vai do `/authorize` até a tela de consentimento fica em `mcp_tokens` com `tipo = 'pedido'` e `pessoa_id` nulo, porque ainda não se sabe quem é a pessoa. Por isso `pessoa_id` passa a aceitar nulo.
2. **Sem a ferramenta `foto`.** A rota `/fotos` é de foto de perfil, não da foto do início da sprint, que já aparece em `tasks`.
3. **"(via Claude)"** entra pelo campo `autor` que as rotas de task e funcionalidade já aceitam. Isso cobre o histórico de tasks e de funcionalidades. Edições de avaliação gravam `editor_id`, que continua sendo a própria pessoa.
4. **Rate limit por pessoa.** O `ASGITransport` usa `client=("mcp:<pessoa_id>", 0)`. Assim o limite do Gemini nas rotas de sprint-docs conta por pessoa, e não um único balde para todo o MCP.

A Tarefa 1 atualiza a spec com esses quatro pontos.

---

## Estrutura de arquivos

**Backend (`docudata-backend/`)**

| Arquivo | Responsabilidade |
|---|---|
| `mcp_remoto/__init__.py` | Vazio (pacote). |
| `mcp_remoto/tokens.py` | Emitir, buscar, revogar e listar tokens. Só o hash SHA-256 vai ao banco. |
| `mcp_remoto/confirmacao.py` | Código de confirmação HMAC (gerar e conferir). |
| `mcp_remoto/provedor.py` | `ProvedorDocuData`: o provedor OAuth do SDK sobre `tokens.py`. |
| `mcp_remoto/consentimento.py` | Router `/mcp-oauth`: ver pedido, consentir, recusar, listar e desconectar conexões. |
| `mcp_remoto/chamada.py` | Pessoa do token, chamada em processo às rotas, tradução de erros, resolução de projeto e sprint por nome, `autor`. |
| `mcp_remoto/ferramentas_leitura.py` | Ferramentas de leitura e `registrar(servidor)`. |
| `mcp_remoto/ferramentas_acoes.py` | Ferramentas de ação (com e sem confirmação) e `registrar(servidor)`. |
| `mcp_remoto/servidor.py` | `ServidorDocuData` (esconde ferramentas de líder), `criar_servidor()`, `montar(app)`, `habilitado()`. |
| `main.py` | Chama `montar(app)` no fim e roda o `session_manager` no lifespan. |
| `requirements.txt` | `mcp==2.3.0` e `httpx>=0.27`. |
| `supabase_schema.sql` | Bloco comentado da migração v23. |
| `tests/test_mcp_*.py` | Um arquivo por módulo acima. |

**Frontend (`docudata-frontend/`)**

| Arquivo | Responsabilidade |
|---|---|
| `app/lib/api.ts` | `verPedidoClaude`, `consentirClaude`, `recusarClaude`, `listarConexoesClaude`, `desconectarClaude`. |
| `app/login/page.tsx` | Volta para `?voltar=` depois do login (só caminho relativo). |
| `app/components/AuthGuard.tsx` | Sem sessão, manda para `/login?voltar=<caminho atual>`. |
| `app/conectar-claude/page.tsx` | Tela de consentimento. |
| `app/conexoes-claude/page.tsx` | Tutorial, conexões ativas e Desconectar. |
| `app/components/shell/navItems.ts` | Item "Conexões com o Claude" (grupo Sistema) e título da tela. |
| `app/components/shell/Icon.tsx` | Ícone `plug`. |
| `tests/conexoes-claude.test.mjs` | Testes de texto, no padrão dos outros `.test.mjs`. |

---

# ONDA 1 — Back-end

### Task 1: Migração v23, dependências, ajustes da spec e `tokens.py`

**Files:**
- Modify: `docudata-backend/supabase_schema.sql` (append)
- Modify: `docudata-backend/requirements.txt`
- Modify: `docs/superpowers/specs/2026-12-06-mcp-por-pessoa-design.md`
- Create: `docudata-backend/mcp_remoto/__init__.py`, `docudata-backend/mcp_remoto/tokens.py`
- Test: `docudata-backend/tests/test_mcp_tokens.py`

**Interfaces:**
- Produces:
  - `tokens.VALIDADE: dict[str, timedelta]`
  - `tokens.hash_token(token: str) -> str`
  - `tokens.emitir(client, tipo, *, client_id, pessoa_id=None, dados=None, agora=None) -> tuple[str, datetime]`
  - `tokens.buscar(client, tipo, token, agora=None) -> dict | None`
  - `tokens.revogar(client, token, agora=None) -> None`
  - `tokens.revogar_conexao(client, pessoa_id, client_id, agora=None) -> None`
  - `tokens.marcar_uso(client, linha_id, agora=None) -> None`
  - `tokens.conexoes(client, pessoa_id, agora=None) -> list[dict]`, com as chaves `client_id`, `nome`, `criado_em`, `ultimo_uso_em`

- [ ] **Step 1: Adicionar a migração v23 no fim de `supabase_schema.sql`**

```sql

-- ===== v23 — MCP do DocuData por pessoa (conector do Claude) =====
-- Rodar à mão no SQL Editor do Supabase antes de ligar MCP_HABILITADO.
-- CREATE TABLE IF NOT EXISTS mcp_clientes (
--     client_id     text PRIMARY KEY,
--     dados         jsonb NOT NULL,
--     criado_em     timestamptz NOT NULL DEFAULT now()
-- );
-- CREATE TABLE IF NOT EXISTS mcp_tokens (
--     id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
--     pessoa_id     uuid REFERENCES pessoa(id) ON DELETE CASCADE,  -- nulo só em 'pedido'
--     client_id     text NOT NULL,
--     tipo          text NOT NULL CHECK (tipo IN ('pedido', 'codigo', 'access', 'refresh')),
--     token_hash    text NOT NULL UNIQUE,
--     expira_em     timestamptz NOT NULL,
--     dados         jsonb,
--     criado_em     timestamptz NOT NULL DEFAULT now(),
--     ultimo_uso_em timestamptz,
--     revogado_em   timestamptz
-- );
-- CREATE INDEX IF NOT EXISTS mcp_tokens_pessoa_idx ON mcp_tokens (pessoa_id);
-- Rollback: DROP TABLE mcp_tokens; DROP TABLE mcp_clientes;
```

- [ ] **Step 2: Acrescentar ao `requirements.txt`**

```
mcp==2.3.0
httpx>=0.27
```

- [ ] **Step 3: Atualizar a spec com os quatro ajustes**

Em `docs/superpowers/specs/2026-12-06-mcp-por-pessoa-design.md`:
- **Migração v23:** troque `pessoa_id uuid NOT NULL REFERENCES pessoa(id)` por `pessoa_id uuid REFERENCES pessoa(id)` e `CHECK (tipo IN ('codigo', 'access', 'refresh'))` por `CHECK (tipo IN ('pedido', 'codigo', 'access', 'refresh'))`. Acrescente `mcp_tokens_pessoa_idx` igual ao Step 1. Abaixo do bloco SQL, acrescente a frase: "O pedido aberto pelo `/authorize` fica como `tipo = 'pedido'` (10 minutos, sem pessoa) até o consentimento."
- **Tabela "Leitura (todos)":** apague a linha `foto`.
- **Seção Arquitetura, item "Rastro":** troque por "Rastro: onde a rota aceita `autor` (tasks e funcionalidades), a ferramenta manda `\"<nome> (via Claude)\"`."
- **Seção Arquitetura:** acrescente o item "Rate limit: cada pessoa tem o próprio balde (`client=(\"mcp:<pessoa_id>\", 0)` no transporte)."

- [ ] **Step 4: Escrever o teste que falha**

`docudata-backend/tests/test_mcp_tokens.py`:

```python
"""Tokens do conector do Claude: só o hash vai ao banco; vencido ou revogado não vale."""
from datetime import datetime, timedelta, timezone

from mcp_remoto import tokens
from tests.fake_supabase import FakeClient

AGORA = datetime(2026, 12, 7, 12, 0, tzinfo=timezone.utc)


def _fake():
    return FakeClient({"mcp_tokens": []}, defaults={"mcp_tokens": {"revogado_em": None, "ultimo_uso_em": None}})


def test_emitir_guarda_so_o_hash():
    db = _fake()
    token, expira = tokens.emitir(db, "access", client_id="c1", pessoa_id="p1", agora=AGORA)
    linha = db.tables["mcp_tokens"][0]
    assert token not in str(linha)
    assert linha["token_hash"] == tokens.hash_token(token)
    assert expira == AGORA + timedelta(hours=1)


def test_buscar_recusa_vencido_revogado_e_tipo_errado():
    db = _fake()
    token, _ = tokens.emitir(db, "codigo", client_id="c1", pessoa_id="p1", agora=AGORA)
    assert tokens.buscar(db, "codigo", token, agora=AGORA)["pessoa_id"] == "p1"
    assert tokens.buscar(db, "access", token, agora=AGORA) is None
    assert tokens.buscar(db, "codigo", token, agora=AGORA + timedelta(minutes=6)) is None
    tokens.revogar(db, token, agora=AGORA)
    assert tokens.buscar(db, "codigo", token, agora=AGORA) is None


def test_revogar_conexao_derruba_access_e_refresh_da_pessoa_naquele_cliente():
    db = _fake()
    a, _ = tokens.emitir(db, "access", client_id="c1", pessoa_id="p1", agora=AGORA)
    r, _ = tokens.emitir(db, "refresh", client_id="c1", pessoa_id="p1", agora=AGORA)
    outro, _ = tokens.emitir(db, "access", client_id="c2", pessoa_id="p1", agora=AGORA)
    tokens.revogar_conexao(db, "p1", "c1", agora=AGORA)
    assert tokens.buscar(db, "access", a, agora=AGORA) is None
    assert tokens.buscar(db, "refresh", r, agora=AGORA) is None
    assert tokens.buscar(db, "access", outro, agora=AGORA) is not None


def test_conexoes_lista_por_cliente_com_ultimo_uso():
    db = _fake()
    a, _ = tokens.emitir(db, "access", client_id="c1", pessoa_id="p1",
                         dados={"cliente_nome": "Claude"}, agora=AGORA)
    tokens.emitir(db, "refresh", client_id="c1", pessoa_id="p1", dados={"cliente_nome": "Claude"}, agora=AGORA)
    linha = tokens.buscar(db, "access", a, agora=AGORA)
    tokens.marcar_uso(db, linha["id"], agora=AGORA + timedelta(minutes=3))
    lista = tokens.conexoes(db, "p1", agora=AGORA + timedelta(minutes=5))
    assert lista == [{"client_id": "c1", "nome": "Claude", "criado_em": AGORA.isoformat(),
                      "ultimo_uso_em": (AGORA + timedelta(minutes=3)).isoformat()}]
```

Antes de rodar, confira duas coisas no FakeClient: se ele expõe as tabelas como `db.tables` (abra `tests/fake_supabase.py`) e se ele gera `id` nos inserts. Se o atributo tiver outro nome, ajuste o teste. Se não gerar `id`, use `defaults` com uma função ou gere o `id` em `tokens.emitir` com `str(uuid4())`. Prefira gerar em `emitir`: funciona nos dois casos.

- [ ] **Step 5: Rodar e ver falhar**

Run: `cd docudata-backend && .venv/bin/python -m pytest tests/test_mcp_tokens.py -v`
Expected: FAIL com `ModuleNotFoundError: No module named 'mcp_remoto'`

- [ ] **Step 6: Implementar**

`docudata-backend/mcp_remoto/__init__.py`: arquivo vazio.

`docudata-backend/mcp_remoto/tokens.py`:

```python
"""Tokens do conector do Claude (MCP remoto). O banco só guarda o hash SHA-256:
quem lê a tabela não consegue se passar por ninguém."""
import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from uuid import uuid4

TABELA = "mcp_tokens"
VALIDADE = {
    "pedido": timedelta(minutes=10),
    "codigo": timedelta(minutes=5),
    "access": timedelta(hours=1),
    "refresh": timedelta(days=30),
}


def _agora() -> datetime:
    return datetime.now(timezone.utc)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def emitir(client, tipo: str, *, client_id: str, pessoa_id: str | None = None,
           dados: dict | None = None, agora: datetime | None = None) -> tuple[str, datetime]:
    agora = agora or _agora()
    token = secrets.token_urlsafe(32)
    expira = agora + VALIDADE[tipo]
    client.table(TABELA).insert({
        "id": str(uuid4()),
        "tipo": tipo,
        "token_hash": hash_token(token),
        "client_id": client_id,
        "pessoa_id": pessoa_id,
        "dados": dados or {},
        "expira_em": expira.isoformat(),
        "criado_em": agora.isoformat(),
    }).execute()
    return token, expira


def buscar(client, tipo: str, token: str, agora: datetime | None = None) -> dict | None:
    agora = agora or _agora()
    linhas = client.table(TABELA).select("*").eq("token_hash", hash_token(token)).eq("tipo", tipo).execute().data or []
    if not linhas:
        return None
    linha = linhas[0]
    if linha.get("revogado_em") or datetime.fromisoformat(linha["expira_em"]) <= agora:
        return None
    return linha


def revogar(client, token: str, agora: datetime | None = None) -> None:
    agora = agora or _agora()
    client.table(TABELA).update({"revogado_em": agora.isoformat()}).eq("token_hash", hash_token(token)).execute()


def revogar_conexao(client, pessoa_id: str, client_id: str, agora: datetime | None = None) -> None:
    agora = agora or _agora()
    client.table(TABELA).update({"revogado_em": agora.isoformat()}).eq("pessoa_id", pessoa_id).eq("client_id", client_id).execute()


def marcar_uso(client, linha_id: str, agora: datetime | None = None) -> None:
    agora = agora or _agora()
    client.table(TABELA).update({"ultimo_uso_em": agora.isoformat()}).eq("id", linha_id).execute()


def conexoes(client, pessoa_id: str, agora: datetime | None = None) -> list[dict]:
    """Uma linha por cliente com refresh válido; o último uso vem dos access tokens."""
    agora = agora or _agora()
    linhas = client.table(TABELA).select("*").eq("pessoa_id", pessoa_id).execute().data or []
    vivas = [l for l in linhas if not l.get("revogado_em") and datetime.fromisoformat(l["expira_em"]) > agora]
    saida: dict[str, dict] = {}
    for l in sorted(vivas, key=lambda l: l["criado_em"]):
        if l["tipo"] == "refresh" and l["client_id"] not in saida:
            saida[l["client_id"]] = {"client_id": l["client_id"], "nome": (l.get("dados") or {}).get("cliente_nome", "Claude"),
                                     "criado_em": l["criado_em"], "ultimo_uso_em": None}
    for l in linhas:
        c = saida.get(l["client_id"])
        if c and l["tipo"] == "access" and l.get("ultimo_uso_em") and (c["ultimo_uso_em"] or "") < l["ultimo_uso_em"]:
            c["ultimo_uso_em"] = l["ultimo_uso_em"]
    return list(saida.values())
```

- [ ] **Step 7: Rodar e ver passar**

Run: `cd docudata-backend && .venv/bin/pip install -r requirements.txt -q && .venv/bin/python -m pytest tests/test_mcp_tokens.py -v`
Expected: 4 passed

- [ ] **Step 8: Commit**

```bash
git add docudata-backend/supabase_schema.sql docudata-backend/requirements.txt docudata-backend/mcp_remoto docudata-backend/tests/test_mcp_tokens.py docs/superpowers/specs/2026-12-06-mcp-por-pessoa-design.md
git commit -m "feat(mcp-remoto): tokens do conector (só hash no banco) e migração v23

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 2: Código de confirmação (`confirmacao.py`)

**Files:**
- Create: `docudata-backend/mcp_remoto/confirmacao.py`
- Test: `docudata-backend/tests/test_mcp_confirmacao.py`

**Interfaces:**
- Produces:
  - `confirmacao.VALIDADE_SEGUNDOS = 600`
  - `confirmacao.gerar(pessoa_id: str, ferramenta: str, args: dict, agora: float | None = None) -> str`
  - `confirmacao.conferir(pessoa_id, ferramenta, args, codigo, agora=None) -> bool`
  - `confirmacao.RECUSA = "A confirmação não bate com o pedido; peça a prévia de novo."`

- [ ] **Step 1: Teste que falha**

```python
"""Código de confirmação: só vale para a mesma pessoa, ferramenta e argumentos, por 10 minutos."""
from mcp_remoto import confirmacao as c

ARGS = {"task_id": "t1", "motivo": "faltou teste"}


def test_mesmo_pedido_confere():
    codigo = c.gerar("p1", "rejeitar_task", ARGS, agora=1000)
    assert c.conferir("p1", "rejeitar_task", dict(reversed(ARGS.items())), codigo, agora=1100)


def test_argumento_pessoa_ou_ferramenta_diferente_nao_confere():
    codigo = c.gerar("p1", "rejeitar_task", ARGS, agora=1000)
    assert not c.conferir("p1", "rejeitar_task", {**ARGS, "task_id": "t2"}, codigo, agora=1000)
    assert not c.conferir("p2", "rejeitar_task", ARGS, codigo, agora=1000)
    assert not c.conferir("p1", "apagar_task", ARGS, codigo, agora=1000)


def test_vencido_ou_lixo_nao_confere():
    codigo = c.gerar("p1", "rejeitar_task", ARGS, agora=1000)
    assert not c.conferir("p1", "rejeitar_task", ARGS, codigo, agora=1000 + 601)
    assert not c.conferir("p1", "rejeitar_task", ARGS, "abc", agora=1000)
    assert not c.conferir("p1", "rejeitar_task", ARGS, "9999999999.000", agora=1000)
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `cd docudata-backend && .venv/bin/python -m pytest tests/test_mcp_confirmacao.py -v`
Expected: FAIL com `ImportError`

- [ ] **Step 3: Implementar**

```python
"""Confirmação das ações que mexem em nota ou apagam algo. O código é assinado
(HMAC com JWT_SECRET), não fica no banco: carrega a validade e só confere com a
mesma pessoa, a mesma ferramenta e os mesmos argumentos da prévia."""
import hashlib
import hmac
import json
import os
import time

VALIDADE_SEGUNDOS = 600
RECUSA = "A confirmação não bate com o pedido; peça a prévia de novo."


def _assinatura(pessoa_id: str, ferramenta: str, args: dict, expira: int) -> str:
    msg = f"{pessoa_id}|{ferramenta}|{json.dumps(args, sort_keys=True, ensure_ascii=False, default=str)}|{expira}"
    return hmac.new(os.environ["JWT_SECRET"].encode(), msg.encode(), hashlib.sha256).hexdigest()[:24]


def gerar(pessoa_id: str, ferramenta: str, args: dict, agora: float | None = None) -> str:
    expira = int(agora if agora is not None else time.time()) + VALIDADE_SEGUNDOS
    return f"{expira}.{_assinatura(pessoa_id, ferramenta, args, expira)}"


def conferir(pessoa_id: str, ferramenta: str, args: dict, codigo: str, agora: float | None = None) -> bool:
    try:
        expira_txt, assinatura = codigo.split(".", 1)
        expira = int(expira_txt)
    except (AttributeError, ValueError):
        return False
    if (agora if agora is not None else time.time()) > expira:
        return False
    return hmac.compare_digest(assinatura, _assinatura(pessoa_id, ferramenta, args, expira))
```

- [ ] **Step 4: Rodar e ver passar**

Run: `cd docudata-backend && .venv/bin/python -m pytest tests/test_mcp_confirmacao.py -v`
Expected: 3 passed

- [ ] **Step 5: Commit**

```bash
git add docudata-backend/mcp_remoto/confirmacao.py docudata-backend/tests/test_mcp_confirmacao.py
git commit -m "feat(mcp-remoto): código de confirmação assinado para ações sensíveis

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 3: Provedor OAuth (`provedor.py`)

**Files:**
- Create: `docudata-backend/mcp_remoto/provedor.py`
- Test: `docudata-backend/tests/test_mcp_provedor.py`

**Interfaces:**
- Consumes: `tokens.*` (Task 1)
- Produces:
  - `provedor.ESCOPO = "docudata"`
  - `ProvedorDocuData(frontend_url: str, db=get_client)`, que implementa o protocolo `OAuthAuthorizationServerProvider` do SDK
  - `authorize()` devolve `f"{frontend_url}/conectar-claude?pedido={pedido}"`
  - O pedido guarda em `dados` as chaves `redirect_uri`, `redirect_uri_provided_explicitly`, `code_challenge`, `state`, `scopes`, `resource` e `cliente_nome`. A Task 4 lê essas chaves.

- [ ] **Step 1: Teste que falha**

```python
"""Provedor OAuth: registro, pedido → código → tokens, renovação, revogação."""
import asyncio
from urllib.parse import parse_qs, urlparse

from mcp.server.auth.provider import AuthorizationParams
from mcp.shared.auth import OAuthClientInformationFull

from mcp_remoto import tokens
from mcp_remoto.provedor import ProvedorDocuData
from tests.fake_supabase import FakeClient


def _rodar(coro):
    return asyncio.run(coro)


def _setup():
    db = FakeClient({"mcp_clientes": [], "mcp_tokens": []},
                    defaults={"mcp_tokens": {"revogado_em": None, "ultimo_uso_em": None}})
    prov = ProvedorDocuData("https://docudata.test", db=lambda: db)
    cliente = OAuthClientInformationFull(client_id="c1", client_name="Claude",
                                         redirect_uris=["https://claude.ai/api/mcp/auth_callback"])
    _rodar(prov.register_client(cliente))
    return db, prov, cliente


def _pedido_para_codigo(db, prov, cliente):
    params = AuthorizationParams(state="st", scopes=["docudata"], code_challenge="x" * 43,
                                 redirect_uri="https://claude.ai/api/mcp/auth_callback",
                                 redirect_uri_provided_explicitly=True)
    url = _rodar(prov.authorize(cliente, params))
    pedido = parse_qs(urlparse(url).query)["pedido"][0]
    linha = tokens.buscar(db, "pedido", pedido)
    codigo, _ = tokens.emitir(db, "codigo", client_id="c1", pessoa_id="p1", dados=linha["dados"])
    return url, codigo


def test_registro_e_get_client():
    db, prov, cliente = _setup()
    assert _rodar(prov.get_client("c1")).client_name == "Claude"
    assert _rodar(prov.get_client("nao-existe")) is None


def test_authorize_manda_para_tela_de_consentimento():
    db, prov, cliente = _setup()
    url, _ = _pedido_para_codigo(db, prov, cliente)
    assert url.startswith("https://docudata.test/conectar-claude?pedido=")


def test_codigo_vira_tokens_e_so_vale_uma_vez():
    db, prov, cliente = _setup()
    _, codigo = _pedido_para_codigo(db, prov, cliente)
    ac = _rodar(prov.load_authorization_code(cliente, codigo))
    assert ac.subject == "p1"
    par = _rodar(prov.exchange_authorization_code(cliente, ac))
    assert par.expires_in == 3600
    assert _rodar(prov.load_authorization_code(cliente, codigo)) is None
    acesso = _rodar(prov.load_access_token(par.access_token))
    assert acesso.subject == "p1" and acesso.client_id == "c1"


def test_renovacao_troca_o_par_e_invalida_o_refresh_antigo():
    db, prov, cliente = _setup()
    _, codigo = _pedido_para_codigo(db, prov, cliente)
    par = _rodar(prov.exchange_authorization_code(cliente, _rodar(prov.load_authorization_code(cliente, codigo))))
    rt = _rodar(prov.load_refresh_token(cliente, par.refresh_token))
    novo = _rodar(prov.exchange_refresh_token(cliente, rt, []))
    assert novo.access_token != par.access_token
    assert _rodar(prov.load_refresh_token(cliente, par.refresh_token)) is None


def test_revogar_derruba_a_conexao():
    db, prov, cliente = _setup()
    _, codigo = _pedido_para_codigo(db, prov, cliente)
    par = _rodar(prov.exchange_authorization_code(cliente, _rodar(prov.load_authorization_code(cliente, codigo))))
    acesso = _rodar(prov.load_access_token(par.access_token))
    _rodar(prov.revoke_token(acesso))
    assert _rodar(prov.load_access_token(par.access_token)) is None
    assert _rodar(prov.load_refresh_token(cliente, par.refresh_token)) is None


def test_codigo_de_outro_cliente_nao_vale():
    db, prov, cliente = _setup()
    _, codigo = _pedido_para_codigo(db, prov, cliente)
    outro = OAuthClientInformationFull(client_id="c2", redirect_uris=["https://claude.ai/api/mcp/auth_callback"])
    assert _rodar(prov.load_authorization_code(outro, codigo)) is None
```

Se o FakeClient não tiver `upsert(..., on_conflict=...)` com essa assinatura (veja a linha 140 de `tests/fake_supabase.py`), use `insert` em `register_client`, que é suficiente para registro dinâmico.

- [ ] **Step 2: Rodar e ver falhar**

Run: `cd docudata-backend && .venv/bin/python -m pytest tests/test_mcp_provedor.py -v`
Expected: FAIL com `ImportError`

- [ ] **Step 3: Implementar**

```python
"""Provedor OAuth do conector do Claude. O login em si acontece no site
(/conectar-claude): aqui só nascem e morrem pedidos, códigos e tokens."""
from datetime import datetime

from mcp.server.auth.provider import AccessToken, AuthorizationCode, AuthorizationParams, RefreshToken
from mcp.shared.auth import OAuthClientInformationFull, OAuthToken

from mcp_remoto import tokens
from services.supabase_client import get_client

ESCOPO = "docudata"


def _ts(linha: dict) -> int:
    return int(datetime.fromisoformat(linha["expira_em"]).timestamp())


class ProvedorDocuData:
    def __init__(self, frontend_url: str, db=get_client):
        self._frontend = frontend_url.rstrip("/")
        self._db = db

    async def get_client(self, client_id: str) -> OAuthClientInformationFull | None:
        linhas = self._db().table("mcp_clientes").select("*").eq("client_id", client_id).execute().data
        return OAuthClientInformationFull.model_validate(linhas[0]["dados"]) if linhas else None

    async def register_client(self, client_info: OAuthClientInformationFull) -> None:
        self._db().table("mcp_clientes").upsert(
            {"client_id": client_info.client_id, "dados": client_info.model_dump(mode="json")}, on_conflict="client_id",
        ).execute()

    async def authorize(self, client: OAuthClientInformationFull, params: AuthorizationParams) -> str:
        dados = {
            "redirect_uri": str(params.redirect_uri),
            "redirect_uri_provided_explicitly": params.redirect_uri_provided_explicitly,
            "code_challenge": params.code_challenge,
            "state": params.state,
            "scopes": params.scopes or [ESCOPO],
            "resource": params.resource,
            "cliente_nome": client.client_name or "Claude",
        }
        pedido, _ = tokens.emitir(self._db(), "pedido", client_id=client.client_id, dados=dados)
        return f"{self._frontend}/conectar-claude?pedido={pedido}"

    async def load_authorization_code(self, client: OAuthClientInformationFull, authorization_code: str) -> AuthorizationCode | None:
        linha = tokens.buscar(self._db(), "codigo", authorization_code)
        if not linha or linha["client_id"] != client.client_id:
            return None
        d = linha["dados"]
        return AuthorizationCode(
            code=authorization_code, scopes=d["scopes"], expires_at=_ts(linha), client_id=linha["client_id"],
            code_challenge=d["code_challenge"], redirect_uri=d["redirect_uri"],
            redirect_uri_provided_explicitly=d["redirect_uri_provided_explicitly"],
            resource=d.get("resource"), subject=linha["pessoa_id"],
        )

    def _emitir_par(self, db, client_id: str, pessoa_id: str, scopes: list[str], resource: str | None, nome: str) -> OAuthToken:
        dados = {"scopes": scopes, "resource": resource, "cliente_nome": nome}
        access, _ = tokens.emitir(db, "access", client_id=client_id, pessoa_id=pessoa_id, dados=dados)
        refresh, _ = tokens.emitir(db, "refresh", client_id=client_id, pessoa_id=pessoa_id, dados=dados)
        return OAuthToken(access_token=access, token_type="Bearer", expires_in=int(tokens.VALIDADE["access"].total_seconds()),
                          refresh_token=refresh, scope=" ".join(scopes))

    async def exchange_authorization_code(self, client: OAuthClientInformationFull, authorization_code: AuthorizationCode) -> OAuthToken:
        db = self._db()
        tokens.revogar(db, authorization_code.code)
        return self._emitir_par(db, client.client_id, authorization_code.subject, authorization_code.scopes,
                                authorization_code.resource, client.client_name or "Claude")

    async def load_refresh_token(self, client: OAuthClientInformationFull, refresh_token: str) -> RefreshToken | None:
        linha = tokens.buscar(self._db(), "refresh", refresh_token)
        if not linha or linha["client_id"] != client.client_id:
            return None
        d = linha.get("dados") or {}
        return RefreshToken(token=refresh_token, client_id=linha["client_id"], scopes=d.get("scopes", [ESCOPO]),
                            expires_at=_ts(linha), resource=d.get("resource"), subject=linha["pessoa_id"])

    async def exchange_refresh_token(self, client: OAuthClientInformationFull, refresh_token: RefreshToken, scopes: list[str]) -> OAuthToken:
        db = self._db()
        tokens.revogar(db, refresh_token.token)
        return self._emitir_par(db, client.client_id, refresh_token.subject, scopes or refresh_token.scopes,
                                refresh_token.resource, client.client_name or "Claude")

    async def load_access_token(self, token: str) -> AccessToken | None:
        db = self._db()
        linha = tokens.buscar(db, "access", token)
        if not linha:
            return None
        tokens.marcar_uso(db, linha["id"])
        d = linha.get("dados") or {}
        return AccessToken(token=token, client_id=linha["client_id"], scopes=d.get("scopes", [ESCOPO]),
                           expires_at=_ts(linha), resource=d.get("resource"), subject=linha["pessoa_id"])

    async def revoke_token(self, token: AccessToken | RefreshToken) -> None:
        tokens.revogar_conexao(self._db(), token.subject, token.client_id)
```

- [ ] **Step 4: Rodar e ver passar**

Run: `cd docudata-backend && .venv/bin/python -m pytest tests/test_mcp_provedor.py -v`
Expected: 6 passed

- [ ] **Step 5: Commit**

```bash
git add docudata-backend/mcp_remoto/provedor.py docudata-backend/tests/test_mcp_provedor.py
git commit -m "feat(mcp-remoto): provedor OAuth (pedido, código, tokens, renovação, revogação)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 4: Router de consentimento e conexões (`consentimento.py`)

**Files:**
- Create: `docudata-backend/mcp_remoto/consentimento.py`
- Test: `docudata-backend/tests/test_mcp_consentimento.py`

**Interfaces:**
- Consumes: `tokens.*`; `services.auth.get_current_pessoa`
- Produces o `router` com prefixo `/mcp-oauth` (a Task 6 inclui no app; o frontend da Onda 2 consome):
  - `GET /mcp-oauth/pedido/{pedido}` → `{"cliente": str}`, ou 404 com `PEDIDO_EXPIRADO`
  - `POST /mcp-oauth/consentir`, body `{"pedido": str}` → `{"redirect": str}`
  - `POST /mcp-oauth/recusar`, body `{"pedido": str}` → `{"redirect": str}`
  - `GET /mcp-oauth/conexoes` → `list[{client_id, nome, criado_em, ultimo_uso_em}]`
  - `DELETE /mcp-oauth/conexoes/{client_id}` → 204

- [ ] **Step 1: Teste que falha**

```python
"""Tela de consentimento e página de conexões: tudo com a sessão do site."""
from urllib.parse import parse_qs, urlparse

from fastapi import FastAPI
from fastapi.testclient import TestClient

from mcp_remoto import consentimento, tokens
from tests.fake_supabase import FakeClient


def _api(monkeypatch, autenticar):
    db = FakeClient({"mcp_tokens": []}, defaults={"mcp_tokens": {"revogado_em": None, "ultimo_uso_em": None}})
    monkeypatch.setattr(consentimento, "get_client", lambda: db)
    app = FastAPI()
    app.include_router(consentimento.router)
    return db, autenticar(TestClient(app), cargo="gerente")


def _pedido(db):
    pedido, _ = tokens.emitir(db, "pedido", client_id="c1", dados={
        "redirect_uri": "https://claude.ai/api/mcp/auth_callback", "state": "st", "scopes": ["docudata"],
        "code_challenge": "x" * 43, "redirect_uri_provided_explicitly": True, "cliente_nome": "Claude"})
    return pedido


def test_consentir_gera_codigo_da_pessoa_e_volta_para_o_claude(monkeypatch, autenticar):
    db, api = _api(monkeypatch, autenticar)
    pedido = _pedido(db)
    assert api.get(f"/mcp-oauth/pedido/{pedido}").json() == {"cliente": "Claude"}
    resp = api.post("/mcp-oauth/consentir", json={"pedido": pedido})
    assert resp.status_code == 200
    url = urlparse(resp.json()["redirect"])
    q = parse_qs(url.query)
    assert url.netloc == "claude.ai" and q["state"] == ["st"]
    assert tokens.buscar(db, "codigo", q["code"][0])["pessoa_id"] == "pessoa-teste"
    assert api.post("/mcp-oauth/consentir", json={"pedido": pedido}).status_code == 404  # uso único


def test_recusar_volta_com_access_denied(monkeypatch, autenticar):
    db, api = _api(monkeypatch, autenticar)
    resp = api.post("/mcp-oauth/recusar", json={"pedido": _pedido(db)})
    assert parse_qs(urlparse(resp.json()["redirect"]).query)["error"] == ["access_denied"]


def test_pedido_vencido_ou_inexistente_da_404(monkeypatch, autenticar):
    _, api = _api(monkeypatch, autenticar)
    resp = api.get("/mcp-oauth/pedido/nao-existe")
    assert resp.status_code == 404
    assert resp.json()["detail"] == consentimento.PEDIDO_EXPIRADO


def test_sem_sessao_da_401(monkeypatch, autenticar):
    db, _ = _api(monkeypatch, autenticar)
    app = FastAPI()
    app.include_router(consentimento.router)
    assert TestClient(app).post("/mcp-oauth/consentir", json={"pedido": _pedido(db)}).status_code == 401


def test_listar_e_desconectar(monkeypatch, autenticar):
    db, api = _api(monkeypatch, autenticar)
    tokens.emitir(db, "refresh", client_id="c1", pessoa_id="pessoa-teste", dados={"cliente_nome": "Claude"})
    tokens.emitir(db, "refresh", client_id="c9", pessoa_id="outra-pessoa", dados={"cliente_nome": "Claude"})
    assert [c["client_id"] for c in api.get("/mcp-oauth/conexoes").json()] == ["c1"]
    assert api.delete("/mcp-oauth/conexoes/c1").status_code == 204
    assert api.get("/mcp-oauth/conexoes").json() == []
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `cd docudata-backend && .venv/bin/python -m pytest tests/test_mcp_consentimento.py -v`
Expected: FAIL com `ImportError`

- [ ] **Step 3: Implementar**

```python
"""Rotas que a tela "Conectar o Claude" e a página "Conexões com o Claude" usam.
Todas exigem a sessão normal do site: é aqui que o pedido do Claude ganha dono."""
from fastapi import APIRouter, Depends, HTTPException
from mcp.server.auth.provider import construct_redirect_uri
from pydantic import BaseModel

from mcp_remoto import tokens
from services.auth import get_current_pessoa
from services.supabase_client import get_client

router = APIRouter(prefix="/mcp-oauth", tags=["mcp-oauth"])
PEDIDO_EXPIRADO = "Esse pedido de conexão expirou. Volte ao Claude e conecte de novo."


class PedidoRequest(BaseModel):
    pedido: str


def _pedido_valido(db, pedido: str) -> dict:
    linha = tokens.buscar(db, "pedido", pedido)
    if not linha:
        raise HTTPException(status_code=404, detail=PEDIDO_EXPIRADO)
    return linha


@router.get("/pedido/{pedido}")
def ver_pedido(pedido: str, pessoa: dict = Depends(get_current_pessoa)):
    return {"cliente": _pedido_valido(get_client(), pedido)["dados"].get("cliente_nome", "Claude")}


@router.post("/consentir")
def consentir(body: PedidoRequest, pessoa: dict = Depends(get_current_pessoa)):
    db = get_client()
    linha = _pedido_valido(db, body.pedido)
    tokens.revogar(db, body.pedido)
    d = linha["dados"]
    codigo, _ = tokens.emitir(db, "codigo", client_id=linha["client_id"], pessoa_id=pessoa["id"], dados=d)
    return {"redirect": construct_redirect_uri(d["redirect_uri"], code=codigo, state=d.get("state"))}


@router.post("/recusar")
def recusar(body: PedidoRequest, pessoa: dict = Depends(get_current_pessoa)):
    db = get_client()
    d = _pedido_valido(db, body.pedido)["dados"]
    tokens.revogar(db, body.pedido)
    return {"redirect": construct_redirect_uri(d["redirect_uri"], error="access_denied", state=d.get("state"))}


@router.get("/conexoes")
def listar_conexoes(pessoa: dict = Depends(get_current_pessoa)):
    return tokens.conexoes(get_client(), pessoa["id"])


@router.delete("/conexoes/{client_id}", status_code=204)
def desconectar(client_id: str, pessoa: dict = Depends(get_current_pessoa)):
    tokens.revogar_conexao(get_client(), pessoa["id"], client_id)
```

- [ ] **Step 4: Rodar e ver passar**

Run: `cd docudata-backend && .venv/bin/python -m pytest tests/test_mcp_consentimento.py -v`
Expected: 5 passed

- [ ] **Step 5: Commit**

```bash
git add docudata-backend/mcp_remoto/consentimento.py docudata-backend/tests/test_mcp_consentimento.py
git commit -m "feat(mcp-remoto): rotas de consentimento e de conexões com o Claude

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 5: Chamada em processo como a pessoa (`chamada.py`)

**Files:**
- Create: `docudata-backend/mcp_remoto/chamada.py`
- Test: `docudata-backend/tests/test_mcp_chamada.py`

**Interfaces:**
- Produces:
  - `chamada.configurar(app) -> None`
  - `chamada.pessoa_atual() -> dict`, com as chaves `id`, `email`, `nome`, `cargo` (lidas do banco a cada chamada)
  - `chamada.autor(pessoa) -> str`, que devolve `"<nome> (via Claude)"`
  - `async chamada.chamar(metodo, caminho, *, pessoa, params=None, json=None, data=None, files=None) -> Any`, que levanta `ToolError` com a mensagem certa
  - `async chamada.projeto(pessoa, nome_ou_id) -> dict`, que devolve a linha do projeto (`id`, `name`, `subarea`…)
  - `async chamada.sprint(pessoa, project_id, numero_ou_id) -> dict`, que devolve a linha da sprint (`id`, `numero`…)
  - `async chamada.meu_operacional_id(pessoa, project_id) -> str | None`
  - `chamada.SUBAREAS = ("dados", "dev", "pta")`
  - `chamada.MSG_401`, `chamada.MSG_500`

- [ ] **Step 1: Teste que falha**

```python
"""Chamada em processo: as regras de acesso do site valem sem serem reescritas."""
import asyncio

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from mcp_remoto import chamada
from services.acesso import SEM_GESTAO
from tests.fake_supabase import FakeClient

GERENTE = {"id": "pg", "email": "g@citi.org.br", "nome": "Gabi", "cargo": "gerente"}


def _fake():
    return FakeClient({
        "projects": [{"id": "pA", "name": "Alfa", "client": "X", "subarea": "dados"},
                     {"id": "pB", "name": "Beta", "client": "Y", "subarea": "pta"}],
        "projeto_gerentes": [{"project_id": "pA", "pessoa_id": "pg"}],
        "operacionais": [{"id": "op-g", "project_id": "pB", "email": "g@citi.org.br", "nome": "Gabi", "ativo": True}],
        "sprints": [], "tasks": [], "task_transicoes": [], "funcionalidades": [],
    })


@pytest.fixture
def app_real(monkeypatch, acesso_original):
    import routers.metricas as metricas
    import routers.projects as projects
    import services.auth as auth
    from main import app
    db = _fake()
    for mod in (metricas, projects, auth):
        monkeypatch.setattr(mod, "get_client", lambda: db)
    monkeypatch.setattr("services.acesso._ids_vinculados_gerente", acesso_original)
    chamada.configurar(app)
    return db


def test_gerente_num_projeto_e_operacional_no_outro(app_real):
    spi = asyncio.run(chamada.chamar("GET", "/metricas/pA/spi", pessoa=GERENTE))
    assert isinstance(spi, list)
    with pytest.raises(ToolError, match=SEM_GESTAO):
        asyncio.run(chamada.chamar("GET", "/metricas/pB/spi", pessoa=GERENTE))


def test_resolve_projeto_por_nome_e_avisa_ambiguidade(app_real):
    assert asyncio.run(chamada.projeto(GERENTE, "alfa"))["id"] == "pA"
    app_real.tables["projects"].append({"id": "pC", "name": "Alfa 2", "client": "Z", "subarea": "dados"})
    app_real.tables["projeto_gerentes"].append({"project_id": "pC", "pessoa_id": "pg"})
    with pytest.raises(ToolError, match="Mais de um projeto"):
        asyncio.run(chamada.projeto(GERENTE, "alf"))
    with pytest.raises(ToolError, match="Não encontrei projeto"):
        asyncio.run(chamada.projeto(GERENTE, "gama"))


def test_mensagens_de_erro():
    class R:
        def __init__(self, status, corpo):
            self.status_code, self._c = status, corpo
        def json(self):
            return self._c
    assert chamada._mensagem(R(401, {})) == chamada.MSG_401
    assert chamada._mensagem(R(500, {})) == chamada.MSG_500
    assert chamada._mensagem(R(403, {"detail": "Você não tem acesso a este projeto"})) == "Você não tem acesso a este projeto"
    assert chamada._mensagem(R(422, {"detail": [{"loc": ["body", "titulo"], "msg": "Field required"}]})) == "titulo: Field required"


def test_autor_marca_via_claude():
    assert chamada.autor(GERENTE) == "Gabi (via Claude)"
```

O nome do atributo de tabelas do FakeClient (`.tables`) é o mesmo confirmado na Task 1. Se `/metricas/pA/spi` falhar por falta de tabela no fake, acrescente a tabela vazia ao dict de `_fake()`. Não mude a asserção.

- [ ] **Step 2: Rodar e ver falhar**

Run: `cd docudata-backend && .venv/bin/python -m pytest tests/test_mcp_chamada.py -v`
Expected: FAIL com `ImportError`

- [ ] **Step 3: Implementar**

```python
"""As ferramentas do MCP remoto chamam as rotas do próprio backend, em processo,
com a sessão da pessoa: o que o site recusa, o Claude também não consegue."""
from typing import Any

import httpx
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.mcpserver.exceptions import ToolError

from services.auth import COOKIE_NAME, criar_jwt
from services.supabase_client import get_client

SUBAREAS = ("dados", "dev", "pta")
MSG_401 = "Sua conexão expirou; reconecte o DocuData no Claude."
MSG_500 = "Deu erro no DocuData; confira no site antes de tentar de novo."

_app = None


def configurar(app) -> None:
    global _app
    _app = app


def pessoa_atual() -> dict:
    """O cargo vem sempre do banco: mudou de cargo ou saiu, a próxima chamada já reflete."""
    token = get_access_token()
    if token is None or not token.subject:
        raise ToolError(MSG_401)
    linhas = get_client().table("pessoa").select("id, email, nome, cargo").eq("id", token.subject).execute().data
    if not linhas:
        raise ToolError(MSG_401)
    return linhas[0]


def autor(pessoa: dict) -> str:
    return f"{pessoa['nome']} (via Claude)"


def _mensagem(resp) -> str:
    if resp.status_code == 401:
        return MSG_401
    if resp.status_code >= 500:
        return MSG_500
    try:
        detalhe = resp.json().get("detail")
    except (ValueError, AttributeError):
        detalhe = None
    if isinstance(detalhe, list):
        detalhe = "; ".join(f"{'.'.join(str(p) for p in d.get('loc', [])[1:])}: {d.get('msg')}" for d in detalhe)
    if resp.status_code == 404 and (not detalhe or detalhe == "Not Found"):
        return "Não encontrei isso no DocuData."
    return detalhe or f"O DocuData recusou o pedido ({resp.status_code})."


async def chamar(metodo: str, caminho: str, *, pessoa: dict, params: dict | None = None,
                 json: Any = None, data: dict | None = None, files: dict | None = None) -> Any:
    sessao = criar_jwt(pessoa["id"], pessoa["email"], pessoa["cargo"])
    # client = pessoa: o rate limit das rotas que chamam o Gemini conta por pessoa, não um balde só para o MCP.
    transporte = httpx.ASGITransport(app=_app, client=(f"mcp:{pessoa['id']}", 0))
    async with httpx.AsyncClient(transport=transporte, base_url="http://docudata.interno",
                                 cookies={COOKIE_NAME: sessao}, timeout=180) as c:
        resp = await c.request(metodo, caminho, json=json, data=data, files=files,
                               params={k: v for k, v in (params or {}).items() if v is not None})
    if resp.status_code >= 400:
        raise ToolError(_mensagem(resp))
    if resp.status_code == 204 or not resp.content:
        return None
    return resp.json()


async def projeto(pessoa: dict, nome_ou_id: str) -> dict:
    todos: list[dict] = []
    for subarea in SUBAREAS:
        todos += await chamar("GET", "/projects", pessoa=pessoa, params={"subarea": subarea})
    alvo = nome_ou_id.strip().casefold()
    achados = [p for p in todos if p["id"] == nome_ou_id or p["name"].casefold() == alvo] \
        or [p for p in todos if alvo in p["name"].casefold()]
    if len(achados) == 1:
        return achados[0]
    if not achados:
        raise ToolError(f"Não encontrei projeto com o nome ou id '{nome_ou_id}'. Use meus_projetos para ver a lista.")
    opcoes = "; ".join(f"{p['name']} (id {p['id']})" for p in achados)
    raise ToolError(f"Mais de um projeto bate com '{nome_ou_id}': {opcoes}. Diga qual.")


async def sprint(pessoa: dict, project_id: str, numero_ou_id: int | str) -> dict:
    for s in await chamar("GET", f"/projects/{project_id}/sprints", pessoa=pessoa):
        if s["id"] == str(numero_ou_id) or str(s.get("numero")) == str(numero_ou_id):
            return s
    raise ToolError(f"Não encontrei a sprint {numero_ou_id} nesse projeto.")


async def meu_operacional_id(pessoa: dict, project_id: str) -> str | None:
    for op in await chamar("GET", f"/operacionais/projects/{project_id}", pessoa=pessoa):
        if (op.get("email") or "").casefold() == pessoa["email"].casefold():
            return op["id"]
    return None
```

- [ ] **Step 4: Rodar e ver passar**

Run: `cd docudata-backend && .venv/bin/python -m pytest tests/test_mcp_chamada.py -v`
Expected: 4 passed

- [ ] **Step 5: Commit**

```bash
git add docudata-backend/mcp_remoto/chamada.py docudata-backend/tests/test_mcp_chamada.py
git commit -m "feat(mcp-remoto): chamada em processo às rotas com a sessão da pessoa

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 6: Servidor MCP e montagem no backend (`servidor.py`, `main.py`)

**Files:**
- Create: `docudata-backend/mcp_remoto/servidor.py`
- Create (stubs que as Tasks 7–9 preenchem): `docudata-backend/mcp_remoto/ferramentas_leitura.py`, `docudata-backend/mcp_remoto/ferramentas_acoes.py`, cada um com `def registrar(servidor) -> None: pass`
- Modify: `docudata-backend/main.py`
- Test: `docudata-backend/tests/test_mcp_servidor.py`

**Interfaces:**
- Consumes: `ProvedorDocuData`, `ESCOPO` (Task 3); `consentimento.router` (Task 4); `chamada.configurar`, `chamada.pessoa_atual` (Task 5)
- Produces:
  - `servidor.SO_LIDERANCA: set[str]`
  - `servidor.habilitado() -> bool`
  - `servidor.criar_servidor() -> ServidorDocuData`
  - `servidor.montar(app) -> ServidorDocuData | None`
  - Variáveis de ambiente: `MCP_HABILITADO` (padrão `false`) e `MCP_URL_PUBLICA` (ex.: `https://docudata-backend.up.railway.app`)

- [ ] **Step 1: Teste que falha**

```python
"""Montagem do MCP no backend: desligado não existe; ligado expõe OAuth e /mcp."""
import asyncio

from fastapi import FastAPI
from fastapi.testclient import TestClient

from mcp_remoto import chamada, servidor


def _ligar(monkeypatch):
    monkeypatch.setenv("MCP_HABILITADO", "true")
    monkeypatch.setenv("MCP_URL_PUBLICA", "https://backend.test")
    monkeypatch.setenv("FRONTEND_URL", "https://front.test")


def test_desligado_nao_monta_nada(monkeypatch):
    monkeypatch.delenv("MCP_HABILITADO", raising=False)
    app = FastAPI()
    assert servidor.montar(app) is None
    cli = TestClient(app)
    assert cli.post("/mcp").status_code == 404
    assert cli.get("/.well-known/oauth-authorization-server").status_code == 404
    assert cli.get("/mcp-oauth/conexoes").status_code == 404


def test_ligado_expoe_metadados_oauth_e_exige_token(monkeypatch):
    _ligar(monkeypatch)
    app = FastAPI()
    servidor.montar(app)
    with TestClient(app) as cli:
        meta = cli.get("/.well-known/oauth-authorization-server").json()
        assert meta["issuer"].rstrip("/") == "https://backend.test"
        assert meta["registration_endpoint"].endswith("/register")
        assert cli.post("/mcp", json={}).status_code == 401


def test_ferramentas_de_lider_somem_para_quem_nao_e_lider(monkeypatch):
    _ligar(monkeypatch)
    monkeypatch.setattr(servidor, "SO_LIDERANCA", {"so_lider_teste"})
    srv = servidor.criar_servidor()

    @srv.tool()
    def so_lider_teste() -> str:
        return "x"

    @srv.tool()
    def comum_teste() -> str:
        return "y"

    for cargo in ("gerente", "operacional", "lider", "owner"):
        monkeypatch.setattr(chamada, "pessoa_atual", lambda c=cargo: {"id": "p", "email": "e", "nome": "n", "cargo": c})
        nomes = {t.name for t in asyncio.run(srv.list_tools())}
        assert "comum_teste" in nomes
        assert ("so_lider_teste" in nomes) == (cargo in ("lider", "owner"))
```

O 401 sem token sai do middleware de bearer do SDK antes de chegar ao `session_manager`, por isso o teste não precisa abrir o manager. Se der `RuntimeError: Task group is not initialized` em vez de 401, use um app de teste com lifespan, assim:

```python
from contextlib import asynccontextmanager

@asynccontextmanager
async def _lifespan(app):
    async with srv.session_manager.run():
        yield

app = FastAPI(lifespan=_lifespan)
```

Nesse caso, crie `srv = servidor.montar(app)` antes do `with TestClient(app)`. O `_lifespan` usa `srv` em tempo de execução, então tudo bem defini-lo antes.

- [ ] **Step 2: Rodar e ver falhar**

Run: `cd docudata-backend && .venv/bin/python -m pytest tests/test_mcp_servidor.py -v`
Expected: FAIL com `ImportError`

- [ ] **Step 3: Implementar `servidor.py` e os dois stubs**

`ferramentas_leitura.py` e `ferramentas_acoes.py` (stubs por ora):

```python
def registrar(servidor) -> None:
    pass
```

`servidor.py`:

```python
"""MCP do DocuData por pessoa: conector do Claude montado dentro do backend.
Cada pessoa entra com a própria conta e só vê e faz o que o site deixa."""
import os

from mcp.server.auth.settings import AuthSettings, ClientRegistrationOptions, RevocationOptions
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings

from mcp_remoto import chamada, consentimento, ferramentas_acoes, ferramentas_leitura
from mcp_remoto.provedor import ESCOPO, ProvedorDocuData

SO_LIDERANCA = {"performance", "historico_pessoa", "acompanhamento", "historico_avaliacoes"}

INSTRUCOES = (
    "DocuData do CITi, com a conta de quem conectou: você vê e faz só o que essa pessoa faz no site. "
    "Comece por `meus_projetos`, que mostra o papel da pessoa em cada projeto (gerente ou operacional). "
    "Projetos aceitam nome ou id; sprints aceitam o número. Dailies, planning, review, retro e atas "
    "estão em `documentacao`. Ações marcadas como sensíveis devolvem primeiro uma prévia com um "
    "`codigo_confirmacao`: mostre a prévia à pessoa e só chame de novo com `confirmacao` se ela aceitar."
)


def habilitado() -> bool:
    return os.environ.get("MCP_HABILITADO", "false").strip().lower() in {"1", "true", "yes", "on"}


class ServidorDocuData(MCPServer):
    async def list_tools(self):
        ferramentas = await super().list_tools()
        try:
            cargo = chamada.pessoa_atual()["cargo"]
        except ToolError:
            cargo = None
        if cargo in ("lider", "owner"):
            return ferramentas
        return [f for f in ferramentas if f.name not in SO_LIDERANCA]


def criar_servidor() -> ServidorDocuData:
    url = os.environ["MCP_URL_PUBLICA"].rstrip("/")
    frontend = os.environ.get("FRONTEND_URL", "http://localhost:3000")
    srv = ServidorDocuData(
        name="DocuData",
        instructions=INSTRUCOES,
        auth_server_provider=ProvedorDocuData(frontend),
        auth=AuthSettings(
            issuer_url=url,
            resource_server_url=f"{url}/mcp",
            client_registration_options=ClientRegistrationOptions(enabled=True, valid_scopes=[ESCOPO], default_scopes=[ESCOPO]),
            revocation_options=RevocationOptions(enabled=True),
            required_scopes=[ESCOPO],
        ),
    )
    ferramentas_leitura.registrar(srv)
    ferramentas_acoes.registrar(srv)
    return srv


def montar(app) -> ServidorDocuData | None:
    """Chame depois de todas as rotas: o sub-app vai em "/" e só recebe o que o FastAPI não atendeu."""
    if not habilitado():
        return None
    srv = criar_servidor()
    chamada.configurar(app)
    app.include_router(consentimento.router)
    sub = srv.streamable_http_app(
        streamable_http_path="/mcp",
        stateless_http=True,
        json_response=True,
        # Atrás do proxy do Railway o Host é o domínio público; a proteção contra DNS rebinding é para servidor local.
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )
    app.mount("/", sub)
    return srv
```

- [ ] **Step 4: Ligar no `main.py`**

Perto do topo, depois dos imports:

```python
from mcp_remoto.servidor import montar as montar_mcp

_mcp = None  # preenchido no fim do arquivo, depois de todas as rotas
```

No `lifespan`, troque o `yield` por:

```python
    if _mcp is not None:
        async with _mcp.session_manager.run():
            yield
    else:
        yield
```

Na **última linha** do `main.py`, depois de todo `include_router` e de toda rota `@app.*`:

```python
_mcp = montar_mcp(app)
```

- [ ] **Step 5: Rodar e ver passar**

Run: `cd docudata-backend && .venv/bin/python -m pytest tests/test_mcp_servidor.py -v`
Expected: 3 passed

Run: `cd docudata-backend && .venv/bin/python -m pytest -q`
Expected: a suíte inteira passa (antes eram 1629 testes, mais os novos)

- [ ] **Step 6: Commit**

```bash
git add docudata-backend/mcp_remoto docudata-backend/main.py docudata-backend/tests/test_mcp_servidor.py
git commit -m "feat(mcp-remoto): servidor MCP com OAuth montado no backend, atrás de MCP_HABILITADO

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 7: Ferramentas de leitura

**Files:**
- Modify: `docudata-backend/mcp_remoto/ferramentas_leitura.py`
- Test: `docudata-backend/tests/test_mcp_ferramentas_leitura.py`

**Interfaces:**
- Consumes: `chamada.pessoa_atual`, `chamada.chamar`, `chamada.projeto`, `chamada.sprint`, `chamada.meu_operacional_id`; `services.acesso.papel_no_projeto`
- Produces: `registrar(servidor)`, que registra com `ToolAnnotations(readOnlyHint=True)` as ferramentas:
  - para todos: `meus_projetos`, `resumo_projeto`, `tasks`, `funcionalidades`, `metricas`, `documentacao`, `documento`, `discovery`, `propostas`, `metodologia`
  - de gerente: `extrato_pontos`, `transcricao_reuniao`, `pendencias_avaliacao`
  - só de liderança: `performance`, `historico_pessoa`, `acompanhamento`, `historico_avaliacoes`

**Padrão de teste.** O fake de `chamada.chamar` responde por `(método, caminho)` e grava cada chamada. As ferramentas são funções `async` do módulo e o teste as chama direto.

- [ ] **Step 1: Teste que falha**

```python
"""Ferramentas de leitura: cada uma chama a rota que o site usa."""
import asyncio

import pytest

from mcp_remoto import chamada
from mcp_remoto import ferramentas_leitura as f

PESSOA = {"id": "pg", "email": "g@citi.org.br", "nome": "Gabi", "cargo": "gerente"}


@pytest.fixture
def rotas(monkeypatch):
    respostas = {
        ("GET", "/projects"): lambda params: [{"id": "pA", "name": "Alfa", "client": "X", "subarea": "dados"}] if params["subarea"] == "dados" else [],
        ("GET", "/projects/pA"): lambda params: {"id": "pA", "name": "Alfa"},
        ("GET", "/projects/pA/sprints"): lambda params: [{"id": "s1", "numero": 1}],
        ("GET", "/funcionalidades"): lambda params: [{"id": "f1", "titulo": "Login"}],
        ("GET", "/tasks"): lambda params: [{"id": "t1", "operacional_id": params.get("operacional_id")}],
        ("GET", "/operacionais/projects/pA"): lambda params: [{"id": "op-g", "email": "G@citi.org.br"}],
        ("GET", "/ingestions/pA/1"): lambda params: [
            {"id": "i1", "tipo_documentacao": "daily", "file_name": "daily", "campos_daily": {"feito": "x"}, "created_at": "2026-12-01"},
            {"id": "i2", "tipo_documentacao": "commit", "file_name": "c", "created_at": "2026-12-01"},
            {"id": "i3", "tipo_documentacao": None, "file_name": "task_event:abc", "created_at": "2026-12-01"}],
    }
    chamadas = []

    async def falso(metodo, caminho, *, pessoa, params=None, json=None, data=None, files=None):
        chamadas.append((metodo, caminho, params, json))
        return respostas[(metodo, caminho)](params or {})

    monkeypatch.setattr(chamada, "chamar", falso)
    monkeypatch.setattr(chamada, "pessoa_atual", lambda: PESSOA)
    monkeypatch.setattr(f, "_papel", lambda pessoa, pid: "operacional")
    return chamadas


def test_meus_projetos_traz_papel_por_projeto(rotas):
    assert asyncio.run(f.meus_projetos()) == [{"id": "pA", "nome": "Alfa", "cliente": "X", "subarea": "Tech", "papel": "operacional"}]


def test_tasks_minhas_filtra_pelo_operacional_da_pessoa(rotas):
    asyncio.run(f.tasks("Alfa", sprint=1, minhas=True))
    metodo, caminho, params, _ = rotas[-1]
    assert (metodo, caminho) == ("GET", "/tasks")
    assert params == {"project_id": "pA", "sprint_id": "s1", "coluna": None, "operacional_id": "op-g"}


def test_documentacao_pula_commits_e_eventos_de_task(rotas):
    docs = asyncio.run(f.documentacao("Alfa", sprint=1))
    assert [d["id"] for d in docs] == ["i1"]
    assert docs[0]["conteudo"] == {"feito": "x"}


def test_nenhuma_ferramenta_de_leitura_le_o_banco_direto():
    import inspect
    assert ".table(" not in inspect.getsource(f)
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `cd docudata-backend && .venv/bin/python -m pytest tests/test_mcp_ferramentas_leitura.py -v`
Expected: FAIL com `AttributeError: module ... has no attribute 'meus_projetos'`

- [ ] **Step 3: Implementar**

```python
"""Ferramentas de leitura do MCP por pessoa. Todas passam pelas rotas do site;
quem não pode ver algo no site recebe a mesma recusa aqui."""
from mcp_types import ToolAnnotations

from mcp_remoto import chamada
from services.acesso import papel_no_projeto
from services.supabase_client import get_client

ROTULO_SUBAREA = {"dados": "Tech", "dev": "Produto", "pta": "PTA"}
LEITURA = ToolAnnotations(readOnlyHint=True)


def _papel(pessoa: dict, project_id: str) -> str:
    return papel_no_projeto(get_client(), dict(pessoa), project_id)


async def _ctx(projeto: str):
    pessoa = chamada.pessoa_atual()
    return pessoa, await chamada.projeto(pessoa, projeto)


async def meus_projetos() -> list[dict]:
    """Projetos que você vê no DocuData, com o seu papel em cada um (gerente ou operacional)."""
    pessoa = chamada.pessoa_atual()
    saida = []
    for subarea in chamada.SUBAREAS:
        for p in await chamada.chamar("GET", "/projects", pessoa=pessoa, params={"subarea": subarea}):
            saida.append({"id": p["id"], "nome": p["name"], "cliente": p.get("client"),
                          "subarea": ROTULO_SUBAREA.get(p.get("subarea"), p.get("subarea")),
                          "papel": _papel(pessoa, p["id"])})
    return saida


async def resumo_projeto(projeto: str) -> dict:
    """Dados do projeto, sprints (com planning/review/dailies registradas) e funcionalidades. projeto: nome ou id."""
    pessoa, p = await _ctx(projeto)
    return {
        "projeto": await chamada.chamar("GET", f"/projects/{p['id']}", pessoa=pessoa),
        "sprints": await chamada.chamar("GET", f"/projects/{p['id']}/sprints", pessoa=pessoa),
        "funcionalidades": await chamada.chamar("GET", "/funcionalidades", pessoa=pessoa, params={"project_id": p["id"]}),
    }


async def tasks(projeto: str, sprint: int | None = None, coluna: str | None = None, minhas: bool = False) -> list[dict]:
    """Tasks do projeto. coluna: planejado | em_andamento | pendente_aprovacao | concluida. minhas=true: só as suas."""
    pessoa, p = await _ctx(projeto)
    params = {"project_id": p["id"], "sprint_id": (await chamada.sprint(pessoa, p["id"], sprint))["id"] if sprint is not None else None,
              "coluna": coluna}
    if minhas:
        params["operacional_id"] = await chamada.meu_operacional_id(pessoa, p["id"]) or "nenhum"
    return await chamada.chamar("GET", "/tasks", pessoa=pessoa, params=params)


async def funcionalidades(projeto: str) -> list[dict]:
    """Funcionalidades do escopo e o status de cada uma."""
    pessoa, p = await _ctx(projeto)
    return await chamada.chamar("GET", "/funcionalidades", pessoa=pessoa, params={"project_id": p["id"]})


async def metricas(projeto: str) -> dict:
    """SPI por sprint, throughput e cycle time (só quem vê Métricas no site)."""
    pessoa, p = await _ctx(projeto)
    base = f"/metricas/{p['id']}"
    return {"spi": await chamada.chamar("GET", f"{base}/spi", pessoa=pessoa),
            "throughput": await chamada.chamar("GET", f"{base}/throughput", pessoa=pessoa),
            "cycle_time": await chamada.chamar("GET", f"{base}/cycle-time/stats", pessoa=pessoa)}


async def documentacao(projeto: str, sprint: int | None = None, tipo: str | None = None) -> list[dict]:
    """Registros do projeto: dailies, planning, review, retrospectiva, atas e arquivos enviados.
    tipo filtra por tipo de documentação (ex.: daily, planning, review, retrospectiva, ata)."""
    pessoa, p = await _ctx(projeto)
    caminho = f"/ingestions/{p['id']}" + (f"/{sprint}" if sprint is not None else "")
    saida = []
    for i in await chamada.chamar("GET", caminho, pessoa=pessoa):
        if i.get("tipo_documentacao") == "commit" or (i.get("file_name") or "").startswith("task_event:"):
            continue
        if tipo and i.get("tipo_documentacao") != tipo:
            continue
        saida.append({"id": i["id"], "sprint": i.get("sprint_number"), "tipo": i.get("tipo_documentacao"),
                      "arquivo": i.get("file_name"), "criado_em": i.get("created_at"),
                      "conteudo": i.get("campos_daily") or i.get("extracted_content")})
    # A data digitada na daily às vezes tem o ano errado; a ordem real é a de criação.
    return sorted(saida, key=lambda d: d["criado_em"] or "")


async def documento(projeto: str, doc_id: str | None = None) -> list[dict] | dict:
    """Documentos gerados do projeto (status, retro, decisões, completo). Sem doc_id, lista; com doc_id, traz o texto."""
    pessoa, p = await _ctx(projeto)
    docs = await chamada.chamar("GET", f"/docs/{p['id']}", pessoa=pessoa)
    if doc_id is None:
        return [{"id": d["id"], "tipo": d.get("doc_type"), "sprint": d.get("sprint_number"), "criado_em": d.get("created_at")} for d in docs]
    for d in docs:
        if d["id"] == doc_id:
            return d
    return {"erro": "Não encontrei esse documento no projeto."}


async def discovery(projeto: str) -> dict:
    """Requisitos levantados no discovery e o contexto consolidado do projeto."""
    pessoa, p = await _ctx(projeto)
    base = f"/discovery/projetos/{p['id']}"
    return {"requisitos": await chamada.chamar("GET", f"{base}/requisitos", pessoa=pessoa),
            "contexto": await chamada.chamar("GET", f"{base}/contexto", pessoa=pessoa)}


async def propostas(projeto: str) -> list[dict]:
    """Propostas de melhoria do projeto (PTA) e o status de cada uma."""
    pessoa, p = await _ctx(projeto)
    return await chamada.chamar("GET", f"/projects/{p['id']}/propostas", pessoa=pessoa)


async def metodologia(slug: str | None = None) -> list[dict] | dict:
    """Documentos de metodologia do CITi. Sem slug, lista; com slug, traz o texto."""
    pessoa = chamada.pessoa_atual()
    return await chamada.chamar("GET", f"/metodologia/{slug}" if slug else "/metodologia", pessoa=pessoa)


async def extrato_pontos(projeto: str, sprint: int | None = None) -> list[dict]:
    """(Gerente) SPI e extrato de pontos de cada operacional do projeto."""
    pessoa, p = await _ctx(projeto)
    sprint_id = (await chamada.sprint(pessoa, p["id"], sprint))["id"] if sprint is not None else None
    saida = []
    for op in await chamada.chamar("GET", f"/operacionais/projects/{p['id']}", pessoa=pessoa):
        saida.append({"operacional": op.get("nome"), "id": op["id"],
                      "spi": await chamada.chamar("GET", f"/operacionais/{op['id']}/spi", pessoa=pessoa),
                      "extrato": await chamada.chamar("GET", f"/operacionais/{op['id']}/extrato", pessoa=pessoa,
                                                      params={"sprint_id": sprint_id})})
    return saida


async def transcricao_reuniao(projeto: str, reuniao_id: str | None = None) -> list[dict] | dict:
    """(Gerente) Reuniões do discovery. Sem reuniao_id, lista; com reuniao_id, traz a transcrição."""
    pessoa, p = await _ctx(projeto)
    if reuniao_id is None:
        return await chamada.chamar("GET", f"/discovery/projetos/{p['id']}/reunioes", pessoa=pessoa)
    return await chamada.chamar("GET", f"/discovery/reunioes/{reuniao_id}/transcricao", pessoa=pessoa)


async def pendencias_avaliacao(projeto: str, sprint: int) -> list[dict]:
    """(Gerente) Quem ainda não foi avaliado na sprint."""
    pessoa, p = await _ctx(projeto)
    s = await chamada.sprint(pessoa, p["id"], sprint)
    return await chamada.chamar("GET", f"/avaliacoes/{s['id']}/pendencias", pessoa=pessoa)


async def performance() -> dict:
    """(Liderança) Ranking e notas de performance."""
    return await chamada.chamar("GET", "/performance", pessoa=chamada.pessoa_atual())


async def historico_pessoa(projeto: str) -> list[dict] | dict:
    """(Liderança) Histórico de performance das pessoas de um projeto."""
    pessoa, p = await _ctx(projeto)
    return await chamada.chamar("GET", f"/performance/{p['id']}/historico", pessoa=pessoa)


async def acompanhamento(projeto: str | None = None) -> dict:
    """(Liderança) Acompanhamento de todos os projetos, ou o detalhe de um."""
    pessoa = chamada.pessoa_atual()
    if projeto is None:
        return await chamada.chamar("GET", "/acompanhamento", pessoa=pessoa)
    p = await chamada.projeto(pessoa, projeto)
    return await chamada.chamar("GET", f"/acompanhamento/projetos/{p['id']}", pessoa=pessoa)


async def historico_avaliacoes(projeto: str | None = None, sprint: int | None = None) -> list[dict]:
    """(Liderança) Histórico das avaliações semanais dos gerentes."""
    pessoa = chamada.pessoa_atual()
    params: dict = {}
    if projeto is not None:
        p = await chamada.projeto(pessoa, projeto)
        params["project_id"] = p["id"]
        if sprint is not None:
            params["sprint_id"] = (await chamada.sprint(pessoa, p["id"], sprint))["id"]
    return await chamada.chamar("GET", "/avaliacoes/historico", pessoa=pessoa, params=params)


FERRAMENTAS = [meus_projetos, resumo_projeto, tasks, funcionalidades, metricas, documentacao, documento,
               discovery, propostas, metodologia, extrato_pontos, transcricao_reuniao, pendencias_avaliacao,
               performance, historico_pessoa, acompanhamento, historico_avaliacoes]


def registrar(servidor) -> None:
    for fn in FERRAMENTAS:
        servidor.tool(annotations=LEITURA)(fn)
```

Antes de rodar, confira dois detalhes:
- se `ToolAnnotations` é importável de `mcp_types` (é o módulo que o SDK usa; veja a linha 1365 de `mcp_types/_types.py`);
- se a ingestão grava a data em `created_at`: rode `grep -n "created_at\|criado_em" routers/ingestions.py`. Se a coluna for `criado_em`, troque as três ocorrências em `documentacao` e o campo no teste.

- [ ] **Step 4: Rodar e ver passar**

Run: `cd docudata-backend && .venv/bin/python -m pytest tests/test_mcp_ferramentas_leitura.py -v`
Expected: 4 passed

- [ ] **Step 5: Commit**

```bash
git add docudata-backend/mcp_remoto/ferramentas_leitura.py docudata-backend/tests/test_mcp_ferramentas_leitura.py
git commit -m "feat(mcp-remoto): ferramentas de leitura por papel

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 8: Ações sem confirmação (Kanban, registros, aprovação, propostas)

**Files:**
- Modify: `docudata-backend/mcp_remoto/ferramentas_acoes.py`
- Test: `docudata-backend/tests/test_mcp_ferramentas_acoes.py`

**Interfaces:**
- Consumes: `chamada.*`
- Produces: estas ferramentas, todas com `ToolAnnotations(readOnlyHint=False, destructiveHint=False)`:
  - `criar_task`, `editar_task`, `mover_task`, `puxar_task`, `devolver_task`
  - `registrar_daily`, `registrar_planning`, `registrar_review`, `registrar_retro`, `registrar_ata`, `gerar_documento`
  - `aprovar_task`, `concluir_funcionalidade`
  - `propor_melhoria`, `decidir_proposta`, `pedir_task_extra`, `responder_sugestao`

- [ ] **Step 1: Teste que falha**

```python
"""Ações: mandam o corpo que o site manda e marcam o autor como 'via Claude'."""
import asyncio
import json as _json

import pytest

from mcp_remoto import chamada
from mcp_remoto import ferramentas_acoes as a

PESSOA = {"id": "pg", "email": "g@citi.org.br", "nome": "Gabi", "cargo": "gerente"}


@pytest.fixture
def rotas(monkeypatch):
    chamadas = []

    async def falso(metodo, caminho, *, pessoa, params=None, json=None, data=None, files=None):
        chamadas.append({"metodo": metodo, "caminho": caminho, "params": params, "json": json, "data": data, "files": files})
        if caminho == "/projects":
            return [{"id": "pA", "name": "Alfa", "subarea": "dados"}] if params["subarea"] == "dados" else []
        if caminho == "/projects/pA/sprints":
            return [{"id": "s1", "numero": 2}]
        return {"ok": True}

    monkeypatch.setattr(chamada, "chamar", falso)
    monkeypatch.setattr(chamada, "pessoa_atual", lambda: PESSOA)
    return chamadas


def test_mover_task_manda_autor_via_claude(rotas):
    asyncio.run(a.mover_task("t1", "em_andamento"))
    c = rotas[-1]
    assert (c["metodo"], c["caminho"]) == ("POST", "/tasks/t1/mover")
    assert c["params"] == {"coluna_destino": "em_andamento", "autor": "Gabi (via Claude)", "motivo": None}


def test_criar_task_resolve_projeto_e_sprint(rotas):
    asyncio.run(a.criar_task("Alfa", "Montar ETL", funcionalidade_id="f1", sprint=2))
    c = rotas[-1]
    assert (c["metodo"], c["caminho"]) == ("POST", "/tasks")
    assert c["json"]["project_id"] == "pA" and c["json"]["sprint_id"] == "s1" and c["json"]["titulo"] == "Montar ETL"


def test_registrar_daily_manda_formulario(rotas):
    asyncio.run(a.registrar_daily("Alfa", 2, "2026-12-07", feito="ETL", proximo="testes"))
    c = rotas[-1]
    assert c["caminho"] == "/sprint-docs/daily"
    assert c["data"] == {"projeto_id": "pA", "sprint_numero": "2", "data": "2026-12-07", "feito": "ETL", "proximo": "testes"}


def test_registrar_planning_serializa_listas_e_marca_sem_itens(rotas):
    asyncio.run(a.registrar_planning("Alfa", 2, descricao="d", squad="s", periodo_inicio="2026-12-01",
                                     periodo_fim="2026-12-14", horas_disponiveis=40, horas_estimadas=30,
                                     itens_backlog=[{"item": "ETL"}]))
    d = rotas[-1]["data"]
    assert _json.loads(d["itens_backlog"]) == [{"item": "ETL"}]
    assert d["sem_dependencias"] == "true" and d["sem_riscos"] == "true" and d["sem_carry_over"] == "true"


def test_registrar_ata_vira_anexo_de_texto(rotas):
    asyncio.run(a.registrar_ata("Alfa", 2, "Reunião com o cliente..."))
    nome, conteudo, tipo = rotas[-1]["files"]["anexo"]
    assert nome.endswith(".txt") and conteudo == "Reunião com o cliente...".encode() and tipo == "text/plain"


def test_aprovar_e_concluir_mandam_autor(rotas):
    asyncio.run(a.aprovar_task("t1"))
    assert rotas[-1]["params"] == {"autor": "Gabi (via Claude)"}
    asyncio.run(a.concluir_funcionalidade("f1"))
    assert rotas[-1]["json"] == {"status": "concluida", "autor": "Gabi (via Claude)"}
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `cd docudata-backend && .venv/bin/python -m pytest tests/test_mcp_ferramentas_acoes.py -v`
Expected: FAIL com `AttributeError`

- [ ] **Step 3: Implementar (`ferramentas_acoes.py`, parte sem confirmação)**

```python
"""Ações do MCP por pessoa. Mandam o mesmo corpo que o site manda; onde a rota
aceita `autor`, o histórico mostra "<nome> (via Claude)"."""
import json

from mcp_types import ToolAnnotations

from mcp_remoto import chamada

ACAO = ToolAnnotations(readOnlyHint=False, destructiveHint=False)
SENSIVEL = ToolAnnotations(readOnlyHint=False, destructiveHint=True)


async def _ctx(projeto: str):
    pessoa = chamada.pessoa_atual()
    return pessoa, await chamada.projeto(pessoa, projeto)


def _form(**campos) -> dict:
    """Multipart do FastAPI: tudo vira texto, listas viram JSON, None fica de fora."""
    saida = {}
    for k, v in campos.items():
        if v is None:
            continue
        saida[k] = json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else ("true" if v is True else "false" if v is False else str(v))
    return saida


# ---------- Kanban ----------

async def criar_task(projeto: str, titulo: str, funcionalidade_id: str, descricao: str | None = None,
                     sprint: int | None = None, operacional_id: str | None = None, material_apoio: str | None = None,
                     checklist: list[dict] | None = None, requer_aprovacao: bool = False, nivel_gerente: int | None = None) -> dict:
    """Cria uma task. funcionalidade_id é obrigatório (veja `funcionalidades`). checklist: [{texto, done}]."""
    pessoa, p = await _ctx(projeto)
    corpo = {"project_id": p["id"], "titulo": titulo, "funcionalidade_id": funcionalidade_id, "descricao": descricao,
             "sprint_id": (await chamada.sprint(pessoa, p["id"], sprint))["id"] if sprint is not None else None,
             "operacional_id": operacional_id, "material_apoio": material_apoio, "checklist": checklist,
             "requer_aprovacao": requer_aprovacao, "nivel_gerente": nivel_gerente}
    return await chamada.chamar("POST", "/tasks", pessoa=pessoa, json={k: v for k, v in corpo.items() if v is not None})


async def editar_task(task_id: str, titulo: str | None = None, descricao: str | None = None,
                      material_apoio: str | None = None, checklist: list[dict] | None = None,
                      operacional_id: str | None = None, bloqueado: bool | None = None,
                      motivo_bloqueio: str | None = None) -> dict:
    """Edita campos de uma task. Só manda o que você passar."""
    pessoa = chamada.pessoa_atual()
    corpo = {"titulo": titulo, "descricao": descricao, "material_apoio": material_apoio, "checklist": checklist,
             "operacional_id": operacional_id, "bloqueado": bloqueado, "motivo_bloqueio": motivo_bloqueio}
    corpo = {k: v for k, v in corpo.items() if v is not None}
    corpo["autor"] = chamada.autor(pessoa)
    return await chamada.chamar("PATCH", f"/tasks/{task_id}", pessoa=pessoa, json=corpo)


async def mover_task(task_id: str, coluna: str, motivo: str | None = None) -> dict:
    """Move a task. coluna: planejado | em_andamento | pendente_aprovacao | concluida."""
    pessoa = chamada.pessoa_atual()
    return await chamada.chamar("POST", f"/tasks/{task_id}/mover", pessoa=pessoa,
                                params={"coluna_destino": coluna, "autor": chamada.autor(pessoa), "motivo": motivo})


async def puxar_task(task_id: str) -> dict:
    """Puxa uma task da fila para você (projetos em modo Pull)."""
    return await chamada.chamar("POST", f"/tasks/{task_id}/puxar", pessoa=chamada.pessoa_atual())


async def devolver_task(task_id: str) -> dict:
    """Devolve para a fila uma task que você puxou."""
    return await chamada.chamar("POST", f"/tasks/{task_id}/devolver", pessoa=chamada.pessoa_atual())


# ---------- Registros da sprint ----------

async def registrar_daily(projeto: str, sprint: int, data: str, feito: str, proximo: str, impedimentos: str | None = None) -> dict:
    """Registra uma daily. data: AAAA-MM-DD."""
    pessoa, p = await _ctx(projeto)
    return await chamada.chamar("POST", "/sprint-docs/daily", pessoa=pessoa, data=_form(
        projeto_id=p["id"], sprint_numero=sprint, data=data, feito=feito, proximo=proximo, impedimentos=impedimentos))


async def registrar_planning(projeto: str, sprint: int, descricao: str, squad: str, periodo_inicio: str, periodo_fim: str,
                             horas_disponiveis: int, horas_estimadas: int, itens_backlog: list[dict],
                             dependencias: list[dict] | None = None, riscos: list[dict] | None = None,
                             carry_over: list[dict] | None = None, contexto_livre: str | None = None) -> dict:
    """Registra a planning. itens_backlog: [{item, prazo?, criterio?}] (mínimo 1).
    dependencias: [{item, prazo?, consequencia?, confianca?}]. riscos: [{risco, consequencia?}]. carry_over: [{item, causa_raiz?}]."""
    pessoa, p = await _ctx(projeto)
    return await chamada.chamar("POST", "/sprint-docs/planning", pessoa=pessoa, data=_form(
        projeto_id=p["id"], sprint_numero=sprint, descricao=descricao, squad=squad, periodo_inicio=periodo_inicio,
        periodo_fim=periodo_fim, horas_disponiveis=horas_disponiveis, horas_estimadas=horas_estimadas,
        itens_backlog=itens_backlog, dependencias_items=dependencias or [], riscos_items=riscos or [],
        carry_over_items=carry_over or [], sem_dependencias=not dependencias, sem_riscos=not riscos,
        sem_carry_over=not carry_over, contexto_livre=contexto_livre))


async def registrar_review(projeto: str, sprint: int, observacoes: str, percepcao_cliente: str, sinal_satisfacao: str,
                           squad: str, periodo_inicio: str, periodo_fim: str, subarea: str,
                           itens_planejados_entregues: list[dict], percentual_itens_prontos: str,
                           pedidos_fora_escopo: list[dict] | None = None, itens_proxima_sprint: list[dict] | None = None) -> dict:
    """Registra a review. subarea: desenvolvimento | dados | produto (campo do template).
    itens_planejados_entregues: [{item, entregue, motivo_nao, causa_raiz_num}] (mínimo 1). percentual_itens_prontos: ex. "8 de 10 = 80%".
    pedidos_fora_escopo: [{data, descricao, status}]. itens_proxima_sprint: [{item, causa_raiz_num}]."""
    pessoa, p = await _ctx(projeto)
    return await chamada.chamar("POST", "/sprint-docs/review", pessoa=pessoa, data=_form(
        projeto_id=p["id"], sprint_numero=sprint, observacoes=observacoes, percepcao_cliente=percepcao_cliente,
        sinal_satisfacao=sinal_satisfacao, squad=squad, periodo_inicio=periodo_inicio, periodo_fim=periodo_fim,
        subarea=subarea, itens_planejados_entregues=itens_planejados_entregues,
        percentual_itens_prontos=percentual_itens_prontos, pedidos_fora_escopo_itens=pedidos_fora_escopo or [],
        itens_proxima_sprint=itens_proxima_sprint or [], sem_pedidos_fora_escopo=not pedidos_fora_escopo,
        sem_itens_proxima_sprint=not itens_proxima_sprint))


async def registrar_retro(projeto: str, sprint: int, o_que_funcionou: list[str], o_que_nao_funcionou: list[str],
                          causa_raiz_impacto: list[dict] | None = None, acoes_melhoria: list[dict] | None = None,
                          observacoes: str | None = None, squad: str | None = None, periodo_inicio: str | None = None,
                          periodo_fim: str | None = None, subarea: str | None = None,
                          houve_pedido_fora_escopo: str | None = None, status_pedido_fora_escopo: str | None = None) -> dict:
    """Registra a retrospectiva. o_que_funcionou e o_que_nao_funcionou: mínimo 1 item cada.
    causa_raiz_impacto: [{causa_raiz_num, impacto}]. acoes_melhoria: [{acao, responsavel, prazo}] (máx. 2). houve_pedido_fora_escopo: sim | nao."""
    pessoa, p = await _ctx(projeto)
    return await chamada.chamar("POST", "/sprint-docs/retrospectiva", pessoa=pessoa, data=_form(
        projeto_id=p["id"], sprint_numero=sprint, o_que_funcionou=o_que_funcionou, o_que_nao_funcionou=o_que_nao_funcionou,
        causa_raiz_impacto=causa_raiz_impacto or [], acoes_melhoria=acoes_melhoria or [], observacoes=observacoes,
        squad=squad, periodo_inicio=periodo_inicio, periodo_fim=periodo_fim, subarea=subarea,
        houve_pedido_fora_escopo=houve_pedido_fora_escopo, status_pedido_fora_escopo=status_pedido_fora_escopo))


async def registrar_ata(projeto: str, sprint: int, texto: str, titulo: str = "ata") -> dict:
    """Registra uma ata a partir do texto (vira um anexo .txt, como subir o arquivo no site)."""
    pessoa, p = await _ctx(projeto)
    return await chamada.chamar("POST", "/sprint-docs/ata", pessoa=pessoa,
                                data=_form(projeto_id=p["id"], sprint_numero=sprint),
                                files={"anexo": (f"{titulo}.txt", texto.encode("utf-8"), "text/plain")})


async def gerar_documento(projeto: str, tipo_doc: str, sprint: int | None = None, observacoes: str | None = None) -> dict:
    """Gera um documento. tipo_doc: sprint_status | sprint_retro | decisoes | completo."""
    pessoa, p = await _ctx(projeto)
    corpo = {"projeto_id": p["id"], "tipo_doc": tipo_doc, "sprint_numero": sprint, "observacoes": observacoes}
    return await chamada.chamar("POST", "/generate", pessoa=pessoa, json={k: v for k, v in corpo.items() if v is not None})


# ---------- Aprovação ----------

async def aprovar_task(task_id: str) -> dict:
    """(Gerente) Aprova uma task em Pendente de aprovação."""
    pessoa = chamada.pessoa_atual()
    return await chamada.chamar("POST", f"/tasks/{task_id}/aprovar", pessoa=pessoa, params={"autor": chamada.autor(pessoa)})


async def concluir_funcionalidade(funcionalidade_id: str) -> dict:
    """(Gerente) Leva a funcionalidade para Concluído (e aprova), independente das tasks."""
    pessoa = chamada.pessoa_atual()
    return await chamada.chamar("PATCH", f"/funcionalidades/{funcionalidade_id}", pessoa=pessoa,
                                json={"status": "concluida", "autor": chamada.autor(pessoa)})


# ---------- Propostas e solicitações ----------

async def propor_melhoria(projeto: str, titulo: str, valor_cliente: str, esforco: int) -> dict:
    """Propõe uma melhoria (projetos PTA)."""
    pessoa, p = await _ctx(projeto)
    return await chamada.chamar("POST", f"/projects/{p['id']}/propostas", pessoa=pessoa,
                                json={"titulo": titulo, "valor_cliente": valor_cliente, "esforco": esforco})


async def decidir_proposta(proposta_id: str, acao: str, motivo: str | None = None) -> dict:
    """(Gerente) Decide uma proposta. acao: aprovar | recusar | adiar (recusar exige motivo)."""
    corpo = {"acao": acao, **({"motivo": motivo} if motivo else {})}
    return await chamada.chamar("POST", f"/propostas/{proposta_id}/decisao", pessoa=chamada.pessoa_atual(), json=corpo)


async def pedir_task_extra(operacional_id: str, sugestao: str | None = None) -> dict:
    """Pede ao gerente uma task a mais (solicitação de task)."""
    corpo = {"operacional_id": operacional_id, **({"sugestao": sugestao} if sugestao else {})}
    return await chamada.chamar("POST", "/solicitacoes-task", pessoa=chamada.pessoa_atual(), json=corpo)


async def responder_sugestao(sugestao_id: str, aceita: bool) -> dict:
    """Aceita ou recusa uma sugestão automática de task concluída."""
    return await chamada.chamar("PATCH", f"/tasks/sugestoes/{sugestao_id}", pessoa=chamada.pessoa_atual(), json={"aceita": aceita})


ACOES = [criar_task, editar_task, mover_task, puxar_task, devolver_task, registrar_daily, registrar_planning,
         registrar_review, registrar_retro, registrar_ata, gerar_documento, aprovar_task, concluir_funcionalidade,
         propor_melhoria, decidir_proposta, pedir_task_extra, responder_sugestao]
SENSIVEIS: list = []  # preenchida na Task 9


def registrar(servidor) -> None:
    for fn in ACOES:
        servidor.tool(annotations=ACAO)(fn)
    for fn in SENSIVEIS:
        servidor.tool(annotations=SENSIVEL)(fn)
```

- [ ] **Step 4: Rodar e ver passar**

Run: `cd docudata-backend && .venv/bin/python -m pytest tests/test_mcp_ferramentas_acoes.py -v`
Expected: 6 passed

- [ ] **Step 5: Commit**

```bash
git add docudata-backend/mcp_remoto/ferramentas_acoes.py docudata-backend/tests/test_mcp_ferramentas_acoes.py
git commit -m "feat(mcp-remoto): ações de kanban, registros da sprint, aprovação e propostas

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 9: Ações sensíveis com prévia + confirmação

**Files:**
- Modify: `docudata-backend/mcp_remoto/ferramentas_acoes.py`
- Test: `docudata-backend/tests/test_mcp_confirmacao_acoes.py`

**Interfaces:**
- Consumes: `confirmacao.gerar`, `confirmacao.conferir`, `confirmacao.RECUSA` (Task 2)
- Produces:
  - `apagar_task(task_id, confirmacao=None)`
  - `rejeitar_task(task_id, motivo, confirmacao=None)`
  - `reabrir_funcionalidade(funcionalidade_id, motivo, confirmacao=None)`
  - `avaliar_operacional(projeto, sprint, operacional_id, resposta_1, resposta_2, resposta_3, resposta_4, resposta_5, resposta_7, resposta_6=None, confirmacao=None)`
  - `confirmar_avaliacoes_da_sprint(projeto, sprint, confirmacao=None)`
  - Sem `confirmacao`, cada uma devolve `{"previa": str, "codigo_confirmacao": str, "como_confirmar": str}` e não grava nada.

- [ ] **Step 1: Teste que falha**

```python
"""Ações sensíveis: a prévia não grava nada; só o código certo executa."""
import asyncio

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from mcp_remoto import chamada, confirmacao
from mcp_remoto import ferramentas_acoes as a

PESSOA = {"id": "pg", "email": "g@citi.org.br", "nome": "Gabi", "cargo": "gerente"}


@pytest.fixture
def rotas(monkeypatch):
    chamadas = []

    async def falso(metodo, caminho, *, pessoa, params=None, json=None, data=None, files=None):
        chamadas.append((metodo, caminho, json))
        if caminho == "/tasks/t1":
            return {"id": "t1", "titulo": "Montar ETL", "operacional_id": "op1", "project_id": "pA"}
        return {"ok": True}

    monkeypatch.setattr(chamada, "chamar", falso)
    monkeypatch.setattr(chamada, "pessoa_atual", lambda: PESSOA)
    return chamadas


def _escritas(chamadas):
    return [c for c in chamadas if c[0] != "GET"]


def test_previa_nao_grava_e_explica_o_impacto(rotas):
    previa = asyncio.run(a.rejeitar_task("t1", "faltou teste"))
    assert "Montar ETL" in previa["previa"] and "Qualidade" in previa["previa"]
    assert previa["codigo_confirmacao"]
    assert _escritas(rotas) == []


def test_codigo_certo_executa(rotas):
    codigo = asyncio.run(a.rejeitar_task("t1", "faltou teste"))["codigo_confirmacao"]
    asyncio.run(a.rejeitar_task("t1", "faltou teste", confirmacao=codigo))
    assert _escritas(rotas) == [("POST", "/tasks/t1/rejeitar", {"motivo": "faltou teste", "autor": "Gabi (via Claude)"})]


def test_codigo_de_outro_argumento_e_recusado(rotas):
    codigo = asyncio.run(a.rejeitar_task("t1", "faltou teste"))["codigo_confirmacao"]
    with pytest.raises(ToolError, match="não bate"):
        asyncio.run(a.rejeitar_task("t1", "outro motivo", confirmacao=codigo))
    assert _escritas(rotas) == []


def test_apagar_task_tambem_pede_confirmacao(rotas):
    previa = asyncio.run(a.apagar_task("t1"))
    assert "não dá para desfazer" in previa["previa"]
    asyncio.run(a.apagar_task("t1", confirmacao=previa["codigo_confirmacao"]))
    assert _escritas(rotas) == [("DELETE", "/tasks/t1", None)]


def test_todas_as_sensiveis_registradas_como_destrutivas():
    nomes = {fn.__name__ for fn in a.SENSIVEIS}
    assert nomes == {"apagar_task", "rejeitar_task", "reabrir_funcionalidade", "avaliar_operacional",
                     "confirmar_avaliacoes_da_sprint"}
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `cd docudata-backend && .venv/bin/python -m pytest tests/test_mcp_confirmacao_acoes.py -v`
Expected: FAIL com `AttributeError: ... 'rejeitar_task'`

- [ ] **Step 3: Implementar (acrescentar ao `ferramentas_acoes.py`, antes de `ACOES`)**

Acrescente aos imports:

```python
from mcp.server.mcpserver.exceptions import ToolError

from mcp_remoto import confirmacao as conf
```

Código:

```python
# ---------- Sensíveis: prévia + confirmação ----------

def _previa(pessoa: dict, ferramenta: str, args: dict, texto: str) -> dict:
    return {"previa": texto, "codigo_confirmacao": conf.gerar(pessoa["id"], ferramenta, args),
            "como_confirmar": "Mostre a prévia à pessoa. Se ela aceitar, chame de novo com os mesmos argumentos e confirmacao=<codigo_confirmacao>."}


def _conferir(pessoa: dict, ferramenta: str, args: dict, codigo: str) -> None:
    if not conf.conferir(pessoa["id"], ferramenta, args, codigo):
        raise ToolError(conf.RECUSA)


async def apagar_task(task_id: str, confirmacao: str | None = None) -> dict | None:
    """(Gerente) Apaga uma task. Sensível: primeiro devolve uma prévia e um código de confirmação."""
    pessoa, args = chamada.pessoa_atual(), {"task_id": task_id}
    if confirmacao is None:
        t = await chamada.chamar("GET", f"/tasks/{task_id}", pessoa=pessoa)
        return _previa(pessoa, "apagar_task", args, f"Apaga a task '{t['titulo']}'. Isso não dá para desfazer.")
    _conferir(pessoa, "apagar_task", args, confirmacao)
    return await chamada.chamar("DELETE", f"/tasks/{task_id}", pessoa=pessoa)


async def rejeitar_task(task_id: str, motivo: str, confirmacao: str | None = None) -> dict:
    """(Gerente) Rejeita uma task em Pendente de aprovação. Sensível: prévia + confirmação."""
    pessoa, args = chamada.pessoa_atual(), {"task_id": task_id, "motivo": motivo}
    if confirmacao is None:
        t = await chamada.chamar("GET", f"/tasks/{task_id}", pessoa=pessoa)
        return _previa(pessoa, "rejeitar_task", args,
                       f"Rejeita a task '{t['titulo']}' com o motivo \"{motivo}\". Ela volta para quem fez corrigir "
                       "e a rejeição conta como reabertura na Qualidade dessa pessoa.")
    _conferir(pessoa, "rejeitar_task", args, confirmacao)
    return await chamada.chamar("POST", f"/tasks/{task_id}/rejeitar", pessoa=pessoa,
                                json={"motivo": motivo, "autor": chamada.autor(pessoa)})


async def reabrir_funcionalidade(funcionalidade_id: str, motivo: str, confirmacao: str | None = None) -> dict:
    """(Gerente) Tira a funcionalidade de Concluído. Sensível: prévia + confirmação."""
    pessoa, args = chamada.pessoa_atual(), {"funcionalidade_id": funcionalidade_id, "motivo": motivo}
    if confirmacao is None:
        f = await chamada.chamar("GET", f"/funcionalidades/{funcionalidade_id}", pessoa=pessoa)
        return _previa(pessoa, "reabrir_funcionalidade", args,
                       f"Tira '{f['titulo']}' de Concluído e remove a aprovação. O status volta a seguir as tasks.")
    _conferir(pessoa, "reabrir_funcionalidade", args, confirmacao)
    return await chamada.chamar("PATCH", f"/funcionalidades/{funcionalidade_id}", pessoa=pessoa,
                                json={"status": "em_andamento", "autor": chamada.autor(pessoa), "motivo": motivo})


async def avaliar_operacional(projeto: str, sprint: int, operacional_id: str, resposta_1: int, resposta_2: int,
                              resposta_3: int, resposta_4: int, resposta_5: int, resposta_7: int,
                              resposta_6: int | None = None, confirmacao: str | None = None) -> dict:
    """(Gerente) Avaliação semanal de um operacional (respostas de 0 a 5, como no site). Sensível: prévia + confirmação."""
    pessoa = chamada.pessoa_atual()
    args = {"projeto": projeto, "sprint": sprint, "operacional_id": operacional_id, "r": [resposta_1, resposta_2,
            resposta_3, resposta_4, resposta_5, resposta_6, resposta_7]}
    p = await chamada.projeto(pessoa, projeto)
    s = await chamada.sprint(pessoa, p["id"], sprint)
    if confirmacao is None:
        return _previa(pessoa, "avaliar_operacional", args,
                       f"Registra a avaliação semanal do operacional {operacional_id} na sprint {sprint} de {p['name']} "
                       f"(respostas {args['r']}). A nota entra na pontuação da sprint.")
    _conferir(pessoa, "avaliar_operacional", args, confirmacao)
    corpo = {"operacional_id": operacional_id, "sprint_id": s["id"], "resposta_1": resposta_1, "resposta_2": resposta_2,
             "resposta_3": resposta_3, "resposta_4": resposta_4, "resposta_5": resposta_5, "resposta_7": resposta_7,
             **({"resposta_6": resposta_6} if resposta_6 is not None else {})}
    return await chamada.chamar("POST", "/avaliacoes", pessoa=pessoa, json=corpo)


async def confirmar_avaliacoes_da_sprint(projeto: str, sprint: int, confirmacao: str | None = None) -> dict:
    """(Gerente) Confirma as avaliações da sprint. Sensível: prévia + confirmação."""
    pessoa, args = chamada.pessoa_atual(), {"projeto": projeto, "sprint": sprint}
    p = await chamada.projeto(pessoa, projeto)
    s = await chamada.sprint(pessoa, p["id"], sprint)
    if confirmacao is None:
        return _previa(pessoa, "confirmar_avaliacoes_da_sprint", args,
                       f"Confirma as avaliações da sprint {sprint} de {p['name']}. Depois disso, só um líder consegue desfazer.")
    _conferir(pessoa, "confirmar_avaliacoes_da_sprint", args, confirmacao)
    return await chamada.chamar("POST", f"/avaliacoes/{s['id']}/confirmar", pessoa=pessoa)
```

E troque a linha `SENSIVEIS: list = []  # preenchida na Task 9` por:

```python
SENSIVEIS = [apagar_task, rejeitar_task, reabrir_funcionalidade, avaliar_operacional, confirmar_avaliacoes_da_sprint]
```

- [ ] **Step 4: Rodar e ver passar**

Run: `cd docudata-backend && .venv/bin/python -m pytest tests/test_mcp_confirmacao_acoes.py tests/test_mcp_ferramentas_acoes.py -v`
Expected: 11 passed

- [ ] **Step 5: Commit**

```bash
git add docudata-backend/mcp_remoto/ferramentas_acoes.py docudata-backend/tests/test_mcp_confirmacao_acoes.py
git commit -m "feat(mcp-remoto): prévia + confirmação nas ações que mexem em nota ou apagam

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 10: Fechamento da Onda 1

**Files:**
- Test: `docudata-backend/tests/test_mcp_servidor.py` (acrescentar)

- [ ] **Step 1: Teste: nada vaza e todas as ferramentas estão registradas**

Acrescente ao fim de `tests/test_mcp_servidor.py`:

```python
def test_lista_completa_de_ferramentas_e_nada_de_sql_livre(monkeypatch):
    _ligar(monkeypatch)
    srv = servidor.criar_servidor()
    monkeypatch.setattr(chamada, "pessoa_atual", lambda: {"id": "p", "email": "e", "nome": "n", "cargo": "owner"})
    nomes = {t.name for t in asyncio.run(srv.list_tools())}
    assert {"meus_projetos", "documentacao", "mover_task", "registrar_daily", "rejeitar_task",
            "avaliar_operacional", "performance"} <= nomes
    assert not ({"consultar", "tabelas", "foto"} & nomes)


def test_ferramentas_nao_leem_tabelas_direto_nem_senha():
    import pathlib
    for nome in ("ferramentas_leitura.py", "ferramentas_acoes.py"):
        fonte = (pathlib.Path("mcp_remoto") / nome).read_text(encoding="utf-8")
        assert ".table(" not in fonte and "senha_hash" not in fonte, nome
    assert "senha_hash" not in (pathlib.Path("mcp_remoto") / "chamada.py").read_text(encoding="utf-8")
```

- [ ] **Step 2: Rodar a suíte inteira**

Run: `cd docudata-backend && .venv/bin/python -m pytest -q`
Expected: tudo passa, sem falhas

- [ ] **Step 3: Commit e push**

```bash
git add docudata-backend/tests/test_mcp_servidor.py
git commit -m "test(mcp-remoto): lista completa de ferramentas e nada de SQL livre

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
git push origin main
```

O deploy sobe com `MCP_HABILITADO` ausente, ou seja, desligado. Nada muda em produção até a Task 14.

---

# ONDA 2 — Interface

### Task 11: API do frontend, login com retorno e AuthGuard

**Files:**
- Modify: `docudata-frontend/app/lib/api.ts` (acrescentar no fim)
- Modify: `docudata-frontend/app/login/page.tsx`
- Modify: `docudata-frontend/app/components/AuthGuard.tsx`
- Test: `docudata-frontend/tests/conexoes-claude.test.mjs`

**Interfaces:**
- Produces:
  - `verPedidoClaude(pedido): Promise<{cliente: string}>`
  - `consentirClaude(pedido): Promise<{redirect: string}>`
  - `recusarClaude(pedido): Promise<{redirect: string}>`
  - `listarConexoesClaude(): Promise<ConexaoClaude[]>`
  - `desconectarClaude(clientId): Promise<void>`
  - `interface ConexaoClaude { client_id: string; nome: string; criado_em: string; ultimo_uso_em: string | null }`
  - `export function voltarSeguro(valor: string | null): string` em `app/lib/api.ts`. Aceita só caminho relativo e, para qualquer outra coisa, devolve `"/"`.

- [ ] **Step 1: Teste que falha**

`docudata-frontend/tests/conexoes-claude.test.mjs`:

```js
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const ler = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");

test("api: conexões com o Claude", () => {
  const api = ler("app/lib/api.ts");
  for (const t of ["export interface ConexaoClaude", "export async function verPedidoClaude", "export async function consentirClaude",
    "export async function recusarClaude", "export async function listarConexoesClaude", "export async function desconectarClaude",
    "`${API}/mcp-oauth/pedido/${encodeURIComponent(pedido)}`", "`${API}/mcp-oauth/conexoes/${encodeURIComponent(clientId)}`",
    "export function voltarSeguro"]) {
    assert.ok(api.includes(t), t);
  }
});

test("login volta para onde a pessoa estava, só caminho relativo", () => {
  const login = ler("app/login/page.tsx");
  assert.ok(login.includes("useSearchParams"));
  assert.ok(login.includes("voltarSeguro("));
  const guard = ler("app/components/AuthGuard.tsx");
  assert.ok(guard.includes("/login?voltar="));
});
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `cd docudata-frontend && node --test tests/conexoes-claude.test.mjs`
Expected: FAIL

- [ ] **Step 3: Implementar**

Acrescente no fim de `app/lib/api.ts`:

```ts
// ---------- Conexões com o Claude (MCP por pessoa) ----------

export interface ConexaoClaude {
  client_id: string;
  nome: string;
  criado_em: string;
  ultimo_uso_em: string | null;
}

/** Só aceita caminho do próprio site ("/x"), nunca "//outro.site" nem URL absoluta. */
export function voltarSeguro(valor: string | null): string {
  return valor && valor.startsWith("/") && !valor.startsWith("//") ? valor : "/";
}

async function jsonOuErro<T>(res: Response, padrao: string): Promise<T> {
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error((err as { detail?: string }).detail ?? padrao);
  }
  return res.json();
}

export async function verPedidoClaude(pedido: string): Promise<{ cliente: string }> {
  return jsonOuErro(await apiFetch(`${API}/mcp-oauth/pedido/${encodeURIComponent(pedido)}`), "Pedido de conexão inválido");
}

export async function consentirClaude(pedido: string): Promise<{ redirect: string }> {
  const res = await apiFetch(`${API}/mcp-oauth/consentir`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ pedido }),
  });
  return jsonOuErro(res, "Não foi possível conectar");
}

export async function recusarClaude(pedido: string): Promise<{ redirect: string }> {
  const res = await apiFetch(`${API}/mcp-oauth/recusar`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ pedido }),
  });
  return jsonOuErro(res, "Não foi possível cancelar");
}

export async function listarConexoesClaude(): Promise<ConexaoClaude[]> {
  return jsonOuErro(await apiFetch(`${API}/mcp-oauth/conexoes`), "Conexões com o Claude indisponíveis");
}

export async function desconectarClaude(clientId: string): Promise<void> {
  const res = await apiFetch(`${API}/mcp-oauth/conexoes/${encodeURIComponent(clientId)}`, { method: "DELETE" });
  if (!res.ok) throw new Error("Não foi possível desconectar");
}
```

Em `app/login/page.tsx`:
- importe `useSearchParams` de `next/navigation` e `voltarSeguro` de `../lib/api`;
- dentro do componente, crie `const params = useSearchParams();`;
- troque `router.push("/");` por `router.push(voltarSeguro(params.get("voltar")));`.

`useSearchParams` exige `<Suspense>` no build do Next 15. Para isso, renomeie o componente atual para `function LoginForm()` e exporte:

```tsx
export default function LoginPage() {
  return (
    <Suspense fallback={null}>
      <LoginForm />
    </Suspense>
  );
}
```

Importe `Suspense` de `"react"`.

Em `app/components/AuthGuard.tsx`, troque `router.replace("/login");` por:

```tsx
        router.replace(`/login?voltar=${encodeURIComponent(window.location.pathname + window.location.search)}`);
```

- [ ] **Step 4: Rodar e ver passar**

Run: `cd docudata-frontend && node --test tests/conexoes-claude.test.mjs && npx tsc --noEmit`
Expected: 2 passed e tsc sem erros

- [ ] **Step 5: Commit**

```bash
git add docudata-frontend/app/lib/api.ts docudata-frontend/app/login/page.tsx docudata-frontend/app/components/AuthGuard.tsx docudata-frontend/tests/conexoes-claude.test.mjs
git commit -m "feat(conexoes-claude): API do frontend e login que volta para onde a pessoa estava

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 12: Tela "Conectar o Claude à sua conta" (`/conectar-claude`)

**Files:**
- Create: `docudata-frontend/app/conectar-claude/page.tsx`
- Modify: `docudata-frontend/tests/conexoes-claude.test.mjs`

**Interfaces:**
- Consumes: `verPedidoClaude`, `consentirClaude`, `recusarClaude`, `useAuth`; os componentes `Button`, `Card`, `ErrorNotice` e `PageHeader` de `../components/ds`

- [ ] **Step 1: Teste que falha (acrescentar)**

```js
test("tela de consentimento", () => {
  const c = ler("app/conectar-claude/page.tsx");
  for (const t of ["Conectar o Claude à sua conta", "Permitir", "Cancelar", "o mesmo que você faz no site",
    "consentirClaude(", "recusarClaude(", "window.location.href = ", "Suspense"]) {
    assert.ok(c.includes(t), t);
  }
});
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `cd docudata-frontend && node --test tests/conexoes-claude.test.mjs`
Expected: FAIL em "tela de consentimento"

- [ ] **Step 3: Implementar**

```tsx
"use client";

import { Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { useAuth } from "../components/AuthGuard";
import { Button, Card, ErrorNotice, PageHeader } from "../components/ds";
import { ds } from "../lib/ds";
import { consentirClaude, recusarClaude, verPedidoClaude } from "../lib/api";

function Consentimento() {
  const pessoa = useAuth();
  const pedido = useSearchParams().get("pedido") ?? "";
  const [cliente, setCliente] = useState<string | null>(null);
  const [erro, setErro] = useState("");
  const [enviando, setEnviando] = useState(false);

  useEffect(() => {
    if (!pedido) { setErro("Link de conexão incompleto. Volte ao Claude e conecte de novo."); return; }
    verPedidoClaude(pedido).then((r) => setCliente(r.cliente)).catch((e: Error) => setErro(e.message));
  }, [pedido]);

  async function decidir(permitir: boolean) {
    setEnviando(true);
    setErro("");
    try {
      const { redirect } = permitir ? await consentirClaude(pedido) : await recusarClaude(pedido);
      window.location.href = redirect;
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Não foi possível concluir");
      setEnviando(false);
    }
  }

  return (
    <div style={{ maxWidth: 560, margin: "48px auto", display: "flex", flexDirection: "column", gap: 24 }}>
      <PageHeader title="Conectar o Claude à sua conta" />
      {erro && <ErrorNotice>{erro}</ErrorNotice>}
      {cliente && pessoa && (
        <Card style={{ display: "flex", flexDirection: "column", gap: 16 }}>
          <p style={{ color: ds.text2, lineHeight: 1.6 }}>
            O <b style={{ color: ds.white }}>{cliente}</b> vai acessar o DocuData como{" "}
            <b style={{ color: ds.white }}>{pessoa.nome}</b> ({pessoa.email}).
          </p>
          <p style={{ color: ds.text2, lineHeight: 1.6 }}>
            Ele vai poder ver e fazer o mesmo que você faz no site, com o seu papel em cada projeto. Ações que mexem em
            nota ou apagam algo sempre pedem a sua confirmação antes. Você pode desconectar quando quiser em
            &ldquo;Conexões com o Claude&rdquo;.
          </p>
          <div style={{ display: "flex", gap: 12, justifyContent: "flex-end" }}>
            <Button variant="secondary" onClick={() => decidir(false)} disabled={enviando}>Cancelar</Button>
            <Button variant="primary" onClick={() => decidir(true)} disabled={enviando}>Permitir</Button>
          </div>
        </Card>
      )}
    </div>
  );
}

export default function ConectarClaudePage() {
  return (
    <Suspense fallback={null}>
      <Consentimento />
    </Suspense>
  );
}
```

Confira se `"primary"` é um `ButtonVariant` válido em `app/components/ds/Button.tsx`. Se o nome for outro (ex.: `"accent"`), use o variant de ação principal que as outras telas usam (`grep -rn 'variant="' app | head`). Faça o mesmo com o `"secondary"`.

- [ ] **Step 4: Rodar e ver passar**

Run: `cd docudata-frontend && node --test tests/conexoes-claude.test.mjs && npx tsc --noEmit`
Expected: 3 passed e tsc sem erros

- [ ] **Step 5: Commit**

```bash
git add docudata-frontend/app/conectar-claude docudata-frontend/tests/conexoes-claude.test.mjs
git commit -m "feat(conexoes-claude): tela de consentimento para conectar o Claude

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 13: Página "Conexões com o Claude" (tutorial + lista + desconectar) e item no menu

**Files:**
- Create: `docudata-frontend/app/conexoes-claude/page.tsx`
- Modify: `docudata-frontend/app/components/shell/navItems.ts`
- Modify: `docudata-frontend/app/components/shell/Icon.tsx`
- Modify: `docudata-frontend/tests/conexoes-claude.test.mjs`

**Interfaces:**
- Consumes: `listarConexoesClaude`, `desconectarClaude`, `ConexaoClaude`, `useAuth`
- Env: `NEXT_PUBLIC_MCP_URL`, a URL que a pessoa cola no Claude (ex.: `https://docudata-backend.up.railway.app/mcp`). Sem ela, a página mostra "O conector ainda não está disponível".

- [ ] **Step 1: Teste que falha (acrescentar)**

```js
test("página de conexões: tutorial, exemplos por papel, lista e desconectar", () => {
  const c = ler("app/conexoes-claude/page.tsx");
  for (const t of ["Conexões com o Claude", "Copiar URL", "NEXT_PUBLIC_MCP_URL", "Conectores", "Adicionar conector personalizado",
    "quais tasks estão comigo?", "registra a daily de hoje", "quem ainda não foi avaliado nesta sprint?",
    "Desconectar", "listarConexoesClaude(", "desconectarClaude(", "Último uso"]) {
    assert.ok(c.includes(t), t);
  }
  const nav = ler("app/components/shell/navItems.ts");
  assert.ok(nav.includes('href: "/conexoes-claude"'));
  assert.ok(nav.includes('{ prefixo: "/conexoes-claude", titulo: "Conexões com o Claude" }'));
  assert.ok(ler("app/components/shell/Icon.tsx").includes("plug:"));
});
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `cd docudata-frontend && node --test tests/conexoes-claude.test.mjs`
Expected: FAIL no teste novo

- [ ] **Step 3: Implementar**

Em `Icon.tsx`, acrescente ao mapa de caminhos, logo depois de `lock`:

```ts
  plug: "M9 3v5M15 3v5M7 8h10v3a5 5 0 0 1-10 0zM12 16v5",
```

Em `navItems.ts`:
- depois do item `/metodologia`, acrescente `items.push({ href: "/conexoes-claude", label: "Conexões com o Claude", icon: "plug", group: "Sistema", active: (p) => p.startsWith("/conexoes-claude") });`;
- em `TITULO_DA_TELA`, acrescente `{ prefixo: "/conexoes-claude", titulo: "Conexões com o Claude" },`.

`app/conexoes-claude/page.tsx`:

```tsx
"use client";

import { useEffect, useState } from "react";
import { useAuth } from "../components/AuthGuard";
import { Button, Card, EmptyState, ErrorNotice, PageHeader, SectionLabel } from "../components/ds";
import { ds } from "../lib/ds";
import { desconectarClaude, listarConexoesClaude, type ConexaoClaude } from "../lib/api";

const URL_MCP = process.env.NEXT_PUBLIC_MCP_URL ?? "";

const EXEMPLOS: Record<string, string[]> = {
  operacional: ["quais tasks estão comigo?", "move a task X para em andamento", "o que foi feito na daily de ontem do projeto Y?"],
  gerente: ["registra a daily de hoje do projeto Y com isto: …", "quem ainda não foi avaliado nesta sprint?",
    "quais tasks estão aguardando aprovação no projeto Y?"],
};

function quando(iso: string | null): string {
  return iso ? new Date(iso).toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" }) : "ainda não usou";
}

export default function ConexoesClaudePage() {
  const pessoa = useAuth();
  const [conexoes, setConexoes] = useState<ConexaoClaude[] | null>(null);
  const [erro, setErro] = useState("");
  const [copiado, setCopiado] = useState(false);

  function carregar() {
    listarConexoesClaude().then(setConexoes).catch((e: Error) => { setErro(e.message); setConexoes([]); });
  }
  useEffect(carregar, []);

  async function desconectar(clientId: string) {
    try {
      await desconectarClaude(clientId);
      carregar();
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Não foi possível desconectar");
    }
  }

  async function copiar() {
    await navigator.clipboard.writeText(URL_MCP);
    setCopiado(true);
    setTimeout(() => setCopiado(false), 2000);
  }

  const exemplos = pessoa?.cargo === "operacional" ? EXEMPLOS.operacional : [...EXEMPLOS.gerente, ...EXEMPLOS.operacional.slice(0, 1)];
  const passo = { color: ds.text2, lineHeight: 1.7 } as const;

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 28 }}>
      <PageHeader title="Conexões com o Claude"
        subtitle="Use o DocuData de dentro do Claude, com a sua conta: ele vê e faz só o que você vê e faz no site." />

      <Card style={{ display: "flex", flexDirection: "column", gap: 14 }}>
        <SectionLabel>Como conectar</SectionLabel>
        {URL_MCP ? (
          <>
            <ol style={{ ...passo, paddingLeft: 20, margin: 0 }}>
              <li>No Claude (site ou app), abra <b>Configurações → Conectores</b>.</li>
              <li>Clique em <b>Adicionar conector personalizado</b>, dê o nome &ldquo;DocuData&rdquo; e cole a URL abaixo.</li>
              <li>Clique em <b>Conectar</b>. Vai abrir esta tela do DocuData: entre com a sua conta e clique em <b>Permitir</b>.</li>
              <li>Pronto. Em uma conversa, ative o DocuData no menu de ferramentas e peça o que precisar.</li>
            </ol>
            <div style={{ display: "flex", gap: 12, alignItems: "center", flexWrap: "wrap" }}>
              <code style={{ background: ds.inner, padding: "8px 12px", borderRadius: 8, color: ds.text, wordBreak: "break-all" }}>{URL_MCP}</code>
              <Button onClick={copiar}>{copiado ? "Copiado" : "Copiar URL"}</Button>
            </div>
            <SectionLabel>Exemplos de pedido</SectionLabel>
            <ul style={{ ...passo, paddingLeft: 20, margin: 0 }}>
              {exemplos.map((e) => <li key={e}>&ldquo;{e}&rdquo;</li>)}
            </ul>
            <p style={{ ...passo, fontSize: 13.5 }}>
              Ações que mexem em nota ou apagam algo (rejeitar task, avaliação semanal, apagar task) sempre mostram uma
              prévia e só acontecem depois que você confirmar na conversa.
            </p>
          </>
        ) : (
          <p style={passo}>O conector ainda não está disponível. Assim que for liberado, o passo a passo aparece aqui.</p>
        )}
      </Card>

      <Card style={{ display: "flex", flexDirection: "column", gap: 14 }}>
        <SectionLabel>Conexões ativas</SectionLabel>
        {erro && <ErrorNotice>{erro}</ErrorNotice>}
        {conexoes && conexoes.length === 0 && !erro && <EmptyState>Nenhum Claude conectado à sua conta.</EmptyState>}
        {conexoes?.map((c) => (
          <div key={c.client_id} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 16 }}>
            <div style={{ color: ds.text2, fontSize: 14 }}>
              <b style={{ color: ds.white }}>{c.nome}</b> · conectado em {quando(c.criado_em)} · Último uso: {quando(c.ultimo_uso_em)}
            </div>
            <Button onClick={() => desconectar(c.client_id)}>Desconectar</Button>
          </div>
        ))}
      </Card>
    </div>
  );
}
```

Antes de dar por pronto, confira três coisas:
- `ds.inner` existe em `app/lib/ds.ts` (`grep -n "inner" app/lib/ds.ts`). Se não existir, use o token de fundo de bloco de código que `metodologia/page.tsx` usa.
- A assinatura de `EmptyState` em `app/components/ds/Feedback.tsx`. Se ela pedir `title`/`description` em vez de `children`, passe o texto em `title`.
- `SectionLabel` aceita `children`.

- [ ] **Step 4: Rodar e ver passar**

Run: `cd docudata-frontend && node --test tests/conexoes-claude.test.mjs && npx tsc --noEmit && npm test`
Expected: todos os testes passam e tsc sem erros. Se algum teste antigo de `navItems` contar itens do menu, atualize a contagem.

- [ ] **Step 5: Commit**

```bash
git add docudata-frontend/app/conexoes-claude docudata-frontend/app/components/shell docudata-frontend/tests/conexoes-claude.test.mjs
git commit -m "feat(conexoes-claude): página com tutorial, conexões ativas e desconectar

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 14: Verificação final e entrega

- [ ] **Step 1: Suítes completas**

Run: `cd docudata-backend && .venv/bin/python -m pytest -q`
Expected: tudo passa

Run: `cd docudata-frontend && npx tsc --noEmit && npm test`
Expected: tudo passa

- [ ] **Step 2: Teste de fumaça local com o MCP ligado**

Run: `cd docudata-backend && MCP_HABILITADO=true MCP_URL_PUBLICA=http://localhost:8000 .venv/bin/uvicorn main:app --port 8000` (em background)
Then:
- `curl -s localhost:8000/.well-known/oauth-authorization-server | head -c 300` deve devolver JSON com `issuer`;
- `curl -s -o /dev/null -w '%{http_code}' -X POST localhost:8000/mcp` deve devolver `401`;
- `curl -s -o /dev/null -w '%{http_code}' localhost:8000/projects?subarea=dados` deve devolver `401`, prova de que as rotas antigas seguem com o FastAPI e não com o sub-app.

Pare o servidor.

- [ ] **Step 2b: Ver as telas rodando (Onda 2)**

Suba o frontend (`cd docudata-frontend && npm run dev`) e abra `/conexoes-claude` e `/conectar-claude?pedido=x` no navegador. Confira:
- o item "Conexões com o Claude" aparece no menu;
- `/conectar-claude?pedido=x` mostra a mensagem de pedido expirado;
- sem `NEXT_PUBLIC_MCP_URL`, `/conexoes-claude` mostra "O conector ainda não está disponível".

Passe também pelo checklist de acessibilidade: contraste, foco por teclado nos botões e textos dos botões.

- [ ] **Step 3: Push**

```bash
git push origin main
```

- [ ] **Step 4: Atualizar a memória**

Em `project_mcp_por_pessoa.md`, registre os commits e as pendências:
- rodar a v23;
- configurar no Railway `MCP_URL_PUBLICA` e `MCP_HABILITADO=true`;
- configurar no Vercel `NEXT_PUBLIC_MCP_URL`;
- fazer o piloto.

Atualize também a linha do `MEMORY.md`.

- [ ] **Step 5: Passar ao usuário o que só ele pode fazer**

1. Rodar no Supabase o SQL da v23 (o bloco comentado no fim de `supabase_schema.sql`, sem os `-- `).
2. No Railway, criar `MCP_URL_PUBLICA=https://<domínio do backend>` e, só depois do SQL, `MCP_HABILITADO=true`.
3. No Vercel, criar `NEXT_PUBLIC_MCP_URL=https://<domínio do backend>/mcp` e fazer redeploy.
4. Piloto: o dono, 1 gerente e 1 operacional conectam pelo tutorial em "Conexões com o Claude".
