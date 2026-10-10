"""history_store.py contra un engine SQLAlchemy falso: SQL emitido, parametros
(incluido el manejo de NULL vs. "null" JSON), mapeo de filas y la politica de
errores de cada funcion (los writers tragan y cuentan, los lectores de
listados re-lanzan para que la ruta distinga "sin datos" de "Postgres caido").

conftest.py neutraliza a proposito los writers de history_store en cada test
(autouse). Aca se ejercitan las funciones REALES: se capturan al importar el
modulo de test (la coleccion corre antes que cualquier fixture), y lo unico
que se reemplaza es `get_engine` por un MagicMock que nunca conecta. El guard
de conftest sobre `create_engine` sigue activo en todos los tests salvo en los
dos de `get_engine`, que lo sustituyen por un registro falso que tampoco
conecta. RF-19 (write_evento_crudo), RF-22 (log de reentrenamiento), drift."""
import json
import os
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

os.environ["SCORING_FAKE_REDIS"] = "1"

import pytest  # noqa: E402

from app.scoring import history_store as hs  # noqa: E402
from app.scoring.drift_service import DriftFinding  # noqa: E402

# Originales, antes de que el autouse de conftest los reemplace.
REAL = {nombre: getattr(hs, nombre) for nombre in (
    "write_closed_day", "delete_historial", "write_audit_entry", "write_reentrenamiento_log",
    "update_variacion_metrica", "write_drift_alerts", "write_evento_crudo",
)}


@pytest.fixture
def conn(monkeypatch):
    """Conexion falsa compartida por engine.begin() y engine.connect()."""
    engine = MagicMock(name="engine")
    conexion = MagicMock(name="conn")
    engine.begin.return_value.__enter__.return_value = conexion
    engine.connect.return_value.__enter__.return_value = conexion
    monkeypatch.setattr(hs, "get_engine", lambda: engine)
    conexion.engine = engine
    return conexion


@pytest.fixture
def engine_caido(monkeypatch):
    def _falla():
        raise RuntimeError("SUPABASE_DB_URL no configurada")

    monkeypatch.setattr(hs, "get_engine", _falla)
    monkeypatch.setattr(hs, "_errores_postgres_total", 0)


def _sql_y_params(conn, i=0):
    args = conn.execute.call_args_list[i].args
    return " ".join(str(args[0]).split()), (args[1] if len(args) > 1 else None)


# --- get_engine -------------------------------------------------------------------

def test_get_engine_sin_url_falla_explicito(monkeypatch):
    monkeypatch.setattr(hs, "SUPABASE_DB_URL", "")
    monkeypatch.setattr(hs, "_engine", None)
    with pytest.raises(RuntimeError, match="SUPABASE_DB_URL no configurada"):
        hs.get_engine()
    assert not hs.postgres_configurado()


def test_get_engine_crea_un_solo_engine_con_pool_acotado(monkeypatch):
    llamadas = []
    sentinela = object()
    monkeypatch.setattr(hs, "SUPABASE_DB_URL", "postgresql://u:p@host.invalid/db")
    monkeypatch.setattr(hs, "_engine", None)
    # create_engine falso: registra y devuelve un objeto, nunca conecta
    monkeypatch.setattr(hs, "create_engine", lambda url, **kw: llamadas.append((url, kw)) or sentinela)

    assert hs.get_engine() is sentinela
    assert hs.get_engine() is sentinela
    assert llamadas == [("postgresql://u:p@host.invalid/db", {
        "pool_size": 2, "max_overflow": 3, "pool_pre_ping": True, "connect_args": {"connect_timeout": 3},
    })]
    assert hs.postgres_configurado()


# --- RF-19: eventos crudos ----------------------------------------------------------

def test_write_evento_crudo_inserta_el_payload_crudo_en_una_transaccion(conn):
    ts = datetime(2026, 10, 9, 13, 0, tzinfo=timezone.utc)
    payload = {"uid": "u1", "type": "file_created", "params": {"file": "a.txt", "agent_id": "pc-u1"}}
    REAL["write_evento_crudo"]("u1", ts, "file_created", payload)

    conn.engine.begin.assert_called_once()
    sql, params = _sql_y_params(conn)
    assert sql.startswith("INSERT INTO eventos_crudos (uid, ts, tipo_evento, payload)")
    assert params["uid"] == "u1" and params["ts"] == ts and params["tipo_evento"] == "file_created"
    assert json.loads(params["payload"]) == payload


def test_write_evento_crudo_con_postgres_caido_no_lanza_y_cuenta_el_error(engine_caido):
    REAL["write_evento_crudo"]("u1", datetime.now(timezone.utc), "file_created", {})
    assert hs.get_errores_postgres_total() == 1


# --- historial_scores -----------------------------------------------------------------

def test_write_closed_day_hace_upsert_y_serializa_la_explicacion(conn):
    explicacion = [{"feature": "n_events", "z": 2.5}]
    REAL["write_closed_day"]("u1", "2026-10-08", 81.2, "alto", "completa", "alertar", explicacion, "motivo x")
    sql, params = _sql_y_params(conn)
    assert "INSERT INTO historial_scores" in sql and "ON CONFLICT (uid, fecha) DO UPDATE" in sql
    assert json.loads(params["explicacion"]) == explicacion
    assert params["risk_score_hibrido"] == 81.2 and params["motivo"] == "motivo x"


def test_write_closed_day_sin_explicacion_guarda_null_sql_no_el_string_null(conn):
    REAL["write_closed_day"]("u1", "2026-10-08", None, None, "sin_score", "ninguna")
    _, params = _sql_y_params(conn)
    assert params["explicacion"] is None


def test_write_closed_day_con_postgres_caido_no_lanza(engine_caido):
    REAL["write_closed_day"]("u1", "2026-10-08", 1.0, "bajo", "completa", "alertar")
    assert hs.get_errores_postgres_total() == 1


def test_get_historial_arma_filtros_opcionales_y_devuelve_dicts(conn):
    conn.execute.return_value.mappings.return_value.all.return_value = [
        {"fecha": date(2026, 10, 8), "risk_score_hibrido": 50.0},
    ]
    filas = hs.get_historial("u1", desde="2026-10-01", hasta="2026-10-08", limit=30)
    sql, params = _sql_y_params(conn)
    assert "WHERE uid = :uid AND fecha >= :desde AND fecha <= :hasta" in sql
    assert params == {"uid": "u1", "limit": 30, "desde": "2026-10-01", "hasta": "2026-10-08"}
    assert filas == [{"fecha": date(2026, 10, 8), "risk_score_hibrido": 50.0}]


def test_get_historial_sin_filtros_solo_filtra_por_uid(conn):
    conn.execute.return_value.mappings.return_value.all.return_value = []
    assert hs.get_historial("u1") == []
    sql, params = _sql_y_params(conn)
    assert "WHERE uid = :uid ORDER BY fecha DESC" in sql
    assert params == {"uid": "u1", "limit": 90}


def test_get_historial_con_postgres_caido_devuelve_vacio_y_cuenta(engine_caido):
    assert hs.get_historial("u1") == []
    assert hs.get_errores_postgres_total() == 1


def test_list_historial_uids_devuelve_la_primera_columna(conn):
    conn.execute.return_value.all.return_value = [("a",), ("b",)]
    assert hs.list_historial_uids(limit=10) == ["a", "b"]
    sql, params = _sql_y_params(conn)
    assert "SELECT DISTINCT uid FROM historial_scores" in sql and params == {"limit": 10}


def test_delete_historial_devuelve_las_filas_borradas(conn):
    conn.execute.return_value.rowcount = 7
    assert REAL["delete_historial"]("u1") == 7
    sql, params = _sql_y_params(conn)
    assert sql == "DELETE FROM historial_scores WHERE uid = :uid" and params == {"uid": "u1"}


@pytest.mark.parametrize("llamada", [
    lambda: hs.list_historial_uids(),
    lambda: REAL["delete_historial"]("u1"),
    lambda: hs.list_audit_entries(),
    lambda: hs.list_drift_alerts(),
    lambda: hs.list_reentrenamiento_log(),
    lambda: hs.get_ultimo_reentrenamiento(),
    lambda: hs.contar_eventos_crudos(),
])
def test_lecturas_y_borrado_relanzan_si_postgres_esta_caido(engine_caido, llamada):
    with pytest.raises(RuntimeError):
        llamada()


# --- auditoria de politicas (RF-17) -------------------------------------------------

def test_write_audit_entry_serializa_before_y_after(conn):
    REAL["write_audit_entry"]("umbrales", "07678870", {"bajo": [0, 40]}, {"bajo": [0, 30]})
    sql, params = _sql_y_params(conn)
    assert sql.startswith("INSERT INTO historial_politicas")
    assert params["form"] == "umbrales" and params["actor"] == "07678870"
    assert json.loads(params["before_json"]) == {"bajo": [0, 40]}
    assert json.loads(params["after_json"]) == {"bajo": [0, 30]}


def test_write_audit_entry_sin_before_guarda_null(conn):
    REAL["write_audit_entry"]("acciones", None, None, {"bajo": "alertar"})
    _, params = _sql_y_params(conn)
    assert params["before_json"] is None


def test_write_audit_entry_con_postgres_caido_no_lanza(engine_caido):
    REAL["write_audit_entry"]("acciones", None, None, {})
    assert hs.get_errores_postgres_total() == 1


def test_list_audit_entries_respeta_el_limite(conn):
    conn.execute.return_value.mappings.return_value.all.return_value = [{"form": "umbrales"}]
    assert hs.list_audit_entries(limit=5) == [{"form": "umbrales"}]
    sql, params = _sql_y_params(conn)
    assert "FROM historial_politicas ORDER BY created_at DESC" in sql and params == {"limit": 5}


# --- RF-22 / RF-20: log de reentrenamientos ---------------------------------------------

def test_write_reentrenamiento_log_devuelve_el_id_insertado(conn):
    conn.execute.return_value.scalar_one.return_value = 42
    nuevo_id = REAL["write_reentrenamiento_log"]("2026-10-09", 1234, "AUC 0.91 -> 0.93", "admin")
    assert nuevo_id == 42
    sql, params = _sql_y_params(conn)
    assert "INSERT INTO historial_reentrenamientos" in sql and "RETURNING id" in sql
    assert params == {"fecha": "2026-10-09", "cantidad_eventos": 1234,
                      "variacion_metrica": "AUC 0.91 -> 0.93", "actor": "admin"}


def test_write_reentrenamiento_log_con_postgres_caido_devuelve_none(engine_caido):
    assert REAL["write_reentrenamiento_log"]("2026-10-09", 1, "x", None) is None
    assert hs.get_errores_postgres_total() == 1


def test_update_variacion_metrica_actualiza_la_fila_por_id(conn):
    REAL["update_variacion_metrica"](42, "promovido")
    sql, params = _sql_y_params(conn)
    assert sql == "UPDATE historial_reentrenamientos SET variacion_metrica = :v WHERE id = :id"
    assert params == {"v": "promovido", "id": 42}


def test_update_variacion_metrica_con_postgres_caido_no_lanza(engine_caido):
    REAL["update_variacion_metrica"](42, "x")
    assert hs.get_errores_postgres_total() == 1


def test_get_ultimo_reentrenamiento_toma_la_fila_mas_reciente_o_none(conn):
    fila = {"fecha": date(2026, 10, 9), "actor": "scheduler-automatico"}
    conn.execute.return_value.mappings.return_value.all.return_value = [fila]
    assert hs.get_ultimo_reentrenamiento() == fila
    _, params = _sql_y_params(conn)
    assert params == {"limit": 1}
    conn.execute.return_value.mappings.return_value.all.return_value = []
    assert hs.get_ultimo_reentrenamiento() is None


def test_contar_eventos_crudos(conn):
    conn.execute.return_value.scalar_one.return_value = 30
    assert hs.contar_eventos_crudos() == 30
    sql, _ = _sql_y_params(conn)
    assert sql == "SELECT COUNT(*) FROM eventos_crudos"


# --- drift alerts (Fase 2b) -------------------------------------------------------------

def test_write_drift_alerts_una_fila_por_lado_con_el_corrimiento_maximo_absoluto(conn):
    findings = [
        DriftFinding("iso", "n_events", 2.5),
        DriftFinding("lstm", "time_delta_sec", 3.0),
        DriftFinding("iso", "n_distinct_types", -4.1),
    ]
    REAL["write_drift_alerts"]("u1", "2026-10-09", findings)

    assert conn.execute.call_count == 2
    filas = {p["lado"]: p for p in (_sql_y_params(conn, i)[1] for i in range(2))}
    assert filas["iso"]["corrimiento_max"] == 4.1
    assert json.loads(filas["iso"]["features"]) == [
        {"feature": "n_events", "corrimiento_std": 2.5},
        {"feature": "n_distinct_types", "corrimiento_std": -4.1},
    ]
    assert filas["lstm"]["corrimiento_max"] == 3.0
    assert all(p["uid"] == "u1" and p["fecha"] == "2026-10-09" for p in filas.values())


def test_write_drift_alerts_sin_findings_no_escribe(conn):
    REAL["write_drift_alerts"]("u1", "2026-10-09", [])
    conn.execute.assert_not_called()


def test_write_drift_alerts_con_postgres_caido_no_lanza(engine_caido):
    REAL["write_drift_alerts"]("u1", "2026-10-09", [DriftFinding("iso", "f", 9.0)])
    assert hs.get_errores_postgres_total() == 1


def test_list_drift_alerts_respeta_el_limite(conn):
    conn.execute.return_value.mappings.return_value.all.return_value = [{"uid": "u1"}]
    assert hs.list_drift_alerts(limit=3) == [{"uid": "u1"}]
    _, params = _sql_y_params(conn)
    assert params == {"limit": 3}
