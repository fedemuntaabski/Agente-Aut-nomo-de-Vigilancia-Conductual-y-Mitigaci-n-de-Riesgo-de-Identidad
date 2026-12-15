"""Aislamiento de la suite: ningun test puede tocar Postgres, SMTP ni Gemini.

`main.py` carga el .env de la raiz (con SUPABASE_DB_URL real) y
`history_store` lee SUPABASE_DB_URL al importarse. Un valor presente pero
vacio en os.environ no lo pisa ni load_dotenv ni el merge de api/.env, asi que
se fija aca, antes de que cualquier test importe `app.*`. SCORING_TERCER_MODELO
se fija en iso, el camino por defecto (el .env local puede traer otro): la suite
corre ese camino; los tests propios de v1 piden la fixture `camino_v1`.
"""
import importlib.util
import json
import os
import sys
from pathlib import Path

for _var in ("SUPABASE_DB_URL", "SMTP_HOST", "GEMINI_API_KEY"):
    os.environ[_var] = ""
os.environ["SCORING_TERCER_MODELO"] = "iso"
# camino_v1 carga el LSTM a mitad de la suite: en Windows tensorflow tiene que cargar antes que numpy/pandas
if importlib.util.find_spec("tensorflow") is not None:
    import tensorflow  # noqa: F401,E402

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
    mp.setattr(artifacts, "_artifacts", stub)
    yield
    mp.undo()


@pytest.fixture
def camino_v1(monkeypatch):
    """Tests del camino v1 (SCORING_TERCER_MODELO=lstm). Si ya hay artefactos cargados con el camino por defecto,
    los recarga con el LSTM y al final deja los de antes."""
    monkeypatch.setenv("SCORING_TERCER_MODELO", "lstm")
    from app.scoring import artifacts

    previos = artifacts._artifacts
    if previos is not None and _artefactos_reales():
        artifacts.reload_artifacts()
    yield
    artifacts._artifacts = previos


@pytest.fixture
def requiere_artefactos_reales():
    """Para tests que hacen scoring real (POST /eventos): skip sin artefactos."""
    if not _artefactos_reales():
        pytest.skip("ejercita scoring real (POST /eventos): necesita artefactos de modelo")
