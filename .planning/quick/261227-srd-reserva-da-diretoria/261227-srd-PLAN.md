---
quick_id: 261227-srd
branch: feat/salas-reserva-diretoria
migration: nenhuma
implementa: Sonnet 5.6
revisa: Opus 5.6
---

# Reserva direta da CTO e da COO, e e-mail da resposta

## Regras
1. **Resposta da diretoria** (aprovar ou recusar): e-mail só para quem pediu e para quem respondeu. O gerente que encaminhou deixa de receber essa confirmação. Os outros e-mails, inclusive os do cancelamento, não mudam.
2. **CTO e COO marcam uma sala para si**, direto: nasce aprovada, sem etapa de resposta. Só esses dois cargos; Owner, líder, gerente e operacional seguem pelo pedido.
3. Campos: título, sala, dia, início, fim e motivo opcional. Sem projeto, sem horário alternativo, sem urgência e sem regra dos 3 dias (quem reserva é quem aprova). Mais de 3 horas só avisa. Horário no passado, fim fora do dia ou antes do início: 422, como no pedido.
4. Uma sala, uma reserva vale igual: choque → 409 `sala_ocupada`, pela leitura prévia e pelo banco (23P01).
5. Entra no Google Calendar de quem reservou, como em um aceite. Um único e-mail, para quem reservou, dizendo que a sala foi reservada (sem "seu pedido foi aprovado" nem "o horário que você sugeriu").
6. Quem reservou pode cancelar antes de começar, pela mesma rota do pedido. Não há mais ninguém a avisar.
7. Quem vê: igual a um pedido sem projeto.

## API
- `POST /salas/reservas` `{titulo, sala, inicio, fim, descricao?}` → 201 Pedido. 403 para os outros cargos.
- `GET /salas` ganha `pode_reservar: bool` (cto, coo). `pode_pedir` não muda.
- `Pedido` ganha `reserva_direta: bool` (aprovado ou cancelado em que quem pediu é quem respondeu pela diretoria, com cargo cto ou coo não exigido: basta `solicitante_id == diretoria_id`).
- `ESCRITAS_DE_OBSERVADOR` libera `POST /salas/reservas` e `POST /salas/pedidos/{id}/cancelar`; a rota confere o cargo. Operações continua com 403 em tudo de salas.

## Telas
- `/salas` para CTO e COO: botão "Reservar sala" no lugar em que os outros têm "Pedir sala", e o bloco "Minhas reservas" (só aparece se houver alguma). Modal próprio e pequeno, com sugestões de `salas_usadas`; choque mostra a mensagem e deixa trocar sala ou horário.
- Cartão de reserva direta: "Reservado por {você|nome} em ..." no lugar de "pedido por" e de "Aprovado por", sem repetir o horário sugerido e o aceito. Botão "Cancelar reserva"; o modal de confirmação fala em reserva.
- Alvos de 44 px, 375 px sem rolagem, dois temas.
