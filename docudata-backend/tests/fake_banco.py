"""Banco em memória com o pedaço da API do supabase-py que os testes dos perfis usam."""
import copy
import sys


class _Resp:
    def __init__(self, data):
        self.data = data


class _Query:
    def __init__(self, banco, tabela):
        self.banco, self.tabela = banco, tabela
        self.filtros, self.op, self.dados = [], "select", None
        self.corte = None
        self.opcoes = {}
        self.colunas = []

    def select(self, *a, **_k):
        self.colunas = [c.strip() for c in ",".join(map(str, a)).split(",")]
        return self

    def insert(self, dados):
        self.op, self.dados = "insert", dados
        return self

    def upsert(self, dados, **opcoes):
        self.op, self.dados, self.opcoes = "upsert", dados, opcoes
        return self

    def update(self, dados):
        self.op, self.dados = "update", dados
        return self

    def delete(self):
        self.op = "delete"
        return self

    def _onde(self, f):
        self.filtros.append(f)
        return self

    def eq(self, c, v):
        return self._onde(lambda r: r.get(c) == v)

    def neq(self, c, v):
        return self._onde(lambda r: r.get(c) != v)

    def in_(self, c, v):
        return self._onde(lambda r: r.get(c) in list(v))

    def is_(self, c, _v):
        return self._onde(lambda r: r.get(c) is None)

    def gte(self, c, v):
        return self._onde(lambda r: str(r.get(c) or "") >= str(v))

    def gt(self, c, v):
        return self._onde(lambda r: str(r.get(c) or "") > str(v))

    def lte(self, c, v):
        return self._onde(lambda r: str(r.get(c) or "") <= str(v))

    def ilike(self, c, v):
        return self._onde(lambda r: str(r.get(c) or "").lower() == v.lower().replace("\\", ""))

    def order(self, *_a, **_k):
        return self

    def limit(self, n):
        self.corte = (0, n)
        return self

    def range(self, a, b):
        self.corte = (a, b + 1)
        return self

    def execute(self):
        if self.tabela in self.banco.ausentes:
            raise Exception(f"PGRST205: Could not find the table 'public.{self.tabela}'")
        for c in self.colunas:  # coluna de uma migração que ainda não rodou
            if f"{self.tabela}.{c}" in self.banco.ausentes:
                raise Exception(f"42703: column {self.tabela}.{c} does not exist")
        linhas = self.banco.tabelas.setdefault(self.tabela, [])
        if self.op in ("insert", "upsert"):
            novas = self.dados if isinstance(self.dados, list) else [self.dados]
            self.banco.escritas.append((self.op, self.tabela))
            linhas.extend(copy.deepcopy(novas))
            return _Resp(copy.deepcopy(novas))
        alvo = [r for r in linhas if all(f(r) for f in self.filtros)]
        if self.op == "update":
            self.banco.escritas.append((self.op, self.tabela))
            for r in alvo:
                r.update(self.dados)
        elif self.op == "delete":
            self.banco.escritas.append((self.op, self.tabela))
            self.banco.tabelas[self.tabela] = [r for r in linhas if r not in alvo]
        elif self.corte:
            alvo = alvo[self.corte[0]:self.corte[1]]
        return _Resp(copy.deepcopy(alvo))


class Banco:
    def __init__(self, tabelas=None, ausentes=()):
        self.tabelas = copy.deepcopy(tabelas or {})
        self.ausentes = set(ausentes)
        self.escritas = []

    def table(self, nome):
        return _Query(self, nome)


def ligar(monkeypatch, banco):
    """Todo módulo que já importou get_client passa a falar com o banco de mentira."""
    import main  # noqa: F401  (garante os routers carregados)

    for nome, modulo in list(sys.modules.items()):
        if nome.split(".")[0] in ("routers", "services") and hasattr(modulo, "get_client"):
            monkeypatch.setattr(modulo, "get_client", lambda: banco)
    return banco


def cliente(cargo, pessoa_id=None, email=None):
    from fastapi.testclient import TestClient

    from main import app
    from services.auth import criar_jwt

    tc = TestClient(app)
    tc.cookies.set("docudata_session", criar_jwt(pessoa_id or f"id-{cargo}", email or f"{cargo}@citi.org.br", cargo))
    return tc
