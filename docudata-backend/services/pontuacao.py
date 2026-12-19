"""Motor de cálculo do Motor de Score (Phase 18).

Fecha pontuacao_operacional_sprint no momento em que o gerente confirma a
avaliação semanal (routers/avaliacoes.py::confirmar_avaliacao_semanal).

O cálculo é feito uma única vez, a partir do estado final de
tasks/task_transicoes/task_reaberturas/avaliacoes_gerente — não é um contador
incremental mantido ao longo da sprint. Por isso reatribuição mid-sprint não
precisa de tratamento especial: o cálculo simplesmente lê o estado atual (e o
histórico de transições, pra "quem completou") quando roda.
"""
import logging
from datetime import datetime, timezone

from services.elegibilidade import listar_vinculados_no_projeto
from services.regua_performance import REGUA_VERSAO_ATUAL, TETO_ENTREGA
from services.sprints import get_current_sprint_id

log = logging.getLogger("pontuacao")

# Entrega é meio pontos (o peso 1-2-3-5 da task) e meio volume (quantidade de
# tasks, cada uma valendo 1) — decisão do Líder, 2026-12-14. Linha sem as
# contagens de tasks (sprint fechada antes da migração v26) fica só em pontos.
PESO_VOLUME_ENTREGA = 0.5
COLUNAS_VOLUME = ("entrega_tasks_concluidas", "entrega_tasks_alocadas", "entrega_denominador_tasks")
# Versão da régua com que a linha foi fechada (services/regua_performance.py).
# Antes da migração v28 a coluna não existe e a linha fecha sem ela. A e B são
# visões da tela, não ficam gravadas na linha.
COLUNAS_REGUA = ("regua_versao",)


def nota_relativa(pontos: float, den_pontos: float, tasks: float | None, den_tasks: float | None, teto: float) -> float:
    """Modo Pull: pontos e tasks da pessoa, cada um sobre a média do time (com
    piso), limitados pelo teto e misturados meio a meio."""
    nota_pontos = min(pontos / den_pontos if den_pontos else 0, teto) * 100 / teto
    if tasks is None or den_tasks is None:
        return round(nota_pontos, 2)
    nota_tasks = min(tasks / den_tasks if den_tasks else 0, teto) * 100 / teto
    return round(nota_pontos * (1 - PESO_VOLUME_ENTREGA) + nota_tasks * PESO_VOLUME_ENTREGA, 2)


def piso_tasks(piso_pontos: float, pontos_concluidos: dict, tasks_concluidas: dict) -> float:
    """O piso de pontos do projeto convertido em tasks pelo tamanho médio das
    tasks concluídas na sprint, para as duas metades terem o mesmo piso. Sem
    nada concluído (ou só task de 0 ponto), 1 ponto vale 1 task."""
    total_pontos = sum(pontos_concluidos.values())
    total_tasks = sum(tasks_concluidas.values())
    if total_pontos <= 0 or total_tasks <= 0:
        return piso_pontos
    return piso_pontos * total_tasks / total_pontos


def _coluna_ausente(erro: Exception, colunas: tuple[str, ...]) -> bool:
    texto = str(erro)
    return any(c in texto for c in colunas) and any(
        m in texto for m in ("PGRST204", "42703", "does not exist", "schema cache")
    )


def _coluna_volume_ausente(erro: Exception) -> bool:
    return _coluna_ausente(erro, COLUNAS_VOLUME)


def _coluna_regua_ausente(erro: Exception) -> bool:
    return _coluna_ausente(erro, COLUNAS_REGUA)


def _sem_volume(payload: dict) -> dict:
    return {k: v for k, v in payload.items() if k not in COLUNAS_VOLUME}


def _sem_regua(payload: dict) -> dict:
    return {k: v for k, v in payload.items() if k not in COLUNAS_REGUA}


def _conta_na_entrega(task: dict) -> bool:
    """Task extra conta na Entrega como qualquer outra (régua 2). A de inovação
    (proposta de melhoria aprovada) continua fora: ela é paga pelo bônus de
    inovação, e contar nos dois lugares pagaria duas vezes."""
    return not (task.get("extra") and task.get("inovacao"))


def divisao_de_pontos(client, project_id: str, tasks: list[dict]) -> dict[str, list[tuple[str, int]]]:
    """Pontos divididos entre vários responsáveis (só em projeto cujo perfil aceita, hoje Produto).

    task_id -> [(operacional_id, pontos)] para as tasks com 2 ou mais responsáveis em
    task_responsaveis (migração v30). Partes iguais em inteiros, resto para a 1ª
    pessoa. Task com um responsável só, projeto de Tech/PTA ou banco sem a v30:
    fica de fora e segue exatamente a regra de sempre (tasks.operacional_id).
    """
    if not tasks:
        return {}
    from services.perfil_projeto import perfil_do_projeto
    from services.produto.pontos import partes_da_task

    proj = client.table("projects").select("subarea").eq("id", project_id).execute().data or []
    if not proj or not perfil_do_projeto(proj[0]).varios_responsaveis:
        return {}
    por_id = {t["id"]: t for t in tasks}
    try:
        linhas = (
            client.table("task_responsaveis").select("task_id, operacional_id, ordem")
            .in_("task_id", list(por_id)).execute().data or []
        )
    except Exception:  # noqa: BLE001 — sem a v30, ninguém tem divisão
        log.warning("task_responsaveis indisponível; pontos ficam com o responsável principal", exc_info=True)
        return {}
    ordem: dict[str, list[str]] = {}
    for r in sorted(linhas, key=lambda r: r.get("ordem") or 0):
        ordem.setdefault(r["task_id"], []).append(r["operacional_id"])
    return {
        tid: partes_da_task(por_id[tid].get("pontos") or 0, ops)
        for tid, ops in ordem.items() if len(set(ops)) >= 2
    }


def partes(task: dict, dono: str | None, divisao: dict) -> list[tuple[str, int]]:
    """Quem leva quanto desta task: a divisão de Produto ou o dono de sempre com todos os pontos."""
    if task["id"] in divisao:
        return divisao[task["id"]]
    return [(dono, task.get("pontos") or 0)] if dono else []


def campos_gerente(aval: dict) -> dict:
    """Campos de gerente do snapshot a partir de uma linha de avaliacoes_gerente.

    A resposta 6 fica FORA da média de propósito. Historicamente era a fonte
    exclusiva da dimensão Evolução (removida em 2026-09-23) — o campo continua
    existindo por compat com dado antigo, mas não alimenta mais nenhuma
    dimensão de score.

    As perguntas 5 e 7 podem vir vazias ("não se aplicou"): ficam fora da
    média em vez de contar como 0."""
    respostas = [aval.get(c) for c in ("resposta_1", "resposta_2", "resposta_3", "resposta_4", "resposta_5", "resposta_7")]
    notas = [n for n in respostas if n is not None]
    return {
        "gerente_media": round(sum(notas) / len(notas), 2) if notas else None,
        "gerente_pergunta6": aval.get("resposta_6"),
        "gerente_pergunta3": aval["resposta_3"],
    }


def sincronizar_snapshot_gerente(client, aval: dict) -> None:
    """Reflete uma avaliação criada/editada DEPOIS do fechamento no snapshot
    congelado — sem isso a nota nova nunca chegava ao ranking. Só mexe nos
    campos de gerente (Entrega/Autonomia e correções manuais ficam como estão).
    Sprint ainda aberta não tem linha: o update não casa nada e é no-op."""
    (
        client.table("pontuacao_operacional_sprint")
        .update(campos_gerente(aval))
        .eq("sprint_id", aval["sprint_id"])
        .eq("operacional_id", aval["operacional_id"])
        .execute()
    )


def calcular_e_travar_pontuacao(client, sprint_id: str) -> list[dict]:
    """Calcula e trava uma linha de pontuacao_operacional_sprint por operacional
    com task na sprint. Idempotente: se já existir alguma linha para esta
    sprint, retorna as existentes sem recalcular."""
    existentes = (
        client.table("pontuacao_operacional_sprint")
        .select("*")
        .eq("sprint_id", sprint_id)
        .execute()
        .data
    )
    if existentes:
        return existentes

    sprint_resp = client.table("sprints").select("id, project_id, modo_trabalho, modo_avaliacao").eq("id", sprint_id).execute()
    if not sprint_resp.data:
        return []
    project_id = sprint_resp.data[0]["project_id"]

    projeto_resp = client.table("projects").select(
        "modo_trabalho, modo_avaliacao, pull_piso_pontos, pull_teto"
    ).eq("id", project_id).execute()
    projeto_row = projeto_resp.data[0] if projeto_resp.data else {}
    sprint_row = sprint_resp.data[0]
    # O snapshot nasce no início da sprint (services/sprints.py); o modo do
    # projeto só entra como fallback para sprints antigas sem snapshot.
    modo_trabalho = sprint_row.get("modo_trabalho") or projeto_row.get("modo_trabalho") or "ATRIBUICAO"
    modo_avaliacao = sprint_row.get("modo_avaliacao") or projeto_row.get("modo_avaliacao") or "PONTOS_ATRIBUIDOS"

    # Grava o modo efetivo na sprint (RF-E1) — os dois períodos do experimento
    # (ATRIBUICAO x PULL) precisam ficar comparáveis mesmo que o projeto troque
    # de modo depois.
    client.table("sprints").update({
        "modo_trabalho": modo_trabalho,
        "modo_avaliacao": modo_avaliacao,
    }).eq("id", sprint_id).execute()

    cutoff_resp = (
        client.table("pontuacao_operacional_sprint")
        .select("finalizado_em, sprint_id")
        .eq("projeto_id", project_id)
        .order("finalizado_em", desc=True)
        .limit(1)
        .execute()
    )
    cutoff = cutoff_resp.data[0]["finalizado_em"] if cutoff_resp.data else None

    # A sprint fechada antes desta deixa de acompanhar as tasks a partir de agora:
    # atualiza a Entrega dela uma última vez, senão o que foi concluído desde a
    # última leitura de painel/ranking ficaria de fora para sempre.
    if cutoff_resp.data and cutoff_resp.data[0].get("sprint_id"):
        try:
            atualizar_entrega_snapshot(client, cutoff_resp.data[0]["sprint_id"])
        except Exception:
            log.warning("Falha ao atualizar a Entrega da sprint anterior a %s", sprint_id, exc_info=True)

    tasks = (
        client.table("tasks")
        # "*" (não a lista de colunas): `inovacao` só existe depois da migração v14,
        # e nomeá-la aqui quebraria o fechamento em produção antes dela.
        .select("*")
        .eq("sprint_id", sprint_id)
        .execute()
        .data or []
    )

    # Entrega 2: todo vinculado ao projeto no momento do fechamento ganha
    # linha, mesmo sem nenhuma task — corrige o bug de PULL onde quem não
    # puxava nada nunca contava no denominador. `agora` é definido mais
    # abaixo pro resto da função; aqui usamos o mesmo timestamp calculado
    # já nesse ponto pra manter consistência com o congelamento de modo.
    momento_fechamento = datetime.now(timezone.utc).isoformat()
    vinculados = listar_vinculados_no_projeto(client, project_id, momento_fechamento)
    vinculados_ids = {op["id"] for op in vinculados}

    if not tasks and not vinculados_ids:
        return []

    task_ids_concluidas = [t["id"] for t in tasks if t.get("coluna_kanban") == "concluida"]
    quem_completou = _resolver_quem_completou(client, task_ids_concluidas)
    divisao = divisao_de_pontos(client, project_id, tasks)

    pontos_concluidos: dict[str, int] = {}
    pontos_alocados: dict[str, int] = {}
    tasks_concluidas: dict[str, int] = {}
    # Volume da Entrega: como pontos_concluidos/pontos_alocados, mas cada task
    # vale 1. tasks_concluidas (Qualidade) inclui todas as concluídas.
    volume_concluidas: dict[str, int] = {}
    volume_alocadas: dict[str, int] = {}
    bloqueios_totais: dict[str, int] = {}
    bloqueios_proprio: dict[str, int] = {}
    # Desde a régua 2 a task extra conta na Entrega; o bônus de extra fica zerado
    # (a coluna continua existindo para as linhas antigas).
    bonus_extra: dict[str, int] = {}
    aguardando_cliente_por_op: set[str] = set()

    eventos: list[dict] = []
    bonus_inovacao = _bonus_inovacao_da_sprint(client, sprint_id)
    for prop in bonus_inovacao:
        eventos.append({
            "operacional_id": prop["operacional_id"], "task_id": prop.get("task_id"),
            "tipo": "bonus_inovacao", "pontos": prop["esforco"],
            "descricao": "Proposta de melhoria aprovada",
        })
    inovacao_por_op: dict[str, int] = {}
    for prop in bonus_inovacao:
        inovacao_por_op[prop["operacional_id"]] = inovacao_por_op.get(prop["operacional_id"], 0) + prop["esforco"]

    for task in tasks:
        pontos = task.get("pontos") or 0
        concluida = task.get("coluna_kanban") == "concluida"

        # Task extra (pedida pelo operacional depois de fechar tudo que tinha)
        # conta na Entrega quando concluída, como qualquer task (régua 2): antes
        # ela virava um bônus com teto e quem puxava mais trabalho ficava com a
        # menor Entrega do squad. Não concluída, não entra no alocado: não pune
        # quem pediu mais trabalho. A de inovação é paga pelo bônus de inovação.
        # Em Produto, uma task com vários responsáveis vira uma parte para cada um
        # (divisao_de_pontos); nos outros casos `partes` devolve o dono de sempre.
        dividida = task["id"] in divisao
        sufixo = f" (sua parte de {pontos} pts)" if dividida else ""
        if task.get("extra"):
            if concluida:
                for operacional_id, pontos_op in partes(task, quem_completou.get(task["id"]) or task.get("operacional_id"), divisao):
                    tasks_concluidas[operacional_id] = tasks_concluidas.get(operacional_id, 0) + 1
                    if _conta_na_entrega(task):
                        pontos_concluidos[operacional_id] = pontos_concluidos.get(operacional_id, 0) + pontos_op
                        pontos_alocados[operacional_id] = pontos_alocados.get(operacional_id, 0) + pontos_op
                        volume_concluidas[operacional_id] = volume_concluidas.get(operacional_id, 0) + 1
                        volume_alocadas[operacional_id] = volume_alocadas.get(operacional_id, 0) + 1
                        eventos.append({
                            "operacional_id": operacional_id, "task_id": task["id"],
                            "tipo": "entrega_concluida", "pontos": pontos_op,
                            "descricao": "Task extra concluída" + sufixo,
                        })
        elif concluida:
            for operacional_id, pontos_op in partes(task, quem_completou.get(task["id"]) or task.get("operacional_id"), divisao):
                pontos_concluidos[operacional_id] = pontos_concluidos.get(operacional_id, 0) + pontos_op
                pontos_alocados[operacional_id] = pontos_alocados.get(operacional_id, 0) + pontos_op
                tasks_concluidas[operacional_id] = tasks_concluidas.get(operacional_id, 0) + 1
                volume_concluidas[operacional_id] = volume_concluidas.get(operacional_id, 0) + 1
                volume_alocadas[operacional_id] = volume_alocadas.get(operacional_id, 0) + 1
                eventos.append({
                    "operacional_id": operacional_id, "task_id": task["id"],
                    "tipo": "entrega_concluida", "pontos": pontos_op,
                    "descricao": "Task concluída" + sufixo,
                })
        else:
            for operacional_id, pontos_op in partes(task, task.get("operacional_id"), divisao):
                if _aguardando_cliente(task):
                    aguardando_cliente_por_op.add(operacional_id)
                else:
                    pontos_alocados[operacional_id] = pontos_alocados.get(operacional_id, 0) + pontos_op
                    volume_alocadas[operacional_id] = volume_alocadas.get(operacional_id, 0) + 1

        if task.get("bloqueado_resolvido_em") and task.get("operacional_id"):
            resolvido_em = task["bloqueado_resolvido_em"]
            if cutoff is None or resolvido_em > cutoff:
                op = task["operacional_id"]
                bloqueios_totais[op] = bloqueios_totais.get(op, 0) + 1
                if task.get("bloqueado_resolvido_por") == "operacional":
                    bloqueios_proprio[op] = bloqueios_proprio.get(op, 0) + 1

    reaberturas = _contar_reaberturas(client, [t["id"] for t in tasks], cutoff)
    qualidade_commit = _calcular_qualidade_commit(client, project_id, cutoff)
    # A penalidade de atraso só faz sentido em task que foi entregue depois do
    # alerta: se ela nunca foi concluída, os pontos dela já não estão nos
    # concluídos, e descontar de novo puniria as OUTRAS entregas da pessoa.
    pontos_penalizados, eventos_atraso = _penalidade_por_atraso(client, task_ids_concluidas, cutoff)
    eventos.extend(eventos_atraso)

    for row in _eventos_reabertura(client, [t["id"] for t in tasks], cutoff):
        op = row.get("operacional_id")
        if op:
            eventos.append({
                "operacional_id": op, "task_id": row.get("task_id"),
                "tipo": "reabertura", "pontos": 0,
                "descricao": "Reabertura registrada",
            })

    eventos_tardios = (
        client.table("eventos_pontuacao_tardios")
        .select("operacional_id, dimensao")
        .eq("sprint_id_alvo", sprint_id)
        .execute()
        .data or []
    )
    for evento in eventos_tardios:
        op = evento["operacional_id"]
        if evento["dimensao"] == "qualidade_reaberturas":
            reaberturas[op] = reaberturas.get(op, 0) + 1
        elif evento["dimensao"] == "autonomia_bloqueios_totais":
            bloqueios_totais[op] = bloqueios_totais.get(op, 0) + 1
        elif evento["dimensao"] == "autonomia_bloqueios_resolvidos_proprio":
            bloqueios_proprio[op] = bloqueios_proprio.get(op, 0) + 1

    avaliacoes = (
        client.table("avaliacoes_gerente")
        .select("operacional_id, resposta_1, resposta_2, resposta_3, resposta_4, resposta_5, resposta_6, resposta_7")
        .eq("sprint_id", sprint_id)
        .execute()
        .data or []
    )
    avaliacao_por_operacional = {a["operacional_id"]: a for a in avaliacoes}

    operacional_ids = (
        set(pontos_alocados)
        | set(pontos_concluidos)
        | set(reaberturas)
        | set(bloqueios_totais)
        | set(pontos_penalizados)
        | set(bonus_extra)
        | set(inovacao_por_op)
        | set(avaliacao_por_operacional)
        | vinculados_ids
    )
    if not operacional_ids:
        return []

    denominador_relativo = None
    denominador_tasks = None
    isentos_relativo: set[str] = set()
    entrega_relativa_medivel = False
    if modo_avaliacao == "PONTOS_RELATIVO":
        # Sem nenhuma task regular disponível (só extra, só esperando o
        # cliente, ou sprint vazia) não havia o que entregar: Entrega fica sem
        # dado pra todos, não 0. Quem só tinha task esperando o cliente e não
        # concluiu nada também fica sem dado e sai da média do time.
        tem_o_que_puxar = any(
            _conta_na_entrega(t) and not _aguardando_cliente(t) and (not t.get("extra") or t.get("coluna_kanban") == "concluida")
            for t in tasks
        )
        isentos_relativo = {op for op in aguardando_cliente_por_op if pontos_concluidos.get(op, 0) == 0}
        base_media = vinculados_ids - isentos_relativo
        if tem_o_que_puxar:
            valores_concluidos = [pontos_concluidos.get(op, 0) for op in base_media] or [0]
            denominador_bruto = sum(valores_concluidos) / len(valores_concluidos)
            piso = float(projeto_row.get("pull_piso_pontos") or 1)
            denominador_relativo = max(denominador_bruto, piso)
            tasks_base = [volume_concluidas.get(op, 0) for op in base_media] or [0]
            denominador_tasks = max(sum(tasks_base) / len(tasks_base), piso_tasks(piso, pontos_concluidos, volume_concluidas))
            entrega_relativa_medivel = True

    agora = momento_fechamento
    linhas = []
    for operacional_id in operacional_ids:
        aval = avaliacao_por_operacional.get(operacional_id)
        gerente_media = None
        gerente_pergunta6 = None
        gerente_pergunta3 = None
        if aval:
            gerente = campos_gerente(aval)
            gerente_media = gerente["gerente_media"]
            gerente_pergunta6 = gerente["gerente_pergunta6"]
            gerente_pergunta3 = gerente["gerente_pergunta3"]

        entrega_pontos_pessoa = None
        entrega_denominador = None
        entrega_nota_relativa = None
        entrega_denominador_tasks = None
        if modo_avaliacao == "PONTOS_RELATIVO":
            entrega_pontos_pessoa = pontos_concluidos.get(operacional_id, 0)
            if entrega_relativa_medivel and operacional_id not in isentos_relativo:
                teto = TETO_ENTREGA
                entrega_denominador = round(denominador_relativo, 2)
                entrega_denominador_tasks = round(denominador_tasks, 2)
                entrega_nota_relativa = nota_relativa(
                    entrega_pontos_pessoa, denominador_relativo,
                    volume_concluidas.get(operacional_id, 0), denominador_tasks, teto,
                )

        linhas.append({
            "operacional_id": operacional_id,
            "sprint_id": sprint_id,
            "projeto_id": project_id,
            "sprint_fim": agora,
            "gerente_media": gerente_media,
            "gerente_pergunta6": gerente_pergunta6,
            "gerente_pergunta3": gerente_pergunta3,
            "entrega_modo": modo_avaliacao,
            "entrega_pontos_concluidos": pontos_concluidos.get(operacional_id, 0),
            "entrega_pontos_alocados": pontos_alocados.get(operacional_id, 0),
            "entrega_pontos_penalizados": pontos_penalizados.get(operacional_id, 0),
            "bonus_pontos_extra": bonus_extra.get(operacional_id, 0),
            "qualidade_reaberturas": reaberturas.get(operacional_id, 0),
            "qualidade_tasks_concluidas": tasks_concluidas.get(operacional_id, 0),
            "autonomia_bloqueios_resolvidos_proprio": bloqueios_proprio.get(operacional_id, 0),
            "autonomia_bloqueios_totais": bloqueios_totais.get(operacional_id, 0),
            "qualidade_commit_media": qualidade_commit.get(operacional_id),
            "arquetipo": None,
            "finalizado_em": agora,
            "entrega_pontos_pessoa": entrega_pontos_pessoa,
            "entrega_denominador": entrega_denominador,
            "entrega_nota_relativa": entrega_nota_relativa,
            "entrega_tasks_concluidas": volume_concluidas.get(operacional_id, 0),
            "entrega_tasks_alocadas": volume_alocadas.get(operacional_id, 0),
            "entrega_denominador_tasks": entrega_denominador_tasks,
            "regua_versao": REGUA_VERSAO_ATUAL,
        })
        # Só entra no payload quando há bônus no lote: antes da migração v14 a
        # coluna não existe, e um projeto sem propostas deve gravar exatamente
        # como antes. Mas quando entra, vai em todas as linhas: no insert em lote
        # o PostgREST grava null (não o DEFAULT 0) em quem não tem a chave.
        if any(v > 0 for v in inovacao_por_op.values()):
            linhas[-1]["bonus_pontos_inovacao"] = inovacao_por_op.get(operacional_id, 0)

    resp = _inserir_linhas(client, linhas, denominador_relativo)

    # Extrato (pontuacao_eventos) é best-effort: a pontuação acima já foi
    # travada e não pode ser desfeita por uma falha aqui. Como o fechamento é
    # idempotente (guarda no topo desta função), um erro não tratado neste
    # insert faria um retry pular direto pro "já existe" e nunca mais escrever
    # o ledger dessa sprint — silenciosa e permanentemente.
    if eventos:
        try:
            client.table("pontuacao_eventos").insert([
                {
                    "operacional_id": e["operacional_id"],
                    "sprint_id": sprint_id,
                    "projeto_id": project_id,
                    "task_id": e.get("task_id"),
                    "tipo": e["tipo"],
                    "pontos": e["pontos"],
                    "descricao": e.get("descricao"),
                }
                for e in eventos
            ]).execute()
        except Exception:
            log.warning("Falha ao registrar extrato de pontos (pontuacao_eventos) da sprint %s", sprint_id)

    return resp.data or []


def _inserir_linhas(client, linhas: list[dict], denominador_relativo):
    """Grava as linhas do fechamento tolerando migrações pendentes: sem a v28
    (régua) fecha sem a versão da régua, e a leitura trata a linha como régua 1;
    sem a v26 (volume) fecha só em pontos, com a nota relativa refeita sem tasks
    para não gravar a mistura sem as contagens que a explicam."""
    tabela = client.table("pontuacao_operacional_sprint")
    sem_regua = sem_volume = False
    while True:
        try:
            return tabela.insert(linhas).execute()
        except Exception as e:
            if not sem_regua and _coluna_regua_ausente(e):
                log.warning("Colunas da régua ausentes (migração v28 pendente); fechando sem a versão da régua")
                linhas = [_sem_regua(l) for l in linhas]
                sem_regua = True
                continue
            if not sem_volume and _coluna_volume_ausente(e):
                log.warning("Colunas de volume da Entrega ausentes (migração v26 pendente); fechando só em pontos")
                for linha in linhas:
                    if linha.get("entrega_nota_relativa") is not None:
                        linha["entrega_nota_relativa"] = nota_relativa(
                            linha["entrega_pontos_pessoa"], denominador_relativo, None, None, TETO_ENTREGA,
                        )
                linhas = [_sem_volume(l) for l in linhas]
                sem_volume = True
                continue
            raise


def _bonus_inovacao_da_sprint(client, sprint_id: str) -> list[dict]:
    """Propostas de melhoria aprovadas cujo bônus conta nesta sprint. Antes da
    migração v14 a tabela não existe: qualquer falha vira "nenhuma proposta" para
    não impedir o fechamento."""
    try:
        rows = (
            client.table("propostas_melhoria")
            .select("id, operacional_id, esforco, task_id")
            .eq("sprint_id", sprint_id)
            .eq("status", "aprovada")
            .execute()
            .data
        )
        return [
            {"operacional_id": r["operacional_id"], "esforco": int(r.get("esforco") or 0), "task_id": r.get("task_id")}
            for r in list(rows or [])
            if r.get("operacional_id") and int(r.get("esforco") or 0) > 0
        ]
    except Exception as exc:
        log.warning("Leitura de propostas_melhoria falhou no fechamento da sprint %s: %s", sprint_id, type(exc).__name__)
        return []


def _aguardando_cliente(task: dict) -> bool:
    """Task parada esperando o cliente no momento do fechamento: não conta
    como pontos alocados de ninguém — atraso do cliente não pode zerar a
    Entrega do operacional (design 2026-09-23). Se o cliente destravou e a
    task foi concluída, ela conta normalmente."""
    return (
        bool(task.get("bloqueado_manual"))
        and task.get("bloqueio_tipo") == "cliente"
        and task.get("coluna_kanban") != "concluida"
    )


def _resolver_quem_completou(client, task_ids: list[str]) -> dict[str, str]:
    """Pra cada task_id concluída, acha quem estava alocado no momento da
    transição pra 'concluida' (via snapshot gravado por _registrar_task_transicao,
    Task 2). Se a task tiver sido concluída mais de uma vez (reabertura), pega
    a transição mais recente."""
    if not task_ids:
        return {}
    transicoes = (
        client.table("task_transicoes")
        .select("task_id, operacional_id, timestamp")
        .in_("task_id", task_ids)
        .eq("campo", "coluna_kanban")
        .eq("para", "concluida")
        .order("timestamp", desc=True)
        .execute()
        .data or []
    )
    resultado: dict[str, str] = {}
    for row in transicoes:
        if row["task_id"] not in resultado and row.get("operacional_id"):
            resultado[row["task_id"]] = row["operacional_id"]
    return resultado


def _contar_reaberturas(client, task_ids: list[str], cutoff: str | None = None) -> dict[str, int]:
    if not task_ids:
        return {}
    query = (
        client.table("task_reaberturas")
        .select("operacional_id, timestamp")
        .in_("task_id", task_ids)
    )
    if cutoff is not None:
        query = query.gt("timestamp", cutoff)
    rows = query.execute().data or []
    contagem: dict[str, int] = {}
    for row in rows:
        op = row.get("operacional_id")
        if op:
            contagem[op] = contagem.get(op, 0) + 1
    return contagem


def _somar_travamentos(client, task_ids: list[str], cutoff: str | None = None) -> dict[str, int]:
    """Pontos a descontar da Entrega por travamento automático no período.

    Um travamento dispensado pelo gerente (override do alerta) não penaliza. O
    filtro por cutoff é o mesmo das reaberturas: um travamento já contabilizado
    num fechamento anterior não conta de novo."""
    if not task_ids:
        return {}
    query = (
        client.table("task_travamentos")
        .select("operacional_id, pontos, timestamp")
        .in_("task_id", task_ids)
        .eq("dispensado", False)
    )
    if cutoff is not None:
        query = query.gt("timestamp", cutoff)
    rows = query.execute().data or []
    total: dict[str, int] = {}
    for row in rows:
        op = row.get("operacional_id")
        if op:
            total[op] = total.get(op, 0) + (row.get("pontos") or 0)
    return total


def pontos_travamento_ativo(client, task_id: str) -> int:
    """Pontos que um travamento automático não dispensado desta task
    representaria — mesma query que _somar_travamentos já faz por trás,
    mas para uma única task (usada pela devolução, routers/tasks.py, pra
    registrar o evento no extrato sem duplicar a regra de cálculo)."""
    rows = (
        client.table("task_travamentos")
        .select("pontos")
        .eq("task_id", task_id)
        .eq("dispensado", False)
        .execute()
        .data or []
    )
    return sum(r.get("pontos") or 0 for r in rows)


def _eventos_travamento(client, task_ids: list[str], cutoff: str | None = None) -> list[dict]:
    """Linhas cruas de travamento não dispensado, com task_id — usadas só
    pelo extrato de pontos (pontuacao_eventos). Consulta separada de
    _somar_travamentos para não alterar uma função já coberta pelo teste de
    regressão do motor de score."""
    if not task_ids:
        return []
    query = (
        client.table("task_travamentos")
        .select("task_id, operacional_id, pontos, timestamp")
        .in_("task_id", task_ids)
        .eq("dispensado", False)
    )
    if cutoff is not None:
        query = query.gt("timestamp", cutoff)
    return query.execute().data or []


# Atraso não zera a task: concluída com atraso ainda vale mais que não concluída.
# O desconto parte de 25% dos pontos da task (travou) e sobe com o tempo que ela
# ficou travada até ser concluída, até o teto de 50%. A escala é o próprio limiar
# do travamento (pontos x 1.5 dia): ficar travada mais um limiar inteiro já bate no teto.
FRACAO_MIN_ATRASO = 0.25
FRACAO_MAX_ATRASO = 0.5


def _conclusoes_por_task(client, task_ids: list[str]) -> dict[str, datetime]:
    if not task_ids:
        return {}
    rows = (
        client.table("task_transicoes")
        .select("task_id, timestamp")
        .in_("task_id", task_ids)
        .eq("campo", "coluna_kanban")
        .eq("para", "concluida")
        .order("timestamp", desc=True)
        .execute()
        .data or []
    )
    resultado: dict[str, datetime] = {}
    for row in rows:
        if row["task_id"] not in resultado and row.get("timestamp"):
            resultado[row["task_id"]] = datetime.fromisoformat(str(row["timestamp"]).replace("Z", "+00:00"))
    return resultado


def _penalidade_por_atraso(client, task_ids_concluidas: list[str], cutoff: str | None = None) -> tuple[dict[str, float], list[dict]]:
    """Pontos perdidos por travamento, por operacional, e as linhas do extrato.
    Só tasks concluídas; travamento dispensado pelo gerente não penaliza."""
    from services.travamento_checker import LIMIAR_DIAS_POR_PONTO

    conclusoes = _conclusoes_por_task(client, task_ids_concluidas)
    total: dict[str, float] = {}
    eventos: list[dict] = []
    for row in _eventos_travamento(client, task_ids_concluidas, cutoff):
        op = row.get("operacional_id")
        pontos = row.get("pontos") or 0
        if not op or pontos <= 0:
            continue
        atraso_dias = 0.0
        concluida_em = conclusoes.get(row.get("task_id"))
        if concluida_em and row.get("timestamp"):
            travou_em = datetime.fromisoformat(str(row["timestamp"]).replace("Z", "+00:00"))
            atraso_dias = max((concluida_em - travou_em).total_seconds() / 86400, 0.0)
        proporcao = atraso_dias / (pontos * LIMIAR_DIAS_POR_PONTO)
        fracao = min(FRACAO_MAX_ATRASO, FRACAO_MIN_ATRASO + (FRACAO_MAX_ATRASO - FRACAO_MIN_ATRASO) * proporcao)
        perdidos = round(pontos * fracao, 2)
        total[op] = round(total.get(op, 0) + perdidos, 2)
        eventos.append({
            "operacional_id": op, "task_id": row.get("task_id"),
            "tipo": "travamento_penalidade", "pontos": -perdidos,
            "descricao": "Travamento automático não dispensado",
        })
    return total, eventos


def _eventos_reabertura(client, task_ids: list[str], cutoff: str | None = None) -> list[dict]:
    """Espelha _contar_reaberturas preservando task_id, para o extrato de
    pontos."""
    if not task_ids:
        return []
    query = (
        client.table("task_reaberturas")
        .select("task_id, operacional_id, timestamp")
        .in_("task_id", task_ids)
    )
    if cutoff is not None:
        query = query.gt("timestamp", cutoff)
    return query.execute().data or []


def _calcular_qualidade_commit(client, projeto_id: str, cutoff: str | None) -> dict[str, float]:
    query = (
        client.table("commit_qualidade")
        .select("operacional_id, nota")
        .eq("projeto_id", projeto_id)
    )
    if cutoff is not None:
        query = query.gt("criado_em", cutoff)
    rows = query.execute().data or []
    por_operacional: dict[str, list[int]] = {}
    for row in rows:
        op = row.get("operacional_id")
        if op:
            por_operacional.setdefault(op, []).append(row["nota"])
    return {op: round(sum(notas) / len(notas), 2) for op, notas in por_operacional.items()}


def rotear_evento_pos_fechamento(client, task: dict, dimensao: str) -> None:
    """Se a sprint de origem da task já tiver pontuacao_operacional_sprint
    travada, redireciona o evento de qualidade/autonomia pra sprint ativa do
    projeto (via ledger eventos_pontuacao_tardios) em vez de descartá-lo.

    Sem efeito se a sprint de origem ainda não fechou (fluxo normal — o
    evento será capturado no próprio fechamento dessa sprint) ou se a sprint
    ativa também já estiver travada (evento fica só no histórico de
    task_transicoes/task_reaberturas, sem afetar nenhuma pontuação)."""
    sprint_id_origem = task.get("sprint_id")
    if not sprint_id_origem:
        return

    travada = (
        client.table("pontuacao_operacional_sprint")
        .select("id")
        .eq("sprint_id", sprint_id_origem)
        .execute()
        .data
    )
    if not travada:
        return

    sprint_ativa_id = get_current_sprint_id(client, task["project_id"])
    if not sprint_ativa_id:
        return

    sprint_ativa_travada = (
        client.table("pontuacao_operacional_sprint")
        .select("id")
        .eq("sprint_id", sprint_ativa_id)
        .execute()
        .data
    )
    if sprint_ativa_travada:
        return

    operacional_id = task.get("operacional_id")
    if not operacional_id:
        return

    client.table("eventos_pontuacao_tardios").insert({
        "operacional_id": operacional_id,
        "sprint_id_alvo": sprint_ativa_id,
        "dimensao": dimensao,
        "task_id": task.get("id"),
    }).execute()


def listar_spi_do_projeto(client, projeto_id: str) -> list[dict]:
    """SPI travado por operacional do projeto, para a leitura do gerente (a
    tela do Líder é cross-projeto; esta é do projeto dele).

    Diferente do proxy ao vivo da aba Métricas: aqui só entra o que já foi
    travado pela Avaliação Semanal, que é o mesmo dado que alimenta o ranking."""
    operacionais = (
        client.table("operacionais")
        .select("id, nome")
        .eq("project_id", projeto_id)
        .eq("ativo", True)
        .order("nome", desc=False)
        .execute()
        .data or []
    )
    if not operacionais:
        return []

    _sprints_travadas = (
        client.table("pontuacao_operacional_sprint").select("sprint_id, projeto_id, finalizado_em").eq("projeto_id", projeto_id).execute().data or []
    )
    atualizar_entrega_das_sprints(client, ultima_sprint_por_projeto(_sprints_travadas))

    linhas = (
        client.table("pontuacao_operacional_sprint")
        .select("operacional_id, entrega_pontos_concluidos, entrega_pontos_alocados, entrega_pontos_penalizados")
        .eq("projeto_id", projeto_id)
        .execute()
        .data or []
    )
    por_operacional: dict[str, list[dict]] = {}
    for linha in linhas:
        por_operacional.setdefault(linha["operacional_id"], []).append(linha)

    resultado = []
    for op in operacionais:
        minhas = por_operacional.get(op["id"], [])
        concluidos = sum(l["entrega_pontos_concluidos"] for l in minhas)
        penalizados = sum(l.get("entrega_pontos_penalizados") or 0 for l in minhas)
        alocados = sum(l["entrega_pontos_alocados"] for l in minhas)
        spi = None
        if alocados > 0:
            spi = round(min(max(concluidos - penalizados, 0) / alocados * 100, 100), 2)

        resultado.append({
            "operacional_id": op["id"],
            "nome": op["nome"],
            "spi": spi,
            "sprints_avaliadas": len(minhas),
            "pontos_penalizados": penalizados,
        })
    return resultado


def calcular_spi_operacional(client, operacional_id: str) -> dict:
    """SPI em duas camadas: soma dentro de cada projeto, depois média simples
    entre projetos se o operacional atuou em mais de um. Teto 100."""
    _sprints_travadas = (
        client.table("pontuacao_operacional_sprint").select("sprint_id, projeto_id, finalizado_em").eq("operacional_id", operacional_id).execute().data or []
    )
    atualizar_entrega_das_sprints(client, ultima_sprint_por_projeto(_sprints_travadas))

    linhas = (
        client.table("pontuacao_operacional_sprint")
        .select("projeto_id, entrega_pontos_concluidos, entrega_pontos_alocados, entrega_pontos_penalizados")
        .eq("operacional_id", operacional_id)
        .execute()
        .data or []
    )

    por_projeto_raw: dict[str, dict] = {}
    for linha in linhas:
        acumulado = por_projeto_raw.setdefault(linha["projeto_id"], {"concluidos": 0, "alocados": 0})
        acumulado["concluidos"] += linha["entrega_pontos_concluidos"] - (linha.get("entrega_pontos_penalizados") or 0)
        acumulado["alocados"] += linha["entrega_pontos_alocados"]

    por_projeto = []
    for projeto_id, soma in por_projeto_raw.items():
        spi_projeto = None
        if soma["alocados"] > 0:
            efetivos = max(soma["concluidos"], 0)
            spi_projeto = round(min(efetivos / soma["alocados"] * 100, 100), 2)
        por_projeto.append({"projeto_id": projeto_id, "spi": spi_projeto})

    validos = [p["spi"] for p in por_projeto if p["spi"] is not None]
    spi_operacional = round(sum(validos) / len(validos), 2) if validos else None

    return {"operacional_id": operacional_id, "spi": spi_operacional, "por_projeto": por_projeto}


def listar_extrato_pontos(client, operacional_id: str, sprint_id: str | None = None) -> list[dict]:
    """Extrato auditável de todo ponto ganho/descontado (extra do usuário —
    não faz parte do SDD original). RBAC (Gerente/Líder apenas) é do router,
    não desta função."""
    query = (
        client.table("pontuacao_eventos")
        .select("*")
        .eq("operacional_id", operacional_id)
    )
    if sprint_id:
        query = query.eq("sprint_id", sprint_id)
    resp = query.order("criado_em", desc=True).execute()
    return resp.data or []


# --- Entrega viva -----------------------------------------------------------
# O fechamento grava a Entrega uma vez, mas task concluída/aprovada depois do
# fechamento (ou travamento novo) precisa aparecer: a Entrega acompanha o
# estado atual das tasks da sprint. Só os campos entrega_* são refeitos; gerente,
# qualidade, autonomia e bônus continuam congelados no fechamento.
_TTL_REFRESH_ENTREGA_S = 30
_ultimo_refresh_entrega: dict[str, float] = {}


def atualizar_entrega_snapshot(client, sprint_id: str) -> int:
    """Refaz entrega_* das linhas já travadas da sprint a partir das tasks
    atuais. Devolve quantas linhas mudaram."""
    linhas = (
        client.table("pontuacao_operacional_sprint").select("*").eq("sprint_id", sprint_id).execute().data or []
    )
    if not linhas:
        return 0

    project_id = linhas[0]["projeto_id"]
    modo_avaliacao = linhas[0].get("entrega_modo") or "PONTOS_ATRIBUIDOS"
    finalizado_em = max((l.get("finalizado_em") or "") for l in linhas) or None

    # Só a última sprint fechada do projeto acompanha as tasks: sprints mais
    # antigas já têm histórico consolidado (tasks movidas/reatribuídas depois
    # reescreveriam ranking passado).
    if finalizado_em and (
        client.table("pontuacao_operacional_sprint")
        .select("id")
        .eq("projeto_id", project_id)
        .neq("sprint_id", sprint_id)
        .gt("finalizado_em", finalizado_em)
        .limit(1)
        .execute()
        .data
    ):
        return 0

    anteriores = (
        client.table("pontuacao_operacional_sprint")
        .select("finalizado_em")
        .eq("projeto_id", project_id)
        .neq("sprint_id", sprint_id)
        .lt("finalizado_em", finalizado_em)
        .order("finalizado_em", desc=True)
        .limit(1)
        .execute()
        .data
    ) if finalizado_em else []
    cutoff = anteriores[0]["finalizado_em"] if anteriores else None

    tasks = client.table("tasks").select("*").eq("sprint_id", sprint_id).execute().data or []
    # Task que entrou na sprint depois do fechamento não fazia parte dela: trazer
    # uma task concluída para cá inflaria a Entrega de uma sprint já avaliada.
    if finalizado_em and tasks:
        entraram_depois = {
            r["task_id"]
            for r in (
                client.table("task_transicoes").select("task_id")
                .in_("task_id", [t["id"] for t in tasks])
                .eq("campo", "sprint_id").eq("para", sprint_id)
                .gt("timestamp", finalizado_em)
                .execute().data or []
            )
        }
        tasks = [t for t in tasks if t["id"] not in entraram_depois]
    task_ids_concluidas = [t["id"] for t in tasks if t.get("coluna_kanban") == "concluida"]
    quem_completou = _resolver_quem_completou(client, task_ids_concluidas)
    divisao = divisao_de_pontos(client, project_id, tasks)

    concluidos: dict[str, int] = {}
    alocados: dict[str, int] = {}
    tasks_concluidas: dict[str, int] = {}
    tasks_alocadas: dict[str, int] = {}
    aguardando_cliente_por_op: set[str] = set()
    for task in tasks:
        # Mesma regra do fechamento: extra conta quando concluída (menos a de
        # inovação) e, aberta, não entra no alocado de ninguém.
        if not _conta_na_entrega(task):
            continue
        if task.get("extra") and task.get("coluna_kanban") != "concluida":
            continue
        if task.get("coluna_kanban") == "concluida":
            for op, pontos in partes(task, quem_completou.get(task["id"]) or task.get("operacional_id"), divisao):
                concluidos[op] = concluidos.get(op, 0) + pontos
                alocados[op] = alocados.get(op, 0) + pontos
                tasks_concluidas[op] = tasks_concluidas.get(op, 0) + 1
                tasks_alocadas[op] = tasks_alocadas.get(op, 0) + 1
        else:
            for op, pontos in partes(task, task.get("operacional_id"), divisao):
                if _aguardando_cliente(task):
                    aguardando_cliente_por_op.add(op)
                else:
                    alocados[op] = alocados.get(op, 0) + pontos
                    tasks_alocadas[op] = tasks_alocadas.get(op, 0) + 1
    penalizados, _ = _penalidade_por_atraso(client, task_ids_concluidas, cutoff)

    denominador = None
    denominador_tasks = None
    isentos: set[str] = set()
    medivel = False
    teto = TETO_ENTREGA
    if modo_avaliacao == "PONTOS_RELATIVO":
        projeto_row = (
            client.table("projects").select("pull_piso_pontos").eq("id", project_id).execute().data or [{}]
        )[0]
        tem_o_que_puxar = any(
            _conta_na_entrega(t) and not _aguardando_cliente(t) and (not t.get("extra") or t.get("coluna_kanban") == "concluida")
            for t in tasks
        )
        isentos = {op for op in aguardando_cliente_por_op if concluidos.get(op, 0) == 0}
        # Mesma base do fechamento: quem estava vinculado naquele momento (não todas
        # as linhas, que incluem quem saiu do projeto com task concluída).
        momento = finalizado_em or datetime.now(timezone.utc).isoformat()
        base_media = {op["id"] for op in listar_vinculados_no_projeto(client, project_id, momento)} - isentos
        if tem_o_que_puxar:
            valores = [concluidos.get(op, 0) for op in base_media] or [0]
            piso = float(projeto_row.get("pull_piso_pontos") or 1)
            denominador = max(sum(valores) / len(valores), piso)
            tasks_base = [tasks_concluidas.get(op, 0) for op in base_media] or [0]
            denominador_tasks = max(sum(tasks_base) / len(tasks_base), piso_tasks(piso, concluidos, tasks_concluidas))
            medivel = True

    # Linha sem a coluna de volume = migração v26 ainda não rodou: segue só em pontos.
    tem_volume = "entrega_tasks_alocadas" in linhas[0]
    # A Entrega refeita aqui já segue a régua atual (extras, teto fixo); por isso a
    # linha passa a dizer que é da régua atual. Sem a migração v28, não há onde gravar.
    tem_regua = "regua_versao" in linhas[0]
    mudaram = 0
    for linha in linhas:
        op = linha["operacional_id"]
        novo = {
            "entrega_pontos_concluidos": concluidos.get(op, 0),
            # O alocado nunca encolhe: task pendente levada para outra sprint,
            # reatribuída ou devolvida à fila (migração para Pull) depois do
            # fechamento continua contando como não entregue para quem a tinha.
            # Só concluir sobe a Entrega.
            "entrega_pontos_alocados": max(alocados.get(op, 0), linha.get("entrega_pontos_alocados") or 0),
            "entrega_pontos_penalizados": penalizados.get(op, 0),
        }
        if tem_volume:
            novo["entrega_tasks_concluidas"] = tasks_concluidas.get(op, 0)
            novo["entrega_tasks_alocadas"] = max(tasks_alocadas.get(op, 0), linha.get("entrega_tasks_alocadas") or 0)
        if tem_regua:
            novo["regua_versao"] = REGUA_VERSAO_ATUAL
        if modo_avaliacao == "PONTOS_RELATIVO":
            novo["entrega_pontos_pessoa"] = concluidos.get(op, 0)
            if medivel and op not in isentos:
                novo["entrega_denominador"] = round(denominador, 2)
                novo["entrega_nota_relativa"] = nota_relativa(
                    concluidos.get(op, 0), denominador,
                    tasks_concluidas.get(op, 0) if tem_volume else None,
                    denominador_tasks if tem_volume else None, teto,
                )
                if tem_volume:
                    novo["entrega_denominador_tasks"] = round(denominador_tasks, 2)
            else:
                novo["entrega_denominador"] = None
                novo["entrega_nota_relativa"] = None
                if tem_volume:
                    novo["entrega_denominador_tasks"] = None
        if any(linha.get(k) != v for k, v in novo.items()):
            client.table("pontuacao_operacional_sprint").update(novo).eq("id", linha["id"]).execute()
            mudaram += 1
    return mudaram


def ultima_sprint_por_projeto(linhas: list[dict]) -> list[str]:
    """Das linhas travadas, só a sprint fechada mais recente de cada projeto: é a
    única que acompanha as tasks, então não vale consultar as outras."""
    ultima: dict[str, dict] = {}
    for l in linhas:
        if not l.get("sprint_id"):
            continue
        atual = ultima.get(l.get("projeto_id"))
        if atual is None or (l.get("finalizado_em") or "") > (atual.get("finalizado_em") or ""):
            ultima[l.get("projeto_id")] = l
    return [l["sprint_id"] for l in ultima.values()]


def atualizar_entrega_das_sprints(client, sprint_ids) -> None:
    """Chamado antes das leituras de Entrega/SPI/ranking. Nunca derruba a
    leitura: em falha, segue com o snapshot que já existe. O TTL evita refazer
    a mesma sprint a cada pessoa do ranking."""
    import time

    agora = time.monotonic()
    for sprint_id in set(sprint_ids):
        if agora - _ultimo_refresh_entrega.get(sprint_id, -1e9) < _TTL_REFRESH_ENTREGA_S:
            continue
        _ultimo_refresh_entrega[sprint_id] = agora
        try:
            atualizar_entrega_snapshot(client, sprint_id)
        except Exception:
            log.warning("Falha ao atualizar a Entrega da sprint %s", sprint_id, exc_info=True)
