"""Email al admin, resuelto entero del lado de la API (no requiere nada del
agente/PEP). El disparador real es `notif_niveles[nivel]` (config runtime,
`config_store.get_notif_niveles()`), evaluado en `hybrid_service.process_event`
despues de decidir el nivel — no el `accion_id='notificar_admin'`, que para el
agente es un no-op. Mismo criterio best-effort que
`history_store.write_closed_day`: cualquier falla de SMTP se loguea y se
traga, nunca debe tumbar `POST /eventos`.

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

La seccion narrativa del cuerpo (eventos + explicacion de z-scores) se
genera con Gemini (`GEMINI_API_KEY`, variable de entorno, nunca hardcodeada
ni runtime-editable) cuando esta disponible. Gemini solo interpreta y
explica la decision ya tomada por el motor de scoring — nunca se le pide
que calcule o sugiera un score/nivel distinto. Cualquier falla (sin key,
timeout, error HTTP, respuesta no utilizable) cae al formato mecanico
anterior (bullets de eventos + bullets de z-scores); el envio del mail
nunca depende de que Gemini responda.
"""
from __future__ import annotations

import logging
import os
import smtplib
import time
from email.mime.text import MIMEText

import requests

from app.scoring.artifacts import get_artifacts
from app.scoring.config_store import ACCIONES_VALIDAS, get_emails_admin, get_umbrales
from app.scoring.redis_state import list_recent_events, marcar_notif_cooldown, notif_cooldown_activo

logger = logging.getLogger("app.scoring.notifications")

SMTP_TIMEOUT_SEC = 3
NOTIF_COOLDOWN_SEC = int(os.getenv("NOTIF_COOLDOWN_SEC", "600"))

# Verificado contra la API real de Gemini en sesiones_14.md: gemini-3.1-flash-lite
# y gemini-2.5-flash responden 200 con esta key. gemini-2.5-flash-lite esta
# retirado para cuentas nuevas (404) y gemini-3.5-flash-lite no se pudo confirmar
# como gratuito con certeza — ninguno de los dos entra en la lista.
GEMINI_API_URL = "https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent"
GEMINI_MODELOS = ["gemini-3.1-flash-lite", "gemini-2.5-flash"]
GEMINI_TIMEOUT_SEC = 6.0  # techo total del intento (todos los modelos/reintentos), no bloquea POST /eventos mas que esto
GEMINI_MAX_REINTENTOS_429 = 1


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

# Fallback fijo (no generado) de la seccion "Que hacer ahora" cuando Gemini no
# respondio - mismo espiritu que se le pide a Gemini en _armar_prompt_gemini,
# para que el mail siga siendo util como informe aun sin narrativa generada.
GUIA_QUE_HACER_AHORA = [
    "Revisa los eventos listados mas abajo para contextualizar la alerta.",
    "Confirma si se trata de un falso positivo o de actividad efectivamente sospechosa.",
    "Si hace falta ajustar la politica, los umbrales y el mapeo de acciones se editan "
    "desde /umbrales en el dashboard.",
    "Si se confirma como sospechoso, escalalo para una revision mas profunda: este "
    "nivel no dispara una accion de contencion automatica adicional.",
]


def _formatear_guia_que_hacer_ahora() -> str:
    return "\n".join(f"- {punto}" for punto in GUIA_QUE_HACER_AHORA)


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


def _formatear_eventos_recientes_desde(eventos: list[dict]) -> str:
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


def _armar_prompt_gemini(
    uid: str,
    nivel: str | None,
    score: float | None,
    eventos: list[dict],
    explicacion: list[dict] | None,
) -> str:
    eventos_txt = _formatear_eventos_recientes_desde(eventos)
    explicacion_txt = _formatear_explicacion(explicacion)
    score_txt = f"{score:.1f}/100" if score is not None else "no disponible"
    catalogo_txt = ", ".join(ACCIONES_VALIDAS)
    return (
        "Sos un analista de seguridad (UEBA) redactando la seccion narrativa de un "
        "mail de alerta para un administrador no tecnico. El motor de scoring ya "
        f"tomo la decision: usuario {uid}, nivel de riesgo {nivel or 'desconocido'}, "
        f"score {score_txt}. No propongas ni sugieras un score o nivel distinto al "
        "ya calculado: tu unico trabajo es explicarlo.\n\n"
        f"Ultimos eventos registrados (mas reciente primero):\n{eventos_txt}\n\n"
        f"Features que se desviaron de lo habitual para este usuario:\n{explicacion_txt}\n\n"
        "Escribi un parrafo breve (3 a 5 oraciones) en español, en tono profesional y "
        "claro, que describa que se detecto (interpretando los eventos, no solo "
        "repitiendolos) y por que se considera fuera de lo habitual, apoyandote en "
        "los factores mencionados. Texto plano, sin bullets ni markdown.\n\n"
        "Despues del parrafo, dejá una linea en blanco y agregá el encabezado "
        "'Que hacer ahora:' seguido de entre 2 y 4 puntos breves y concretos "
        "(cada uno en una linea que empiece con '- '), dirigidos al administrador: "
        "revisar los eventos listados mas abajo, confirmar si es un falso positivo, "
        "como ajustar la politica si corresponde (los umbrales y el mapeo de "
        "acciones por nivel se editan desde /umbrales en el dashboard), y que hacer "
        "si se confirma que es sospechoso (escalar o investigar mas — este nivel no "
        f"dispara una accion de contencion automatica adicional). No inventes una "
        f"accion_id que no exista en este catalogo: {catalogo_txt}."
    )


def _generar_narrativa_gemini(
    uid: str,
    nivel: str | None,
    score: float | None,
    eventos: list[dict],
    explicacion: list[dict] | None,
) -> str | None:
    """Devuelve una narrativa generada por Gemini, o `None` si hay que caer al
    formato mecanico (sin key, timeout, error HTTP, 429 agotado en todos los
    modelos, o respuesta no utilizable). Nunca levanta excepcion: cualquier
    falla se loguea y se devuelve `None`."""
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        logger.info("notificar_admin: GEMINI_API_KEY no configurada, uso fallback mecanico")
        return None

    try:
        prompt = _armar_prompt_gemini(uid, nivel, score, eventos, explicacion)
        deadline = time.monotonic() + GEMINI_TIMEOUT_SEC

        for modelo in GEMINI_MODELOS:
            intentos_429 = 0
            while True:
                restante = deadline - time.monotonic()
                if restante <= 0:
                    logger.warning("notificar_admin: timeout total de Gemini agotado, uso fallback mecanico")
                    return None

                try:
                    resp = requests.post(
                        GEMINI_API_URL.format(modelo=modelo),
                        params={"key": api_key},
                        json={
                            "contents": [{"parts": [{"text": prompt}]}],
                            "generationConfig": {"maxOutputTokens": 400},
                        },
                        timeout=restante,
                    )
                except requests.RequestException as exc:
                    logger.warning("notificar_admin: fallo de red llamando a Gemini (%s): %s", modelo, exc)
                    return None

                if resp.status_code == 429:
                    intentos_429 += 1
                    if intentos_429 <= GEMINI_MAX_REINTENTOS_429 and (deadline - time.monotonic()) > 1:
                        logger.info("notificar_admin: 429 de Gemini (%s), reintento corto", modelo)
                        time.sleep(1)
                        continue
                    logger.info("notificar_admin: %s agoto reintentos por 429, sigo con siguiente modelo", modelo)
                    break  # probar el siguiente modelo de GEMINI_MODELOS

                if resp.status_code != 200:
                    logger.warning(
                        "notificar_admin: Gemini (%s) devolvio %s, uso fallback mecanico", modelo, resp.status_code
                    )
                    return None

                try:
                    data = resp.json()
                    texto = data["candidates"][0]["content"]["parts"][0]["text"].strip()
                except (KeyError, IndexError, ValueError) as exc:
                    logger.warning("notificar_admin: respuesta de Gemini (%s) no parseable: %s", modelo, exc)
                    return None

                if len(texto) < 20:
                    logger.warning("notificar_admin: narrativa de Gemini (%s) vacia/demasiado corta, uso fallback", modelo)
                    return None

                logger.info("notificar_admin: narrativa generada con Gemini modelo=%s", modelo)
                return texto

        logger.info("notificar_admin: todos los modelos Gemini agotaron reintentos por 429, uso fallback mecanico")
        return None
    except Exception as exc:  # noqa: BLE001 - best-effort, nunca debe romper el envio del mail
        logger.error("notificar_admin: fallo inesperado generando narrativa con Gemini: %s", exc)
        return None


def notificar_admin_si_corresponde(
    uid: str,
    nivel: str | None,
    score: float | None,
    explicacion: list[dict] | None = None,
    timestamp: str | None = None,
) -> None:
    # 1.2: get_emails_admin()/notif_cooldown_activo() son lecturas Redis --
    # movidas dentro de este try (antes corrian afuera, sin proteccion) para
    # que un blip transitorio de Redis nunca se propague como excepcion no
    # manejada hacia routes.py:post_evento (ver docs/api/hallazgos_api_7.md
    # 1.2 y docs/general/opciones_fix_1_1_1_2_y_cierre_1_4.md, opcion (a)).
    try:
        emails = get_emails_admin()
        host = os.getenv("SMTP_HOST")
        if not emails or not host:
            logger.info("notificar_admin: SMTP no configurado, se omite envio real")
            return

        if notif_cooldown_activo(uid):
            logger.info("notificar_admin: omitido por cooldown activo (uid=%s)", uid)
            return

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

        eventos = list_recent_events(uid)
        narrativa = _generar_narrativa_gemini(uid, nivel, score, eventos, explicacion)
        if narrativa:
            logger.info("notificar_admin: usando narrativa de Gemini (uid=%s)", uid)
            cuerpo_lineas = [
                encabezado,
                score_linea,
                "",
                narrativa,
                "",
                "Eventos considerados para este analisis:",
                _formatear_eventos_recientes_desde(eventos),
            ]
        else:
            logger.info("notificar_admin: usando fallback mecanico (uid=%s)", uid)
            cuerpo_lineas = [
                encabezado,
                score_linea,
                "",
                "Ultimos eventos registrados de este usuario (mas reciente primero):",
                _formatear_eventos_recientes_desde(eventos),
                "",
                "Comportamiento fuera de lo habitual para este usuario:",
                _formatear_explicacion(explicacion),
                "",
                "Que hacer ahora:",
                _formatear_guia_que_hacer_ahora(),
            ]
        cuerpo = "\n".join(cuerpo_lineas)
        # MIMEText con charset utf-8 (no un string ascii armado a mano): la narrativa
        # de Gemini viene en español con tildes/ñ, y sendmail() con un string plano
        # fuerza ascii y revienta con UnicodeEncodeError en esos caracteres.
        msg = MIMEText(cuerpo, "plain", "utf-8")
        msg["Subject"] = asunto
        msg["From"] = remitente
        msg["To"] = ", ".join(emails)

        with smtplib.SMTP(host, port, timeout=SMTP_TIMEOUT_SEC) as server:
            server.starttls()
            if user:
                server.login(user, password or "")
            server.send_message(msg)
        logger.info("notificar_admin: email enviado a %s (uid=%s)", ", ".join(emails), uid)
        marcar_notif_cooldown(uid, NOTIF_COOLDOWN_SEC)
    except Exception as exc:  # noqa: BLE001 - best-effort, nunca debe romper POST /eventos
        logger.error("notificar_admin: fallo el envio de email: %s", exc)
