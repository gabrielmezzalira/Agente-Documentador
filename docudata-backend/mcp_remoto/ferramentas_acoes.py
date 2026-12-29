"""Ações do MCP por pessoa. Mandam o mesmo corpo que o site manda; onde a rota
aceita `autor`, o histórico mostra "<nome> (via Claude)"."""
import json

from mcp.server.mcpserver.exceptions import ToolError
from mcp_types import ToolAnnotations

from mcp_remoto import chamada
from mcp_remoto import confirmacao as conf

ACAO = ToolAnnotations(readOnlyHint=False, destructiveHint=False)
SENSIVEL = ToolAnnotations(readOnlyHint=False, destructiveHint=True)


async def _ctx(projeto: str):
    pessoa = chamada.pessoa_atual()
    return pessoa, await chamada.projeto(pessoa, projeto)


def _form(**campos) -> dict:
    """Multipart do FastAPI: tudo vira texto, listas viram JSON, None fica de fora."""
    saida = {}
    for k, v in campos.items():
        if v is None:
            continue
        saida[k] = json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else ("true" if v is True else "false" if v is False else str(v))
    return saida


# ---------- Kanban ----------

async def criar_task(projeto: str, titulo: str, funcionalidade_id: str, descricao: str | None = None,
                     sprint: int | None = None, operacional_id: str | None = None, material_apoio: str | None = None,
                     checklist: list[dict] | None = None, requer_aprovacao: bool = False, nivel_gerente: int | None = None) -> dict:
    """Cria uma task. funcionalidade_id é obrigatório (veja `funcionalidades`). checklist: [{texto, done}]."""
    pessoa, p = await _ctx(projeto)
    corpo = {"project_id": p["id"], "titulo": titulo, "funcionalidade_id": funcionalidade_id, "descricao": descricao,
             "sprint_id": (await chamada.sprint(pessoa, p["id"], sprint))["id"] if sprint is not None else None,
             "operacional_id": operacional_id, "material_apoio": material_apoio, "checklist": checklist,
             "requer_aprovacao": requer_aprovacao, "nivel_gerente": nivel_gerente}
    return await chamada.chamar("POST", "/tasks", pessoa=pessoa, json={k: v for k, v in corpo.items() if v is not None})


async def editar_task(task_id: str, titulo: str | None = None, descricao: str | None = None,
                      material_apoio: str | None = None, checklist: list[dict] | None = None,
                      operacional_id: str | None = None, bloqueado: bool | None = None,
                      motivo_bloqueio: str | None = None) -> dict:
    """Edita campos de uma task. Só manda o que você passar."""
    pessoa = chamada.pessoa_atual()
    corpo = {"titulo": titulo, "descricao": descricao, "material_apoio": material_apoio, "checklist": checklist,
             "operacional_id": operacional_id, "bloqueado": bloqueado, "motivo_bloqueio": motivo_bloqueio}
    corpo = {k: v for k, v in corpo.items() if v is not None}
    corpo["autor"] = chamada.autor(pessoa)
    return await chamada.chamar("PATCH", f"/tasks/{task_id}", pessoa=pessoa, json=corpo)


async def mover_task(task_id: str, coluna: str, motivo: str | None = None) -> dict:
    """Move a task. coluna: planejado | em_andamento | pendente_aprovacao | concluida."""
    pessoa = chamada.pessoa_atual()
    return await chamada.chamar("POST", f"/tasks/{task_id}/mover", pessoa=pessoa,
                                params={"coluna_destino": coluna, "autor": chamada.autor(pessoa), "motivo": motivo})


async def puxar_task(task_id: str) -> dict:
    """Puxa uma task da fila para você (projetos em modo Pull)."""
    return await chamada.chamar("POST", f"/tasks/{task_id}/puxar", pessoa=chamada.pessoa_atual())


async def devolver_task(task_id: str) -> dict:
    """Devolve para a fila uma task que você puxou."""
    return await chamada.chamar("POST", f"/tasks/{task_id}/devolver", pessoa=chamada.pessoa_atual())


# ---------- Registros da sprint ----------

async def registrar_daily(projeto: str, sprint: int, data: str, feito: str, proximo: str, impedimentos: str | None = None) -> dict:
    """Registra uma daily. data: AAAA-MM-DD."""
    pessoa, p = await _ctx(projeto)
    return await chamada.chamar("POST", "/sprint-docs/daily", pessoa=pessoa, data=_form(
        projeto_id=p["id"], sprint_numero=sprint, data=data, feito=feito, proximo=proximo, impedimentos=impedimentos))


async def registrar_planning(projeto: str, sprint: int, descricao: str, squad: str, periodo_inicio: str, periodo_fim: str,
                             horas_disponiveis: int, horas_estimadas: int, itens_backlog: list[dict],
                             dependencias: list[dict] | None = None, riscos: list[dict] | None = None,
                             carry_over: list[dict] | None = None, contexto_livre: str | None = None) -> dict:
    """Registra a planning. itens_backlog: [{item, prazo?, criterio?}] (mínimo 1).
    dependencias: [{item, prazo?, consequencia?, confianca?}]. riscos: [{risco, consequencia?}]. carry_over: [{item, causa_raiz?}]."""
    pessoa, p = await _ctx(projeto)
    return await chamada.chamar("POST", "/sprint-docs/planning", pessoa=pessoa, data=_form(
        projeto_id=p["id"], sprint_numero=sprint, descricao=descricao, squad=squad, periodo_inicio=periodo_inicio,
        periodo_fim=periodo_fim, horas_disponiveis=horas_disponiveis, horas_estimadas=horas_estimadas,
        itens_backlog=itens_backlog, dependencias_items=dependencias or [], riscos_items=riscos or [],
        carry_over_items=carry_over or [], sem_dependencias=not dependencias, sem_riscos=not riscos,
        sem_carry_over=not carry_over, contexto_livre=contexto_livre))


async def registrar_review(projeto: str, sprint: int, observacoes: str, percepcao_cliente: str, sinal_satisfacao: str,
                           squad: str, periodo_inicio: str, periodo_fim: str, subarea: str,
                           itens_planejados_entregues: list[dict], percentual_itens_prontos: str,
                           pedidos_fora_escopo: list[dict] | None = None, itens_proxima_sprint: list[dict] | None = None) -> dict:
    """Registra a review. subarea: desenvolvimento | dados | produto (campo do template).
    itens_planejados_entregues: [{item, entregue, motivo_nao, causa_raiz_num}] (mínimo 1). percentual_itens_prontos: ex. "8 de 10 = 80%".
    pedidos_fora_escopo: [{data, descricao, status}]. itens_proxima_sprint: [{item, causa_raiz_num}]."""
    pessoa, p = await _ctx(projeto)
    return await chamada.chamar("POST", "/sprint-docs/review", pessoa=pessoa, data=_form(
        projeto_id=p["id"], sprint_numero=sprint, observacoes=observacoes, percepcao_cliente=percepcao_cliente,
        sinal_satisfacao=sinal_satisfacao, squad=squad, periodo_inicio=periodo_inicio, periodo_fim=periodo_fim,
        subarea=subarea, itens_planejados_entregues=itens_planejados_entregues,
        percentual_itens_prontos=percentual_itens_prontos, pedidos_fora_escopo_itens=pedidos_fora_escopo or [],
        itens_proxima_sprint=itens_proxima_sprint or [], sem_pedidos_fora_escopo=not pedidos_fora_escopo,
        sem_itens_proxima_sprint=not itens_proxima_sprint))


async def registrar_retro(projeto: str, sprint: int, o_que_funcionou: list[str], o_que_nao_funcionou: list[str],
                          causa_raiz_impacto: list[dict] | None = None, acoes_melhoria: list[dict] | None = None,
                          observacoes: str | None = None, squad: str | None = None, periodo_inicio: str | None = None,
                          periodo_fim: str | None = None, subarea: str | None = None,
                          houve_pedido_fora_escopo: str | None = None, status_pedido_fora_escopo: str | None = None) -> dict:
    """Registra a retrospectiva. o_que_funcionou e o_que_nao_funcionou: mínimo 1 item cada.
    causa_raiz_impacto: [{causa_raiz_num, impacto}]. acoes_melhoria: [{acao, responsavel, prazo}] (máx. 2). houve_pedido_fora_escopo: sim | nao."""
    pessoa, p = await _ctx(projeto)
    return await chamada.chamar("POST", "/sprint-docs/retrospectiva", pessoa=pessoa, data=_form(
        projeto_id=p["id"], sprint_numero=sprint, o_que_funcionou=o_que_funcionou, o_que_nao_funcionou=o_que_nao_funcionou,
        causa_raiz_impacto=causa_raiz_impacto or [], acoes_melhoria=acoes_melhoria or [], observacoes=observacoes,
        squad=squad, periodo_inicio=periodo_inicio, periodo_fim=periodo_fim, subarea=subarea,
        houve_pedido_fora_escopo=houve_pedido_fora_escopo, status_pedido_fora_escopo=status_pedido_fora_escopo))


async def registrar_ata(projeto: str, sprint: int, texto: str, titulo: str = "ata") -> dict:
    """Registra uma ata a partir do texto (vira um anexo .txt, como subir o arquivo no site)."""
    pessoa, p = await _ctx(projeto)
    return await chamada.chamar("POST", "/sprint-docs/ata", pessoa=pessoa,
                                data=_form(projeto_id=p["id"], sprint_numero=sprint),
                                files={"anexo": (f"{titulo}.txt", texto.encode("utf-8"), "text/plain")})


async def gerar_documento(projeto: str, tipo_doc: str, sprint: int | None = None, observacoes: str | None = None,
                          ingestion_id: str | None = None) -> dict:
    """Gera um documento. tipo_doc: repasse_semanal | retrospectiva | log_decisoes | documentacao_final |
    ata_reuniao | onboarding (Passagem de Projeto) | planning | daily | review.
    Exigem sprint: repasse_semanal, retrospectiva, review.
    Exigem ingestion_id (o id vem da ferramenta `documentacao`): ata_reuniao, planning, daily."""
    pessoa, p = await _ctx(projeto)
    corpo = {"projeto_id": p["id"], "tipo_doc": tipo_doc, "sprint_numero": sprint, "observacoes": observacoes,
             "ingestion_id": ingestion_id}
    return await chamada.chamar("POST", "/generate", pessoa=pessoa, json={k: v for k, v in corpo.items() if v is not None})


# ---------- Aprovação ----------

async def aprovar_task(task_id: str) -> dict:
    """(Gerente) Aprova uma task em Pendente de aprovação."""
    pessoa = chamada.pessoa_atual()
    return await chamada.chamar("POST", f"/tasks/{task_id}/aprovar", pessoa=pessoa, params={"autor": chamada.autor(pessoa)})


async def concluir_funcionalidade(funcionalidade_id: str) -> dict:
    """(Gerente) Leva a funcionalidade para Concluído (e aprova), independente das tasks."""
    pessoa = chamada.pessoa_atual()
    return await chamada.chamar("PATCH", f"/funcionalidades/{funcionalidade_id}", pessoa=pessoa,
                                json={"status": "concluida", "autor": chamada.autor(pessoa)})


async def criar_funcionalidade(projeto: str, id_funcional: str, titulo: str, criterios_aceite: list[str], sprint_alvo: int,
                               descricao: str | None = None, prioridade: str = "should", responsavel: str | None = None) -> dict:
    """(Gerente) Cria uma funcionalidade no escopo. id_funcional: ex. "F06". criterios_aceite: mínimo 1.
    prioridade: must | should | could | wont. sprint_alvo: número da sprint."""
    pessoa, p = await _ctx(projeto)
    corpo = {"project_id": p["id"], "id_funcional": id_funcional, "titulo": titulo, "criterios_aceite": criterios_aceite,
             "sprint_alvo": str(sprint_alvo), "prioridade": prioridade, "descricao": descricao, "responsavel": responsavel}
    return await chamada.chamar("POST", "/funcionalidades", pessoa=pessoa, json={k: v for k, v in corpo.items() if v is not None})


# ---------- Propostas e solicitações ----------

async def propor_melhoria(projeto: str, titulo: str, valor_cliente: str, esforco: int) -> dict:
    """Propõe uma melhoria (projetos PTA)."""
    pessoa, p = await _ctx(projeto)
    return await chamada.chamar("POST", f"/projects/{p['id']}/propostas", pessoa=pessoa,
                                json={"titulo": titulo, "valor_cliente": valor_cliente, "esforco": esforco})


async def decidir_proposta(proposta_id: str, acao: str, motivo: str | None = None) -> dict:
    """(Gerente) Decide uma proposta. acao: aprovar | recusar | adiar (recusar exige motivo)."""
    corpo = {"acao": acao, **({"motivo": motivo} if motivo else {})}
    return await chamada.chamar("POST", f"/propostas/{proposta_id}/decisao", pessoa=chamada.pessoa_atual(), json=corpo)


async def pedir_task_extra(operacional_id: str, sugestao: str | None = None) -> dict:
    """Pede ao gerente uma task a mais (solicitação de task)."""
    corpo = {"operacional_id": operacional_id, **({"sugestao": sugestao} if sugestao else {})}
    return await chamada.chamar("POST", "/solicitacoes-task", pessoa=chamada.pessoa_atual(), json=corpo)


async def responder_sugestao(sugestao_id: str, aceita: bool) -> dict:
    """Aceita ou recusa uma sugestão automática de task concluída."""
    return await chamada.chamar("PATCH", f"/tasks/sugestoes/{sugestao_id}", pessoa=chamada.pessoa_atual(), json={"aceita": aceita})


# ---------- Sensíveis: prévia + confirmação ----------

def _previa(pessoa: dict, ferramenta: str, args: dict, texto: str) -> dict:
    return {"previa": texto, "codigo_confirmacao": conf.gerar(pessoa["id"], ferramenta, args),
            "como_confirmar": "Mostre a prévia à pessoa. Se ela aceitar, chame de novo com os mesmos argumentos e confirmacao=<codigo_confirmacao>."}


def _conferir(pessoa: dict, ferramenta: str, args: dict, codigo: str) -> None:
    if not conf.conferir(pessoa["id"], ferramenta, args, codigo):
        raise ToolError(conf.RECUSA)


async def apagar_task(task_id: str, confirmacao: str | None = None) -> dict | None:
    """(Gerente) Apaga uma task. Sensível: primeiro devolve uma prévia e um código de confirmação."""
    pessoa, args = chamada.pessoa_atual(), {"task_id": task_id}
    if confirmacao is None:
        t = await chamada.chamar("GET", f"/tasks/{task_id}", pessoa=pessoa)
        return _previa(pessoa, "apagar_task", args, f"Apaga a task '{t['titulo']}'. Isso não dá para desfazer.")
    _conferir(pessoa, "apagar_task", args, confirmacao)
    return await chamada.chamar("DELETE", f"/tasks/{task_id}", pessoa=pessoa)


async def rejeitar_task(task_id: str, motivo: str, confirmacao: str | None = None) -> dict:
    """(Gerente) Rejeita uma task em Pendente de aprovação. Sensível: prévia + confirmação."""
    pessoa, args = chamada.pessoa_atual(), {"task_id": task_id, "motivo": motivo}
    if confirmacao is None:
        t = await chamada.chamar("GET", f"/tasks/{task_id}", pessoa=pessoa)
        return _previa(pessoa, "rejeitar_task", args,
                       f"Rejeita a task '{t['titulo']}' com o motivo \"{motivo}\". Em Atribuição ela volta para Em andamento "
                       "com o mesmo responsável; em Pull volta para a fila, sem dono. Nos dois casos a rejeição conta "
                       "como reabertura na Qualidade de quem entregou.")
    _conferir(pessoa, "rejeitar_task", args, confirmacao)
    return await chamada.chamar("POST", f"/tasks/{task_id}/rejeitar", pessoa=pessoa,
                                json={"motivo": motivo, "autor": chamada.autor(pessoa)})


async def reabrir_funcionalidade(funcionalidade_id: str, motivo: str, confirmacao: str | None = None) -> dict:
    """(Gerente) Tira a funcionalidade de Concluído. Sensível: prévia + confirmação."""
    pessoa, args = chamada.pessoa_atual(), {"funcionalidade_id": funcionalidade_id, "motivo": motivo}
    if confirmacao is None:
        f = await chamada.chamar("GET", f"/funcionalidades/{funcionalidade_id}", pessoa=pessoa)
        return _previa(pessoa, "reabrir_funcionalidade", args,
                       f"Tira '{f['titulo']}' de Concluído e remove a aprovação. O status volta a seguir as tasks.")
    _conferir(pessoa, "reabrir_funcionalidade", args, confirmacao)
    return await chamada.chamar("PATCH", f"/funcionalidades/{funcionalidade_id}", pessoa=pessoa,
                                json={"status": "em_andamento", "autor": chamada.autor(pessoa), "motivo": motivo})


ARQUETIPOS = {"padrao": "padrão", "consultoria_discovery": "consultoria e Discovery"}


async def editar_projeto(projeto: str, descricao: str | None = None, arquetipo: str | None = None,
                         confirmacao: str | None = None) -> dict:
    """(Gerente) Muda a descrição e/ou o arquétipo do projeto. arquetipo: padrao | consultoria_discovery.
    Sensível: prévia + confirmação."""
    if descricao is None and arquetipo is None:
        raise ToolError("Passe descricao, arquetipo ou os dois.")
    if arquetipo is not None and arquetipo not in ARQUETIPOS:
        raise ToolError("arquetipo deve ser padrao ou consultoria_discovery.")
    pessoa, p = await _ctx(projeto)
    args = {"projeto": p["id"], "descricao": descricao, "arquetipo": arquetipo}
    if confirmacao is None:
        partes = []
        if arquetipo is not None:
            partes.append(f"Arquétipo: {ARQUETIPOS.get(p.get('arquetipo') or 'padrao', p.get('arquetipo'))} → {ARQUETIPOS[arquetipo]}"
                          " (muda como a entrega do projeto é avaliada).")
        if descricao is not None:
            partes.append(f"Descrição: troca o texto atual ({len(p.get('description') or '')} caracteres) "
                          f"pelo novo ({len(descricao)} caracteres). O texto antigo não fica guardado.")
        return _previa(pessoa, "editar_projeto", args, f"Em {p['name']}: " + " ".join(partes))
    _conferir(pessoa, "editar_projeto", args, confirmacao)
    resultado = p
    if arquetipo is not None:
        resultado = await chamada.chamar("PATCH", f"/projects/{p['id']}/contrato", pessoa=pessoa, json={"arquetipo": arquetipo})
    if descricao is not None:
        resultado = await chamada.chamar("PATCH", f"/projects/{p['id']}/descricao", pessoa=pessoa, json={"description": descricao})
    return resultado


async def editar_funcionalidade(funcionalidade_id: str, titulo: str | None = None, descricao: str | None = None,
                                criterios_aceite: list[str] | None = None, prioridade: str | None = None,
                                responsavel: str | None = None, sprint_alvo: int | None = None,
                                confirmacao: str | None = None) -> dict:
    """(Gerente) Reescreve uma funcionalidade do escopo. Só muda o que você passar; status fica com
    concluir_funcionalidade e reabrir_funcionalidade. Sensível: prévia + confirmação."""
    pessoa = chamada.pessoa_atual()
    corpo = {"titulo": titulo, "descricao": descricao, "criterios_aceite": criterios_aceite, "prioridade": prioridade,
             "responsavel": responsavel, "sprint_alvo": None if sprint_alvo is None else str(sprint_alvo)}
    corpo = {k: v for k, v in corpo.items() if v is not None}
    if not corpo:
        raise ToolError("Passe ao menos um campo para mudar.")
    args = {"funcionalidade_id": funcionalidade_id, **corpo}
    if confirmacao is None:
        f = await chamada.chamar("GET", f"/funcionalidades/{funcionalidade_id}", pessoa=pessoa)
        mudancas = "; ".join(f"{k}: {json.dumps(f.get(k), ensure_ascii=False)} → {json.dumps(v, ensure_ascii=False)}"
                             for k, v in corpo.items())
        return _previa(pessoa, "editar_funcionalidade", args, f"Muda {f.get('id_funcional') or ''} '{f['titulo']}': {mudancas}.")
    _conferir(pessoa, "editar_funcionalidade", args, confirmacao)
    return await chamada.chamar("PATCH", f"/funcionalidades/{funcionalidade_id}", pessoa=pessoa,
                                json={**corpo, "autor": chamada.autor(pessoa)})


async def avaliar_operacional(projeto: str, sprint: int, operacional_id: str, resposta_1: int, resposta_2: int,
                              resposta_3: int, resposta_4: int, resposta_5: int | None, resposta_7: int | None,
                              resposta_6: int | None = None, confirmacao: str | None = None) -> dict:
    """(Gerente) Avaliação semanal de um operacional (respostas de 0 a 5, como no site). As respostas 5 (ajudou
    outros) e 7 (foi além do pedido) aceitam null para "não se aplicou", que fica fora da média. Sensível:
    prévia + confirmação."""
    pessoa = chamada.pessoa_atual()
    args = {"projeto": projeto, "sprint": sprint, "operacional_id": operacional_id, "r": [resposta_1, resposta_2,
            resposta_3, resposta_4, resposta_5, resposta_6, resposta_7]}
    p = await chamada.projeto(pessoa, projeto)
    s = await chamada.sprint(pessoa, p["id"], sprint)
    if confirmacao is None:
        return _previa(pessoa, "avaliar_operacional", args,
                       f"Registra a avaliação semanal do operacional {operacional_id} na sprint {sprint} de {p['name']} "
                       f"(respostas {args['r']}). A nota entra na pontuação da sprint. Se esse operacional já tiver uma avaliação "
                       "nessa sprint, esta substitui a anterior (dentro da janela de edição de 48h).")
    _conferir(pessoa, "avaliar_operacional", args, confirmacao)
    corpo = {"operacional_id": operacional_id, "sprint_id": s["id"], "resposta_1": resposta_1, "resposta_2": resposta_2,
             "resposta_3": resposta_3, "resposta_4": resposta_4, "resposta_5": resposta_5, "resposta_7": resposta_7,
             **({"resposta_6": resposta_6} if resposta_6 is not None else {})}
    return await chamada.chamar("POST", "/avaliacoes", pessoa=pessoa, json=corpo)


async def confirmar_avaliacoes_da_sprint(projeto: str, sprint: int, confirmacao: str | None = None) -> dict:
    """(Gerente) Confirma as avaliações da sprint. Sensível: prévia + confirmação."""
    pessoa, args = chamada.pessoa_atual(), {"projeto": projeto, "sprint": sprint}
    p = await chamada.projeto(pessoa, projeto)
    s = await chamada.sprint(pessoa, p["id"], sprint)
    if confirmacao is None:
        return _previa(pessoa, "confirmar_avaliacoes_da_sprint", args,
                       f"Confirma as avaliações da sprint {sprint} de {p['name']}. Isso trava a pontuação da sprint; "
                       "depois disso, só um líder consegue desfazer.")
    _conferir(pessoa, "confirmar_avaliacoes_da_sprint", args, confirmacao)
    return await chamada.chamar("POST", f"/avaliacoes/{s['id']}/confirmar", pessoa=pessoa)


ACOES = [criar_task, editar_task, mover_task, puxar_task, devolver_task, registrar_daily, registrar_planning,
         registrar_review, registrar_retro, registrar_ata, gerar_documento, aprovar_task, concluir_funcionalidade,
         criar_funcionalidade, propor_melhoria, decidir_proposta, pedir_task_extra, responder_sugestao]
SENSIVEIS = [apagar_task, rejeitar_task, reabrir_funcionalidade, editar_projeto, editar_funcionalidade,
             avaliar_operacional, confirmar_avaliacoes_da_sprint]


def registrar(servidor) -> None:
    for fn in ACOES:
        servidor.tool(annotations=ACAO)(fn)
    for fn in SENSIVEIS:
        servidor.tool(annotations=SENSIVEL)(fn)
