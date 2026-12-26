---
quick_id: 261226-agd
status: complete
date: 2026-12-26
---

# Aba Agenda em Tech e PTA

Projetos de Tech e PTA têm a aba Agenda, uma semana por vez, com eventos criados à mão pela gestão.

## Antes do deploy

Nenhuma migração nova. A aba usa a tabela `produto_eventos`, da v30.

## Verificação no Supabase local

- API: criar, ver, mudar de semana e apagar em projetos de PTA e Produto; operacional lê e recebe 403 ao
  criar, editar e apagar.
- Tela (Edge): em Tech, criar, editar pelo teclado, navegar, evento no sábado e apagar; operacional vê sem
  editar; em PTA, a aba abre com o botão de criar.
- Produto: a agenda continua igual, agora com as peças da semana compartilhadas.

Executado sem os subagentes do `/gsd-quick`.
