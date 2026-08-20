"""Persistencia de historial diario de scores en Postgres (Supabase, Direct
Connect). Espejo de solo-agregado para graficar tendencias — nunca se lee
de vuelta para el cálculo de scoring, Redis sigue siendo la única fuente de
verdad operacional. Cualquier falla acá se loguea y se traga: Postgres
caído/pausado nunca debe tumbar `POST /eventos`."""
from __future__ import annotations

import json
import logging
import os

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

logger = logging.getLogger(__name__)

SUPABASE_DB_URL = os.getenv("SUPABASE_DB_URL")

_engine: Engine | None = None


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
) -> None:
    try:
        engine = get_engine()
        with engine.begin() as conn:
            conn.execute(
                text(
                    """
                    INSERT INTO historial_scores
                        (uid, fecha, risk_score_hibrido, nivel_sugerido, cobertura, accion_sugerida)
                    VALUES
                        (:uid, :fecha, :risk_score_hibrido, :nivel_sugerido, :cobertura, :accion_sugerida)
                    ON CONFLICT (uid, fecha) DO UPDATE SET
                        risk_score_hibrido = EXCLUDED.risk_score_hibrido,
                        nivel_sugerido = EXCLUDED.nivel_sugerido,
                        cobertura = EXCLUDED.cobertura,
                        accion_sugerida = EXCLUDED.accion_sugerida
                    """
                ),
                {
                    "uid": uid,
                    "fecha": fecha,
                    "risk_score_hibrido": risk_score_hibrido,
                    "nivel_sugerido": nivel_sugerido,
                    "cobertura": cobertura,
                    "accion_sugerida": accion_sugerida,
                },
            )
    except Exception:
        logger.exception("No se pudo persistir historial_scores uid=%r fecha=%r", uid, fecha)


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
            SELECT fecha, risk_score_hibrido, nivel_sugerido, cobertura, accion_sugerida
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
) -> None:
    """RF-22: registro manual de un reentrenamiento ya corrido a mano
    (notebooks Fase4-6). No valida ni dispara nada real contra esos
    notebooks — es carga de datos por el admin. Tabla separada de
    `historial_politicas`: esa es para cambios de config, esta es para
    eventos de reentrenamiento del modelo. Mismo criterio best-effort que
    `write_audit_entry`: Postgres caido no debe tumbar el endpoint."""
    try:
        engine = get_engine()
        with engine.begin() as conn:
            conn.execute(
                text(
                    """
                    INSERT INTO historial_reentrenamientos
                        (fecha, cantidad_eventos, variacion_metrica, actor)
                    VALUES
                        (:fecha, :cantidad_eventos, :variacion_metrica, :actor)
                    """
                ),
                {
                    "fecha": fecha,
                    "cantidad_eventos": cantidad_eventos,
                    "variacion_metrica": variacion_metrica,
                    "actor": actor,
                },
            )
    except Exception:
        logger.exception("No se pudo persistir historial_reentrenamientos fecha=%r", fecha)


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
