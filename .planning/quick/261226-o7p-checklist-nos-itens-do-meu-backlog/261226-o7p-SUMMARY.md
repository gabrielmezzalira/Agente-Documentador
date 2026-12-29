---
quick_id: 261226-o7p
status: complete
date: 2026-12-26
commits: [6c1be16, 5cd0aba]
---

# Checklist nos itens do Meu backlog

Cada item do Meu backlog tem um checklist: dá para montar na criação ou na edição e marcar
direto no card, que mostra o progresso.

## Antes do deploy

Rodar a v32 de `docudata-backend/supabase_schema.sql` no Supabase. Sem ela o backlog continua
funcionando e só salvar checklist responde 503.

## Verificação

- Backend: 1864 testes passam. Frontend: 123 testes e build passam (cópia com LF, como no CI).
- Num Supabase local: API antes e depois da v32; na tela, criar, marcar em sequência rápida,
  editar, remover, arrastar para Concluído e recusa do servidor.

## Decisões

- Checklist incompleto não impede concluir o item (nas tasks de projeto impede).
- Item concluído mostra só o progresso, sem os passos.
- Executado sem os subagentes de planejamento e execução do `/gsd-quick`.

## Achados fora do escopo (nada foi alterado)

- `supabase_schema.sql` não roda num banco vazio: altera `pontuacao_eventos` antes de criá-la.
- Faltam no arquivo `projects.gerente_email` e a tabela `sprint_notifications`, usadas pelo código.
- `routers/boletins.py` ordena `revisoes_diarias` por `criado_em`; no schema a coluna é `created_at`.
