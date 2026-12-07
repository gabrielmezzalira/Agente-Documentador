"""Confirmação das ações que mexem em nota ou apagam algo. O código é assinado
(HMAC com JWT_SECRET), não fica no banco: carrega a validade e só confere com a
mesma pessoa, a mesma ferramenta e os mesmos argumentos da prévia."""
import hashlib
import hmac
import json
import os
import time

VALIDADE_SEGUNDOS = 600
RECUSA = "A confirmação não bate com o pedido; peça a prévia de novo."


def _assinatura(pessoa_id: str, ferramenta: str, args: dict, expira: int) -> str:
    msg = f"{pessoa_id}|{ferramenta}|{json.dumps(args, sort_keys=True, ensure_ascii=False, default=str)}|{expira}"
    return hmac.new(os.environ["JWT_SECRET"].encode(), msg.encode(), hashlib.sha256).hexdigest()[:24]


def gerar(pessoa_id: str, ferramenta: str, args: dict, agora: float | None = None) -> str:
    expira = int(agora if agora is not None else time.time()) + VALIDADE_SEGUNDOS
    return f"{expira}.{_assinatura(pessoa_id, ferramenta, args, expira)}"


def conferir(pessoa_id: str, ferramenta: str, args: dict, codigo: str, agora: float | None = None) -> bool:
    try:
        expira_txt, assinatura = codigo.split(".", 1)
        expira = int(expira_txt)
    except (AttributeError, ValueError):
        return False
    if (agora if agora is not None else time.time()) > expira:
        return False
    return hmac.compare_digest(assinatura, _assinatura(pessoa_id, ferramenta, args, expira))
