"""D: arranque en frio (FPR >= alto en los primeros 3 dias activos de los usuarios que aparecen despues del corte,
sin HOLDOUT), procedimiento de data/sandbox/20261116/mejora/m2/frio_m2.py; el vigente debe reproducir 10,00 % (21/210).

    python scripts/revision/d_frio.py [--artifacts-dir RAIZ] [--percentil medio] [--d4]
"""
import argparse
import glob
import json
import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
os.environ.update(SCORING_TERCER_MODELO="", SCORING_FAKE_REDIS="1", SUPABASE_DB_URL="", SCORING_DETECTOR_NOVEDAD="",
                  SCORING_PAIS_NUEVO_NIVEL="")  # las variantes 3c (SCORING_CALIBRACION_SIEMPRE, SCORING_DECAY_SIN_DILUIR) se heredan
sys.path[:0] = [str(REPO / "scripts/benchmark"), str(REPO / "scripts"), str(Path(__file__).resolve().parent)]
import puntuar as P  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from app.scoring import markov_service as ms, ubicacion_service as us  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--artifacts-dir", type=Path, default=REPO)
ap.add_argument("--percentil", choices=["derecha", "medio"], default="derecha")
ap.add_argument("--d4", action="store_true")
ap.add_argument("--exclusiones", type=Path, default=None, help="P2: (uid, date, type) a excluir del agregado")
ap.add_argument("--arranque", type=float, default=None, help="item 7: sin historia, alerta solo con score >= T")
ap.add_argument("--umbral", type=float, default=None, help="P4: alerta = score con decaimiento >= umbral (sin piso)")
a_ = ap.parse_args()
if a_.percentil == "medio":
    def _rango_medio(raw, ref, higher_is_riskier):
        r = np.sort(ref if higher_is_riskier else -ref)
        q = np.asarray(raw if higher_is_riskier else -raw, float)
        return 100.0 * (np.searchsorted(r, q - 1e-9, "left") + np.searchsorted(r, q + 1e-9, "right")) / 2.0 / len(r)
    P.score_common.to_risk_percentile = _rango_medio

if a_.exclusiones is not None:
    _ex = pd.read_parquet(a_.exclusiones)
    _excl, _orig = set(zip(_ex.uid, _ex.date, _ex.type)), P.agregados_diarios

    def _agregados_sin_automatismo(g):
        keep = np.fromiter(((u, d, t) not in _excl for u, d, t in zip(g["uid"], g["time_str"].str[:10], g["type"])), bool, len(g))
        return _orig(g[keep]) if keep.any() else []
    P.agregados_diarios = _agregados_sin_automatismo

CORTE = pd.Timestamp("2021-08-02", tz="UTC")
sc = P.score_common
a = P.cargar_artefactos(a_.artifacts_dir.resolve())
cfg = a.config
umb = {k: tuple(v) for k, v in cfg["umbrales"].items()}
piso = cfg["regla_piso"]["nivel_minimo"]
p_cal = a_.artifacts_dir.resolve() / "models/score_hibrido/iso_calibracion.json"
nudos = ms.cargar_nudos_iso(p_cal if p_cal.exists() else None)
nivel_pais = us.nivel_pais_nuevo()
hold = set(json.loads((REPO / "data/benchmark/ampliado/manifest.json").read_text(encoding="utf-8"))["holdout"])
cols = ["uid", "time", "type", "id", "uidType", "location_country"]
fs = sorted(glob.glob(str(REPO / "data/processed/clean_valid_*.parquet"))) + sorted(glob.glob(str(REPO / "data/processed/clean_low_activity_*.parquet")))
ev = pd.concat([pd.read_parquet(f, columns=cols) for f in fs], ignore_index=True).drop_duplicates("id")
primero = ev.groupby("uid")["time"].min()
frio = set(primero[primero.dt.date > CORTE.date()].index) - hold
ev = P.preparar(ev[ev["uid"].isin(frio)].sort_values(["uid", "time", "id"], kind="mergesort").reset_index(drop=True))
filas = []
for uid, g in ev.groupby("uid", sort=True):
    primeros = sorted(g["time_str"].str[:10].unique())[:3]
    g = g[g["time_str"].str[:10].isin(primeros)]
    d = P.puntuar_iso(pd.DataFrame(P.agregados_diarios(g)), a).sort_values("date").reset_index(drop=True)
    dias, con = [], []
    for f in d["date"]:
        dias, c = ms.historia_iso(dias, f)
        con.append(c)
    con = np.asarray(con) | P.calibracion_service.calibracion_siempre()  # 3c-1
    s = np.where(con, sc.markov_calibrar(d["risk_iso"].to_numpy(), nudos), d["risk_iso"])
    pn = P.ubicacion_por_dia(g) if nivel_pais else {}
    z = P.decay(d["date"], np.asarray(s, float), cfg["vida_media_dias"])
    nd = [sc.assign_nivel_con_piso(x, y, False, umb, piso) for x, y in zip(z, d["anom_iso"])]
    if a_.d4:
        ndia = [sc.assign_nivel_con_piso(x, y, False, umb, piso) for x, y in zip(s, d["anom_iso"])]
        nd = [("medio" if (n in ("alto", "critico") and m not in ("alto", "critico")) else n) for n, m in zip(nd, ndia)]
    if a_.umbral is not None:
        nd = ["alto" if x >= a_.umbral else "bajo" for x in z]
    nd = [P.calibracion_service.limitar_arranque(n, x, c, a_.arranque) for n, x, c in zip(nd, z, con)]
    nd = [us.aplicar_piso(v, nivel_pais, umb) if pn.get((uid, f)) else v for v, f in zip(nd, d["date"])]
    if P.exposicion_service.detector_exposicion():  # 3d: mismos eventos con params (solo los 3 primeros dias)
        gx = pd.concat([pd.read_parquet(fx, columns=["uid", "time", "type", "id", "params_json"], filters=[("uid", "==", uid)])
                        for fx in fs], ignore_index=True).drop_duplicates("id").sort_values(["time", "id"], kind="mergesort")
        gx = gx[gx["time"].dt.strftime("%Y-%m-%d").isin(primeros)]
        xp = P.exposicion_eventos(gx)
        nd = [us.aplicar_piso(v, P.exposicion_service.NIVEL, umb) if xp.get((uid, f)) else v for v, f in zip(nd, d["date"])]
    filas += [(uid, f, n) for f, n in zip(d["date"], nd)]
df = pd.DataFrame(filas, columns=["uid", "date", "nivel"])
al = df.nivel.isin(["alto", "critico"])
rng = np.random.default_rng(0)
grup = [g.nivel.isin(["alto", "critico"]).to_numpy() for _, g in df.groupby("uid")]
bs = [np.concatenate([grup[i] for i in rng.integers(0, len(grup), len(grup))]).mean() for _ in range(1000)]
print(json.dumps({"artefactos": str(a_.artifacts_dir), "percentil": a_.percentil, "d4": a_.d4,
                  "exclusiones": str(a_.exclusiones) if a_.exclusiones else None, "umbral": a_.umbral, "arranque": a_.arranque, "usuarios": int(df.uid.nunique()),
                  "dias": len(df), "alertas": int(al.sum()), "fpr": round(float(al.mean()), 4),
                  "ic95": [round(float(q), 4) for q in np.quantile(bs, [.025, .975])]}))
