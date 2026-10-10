"""RF-21: decision de promocion/hot-swap de un reentrenamiento, con un gate de
no-inferioridad sobre el benchmark de deteccion (DEV, nunca HOLDOUT).

Reemplaza la comparacion anterior (tasa de anomalias ISO y error medio LSTM
con `nuevo <= vigente`), que no media capacidad de deteccion y decidia por
diferencias del tamaño del ruido de entrenamiento
(docs/analysis/diagnostico_entrenamiento_modelos.md §F).

Candidato = artefactos recien entrenados en disco (REPO_ROOT). Vigente = el
respaldo que `reentrenamiento_scheduler.correr_reentrenamiento` hace antes del
pipeline. Los dos se puntuan con `scripts/benchmark/puntuar.py --artifacts-dir`
(subprocess, mismo mecanismo que el pipeline) sobre los mundos de
`data/benchmark/ampliado`, y se promueve solo si:
  (a) AUC media del hibrido de produccion (con decay) en los primarios sin pais
      (S2_k2, S2_k5, S2_k10, S3): candidato >= vigente - MARGEN_AUC;
  (b) FPR de nivel >= alto sobre los dias limpios post-corte de las victimas DEV:
      candidato <= vigente + MARGEN_FPR.
Fail-safe (no promueve, con motivo): faltan los mundos, el corte temporal del
candidato no es CORTE_TEMPORAL (dias DEV podrian haber pasado a train), o el
puntuado falla. Ver docs/analysis/sesion_cierre_modelos_20261008.md."""
from __future__ import annotations

import logging
import sys
import time
from pathlib import Path

import pandas as pd
from sklearn.metrics import roc_auc_score

from app.scoring import history_store
from app.scoring.artifacts import reload_artifacts
from app.scoring.paths import REPO_ROOT

logger = logging.getLogger(__name__)

BENCH_DIR = REPO_ROOT / "data" / "benchmark" / "ampliado"
PUNTUAR = REPO_ROOT / "scripts" / "benchmark" / "puntuar.py"
CORTE_TEMPORAL = "2021-08-02"  # Fase4 entrena con date <= corte
PRIMER_DIA_TEST = "2021-08-03"
PRIMARIOS = ("S2_k2", "S2_k5", "S2_k10", "S3")
NIVELES_ALTO = {"alto", "critico"}  # niveles de config_score_hibrido.json (40/70/90)
# Margenes fijados antes de correr nada, del orden de la variacion entre
# corridas/seeds observada en modelos_v2_20261008.md §4.6; sin calibracion propia.
MARGEN_AUC = 0.02
MARGEN_FPR = 0.01
MODELO = "benchmark_dev"  # valor de metricas_modelo.modelo para este gate


def precondicion(candidato: Path) -> str | None:
    """Motivo de fail-safe que impide evaluar, o None si se puede puntuar."""
    faltan = [p.name for p in (BENCH_DIR / "mundos.parquet", BENCH_DIR / "escenarios.parquet") if not p.exists()]
    if faltan:
        return f"faltan los mundos del benchmark en {BENCH_DIR} ({', '.join(faltan)})"
    test = candidato / "scripts" / "models" / "isoforest_test_results.parquet"
    if not test.exists():
        return f"no se puede verificar el corte temporal: falta {test}"
    primer = str(pd.read_parquet(test, columns=["date"])["date"].min())[:10]
    if primer != PRIMER_DIA_TEST:
        return (f"corte temporal del candidato distinto de {CORTE_TEMPORAL} (primer dia de test {primer}): "
                "dias DEV del benchmark podrian estar en train")
    return None


def metricas_benchmark(tag: str) -> dict:
    """AUC del hibrido con decay por primario sin pais y FPR >= alto en los
    negativos DEV, desde data/benchmark/ampliado/scores_<tag>.parquet."""
    s = pd.read_parquet(BENCH_DIR / f"scores_{tag}.parquet",
                        columns=["uid", "world_id", "victima", "escenario", "pais", "hibrido_decay", "nivel_decay"])
    neg = s[(s["world_id"] == -1) & s["victima"]]
    auc = {}
    for esc in PRIMARIOS:
        pos = s[(s["escenario"] == esc) & (s["pais"] == "sin_pais")]
        y = [1] * len(pos) + [0] * len(neg)
        auc[esc] = float(roc_auc_score(y, pd.concat([pos["hibrido_decay"], neg["hibrido_decay"]])))
    return {
        "auc_primarios": auc,
        "auc_media": sum(auc.values()) / len(auc),
        "fpr_alto": float(neg["nivel_decay"].isin(NIVELES_ALTO).mean()),
        "n_neg": int(len(neg)),
        "n_victimas": int(s.loc[s["world_id"] >= 0, "uid"].nunique()),
    }


def decidir(cand: dict, vig: dict) -> tuple[bool, str]:
    ok_a = cand["auc_media"] >= vig["auc_media"] - MARGEN_AUC
    ok_b = cand["fpr_alto"] <= vig["fpr_alto"] + MARGEN_FPR
    texto = (f"(a) AUC media primarios sin pais {cand['auc_media']:.4f} vs vigente {vig['auc_media']:.4f} "
             f"(minimo {vig['auc_media'] - MARGEN_AUC:.4f}): {'ok' if ok_a else 'NO'}; "
             f"(b) FPR >=alto negativos DEV {cand['fpr_alto']:.4f} vs vigente {vig['fpr_alto']:.4f} "
             f"(maximo {vig['fpr_alto'] + MARGEN_FPR:.4f}): {'ok' if ok_b else 'NO'}")
    return ok_a and ok_b, ("promueve: " if ok_a and ok_b else "rechaza: ") + texto


async def evaluar_gate(candidato: Path, vigente: Path) -> dict:
    """Puntua candidato y vigente sobre el benchmark DEV y decide. Nunca levanta:
    cualquier fallo es un fail-safe que no promueve."""
    from app.scoring.reentrenamiento_scheduler import ejecutar_pipeline_reentrenamiento

    t0 = time.monotonic()
    r: dict = {"pasa": False, "candidato": None, "vigente": None}
    try:
        motivo = precondicion(candidato)
    except Exception as exc:
        logger.exception("Gate de promocion: fallo la verificacion de precondiciones")
        motivo = f"fallo la verificacion de precondiciones: {exc!r}"
    if motivo is None:
        comandos = [[sys.executable, str(PUNTUAR), "--run", "ampliado", "--artifacts-dir", str(d), "--tag", f"gate_{rol}"]
                    for rol, d in (("candidato", candidato), ("vigente", vigente))]
        try:
            ok, detalle = await ejecutar_pipeline_reentrenamiento(comandos)
            if not ok:
                motivo = f"fallo el puntuado del benchmark: {detalle}"
            else:
                r["candidato"], r["vigente"] = metricas_benchmark("gate_candidato"), metricas_benchmark("gate_vigente")
                r["pasa"], motivo = decidir(r["candidato"], r["vigente"])
        except Exception as exc:
            logger.exception("Gate de promocion: fallo el puntuado o el calculo de metricas")
            motivo = f"fallo el puntuado del benchmark: {exc!r}"
    if not r["pasa"] and not motivo.startswith("rechaza"):
        motivo = f"no promueve (fail-safe): {motivo}"
    r["motivo"], r["segundos"] = motivo, round(time.monotonic() - t0, 1)
    return r


async def comparar_y_promover(reentrenamiento_id: int | None, respaldo: Path) -> tuple[bool, str]:
    """RF-21: evalua el gate (candidato en disco vs `respaldo`); si pasa hace
    hot-swap (reload_artifacts()). Registra las metricas de los dos y el motivo
    en metricas_modelo (modelo='benchmark_dev', requiere la migracion 010) y en
    historial_reentrenamientos.variacion_metrica."""
    r = await evaluar_gate(REPO_ROOT, respaldo)
    if r["pasa"]:
        reload_artifacts()
        logger.warning("comparar_y_promover: modelo nuevo promovido, hot-swap aplicado (%s)", r["motivo"])
    else:
        logger.info("comparar_y_promover: modelo nuevo NO promovido (%s)", r["motivo"])
    if r["candidato"] is not None:  # hubo puntuado: una fila por rol, vigente = el que queda cargado
        history_store.marcar_metrica_no_vigente(MODELO)
        for rol, es_vigente in (("candidato", r["pasa"]), ("vigente", not r["pasa"])):
            m = r[rol]
            history_store.write_metrica_modelo(MODELO, m["auc_media"], m["n_neg"], es_vigente,
                                               rol=rol, metricas=m, motivo=r["motivo"])
    else:  # fail-safe sin metricas: solo el motivo
        history_store.write_metrica_modelo(MODELO, None, None, False, rol="candidato", metricas=None, motivo=r["motivo"])
    detalle = f"{r['motivo']} [gate {r['segundos']}s]"
    if reentrenamiento_id is not None:
        history_store.update_variacion_metrica(reentrenamiento_id, detalle)
    return r["pasa"], detalle
