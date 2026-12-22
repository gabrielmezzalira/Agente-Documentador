"""Script de carga do US Rad contra uma API falsa (sem rede, sem banco)."""
import json
import sys
from pathlib import Path

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import carregar_us_rad as carga  # noqa: E402

DADOS = json.loads(carga.DADOS.read_text(encoding="utf-8"))
PID = DADOS["project_id"]


class ApiFalsa:
    def __init__(self, vazio=True, equipe=("Vivian Lima", "Gabriela Souza", "Matheus Rocha"), v30=True):
        self.chamadas = []
        self.vazio, self.v30 = vazio, v30
        self.ops = [{"id": f"op-{n.split()[0].lower()}", "nome": n} for n in equipe]
        self.n = 0

    def __call__(self, req: httpx.Request) -> httpx.Response:
        corpo = json.loads(req.content) if req.content else None
        self.chamadas.append((req.method, req.url.path, corpo))
        m, p = req.method, req.url.path
        if m == "GET":
            if p == f"/projects/{PID}":
                return httpx.Response(200, json={"id": PID, "perfil": {"visao": "produto"}})
            if p in (f"/projects/{PID}/sprints", "/funcionalidades"):
                return httpx.Response(200, json=[] if self.vazio else [{"id": "x"}])
            if p == f"/produto/projetos/{PID}":
                return httpx.Response(200 if self.v30 else 500, json={})
            if p == f"/operacionais/projects/{PID}":
                return httpx.Response(200, json=self.ops)
        if m == "POST" and p == "/tasks/avisar-atribuicoes":
            return httpx.Response(200, json={"enviados": [{"nome": "Gabriela", "tasks": 3}]})
        self.n += 1
        return httpx.Response(200, json={"id": f"id-{self.n}"})


def rodar(api_falsa, aplicar=True):
    cliente = httpx.Client(base_url="http://teste", transport=httpx.MockTransport(api_falsa))
    api = carga.Api(cliente)
    ops = carga.conferir(api, DADOS)
    feito = {}
    if aplicar:
        carga.carregar(api, DADOS, ops, feito)
    return feito


def test_dados_aprovados_sem_ludmilla_e_completos():
    assert len(DADOS["entregaveis"]) == 20 and len(DADOS["tasks"]) == 77 and len(DADOS["eventos"]) == 12
    assert DADOS["equipe"] == ["Vivian", "Gabriela", "Matheus"]
    for t in DADOS["tasks"]:
        assert "Ludmilla" not in t["responsaveis"]
    assert "Ludmilla" not in json.dumps(DADOS["entregaveis"] + DADOS["eventos"], ensure_ascii=False)
    assert sum(t["responsavel_a_preencher"] for t in DADOS["tasks"]) == 19
    assert DADOS["projeto"]["recesso_inicio"] == "2026-12-22" and DADOS["projeto"]["recesso_fim"] == "2027-01-04"


def test_carga_completa():
    falsa = ApiFalsa()
    feito = rodar(falsa)
    criar_task = [c for c in falsa.chamadas if c[:2] == ("POST", "/tasks")]
    assert len(criar_task) == 77
    assert all(c[2]["avisar_atribuicao"] is False and "nivel_gerente" not in c[2] for c in criar_task)
    # tasks da Ludmilla: nascem com a Gabriela e ficam sem responsável
    tirar = [c for c in falsa.chamadas if c[0] == "PATCH" and c[1].startswith("/tasks/")]
    assert len(tirar) == 19 and all(c[2] == {"operacional_id": None} for c in tirar)
    ludmilla = [c for c, t in zip(criar_task, DADOS["tasks"]) if t["responsavel_a_preencher"]]
    assert {c[2]["operacional_id"] for c in ludmilla} == {"op-gabriela"}
    # "Todas" = Gabriela, Vivian e Matheus
    varios = [c for c in falsa.chamadas if c[1].endswith("/responsaveis")]
    assert len(varios) == 10 and all(c[2]["operacionais"] == ["op-gabriela", "op-vivian", "op-matheus"] for c in varios)
    # sprints antes dos entregáveis; aviso em lote por último, com todas as tasks
    escritas = [c[1] for c in falsa.chamadas if c[0] == "POST"]
    assert max(i for i, r in enumerate(escritas) if r == f"/projects/{PID}/sprints") < escritas.index("/funcionalidades")
    assert falsa.chamadas[-1][1] == "/tasks/avisar-atribuicoes" and len(falsa.chamadas[-1][2]["task_ids"]) == 77
    assert feito["emails"] == [{"nome": "Gabriela", "tasks": 3}]
    feitos = [c for c in falsa.chamadas if c[1].startswith("/produto/checklist/")]
    assert len(feitos) == 2   # os dois primeiros da Sprint 1


@pytest.mark.parametrize("falsa,motivo", [
    (ApiFalsa(vazio=False), "vazio"),
    (ApiFalsa(v30=False), "v30"),
    (ApiFalsa(equipe=("Vivian", "Gabriela")), "Matheus"),
    (ApiFalsa(equipe=("Vivian", "Gabriela", "Matheus", "Ludmilla")), "Ludmilla"),
])
def test_nao_grava_nada_se_a_conferencia_falha(falsa, motivo):
    with pytest.raises(carga.Parar, match=motivo):
        rodar(falsa)
    assert all(c[0] == "GET" for c in falsa.chamadas)


def test_sem_aplicar_so_le(monkeypatch, capsys):
    falsa = ApiFalsa()
    real = httpx.Client
    monkeypatch.setattr(carga.httpx, "Client", lambda **kw: real(base_url="http://teste", transport=httpx.MockTransport(falsa)))
    monkeypatch.setenv("DOCUDATA_API_URL", "http://teste")
    monkeypatch.setenv("DOCUDATA_SESSION", "segredo-de-teste")
    assert carga.main([]) == 0
    assert all(c[0] == "GET" for c in falsa.chamadas)
    assert "segredo-de-teste" not in capsys.readouterr().out


def test_acha_a_equipe_pelo_nome_do_meio():
    """No banco a Gabriela é "Maria Gabriela Heleno"; o primeiro nome não basta."""
    falsa = ApiFalsa(equipe=("Vivian Azevedo", "Maria Gabriela Heleno", "Matheus Agra"))
    api = carga.Api(httpx.Client(base_url="http://teste", transport=httpx.MockTransport(falsa)))
    assert carga.conferir(api, DADOS) == {"Vivian": "op-vivian", "Gabriela": "op-maria", "Matheus": "op-matheus"}
