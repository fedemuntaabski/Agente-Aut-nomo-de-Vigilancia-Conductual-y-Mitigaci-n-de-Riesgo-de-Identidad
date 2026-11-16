"""T4c (devolucion del 90 %): IsolationForest sin la variable de pais, en una raiz de artefactos aparte.

    python scripts/evidencia/iso_sin_pais.py --raiz data/sandbox/20261116/t4c/sin_pais [--con-pais]

Mismas celdas de Fase4_forest.ipynb (features escaladas de Fase3, corte fijo 2021-08-02, 200 arboles,
contamination 0,02, random_state 42), salvo que en train `n_distinct_countries` se reemplaza por su moda: un
arbol de aislamiento nunca corta por una variable constante, asi que el modelo no la usa en inferencia, sea
cual sea el valor que llegue. El scaler, las 8 columnas de la API y el contrato del evento no cambian.
`--con-pais` entrena igual pero con la columna real: control de que esta replica reproduce el modelo vigente.

Despues hay que correr, con PFI_OUTPUT_ROOT=<raiz>: fase6_sin_lstm.py, export_train_references.py --solo-iso y
export_iso_calibracion.py (los encadena `--completo`). Copia en la raiz el resto de los artefactos vigentes.
"""
import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
COLS = ["n_events", "n_distinct_types", "n_distinct_countries", "n_file_events", "n_login_events",
        "avg_hour", "off_hours_ratio", "type_entropy"]
COPIAR = ["data/feature/isoforest_features.parquet", "data/feature/scaler_isoforest.pkl", "data/feature/scaler_lstm.pkl",
          "data/feature/type_encoding.pkl", "data/feature/sequence_uid_map.pkl", "scripts/models/lstm_threshold.pkl",
          "scripts/models/lstm_autoencoder.keras", "models/score_hibrido/config_score_hibrido.json",
          "models/score_hibrido/lstm_user_mean_error_train_reference.pkl", "models/score_hibrido/markov_reference.json"]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raiz", type=Path, required=True)
    ap.add_argument("--con-pais", action="store_true")
    ap.add_argument("--completo", action="store_true", help="encadena fase6_sin_lstm y los dos export")
    args = ap.parse_args()
    raiz = (REPO / args.raiz).resolve()
    assert REPO / "data" / "sandbox" in raiz.parents, "la raiz tiene que estar bajo data/sandbox/"
    for rel in COPIAR:
        (raiz / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(REPO / rel, raiz / rel)

    os.environ["PFI_OUTPUT_ROOT"] = str(raiz)
    sys.path.insert(0, str(REPO / "scripts"))
    import _score_common as sc  # noqa: E402  (lee PFI_OUTPUT_ROOT al importar)
    import joblib  # noqa: E402
    import pandas as pd  # noqa: E402
    from sklearn.ensemble import IsolationForest  # noqa: E402

    df = pd.read_parquet(sc.FEATURE_DIR / "isoforest_features.parquet").sort_values("date").reset_index(drop=True)
    corte = sc.corte_para(df["date"])
    train = df["date"] <= corte
    x_train = df.loc[train, COLS].copy()
    if not args.con_pais:
        moda = x_train["n_distinct_countries"].mode().iloc[0]
        print(f"n_distinct_countries en train: {x_train['n_distinct_countries'].nunique()} valores, moda {moda} "
              f"({(x_train['n_distinct_countries'] == moda).mean():.4%} de los dias) -> constante")
        x_train["n_distinct_countries"] = moda
    modelo = IsolationForest(n_estimators=200, max_samples="auto", contamination=0.02, random_state=42, n_jobs=-1)
    modelo.fit(x_train.values)
    x_test = df.loc[~train, COLS].values
    res = df.loc[~train, ["uid", "date"]].copy()
    res["anomaly_score"] = modelo.decision_function(x_test)
    res["is_anomaly"] = modelo.predict(x_test) == -1
    sc.ISOFOREST_MODEL_DIR.mkdir(parents=True, exist_ok=True)
    joblib.dump(modelo, sc.ISOFOREST_MODEL_DIR / "isolation_forest.joblib")
    res.to_parquet(sc.ISOFOREST_MODEL_DIR / "isoforest_test_results.parquet", index=False)
    print(f"train hasta {corte}: {int(train.sum())} dias; test {len(res)} dias, anomalos {res['is_anomaly'].mean():.2%}")
    if not args.con_pais:
        # la variable no se usa: cambiarla en test no mueve ningun score
        x2 = df.loc[~train, COLS].copy()
        x2["n_distinct_countries"] = x2["n_distinct_countries"] * 7 + 3
        assert (abs(modelo.decision_function(x2.values) - res["anomaly_score"].to_numpy()) < 1e-12).all()
        print("verificado: cambiar n_distinct_countries no cambia decision_function")

    if args.completo:
        for paso in (["fase6_sin_lstm.py"], ["export_train_references.py", "--solo-iso"], ["export_iso_calibracion.py"]):
            subprocess.run([sys.executable, str(REPO / "scripts" / paso[0]), *paso[1:]], check=True, cwd=REPO / "scripts")


if __name__ == "__main__":
    main()
