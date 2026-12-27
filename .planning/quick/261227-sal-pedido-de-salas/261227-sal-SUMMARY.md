---
quick_id: 261227-sal
status: complete
date: 2026-12-27
branch: feat/salas
migration: v41 (pendente em produção)
---

# Pedido de salas

Implementado por Sonnet 5.6 (backend e frontend em paralelo), revisado por Opus 5.6.

## Entregue
- **Tela Salas** (todos menos Operações) e botão **Pedir sala** na Agenda dos projetos de Tech e Produto.
- **Caminho:** operacional → gerente do projeto → CTO ou COO. Gerente do projeto, líder e Owner vão direto à diretoria. Em cada etapa vale a primeira resposta.
- **Antecedência** de 3 dias em data de Brasília; com menos, só como urgente. Mais de 3 horas só avisa.
- **Aceite** com sala e horário (sugerido, alternativo ou outro) e aviso de sala ocupada. **Recusa** com motivo.
- E-mails em cada etapa e reserva no Google Calendar de quem pediu.

## Corrigido na revisão
- Horários das respostas saíam sem fuso, e a tela erraria a hora fora do horário de Brasília.
- O e-mail podia chegar a quem ainda está vinculado ao projeto mas não é mais gerente.
- Textos sem supor o gênero de quem ocupa o cargo; orientação de falar pessoalmente com a liderança direta.
- CTO e COO não veem mais o bloco "Meus pedidos", porque não pedem sala.
- No celular, a data aparecia cortada; o dia passou para uma linha própria.

## Verificado
- Banco local com a v41 (aplicada duas vezes, sem efeito na segunda): 35 conferências do fluxo, inclusive CTO e COO respondendo ao mesmo tempo.
- Telas do fluxo inteiro em 375 px e a de líder em 1280 px, temas claro e escuro, sem rolagem lateral.
- Google simulado: a reserva entra na agenda com a sala no local. E-mails conferidos sem envio real.
- Todas as rotas de escrita e de leitura com CTO, COO e Operações.

## Limites
- Falta um celular de verdade, o Google e o Resend reais.
- Dois aceites no mesmo instante para a mesma sala, em pedidos diferentes, podem passar sem o aviso de ocupada.
- Ainda não há cancelamento de pedido.
