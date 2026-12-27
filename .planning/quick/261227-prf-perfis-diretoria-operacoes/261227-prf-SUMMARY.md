---
quick_id: 261227-prf
status: complete
date: 2026-12-27
branch: feat/perfis-diretoria-operacoes
migration: v40
---

# Perfis de CTO, COO e Operações

Implementado por Sonnet 5.6 (backend e frontend em paralelo), revisado por Opus 5.6.

## Entregue
- Cargos `cto`, `coo` e `operacoes`, só leitura nos projetos e sem PTA. A trava de escrita é central (`get_current_pessoa`).
- Aba Operações (COO e Owner): buscar pessoa, colocar, liberar projetos de Tech e Produto, tirar.
- Troca de cargo vale ao recarregar a página.
- Tabela `operacoes_projetos` (v40), aplicada só no banco local.

## Corrigido na revisão
- Operações não abria o histórico da meta que o Acompanhamento mostra (403).
- Operações não via o Escopo, necessário para entender o negócio do projeto.
- Quem não tem Configurações consultava o GitHub e recebia 403 no console.
- Textos da aba Operações e da permissão do Google.

## Verificado
- Servidor real local: rotas de leitura com projeto próprio, alheio e PTA (534 chamadas) e 150 rotas de escrita (450 chamadas) com os três cargos. Nada do PTA nem de projeto não liberado; só passaram escritas pessoais e a aba Operações da COO.
- Telas em 1280 e 375 px com os três cargos: nenhuma escrita, nenhum erro inesperado, sem rolagem lateral.
- Fluxo da COO por toque em 375 px: buscar, colocar, liberar, a pessoa ver, tirar.
- Líder, gerente e operacional: abas e botões de edição mantidos.

## Fica para depois
- Médias da subárea e estatísticas gerais do Classificador somam projetos fora do alcance, sem nomes.
- Gerente que muda para um cargo novo continua vinculado ao projeto e pode receber e-mails dele.
- Aviso de estilo do React em `Tabs.tsx`, só em desenvolvimento e anterior a esta entrega.
- Aparelho real; pergunta 21 a Gabriel; v40 em produção.
