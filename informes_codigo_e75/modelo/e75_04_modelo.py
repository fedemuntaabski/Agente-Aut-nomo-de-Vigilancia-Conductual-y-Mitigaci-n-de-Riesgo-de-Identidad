"""E75 / 04: cifras del cap. 10 con el juego de modelos vigente (02/09 + refs 06/10).

Solo lectura. Importa SIN modificar los scripts del repo desde una copia verbatim
(mirror) en la carpeta temporal, porque esos scripts fijan REPO=parents[2] y curva_umbral
escribe en reports/. El mirror no tiene .env: nada real se puede leer. Toda salida
va a informes_codigo_e75/modelo/.

    E75_MIRROR=<mirror> .venv/Scripts/python informes_codigo_e75/modelo/e75_04_modelo.py {pearson|cuantiles|replay|curva|holdout}
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

MIRROR = Path(os.environ["E75_MIRROR"]).resolve()
OUT = Path(__file__).resolve().parent
for _k, _v in {
    "SCORING_FAKE_REDIS": "1", "REDIS_URL": "redis://127.0.0.1:1/0", "SCORING_DISABLE_SCHEDULER": "1",
    "SCORING_DISABLE_TIME_WINDOW": "1", "IAM_PROVIDER": "none", "SCORING_REPO_ROOT": str(MIRROR),
    "SUPABASE_DB_URL": "", "SUPABASE_URL": "", "SUPABASE_KEY": "", "UPSTASH_REDIS_REST_URL": "",
    "UPSTASH_REDIS_REST_TOKEN": "", "SCORING_API_KEY": "", "SCORING_ADMIN_KEY": "", "SCORING_AGENT_KEY": "",
    "SMTP_HOST": "", "GEMINI_API_KEY": "",
}.items():
    os.environ[_k] = _v
sys.path[:0] = [str(MIRROR / "scripts" / "analysis"), str(MIRROR / "scripts"), str(MIRROR / "scripts" / "benchmark")]

ESC = ["E1_exfiltracion", "E2_fuera_de_horario", "E3_cambio_pais", "E4_combinado"]


def pearson() -> None:
    import pickle

    import numpy as np
    import pandas as pd
    from scipy import stats

    import metricas_sin_etiquetas
    import x4_cifras_vigentes as x4
    from _score_common import to_risk_percentile

    x4.correlacion()  # conjunto 1: 234 uids con cobertura completa, todos los dias (metodo X4)

    # conjunto 2: el de la tabla (metricas_sin_etiquetas): uids en ambos parquets de test
    m, h = MIRROR / "scripts" / "models", MIRROR / "models" / "score_hibrido"
    iso = pd.read_parquet(m / "isoforest_test_results.parquet")
    lstm = pd.read_parquet(m / "lstm_test_results.parquet")
    iso_ref = np.asarray(pickle.load(open(h / "iso_train_reference.pkl", "rb")))
    lref = np.asarray(pickle.load(open(h / "lstm_user_mean_error_train_reference.pkl", "rb")))
    iso["risk_iso"] = to_risk_percentile(iso.anomaly_score.values, iso_ref, higher_is_riskier=False)
    comunes = sorted(set(iso.uid) & set(lstm.uid))
    r_iso = iso.groupby("uid").risk_iso.mean().loc[comunes]
    err = lstm.groupby("uid").reconstruction_error.mean().loc[comunes]
    r_lstm = to_risk_percentile(err.to_numpy(), lref, higher_is_riskier=True)
    pr, sp = stats.pearsonr(r_iso, r_lstm), stats.spearmanr(r_iso, r_lstm)
    print(f"\n== conjunto test (uids IF test y LSTM test) == n={len(comunes)} "
          f"pearson_r={pr[0]:.4f} p={pr[1]:.3g} spearman_rho={sp[0]:.4f} p={sp[1]:.3g}")
    d = iso[iso.uid.isin(comunes)]
    pr = stats.pearsonr(d.risk_iso, d.uid.map(dict(zip(comunes, r_lstm))))
    print(f"   contraste por uid-dia (pseudo-replicado): n={len(d)} pearson_r={pr[0]:.4f} p={pr[1]:.3g}")

    print("\n== metricas_sin_etiquetas.main() ==")
    metricas_sin_etiquetas.main()


def cuantiles() -> None:
    import pandas as pd

    s = pd.read_csv(MIRROR / "data/processed/score_hibrido/score_hibrido_final.csv", usecols=["uid", "risk_score_hibrido"])
    q = s.risk_score_hibrido.quantile([.5, .9, .95, .99])
    print(f"filas={len(s)} uids={s.uid.nunique()} media={s.risk_score_hibrido.mean():.2f} "
          + " ".join(f"p{int(k * 100)}={v:.2f}" for k, v in q.items()))


def replay() -> None:
    import pandas as pd

    import validacion_escenarios as ve

    cierre: dict[tuple[str, str], float] = {}
    orig = ve.correr

    def correr(client, eventos):  # registra el score de cierre de cada (uid, dia)
        out = orig(client, eventos)
        for e, r in zip(eventos, out):
            cierre[(e["uid"], e["time"][:10])] = r["risk_score_hibrido"]
        return out

    ve.correr = correr
    rd = OUT / "replay"
    sys.argv = ["validacion_escenarios.py", "--n-uids", "15", "--seed", "42", "--out-dir", str(rd)]
    ve.main()
    dn = pd.read_csv(rd / "dias_normales.csv")
    dn["risk_score_hibrido"] = [cierre[(u, d)] for u, d in zip(dn.uid, dn.date)]
    dn.to_csv(rd / "dias_normales_score.csv", index=False)
    print("dias_normales_score.csv:", len(dn), "filas, nulos score:", int(dn.risk_score_hibrido.isna().sum()))


def curva() -> None:
    import pandas as pd

    import curva_umbral as cu

    rd = OUT / "replay"
    res = pd.read_csv(rd / "resultados.csv")
    dn = pd.read_csv(rd / "dias_normales_score.csv")
    c = cu.detect(res)
    nota = cu.tasa_base(dn, c)  # con columna de score: curva completa
    grupos = {"total": dn, "completa": dn[dn.cobertura == "completa"], "parcial": dn[dn.cobertura == "parcial"]}
    for nombre, d in grupos.items():  # contraste por nivel (incluye regla_piso) en los dos puntos que existen
        c[f"nivel_{nombre}_pct"] = float("nan")
        c.loc[c.umbral == 70, f"nivel_{nombre}_pct"] = 100 * d.nivel.isin(["alto", "critico"]).mean()
        c.loc[c.umbral == 90, f"nivel_{nombre}_pct"] = 100 * (d.nivel == "critico").mean()
    c = c.round(2)
    c.to_csv(OUT / "curva_completa.csv", index=False)
    cu.grafico(c, OUT / "curva_umbral_completa")

    n = res.groupby("escenario").uid.nunique()
    nd = {k: len(v) for k, v in grupos.items()}
    lineas = ["| t | E1 | E2 | E3 | E4 | Días sin inyección (total) | Completa | Parcial |", "|---|---|---|---|---|---|---|---|"]
    for _, f in c.iterrows():
        cel = [f"{f[e + '_atribuible_pct']:.1f} ({round(f[e + '_atribuible_pct'] * n[e] / 100)}/{n[e]})" for e in ESC]
        base = [f"{f[f'base_{g}_pct']:.1f} ({round(f[f'base_{g}_pct'] * nd[g] / 100)}/{nd[g]})" for g in grupos]
        lineas.append(f"| {int(f.umbral)} | " + " | ".join(cel + base) + " |")
    (OUT / "curva_completa.md").write_text("\n".join(lineas) + "\n", encoding="utf8")
    print("\n".join(lineas))
    print("nota:", "; ".join(nota))
    print(c[["umbral"] + [f"nivel_{g}_pct" for g in grupos]].dropna().to_string(index=False))
    atr = res[res.atribuible_alto]
    print("\natribuibles >= alto:\n", atr[["uid", "escenario", "score_previo", "nivel_previo", "score_max", "nivel_max",
                                           "cobertura", "regla_piso", "top_features"]].to_string(index=False))


def holdout() -> None:
    import x4_cifras_vigentes as x4

    x4.precision_holdout()


if __name__ == "__main__":
    {"pearson": pearson, "cuantiles": cuantiles, "replay": replay, "curva": curva, "holdout": holdout}[sys.argv[1]]()
