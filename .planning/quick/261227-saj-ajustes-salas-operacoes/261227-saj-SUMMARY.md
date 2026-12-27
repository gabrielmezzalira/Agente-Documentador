---
quick_id: 261227-saj
status: complete
date: 2026-12-27
branch: feat/salas-ajustes
migration: v42 (pendente em produção, depois da v41)
---

# Ajustes de salas, Operações e gráfico de evolução

Implementado por Sonnet 5.6 (backend e frontend em paralelo), revisado por Opus 5.6.

## Entregue
- **Projeto opcional** no pedido de sala; sem projeto, vai direto para CTO ou COO.
- **Uma sala, uma reserva:** garantido pelo banco (v42). Saiu o "Reservar mesmo assim".
- **Cancelamento** por quem pediu, com confirmação; libera a sala e tira o compromisso do Google Calendar.
- **E-mails novos:** confirmação a quem respondeu na diretoria e ao gerente que encaminhou; aviso de cancelamento.
- **Operações:** "Tirar de Operações" em vermelho, com a pergunta antes de tirar.
- **Evolução da nota** em gráfico de barras.
- Cargos conferidos, sem mudança: Owner atribui todos; Operações também pela COO.

## Corrigido na revisão
- Barras mais altas e agrupadas em tela larga.
- Ao cancelar uma reserva que estava na agenda, a tela orienta a apagar por lá se ela continuar.

## Verificado
- v42 no banco local: recusada inteira quando há choque, sem efeito na segunda vez, rollback e reaplicação.
- 20 conferências do fluxo, com duas aprovações simultâneas da mesma sala: só uma vale.
- O erro real do banco chega com o código 23P01, tratado como sala ocupada.
- Telas em 375 e 1280 px, temas claro e escuro, sem rolagem lateral; gráfico com 14 sprints.

## Limites
- E-mail e Google conferidos com simulação; falta celular de verdade.
- Reserva aprovada antes da v42 não sai da agenda ao cancelar.
