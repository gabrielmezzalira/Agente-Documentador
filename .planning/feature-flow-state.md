# Feature Flow State
feature: "Rebranding visual do frontend a partir do protótipo docudata-prototipo-v4 (Downloads), tela por tela"
modo: "UI-ONLY"
tier: "COMPLEXA"
stack: "Next.js 15 / React 19 (estilos inline + lib/ds.ts + globals.css com variáveis de tema)"
etapa: 11
etapa_nome: "Verificação final (depende da conferência visual do usuário)"
gates_reusados: ["design-system", "knowledge-graph"]
last_saved: "2026-11-29T16:36:53Z"
status: "em_progresso"
regra: "NUNCA commitar nem dar push (tudo fica como mudança local)"

## Concluído
- [x] Tokens de tema claro/escuro (variáveis CSS), shell (sidebar, topbar, ⌘K), logo CITi
- [x] Componentes ds (Button, Chip, Card, Tabs, Drawer novo), Projetos (lista + cabeçalho + abas), Visão geral (prazo×escopo com medidor, SPI, atenção)
- [x] Acompanhamento (tabela + drawer Resumo/Tasks/Time), Classificador em abas, Pessoas com filtro, Avaliações (heat cells), Configurações, Documentos
- [x] Modal de visualização da task com grade de metadados; cores fixas corrigidas para o tema claro
- [x] Performance: cliente Supabase único, consultas em paralelo, handlers síncronos, cache de GET no front

## Pendente
- [ ] Conferência visual do usuário nos dois temas (principalmente o claro) e ajustes
- [ ] Corpo de Meu backlog e do modal de edição da task, se o usuário quiser fiel ao protótipo
- [ ] Bíblia/guia: documentar regra de gerente por projeto e novidades
