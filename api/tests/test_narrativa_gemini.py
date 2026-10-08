"""Narrativa Gemini del mail (notifications._generar_narrativa_gemini) con
requests.post reemplazado: nunca sale a la red. Se verifica el armado del
prompt, el fallback (None) ante cada falla y la politica de 429 (un reintento
corto por modelo, despues el modelo siguiente)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402
import requests  # noqa: E402

from app.scoring import notifications as notif  # noqa: E402

EVENTOS = [{"timestamp": "2026-10-03T10:15:30+00:00", "tipo": "file_deleted", "detalle": "confidencial/plan.xlsx"}]
EXPLICACION = [{"feature": "n_events", "direccion": "por_encima", "z_score": 4.2}]
TEXTO_OK = "Se detecto un borrado masivo de archivos confidenciales fuera de lo habitual."


class _Resp:
    def __init__(self, status=200, json_data=None, json_exc=None):
        self.status_code = status
        self._json = json_data
        self._exc = json_exc

    def json(self):
        if self._exc:
            raise self._exc
        return self._json


def _ok(texto=TEXTO_OK):
    return _Resp(200, {"candidates": [{"content": {"parts": [{"text": f"  {texto}  "}]}}]})


@pytest.fixture
def gemini(monkeypatch):
    """Cola de respuestas por llamada; registra el modelo de cada URL."""
    monkeypatch.setenv("GEMINI_API_KEY", "key-de-test")
    monkeypatch.setattr(notif.time, "sleep", lambda s: None)
    llamadas = []
    respuestas = []

    def _post(url, params, json, timeout):
        llamadas.append({"url": url, "key": params["key"], "prompt": json["contents"][0]["parts"][0]["text"],
                         "timeout": timeout})
        r = respuestas.pop(0)
        if isinstance(r, Exception):
            raise r
        return r
    monkeypatch.setattr(notif.requests, "post", _post)
    return llamadas, respuestas


def _narrar():
    return notif._generar_narrativa_gemini("u1", "alto", 82.3, EVENTOS, EXPLICACION)


def test_sin_api_key_no_llama(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setattr(notif.requests, "post", lambda *a, **k: pytest.fail("no debe llamar a Gemini"))
    assert _narrar() is None


def test_respuesta_ok_devuelve_texto_limpio_y_prompt_con_contexto(gemini):
    llamadas, respuestas = gemini
    respuestas.append(_ok())
    assert _narrar() == TEXTO_OK
    (llamada,) = llamadas
    assert notif.GEMINI_MODELOS[0] in llamada["url"] and llamada["key"] == "key-de-test"
    assert "usuario u1, nivel de riesgo alto" in llamada["prompt"] and "82.3/100" in llamada["prompt"]
    assert "plan.xlsx" in llamada["prompt"]
    assert 0 < llamada["timeout"] <= notif.GEMINI_TIMEOUT_SEC


@pytest.mark.parametrize("respuesta", [
    requests.ConnectionError("sin red"),
    _Resp(500),
    _Resp(200, json_exc=ValueError("no es json")),
    _Resp(200, {"candidates": []}),
    _ok("corto"),
])
def test_fallas_caen_al_fallback(gemini, respuesta):
    llamadas, respuestas = gemini
    respuestas.append(respuesta)
    assert _narrar() is None
    assert len(llamadas) == 1


def test_429_reintenta_una_vez_y_pasa_al_siguiente_modelo(gemini):
    llamadas, respuestas = gemini
    respuestas.extend([_Resp(429), _Resp(429), _ok()])
    assert _narrar() == TEXTO_OK
    modelos = [next(m for m in notif.GEMINI_MODELOS if m in c["url"]) for c in llamadas]
    assert modelos == [notif.GEMINI_MODELOS[0], notif.GEMINI_MODELOS[0], notif.GEMINI_MODELOS[1]]


def test_429_en_todos_los_modelos_cae_al_fallback(gemini):
    llamadas, respuestas = gemini
    respuestas.extend([_Resp(429)] * 4)
    assert _narrar() is None
    assert len(llamadas) == 4


def test_timeout_total_agotado_no_llama(gemini, monkeypatch):
    llamadas, _ = gemini
    monkeypatch.setattr(notif, "GEMINI_TIMEOUT_SEC", 0)
    assert _narrar() is None
    assert llamadas == []


def test_error_inesperado_no_propaga(gemini, monkeypatch):
    monkeypatch.setattr(notif, "_armar_prompt_gemini", lambda *a: 1 / 0)
    assert _narrar() is None


def test_prompt_sin_score_ni_nivel():
    prompt = notif._armar_prompt_gemini("u2", None, None, [], None)
    assert "nivel de riesgo desconocido" in prompt and "score no disponible" in prompt
    for accion in notif.ACCIONES_VALIDAS:
        assert accion in prompt


@pytest.mark.parametrize("nivel, esperado", [(None, None), ("inexistente", None)])
def test_rango_nivel_sin_dato(nivel, esperado):
    assert notif._rango_nivel(nivel) == esperado


def test_fmt_umbral():
    assert notif._fmt_umbral(40.0) == "40"
    assert notif._fmt_umbral(100.0001) == "100"
    assert notif._fmt_umbral(72.5) == "72.5"
