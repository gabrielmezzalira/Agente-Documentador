"""Pedido de salas: operacional -> gerente do projeto -> diretoria. Em cada etapa vale a primeira resposta.

Sem projeto, o pedido vai direto para a diretoria. CTO e COO reservam direto, sem pedido.
Quem pediu ou reservou pode cancelar.

E-mails e Google Calendar saem em segundo plano; falha é registrada e não muda a resposta.
"""
from uuid import UUID, uuid4

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException

from core.observability import registrar_falha_externa
from models.schemas import PedidoSalaAprovacao, PedidoSalaNovo, PedidoSalaRecusa, ReservaSalaNova
from services import agenda_equipe
from services import google_agenda as google
from services import salas
from services.acesso import tem_acesso
from services.audit import registrar_auditoria
from services.auth import get_current_pessoa
from services.email_service import (
    email_sala_aprovada,
    email_sala_cancelada,
    email_sala_para_diretoria,
    email_sala_para_gerente,
    email_sala_recusada,
    email_sala_reservada,
    email_sala_resultado,
    send_email,
)
from services.supabase_client import get_client

router = APIRouter(prefix="/salas", tags=["salas"])


def _usa_salas(pessoa: dict = Depends(get_current_pessoa)) -> dict:
    if pessoa["cargo"] == "operacoes":
        raise HTTPException(status_code=403, detail=salas.SEM_SALAS)
    return pessoa


def _banco():
    client = get_client()
    salas.exigir_v41(client)
    return client


# ------------------------------------------------------------------ leitura

@router.get("")
def listar(pessoa: dict = Depends(_usa_salas)):
    client = _banco()
    agora = salas.agora()
    todos = salas.ler_pedidos(client)
    ctx = salas.Contexto(client, pessoa, todos)
    visiveis = sorted(
        (p for p in todos if ctx.pode_ver(p) and salas.na_janela(p, agora)),
        key=lambda p: str(p.get("criado_em") or ""), reverse=True,
    )
    return {
        "hoje": agora.date().isoformat(),
        "antecedencia_dias": salas.ANTECEDENCIA_DIAS,
        "max_horas": salas.MAX_HORAS,
        "pode_pedir": pessoa["cargo"] in salas.PEDEM,
        "pode_reservar": pessoa["cargo"] in salas.RESERVAM,
        "projetos": ctx.onde_posso_pedir(),
        "pedidos": [ctx.montar(p) for p in visiveis],
        "salas_usadas": salas.salas_usadas(todos) if pessoa["cargo"] in salas.RESPONDEM_PELA_DIRETORIA else [],
    }


# ------------------------------------------------------------------ pedido novo

def _periodo_valido(inicio, fim, agora, nome: str) -> None:
    if inicio.tzinfo or fim.tzinfo:
        raise HTTPException(status_code=422, detail="Use o horário de Brasília, sem fuso.")
    if fim.date() != inicio.date():
        raise HTTPException(status_code=422, detail=f"{nome}: o fim precisa ser no mesmo dia do início.")
    if fim <= inicio:
        raise HTTPException(status_code=422, detail=f"{nome}: o fim precisa ser depois do início.")
    if inicio < agora:
        raise HTTPException(status_code=422, detail=f"{nome}: este horário já passou.")


def _lideranca_direta(ctx: salas.Contexto, project_id: str | None) -> str:
    if not project_id:
        return "CTO ou COO"
    cargo = ctx.pessoa["cargo"]
    if cargo in ("lider", "owner"):
        return "CTO"
    if ctx.vai_direto(project_id):
        return "líder"
    nomes = ctx.nomes_dos_gerentes(project_id)
    return f"{' ou '.join(nomes)}, gerente do projeto" if nomes else "líder"


def _minutos(valor):
    return valor.replace(second=0, microsecond=0) if valor else None


@router.post("/pedidos", status_code=201)
def pedir(data: PedidoSalaNovo, fundo: BackgroundTasks, pessoa: dict = Depends(_usa_salas)):
    client = _banco()
    if pessoa["cargo"] not in salas.PEDEM:
        raise HTTPException(status_code=403, detail=salas.SEM_SALAS)
    if data.project_id and not tem_acesso(client, pessoa, data.project_id):
        raise HTTPException(status_code=403, detail="Você não tem acesso a este projeto")
    ctx = salas.Contexto(client, pessoa, [{"solicitante_id": pessoa["id"]}])
    if data.project_id:
        projeto = ctx.projetos.get(data.project_id)
        if not projeto:
            raise HTTPException(status_code=404, detail="Projeto não encontrado")
        if projeto.get("subarea") == "pta":
            raise HTTPException(status_code=403, detail="Projetos do PTA não usam o pedido de salas.")
        if projeto.get("is_delivered"):
            raise HTTPException(status_code=409, detail="Este projeto já foi entregue e não pede sala.")

    titulo, descricao = salas.uma_linha(data.titulo), data.descricao.strip()
    if not titulo or not descricao:
        raise HTTPException(status_code=422, detail="Informe o título e o motivo do pedido.")
    inicio, fim = _minutos(data.inicio), _minutos(data.fim)
    alt_inicio, alt_fim = _minutos(data.alt_inicio), _minutos(data.alt_fim)
    agora = salas.agora()
    _periodo_valido(inicio, fim, agora, "Horário sugerido")
    if (alt_inicio is None) != (alt_fim is None):
        raise HTTPException(status_code=422, detail="O horário alternativo precisa de início e fim.")
    if alt_inicio:
        _periodo_valido(alt_inicio, alt_fim, agora, "Horário alternativo")
    curto = salas.antecedencia_curta(inicio, alt_inicio, agora.date())
    if curto and not data.urgente:
        raise HTTPException(status_code=422, detail=(
            f"O pedido precisa de {salas.ANTECEDENCIA_DIAS} dias de antecedência. Se for urgente, marque o pedido "
            f"como urgente. Se não for, fale com a sua liderança direta: {_lideranca_direta(ctx, data.project_id)}."))

    direto = not data.project_id or ctx.vai_direto(data.project_id)
    pedido = {
        "id": str(uuid4()), "project_id": data.project_id, "solicitante_id": pessoa["id"],
        "titulo": titulo, "descricao": descricao,
        "inicio": inicio.isoformat(), "fim": fim.isoformat(),
        "alt_inicio": alt_inicio.isoformat() if alt_inicio else None,
        "alt_fim": alt_fim.isoformat() if alt_fim else None,
        "urgente": curto, "status": salas.AGUARDA_DIRETORIA if direto else salas.AGUARDA_GERENTE,
        "criado_em": salas.agora_utc().isoformat(),
    }
    novo = _inserir(client, pedido)
    fundo.add_task(_avisar_etapa, novo, pessoa)
    return ctx.montar(novo)


def _inserir(client, pedido: dict) -> dict:
    gravado = client.table(salas.TABELA).insert(pedido).execute().data
    if not gravado:
        raise HTTPException(status_code=500, detail="Não foi possível registrar o pedido.")
    return gravado[0]


# ------------------------------------------------------------------ reserva direta

@router.post("/reservas", status_code=201)
def reservar(data: ReservaSalaNova, fundo: BackgroundTasks, pessoa: dict = Depends(_usa_salas)):
    """CTO e COO reservam para si: nasce aprovada, porque quem reserva é quem aprova."""
    client = _banco()
    if pessoa["cargo"] not in salas.RESERVAM:
        raise HTTPException(status_code=403, detail="Só CTO e COO reservam sala direto. Use o pedido de sala.")
    titulo, sala = salas.uma_linha(data.titulo), salas.uma_linha(data.sala)
    if not titulo or not sala:
        raise HTTPException(status_code=422, detail="Informe o título e o nome da sala.")
    inicio, fim = _minutos(data.inicio), _minutos(data.fim)
    _periodo_valido(inicio, fim, salas.agora(), "Reserva")
    pedido_id, quando = str(uuid4()), salas.agora_utc().isoformat()
    pedido = {
        "id": pedido_id, "project_id": None, "solicitante_id": pessoa["id"],
        "titulo": titulo, "descricao": data.descricao.strip(),
        "inicio": inicio.isoformat(), "fim": fim.isoformat(), "urgente": False, "criado_em": quando,
        "status": salas.APROVADO, "diretoria_id": pessoa["id"], "diretoria_em": quando,
        **_reserva(sala, inicio, fim),
    }
    novo = _sem_choque(client, pessoa, pedido_id, sala, inicio, fim, lambda: _inserir(client, pedido))
    registrar_auditoria(pessoa, "/salas/reservas", "sala -> reservado")
    fundo.add_task(_concluir_aceite, novo, pessoa, direta=True)
    return salas.Contexto(client, pessoa, [novo]).montar(novo)


# ------------------------------------------------------------------ respostas

def _abrir(client, pessoa: dict, pedido_id: str) -> tuple[salas.Contexto, dict]:
    try:
        UUID(pedido_id)
    except ValueError:
        raise HTTPException(status_code=404, detail=salas.NAO_ENCONTRADO)
    linhas = client.table(salas.TABELA).select("*").eq("id", pedido_id).execute().data
    if not linhas:
        raise HTTPException(status_code=404, detail=salas.NAO_ENCONTRADO)
    ctx = salas.Contexto(client, pessoa, linhas)
    if not ctx.pode_ver(linhas[0]):
        raise HTTPException(status_code=404, detail=salas.NAO_ENCONTRADO)
    return ctx, linhas[0]


def _nao_responde() -> HTTPException:
    return HTTPException(status_code=403, detail="Você não responde este pedido nesta etapa.")


def _gravar(client, pessoa: dict, pedido: dict, mudanca: dict) -> tuple[salas.Contexto, dict]:
    """Só grava se a situação ainda for a lida: quem chega depois recebe 409."""
    gravado = (client.table(salas.TABELA).update(mudanca)
               .eq("id", pedido["id"]).eq("status", pedido["status"]).execute().data)
    if not gravado:
        ctx, atual = _abrir(client, pessoa, pedido["id"])
        raise salas.ja_respondido(ctx, atual)
    return salas.Contexto(client, pessoa, gravado), gravado[0]


@router.post("/pedidos/{pedido_id}/encaminhar")
def encaminhar(pedido_id: str, fundo: BackgroundTasks, pessoa: dict = Depends(_usa_salas)):
    client = _banco()
    ctx, pedido = _abrir(client, pessoa, pedido_id)
    if not ctx.responde_primeira_etapa(pedido["project_id"]):
        raise _nao_responde()
    if pedido["status"] != salas.AGUARDA_GERENTE:
        raise salas.ja_respondido(ctx, pedido)
    ctx, novo = _gravar(client, pessoa, pedido, {
        "status": salas.AGUARDA_DIRETORIA, "gerente_id": pessoa["id"], "gerente_em": salas.agora_utc().isoformat(),
    })
    registrar_auditoria(pessoa, f"/salas/pedidos/{pedido_id}/encaminhar", "sala -> encaminhado")
    fundo.add_task(_avisar_etapa, novo, pessoa)
    return ctx.montar(novo)


@router.post("/pedidos/{pedido_id}/recusar")
def recusar(pedido_id: str, data: PedidoSalaRecusa, fundo: BackgroundTasks, pessoa: dict = Depends(_usa_salas)):
    client = _banco()
    ctx, pedido = _abrir(client, pessoa, pedido_id)
    gerente = ctx.responde_primeira_etapa(pedido["project_id"])
    diretoria = pessoa["cargo"] in salas.RESPONDEM_PELA_DIRETORIA
    if pedido["status"] == salas.AGUARDA_GERENTE:
        if not gerente:
            raise _nao_responde()
        etapa = "gerente"
    elif pedido["status"] == salas.AGUARDA_DIRETORIA and diretoria:
        etapa = "diretoria"
    elif gerente or (diretoria and pedido["status"] not in salas.EM_ABERTO):
        raise salas.ja_respondido(ctx, pedido)
    else:
        raise _nao_responde()
    motivo = data.motivo.strip()
    if not motivo:
        raise HTTPException(status_code=422, detail="Informe o motivo da recusa.")
    ctx, novo = _gravar(client, pessoa, pedido, {
        "status": salas.RECUSADO, "motivo_recusa": motivo,
        f"{etapa}_id": pessoa["id"], f"{etapa}_em": salas.agora_utc().isoformat(),
    })
    registrar_auditoria(pessoa, f"/salas/pedidos/{pedido_id}/recusar", "sala -> recusado")
    fundo.add_task(_avisar_recusa, novo, pessoa)
    return ctx.montar(novo)


@router.post("/pedidos/{pedido_id}/aprovar")
def aprovar(pedido_id: str, data: PedidoSalaAprovacao, fundo: BackgroundTasks, pessoa: dict = Depends(_usa_salas)):
    client = _banco()
    ctx, pedido = _abrir(client, pessoa, pedido_id)
    if pessoa["cargo"] not in salas.RESPONDEM_PELA_DIRETORIA:
        raise _nao_responde()
    if pedido["status"] == salas.AGUARDA_GERENTE:
        raise HTTPException(status_code=403, detail="Este pedido ainda espera o gerente do projeto.")
    if pedido["status"] != salas.AGUARDA_DIRETORIA:
        raise salas.ja_respondido(ctx, pedido)

    sala, inicio, fim = salas.uma_linha(data.sala), _minutos(data.inicio), _minutos(data.fim)
    if not sala:
        raise HTTPException(status_code=422, detail="Informe o nome da sala.")
    _periodo_valido(inicio, fim, salas.agora(), "Reserva")
    ctx, novo = _sem_choque(client, pessoa, pedido_id, sala, inicio, fim, lambda: _gravar(client, pessoa, pedido, {
        "status": salas.APROVADO, "diretoria_id": pessoa["id"], "diretoria_em": salas.agora_utc().isoformat(),
        **_reserva(sala, inicio, fim),
    }))
    registrar_auditoria(pessoa, f"/salas/pedidos/{pedido_id}/aprovar", "sala -> aprovado")
    fundo.add_task(_concluir_aceite, novo, pessoa)
    return ctx.montar(novo)


def _reserva(sala: str, inicio, fim) -> dict:
    return {"sala": sala, "sala_chave": salas.nome_de_sala(sala),
            "sala_inicio": inicio.isoformat(), "sala_fim": fim.isoformat()}


def _sem_choque(client, pessoa: dict, pedido_id: str, sala: str, inicio, fim, gravar):
    """Uma sala, uma reserva: confere antes de gravar, e o banco (v42) recusa a gravação simultânea."""
    outra = salas.reserva_em_conflito(client, pedido_id, sala, inicio, fim)
    if outra:
        raise _sala_ocupada(client, pessoa, outra)
    try:
        return gravar()
    except Exception as exc:
        if getattr(exc, "code", None) != "23P01":
            raise
        raise _sala_ocupada(client, pessoa, salas.reserva_em_conflito(client, pedido_id, sala, inicio, fim))


def _sala_ocupada(client, pessoa: dict, outra: dict | None) -> HTTPException:
    reservada = "Esta sala acabou de ser reservada neste horário."
    if outra:
        quem = salas.Contexto(client, pessoa, [outra]).nome(outra["solicitante_id"])
        reservada = (f"A sala {outra['sala']} já está reservada para {quem} em "
                     f"{_quando(outra['sala_inicio'], outra['sala_fim'])}.")
    return HTTPException(status_code=409, detail={
        "codigo": "sala_ocupada", "mensagem": f"{reservada} Escolha outra sala ou outro horário."})


# ------------------------------------------------------------------ cancelamento

@router.post("/pedidos/{pedido_id}/cancelar")
def cancelar(pedido_id: str, fundo: BackgroundTasks, pessoa: dict = Depends(_usa_salas)):
    client = _banco()
    ctx, pedido = _abrir(client, pessoa, pedido_id)
    if pedido["solicitante_id"] != pessoa["id"]:
        raise HTTPException(status_code=403, detail="Só quem pediu pode cancelar este pedido.")
    if not ctx.posso_cancelar(pedido):
        raise HTTPException(status_code=409, detail={
            salas.RECUSADO: "Este pedido foi recusado e não pode ser cancelado.",
            salas.CANCELADO: "Este pedido já foi cancelado.",
        }.get(pedido["status"], "O horário reservado já começou e não pode mais ser cancelado."))
    ctx, novo = _gravar(client, pessoa, pedido, {
        "status": salas.CANCELADO, "cancelado_em": salas.agora_utc().isoformat(),
    })
    registrar_auditoria(pessoa, f"/salas/pedidos/{pedido_id}/cancelar", "sala -> cancelado")
    fundo.add_task(_avisar_cancelamento, novo, pedido["status"], pessoa)
    return ctx.montar(novo)


# ------------------------------------------------------------------ segundo plano

def _enviar(destinatarios: list[str], assunto: str, html: str) -> None:
    for email in destinatarios:
        try:
            send_email(email, assunto, html)
        except Exception as exc:  # noqa: BLE001
            registrar_falha_externa("resend.salas", exc, 200)


def _link() -> str:
    return google.endereco_do_site() + "/salas"


def _quando(inicio, fim) -> str:
    de, ate = salas.momento(inicio), salas.momento(fim)
    return f"{de:%d/%m/%Y}, das {de:%H:%M} às {ate:%H:%M}"


def _nome_do_projeto(ctx: salas.Contexto, pedido: dict) -> str | None:
    """None quando o pedido não tem projeto."""
    if not pedido.get("project_id"):
        return None
    return (ctx.projetos.get(pedido["project_id"]) or {}).get("name") or "projeto"


def _avisar_etapa(pedido: dict, pessoa: dict) -> None:
    """Pedido esperando o gerente ou a diretoria."""
    try:
        client = get_client()
        ctx = salas.Contexto(client, pessoa, [pedido])
        dados = {
            "projeto": _nome_do_projeto(ctx, pedido),
            "solicitante": ctx.nome(pedido["solicitante_id"]), "titulo": pedido["titulo"],
            "descricao": pedido["descricao"], "quando": _quando(pedido["inicio"], pedido["fim"]),
            "alternativo": _quando(pedido["alt_inicio"], pedido["alt_fim"]) if pedido.get("alt_inicio") else None,
            "urgente": bool(pedido.get("urgente")), "link": _link(),
        }
        if pedido["status"] == salas.AGUARDA_GERENTE:
            _enviar(salas.emails_dos_gerentes(ctx, pedido["project_id"]), *email_sala_para_gerente(**dados))
        else:
            _enviar(salas.emails_da_diretoria(client), *email_sala_para_diretoria(**dados))
    except Exception as exc:  # noqa: BLE001
        registrar_falha_externa("salas.aviso", exc, 200)


def _solicitante(client, pedido: dict) -> list[str]:
    linhas = client.table("pessoa").select("email").eq("id", pedido["solicitante_id"]).execute().data or []
    return [p["email"] for p in linhas if p.get("email")]


def _confirmar_a_quem_respondeu(ctx: salas.Contexto, pedido: dict, resultado: str, detalhe: str) -> None:
    """Resposta da diretoria: confirmação só para quem respondeu (quem pediu recebe a própria)."""
    destinos = salas.sem_quem_pediu(ctx, pedido, salas.emails_de(ctx, pedido.get("diretoria_id")))
    _enviar(destinos, *email_sala_resultado(
        pedido["titulo"], ctx.nome(pedido["solicitante_id"]), ctx.nome(pedido.get("diretoria_id")),
        resultado, detalhe, _link()))


def _avisar_recusa(pedido: dict, pessoa: dict) -> None:
    try:
        client = get_client()
        ctx = salas.Contexto(client, pessoa, [pedido])
        _enviar(_solicitante(client, pedido), *email_sala_recusada(
            pedido["titulo"], ctx.nome(pessoa["id"]), pedido["motivo_recusa"], _link()))
        if salas.recusado_por(pedido) == "diretoria":
            _confirmar_a_quem_respondeu(ctx, pedido, "recusado", f"Motivo: {pedido['motivo_recusa']}")
    except Exception as exc:  # noqa: BLE001
        registrar_falha_externa("salas.aviso", exc, 200)


def _marcar_na_agenda(client, pedido: dict) -> tuple[str, str | None]:
    """("ok", id do evento), ("sem_conta", None: falta conectar ou permitir) ou ("falha", None).
    Só a agenda de quem pediu."""
    conexao = None
    try:
        if not google.configurado():
            return "falha", None
        conexao = google.conexoes(client, [pedido["solicitante_id"]]).get(pedido["solicitante_id"])
        if not conexao or conexao.get("expirada_em") or not conexao.get("agenda_liberada_em"):
            return "sem_conta", None
        compromisso = agenda_equipe.CompromissoNovo(
            titulo=pedido["titulo"][:200], inicio=salas.momento(pedido["sala_inicio"]),
            fim=salas.momento(pedido["sala_fim"]), descricao=pedido["descricao"][:4000],
        )
        corpo = agenda_equipe.corpo_novo(compromisso, None, conexao["google_email"], [])
        evento = google.criar(conexao, {**corpo, "location": pedido["sala"]})
        return "ok", evento.get("id")
    except google.ConexaoExpirada as exc:
        registrar_falha_externa("google.salas", exc, 200)
        google.marcar_expirada(client, pedido["solicitante_id"])
        return "sem_conta", None
    except Exception as exc:  # noqa: BLE001
        registrar_falha_externa("google.salas", exc, 200)
        return "falha", None


def _tirar_da_agenda(client, pedido: dict) -> bool:
    """Apaga o evento de quem pediu. True só quando dá para afirmar que saiu."""
    if not pedido.get("evento_id"):
        return False
    try:
        conexao = google.conexoes(client, [pedido["solicitante_id"]]).get(pedido["solicitante_id"])
        if not conexao or not google.configurado():
            return False
        google.apagar(conexao, pedido["evento_id"])
        return True
    except google.ConexaoExpirada as exc:
        registrar_falha_externa("google.salas", exc, 200)
        google.marcar_expirada(client, pedido["solicitante_id"])
    except google.ErroGoogle as exc:
        if exc.status == 410:  # já tinha sido apagado
            return True
        registrar_falha_externa("google.salas", exc, 200)
    except Exception as exc:  # noqa: BLE001
        registrar_falha_externa("google.salas", exc, 200)
    return False


def _concluir_aceite(pedido: dict, pessoa: dict, direta: bool = False) -> None:
    """Primeiro a agenda, para o e-mail dizer o que de fato aconteceu."""
    client = get_client()
    try:
        agenda, evento_id = _marcar_na_agenda(client, pedido)
    except Exception as exc:  # noqa: BLE001
        registrar_falha_externa("google.salas", exc, 200)
        agenda, evento_id = "falha", None
    try:
        gravado = (client.table(salas.TABELA).update({"na_agenda": agenda == "ok", "evento_id": evento_id})
                   .eq("id", pedido["id"]).eq("status", salas.APROVADO).execute().data)
        if not gravado:  # cancelado enquanto a agenda era marcada
            _tirar_da_agenda(client, {**pedido, "evento_id": evento_id})
            return
    except Exception as exc:  # noqa: BLE001
        registrar_falha_externa("supabase.salas", exc, 200)
    quando = _quando(pedido["sala_inicio"], pedido["sala_fim"])
    try:
        if direta:
            _enviar(_solicitante(client, pedido), *email_sala_reservada(
                pedido["titulo"], pedido["sala"], quando, agenda, _link()))
            return
        _enviar(_solicitante(client, pedido), *email_sala_aprovada(
            pedido["titulo"], pedido["sala"], quando, salas.qual_horario(pedido), agenda, _link()))
        _confirmar_a_quem_respondeu(salas.Contexto(client, pessoa, [pedido]), pedido,
                                    "aprovado", f"Sala: {pedido['sala']}, em {quando}.")
    except Exception as exc:  # noqa: BLE001
        registrar_falha_externa("salas.aviso", exc, 200)


def _avisar_cancelamento(pedido: dict, antes: str, pessoa: dict) -> None:
    """Tira da agenda e avisa quem estava com o pedido na situação anterior."""
    try:
        client = get_client()
        saiu = _tirar_da_agenda(client, pedido)
        ctx = salas.Contexto(client, pessoa, [pedido])
        if antes == salas.AGUARDA_GERENTE:
            emails = salas.emails_dos_gerentes(ctx, pedido["project_id"])
        else:
            emails = salas.emails_de(ctx, pedido.get("gerente_id"))
            if antes == salas.AGUARDA_DIRETORIA:
                emails = salas.emails_da_diretoria(client) + emails
            else:
                emails = salas.emails_de(ctx, pedido.get("diretoria_id")) + emails
        aprovado = antes == salas.APROVADO
        inicio, fim = (pedido["sala_inicio"], pedido["sala_fim"]) if aprovado else (pedido["inicio"], pedido["fim"])
        _enviar(salas.sem_quem_pediu(ctx, pedido, emails), *email_sala_cancelada(
            pedido["titulo"], ctx.nome(pedido["solicitante_id"]), _nome_do_projeto(ctx, pedido),
            _quando(inicio, fim), pedido["sala"] if aprovado else None,
            saiu if aprovado and (saiu or pedido.get("na_agenda")) else None, _link()))
    except Exception as exc:  # noqa: BLE001
        registrar_falha_externa("salas.aviso", exc, 200)
