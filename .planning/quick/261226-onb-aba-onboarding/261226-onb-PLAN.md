---
quick_id: 261226-onb
description: Aba Onboarding com os links que vêm de Produto
date: 2026-12-26
---

# Aba Onboarding

Tech precisa entender o projeto que recebe de Produto. Hoje os links ficam só na tela de Produto e
somem quando o projeto muda de subárea, porque as rotas `/produto` respondem 404 fora dela.

## Decisões

- Mesma tabela `produto_links`: o link é do projeto e segue com ele, sem cópia.
- PRD entra como link. A v33 só amplia os tipos aceitos.
- Rotas próprias em `/onboarding`, válidas em qualquer subárea; as de `/produto` não mudam.
- Aba em Tech e PTA. Em Produto, o cadastro continua no cabeçalho.

## Tarefas

1. Backend: v33, serviço de links compartilhado, rotas e testes de acesso.
2. Frontend: tipos, aba e novos tipos no cabeçalho de Produto.
3. Ponta a ponta no Supabase local, antes e depois da v33.
