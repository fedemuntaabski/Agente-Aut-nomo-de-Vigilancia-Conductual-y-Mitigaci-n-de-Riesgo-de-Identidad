"""Alternativas de tercer modelo frente a Markov, sobre el agregado usuario-dia (solo DEV, sin pais).

  python scripts/analysis/alternativas_tercer_modelo.py selftest
  python scripts/analysis/alternativas_tercer_modelo.py ecod       # ECOD (Li et al. 2022) en numpy sobre las 8 features ISO
  python scripts/analysis/alternativas_tercer_modelo.py umbral     # OR ISO/Markov con umbral por cuantil movil (90 dias)

Lee data/benchmark/ampliado/scores_v1.parquet y las salidas de markov_usuario.py (clue_online). Solo lectura.
Salidas en data/sandbox/20261028/alternativas/.
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from markov_usuario import auc, boot_auc  # noqa: E402

FEATS = ["n_events", "n_distinct_types", "n_distinct_countries", "n_file_events", "n_login_events",
         "avg_hour", "off_hours_ratio", "type_entropy"]
CORTE = "2021-08-02"
OUT = Path("data/sandbox/20261028/alternativas")
MK = Path("data/sandbox/20261028/markov")


def ecod_fit(X):
    return np.sort(X, axis=0)


def ecod_score(ref, X):
    """ECOD: suma por feature del max(-log cola izquierda, -log cola derecha) con la ECDF de train (skewness-aware
    simplificado: se toma la cola mas extrema). Devuelve tambien la feature dominante (explicacion)."""
    n = len(ref)
    izq = np.stack([np.searchsorted(ref[:, j], X[:, j], side="right") for j in range(X.shape[1])], 1) / (n + 1)
    der = np.stack([n - np.searchsorted(ref[:, j], X[:, j], side="left") for j in range(X.shape[1])], 1) / (n + 1)
    t = np.maximum(-np.log(np.clip(izq, 1 / (n + 1), 1)), -np.log(np.clip(der, 1 / (n + 1), 1)))
    return t.sum(1), t.argmax(1)


def ecod():
    OUT.mkdir(parents=True, exist_ok=True)
    sc = pd.read_parquet("data/benchmark/ampliado/scores_v1.parquet")
    dias = pd.read_parquet("data/benchmark/ampliado/dias_v1.parquet")
    ref = ecod_fit(dias.loc[dias["date"].astype(str) <= CORTE, FEATS].to_numpy(float))
    sc = sc[sc["pais"].isin(["sin_pais", "original"])].copy()
    sc["ecod"], sc["ecod_feat"] = ecod_score(ref, sc[FEATS].to_numpy(float))
    mundos = pd.read_parquet("data/benchmark/ampliado/mundos.parquet")
    vict = set(mundos.loc[mundos.bench == "DEV", "victima"])
    neg = sc[(sc.label == 0) & sc.uid.isin(vict) & (sc["date"].astype(str) > CORTE)].assign(victima=lambda d: d.uid)
    pos = sc[(sc.label == 1)].merge(mundos.loc[mundos.bench == "DEV", ["world_id"]], on="world_id")
    pos = pos.assign(victima=pos.uid)
    res = {"n_ref": int(len(ref)), "n_neg": int(len(neg)), "auc": {}}
    for esc, p in pos.groupby("escenario"):
        x = pd.concat([p, neg])
        res["auc"][esc] = {c: [round(v, 3) for v in boot_auc(x, c)] for c in ["ecod", "risk_iso", "hibrido_decay"]}
    res["feature_dominante_en_positivos"] = pos["ecod_feat"].map(dict(enumerate(FEATS))).value_counts().head(4).to_dict()
    (OUT / "resultados_ecod.json").write_text(json.dumps(res, indent=2))
    print(json.dumps(res, indent=2))


def umbral(ventana_dias=90, fpr=0.05, frac_iso=0.65):
    """Umbral por cuantil movil: para el dia d, umbral de cada detector = cuantil (1 - frac*fpr) de los scores de TODOS
    los usuarios en los dias reales [d - ventana, d) (sin etiquetas, solo dias observados antes). Mide FPR por trimestre
    en negativos DEV y recall por escenario. Compara con umbral fijo (DEV global)."""
    OUT.mkdir(parents=True, exist_ok=True)
    m = pd.concat([pd.read_parquet(MK / "s1_dev_online.parquet"), pd.read_parquet(MK / "s2s3_dev_online.parquet")])
    m = m.drop_duplicates(["world_id", "victima", "date", "label"])
    m["d"] = pd.to_datetime(m["date"])
    # poblacion de referencia: dias reales (negativos) de todos los uids con score markov (clue_test_z no tiene llr):
    # usamos los negativos DEV como poblacion observada (son dias reales de usuarios reales, sin etiqueta de ataque)
    ref = m[m.label == 0][["d", "risk_iso", "llr_markov"]].sort_values("d")
    fechas = np.sort(m["d"].unique())
    qa, qb = 1 - frac_iso * fpr, 1 - (1 - frac_iso) * fpr
    th = {}
    for d in fechas:
        w = ref[(ref.d < d) & (ref.d >= d - np.timedelta64(ventana_dias, "D"))]
        th[d] = (w.risk_iso.quantile(qa), w.llr_markov.quantile(qb)) if len(w) >= 200 else (np.nan, np.nan)
    t = m["d"].map(th)
    m["ta"], m["tb"] = t.str[0], t.str[1]
    m = m.dropna(subset=["ta"])
    m["alerta"] = (m.risk_iso > m.ta) | (m.llr_markov > m.tb)
    neg = m[m.label == 0]
    res = {"ventana_dias": ventana_dias, "fpr_objetivo": fpr, "frac_iso": frac_iso, "n_neg": int(len(neg)),
           "fpr_total": round(float(neg.alerta.mean()), 4),
           "fpr_por_trimestre": {str(k): round(float(v), 4) for k, v in neg.groupby(neg.d.dt.to_period("Q")).alerta.mean().items()},
           "fpr_hibrido_por_trimestre": {str(k): round(float(v), 4) for k, v in
                                         neg.groupby(neg.d.dt.to_period("Q")).hibrido_decay.apply(lambda s: (s >= 70).mean()).items()},
           "recall": {e: round(float(x.alerta.mean()), 3) for e, x in m[m.label == 1].groupby("escenario")},
           "recall_hibrido_alto": {e: round(float((x.hibrido_decay >= 70).mean()), 3) for e, x in m[m.label == 1].groupby("escenario")}}
    (OUT / "resultados_umbral_movil.json").write_text(json.dumps(res, indent=2))
    print(json.dumps(res, indent=2))


def validar_fpr(ventana_dias=90, fpr=0.05, frac_iso=0.65):
    """Validacion de FPR en usuarios nunca usados (protocolo: 13_ecod_y_umbral_movil.md §4)."""
    import markov_usuario as mu
    OUT.mkdir(parents=True, exist_ok=True)
    ev = mu.leer_clue(); K = mu.codificar(ev)
    todos = mu.dias_de(ev.copy())
    q = np.bincount(ev.loc[ev["time"].dt.date <= mu.CORTE, "type_id"], minlength=K) + 1.0; q /= q.sum()
    mu.POP = mu.Perfil(K, q).ajustar([x for ds in todos.values() for d, x in ds if d <= mu.CORTE])
    usados = set(pd.read_parquet("data/benchmark/ampliado/mundos.parquet")["victima"])
    filas = []
    for uid, ds in todos.items():
        if uid in usados:
            continue
        p, nd = mu.Perfil(K, q), 0
        for d, s in ds:
            if nd >= mu.MIN_DIAS_FIT and d > mu.CORTE:
                filas.append((uid, str(d), mu.Perfil.llr(p, s, mu.POP)[0]))
            p.ajustar([s]); nd += 1
    r = pd.DataFrame(filas, columns=["uid", "date", "llr_markov"])
    dias = pd.read_parquet("data/benchmark/ampliado/dias_v1.parquet", columns=["uid", "date", "risk_iso", "hibrido_decay"])
    r = r.merge(dias.assign(date=dias["date"].astype(str)), on=["uid", "date"], how="inner")
    r["d"] = pd.to_datetime(r["date"]); r = r.sort_values("d")
    qa, qb = 1 - frac_iso * fpr, 1 - (1 - frac_iso) * fpr
    th = {}
    for d in r["d"].unique():
        w = r[(r.d < d) & (r.d >= d - np.timedelta64(ventana_dias, "D"))]
        th[d] = (w.risk_iso.quantile(qa), w.llr_markov.quantile(qb)) if len(w) >= 200 else (np.nan, np.nan)
    t = r["d"].map(th); r["ta"], r["tb"] = t.str[0], t.str[1]; r = r.dropna(subset=["ta"])
    r["alerta"] = (r.risk_iso > r.ta) | (r.llr_markov > r.tb); r["hib"] = r.hibrido_decay >= 70
    tri = r.groupby(r.d.dt.to_period("Q"))
    res = {"usuarios": int(r.uid.nunique()), "dias": int(len(r)), "fpr_total": round(float(r.alerta.mean()), 4),
           "fpr_hibrido_total": round(float(r.hib.mean()), 4),
           "fpr_por_trimestre": {str(k): round(float(v), 4) for k, v in tri.alerta.mean().items()},
           "fpr_hibrido_por_trimestre": {str(k): round(float(v), 4) for k, v in tri.hib.mean().items()},
           "dias_por_trimestre": {str(k): int(v) for k, v in tri.size().items()}}
    (OUT / "resultados_validar_fpr.json").write_text(json.dumps(res, indent=2))
    print(json.dumps(res, indent=2))


def selftest():
    rng = np.random.default_rng(0)
    ref = ecod_fit(rng.normal(size=(1000, 2)))
    s, f = ecod_score(ref, np.array([[0.0, 0.0], [5.0, 0.0], [0.0, -5.0]]))
    assert s[1] > s[0] and s[2] > s[0] and f[1] == 0 and f[2] == 1, (s, f)
    assert abs(auc([1, 2], [0]) - 1) < 1e-12
    print("selftest OK", s.round(2), f)


if __name__ == "__main__":
    {"selftest": selftest, "ecod": ecod, "umbral": umbral, "validar_fpr": validar_fpr}[sys.argv[1]]()
