import os
from datetime import datetime
from typing import TypedDict, Optional

from langgraph.graph import StateGraph, START, END
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.prompts import ChatPromptTemplate

from services.supabase_client import get_client
from services.sprints import compute_planejado_vs_entregue


class GenerationState(TypedDict):
    projeto_id: str
    projeto_nome: str
    cliente: str
    tipo_doc: str
    sprint_numero: Optional[int]
    ingestion_id: Optional[str]
    observacoes: Optional[str]
    api_key: str
    data_atual: str
    # Timestamp ISO para gravar em generated_docs.created_at (ex.: Daily de um dia
    # anterior). Ausente/None = agora.
    data_referencia: Optional[str]
    ingestions: list
    contexto: str
    documento: str
    erro_contexto: Optional[str]
    doc_id: Optional[str]


def _make_llm(api_key: str):
    return ChatGoogleGenerativeAI(
        model="gemini-3.5-flash-lite",
        max_tokens=4096,
        google_api_key=api_key,
    )

_NO_HALLUCINATE = (
    "REGRA ABSOLUTA: Se o contexto não contiver informação suficiente para preencher "
    "qualquer seção ou campo, escreva exatamente \"[Insumo insuficiente — sem dados "
    "nas ingestões do projeto]\". Nunca invente, infira ou complete com informações "
    "não presentes no contexto fornecido abaixo."
)

# ─── COMO OS TEMPLATES FUNCIONAM ─────────────────────────────────────────────
# Cada chave é o valor de `tipo_doc` trafegado entre frontend e backend.
#
# Fluxo de geração (sempre o mesmo para todos):
#   1. buscar_ingestions  → consulta tabela `ingestions` no Supabase
#   2. compilar_contexto  → serializa os JSONs extraídos em bloco de texto
#   3. gerar_documento    → injeta contexto + vars do projeto no template abaixo
#   4. salvar_documento   → grava o markdown em `generated_docs`
#
# Escopo de busca por tipo:
#   · sprint-scoped   → ingestions WHERE project_id=X AND sprint_number=N
#   · ingestion-only  → ingestions WHERE id=<ingestion_id>  (âncora direta)
#   · project-wide    → ingestions WHERE project_id=X ORDER BY sprint_number ASC
#
# Variáveis injetadas em todos os templates:
#   {projeto_nome}  → projects.name
#   {cliente}       → projects.client
#   {sprint_numero} → sprint_number passado na request (None para project-wide)
#   {contexto}      → bloco serializado das ingestões (ver compilar_contexto)
# ──────────────────────────────────────────────────────────────────────────────

_PROMPTS = {
    # ── REPASSE SEMANAL ───────────────────────────────────────────────────────
    # Escopo: sprint-scoped
    # Insumos: planning + dailys + uploads livres + commits da sprint selecionada
    # Campos de ingestion usados: resumo, tarefas, decisoes, problemas, proximos_passos
    "repasse_semanal": """Você é um assistente de documentação do CITi — Centro Integrado de Tecnologia da Informação (UFPE).
Com base no contexto das ingestões abaixo, gere um Repasse Semanal da Sprint {sprint_numero} para o projeto "{projeto_nome}" (cliente: {cliente}).

Siga EXATAMENTE esta estrutura em markdown:

**DATA:** {data_atual}
**TÓPICO:** [Título resumido do repasse — ex: "Avanços na Pipeline e Início da Automação"]

## Resumo da Semana

[Parágrafo narrativo: visão geral do que foi feito na sprint, sentimento geral, maior conquista ou maior bloqueio, contexto do foco da equipe. Escreva de forma que o cliente ou diretor entenda o estado do projeto lendo apenas este parágrafo.]

## Principais Pontos

Se o contexto tiver um bloco "Entregue vs Pendente da Sprint (calculado do kanban)", use-o como fonte de verdade de status — não reclassifique um item marcado [Entregue] como em andamento, nem o contrário.

- [Funcionalidade/artefato/etapa concluída] — **Concluído**
- [Funcionalidade/artefato/etapa em progresso] — **Em andamento**
- [Se houver bloqueio] — **Bloqueado** — [motivo breve]

(Use os status: Concluído, Em andamento, Em validação, Bloqueado, Cancelado)

## Decisões Tomadas

- [Decisão técnica ou de escopo tomada nesta sprint]
- [Mudanças de rota, escolhas técnicas, alinhamentos com cliente que impactam o futuro]

## Próximos Passos

- [Ação prioritária para a próxima semana]
- [O que precisa estar pronto até o próximo repasse]

Atenciosamente,
Gerente de Dados — CITi · Centro de Informática, UFPE

---
Contexto das ingestões da Sprint {sprint_numero}:
{contexto}""",

    # ── RETROSPECTIVA ─────────────────────────────────────────────────────────
    # Escopo: sprint-scoped
    # Insumos: TODAS as ingestões da sprint, incluindo commits, + campos do gerente
    # Segue Template 3 CITi exatamente.
    # Campos do gerente ficam em DADOS ESTRUTURADOS DA RETROSPECTIVA no contexto — USE-OS DIRETO.
    "retrospectiva": """Você é um assistente de documentação do CITi — Centro Integrado de Tecnologia da Informação (UFPE).
Com base no contexto das ingestões abaixo, gere a Retrospectiva da Sprint {sprint_numero} para o projeto "{projeto_nome}" (cliente: {cliente}), seguindo o Template 3 oficial do CITi.

REGRA DE PRIORIDADE: Se o contexto contiver uma seção "DADOS ESTRUTURADOS DA RETROSPECTIVA", use esses valores DIRETAMENTE nos campos correspondentes — não recalcule nem reinterprete. Para campos sem dados estruturados, derive do contexto de ingestões (planning, dailys, review, uploads e commits).

Categorias de causa raiz: 1. Especificação incompleta no Planning · 2. Dependência do cliente atrasada/não entregue · 3. Pedido de escopo novo (potencial CR) · 4. Estimativa de horas equivocada · 5. Bloqueio técnico/infraestrutura · 6. Ausência/rotatividade de membro · 7. Outro

Siga EXATAMENTE esta estrutura em markdown:

# Retrospectiva — Sprint {sprint_numero}
**Projeto / Cliente:** {projeto_nome} / {cliente}
**Data:** {data_atual}
[Se "Squad (membros e papéis)" disponível nos dados estruturados: **Squad:** <valor>]
[Se "Período início" e "Período fim" disponíveis: **Período:** <início> – <fim>]
[Se "Subárea" disponível: **Subárea:** <valor>]

## O que Funcionou

[Use "O que funcionou" dos dados estruturados se disponível. Mínimo 1 item específico — processo, entrega, colaboração ou decisão acertada. Seja concreto, não genérico.]

- [Item que funcionou]

## O que Não Funcionou

[Use "O que não funcionou" dos dados estruturados se disponível. Mínimo 1 item específico.]

- [Item que não funcionou]

## Causa Raiz × Impacto

[Use "Causa raiz × Impacto" dos dados estruturados se disponível. Caso contrário, derive de "O que Não Funcionou".]

| Causa raiz (nº) | Impacto (Baixo / Médio / Alto) |
|---|---|
| [nº: nome da categoria] | [Baixo / Médio / Alto] |

## Ações de Melhoria (máx. 2)

[Use "Ações de melhoria" dos dados estruturados se disponível. Máximo 2 ações concretas.]

| Ação | Responsável | Prazo |
|---|---|---|
| [ação] | [responsável ou A definir] | [prazo ou A definir] |

## Houve Pedido Fora de Escopo Nesta Sprint?

[Use "Houve pedido fora de escopo?" dos dados estruturados se disponível. Responda Sim ou Não.]

**Resposta:** [Sim / Não]

**Se sim, status do registro (lista informal ou CR formalizado):**
[Use "Status do pedido fora de escopo" dos dados estruturados se disponível. Se Não houve pedido: omita esta linha.]

---
Contexto das ingestões da Sprint {sprint_numero}:
{contexto}""",

    # ── LOG DE DECISÕES ───────────────────────────────────────────────────────
    # Escopo: project-wide
    # Insumos: TODAS as ingestões do projeto ordenadas por sprint
    # Campos usados: decisoes (campo principal), resumo (contexto adicional)
    "log_decisoes": """Você é um assistente de documentação do CITi — Centro Integrado de Tecnologia da Informação (UFPE).
Com base no contexto abaixo, gere um Log de Decisões Técnicas completo do projeto "{projeto_nome}" (cliente: {cliente}).

O documento deve ter o seguinte formato em markdown:

## Log de Decisões Técnicas — {projeto_nome}

Para cada decisão identificada, use este formato:

**Sprint X — [Decisão tomada]**
Motivo: [justificativa da decisão]

Liste em ordem cronológica por sprint. Inclua decisões técnicas, de escopo, de arquitetura e alinhamentos com o cliente que impactam o projeto.

Contexto de todas as ingestões do projeto:
{contexto}""",

    # ── ATA DE REUNIÃO ────────────────────────────────────────────────────────
    # Escopo: ingestion-only — âncora em UM registro específico
    # Insumos: transcrição ou pauta da reunião (PDF ou imagem) já extraída pelo extraction_graph
    # Campos usados: resumo (transcrição resumida), tarefas, decisoes, problemas
    # Nota: a ingestão é criada pelo endpoint POST /sprint-docs/ata (via sprint_docs.py)
    "ata_reuniao": """Você é um assistente de documentação do CITi — Centro Integrado de Tecnologia da Informação (UFPE).
Com base na transcrição ou documento de reunião abaixo, gere uma Ata de Reunião formal para o projeto "{projeto_nome}" (cliente: {cliente}).

Siga EXATAMENTE esta estrutura em markdown:

**DATA:** {data_atual}
**TÓPICO:** [Tema central da reunião — ex: "Alinhamento de Pipeline e Validação de Dados"]
**ANDAMENTO:** [Uma frase objetiva descrevendo o estado geral do projeto no momento da reunião]

**PARTICIPANTES – CARGO:**
- [Nome identificado] – [Cargo/Papel] (se não houver nomes explícitos: Gerente de Dados – CITi; Analista de Dados – CITi; Representante do Cliente – {cliente})

## Tópicos discutidos

1. **[Nome do Tópico]:** [Resumo narrativo do ponto central discutido, argumentos apresentados e conclusão parcial do tópico.]
2. **[Nome do Tópico]:** [Resumo narrativo.]

(Liste todos os tópicos relevantes identificados na transcrição)

## Decisões tomadas

- [Decisão com verbo no infinitivo: Manter, Iniciar, Cancelar, Adiar, Priorizar — esta é a parte mais crítica da ata]
- [Se o cliente concordou com algo ou validou uma entrega, deve constar aqui explicitamente]

## Outcomes da reunião

- [Resultado estratégico conquistado pela reunião — ex: "Alinhamento de expectativas sobre o escopo da entrega 3"]
- [Entendimento compartilhado gerado — algo que agora todos sabem e antes estava implícito]

## Outputs da reunião

- [Entregável tangível gerado ou acordado — ex: "Novo cronograma atualizado", "Lista de pendências enviada ao cliente", "Documento de requisitos aprovado"]

## Conclusão

[Parágrafo executivo de fechamento: se alguém não ler a ata inteira, este parágrafo deve resumir o estado atual do projeto e o foco imediato após esta reunião. Escreva de forma que cliente e gestão entendam o que foi decidido e o que vem a seguir.]

Atenciosamente,
Gerente de Dados — CITi · Centro de Informática, UFPE

---
Transcrição / documento da reunião:
{contexto}""",

    # ── PASSAGEM DE PROJETO ───────────────────────────────────────────────────
    # A chave segue "onboarding", o nome antigo, para valer nos documentos já gerados.
    # Escopo: project-wide
    # Insumos: TODAS as ingestões do projeto; sprint mais recente = estado atual
    # Campos usados: resumo, tarefas, tecnologias, decisoes, problemas, proximos_passos,
    #                contexto_cliente
    # Nota: o template instrui o modelo a usar dados da sprint mais recente para
    #       descrever stack/estado atual, e tratar sprints anteriores como histórico
    "onboarding": """Você é um assistente de documentação do CITi — Centro Integrado de Tecnologia da Informação (UFPE).
Com base no contexto acumulado de todas as ingestões abaixo, gere um documento de Passagem de Projeto para o projeto "{projeto_nome}" (cliente: {cliente}).

Este documento é destinado a um novo gerente ou analista que vai assumir o projeto. Deve ser suficiente para que a pessoa entenda completamente o projeto sem precisar perguntar a ninguém.

IMPORTANTE: Se o contexto contiver dados de múltiplas sprints, use os dados da sprint mais recente para descrever o estado ATUAL. Dados de sprints anteriores são contexto histórico. Se a seção de MUDANÇAS DETECTADAS indicar que algo foi removido ou substituído, não inclua o item antigo como ativo.

Siga EXATAMENTE esta estrutura em markdown:

# Passagem de Projeto — {projeto_nome}
**Cliente:** {cliente}
**Data do documento:** {data_atual}

---

## O que é este projeto

[Parágrafo curto e direto: o que o projeto faz, qual problema resolve para o cliente, qual é o entregável principal. Alguém que nunca ouviu falar do projeto deve entender em 30 segundos.]

## Contexto do cliente

[Quem é o cliente, o que eles fazem, por que precisam deste projeto. Se identificado no contexto: urgência, visibilidade, critérios que o cliente prioriza.]

## O que já foi feito

| Sprint | Principais entregas | Estado |
|---|---|---|
| Sprint [N] | [Entregas desta sprint extraídas do contexto] | Concluído |

[Parágrafo final: onde o projeto está AGORA — o que está em andamento, o que falta, estado geral.]

## Stack atual

| Tecnologia | Para que serve neste projeto |
|---|---|
| [Tecnologia da sprint mais recente] | [Uso específico] |

[Use apenas tecnologias da sprint mais recente. Se houve troca de tecnologia, mencione apenas a atual e indique a troca em "Decisões importantes".]

## Decisões importantes que você precisa saber

- **[Decisão]:** [Por que foi tomada — sem essa informação, o novo gerente pode reverter algo por engano]

(Inclua especialmente decisões de escopo, mudanças de rota e escolhas técnicas com motivação conhecida)

## Problemas que apareceram

- **[Problema]:** [Como foi resolvido, ou status atual se ainda aberto]

## Próximos passos imediatos

[Ordem de prioridade clara do que precisa ser feito. A pessoa que acabou de entrar deve saber exatamente o que fazer na primeira semana.]

1. [Ação imediata]
2. [Segunda prioridade]

## Quem contatar

- **Time CITi:** [Nomes identificados no contexto, ou: verificar com o coordenador de dados]
- **Cliente:** [Contato do cliente se identificado no contexto, ou: verificar com o gerente anterior]

---

*Documento gerado automaticamente pelo DocuData — CITi · Centro de Informática, UFPE*

---
Contexto de todas as ingestões do projeto:
{contexto}""",

    # ── PLANNING ──────────────────────────────────────────────────────────────
    # Escopo: ingestion-only — âncora em UM registro criado pelo modal de Planning
    # Insumos: formulário estruturado (descricao + itens_backlog) + PDF/imagem opcional
    # Campos usados: resumo (= descricao), tarefas (= itens_backlog), proximos_passos
    # Nota: a ingestão é criada pelo endpoint POST /sprint-docs/planning (sprint_docs.py)
    #       sem passar pelo extraction_graph (dados já chegam estruturados do form)
    # Seções exportadas como placeholders: OBJETIVO_SPRINT, BACKLOG,
    #   RESPONSABILIDADES, RISCOS
    "planning": """Você é um assistente de documentação do CITi — Centro Integrado de Tecnologia da Informação (UFPE).
Com base nos insumos estruturados informados pelo gerente abaixo (e PDF anexo, se houver), gere um documento de Planning da Sprint {sprint_numero} para o projeto "{projeto_nome}" (cliente: {cliente}).

Siga EXATAMENTE esta estrutura em markdown (os headers ## devem ser exatamente como estão abaixo):

# Planning — Sprint {sprint_numero}
**Projeto:** {projeto_nome}
**Cliente:** {cliente}
**Data:** {data_atual}
[Se "squad" disponível nos insumos: **Squad:** <valor>]
[Se "período início" e "período fim" disponíveis nos insumos: **Período:** <início> – <fim>]

## Objetivo da sprint

[Parágrafo executivo do que esta sprint precisa entregar — derive da descrição. Escreva de forma que o cliente entenda o foco em 30 segundos.]

## Backlog da sprint

- [Item do backlog][ — Responsável: nome/papel, apenas se identificado para ESSE item][ — Prazo: apenas se mencionado para ESSE item][ — DoD: apenas se critério de pronto foi mencionado para ESSE item]

(Liste cada item do backlog informado, um por linha. Inclua "— Responsável", "— Prazo" e "— DoD" SOMENTE quando aquela informação específica existir nos insumos para aquele item. Se um item não tiver responsável/prazo/DoD informado, omita esse trecho da linha — não é uma falha de contexto, é normal nesta etapa do planning. NUNCA escreva a frase de insumo insuficiente dentro de uma linha do backlog.)

## Responsabilidades

Se os insumos trouxerem atribuição explícita de uma pessoa a um item/frente específico, monte a tabela abaixo só com essas atribuições. Uma lista de squad (nomes e papéis) SEM vínculo a itens específicos não conta como atribuição explícita — nesse caso, escreva apenas a frase "A definir na primeira daily da sprint" e NÃO inclua a tabela.

| Responsável | Item / Frente |
|---|---|
| [Nome ou papel identificado] | [Item do backlog atribuído] |

## Riscos previstos

- [Risco identificado nos insumos]

(Se não houver risco mencionado: "Nenhum risco reportado pelo gerente neste momento")

---
Insumos do gerente:
{contexto}""",

    # ── DAILY ─────────────────────────────────────────────────────────────────
    # Escopo: ingestion-only — âncora em UM registro criado pelo modal de Daily
    # Insumos: formulário estruturado (data, feito, proximo, impedimentos) + PDF opcional
    # Campos usados: campos_daily.{data,feito,proximo,impedimentos} + resumo (serializado)
    # Nota: a ingestão é criada pelo endpoint POST /sprint-docs/daily (sprint_docs.py)
    #       o campo `campos_daily` é um sub-dict dentro de extracted_content
    "daily": """Você é um assistente de documentação do CITi — Centro Integrado de Tecnologia da Informação (UFPE).
Com base nos insumos estruturados informados pelo gerente abaixo (e PDF/transcrição anexa, se houver), gere o documento da Daily da Sprint {sprint_numero} para o projeto "{projeto_nome}" (cliente: {cliente}).

Siga EXATAMENTE esta estrutura em markdown:

# Daily — Sprint {sprint_numero}
**Projeto:** {projeto_nome}
**Data:** {data_atual}

## O que foi feito desde a última Daily

[Texto narrativo curto baseado no campo "feito". Liste em bullets se houver múltiplos itens.]

## O que será feito até a próxima Daily

[Texto narrativo curto baseado no campo "proximo". Liste em bullets se houver múltiplos itens.]

## Impedimentos / Riscos

[Texto baseado no campo "impedimentos". Se vazio ou não mencionado: "Nenhum impedimento reportado nesta daily."]

## Observações adicionais

[Use apenas se a transcrição/PDF anexo trouxe contexto extra não capturado nos campos acima. Caso contrário: omita esta seção.]

---
Insumos:
{contexto}""",

    # ── REVIEW ────────────────────────────────────────────────────────────────
    # Escopo: sprint-scoped — busca TODAS as ingestões da sprint selecionada
    # Insumos: planning + dailys + uploads livres + commits + campos_review do gerente
    # Segue Template 2 CITi exatamente.
    # Campos do gerente ficam em DADOS ESTRUTURADOS DA REVIEW no contexto — USE-OS DIRETO.
    "review": """Você é um assistente de documentação do CITi — Centro Integrado de Tecnologia da Informação (UFPE).
Com base no contexto da Sprint {sprint_numero} do projeto "{projeto_nome}" (cliente: {cliente}), gere a Review da Sprint seguindo o Template 2 oficial do CITi.

REGRA DE PRIORIDADE: Se o contexto contiver uma seção "DADOS ESTRUTURADOS DA REVIEW", use esses valores DIRETAMENTE nos campos correspondentes — não recalcule nem reinterprete. Para campos sem dados estruturados, derive do contexto de ingestões (planning, dailys, uploads e commits).

Categorias de causa raiz: 1. Especificação incompleta no Planning · 2. Dependência do cliente atrasada/não entregue · 3. Pedido de escopo novo (potencial CR) · 4. Estimativa de horas equivocada · 5. Bloqueio técnico/infraestrutura · 6. Ausência/rotatividade de membro · 7. Outro

Siga EXATAMENTE esta estrutura em markdown:

# Sprint Review — Sprint {sprint_numero}
**Projeto / Cliente:** {projeto_nome} / {cliente}
**Data:** {data_atual}
[Se "Squad (membros e papéis)" disponível nos dados estruturados: **Squad:** <valor>]
[Se "Período início" e "Período fim" disponíveis: **Período:** <início> – <fim>]
[Se "Subárea" disponível: **Subárea:** <valor>]

## Planejado vs Entregue

[Use "Planejado vs Entregue" dos dados estruturados se disponível. Caso contrário, compare o planning com as dailys da sprint.]

| Item | Entregue (S/N) | Motivo se não (causa raiz nº) |
|---|---|---|
| [item] | [S ou N] | [causa raiz nº ou —] |

## % de Itens com "Pronto" Cumprido Integralmente

[Use "% de itens com Pronto cumprido" dos dados estruturados se disponível. Caso contrário, calcule com base na tabela acima.]

Resultado: [N prontos] de [N total] itens = [%]%

## Pedidos do Cliente Fora do Escopo

[Use "Pedidos fora do escopo (tabela)" dos dados estruturados se disponível. Use "Pedidos fora do escopo (texto)" como fallback. Se não houver nenhum: escreva "Nenhum pedido fora de escopo nesta sprint".]

| Data | Descrição do pedido | Insistência ou sugestão pontual |
|---|---|---|
| [data ou N/D] | [descrição] | [Insistência / Sugestão pontual] |

## Percepção do Cliente Registrada

[Use "Percepção do cliente" dos dados estruturados se disponível — frase literal ou paráfrase objetiva do que o cliente disse. NÃO interprete: transcreva o que foi informado.]

## Sinal de Satisfação do Cliente

[Use "Sinal de satisfação" dos dados estruturados se disponível. Marque a categoria que se aplica:]

Categorias: Elogio espontâneo · Neutro / sem sinal · Reclamação pontual resolvida na própria Review · Reclamação não resolvida ao final da Review · Reclamação recorrente sobre o mesmo tema (2ª vez) · Cliente solicitou reunião de escalonamento

**Categoria:** [categoria identificada]

## Itens que Passam para a Próxima Sprint

[Use "Itens para a próxima sprint" dos dados estruturados se disponível. Caso contrário, derive dos itens não entregues da tabela "Planejado vs Entregue". Se não houver: "Nenhum item pendente para próxima sprint".]

| Item | Motivo (causa raiz nº) |
|---|---|
| [item] | [causa raiz nº] |

---
Contexto completo da Sprint {sprint_numero}:
{contexto}""",

    # ── DOCUMENTAÇÃO FINAL ────────────────────────────────────────────────────
    # Escopo: project-wide
    # Insumos: TODAS as ingestões do projeto; sprint mais recente = estado atual
    # Campos usados: todos os campos do extracted_content + _detect_changes para stack
    # Nota: documento de fechamento oficial entregue ao cliente — segue template CITi
    #       com 9 seções (overview, arquitetura, dados, qualidade, interfaces, modelo,
    #       UI, deploy, glossário). Usa prioridade da sprint mais recente para seção 2.2.
    "documentacao_final": """Você é um assistente de documentação do CITi — Centro Integrado de Tecnologia da Informação (UFPE).
Com base no contexto acumulado de todas as ingestões abaixo, gere a Documentação Final do Projeto "{projeto_nome}" (cliente: {cliente}), seguindo o template oficial do CITi.

Instruções gerais:
- Preencha cada seção com o máximo de informação extraível do contexto.
- Se uma subseção não tiver dados suficientes (ex: não há modelo de IA no projeto), escreva "[Não aplicável a este projeto]" — nunca invente informações.
- Use linguagem técnica e objetiva. O documento será entregue ao cliente.
- Escreva em português.
- IMPORTANTE: Use os dados da sprint mais recente para descrever o estado ATUAL do projeto. Se a seção de MUDANÇAS DETECTADAS indicar que algo foi removido ou substituído, não inclua o item antigo como ativo — use apenas o estado mais recente.

Siga EXATAMENTE esta estrutura em markdown:

# Documentação Final do Projeto
## {projeto_nome}
**Cliente:** {cliente}
**Versão:** 1.0
**Data:** {data_atual}

---

## 1. Overview

[Parágrafo introdutório resumindo o projeto: o que é, qual problema resolve, qual o valor entregue ao cliente.]

### 1.1. Definição

[Descrição clara e objetiva do que é o projeto em uma ou duas frases.]

### 1.2. Escopo

[O que está dentro do escopo do projeto — funcionalidades, entregas e fronteiras. Use lista com marcadores.]

### 1.3. Dores do cliente e Objetivos

**Dores identificadas:**
- [Problema ou necessidade do cliente identificada nas ingestões]

**Objetivos do projeto:**
- [Objetivo mensurável que o projeto entrega]

### 1.4. Cronograma detalhado

| Sprint | Período | Entregas principais | Status |
|---|---|---|---|
| Sprint [N] | [Datas inferidas ou N/D] | [Tarefas da sprint extraídas do contexto] | [Concluído / Em andamento / Planejado] |

### 1.5. Responsáveis e atribuições

| Papel | Responsabilidade |
|---|---|
| Gerente de Dados — CITi | Gestão do projeto, comunicação com o cliente, entrega das sprints |
| Analista de Dados — CITi | [Responsabilidades identificadas no contexto] |
| Representante — {cliente} | Validações, fornecimento de dados e acesso aos sistemas |

---

## 2. Arquitetura da Solução

[Parágrafo descrevendo a abordagem técnica geral do projeto.]

### 2.1. Requisitos Funcionais e Não Funcionais

**Funcionais:**
- [Requisito funcional identificado no contexto]

**Não funcionais:**
- [Requisito de performance, segurança, disponibilidade ou escalabilidade identificado]

### 2.2. Tecnologias e Ferramentas do Projeto

| Tecnologia/Ferramenta | Finalidade |
|---|---|
| [Tecnologia extraída das ingestões] | [Para que é usada no projeto] |

### 2.3. Metodologia

Scrum adaptado com sprints semanais ou quinzenais. [Complemente com informações do contexto sobre frequência e formato das sprints.]

### 2.4. Rituais da Equipe e Meios de Comunicação

- **Daily / Sync:** [Frequência e canal identificados no contexto, ou: A definir]
- **Repasse semanal com cliente:** [Canal e dia identificados, ou: Google Meet — dia a definir]
- **Comunicação assíncrona:** [Ferramenta identificada no contexto, ou: WhatsApp / e-mail]

### 2.5. Decisões Estratégicas do Projeto

- [Decisão técnica ou de escopo tomada ao longo do projeto, identificada nas ingestões]

---

## 3. Projeto de Dados

[Parágrafo descrevendo como os dados são armazenados, gerenciados e processados.]

### 3.1. Estrutura de Banco de Dados

[Descreva as tabelas, coleções ou estruturas de dados identificadas no contexto. Se não houver detalhe, descreva o banco de dados usado e seu propósito.]

### 3.2. Diagrama de Fluxo de Dados / Data Lineage

[Descreva em texto o fluxo: fonte dos dados → transformações → destino/saída. Use setas (→) para representar o fluxo.]

Exemplo extraído do contexto:
[Fonte de dados] → [Processamento/ETL] → [Destino ou visualização]

### 3.3. Automações

- [Automação identificada no contexto — ex: pipeline agendado, trigger, job recorrente]

---

## 4. Qualidade de Dados

[Parágrafo introdutório sobre a abordagem de qualidade adotada no projeto.]

### 4.1. Dicionário de Dados

| Campo | Tipo | Descrição | Regra de negócio |
|---|---|---|---|
| [Campo identificado no contexto] | [Tipo] | [Descrição] | [Regra se houver] |

### 4.2. Arquitetura de Pipeline de ETL

[Descreva as etapas de extração, transformação e carga identificadas no contexto.]

- **Extração:** [Fonte e método]
- **Transformação:** [Limpeza, normalização, cálculos aplicados]
- **Carga:** [Destino final dos dados tratados]

### 4.3. Regras de Qualidade de Dados

- [Regra de validação identificada — ex: campos obrigatórios, formatos esperados, tratamento de nulos]

### 4.4. Credenciais dos Dados (ENVs e Keys)

As credenciais de acesso aos sistemas e bancos de dados estão armazenadas como variáveis de ambiente e não são expostas neste documento. [Liste os sistemas que requerem credenciais, sem expor valores.]

---

## 5. Design de Interfaces

[Descreva como as partes do sistema se comunicam entre si e com sistemas externos.]

### 5.1. Formatos de Estruturas de Dados

[Descreva os formatos de dados trocados entre componentes — ex: JSON, CSV, DataFrame, API response.]

### 5.2. Protocolos e Especificações das APIs

[Liste APIs externas ou internas usadas, com endpoint principal e finalidade, se identificados no contexto.]

---

## 6. Documentação de Modelo

[Inclua esta seção apenas se o projeto envolver modelo preditivo ou agente de IA. Caso contrário: "Não aplicável a este projeto."]

### 6.1. Definição do Modelo de Ciência de Dados

[Descreva o tipo de modelo, o problema que resolve e o output esperado.]

### 6.2. Algoritmos e Parâmetros

[Liste algoritmos usados e principais hiperparâmetros ou configurações.]

### 6.3. Métricas de Desempenho e Testes

[Liste as métricas de avaliação usadas e os resultados obtidos, se disponíveis no contexto.]

---

## 7. Interface do Usuário

[Inclua se o projeto tiver frontend ou dashboard. Caso contrário: "Não aplicável a este projeto."]

### 7.1. Fluxos de Trabalho e Interação

[Descreva o fluxo principal do usuário dentro do sistema.]

### 7.2. Modelos de Telas Principais

[Descreva as telas ou visualizações principais em texto — ex: Dashboard de vendas com filtros por período e região.]

### 7.3. User Stories

- **Como** [tipo de usuário], **quero** [ação], **para** [benefício].

---

## 8. Deploy

### 8.1. Organização do Deploy

[Descreva onde e como o projeto é deployado — ex: cloud, on-premise, ferramenta de BI, script agendado.]

| Componente | Ambiente | Tecnologia |
|---|---|---|
| [Componente] | [Produção / Homologação] | [Tecnologia identificada] |

### 8.2. Manutenção do Deploy

[Descreva a frequência e responsável pela manutenção. Ex: manutenção quinzenal pelo time CITi, com comunicação prévia ao cliente.]

---

## 9. Glossário

| Termo | Definição |
|---|---|
| [Termo técnico identificado no contexto] | [Definição clara para o cliente] |

---

*Documento gerado automaticamente pelo DocuData — CITi · Centro de Informática, UFPE*

---
Contexto de todas as ingestões do projeto:
{contexto}""",
}


def _detect_changes(ingestions: list) -> str:
    """Compare consecutive sprints to track exactly when each technology change happened."""
    sprints = sorted({ing.get("sprint_number", 0) for ing in ingestions})
    if len(sprints) < 2:
        return ""

    def get_techs(sprint_num: int) -> set[str]:
        result: set[str] = set()
        for ing in ingestions:
            if ing.get("sprint_number") == sprint_num:
                for t in (ing.get("extracted_content") or {}).get("tecnologias") or []:
                    result.add(t.lower())
        return result

    changes_by_transition: list[tuple] = []
    prev_techs = get_techs(sprints[0])
    for i in range(1, len(sprints)):
        curr_techs = get_techs(sprints[i])
        added = curr_techs - prev_techs
        removed = prev_techs - curr_techs
        if added or removed:
            changes_by_transition.append((sprints[i - 1], sprints[i], added, removed))
        prev_techs = curr_techs

    if not changes_by_transition:
        return ""

    lines = [
        "--- MUDANÇAS DETECTADAS ENTRE SPRINTS ---",
        "ATENÇÃO PARA O MODELO: Use o estado da sprint mais recente como ESTADO ATUAL.",
    ]
    for s_from, s_to, added, removed in changes_by_transition:
        parts = [f"Sprint {s_from} → Sprint {s_to}:"]
        if added:
            parts.append(f"adicionado: {', '.join(sorted(added))}")
        if removed:
            parts.append(f"removido: {', '.join(sorted(removed))}")
        lines.append(" | ".join(parts))
    return "\n".join(lines)


def _validar_contexto_suficiente(tipo_doc: str, ingestions: list) -> tuple[bool, str]:
    """Verifica se há contexto mínimo para gerar o documento sem risco de alucinação.

    Tipos ingestion-only (ata_reuniao, planning, daily) são sempre válidos — a ingestão
    é criada imediatamente antes da geração pelo sprint_docs.py.
    """
    # Tipos ancorados em ingestão recém-criada: sempre válidos
    if tipo_doc in ("ata_reuniao", "planning", "daily"):
        return True, ""

    # Fallback universal para todos os outros tipos
    if not ingestions:
        return False, (
            "Nenhuma ingestão encontrada para este escopo. "
            "Faça upload de pelo menos um arquivo antes de gerar este documento."
        )

    if tipo_doc == "log_decisoes":
        tem_decisoes = any(
            (i.get("extracted_content") or {}).get("decisoes")
            for i in ingestions
        )
        if not tem_decisoes:
            return False, (
                "Nenhuma decisão técnica foi identificada nas ingestões desta sprint/projeto. "
                "Faça upload de arquivos que contenham decisões tomadas para que o Log de Decisões tenha substância."
            )

    elif tipo_doc == "documentacao_final":
        sprints_com_dados = {
            i.get("sprint_number")
            for i in ingestions
            if i.get("extracted_content")
        }
        if len(sprints_com_dados) < 2:
            return False, (
                "A Documentação Final precisa de dados de pelo menos 2 sprints para ter substância. "
                "Continue ingerindo arquivos ao longo do projeto."
            )

    return True, ""


def buscar_ingestions(state: GenerationState) -> dict:
    client = get_client()
    tipo_doc = state["tipo_doc"]

    if tipo_doc in ("ata_reuniao", "planning", "daily"):
        # ingestion-only: usa apenas a ingestão ancorada (criada pelo sprint_docs.py)
        response = (
            client.table("ingestions")
            .select("*")
            .eq("id", state["ingestion_id"])
            .eq("project_id", state["projeto_id"])
            .execute()
        )
    elif tipo_doc in ("repasse_semanal", "retrospectiva", "review"):
        # sprint-scoped: todas as ingestões da sprint selecionada
        response = (
            client.table("ingestions")
            .select("*")
            .eq("project_id", state["projeto_id"])
            .eq("sprint_number", state["sprint_numero"])
            .execute()
        )
    else:
        # project-wide: log_decisoes, adr, onboarding, documentacao_final
        response = (
            client.table("ingestions")
            .select("*")
            .eq("project_id", state["projeto_id"])
            .order("sprint_number", desc=False)
            .execute()
        )

    ingestions = response.data or []
    valid, reason = _validar_contexto_suficiente(tipo_doc, ingestions)
    if not valid:
        return {"ingestions": [], "erro_contexto": reason}
    return {"ingestions": ingestions, "erro_contexto": None}


_CAMPOS_LABELS = {
    "campos_review": "DADOS ESTRUTURADOS DA REVIEW (preenchidos pelo gerente)",
    "campos_retrospectiva": "DADOS ESTRUTURADOS DA RETROSPECTIVA (preenchidos pelo gerente)",
    "campos_planning": "DADOS ESTRUTURADOS DO PLANNING (preenchidos pelo gerente)",
    "campos_daily": "DADOS ESTRUTURADOS DA DAILY (preenchidos pelo gerente)",
}

_CAMPOS_FIELD_LABELS = {
    # review
    "percepcao_cliente": "Percepção do cliente",
    "sinal_satisfacao": "Sinal de satisfação",
    "pedidos_fora_escopo": "Pedidos fora do escopo (texto)",
    "squad": "Squad (membros e papéis)",
    "periodo_inicio": "Período início",
    "periodo_fim": "Período fim",
    "subarea": "Subárea",
    "itens_planejados_entregues": "Planejado vs Entregue",
    "percentual_itens_prontos": "% de itens com Pronto cumprido",
    "pedidos_fora_escopo_itens": "Pedidos fora do escopo (tabela)",
    "itens_proxima_sprint": "Itens para a próxima sprint",
    # retrospectiva
    "o_que_funcionou": "O que funcionou",
    "o_que_nao_funcionou": "O que não funcionou",
    "causa_raiz_impacto": "Causa raiz × Impacto",
    "acoes_melhoria": "Ações de melhoria",
    "houve_pedido_fora_escopo": "Houve pedido fora de escopo?",
    "status_pedido_fora_escopo": "Status do pedido fora de escopo",
    "pedido_fora_escopo_status": "Status do pedido fora de escopo",
}


def _serialize_campos(tipo: str, campos: dict) -> str:
    """Serializa um sub-dict campos_* em bloco de texto legível para o LLM."""
    label = _CAMPOS_LABELS.get(tipo, tipo.upper())
    lines = [f"[{label}]"]
    for field, value in campos.items():
        if value is None or value == "" or value == []:
            continue
        field_label = _CAMPOS_FIELD_LABELS.get(field, field)
        if isinstance(value, list):
            if not value:
                continue
            formatted = []
            for item in value:
                if isinstance(item, dict):
                    formatted.append(" | ".join(
                        f"{k}: {v}" for k, v in item.items() if v is not None and v != ""
                    ))
                else:
                    formatted.append(str(item))
            lines.append(f"{field_label}: {'; '.join(formatted)}")
        else:
            lines.append(f"{field_label}: {value}")
    return "\n".join(lines) if len(lines) > 1 else ""


_SPRINT_SCOPED_TYPES = {"repasse_semanal", "retrospectiva", "review", "planning"}


def _bloco_kanban_tasks(projeto_id: str, sprint_numero: int) -> str:
    """Retorna bloco de texto com o kanban de tasks da sprint, ou string vazia."""
    try:
        client = get_client()
        sprint_resp = (
            client.table("sprints")
            .select("id")
            .eq("project_id", projeto_id)
            .eq("numero", sprint_numero)
            .limit(1)
            .execute()
        )
        if not sprint_resp.data:
            return ""
        sprint_id = sprint_resp.data[0]["id"]

        tasks_resp = (
            client.table("tasks")
            .select("titulo, pontos, coluna_kanban, bloqueado, operacional_id")
            .eq("sprint_id", sprint_id)
            .order("coluna_kanban")
            .order("ordem")
            .execute()
        )
        tasks = tasks_resp.data or []
        if not tasks:
            return ""

        linhas = [f"--- Backlog Kanban da Sprint {sprint_numero} ---"]
        for t in tasks:
            status = t["coluna_kanban"].replace("_", " ")
            bloq = " [BLOQUEADA]" if t.get("bloqueado") else ""
            linhas.append(f"- [{status}] {t['titulo']} ({t['pontos']}pt){bloq}")
        return "\n".join(linhas)
    except Exception:
        return ""


def _bloco_entregue_pendente(projeto_id: str, sprint_numero: int) -> str:
    """Tabela objetiva de entregue/pendente calculada do kanban real da
    sprint — a mesma fonte que pré-preenche 'planejado vs entregue' na
    Review (services.sprints.compute_planejado_vs_entregue), recalculada do
    zero aqui. Dá ao Repasse Semanal um sinal confiável de status sem
    depender de uma Review já ter sido gerada, nem da IA inferir 'concluída
    = entregue' a partir do nome cru da coluna."""
    try:
        itens = compute_planejado_vs_entregue(get_client(), projeto_id, sprint_numero)
    except Exception:
        return ""
    if not itens:
        return ""
    linhas = [f"--- Entregue vs Pendente da Sprint {sprint_numero} (calculado do kanban) ---"]
    for item in itens:
        status = "Entregue" if item["entregue"] == "S" else "Pendente"
        linhas.append(f"- [{status}] {item['item']}")
    return "\n".join(linhas)


def compilar_contexto(state: GenerationState) -> dict:
    partes = []
    for ing in state["ingestions"]:
        content = ing.get("extracted_content") or {}
        sprint = ing.get("sprint_number", "?")
        nome = ing.get("file_name", "arquivo")
        tipo_doc = ing.get("tipo_documentacao")  # planning | daily | review | outro | None

        tarefas = ", ".join(content.get("tarefas") or [])
        decisoes = ", ".join(content.get("decisoes") or [])
        problemas = ", ".join(content.get("problemas") or [])
        proximos = ", ".join(content.get("proximos_passos") or [])
        tecnologias = ", ".join(content.get("tecnologias") or [])
        tecnologias_removidas = ", ".join(content.get("tecnologias_removidas") or [])

        header = f"--- Sprint {sprint} | {nome}"
        if tipo_doc:
            header += f" | TIPO: {tipo_doc.upper()}"
        header += " ---"

        bloco = (
            f"{header}\n"
            f"Resumo: {content.get('resumo', '')}\n"
            f"Tarefas: {tarefas}\n"
            f"Decisoes: {decisoes}\n"
            f"Problemas: {problemas}\n"
            f"Contexto do cliente: {content.get('contexto_cliente', '')}\n"
            f"Tecnologias: {tecnologias}\n"
            f"Tecnologias removidas: {tecnologias_removidas}\n"
            f"Proximos passos: {proximos}"
        )

        if tipo_doc == "commit":
            repositorio = ing.get("source_repository_full_name") or content.get("_meta_repository")
            branch = ing.get("source_branch") or content.get("_meta_branch")
            sha = ing.get("source_commit_sha") or content.get("_meta_commit_sha")
            url = ing.get("source_url") or content.get("_meta_commit_url")
            origem = repositorio or "Origem não registrada (legado)"
            autor = content.get("_meta_autor") or "não registrado"
            autor_login = content.get("_meta_autor_login")
            committer = content.get("_meta_committer")
            committer_login = content.get("_meta_committer_login")
            pusher = content.get("_meta_pusher") or content.get("_meta_sender")
            diff_stat = ing.get("source_diff_stat")
            identidade_autor = f"{autor} (@{autor_login})" if autor_login else autor
            detalhes_commit = [
                f"Origem: {origem}",
                f"Branch: {branch or 'não registrada'}",
                f"Commit: {sha or nome}{f' — {url}' if url else ''}",
                f"Autor e data: {identidade_autor} — {content.get('_meta_data_commit', 'não registrada')}",
                f"Mensagem do commit: {content.get('_meta_commit_msg', '')}",
            ]
            if committer:
                identidade_committer = (
                    f"{committer} (@{committer_login})" if committer_login else committer
                )
                detalhes_commit.append(f"Committer: {identidade_committer}")
            if pusher:
                detalhes_commit.append(f"Push enviado por: {pusher}")
            if diff_stat:
                detalhes_commit.append(f"Resumo das alterações: {diff_stat}")
            bloco += "\n" + "\n".join(detalhes_commit)

        # Serializa sub-dicts campos_* para que o LLM os veja durante a geração
        for campo_key in ("campos_review", "campos_retrospectiva", "campos_planning", "campos_daily"):
            campos = content.get(campo_key)
            if campos:
                serialized = _serialize_campos(campo_key, campos)
                if serialized:
                    bloco += f"\n{serialized}"

        partes.append(bloco)

    changes = _detect_changes(state["ingestions"])
    if changes:
        partes.append(changes)

    # Adiciona bloco de kanban de tasks para docs sprint-scoped
    if state.get("tipo_doc") in _SPRINT_SCOPED_TYPES and state.get("sprint_numero"):
        bloco = _bloco_kanban_tasks(state["projeto_id"], state["sprint_numero"])
        if bloco:
            partes.append(bloco)

    # Repasse Semanal não passa por um formulário próprio (como a Review) que
    # já traga entregue/pendente pronto — calcula aqui, sempre fresco.
    if state.get("tipo_doc") == "repasse_semanal" and state.get("sprint_numero"):
        bloco_status = _bloco_entregue_pendente(state["projeto_id"], state["sprint_numero"])
        if bloco_status:
            partes.append(bloco_status)

    contexto = "\n\n".join(partes) if partes else "Nenhuma ingestão encontrada para este projeto/sprint."
    return {"contexto": contexto}


async def gerar_documento(state: GenerationState) -> dict:
    template = _PROMPTS[state["tipo_doc"]].replace(
        "{contexto}", _NO_HALLUCINATE + "\n\n{contexto}"
    )
    prompt = ChatPromptTemplate.from_template(template)
    llm = _make_llm(state["api_key"])

    contexto = state["contexto"]
    obs = (state.get("observacoes") or "").strip()
    if obs:
        contexto = contexto + f"\n\n--- Observações adicionais do gerente ---\n{obs}"

    formatted = await prompt.ainvoke({
        "projeto_nome": state["projeto_nome"],
        "cliente": state["cliente"],
        "sprint_numero": state.get("sprint_numero"),
        "data_atual": state.get("data_atual", datetime.now().strftime("%d/%m/%Y")),
        "contexto": contexto,
    })
    response = await llm.ainvoke(formatted)

    # Gemini 3.x pode retornar content como lista de blocos em vez de string
    raw = response.content
    if isinstance(raw, list):
        documento = "".join(
            b.get("text", "") if isinstance(b, dict) else str(b) for b in raw
        )
    else:
        documento = raw

    return {
        "documento": documento,
    }


async def salvar_documento(state: GenerationState) -> dict:
    client = get_client()
    row = {
        "project_id": state["projeto_id"],
        "doc_type": state["tipo_doc"],
        "sprint_number": state.get("sprint_numero"),
        "content": state["documento"],
    }
    if state.get("data_referencia"):
        row["created_at"] = state["data_referencia"]
    response = client.table("generated_docs").insert(row).execute()
    if not response.data:
        raise RuntimeError("Failed to save generated document")
    return {"doc_id": response.data[0].get("id")}


_builder = StateGraph(GenerationState)
_builder.add_node("buscar_ingestions", buscar_ingestions)
_builder.add_node("compilar_contexto", compilar_contexto)
_builder.add_node("gerar_documento", gerar_documento)
_builder.add_node("salvar_documento", salvar_documento)

_builder.add_edge(START, "buscar_ingestions")
_builder.add_edge("buscar_ingestions", "compilar_contexto")
_builder.add_edge("compilar_contexto", "gerar_documento")
_builder.add_edge("gerar_documento", "salvar_documento")
_builder.add_edge("salvar_documento", END)

generation_graph = _builder.compile()
