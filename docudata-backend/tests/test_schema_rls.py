"""Toda tabela do schema precisa ligar a RLS: sem ela, uma permissão dada por engano às chaves públicas expõe os dados."""
import re
from pathlib import Path

SCHEMA = (Path(__file__).resolve().parent.parent / "supabase_schema.sql").read_text(encoding="utf-8")


def test_toda_tabela_liga_a_rls():
    criadas = set(re.findall(r"^(?:-- ?)?\s*CREATE TABLE (?:IF NOT EXISTS )?(?:public\.)?(\w+)", SCHEMA, re.M))
    travadas = set(re.findall(r"^(?:-- ?)?\s*ALTER TABLE (?:IF EXISTS )?(?:public\.)?(\w+)\s+ENABLE ROW LEVEL SECURITY", SCHEMA, re.M))
    assert len(criadas) > 60
    assert not criadas - travadas, "Ligue a RLS destas tabelas na migração que as cria"
