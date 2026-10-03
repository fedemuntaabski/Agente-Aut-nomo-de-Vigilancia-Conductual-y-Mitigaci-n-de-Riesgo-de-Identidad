"""RF-15 / HU-07: notificar_admin_si_corresponde con smtplib.SMTP mockeado.
Sin SMTP real: se verifica el contenido del correo, el debounce por uid y que
una falla de envio no marque el cooldown. Sin Gemini (fallback mecanico)."""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

os.environ["SCORING_FAKE_REDIS"] = "1"

import pytest  # noqa: E402

from app.scoring import notifications  # noqa: E402
from app.scoring.config_store import EMAILS_ADMIN_REDIS_KEY  # noqa: E402
from app.scoring.redis_state import (  # noqa: E402
    delete_notif_cooldown,
    delete_recent_events,
    get_redis_client,
    notif_cooldown_activo,
    push_recent_event,
)

UID = "test-notif-smtp"
EVENTOS = [
    {"timestamp": "2026-10-03T10:15:30+00:00", "tipo": "file_deleted", "detalle": "confidencial/plan.xlsx"},
    {"timestamp": "2026-10-03T10:14:00+00:00", "tipo": "app_enabled", "detalle": "7zip.exe"},
]
EXPLICACION = [{"feature": "n_events", "direccion": "por_encima", "z_score": 4.2}]


class FakeSMTP:
    enviados: list = []
    falla = False

    def __init__(self, host, port, timeout=None):
        self.host, self.port = host, port

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def starttls(self):
        pass

    def login(self, user, password):
        pass

    def send_message(self, msg):
        if FakeSMTP.falla:
            raise OSError("smtp caido")
        FakeSMTP.enviados.append(msg)


@pytest.fixture(autouse=True)
def _entorno(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("SMTP_HOST", "smtp.test")
    monkeypatch.setenv("SMTP_FROM", "ueba@test")
    monkeypatch.delenv("SMTP_USER", raising=False)
    monkeypatch.setattr(notifications.smtplib, "SMTP", FakeSMTP)
    FakeSMTP.enviados, FakeSMTP.falla = [], False
    _limpiar()
    for evento in reversed(EVENTOS):
        push_recent_event(UID, evento)
    _set_emails(["admin@test.com"])
    yield
    _limpiar()


def _limpiar():
    delete_notif_cooldown(UID)
    delete_recent_events(UID)
    get_redis_client().delete(EMAILS_ADMIN_REDIS_KEY)


def _set_emails(emails):
    get_redis_client().set(EMAILS_ADMIN_REDIS_KEY, json.dumps({"emails_admin": emails}))


def _notificar():
    notifications.notificar_admin_si_corresponde(
        UID, "critico", 87.5, explicacion=EXPLICACION, timestamp="2026-10-03T10:16:00+00:00"
    )


def _cuerpo(msg) -> str:
    return msg.get_payload(decode=True).decode("utf-8")


def test_el_correo_incluye_score_nivel_y_eventos_recientes():
    _notificar()
    assert len(FakeSMTP.enviados) == 1
    msg = FakeSMTP.enviados[0]
    assert msg["To"] == "admin@test.com"
    assert msg["Subject"] == f"[UEBA] {UID} nivel=critico score=87.5"
    cuerpo = _cuerpo(msg)
    assert UID in cuerpo
    assert "critico" in cuerpo
    assert "score 87.5 sobre 100" in cuerpo
    assert "confidencial/plan.xlsx" in cuerpo
    assert "7zip.exe" in cuerpo
    assert "z=4.2" in cuerpo


def test_segundo_evento_dentro_del_cooldown_no_envia():
    _notificar()
    assert notif_cooldown_activo(UID)
    _notificar()
    assert len(FakeSMTP.enviados) == 1


def test_el_cooldown_es_por_usuario():
    _notificar()
    notifications.notificar_admin_si_corresponde("otro-uid", "critico", 90.0)
    assert len(FakeSMTP.enviados) == 2
    delete_notif_cooldown("otro-uid")


def test_un_smtp_que_falla_no_levanta_ni_marca_el_cooldown():
    FakeSMTP.falla = True
    _notificar()
    assert FakeSMTP.enviados == []
    assert not notif_cooldown_activo(UID)

    FakeSMTP.falla = False
    _notificar()
    assert len(FakeSMTP.enviados) == 1
    assert notif_cooldown_activo(UID)


def test_sin_emails_admin_no_envia_ni_marca_el_cooldown():
    _set_emails([])
    _notificar()
    assert FakeSMTP.enviados == []
    assert not notif_cooldown_activo(UID)


def test_sin_smtp_host_no_envia_ni_marca_el_cooldown(monkeypatch):
    monkeypatch.delenv("SMTP_HOST")
    _notificar()
    assert FakeSMTP.enviados == []
    assert not notif_cooldown_activo(UID)
