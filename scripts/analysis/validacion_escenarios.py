"""Validacion acotada por escenarios inyectados (PFI 75).

Reproduce el historial real de N uids (seed fija) por POST /eventos in-process,
mide la tasa de alertas en dias de test SIN inyeccion, y luego inyecta 4
escenarios sinteticos (E1..E4) sobre una copia del estado al final del historial.
NO es una metrica de precision global: ver validacion_escenarios_pfi75.md.

    .venv/Scripts/python scripts/analysis/validacion_escenarios.py [--n-uids 15] [--seed 42]
"""
from __future__ import annotations

import os

# Antes de importar la app: todo local, nada externo, sin auth (TestClient no manda header).
for _k, _v in {
    "SCORING_FAKE_REDIS": "1", "SCORING_DISABLE_TIME_WINDOW": "1", "SCORING_DISABLE_SCHEDULER": "1",
    "IAM_PROVIDER": "none", "SUPABASE_DB_URL": "", "SCORING_API_KEY": "", "SCORING_ADMIN_KEY": "",
    "SCORING_AGENT_KEY": "", "SMTP_HOST": "", "GEMINI_API_KEY": "",
}.items():
    os.environ[_k] = _v

import argparse  # noqa: E402
import copy  # noqa: E402
import glob  # noqa: E402
import json  # noqa: E402
import pickle  # noqa: E402
import platform  # noqa: E402
import random  # noqa: E402
import statistics  # noqa: E402
import sys  # noqa: E402
import time  # noqa: E402
from datetime import timedelta  # noqa: E402
from pathlib import Path  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "api"))

from fastapi.testclient import TestClient  # noqa: E402

# tensorflow (via app.scoring.main) debe cargarse antes que pandas en Windows.
from app.scoring.main import app  # noqa: E402
from app.scoring.artifacts import get_artifacts  # noqa: E402
from app.scoring.config_store import get_umbrales  # noqa: E402
from app.scoring.features import ISOFOREST_FEATURE_COLS, LSTM_SEQUENCE_FEATURES  # noqa: E402
from app.scoring.redis_state import get_redis_client, reset_state  # noqa: E402

import pandas as pd  # noqa: E402

TEST_DESDE = "2021-08-02"
OUT_DEFAULT = REPO / "reports" / "validacion_escenarios"
ESCENARIOS = ["E1_exfiltracion", "E2_fuera_de_horario", "E3_cambio_pais", "E4_combinado"]
TYPE_ENC = pickle.load(open(REPO / "data" / "feature" / "type_encoding.pkl", "rb"))
ISO_F, LSTM_F = set(ISOFOREST_FEATURE_COLS), set(LSTM_SEQUENCE_FEATURES)


# ---------- datos ----------
def seleccionar_uids(n: int, seed: int) -> tuple[list[str], pd.DataFrame]:
    t = pd.read_parquet(REPO / "scripts/models/isoforest_test_results.parquet")
    t["date"] = pd.to_datetime(t["date"])
    t = t[t["date"] >= TEST_DESDE]
    files = sorted(glob.glob(str(REPO / "data/processed/clean_valid_*.parquet")))
    cols = ["uid", "time", "type", "id", "uidType", "role", "isLocalIP", "location_country", "params_json"]
    df = pd.concat([pd.read_parquet(f, columns=cols) for f in files], ignore_index=True)
    df = df[df["uid"].isin(set(t["uid"]))]
    g = df.groupby("uid").size().rename("n").to_frame().join(t.groupby("uid").size().rename("dias_test"))
    cand = sorted(g[(g.n >= 50) & (g.n <= 4000) & (g.dias_test >= 5)].index)
    elegidos = sorted(random.Random(seed).sample(cand, min(n, len(cand))))
    df = df[df["uid"].isin(elegidos)].sort_values(["uid", "time", "id"], kind="mergesort")
    print(f"candidatos={len(cand)} elegidos={len(elegidos)} eventos={len(df)}")
    return elegidos, df


def fila_a_evento(r) -> dict:
    return {
        "id": int(r.id), "time": r.time.strftime("%Y-%m-%dT%H:%M:%SZ"), "uid": r.uid,
        "uidType": r.uidType, "type": r.type, "params": json.loads(r.params_json or "{}"),
        "location": {"countryCode": r.location_country}, "role": None,
        "isLocalIP": None if pd.isna(r.isLocalIP) else bool(r.isLocalIP),
    }


def evento_inyectado(base: dict, id_: int, ts, tipo: str, country: str, params=None) -> dict:
    assert tipo in TYPE_ENC, f"tipo fuera del vocabulario: {tipo}"
    return {**base, "id": id_, "time": ts.strftime("%Y-%m-%dT%H:%M:%SZ"), "type": tipo,
            "params": params if params is not None else {"path": f"/inj/{id_}"},
            "location": {"countryCode": country}}


# ---------- estado ----------
def snapshot():
    r = get_redis_client()
    return copy.deepcopy((r._store, r._lists))


def restore(snap) -> None:
    r = get_redis_client()
    r._store, r._lists = copy.deepcopy(snap)


# ---------- escenarios ----------
def construir(esc: str, hist: list[dict], rng: random.Random):
    """Devuelve (eventos_inyectados, descripcion). Dia de inyeccion = ultimo dia + 1."""
    last = pd.Timestamp(hist[-1]["time"])
    dia = (last + timedelta(days=1)).normalize()
    base = {k: hist[-1][k] for k in ("uid", "uidType", "role", "isLocalIP")}
    next_id = max(e["id"] for e in hist) + 1
    pais_hab = hist[-1]["location"]["countryCode"]
    pais_otro = "AT" if pais_hab != "AT" else "BR"
    out = []
    if esc in ("E1_exfiltracion", "E4_combinado"):
        n = rng.randint(30, 60)
        inicio = dia + timedelta(hours=14 if esc == "E1_exfiltracion" else 3)
        pais = pais_hab if esc == "E1_exfiltracion" else pais_otro
        for i in range(n):  # 1 evento / 5 s, solo file_created / file_written
            out.append(evento_inyectado(base, next_id + i, inicio + timedelta(seconds=5 * i),
                                        "file_created" if i % 2 == 0 else "file_written", pais))
        return out, f"{n} file_created/file_written cada 5s desde {inicio:%H:%M}Z pais={pais}"
    # E2/E3: actividad normal del usuario (ultimo dia de actividad, hasta 40 eventos)
    d_ult = last.normalize()
    act = [e for e in hist if pd.Timestamp(e["time"]).normalize() == d_ult]
    act = (act if len(act) >= 10 else hist[-40:])[:40]
    for i, e in enumerate(act):
        ts0 = pd.Timestamp(e["time"])
        if esc == "E2_fuera_de_horario":  # 02:00-05:00 UTC, espaciado uniforme
            ts = dia + timedelta(hours=2, seconds=int(i * 3 * 3600 / len(act)))
            country = e["location"]["countryCode"]
        else:  # E3: misma hora del dia, otro pais
            ts = dia + (ts0 - ts0.normalize())
            country = pais_otro
        out.append({**e, "id": next_id + i, "time": ts.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "location": {"countryCode": country}})
    out.sort(key=lambda e: e["time"])
    return out, f"{len(out)} eventos reales reubicados ({esc})"


# ---------- medicion ----------
def modelo_explicador(expl) -> str:
    fs = {x["feature"] for x in (expl or [])}
    if not fs:
        return "sin_explicacion"
    a, b = bool(fs & ISO_F), bool(fs & LSTM_F)
    return "iso+lstm" if a and b else "iso" if a else "lstm" if b else "otra"


def top3(expl) -> str:
    return "; ".join(f"{x['feature']}({x['z_score']:+.1f})" for x in (expl or [])[:3])


def correr(client, eventos):
    out = []
    for e in eventos:
        r = client.post("/eventos", json=e)
        r.raise_for_status()
        out.append(r.json())
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n-uids", type=int, default=15)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out-dir", default=str(OUT_DEFAULT))
    a = ap.parse_args()
    out_dir = Path(a.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    uids, df = seleccionar_uids(a.n_uids, a.seed)
    with TestClient(app) as client:
        um = get_umbrales(get_artifacts())
        orden = [n for n, _ in sorted(um.items(), key=lambda kv: kv[1][0])]
        rank = {n: i for i, n in enumerate(orden)}
        r_alto, r_crit = rank["alto"], rank["critico"]
        print("niveles:", orden)
        manifiesto, resultados, dias_normal = [], [], []
        t0 = time.time()
        for u_i, uid in enumerate(uids):
            reset_state(uid)
            hist = [fila_a_evento(r) for r in df[df.uid == uid].itertuples()]
            resp = correr(client, hist)
            por_dia: dict[str, dict] = {}
            for e, rr in zip(hist, resp):  # ultimo valor del dia = dia cerrado
                por_dia[e["time"][:10]] = rr
            for d, rr in por_dia.items():
                if d >= TEST_DESDE:
                    dias_normal.append({"uid": uid, "date": d, "nivel": rr["nivel_sugerido"],
                                        "cobertura": rr["cobertura"], "en_aprendizaje": rr["en_aprendizaje"],
                                        "rank": rank.get(rr["nivel_sugerido"], -1)})
            previo = resp[-1]
            r_prev = rank.get(previo["nivel_sugerido"], -1)
            snap = snapshot()
            antes = json.dumps(sorted(get_redis_client()._store.items()))
            for esc in ESCENARIOS:
                rng = random.Random(f"{a.seed}-{uid}-{esc}")
                inj, desc = construir(esc, hist, rng)
                assert all(e["type"] in TYPE_ENC for e in inj)
                resp_i = correr(client, inj)
                ranks = [rank.get(r["nivel_sugerido"], -1) for r in resp_i]
                i_alto = next((i for i, k in enumerate(ranks) if k >= r_alto), None)
                i_crit = next((i for i, k in enumerate(ranks) if k >= r_crit), None)
                k = i_alto if i_alto is not None else max(range(len(resp_i)), key=lambda i: (resp_i[i]["risk_score_hibrido"] or -1))
                ref = resp_i[k]
                manifiesto.append({"uid": uid, "escenario": esc, "eventos_inyectados": len(inj),
                                   "timestamp_inicio": inj[0]["time"],
                                   "pais": inj[0]["location"]["countryCode"], "descripcion": desc})
                resultados.append({
                    "uid": uid, "escenario": esc, "eventos_inyectados": len(inj),
                    "nivel_previo": previo["nivel_sugerido"], "score_previo": previo["risk_score_hibrido"],
                    # atribuible = cruza a >=alto estando ANTES por debajo (descarta arrastre del historial)
                    "atribuible_alto": i_alto is not None and r_prev < r_alto,
                    "atribuible_critico": i_crit is not None and r_prev < r_crit,
                    "detectado_alto": i_alto is not None, "detectado_critico": i_crit is not None,
                    "eventos_hasta_alto": None if i_alto is None else i_alto + 1,
                    "eventos_hasta_critico": None if i_crit is None else i_crit + 1,
                    "nivel_max": orden[max(ranks)] if max(ranks) >= 0 else None,
                    "score_max": max((r["risk_score_hibrido"] or 0) for r in resp_i),
                    "cobertura": ref["cobertura"], "en_aprendizaje": ref["en_aprendizaje"],
                    "regla_piso": ref.get("regla_piso_aplicada"), "w_iso": ref.get("w_iso_efectivo"),
                    "modelo_explicador": modelo_explicador(ref["explicacion"]),
                    "top_features": top3(ref["explicacion"]),
                })
                restore(snap)
                assert json.dumps(sorted(get_redis_client()._store.items())) == antes, "restore no idempotente"
            print(f"[{u_i + 1}/{len(uids)}] {uid} eventos={len(hist)} t={time.time() - t0:.0f}s", flush=True)

    pd.DataFrame(manifiesto).to_csv(out_dir / "manifiesto.csv", index=False)
    res = pd.DataFrame(resultados)
    base = pd.DataFrame(dias_normal)
    res.to_csv(out_dir / "resultados.csv", index=False)
    base.to_csv(out_dir / "dias_normales.csv", index=False)

    tasa = lambda d, r: float((d["rank"] >= r).mean()) if len(d) else float("nan")  # noqa: E731
    t_alto, t_crit = tasa(base, r_alto), tasa(base, r_crit)
    fila = lambda esc, g: {  # noqa: E731
        "escenario": esc, "uids": len(g), "detectados_alto": int(g.detectado_alto.sum()),
        "detectados_critico": int(g.detectado_critico.sum()),
        "previo_ya_alto": int((g.nivel_previo.isin(["alto", "critico"])).sum()),
        "atribuibles_alto": int(g.atribuible_alto.sum()), "atribuibles_critico": int(g.atribuible_critico.sum()),
        "mediana_eventos_hasta_alto_atribuible": g[g.atribuible_alto].eventos_hasta_alto.median(),
        "mediana_eventos_hasta_alto": g.eventos_hasta_alto.median(),
        "tasa_base_alto_o_critico": round(t_alto, 4)}
    resumen = pd.DataFrame([fila(e, g) for e, g in res.groupby("escenario")])
    resumen.to_csv(out_dir / "resumen.csv", index=False)
    print("\n=== condiciones ===", platform.platform(), "py", platform.python_version())
    print(f"uid-dias normales test: {len(base)}  >=alto: {t_alto:.4f}  >=critico: {t_crit:.4f}")
    print(resumen.to_string(index=False))


if __name__ == "__main__":
    main()
