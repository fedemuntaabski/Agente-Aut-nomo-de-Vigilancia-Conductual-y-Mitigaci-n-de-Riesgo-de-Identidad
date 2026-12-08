"""Persistencia de historial diario de scores en Postgres (Supabase, Direct
Connect). Espejo de solo-agregado para graficar tendencias — nunca se lee
de vuelta para el cálculo de scoring, Redis sigue siendo la única fuente de
verdad operacional. Cualquier falla acá se loguea y se traga: Postgres
caído/pausado nunca debe tumbar `POST /eventos`."""
from __future__ import annotations

import copy
import json
import logging
import os
import queue
import threading
import time
from datetime import datetime

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from app.scoring.drift_service import DriftFinding

logger = logging.getLogger(__name__)

SUPABASE_DB_URL = os.getenv("SUPABASE_DB_URL")

_engine: Engine | None = None

_errores_postgres_total = 0


def contar_error_postgres() -> None:
    """RF 2.5: acumulador in-memory de errores Postgres, incrementado en cada
    punto de captura de excepcion que ya existe en este modulo (no agrega
    try/except nuevos). Se resetea en cada reinicio del proceso -- proceso
    unico sin --workers, sin necesidad de lock."""
    global _errores_postgres_total
    _errores_postgres_total += 1


def get_errores_postgres_total() -> int:
    return _errores_postgres_total


def postgres_configurado() -> bool:
    """¿Hay una URL de conexión seteada? No implica que sea alcanzable."""
    return bool(SUPABASE_DB_URL)


def get_engine() -> Engine:
    global _engine
    if _engine is None:
        if not SUPABASE_DB_URL:
            raise RuntimeError("SUPABASE_DB_URL no configurada")
        _engine = create_engine(
            SUPABASE_DB_URL,
            pool_size=2,
            max_overflow=3,
            pool_pre_ping=True,
            connect_args={"connect_timeout": 3},
        )
    return _engine


def write_closed_day(
    uid: str,
    fecha: str,
    risk_score_hibrido: float | None,
    nivel_sugerido: str | None,
    cobertura: str,
    accion_sugerida: str,
    explicacion: list[dict] | None = None,
    motivo: str | None = None,
) -> None:
    try:
        engine = get_engine()
        with engine.begin() as conn:
            conn.execute(
                text(
                    """
                    INSERT INTO historial_scores
                        (uid, fecha, risk_score_hibrido, nivel_sugerido, cobertura, accion_sugerida, explicacion, motivo)
                    VALUES
                        (:uid, :fecha, :risk_score_hibrido, :nivel_sugerido, :cobertura, :accion_sugerida, :explicacion, :motivo)
                    ON CONFLICT (uid, fecha) DO UPDATE SET
                        risk_score_hibrido = EXCLUDED.risk_score_hibrido,
                        nivel_sugerido = EXCLUDED.nivel_sugerido,
                        cobertura = EXCLUDED.cobertura,
                        accion_sugerida = EXCLUDED.accion_sugerida,
                        explicacion = EXCLUDED.explicacion,
                        motivo = EXCLUDED.motivo
                    """
                ),
                {
                    "uid": uid,
                    "fecha": fecha,
                    "risk_score_hibrido": risk_score_hibrido,
                    "nivel_sugerido": nivel_sugerido,
                    "cobertura": cobertura,
                    "accion_sugerida": accion_sugerida,
                    # json.dumps(None) daria el string "null" (JSON), no un
                    # NULL de SQL -- guard explicito porque dias sin_score
                    # (uidType ipaddress / cuenta de servicio) cierran dia sin
                    # haber pasado nunca por el bloque que setea
                    # state.last_explicacion.
                    "explicacion": json.dumps(explicacion) if explicacion is not None else None,
                    "motivo": motivo,
                },
            )
    except Exception:
        logger.exception("No se pudo persistir historial_scores uid=%r fecha=%r", uid, fecha)
        contar_error_postgres()


def list_historial_uids(limit: int = 500) -> list[str]:
    """uids distintos con historial cerrado en Postgres. A diferencia de
    `get_historial`, NO traga el error: loguea y re-lanza para que la ruta pueda
    reportar un estado explícito (nunca confundir "sin historial" con "Postgres
    caído")."""
    query = text(
        "SELECT DISTINCT uid FROM historial_scores ORDER BY uid LIMIT :limit"
    )
    try:
        engine = get_engine()
        with engine.connect() as conn:
            return [row[0] for row in conn.execute(query, {"limit": limit}).all()]
    except Exception:
        logger.exception("No se pudo listar uids de historial_scores")
        raise


def delete_historial(uid: str) -> int:
    """Borra todas las filas de `historial_scores` de `uid` (DELETE
    /usuarios/{uid}, herramienta de limpieza para pruebas/demo). A diferencia
    de `write_closed_day`, NO traga el error: el endpoint de borrado necesita
    saber si realmente funcionó, mismo criterio que `list_historial_uids`."""
    try:
        engine = get_engine()
        with engine.begin() as conn:
            result = conn.execute(text("DELETE FROM historial_scores WHERE uid = :uid"), {"uid": uid})
            return result.rowcount
    except Exception:
        logger.exception("No se pudo borrar historial_scores uid=%r", uid)
        raise


def get_historial(
    uid: str,
    desde: str | None = None,
    hasta: str | None = None,
    limit: int = 90,
) -> list[dict]:
    try:
        engine = get_engine()
        clauses = ["uid = :uid"]
        params: dict = {"uid": uid, "limit": limit}
        if desde is not None:
            clauses.append("fecha >= :desde")
            params["desde"] = desde
        if hasta is not None:
            clauses.append("fecha <= :hasta")
            params["hasta"] = hasta

        query = text(
            f"""
            SELECT fecha, risk_score_hibrido, nivel_sugerido, cobertura, accion_sugerida, explicacion, motivo
            FROM historial_scores
            WHERE {' AND '.join(clauses)}
            ORDER BY fecha DESC
            LIMIT :limit
            """
        )
        with engine.connect() as conn:
            return [dict(row) for row in conn.execute(query, params).mappings().all()]
    except Exception:
        logger.exception("No se pudo leer historial_scores uid=%r", uid)
        contar_error_postgres()
        return []


def write_audit_entry(
    form: str,
    actor: str | None,
    before: dict | None,
    after: dict,
) -> None:
    """RF-17: registra un cambio de politica exitoso (umbrales/acciones/
    reentrenamiento). Mismo criterio que `write_closed_day`: Postgres caido no
    debe tumbar el endpoint que llama a esto (que ya se llama despues de que el
    PUT de config original tuvo exito)."""
    try:
        engine = get_engine()
        with engine.begin() as conn:
            conn.execute(
                text(
                    """
                    INSERT INTO historial_politicas (form, actor, before_json, after_json)
                    VALUES (:form, :actor, :before_json, :after_json)
                    """
                ),
                {
                    "form": form,
                    "actor": actor,
                    "before_json": json.dumps(before) if before is not None else None,
                    "after_json": json.dumps(after),
                },
            )
    except Exception:
        logger.exception("No se pudo persistir historial_politicas form=%r", form)
        contar_error_postgres()


def list_audit_entries(limit: int = 50) -> list[dict]:
    """Historial de cambios de politica, mas reciente primero. A diferencia de
    `write_audit_entry`, NO traga el error: la ruta necesita distinguir "sin
    historial" de "Postgres caido" (mismo criterio que `list_historial_uids`)."""
    query = text(
        """
        SELECT form, actor, before_json, after_json, created_at
        FROM historial_politicas
        ORDER BY created_at DESC
        LIMIT :limit
        """
    )
    try:
        engine = get_engine()
        with engine.connect() as conn:
            return [dict(row) for row in conn.execute(query, {"limit": limit}).mappings().all()]
    except Exception:
        logger.exception("No se pudo listar historial_politicas")
        raise


def write_reentrenamiento_log(
    fecha: str,
    cantidad_eventos: int,
    variacion_metrica: str,
    actor: str | None,
) -> int | None:
    """RF-22: registro manual de un reentrenamiento ya corrido a mano
    (notebooks Fase4-6). No valida ni dispara nada real contra esos
    notebooks — es carga de datos por el admin. Tabla separada de
    `historial_politicas`: esa es para cambios de config, esta es para
    eventos de reentrenamiento del modelo. Mismo criterio best-effort que
    `write_audit_entry`: Postgres caido no debe tumbar el endpoint.

    RF-21: devuelve el id de la fila insertada (o None si Postgres caido,
    el caller best-effort ya trago la excepcion) para que el scheduler
    automatico pueda despues actualizar `variacion_metrica` de ESTA fila
    via `update_variacion_metrica()` en vez de insertar una fila nueva
    cuando `comparar_y_promover()` calcule el valor real. El caller manual
    (POST /config/reentrenamiento-log) simplemente ignora el valor de
    retorno."""
    try:
        engine = get_engine()
        with engine.begin() as conn:
            result = conn.execute(
                text(
                    """
                    INSERT INTO historial_reentrenamientos
                        (fecha, cantidad_eventos, variacion_metrica, actor)
                    VALUES
                        (:fecha, :cantidad_eventos, :variacion_metrica, :actor)
                    RETURNING id
                    """
                ),
                {
                    "fecha": fecha,
                    "cantidad_eventos": cantidad_eventos,
                    "variacion_metrica": variacion_metrica,
                    "actor": actor,
                },
            )
            return result.scalar_one()
    except Exception:
        logger.exception("No se pudo persistir historial_reentrenamientos fecha=%r", fecha)
        contar_error_postgres()
        return None


def update_variacion_metrica(reentrenamiento_id: int, variacion_metrica: str) -> None:
    """RF-21: reemplaza el `variacion_metrica` de una fila ya insertada de
    `historial_reentrenamientos` (el placeholder que deja el scheduler
    automatico al insertar, o un texto manual previo) con el resultado real
    de `comparar_y_promover()`. Mismo criterio best-effort que el resto del
    modulo: Postgres caido no debe tumbar el tick del scheduler."""
    try:
        engine = get_engine()
        with engine.begin() as conn:
            conn.execute(
                text(
                    "UPDATE historial_reentrenamientos SET variacion_metrica = :v WHERE id = :id"
                ),
                {"v": variacion_metrica, "id": reentrenamiento_id},
            )
    except Exception:
        logger.exception(
            "No se pudo actualizar variacion_metrica de historial_reentrenamientos id=%r",
            reentrenamiento_id,
        )
        contar_error_postgres()


def write_drift_alerts(uid: str, fecha: str, findings: list[DriftFinding]) -> None:
    """Fase 2b (ver drift_service.py): persiste los drift findings de una
    rotacion de ancla, agrupados por lado (una fila por lado con >=1 feature
    en drift -- no se escribe fila "sin drift"). Mismo criterio best-effort
    que write_closed_day/write_reentrenamiento_log: Postgres caido no debe
    tumbar POST /eventos."""
    try:
        engine = get_engine()
        with engine.begin() as conn:
            por_lado: dict[str, list] = {}
            for finding in findings:
                por_lado.setdefault(finding.lado, []).append(finding)
            for lado, items in por_lado.items():
                features = [
                    {"feature": item.feature, "corrimiento_std": item.corrimiento_std} for item in items
                ]
                corrimiento_max = max(abs(item.corrimiento_std) for item in items)
                conn.execute(
                    text(
                        """
                        INSERT INTO drift_alerts (uid, fecha, lado, features, corrimiento_max)
                        VALUES (:uid, :fecha, :lado, :features, :corrimiento_max)
                        """
                    ),
                    {
                        "uid": uid,
                        "fecha": fecha,
                        "lado": lado,
                        "features": json.dumps(features),
                        "corrimiento_max": corrimiento_max,
                    },
                )
    except Exception:
        logger.exception("No se pudo persistir drift_alerts uid=%r fecha=%r", uid, fecha)
        contar_error_postgres()


def list_drift_alerts(limit: int = 50) -> list[dict]:
    """Drift alerts registrados, mas reciente primero. A diferencia de
    write_drift_alerts, NO traga el error (mismo criterio que
    list_reentrenamiento_log)."""
    query = text(
        """
        SELECT uid, fecha, lado, features, corrimiento_max, created_at
        FROM drift_alerts
        ORDER BY created_at DESC
        LIMIT :limit
        """
    )
    try:
        engine = get_engine()
        with engine.connect() as conn:
            return [dict(row) for row in conn.execute(query, {"limit": limit}).mappings().all()]
    except Exception:
        logger.exception("No se pudo listar drift_alerts")
        raise


def list_reentrenamiento_log(limit: int = 50) -> list[dict]:
    """Log de reentrenamientos registrados a mano, mas reciente primero. A
    diferencia de `write_reentrenamiento_log`, NO traga el error (mismo
    criterio que `list_audit_entries`)."""
    query = text(
        """
        SELECT fecha, cantidad_eventos, variacion_metrica, actor, created_at
        FROM historial_reentrenamientos
        ORDER BY created_at DESC
        LIMIT :limit
        """
    )
    try:
        engine = get_engine()
        with engine.connect() as conn:
            return [dict(row) for row in conn.execute(query, {"limit": limit}).mappings().all()]
    except Exception:
        logger.exception("No se pudo listar historial_reentrenamientos")
        raise


def get_ultimo_reentrenamiento() -> dict | None:
    """RF-20: fila mas reciente de historial_reentrenamientos (automatica o
    manual, created_at DESC), o None si la tabla esta vacia. Wrapper
    semantico sobre list_reentrenamiento_log(limit=1) para el scheduler --
    hereda su mismo criterio de no tragar errores."""
    rows = list_reentrenamiento_log(limit=1)
    return rows[0] if rows else None


def contar_eventos_crudos() -> int:
    """RF-20: COUNT(*) de eventos_crudos, usado como cantidad_eventos al
    registrar un reentrenamiento automatico -- export_clue_combinado.py
    concatena la tabla completa en cada corrida (sin dedup), asi que el
    total es lo que realmente alimenta esa corrida, no un delta."""
    query = text("SELECT COUNT(*) FROM eventos_crudos")
    try:
        engine = get_engine()
        with engine.connect() as conn:
            return conn.execute(query).scalar_one()
    except Exception:
        logger.exception("No se pudo contar eventos_crudos")
        raise


def estimar_eventos_crudos() -> int:
    """Total aproximado de eventos_crudos para /health (que el panel pide cada 2 s): la estimacion del planificador
    (pg_class.reltuples) no recorre la tabla como COUNT(*). -1 (tabla nunca analizada) se informa como 0."""
    query = text("SELECT GREATEST(reltuples, 0)::bigint FROM pg_class WHERE oid = 'eventos_crudos'::regclass")
    try:
        engine = get_engine()
        with engine.connect() as conn:
            return int(conn.execute(query).scalar_one())
    except Exception:
        logger.exception("No se pudo estimar eventos_crudos")
        raise


def write_evento_crudo(uid: str, ts: datetime, tipo_evento: str, payload: dict) -> None:
    """RF-19 (captura de eventos crudos): persiste cada evento recibido en
    POST /eventos tal cual llego (payload = EventoIn.model_dump(), sin
    transformar a features). Se llama incondicionalmente en TODOS los
    eventos (a diferencia de write_closed_day/write_drift_alerts, que son
    condicionales/raras) -- ver hybrid_service.process_event, fuera de
    _mutate. Mismo criterio best-effort que el resto del modulo: Postgres
    caido no debe tumbar POST /eventos."""
    try:
        engine = get_engine()
        with engine.begin() as conn:
            conn.execute(
                text(
                    """
                    INSERT INTO eventos_crudos (uid, ts, tipo_evento, payload)
                    VALUES (:uid, :ts, :tipo_evento, :payload)
                    """
                ),
                {"uid": uid, "ts": ts, "tipo_evento": tipo_evento, "payload": json.dumps(payload)},
            )
    except Exception:
        logger.exception("No se pudo persistir eventos_crudos uid=%r tipo_evento=%r", uid, tipo_evento)
        contar_error_postgres()


# Item 11 (docs/evaluacion_comparticion_20261209/08_latencia.md): con Postgres en otra region, el INSERT de cada evento
# crudo (BEGIN + INSERT + COMMIT, ~3 viajes de ~124 ms desde la EC2) iba dentro de POST /eventos. Con
# SCORING_CRUDOS_ASYNC=1 se encola y lo escribe un unico hilo, en orden de llegada. Mismo criterio best-effort que
# antes (write_evento_crudo traga y cuenta el error); lo nuevo es que un corte abrupto del proceso pierde lo que
# este en la cola (el apagado ordenado la vacia, ver vaciar_cola_crudos). Si la cola se llena, se escribe en linea.
CRUDOS_COLA_MAX = 5000
_crudos_cola: queue.Queue | None = None
_crudos_lock = threading.Lock()


def crudos_async_activo() -> bool:
    return os.getenv("SCORING_CRUDOS_ASYNC") == "1"


def _crudos_worker(cola: queue.Queue) -> None:
    while True:
        args = cola.get()
        try:
            write_evento_crudo(*args)
        finally:
            cola.task_done()


def _cola_crudos() -> queue.Queue:
    global _crudos_cola
    with _crudos_lock:
        if _crudos_cola is None:
            _crudos_cola = queue.Queue(maxsize=CRUDOS_COLA_MAX)
            threading.Thread(target=_crudos_worker, args=(_crudos_cola,), name="eventos-crudos", daemon=True).start()
        return _crudos_cola


def registrar_evento_crudo(uid: str, ts: datetime, tipo_evento: str, payload: dict) -> None:
    """Punto de entrada de POST /eventos: en linea por defecto; en segundo plano con SCORING_CRUDOS_ASYNC=1. El
    payload se copia al encolar: el evento puede seguir mutando en el request."""
    if not crudos_async_activo():
        write_evento_crudo(uid, ts, tipo_evento, payload)
        return
    args = (uid, ts, tipo_evento, copy.deepcopy(payload))
    try:
        _cola_crudos().put_nowait(args)
    except queue.Full:
        logger.warning("Cola de eventos crudos llena (%d): se escribe en linea", CRUDOS_COLA_MAX)
        write_evento_crudo(*args)


def pendientes_crudos() -> int:
    return _crudos_cola.unfinished_tasks if _crudos_cola is not None else 0


def vaciar_cola_crudos(timeout_seg: float = 10.0) -> int:
    """Espera a que el hilo escriba lo encolado (apagado ordenado). Devuelve cuantos quedaron sin escribir."""
    limite = time.monotonic() + timeout_seg
    while pendientes_crudos() and time.monotonic() < limite:
        time.sleep(0.05)
    quedan = pendientes_crudos()
    if quedan:
        logger.error("Apagado con %d eventos crudos sin escribir en Postgres", quedan)
    return quedan


def write_metrica_modelo(
    modelo: str,
    metrica_valor: float | None,
    cantidad_muestras: int | None,
    es_vigente: bool,
    rol: str | None = None,
    metricas: dict | None = None,
    motivo: str | None = None,
) -> None:
    """RF-21: registra una evaluacion del gate de promocion
    (`metricas_service.comparar_y_promover`): `modelo='benchmark_dev'`,
    `rol` 'candidato'|'vigente', `metricas` (JSONB, FPR en días reales DEV y su p90 semanal)
    y `motivo` de la decision. `metrica_valor`/`cantidad_muestras` NULL en un
    fail-safe sin puntuado. Requiere la migracion 010 (rol/metricas/motivo).
    Mismo criterio best-effort que el resto del modulo — Postgres caido no
    debe tumbar el tick del scheduler."""
    try:
        engine = get_engine()
        with engine.begin() as conn:
            conn.execute(
                text(
                    """
                    INSERT INTO metricas_modelo
                        (modelo, metrica_valor, cantidad_muestras, es_vigente, rol, metricas, motivo)
                    VALUES
                        (:modelo, :metrica_valor, :cantidad_muestras, :es_vigente, :rol,
                         CAST(:metricas AS JSONB), :motivo)
                    """
                ),
                {
                    "modelo": modelo,
                    "metrica_valor": metrica_valor,
                    "cantidad_muestras": cantidad_muestras,
                    "es_vigente": es_vigente,
                    "rol": rol,
                    "metricas": json.dumps(metricas) if metricas is not None else None,
                    "motivo": motivo,
                },
            )
    except Exception:
        logger.exception("No se pudo persistir metricas_modelo modelo=%r", modelo)
        contar_error_postgres()


def marcar_metrica_no_vigente(modelo: str) -> None:
    """RF-21: apaga el flag `es_vigente` de la fila vigente actual de
    `modelo`, antes de insertar la nueva vigente en `comparar_y_promover()`.
    Mismo criterio best-effort que el resto del modulo."""
    try:
        engine = get_engine()
        with engine.begin() as conn:
            conn.execute(
                text(
                    "UPDATE metricas_modelo SET es_vigente = false WHERE modelo = :modelo AND es_vigente = true"
                ),
                {"modelo": modelo},
            )
    except Exception:
        logger.exception("No se pudo desmarcar metrica vigente modelo=%r", modelo)
        contar_error_postgres()
