---
quick_id: 261227-cqa
description: Troféus e medalhas animados e aviso de conquista
date: 2026-12-27
---

# Troféus, medalhas e aviso de conquista no DocuData

## Como está hoje
- "Meu perfil" já procura `/conquistas/<nome>.svg` em 96 px, com o provisório como reserva e a peça bloqueada em cinza. Só faltam os arquivos.
- As conquistas são calculadas a cada consulta em `services/conquistas.py`. **O banco não guarda quem ganhou nem quem já viu**: falta a migração v39.
- O zip traz as 18 peças e as 18 animações, com os nomes que o código usa.
- **Faltou um arquivo:** `conquistas-lista.md` não está no zip nem em Downloads. Vou usar o `TROFEUS-E-MEDALHAS.md` do repositório, que tem as 18 peças e as regras decididas. Se a sua lista for diferente, me envie antes.

## Banco e backend
- `supabase_schema.sql`, v39: tabela `conquistas_vistas` (pessoa + conquista, sem repetir, com RLS) e coluna `pessoa.conquistas_iniciadas_em`. Aplico só no Supabase local.
- `services/conquistas.py`: devolve também as conquistas ainda não vistas. Conta por projeto em "em andamento" e "finalizado", e por nível nas peças com nível. As regras não mudam.
- **Quem já tinha conquistas:** no primeiro acesso após a v39, tudo o que a pessoa já tem é marcado como visto, sem aviso, mesmo sem a conta Google conectada. Contas criadas depois da v39 recebem todos os avisos.
- `routers/perfil.py` e `models/schemas.py`: nova rota `POST /perfil/conquistas/vistas`, só para a própria pessoa. Sem a v39, o perfil funciona e nenhum aviso aparece.

## Frontend
- `public/conquistas/`: copiar os 36 SVGs sem editar, sem a pasta `png/`, e remover o `LEIA-ME.txt` provisório.
- `components/conquistas/Conquistas.tsx`: manter 96 px nos cards e pôr a peça em 48 px na lista de projetos.
- `components/conquistas/AvisoConquista.tsx` (novo): usa o `Modal` do projeto, com a animação em 288 px, o nome, como foi ganha e o botão. Esc também fecha. Uma peça por vez, com o `?t=` gerado uma única vez por aviso.
- `components/conquistas/catalogo.ts`: textos do aviso. Top performance mostra só quantas vezes.
- `components/AuthGuard.tsx`, `perfil/page.tsx` e `lib/api.ts`: ligam o aviso ao app e reaproveitam a mesma consulta no perfil.

## Escolhas para você conferir
- O aviso aparece **em qualquer tela**, não só no perfil. O cálculo é pesado, então consulto ao abrir o app, no máximo uma vez por hora, e sempre ao abrir "Meu perfil".
- A conquista é marcada como vista **quando o aviso abre**. Se a pessoa sair no meio da fila, as restantes aparecem no próximo acesso.
- Quem pula níveis de uma vez (de 0 a 30 tasks) vê um aviso por nível. Se houver outra janela aberta, o aviso espera.
- Sem a conta Google do CITi conectada, nenhum aviso aparece, como já é a regra do perfil.

## Testes e entrega
- Testes novos em `test_conquistas.py` e `conquistas.test.mjs`: primeiro acesso, conquista única, projeto, nível, PTA, fila e os 36 arquivos.
- Rodo `pytest`, `npm test`, `npm run build` e confiro no navegador: temas claro e escuro, 375 px e Esc. **O projeto não tem lint configurado**; uso `tsc --noEmit` e não instalo nada.
- Atualizo `docs/develop.md` e entrego o passo a passo para simular uma conquista no ambiente local.
- Trabalho na branch `feat/conquistas-animadas`, a partir da `develop`, sem commit, push nem migração em produção.
