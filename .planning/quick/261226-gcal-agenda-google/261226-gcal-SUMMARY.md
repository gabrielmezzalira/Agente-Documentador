---
quick_id: 261226-gcal
status: complete
date: 2026-12-26
---

# Agenda com Google Calendar

A aba Agenda de Tech e PTA espelha o Google Calendar da equipe e marca compromissos nele.

## Antes do deploy

Rodar a v34 e configurar o Google (passo a passo em `docs/develop.md`).

## Verificação

- Supabase local, navegador e Google simulado: conectar, ver a agenda do colega, "Particular" como
  "Ocupado", criar, arrastar, esticar, série, marcar evento do Google como do projeto, filtros e desconectar.
- **Não verificado:** contas reais do Google, por falta das credenciais.

## Erros encontrados na verificação

- A tela quebrava ao clicar em um horário, porque a prévia do evento não tem lista de pessoas.
- Mudar o dia de uma série inteira perdia a última ocorrência; a data final agora anda junto.

Executado sem os subagentes do `/gsd-quick`.
