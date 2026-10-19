"""Evaluacion controlada, paso 3: matriz de confusion y metricas de clasificacion por modelo.

Lee data/benchmark/<run>/scores_<tag>.parquet (salida de puntuar.py) y mundos.parquet.
Unidad: usuario-dia (modelos iso / lstm / hibrido / hibrido_decay) y chunk de 50 eventos (lstm_seq).
Etiqueta de referencia: `etiqueta` de mundos.parquet (run controlado); sin esa columna, todo mundo
es positivo (runs base/ampliado). Los dias originales de la victima son los negativos.

Umbral = el de produccion, sin ajustar (el predictor binario ya viene en el parquet):
    iso            anom_iso            IsolationForest.predict == -1
    lstm           anom_lstm           risk_lstm > 95 con >= 1 chunk cerrado
    hibrido(+decay) nivel in {alto, critico}   umbral 70 + regla_piso
    lstm_seq       err > lstm_threshold.pkl (p95 train; EXPLORATORIO: en produccion no decide nada)
Por cada escenario positivo: positivos del escenario vs. dias originales de SUS victimas.
Controles negativos (etiqueta 0): se reportan aparte (FP/TN), no se suman a los negativos para
no contar dos veces los mismos dias. Los scores son rankings (percentiles), no probabilidades.

    python scripts/benchmark/clasificacion.py --run controlado [--tag vigente] [--n-boot 300]
Salidas en data/benchmark/<run>/: reporte_{iso,lstm,hibrido}.md, predicciones_<modelo>.csv,
confusion_<tag>.csv.
"""
from __future__ import annotations

import argparse
import json
import pickle
import sys
import zlib
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score

sys.path.insert(0, str(Path(__file__).resolve().parent))
from metricas import ALTO, REPO, bootstrap, verificar_holdout  # noqa: E402

TASAS = ["precision", "recall", "f1", "especificidad", "accuracy", "balanced_accuracy", "roc_auc", "pr_auc"]
MODELOS = {  # nombre -> (columna de score, fn(df) -> bool de alerta, descripcion del umbral)
    "iso": ("risk_iso", lambda s: s["anom_iso"].astype(bool), "IsolationForest.predict == -1 (contamination 0.02)"),
    "lstm": ("risk_lstm", lambda s: s["anom_lstm"].fillna(False).astype(bool),
             "risk_lstm > 95 con >= 1 chunk cerrado"),
    "hibrido": ("hibrido", lambda s: s["nivel"].isin(ALTO), "nivel in {alto, critico} (umbral 70 + regla_piso)"),
    "hibrido_decay": ("hibrido_decay", lambda s: s["nivel_decay"].isin(ALTO),
                      "nivel_decay in {alto, critico} (umbral 70 + regla_piso, con decay)"),
}
REPORTES = {"iso": ["iso"], "lstm": ["lstm", "lstm_seq"], "hibrido": ["hibrido", "hibrido_decay"]}


def confusion(y, pred) -> dict:
    y, p = np.asarray(y, dtype=bool), np.asarray(pred, dtype=bool)
    return {"tp": int((y & p).sum()), "fp": int((~y & p).sum()), "tn": int((~y & ~p).sum()), "fn": int((y & ~p).sum())}


def tasas(c: dict) -> dict:
    """Metricas derivadas de la matriz; NaN (no 0) cuando el denominador es 0."""
    div = lambda a, b: a / b if b else float("nan")  # noqa: E731
    rec, esp = div(c["tp"], c["tp"] + c["fn"]), div(c["tn"], c["tn"] + c["fp"])
    return {"precision": div(c["tp"], c["tp"] + c["fp"]), "recall": rec, "f1": div(2 * c["tp"], 2 * c["tp"] + c["fp"] + c["fn"]),
            "especificidad": esp, "accuracy": div(c["tp"] + c["tn"], sum(c.values())),
            "balanced_accuracy": (rec + esp) / 2}


def calcular(y, score, pred) -> dict:
    d = tasas(confusion(y, pred))
    y = np.asarray(y, dtype=int)
    ambas = 0 < y.sum() < len(y)
    d["roc_auc"] = float(roc_auc_score(y, score)) if ambas else float("nan")
    d["pr_auc"] = float(average_precision_score(y, score)) if ambas else float("nan")
    return d


def rng_celda(seed: int, *clave: str) -> np.random.Generator:
    """RNG propio por celda (subconjunto, modelo, escenario): los IC no dependen del orden de las celdas."""
    return np.random.default_rng([seed, zlib.crc32("|".join(clave).encode())])


def evaluar(d: pd.DataFrame, score: str, pred: pd.Series, rng, n_boot: int) -> dict:
    """d = positivos + negativos de la celda (columna `label`, `uid`). Devuelve conteos, tasas e IC por victima.
    `n_boot_validas`: remuestreos con ambas clases (los otros dan AUC NaN y quantile los ignora)."""
    y, sc, pr = d["label"].to_numpy(), d[score].fillna(0.0).to_numpy(), pred.loc[d.index].to_numpy()
    por_uid = {u: g.to_numpy() for u, g in pd.Series(np.arange(len(d))).groupby(d["uid"].to_numpy())}
    ipos = {u: v[y[v] == 1] for u, v in por_uid.items()}
    ineg = {u: v[y[v] == 0] for u, v in por_uid.items()}
    victimas = [u for u, v in ipos.items() if len(v)]
    invalidas = [0]

    def fn(p, n):
        i = np.concatenate([p, n])
        r = calcular(y[i], sc[i], pr[i])
        invalidas[0] += np.isnan(r["roc_auc"])
        return r
    punto, lo, hi = bootstrap(ipos, ineg, victimas, fn, n_boot, rng)
    invalidas = invalidas[0] - int(np.isnan(punto["roc_auc"]))  # la 1a llamada es la estimacion puntual
    return {**confusion(y, pr), **punto, **{f"{k}_lo": v for k, v in lo.items()}, **{f"{k}_hi": v for k, v in hi.items()},
            "n_pos": int(y.sum()), "n_neg": int((y == 0).sum()), "n_victimas": len(victimas),
            "n_boot_validas": n_boot - invalidas}


def cargar(run: Path, tag: str) -> pd.DataFrame:
    s = pd.read_parquet(run / f"scores_{tag}.parquet")
    verificar_holdout(run, s, permitido=False)
    mundos = pd.read_parquet(run / "mundos.parquet")
    et = mundos.set_index("world_id")["etiqueta"] if "etiqueta" in mundos.columns else pd.Series(1, index=mundos["world_id"])
    s["label"] = s["world_id"].map(et).fillna(0).astype(int)  # world_id -1 (dia original) -> 0
    return s


def celdas(s: pd.DataFrame, seed: int, n_boot: int) -> pd.DataFrame:
    """Una fila por (subconjunto, modelo, escenario). 'TODOS' = todos los positivos juntos."""
    filas = []
    subs = {"todas": s, "sin_insample_v1": s[s["split"] != "train"]}  # excluye victimas del train del LSTM v1
    for sub_n, sub in subs.items():
        orig = sub[sub["world_id"] == -1]
        esc_pos = sorted(set(sub.loc[(sub["world_id"] >= 0) & (sub["label"] == 1), "escenario"]))
        for m, (col, fpred, _) in MODELOS.items():
            pred = fpred(sub)
            for esc in ["TODOS"] + esc_pos:
                pos = sub[(sub["label"] == 1) & ((sub["escenario"] == esc) | (esc == "TODOS"))]
                if pos.empty:
                    continue
                d = pd.concat([pos, orig[orig["uid"].isin(pos["uid"])]])
                filas.append({"subconjunto": sub_n, "modelo": m, "escenario": esc, "unidad": "usuario-dia",
                              **evaluar(d, col, pred, rng_celda(seed, sub_n, m, esc), n_boot)})
        ctr = sub[(sub["world_id"] >= 0) & (sub["label"] == 0)]  # controles negativos
        for m, (_, fpred, _) in MODELOS.items():
            pred = fpred(sub)
            for esc in sorted(set(ctr["escenario"])):
                g = ctr[ctr["escenario"] == esc]
                filas.append({"subconjunto": sub_n, "modelo": m, "escenario": esc, **confusion(np.zeros(len(g)), pred.loc[g.index]),
                              "unidad": "usuario-dia", "n_pos": 0, "n_neg": len(g), "n_victimas": g["uid"].nunique(),
                              "especificidad": float((~pred.loc[g.index]).mean())})
    return pd.DataFrame(filas)


def seq_celdas(run: Path, tag: str, umbral: float, seed: int, n_boot: int, split: pd.Series) -> pd.DataFrame:
    q = pd.read_parquet(run / f"secuencias_{tag}.parquet")
    q["split"] = q["uid"].map(split)
    q["pred"] = q["err"] > umbral
    filas = []
    for sub_n, sub in {"todas": q, "sin_insample_v1": q[q["split"] != "train"]}.items():
        orig = sub[sub["world_id"] == -1]
        for esc in ["TODOS"] + sorted(set(sub.loc[sub["label"] == 1, "escenario"])):
            pos = sub[(sub["label"] == 1) & ((sub["escenario"] == esc) | (esc == "TODOS"))]
            if pos.empty:
                continue
            d = pd.concat([pos, orig[orig["uid"].isin(pos["uid"])]]).reset_index(drop=True)
            filas.append({"subconjunto": sub_n, "modelo": "lstm_seq", "escenario": esc,
                          "unidad": "chunk-50-eventos",
                          **evaluar(d, "err", d["pred"], rng_celda(seed, sub_n, "lstm_seq", esc), n_boot)})
    return pd.DataFrame(filas)


def md_tabla(df: pd.DataFrame, cols: list[str]) -> str:
    f = lambda v: "n/d" if isinstance(v, float) and np.isnan(v) else (f"{v:.3f}" if isinstance(v, float) else str(v))  # noqa: E731
    return "\n".join(["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)] +
                     ["| " + " | ".join(f(r[c]) for c in cols) + " |" for _, r in df.iterrows()])


def reporte(nombre: str, modelos: list[str], c: pd.DataFrame, umbrales: dict, cabecera: str) -> str:
    out = [f"# Reporte {nombre}", "", cabecera, ""]
    for m in modelos:
        out += [f"## {m}", f"Umbral: {umbrales[m]}", ""]
        for sub in ("sin_insample_v1", "todas"):
            t = c[(c["modelo"] == m) & (c["subconjunto"] == sub)]
            if t.empty:
                continue
            nota = "" if sub == "sin_insample_v1" else " (incluye victimas en train del LSTM v1: optimista para el LSTM)"
            pos, ctr = t[t["n_pos"] > 0], t[t["n_pos"] == 0]
            out += [f"### Subconjunto `{sub}`{nota}", "", md_tabla(pos, ["unidad", "escenario", "tp", "fp", "tn", "fn", "precision", "recall", "f1", "especificidad",
                                                                        "accuracy", "balanced_accuracy", "roc_auc", "pr_auc", "n_victimas", "n_boot_validas"]), ""]
            if not ctr.empty:
                out += ["Controles negativos (etiqueta 0):", "", md_tabla(ctr, ["escenario", "fp", "tn", "especificidad", "n_neg"]), ""]
    return "\n".join(out)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", default="controlado")
    ap.add_argument("--tag", default="vigente")
    ap.add_argument("--n-boot", type=int, default=300)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--lstm-threshold", type=Path, default=REPO / "scripts/models/lstm_threshold.pkl")
    args = ap.parse_args()
    run = REPO / "data" / "benchmark" / args.run
    s = cargar(run, args.tag)
    c = celdas(s, args.seed, args.n_boot)
    mundos = pd.read_parquet(run / "mundos.parquet")
    split = mundos.drop_duplicates("victima").set_index("victima")["split"]
    umbral_seq = float(pickle.load(open(args.lstm_threshold, "rb")))
    c = pd.concat([c, seq_celdas(run, args.tag, umbral_seq, args.seed, args.n_boot, split)], ignore_index=True)
    c.to_csv(run / f"confusion_{args.tag}.csv", index=False)

    umbrales = {m: v[2] for m, v in MODELOS.items()} | {"lstm_seq": f"err > {umbral_seq:.5f} (lstm_threshold.pkl, p95 train; exploratorio)"}
    ip = run / f"integridad_{args.tag}.json"
    integ = ("artefactos SHA-256 antes == despues: " + str(json.loads(ip.read_text())["iguales"])) if ip.exists() else "integridad: NO verificada (falta integridad_*.json)"
    man = run / "manifest.json"
    cab = (f"Run `{args.run}`, tag `{args.tag}`, seed {args.seed}, n_boot {args.n_boot}. {integ}. "
           f"Manifest: `{man.relative_to(REPO)}`. IC 95% por bootstrap sobre victimas en el CSV. "
           "Scores = percentiles de ranking, no probabilidades. Un buen resultado vale para estos escenarios, no para anomalias reales desconocidas.")
    for nombre, modelos in REPORTES.items():
        (run / f"reporte_{nombre}.md").write_text(reporte(nombre, modelos, c, umbrales, cab), encoding="utf-8")
    for m, (col, fpred, _) in MODELOS.items():
        p = fpred(s)
        r = pd.DataFrame({"world_id": s["world_id"], "uid": s["uid"], "date": s["date"], "escenario": s["escenario"],
                          "etiqueta": s["label"], "score": s[col], "umbral": umbrales[m], "prediccion": p.astype(int)})
        r["resultado"] = np.select([(r.etiqueta == 1) & (r.prediccion == 1), (r.etiqueta == 0) & (r.prediccion == 1),
                                    (r.etiqueta == 0) & (r.prediccion == 0)], ["TP", "FP", "TN"], "FN")
        r.to_csv(run / f"predicciones_{m}.csv", index=False)
    print(c[(c["subconjunto"] == "sin_insample_v1") & (c["escenario"] == "TODOS")][
        ["modelo", "tp", "fp", "tn", "fn", "precision", "recall", "f1", "especificidad", "roc_auc"]].to_string())
    print(f"escrito en {run}")


if __name__ == "__main__":
    main()
