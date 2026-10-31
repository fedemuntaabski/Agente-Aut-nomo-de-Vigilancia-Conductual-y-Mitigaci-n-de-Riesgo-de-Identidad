"""RF-21: decision de promocion/hot-swap de un reentrenamiento, con un gate de
no-inferioridad sobre datos reales (dias de usuarios DEV, nunca HOLDOUT).

Solo datos reales (decision del autor, 29/10, docs/revision_modelos_20261028/36_revision_escenarios.md):
los escenarios construidos S1/S2/S3 y los controles S4-S7 se retiraron, junto con el flag SCORING_GATE.

Candidato = artefactos recien entrenados en disco (REPO_ROOT). Vigente = el
respaldo que `reentrenamiento_scheduler.correr_reentrenamiento` hace antes del
pipeline. Los dos se puntuan con `scripts/benchmark/puntuar.py --artifacts-dir`
(subprocess, mismo mecanismo que el pipeline) sobre los dias reales post-corte de
los usuarios DEV de `data/benchmark/ampliado/manifest.json`, y se promueve solo si:
  (1) FPR de nivel >= alto (hibrido con decay) en esos dias: candidato <= vigente + MARGEN_FPR;
  (2) estabilidad: p90 de esa FPR por semana: candidato <= vigente + MARGEN_FPR.
Desde P-87 (67_gate_novedad.md) el puntuado evalua el default completo, novedad de recurso incluida.
Fail-safe (no promueve, con motivo): falta el manifiesto, el corte temporal del
candidato no es CORTE_TEMPORAL (dias DEV podrian haber pasado a train), o el
puntuado falla. R-10: el SHA-256 de los artefactos de cada rol va en `metricas`."""
from __future__ import annotations

import hashlib
import json
import logging
import sys
import time
from pathlib import Path

import pandas as pd

from app.scoring import history_store, markov_service
from app.scoring.artifacts import ARTIFACT_PATHS, SCORE_HIBRIDO_MODEL_DIR, reload_artifacts
from app.scoring.paths import REPO_ROOT
from app.scoring.paths import REPO_ROOT as _RAIZ_ARTEFACTOS  # ARTIFACT_PATHS son absolutas bajo esta raiz

logger = logging.getLogger(__name__)

BENCH_DIR = REPO_ROOT / "data" / "benchmark" / "ampliado"
PUNTUAR = REPO_ROOT / "scripts" / "benchmark" / "puntuar.py"
CORTE_TEMPORAL = "2021-08-02"  # Fase4 entrena con date <= corte
PRIMER_DIA_TEST = "2021-08-03"
NIVELES_ALTO = {"alto", "critico"}  # niveles de config_score_hibrido.json (40/70/90)
# Margen fijado antes de correr nada, del orden de la variacion entre
# corridas/seeds observada en modelos_v2_20261008.md §4.6; sin calibracion propia.
MARGEN_FPR = 0.01
MODELO = "benchmark_dev"  # valor de metricas_modelo.modelo para este gate


def precondicion(candidato: Path) -> str | None:
    """Motivo de fail-safe que impide evaluar, o None si se puede puntuar."""
    manifest = BENCH_DIR / "manifest.json"
    if not manifest.exists() or not json.loads(manifest.read_text(encoding="utf-8")).get("dev"):
        return f"falta la lista de usuarios DEV en {manifest}"
    # H5: con SCORING_TERCER_MODELO=markov puntuar.py (subproceso, hereda el entorno) puntua el camino del flag
    if markov_service.usa_markov() and not (candidato / "models/score_hibrido/markov_reference.json").exists():
        return "SCORING_TERCER_MODELO=markov sin markov_reference.json en el candidato"
    if markov_service.camino() == "iso" and not (candidato / "models/score_hibrido/iso_calibracion.json").exists():
        return "SCORING_TERCER_MODELO=iso sin iso_calibracion.json en el candidato"
    test = candidato / "scripts" / "models" / "isoforest_test_results.parquet"
    if not test.exists():
        return f"no se puede verificar el corte temporal: falta {test}"
    primer = str(pd.read_parquet(test, columns=["date"])["date"].min())[:10]
    if primer != PRIMER_DIA_TEST:
        return (f"corte temporal del candidato distinto de {CORTE_TEMPORAL} (primer dia de test {primer}): "
                "dias DEV podrian estar en train")
    return None


def metricas_benchmark(tag: str) -> dict:
    """FPR >= alto (hibrido con decay) en los dias reales post-corte de los usuarios DEV y su p90 semanal,
    desde data/benchmark/ampliado/scores_<tag>.parquet."""
    s = pd.read_parquet(BENCH_DIR / f"scores_{tag}.parquet", columns=["uid", "date", "dev", "nivel_decay"])
    neg = s[s["dev"]]
    alto = neg["nivel_decay"].isin(NIVELES_ALTO)
    sem = alto.groupby(pd.to_datetime(neg["date"]).dt.to_period("W")).mean()
    return {
        "fpr_alto": float(alto.mean()),
        "fpr_alto_semana_p90": float(sem.quantile(0.9)),
        "n_semanas": int(len(sem)),
        "n_neg": int(len(neg)),
        "n_usuarios": int(neg["uid"].nunique()),
    }


def decidir(cand: dict, vig: dict) -> tuple[bool, str]:
    ok1 = cand["fpr_alto"] <= vig["fpr_alto"] + MARGEN_FPR
    ok2 = cand["fpr_alto_semana_p90"] <= vig["fpr_alto_semana_p90"] + MARGEN_FPR
    pasa = ok1 and ok2
    texto = (f"(1) FPR >=alto dias reales DEV {cand['fpr_alto']:.4f} vs vigente {vig['fpr_alto']:.4f} "
             f"(maximo {vig['fpr_alto'] + MARGEN_FPR:.4f}): {'ok' if ok1 else 'NO'}; "
             f"(2) p90 FPR semanal {cand['fpr_alto_semana_p90']:.4f} vs vigente {vig['fpr_alto_semana_p90']:.4f} "
             f"(maximo {vig['fpr_alto_semana_p90'] + MARGEN_FPR:.4f}): {'ok' if ok2 else 'NO'}")
    return pasa, ("promueve: " if pasa else "rechaza: ") + texto


def hashes_artefactos(raiz: Path) -> dict[str, str | None]:
    """R-10: SHA-256 de los artefactos que carga la API (y la referencia Markov), bajo `raiz` con el layout del
    repo. None si el archivo no existe."""
    rutas = {**ARTIFACT_PATHS, "markov_reference": SCORE_HIBRIDO_MODEL_DIR / "markov_reference.json",
             "iso_calibracion": SCORE_HIBRIDO_MODEL_DIR / "iso_calibracion.json"}
    out = {}
    for nombre, p in rutas.items():
        f = raiz / p.relative_to(_RAIZ_ARTEFACTOS)
        out[nombre] = hashlib.sha256(f.read_bytes()).hexdigest() if f.exists() else None
    return out


async def evaluar_gate(candidato: Path, vigente: Path) -> dict:
    """Puntua candidato y vigente sobre los dias reales DEV y decide. Nunca levanta:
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
                r["candidato"]["sha256"], r["vigente"]["sha256"] = hashes_artefactos(candidato), hashes_artefactos(vigente)
                r["pasa"], motivo = decidir(r["candidato"], r["vigente"])
        except Exception as exc:
            logger.exception("Gate de promocion: fallo el puntuado o el calculo de metricas")
            motivo = f"fallo el puntuado del benchmark: {exc!r}"
    if not r["pasa"] and not motivo.startswith("rechaza"):
        motivo = f"no promueve (fail-safe): {motivo}"
    r["motivo"], r["segundos"] = motivo, round(time.monotonic() - t0, 1)
    r["camino"] = {"lstm": "v1"}.get(markov_service.camino(), markov_service.camino())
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
            history_store.write_metrica_modelo(MODELO, m["fpr_alto"], m["n_neg"], es_vigente,
                                               rol=rol, metricas=m, motivo=r["motivo"])
    else:  # fail-safe sin metricas: solo el motivo
        history_store.write_metrica_modelo(MODELO, None, None, False, rol="candidato", metricas=None, motivo=r["motivo"])
    detalle = f"{r['motivo']} [gate {r['segundos']}s]"
    if reentrenamiento_id is not None:
        history_store.update_variacion_metrica(reentrenamiento_id, detalle)
    return r["pasa"], detalle
