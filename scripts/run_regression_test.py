"""Regresion del puntaje (Fase 7): reproduce por POST /eventos el historial real de tres usuarios
y compara, por usuario-dia cerrado, el risk_score_hibrido y el nivel contra la simulacion fuera de
linea del mismo camino (scripts/benchmark/puntuar.py, la que da las metricas del benchmark).

    python scripts/run_regression_test.py                 # camino por defecto (IF + novedad)
    python scripts/run_regression_test.py --camino lstm   # version 1 (IF + autoencoder LSTM)

Correr con SCORING_API_KEY y SCORING_ADMIN_KEY vacias (TestClient no manda X-API-Key; con keys
reales el primer POST da 403), p. ej. en bash: SCORING_API_KEY= SCORING_ADMIN_KEY= python ...
Requiere los artefactos de modelo y los eventos de reports/score_hibrido/regresion_fase7/
(scripts/extract_user_events.py). Redis en memoria (SCORING_FAKE_REDIS=1).

Que compara:
- Online: cada evento por la API, los tres usuarios intercalados en orden de tiempo (como en
  produccion, porque el cuantil de novedad es poblacional); el ultimo evento de cada dia es el dia
  cerrado.
- Offline: puntuar.py sobre los mismos eventos, por dia cerrado: agregado, ISO (calibrado con
  historia en el camino iso), LSTM con la media acumulada de chunks (camino lstm), decaimiento y
  novedad con el servicio real. Antes el oraculo era el CSV de Fase 6 del 02/09: otros artefactos y
  los eventos de digital-harlequin duplicados en clean_valid_*, de ahi las 6 diferencias.
- Mismos eventos que ve la API: se descartan los duplicados de contenido que dedup_service no
  procesa (44 en structural-teal, 422 en big-maroon).
- La linea base personal se apaga (W_PERSONAL_MAX=0) porque puntuar.py no la reproduce.

Criterio (fijado antes de correr): 0 diferencias de nivel y
|delta puntaje| <= TOLERANCIA[camino] en todos los usuario-dias.
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("--camino", choices=["iso", "lstm"], default="iso")
ap.add_argument("--salida", type=Path, default=None, help="CSV por usuario-dia (default: reports/regresion/)")
ARGS = ap.parse_args()

os.environ.setdefault("SCORING_FAKE_REDIS", "1")
os.environ.setdefault("SCORING_DISABLE_TIME_WINDOW", "1")
os.environ["SCORING_TERCER_MODELO"] = "" if ARGS.camino == "iso" else "lstm"

REPO_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_DIR / "api"))
sys.path.insert(0, str(REPO_DIR / "scripts" / "benchmark"))

# puntuar importa artifacts (y tensorflow en el camino lstm) antes que pandas: orden obligatorio en Windows.
import puntuar  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.scoring import (  # noqa: E402
    exposicion_service, hybrid_service, linea_base_service, markov_service, novedad_service, ubicacion_service,
)
from app.scoring.dedup_service import compute_event_hash  # noqa: E402
from app.scoring.features import feature_set_de  # noqa: E402
from app.scoring.main import app  # noqa: E402
from app.scoring.redis_state import get_redis_client  # noqa: E402

import pandas as pd  # noqa: E402

EVENTS_DIR = REPO_DIR / "reports" / "score_hibrido" / "regresion_fase7"
USUARIOS = [
    "digital-harlequin-possum-procuratorfiscal",  # puntual, 24 eventos, todo cobertura parcial
    "structural-teal-starfish-homeeconomist",  # sostenido, 8259 eventos
    "big-maroon-lynx-radiocontroller",  # serie larga, 59249 eventos, 5 anios
]
TOLERANCIA = {"iso": 0.5, "lstm": 0.05}
PROGRESS_EVERY = 5000


def cargar_eventos() -> list[dict]:
    """Eventos de los tres usuarios en orden (time, uid, id), sin los duplicados de contenido."""
    eventos, vistos = [], set()
    for uid in USUARIOS:
        with open(EVENTS_DIR / f"{uid}.jsonl", encoding="utf-8") as f:
            for linea in f:
                e = json.loads(linea)
                h = compute_event_hash(e)
                if h not in vistos:
                    vistos.add(h)
                    eventos.append(e)
    return sorted(eventos, key=lambda e: (e["time"], e["uid"], e["id"]))


def oraculo(eventos: list[dict]) -> pd.DataFrame:
    a = puntuar.cargar_artefactos(REPO_DIR)
    puntuar.FS, puntuar.TZ = feature_set_de(a.config), a.config.get("zona_horaria_datos")
    ev = pd.DataFrame(eventos)
    ev["location_country"] = [(l or {}).get("countryCode", "unknown") for l in ev["location"]]
    ev["params_json"] = [json.dumps(p or {}) for p in ev["params"]]
    ev["time"] = pd.to_datetime(ev["time"], utc=True)
    ev = puntuar.preparar(ev)
    dias, chunks = [], []
    for uid, g in ev.groupby("uid", sort=True):
        dias += [{"uid": uid, **r} for r in puntuar.agregados_diarios(g)]
        if ARGS.camino == "lstm":
            flujo, ch = puntuar.FlujoLstm(a.type_encoding), []
            for t, tipo, pais in zip(g["time_py"], g["type"], g["location_country"]):
                flujo.evento(t, tipo, pais, False, ch)
            chunks += [(uid, c[0].isoformat(), c[1]) for c in ch]
    df = puntuar.puntuar_iso(pd.DataFrame(dias), a)
    if ARGS.camino == "lstm":
        err = puntuar.errores_chunks([c[2] for c in chunks], a)
        ch = pd.DataFrame({"uid": [c[0] for c in chunks], "fin": [c[1] for c in chunks], "err": err})
        df["chunks_cum"], df["risk_lstm"] = 0, float("nan")
        for uid, idx in df.groupby("uid").groups.items():
            g = ch[ch["uid"] == uid]
            if len(g):
                n, r = puntuar.lstm_por_dia(list(df.loc[idx, "date"]), list(g["fin"]), g["err"].to_numpy(), a)
                df.loc[idx, "chunks_cum"], df.loc[idx, "risk_lstm"] = n, r
        df = puntuar.hibrido(df, a)
    else:
        nudos = markov_service.cargar_nudos_iso(REPO_DIR / "models" / "score_hibrido" / "iso_calibracion.json")
        df = puntuar.hibrido_iso(df, a, nudos)
    df["hibrido_decay"] = float("nan")
    for _, idx in df.groupby("uid").groups.items():
        df.loc[idx, "hibrido_decay"] = puntuar.decay(df.loc[idx, "date"], df.loc[idx, "hibrido"], a.config["vida_media_dias"])
    df["nivel_decay"] = puntuar.niveles(df, "hibrido_decay", a)
    if novedad_service.novedad_al_nivel():
        alertas = puntuar.novedad_alertas(ev)
        df["novedad"] = [(u, d) in alertas for u, d in zip(df["uid"], df["date"])]
        df["nivel_decay"] = df["nivel_decay"].where(~df["novedad"] | df["nivel_decay"].isin(["alto", "critico"]), "alto")
    if linea_base_service.puerta_activa():
        df = puntuar.aplicar_puerta(df, ev, a.config)
    if exposicion_service.detector_exposicion():
        umbrales = {k: tuple(v) for k, v in a.config["umbrales"].items()}
        ex = puntuar.exposicion_eventos(ev.sort_values(["uid", "time", "id"], kind="mergesort"))
        df["nivel_decay"] = [ubicacion_service.aplicar_piso(n, exposicion_service.NIVEL, umbrales) if (u, d) in ex else n
                             for u, d, n in zip(df["uid"], df["date"], df["nivel_decay"])]
    get_redis_client().delete(novedad_service.NOVEDAD_KEY)  # el replay arranca con el cuantil vacio
    return df[["uid", "date", "hibrido_decay", "nivel_decay"]]


def replay(client: TestClient, eventos: list[dict]) -> pd.DataFrame:
    filas, t0 = {}, time.monotonic()
    for i, e in enumerate(eventos, start=1):
        r = client.post("/eventos", json=e)
        r.raise_for_status()
        d = r.json()
        filas[(e["uid"], e["time"][:10])] = (d["risk_score_hibrido"], d["nivel_sugerido"], d["cobertura"])
        if i % PROGRESS_EVERY == 0 or i == len(eventos):
            s = time.monotonic() - t0
            print(f"    ... evento {i}/{len(eventos)} ({s:.0f}s, {s / i * 1000:.1f} ms/evento)", flush=True)
    return pd.DataFrame([(u, f, *v) for (u, f), v in filas.items()],
                        columns=["uid", "date", "risk_score_hibrido", "nivel_sugerido", "cobertura"])


def main() -> None:
    t0 = time.monotonic()
    eventos = cargar_eventos()
    print(f"camino={ARGS.camino}: {len(eventos)} eventos de {len(USUARIOS)} usuarios", flush=True)
    esperado = oraculo(eventos)
    print(f"oraculo offline: {len(esperado)} usuario-dias ({time.monotonic() - t0:.0f}s)", flush=True)
    hybrid_service.W_PERSONAL_MAX = 0.0
    with TestClient(app) as client:
        actual = replay(client, eventos)
    m = esperado.merge(actual, on=["uid", "date"], how="outer", indicator=True)
    m["delta"] = (m["risk_score_hibrido"] - m["hibrido_decay"]).abs()
    tol = TOLERANCIA[ARGS.camino]
    m["falla"] = (m["_merge"] != "both") | ~(m["delta"] <= tol) | (m["nivel_sugerido"] != m["nivel_decay"])  # NaN falla
    salida = ARGS.salida or REPO_DIR / "reports" / "regresion" / f"regresion_{ARGS.camino}.csv"
    salida.parent.mkdir(parents=True, exist_ok=True)
    m.drop(columns="_merge").to_csv(salida, index=False)
    resumen = {
        "camino": ARGS.camino, "eventos": len(eventos), "usuario_dias": len(m), "tolerancia": tol,
        "max_delta": round(float(m["delta"].max()), 6), "diferencias_nivel": int((m["nivel_sugerido"] != m["nivel_decay"]).sum()),
        "fallas": int(m["falla"].sum()), "por_usuario": m.groupby("uid").size().to_dict(),
        "segundos": round(time.monotonic() - t0),
    }
    salida.with_suffix(".json").write_text(json.dumps(resumen, indent=1), encoding="utf-8")
    print(json.dumps(resumen, indent=1))
    for _, f in m[m["falla"]].head(20).iterrows():
        print(f"[FALLA] {f.uid} {f.date}: esperado={f.hibrido_decay:.6f}/{f.nivel_decay} "
              f"actual={f.risk_score_hibrido:.6f}/{f.nivel_sugerido} delta={f.delta:.6f}")
    if resumen["fallas"]:
        sys.exit(1)
    print(f"Regresion OK ({ARGS.camino}): 0 diferencias de nivel, max |delta| {resumen['max_delta']} <= {tol}")


if __name__ == "__main__":
    main()
