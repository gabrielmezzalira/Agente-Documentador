"""Projetos e conquistas do Meu perfil: quem vê, o que conta e o que fica de fora."""
import pytest
from fastapi.testclient import TestClient

from main import app
from services import conquistas
from services import google_agenda as google
from tests.fake_supabase import FakeClient

EU, OUTRA = "pessoa@citi.org.br", "ana@citi.org.br"
PESOS = {"arquetipo": "padrao", "peso_entrega": 0.6, "peso_gerente": 0.2, "peso_qualidade": 0.2, "peso_autonomia": 0}


def _projeto(pid, subarea="dados", entregue=False):
    return {"id": pid, "name": f"Projeto {pid}", "subarea": subarea, "is_delivered": entregue, "arquetipo": "padrao"}


def _op(oid, pid, email=EU, **extra):
    return {"id": oid, "project_id": pid, "nome": oid, "email": email, "papel": None, "ativo": True,
            "data_entrada": "2026-01-01T00:00:00+00:00", "data_saida": None, **extra}


@pytest.fixture
def amb(monkeypatch, autenticar):
    """Eu no squad de um projeto de Tech em andamento, com a conta do CITi conectada."""
    monkeypatch.setattr(conquistas, "atualizar_entrega_das_sprints", lambda *_: None)
    fake = FakeClient({
        "pessoa": [{"id": "pessoa-teste", "nome": "Eu", "email": EU, "cargo": "operacional"}],
        google.TABELA: [{"pessoa_id": "pessoa-teste", "google_email": EU, "token_cifrado": "t", "expirada_em": None}],
        "projects": [_projeto("p1")],
        "operacionais": [_op("op-eu", "p1")],
        "pesos_arquetipo": [PESOS],
    })
    for mod in ("routers.perfil", "services.auth"):
        monkeypatch.setattr(f"{mod}.get_client", lambda: fake)

    class Amb:
        t = fake.tables

        @staticmethod
        def ver():
            r = autenticar(TestClient(app), "operacional").get("/perfil/conquistas")
            assert r.status_code == 200, r.text
            corpo = r.json()
            corpo["por_id"] = {c["id"]: c for c in corpo["conquistas"]}
            return corpo

        @classmethod
        def ganhou(cls, peca):
            return cls.ver()["por_id"][peca]["nivel"]
    return Amb


# ------------------------------------------------------------------ quem vê

def test_exige_login():
    assert TestClient(app).get("/perfil/conquistas").status_code == 401


def test_sem_a_conta_do_citi_nada_aparece(amb):
    amb.t[google.TABELA] = []
    corpo = amb.ver()
    assert (corpo["liberado"], corpo["projetos"], corpo["conquistas"]) == (False, [], [])


def test_conexao_expirada_mantem_as_conquistas(amb):
    amb.t[google.TABELA][0]["expirada_em"] = "2026-12-01T00:00:00Z"
    assert amb.ver()["liberado"] is True


def test_so_os_meus_projetos(amb):
    amb.t["projects"].append(_projeto("p2"))
    amb.t["operacionais"].append(_op("op-ana", "p2", OUTRA))
    assert [p["id"] for p in amb.ver()["projetos"]] == ["p1"]


def test_resposta_nao_traz_nota_nem_colegas(amb):
    _fechar(amb, {1: (90, 50), 2: (90, 50)})
    texto = str(amb.ver()).lower()
    assert OUTRA not in texto and "score" not in texto and "nota" not in texto


# ------------------------------------------------------------------ projetos

def test_em_andamento_vira_trofeu_e_volta_se_a_entrega_for_desfeita(amb):
    assert (amb.ganhou("projeto-em-andamento"), amb.ganhou("projeto-finalizado")) == (1, None)
    amb.t["projects"][0]["is_delivered"] = True
    assert (amb.ganhou("projeto-em-andamento"), amb.ganhou("projeto-finalizado"), amb.ganhou("entregas")) == (None, 1, 1)
    amb.t["projects"][0]["is_delivered"] = False
    assert (amb.ganhou("projeto-em-andamento"), amb.ganhou("projeto-finalizado")) == (1, None)


def test_quem_saiu_antes_do_fim_ganha_o_trofeu(amb):
    amb.t["operacionais"][0] |= {"ativo": False, "data_saida": "2026-02-01T00:00:00+00:00"}
    assert amb.ganhou("projeto-em-andamento") is None
    amb.t["projects"][0]["is_delivered"] = True
    corpo = amb.ver()
    assert corpo["projetos"][0]["saiu"] is True
    assert corpo["por_id"]["projeto-finalizado"]["total"] == 1


def test_pta_nao_conta_para_nada(amb):
    amb.t["projects"] = [_projeto("p1", "pta", entregue=True)]
    amb.t["operacionais"][0]["tech_lead"] = True
    amb.t["projeto_gerentes"] = [{"project_id": "p1", "pessoa_id": "pessoa-teste", "criado_em": "2026-01-01T00:00:00Z"}]
    corpo = amb.ver()
    assert corpo["projetos"] == []
    assert all(c["total"] == 0 for c in corpo["conquistas"])


def test_email_com_maiuscula_e_a_mesma_pessoa(amb):
    amb.t["operacionais"][0]["email"] = "Pessoa@CITi.org.br"
    assert len(amb.ver()["projetos"]) == 1


def test_niveis_de_entregas(amb):
    amb.t["projects"] = [_projeto(f"p{i}", entregue=True) for i in range(4)]
    amb.t["operacionais"] = [_op(f"o{i}", f"p{i}") for i in range(4)]
    assert amb.ver()["por_id"]["entregas"] == {"id": "entregas", "total": 4, "niveis": [1, 3, 5], "nivel": 3, "proximo": 5}


# ------------------------------------------------------------------ funções

def test_gerente_e_papel_no_projeto(amb):
    assert amb.ganhou("gerente") is None
    amb.t["projeto_gerentes"] = [{"project_id": "p1", "pessoa_id": "pessoa-teste", "criado_em": "2026-01-01T00:00:00Z"}]
    corpo = amb.ver()
    assert corpo["por_id"]["gerente"]["nivel"] == 1
    assert corpo["projetos"][0]["papeis"] == ["Gerente", "Operacional"]


def test_head_atual_e_quem_ja_foi(amb):
    assert amb.ganhou("head") is None
    amb.t["audit_log"] = [{"id": "a", "rota": "/pessoas/outra/cargo", "acao": "cargo -> lider"}]
    assert amb.ganhou("head") is None
    amb.t["audit_log"].append({"id": "b", "rota": "/pessoas/pessoa-teste/cargo", "acao": "cargo -> lider"})
    assert amb.ganhou("head") == 1
    amb.t["audit_log"] = []
    amb.t["pessoa"][0]["cargo"] = "lider"
    assert amb.ganhou("head") == 1


def test_tech_lead_e_builder_sao_independentes(amb):
    amb.t["operacionais"][0]["tech_lead"] = True
    assert (amb.ganhou("tech-lead"), amb.ganhou("builder"), amb.ganhou("top-performance")) == (1, None, None)
    amb.t["operacionais"][0] |= {"tech_lead": False, "builder_experiente": True}
    assert (amb.ganhou("tech-lead"), amb.ganhou("builder")) == (None, 1)


# ------------------------------------------------------------------ Tech e Produto

def _passou_para_tech(amb, quando="2026-06-01T00:00:00+00:00"):
    amb.t["projeto_encaminhamentos"] = [{"id": "e1", "project_id": "p1", "origem": "dev", "destino": "dados", "created_at": quando}]


def _gerente(amb, *vinculos):
    amb.t["projeto_gerentes"] = [{"project_id": p, "pessoa_id": "pessoa-teste", "criado_em": q} for p, q in vinculos]


def test_gerente_de_um_projeto_de_cada_area(amb):
    amb.t["projects"].append(_projeto("p2", "dev"))
    _gerente(amb, ("p1", "2026-01-01T00:00:00Z"))
    assert amb.ganhou("gerente-tech-produto") is None
    _gerente(amb, ("p1", "2026-01-01T00:00:00Z"), ("p2", "2026-01-01T00:00:00Z"))
    assert amb.ganhou("gerente-tech-produto") == 1


def test_o_mesmo_projeto_que_passou_para_tech_vale_pelos_dois(amb):
    _passou_para_tech(amb)
    _gerente(amb, ("p1", "2026-01-01T00:00:00Z"))
    assert amb.ganhou("gerente-tech-produto") == 1
    _gerente(amb, ("p1", "2026-07-01T00:00:00Z"))  # só entrou depois da passagem
    assert amb.ganhou("gerente-tech-produto") is None


def test_membro_de_tech_que_participou_do_discovery(amb):
    assert amb.ganhou("tech-discovery") is None
    _passou_para_tech(amb)
    assert amb.ganhou("tech-discovery") == 1
    amb.t["operacionais"][0]["data_saida"] = "2026-03-01T00:00:00+00:00"  # saiu ainda em Produto
    assert amb.ganhou("tech-discovery") is None


def test_so_produto_nao_e_tech_no_discovery(amb):
    amb.t["projects"][0]["subarea"] = "dev"
    assert amb.ganhou("tech-discovery") is None


# ------------------------------------------------------------------ task limpa

def _tasks(amb, n, op="op-eu"):
    amb.t["tasks"] = [{"id": f"t{i:03}", "operacional_id": op, "coluna_kanban": "concluida"} for i in range(n)]
    amb.t["task_transicoes"] = [
        {"id": f"x{i:03}", "task_id": f"t{i:03}", "operacional_id": op, "campo": "coluna_kanban", "para": "concluida",
         "timestamp": "2026-02-01T00:00:00Z"} for i in range(n)]


def test_niveis_de_task_limpa_com_mais_de_um_lote(amb):
    _tasks(amb, 9)
    assert amb.ganhou("task-limpa") is None
    _tasks(amb, 130)
    assert amb.ver()["por_id"]["task-limpa"]["total"] == 130
    assert amb.ganhou("task-limpa") == 100


def test_task_travada_ou_corrigida_nao_e_limpa(amb):
    _tasks(amb, 12)
    amb.t["task_travamentos"] = [
        {"id": "1", "task_id": "t000", "operacional_id": "op-eu", "dispensado": False},
        {"id": "2", "task_id": "t001", "operacional_id": "op-eu", "dispensado": True},   # o gerente dispensou
        {"id": "3", "task_id": "t002", "operacional_id": "op-ana", "dispensado": False},  # travou com outra pessoa
    ]
    amb.t["task_reaberturas"] = [{"id": "1", "task_id": "t003", "operacional_id": "op-eu"}]
    assert amb.ver()["por_id"]["task-limpa"]["total"] == 10


def test_task_conta_para_quem_concluiu(amb):
    _tasks(amb, 3)
    amb.t["task_transicoes"][0]["operacional_id"] = "op-ana"  # a Ana concluiu; hoje está no meu nome
    amb.t["tasks"][1]["coluna_kanban"] = "em_andamento"  # reaberta: ainda não está concluída
    amb.t["task_transicoes"][2]["operacional_id"] = None  # antiga, sem registro: vale o responsável
    assert amb.ver()["por_id"]["task-limpa"]["total"] == 1


# ------------------------------------------------------------------ top performance

def _fechar(amb, sprints, regua=2):
    """{número da sprint: (minha entrega, entrega da Ana)}"""
    amb.t["operacionais"] = [_op("op-eu", "p1"), _op("op-ana", "p1", OUTRA)]
    amb.t["sprints"] = [{"id": f"s{n}", "numero": n} for n in sprints]
    amb.t["pontuacao_operacional_sprint"] = [
        {"id": f"{op}-{n}", "operacional_id": op, "sprint_id": f"s{n}", "projeto_id": "p1", "finalizado_em": f"2026-0{n}",
         "sprint_fim": f"2026-0{n}-01T00:00:00+00:00", "entrega_modo": "PONTOS_ATRIBUIDOS", "regua_versao": regua,
         "entrega_pontos_concluidos": pontos, "entrega_pontos_alocados": 100, "entrega_pontos_penalizados": 0,
         "qualidade_reaberturas": 0, "qualidade_tasks_concluidas": 1, "autonomia_bloqueios_resolvidos_proprio": 0,
         "autonomia_bloqueios_totais": 0, "gerente_media": 4}
        for n, par in sprints.items() for op, pontos in zip(("op-eu", "op-ana"), par) if pontos is not None]


def _vezes(amb):
    return amb.ver()["por_id"]["top-performance"]["total"]


def test_um_periodo_sao_duas_sprints_fechadas(amb):
    _fechar(amb, {1: (90, 50)})
    assert _vezes(amb) == 0
    _fechar(amb, {1: (90, 50), 2: (90, 50)})
    assert _vezes(amb) == 1
    _fechar(amb, {1: (90, 50), 2: (90, 50), 3: (90, 50)})
    assert _vezes(amb) == 1


def test_vale_a_soma_das_duas_sprints(amb):
    _fechar(amb, {1: (60, 50), 2: (40, 90)})
    assert _vezes(amb) == 0


def test_empate_premia_e_sozinho_no_squad_nao(amb):
    _fechar(amb, {1: (80, 80), 2: (80, 80)})
    assert _vezes(amb) == 1
    _fechar(amb, {1: (80, None), 2: (80, None)})
    assert _vezes(amb) == 0


def test_colega_que_saiu_continua_na_disputa(amb):
    _fechar(amb, {1: (50, 90), 2: (50, 90)})
    amb.t["operacionais"][1]["ativo"] = False
    assert _vezes(amb) == 0


# ------------------------------------------------------------------ migrações pendentes e registro da passagem

class SemMigracoes(FakeClient):
    def table(self, nome):
        if nome in ("projeto_gerentes", "projeto_encaminhamentos"):
            raise RuntimeError(f"PGRST205 Could not find the table 'public.{nome}' in the schema cache")
        tabela = super().table(nome)
        if nome != "operacionais":
            return tabela
        original = tabela.select

        def select(colunas="*", *a, **k):
            if "tech_lead" in colunas:
                raise RuntimeError("42703 column operacionais.tech_lead does not exist")
            return original(colunas, *a, **k)
        tabela.select = select
        return tabela


def test_sem_as_migracoes_o_resto_funciona(amb, monkeypatch):
    fake = SemMigracoes(amb.t)
    monkeypatch.setattr("routers.perfil.get_client", lambda: fake)
    corpo = amb.ver()
    assert len(corpo["projetos"]) == 1 and corpo["por_id"]["tech-lead"]["nivel"] is None


def test_mudar_de_area_guarda_a_passagem(monkeypatch, autenticar):
    linha = {**_projeto("p1", "dev"), "client": "CITi", "created_at": "2026-01-01T00:00:00+00:00"}
    fake = FakeClient({"projects": [linha]})
    monkeypatch.setattr("routers.projects.get_client", lambda: fake)
    monkeypatch.setattr("services.auth.get_client", lambda: fake)
    c = autenticar(TestClient(app), "gerente")
    for _ in range(2):  # repetir a mesma área não cria outro registro
        assert c.patch("/projects/p1/subarea", json={"subarea": "dados"}).status_code == 200
    registros = [(r["origem"], r["destino"], r["autor"]) for r in fake.tables["projeto_encaminhamentos"]]
    assert registros == [("dev", "dados", EU)]


@pytest.mark.parametrize("cargo,status", [("operacional", 403), ("gerente", 200)])
def test_so_a_gestao_marca_tech_lead(monkeypatch, autenticar, cargo, status):
    fake = FakeClient({"operacionais": [_op("op-eu", "p1", created_at="2026-01-01T00:00:00+00:00")]})
    for mod in ("routers.operacionais", "services.auth"):
        monkeypatch.setattr(f"{mod}.get_client", lambda: fake)
    r = autenticar(TestClient(app), cargo).patch("/operacionais/op-eu", json={"tech_lead": True})
    assert r.status_code == status
    assert fake.tables["operacionais"][0].get("tech_lead", False) is (status == 200)
    if status == 200:
        assert r.json()["tech_lead"] is True and r.json()["builder_experiente"] is False


# ------------------------------------------------------------------ avisos

def _novas(amb):
    return [n["chave"] for n in amb.ver()["novas"]]


@pytest.fixture
def depois_da_v39(amb):
    """Conta que já passou pelo primeiro acesso, sem nada visto."""
    amb.t["pessoa"][0][conquistas.COLUNA_INICIO] = "2026-12-27T00:00:00+00:00"
    return amb


def _ver_aviso(autenticar, *chaves, cargo="operacional"):
    return autenticar(TestClient(app), cargo).post("/perfil/conquistas/vistas", json={"chaves": list(chaves)})


def test_quem_ja_tinha_conquistas_nao_recebe_avisos_antigos(amb):
    assert _novas(amb) == []
    assert [v["chave"] for v in amb.t[conquistas.TABELA_VISTAS]] == ["projeto-em-andamento:p1"]
    assert amb.t["pessoa"][0][conquistas.COLUNA_INICIO]
    amb.t["projects"][0]["is_delivered"] = True  # o que vem depois do primeiro acesso avisa
    assert _novas(amb) == ["projeto-finalizado:p1", "entregas-1"]


def test_primeiro_acesso_vale_mesmo_sem_a_conta_do_citi(amb):
    conexao, amb.t[google.TABELA] = amb.t[google.TABELA], []
    corpo = amb.ver()
    assert (corpo["liberado"], corpo["conquistas"], corpo["novas"]) == (False, [], [])
    amb.t["projects"][0]["is_delivered"] = True
    assert _novas(amb) == []  # sem a conta, nenhum aviso
    amb.t[google.TABELA] = conexao
    assert _novas(amb) == ["projeto-finalizado:p1", "entregas-1"]


def test_cada_aviso_aparece_uma_unica_vez(depois_da_v39, autenticar):
    amb = depois_da_v39
    assert _novas(amb) == ["projeto-em-andamento:p1"]
    for _ in range(2):  # duas abas abertas: repetir não dá erro nem duplica
        assert _ver_aviso(autenticar, "projeto-em-andamento:p1").status_code == 204
    assert _novas(amb) == [] and len(amb.t[conquistas.TABELA_VISTAS]) == 1
    amb.t["operacionais"][0]["ativo"] = False  # perdeu e ganhou de novo: não repete
    assert _novas(amb) == []
    amb.t["operacionais"][0]["ativo"] = True
    assert _novas(amb) == []


def test_o_que_o_colega_viu_nao_conta_para_mim(depois_da_v39):
    depois_da_v39.t[conquistas.TABELA_VISTAS] = [{"pessoa_id": "outra", "chave": "projeto-em-andamento:p1"}]
    assert _novas(depois_da_v39) == ["projeto-em-andamento:p1"]


def test_projetos_avisam_um_a_um_e_niveis_tambem(depois_da_v39, autenticar):
    amb = depois_da_v39
    amb.t["projects"] = [_projeto(f"p{i}", entregue=i > 0) for i in range(4)]
    amb.t["operacionais"] = [_op(f"o{i}", f"p{i}") for i in range(4)]
    assert _novas(amb) == ["projeto-em-andamento:p0", "projeto-finalizado:p1", "projeto-finalizado:p2",
                           "projeto-finalizado:p3", "entregas-1", "entregas-3"]
    assert amb.ver()["novas"][1] == {"chave": "projeto-finalizado:p1", "id": "projeto-finalizado", "nivel": 1, "projeto": "Projeto p1"}
    assert _ver_aviso(autenticar, *_novas(amb)).status_code == 204
    amb.t["projects"].append(_projeto("p4", entregue=True))
    amb.t["operacionais"].append(_op("o4", "p4"))
    assert _novas(amb) == ["projeto-finalizado:p4"]  # 4 projetos: nenhum nível novo


def test_pta_nao_avisa(depois_da_v39):
    depois_da_v39.t["projects"] = [_projeto("p1", "pta", entregue=True)]
    assert _novas(depois_da_v39) == []


def test_aviso_de_top_performance_so_traz_a_quantidade(depois_da_v39):
    _fechar(depois_da_v39, {1: (90, 50), 2: (90, 50)})
    aviso = next(n for n in depois_da_v39.ver()["novas"] if n["id"] == "top-performance")
    assert aviso == {"chave": "top-performance-1", "id": "top-performance", "nivel": 1, "projeto": None}


def test_marcar_como_visto_exige_login_e_chave_valida(amb, autenticar):
    assert TestClient(app).post("/perfil/conquistas/vistas", json={"chaves": ["head"]}).status_code == 401
    for chaves in ([], ["<script>"], ["a" * 101], ["head"] * 51):
        assert _ver_aviso(autenticar, *chaves).status_code == 422
    assert conquistas.TABELA_VISTAS not in amb.t


def test_sem_a_v39_o_perfil_funciona_sem_avisos(amb, monkeypatch):
    class SemV39(FakeClient):
        def table(self, nome):
            assert nome != conquistas.TABELA_VISTAS
            tabela = super().table(nome)
            original = tabela.select

            def select(colunas="*", *a, **k):
                if conquistas.COLUNA_INICIO in colunas:
                    raise RuntimeError(f"42703 column pessoa.{conquistas.COLUNA_INICIO} does not exist")
                return original(colunas, *a, **k)
            tabela.select = select
            return tabela
    fake = SemV39(amb.t)
    monkeypatch.setattr("routers.perfil.get_client", lambda: fake)
    corpo = amb.ver()
    assert len(corpo["projetos"]) == 1 and corpo["novas"] == []
