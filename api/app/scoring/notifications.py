"""accion_id='notificar_admin': a diferencia de las demas acciones, esta no
requiere nada del agente (PEP) — el efecto se resuelve entero acá, del lado
de la API, en el momento en que se decide la accion. Mismo criterio
best-effort que `history_store.write_closed_day`: cualquier falla de SMTP se
loguea y se traga, nunca debe tumbar `POST /eventos`.

Credenciales SMTP via variables de entorno (SMTP_HOST/PORT/USER/PASSWORD/
FROM), nunca hardcodeadas. Sin SMTP_HOST configurado, no se intenta enviar
nada — la ausencia de configuracion no es un error, es un estado esperado
antes de que el autor la complete.

Debounce por uid (`NOTIF_COOLDOWN_SEC`, default 600s): un uid puede
quedarse varios eventos seguidos en el mismo nivel con accion_id=
notificar_admin (ej. `medio` sostenido durante un escenario de
exfiltracion largo) — sin cooldown se mandaria un mail por cada evento.
El cooldown se marca recien despues de un envio exitoso, asi que una falla
de SMTP no deja al uid bloqueado sin haber mandado nada.
"""
from __future__ import annotations

import logging
import os
import smtplib

from app.scoring.artifacts import get_artifacts
from app.scoring.config_store import get_email_admin, get_umbrales
from app.scoring.redis_state import list_recent_events, marcar_notif_cooldown, notif_cooldown_activo

logger = logging.getLogger("app.scoring.notifications")

SMTP_TIMEOUT_SEC = 3
NOTIF_COOLDOWN_SEC = int(os.getenv("NOTIF_COOLDOWN_SEC", "600"))


TIPO_EVENTO_DESC = {
    "file_created": "creacion de archivo",
    "file_written": "modificacion de archivo",
    "file_renamed": "renombrado de archivo",
    "file_deleted": "borrado de archivo",
    "file_accessed": "acceso a archivo",
    "app_enabled": "inicio de proceso",
    "app_disabled": "cierre de proceso",
    "public_share_accessed": "conexion de red saliente",
    "login_successful": "inicio de sesion",
    "login_attempt": "intento de inicio de sesion",
    "login_failed": "inicio de sesion fallido",
}

FEATURE_DESCRIPCIONES = {
    "n_events": "la cantidad de eventos registrados en el dia",
    "n_distinct_types": "la variedad de tipos de accion distintos",
    "n_distinct_countries": "la cantidad de paises distintos de conexion",
    "n_file_events": "la cantidad de eventos sobre archivos",
    "n_login_events": "la cantidad de inicios de sesion",
    "avg_hour": "el horario promedio de actividad",
    "off_hours_ratio": "la proporcion de actividad fuera de horario habitual",
    "type_entropy": "la diversidad de tipos de accion realizados",
}

DIRECCION_LEGIBLE = {"por_encima": "por encima", "por_debajo": "por debajo"}


def _hora_legible(timestamp_iso: str | None, con_segundos: bool = True) -> str | None:
    """Extrae HH:MM(:SS) de un ISO 8601 por slicing (mismo formato que
    event_time.isoformat(), generado siempre por process_event) sin parsear
    con datetime."""
    if not timestamp_iso or len(timestamp_iso) < 16:
        return None
    return timestamp_iso[11:19] if con_segundos else timestamp_iso[11:16]


def _formatear_evento_reciente(evento: dict) -> str:
    hora = _hora_legible(evento.get("timestamp")) or "hora desconocida"
    tipo = evento.get("tipo") or "evento"
    descripcion = TIPO_EVENTO_DESC.get(tipo, tipo.replace("_", " "))
    detalle = evento.get("detalle")
    linea = f"{hora} - {descripcion}"
    if detalle:
        linea += f": {detalle}"
    return linea


def _formatear_eventos_recientes(uid: str) -> str:
    eventos = list_recent_events(uid)
    if not eventos:
        return "  Sin eventos recientes registrados."
    return "\n".join(f"  - {_formatear_evento_reciente(evento)}" for evento in eventos)


def _humanizar_feature(nombre_feature: str) -> str:
    return FEATURE_DESCRIPCIONES.get(nombre_feature, nombre_feature.replace("_", " "))


def _formatear_explicacion(explicacion: list[dict] | None) -> str:
    if not explicacion:
        return "  Sin features destacadas."
    lineas = [
        f"  - {_humanizar_feature(item['feature'])} estuvo "
        f"{DIRECCION_LEGIBLE.get(item['direccion'], item['direccion'])} de lo habitual "
        f"para este usuario (z={item['z_score']})"
        for item in explicacion
    ]
    return "\n".join(lineas)


def _fmt_umbral(valor: float) -> str:
    return f"{valor:.0f}" if abs(valor - round(valor)) < 0.01 else f"{valor:g}"


def _rango_nivel(nivel: str | None) -> str | None:
    """Rango del nivel leido de la config runtime (PUT /config/umbrales,
    persistida en Redis via config_store.get_umbrales), para no mostrar en
    el mail un rango desactualizado si el admin lo cambio desde el dashboard."""
    if not nivel:
        return None
    try:
        low, high = get_umbrales(get_artifacts())[nivel]
    except (KeyError, RuntimeError):
        return None
    return f"{_fmt_umbral(low)}-{_fmt_umbral(high)}"


def notificar_admin_si_corresponde(
    uid: str,
    nivel: str | None,
    score: float | None,
    explicacion: list[dict] | None = None,
    timestamp: str | None = None,
) -> None:
    email = get_email_admin()
    host = os.getenv("SMTP_HOST")
    if not email or not host:
        logger.info("notificar_admin: SMTP no configurado, se omite envio real")
        return

    if notif_cooldown_activo(uid):
        logger.info("notificar_admin: omitido por cooldown activo (uid=%s)", uid)
        return

    try:
        port = int(os.getenv("SMTP_PORT", "587"))
        user = os.getenv("SMTP_USER")
        password = os.getenv("SMTP_PASSWORD")
        remitente = os.getenv("SMTP_FROM", user)

        asunto = f"[UEBA] {uid} nivel={nivel} score={score}"

        hora = _hora_legible(timestamp, con_segundos=False)
        encabezado = f"El usuario {uid} alcanzo un nivel de riesgo {nivel or 'desconocido'}"
        encabezado += f" a las {hora} UTC." if hora else "."

        if score is not None:
            rango = _rango_nivel(nivel)
            score_linea = f"score {score:.1f} sobre 100"
            if rango:
                score_linea += f", dentro del rango {nivel} ({rango})"
            score_linea += "."
        else:
            score_linea = "Score no disponible."

        cuerpo_lineas = [
            encabezado,
            score_linea,
            "",
            "Ultimos eventos registrados de este usuario (mas reciente primero):",
            _formatear_eventos_recientes(uid),
            "",
            "Comportamiento fuera de lo habitual para este usuario:",
            _formatear_explicacion(explicacion),
        ]
        cuerpo = "\n".join(cuerpo_lineas)
        mensaje = f"Subject: {asunto}\nFrom: {remitente}\nTo: {email}\n\n{cuerpo}"

        with smtplib.SMTP(host, port, timeout=SMTP_TIMEOUT_SEC) as server:
            server.starttls()
            if user:
                server.login(user, password or "")
            server.sendmail(remitente, [email], mensaje)
        logger.info("notificar_admin: email enviado a %s (uid=%s)", email, uid)
        marcar_notif_cooldown(uid, NOTIF_COOLDOWN_SEC)
    except Exception as exc:  # noqa: BLE001 - best-effort, nunca debe romper POST /eventos
        logger.error("notificar_admin: fallo el envio de email: %s", exc)
