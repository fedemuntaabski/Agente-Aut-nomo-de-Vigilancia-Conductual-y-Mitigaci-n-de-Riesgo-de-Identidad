"""Replay evento-a-evento de clean_valid_*.parquet para medir el gap 5.A
(dia intermedio vs. ultimo evento del dia): que fraccion de los uid-dias con
`regla_piso` disparado por un solo modelo (ISO xor LSTM) queda diluida por
debajo del piso al cerrar el dia, separada en categoria A (el ULTIMO evento
del dia tambien dispara -> el fix de ANCLA_PISO_MINIMO ya protege) vs.
categoria B (solo un evento intermedio dispara, el ultimo no -> el fix no
cubre ese caso).

Extraido del Apendice de docs/general/gap_5a_dia_intermedio_20260826.md
(rama analysis/gap-5a-dia-intermedio), donde vivia solo en el scratch de esa
sesion. Reusa TAL CUAL las funciones puras de produccion
(api/app/scoring/features.py, isoforest_service.py, lstm_service.py,
coverage.py, artifacts.py) -- nunca reimplementa la logica de scoring. La
condicion de ANCLA_PISO_MINIMO (hybrid_service.py:294-304 en la rama
feature/piso-ancla-y-xai, no mergeada aca) se hardcodea al valor documentado
(70.0, igual al piso de "alto") para poder clasificar A/B sin depender de esa
rama.

Optimizacion respecto al script de scratch original: la inferencia LSTM se
batchea. La causa real de la lentitud NO es que el modelo no soporte batch --
`_audit_common.reconstruction_error` ya acepta un batch de N secuencias y usa
`predict(batch_size=256)` internamente -- sino que
`lstm_service._score_chunk` la llama con N=1 una vez por cada uno de los
~169.7k chunks completados, pagando el overhead de llamada Python/Keras esa
cantidad de veces. Este script separa el calculo en dos pasadas:

  1) recorre los eventos reimplementando SOLO el bookkeeping mecanico de
     acumulacion de buffer de 50 eventos (identico al de
     `lstm_service.update_lstm_buffer`, pero sin invocar el modelo -- no es
     logica de scoring, es estructura de datos) y junta todos los chunks
     crudos completados en memoria, en el mismo orden en que se completan;
  2) corre la inferencia sobre esos chunks en un puñado de llamadas grandes
     en vez de una por chunk, y en una segunda pasada liviana (sin modelo)
     reconstruye `LstmState(chunks_completed, error_sum)` para cada evento a
     partir de los errores ya calculados y llama
     `lstm_service.compute_lstm_user_risk()` tal cual -- sin reimplementar
     esa formula.

`api/app/scoring/lstm_service.py` no se modifica. El lado ISO
(`update_daily_aggregate`/`score_isoforest`) se deja exactamente igual al
original -- no se pidio optimizarlo en esta tarea.

Invocar SIEMPRE con el interprete de .venv, nunca PATH bare:
    .venv\\Scripts\\python.exe scripts\\analysis\\gap_5a_replay.py [--limit-uids N] [--verify-parity]
"""
from __future__ import annotations

import argparse
import glob
import sys
import time
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

# score_isoforest llama scaler_isoforest.transform() con un ndarray crudo (sin
# nombres de columna) en cada evento -- cosmetico en produccion (1 request a
# la vez), pero genera un UserWarning de sklearn por cada uno de los 8.49M
# eventos en este script, ahogando la salida. Suprimido solo aca (no toca
# isoforest_service.py ni cambia ningun resultado).
warnings.filterwarnings("ignore", category=UserWarning, module="sklearn")

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "api"))
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from app.scoring.artifacts import _build_artifacts  # noqa: E402
from app.scoring.coverage import COBERTURA_COMPLETA, determine_coverage  # noqa: E402
from app.scoring.features import (  # noqa: E402
    LSTM_SEQUENCE_FEATURES,
    compute_lstm_event_features,
)
from app.scoring.isoforest_service import score_isoforest, update_daily_aggregate  # noqa: E402
from app.scoring.lstm_service import (  # noqa: E402
    SEQUENCE_LENGTH,
    compute_lstm_user_risk,
    update_lstm_buffer,
)
from app.scoring.redis_state import IsoDayState, LstmState  # noqa: E402
import _audit_common as audit_common  # noqa: E402
import _score_common as score_common  # noqa: E402

ANCLA_PISO_MINIMO = 70.0  # documentado en test_5a_evidencia_piso_ancla_20260826.md, == umbrales["alto"][0]
N_LSTM_FEATURES = len(LSTM_SEQUENCE_FEATURES)
BATCH_CHUNKS = 8192  # secuencias LSTM por llamada de predict(), no por evento

DATA_DIR = REPO_ROOT / "data" / "processed"
OUT_DIR = Path(__file__).resolve().parent


def cargar_eventos_validos(limit_uids: int | None = None, uids: list[str] | None = None) -> pd.DataFrame:
    files = sorted(glob.glob(str(DATA_DIR / "clean_valid_*.parquet")))
    print(f"Cargando {len(files)} archivos clean_valid_*.parquet...")
    dfs = [pd.read_parquet(f, columns=["uid", "time", "type", "uidType", "location_country"]) for f in files]
    df = pd.concat(dfs, ignore_index=True)
    df = df.sort_values(["uid", "time"], kind="mergesort").reset_index(drop=True)
    if uids is not None:
        # Filtro explicito por uid -- preferido sobre --limit-uids para
        # muestras de validacion, porque la distribucion de eventos por uid
        # esta muy sesgada (mediana ~1k, un uid llega a ~494k) y tomar los
        # primeros N alfabeticos puede pegarle a un outlier por azar.
        df = df[df["uid"].isin(uids)].reset_index(drop=True)
    elif limit_uids is not None:
        sample_uids = df["uid"].drop_duplicates().head(limit_uids)
        df = df[df["uid"].isin(sample_uids)].reset_index(drop=True)
    print(f"Total filas: {len(df):,} ({df['uid'].nunique():,} uids)")
    return df


def score_chunks_batched(chunks_raw: list[np.ndarray], artifacts, batch_chunks: int = BATCH_CHUNKS) -> np.ndarray:
    """Reproduce exactamente la formula de lstm_service._score_chunk, pero
    sobre un batch de N chunks a la vez en vez de uno por llamada."""
    if not chunks_raw:
        return np.empty(0, dtype=float)

    errors = np.empty(len(chunks_raw), dtype=float)
    for start in range(0, len(chunks_raw), batch_chunks):
        sub = chunks_raw[start:start + batch_chunks]
        raw_array = np.array(sub, dtype=float)  # (n, 50, 8)
        n = raw_array.shape[0]
        assert raw_array.shape == (n, SEQUENCE_LENGTH, N_LSTM_FEATURES)

        scaled_flat = artifacts.scaler_lstm.transform(raw_array.reshape(-1, N_LSTM_FEATURES))
        scaled = scaled_flat.reshape(n, SEQUENCE_LENGTH, N_LSTM_FEATURES)
        x_type = np.round(raw_array[:, :, 0]).astype(int)
        x_numeric = scaled[:, :, 1:]

        batch_errors = audit_common.reconstruction_error(
            artifacts.lstm_autoencoder, artifacts.lstm_get_target, x_type, x_numeric
        )
        errors[start:start + n] = batch_errors
    return errors


def replay_pass1_recolectar(df: pd.DataFrame, artifacts):
    """Primera pasada: ISO igual que el script original (sin cambios). LSTM
    solo hace el bookkeeping mecanico de acumulacion de buffer -- NO invoca
    el modelo -- y junta los chunks crudos completados para batchear la
    inferencia despues. Devuelve (event_rows, chunks_raw, uid_chunk_ranges)."""
    uid_col = df["uid"].to_numpy()
    time_col = df["time"].to_numpy()
    type_col = df["type"].to_numpy()
    uidtype_col = df["uidType"].to_numpy()
    country_col = df["location_country"].to_numpy()

    n = len(df)
    event_rows: list[tuple] = []
    chunks_raw: list[np.ndarray] = []
    uid_chunk_ranges: dict[str, tuple[int, int]] = {}

    start_idx = 0
    n_uids = df["uid"].nunique()
    processed_uids = 0
    t0 = time.time()

    while start_idx < n:
        end_idx = start_idx
        current_uid = uid_col[start_idx]
        while end_idx < n and uid_col[end_idx] == current_uid:
            end_idx += 1

        iso_day = IsoDayState()
        buffer: list[list[float]] = []
        chunks_completed = 0
        last_time = None
        last_country = None
        last_type = None
        total_events = 0
        chunk_start_for_uid = len(chunks_raw)

        for i in range(start_idx, end_idx):
            ts = pd.Timestamp(time_col[i])
            if ts.tzinfo is None:
                ts = ts.tz_localize("UTC")
            event_type = type_col[i]
            country = country_col[i]
            uid_type = uidtype_col[i]
            event_date = ts.date().isoformat()
            total_events += 1

            event = {
                "type": event_type,
                "time": ts.isoformat(),
                "location": {"countryCode": country},
            }
            iso_day, feature_dict = update_daily_aggregate(iso_day, event, event_date)
            iso_result = score_isoforest(feature_dict, artifacts)

            lstm_features = compute_lstm_event_features(
                ts.to_pydatetime(), event_type, country,
                last_time, last_country, last_type,
                artifacts.type_encoding,
            )
            last_time, last_country, last_type = ts.to_pydatetime(), country, event_type

            # Bookkeeping identico a update_lstm_buffer, sin invocar el modelo.
            if lstm_features.type_encoded is not None:
                buffer.append(lstm_features.as_vector())
                if len(buffer) == SEQUENCE_LENGTH:
                    chunks_raw.append(np.array(buffer, dtype=float))
                    buffer = []
                    chunks_completed += 1

            event_rows.append((
                current_uid, event_date, ts, uid_type, total_events,
                chunks_completed, iso_result.risk_score_iso, iso_result.is_anomaly,
            ))

        uid_chunk_ranges[current_uid] = (chunk_start_for_uid, len(chunks_raw))
        start_idx = end_idx
        processed_uids += 1
        if processed_uids % 50 == 0:
            elapsed = time.time() - t0
            print(f"  pasada 1: {processed_uids}/{n_uids} uids ({elapsed:.0f}s, {len(chunks_raw):,} chunks juntados)")

    return event_rows, chunks_raw, uid_chunk_ranges


def replay_pass2_ensamblar(event_rows, chunks_raw, uid_chunk_ranges, chunk_errors: np.ndarray, artifacts) -> pd.DataFrame:
    """Segunda pasada: sin modelo. Reconstruye LstmState por evento a partir
    de los errores ya calculados y llama compute_lstm_user_risk tal cual."""
    w_iso = artifacts.config["w_iso"]
    cumsum_by_uid: dict[str, np.ndarray] = {
        uid: np.cumsum(chunk_errors[start:end]) if end > start else np.empty(0, dtype=float)
        for uid, (start, end) in uid_chunk_ranges.items()
    }

    records = []
    for (uid, event_date, ts, uid_type, total_events, k, risk_score_iso, is_anomaly_iso) in event_rows:
        if k == 0:
            lstm_risk_user, is_anomaly_lstm_user = None, False
        else:
            error_sum = cumsum_by_uid[uid][k - 1]
            state = LstmState(buffer=[], chunks_completed=k, error_sum=float(error_sum))
            lstm_result = compute_lstm_user_risk(state, artifacts)
            lstm_risk_user, is_anomaly_lstm_user = lstm_result.lstm_risk_user, lstm_result.is_anomaly_lstm_user

        coverage = determine_coverage(uid_type, total_events, k)

        if coverage == COBERTURA_COMPLETA:
            blend = float(
                score_common.combine_weighted_average(
                    np.array([risk_score_iso]), np.array([lstm_risk_user]), w_iso
                )[0]
            )
            is_anom_iso_out = is_anomaly_iso
            is_anom_lstm_out = is_anomaly_lstm_user
        else:
            blend, is_anom_iso_out, is_anom_lstm_out = None, None, None

        records.append((uid, event_date, ts, coverage, is_anom_iso_out, is_anom_lstm_out, blend))

    return pd.DataFrame(
        records,
        columns=["uid", "event_date", "event_time", "coverage", "is_anomaly_iso", "is_anomaly_lstm_user", "blend"],
    )


def replay_secuencial_referencia(df: pd.DataFrame, artifacts) -> pd.DataFrame:
    """Camino ORIGINAL sin batchear (update_lstm_buffer llama al modelo una
    vez por chunk) -- solo para --verify-parity sobre una muestra chica, no
    para la corrida real. Identico al Apendice de
    docs/general/gap_5a_dia_intermedio_20260826.md."""
    w_iso = artifacts.config["w_iso"]
    uid_col = df["uid"].to_numpy()
    time_col = df["time"].to_numpy()
    type_col = df["type"].to_numpy()
    uidtype_col = df["uidType"].to_numpy()
    country_col = df["location_country"].to_numpy()

    n = len(df)
    records = []
    start_idx = 0
    while start_idx < n:
        end_idx = start_idx
        current_uid = uid_col[start_idx]
        while end_idx < n and uid_col[end_idx] == current_uid:
            end_idx += 1

        iso_day = IsoDayState()
        lstm_state = LstmState()
        last_time = last_country = last_type = None
        total_events = 0

        for i in range(start_idx, end_idx):
            ts = pd.Timestamp(time_col[i])
            if ts.tzinfo is None:
                ts = ts.tz_localize("UTC")
            event_type = type_col[i]
            country = country_col[i]
            uid_type = uidtype_col[i]
            event_date = ts.date().isoformat()
            total_events += 1

            event = {"type": event_type, "time": ts.isoformat(), "location": {"countryCode": country}}
            iso_day, feature_dict = update_daily_aggregate(iso_day, event, event_date)
            iso_result = score_isoforest(feature_dict, artifacts)

            lstm_features = compute_lstm_event_features(
                ts.to_pydatetime(), event_type, country, last_time, last_country, last_type, artifacts.type_encoding,
            )
            lstm_state, _chunk = update_lstm_buffer(lstm_state, lstm_features, artifacts)
            last_time, last_country, last_type = ts.to_pydatetime(), country, event_type

            lstm_risk = compute_lstm_user_risk(lstm_state, artifacts)
            coverage = determine_coverage(uid_type, total_events, lstm_state.chunks_completed)

            if coverage == COBERTURA_COMPLETA:
                blend = float(
                    score_common.combine_weighted_average(
                        np.array([iso_result.risk_score_iso]), np.array([lstm_risk.lstm_risk_user]), w_iso
                    )[0]
                )
                is_anom_iso, is_anom_lstm = iso_result.is_anomaly, lstm_risk.is_anomaly_lstm_user
            else:
                blend = is_anom_iso = is_anom_lstm = None

            records.append((current_uid, event_date, ts, coverage, is_anom_iso, is_anom_lstm, blend))

        start_idx = end_idx

    return pd.DataFrame(
        records,
        columns=["uid", "event_date", "event_time", "coverage", "is_anomaly_iso", "is_anomaly_lstm_user", "blend"],
    )


def verificar_paridad(events_batched: pd.DataFrame, events_secuencial: pd.DataFrame) -> None:
    a = events_batched.reset_index(drop=True)
    b = events_secuencial.reset_index(drop=True)
    assert len(a) == len(b), f"filas distintas: batched={len(a)} secuencial={len(b)}"

    def mismatches(sa: pd.Series, sb: pd.Series) -> int:
        # None/NaN en ambos lados no es una discrepancia -- pandas compara
        # NaN != NaN como True, lo que de otro modo cuenta falsos mismatches
        # en filas COBERTURA_PARCIAL/SIN_SCORE (blend/flags en None de los dos lados).
        both_null = sa.isna() & sb.isna()
        return int(((sa != sb) & ~both_null).sum())

    blend_a, blend_b = a["blend"].astype(float), b["blend"].astype(float)
    both_present = blend_a.notna() & blend_b.notna()
    max_diff = (blend_a[both_present] - blend_b[both_present]).abs().max() if both_present.any() else 0.0
    mismatched_iso = mismatches(a["is_anomaly_iso"], b["is_anomaly_iso"])
    mismatched_lstm = mismatches(a["is_anomaly_lstm_user"], b["is_anomaly_lstm_user"])
    mismatched_coverage = mismatches(a["coverage"], b["coverage"])

    print("\n--- Verificacion de paridad (batched vs. secuencial original) ---")
    print(f"  eventos comparados: {len(a):,}")
    print(f"  diferencia maxima en blend (float): {max_diff:.2e}")
    print(f"  is_anomaly_iso distintos: {mismatched_iso}")
    print(f"  is_anomaly_lstm_user distintos: {mismatched_lstm}")
    print(f"  coverage distinto: {mismatched_coverage}")
    if max_diff > 1e-6 or mismatched_iso or mismatched_lstm or mismatched_coverage:
        print("  ADVERTENCIA: paridad NO exacta, revisar antes de confiar en el batching.")
    else:
        print("  OK: paridad exacta dentro de tolerancia de punto flotante (1e-6).")


def clasificar_dias(events: pd.DataFrame) -> pd.DataFrame:
    """Por (uid, event_date), solo entre eventos COBERTURA_COMPLETA:
    - day_iso_any / day_lstm_any: disparo de cada modelo en algun evento del dia
    - last_is_anom_iso / last_is_anom_lstm: flags del ULTIMO evento cronologico
      del dia (el que efectivamente sobreescribe last_day_score)
    - last_blend: blend del ultimo evento del dia
    """
    completa = events[events["coverage"] == COBERTURA_COMPLETA].copy()
    completa = completa.sort_values(["uid", "event_date", "event_time"])

    grouped = completa.groupby(["uid", "event_date"])
    day_rows = grouped.agg(
        day_iso_any=("is_anomaly_iso", "any"),
        day_lstm_any=("is_anomaly_lstm_user", "any"),
        last_is_anom_iso=("is_anomaly_iso", "last"),
        last_is_anom_lstm=("is_anomaly_lstm_user", "last"),
        last_blend=("blend", "last"),
        n_eventos_dia=("blend", "size"),
    ).reset_index()

    day_rows["piso_dispara"] = day_rows["day_iso_any"] | day_rows["day_lstm_any"]
    day_rows["ambos_modelos"] = day_rows["day_iso_any"] & day_rows["day_lstm_any"]
    day_rows["last_piso"] = day_rows["last_is_anom_iso"] | day_rows["last_is_anom_lstm"]
    return day_rows


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--limit-uids", type=int, default=None, help="Solo procesar los primeros N uids en orden alfabetico (ojo: la distribucion de eventos por uid esta muy sesgada, puede pegarle a un outlier -- preferir --uids para una muestra controlada).")
    parser.add_argument("--uids", type=str, default=None, help="Lista de uids separados por coma a procesar (muestra controlada, recomendado para validacion).")
    parser.add_argument("--verify-parity", action="store_true", help="Ademas corre el camino secuencial original (sin batchear) sobre la misma muestra y compara resultados. Solo tiene sentido con --limit-uids chico.")
    args = parser.parse_args()

    t_total0 = time.time()
    print("Cargando artefactos (IsolationForest + LSTM autoencoder)...")
    artifacts = _build_artifacts()

    uids = [u.strip() for u in args.uids.split(",")] if args.uids else None
    df = cargar_eventos_validos(limit_uids=args.limit_uids, uids=uids)

    t0 = time.time()
    event_rows, chunks_raw, uid_chunk_ranges = replay_pass1_recolectar(df, artifacts)
    t_pass1 = time.time() - t0
    print(f"Pasada 1 (bookkeeping + ISO): {t_pass1:.1f}s, {len(chunks_raw):,} chunks LSTM juntados")

    t0 = time.time()
    chunk_errors = score_chunks_batched(chunks_raw, artifacts)
    t_infer = time.time() - t0
    print(f"Inferencia LSTM batcheada: {t_infer:.1f}s ({len(chunks_raw):,} chunks, batch={BATCH_CHUNKS})")

    t0 = time.time()
    events = replay_pass2_ensamblar(event_rows, chunks_raw, uid_chunk_ranges, chunk_errors, artifacts)
    t_pass2 = time.time() - t0
    print(f"Pasada 2 (ensamblado): {t_pass2:.1f}s")

    t_total = time.time() - t_total0
    print(f"\nTiempo total (sin contar carga de artefactos/parquet): {t_pass1 + t_infer + t_pass2:.1f}s")
    print(f"Tiempo total del script: {t_total:.1f}s")

    if args.verify_parity:
        print("\nCorriendo camino secuencial original (sin batchear) para comparar...")
        t0 = time.time()
        events_secuencial = replay_secuencial_referencia(df, artifacts)
        print(f"  secuencial: {time.time() - t0:.1f}s")
        verificar_paridad(events, events_secuencial)

    events.to_parquet(OUT_DIR / "replay_events_full.parquet", index=False)
    print(f"\nEventos replayed: {len(events):,}, guardado en replay_events_full.parquet")

    days = clasificar_dias(events)
    days.to_parquet(OUT_DIR / "replay_days_classified.parquet", index=False)

    single_model_days = days[days["piso_dispara"] & ~days["ambos_modelos"]].copy()
    both_days = days[days["ambos_modelos"]].copy()

    print(f"\nTotal uid-dias en COBERTURA_COMPLETA: {len(days):,}")
    print(f"uid-dias con piso disparado por UN SOLO modelo: {len(single_model_days):,}")
    print(f"uid-dias con piso disparado por AMBOS modelos (excluidos del analisis A/B): {len(both_days):,}")

    diluidos = single_model_days[single_model_days["last_blend"] < ANCLA_PISO_MINIMO]
    print(f"\nDe los {len(single_model_days):,} dias de un solo modelo:")
    print(f"  Diluidos (last_blend < {ANCLA_PISO_MINIMO}): {len(diluidos):,} ({100*len(diluidos)/max(len(single_model_days),1):.1f}%)")

    cat_a = diluidos[diluidos["last_piso"]]
    cat_b = diluidos[~diluidos["last_piso"]]
    print(f"\n  Categoria A (ultimo evento SI dispara piso -- fix YA protege): {len(cat_a):,} ({100*len(cat_a)/max(len(diluidos),1):.1f}% de los diluidos)")
    print(f"  Categoria B (ultimo evento NO dispara, intermedio si -- fix NO protege): {len(cat_b):,} ({100*len(cat_b)/max(len(diluidos),1):.1f}% de los diluidos)")

    diluidos.to_parquet(OUT_DIR / "replay_diluidos_clasificados.parquet", index=False)
    print("\nGuardado replay_days_classified.parquet y replay_diluidos_clasificados.parquet")


if __name__ == "__main__":
    main()
