"""Regra única do perfil por subárea (spec 2026-12-19, parte a)."""
from datetime import datetime, timezone
from pathlib import Path

from models.schemas import ProjectResponse
from services.perfil_projeto import ABAS_PRODUTO, eh_produto, perfil_da_subarea


def test_dev_e_a_visao_de_produto():
    p = perfil_da_subarea("dev")
    assert p.visao == "produto"
    assert p.abas == ("visao", "sprints", "escopo", "tasks", "agenda", "metricas", "tecnologias", "documentos", "links", "config")
    assert p.varios_responsaveis is True
    assert p.tem_cerimonias is False
    assert p.tem_semanas_de_sprint is True
    assert p.tem_repositorios is False


def test_tech_e_pta_seguem_a_tela_de_sempre():
    for sub, visao in (("dados", "tech"), ("pta", "pta")):
        p = perfil_da_subarea(sub)
        assert p.visao == visao
        assert p.varios_responsaveis is False
        assert p.tem_cerimonias is True
        assert p.tem_repositorios is True
        assert "escopo" in p.abas and "agenda" not in p.abas and "links" not in p.abas


def test_subarea_desconhecida_ou_produto_da_spec_11_cai_na_tela_padrao():
    for sub in ("produto", None, "", "xyz"):
        assert perfil_da_subarea(sub).visao == "tech"


def test_eh_produto_le_o_projeto_do_banco():
    assert eh_produto({"subarea": "dev"}) is True
    assert eh_produto({"subarea": "dados"}) is False
    assert eh_produto({}) is False


def test_resposta_do_projeto_leva_o_perfil():
    base = dict(id="p1", name="P", client="C", created_at=datetime(2026, 12, 1, tzinfo=timezone.utc))
    produto = ProjectResponse(subarea="dev", **base).model_dump()
    assert produto["perfil"]["visao"] == "produto"
    assert produto["perfil"]["abas"] == list(ABAS_PRODUTO)
    assert ProjectResponse(subarea="dados", **base).model_dump()["perfil"]["visao"] == "tech"


def test_nenhum_codigo_novo_de_produto_compara_subarea():
    """Só services/perfil_projeto.py decide pela subárea; o código de Produto pergunta ao perfil."""
    raiz = Path(__file__).resolve().parents[1]
    arquivos = [raiz / "routers" / "produto.py", *sorted((raiz / "services" / "produto").glob("*.py"))]
    for arq in arquivos:
        if arq.exists():
            texto = arq.read_text(encoding="utf-8")
            assert "'dev'" not in texto and '"dev"' not in texto, arq.name
