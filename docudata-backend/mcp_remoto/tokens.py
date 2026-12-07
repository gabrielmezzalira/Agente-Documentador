"""Tokens do conector do Claude (MCP remoto). O banco só guarda o hash SHA-256:
quem lê a tabela não consegue se passar por ninguém."""
import hashlib
import re
import secrets
from datetime import datetime, timedelta, timezone
from uuid import uuid4

TABELA = "mcp_tokens"
VALIDADE = {
    "pedido": timedelta(minutes=10),
    "codigo": timedelta(minutes=5),
    "access": timedelta(hours=1),
    "refresh": timedelta(days=30),
}


def _agora() -> datetime:
    return datetime.now(timezone.utc)


def ler_data(texto: str) -> datetime:
    """Lê timestamps do Postgres em qualquer Python 3: antes do 3.11 o fromisoformat só
    aceita fração de 3 ou 6 dígitos e não entende "Z"."""
    texto = texto.strip()
    if texto.endswith(("Z", "z")):
        texto = texto[:-1] + "+00:00"
    texto = re.sub(r"\.(\d+)", lambda m: "." + m.group(1)[:6].ljust(6, "0"), texto, count=1)
    data = datetime.fromisoformat(texto)
    return data if data.tzinfo else data.replace(tzinfo=timezone.utc)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def emitir(client, tipo: str, *, client_id: str, pessoa_id: str | None = None,
           dados: dict | None = None, agora: datetime | None = None) -> tuple[str, datetime]:
    agora = agora or _agora()
    token = secrets.token_urlsafe(32)
    expira = agora + VALIDADE[tipo]
    client.table(TABELA).insert({
        "id": str(uuid4()),
        "tipo": tipo,
        "token_hash": hash_token(token),
        "client_id": client_id,
        "pessoa_id": pessoa_id,
        "dados": dados or {},
        "expira_em": expira.isoformat(),
        "criado_em": agora.isoformat(),
    }).execute()
    return token, expira


def buscar(client, tipo: str, token: str, agora: datetime | None = None) -> dict | None:
    agora = agora or _agora()
    linhas = client.table(TABELA).select("*").eq("token_hash", hash_token(token)).eq("tipo", tipo).execute().data or []
    if not linhas:
        return None
    linha = linhas[0]
    if linha.get("revogado_em") or ler_data(linha["expira_em"]) <= agora:
        return None
    return linha


def revogar(client, token: str, agora: datetime | None = None) -> None:
    agora = agora or _agora()
    client.table(TABELA).update({"revogado_em": agora.isoformat()}).eq("token_hash", hash_token(token)).execute()


def revogar_conexao(client, pessoa_id: str, client_id: str, agora: datetime | None = None) -> None:
    agora = agora or _agora()
    client.table(TABELA).update({"revogado_em": agora.isoformat()}).eq("pessoa_id", pessoa_id).eq("client_id", client_id).execute()


def revogar_tudo(client, pessoa_id: str, agora: datetime | None = None) -> None:
    """Derruba todas as conexões do Claude da pessoa (ex.: depois de trocar a senha)."""
    agora = agora or _agora()
    client.table(TABELA).update({"revogado_em": agora.isoformat()}).eq("pessoa_id", pessoa_id).execute()


def marcar_uso(client, linha_id: str, agora: datetime | None = None) -> None:
    agora = agora or _agora()
    client.table(TABELA).update({"ultimo_uso_em": agora.isoformat()}).eq("id", linha_id).execute()


def conexoes(client, pessoa_id: str, agora: datetime | None = None) -> list[dict]:
    """Uma linha por cliente com refresh válido; o último uso vem dos access tokens."""
    agora = agora or _agora()
    linhas = client.table(TABELA).select("*").eq("pessoa_id", pessoa_id).execute().data or []
    vivas = [l for l in linhas if not l.get("revogado_em") and ler_data(l["expira_em"]) > agora]
    saida: dict[str, dict] = {}
    for l in sorted(vivas, key=lambda l: l["criado_em"]):
        if l["tipo"] == "refresh" and l["client_id"] not in saida:
            saida[l["client_id"]] = {"client_id": l["client_id"], "nome": (l.get("dados") or {}).get("cliente_nome", "Claude"),
                                     "criado_em": l["criado_em"], "ultimo_uso_em": None}
    for l in linhas:
        c = saida.get(l["client_id"])
        if c and l["tipo"] == "access" and l.get("ultimo_uso_em") and (c["ultimo_uso_em"] or "") < l["ultimo_uso_em"]:
            c["ultimo_uso_em"] = l["ultimo_uso_em"]
    return list(saida.values())
