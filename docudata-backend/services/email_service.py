import os
from html import escape

import resend

resend.api_key = os.environ.get("RESEND_API_KEY", "")

RESEND_FROM = os.environ.get("RESEND_FROM", "DocuData <onboarding@resend.dev>")


def send_email(to: str, subject: str, body_html: str) -> None:
    """Envia email via Resend API. Lança exceção se falhar."""
    if not resend.api_key:
        raise RuntimeError("RESEND_API_KEY não configurado nas variáveis de ambiente")

    resend.Emails.send({
        "from": RESEND_FROM,
        "to": [to],
        "subject": subject,
        "html": body_html,
    })


def _base_template(titulo: str, corpo: str, badge: str = "Lembrete", rodape: str | None = None) -> str:
    rodape_final = rodape or "Este email foi enviado automaticamente pelo DocuData. Para parar de receber lembretes, remova o email do projeto nas Configurações."
    return f"""
<!DOCTYPE html>
<html lang="pt-BR">
<head><meta charset="UTF-8"><style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; background: #f7f7fa; margin: 0; padding: 32px 16px; }}
  .card {{ background: #ffffff; border-radius: 12px; max-width: 520px; margin: 0 auto; padding: 32px; border: 1px solid #e8e8ed; }}
  .badge {{ display: inline-block; background: #fff7ed; color: #c2410c; border-radius: 6px; padding: 4px 10px; font-size: 12px; font-weight: 700; margin-bottom: 16px; }}
  h2 {{ font-size: 20px; font-weight: 800; color: #111116; margin: 0 0 8px; }}
  p {{ font-size: 14px; color: #374151; line-height: 1.6; margin: 0 0 12px; }}
  .btn {{ display: inline-block; background: #111116; color: #ffffff !important; text-decoration: none; border-radius: 8px; padding: 10px 18px; font-size: 14px; font-weight: 700; margin: 8px 0 16px; }}
  .footer {{ margin-top: 24px; font-size: 11px; color: #9696a0; }}
</style></head>
<body>
  <div class="card">
    <div class="badge">DocuData · {badge}</div>
    <h2>{titulo}</h2>
    {corpo}
    <div class="footer">{rodape_final}</div>
  </div>
</body>
</html>"""


def email_planning_lembrete(projeto_nome: str, sprint_numero: int, horas_sem_planning: int) -> tuple[str, str]:
    """Retorna (subject, html) para lembrete de planning."""
    subject = f"[DocuData] Sprint {sprint_numero} de {projeto_nome} sem planning"
    corpo = f"""
    <p>A sprint <strong>{sprint_numero}</strong> do projeto <strong>{projeto_nome}</strong> foi criada há <strong>{horas_sem_planning} horas</strong> e ainda não tem documento de planning registrado.</p>
    <p>Acesse o DocuData e faça o upload do documento de planning para manter o histórico do projeto atualizado.</p>
    """
    return subject, _base_template(f"Sprint {sprint_numero} sem planning", corpo)


def email_review_lembrete(projeto_nome: str, sprint_numero: int, dias_sem_review: int) -> tuple[str, str]:
    """Retorna (subject, html) para lembrete de review."""
    subject = f"[DocuData] Sprint {sprint_numero} de {projeto_nome} sem review"
    corpo = f"""
    <p>Já se passaram <strong>{dias_sem_review} dias</strong> desde o início da sprint <strong>{sprint_numero}</strong> do projeto <strong>{projeto_nome}</strong> e ainda não há documento de review registrado.</p>
    <p>Faça o upload do documento de review no DocuData para fechar o ciclo desta sprint.</p>
    """
    return subject, _base_template(f"Sprint {sprint_numero} sem review", corpo)


def email_retro_lembrete(projeto_nome: str, sprint_numero: int, dias_sem_retro: int) -> tuple[str, str]:
    """Retorna (subject, html) para lembrete de retrospectiva."""
    subject = f"[DocuData] Sprint {sprint_numero} de {projeto_nome} sem retrospectiva"
    corpo = f"""
    <p>Já se passaram <strong>{dias_sem_retro} dias</strong> desde o início da sprint <strong>{sprint_numero}</strong> do projeto <strong>{projeto_nome}</strong> e ainda não há retrospectiva registrada.</p>
    <p>Acesse o DocuData e registre a retrospectiva desta sprint para preservar os aprendizados do time.</p>
    """
    return subject, _base_template(f"Sprint {sprint_numero} sem retrospectiva", corpo)


def email_task_atribuida(projeto_nome: str, operacional_nome: str, task_titulo: str, sprint_numero: int | None) -> tuple[str, str]:
    """Retorna (subject, html) para o aviso de atribuição de uma task a um operacional."""
    subject = f"[DocuData] Nova task atribuída: {task_titulo}"
    onde = f" (Sprint {sprint_numero})" if sprint_numero is not None else ""
    corpo = f"""
    <p>Olá, <strong>{operacional_nome}</strong>. Você foi designado(a) para a task <strong>{task_titulo}</strong>{onde} no projeto <strong>{projeto_nome}</strong>.</p>
    <p>Acesse o DocuData para ver os detalhes e o checklist da task.</p>
    """
    return subject, _base_template("Nova task atribuída a você", corpo)


def email_tasks_atribuidas_lote(projeto_nome: str, operacional_nome: str, itens: list[tuple[str, int | None]]) -> tuple[str, str]:
    """Um e-mail só com todas as tasks atribuídas de uma vez a uma pessoa (criação em lote)."""
    from html import escape
    n = len(itens)
    subject = f"[DocuData] {n} {'tasks atribuídas' if n != 1 else 'task atribuída'} a você em {projeto_nome}"
    def linha(titulo: str, sprint: int | None) -> str:
        onde = f" <span style='color:#64748b'>(Sprint {sprint})</span>" if sprint is not None else ""
        return f"<li>{escape(titulo)}{onde}</li>"

    linhas = "".join(linha(titulo, sprint) for titulo, sprint in itens)
    corpo = f"""
    <p>Olá, <strong>{escape(operacional_nome)}</strong>. Você foi designado(a) para {n} {'tasks' if n != 1 else 'task'} no projeto <strong>{escape(projeto_nome)}</strong>:</p>
    <ul>{linhas}</ul>
    <p>Acesse o DocuData para ver os detalhes, os prazos e o checklist de cada uma.</p>
    """
    return subject, _base_template("Novas tasks atribuídas a você", corpo)


def email_solicitacao_task(
    projeto_nome: str, operacional_nome: str, sprint_numero: int | None, sugestao: str | None = None
) -> tuple[str, str]:
    """Retorna (subject, html) para o pedido de task extra feito pelo operacional."""
    subject = f"[DocuData] {operacional_nome} está livre e pediu mais uma task"
    onde = f" da sprint <strong>{sprint_numero}</strong>" if sprint_numero is not None else ""
    sugestao_html = f"""
    <p style="background:#f8fafc;border-radius:8px;padding:10px 14px;"><strong>Sugestão de {operacional_nome}:</strong><br>{sugestao}</p>
    """ if sugestao else ""
    corpo = f"""
    <p><strong>{operacional_nome}</strong> concluiu tudo que estava atribuído a ele(a){onde} no projeto <strong>{projeto_nome}</strong> e está pedindo mais trabalho.</p>
    {sugestao_html}
    <p>Abra o Kanban do projeto e, se houver algo disponível, atribua uma task marcada como <strong>extra</strong>. Task extra não entra no previsto da sprint.</p>
    <p>Se não houver nada agora, é só recusar o pedido. Ele não fica pendente pra sempre.</p>
    """
    return subject, _base_template("Pedido de nova task", corpo)


def email_task_concluida(projeto_nome: str, operacional_nome: str, task_titulo: str, sprint_numero: int | None) -> tuple[str, str]:
    """Retorna (subject, html) para o aviso de conclusão de task por um operacional."""
    subject = f"[DocuData] Task concluída: {task_titulo}"
    onde = f" (Sprint {sprint_numero})" if sprint_numero is not None else ""
    corpo = f"""
    <p><strong>{operacional_nome}</strong> marcou a task <strong>{task_titulo}</strong>{onde} como concluída no projeto <strong>{projeto_nome}</strong>.</p>
    <p>Acesse o DocuData para conferir o resultado.</p>
    """
    return subject, _base_template("Task concluída", corpo)


def email_modo_pull_ativado(projeto_nome: str) -> tuple[str, str]:
    """Retorna (subject, html) para o aviso de que um projeto migrou para o
    modo de trabalho Pull (Entrega 4). Enviado pra operacionais ativos do
    projeto e gerentes/líderes — mesmo destinatário de email_task_concluida
    pro lado gerencial."""
    subject = f"[DocuData] {projeto_nome} agora está em modo Pull"
    corpo = f"""
    <p>O projeto <strong>{projeto_nome}</strong> mudou o modo de trabalho para <strong>Puxada (Pull)</strong>.</p>
    <p>A partir de agora, qualquer task da coluna <strong>Planejado</strong> pode ser puxada diretamente pelo Kanban — não é mais o gerente quem atribui.</p>
    <p>Só um limite: <strong>1 task em andamento por vez</strong> (WIP por pessoa). Conclua ou devolva a task atual antes de puxar a próxima.</p>
    <p>Acesse o DocuData para ver as tasks disponíveis na fila.</p>
    """
    return subject, _base_template("Modo de trabalho mudou para Pull", corpo, badge="Mudança de modo")


def email_task_pendente_aprovacao(projeto_nome: str, operacional_nome: str, task_titulo: str) -> tuple[str, str]:
    """Retorna (subject, html) pro aviso de que uma task está esperando
    aprovação do gerente (Entrega Pendente de aprovação)."""
    subject = f"[DocuData] Task aguardando aprovação: {task_titulo}"
    corpo = f"""
    <p><strong>{operacional_nome}</strong> marcou a task <strong>{task_titulo}</strong> como pronta no projeto <strong>{projeto_nome}</strong> — ela está esperando sua aprovação.</p>
    <p>Acesse o DocuData e aprove ou rejeite na coluna "Pendente de aprovação".</p>
    """
    return subject, _base_template("Task aguardando aprovação", corpo, badge="Aprovação pendente")


def email_task_rejeitada(projeto_nome: str, task_titulo: str, motivo: str) -> tuple[str, str]:
    """Retorna (subject, html) pro aviso de que uma task foi rejeitada e
    voltou para a fila (Entrega Pendente de aprovação)."""
    subject = f"[DocuData] Task rejeitada: {task_titulo}"
    corpo = f"""
    <p>Sua task <strong>{task_titulo}</strong> no projeto <strong>{projeto_nome}</strong> foi rejeitada e precisa de ajuste.</p>
    <p style="background:#fef2f2;border-radius:8px;padding:10px 14px;"><strong>Motivo:</strong><br>{motivo}</p>
    """
    return subject, _base_template("Task rejeitada", corpo, badge="Rejeitada")


def email_esqueci_senha(nome: str, link_redefinicao: str) -> tuple[str, str]:
    """Retorna (subject, html) para o email de redefinição de senha. O link
    expira em 30min (ver services.auth.criar_jwt_reset_senha)."""
    subject = "[DocuData] Redefinição de senha"
    corpo = f"""
    <p>Olá, {nome}. Recebemos um pedido para redefinir a senha da sua conta no DocuData.</p>
    <p><a class="btn" href="{link_redefinicao}">Definir nova senha</a></p>
    <p>Esse link expira em 30 minutos. Se você não pediu essa redefinição, pode ignorar este email — sua senha continua a mesma.</p>
    """
    rodape = "Este email foi enviado porque alguém solicitou a redefinição de senha desta conta no DocuData."
    return subject, _base_template("Redefinir sua senha", corpo, badge="Segurança", rodape=rodape)


_RODAPE_SALAS = "Este email foi enviado automaticamente pelo DocuData por causa de um pedido ou de uma reserva de sala."
_AGENDA_DA_SALA = {
    "ok": "A reserva já está na sua agenda do Google.",
    "sem_conta": "A reserva não foi para a sua agenda: conecte sua conta do Google em Meu perfil e permita o acesso "
                 "à agenda para as próximas reservas. Desta vez, anote o horário.",
    "falha": "Não foi possível colocar a reserva na sua agenda do Google. Anote o horário.",
}


def _assunto(texto: str) -> str:
    return " ".join(texto.split())


def _sala_email(titulo: str, linhas: list[str], link: str, badge: str) -> str:
    corpo = "".join(f"<p>{linha}</p>" for linha in linhas)
    corpo += f'<p><a class="btn" href="{escape(link)}">Abrir Salas</a></p>'
    return _base_template(titulo, corpo, badge=badge, rodape=_RODAPE_SALAS)


def _dados_do_pedido(projeto, solicitante, titulo, descricao, quando, alternativo) -> list[str]:
    onde = f"no projeto <strong>{escape(projeto)}</strong>" if projeto else "sem projeto"
    linhas = [
        f"<strong>{escape(solicitante)}</strong> pediu uma sala {onde}.",
        f"<strong>{escape(titulo)}</strong><br>{escape(descricao)}",
        f"Horário sugerido: {escape(quando)}",
    ]
    if alternativo:
        linhas.append(f"Horário alternativo: {escape(alternativo)}")
    return linhas


def _sala_pendente(cabecalho, pedido_de, projeto, solicitante, titulo, descricao, quando, alternativo, urgente, link):
    marca = "Urgente: " if urgente else ""
    subject = _assunto(f"[DocuData] {marca}{pedido_de} de {solicitante}: {titulo}")
    linhas = _dados_do_pedido(projeto, solicitante, titulo, descricao, quando, alternativo)
    return subject, _sala_email(cabecalho, linhas, link, "Urgente" if urgente else "Salas")


def email_sala_para_gerente(*, projeto, solicitante, titulo, descricao, quando, alternativo, urgente, link):
    return _sala_pendente("Pedido de sala para você responder", "Pedido de sala", projeto, solicitante, titulo,
                          descricao, quando, alternativo, urgente, link)


def email_sala_para_diretoria(*, projeto, solicitante, titulo, descricao, quando, alternativo, urgente, link):
    return _sala_pendente("Pedido de sala esperando reserva", "Sala para reservar", projeto, solicitante, titulo,
                          descricao, quando, alternativo, urgente, link)


def email_sala_recusada(titulo: str, quem: str, motivo: str, link: str) -> tuple[str, str]:
    linhas = [
        f"<strong>{escape(quem)}</strong> recusou o seu pedido de sala <strong>{escape(titulo)}</strong>.",
        f"<strong>Motivo:</strong><br>{escape(motivo)}",
    ]
    return _assunto(f"[DocuData] Pedido de sala recusado: {titulo}"), _sala_email(
        "Pedido de sala recusado", linhas, link, "Salas")


def email_sala_resultado(titulo: str, solicitante: str, quem: str, resultado: str, detalhe: str, link: str):
    """Confirmação para quem respondeu. `resultado`: aprovado ou recusado."""
    linhas = [
        f"<strong>{escape(quem)}</strong> respondeu o pedido de sala <strong>{escape(titulo)}</strong>, "
        f"de <strong>{escape(solicitante)}</strong>.",
        f"<strong>Resultado:</strong> pedido {resultado}.",
        escape(detalhe),
    ]
    return _assunto(f"[DocuData] Pedido de sala {resultado}: {titulo}"), _sala_email(
        f"Pedido de sala {resultado}", linhas, link, "Salas")


def email_sala_cancelada(titulo: str, solicitante: str, projeto: str | None, quando: str, sala: str | None,
                         saiu_da_agenda: bool | None, link: str):
    """`sala`: só quando havia reserva. `saiu_da_agenda`: None quando não havia o que tirar."""
    onde = f"no projeto <strong>{escape(projeto)}</strong>" if projeto else "sem projeto"
    linhas = [
        f"<strong>{escape(solicitante)}</strong> cancelou o pedido de sala <strong>{escape(titulo)}</strong>, {onde}.",
        f"Horário: {escape(quando)}",
    ]
    if sala:
        linhas.append(f"A sala <strong>{escape(sala)}</strong> está livre neste horário.")
    if saiu_da_agenda is not None:
        linhas.append("O compromisso saiu da agenda do Google de quem pediu." if saiu_da_agenda else
                      "Não foi possível confirmar a retirada do compromisso da agenda do Google de quem pediu.")
    return _assunto(f"[DocuData] Pedido de sala cancelado: {titulo}"), _sala_email(
        "Pedido de sala cancelado", linhas, link, "Salas")


def _sala_e_quando(sala: str, quando: str) -> str:
    return f"<strong>Sala:</strong> {escape(sala)}<br><strong>Quando:</strong> {escape(quando)}"


def email_sala_reservada(titulo: str, sala: str, quando: str, agenda: str, link: str) -> tuple[str, str]:
    """Reserva direta: confirmação para quem reservou. `agenda`: ok, sem_conta ou falha."""
    linhas = [f"A sala foi reservada: <strong>{escape(titulo)}</strong>.", _sala_e_quando(sala, quando),
              _AGENDA_DA_SALA[agenda]]
    return _assunto(f"[DocuData] Sala reservada: {titulo}"), _sala_email("Sala reservada", linhas, link, "Salas")


def email_sala_aprovada(titulo: str, sala: str, quando: str, horario: str, agenda: str, link: str) -> tuple[str, str]:
    """`horario`: sugerido, alternativo ou outro. `agenda`: ok, sem_conta ou falha."""
    mudou = {
        "sugerido": "É o horário que você sugeriu.",
        "alternativo": "O horário mudou: ficou o seu alternativo.",
        "outro": "O horário mudou: é diferente dos que você sugeriu.",
    }[horario]
    linhas = [
        f"Seu pedido <strong>{escape(titulo)}</strong> foi aprovado.",
        _sala_e_quando(sala, quando),
        mudou,
        _AGENDA_DA_SALA[agenda],
    ]
    return _assunto(f"[DocuData] Sala reservada: {titulo}"), _sala_email("Sala reservada", linhas, link, "Salas")
