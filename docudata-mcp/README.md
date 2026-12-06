# MCP do DocuData

Servidor MCP local que lê o banco de produção do DocuData. Ele só lê:
- toda escrita (insert, update, upsert, delete, rpc) é bloqueada no cliente;
- colunas com segredo (senha, tokens, chaves de API) nunca saem nas respostas.

As credenciais vêm de `docudata-backend/.env`, as mesmas do backend. Os números saem das mesmas funções do backend (Painel, Performance, Métricas e Acompanhamento), então batem com a tela.

## Instalar

```bash
../docudata-backend/.venv/bin/pip install -r requirements.txt
claude mcp add docudata --scope user -- "$(cd ../docudata-backend && pwd)/.venv/bin/python" "$(pwd)/server.py"
```

No Claude Desktop, coloque o mesmo comando em `claude_desktop_config.json`, em `mcpServers`.

## Ferramentas

| Ferramenta | O que traz |
|---|---|
| `projetos` | Projetos, com cliente, subárea, datas, modo de trabalho e gerentes |
| `resumo_projeto` | O Painel inteiro: prazo × escopo, desvio, travadas, fluxo, tempo por fase. Traz também SPI por sprint, funcionalidades e tasks por status, e a saúde do projeto |
| `funcionalidades` | Funcionalidades (features) com status e aprovação, tasks, início e fim, horas em cada status e cycle time |
| `tasks` | Tasks feitas ou em andamento, filtradas por projeto, pessoa, sprint, coluna ou data. Traz totais por pessoa e cycle time |
| `metricas` | SPI, throughput, cycle time p50/p85 e performance por operacional |
| `avaliacoes_gerente` | Notas que os gerentes deram (perguntas 1 a 7), com quem avaliou e as edições |
| `performance` | Ranking da tela Performance (Entrega, Gerente, Qualidade, Autonomia e nota final), com a explicação da conta |
| `historico_pessoa` | Linha do tempo da nota de uma pessoa: cada evento, quando aconteceu e quanto pesou |
| `acompanhamento` | Visão de todos os projetos da subárea |
| `documentos` | Documentos gerados e arquivos enviados por projeto ou gerente, com a contagem por gerente |
| `documento` | Conteúdo completo de um documento |
| `documentacao` | O que o squad registrou num projeto, já lido e por sprint: dailies (o que cada operacional fez), planning, review, retro, atas e uploads; `incluir_gerados=True` traz também o markdown gerado |
| `foto` | Foto de perfil de uma pessoa pelo nome (aceita parte do nome); `completa=True` traz a versão maior |
| `tabelas` / `consultar` | Lista o schema e faz SELECT livre em qualquer tabela, para o que as ferramentas acima não cobrem |

**Limitação:** o banco não guarda quem gerou cada documento. Por isso, o "gerente" de um documento é o gerente vinculado ao projeto (`projeto_gerentes`).
