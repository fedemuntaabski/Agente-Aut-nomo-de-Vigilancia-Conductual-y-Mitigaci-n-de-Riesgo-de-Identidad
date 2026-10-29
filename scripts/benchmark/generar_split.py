"""Usuarios DEV / HOLDOUT de la evaluacion con dias reales de CLUE-LDS (sin escenarios construidos).

Usuarios = todos (clean_valid + clean_low_activity) con >= MIN_DIAS_POST dias activos despues del
corte temporal de IsoForest (2021-08-02 queda en train). Particion 50/50 por cuartil de volumen
pre-corte (seed fija); los usuarios de los splits TEST/VAL del LSTM con esos dias en clean_valid van
forzados a DEV (historico: eran las victimas del benchmark base). Es la misma particion que uso el
benchmark retirado (generar_escenarios.py, hasta el 29/10): si el manifest.json ya existe, se exige
que la lista coincida, para que HOLDOUT siga siendo el mismo conjunto ya usado.

Escribe data/benchmark/<run>/manifest.json (gitignorado), conservando `holdout_usos`.

    python scripts/benchmark/generar_split.py [--run ampliado] [--seed 42]
"""
from __future__ import annotations

import argparse
import glob
import hashlib
import json
import pickle
import random
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
CORTE = pd.Timestamp("2021-08-03", tz="UTC")  # 1er dia de test: IsoForest se entrena con date <= 2021-08-02
MIN_DIAS_POST = 5


def md5(path: Path) -> str:
    h = hashlib.md5()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def cargar(patron: str) -> tuple[pd.DataFrame, list[Path]]:
    files = [Path(f) for f in sorted(glob.glob(str(REPO / f"data/processed/{patron}.parquet")))]
    return pd.concat([pd.read_parquet(f, columns=["uid", "time"]) for f in files], ignore_index=True), files


def dias_post(df: pd.DataFrame) -> pd.Series:
    """Por uid: dias activos (UTC) post-corte."""
    post = df[df["time"] >= CORTE]
    return post["time"].dt.normalize().groupby(post["uid"]).nunique()


def dividir_dev_holdout(usuarios: list[str], volumen: dict[str, int], forzados: set[str],
                        seed: int) -> tuple[list[str], list[str]]:
    """50/50 por cuartil de log(eventos pre-corte); los forzados cuentan dentro de DEV."""
    rng = random.Random(seed)
    vol = pd.Series({u: np.log1p(volumen.get(u, 0)) for u in usuarios})
    estrato = pd.qcut(vol.rank(method="first"), 4, labels=False)
    dev, hold = [], []
    for e in range(4):
        miembros = sorted(estrato[estrato == e].index)
        fz = [u for u in miembros if u in forzados]
        resto = [u for u in miembros if u not in forzados]
        rng.shuffle(resto)
        n_dev = max(round(len(miembros) / 2) - len(fz), 0)
        dev += fz + resto[:n_dev]
        hold += resto[n_dev:]
    return sorted(dev), sorted(hold)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", default="ampliado")
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()
    out = REPO / "data" / "benchmark" / args.run
    out.mkdir(parents=True, exist_ok=True)

    valid, f_valid = cargar("clean_valid_*")
    low, f_low = cargar("clean_low_activity_*")
    todos = pd.concat([valid, low], ignore_index=True)
    n_valid, n_todos = dias_post(valid), dias_post(todos)
    pre = todos[todos["time"] < CORTE].groupby("uid").size()
    usuarios = sorted(n_todos[n_todos >= MIN_DIAS_POST].index)
    split = pickle.load(open(REPO / "scripts/models/lstm_split_users.pkl", "rb"))
    forzados = {u for u in set(split["test"]) | set(split["val"]) if n_valid.get(u, 0) >= MIN_DIAS_POST}
    dev, hold = dividir_dev_holdout(usuarios, pre.to_dict(), forzados, args.seed)
    print(f"usuarios={len(usuarios)} DEV={len(dev)} HOLDOUT={len(hold)} (forzados a DEV: {len(forzados)})")

    previo = out / "manifest.json"
    anterior = json.loads(previo.read_text(encoding="utf-8")) if previo.exists() else {}
    if anterior.get("dev") is not None:
        assert (anterior["dev"], anterior["holdout"]) == (dev, hold), "la particion no coincide con la ya usada"
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO, capture_output=True, text=True).stdout.strip()
    manifest = {
        "args": vars(args), "commit": commit, "corte": str(CORTE.date()),
        "parametros": {"min_dias_post": MIN_DIAS_POST},
        "victimas": usuarios, "dev": dev, "holdout": hold,
        "estratificacion": "cuartiles de log1p(eventos pre-corte), 50/50 por estrato, seed=args.seed, "
                           "usuarios TEST/VAL del LSTM (clean_valid) forzados a DEV",
        "dev_sha256": hashlib.sha256("\n".join(dev).encode()).hexdigest(),
        "holdout_sha256": hashlib.sha256("\n".join(hold).encode()).hexdigest(),
        "entradas_md5": {str(f.relative_to(REPO)).replace("\\", "/"): md5(f)
                         for f in f_valid + f_low + [REPO / "scripts/models/lstm_split_users.pkl"]},
        "holdout_usos": anterior.get("holdout_usos", []),
    }
    previo.write_text(json.dumps(manifest, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"escrito {previo}")


if __name__ == "__main__":
    main()
