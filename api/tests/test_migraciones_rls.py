"""Todas las tablas que crean las migraciones tienen RLS habilitado en alguna migracion (011 cubre historial_scores)."""
import re
from pathlib import Path

SQL = Path(__file__).resolve().parents[1] / "app" / "scoring" / "sql"


def test_toda_tabla_creada_tiene_rls():
    texto = "\n".join(p.read_text(encoding="utf-8") for p in sorted(SQL.glob("*.sql")))
    creadas = set(re.findall(r"CREATE TABLE IF NOT EXISTS (\w+)", texto, re.I)) | set(re.findall(r"CREATE TABLE (\w+)", texto, re.I))
    creadas.discard("IF")
    con_rls = set(re.findall(r"ALTER TABLE (\w+) ENABLE ROW LEVEL SECURITY", texto, re.I))
    assert creadas and creadas <= con_rls, creadas - con_rls
