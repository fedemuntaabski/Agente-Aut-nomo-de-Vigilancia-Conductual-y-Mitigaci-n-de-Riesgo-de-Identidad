"""Benchmark de deteccion, paso 2: puntua offline la poblacion original y los mundos
generados por generar_escenarios.py, a la granularidad nativa de cada modelo.

Reusa las funciones de produccion para no meter skew nuevo:
- features.DailyAggregateAccumulator (agregado usuario-dia, dia cerrado) y
  features.compute_lstm_event_features (+ la regla de lstm_service: un tipo fuera
  del vocabulario no entra al buffer pero si actualiza la continuidad);
- score_isoforest / _score_chunk vectorizados con los mismos llamados
  (scaler.transform, decision_function/predict, _score_common.to_risk_percentile,
  _audit_common.reconstruction_error); se verifica igualdad contra los servicios
  sobre una muestra;
- risk LSTM por usuario = percentil de la media ACUMULADA de chunks cerrados hasta
  el fin del dia (compute_lstm_user_risk), no la media total con futuro;
- hibrido "core": combine_weighted_average si hay >=1 chunk, ISO si no;
  assign_nivel_con_piso con umbrales y piso de config_score_hibrido.json;
  variante "decay": apply_temporal_decay sobre la serie diaria (= ancla de produccion
  en el ultimo evento del dia). El blend personal NO se reproduce (requiere replay
  evento a evento; ver el doc del benchmark).

    python scripts/benchmark/puntuar.py --run base [--artifacts-dir RAIZ] [--tag vigente]

--artifacts-dir: raiz con el mismo layout que el repo (scripts/models/,
data/feature/, models/score_hibrido/) para evaluar modelos candidatos sin tocar los
vigentes. Salidas: data/benchmark/<run>/scores_<tag>.parquet y secuencias_<tag>.parquet.

Feature set: el que diga `feature_set` en el config_score_hibrido.json de esa raiz
(sin la clave = v1); en v2 la hora local sale de `zona_horaria_datos`.
Run ampliado: solo se puntuan los mundos y se reportan las victimas DEV; HOLDOUT
requiere --holdout explicito.
"""
from __future__ import annotations

import os

for _k, _v in {"SCORING_FAKE_REDIS": "1", "SUPABASE_DB_URL": "", "SMTP_HOST": "", "IAM_PROVIDER": "none",
               "SCORING_DISABLE_SCHEDULER": "1"}.items():
    os.environ[_k] = _v

import argparse  # noqa: E402
import glob  # noqa: E402
import json  # noqa: E402
import pickle  # noqa: E402
import sys  # noqa: E402
import time  # noqa: E402
from bisect import bisect_left  # noqa: E402
from pathlib import Path  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "api"))

# artifacts importa tensorflow: tiene que ir antes que pandas (Windows).
from app.scoring import artifacts as art_mod  # noqa: E402
from app.scoring.artifacts import ARTIFACT_PATHS, Artifacts, audit_common, score_common  # noqa: E402
from app.scoring.features import (  # noqa: E402
    LSTM_SEQUENCE_FEATURES, DailyAggregateAccumulator, columnas, compute_lstm_event_features, feature_set_de,
)
from app.scoring.isoforest_service import score_isoforest  # noqa: E402
from app.scoring.lstm_service import LSTM_USER_PERCENTIL_PISO, SEQUENCE_LENGTH, _score_chunk  # noqa: E402
from app.scoring.paths import REPO_ROOT  # noqa: E402

import integridad_artefactos as integridad  # noqa: E402  (hermano; sys.path[0] = scripts/benchmark)
import joblib  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from tensorflow.keras.models import load_model  # noqa: E402

CORTE = pd.Timestamp("2021-08-03", tz="UTC")  # 1er dia de test: Fase4 entrena con date <= p80 (2021-08-02)
# --neutralizar-pais (candidato D1, scripts/benchmark/candidatos.py): la ubicacion no entra a los modelos.
NEUTRAL = False
IDX_COUNTRY_CHANGED = LSTM_SEQUENCE_FEATURES.index("country_changed")
FS = "v1"  # feature set de los artefactos cargados (main)
TZ: str | None = None  # zona horaria de los datos (v2)


def cargar_artefactos(raiz: Path) -> Artifacts:
    p = {k: raiz / v.relative_to(REPO_ROOT) for k, v in ARTIFACT_PATHS.items()}

    def pk(k):
        with open(p[k], "rb") as f:
            return pickle.load(f)

    ae = load_model(p["lstm_autoencoder"])
    return Artifacts(
        isolation_forest=joblib.load(p["isolation_forest"]), scaler_isoforest=pk("scaler_isoforest"),
        lstm_autoencoder=ae, lstm_get_target=audit_common.build_get_target(ae), scaler_lstm=pk("scaler_lstm"),
        type_encoding=pk("type_encoding"), lstm_threshold=float(pk("lstm_threshold")),
        config=json.loads(p["config_score_hibrido"].read_text(encoding="utf-8")),
        iso_train_reference=pk("iso_train_reference"),
        lstm_user_mean_error_train_reference=pk("lstm_user_mean_error_train_reference"),
    )


# ---------- features (funciones de produccion, evento a evento) ----------
class FlujoLstm:
    """Buffer LSTM + continuidad de un uid, igual que hybrid_service/_mutate +
    lstm_service.update_lstm_buffer, pero devolviendo los chunks sin inferir."""

    def __init__(self, type_encoding):
        self.te = type_encoding
        self.buffer: list[list[float]] = []
        self.mod_en_buffer = False
        self.last = (None, None, None)  # time, country, type

    def copia(self) -> "FlujoLstm":
        c = FlujoLstm(self.te)
        c.buffer, c.mod_en_buffer, c.last = list(self.buffer), self.mod_en_buffer, self.last
        return c

    def evento(self, t, tipo, pais, modificado, chunks: list) -> None:
        f = compute_lstm_event_features(t, tipo, pais, *self.last, self.te, FS)
        self.last = (t, pais, tipo)
        if f.type_encoded is None:
            return
        v = f.as_vector(FS)
        if NEUTRAL:
            v[IDX_COUNTRY_CHANGED] = 0.0  # escalado por scaler_lstm = valor de "sin cambio"
        self.buffer.append(v)
        self.mod_en_buffer |= bool(modificado)
        if len(self.buffer) == SEQUENCE_LENGTH:
            chunks.append((t, np.array(self.buffer, dtype=float), self.mod_en_buffer))
            self.buffer, self.mod_en_buffer = [], False


def _fila_dia(acc: DailyAggregateAccumulator) -> dict:
    f = {"date": acc.date, **acc.as_feature_dict(FS),
         "paises": ",".join(sorted(p for p in acc.distinct_countries if p and p != "unknown"))}
    if NEUTRAL:
        f["n_distinct_countries"] = 1.0  # valor de "un solo pais"
    return f


def agregados_diarios(ev: pd.DataFrame) -> list[dict]:
    """Un DailyAggregateAccumulator por dia UTC (dia cerrado). `paises` = paises
    conocidos (no 'unknown') del dia, para la regla de pais nuevo de D1."""
    filas, acc = [], None
    for s, tipo, pais in zip(ev["time_str"], ev["type"], ev["location_country"]):
        d = s[:10]
        if acc is None or acc.date != d:
            if acc is not None:
                filas.append(_fila_dia(acc))
            acc = DailyAggregateAccumulator(date=d)
        acc.add_event({"time": s, "type": tipo, "location": {"countryCode": pais}}, FS, TZ)
    if acc is not None:
        filas.append(_fila_dia(acc))
    return filas


def preparar(ev: pd.DataFrame) -> pd.DataFrame:
    ev = ev.copy()
    ev["time_str"] = ev["time"].dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    ev["time_py"] = ev["time"].dt.floor("s").dt.to_pydatetime()
    return ev


# ---------- scoring vectorizado ----------
def puntuar_iso(dias: pd.DataFrame, a: Artifacts) -> pd.DataFrame:
    x = a.scaler_isoforest.transform(dias[columnas(FS)[0]].to_numpy())
    raw = a.isolation_forest.decision_function(x)
    dias["decision_function_raw"] = raw
    dias["anom_iso"] = a.isolation_forest.predict(x) == -1
    dias["risk_iso"] = score_common.to_risk_percentile(raw, a.iso_train_reference, higher_is_riskier=False)
    return dias


def errores_chunks(arrays: list[np.ndarray], a: Artifacts) -> np.ndarray:
    if not arrays:
        return np.array([])
    raw = np.stack(arrays)  # (n, 50, n_features del set)
    n = raw.shape[0]
    scaled = a.scaler_lstm.transform(raw.reshape(-1, raw.shape[2])).reshape(raw.shape)
    x_type = np.round(raw[:, :, 0]).astype(int)
    return audit_common.reconstruction_error(a.lstm_autoencoder, a.lstm_get_target, x_type, scaled[:, :, 1:]).reshape(n)


def lstm_por_dia(fechas: list[str], fin_chunks: list[str], errores: np.ndarray, a: Artifacts):
    """Para cada fecha: chunks cerrados hasta fin del dia y percentil de su media."""
    orden = np.argsort(fin_chunks, kind="stable")
    fin = [fin_chunks[i] for i in orden]
    cums = np.concatenate([[0.0], np.cumsum(errores[orden])])
    n = np.array([bisect_left(fin, f + "~") for f in fechas])  # '~' > cualquier hora
    media = np.where(n > 0, cums[n] / np.maximum(n, 1), np.nan)
    risk = np.full(len(fechas), np.nan)
    ok = n > 0
    if ok.any():
        risk[ok] = score_common.to_risk_percentile(media[ok], a.lstm_user_mean_error_train_reference, True)
    return n, risk


def hibrido(df: pd.DataFrame, a: Artifacts) -> pd.DataFrame:
    cfg = a.config
    umbrales = {k: tuple(v) for k, v in cfg["umbrales"].items()}
    piso = cfg["regla_piso"]["nivel_minimo"]
    completa = df["chunks_cum"] >= 1
    df["anom_lstm"] = completa & (df["risk_lstm"] > LSTM_USER_PERCENTIL_PISO)
    df["hibrido"] = np.where(completa, score_common.combine_weighted_average(
        df["risk_iso"], df["risk_lstm"].fillna(0), cfg["w_iso"]), df["risk_iso"])
    df["nivel"] = [score_common.assign_nivel_con_piso(s, i, l, umbrales, piso)
                   for s, i, l in zip(df["hibrido"], df["anom_iso"], df["anom_lstm"])]
    return df


def decay(fechas, scores, vida, ancla=None) -> np.ndarray:
    if ancla is not None:
        return score_common.apply_temporal_decay([ancla[0], *fechas], [ancla[1], *scores], vida)[1:]
    return score_common.apply_temporal_decay(list(fechas), list(scores), vida)


def niveles(df, col_score, a):
    umbrales = {k: tuple(v) for k, v in a.config["umbrales"].items()}
    piso = a.config["regla_piso"]["nivel_minimo"]
    return [score_common.assign_nivel_con_piso(s, i, l, umbrales, piso)
            for s, i, l in zip(df[col_score], df["anom_iso"], df["anom_lstm"])]


def chequeo_offline(raiz: Path, orig: pd.DataFrame, ch_o: pd.DataFrame) -> None:
    """Compara contra las salidas offline del mismo set de artefactos, si existen:
    decision_function por usuario-dia (Fase6 isoforest_risk_full) y error por
    secuencia de los usuarios de test LSTM (Fase5 lstm_test_results, en orden)."""
    iso_p = raiz / "data/processed/score_hibrido/isoforest_risk_full.parquet"
    if iso_p.exists():
        ref = pd.read_parquet(iso_p, columns=["uid", "date", "decision_function_raw"]).astype({"date": str})
        j = orig.merge(ref, on=["uid", "date"], suffixes=("", "_off"))
        d = (j["decision_function_raw"] - j["decision_function_raw_off"]).abs()
        print(f"chequeo ISO vs Fase6: {len(j)}/{len(orig)} dias cruzados, max|diff| decision_function={d.max():.2e}")
    lstm_p = raiz / "scripts/models/lstm_test_results.parquet"
    if lstm_p.exists():
        ref = pd.read_parquet(lstm_p)
        if FS == "v2":  # test v2 = secuencias que terminan despues del corte, de todos los uids
            ch_o = ch_o[ch_o["fin"] >= CORTE.isoformat()]
        diffs, n_dif = [], 0
        for uid, g in ref.groupby("uid", sort=False):
            mio = ch_o.loc[ch_o["uid"] == uid, "err"].to_numpy()
            if len(mio) != len(g):
                n_dif += 1
                continue
            diffs.append(np.abs(mio - g["reconstruction_error"].to_numpy()) / g["reconstruction_error"].to_numpy())
        dd = np.concatenate(diffs) if diffs else np.array([np.nan])
        print(f"chequeo LSTM vs Fase5 (test): {ref.uid.nunique()} uids, {n_dif} con distinto nro de chunks; "
              f"diff relativa del error: mediana={np.median(dd):.2e}, p99={np.quantile(dd, .99):.2e}, max={dd.max():.2e}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", default="base")
    ap.add_argument("--artifacts-dir", type=Path, default=REPO)
    ap.add_argument("--tag", default="vigente")
    ap.add_argument("--neutralizar-pais", action="store_true",
                    help="n_distinct_countries=1 (ISO) y country_changed=0 (LSTM) en la inferencia")
    ap.add_argument("--holdout", action="store_true",
                    help="incluir las victimas HOLDOUT del run ampliado (bloqueadas por defecto)")
    args = ap.parse_args()
    global NEUTRAL, FS, TZ
    NEUTRAL = args.neutralizar_pais
    run = REPO / "data" / "benchmark" / args.run
    t0 = time.time()
    raiz = args.artifacts_dir.resolve()
    rutas = {k: raiz / v.relative_to(REPO_ROOT) for k, v in ARTIFACT_PATHS.items()}
    hash_antes = integridad.hashes(rutas)  # la evaluacion no debe modificar los artefactos
    a = cargar_artefactos(raiz)
    FS = feature_set_de(a.config)
    TZ = a.config.get("zona_horaria_datos")
    assert FS == "v1" or TZ, "config v2 sin zona_horaria_datos"
    if NEUTRAL and FS != "v1":
        raise SystemExit("--neutralizar-pais solo aplica a v1 (v2 no tiene features de pais)")
    print(f"feature_set={FS} zona_horaria_datos={TZ}")
    vida = a.config["vida_media_dias"]
    mundos = pd.read_parquet(run / "mundos.parquet")
    esc = pd.read_parquet(run / "escenarios.parquet")
    holdout_uids: set = set()
    if "bench" in mundos.columns and not args.holdout:
        holdout_uids = set(mundos.loc[mundos["bench"] == "HOLDOUT", "victima"])
        mundos = mundos[mundos["bench"] == "DEV"]
        esc = esc[esc["world_id"].isin(mundos["world_id"])]
        print(f"HOLDOUT bloqueado: {len(holdout_uids)} victimas fuera (usar --holdout para incluirlas)")

    cols = ["uid", "time", "type", "id", "uidType", "location_country"]
    files = sorted(glob.glob(str(REPO / "data/processed/clean_valid_*.parquet"))) + \
        sorted(glob.glob(str(REPO / "data/processed/clean_low_activity_*.parquet")))
    pobl = pd.concat([pd.read_parquet(f, columns=cols) for f in files], ignore_index=True)
    pobl = preparar(pobl.sort_values(["uid", "time", "id"], kind="mergesort").reset_index(drop=True))
    print(f"[{time.time()-t0:.0f}s] poblacion: {len(pobl)} eventos, {pobl.uid.nunique()} uids")

    # --- mundo original de toda la poblacion (+ snapshots LSTM en cada T de las victimas) ---
    Ts = mundos.groupby("victima")["T"].apply(lambda s: sorted(set(s))).to_dict()
    snap: dict[tuple, FlujoLstm] = {}
    dias_rows, chunks_orig = [], []  # chunks: (uid, fin_iso, array, mod)
    for uid, g in pobl.groupby("uid", sort=True):
        for r in agregados_diarios(g):
            dias_rows.append({"uid": uid, **r})
        flujo, ch = FlujoLstm(a.type_encoding), []
        pend = list(Ts.get(uid, []))
        for t, tipo, pais, tt in zip(g["time_py"], g["type"], g["location_country"], g["time"]):
            while pend and tt >= pend[0]:
                snap[(uid, pend.pop(0))] = flujo.copia()
            flujo.evento(t, tipo, pais, False, ch)
        for T in pend:
            snap[(uid, T)] = flujo.copia()
        chunks_orig += [(uid, c[0].isoformat(), c[1], c[2]) for c in ch]
    print(f"[{time.time()-t0:.0f}s] features originales: {len(dias_rows)} dias, {len(chunks_orig)} chunks")

    # --- mundos: solo la ventana (antes de T es identico al original) ---
    esc = preparar(esc)
    dias_mundo, chunks_mundo = [], []  # chunks: (world_id, fin_iso, array, mod)
    for wid, g in esc.groupby("world_id", sort=True):
        m = mundos.loc[wid]
        for r in agregados_diarios(g):
            dias_mundo.append({"world_id": wid, "uid": m.victima, **r})
        flujo, ch = snap[(m.victima, m["T"])].copia(), []
        for t, tipo, pais, mod in zip(g["time_py"], g["type"], g["location_country"], g["modificado"]):
            flujo.evento(t, tipo, pais, mod, ch)
        chunks_mundo += [(wid, c[0].isoformat(), c[1], c[2]) for c in ch]
    print(f"[{time.time()-t0:.0f}s] features mundos: {len(dias_mundo)} dias, {len(chunks_mundo)} chunks")

    err_o = errores_chunks([c[2] for c in chunks_orig], a)
    err_m = errores_chunks([c[2] for c in chunks_mundo], a)
    print(f"[{time.time()-t0:.0f}s] inferencia LSTM")

    # chequeo de equivalencia con los servicios de produccion (muestra)
    for c, e in list(zip(chunks_orig, err_o))[:: max(len(chunks_orig) // 5, 1)][:5]:
        assert abs(_score_chunk(list(c[2]), a) - e) < 1e-6, "batch LSTM != _score_chunk"

    # --- original: ISO + LSTM acumulado + hibrido + decay ---
    orig = puntuar_iso(pd.DataFrame(dias_rows), a)
    ch_o = pd.DataFrame({"uid": [c[0] for c in chunks_orig], "fin": [c[1] for c in chunks_orig], "err": err_o})
    por_uid_ch = {u: g for u, g in ch_o.groupby("uid")}
    orig["chunks_cum"], orig["risk_lstm"] = 0, np.nan
    for uid, idx in orig.groupby("uid").groups.items():
        if uid in por_uid_ch:
            g = por_uid_ch[uid]
            n, r = lstm_por_dia(list(orig.loc[idx, "date"]), list(g["fin"]), g["err"].to_numpy(), a)
            orig.loc[idx, "chunks_cum"], orig.loc[idx, "risk_lstm"] = n, r
    orig = hibrido(orig, a)
    orig["hibrido_decay"] = np.nan
    for uid, idx in orig.groupby("uid").groups.items():
        orig.loc[idx, "hibrido_decay"] = decay(orig.loc[idx, "date"], orig.loc[idx, "hibrido"], vida)
    orig["nivel_decay"] = niveles(orig, "hibrido_decay", a)
    for _, f in orig.sample(5, random_state=0).iterrows():
        r = score_isoforest({c: f[c] for c in columnas(FS)[0]}, a)
        assert abs(r.risk_score_iso - f.risk_iso) < 1e-9 and r.is_anomaly == f.anom_iso, "batch ISO != score_isoforest"
    print(f"[{time.time()-t0:.0f}s] original puntuado")
    if not NEUTRAL:
        chequeo_offline(args.artifacts_dir.resolve(), orig, ch_o)
    # salidas para candidatos.py: poblacion completa (incl. pre-corte) y errores por chunk
    orig.to_parquet(run / f"dias_{args.tag}.parquet", index=False)

    # --- mundos ---
    mun = puntuar_iso(pd.DataFrame(dias_mundo), a)
    ch_m = pd.DataFrame({"world_id": [c[0] for c in chunks_mundo], "fin": [c[1] for c in chunks_mundo], "err": err_m})
    ch_m_por = {w: g for w, g in ch_m.groupby("world_id")}
    mun["chunks_cum"], mun["risk_lstm"], mun["hibrido_decay"] = 0, np.nan, np.nan
    orig_idx = {u: g for u, g in orig.groupby("uid")}
    for wid, idx in mun.groupby("world_id").groups.items():
        m = mundos.loc[wid]
        T_iso = m["T"].isoformat()
        g0 = por_uid_ch.get(m.victima, ch_o.iloc[:0])
        g0 = g0[g0["fin"] < T_iso]
        g1 = ch_m_por.get(wid, ch_m.iloc[:0])
        n, r = lstm_por_dia(list(mun.loc[idx, "date"]), list(g0["fin"]) + list(g1["fin"]),
                            np.concatenate([g0["err"].to_numpy(), g1["err"].to_numpy()]), a)
        mun.loc[idx, "chunks_cum"], mun.loc[idx, "risk_lstm"] = n, r
    mun = hibrido(mun, a)
    for wid, idx in mun.groupby("world_id").groups.items():
        m = mundos.loc[wid]
        prev = orig_idx[m.victima]
        prev = prev[prev["date"] < str(m["T"].date())]
        ancla = (prev["date"].iloc[-1], prev["hibrido_decay"].iloc[-1]) if len(prev) else None
        mun.loc[idx, "hibrido_decay"] = decay(list(mun.loc[idx, "date"]), list(mun.loc[idx, "hibrido"]), vida, ancla)
    mun["nivel_decay"] = niveles(mun, "hibrido_decay", a)
    print(f"[{time.time()-t0:.0f}s] mundos puntuados")

    # --- salida ---
    victimas = set(mundos["victima"])
    split = mundos.drop_duplicates("victima").set_index("victima")["split"]
    o = orig[orig["date"] >= str(CORTE.date())].copy()
    o["world_id"], o["label"], o["escenario"], o["pais"] = -1, 0, "original", "original"
    o["victima"] = o["uid"].isin(victimas)
    mun = mun.merge(mundos[["world_id", "escenario", "pais", "ventana"]], on="world_id")
    mun["label"], mun["victima"] = 1, True
    out = pd.concat([o, mun], ignore_index=True)
    out = out[~out["uid"].isin(holdout_uids)]  # ni negativos de HOLDOUT salvo --holdout
    out["split"] = out["uid"].map(split)
    out.to_parquet(run / f"scores_{args.tag}.parquet", index=False)

    seq_o = ch_o[ch_o["uid"].isin(victimas) & (ch_o["fin"] >= CORTE.isoformat())].assign(world_id=-1, label=0)
    seq_m = ch_m.assign(uid=ch_m["world_id"].map(mundos["victima"]),
                        label=[int(c[3]) for c in chunks_mundo])
    seq = pd.concat([seq_o, seq_m], ignore_index=True).merge(
        mundos[["world_id", "escenario", "pais"]], on="world_id", how="left").fillna({"escenario": "original", "pais": "original"})
    seq.to_parquet(run / f"secuencias_{args.tag}.parquet", index=False)
    pd.concat([ch_o.assign(world_id=-1), ch_m.assign(uid=ch_m["world_id"].map(mundos["victima"]))],
              ignore_index=True).to_parquet(run / f"chunks_{args.tag}.parquet", index=False)
    integridad.verificar(hash_antes, rutas, run / f"integridad_{args.tag}.json")
    print(f"[{time.time()-t0:.0f}s] escrito scores_{args.tag}.parquet ({len(out)} filas) y "
          f"secuencias_{args.tag}.parquet ({len(seq)})")


if __name__ == "__main__":
    main()
