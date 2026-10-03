"""Los PUT /config/* auditan desde la API (routes._auditar). Como `main.py`
carga el .env de la raiz (con SUPABASE_DB_URL real), un test que haga un PUT
exitoso podria insertar filas en historial_politicas de la base real; que no
lo haga hoy depende del orden de import entre modulos de test. Este fixture
lo evita siempre. test_auditoria_api.py lo pisa con su propio espia."""
import sys

import pytest


@pytest.fixture(autouse=True)
def _sin_auditoria_en_postgres_real(monkeypatch):
    routes = sys.modules.get("app.scoring.routes")
    if routes is not None:
        monkeypatch.setattr(routes, "write_audit_entry", lambda *args, **kwargs: None)
