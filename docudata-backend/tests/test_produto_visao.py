"""Leitura da visão de Produto: regras da tela e acesso às rotas (parte b)."""
from datetime import date

import pytest
from fastapi.testclient import TestClient

from main import app
from services.produto import drive as drive_produto
from services.produto.dados import TABELAS_PRODUTO, carregar
from services.produto.visao import montar
from tests.fake_supabase import FakeClient

PID, TECH = "proj-prod", "proj-tech"
HOJE = date(2026, 12, 19)


def _tabelas(com_v30=True):
    t = {
        "pessoa": [{"id": "pessoa-teste", "nome": "Eu", "email": "pessoa@citi.org.br", "cargo": "gerente"}],
        "projects": [
            {"id": PID, "name": "Discovery", "subarea": "dev", "data_inicio": "2026-12-07", "data_fim_contratada": "2027-01-16"},
            {"id": TECH, "name": "Tech", "subarea": "dados"},
        ],
        "sprints": [
            {"id": "s1", "project_id": PID, "numero": 1, "iniciada": True, "avaliacao_completa_em": None},
            {"id": "s2", "project_id": PID, "numero": 2, "iniciada": False, "avaliacao_completa_em": None},
        ],
        "funcionalidades": [
            {"id": "f1", "project_id": PID, "id_funcional": "F01", "titulo": "AS-IS", "criterios_aceite": ["c"],
             "prioridade": "must", "status": "em_andamento", "responsavel": None, "sprint_alvo": "1"},
            {"id": "f5", "project_id": PID, "id_funcional": "F05", "titulo": "Gargalos", "criterios_aceite": [],
             "prioridade": "should", "status": "nao_iniciada", "responsavel": None, "sprint_alvo": "2"},
        ],
        "operacionais": [
            {"id": "op-a", "project_id": PID, "nome": "Antonio"},
            {"id": "op-g", "project_id": PID, "nome": "Gabriela"},
        ],
        "tasks": [
            {"id": "t1", "project_id": PID, "titulo": "Travada no tempo", "funcionalidade_id": "f1", "operacional_id": "op-a",
             "pontos": 3, "coluna_kanban": "planejado", "bloqueado": False, "travado_automatico": True, "travado_override": False},
            {"id": "t2", "project_id": PID, "titulo": "Dividida", "funcionalidade_id": "f1", "operacional_id": "op-g",
             "pontos": 3, "coluna_kanban": "em_andamento", "bloqueado": False, "travado_automatico": False, "travado_override": False},
            {"id": "t3", "project_id": PID, "titulo": "Feita", "funcionalidade_id": "f1", "operacional_id": "op-a",
             "pontos": 2, "coluna_kanban": "concluida", "bloqueado": False, "travado_automatico": False, "travado_override": False},
            {"id": "t4", "project_id": PID, "titulo": "Sem dono", "funcionalidade_id": "f1", "operacional_id": None,
             "pontos": 2, "coluna_kanban": "planejado", "bloqueado": True, "travado_automatico": False, "travado_override": False},
            {"id": "t5", "project_id": PID, "titulo": "Liberada", "funcionalidade_id": "f1", "operacional_id": "op-a",
             "pontos": 1, "coluna_kanban": "em_andamento", "bloqueado": False, "travado_automatico": True, "travado_override": True},
        ],
        "task_transicoes": [
            {"task_id": "t3", "campo": "coluna_kanban", "para": "concluida", "timestamp": "2026-12-10T12:00:00Z"},
            {"task_id": "t3", "campo": "coluna_kanban", "para": "concluida", "timestamp": "2026-12-15T12:00:00Z"},
        ],
    }
    if com_v30:
        t.update({
            "produto_projetos": [{"project_id": PID, "recesso_inicio": "2026-12-19", "recesso_fim": "2027-01-03",
                                  "checkpoint_dia": 5, "checkpoint_hora": "15:00", "checkpoint_com_quem": "João",
                                  "checkpoint_desde": "2026-12-11", "pontos_focais": "Igor e Maria Fernanda"}],
            "produto_sprints": [{"sprint_id": "s1", "project_id": PID, "nome": "Imersão", "qtd_semanas": 2}],
            "produto_sprint_checklist": [{"id": "c1", "sprint_id": "s1", "project_id": PID, "texto": "Mapas enviados", "feito": False, "ordem": 0}],
            "produto_entregaveis": [{"funcionalidade_id": "f1", "project_id": PID, "prazo": "2026-12-11", "link_arquivo": None}],
            "produto_tasks": [
                {"task_id": "t1", "project_id": PID, "prazo": "2026-12-11", "prazo_origem": "planning", "depende_cliente": False},
                {"task_id": "t3", "project_id": PID, "prazo": "2026-12-11", "prazo_origem": "planning", "depende_cliente": True},
            ],
            "task_responsaveis": [
                {"task_id": "t2", "operacional_id": "op-g", "project_id": PID, "ordem": 1},
                {"task_id": "t2", "operacional_id": "op-a", "project_id": PID, "ordem": 2},
            ],
            "produto_eventos": [{"id": "e1", "project_id": PID, "data": "2026-12-09", "hora": "17:00:00", "tipo": "cliente",
                                 "titulo": "Entrevista com a Maria Fernanda", "detalhe": None}],
            "produto_links": [], "produto_combinados": [], "produto_sistemas": [], "produto_atencao": [],
        })
    return t


class FakeSemV30(FakeClient):
    """Como o PostgREST sem a migração: tabela de Produto ausente dá erro."""
    def table(self, name):
        if name in TABELAS_PRODUTO and name not in self.tables:
            raise RuntimeError(f"PGRST205 Could not find the table 'public.{name}' in the schema cache")
        return super().table(name)


def _visao(com_v30=True):
    client = FakeSemV30(_tabelas(com_v30))
    projeto = client.table("projects").select("*").eq("id", PID).execute().data[0]
    return montar(carregar(client, projeto), HOJE)


def test_sprint_1_vai_de_07_a_18_12_e_sprint_2_sem_semanas():
    v = _visao()
    s1, s2 = v["sprints"]
    assert (s1["inicio"], s1["fim"], s1["status"], s1["nome"]) == ("2026-12-07", "2026-12-18", "atual", "Imersão")
    assert s2["inicio"] is None and s2["status"] == "futura"
    assert v["semanas"] == {"total": 4, "usadas": 2, "livres": 2}
    assert [e["codigo"] for e in s1["entregaveis"]] == ["F01"]
    assert s1["entregaveis"][0]["prazo"] == "2026-12-11"
    assert s1["checklist"][0]["texto"] == "Mapas enviados"


def test_proxima_entrega_um_dia_depois_do_fim():
    assert _visao()["proxima_entrega"] == {"sprint_numero": 1, "fim": "2026-12-18", "dias": -1}


def test_travada_atrasada_concluida_e_pontos_divididos():
    tk = _visao()["tasks"]
    assert tk["t1"]["travada"] and tk["t1"]["atrasada"]
    assert tk["t4"]["travada"]                      # bloqueio manual também é travada
    assert not tk["t5"]["travada"]                  # travamento liberado pelo gerente
    assert not tk["t3"]["atrasada"] and tk["t3"]["concluida_em"] == "2026-12-15"
    assert tk["t3"]["depende_cliente"] is True
    assert [(r["nome"], r["pontos"]) for r in tk["t2"]["responsaveis"]] == [("Gabriela", 2), ("Antonio", 1)]
    assert tk["t4"]["responsaveis"] == []


def test_precisa_de_atencao_automatico():
    tipos = {a["tipo"]: a for a in _visao()["atencao_auto"]}
    assert tipos["late"]["quantidade"] == 1 and "11/12" in tipos["late"]["detalhe"]
    assert tipos["trav"]["quantidade"] == 2
    assert tipos["sem"]["detalhe"] == "Sem dono"


def test_agenda_semana_a_semana_com_recesso_checkpoint_e_fim_de_sprint():
    ag = {w["segunda"]: w for w in _visao()["agenda"]}
    assert ag["2026-12-07"]["sprint"] == "Sprint 1 · semana 1"
    assert ag["2026-12-21"]["sprint"] == "Recesso"
    assert ag["2027-01-04"]["sprint"] == "Semana do contrato ainda sem sprint"
    dia = lambda seg, i: ag[seg]["dias"][i]  # noqa: E731
    assert any(i["titulo"] == "Entrevista com a Maria Fernanda" and i["hora"] == "17:00" for i in dia("2026-12-07", 2)["itens"])
    assert any(i.get("gerado") == "checkpoint" for i in dia("2026-12-07", 4)["itens"])  # sex 11/12, o primeiro
    assert not any(i.get("gerado") == "checkpoint" for i in dia("2026-12-07", 3)["itens"])  # só às sextas
    assert any(i.get("gerado") == "checkpoint" for i in dia("2026-12-14", 4)["itens"])
    assert any(i.get("gerado") == "fim_sprint" for i in dia("2026-12-14", 4)["itens"])
    assert dia("2026-12-21", 0)["recesso"] and not dia("2026-12-21", 0)["itens"]
    assert any(i.get("gerado") == "task_concluida" for i in dia("2026-12-14", 1)["itens"])  # t3 em 15/12


def test_sem_v30_abre_com_o_que_ja_existe():
    v = _visao(com_v30=False)
    assert v["ativo"] is False
    assert v["sprints"][0]["inicio"] is None
    assert [e["codigo"] for e in v["sprints"][0]["entregaveis"]] == ["F01"]
    assert v["tasks"]["t2"]["responsaveis"] == [{"operacional_id": "op-g", "nome": "Gabriela", "pontos": 3}]
    assert v["tasks"]["t1"]["travada"] is True


# ---------------------------------------------------------------- rotas


@pytest.fixture
def cliente(monkeypatch, autenticar):
    fake = FakeClient(_tabelas())
    monkeypatch.setattr("routers.produto.get_client", lambda: fake)
    monkeypatch.setattr("services.auth.get_client", lambda: fake, raising=False)
    c = autenticar(TestClient(app), "gerente")
    return c, fake


def test_rota_devolve_a_visao_do_projeto_de_produto(cliente):
    c, _ = cliente
    r = c.get(f"/produto/projetos/{PID}")
    assert r.status_code == 200, r.text
    assert r.json()["sprints"][0]["fim"] == "2026-12-18"


def test_projeto_tech_nao_tem_visao_de_produto(cliente):
    c, _ = cliente
    assert c.get(f"/produto/projetos/{TECH}").status_code == 404
    assert c.get(f"/produto/projetos/{TECH}/drive").status_code == 404


def test_sem_login_nao_entra():
    assert TestClient(app).get(f"/produto/projetos/{PID}").status_code == 401


def test_drive_sem_pasta_configurada(cliente):
    c, _ = cliente
    assert c.get(f"/produto/projetos/{PID}/drive").json() == {"configurada": False, "ativo": True}


# ---------------------------------------------------------------- Drive


class _Req:
    def __init__(self, v):
        self.v = v

    def execute(self):
        if isinstance(self.v, Exception):
            raise self.v
        return self.v


class FakeDrive:
    """Árvore: raiz > sub > neta; 'fora' não está dentro da raiz."""
    PASTA = drive_produto.PASTA_MIME
    META = {
        "raizraizraiz": {"id": "raizraizraiz", "name": "Discovery", "mimeType": PASTA, "parents": ["drivecomp00"]},
        "subsubsubsub": {"id": "subsubsubsub", "name": "Entrevistas", "mimeType": PASTA, "parents": ["raizraizraiz"]},
        "netanetaneta": {"id": "netanetaneta", "name": "Áudios", "mimeType": PASTA, "parents": ["subsubsubsub"]},
        "foraforafora": {"id": "foraforafora", "name": "Outro projeto", "mimeType": PASTA, "parents": ["drivecomp00"]},
        "drivecomp00": {"id": "drivecomp00", "name": "Produto", "mimeType": PASTA, "parents": []},
        "arquivoarqui": {"id": "arquivoarqui", "name": "contrato.pdf", "mimeType": "application/pdf", "parents": ["raizraizraiz"]},
    }

    def files(self):
        return self

    def get(self, fileId, **_):
        meta = self.META.get(fileId)
        return _Req(dict(meta) if meta else RuntimeError("404"))

    def list(self, q, **_):
        pai = q.split("'")[1]
        filhos = [dict(m, modifiedTime="2026-12-10T10:00:00Z", webViewLink=f"https://drive.google.com/{m['id']}",
                       lastModifyingUser={"displayName": "Luis"})
                  for m in self.META.values() if pai in m["parents"]]
        return _Req({"files": filhos})


def test_drive_lista_subpastas_e_arquivos_com_autor_e_tipo():
    r = drive_produto.listar("dev", "raizraizraiz", None, drive=FakeDrive())
    assert r["caminho"] == [{"id": "raizraizraiz", "nome": "Discovery"}]
    nomes = {i["nome"]: i for i in r["itens"]}
    assert nomes["Entrevistas"]["pasta"] and nomes["contrato.pdf"]["tipo"] == "PDF"
    assert nomes["contrato.pdf"]["autor"] == "Luis"


def test_drive_navega_para_neta_com_caminho():
    r = drive_produto.listar("dev", "raizraizraiz", "netanetaneta", drive=FakeDrive())
    assert [p["nome"] for p in r["caminho"]] == ["Discovery", "Entrevistas", "Áudios"]


def test_drive_recusa_pasta_fora_do_projeto():
    with pytest.raises(drive_produto.PastaInvalida):
        drive_produto.listar("dev", "raizraizraiz", "foraforafora", drive=FakeDrive())


def test_drive_confere_link_antes_de_aceitar():
    assert drive_produto.conferir_pasta(
        "dev", "https://drive.google.com/drive/folders/raizraizraiz?usp=sharing", drive=FakeDrive()
    ) == {"id": "raizraizraiz", "nome": "Discovery"}
    with pytest.raises(drive_produto.PastaInvalida):
        drive_produto.conferir_pasta("dev", "arquivoarqui", drive=FakeDrive())        # é arquivo
    with pytest.raises(drive_produto.PastaInvalida):
        drive_produto.conferir_pasta("dev", "naoexiste000", drive=FakeDrive())        # conta não vê
    with pytest.raises(drive_produto.PastaInvalida):
        drive_produto.conferir_pasta("dev", "http://evil.example/folders/raizraizraiz", drive=FakeDrive())
