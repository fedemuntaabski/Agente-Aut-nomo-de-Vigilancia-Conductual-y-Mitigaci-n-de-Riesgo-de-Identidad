"""Puntua offline la poblacion real de CLUE-LDS (dias reales, sin escenarios construidos)
a la granularidad nativa de cada modelo.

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
  evento a evento).
- novedad de recurso (P-87): en los caminos sin LSTM, con novedad_service real en orden de tiempo
  entre los usuarios evaluados; un usuario-dia que supera el cuantil movil queda >= alto, como el piso de la API.

    python scripts/benchmark/puntuar.py --run ampliado [--artifacts-dir RAIZ] [--tag vigente] [--holdout]

--artifacts-dir: raiz con el mismo layout que el repo (scripts/models/,
data/feature/, models/score_hibrido/) para evaluar modelos candidatos sin tocar los
vigentes. Salida: data/benchmark/<run>/scores_<tag>.parquet = dias post-corte de los
usuarios DEV (columna `dev`) del manifest.json de generar_split.py; los HOLDOUT solo
con --holdout (columna `holdout`).

Feature set: el que diga `feature_set` en el config_score_hibrido.json de esa raiz
(sin la clave = v1); en v2 la hora local sale de `zona_horaria_datos`.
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
from datetime import timezone  # noqa: E402
from pathlib import Path  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "api"))

# artifacts importa tensorflow con SCORING_TERCER_MODELO=lstm: tiene que ir antes que pandas (Windows).
from app.scoring import artifacts as art_mod  # noqa: E402
from app.scoring.artifacts import ARTIFACT_PATHS, Artifacts, audit_common, score_common  # noqa: E402
from app.scoring.features import (  # noqa: E402
    DailyAggregateAccumulator, columnas, compute_lstm_event_features, feature_set_de,
)
from app.scoring import calibracion_service, exposicion_service, linea_base_service, markov_service, novedad_service, ubicacion_service  # noqa: E402
from app.scoring.redis_state import get_redis_client  # noqa: E402
from app.scoring.isoforest_service import score_isoforest  # noqa: E402
from app.scoring.lstm_service import LSTM_USER_PERCENTIL_PISO, SEQUENCE_LENGTH, _score_chunk  # noqa: E402
from app.scoring.paths import REPO_ROOT  # noqa: E402

import integridad_artefactos as integridad  # noqa: E402  (hermano; sys.path[0] = scripts/benchmark)
import joblib  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

CORTE = pd.Timestamp("2021-08-03", tz="UTC")  # 1er dia de test: IsoForest se entrena con date <= 2021-08-02
FS = "v1"  # feature set de los artefactos cargados (main)
TZ: str | None = None  # zona horaria de los datos (v2)


def cargar_artefactos(raiz: Path) -> Artifacts:
    p = {k: raiz / v.relative_to(REPO_ROOT) for k, v in ARTIFACT_PATHS.items()}

    def pk(k):
        with open(p[k], "rb") as f:
            return pickle.load(f)

    ae = get_target = None
    if not markov_service.tercer_modelo_markov():
        from tensorflow.keras.models import load_model  # ya importado por artifacts, antes que pandas
        ae = load_model(p["lstm_autoencoder"])
        get_target = audit_common.build_get_target(ae)
    return Artifacts(
        isolation_forest=joblib.load(p["isolation_forest"]), scaler_isoforest=pk("scaler_isoforest"),
        lstm_autoencoder=ae, lstm_get_target=get_target, scaler_lstm=pk("scaler_lstm") if ae else None,
        type_encoding=pk("type_encoding"), lstm_threshold=float(pk("lstm_threshold")) if ae else None,
        config=json.loads(p["config_score_hibrido"].read_text(encoding="utf-8")),
        iso_train_reference=pk("iso_train_reference"),
        lstm_user_mean_error_train_reference=pk("lstm_user_mean_error_train_reference") if ae else None,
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
        self.buffer.append(v)
        self.mod_en_buffer |= bool(modificado)
        if len(self.buffer) == SEQUENCE_LENGTH:
            chunks.append((t, np.array(self.buffer, dtype=float), self.mod_en_buffer))
            self.buffer, self.mod_en_buffer = [], False


def _fila_dia(acc: DailyAggregateAccumulator) -> dict:
    f = {"date": acc.date, **acc.as_feature_dict(FS),
         "paises": ",".join(sorted(p for p in acc.distinct_countries if p and p != "unknown"))}
    return f


def agregados_diarios(ev: pd.DataFrame) -> list[dict]:
    """Un DailyAggregateAccumulator por dia UTC (dia cerrado). `paises` = paises
    conocidos (no 'unknown') del dia."""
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


def markov_por_dia(ev: pd.DataFrame, a: Artifacts, ref, zona: str) -> pd.DataFrame:
    """Camino del flag SCORING_TERCER_MODELO=markov evento a evento, como hybrid_service: markov_service.actualizar
    con la hora en `zona` y congelamiento si el evento es anomalo para ISO (agregado parcial del dia hasta ese evento). Devuelve, por dia, el resultado del ultimo evento (risk_markov None = sin perfil todavia)."""
    feats, acc = [], None
    for s, tipo, pais in zip(ev["time_str"], ev["type"], ev["location_country"]):
        if acc is None or acc.date != s[:10]:
            acc = DailyAggregateAccumulator(date=s[:10])
        acc.add_event({"time": s, "type": tipo, "location": {"countryCode": pais}}, FS, TZ)
        feats.append([acc.as_feature_dict(FS)[c] for c in columnas(FS)[0]])
    anom_iso = a.isolation_forest.predict(a.scaler_isoforest.transform(np.array(feats))) == -1
    estado, filas = None, {}
    for t, tipo, an in zip(ev["time_py"], ev["type"], anom_iso):
        estado, mk = markov_service.actualizar(estado, tipo, t.replace(tzinfo=timezone.utc), ref, zona)
        if an:  # como hybrid_service: solo ISO congela
            markov_service.congelar(estado)
        filas[t.date().isoformat()] = (mk.risk_markov, mk.is_anomaly)
    return pd.DataFrame([(d, r, x) for d, (r, x) in filas.items()], columns=["date", "risk_markov", "anom_markov"])


def hibrido_markov(df: pd.DataFrame, a: Artifacts, nudos: list) -> pd.DataFrame:
    """Con perfil: markov_calibrar(max(risk_iso, risk_markov)); sin perfil: ISO solo (como la API con el flag)."""
    cfg = a.config
    umbrales = {k: tuple(v) for k, v in cfg["umbrales"].items()}
    con = df["risk_markov"].notna()
    df["anom_lstm"] = con & df["anom_markov"].fillna(False).astype(bool) & markov_service.piso_markov()
    df["hibrido"] = np.where(con, score_common.markov_calibrar(
        np.maximum(df["risk_iso"], df["risk_markov"].fillna(0)), nudos), df["risk_iso"])
    df["nivel"] = [score_common.assign_nivel_con_piso(s, i, l, umbrales, cfg["regla_piso"]["nivel_minimo"])
                   for s, i, l in zip(df["hibrido"], df["anom_iso"], df["anom_lstm"])]
    return df


def hibrido_iso(df: pd.DataFrame, a: Artifacts, nudos: list) -> pd.DataFrame:
    """Camino `iso`: ISO calibrado con >= 3 dias previos en la ventana, ISO solo si no; sin anomalo de secuencia, como la API."""
    cfg = a.config
    umbrales = {k: tuple(v) for k, v in cfg["umbrales"].items()}
    df = df.sort_values(["uid", "date"]).reset_index(drop=True)
    con = np.zeros(len(df), bool)
    for _, idx in df.groupby("uid", sort=False).indices.items():
        dias = []
        for i in idx:
            dias, con[i] = markov_service.historia_iso(dias, df["date"].iat[i])
    df["anom_lstm"] = False
    con = con | calibracion_service.calibracion_siempre()  # 3c-1
    df["hibrido"] = np.where(con, score_common.markov_calibrar(df["risk_iso"].to_numpy(), nudos), df["risk_iso"])
    df["nivel"] = [score_common.assign_nivel_con_piso(s, i, False, umbrales, cfg["regla_piso"]["nivel_minimo"])
                   for s, i in zip(df["hibrido"], df["anom_iso"])]
    return df


def novedad_por_dia(usuarios: set, files: list) -> set:
    """Usuario-dias con novedad sobre el cuantil movil, con el servicio real: mismos eventos, en orden de tiempo entre
    usuarios, como g8/f1_clue.py. El cuantil sale solo de los usuarios evaluados (limite declarado)."""
    cols = ["uid", "time", "type", "id", "params_json"]
    ev = pd.concat([pd.read_parquet(f, columns=cols, filters=[("uid", "in", sorted(usuarios))]) for f in files], ignore_index=True)
    return novedad_alertas(ev.drop_duplicates("id").sort_values(["time", "uid", "id"], kind="mergesort"))


def novedad_alertas(ev: pd.DataFrame) -> set:
    """Recorrido de novedad_por_dia sobre eventos ya deduplicados y en orden de tiempo (uid, time, type, params_json)."""
    fechas = ev["time"].dt.strftime("%Y-%m-%d")
    get_redis_client().delete(novedad_service.NOVEDAD_KEY)
    estado, alertas, cache = {}, set(), {}
    for u, d, t, p in zip(ev["uid"], fechas, ev["type"], ev["params_json"]):
        estado[u], nov = novedad_service.actualizar(estado.get(u), {"type": t, "params": json.loads(p) if isinstance(p, str) and p else {}}, d)
        if nov.dia_cerrado is not None:
            novedad_service.registrar_nuevos(*nov.dia_cerrado)
            cache.pop(d, None)
        if nov.es_nuevo:
            um = cache[d] if d in cache else cache.setdefault(d, novedad_service.umbral_nuevos(d))
            if um is not None and nov.valor > um:
                alertas.add((u, d))
    return alertas


def exposicion_por_dia(usuarios: set, files: list) -> dict:
    """3d: {(uid, fecha): descripcion} de los dias en que exposicion_service fija el piso, evento a evento por usuario en
    orden de tiempo, con los mismos eventos que ve la API (deduplicados por id)."""
    cols = ["uid", "time", "type", "id", "params_json"]
    ev = pd.concat([pd.read_parquet(f, columns=cols, filters=[("uid", "in", sorted(usuarios))]) for f in files], ignore_index=True)
    return exposicion_eventos(ev.drop_duplicates("id").sort_values(["uid", "time", "id"], kind="mergesort"))


def exposicion_eventos(ev: pd.DataFrame) -> dict:
    """Recorrido de exposicion_por_dia sobre eventos ya ordenados por (uid, time) con params_json."""
    fechas = ev["time"].dt.strftime("%Y-%m-%d")
    alertas, estado, previo = {}, None, None
    for u, d, t, p in zip(ev["uid"], fechas, ev["type"], ev["params_json"]):
        if u != previo:
            estado, previo = None, u
        relevante = t.startswith("file_") or t in exposicion_service.TIPOS_LINK or t == exposicion_service.TIPO_RED
        params = json.loads(p) if relevante and isinstance(p, str) and p else {}
        estado, desc = exposicion_service.actualizar(estado, {"type": t, "params": params}, d)
        if desc:
            alertas[(u, d)] = desc
    return alertas


def ubicacion_por_dia(ev: pd.DataFrame) -> dict:
    """Camino `iso`: usuario-dias en que la regla de ubicacion (ubicacion_service) fija el piso, evento a evento como
    hybrid_service (historia de markov_service.historia_iso). {(uid, fecha): pais}."""
    alertas = {}
    for uid, g in ev.groupby("uid", sort=False):
        dias, estado = [], None
        for s, pais in zip(g["time_str"], g["location_country"]):
            f = s[:10]
            dias, con_historia = markov_service.historia_iso(dias, f)
            estado, nuevo = ubicacion_service.actualizar(estado, pais, f, con_historia)
            if nuevo:
                alertas[(uid, f)] = nuevo
    return alertas


def linea_base_por_dia(ev: pd.DataFrame, params: dict) -> dict:
    """D1: {(uid, fecha): motivo o None} del dia cerrado, con las funciones del servicio (score_common.linea_base_*)
    sobre los conteos por (uid, dia, tipo) de `ev` (columnas uid, time_str, type)."""
    conteos = ev.assign(date=ev["time_str"].str[:10]).groupby(["uid", "date", "type"], sort=True).size()
    out, estado, clave = {}, None, None
    for (u, d, t), n in conteos.items():
        if clave is not None and clave != (u, d):
            out[clave] = score_common.linea_base_motivo(estado, params)
            estado = None if clave[0] != u else estado
        estado = score_common.linea_base_sumar(estado, t, d, params["ventana_dias"], int(n))
        clave = (u, d)
    if clave is not None:
        out[clave] = score_common.linea_base_motivo(estado, params)
    return out


def aplicar_puerta(df: pd.DataFrame, ev: pd.DataFrame, config: dict) -> pd.DataFrame:
    """D1 sobre `nivel_decay` (antes de la regla de ubicacion, como el servicio): guarda el nivel sin puerta y el motivo."""
    lb = linea_base_por_dia(ev[ev["uid"].isin(set(df["uid"]))], linea_base_service.parametros(config))
    df["linea_base_motivo"] = [lb.get((u, d)) for u, d in zip(df["uid"], df["date"])]
    df["nivel_decay_sin_puerta"] = df["nivel_decay"]
    df["nivel_decay"] = [score_common.aplicar_puerta_linea_base(n, m)
                         for n, m in zip(df["nivel_decay"], df["linea_base_motivo"])]
    return df


def decay(fechas, scores, vida, ancla=None) -> np.ndarray:
    if ancla is not None:
        z = score_common.apply_temporal_decay([ancla[0], *fechas], [ancla[1], *scores], vida)[1:]
    else:
        z = score_common.apply_temporal_decay(list(fechas), list(scores), vida)
    return np.maximum(z, np.asarray(scores, float)) if calibracion_service.decay_sin_diluir() else z  # 3c-2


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
    if ch_o is not None and lstm_p.exists():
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
    ap.add_argument("--run", default="ampliado")
    ap.add_argument("--artifacts-dir", type=Path, default=REPO)
    ap.add_argument("--tag", default="vigente")
    ap.add_argument("--holdout", action="store_true", help="incluir los usuarios HOLDOUT (bloqueados por defecto)")
    ap.add_argument("--cuentas-servicio", type=Path, default=None,
                    help="3b: JSON [{uid, tipos}] como PUT /config/cuentas_servicio; esos eventos no entran al agregado del IF")
    args = ap.parse_args()
    global FS, TZ
    run = REPO / "data" / "benchmark" / args.run
    t0 = time.time()
    raiz = args.artifacts_dir.resolve()
    rutas = {k: raiz / v.relative_to(REPO_ROOT) for k, v in ARTIFACT_PATHS.items()}
    hash_antes = integridad.hashes(rutas)  # la evaluacion no debe modificar los artefactos
    a = cargar_artefactos(raiz)
    FS = feature_set_de(a.config)
    TZ = a.config.get("zona_horaria_datos")
    assert FS != "v2" or TZ, "config v2 sin zona_horaria_datos"
    print(f"feature_set={FS} zona_horaria_datos={TZ}")
    # H5: con SCORING_TERCER_MODELO=markov se puntua el camino del flag (la referencia de esta raiz de artefactos, o
    # SCORING_MARKOV_REFERENCE). La hora del simbolo es la de los datos (Viena), como export_markov_reference.py.
    markov, sin_lstm = markov_service.usa_markov(), markov_service.tercer_modelo_markov()
    if not markov and sin_lstm:
        p_iso = raiz / "models" / "score_hibrido" / "iso_calibracion.json"
        nudos_iso = markov_service.cargar_nudos_iso(p_iso if p_iso.exists() else None)
        print(f"camino iso: nudos {nudos_iso}")
    if markov:
        p_ref = raiz / "models" / "score_hibrido" / "markov_reference.json"
        ref = markov_service.cargar_referencia(p_ref if p_ref.exists() else None)
        zona = TZ or score_common.TZ_DATOS
        print(f"camino Markov: referencia {p_ref if p_ref.exists() else 'SCORING_MARKOV_REFERENCE'}, zona {zona}")
    vida = a.config["vida_media_dias"]
    manifest = json.loads((run / "manifest.json").read_text(encoding="utf-8"))
    dev, hold = set(manifest["dev"]), set(manifest["holdout"])
    usuarios = dev | hold if args.holdout else dev
    print(f"usuarios DEV={len(dev)} HOLDOUT={len(hold)} ({'incluidos' if args.holdout else 'bloqueados'})")

    cols = ["uid", "time", "type", "id", "uidType", "location_country"]
    files = sorted(glob.glob(str(REPO / "data/processed/clean_valid_*.parquet"))) +         sorted(glob.glob(str(REPO / "data/processed/clean_low_activity_*.parquet")))
    pobl = pd.concat([pd.read_parquet(f, columns=cols) for f in files], ignore_index=True)
    # 27 ids estan repetidos entre archivos clean_valid_* (todo el historial de digital-harlequin, el 1er dia de
    # big-maroon): la API ve cada evento una vez.
    pobl = pobl.drop_duplicates("id")
    pobl = preparar(pobl.sort_values(["uid", "time", "id"], kind="mergesort").reset_index(drop=True))
    print(f"[{time.time()-t0:.0f}s] poblacion: {len(pobl)} eventos, {pobl.uid.nunique()} uids")

    decl = {}
    if args.cuentas_servicio:
        for c in json.loads(args.cuentas_servicio.read_text(encoding="utf-8")):
            decl.setdefault(c["uid"], set()).update(c["tipos"])
        print(f"cuentas de servicio declaradas: {decl}")
    dias_rows, chunks_orig = [], []  # chunks: (uid, fin_iso, array)
    for uid, g in pobl.groupby("uid", sort=True):
        g_if = g[~g["type"].isin(decl[uid])] if uid in decl else g  # 3b: dia solo con declarados = sin fila del IF
        for r in agregados_diarios(g_if):
            dias_rows.append({"uid": uid, **r})
        if not sin_lstm:  # el camino sin LSTM no recorre sus features ni infiere (era el pico de 7 GB)
            flujo, ch = FlujoLstm(a.type_encoding), []
            for t, tipo, pais in zip(g["time_py"], g["type"], g["location_country"]):
                flujo.evento(t, tipo, pais, False, ch)
            chunks_orig += [(uid, c[0].isoformat(), c[1]) for c in ch]
    print(f"[{time.time()-t0:.0f}s] features: {len(dias_rows)} dias, {len(chunks_orig)} chunks")

    err_o = errores_chunks([c[2] for c in chunks_orig], a) if chunks_orig else np.array([])
    print(f"[{time.time()-t0:.0f}s] inferencia LSTM")
    for c, e in list(zip(chunks_orig, err_o))[:: max(len(chunks_orig) // 5, 1)][:5]:
        assert abs(_score_chunk(list(c[2]), a) - e) < 1e-6, "batch LSTM != _score_chunk"

    orig = puntuar_iso(pd.DataFrame(dias_rows), a)
    ch_o = pd.DataFrame({"uid": [c[0] for c in chunks_orig], "fin": [c[1] for c in chunks_orig], "err": err_o})
    por_uid_ch = {u: g for u, g in ch_o.groupby("uid")}
    orig["chunks_cum"], orig["risk_lstm"] = 0, np.nan
    for uid, idx in orig.groupby("uid").groups.items():
        if uid in por_uid_ch:
            g = por_uid_ch[uid]
            n, r = lstm_por_dia(list(orig.loc[idx, "date"]), list(g["fin"]), g["err"].to_numpy(), a)
            orig.loc[idx, "chunks_cum"], orig.loc[idx, "risk_lstm"] = n, r
    if markov:
        orig = orig[orig["uid"].isin(usuarios)].copy()  # el Markov se recorre evento a evento: solo los evaluados
        mk = pd.concat([markov_por_dia(g, a, ref, zona).assign(uid=u) for u, g in pobl[pobl["uid"].isin(usuarios)].groupby("uid")])
        orig = hibrido_markov(orig.merge(mk, on=["uid", "date"], how="left"), a, ref.nudos)
        print(f"[{time.time()-t0:.0f}s] camino Markov: {orig['risk_markov'].notna().mean():.1%} de dias con perfil")
    elif sin_lstm:
        orig = hibrido_iso(orig[orig["uid"].isin(usuarios)].copy(), a, nudos_iso)
    else:
        orig = hibrido(orig, a)
    orig["hibrido_decay"] = np.nan
    for uid, idx in orig.groupby("uid").groups.items():
        orig.loc[idx, "hibrido_decay"] = decay(orig.loc[idx, "date"], orig.loc[idx, "hibrido"], vida)
    orig["nivel_decay"] = niveles(orig, "hibrido_decay", a)
    for _, f in orig.sample(5, random_state=0).iterrows():
        r = score_isoforest({c: f[c] for c in columnas(FS)[0]}, a)
        assert abs(r.risk_score_iso - f.risk_iso) < 1e-9 and r.is_anomaly == f.anom_iso, "batch ISO != score_isoforest"
    print(f"[{time.time()-t0:.0f}s] puntuado")
    chequeo_offline(raiz, orig, None if sin_lstm else ch_o)

    out = orig[(orig["date"] >= str(CORTE.date())) & orig["uid"].isin(usuarios)].copy()
    integridad.avisar_faltantes(usuarios, out["uid"])
    if novedad_service.novedad_al_nivel():
        alertas = novedad_por_dia(usuarios, files)
        out["novedad_alerta"] = [(u, d) in alertas for u, d in zip(out["uid"], out["date"])]
        out["nivel_decay_sin_novedad"] = out["nivel_decay"]
        out["nivel_decay"] = out["nivel_decay"].where(~out["novedad_alerta"] | out["nivel_decay"].isin(["alto", "critico"]), "alto")
        print(f"[{time.time()-t0:.0f}s] novedad: {len(alertas)} usuario-dias, {int(out['novedad_alerta'].sum())} post-corte")
    if linea_base_service.puerta_activa():
        out = aplicar_puerta(out, pobl, a.config)
        print(f"[{time.time()-t0:.0f}s] puerta de linea base: {int((out['nivel_decay'] != out['nivel_decay_sin_puerta']).sum())} "
              f"usuario-dias bajan a medio")
    if exposicion_service.detector_exposicion():
        umbrales_x = {k: tuple(v) for k, v in a.config["umbrales"].items()}
        ex = exposicion_por_dia(usuarios, files)
        out["exposicion"] = [ex.get((u, d)) for u, d in zip(out["uid"], out["date"])]
        out["nivel_decay"] = [ubicacion_service.aplicar_piso(n, exposicion_service.NIVEL, umbrales_x) if x else n
                              for n, x in zip(out["nivel_decay"], out["exposicion"])]
        print(f"[{time.time()-t0:.0f}s] exposicion: {len(ex)} usuario-dias, {int(out['exposicion'].notna().sum())} post-corte")
    nivel_pais = ubicacion_service.nivel_pais_nuevo()
    if sin_lstm and not markov and nivel_pais:
        umbrales = {k: tuple(v) for k, v in a.config["umbrales"].items()}
        pn = ubicacion_por_dia(pobl[pobl["uid"].isin(usuarios)])
        out["pais_nuevo"] = [pn.get((u, d)) for u, d in zip(out["uid"], out["date"])]
        out["nivel_decay"] = [ubicacion_service.aplicar_piso(n, nivel_pais, umbrales) if p else n
                              for n, p in zip(out["nivel_decay"], out["pais_nuevo"])]
        print(f"[{time.time()-t0:.0f}s] ubicacion ({nivel_pais}): {len(pn)} usuario-dias, "
              f"{int(out['pais_nuevo'].notna().sum())} post-corte")
    out["dev"], out["holdout"] = out["uid"].isin(dev), out["uid"].isin(hold)
    out.to_parquet(run / f"scores_{args.tag}.parquet", index=False)
    integridad.verificar(hash_antes, rutas, run / f"integridad_{args.tag}.json")
    print(f"[{time.time()-t0:.0f}s] escrito scores_{args.tag}.parquet ({len(out)} filas)")


if __name__ == "__main__":
    main()
