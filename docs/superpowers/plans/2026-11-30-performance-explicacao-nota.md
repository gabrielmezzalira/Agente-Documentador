# Explicação da nota na Performance — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Na tela Performance, clicar no card de uma pessoa expande, dentro do próprio card, a conta que gerou a nota: cada dimensão com seus insumos e peso, o bônus com o teto, e cada task que deu ou tirou ponto em cada sprint da janela.

**Architecture:** A conta (dimensões, pesos efetivos, bônus) é montada dentro de `_calcular_janela`, no mesmo passo que gera a nota, e vai junto na resposta de `GET /performance` (campo `explicacao`). Assim a explicação nunca diverge do número exibido. As tasks vêm sob demanda de um endpoint novo, `GET /performance/{projeto_id}/tasks`, lido quando o card expande. Esse endpoint parte do extrato (`pontuacao_eventos`) e mostra, por sprint, a diferença entre o extrato e o snapshot quando a Entrega viva mudou depois do fechamento.

**Tech Stack:** FastAPI + supabase-py (backend), Next.js 15 + estilos inline com `lib/ds.ts` (frontend), pytest com MagicMock, `node --test` + `tsc` no front.

**Spec:** decisão do usuário em 2026-11-30: "quero ver exatamente de onde veio cada ponto da pessoa, o ponto que ganhou e perdeu, cada task que deu ponto, como o DocuData chegou na pontuação final", com o detalhe expandindo no próprio card.

## Global Constraints

- Tela restrita a Líder/Owner (`require_role("lider")`), igual a `GET /performance`.
- Dimensão sem dado aparece como "sem dado" e não entra na média. O peso dela é redistribuído, e o texto precisa dizer isso.
- Números em pt-BR, até 2 casas (`toLocaleString("pt-BR", { maximumFractionDigits: 2 })`).
- Não mudar nenhuma regra de cálculo. É só leitura da conta existente.

---

### Task 1: Explicação da conta junto com a nota (backend)

**Files:**
- Modify: `docudata-backend/services/performance.py` (`_calcular_janela` e helpers)
- Modify: `docudata-backend/models/schemas.py` (`PerformanceOperacionalResponse`)
- Test: `docudata-backend/tests/test_performance_explicacao.py`

**Interfaces:**
- Produces: cada item de ranking ganha `explicacao: dict` com
  `{"dimensoes": [{"key", "valor", "peso", "peso_efetivo", "contribuicao", "detalhe"}], "base", "bonus": {"pontos_extra", "pontos_inovacao", "fator_inovacao", "bruto", "teto", "aplicado"}, "score_final", "limitado_a_100": bool, "sprints": int}`; e `operacional_ids: list[str]` no item (para o endpoint da Task 2).

- [ ] Teste: para linhas conhecidas, `sum(contribuicao) == base`, `base + bonus.aplicado` (limitado a 100) `== score_final`, peso efetivo redistribuído quando falta dimensão, e os detalhes de cada dimensão (concluídos/penalizados/alocados, notas do gerente, reaberturas/tasks e commit, bloqueios e pergunta 3).
- [ ] Implementar `_detalhe_*` ao lado de cada `_*_por_projeto`, reaproveitando as mesmas somas, e `_explicar` em `_calcular_janela`.
- [ ] Schema: `explicacao: Optional[dict] = None`, `operacional_ids: list[str] = []`.
- [ ] Rodar `tests/test_performance_*.py` e commitar.

### Task 2: Tasks da janela por sprint (backend)

**Files:**
- Create: `docudata-backend/services/performance_tasks.py`
- Modify: `docudata-backend/routers/performance.py`
- Test: `docudata-backend/tests/test_performance_tasks.py`

**Interfaces:**
- Consumes: `operacional_ids` da Task 1.
- Produces: `GET /performance/{projeto_id}/tasks?operacional_ids=a,b&janela=sprint|quinzenal|mensal` →
  `{"sprints": [{"sprint_id", "numero", "concluidos", "alocados", "penalizados", "itens": [{"task_id", "titulo", "tipo", "pontos", "descricao"}], "pendentes": [{"task_id", "titulo", "pontos"}], "ajuste_concluidos": float}]}`

- [ ] Teste: agrupa eventos por sprint na ordem da janela; junta o título da task; lista as pendentes (tasks da sprint com o operacional, fora de `concluida`, não extra); `ajuste_concluidos = snapshot.concluidos − soma(entrega_concluida)`; rejeita `operacional_ids` de outro projeto (403).
- [ ] Implementar e registrar a rota com `require_role("lider")`.
- [ ] Rodar os testes e commitar.

### Task 3: Card expansível na Performance (frontend)

**Files:**
- Modify: `docudata-frontend/app/lib/api.ts` (tipos + `getPerformanceTasks`)
- Create: `docudata-frontend/app/components/performance/ExplicacaoNota.tsx`
- Modify: `docudata-frontend/app/performance/page.tsx`

- [ ] O card vira um botão (`aria-expanded`, `aria-controls`), com teclado e foco visível. Abrir não recolhe os outros.
- [ ] O detalhe mostra: a linha da conta (`base X + bônus Y = nota`), uma tabela das 4 dimensões (valor × peso efetivo = contribuição, e a frase do insumo), o bônus com o teto, e as sprints com as tasks (+pts verde, −pts vermelho, reabertura neutra, pendentes como "não entregue") e a linha de ajuste quando houver.
- [ ] As tasks carregam sob demanda, com estados de carregando, erro e vazio. Trocar a janela recarrega o que estiver aberto.
- [ ] Rodar `npx tsc --noEmit` e `npm test`, e commitar.

### Task 4: Verificação

- [ ] Suíte completa do backend, `tsc` e `npm test` no front.
- [ ] Conferir na tela, com dado real, que a conta bate com a nota exibida.
