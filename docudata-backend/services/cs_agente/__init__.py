"""Agente da cronologia do CS: lê o que existe sobre um projeto, guarda retratos da situação e faz perguntas.

Ordem de uma rodada (fila.processar_projeto): extrai os documentos novos, preenche os campos do onboarding, confere o
escopo e, se algo mudou, escreve um retrato. O agente só lê as tabelas da operação; escreve apenas nas da migração v46.
"""
