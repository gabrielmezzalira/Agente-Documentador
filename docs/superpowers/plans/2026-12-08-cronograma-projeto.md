# Cronograma do projeto: plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Criar a aba "Cronograma" nos projetos reais (Tech e Produto). Ela tem duas visões: Etapas, com a linha do tempo das sprints, os marcos e os cards Planejado x Aconteceu, e Calendário, com os eventos do mês. Os eventos são cadastrados pela gestão.

**Architecture:**
- **Backend:**
  - Um serviço puro (`services/cronograma.py`) infere as faixas das sprints a partir da atividade e monta os cards, o próximo marco e os documentos por dia.
  - Um router (`routers/cronograma.py`) lê o banco, chama o serviço e expõe o CRUD de `eventos_projeto` e o PATCH de nome e objetivo da sprint.
- **Frontend:** três componentes novos (Etapas, Calendário, EventoModal) dentro de `CronogramaTab`, ligados na página do projeto. A Visão geral ganha a linha do próximo marco.

**Tech Stack:** FastAPI + supabase-py, pytest com `tests/fake_supabase.FakeClient`; Next.js 15 com estilos inline + `app/lib/ds.ts` e os componentes de `app/components/ds`; testes do frontend em `node --test` por leitura de fonte, mais o `tsc`.

**Spec:** `docs/superpowers/specs/2026-12-08-cronograma-projeto-design.md`

## Global Constraints

- **PTA fora:**
  - as rotas devolvem 404 quando `projects.subarea == 'pta'`;
  - a aba não aparece quando `project.subarea === "pta"`.
- **Leitura:** todos com acesso ao projeto, inclusive operacional.
- **Escrita** (eventos, nome e objetivo): só a gestão, com `Depends(require_not_operacional)` + `exigir_acesso`.
- **Tipos de evento:** exatamente `cliente | interna | entrega | marco | feriado`.
- **Datas de sprint:** inferidas, nunca digitadas. `sprints.data_inicio` e `data_fim` continuam sem uso.
- **Migração v26** vai comentada em `supabase_schema.sql`: é manual e deve ser avisada ao usuário.
- **Robustez antes da v26:**
  - sem a tabela `eventos_projeto`, a GET devolve `eventos: []` e `migracao_pendente: true`, em vez de 500;
  - `sprints` é lido com `select("*")` para não quebrar se `nome` e `objetivo` ainda não existirem.
- **Sem `window.confirm` nem `alert`:** confirmações são feitas em linha.
- **localStorage** só para lembrar a visão escolhida, sempre com try/catch.
- **Celular:** a página não pode ganhar rolagem horizontal. A faixa da linha do tempo rola dentro do próprio contêiner.
- **Copy em português**, no tom do resto do app.

**Como rodar:**
- backend: `cd docudata-backend && .venv/bin/python -m pytest <arquivo> -q`;
- frontend: `cd docudata-frontend && npx tsc --noEmit -p . && npm test`.

---

# ONDA 1 — Backend

### Task 1: Migração v26 e entidade "evento" no controle de acesso

**Files:**
- Modify: `docudata-backend/supabase_schema.sql` (no fim)
- Modify: `docudata-backend/services/acesso.py:25-38` (`_ENTIDADES`)

**Interfaces:**
- Produces: `exigir_acesso_por(client, pessoa, "evento", evento_id) -> project_id`

- [ ] **Step 1: Acrescentar a v26 ao fim de `supabase_schema.sql`**

```sql
-- ===== v26 — Cronograma do projeto: eventos + nome/objetivo da sprint (2026-12-08) =====
-- MANUAL: rodar no SQL Editor do Supabase.
-- CREATE TABLE IF NOT EXISTS eventos_projeto (
--     id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
--     project_id      uuid NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
--     titulo          text NOT NULL,
--     tipo            text NOT NULL CHECK (tipo IN ('cliente','interna','entrega','marco','feriado')),
--     data            date NOT NULL,
--     hora            time,
--     link            text,
--     descricao       text,
--     origem          text NOT NULL DEFAULT 'manual' CHECK (origem IN ('manual','google')),
--     google_event_id text,
--     criado_por      uuid REFERENCES pessoa(id) ON DELETE SET NULL,
--     created_at      timestamptz DEFAULT now(),
--     updated_at      timestamptz DEFAULT now()
-- );
-- CREATE INDEX IF NOT EXISTS idx_eventos_projeto_project_data ON eventos_projeto(project_id, data);
-- CREATE UNIQUE INDEX IF NOT EXISTS uq_eventos_projeto_google ON eventos_projeto(project_id, google_event_id) WHERE google_event_id IS NOT NULL;
-- ALTER TABLE sprints ADD COLUMN IF NOT EXISTS nome     text;
-- ALTER TABLE sprints ADD COLUMN IF NOT EXISTS objetivo text;
-- Rollback:
-- DROP TABLE IF EXISTS eventos_projeto;
-- ALTER TABLE sprints DROP COLUMN IF EXISTS nome;
-- ALTER TABLE sprints DROP COLUMN IF EXISTS objetivo;
```

- [ ] **Step 2: Registrar a entidade em `_ENTIDADES`**, logo depois de `"operacional": ("operacionais", "project_id"),`:

```python
    "evento": ("eventos_projeto", "project_id"),
```

- [ ] **Step 3: Commit**

```bash
git add docudata-backend/supabase_schema.sql docudata-backend/services/acesso.py
git commit -m "feat(cronograma): migração v26 (eventos_projeto, nome/objetivo da sprint) e entidade evento no acesso"
```

---

### Task 2: Serviço puro do cronograma

**Files:**
- Create: `docudata-backend/services/cronograma.py`
- Test: `docudata-backend/tests/test_cronograma_servico.py`

**Interfaces:**
- Produces:
  - `TIPOS_EVENTO: tuple[str, ...]`
  - `inferir_faixas(sprints: list[dict], atividade: dict[int, list], hoje: date) -> dict[int, dict]`, que devolve `{numero: {"inicio": date, "fim": date, "em_aberto": bool}}`, só para as sprints iniciadas
  - `sprint_do_dia(faixas: dict[int, dict], dia: date) -> int | None`
  - `montar_sprints(sprints, faixas, funcs, eventos, hoje, objetivos_sugeridos: dict[int, str]) -> list[dict]`
  - `proximo_marco(eventos: list[dict], hoje: date) -> dict | None`
  - `docs_por_dia(docs: list[dict], de: date, ate: date) -> dict[str, list[dict]]`

- [ ] **Step 1: Escrever os testes que falham**

```python
"""Cronograma: faixas das sprints inferidas da atividade (sem datas rígidas), cards
Planejado x Aconteceu, próximo marco e documentos por dia."""
from datetime import date

from services.cronograma import docs_por_dia, inferir_faixas, montar_sprints, proximo_marco, sprint_do_dia

HOJE = date(2026, 12, 8)


def _s(n, iniciada=True, created="2026-11-20T10:00:00+00:00", **kw):
    return {"id": f"s{n}", "numero": n, "iniciada": iniciada, "created_at": created, **kw}


def test_inicio_pela_atividade_mais_antiga_e_fim_no_dia_antes_da_proxima():
    faixas = inferir_faixas(
        [_s(1), _s(2)],
        {1: ["2026-11-23", "2026-11-25T09:00:00+00:00"], 2: ["2026-12-01"]},
        HOJE,
    )
    assert faixas[1] == {"inicio": date(2026, 11, 23), "fim": date(2026, 11, 30), "em_aberto": False}
    assert faixas[2] == {"inicio": date(2026, 12, 1), "fim": HOJE, "em_aberto": True}


def test_sprint_sem_atividade_usa_created_at_e_planejada_nao_tem_faixa():
    faixas = inferir_faixas([_s(1, created="2026-11-10T00:00:00+00:00"), _s(2, iniciada=False)], {}, HOJE)
    assert faixas[1]["inicio"] == date(2026, 11, 10)
    assert 2 not in faixas


def test_baseline_locked_at_conta_como_atividade():
    faixas = inferir_faixas([_s(1, baseline_locked_at="2026-11-18T12:00:00+00:00")], {1: ["2026-11-20"]}, HOJE)
    assert faixas[1]["inicio"] == date(2026, 11, 18)


def test_inicio_nunca_volta_antes_da_sprint_anterior():
    faixas = inferir_faixas([_s(1), _s(2)], {1: ["2026-11-25"], 2: ["2026-11-20"]}, HOJE)
    assert faixas[2]["inicio"] == date(2026, 11, 25)
    assert faixas[1]["fim"] == date(2026, 11, 25)  # nunca antes do próprio início


def test_sprint_atual_cobre_datas_futuras_e_dia_antes_do_projeto_e_none():
    faixas = inferir_faixas([_s(1), _s(2)], {1: ["2026-11-23"], 2: ["2026-12-01"]}, HOJE)
    assert sprint_do_dia(faixas, date(2026, 11, 26)) == 1
    assert sprint_do_dia(faixas, date(2026, 12, 20)) == 2
    assert sprint_do_dia(faixas, date(2026, 11, 1)) is None


def test_cards_planejado_e_aconteceu():
    sprints = [_s(1, nome="Diagnóstico", objetivo=None), _s(2), _s(3, iniciada=False)]
    faixas = inferir_faixas(sprints, {1: ["2026-11-23"], 2: ["2026-12-01"]}, HOJE)
    funcs = [
        {"id": "f1", "titulo": "Mapa AS-IS", "sprint_alvo": "1", "status": "concluida", "aprovada_em": "2026-11-28T10:00:00+00:00"},
        {"id": "f2", "titulo": "Protótipo", "sprint_alvo": "2", "status": "em_andamento", "aprovada_em": None},
        {"id": "f3", "titulo": "Business Case", "sprint_alvo": "3", "status": "nao_iniciada", "aprovada_em": None},
    ]
    eventos = [
        {"id": "e1", "titulo": "Kickoff", "tipo": "cliente", "data": "2026-11-24", "hora": None},
        {"id": "e2", "titulo": "Entrega 2", "tipo": "entrega", "data": "2026-12-09", "hora": None},
        {"id": "e3", "titulo": "Feriado", "tipo": "feriado", "data": "2026-11-26", "hora": None},
    ]
    cards = {c["numero"]: c for c in montar_sprints(sprints, faixas, funcs, eventos, HOJE, {2: "Desenhar a solução"})}
    assert cards[1]["status"] == "concluida" and cards[1]["nome"] == "Diagnóstico"
    assert cards[1]["planejado"] == [{"texto": "Mapa AS-IS", "data": None, "origem": "funcionalidade"}]
    assert cards[1]["aconteceu"] == [
        {"texto": "Kickoff", "data": "2026-11-24", "origem": "evento"},
        {"texto": "Mapa AS-IS", "data": "2026-11-28", "origem": "funcionalidade"},
    ]  # feriado não é "aconteceu"; ordenado por data
    assert cards[1]["progresso"] == 1.0 and cards[1]["inicio"] == "2026-11-23" and cards[1]["fim"] == "2026-11-30"
    assert cards[2]["status"] == "em_andamento" and cards[2]["em_aberto"] is True
    assert cards[2]["objetivo_sugerido"] == "Desenhar a solução"
    assert {"texto": "Entrega 2", "data": "2026-12-09", "origem": "evento"} in cards[2]["planejado"]
    assert cards[2]["aconteceu"] == [] and cards[2]["progresso"] == 0.0
    assert cards[3]["status"] == "proxima" and cards[3]["inicio"] is None
    assert cards[3]["planejado"] == [{"texto": "Business Case", "data": None, "origem": "funcionalidade"}]
    assert [c["numero"] for c in montar_sprints(sprints, faixas, funcs, eventos, HOJE, {})] == [1, 2, 3]


def test_progresso_none_sem_funcionalidade_alvo():
    sprints = [_s(1)]
    faixas = inferir_faixas(sprints, {}, HOJE)
    assert montar_sprints(sprints, faixas, [], [], HOJE, {})[0]["progresso"] is None


def test_proximo_marco_prefere_entrega_ou_marco_e_conta_dias():
    eventos = [
        {"titulo": "Call", "tipo": "cliente", "data": "2026-12-08", "hora": "10:00:00"},
        {"titulo": "Entrega 2", "tipo": "entrega", "data": "2026-12-10", "hora": None},
        {"titulo": "Passado", "tipo": "marco", "data": "2026-12-01", "hora": None},
    ]
    assert proximo_marco(eventos, HOJE) == {"titulo": "Entrega 2", "data": "2026-12-10", "tipo": "entrega", "dias": 2}
    assert proximo_marco(eventos[:1], HOJE) == {"titulo": "Call", "data": "2026-12-08", "tipo": "cliente", "dias": 0}
    assert proximo_marco([{"titulo": "x", "tipo": "interna", "data": "2026-12-20", "hora": None}], HOJE) is None


def test_docs_por_dia_respeita_o_intervalo():
    docs = [
        {"id": "d1", "doc_type": "daily", "sprint_number": 2, "created_at": "2026-12-02T13:00:00+00:00"},
        {"id": "d2", "doc_type": "ata_reuniao", "sprint_number": 2, "created_at": "2026-12-02T18:00:00+00:00"},
        {"id": "d3", "doc_type": "planning", "sprint_number": 1, "created_at": "2026-11-23T10:00:00+00:00"},
    ]
    r = docs_por_dia(docs, date(2026, 12, 1), date(2026, 12, 31))
    assert list(r) == ["2026-12-02"]
    assert [d["id"] for d in r["2026-12-02"]] == ["d1", "d2"]
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `cd docudata-backend && .venv/bin/python -m pytest tests/test_cronograma_servico.py -q`
Expected: FAIL com `ModuleNotFoundError: No module named 'services.cronograma'`

- [ ] **Step 3: Implementar `services/cronograma.py`**

```python
"""Cronograma do projeto (spec 2026-12-08): faixas das sprints inferidas da atividade, sem
datas rígidas; cards Planejado x Aconteceu; próximo marco; documentos por dia.
Funções puras: o router lê o banco e chama estas."""
from datetime import date, datetime, timedelta

TIPOS_EVENTO = ("cliente", "interna", "entrega", "marco", "feriado")
_MARCOS = ("entrega", "marco")


def _dia(valor) -> date | None:
    if not valor:
        return None
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    try:
        return date.fromisoformat(str(valor)[:10])
    except ValueError:
        return None


def _alvo(func: dict) -> int | None:
    texto = str(func.get("sprint_alvo") or "").strip()
    return int(texto) if texto.isdigit() else None


def inferir_faixas(sprints: list[dict], atividade: dict[int, list], hoje: date) -> dict[int, dict]:
    """Sprint começa na primeira atividade (planning, documento, ingestão, baseline) e termina na
    véspera da próxima; a atual fica em aberto até hoje. Sem atividade, vale o created_at.
    O início nunca volta para antes do início da sprint anterior."""
    iniciadas = sorted((s for s in sprints if s.get("iniciada") is not False), key=lambda s: s["numero"])
    inicios: dict[int, date] = {}
    anterior: date | None = None
    for s in iniciadas:
        candidatos = [d for d in (_dia(v) for v in atividade.get(s["numero"], [])) if d]
        base = _dia(s.get("baseline_locked_at"))
        if base:
            candidatos.append(base)
        inicio = min(candidatos) if candidatos else (_dia(s.get("created_at")) or hoje)
        if anterior and inicio < anterior:
            inicio = anterior
        inicios[s["numero"]] = anterior = inicio

    faixas: dict[int, dict] = {}
    for i, s in enumerate(iniciadas):
        n = s["numero"]
        if i + 1 < len(iniciadas):
            fim = max(inicios[n], inicios[iniciadas[i + 1]["numero"]] - timedelta(days=1))
            faixas[n] = {"inicio": inicios[n], "fim": fim, "em_aberto": False}
        else:
            faixas[n] = {"inicio": inicios[n], "fim": max(hoje, inicios[n]), "em_aberto": True}
    return faixas


def sprint_do_dia(faixas: dict[int, dict], dia: date) -> int | None:
    """Sprint cuja faixa contém o dia; a sprint em aberto também recebe as datas futuras."""
    for n, f in sorted(faixas.items()):
        if f["inicio"] <= dia and (dia <= f["fim"] or f["em_aberto"]):
            return n
    return None


def _item(texto: str, dia: date | None, origem: str) -> dict:
    return {"texto": texto, "data": dia.isoformat() if dia else None, "origem": origem}


def montar_sprints(sprints, faixas, funcs, eventos, hoje: date, objetivos_sugeridos: dict[int, str]) -> list[dict]:
    saida = []
    for s in sorted(sprints, key=lambda s: s["numero"]):
        n = s["numero"]
        faixa = faixas.get(n)
        alvo = [f for f in funcs if _alvo(f) == n]
        aprovadas_alvo = [f for f in alvo if f.get("status") == "concluida" and f.get("aprovada_em")]

        planejado = [_item(f["titulo"], None, "funcionalidade") for f in alvo]
        aconteceu = []
        for e in eventos:
            dia = _dia(e.get("data"))
            if not dia or not faixa or sprint_do_dia(faixas, dia) != n:
                continue
            if e.get("tipo") in _MARCOS:
                planejado.append(_item(e["titulo"], dia, "evento"))
            if dia <= hoje and e.get("tipo") != "feriado":
                aconteceu.append(_item(e["titulo"], dia, "evento"))
        if faixa:
            for f in funcs:
                dia = _dia(f.get("aprovada_em")) if f.get("status") == "concluida" else None
                if dia and sprint_do_dia(faixas, dia) == n:
                    aconteceu.append(_item(f["titulo"], dia, "funcionalidade"))
        aconteceu.sort(key=lambda i: i["data"] or "")

        status = "proxima" if not faixa else ("em_andamento" if faixa["em_aberto"] else "concluida")
        saida.append({
            "id": s["id"],
            "numero": n,
            "nome": s.get("nome"),
            "objetivo": s.get("objetivo"),
            "objetivo_sugerido": objetivos_sugeridos.get(n),
            "inicio": faixa["inicio"].isoformat() if faixa else None,
            "fim": faixa["fim"].isoformat() if faixa else None,
            "em_aberto": bool(faixa and faixa["em_aberto"]),
            "status": status,
            "planejado": planejado,
            "aconteceu": aconteceu,
            "progresso": round(len(aprovadas_alvo) / len(alvo), 3) if alvo else None,
        })
    return saida


def proximo_marco(eventos: list[dict], hoje: date) -> dict | None:
    """Primeira entrega/marco de hoje em diante; sem nenhuma, a primeira reunião com o cliente."""
    futuros = [e for e in eventos if (_dia(e.get("data")) or date.min) >= hoje]
    ordem = lambda e: (e["data"], e.get("hora") or "")
    for tipos in (_MARCOS, ("cliente",)):
        candidatos = sorted((e for e in futuros if e.get("tipo") in tipos), key=ordem)
        if candidatos:
            e = candidatos[0]
            return {"titulo": e["titulo"], "data": str(e["data"])[:10], "tipo": e["tipo"],
                    "dias": (_dia(e["data"]) - hoje).days}
    return None


def docs_por_dia(docs: list[dict], de: date, ate: date) -> dict[str, list[dict]]:
    saida: dict[str, list[dict]] = {}
    for d in sorted(docs, key=lambda d: d.get("created_at") or ""):
        dia = _dia(d.get("created_at"))
        if dia and de <= dia <= ate:
            saida.setdefault(dia.isoformat(), []).append(
                {"id": d["id"], "doc_type": d.get("doc_type"), "sprint_number": d.get("sprint_number")})
    return saida
```

- [ ] **Step 4: Rodar e ver passar**

Run: `cd docudata-backend && .venv/bin/python -m pytest tests/test_cronograma_servico.py -q`
Expected: `9 passed`

- [ ] **Step 5: Commit**

```bash
git add docudata-backend/services/cronograma.py docudata-backend/tests/test_cronograma_servico.py
git commit -m "feat(cronograma): faixas das sprints inferidas da atividade, cards planejado x aconteceu, próximo marco"
```

---

### Task 3: Router do cronograma (GET, CRUD de eventos, nome e objetivo da sprint)

**Files:**
- Create: `docudata-backend/routers/cronograma.py`
- Modify: `docudata-backend/main.py:26` (import) e o bloco de `include_router` (~linha 213)
- Test: `docudata-backend/tests/test_cronograma_rotas.py`

**Interfaces:**
- Consumes: tudo da Task 2; `exigir_acesso`, `exigir_acesso_por(..., "evento", ...)` da Task 1; `ler_tudo` de `services.supabase_paginacao`
- Produces (HTTP):
  - `GET /projects/{project_id}/cronograma?de=YYYY-MM-DD&ate=YYYY-MM-DD` responde com:
    ```
    {hoje, sprints[], eventos[], proximo_marco, docs_por_dia, migracao_pendente}
    ```
    - cada evento: `{id, titulo, tipo, data, hora, link, descricao, origem, sprint_numero}`
  - `POST /projects/{project_id}/eventos` recebe `{titulo, tipo, data, hora?, link?, descricao?}` e devolve o evento com 201
  - `PATCH /eventos/{evento_id}` recebe um parcial e devolve o evento
  - `DELETE /eventos/{evento_id}` devolve 204
  - `PATCH /sprints/{sprint_id}/identidade` recebe `{nome?, objetivo?}` e devolve `{id, nome, objetivo}`

- [ ] **Step 1: Escrever os testes que falham**

```python
"""Rotas do cronograma: leitura para todos do projeto, escrita só da gestão, PTA fora."""
import sys

from fastapi.testclient import TestClient

from tests.fake_supabase import FakeClient


def _fake(subarea="dev", com_eventos=True):
    tabelas = {
        "projects": [{"id": "p1", "subarea": subarea}],
        "sprints": [
            {"id": "s1", "project_id": "p1", "numero": 1, "iniciada": True, "created_at": "2026-11-20T00:00:00+00:00"},
            {"id": "s2", "project_id": "p1", "numero": 2, "iniciada": False, "created_at": "2026-11-20T00:00:00+00:00"},
        ],
        "ingestions": [{"id": "i1", "project_id": "p1", "sprint_number": 1, "tipo_documentacao": "planning",
                        "created_at": "2026-11-24T00:00:00+00:00",
                        "extracted_content": {"resumo": "Entender a operação",
                                              "campos_planning": {"periodo_inicio": "2026-11-23"}}}],
        "generated_docs": [{"id": "d1", "project_id": "p1", "sprint_number": 1, "doc_type": "daily",
                            "created_at": "2026-12-02T10:00:00+00:00"}],
        "funcionalidades": [{"id": "f1", "project_id": "p1", "titulo": "Mapa", "sprint_alvo": "2",
                             "status": "nao_iniciada", "aprovada_em": None}],
        "operacionais": [{"id": "o1", "project_id": "p1", "email": "pessoa@citi.org.br", "ativo": True}],
    }
    if com_eventos:
        tabelas["eventos_projeto"] = [{"id": "e1", "project_id": "p1", "titulo": "Kickoff", "tipo": "cliente",
                                       "data": "2026-11-24", "hora": "09:00:00", "link": None, "descricao": None,
                                       "origem": "manual"}]
    return FakeClient(tabelas, defaults={"eventos_projeto": {"origem": "manual", "created_at": "2026-12-08T00:00:00+00:00"}})


def _api(monkeypatch, autenticar, fake, cargo="owner"):
    from main import app

    for nome, mod in list(sys.modules.items()):
        if nome.startswith(("routers.", "services.")) and hasattr(mod, "get_client"):
            monkeypatch.setattr(mod, "get_client", lambda: fake)
    return autenticar(TestClient(app), cargo)


def test_get_cronograma_monta_sprints_eventos_e_docs(monkeypatch, autenticar):
    r = _api(monkeypatch, autenticar, _fake()).get("/projects/p1/cronograma?de=2026-12-01&ate=2026-12-31")
    assert r.status_code == 200, r.text
    j = r.json()
    s1 = next(s for s in j["sprints"] if s["numero"] == 1)
    assert s1["inicio"] == "2026-11-23" and s1["objetivo_sugerido"] == "Entender a operação"
    assert j["eventos"][0]["sprint_numero"] == 1
    assert list(j["docs_por_dia"]) == ["2026-12-02"]
    assert j["migracao_pendente"] is False


def test_operacional_le_mas_nao_escreve(monkeypatch, autenticar):
    api = _api(monkeypatch, autenticar, _fake(), "operacional")
    assert api.get("/projects/p1/cronograma").status_code == 200
    r = api.post("/projects/p1/eventos", json={"titulo": "X", "tipo": "interna", "data": "2026-12-10"})
    assert r.status_code == 403


def test_pta_da_404(monkeypatch, autenticar):
    api = _api(monkeypatch, autenticar, _fake(subarea="pta"))
    assert api.get("/projects/p1/cronograma").status_code == 404
    assert api.post("/projects/p1/eventos", json={"titulo": "X", "tipo": "interna", "data": "2026-12-10"}).status_code == 404


def test_sem_tabela_de_eventos_nao_quebra(monkeypatch, autenticar):
    fake = _fake(com_eventos=False)
    tabela_original = fake.table

    def _table(nome):
        if nome == "eventos_projeto":  # o FakeClient cria tabela sob demanda; o banco sem a v26 não
            raise Exception("relation \"eventos_projeto\" does not exist (42P01)")
        return tabela_original(nome)

    fake.table = _table
    j = _api(monkeypatch, autenticar, fake).get("/projects/p1/cronograma").json()
    assert j["eventos"] == [] and j["migracao_pendente"] is True


def test_crud_de_evento_com_validacao(monkeypatch, autenticar):
    fake = _fake()
    api = _api(monkeypatch, autenticar, fake)
    ruim = api.post("/projects/p1/eventos", json={"titulo": " ", "tipo": "festa", "data": "2026-12-10", "link": "ftp://x"})
    assert ruim.status_code == 422
    r = api.post("/projects/p1/eventos", json={"titulo": " Entrega 2 ", "tipo": "entrega", "data": "2026-12-09",
                                               "hora": "15:30", "link": "https://meet.google.com/abc"})
    assert r.status_code == 201, r.text
    ev = r.json()
    assert ev["titulo"] == "Entrega 2" and ev["hora"] == "15:30:00" and ev["origem"] == "manual"
    p = api.patch(f"/eventos/{ev['id']}", json={"titulo": "Entrega 2 (remarcada)", "data": "2026-12-11"})
    assert p.status_code == 200 and p.json()["data"] == "2026-12-11"
    assert api.delete(f"/eventos/{ev['id']}").status_code == 204
    assert all(e["id"] != ev["id"] for e in fake.tables["eventos_projeto"])


def test_identidade_da_sprint_string_vazia_vira_null(monkeypatch, autenticar):
    fake = _fake()
    api = _api(monkeypatch, autenticar, fake)
    r = api.patch("/sprints/s1/identidade", json={"nome": " Diagnóstico ", "objetivo": ""})
    assert r.status_code == 200, r.text
    s1 = next(s for s in fake.tables["sprints"] if s["id"] == "s1")
    assert s1["nome"] == "Diagnóstico" and s1["objetivo"] is None
    assert _api(monkeypatch, autenticar, fake, "operacional").patch("/sprints/s1/identidade", json={"nome": "x"}).status_code == 403
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `cd docudata-backend && .venv/bin/python -m pytest tests/test_cronograma_rotas.py -q`
Expected: FAIL (404 nas rotas)

- [ ] **Step 3: Implementar `routers/cronograma.py`**

```python
"""Aba Cronograma (spec 2026-12-08): linha do tempo das sprints + calendário de eventos.
Leitura para todos do projeto; escrita só da gestão. Projetos PTA ficam de fora."""
from datetime import date, datetime, time, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, field_validator

from services.acesso import exigir_acesso, exigir_acesso_por
from services.auth import get_current_pessoa, require_not_operacional
from services.cronograma import (TIPOS_EVENTO, docs_por_dia, inferir_faixas, montar_sprints,
                                 proximo_marco, sprint_do_dia)
from services.supabase_client import get_client
from services.supabase_paginacao import ler_tudo

router = APIRouter(tags=["cronograma"])


def _hoje() -> date:
    return date.today()


def _projeto_real(client, project_id: str) -> None:
    p = client.table("projects").select("id, subarea").eq("id", project_id).execute().data
    if not p or p[0].get("subarea") == "pta":
        raise HTTPException(status_code=404, detail="Projeto não encontrado")


def _sem_tabela(exc: Exception) -> bool:
    texto = str(exc)
    return "eventos_projeto" in texto and any(m in texto for m in ("PGRST205", "42P01", "does not exist"))


def _ler_eventos(client, project_id: str) -> tuple[list[dict], bool]:
    try:
        return client.table("eventos_projeto").select("*").eq("project_id", project_id).execute().data or [], False
    except Exception as exc:
        if _sem_tabela(exc):  # banco sem a v26
            return [], True
        raise


def _evento_saida(e: dict, faixas: dict | None = None) -> dict:
    dia = date.fromisoformat(str(e["data"])[:10])
    return {
        "id": e["id"], "titulo": e["titulo"], "tipo": e["tipo"], "data": dia.isoformat(),
        "hora": e.get("hora"), "link": e.get("link"), "descricao": e.get("descricao"),
        "origem": e.get("origem") or "manual",
        "sprint_numero": sprint_do_dia(faixas, dia) if faixas is not None else None,
    }


@router.get("/projects/{project_id}/cronograma")
def get_cronograma(project_id: str, de: Optional[date] = None, ate: Optional[date] = None,
                   pessoa: dict = Depends(get_current_pessoa)):
    client = get_client()
    exigir_acesso(client, pessoa, project_id)
    _projeto_real(client, project_id)
    hoje = _hoje()

    sprints = client.table("sprints").select("*").eq("project_id", project_id).execute().data or []
    ingestoes = ler_tudo(lambda: client.table("ingestions").select("sprint_number, created_at")
                         .eq("project_id", project_id).order("id"))
    plannings = (client.table("ingestions").select("sprint_number, created_at, extracted_content")
                 .eq("project_id", project_id).eq("tipo_documentacao", "planning").execute().data or [])
    docs = ler_tudo(lambda: client.table("generated_docs").select("id, doc_type, sprint_number, created_at")
                    .eq("project_id", project_id).order("id"))
    funcs = (client.table("funcionalidades").select("id, titulo, sprint_alvo, status, aprovada_em")
             .eq("project_id", project_id).execute().data or [])
    eventos, migracao_pendente = _ler_eventos(client, project_id)

    atividade: dict[int, list] = {}
    for linha in [*ingestoes, *docs]:
        if linha.get("sprint_number") is not None:
            atividade.setdefault(linha["sprint_number"], []).append(linha.get("created_at"))
    objetivos: dict[int, str] = {}
    for p in sorted(plannings, key=lambda p: p.get("created_at") or ""):
        n = p.get("sprint_number")
        conteudo = p.get("extracted_content") or {}
        inicio = (conteudo.get("campos_planning") or {}).get("periodo_inicio")
        if n is not None and inicio:
            atividade.setdefault(n, []).append(inicio)
        if n is not None and (conteudo.get("resumo") or "").strip():
            objetivos[n] = conteudo["resumo"].strip()  # a mais recente vence

    faixas = inferir_faixas(sprints, atividade, hoje)
    de = de or hoje.replace(day=1)
    ate = ate or (date(de.year + (de.month == 12), de.month % 12 + 1, 1))
    return {
        "hoje": hoje.isoformat(),
        "sprints": montar_sprints(sprints, faixas, funcs, eventos, hoje, objetivos),
        "eventos": sorted((_evento_saida(e, faixas) for e in eventos), key=lambda e: (e["data"], e["hora"] or "")),
        "proximo_marco": proximo_marco(eventos, hoje),
        "docs_por_dia": docs_por_dia(docs, de, ate),
        "migracao_pendente": migracao_pendente,
    }


def _texto_opcional(v: Optional[str]) -> Optional[str]:
    v = (v or "").strip()
    return v or None


class EventoBase(BaseModel):
    @field_validator("titulo", check_fields=False)
    @classmethod
    def _titulo(cls, v):
        if v is None:
            return v
        v = v.strip()
        if not v or len(v) > 200:
            raise ValueError("Título obrigatório, até 200 caracteres")
        return v

    @field_validator("tipo", check_fields=False)
    @classmethod
    def _tipo(cls, v):
        if v is not None and v not in TIPOS_EVENTO:
            raise ValueError(f"Tipo deve ser um de {', '.join(TIPOS_EVENTO)}")
        return v

    @field_validator("link", check_fields=False)
    @classmethod
    def _link(cls, v):
        v = _texto_opcional(v)
        if v and not v.startswith(("http://", "https://")):
            raise ValueError("Link deve começar com http:// ou https://")
        return v

    @field_validator("descricao", check_fields=False)
    @classmethod
    def _descricao(cls, v):
        return _texto_opcional(v)


class EventoCreate(EventoBase):
    titulo: str
    tipo: str
    data: date
    hora: Optional[time] = None
    link: Optional[str] = None
    descricao: Optional[str] = None


class EventoPatch(EventoBase):
    titulo: Optional[str] = None
    tipo: Optional[str] = None
    data: Optional[date] = None
    hora: Optional[time] = None
    link: Optional[str] = None
    descricao: Optional[str] = None


def _serializar(campos: dict) -> dict:
    return {k: (v.isoformat() if isinstance(v, (date, time)) else v) for k, v in campos.items()}


@router.post("/projects/{project_id}/eventos", status_code=201)
def criar_evento(project_id: str, body: EventoCreate, pessoa: dict = Depends(require_not_operacional)):
    client = get_client()
    exigir_acesso(client, pessoa, project_id)
    _projeto_real(client, project_id)
    linha = {**_serializar(body.model_dump()), "project_id": project_id, "origem": "manual", "criado_por": pessoa.get("id")}
    criado = client.table("eventos_projeto").insert(linha).execute().data
    if not criado:
        raise HTTPException(status_code=500, detail="Falha ao criar evento")
    return _evento_saida(criado[0])


@router.patch("/eventos/{evento_id}")
def editar_evento(evento_id: str, body: EventoPatch, pessoa: dict = Depends(require_not_operacional)):
    client = get_client()
    project_id = exigir_acesso_por(client, pessoa, "evento", evento_id)
    _projeto_real(client, project_id)
    campos = body.model_dump(exclude_unset=True)
    for obrigatorio in ("titulo", "tipo", "data"):
        if obrigatorio in campos and campos[obrigatorio] is None:
            raise HTTPException(status_code=422, detail=f"{obrigatorio} não pode ficar vazio")
    if not campos:
        raise HTTPException(status_code=422, detail="Nenhum campo para atualizar")
    campos = {**_serializar(campos), "updated_at": datetime.now(timezone.utc).isoformat()}
    atualizado = client.table("eventos_projeto").update(campos).eq("id", evento_id).execute().data
    return _evento_saida(atualizado[0])


@router.delete("/eventos/{evento_id}", status_code=204)
def apagar_evento(evento_id: str, pessoa: dict = Depends(require_not_operacional)):
    client = get_client()
    project_id = exigir_acesso_por(client, pessoa, "evento", evento_id)
    _projeto_real(client, project_id)
    client.table("eventos_projeto").delete().eq("id", evento_id).execute()
    return Response(status_code=204)


class IdentidadeSprint(BaseModel):
    nome: Optional[str] = None
    objetivo: Optional[str] = None


@router.patch("/sprints/{sprint_id}/identidade")
def editar_identidade(sprint_id: str, body: IdentidadeSprint, pessoa: dict = Depends(require_not_operacional)):
    client = get_client()
    project_id = exigir_acesso_por(client, pessoa, "sprint", sprint_id)
    _projeto_real(client, project_id)
    campos = {k: _texto_opcional(v) for k, v in body.model_dump(exclude_unset=True).items()}
    if not campos:
        raise HTTPException(status_code=422, detail="Nenhum campo para atualizar")
    if len(campos.get("nome") or "") > 80 or len(campos.get("objetivo") or "") > 300:
        raise HTTPException(status_code=422, detail="Nome até 80 caracteres, objetivo até 300")
    client.table("sprints").update(campos).eq("id", sprint_id).execute()
    s = client.table("sprints").select("*").eq("id", sprint_id).execute().data[0]
    return {"id": s["id"], "nome": s.get("nome"), "objetivo": s.get("objetivo")}
```

Nota: o Supabase devolve `hora` como `"15:30:00"`, e o `time.isoformat()` também; por isso o teste confere `"15:30:00"`.

- [ ] **Step 4: Registrar o router em `main.py`**

Na linha 26, acrescentar `cronograma` à lista do `from routers import ...`. Depois de `app.include_router(sprint_funcionalidades.router, dependencies=authenticated)`, acrescentar:

```python
app.include_router(cronograma.router, dependencies=authenticated)
```

- [ ] **Step 5: Rodar os testes novos e a suíte inteira**

Run:
- `cd docudata-backend && .venv/bin/python -m pytest tests/test_cronograma_rotas.py tests/test_cronograma_servico.py -q` → tudo passa
- `.venv/bin/python -m pytest -q`, em background com timeout de 600 s → 0 falhas

- [ ] **Step 6: Commit**

```bash
git add docudata-backend/routers/cronograma.py docudata-backend/main.py docudata-backend/tests/test_cronograma_rotas.py
git commit -m "feat(cronograma): rotas de leitura do cronograma, CRUD de eventos e nome/objetivo da sprint"
```

**Checkpoint da Onda 1:** suíte do backend verde. Perguntar ao usuário antes de começar a UI.

---

# ONDA 2 — UI

### Task 4: Cliente da API (tipos e funções)

**Files:**
- Modify: `docudata-frontend/app/lib/api.ts` (no fim)

**Interfaces:**
- Produces:
  - tipos `TipoEvento`, `EventoProjeto`, `CronogramaSprint`, `CronogramaItem`, `Cronograma`, `EventoInput`;
  - funções `getCronograma(projectId, de?, ate?)`, `criarEvento(projectId, input)`, `editarEvento(id, input)`, `apagarEvento(id)`, `editarIdentidadeSprint(sprintId, {nome?, objetivo?})`.

- [ ] **Step 1: Acrescentar ao fim de `api.ts`**

```ts
// ── Cronograma (aba Cronograma: etapas + calendário) ─────────────────────────
export type TipoEvento = "cliente" | "interna" | "entrega" | "marco" | "feriado";

export interface EventoProjeto {
  id: string;
  titulo: string;
  tipo: TipoEvento;
  data: string;          // YYYY-MM-DD
  hora: string | null;   // HH:MM:SS
  link: string | null;
  descricao: string | null;
  origem: "manual" | "google";
  sprint_numero: number | null;
}

export interface CronogramaItem {
  texto: string;
  data: string | null;
  origem: "funcionalidade" | "evento";
}

export interface CronogramaSprint {
  id: string;
  numero: number;
  nome: string | null;
  objetivo: string | null;
  objetivo_sugerido: string | null;
  inicio: string | null;
  fim: string | null;
  em_aberto: boolean;
  status: "concluida" | "em_andamento" | "proxima";
  planejado: CronogramaItem[];
  aconteceu: CronogramaItem[];
  progresso: number | null;
}

export interface Cronograma {
  hoje: string;
  sprints: CronogramaSprint[];
  eventos: EventoProjeto[];
  proximo_marco: { titulo: string; data: string; tipo: TipoEvento; dias: number } | null;
  docs_por_dia: Record<string, { id: string; doc_type: string; sprint_number: number | null }[]>;
  migracao_pendente: boolean;
}

export interface EventoInput {
  titulo: string;
  tipo: TipoEvento;
  data: string;
  hora?: string | null;
  link?: string | null;
  descricao?: string | null;
}

async function _jsonOuErro<T>(res: Response, padrao: string): Promise<T> {
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(typeof err.detail === "string" ? err.detail : padrao);
  }
  return res.json();
}

export async function getCronograma(projectId: string, de?: string, ate?: string): Promise<Cronograma> {
  const q = new URLSearchParams();
  if (de) q.set("de", de);
  if (ate) q.set("ate", ate);
  const res = await apiFetch(`${API}/projects/${projectId}/cronograma${q.size ? `?${q}` : ""}`);
  return _jsonOuErro(res, "Erro ao carregar o cronograma");
}

export async function criarEvento(projectId: string, input: EventoInput): Promise<EventoProjeto> {
  const res = await apiFetch(`${API}/projects/${projectId}/eventos`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(input),
  });
  return _jsonOuErro(res, "Erro ao criar evento");
}

export async function editarEvento(id: string, input: Partial<EventoInput>): Promise<EventoProjeto> {
  const res = await apiFetch(`${API}/eventos/${id}`, {
    method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify(input),
  });
  return _jsonOuErro(res, "Erro ao editar evento");
}

export async function apagarEvento(id: string): Promise<void> {
  const res = await apiFetch(`${API}/eventos/${id}`, { method: "DELETE" });
  if (!res.ok) throw new Error("Erro ao apagar evento");
}

export async function editarIdentidadeSprint(
  sprintId: string, input: { nome?: string | null; objetivo?: string | null },
): Promise<{ id: string; nome: string | null; objetivo: string | null }> {
  const res = await apiFetch(`${API}/sprints/${sprintId}/identidade`, {
    method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify(input),
  });
  return _jsonOuErro(res, "Erro ao salvar a sprint");
}
```

Se já existir em `api.ts` um helper equivalente a `_jsonOuErro`, use o existente e não crie outro (procure com `grep -n "detail ??" app/lib/api.ts`).

- [ ] **Step 2:** `cd docudata-frontend && npx tsc --noEmit -p .` → sem erros
- [ ] **Step 3: Commit** `git commit -m "feat(cronograma): cliente da API do cronograma"`

---

### Task 5: Constantes visuais e modal de evento

**Files:**
- Create: `docudata-frontend/app/components/cronograma/visual.ts`
- Create: `docudata-frontend/app/components/cronograma/EventoModal.tsx`

**Interfaces:**
- Produces:
  - `TIPOS: {value: TipoEvento; label: string; cor: string; fundo: string}[]`
  - `corDoTipo(t: TipoEvento): {cor, fundo}`
  - `fmtDia(iso: string): string`, que devolve "dd/mm"
  - `<EventoModal projectId evento? dataInicial? onClose onSalvo(ev) onApagado(id)/>`

- [ ] **Step 1: `visual.ts`**

```ts
import type { TipoEvento } from "../../lib/api";
import { ds } from "../../lib/ds";

export const TIPOS: { value: TipoEvento; label: string; cor: string; fundo: string }[] = [
  { value: "cliente", label: "Cliente", cor: ds.amber, fundo: ds.amberSoft },
  { value: "interna", label: "Interna", cor: "var(--ds-blue)", fundo: "rgb(var(--ds-blue-rgb) / 0.12)" },
  { value: "entrega", label: "Entrega", cor: ds.green, fundo: ds.greenSoft },
  { value: "marco", label: "Marco", cor: ds.violet, fundo: ds.violetSoft },
  { value: "feriado", label: "Feriado", cor: ds.muted, fundo: "rgb(var(--ds-fg-rgb) / 0.06)" },
];

export function corDoTipo(t: TipoEvento) {
  const achado = TIPOS.find((x) => x.value === t) ?? TIPOS[1];
  return { cor: achado.cor, fundo: achado.fundo };
}

/** "2026-12-09" → "09/12". */
export function fmtDia(iso: string): string {
  const [, m, d] = iso.slice(0, 10).split("-");
  return `${d}/${m}`;
}

/** "15:30:00" → "15:30"; null → "". */
export function fmtHora(h: string | null): string {
  return h ? h.slice(0, 5) : "";
}
```

- [ ] **Step 2: `EventoModal.tsx`**

```tsx
"use client";

import { useState } from "react";
import { apagarEvento, criarEvento, editarEvento, type EventoProjeto, type TipoEvento } from "../../lib/api";
import { Button, ErrorNotice, Field, Input, Modal, SegmentedControl, Textarea } from "../ds";
import { TIPOS, fmtHora } from "./visual";

interface Props {
  projectId: string;
  evento?: EventoProjeto | null;
  dataInicial?: string;
  onClose: () => void;
  onSalvo: (ev: EventoProjeto) => void;
  onApagado: (id: string) => void;
}

export default function EventoModal({ projectId, evento, dataInicial, onClose, onSalvo, onApagado }: Props) {
  const [titulo, setTitulo] = useState(evento?.titulo ?? "");
  const [tipo, setTipo] = useState<TipoEvento>(evento?.tipo ?? "cliente");
  const [data, setData] = useState(evento?.data ?? dataInicial ?? "");
  const [hora, setHora] = useState(fmtHora(evento?.hora ?? null));
  const [link, setLink] = useState(evento?.link ?? "");
  const [descricao, setDescricao] = useState(evento?.descricao ?? "");
  const [salvando, setSalvando] = useState(false);
  const [confirmarApagar, setConfirmarApagar] = useState(false);
  const [erro, setErro] = useState<string | null>(null);

  async function salvar() {
    if (!titulo.trim()) return setErro("Dê um título ao evento.");
    if (!data) return setErro("Escolha a data.");
    if (link.trim() && !/^https?:\/\//.test(link.trim())) return setErro("O link precisa começar com http:// ou https://.");
    setSalvando(true);
    setErro(null);
    const input = { titulo: titulo.trim(), tipo, data, hora: hora || null, link: link.trim() || null, descricao: descricao.trim() || null };
    try {
      onSalvo(evento ? await editarEvento(evento.id, input) : await criarEvento(projectId, input));
      onClose();
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Erro ao salvar o evento.");
    } finally {
      setSalvando(false);
    }
  }

  async function apagar() {
    if (!evento) return;
    setSalvando(true);
    try {
      await apagarEvento(evento.id);
      onApagado(evento.id);
      onClose();
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Erro ao apagar o evento.");
      setSalvando(false);
    }
  }

  return (
    <Modal
      title={evento ? "Editar evento" : "Novo evento"}
      onClose={onClose}
      width={520}
      footer={
        <>
          {evento && !confirmarApagar && (
            <Button variant="secondary" onClick={() => setConfirmarApagar(true)} disabled={salvando} style={{ marginRight: "auto" }}>Apagar</Button>
          )}
          {evento && confirmarApagar && (
            <span style={{ marginRight: "auto", display: "flex", gap: 8, alignItems: "center", fontSize: 13 }}>
              Apagar este evento?
              <Button variant="secondary" size="sm" onClick={apagar} disabled={salvando}>Sim, apagar</Button>
              <Button variant="ghost" size="sm" onClick={() => setConfirmarApagar(false)}>Não</Button>
            </span>
          )}
          <Button variant="secondary" onClick={onClose} disabled={salvando}>Cancelar</Button>
          <Button variant="primary" onClick={salvar} disabled={salvando}>{salvando ? "Salvando…" : "Salvar"}</Button>
        </>
      }
    >
      <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
        <Field label="Título" htmlFor="ev-titulo" required>
          <Input id="ev-titulo" value={titulo} onChange={(e) => setTitulo(e.target.value)} placeholder="Ex: Kickoff com o cliente" maxLength={200} />
        </Field>
        <SegmentedControl label="Tipo do evento" options={TIPOS.map(({ value, label }) => ({ value, label }))} value={tipo} onChange={setTipo} />
        <div style={{ display: "flex", gap: 12, flexWrap: "wrap" }}>
          <Field label="Data" htmlFor="ev-data" required>
            <Input id="ev-data" type="date" value={data} onChange={(e) => setData(e.target.value)} />
          </Field>
          <Field label="Hora" htmlFor="ev-hora" hint="opcional">
            <Input id="ev-hora" type="time" value={hora} onChange={(e) => setHora(e.target.value)} />
          </Field>
        </div>
        <Field label="Link da reunião" htmlFor="ev-link" hint="opcional">
          <Input id="ev-link" type="url" value={link} onChange={(e) => setLink(e.target.value)} placeholder="https://meet.google.com/…" />
        </Field>
        <Field label="Descrição" htmlFor="ev-desc" hint="opcional">
          <Textarea id="ev-desc" rows={3} value={descricao} onChange={(e) => setDescricao(e.target.value)} />
        </Field>
        {erro && <ErrorNotice>{erro}</ErrorNotice>}
      </div>
    </Modal>
  );
}
```

- [ ] **Step 3:** `npx tsc --noEmit -p .` → sem erros
- [ ] **Step 4: Commit** `git commit -m "feat(cronograma): modal de evento e cores por tipo"`

---

### Task 6: Visão "Etapas" (faixa das sprints, marcos e cards)

**Files:**
- Create: `docudata-frontend/app/components/cronograma/CronogramaEtapas.tsx`

**Interfaces:**
- Consumes: `Cronograma`, `CronogramaSprint`, `editarIdentidadeSprint` (Task 4); `corDoTipo`, `fmtDia` (Task 5)
- Produces: `<CronogramaEtapas dados={Cronograma} podeEditar={boolean} onEventoClick={(ev) => void} onSprintAtualizada={(id, nome, objetivo) => void} />`

**Layout (regras para seguir à risca):**
- **Régua:**
  - vai do menor `inicio` entre as sprints iniciadas e eventos até `max(hoje + 7 dias, maior data de evento)`;
  - cada dia tem largura `DIA = 44px`;
  - a faixa fica num contêiner com `overflowX: "auto"` e largura mínima `dias * DIA`.
- **Faixas das sprints:**
  - para as iniciadas, `left = (inicio - origem) * DIA` e `width = (fim - inicio + 1) * DIA`;
  - borda superior de 3px com a cor do status: verde para em andamento, `ds.muted` para concluída;
  - o rótulo é "Sprint N" mais o nome (se houver) e "dd/mm–dd/mm"; a sprint em aberto mostra "dd/mm–…";
  - as próximas sprints viram pílulas esmaecidas depois da última faixa, com largura de 3 dias cada e o rótulo "Sprint N · Próxima".
- **Linha de marcos:**
  - a linha horizontal fica a 150px do topo;
  - cada evento é um ponto de 14px, com borda na cor do tipo. Se `data <= hoje`, o fundo é preenchido com ✓; se não, é um anel vazio;
  - a etiqueta tem "dd/mm" e o título, alternando acima e abaixo da linha pelo índice: os pares vão para cima, os ímpares para baixo;
  - a etiqueta tem largura máxima de 140px e trunca o título com `title` mostrando o texto inteiro;
  - clicar no ponto ou na etiqueta chama `onEventoClick`.
- **Hoje e régua de dias:**
  - a linha tracejada vertical do HOJE leva o rótulo "HOJE" em `ds.amber`;
  - a régua de dias embaixo mostra o dia do mês e a inicial do dia da semana (D S T Q Q S S).
- **Grade de cards:**
  - `display: grid` com `gridTemplateColumns: "repeat(auto-fill, minmax(280px, 1fr))"`, que dá 1 coluna no celular;
  - borda superior na cor do status;
  - chip de status com `Chip`: "Concluída" neutral, "Em andamento" green, "Próxima" violet;
  - título "Sprint N" + datas;
  - nome e objetivo editáveis em linha quando `podeEditar` (detalhado no Step 2);
  - `ProgressBar` só se `progresso !== null`;
  - duas colunas, PLANEJADO e ACONTECEU (`SectionLabel`):
    - itens com "○ texto" e, quando houver, a data "· dd/mm";
    - itens com "✓ texto em dd/mm";
    - quando a lista está vazia, "Ainda não aconteceu" ou "Nada planejado".
- **Rodapé:** "Próximo marco: título · dd/mm" quando `dados.proximo_marco` existe.
- **Vazio** (sem sprint iniciada e sem evento): o `EmptyState` com "A linha do tempo começa quando a primeira sprint for iniciada ou o primeiro evento for cadastrado." Os cards "Próxima" continuam aparecendo.

- [ ] **Step 1: Implementar o componente seguindo o layout acima.** Funções puras internas:

```ts
const DIA = 44;
const umDia = 86_400_000;
const paraData = (iso: string) => new Date(`${iso.slice(0, 10)}T12:00:00`);
const diasEntre = (a: string, b: string) => Math.round((paraData(b).getTime() - paraData(a).getTime()) / umDia);
const somaDias = (iso: string, n: number) => new Date(paraData(iso).getTime() + n * umDia).toISOString().slice(0, 10);
```

- [ ] **Step 2: Edição em linha de nome e objetivo** (subcomponente `IdentidadeSprint`):
- **Em repouso:**
  - o nome aparece como texto (`ds.white`, 15px, 600);
  - o objetivo aparece em `ds.text2`; se ele for nulo, mostra `objetivo_sugerido` em itálico `ds.muted` com o prefixo "Sugestão: ".
- **Ativação:** clicar (ou Enter, quando o elemento é `button`) troca o texto por um `Input`.
- **Salvar e cancelar:**
  - blur ou Enter salvam com `editarIdentidadeSprint(sprint.id, {nome})` ou `{objetivo}`;
  - Esc cancela;
  - em caso de erro, o valor volta e aparece um aviso pequeno em `ds.red`.
- **Sem nome:** quando `podeEditar`, o placeholder do botão é "+ dar um nome".
- **Sem permissão:** quando `!podeEditar`, nada é clicável.

- [ ] **Step 3:** `npx tsc --noEmit -p .` → sem erros
- [ ] **Step 4: Commit** `git commit -m "feat(cronograma): visão Etapas (faixa das sprints, marcos e cards planejado x aconteceu)"`

---

### Task 7: Visão "Calendário" (grade do mês e gaveta do dia)

**Files:**
- Create: `docudata-frontend/app/components/cronograma/CronogramaCalendario.tsx`

**Interfaces:**
- Consumes:
  - `Cronograma`, `EventoProjeto` (Task 4);
  - `corDoTipo`, `fmtHora`, `TIPOS` (Task 5);
  - `Drawer`, `Button` do ds;
  - `docTypeLabel` de `app/lib/doc_types.ts`.
- Produces:
  ```
  <CronogramaCalendario dados={Cronograma} mes={string /* YYYY-MM */}
    onMudarMes={(m) => void} podeEditar={boolean}
    onNovoEvento={(data) => void} onEditarEvento={(ev) => void} />
  ```

**Regras:**
- **Cabeçalho:**
  - "‹" e "›" com `aria-label` "Mês anterior" e "Próximo mês", mais o botão "Hoje";
  - o mês por extenso com `toLocaleDateString("pt-BR", {month: "long", year: "numeric"})`;
  - a legenda dos tipos são bolinhas com as cores de `TIPOS`.
- **Grade:**
  - 7 colunas, de segunda a domingo (SEG TER QUA QUI SEX SÁB DOM);
  - linhas suficientes para cobrir o mês, com os dias de fora do mês esmaecidos (`opacity: 0.4`);
  - no celular (<640px), `gridTemplateColumns: "repeat(7, minmax(0,1fr))"` com fonte menor e sem os títulos dos eventos (só as bolinhas), para não haver rolagem horizontal. Use `useEffect` + `matchMedia("(max-width: 640px)")`.
- **Célula** (um `button`):
  - borda `ds.border`, e o dia de hoje com borda `ds.green`;
  - o número do dia;
  - o chip "Sprint N" no primeiro dia da faixa: a sprint que tem `inicio === dia`;
  - até 3 eventos com "hh:mm título" (fundo na cor do tipo) e "+N" se houver mais;
  - embaixo, o ícone 📄 com a contagem quando `docs_por_dia[dia]` existe;
  - feriado deixa a célula com um fundo hachurado: `repeating-linear-gradient(45deg, transparent 0 6px, rgb(var(--ds-fg-rgb) / 0.04) 6px 12px)`;
  - o `aria-label` é "dd de mês, N eventos".
- **Clique no dia:** abre o `Drawer` com o título "dd/mm · dia da semana".
  - o header mostra "Sprint N" quando algum evento do dia tem `sprint_numero` ou quando o dia está dentro de uma faixa (calculado no cliente com `inicio`, `fim` e `em_aberto` das sprints);
  - seção EVENTOS: cada evento com hora, título, chip do tipo, link "Abrir reunião ↗" (`target=_blank rel=noreferrer`) e descrição. Para a gestão, o botão "Editar" chama `onEditarEvento(ev)` e fecha a gaveta;
  - seção DOCUMENTOS DO DIA: itens `docTypeLabel(doc_type)` + "Sprint N";
  - para a gestão, o rodapé tem "+ Evento neste dia", que chama `onNovoEvento(dia)` e fecha a gaveta;
  - com o dia vazio, a gaveta mostra "Nada neste dia."
- **Mudança de mês:** chama `onMudarMes`. O pai recarrega com `de` e `ate` do novo mês, para `docs_por_dia` vir certo.

- [ ] **Step 1: Implementar seguindo as regras acima.** A grade sai de:

```ts
function diasDaGrade(mes: string): string[] {
  const [a, m] = mes.split("-").map(Number);
  const primeiro = new Date(a, m - 1, 1, 12);
  const deslocamento = (primeiro.getDay() + 6) % 7; // segunda = 0
  const inicio = new Date(primeiro.getTime() - deslocamento * 86_400_000);
  const ultimo = new Date(a, m, 0, 12);
  const total = Math.ceil((deslocamento + ultimo.getDate()) / 7) * 7;
  return Array.from({ length: total }, (_, i) => new Date(inicio.getTime() + i * 86_400_000).toISOString().slice(0, 10));
}
```

- [ ] **Step 2:** `npx tsc --noEmit -p .` → sem erros
- [ ] **Step 3: Commit** `git commit -m "feat(cronograma): visão Calendário (grade do mês e gaveta do dia)"`

---

### Task 8: Aba Cronograma na página do projeto e próximo marco na Visão geral

**Files:**
- Create: `docudata-frontend/app/components/cronograma/CronogramaTab.tsx`
- Create: `docudata-frontend/app/components/cronograma/ProximoMarco.tsx`
- Modify: `docudata-frontend/app/[subarea]/projects/[id]/page.tsx`. Pontos de mudança:
  - `TabId` (~145) e `OPERACIONAL_TABS` (~146);
  - `validas` (~1040);
  - a lista de `Tabs` (~1574);
  - os blocos `activeTab === ...` (~1725).
- Test: `docudata-frontend/tests/cronograma.test.mjs`

**Interfaces:**
- Consumes: as Tasks 4 a 7
- Produces:
  - `<CronogramaTab projectId podeEditar />`;
  - `<ProximoMarco projectId onVer={() => void} />`.

- [ ] **Step 1: Escrever o teste que falha (`tests/cronograma.test.mjs`)**

```js
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const ler = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");

test("aba Cronograma existe só fora do PTA, e operacional também vê", () => {
  const p = ler("app/[subarea]/projects/[id]/page.tsx");
  assert.ok(p.includes('"cronograma"'));
  assert.ok(p.includes('label: "Cronograma"'));
  assert.ok(/project\?\.subarea !== "pta"/.test(p));
  assert.ok(/OPERACIONAL_TABS = new Set<string>\(\[[^\]]*"cronograma"/.test(p));
});

test("cronograma tem as duas visões, + Evento só para a gestão e lembra a visão", () => {
  const t = ler("app/components/cronograma/CronogramaTab.tsx");
  for (const s of ['"Etapas"', '"Calendário"', "+ Evento", "podeEditar &&", "localStorage", "try {", "migracao_pendente", "Tentar de novo"])
    assert.ok(t.includes(s), s);
});

test("etapas mostram planejado x aconteceu e o hoje; calendário tem gaveta do dia", () => {
  const e = ler("app/components/cronograma/CronogramaEtapas.tsx");
  for (const s of ["PLANEJADO", "ACONTECEU", "Ainda não aconteceu", "HOJE", "overflowX", "Próxima"]) assert.ok(e.includes(s), s);
  const c = ler("app/components/cronograma/CronogramaCalendario.tsx");
  for (const s of ["Drawer", "Mês anterior", "Próximo mês", "Nada neste dia.", "+ Evento neste dia", "docs_por_dia"]) assert.ok(c.includes(s), s);
});

test("modal de evento valida e apaga com confirmação em linha, sem window.confirm", () => {
  const m = ler("app/components/cronograma/EventoModal.tsx");
  assert.ok(m.includes("Apagar este evento?") && !m.includes("window.confirm") && !m.includes("confirm("));
  assert.ok(m.includes("https?:"));
});

test("visão geral mostra o próximo marco", () => {
  assert.ok(ler("app/components/cronograma/ProximoMarco.tsx").includes("Ver cronograma"));
  assert.ok(ler("app/[subarea]/projects/[id]/page.tsx").includes("<ProximoMarco"));
});
```

Run: `cd docudata-frontend && npm test` → FAIL nos testes novos

- [ ] **Step 2: `CronogramaTab.tsx`**

```tsx
"use client";

import { useCallback, useEffect, useState } from "react";
import { getCronograma, type Cronograma, type EventoProjeto } from "../../lib/api";
import { ds } from "../../lib/ds";
import { Button, ErrorNotice, SegmentedControl } from "../ds";
import CronogramaCalendario from "./CronogramaCalendario";
import CronogramaEtapas from "./CronogramaEtapas";
import EventoModal from "./EventoModal";

type Visao = "etapas" | "calendario";
const VISOES: { value: Visao; label: string }[] = [
  { value: "etapas", label: "Etapas" },
  { value: "calendario", label: "Calendário" },
];
const CHAVE_VISAO = "docudata.cronograma.visao";

function limitesDoMes(mes: string): { de: string; ate: string } {
  const [a, m] = mes.split("-").map(Number);
  const ultimo = new Date(a, m, 0).getDate();
  return { de: `${mes}-01`, ate: `${mes}-${String(ultimo).padStart(2, "0")}` };
}

export default function CronogramaTab({ projectId, podeEditar }: { projectId: string; podeEditar: boolean }) {
  const [visao, setVisao] = useState<Visao>(() => {
    try {
      return (localStorage.getItem(CHAVE_VISAO) as Visao) === "calendario" ? "calendario" : "etapas";
    } catch {
      return "etapas";
    }
  });
  const [mes, setMes] = useState(() => new Date().toISOString().slice(0, 7));
  const [dados, setDados] = useState<Cronograma | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [modal, setModal] = useState<{ evento?: EventoProjeto; data?: string } | null>(null);

  const carregar = useCallback(async () => {
    setErro(null);
    try {
      const { de, ate } = limitesDoMes(mes);
      setDados(await getCronograma(projectId, de, ate));
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Erro ao carregar o cronograma.");
    }
  }, [projectId, mes]);

  useEffect(() => { carregar(); }, [carregar]);

  function trocarVisao(v: Visao) {
    setVisao(v);
    try { localStorage.setItem(CHAVE_VISAO, v); } catch { /* sem storage: só não lembra */ }
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12, flexWrap: "wrap" }}>
        <SegmentedControl label="Visão do cronograma" options={VISOES} value={visao} onChange={trocarVisao} />
        {podeEditar && <Button variant="primary" onClick={() => setModal({})}>+ Evento</Button>}
      </div>

      {dados?.migracao_pendente && podeEditar && (
        <ErrorNotice>Os eventos ainda não estão ativos neste ambiente: falta aplicar a migração v26 no banco.</ErrorNotice>
      )}

      {erro && (
        <div style={{ display: "flex", gap: 12, alignItems: "center" }}>
          <ErrorNotice>{erro}</ErrorNotice>
          <Button variant="secondary" onClick={carregar}>Tentar de novo</Button>
        </div>
      )}

      {!dados && !erro && (
        <div aria-busy="true" style={{ height: 320, borderRadius: 14, background: "rgb(var(--ds-fg-rgb) / 0.04)" }} />
      )}

      {dados && visao === "etapas" && (
        <CronogramaEtapas
          dados={dados}
          podeEditar={podeEditar}
          onEventoClick={(ev) => podeEditar && setModal({ evento: ev })}
          onSprintAtualizada={(id, nome, objetivo) =>
            setDados((d) => d && { ...d, sprints: d.sprints.map((s) => (s.id === id ? { ...s, nome, objetivo } : s)) })}
        />
      )}
      {dados && visao === "calendario" && (
        <CronogramaCalendario
          dados={dados}
          mes={mes}
          onMudarMes={setMes}
          podeEditar={podeEditar}
          onNovoEvento={(data) => setModal({ data })}
          onEditarEvento={(ev) => setModal({ evento: ev })}
        />
      )}

      {modal && (
        <EventoModal
          projectId={projectId}
          evento={modal.evento}
          dataInicial={modal.data}
          onClose={() => setModal(null)}
          onSalvo={carregar}
          onApagado={carregar}
        />
      )}
      <span style={{ display: "none", color: ds.muted }} />
    </div>
  );
}
```

O `<span style={{display:"none"}} />` final existe só para não deixar `ds` sem uso. **Apague o span e o import de `ds`** se nada mais usar `ds` no arquivo.

Sobre o `useState(() => localStorage...)`: em SSR, `localStorage` não existe. O try/catch cobre o caso e cai em "etapas". Se aparecer um aviso de hidratação, troque por `useEffect`, que lê depois de montar.

- [ ] **Step 3: `ProximoMarco.tsx`**

```tsx
"use client";

import { useEffect, useState } from "react";
import { getCronograma, type Cronograma } from "../../lib/api";
import { cardStyle, ds } from "../../lib/ds";
import { corDoTipo, fmtDia } from "./visual";

/** Linha fina na Visão geral: o próximo marco e um atalho para a aba Cronograma. Some quando não há marco. */
export default function ProximoMarco({ projectId, onVer }: { projectId: string; onVer: () => void }) {
  const [marco, setMarco] = useState<Cronograma["proximo_marco"]>(null);

  useEffect(() => {
    getCronograma(projectId).then((c) => setMarco(c.proximo_marco)).catch(() => setMarco(null));
  }, [projectId]);

  if (!marco) return null;
  const quando = marco.dias === 0 ? "hoje" : marco.dias === 1 ? "amanhã" : `em ${marco.dias} dias`;
  return (
    <div style={{ ...cardStyle, boxShadow: "none", display: "flex", alignItems: "center", gap: 12, padding: "12px 18px", flexWrap: "wrap", marginBottom: 16 }}>
      <span aria-hidden style={{ width: 10, height: 10, borderRadius: 99, background: corDoTipo(marco.tipo).cor }} />
      <span style={{ fontSize: 14, color: ds.text2 }}>
        Próximo marco: <strong style={{ color: ds.white }}>{marco.titulo}</strong> · {fmtDia(marco.data)} · {quando}
      </span>
      <button type="button" className="ds-text-btn" onClick={onVer} style={{ marginLeft: "auto", background: "none", border: "none", color: ds.green, fontWeight: 600, cursor: "pointer" }}>
        Ver cronograma →
      </button>
    </div>
  );
}
```

- [ ] **Step 4: Ligar na página do projeto (`page.tsx`)**
1. `type TabId = ... | "cronograma" | ...` e `"cronograma"` dentro de `validas`.
2. `const OPERACIONAL_TABS = new Set<string>(["sprints", "cronograma", "tasks", "tecnologias", "documentos"]);`
3. Na lista de `Tabs`, depois de `{ id: "painel", label: "Visão geral" },`:
   `...(project?.subarea !== "pta" ? [{ id: "cronograma", label: "Cronograma" }] : []),`
4. Imports dinâmicos, no mesmo padrão dos outros modais:
   ```tsx
   const CronogramaTab = dynamic(() => import("../../../components/cronograma/CronogramaTab"), { loading: semPlaceholder });
   import ProximoMarco from "../../../components/cronograma/ProximoMarco";
   ```
5. Depois do bloco `{activeTab === "painel" && project && (...)}`:
   ```tsx
   {activeTab === "cronograma" && project && project.subarea !== "pta" && (
     <CronogramaTab projectId={id} podeEditar={cargo !== "operacional"} />
   )}
   ```
6. Dentro do bloco do painel, antes de `<PainelTab`, envolva os dois num fragment:
   ```tsx
   {project.subarea !== "pta" && <ProximoMarco projectId={id} onVer={() => setActiveTab("cronograma")} />}
   ```
7. Se a página sincroniza `activeTab` com `?tab=` na URL, confira que `cronograma` também é aceito (é o item 1). Em PTA, um `?tab=cronograma` deve cair em `sprints`: no efeito da linha ~1040, ignore `"cronograma"` quando `project?.subarea === "pta"`.

- [ ] **Step 5: Rodar**

`cd docudata-frontend && npx tsc --noEmit -p . && npm test` → 0 erros e todos os testes passam.

- [ ] **Step 6: Commit**

```bash
git add docudata-frontend/app/components/cronograma docudata-frontend/app/[subarea]/projects/[id]/page.tsx docudata-frontend/tests/cronograma.test.mjs
git commit -m "feat(cronograma): aba Cronograma (etapas + calendário) e próximo marco na visão geral; fora do PTA"
```

---

## Verificação final (Etapa 12 do feature-flow-lean)

- [ ] Backend: a suíte inteira passa.
- [ ] Frontend: `tsc` limpo e `npm test` verde.
- [ ] **Navegador (dev local ou produção depois do deploy):**
  - **Projeto de Produto:**
    - a aba Cronograma aparece;
    - "+ Evento" cria, edita e apaga, e a Etapas e o Calendário refletem a mudança;
    - nome e objetivo da sprint salvam em linha;
    - a gaveta do dia lista os documentos;
    - no celular, a página não tem rolagem horizontal.
  - **Projeto PTA:** a aba não aparece.
  - **Operacional:** vê a aba, mas sem "+ Evento" e sem edição.
- [ ] Avisar o usuário: **migração v26 manual**. Mandar o SQL descomentado.
- [ ] Atualizar a memória do projeto e o `.planning/feature-flow-state.md`.
