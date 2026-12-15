"""La suite no depende de ni toca una base real: aunque el entorno traiga una
SUPABASE_DB_URL (invalida o real), conftest la anula antes de importar la app
y el guard de create_engine haria fallar cualquier intento de conexion."""
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

os.environ["SCORING_FAKE_REDIS"] = "1"

from app.scoring import history_store  # noqa: E402

TESTS = Path(__file__).parent


def test_postgres_no_configurado_en_la_suite():
    assert history_store.SUPABASE_DB_URL == ""
    assert not history_store.postgres_configurado()


def test_suite_pasa_con_url_invalida_en_el_entorno():
    env = {**os.environ, "SUPABASE_DB_URL": "postgresql://u:p@invalid.invalid:5432/x"}
    resultado = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
         str(TESTS / "test_auditoria_api.py"), str(TESTS / "test_config_umbrales_put.py")],
        env=env, capture_output=True, text=True, timeout=120,
    )
    assert resultado.returncode == 0, resultado.stdout[-2000:]
