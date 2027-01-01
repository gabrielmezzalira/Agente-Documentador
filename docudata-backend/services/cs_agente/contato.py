"""Último contato do CS com o cliente e último registro do projeto. Só leitura, sem o agente e sem depender da v46."""
from __future__ import annotations

from datetime import date, timedelta

from services.cs_agente import comum

# Call de feedback, ou o documento que a resume, e resposta de pesquisa. Reunião do squad com o cliente não é contato do CS.
CONTATOS = {"feedback_cs": "call de feedback", "repasse_feedback": "call de feedback (repasse ao squad)", "csat": "CSAT/NPS"}
DIAS_ATENCAO, DIAS_ATRASO = 15, 30
DIAS_ENCERRAMENTO = 15  # perto do fim, o contato pode esperar a reunião de encerramento
_RITOS = {"planning": "Planning", "review": "Review", "retrospectiva": "Retrospectiva", "daily": "Daily"}


def encerramento(client, projeto: dict, hoje: date) -> dict | None:
    """Projeto nos últimos dias, ou já encerrado, e ainda sem a pesquisa final: dá para juntar tudo na reunião de encerramento.

    Projeto longo tem uma pesquisa mais curta no meio. Ela conta como contato, mas não como a final."""
    fim = projeto.get("data_fim_contratada")
    if not fim:
        return None
    ultimo_dia = date.fromisoformat(str(fim)[:10])
    faltam = (ultimo_dia - hoje).days
    if faltam > DIAS_ENCERRAMENTO:
        return None
    desde = (ultimo_dia - timedelta(days=DIAS_ENCERRAMENTO)).isoformat()
    pesquisas = client.table("cs_documentos").select("data_reuniao, created_at").eq("project_id", projeto["id"]).eq("tipo", "csat").execute().data or []
    if any(desde <= comum.dia_local(p.get("data_reuniao") or p["created_at"]) <= hoje.isoformat() for p in pesquisas):
        return None
    return {"fim": str(fim)[:10], "faltam": faltam}


def ultimo_contato(client, project_id: str, hoje: date) -> dict:
    """Vale a data informada no anexo; sem ela, o dia em que ele entrou. Data futura não conta."""
    docs = client.table("cs_documentos").select("id, tipo, titulo, data_reuniao, created_at").eq("project_id", project_id).in_("tipo", list(CONTATOS)).execute().data or []
    datas = [(comum.dia_local(d.get("data_reuniao") or d["created_at"]), d) for d in docs]
    validas = [(dia, d) for dia, d in datas if dia <= hoje.isoformat()]
    if not validas:
        return {"data": None, "origem": None, "dias": None, "situacao": "sem_registro"}
    dia, doc = max(validas, key=lambda x: x[0])
    dias = (hoje - date.fromisoformat(dia)).days
    return {"data": dia, "origem": CONTATOS[doc["tipo"]], "dias": dias,
            "situacao": "atrasado" if dias >= DIAS_ATRASO else "atencao" if dias >= DIAS_ATENCAO else "em_dia"}


def ultimo_registro(client, project_id: str) -> dict | None:
    """O mais recente que alguém colocou no projeto. Commit e movimento de task ficam de fora."""
    def recente(tabela: str, colunas: str, quando: str, filtrar=lambda q: q) -> list[dict]:
        linhas = comum.ler(lambda: filtrar(client.table(tabela).select(colunas).eq("project_id", project_id)).order(quando, desc=True).limit(1))
        return [l for l in linhas if l.get(quando)]

    achados = [(l["created_at"], f"{l['titulo']} (anexado pelo CS)") for l in recente("cs_documentos", "id, titulo, created_at", "created_at")]
    achados += [(l["created_at"], f"{'PRD' if l['tipo'] == 'prd' else 'Contrato'} do projeto") for l in recente("projeto_documentos_contrato", "id, tipo, created_at", "created_at")]
    achados += [(l["created_at"], f"{_RITOS[l['tipo_documentacao']]} da Sprint {l['sprint_number']}") for l in
                recente("ingestions", "id, tipo_documentacao, sprint_number, created_at", "created_at", lambda q: q.in_("tipo_documentacao", list(_RITOS)))]
    achados += [(l["created_at"], l.get("file_name") or "Arquivo do squad") for l in
                recente("ingestions", "id, file_name, file_type, created_at", "created_at", lambda q: q.is_("tipo_documentacao", "null").neq("file_type", "task_event"))]
    achados += [(l["registrado_em"], f"{l['titulo']} (reunião registrada)") for l in
                recente("projeto_ritos", "id, titulo, situacao, registrado_em", "registrado_em", lambda q: q.in_("situacao", ["online", "presencial", "nao_aconteceu"]))]
    achados += [(l["updated_at"], f"Relatório da Sprint {l['sprint_number']}") for l in recente("sprint_relatorios", "id, sprint_number, updated_at", "updated_at")]
    achados += [(l["modificado_em"], f"{l['nome']} (pasta do Drive)") for l in
                recente("cs_drive_arquivos", "id, nome, modificado_em", "modificado_em", lambda q: q.is_("removido_em", "null"))]
    achados += [(l["created_at"], "Reunião do discovery") for l in recente("discovery_reunioes", "id, created_at", "created_at")]
    if not achados:
        return None
    quando, rotulo = max(achados, key=lambda a: comum.dt(a[0]))
    return {"data": quando, "rotulo": comum.corte(rotulo, 160)}
