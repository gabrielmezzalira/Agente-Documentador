---
quick_id: 261227-dsh
status: complete
date: 2026-12-27
branch: feat/dashboards-filtros
migration: nenhuma
---

# Melhorias nos dashboards que já existem

Implementado por Sonnet 5.6 (backend e frontend em paralelo), revisado por Opus 5.6.

## Entregue
- **Performance:** Todos, Tech e Produto ao lado de CITi/PTA; filtros por projeto, gerente e operacional sem mudar a posição de ninguém; evolução da nota ao clicar no nome; visão da nota recolhida, com Explicar.
- **Avaliações:** os mesmos filtros de subárea; filtros por projeto, sprint, avaliador e operacional; sprint mais recente aberta e as outras recolhidas; no celular cada avaliação vira um bloco, sem rolagem lateral.
- **Acompanhamento:** Todos (Tech e Produto, nunca o PTA), que passa a ser a abertura da tela; aba Por operacional; aba Time com feito, previsto e as tasks de cada pessoa.
- Rota nova `GET /acompanhamento/operacionais`. Nenhum cálculo de nota, SPI, status ou piso mudou.

## Corrigido na revisão
- Rótulos do gráfico de evolução se encostariam no celular com muitas sprints.
- Quatro filtros de Avaliações em uma linha só no computador; alvos de toque de 44 px.
- Bíblia ainda dizia que Avaliações e Performance eram só de Líder e Owner.

## Verificado
- Banco local: a soma das pessoas fecha com o total de cada um dos 7 projetos (pontos e tasks), na aba nova e na aba Time.
- Acessos: 537 leituras com CTO, COO e Operações sem vazamento; PTA e gerente recebem 403.
- Telas com líder e COO em 1280 px, CTO e Operações em 375 px, temas claro e escuro.

## Limites
- Conferido com dados fictícios; falta um celular de verdade.
- Travada sem responsável não aparece em nenhuma pessoa na aba Por operacional.
- Se o filtro de gerente esconder o primeiro projeto da pessoa, o filtro por operacional pode voltar para Todos.
