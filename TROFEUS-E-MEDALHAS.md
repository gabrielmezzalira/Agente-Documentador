# Troféus e medalhas do DocuData

Lista para desenhar no Claude Design: **11 desenhos, que viram 18 peças** por causa dos níveis.
Elas aparecem em **Meu perfil**, para quem conectou a conta Google do CITi.

As regras (**Como ganha**) já estão decididas. As linhas **Ideia visual** e **Animação** são só sugestões.

## Instruções comuns (cole no início do pedido)

- **Entrega:** um arquivo SVG por peça, com o nome indicado. `viewBox="0 0 240 240"`, fundo transparente, margem de
  12 px em volta.
- **Tamanho de uso:** 96 px na tela e 48 px em listas. A silhueta precisa ser reconhecida a 48 px.
- **Temas:** a mesma peça aparece sobre `#111613` (escuro) e `#ffffff` (claro). Não dependa da cor do fundo.
- **Cores do DocuData:** verde `#3ee06f`, verde-escuro `#14803b`, âmbar `#f2c14e`, violeta `#b197fc`, azul `#7cc4ff`.
- **Metais dos níveis:** bronze `#c98a55`, prata `#c3cbc6`, ouro `#f2c14e`, esmeralda `#3ee06f`.
- **Sem texto no desenho,** exceto o número do nível. O nome da peça é escrito pela tela.
- **Número em curvas** (`path`), sem fonte externa. Sem imagem embutida, script ou link.
- **Animação:** só CSS dentro do SVG, de 1 a 3 segundos, discreta. Precisa ficar bonita parada e parar com
  `prefers-reduced-motion: reduce`.
- **Nomes internos:** comece todo `id` e toda classe pelo nome do arquivo (ex.: `head-brilho`), porque várias peças
  aparecem na mesma página.
- **Peça bloqueada:** não precisa desenhar. A tela deixa a mesma peça em cinza.
- **Família:** troféu é taça com base; medalha é disco. Mesma espessura de traço e mesma direção de luz em todas.

## Projetos

### 1. Projeto em andamento (medalha)
- **Arquivo:** `projeto-em-andamento.svg`
- **Significado:** a pessoa está num projeto que ainda não terminou.
- **Como ganha:** entra num projeto de Tech ou Produto. É uma por projeto, e vira o troféu abaixo quando ele termina.
- **Ideia visual:** disco azul com um anel de progresso incompleto e uma seta ou engrenagem no centro.
- **Animação:** o anel gira devagar.

### 2. Projeto finalizado (troféu)
- **Arquivo:** `projeto-finalizado.svg`
- **Significado:** o projeto foi entregue ao cliente.
- **Como ganha:** o projeto é marcado como entregue. Todos que passaram por ele ganham, inclusive quem saiu antes.
- **Ideia visual:** taça verde com um check e base escura. É a peça mais importante do conjunto.
- **Animação:** um brilho atravessa a taça.

### 3. Entregas (medalha, 3 níveis)
- **Significado:** quantos projetos finalizados a pessoa acumulou.
- **Ideia visual:** disco com uma bandeira no topo de uma montanha. A montanha cresce a cada nível.
- **Animação:** a bandeira balança.

| Arquivo | Nome na tela | Como ganha | Metal |
|---|---|---|---|
| `entregas-1.svg` | Primeira entrega | 1 projeto finalizado | bronze |
| `entregas-3.svg` | Veterano | 3 projetos finalizados | prata |
| `entregas-5.svg` | Lenda | 5 projetos finalizados | ouro |

## Funções

Só aparecem para quem tem ou teve a função.

### 4. Gerente de projeto (medalha)
- **Arquivo:** `gerente.svg`
- **Significado:** a pessoa conduz um projeto.
- **Como ganha:** está vinculada como gerente a um projeto de Tech ou Produto.
- **Ideia visual:** disco âmbar com uma bússola ou um leme.
- **Animação:** a agulha oscila e para no norte.

### 5. Head (medalha)
- **Arquivo:** `head.svg`
- **Significado:** a pessoa lidera a área.
- **Como ganha:** tem ou já teve o cargo de Líder no DocuData.
- **Ideia visual:** disco violeta com uma coroa simples ou uma estrela grande. Deve parecer a mais nobre das funções.
- **Animação:** um pulso de luz atrás da coroa.

### 6. Tech lead (medalha)
- **Arquivo:** `tech-lead.svg`
- **Significado:** é a referência técnica do squad. **Não é a mesma coisa que Top performance**, e as duas não podem
  ser confundidas à primeira vista.
- **Como ganha:** o gerente do projeto marca a pessoa como tech lead no squad.
- **Ideia visual:** disco azul com os sinais `< >` e uma estrela pequena entre eles.
- **Animação:** os sinais se abrem e a estrela acende.

### 7. Builder experiente (medalha)
- **Arquivo:** `builder.svg`
- **Significado:** já construiu bastante e ajuda o squad a construir melhor.
- **Como ganha:** o gerente do projeto marca a pessoa como builder experiente no squad.
- **Ideia visual:** disco verde com blocos empilhados ou uma ferramenta.
- **Animação:** o último bloco se encaixa.

## Tech e Discovery

Só aparecem para quem ganhou.

### 8. Tech no Discovery (medalha)
- **Arquivo:** `tech-discovery.svg`
- **Significado:** é de Tech e também participou do Discovery, que é a fase de Produto.
- **Como ganha:** trabalhou no squad de um projeto de Tech e participou de um projeto de Produto. Vale o mesmo
  projeto, se a pessoa estava nele antes e depois da passagem para Tech.
- **Ideia visual:** disco dividido em azul e violeta, com uma lupa que tem `< >` na lente.
- **Animação:** um reflexo passa pela lente.

### 9. Gerente de Tech e Produto (troféu)
- **Arquivo:** `gerente-tech-produto.svg`
- **Significado:** já gerenciou nas duas áreas.
- **Como ganha:** foi gerente de um projeto de Produto e de um de Tech. Um único projeto que passou de Produto para
  Tech com a pessoa como gerente também vale.
- **Ideia visual:** taça com uma alça violeta (Produto) e outra azul (Tech), ligadas por uma ponte.
- **Animação:** a luz vai de uma alça à outra.

## Desempenho

### 10. Task limpa (medalha, 4 níveis)
- **Significado:** entregou no tempo estimado e de primeira, sem precisar corrigir.
- **Como conta:** cada task que a pessoa concluiu sem travar por tempo e sem voltar da aprovação para correção.
- **Ideia visual:** disco com um cartão de task, um check e um raio. O contorno fica mais elaborado a cada nível.
- **Animação:** o check é desenhado e o raio pisca uma vez.

| Arquivo | Nome na tela | Como ganha | Metal |
|---|---|---|---|
| `task-limpa-10.svg` | Task limpa · Bronze | 10 tasks | bronze |
| `task-limpa-30.svg` | Task limpa · Prata | 30 tasks | prata |
| `task-limpa-50.svg` | Task limpa · Ouro | 50 tasks | ouro |
| `task-limpa-100.svg` | Task limpa · Esmeralda | 100 tasks | esmeralda |

### 11. Top performance (medalha, 3 níveis)
- **Significado:** teve a maior nota do squad no período.
- **Como conta:** cada período são duas sprints fechadas do projeto. A maior nota do squad vale uma vez; em empate,
  todos ganham. A tela mostra quantas vezes, nunca a nota nem o resultado dos colegas.
- **Ideia visual:** disco com um pódio ou uma chama, e louros em volta. Os louros ficam mais cheios a cada nível.
- **Animação:** a chama tremula ou o topo do pódio brilha.

| Arquivo | Nome na tela | Como ganha | Metal |
|---|---|---|---|
| `top-performance-1.svg` | Top performance · Bronze | 1 vez | bronze |
| `top-performance-3.svg` | Top performance · Prata | 3 vezes | prata |
| `top-performance-10.svg` | Top performance · Ouro | 10 vezes | ouro |

## Onde estão os arquivos

As 18 peças estão em `docudata-frontend/public/conquistas/`, com os nomes acima, e a animação de quando a pessoa ganha,
em `ganhou/<nome>-ganhou.svg`. Se uma imagem falhar, a tela usa um desenho provisório.

Projetos do PTA não contam para nenhuma peça.
