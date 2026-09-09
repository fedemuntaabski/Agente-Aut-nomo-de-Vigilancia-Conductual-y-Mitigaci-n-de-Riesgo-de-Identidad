"""Sesion 2 de descomposicion de latencia (ver docs/general/
ensayo_latencia_componentes_pipeline_20260909.md): esa sesion explico ~1036ms
de los ~3119ms reales (33%) y dejo sin medir una lista concreta de candidatos,
todos leidos por codigo pero ninguno medido. Este script mide esa lista.

Mismo criterio que la sesion 1: microbenchmarks en proceso, sin pasar por el
request HTTP completo -- salvo el overhead de FastAPI/Starlette/Pydantic, que
por definicion solo se puede medir pasando por la capa ASGI (TestClient
in-process, sin socket real, sin levantar uvicorn).

Requiere: Redis local descartable (REDIS_URL) e iam_mock/ NO hace falta aca
(ningun componente de esta sesion vuelve a pegarle a IAM -- resolver_rol_
departamento se mide solo en su costo de cache, sin re-pagar el resolve real
ya medido en la sesion 1).
"""
from __future__ import annotations

import json
import os
import statistics
import sys
import time
import uuid
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "api"))

# 127.0.0.1, no "localhost" (Windows resuelve localhost lento, ver CLAUDE.md)
REDIS_URL = os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0")
if "upstash.io" in REDIS_URL:
    sys.exit(
        "REDIS_URL apunta a upstash.io -- este script hace escrituras de prueba "
        "contra Redis, nunca contra el Redis real de produccion."
    )

from app.scoring.artifacts import load_artifacts  # noqa: E402
from app.scoring.config_store import (  # noqa: E402
    get_acciones,
    get_notif_niveles,
    get_umbral_aprendizaje,
    get_umbrales,
)
from app.scoring.dedup_service import compute_event_hash, get_cached_response, store_response  # noqa: E402
from app.scoring.drift_service import check_and_rotate_anchor  # noqa: E402
from app.scoring.explainability import explicar_features  # noqa: E402
from app.scoring.features import (  # noqa: E402
    ISOFOREST_FEATURE_COLS,
    LSTM_SEQUENCE_FEATURES,
    compute_lstm_event_features,
    location_country,
    parse_event_time,
)
from app.scoring.iam_service import _get_cached as iam_get_cached  # noqa: E402
from app.scoring.iam_service import _store_cached as iam_store_cached  # noqa: E402
from app.scoring.isoforest_service import update_daily_aggregate  # noqa: E402
from app.scoring.lstm_service import update_lstm_buffer  # noqa: E402
from app.scoring.personal_baseline_service import (  # noqa: E402
    personal_risk_percentile,
    update_personal_baseline,
)
from app.scoring.redis_state import (  # noqa: E402
    ContinuityState,
    IsoDayState,
    LstmState,
    PersonalBaselineState,
    WelfordStat,
    push_recent_event,
)
from app.scoring.schemas import EventoIn, EventoScoreOut  # noqa: E402

JSONL_PATH = REPO_ROOT / "reports" / "score_hibrido" / "regresion_fase7" / "big-maroon-lynx-radiocontroller.jsonl"
N_WARMUP_EVENTS = 3000
N_BENCH = 200


def _resumen(tiempos_ms: list[float]) -> dict[str, float]:
    ordenados = sorted(tiempos_ms)
    p95_idx = max(0, int(len(ordenados) * 0.95) - 1)
    return {
        "n": len(tiempos_ms),
        "mean_ms": statistics.mean(tiempos_ms),
        "p50_ms": statistics.median(tiempos_ms),
        "p95_ms": ordenados[p95_idx],
        "max_ms": max(tiempos_ms),
    }


def cargar_eventos_reales(n: int) -> list[dict]:
    eventos = []
    with open(JSONL_PATH, "r", encoding="utf-8") as f:
        for i, linea in enumerate(f):
            if i >= n:
                break
            eventos.append(json.loads(linea))
    return eventos


def warmup(eventos: list[dict], artifacts):
    """Mismo mecanismo que la sesion 1: reproduce eventos reales en memoria
    para llegar a un feature_dict / LstmState / PersonalBaselineState
    'maduros' y realistas -- no fabricados a mano. Ademas de lo que ya hacia
    la sesion 1, esta vez tambien acumula el PersonalBaselineState (Welford
    real por feature) porque personal_risk_percentile necesita n>=2 por
    feature para devolver un z-score no-None."""
    iso_day = IsoDayState()
    lstm = LstmState()
    continuity = ContinuityState()
    personal = PersonalBaselineState(
        iso={c: WelfordStat() for c in ISOFOREST_FEATURE_COLS},
        lstm={c: WelfordStat() for c in LSTM_SEQUENCE_FEATURES},
    )
    feature_dict: dict = {}
    lstm_feature_dict: dict | None = None
    last_event_date = None

    for event in eventos:
        event_time = parse_event_time(event)
        event_date = event_time.date().isoformat()
        last_event_date = event_date
        country = location_country(event)
        last_time = None if continuity.last_time is None else __import__("datetime").datetime.fromisoformat(continuity.last_time)

        lstm_features = compute_lstm_event_features(
            event_time, event["type"], country,
            last_time, continuity.last_country, continuity.last_type,
            artifacts.type_encoding,
        )
        lstm, _chunk_result = update_lstm_buffer(lstm, lstm_features, artifacts)
        continuity = ContinuityState(last_time=event_time.isoformat(), last_country=country, last_type=event["type"])
        iso_day, feature_dict = update_daily_aggregate(iso_day, event, event_date)

        lfd = None
        if lstm_features.type_encoded is not None:
            lfd = dict(zip(LSTM_SEQUENCE_FEATURES, lstm_features.as_vector()))
            lstm_feature_dict = lfd

        # is_anomaly=False siempre en este warmup: no corremos score_isoforest
        # ni compute_lstm_user_risk aca (ya se midieron en la sesion 1) --
        # asumir "no anomalo" es la mayoria real de eventos y es lo que deja
        # crecer el baseline Welford (la condicion de congelamiento es
        # justamente is_anomaly_iso/is_anomaly_lstm_user).
        personal = update_personal_baseline(personal, feature_dict, lfd, False, False)

    return feature_dict, lstm_feature_dict, personal, last_event_date


def bench(fn, n=N_BENCH) -> list[float]:
    tiempos = []
    for _ in range(n):
        inicio = time.perf_counter()
        fn()
        tiempos.append((time.perf_counter() - inicio) * 1000)
    return tiempos


def evento_real_dict() -> dict:
    return {
        "id": 1,
        "time": "2026-09-09T12:00:00Z",
        "uid": "bench-uid",
        "uidType": "name",
        "type": "file_written",
        "params": {"file": "reporte.docx"},
        "location": {"pais": "AR"},
        "role": None,
        "isLocalIP": True,
    }


def evento_score_out_dict() -> dict:
    return {
        "uid": "bench-uid",
        "risk_score_hibrido": 42.7,
        "nivel_sugerido": "medio",
        "cobertura": "completa",
        "accion_sugerida": "Registrar para revision periodica. Sin alerta activa.",
        "accion_id": "alertar",
        "explicacion": [
            {"feature": "n_events", "z_score": 1.8, "direccion": "por_encima"},
            {"feature": "n_off_hours", "z_score": 1.2, "direccion": "por_encima"},
        ],
        "en_aprendizaje": False,
        "total_events": 3000,
        "umbral_aprendizaje": 20,
        "w_iso_efectivo": 0.6,
        "regla_piso_aplicada": False,
        "personal_baseline_n": 150,
        "motivo": "Score combinado ISO/LSTM.",
        "role": "analista",
        "department": "finanzas",
    }


def main() -> int:
    print("Cargando artifacts...")
    artifacts = load_artifacts()

    print(f"Cargando {N_WARMUP_EVENTS} eventos reales de {JSONL_PATH.name}...")
    eventos = cargar_eventos_reales(N_WARMUP_EVENTS)
    print(f"  {len(eventos)} eventos cargados.")

    print("Warmup: reproduciendo eventos reales en memoria (iso_day/lstm/personal_baseline)...")
    feature_dict, lstm_feature_dict, personal_maduro, event_date = warmup(eventos, artifacts)
    n_welford = personal_maduro.iso[ISOFOREST_FEATURE_COLS[0]].n
    print(f"  personal_baseline n (iso, feature 0): {n_welford}  lstm_feature_dict disponible: {lstm_feature_dict is not None}")

    resultado: dict[str, dict] = {}

    # --- 1. resolver_rol_departamento(): overhead de cache Redis (2 rondas) ---
    # Se mide _get_cached/_store_cached por separado (no resolver_rol_departamento
    # completo) para no re-pagar el costo de provider.resolve() ya medido en la
    # sesion 1 (~1025ms) -- esto aisla exactamente lo que la sesion 1 dejo sin
    # explicar: el overhead ADICIONAL que resolver_rol_departamento() agrega
    # alrededor de esa llamada.
    uid_iam = f"bench-iam-{uuid.uuid4().hex[:8]}"
    print(f"\nBench -- iam_service._get_cached (miss), n={N_BENCH}...")
    resultado["iam_cache_get_miss"] = _resumen(bench(lambda: iam_get_cached(uid_iam)))
    print(f"Bench -- iam_service._store_cached, n={N_BENCH}...")
    resultado["iam_cache_store"] = _resumen(bench(lambda: iam_store_cached(uid_iam, "analista", "finanzas")))

    # --- 2. dedup_service: get_cached_response (miss) + store_response ---
    hash_hex = compute_event_hash(evento_real_dict())
    print(f"Bench -- dedup_service.compute_event_hash, n={N_BENCH}...")
    resultado["dedup_compute_hash"] = _resumen(bench(lambda: compute_event_hash(evento_real_dict())))
    print(f"Bench -- dedup_service.get_cached_response (miss), n={N_BENCH}...")
    resultado["dedup_get_cached_miss"] = _resumen(bench(lambda: get_cached_response(hash_hex)))
    respuesta_real = evento_score_out_dict()
    print(f"Bench -- dedup_service.store_response, n={N_BENCH}...")
    resultado["dedup_store_response"] = _resumen(bench(lambda: store_response(hash_hex, respuesta_real)))

    # --- 3. push_recent_event() (LPUSH+LTRIM+lectura de limite configurado) ---
    uid_push = f"bench-push-{uuid.uuid4().hex[:8]}"
    entry = {
        "timestamp": "2026-09-09T12:00:00Z", "tipo": "file_written",
        "risk_score_hibrido": 42.7, "nivel_sugerido": "medio", "accion_id": "alertar",
        "detalle": "reporte.docx",
    }
    print(f"Bench -- redis_state.push_recent_event (max_len=None, resuelve config), n={N_BENCH}...")
    resultado["push_recent_event"] = _resumen(bench(lambda: push_recent_event(uid_push, entry)))

    # --- 4. Lecturas de config (una ronda Redis c/u) ---
    print(f"Bench -- config_store.get_umbrales, n={N_BENCH}...")
    resultado["config_get_umbrales"] = _resumen(bench(lambda: get_umbrales(artifacts)))
    print(f"Bench -- config_store.get_acciones, n={N_BENCH}...")
    resultado["config_get_acciones"] = _resumen(bench(get_acciones))
    print(f"Bench -- config_store.get_notif_niveles, n={N_BENCH}...")
    resultado["config_get_notif_niveles"] = _resumen(bench(get_notif_niveles))
    print(f"Bench -- config_store.get_umbral_aprendizaje, n={N_BENCH}...")
    resultado["config_get_umbral_aprendizaje"] = _resumen(bench(get_umbral_aprendizaje))

    # --- 5. personal_baseline_service (computo puro, sin Redis) ---
    print(f"Bench -- update_personal_baseline (maduro, no-anomalo), n={N_BENCH}...")
    resultado["personal_baseline_update"] = _resumen(
        bench(lambda: update_personal_baseline(personal_maduro, feature_dict, lstm_feature_dict, False, False))
    )
    print(f"Bench -- personal_risk_percentile (lado iso), n={N_BENCH}...")
    resultado["personal_risk_percentile_iso"] = _resumen(
        bench(lambda: personal_risk_percentile(personal_maduro.iso, ISOFOREST_FEATURE_COLS, feature_dict))
    )
    if lstm_feature_dict is not None:
        print(f"Bench -- personal_risk_percentile (lado lstm), n={N_BENCH}...")
        resultado["personal_risk_percentile_lstm"] = _resumen(
            bench(lambda: personal_risk_percentile(personal_maduro.lstm, LSTM_SEQUENCE_FEATURES, lstm_feature_dict))
        )

    # --- 6. drift_service.check_and_rotate_anchor: 3 caminos ---
    sin_ancla = PersonalBaselineState(iso=dict(personal_maduro.iso), lstm=dict(personal_maduro.lstm))
    print(f"Bench -- drift check_and_rotate_anchor (sin ancla, fija sin comparar), n={N_BENCH}...")
    resultado["drift_sin_ancla"] = _resumen(bench(lambda: check_and_rotate_anchor(sin_ancla, event_date)))

    ancla_reciente = PersonalBaselineState(
        iso=dict(personal_maduro.iso), lstm=dict(personal_maduro.lstm),
        anchor_iso=dict(personal_maduro.iso), anchor_lstm=dict(personal_maduro.lstm), anchor_date=event_date,
    )
    print(f"Bench -- drift check_and_rotate_anchor (ancla reciente, dias<7, no-op), n={N_BENCH}...")
    resultado["drift_no_rotation"] = _resumen(bench(lambda: check_and_rotate_anchor(ancla_reciente, event_date)))

    import datetime as _dt
    fecha_vieja = (_dt.date.fromisoformat(event_date) - _dt.timedelta(days=10)).isoformat()
    ancla_vieja = PersonalBaselineState(
        iso=dict(personal_maduro.iso), lstm=dict(personal_maduro.lstm),
        anchor_iso=dict(personal_maduro.iso), anchor_lstm=dict(personal_maduro.lstm), anchor_date=fecha_vieja,
    )
    print(f"Bench -- drift check_and_rotate_anchor (ancla vieja, rota + compara 16 features), n={N_BENCH}...")
    resultado["drift_rotation_full"] = _resumen(bench(lambda: check_and_rotate_anchor(ancla_vieja, event_date)))

    # --- 7. explicar_features() (XAI) ---
    print(f"Bench -- explainability.explicar_features, n={N_BENCH}...")
    resultado["explicar_features"] = _resumen(bench(lambda: explicar_features(feature_dict, artifacts)))

    # --- 8. Overhead Pydantic (parseo/validacion/serializacion) ---
    evento_dict = evento_real_dict()
    print(f"Bench -- EventoIn(**evento) (parseo+validators), n={N_BENCH}...")
    resultado["pydantic_eventoin_parse"] = _resumen(bench(lambda: EventoIn(**evento_dict)))
    evento_parsed = EventoIn(**evento_dict)
    print(f"Bench -- EventoIn.model_dump(), n={N_BENCH}...")
    resultado["pydantic_eventoin_dump"] = _resumen(bench(evento_parsed.model_dump))
    print(f"Bench -- EventoScoreOut(**result) (construccion+validacion), n={N_BENCH}...")
    resultado["pydantic_eventoscoreout_construct"] = _resumen(bench(lambda: EventoScoreOut(**respuesta_real)))

    # --- 8b. Overhead ASGI/Starlette/FastAPI completo (TestClient in-process,
    # sin socket real) sobre un endpoint STUB que replica el contrato real
    # (mismo EventoIn de entrada, mismo require_agent_key, mismo EventoScoreOut
    # de salida via response_model) pero sin logica de negocio -- aisla lo que
    # la capa ASGI/Starlette/Pydantic-response-validation agrega por encima de
    # los microbenchmarks puros de arriba (routing, dependency injection,
    # jsonable_encoder + serializacion de la respuesta).
    print(f"\nBench -- FastAPI/Starlette overhead completo (TestClient, endpoint stub), n={N_BENCH}...")
    from fastapi import Depends, FastAPI
    from fastapi.testclient import TestClient

    from app.scoring.auth import require_agent_key

    stub_app = FastAPI()

    @stub_app.post("/eventos-stub", response_model=EventoScoreOut, dependencies=[Depends(require_agent_key)])
    def _stub(evento: EventoIn) -> EventoScoreOut:
        return EventoScoreOut(**respuesta_real)

    client = TestClient(stub_app)

    # Variante A: SCORING_ADMIN_KEY configurada + header correcto -- mismo
    # escenario exacto que el ensayo que midio los ~3119ms reales
    # (docs/general/ensayo_pool_hash_chain_20260909.md seteaba
    # SCORING_ADMIN_KEY antes de arrancar uvicorn), rama que compara con
    # hmac.compare_digest y retorna, sin tocar Redis.
    os.environ["SCORING_ADMIN_KEY"] = "bench-admin-key"
    tiempos_http_admin = []
    for _ in range(N_BENCH):
        inicio = time.perf_counter()
        resp = client.post("/eventos-stub", json=evento_dict, headers={"X-API-Key": "bench-admin-key"})
        tiempos_http_admin.append((time.perf_counter() - inicio) * 1000)
    assert resp.status_code == 200, resp.text
    resultado["fastapi_asgi_stub_roundtrip_admin_key"] = _resumen(tiempos_http_admin)
    del os.environ["SCORING_ADMIN_KEY"]

    # Variante B: sin ninguna key configurada (fail-open) -- rama que SI hace
    # un SCAN a Redis (auth.agent_key_configurada()) antes de dejar pasar.
    # No es el escenario del ensayo de los ~3119ms (que tenia ADMIN_KEY
    # seteada), pero es el modo en que corre esta sesion de ensayos si no se
    # exporta nada -- se mide aparte para no confundir ambas ramas.
    tiempos_http_failopen = []
    for _ in range(N_BENCH):
        inicio = time.perf_counter()
        resp = client.post("/eventos-stub", json=evento_dict)
        tiempos_http_failopen.append((time.perf_counter() - inicio) * 1000)
    assert resp.status_code == 200, resp.text
    resultado["fastapi_asgi_stub_roundtrip_fail_open_scan"] = _resumen(tiempos_http_failopen)

    print("\n--- Resultados (ms) ---")
    for nombre, r in resultado.items():
        print(f"{nombre}: {r}")

    out_dir = os.getenv("ENSAYO_OUT_DIR", ".")
    out_path = os.path.join(out_dir, "ensayo_latencia_componentes_pipeline_2_resultado.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(resultado, f, indent=2)
    print(f"\nResultado guardado en {os.path.abspath(out_path)}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
