"""F1 del sexto /goal (11f_protocolo_goal6.md): elegir el tercer modelo en tres dominios reales. Exploratorio.

    python scripts/analysis/tercer_modelo.py selftest
    python scripts/analysis/tercer_modelo.py lanl2015 SALIDA.json
    python scripts/analysis/tercer_modelo.py lanl2017 DIR_DIAS SALIDA.json
    python scripts/analysis/tercer_modelo.py clue SALIDA.json
"""
import glob
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score

REPO = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(REPO / "scripts"), str(REPO / "scripts" / "lanl"), str(REPO / "scripts" / "benchmark"), str(REPO / "scripts" / "analysis")]

MIN_DIAS, MEMORIA, VENTANA_N, MIN_MUESTRAS = 3, 90, 30, 50
VARIANTES = ("n1", "n2", "n3", "p")
ALFAS = (0.05, 0.01)


def novedad_dias(dias):
    """dias: iterable ordenado de (dia_int, df[user, recurso]) con pares unicos. Devuelve n, distintos y n3 por usuario-dia,
    solo con >= MIN_DIAS dias activos previos. N3 pesa con los conteos hasta el dia anterior."""
    vistos, nd, ur = defaultdict(dict), defaultdict(int), defaultdict(int)
    filas = []
    for dia, df in dias:
        U = len(vistos)
        nuevos_ur = []
        for u, recs in df.groupby("user", sort=False)["recurso"]:
            v = vistos[u]
            n, n3 = 0, 0.0
            for r in recs.to_numpy():
                ult = v.get(r)
                if ult is None:
                    nuevos_ur.append(r)
                if ult is None or dia - ult > MEMORIA:
                    n += 1
                    n3 += math.log((U + 1) / (ur[r] + 1))
                v[r] = dia
            if nd[u] >= MIN_DIAS:
                filas.append((u, dia, n, len(recs), n3))
            nd[u] += 1
        for r in nuevos_ur:
            ur[r] += 1
    return pd.DataFrame(filas, columns=["user", "day", "n1", "dist", "n3"])


def decaida(x, col="n1", semivida=3.0):
    x = x.sort_values(["user", "day"])
    u, d, v = x["user"].to_numpy(), x["day"].to_numpy(float), x[col].to_numpy(float)
    s = np.zeros(len(x))
    for i in range(len(x)):
        s[i] = v[i] if i == 0 or u[i] != u[i - 1] else v[i] + 0.5 ** ((d[i] - d[i - 1]) / semivida) * s[i - 1]
    return pd.Series(s, index=x.index)


def perfil_z(x, col):
    """z robusto contra los dias previos del usuario; NaN sin 3 dias previos."""
    x = x.sort_values(["user", "day"])
    out = np.full(len(x), np.nan)
    u, v = x["user"].to_numpy(), x[col].to_numpy(float)
    ini = 0
    for i in range(len(x)):
        if u[i] != u[ini]:
            ini = i
        h = v[ini:i]
        if len(h) >= MIN_DIAS:
            med = np.median(h)
            out[i] = (v[i] - med) / max(1.4826 * np.median(np.abs(h - med)), 0.1)
    return pd.Series(out, index=x.index)


def cuantil_movil(x, col, alfa, ventana=VENTANA_N, minimo=MIN_MUESTRAS):
    """Regla de la API: score > cuantil (1 - alfa) de los `ventana` dias previos, >= minimo muestras."""
    v, d = x[col].to_numpy(float), x["day"].to_numpy()
    al, ok = np.zeros(len(x), bool), np.zeros(len(x), bool)
    for dia in np.unique(d):
        ref = v[(d >= dia - ventana) & (d < dia)]
        ref = ref[~np.isnan(ref)]
        if len(ref) >= minimo:
            sel = d == dia
            ok[sel] = True
            al[sel] = np.nan_to_num(v[sel], nan=-np.inf) > float(np.quantile(ref, 1 - alfa))
    return al, ok


def ic_tasa(user, al, rng_seed=42, n_boot=1000):
    g = pd.DataFrame({"u": user, "a": al}).groupby("u")["a"].agg(["sum", "size"]).to_numpy()
    rng = np.random.default_rng(rng_seed)
    bs = [(lambda s: g[s, 0].sum() / g[s, 1].sum())(rng.integers(0, len(g), len(g))) for _ in range(n_boot)]
    return np.quantile(bs, [.025, .975]).round(4).tolist()


def lanl2015(salida):
    from alertado import bootstrap, eval_pred
    from clasificacion_lanl import individual
    from evaluar_lanl import CAL, DIR, ES_U, conjunto, umbral_movil  # noqa: F401

    def dias():
        for f in sorted(glob.glob(str(DIR / "auth" / "auth_dia_*.parquet"))):
            df = pd.read_parquet(f, columns=["user", "dst", "day"])
            df = df[df["user"].str.match(ES_U)]
            d = int(df["day"].iloc[0])
            yield d, df[["user", "dst"]].rename(columns={"dst": "recurso"}).drop_duplicates()
            print("dia", d, flush=True)

    nov = novedad_dias(dias())
    base = pd.read_parquet(DIR / "dias.parquet")
    # control: n1 debe coincidir con destinos_nuevos del script original
    from clasificacion_lanl import destinos_nuevos
    m = base[base.rareza.notna()].merge(nov, on=["user", "day"], how="inner")
    acuerdo = float((destinos_nuevos(m) == m.n1).mean())
    base = base.merge(nov, on=["user", "day"], how="left")
    base["n2"] = np.nan
    ok_n = base.n1.notna()
    base.loc[ok_n, "n2"] = decaida(base[ok_n])
    base["p"] = perfil_z(base, "log_n")
    res = {"control_n1_vs_rareza": round(acuerdo, 4)}
    for split in ("T_DEV", "U_DEV"):
        x = conjunto(base, split).reset_index(drop=True)
        uu, Wu = bootstrap(x)
        y = x["label"].to_numpy(bool)
        r = {"filas": int(len(x)), "positivos": int(y.sum()),
             "pr_auc": {c: round(float(average_precision_score(y, x[c].fillna(x[c].min()))), 4) for c in VARIANTES}}
        for alfa in ALFAS:
            _, ok = umbral_movil(x, alfa)
            for c in VARIANTES:
                ok = ok & cuantil_movil(x, c, alfa)[1]
            xo = x[ok].reset_index(drop=True)
            ev = lambda p: eval_pred(xo, p[ok], uu, Wu)  # noqa: E731
            iso2, mk2 = individual(x, "iso", alfa / 2), individual(x, "markov", alfa / 2)
            iso3, mk3 = individual(x, "iso", alfa / 3), individual(x, "markov", alfa / 3)
            q = {"filas_con_umbral": int(ok.sum()), "b_iso_markov": ev(iso2 | mk2)}
            for c in VARIANTES:
                q[c] = {"sola_alfa": ev(cuantil_movil(x, c, alfa)[0]),
                        "or3_presupuesto": ev(iso3 | mk3 | cuantil_movil(x, c, alfa / 3)[0]),
                        "or3_aditiva": ev(iso2 | mk2 | cuantil_movil(x, c, alfa)[0])}
            r[str(alfa)] = q
            print(split, alfa, flush=True)
        res[split] = r
    Path(salida).write_text(json.dumps(res, indent=1, default=str), encoding="utf-8")
    print("OK")


def lanl2017(dir_dias, salida):
    fs = sorted(Path(dir_dias).glob("wls_day-*.parquet"))[:30]
    t = pd.concat([pd.read_parquet(f, columns=["user", "day", "clase", "recurso", "n"]) for f in fs], ignore_index=True)
    t = t[t.user.str.match(r"^User\d+$")]
    assert t.day.max() <= 30
    vol = t.groupby(["user", "day"])["n"].sum().reset_index()
    vol["log_n"] = np.log1p(vol.n)
    vol["p"] = perfil_z(vol, "log_n")
    res = {"dias": [int(t.day.min()), int(t.day.max())]}
    for nombre, sel in (("destino", t.clase == "destino"), ("proceso", t.clase == "proceso"), ("ambos", t.clase.notna())):
        s = t.loc[sel, ["user", "day", "clase", "recurso"]].drop_duplicates()
        s = s.assign(recurso=s.clase.astype(str) + ":" + s.recurso.astype(str))[["user", "day", "recurso"]]
        x = novedad_dias((int(d), g[["user", "recurso"]]) for d, g in s.groupby("day", sort=True)).reset_index(drop=True)
        x["n2"] = decaida(x)
        x = x.merge(vol[["user", "day", "p"]], on=["user", "day"], how="left").reset_index(drop=True)
        r = {"usuario_dias": int(len(x))}
        for alfa in ALFAS:
            r[str(alfa)] = {}
            for c in VARIANTES:
                al, ok = cuantil_movil(x, c, alfa)
                r[str(alfa)][c] = {"fpr": round(float(al[ok].mean()), 4), "ic95": ic_tasa(x.user[ok].to_numpy(), al[ok]),
                                   "alertas_por_dia": round(float(pd.Series(al[ok]).groupby(x.day[ok].to_numpy()).sum().mean()), 1)}
        res[nombre] = r
        print(nombre, flush=True)
    Path(salida).write_text(json.dumps(res, indent=1), encoding="utf-8")
    print("OK")


def carpeta(paths, nivel):
    """Primeros `nivel` segmentos de path."""
    p = paths.str.strip("/").str.split("/", n=nivel, expand=True)
    p = p.iloc[:, :nivel].fillna("")
    s = p.iloc[:, 0]
    for i in range(1, p.shape[1]):
        s = s.where(p.iloc[:, i] == "", s + "/" + p.iloc[:, i])
    return s


def clue(salida):
    import _score_common as sc
    from ablacion_clue import ALTOS, fpr_semanal_p90, jaccard, nivel_variante
    dev = json.loads((REPO / "data/benchmark/ampliado/manifest.json").read_text(encoding="utf-8"))["dev"]
    fs = sorted(glob.glob(str(REPO / "data/processed/clean_valid_*.parquet"))) + sorted(glob.glob(str(REPO / "data/processed/clean_low_activity_*.parquet")))
    partes = []
    for f in fs:
        e = pd.read_parquet(f, columns=["uid", "time", "params_json"], filters=[("uid", "in", dev)])
        e["path"] = e.params_json.str.extract(r'"path": "([^"]+)"', expand=False)
        partes.append(e.drop(columns="params_json"))
        print(Path(f).name, len(e), flush=True)
    ev = pd.concat(partes, ignore_index=True)
    del partes
    ev["date"] = ev.time.dt.strftime("%Y-%m-%d")  # UTC: mismo date que scores (puntuar.py usa time_str[:10])
    ev["day"] = (pd.to_datetime(ev.date) - pd.Timestamp("2017-01-01")).dt.days
    vol = ev.groupby(["uid", "date", "day"]).size().rename("n").reset_index().rename(columns={"uid": "user"})
    vol["log_n"] = np.log1p(vol.n)
    vol["p"] = perfil_z(vol, "log_n")
    cfg = json.loads((REPO / "models/score_hibrido/config_score_hibrido.json").read_text(encoding="utf-8"))
    nudos = json.loads((REPO / "models/score_hibrido/markov_reference.json").read_text(encoding="utf-8"))["nudos"]
    sc_df = pd.read_parquet(REPO / "data/benchmark/ampliado/scores_g5_markov.parquet").sort_values(["uid", "date"]).reset_index(drop=True)
    sc_df["mk_cal"] = np.where(sc_df.risk_markov.notna(), sc.markov_calibrar(sc_df.risk_markov.fillna(0).to_numpy(), nudos), np.nan)
    sc_df["anom_mk"] = sc_df.risk_markov.fillna(0) >= 95
    sc_df["anom_iso"] = sc_df.anom_iso.astype(bool)
    base_al = sc_df.nivel_decay.isin(ALTOS).to_numpy()
    iso_al, mk_al = nivel_variante(sc_df, "risk_iso", "anom_iso", cfg), nivel_variante(sc_df, "mk_cal", "anom_mk", cfg)
    res = {"filas": int(len(sc_df)), "eventos": int(len(ev)), "con_path": round(float(ev.path.notna().mean()), 4),
           "base": {"fpr": round(float(base_al.mean()), 4), "p90": round(fpr_semanal_p90(sc_df, base_al), 4)}}

    def medir(x, nombre):
        x = x.reset_index(drop=True)
        r = {"usuario_dias_con_score": int(len(x)), "n1_cero": round(float((x.n1 == 0).mean()), 4)} if "n1" in x else {"usuario_dias_con_score": int(len(x))}
        for alfa in ALFAS:
            r[str(alfa)] = {}
            for c in [c for c in VARIANTES if c in x]:
                al, ok = cuantil_movil(x, c, alfa)
                a = x.assign(al=al & ok)[["user", "date", "al"]].rename(columns={"user": "uid"})
                nal = sc_df[["uid", "date"]].merge(a, on=["uid", "date"], how="left").al.fillna(False).to_numpy(bool)
                comb = base_al | nal
                top = pd.Series(nal).groupby(sc_df.uid.to_numpy()).sum().sort_values(ascending=False)
                r[str(alfa)][c] = {"sola_fpr": round(float(nal.mean()), 4), "alertas": int(nal.sum()), "fpr_combinada": round(float(comb.mean()), 4),
                                   "p90_combinada": round(fpr_semanal_p90(sc_df, comb), 4), "top5": round(float(top.head(5).sum() / max(nal.sum(), 1)), 4),
                                   "usuarios": int((top > 0).sum()), "nuevas_alertas": int((nal & ~base_al).sum()),
                                   "jaccard_iso": round(jaccard(nal, iso_al), 4), "jaccard_markov": round(jaccard(nal, mk_al), 4)}
        res[nombre] = r
        print(nombre, flush=True)

    for nivel in (1, 2):
        s = ev[ev.path.notna()].copy()
        s["recurso"] = carpeta(s.path, nivel)
        s = s[["uid", "day", "recurso"]].drop_duplicates().rename(columns={"uid": "user"}).sort_values("day")
        x = novedad_dias((int(d), g[["user", "recurso"]]) for d, g in s.groupby("day", sort=True)).reset_index(drop=True)
        x["n2"] = decaida(x)
        x = x.merge(vol[["user", "day", "date", "p"]], on=["user", "day"], how="left")
        medir(x, f"nivel{nivel}")
    Path(salida).write_text(json.dumps(res, indent=1), encoding="utf-8")
    print("OK")


def selftest():
    u = lambda *r: pd.DataFrame({"user": ["a"] * len(r), "recurso": list(r)})  # noqa: E731
    dias = [(1, u("x")), (2, u("x")), (3, u("y")), (4, u("x", "z")), (100, u("x"))]
    x = novedad_dias(dias)
    assert x.n1.tolist() == [1, 1] and x.dist.tolist() == [2, 1]  # z nuevo; x vencido tras 96 dias > MEMORIA
    x = pd.DataFrame({"user": ["a"] * 3, "day": [1, 2, 5], "n1": [1.0, 0.0, 0.0]})
    assert abs(decaida(x).iloc[2] - 0.5 ** (4 / 3)) < 1e-12
    x = pd.DataFrame({"user": ["a"] * 5, "day": range(5), "v": [1.0, 1.0, 1.0, 2.0, 1.0]})
    z = perfil_z(x, "v")
    assert z.isna().sum() == 3 and abs(z.iloc[3] - 10) < 1e-9
    x = pd.DataFrame({"day": [1] * 60 + [2] * 3, "s": list(range(60)) + [0.0, 58.0, 59.0]})
    al, ok = cuantil_movil(x, "s", 0.05)
    assert not ok[:60].any() and ok[60:].all() and al.sum() == 2  # cuantil 0,95 de 0..59 = 56,05
    assert carpeta(pd.Series(["/a/b/c", "/a"]), 2).tolist() == ["a/b", "a"]
    assert carpeta(pd.Series(["/a/b/c", "/a"]), 1).tolist() == ["a", "a"]
    print("selftest OK")


if __name__ == "__main__":
    a = sys.argv
    {"selftest": selftest, "lanl2015": lambda: lanl2015(a[2]), "lanl2017": lambda: lanl2017(a[2], a[3]), "clue": lambda: clue(a[2])}[a[1]]()
