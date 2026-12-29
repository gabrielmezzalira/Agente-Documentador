---
quick_id: 261226-gcal
description: Agenda de Tech e PTA espelha o Google Calendar da equipe
date: 2026-12-26
---

# Agenda com Google Calendar

## Decisões do usuário

- Os compromissos vêm do Google; marcar no DocuData marca no Google, na agenda de todos os membros.
- Todo o time marca; cada um só edita o que criou. Substitui "só a gestão", da entrega anterior.
- "Do projeto": criado no DocuData ou marcado pelo dono com "É deste projeto".
- Filtros: Geral (projeto e todos os membros), Projeto e Membros (um ou vários).
- Inclui Meet, arrastar, repetição e visões de dia, semana e mês.
- Equipe são os colegas do mesmo projeto.

## Decisões técnicas

- Nada de compromisso no banco: leitura ao vivo, com a conta de cada membro.
- O compromisso do projeto é um só evento, com convidados e a marca `docudata_projeto`.
- v34 guarda só a conexão, com o token criptografado.

## Tarefas

1. v34, OAuth por pessoa e serviço do Calendar.
2. Regras de visão, edição e série, com Google simulado nos testes.
3. Tela com FullCalendar e teste de ponta a ponta no navegador.
