"""accion_id='notificar_admin': a diferencia de las demas acciones, esta no
requiere nada del agente (PEP) — el efecto se resuelve entero acá, del lado
de la API, en el momento en que se decide la accion. Mismo criterio
best-effort que `history_store.write_closed_day`: cualquier falla de SMTP se
loguea y se traga, nunca debe tumbar `POST /eventos`.

Credenciales SMTP via variables de entorno (SMTP_HOST/PORT/USER/PASSWORD/
FROM), nunca hardcodeadas. Sin SMTP_HOST configurado, no se intenta enviar
nada — la ausencia de configuracion no es un error, es un estado esperado
antes de que el autor la complete."""
from __future__ import annotations

import logging
import os
import smtplib

from app.scoring.config_store import get_email_admin

logger = logging.getLogger("app.scoring.notifications")

SMTP_TIMEOUT_SEC = 3


def notificar_admin_si_corresponde(uid: str, nivel: str | None, score: float | None) -> None:
    email = get_email_admin()
    host = os.getenv("SMTP_HOST")
    if not email or not host:
        logger.info("notificar_admin: SMTP no configurado, se omite envio real")
        return

    try:
        port = int(os.getenv("SMTP_PORT", "587"))
        user = os.getenv("SMTP_USER")
        password = os.getenv("SMTP_PASSWORD")
        remitente = os.getenv("SMTP_FROM", user)

        asunto = f"[UEBA] {uid} nivel={nivel} score={score}"
        cuerpo = f"Alerta de riesgo conductual para uid={uid}: nivel={nivel}, risk_score_hibrido={score}."
        mensaje = f"Subject: {asunto}\nFrom: {remitente}\nTo: {email}\n\n{cuerpo}"

        with smtplib.SMTP(host, port, timeout=SMTP_TIMEOUT_SEC) as server:
            server.starttls()
            if user:
                server.login(user, password or "")
            server.sendmail(remitente, [email], mensaje)
        logger.info("notificar_admin: email enviado a %s (uid=%s)", email, uid)
    except Exception as exc:  # noqa: BLE001 - best-effort, nunca debe romper POST /eventos
        logger.error("notificar_admin: fallo el envio de email: %s", exc)
