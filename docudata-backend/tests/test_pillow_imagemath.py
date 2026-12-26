"""O CI ignora a CVE-2026-137940 do Pillow porque o backend não usa o ImageMath.

Se este teste falhar, a exceção em .github/workflows/ci.yml deixou de valer.
"""
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
FORA = {"tests", ".venv", "venv", "node_modules", "__pycache__"}


def test_backend_nao_usa_imagemath():
    fontes = [p for p in BACKEND.rglob("*.py") if not FORA & set(p.relative_to(BACKEND).parts)]
    assert BACKEND / "services" / "file_parser.py" in fontes
    assert [str(p) for p in fontes if "ImageMath" in p.read_text(encoding="utf-8")] == []
