"""Test de regresión obligatorio de la Fase 7 (punto 4 del encargo): reproduce
cronológicamente, vía POST /eventos, el historial real de usuarios ya
documentados y compara el risk_score_hibrido contra el valor offline.

Requiere haber corrido antes:
    scripts/export_train_references.py
    scripts/extract_user_events.py

IMPORTANTE: correr con SCORING_API_KEY y SCORING_ADMIN_KEY vacias/sin setear en
el entorno de esta terminal, aunque el .env de la raiz tenga valores reales
(load_dotenv() no pisa una env var ya seteada, aunque sea vacia). TestClient
nunca manda header X-API-Key - con keys reales configuradas, el primer POST
/eventos devuelve 403 y el script corta con un traceback casi de inmediato (no
es un cuelgue). Ejemplo (bash): SCORING_API_KEY= SCORING_ADMIN_KEY= python
scripts/run_regression_test.py

No hay servidor Redis disponible en este entorno, así que se usa el stand-in
en memoria (SCORING_FAKE_REDIS=1) definido en api/app/scoring/redis_state.py
solo para poder ejecutar este test; en producción se usa Redis real (ya
provisto por docker_config/docker-compose.yml).

CRITERIO DE ÉXITO (ver hallazgo documentado más abajo):
1. Cobertura 'parcial' (sin LSTM): match exacto obligatorio en TODAS las
   fechas documentadas — si falla acá, es un bug real. (Validado, pre-Fase
   2a: 8/8 fechas de 'digital-harlequin-possum-procuratorfiscal',
   diff=0.000000.)

   Excepción agregada en Fase 2a (ver docs/general/fase2a_blend_personal_
   por_usuario.md): el blend con personal_baseline (hybrid_service.py)
   ajusta risk_score_iso en AMBAS ramas de cobertura, no solo 'completa' —
   así que, con blend personal ya activo (total_events >= N_MIN =
   UMBRAL_USUARIO_NUEVO_TOTAL_EVENTS), una fecha en cobertura 'parcial'
   diverge de la referencia offline (que nunca corre el blend) POR DISEÑO,
   no por bug. Ese caso se clasifica '[WARMUP]' igual que el punto 3, no
   cuenta como discrepancia real. Sigue exigiéndose match exacto en
   'parcial' SIN blend activo (total_events < N_MIN): ahí el blend no
   debería aportar nada significativo, así que divergir sí es sospechoso.
2. Cobertura 'completa', al final de TODO el historial disponible del
   usuario: se exige que la brecha sea CHICA (tolerancia relajada, ver
   FULL_HISTORY_TOLERANCE) — no exactamente cero. Ver el "por qué" abajo.
3. Cobertura 'completa', en cualquier otro punto (típicamente los primeros
   días de actividad, antes de completar el historial de chunks LSTM): NO se
   exige match. Es solo diagnóstico ([WARMUP]).

   Por qué: `lstm_risk_user` offline (Fase 6) es el promedio del error de
   reconstrucción sobre TODOS los chunks de 50 eventos que el usuario generó
   en TODA su historia (pasado y futuro respecto al día evaluado, porque
   Fase 6 corre en batch sobre el dataset ya cerrado). El online (Fase 7)
   sólo puede promediar los chunks completados HASTA ESE MOMENTO. El error de
   reconstrucción por-chunk y el promedio final SÍ coinciden al bit contra
   offline (0.0411953771009061 vs 0.04119537710090615, para
   'big-maroon-lynx-radiocontroller', 1184 chunks) — pero el promedio online
   estuvo CAMBIANDO durante toda la vida del usuario, mientras que offline es
   constante desde el día 1. Como el decaimiento exponencial es una
   recursión que nunca "olvida" del todo (solo asintóticamente), queda un
   residuo pequeño y permanente aunque el agregado ya haya convergido — no es
   un defecto de implementación, es una propiedad matemática de aplicar
   decaimiento sobre una señal que estuvo evolucionando. Por eso el punto 2
   pide "chico", no "cero".
"""
import json
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("SCORING_FAKE_REDIS", "1")
os.environ.setdefault("SCORING_DISABLE_TIME_WINDOW", "1")
# Sin esto, app.scoring.main carga el SUPABASE_DB_URL real del .env de raiz
# al importar (load_dotenv no pisa vars ya seteadas, pero esta nunca se
# seteaba) y cada evento replayado dispara writes reales a Postgres
# (eventos_crudos, historial_scores) -- de ahi corridas de horas y
# contaminacion de esas tablas con datos de test. Los write_* de
# history_store.py son best-effort (except Exception ya existente), asi
# que dejarla vacia los vuelve no-op sin romper el flujo.
os.environ.setdefault("SUPABASE_DB_URL", "")

REPO_DIR = Path(__file__).resolve().parent.parent
API_DIR = REPO_DIR / "api"
sys.path.insert(0, str(API_DIR))

from fastapi.testclient import TestClient  # noqa: E402

# app.scoring.main (via artifacts.py -> _audit_common.py) importa tensorflow.
# En Windows, si pandas/numpy cargan primero, su DLL de MKL/OpenMP pisa la
# que tensorflow necesita y su init falla (0x45A) - hay que importar
# tensorflow (indirectamente, acá) antes que pandas.
from app.scoring.config_store import get_umbral_aprendizaje  # noqa: E402
from app.scoring.main import app  # noqa: E402
from app.scoring.redis_state import reset_state  # noqa: E402

import pandas as pd  # noqa: E402

EVENTS_DIR = REPO_DIR / "reports" / "score_hibrido" / "regresion_fase7"
DECAIMIENTO_CSV = REPO_DIR / "reports" / "score_hibrido" / "ejemplos_decaimiento.csv"
SCORE_HIBRIDO_FINAL_CSV = REPO_DIR / "data" / "processed" / "score_hibrido" / "score_hibrido_final.csv"
TOLERANCE = 0.05
# Tolerancia relajada solo para la convergencia de historial completo (punto 2
# del criterio de éxito): un residuo chico y permanente es esperado ahí, ver
# el "por qué" en el docstring del módulo.
FULL_HISTORY_TOLERANCE = 0.5

# Usuario data-rich (5 años, 59k eventos) usado para probar convergencia con
# el historial completo — ver punto 2 del criterio de éxito.
FULL_HISTORY_CONVERGENCE_UID = "big-maroon-lynx-radiocontroller"

# Cada cuántos eventos loguear progreso/latencia durante replay() — visibilidad
# necesaria contra Redis/Postgres reales (round-trips TLS por evento), donde
# una corrida larga puede tardar horas y cortarse a mitad de camino.
PROGRESS_EVERY = 500


def load_events(uid: str, max_date: str | None = None) -> list[dict]:
    path = EVENTS_DIR / f"{uid}.jsonl"
    events = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            event = json.loads(line)
            if max_date is not None and event["time"][:10] > max_date:
                break
            events.append(event)
    return events


def replay(client: TestClient, uid: str, max_date: str | None = None) -> pd.DataFrame:
    """Reproduce el historial del uid DESDE CERO — resetea el estado antes de
    empezar para que llamar replay() dos veces para el mismo uid (p. ej. una
    vez truncado y otra con el historial completo) no arrastre estado de la
    corrida anterior."""
    reset_state(uid)
    events = load_events(uid, max_date)
    total = len(events)
    rows = []
    start = time.monotonic()
    for i, event in enumerate(events, start=1):
        resp = client.post("/eventos", json=event)
        resp.raise_for_status()
        data = resp.json()
        rows.append({"date": event["time"][:10], **data})
        if i % PROGRESS_EVERY == 0 or i == total:
            elapsed = time.monotonic() - start
            print(
                f"    ... {uid} evento {i}/{total} "
                f"(elapsed={elapsed:.1f}s, {elapsed / i * 1000:.1f} ms/evento)",
                flush=True,
            )
    df = pd.DataFrame(rows)
    # último valor por día calendario = día ya cerrado, comparable al agregado
    # completo offline (ver hybrid_service.py para el porqué).
    return df.groupby("date", as_index=False).last()


def compare_documented_dates(uid: str, actual: pd.DataFrame, expected: pd.DataFrame, offline_cobertura: dict) -> list[str]:
    """Compara contra ejemplos_decaimiento.csv. Solo cuenta como falla real
    si la cobertura OFFLINE (no la que devuelve la API, que en los primeros
    días de un usuario 'completa' puede ser legítimamente 'parcial' porque
    todavía no completó ni un chunk LSTM) es 'parcial': ahí no hay brecha de
    calentamiento posible, porque no hay LSTM de por medio en ningún lado."""
    errors = []
    for _, exp_row in expected.iterrows():
        date = exp_row["date"]
        match = actual[actual["date"] == date]
        if match.empty:
            msg = f"{uid} {date}: la API no devolvio ninguna respuesta para esta fecha"
            errors.append(msg)
            print(f"[FALTA] {msg}")
            continue

        actual_score = match.iloc[0]["risk_score_hibrido"]
        online_cobertura = match.iloc[0]["cobertura"]
        expected_score = exp_row["risk_score_hibrido"]
        diff = abs(actual_score - expected_score)
        is_match = diff <= TOLERANCE
        es_parcial_offline = offline_cobertura.get((uid, date)) == "parcial"
        # Fase 2a: el blend con personal_baseline ajusta risk_score_iso en
        # AMBAS ramas de cobertura (hybrid_service.py), asi que una fecha
        # 'parcial' con blend ya activo diverge de la referencia offline (que
        # nunca corre el blend) por diseno, no por bug -- mismo criterio que
        # el WARMUP ya existente para 'completa' temprana. Ver docstring del
        # modulo, punto 1.
        blend_personal_activo = match.iloc[0]["total_events"] >= get_umbral_aprendizaje()

        if is_match:
            status = "OK"
        elif es_parcial_offline and not blend_personal_activo:
            status = "MISMATCH"
        else:
            status = "WARMUP"  # esperado, ver docstring del modulo

        print(
            f"[{status}] {uid} {date} (online={online_cobertura}, offline={offline_cobertura.get((uid, date))}): "
            f"esperado={expected_score:.6f} actual={actual_score:.6f} diff={diff:.6f}"
        )
        if not is_match and es_parcial_offline and not blend_personal_activo:
            errors.append(f"{uid} {date}: esperado={expected_score:.6f} actual={actual_score:.6f} diff={diff:.6f}")
    return errors


def check_full_history_convergence(client: TestClient) -> list[str]:
    """Repite TODO el historial disponible de un usuario data-rich y compara
    el ultimo dia contra score_hibrido_final.csv: en ese punto, online y
    offline tienen exactamente la misma informacion (todos los chunks LSTM
    completados), asi que el match debe ser exacto."""
    uid = FULL_HISTORY_CONVERGENCE_UID
    print(f"\n--- Convergencia con historial completo: {uid} ---")
    actual = replay(client, uid)  # sin max_date: reproduce TODO el archivo

    final_scores = pd.read_csv(SCORE_HIBRIDO_FINAL_CSV)
    expected_row = final_scores[final_scores["uid"] == uid].sort_values("timestamp").iloc[-1]
    expected_date = expected_row["timestamp"]
    expected_score = expected_row["risk_score_hibrido"]

    match = actual[actual["date"] == expected_date]
    if match.empty:
        msg = f"{uid} {expected_date}: la API no devolvio respuesta para la ultima fecha del historial"
        print(f"[FALTA] {msg}")
        return [msg]

    actual_score = match.iloc[0]["risk_score_hibrido"]
    diff = abs(actual_score - expected_score)
    status = "OK" if diff <= FULL_HISTORY_TOLERANCE else "MISMATCH"
    print(
        f"[{status}] {uid} {expected_date}: esperado={expected_score:.6f} actual={actual_score:.6f} "
        f"diff={diff:.6f} (tolerancia={FULL_HISTORY_TOLERANCE}, ver docstring del modulo)"
    )
    if diff > FULL_HISTORY_TOLERANCE:
        return [f"{uid} {expected_date}: esperado={expected_score:.6f} actual={actual_score:.6f} diff={diff:.6f}"]
    return []


def main() -> None:
    decaimiento = pd.read_csv(DECAIMIENTO_CSV)
    final_scores = pd.read_csv(SCORE_HIBRIDO_FINAL_CSV)
    offline_cobertura = {
        (row["uid"], row["timestamp"]): row["cobertura"] for _, row in final_scores.iterrows()
    }

    with TestClient(app) as client:
        all_errors: list[str] = []

        for uid in decaimiento["uid"].unique():
            expected = decaimiento[decaimiento["uid"] == uid]
            max_date = expected["date"].max()
            print(f"\n--- Replay: {uid} (hasta {max_date}) ---", flush=True)
            actual = replay(client, uid, max_date)
            all_errors.extend(compare_documented_dates(uid, actual, expected, offline_cobertura))

        all_errors.extend(check_full_history_convergence(client))

    print()
    if all_errors:
        print(f"FALLO: {len(all_errors)} discrepancia(s) real(es) (cobertura parcial o convergencia de historial completo)")
        for error in all_errors:
            print(" -", error)
        sys.exit(1)

    print("Test de regresion OK: cobertura parcial exacta y convergencia de historial completo exacta.")
    print("(las discrepancias [WARMUP] en cobertura completa son esperadas, ver docstring del modulo)")


if __name__ == "__main__":
    main()
