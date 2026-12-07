"""Código de confirmação: só vale para a mesma pessoa, ferramenta e argumentos, por 10 minutos."""
from mcp_remoto import confirmacao as c

ARGS = {"task_id": "t1", "motivo": "faltou teste"}


def test_mesmo_pedido_confere():
    codigo = c.gerar("p1", "rejeitar_task", ARGS, agora=1000)
    assert c.conferir("p1", "rejeitar_task", dict(reversed(ARGS.items())), codigo, agora=1100)


def test_argumento_pessoa_ou_ferramenta_diferente_nao_confere():
    codigo = c.gerar("p1", "rejeitar_task", ARGS, agora=1000)
    assert not c.conferir("p1", "rejeitar_task", {**ARGS, "task_id": "t2"}, codigo, agora=1000)
    assert not c.conferir("p2", "rejeitar_task", ARGS, codigo, agora=1000)
    assert not c.conferir("p1", "apagar_task", ARGS, codigo, agora=1000)


def test_vencido_ou_lixo_nao_confere():
    codigo = c.gerar("p1", "rejeitar_task", ARGS, agora=1000)
    assert not c.conferir("p1", "rejeitar_task", ARGS, codigo, agora=1000 + 601)
    assert not c.conferir("p1", "rejeitar_task", ARGS, "abc", agora=1000)
    assert not c.conferir("p1", "rejeitar_task", ARGS, "9999999999.000", agora=1000)
