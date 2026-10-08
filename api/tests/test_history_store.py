"""history_store contra un engine falso en memoria (nunca Postgres real).

RF-19: write_evento_crudo arma el INSERT con el payload crudo intacto; la cadena
de hashes (trigger 007) se emula con scripts/backfill_hash_chain.compute_row_hash
y se verifica con scripts/verify_hash_chain.verify_uid. RF-22: escritura,
actualizacion y lectura del log de reentrenamientos. Resto del modulo: SQL,
parametros y criterio best-effort (writers tragan y cuentan el error, lectores
re-lanzan).

conftest.py reemplaza los writers por no-ops en cada test; aca se capturan las
funciones reales al importar el modulo (antes de que corran las fixtures)."""
import importlib.util
import json
import sys
from contextlib import contextmanager
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import dotenv  # noqa: E402
import pytest  # noqa: E402

from app.scoring import history_store as hs  # noqa: E402
from app.scoring.drift_service import DriftFinding  # noqa: E402

REAL = {nombre: getattr(hs, nombre) for nombre in (
    "write_closed_day", "delete_historial", "write_audit_entry", "write_reentrenamiento_log",
    "update_variacion_metrica", "write_drift_alerts", "write_evento_crudo",
    "write_metrica_modelo", "marcar_metrica_no_vigente",
)}
REPO = Path(__file__).resolve().parents[2]


class _Result:
    def __init__(self, filas=(), scalar=None, rowcount=0):
        self._filas = list(filas)
        self._scalar = scalar
        self.rowcount = rowcount

    def scalar_one(self):
        return self._scalar

    def mappings(self):
        return self

    def all(self):
        return self._filas


class _Engine:
    """Registra (sql, params) de cada execute. `responder(sql, params)` decide el
    resultado; `falla=True` simula Postgres caido al abrir la conexion."""

    def __init__(self, responder=None, falla=False):
        self.llamadas = []
        self._responder = responder or (lambda sql, params: _Result())
        self._falla = falla

    @contextmanager
    def _conn(self):
        if self._falla:
            raise RuntimeError("postgres caido")
        yield self

    begin = connect = _conn

    def execute(self, stmt, params=None):
        sql = " ".join(str(stmt).split())
        self.llamadas.append((sql, params))
        return self._responder(sql, params)


@pytest.fixture
def engine(monkeypatch):
    def _instalar(responder=None, falla=False):
        e = _Engine(responder, falla)
        monkeypatch.setattr(hs, "get_engine", lambda: e)
        return e
    return _instalar


def _errores():
    return hs.get_errores_postgres_total()


# ---------- RF-19: eventos crudos ----------

def test_write_evento_crudo_inserta_payload_crudo(engine):
    e = engine()
    ts = datetime(2026, 10, 8, 12, 0, tzinfo=timezone.utc)
    payload = {"uid": "u1", "type": "file_read", "params": {"agent_id": "host-a", "ruta": "C:\\PFI_DEMO\\ñ.txt"}}
    REAL["write_evento_crudo"]("u1", ts, "file_read", payload)
    (sql, params), = e.llamadas
    assert sql.startswith("INSERT INTO eventos_crudos (uid, ts, tipo_evento, payload)")
    assert params["uid"] == "u1" and params["ts"] == ts and params["tipo_evento"] == "file_read"
    assert json.loads(params["payload"]) == payload  # sin transformar a features, agent_id incluido


def test_write_evento_crudo_postgres_caido_no_propaga_y_cuenta(engine):
    engine(falla=True)
    antes = _errores()
    REAL["write_evento_crudo"]("u1", datetime.now(timezone.utc), "file_read", {})
    assert _errores() == antes + 1


@pytest.fixture
def scripts_hash_chain(monkeypatch):
    """Importa los scripts sin que su load_dotenv inyecte el .env real al proceso."""
    monkeypatch.setattr(dotenv, "load_dotenv", lambda *a, **k: False)
    modulos = {}
    for nombre in ("backfill_hash_chain", "verify_hash_chain"):
        spec = importlib.util.spec_from_file_location(f"_test_{nombre}", REPO / "scripts" / f"{nombre}.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        modulos[nombre] = mod
    return modulos["backfill_hash_chain"], modulos["verify_hash_chain"]


class _TablaConTrigger:
    """Doble de eventos_crudos con el trigger 007 emulado: cada INSERT recibe
    prev_hash = row_hash anterior del mismo uid (genesis si es el primero)."""

    def __init__(self, compute_row_hash, genesis):
        self.filas = []
        self._hash = compute_row_hash
        self._genesis = genesis

    def responder(self, sql, params):
        if sql.startswith("INSERT INTO eventos_crudos"):
            previas = [f for f in self.filas if f["uid"] == params["uid"]]
            fila = {
                "id": len(self.filas) + 1, "uid": params["uid"], "ts_text": params["ts"].isoformat(),
                "tipo_evento": params["tipo_evento"], "payload_text": params["payload"],
                "created_at_text": f"2026-10-08 12:00:{len(self.filas):02d}+00",
                "prev_hash": previas[-1]["row_hash"] if previas else self._genesis,
            }
            fila["row_hash"] = self._hash(fila["id"], fila["created_at_text"], fila["uid"], fila["ts_text"],
                                          fila["tipo_evento"], fila["payload_text"], fila["prev_hash"])
            self.filas.append(fila)
            return _Result()
        # SELECT de verify_uid
        return _Result([f for f in self.filas if f["uid"] == params["uid"]])


def _cargar(tabla, engine, eventos):
    engine(tabla.responder)
    for i, (uid, tipo) in enumerate(eventos):
        ts = datetime(2026, 10, 8, 10, i, tzinfo=timezone.utc)
        REAL["write_evento_crudo"](uid, ts, tipo, {"uid": uid, "type": tipo, "n": i})


def test_cadena_de_hashes_integra_por_uid(engine, scripts_hash_chain):
    backfill, verify = scripts_hash_chain
    tabla = _TablaConTrigger(backfill.compute_row_hash, backfill.GENESIS_HASH)
    _cargar(tabla, engine, [("a", "file_read"), ("b", "app_enabled"), ("a", "file_write"), ("a", "file_delete")])
    filas_a = [f for f in tabla.filas if f["uid"] == "a"]
    assert filas_a[0]["prev_hash"] == "0" * 64
    assert [f["prev_hash"] for f in filas_a[1:]] == [f["row_hash"] for f in filas_a[:-1]]
    filas_b = [f for f in tabla.filas if f["uid"] == "b"]
    assert filas_b[0]["prev_hash"] == "0" * 64  # cadenas independientes por uid
    assert verify.verify_uid(_Engine(tabla.responder), "a") == []
    assert verify.verify_uid(_Engine(tabla.responder), "b") == []


def test_cadena_de_hashes_detecta_payload_alterado(engine, scripts_hash_chain):
    backfill, verify = scripts_hash_chain
    tabla = _TablaConTrigger(backfill.compute_row_hash, backfill.GENESIS_HASH)
    _cargar(tabla, engine, [("a", "file_read"), ("a", "file_write"), ("a", "file_delete")])
    tabla.filas[1]["payload_text"] = tabla.filas[1]["payload_text"].replace('"n": 1', '"n": 99')
    errores = verify.verify_uid(_Engine(tabla.responder), "a")
    assert len(errores) == 2
    assert "id=2: RUPTURA" in errores[0]
    assert "id=3: no verificable" in errores[1]


# ---------- RF-22: log de reentrenamientos ----------

def test_write_reentrenamiento_log_devuelve_id(engine):
    e = engine(lambda sql, params: _Result(scalar=42))
    nuevo_id = REAL["write_reentrenamiento_log"]("2026-10-08", 1234, "AUC 0.80 -> 0.81", "admin")
    assert nuevo_id == 42
    (sql, params), = e.llamadas
    assert "INSERT INTO historial_reentrenamientos" in sql and "RETURNING id" in sql
    assert params == {"fecha": "2026-10-08", "cantidad_eventos": 1234,
                      "variacion_metrica": "AUC 0.80 -> 0.81", "actor": "admin"}


def test_write_reentrenamiento_log_postgres_caido_devuelve_none(engine):
    engine(falla=True)
    antes = _errores()
    assert REAL["write_reentrenamiento_log"]("2026-10-08", 1, "x", None) is None
    assert _errores() == antes + 1


def test_update_variacion_metrica(engine):
    e = engine()
    REAL["update_variacion_metrica"](7, "promueve: ...")
    (sql, params), = e.llamadas
    assert sql == "UPDATE historial_reentrenamientos SET variacion_metrica = :v WHERE id = :id"
    assert params == {"v": "promueve: ...", "id": 7}
    engine(falla=True)
    antes = _errores()
    REAL["update_variacion_metrica"](7, "x")
    assert _errores() == antes + 1


def test_list_reentrenamiento_log_y_ultimo(engine):
    filas = [
        {"fecha": date(2026, 10, 8), "cantidad_eventos": 30, "variacion_metrica": "b", "actor": "scheduler-automatico",
         "created_at": datetime(2026, 10, 8, tzinfo=timezone.utc)},
        {"fecha": date(2026, 9, 1), "cantidad_eventos": 10, "variacion_metrica": "a", "actor": None,
         "created_at": datetime(2026, 9, 1, tzinfo=timezone.utc)},
    ]
    e = engine(lambda sql, params: _Result(filas[: params["limit"]]))
    assert hs.list_reentrenamiento_log(limit=50) == filas
    assert "ORDER BY created_at DESC" in e.llamadas[0][0]
    assert hs.get_ultimo_reentrenamiento() == filas[0]
    assert e.llamadas[-1][1] == {"limit": 1}
    engine(lambda sql, params: _Result([]))
    assert hs.get_ultimo_reentrenamiento() is None


def test_list_reentrenamiento_log_relanza_si_postgres_caido(engine):
    engine(falla=True)
    with pytest.raises(RuntimeError):
        hs.list_reentrenamiento_log()


# ---------- resto del modulo ----------

def test_get_engine_sin_url_levanta(monkeypatch):
    monkeypatch.setattr(hs, "SUPABASE_DB_URL", "")
    monkeypatch.setattr(hs, "_engine", None)
    assert hs.postgres_configurado() is False
    with pytest.raises(RuntimeError, match="SUPABASE_DB_URL"):
        hs.get_engine()


def test_write_closed_day_serializa_explicacion_y_null(engine):
    e = engine()
    REAL["write_closed_day"]("u1", "2026-10-08", 71.5, "alto", "completa", "alertar",
                             explicacion=[{"feature": "n_events", "z": 2.1}], motivo="m")
    REAL["write_closed_day"]("u1", "2026-10-09", None, None, "sin_score", "alertar")
    (sql1, p1), (_, p2) = e.llamadas
    assert "ON CONFLICT (uid, fecha) DO UPDATE" in sql1
    assert json.loads(p1["explicacion"]) == [{"feature": "n_events", "z": 2.1}]
    assert p2["explicacion"] is None  # NULL de SQL, no el string "null"
    engine(falla=True)
    antes = _errores()
    REAL["write_closed_day"]("u1", "2026-10-08", 1.0, "bajo", "c", "alertar")
    assert _errores() == antes + 1


def test_list_historial_uids_y_delete(engine):
    e = engine(lambda sql, params: _Result([("a",), ("b",)], rowcount=3))
    assert hs.list_historial_uids(limit=10) == ["a", "b"]
    assert REAL["delete_historial"]("a") == 3
    assert e.llamadas[1] == ("DELETE FROM historial_scores WHERE uid = :uid", {"uid": "a"})
    engine(falla=True)
    with pytest.raises(RuntimeError):
        hs.list_historial_uids()
    with pytest.raises(RuntimeError):
        REAL["delete_historial"]("a")


def test_get_historial_filtros_y_fallback(engine):
    e = engine(lambda sql, params: _Result([{"fecha": "2026-10-08"}]))
    assert hs.get_historial("u1", desde="2026-10-01", hasta="2026-10-08", limit=5) == [{"fecha": "2026-10-08"}]
    sql, params = e.llamadas[0]
    assert "uid = :uid AND fecha >= :desde AND fecha <= :hasta" in sql
    assert params == {"uid": "u1", "limit": 5, "desde": "2026-10-01", "hasta": "2026-10-08"}
    hs.get_historial("u1")
    assert "fecha >=" not in e.llamadas[1][0]
    engine(falla=True)
    antes = _errores()
    assert hs.get_historial("u1") == []  # traga el error, devuelve vacio
    assert _errores() == antes + 1


def test_auditoria_write_y_list(engine):
    e = engine(lambda sql, params: _Result([{"form": "umbrales"}]))
    REAL["write_audit_entry"]("umbrales", "admin", None, {"bajo": [0, 40]})
    _, params = e.llamadas[0]
    assert params["before_json"] is None and json.loads(params["after_json"]) == {"bajo": [0, 40]}
    assert hs.list_audit_entries(limit=3) == [{"form": "umbrales"}]
    engine(falla=True)
    antes = _errores()
    REAL["write_audit_entry"]("umbrales", None, {}, {})
    assert _errores() == antes + 1
    with pytest.raises(RuntimeError):
        hs.list_audit_entries()


def test_drift_alerts_una_fila_por_lado(engine):
    e = engine(lambda sql, params: _Result([{"uid": "u1"}]))
    findings = [DriftFinding("iso", "n_events", 2.5), DriftFinding("iso", "avg_hour", -3.1),
                DriftFinding("lstm", "type_changed", 2.2)]
    REAL["write_drift_alerts"]("u1", "2026-10-08", findings)
    assert len(e.llamadas) == 2
    iso = next(p for _, p in e.llamadas if p["lado"] == "iso")
    assert iso["corrimiento_max"] == 3.1
    assert [f["feature"] for f in json.loads(iso["features"])] == ["n_events", "avg_hour"]
    assert hs.list_drift_alerts() == [{"uid": "u1"}]
    engine(falla=True)
    antes = _errores()
    REAL["write_drift_alerts"]("u1", "2026-10-08", findings)
    assert _errores() == antes + 1
    with pytest.raises(RuntimeError):
        hs.list_drift_alerts()


def test_contar_eventos_crudos(engine):
    engine(lambda sql, params: _Result(scalar=30))
    assert hs.contar_eventos_crudos() == 30
    engine(falla=True)
    with pytest.raises(RuntimeError):
        hs.contar_eventos_crudos()


def test_metricas_modelo_write_y_desmarcar(engine):
    e = engine()
    REAL["write_metrica_modelo"]("benchmark_dev", 0.78, 62, True, rol="vigente",
                                 metricas={"auc_media": 0.78}, motivo="promueve")
    REAL["write_metrica_modelo"]("benchmark_dev", None, None, False, rol="candidato")
    REAL["marcar_metrica_no_vigente"]("benchmark_dev")
    (_, p1), (_, p2), (sql3, p3) = e.llamadas
    assert json.loads(p1["metricas"]) == {"auc_media": 0.78} and p1["es_vigente"] is True
    assert p2["metricas"] is None and p2["metrica_valor"] is None
    assert "SET es_vigente = false" in sql3 and p3 == {"modelo": "benchmark_dev"}
    engine(falla=True)
    antes = _errores()
    REAL["write_metrica_modelo"]("m", 1.0, 1, True)
    REAL["marcar_metrica_no_vigente"]("m")
    assert _errores() == antes + 2
