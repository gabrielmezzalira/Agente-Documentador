---
quick_id: 261226-onb
status: complete
date: 2026-12-26
---

# Aba Onboarding

Projetos de Tech e PTA têm a aba Onboarding, com o contexto e os links que Produto cadastrou.
Quando o projeto muda de Produto para Tech, os links vão junto.

## Antes do deploy

Rodar a v33 de `docudata-backend/supabase_schema.sql`, depois da v32. Para voltar o código, ver o
aviso sobre o rollback em `docs/develop.md`.

## Verificação no Supabase local

- API: tipo novo responde 503 antes da v33 e 200 depois; links acompanham o projeto para Tech;
  operacional lê e recebe 403 ao gravar.
- SQL: aplicar, reaplicar e reverter.
- Tela: gravar, recusar link sem `https://` e remover na aba; cadastrar em Produto.

## Erro encontrado na verificação pela tela

A visão de Produto respondia 500 com os tipos novos, porque a ordenação só conhecia os quatro
antigos. Corrigido em `services/produto/links.py`, com teste de regressão.

Executado sem os subagentes do `/gsd-quick`.
