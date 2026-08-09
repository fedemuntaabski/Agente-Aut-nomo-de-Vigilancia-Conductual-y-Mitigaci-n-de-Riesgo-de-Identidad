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

from app.scoring.config_store import get_email_admin
from app.scoring.redis_state import marcar_notif_cooldown, notif_cooldown_activo

logger = logging.getLogger("app.scoring.notifications")

SMTP_TIMEOUT_SEC = 3
NOTIF_COOLDOWN_SEC = int(os.getenv("NOTIF_COOLDOWN_SEC", "600"))


def _formatear_explicacion(explicacion: list[dict] | None) -> str:
    if not explicacion:
        return "Sin features destacadas."
    lineas = [
        f"  - {item['feature']}: z={item['z_score']} ({item['direccion']})"
        for item in explicacion
    ]
    return "\n".join(lineas)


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
        cuerpo_lineas = [
            f"Alerta de riesgo conductual para uid={uid}.",
            f"nivel_sugerido: {nivel}",
            f"risk_score_hibrido: {score}",
        ]
        if timestamp:
            cuerpo_lineas.append(f"timestamp: {timestamp}")
        cuerpo_lineas.append("")
        cuerpo_lineas.append("Features que mas contribuyeron:")
        cuerpo_lineas.append(_formatear_explicacion(explicacion))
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
