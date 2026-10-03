"""Aislamiento de la suite: ningun test puede tocar Postgres, SMTP ni Gemini.

`main.py` carga el .env de la raiz (con SUPABASE_DB_URL real) y
`history_store` lee SUPABASE_DB_URL al importarse. Un valor presente pero
vacio en os.environ no lo pisa ni load_dotenv ni el merge de api/.env, asi que
se fija aca, antes de que cualquier test importe `app.*`.
"""
import os
import sys

for _var in ("SUPABASE_DB_URL", "SMTP_HOST", "GEMINI_API_KEY"):
    os.environ[_var] = ""

import pytest  # noqa: E402

# Todas las funciones de history_store que escriben o borran en Postgres.
ESCRITURAS_HISTORY_STORE = {
    "write_closed_day": None,
    "delete_historial": 0,
    "write_audit_entry": None,
    "write_reentrenamiento_log": None,
    "update_variacion_metrica": None,
    "write_drift_alerts": None,
    "write_evento_crudo": None,
    "write_metrica_modelo": None,
    "marcar_metrica_no_vigente": None,
}


@pytest.fixture(autouse=True)
def _sin_escrituras_a_postgres_real(monkeypatch):
    """Neutraliza cada escritura en history_store y en los modulos que la
    importaron por nombre (routes, hybrid_service). Como red de seguridad,
    cualquier create_engine se registra y hace fallar el test: los writers
    tragan excepciones, sin esto un intento de conexion pasaria desapercibido."""
    modulos = [
        mod for nombre, mod in list(sys.modules.items())
        if nombre.startswith("app.scoring") and mod is not None
    ]
    for nombre, retorno in ESCRITURAS_HISTORY_STORE.items():
        for mod in modulos:
            if hasattr(mod, nombre):
                monkeypatch.setattr(mod, nombre, lambda *a, _r=retorno, **k: _r)

    intentos = []
    history_store = sys.modules.get("app.scoring.history_store")
    if history_store is not None:
        def _create_engine_prohibido(*args, **kwargs):
            intentos.append(args)
            raise AssertionError("la suite intento conectar a Postgres")

        monkeypatch.setattr(history_store, "create_engine", _create_engine_prohibido)
    yield
    assert not intentos, f"intentos de conexion a Postgres: {intentos}"
