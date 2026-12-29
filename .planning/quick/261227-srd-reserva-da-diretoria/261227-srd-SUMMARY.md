---
quick_id: 261227-srd
status: complete
date: 2026-12-27
branch: feat/salas-reserva-diretoria
migration: nenhuma
---

# Reserva direta da CTO e da COO, e e-mail da resposta

Implementado por Sonnet 5.6, revisado por Opus 5.6.

## Entregue
- **Resposta da diretoria:** e-mail só para quem pediu e quem respondeu. O gerente que encaminhou não recebe mais.
- **Reservar sala** para CTO e COO: já nasce aprovada, sem projeto, urgência nem regra dos 3 dias; vale uma sala, uma reserva; entra no Google Calendar; um e-mail só, para quem reservou; pode ser cancelada antes de começar.

## Verificado
- 18 conferências no banco local, inclusive reserva direta e aprovação disputando a mesma sala ao mesmo tempo.
- Telas da CTO em 375 px (claro) e da COO em 1280 px (escuro), sem rolagem lateral.

## Limites
- E-mail e Google conferidos com simulação; falta celular de verdade.
- Owner que aprova o próprio pedido também aparece como reserva direta no cartão.
