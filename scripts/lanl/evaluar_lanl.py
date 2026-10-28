"""F4b del /goal: LANL 2015 con el red team real (protocolo docs/revision_modelos_20261028/11_protocolo.md §3).

Lee los parquet diarios de `extraer_auth.py` de a uno (nunca todo junto) y calcula por usuario-dia y usuario-hora:
  - variables por tasa para ISO (se ajusta con los dias 1-3, sin etiquetas),
  - Markov en linea (simbolo = PC destino | logon type, orden 1, alfa 1, perfil con los dias anteriores, LLR contra la
    poblacion de los dias 1-3),
  - rareza de destino (PC destino nunca visto por el usuario).
Despues evalua (ROC-AUC, PR-AUC, recall con FPR 1 y 5 %, OR con umbral por cuantil movil, tiempo a la primera alerta)
con IC bootstrap por usuario. Salidas en data/sandbox/20261028/lanl/.

    python scripts/lanl/evaluar_lanl.py selftest
    python scripts/lanl/evaluar_lanl.py puntuar  REDTEAM.gz        # -> dias.parquet, horas.parquet
    python scripts/lanl/evaluar_lanl.py evaluar  T_DEV|U_DEV       # libre
    python scripts/lanl/evaluar_lanl.py evaluar  T_HOLDOUT|U_HOLDOUT   # una sola vez cada uno (candado)
"""
import glob
import hashlib
import json
import math
import re
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.metrics import average_precision_score, roc_auc_score

DIR = Path("data/sandbox/20261028/lanl")
CAL = 3          # dias de calentamiento (ISO y poblacion del Markov); no se evaluan
MIN_DIAS = 3     # dias activos previos para Markov y rareza
ALPHA = 1.0
VENTANA = 7      # dias del cuantil movil
LOGON = ["Network", "Interactive", "RemoteInteractive"]
FEATS = ["log_n", "n_por_hora", "horas", "log_dst", "log_src", "frac_falla", "frac_network", "frac_interactive",
         "frac_remoteinteractive", "frac_otro_logon", "frac_ntlm", "frac_kerberos", "frac_0_6"]
DET = ["iso", "markov", "rareza"]
ES_U = re.compile(r"^U\d+@")


def features(df, por):
    """Variables por tasa de autenticacion agregadas por `por` (['user'] o ['user','hour'])."""
    w = df["n"].astype(float)
    x = pd.DataFrame({k: df[k] for k in por})
    x["n"] = w
    x["falla"] = w * (df["ok"] != "Success")
    for lt in LOGON:
        x[lt] = w * (df["logon_type"] == lt)
    x["ntlm"] = w * (df["auth_type"] == "NTLM")
    x["kerb"] = w * (df["auth_type"] == "Kerberos")
    x["h06"] = w * (df["hour"] < 6)
    g = x.groupby(por).sum()
    f = pd.DataFrame(index=g.index)
    horas = df.groupby(por)["hour"].nunique()
    f["log_n"] = np.log1p(g["n"])
    f["n_por_hora"] = g["n"] / horas
    f["horas"] = horas
    f["log_dst"] = np.log1p(df.groupby(por)["dst"].nunique())
    f["log_src"] = np.log1p(df.groupby(por)["src"].nunique())
    f["frac_falla"] = g["falla"] / g["n"]
    for lt in LOGON:
        f[f"frac_{lt.lower()}"] = g[lt] / g["n"]
    f["frac_otro_logon"] = 1 - g[LOGON].sum(1) / g["n"]
    f["frac_ntlm"] = g["ntlm"] / g["n"]
    f["frac_kerberos"] = g["kerb"] / g["n"]
    f["frac_0_6"] = g["h06"] / g["n"]
    return f.reset_index()


class Markov:
    """Conteos dispersos de transicion. Simbolos enteros; -1 = inicio de dia."""

    def __init__(self):
        self.t = defaultdict(lambda: defaultdict(int))
        self.r = defaultdict(int)

    def sumar(self, seq):
        prev = -1
        for b in seq:
            self.t[prev][b] += 1; self.r[prev] += 1; prev = b

    def logp(self, a, b, qb):
        return math.log((self.t[a].get(b, 0) + ALPHA * qb) / (self.r.get(a, 0) + ALPHA))


def contribuciones(seq, user, pop, q):
    """log p_pob - log p_usuario por transicion (inicio -> s0, s0 -> s1, ...)."""
    out, prev = [], -1
    for b in seq:
        qb = q(b)
        out.append(pop.logp(prev, b, qb) - user.logp(prev, b, qb)); prev = b
    return out


def puntuar(redteam):
    rt = pd.read_csv(redteam, names=["t", "user", "src", "dst"])
    rt["day"] = (rt.t - 1) // 86400 + 1; rt["hour"] = ((rt.t - 1) % 86400) // 3600
    lab_d = set(zip(rt.user, rt.day)); lab_h = set(zip(rt.user, rt.day, rt.hour))
    vocab = {}
    pop, uni = Markov(), defaultdict(int)
    perfiles, vistos, nd = {}, defaultdict(set), defaultdict(int)
    dias, horas = [], []
    archivos = sorted(glob.glob(str(DIR / "auth" / "auth_dia_*.parquet")))
    n_uni = [0]

    def q(b):  # unigrama poblacional suavizado (+1), con masa para lo no visto
        return (uni.get(b, 0) + 1.0) / (n_uni[0] + len(vocab) + 1.0)

    for f in archivos:
        df = pd.read_parquet(f)
        df = df[df["user"].str.match(ES_U)]
        d = int(df["day"].iloc[0])
        df["tok"] = (df["dst"] + "|" + df["logon_type"]).map(lambda s: vocab.setdefault(s, len(vocab)))
        df = df.sort_values(["user", "t_min"], kind="stable")
        fd, fh = features(df, ["user"]), features(df, ["user", "hour"])
        fd["day"] = d; fh["day"] = d
        md, mh, rd, rh = {}, {}, {}, {}
        for u, g in df.groupby("user", sort=False):
            tok, hr, dst = g["tok"].to_numpy(), g["hour"].to_numpy(), g["dst"].to_numpy()
            keep = np.r_[True, tok[1:] != tok[:-1]]  # colapsa simbolos consecutivos iguales
            seq, hseq = tok[keep].tolist(), hr[keep]
            if d > CAL and nd[u] >= MIN_DIAS:
                c = np.array(contribuciones(seq, perfiles[u], pop, q))
                md[u] = float(c.mean())
                for h in np.unique(hseq):
                    mh[(u, h)] = float(c[hseq == h].mean())
                nuevos = set(dst) - vistos[u]
                rd[u] = len(nuevos) + len(nuevos) / max(1, len(set(dst)))
                vis = set(vistos[u])
                for h in np.unique(hr):
                    dh = set(dst[hr == h]); nn = dh - vis
                    rh[(u, h)] = len(nn) + len(nn) / len(dh); vis |= dh
            if d <= CAL:
                pop.sumar(seq)
                for b in seq:
                    uni[b] += 1
                n_uni[0] += len(seq)
            perfiles.setdefault(u, Markov()).sumar(seq)
            vistos[u].update(dst); nd[u] += 1
        fd["nd"] = fd["user"].map(nd) - 1
        fd["markov"] = fd["user"].map(md); fd["rareza"] = fd["user"].map(rd)
        k = list(zip(fh["user"], fh["hour"]))
        fh["markov"] = [mh.get(x) for x in k]; fh["rareza"] = [rh.get(x) for x in k]
        fh["nd"] = fh["user"].map(nd) - 1
        fd["label"] = [(u, d) in lab_d for u in fd["user"]]
        fh["label"] = [(u, d, h) in lab_h for u, h in k]
        dias.append(fd); horas.append(fh)
        print(f"dia {d}: {len(fd)} usuarios, vocab {len(vocab)}", file=sys.stderr, flush=True)
    for nom, partes in (("dias", dias), ("horas", horas)):
        x = pd.concat(partes, ignore_index=True)
        cal = x[x.day <= CAL]
        iso = IsolationForest(n_estimators=200, random_state=42).fit(cal[FEATS].fillna(0).to_numpy())
        x["iso"] = -iso.score_samples(x[FEATS].fillna(0).to_numpy())
        x["split_u"] = np.where([hashlib.sha256(u.encode()).digest()[0] % 2 == 0 for u in x["user"]], "DEV", "HOLDOUT")
        x.to_parquet(DIR / f"{nom}.parquet", index=False)
    print("OK", file=sys.stderr)


def conjunto(x, split):
    x = x[(x.day > CAL) & x[DET].notna().all(1)]
    if split == "T_DEV":
        return x[x.day <= 28]
    if split == "T_HOLDOUT":
        return x[x.day >= 29]
    if split == "TODO":
        return x
    return x[x.split_u == split.split("_")[1]]


def umbral_movil(x, alfa, base=None):
    """Para cada dia d, umbral de cada detector = cuantil 1 - alfa/3 de sus scores en [d-VENTANA, d) de `base`
    (default: x). Sin etiquetas. En el split T, `base` es la linea de tiempo completa (enmienda 1 de 11_protocolo.md)."""
    base = x if base is None else base
    al = np.zeros(len(x), bool); ok = np.zeros(len(x), bool)
    for d in sorted(x.day.unique()):
        ref = base[(base.day >= d - VENTANA) & (base.day < d)]
        sel = (x.day == d).to_numpy()
        if ref.day.nunique() < 2:
            continue
        ok[sel] = True
        for c in DET:
            al[sel] |= (x.loc[sel, c] > ref[c].quantile(1 - alfa / 3)).to_numpy()
    return al, ok


def recall_fpr(y, s, w, fpr):
    neg = s[~y]; wn = w[~y]
    o = np.argsort(neg); cw = np.cumsum(wn[o]) / wn.sum()
    thr = neg[o][min(np.searchsorted(cw, 1 - fpr), len(o) - 1)]
    return float((w[y] * (s[y] > thr)).sum() / w[y].sum())


def metricas(x, rng_seed=42, n_boot=1000):
    users = x["user"].to_numpy(); uu, inv = np.unique(users, return_inverse=True)
    y = x["label"].to_numpy(bool)
    rng = np.random.default_rng(rng_seed)
    W = [np.bincount(rng.integers(0, len(uu), len(uu)), minlength=len(uu))[inv].astype(float) for _ in range(n_boot)]
    W = [w for w in W if (w[y] > 0).any() and (w[~y] > 0).any()]
    one = np.ones(len(x))
    fns = {"roc_auc": lambda s, w: roc_auc_score(y, s, sample_weight=w),
           "pr_auc": lambda s, w: average_precision_score(y, s, sample_weight=w),
           "recall_fpr1": lambda s, w: recall_fpr(y, s, w, 0.01),
           "recall_fpr5": lambda s, w: recall_fpr(y, s, w, 0.05)}
    res = {"filas": int(len(x)), "positivos": int(y.sum()), "prevalencia": round(float(y.mean()), 6),
           "usuarios": int(len(uu)), "usuarios_atacados": int(x.loc[y, "user"].nunique()), "detectores": {}}
    S = {c: x[c].to_numpy(float) for c in DET}
    for c in DET:
        res["detectores"][c] = {m: [round(f(S[c], one), 4), *np.percentile([f(S[c], w) for w in W], [2.5, 97.5]).round(4).tolist()]
                                for m, f in fns.items()}
    dif = lambda a, b, m: [round(fns[m](S[a], one) - fns[m](S[b], one), 4), *np.percentile(  # noqa: E731
        [fns[m](S[a], w) - fns[m](S[b], w) for w in W], [2.5, 97.5]).round(4).tolist()]
    res["dif_auc_markov-iso"] = dif("markov", "iso", "roc_auc")
    res["dif_auc_rareza-iso"] = dif("rareza", "iso", "roc_auc")
    return res, W, y


def _ic(v):
    return np.percentile(v, [2.5, 97.5]).round(4).tolist() if len(v) else [None, None]


def or_operativo(x, W, y, alfa, base=None):
    al, ok = umbral_movil(x, alfa, base)
    yy, aa = y[ok], al[ok]
    fpr = lambda w: float((w[ok][~yy] * aa[~yy]).sum() / w[ok][~yy].sum())  # noqa: E731
    rec = lambda w: float((w[ok][yy] * aa[yy]).sum() / max(w[ok][yy].sum(), 1e-12))  # noqa: E731
    one = np.ones(len(x))
    sem = pd.DataFrame({"sem": ((x.day.to_numpy()[ok] - 1) // 7 + 1), "a": aa, "y": yy})
    res = {"filas_con_umbral": int(ok.sum()), "fpr": [round(fpr(one), 4), *np.percentile([fpr(w) for w in W], [2.5, 97.5]).round(4).tolist()],
           "recall": [round(rec(one), 4) if yy.any() else None, *_ic([rec(w) for w in W if (w[ok][yy] > 0).any()])],
           "fpr_por_semana": sem[~sem.y].groupby("sem")["a"].mean().round(4).to_dict()}
    # recall del mejor detector individual con el mismo FPR observado, para "el OR aporta"
    return res, al, ok


def tiempo_alerta(h, alfa, base=None):
    al, ok = umbral_movil(h, alfa, base)
    h = h.assign(al=al & ok, t=h.day * 24 + h.hour)
    out = []
    for u, g in h[h.user.isin(h.loc[h.label, "user"])].groupby("user"):
        t0 = g.loc[g.label, "t"].min()
        a = g.loc[g.al & (g.t >= t0), "t"]
        out.append(None if a.empty else int(a.min() - t0))
    v = [o for o in out if o is not None]
    return {"usuarios_atacados": len(out), "alertados": len(v), "mediana_horas": float(np.median(v)) if v else None,
            "p25_p75": np.percentile(v, [25, 75]).tolist() if v else None, "nunca_alertados": len(out) - len(v)}


def evaluar(split):
    if "HOLDOUT" in split:
        candado = DIR / f"HOLDOUT_LANL_USADO_{split}.json"
        if candado.exists():
            sys.exit(f"{split} ya usado: {candado.read_text()}")
    inicio = pd.Timestamp.now(tz="America/Argentina/Buenos_Aires").isoformat()
    x = conjunto(pd.read_parquet(DIR / "dias.parquet"), split).reset_index(drop=True)
    h = conjunto(pd.read_parquet(DIR / "horas.parquet"), split).reset_index(drop=True)
    res, W, y = metricas(x)
    # base del umbral movil: en U, los mismos usuarios (todos sus dias del split); en T, la linea de tiempo completa
    # (enmienda 1 de 11_protocolo.md: con solo dias de HOLDOUT, los dias 29-30 no tenian ventana). Sin etiquetas.
    base_d = x if split.startswith("U") else conjunto(pd.read_parquet(DIR / "dias.parquet"), "TODO").reset_index(drop=True)
    base_h = h if split.startswith("U") else conjunto(pd.read_parquet(DIR / "horas.parquet"), "TODO").reset_index(drop=True)
    res["split"] = split; res["inicio"] = inicio
    res["iso_todos_los_dias"] = None
    todos = pd.read_parquet(DIR / "dias.parquet")
    todos = todos[todos.day > CAL]
    todos = todos[(todos.day <= 28) if split == "T_DEV" else (todos.day >= 29) if split == "T_HOLDOUT"
                  else (todos.split_u == split.split("_")[1])]
    if todos.label.any():
        res["iso_todos_los_dias"] = {"filas": int(len(todos)), "positivos": int(todos.label.sum()),
                                     "roc_auc": round(float(roc_auc_score(todos.label, todos.iso)), 4)}
    for alfa in (0.05, 0.01):
        o, al, ok = or_operativo(x, W, y, alfa, base_d)
        # recall de cada detector solo, con umbral movil al mismo presupuesto total (para comparar con el OR)
        o["recall_individual_mismo_presupuesto"] = {}
        for c in DET:
            a1 = np.zeros(len(x), bool)
            for d in sorted(x.day.unique()):
                ref = base_d[(base_d.day >= d - VENTANA) & (base_d.day < d)]
                sel = (x.day == d).to_numpy()
                if ref.day.nunique() >= 2:
                    a1[sel] = (x.loc[sel, c] > ref[c].quantile(1 - alfa)).to_numpy()
            o["recall_individual_mismo_presupuesto"][c] = {"recall": round(float(a1[ok & y].mean()), 4),
                                                           "fpr": round(float(a1[ok & ~y].mean()), 4)}
        mejor = max(DET, key=lambda c: o["recall_individual_mismo_presupuesto"][c]["recall"])
        a_m = np.zeros(len(x), bool)
        for d in sorted(x.day.unique()):
            ref = base_d[(base_d.day >= d - VENTANA) & (base_d.day < d)]
            sel = (x.day == d).to_numpy()
            if ref.day.nunique() >= 2:
                a_m[sel] = (x.loc[sel, mejor] > ref[mejor].quantile(1 - alfa)).to_numpy()
        est = [((w[ok & y] * al[ok & y]).sum() - (w[ok & y] * a_m[ok & y]).sum()) / w[ok & y].sum()
               for w in W if (w[ok & y] > 0).any()]
        o["dif_recall_or-mejor_individual"] = {"mejor": mejor, "dif": [
            round(float(al[ok & y].mean() - a_m[ok & y].mean()), 4) if (ok & y).any() else None, *_ic(est)]}
        o["tiempo_hasta_alerta"] = tiempo_alerta(h, alfa, base_h)
        res[f"or_umbral_movil_fpr{int(alfa * 100)}"] = o
    out = DIR / f"resultados_{split}.json"
    out.write_text(json.dumps(res, indent=1, default=str))
    if "HOLDOUT" in split:
        candado.write_text(json.dumps({"inicio": inicio, "fin": pd.Timestamp.now(tz="America/Argentina/Buenos_Aires").isoformat(),
                                       "sha256": hashlib.sha256(out.read_bytes()).hexdigest()}))
    print(json.dumps(res, indent=1, default=str))


def selftest():
    u, p = Markov(), Markov()
    for _ in range(5):
        u.sumar([0, 1, 2, 0, 1, 2])
    p.sumar([0, 1, 2, 2, 1, 0, 3, 3])
    q = lambda b: 0.25  # noqa: E731
    assert np.mean(contribuciones([2, 1, 0], u, p, q)) > np.mean(contribuciones([0, 1, 2], u, p, q))
    df = pd.DataFrame({"user": ["U1@D"] * 3, "hour": [1, 1, 9], "dst": ["C1", "C2", "C1"], "src": ["C9"] * 3,
                       "ok": ["Success", "Fail", "Success"], "logon_type": ["Network", "Interactive", "Batch"],
                       "auth_type": ["NTLM", "Kerberos", "?"], "n": [2, 1, 1]})
    f = features(df, ["user"]).iloc[0]
    assert f.horas == 2 and abs(f.frac_falla - 0.25) < 1e-12 and abs(f.frac_0_6 - 0.75) < 1e-12
    assert abs(f.frac_otro_logon - 0.25) < 1e-12 and abs(f.n_por_hora - 2) < 1e-12
    x = pd.DataFrame({"day": [1] * 10 + [2] * 10 + [3] * 10, **{c: np.r_[np.arange(10), np.arange(10), np.arange(10)] for c in DET}})
    al, ok = umbral_movil(x, 0.3)
    assert not ok[:20].any() and ok[20:].all() and al[20:].sum() == 1  # cuantil 0,9 de 0..9 = 8,1 -> solo el 9
    print("selftest OK")


if __name__ == "__main__":
    {"selftest": selftest, "puntuar": lambda: puntuar(sys.argv[2]), "evaluar": lambda: evaluar(sys.argv[2])}[sys.argv[1]]()
