---
quick_id: 261226-agd
description: Aba Agenda semanal nos projetos de Tech e PTA
date: 2026-12-26
---

# Aba Agenda em Tech e PTA

## Decisões do usuário (2026-12-26)

- Primeira entrega só nos projetos, com eventos criados à mão. O Meu backlog vem depois.
- Tasks de Tech e PTA não terão prazo; a agenda mostra só eventos.
- Só a gestão cria, edita e apaga; todo o time do projeto vê.
- Google Calendar (entrega futura): evento "Particular" aparece só como "Ocupado", e a tela avisa o
  que os colegas verão antes de a pessoa conectar a conta.

## Decisões técnicas

- Mesma tabela `produto_eventos` (v30), sem migração: o evento é do projeto e segue com ele.
- Rotas próprias em `/agenda`; as de `/produto` não mudam de endereço.
- A semana não depende das datas do contrato. Sábado e domingo só aparecem quando têm evento.

## Tarefas

1. Backend: modelos de evento compartilhados, rotas e testes de acesso.
2. Frontend: peças da semana separadas da agenda de Produto e aba nova.
3. Ponta a ponta no Supabase local.
