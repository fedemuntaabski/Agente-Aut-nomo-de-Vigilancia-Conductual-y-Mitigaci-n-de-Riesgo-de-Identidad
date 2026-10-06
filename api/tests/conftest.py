"""Aislamiento de la suite: ningun test puede tocar Postgres, Redis real, SMTP, Gemini ni IAM.

`main.py` carga el .env de la raiz (con SUPABASE_DB_URL real) y
`history_store` lee SUPABASE_DB_URL al importarse. Un valor presente pero
vacio en os.environ no lo pisa ni load_dotenv ni el merge de api/.env, asi que
se fija aca, antes de que cualquier test importe `app.*`.
"""
import json
import os
import sys
from pathlib import Path

# Variables que pueden apuntar a servicios reales (Postgres, SMTP, Gemini, el
# Redis de Upstash del .env raiz, un IAM real). Se fijan antes de importar
# `app.*` y la fixture autouse de abajo las vuelve a fijar en cada test.
ENTORNO_SIN_SERVICIOS_REALES = {
    "SUPABASE_DB_URL": "",
    "SMTP_HOST": "",
    "GEMINI_API_KEY": "",
    "SCORING_FAKE_REDIS": "1",
    "IAM_PROVIDER": "none",
}
os.environ.update(ENTORNO_SIN_SERVICIOS_REALES)
os.environ["SCORING_DISABLE_SCHEDULER"] = "1"  # test_deploy_flags lo pisa por test

import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def _entorno_sin_servicios_reales(monkeypatch):
    for var, valor in ENTORNO_SIN_SERVICIOS_REALES.items():
        monkeypatch.setenv(var, valor)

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


class _Prohibido:
    """Modelo falso: cualquier uso (atributo o llamada) falla. Si un test que
    usa `artefactos_stub` llega a scoring real, rompe en vez de pasar en falso."""

    def __getattr__(self, nombre):
        raise AssertionError(f"el stub de artefactos no puede predecir (.{nombre}): el test ejercita scoring real")

    def __call__(self, *a, **k):
        raise AssertionError("el stub de artefactos no puede predecir: el test ejercita scoring real")


def _artefactos_reales() -> bool:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from app.scoring.artifacts import ARTIFACT_PATHS

    return all(p.exists() for p in ARTIFACT_PATHS.values())


@pytest.fixture(scope="module")
def artefactos_stub():
    """Opt-in (`pytestmark = pytest.mark.usefixtures("artefactos_stub")`): deja
    arrancar el lifespan sin scripts/models ni *.pkl (CI en arbol limpio).
    `config` es el config_score_hibrido.json real (versionado); los modelos son
    `_Prohibido`. Con artefactos reales en disco no hace nada: los tests corren
    contra los modelos de verdad. Scope module porque algunos tests crean su
    TestClient en una fixture de modulo."""
    if _artefactos_reales():
        yield
        return
    from app.scoring import artifacts, main as scoring_main

    with open(artifacts.ARTIFACT_PATHS["config_score_hibrido"], encoding="utf-8") as f:
        config = json.load(f)
    falso = _Prohibido()
    stub = artifacts.Artifacts(
        isolation_forest=falso, scaler_isoforest=falso, lstm_autoencoder=falso,
        lstm_get_target=falso, scaler_lstm=falso, type_encoding={}, lstm_threshold=0.0,
        config=config, iso_train_reference=[], lstm_user_mean_error_train_reference=[],
    )
    mp = pytest.MonkeyPatch()
    mp.setattr(scoring_main, "load_artifacts", lambda: stub)
    mp.setattr(scoring_main, "bootstrap_metricas_vigentes", lambda: None)
    mp.setattr(artifacts, "_artifacts", stub)
    yield
    mp.undo()


@pytest.fixture
def requiere_artefactos_reales():
    """Para tests que hacen scoring real (POST /eventos): skip sin artefactos."""
    if not _artefactos_reales():
        pytest.skip("ejercita scoring real (POST /eventos): necesita artefactos de modelo")
