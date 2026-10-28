"""Prototipo del tercer modelo: perfil de identidad por usuario (cadena de Markov de orden 1 sobre tipos de evento).

Solo lectura: no reentrena ni toca artefactos de produccion. Salidas en data/sandbox/20261028/markov/.
Ver docs/revision_modelos_20261028/06_tercer_modelo_alternativas.md y 12_resultados_markov.md.

Modelo por uid: p(b | a) = (c_ab + ALPHA * q_b) / (c_a + ALPHA), con q = distribucion poblacional de tipos
(backoff suavizado) y un estado inicial por dia. Score de un dia = NLL media de sus transiciones.
Baseline sin orden: NLL media de p(b) = (c_b + ALPHA * q_b) / (n + ALPHA) (misma suavizacion).
Normalizacion por usuario: z = (NLL - media) / desvio sobre dias de calibracion propios (no vistos al ajustar).

  python scripts/analysis/markov_usuario.py selftest
  python scripts/analysis/markov_usuario.py clue      # FPR proxy (dias reales) + S1 DEV (sensibilidad, rotulada)
  python scripts/analysis/markov_usuario.py optc      # etiquetas reales del red team
"""
import glob
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ALPHA = 1.0
CORTE = pd.Timestamp("2021-08-02").date()
FRAC_CALIB = 0.2  # ultimos dias de train (por usuario) reservados para calibrar el z
MIN_DIAS_FIT = 3
MIN_DIAS_CAL = 2
OUT = Path("data/sandbox/20261028/markov")


class Perfil:
    def __init__(self, K, q):
        self.K, self.q = K, q  # q: (K,) poblacional; estado K = inicio de dia
        self.trans = np.zeros((K + 1, K))
        self.uni = np.zeros(K)

    def ajustar(self, dias):
        for s in dias:
            prev = np.concatenate(([self.K], s[:-1]))
            np.add.at(self.trans, (prev, s), 1)
            np.add.at(self.uni, s, 1)
        return self

    def nll(self, s):
        """(markov, sin_orden) NLL media del dia s (array de ints)."""
        prev = np.concatenate(([self.K], s[:-1]))
        p_m = (self.trans[prev, s] + ALPHA * self.q[s]) / (self.trans[prev].sum(1) + ALPHA)
        p_u = (self.uni[s] + ALPHA * self.q[s]) / (self.uni.sum() + ALPHA)
        return -np.log(p_m).mean(), -np.log(p_u).mean()

    def llr(self, s, pop):
        """Razon de log-verosimilitud media poblacion - usuario (iteracion 2): > 0 = el perfil propio explica el dia
        peor que el modelo de toda la poblacion. Corrige que la NLL cruda premie dias cortos/rutinarios."""
        prev = np.concatenate(([self.K], s[:-1]))
        lu = np.log((self.trans[prev, s] + ALPHA * self.q[s]) / (self.trans[prev].sum(1) + ALPHA))
        lp = np.log((pop.trans[prev, s] + ALPHA * self.q[s]) / (pop.trans[prev].sum(1) + ALPHA))
        uu = np.log((self.uni[s] + ALPHA * self.q[s]) / (self.uni.sum() + ALPHA))
        up = np.log((pop.uni[s] + ALPHA * self.q[s]) / (pop.uni.sum() + ALPHA))
        return (lp - lu).mean(), (up - uu).mean()


def dias_de(df):
    """df(uid,time,type_id) -> {uid: [(fecha, array)]} en orden temporal."""
    df = df.sort_values(["uid", "time"], kind="stable")
    df["date"] = df["time"].dt.date
    out = {}
    for (uid, d), g in df.groupby(["uid", "date"], sort=True):
        out.setdefault(uid, []).append((d, g["type_id"].to_numpy()))
    return out


def perfiles(train_dias, K, q):
    """Por uid: perfil ajustado con el primer 80 % de dias de train y (media, desvio) del NLL en el 20 % restante."""
    res = {}
    for uid, ds in train_dias.items():
        n_cal = max(MIN_DIAS_CAL, int(round(len(ds) * FRAC_CALIB)))
        fit, cal = ds[:-n_cal], ds[-n_cal:]
        if len(fit) < MIN_DIAS_FIT:
            continue
        p = Perfil(K, q).ajustar([s for _, s in fit])
        c = np.array([p.nll(s) for _, s in cal])  # (n_cal, 2)
        res[uid] = (p, c.mean(0), c.std(0, ddof=1) + 1e-6)
    return res


POP = None  # modelo poblacional (se fija en clue()/optc())


def z(perfil, s):
    """(z_markov, z_sin_orden, llr_markov, llr_sin_orden)."""
    p, mu, sd = perfil
    return (*((np.array(p.nll(s)) - mu) / sd), *p.llr(s, POP))


def auc(pos, neg):
    """ROC-AUC por Mann-Whitney (empates = 0,5)."""
    pos, neg = np.asarray(pos, float), np.asarray(neg, float)
    r = pd.Series(np.concatenate([pos, neg])).rank().to_numpy()
    return (r[: len(pos)].sum() - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg))


def boot_auc(df, col, n=1000, seed=0):
    """IC 95 % bootstrap sobre victimas (como metricas.py). df: victima, label, col."""
    rng = np.random.default_rng(seed)
    g = {v: (x.loc[x.label == 1, col].to_numpy(), x.loc[x.label == 0, col].to_numpy()) for v, x in df.groupby("victima")}
    vs = list(g)
    est = []
    for _ in range(n):
        m = rng.choice(vs, len(vs))
        pos = np.concatenate([g[v][0] for v in m]); neg = np.concatenate([g[v][1] for v in m])
        if len(pos) and len(neg):
            est.append(auc(pos, neg))
    return auc(df.loc[df.label == 1, col], df.loc[df.label == 0, col]), *np.percentile(est, [2.5, 97.5])


def boot_dif(df, a, b, n=1000, seed=0):
    """Diferencia pareada de AUC (a - b) con el mismo remuestreo de victimas; IC 95 %."""
    rng = np.random.default_rng(seed)
    g = {v: x for v, x in df.groupby("victima")}
    vs, est = list(g), []
    for _ in range(n):
        x = pd.concat([g[v] for v in rng.choice(vs, len(vs))])
        if x.label.nunique() == 2:
            est.append(auc(x.loc[x.label == 1, a], x.loc[x.label == 0, a]) - auc(x.loc[x.label == 1, b], x.loc[x.label == 0, b]))
    d0 = auc(df.loc[df.label == 1, a], df.loc[df.label == 0, a]) - auc(df.loc[df.label == 1, b], df.loc[df.label == 0, b])
    return [round(d0, 3), *np.percentile(est, [2.5, 97.5]).round(3).tolist()]


def leer_clue():
    fs = sorted(glob.glob("data/processed/clean_valid_*.parquet"))
    return pd.concat([pd.read_parquet(f, columns=["uid", "time", "type"]) for f in fs], ignore_index=True)


def codificar(*dfs):
    tipos = sorted(set().union(*[set(d["type"].unique()) for d in dfs]))
    idx = {t: i for i, t in enumerate(tipos)}
    for d in dfs:
        d["type_id"] = d["type"].map(idx).astype(np.int64)
    return len(tipos)


def clue():
    OUT.mkdir(parents=True, exist_ok=True)
    ev = leer_clue()
    esc = pd.read_parquet("data/benchmark/ampliado/escenarios.parquet", columns=["world_id", "uid", "time", "type"])
    K = codificar(ev, esc)
    tr = ev[ev["time"].dt.date <= CORTE]
    q = (np.bincount(tr["type_id"], minlength=K) + 1.0); q /= q.sum()
    train = dias_de(tr.copy())
    test = dias_de(ev[ev["time"].dt.date > CORTE].copy())
    global POP
    P = perfiles(train, K, q)
    POP = Perfil(K, q).ajustar([x for ds in train.values() for _, x in ds])
    print(f"[V] tipos={K} uids_train={len(train)} con_perfil={len(P)} uids_test={len(test)}")

    # 1) FPR proxy sobre todos los dias reales de test (umbral = p95 del z en calibracion, global)
    zc = []
    for uid, ds in train.items():
        if uid in P:
            n_cal = max(MIN_DIAS_CAL, int(round(len(ds) * FRAC_CALIB)))
            zc += [z(P[uid], s) for _, s in ds[-n_cal:]]
    COLS = ["z_markov", "z_sin_orden", "llr_markov", "llr_sin_orden"]
    zc = np.array(zc); thr = np.percentile(zc, 95, axis=0)
    zt = pd.DataFrame([(u, d, *z(P[u], s)) for u, ds in test.items() if u in P for d, s in ds],
                      columns=["uid", "date", *COLS])
    fpr = (zt[COLS].to_numpy() > thr).mean(0)
    cobertura = zt["uid"].nunique(), len(zt), sum(len(v) for v in test.values())

    # 2) S1 DEV (sensibilidad rotulada: etiqueta construida con eventos reales) vs ISO/LSTM/hibrido en las mismas filas
    sc = pd.read_parquet("data/benchmark/ampliado/scores_v1.parquet")
    sc = sc[(sc["pais"].isin(["sin_pais", "original"]))]
    mundos = pd.read_parquet("data/benchmark/ampliado/mundos.parquet")
    dev = mundos[(mundos.bench == "DEV") & mundos.escenario.str.startswith("S1") & (mundos.pais == "sin_pais")]
    vict = set(mundos.loc[mundos.bench == "DEV", "victima"])
    pos_dias = dias_de(esc[esc.world_id.isin(dev.world_id)].assign(uid=lambda d: d.world_id.astype(str) + "|" + d.uid))
    filas = []
    for key, ds in pos_dias.items():
        w, uid = key.split("|", 1); w = int(w)
        if uid not in P:
            continue
        for d, s in ds:
            filas.append((w, uid, str(d), 1, *z(P[uid], s)))
    for u in vict:
        if u in P:
            filas += [(-1, u, str(d), 0, *z(P[u], s)) for d, s in test.get(u, [])]
    mk = pd.DataFrame(filas, columns=["world_id", "uid", "date", "label", *COLS])
    base = sc[["world_id", "uid", "date", "label", "escenario", "risk_iso", "risk_lstm", "hibrido", "hibrido_decay"]]
    base = base.assign(date=base["date"].astype(str))
    m = mk.merge(base, on=["world_id", "uid", "date", "label"], how="inner").rename(columns={"uid": "victima"})
    m["risk_lstm"] = m["risk_lstm"].fillna(0.0)
    res = {"fpr_proxy_p95": dict(zip(COLS, fpr.round(4).tolist())),
           "umbral_p95_calibracion": dict(zip(COLS, thr.round(4).tolist())),
           "test_uids_con_perfil": int(cobertura[0]), "test_dias_con_perfil": int(cobertura[1]),
           "test_dias_total": int(cobertura[2]), "filas_s1_dev": int(len(m)), "s1": {}}
    for esc_n in ["S1_similar", "S1_disimil"]:
        x = pd.concat([m[m.escenario == esc_n], m[m.label == 0]])
        res["s1"][esc_n] = {"n_pos": int((x.label == 1).sum()), "n_neg": int((x.label == 0).sum()),
                            "victimas": int(x.victima.nunique())}
        for col in [*COLS, "risk_iso", "risk_lstm", "hibrido", "hibrido_decay"]:
            a, lo, hi = boot_auc(x, col)
            res["s1"][esc_n][col] = [round(a, 3), round(lo, 3), round(hi, 3)]
    m.to_parquet(OUT / "s1_dev_scores.parquet"); zt.to_parquet(OUT / "clue_test_z.parquet")
    (OUT / "resultados_clue.json").write_text(json.dumps(res, indent=2))
    print(json.dumps(res, indent=2))


def clue_online(tag="s1", bench="DEV"):
    """tag s1 (S1_similar/disimil) o s2s3 (S2_*, S3: sensibilidad, sinteticos, rotulados)."""
    ESC = ["S1_similar", "S1_disimil"] if tag == "s1" else ["S2_k2", "S2_k5", "S2_k10", "S2_archivos_k10", "S3"]
    """Iteracion 3: perfil en linea (como el Welford de produccion). El dia d se puntua con el perfil de TODOS los dias
    reales del uid anteriores a d (expanding window, minimo MIN_DIAS_FIT), sin z por usuario: score = LLR contra el
    modelo poblacional de train. Umbral de FPR = p95 de los dias <= corte. S1 DEV (sensibilidad rotulada): los dias
    del mundo se puntuan con el perfil real anterior a cada fecha."""
    global POP
    OUT.mkdir(parents=True, exist_ok=True)
    ev = leer_clue()
    esc = pd.read_parquet("data/benchmark/ampliado/escenarios.parquet", columns=["world_id", "uid", "time", "type"])
    K = codificar(ev, esc)
    tr = ev[ev["time"].dt.date <= CORTE]
    q = (np.bincount(tr["type_id"], minlength=K) + 1.0); q /= q.sum()
    todos = dias_de(ev.copy())
    POP = Perfil(K, q).ajustar([x for ds in todos.values() for d, x in ds if d <= CORTE])
    mundos = pd.read_parquet("data/benchmark/ampliado/mundos.parquet")
    dev = mundos[(mundos.bench == bench) & mundos.escenario.isin(ESC) & (mundos.pais == "sin_pais")]
    pos = dias_de(esc[esc.world_id.isin(dev.world_id)].assign(uid=lambda d: d.world_id.astype(str) + "|" + d.uid))
    T = dict(zip(dev.world_id, dev["T"].dt.date))
    pos_por_uid = {}  # (T del mundo, fecha, world, eventos): todos los dias del mundo se puntuan con el perfil real < T
    for key, ds in pos.items():
        w, uid = key.split("|", 1)
        pos_por_uid.setdefault(uid, []).extend((T[int(w)], d, int(w), s) for d, s in ds)
    filas = []
    for uid, ds in todos.items():
        p, nd = Perfil(K, q), 0
        pend = sorted(pos_por_uid.get(uid, []), key=lambda t: t[0])
        for d, s in ds:
            while pend and pend[0][0] <= d:  # sin fuga: perfil con dias reales anteriores al inicio del ataque
                _, dd, w, x = pend.pop(0)
                if nd >= MIN_DIAS_FIT:
                    filas.append((w, uid, str(dd), 1, len(x), *p.llr(x, POP)))
            if nd >= MIN_DIAS_FIT:
                filas.append((-1, uid, str(d), 0, len(s), *p.llr(s, POP)))
            p.ajustar([s]); nd += 1
        for _, dd, w, x in pend:
            filas.append((w, uid, str(dd), 1, len(x), *p.llr(x, POP)))
    r = pd.DataFrame(filas, columns=["world_id", "uid", "date", "label", "n", "llr_markov", "llr_sin_orden"])
    r["post"] = pd.to_datetime(r["date"]).dt.date > CORTE
    cols = ["llr_markov", "llr_sin_orden"]
    thr = r[(r.label == 0) & ~r.post][cols].quantile(0.95).to_numpy()
    negt = r[(r.label == 0) & r.post]
    res = {"umbral_p95_train": dict(zip(cols, thr.round(4).tolist())),
           "fpr_proxy_test": dict(zip(cols, (negt[cols].to_numpy() > thr).mean(0).round(4).tolist())),
           "test_dias": int(len(negt)), "test_uids": int(negt.uid.nunique()), "s1": {}}
    sc = pd.read_parquet("data/benchmark/ampliado/" + ("scores_v1.parquet" if bench == "DEV" else "scores_v1_holdout.parquet"))
    sc = sc[sc["pais"].isin(["sin_pais", "original"])]
    base = sc[["world_id", "uid", "date", "label", "escenario", "risk_iso", "risk_lstm", "hibrido", "hibrido_decay"]]
    m = r.merge(base.assign(date=base["date"].astype(str)), on=["world_id", "uid", "date", "label"], how="inner")
    m = m.rename(columns={"uid": "victima"}); m["risk_lstm"] = m["risk_lstm"].fillna(0.0)
    m = m[(m.label == 1) | m.victima.isin(set(mundos.loc[mundos.bench == bench, "victima"]))]
    for nmin in (1, 10):
        for esc_n in ESC:
            x = pd.concat([m[(m.escenario == esc_n)], m[m.label == 0]]); x = x[x.n >= nmin]
            k = f"{esc_n}_n>={nmin}"
            res["s1"][k] = {"n_pos": int((x.label == 1).sum()), "n_neg": int((x.label == 0).sum()), "victimas": int(x.victima.nunique())}
            for col in [*cols, "risk_iso", "risk_lstm", "hibrido", "hibrido_decay"]:
                a, lo, hi = boot_auc(x, col)
                res["s1"][k][col] = [round(a, 3), round(lo, 3), round(hi, 3)]
            for a_, b_ in [("llr_markov", "hibrido_decay"), ("llr_markov", "llr_sin_orden"), ("llr_markov", "risk_iso")]:
                res["s1"][k][f"dif_{a_}-{b_}"] = boot_dif(x, a_, b_)
    suf = tag if bench == "DEV" else f"{tag}_holdout"
    m.to_parquet(OUT / f"{suf}_dev_online.parquet" if bench == "DEV" else OUT / f"{tag}_holdout_online.parquet")
    (OUT / ("resultados_clue_online.json" if suf == "s1" else f"resultados_clue_online_{suf}.json")).write_text(json.dumps(res, indent=2))
    print(json.dumps(res, indent=2))


def holdout_or():
    """Pasada UNICA por HOLDOUT (protocolo: docs/revision_modelos_20261028/11_protocolo_holdout_markov.md).
    Umbrales fijados en DEV (umbrales_or_fijados_dev.json); no se recalibra nada con HOLDOUT."""
    marca = OUT / "HOLDOUT_USADO.json"
    if marca.exists():
        sys.exit(f"HOLDOUT ya usado: {marca.read_text()}")
    u = json.loads((OUT / "umbrales_or_fijados_dev.json").read_text())
    inicio = pd.Timestamp.now(tz="America/Argentina/Buenos_Aires").isoformat()
    clue_online("s1", "HOLDOUT"); clue_online("s2s3", "HOLDOUT")
    m = pd.concat([pd.read_parquet(OUT / "s1_holdout_online.parquet"), pd.read_parquet(OUT / "s2s3_holdout_online.parquet")])
    m = m.drop_duplicates(["world_id", "victima", "date", "label"])
    m["or_iso_markov"] = ((m.risk_iso > u["umbral_risk_iso"]) | (m.llr_markov > u["umbral_llr_markov"])).astype(float)
    m["hib_alto"] = (m.hibrido_decay >= 70).astype(float)
    rng = np.random.default_rng(42); vs = m.victima.unique(); g = {v: x for v, x in m.groupby("victima")}
    def ic(fn):
        est = [fn(pd.concat([g[v] for v in rng.choice(vs, len(vs))])) for _ in range(1000)]
        return [round(float(fn(m)), 3), *np.nanpercentile(est, [2.5, 97.5]).round(3).tolist()]
    res = {"inicio": inicio, "umbrales": u, "victimas": int(len(vs)), "negativos": int((m.label == 0).sum()),
           "fpr": {c: ic(lambda x, c=c: x.loc[x.label == 0, c].mean()) for c in ["or_iso_markov", "hib_alto"]}, "recall": {}}
    for esc in sorted(m.loc[m.label == 1, "escenario"].unique()):
        res["recall"][esc] = {c: ic(lambda x, c=c, e=esc: x.loc[(x.label == 1) & (x.escenario == e), c].mean())
                              for c in ["or_iso_markov", "hib_alto"]}
        x = pd.concat([m[m.escenario == esc], m[m.label == 0]])
        res["recall"][esc]["auc_markov"] = [round(v, 3) for v in boot_auc(x, "llr_markov")]
        res["recall"][esc]["auc_hibrido_decay"] = [round(v, 3) for v in boot_auc(x, "hibrido_decay")]
    (OUT / "resultados_holdout_or.json").write_text(json.dumps(res, indent=2))
    marca.write_text(json.dumps({"inicio": inicio, "fin": pd.Timestamp.now(tz="America/Argentina/Buenos_Aires").isoformat()}))
    print(json.dumps(res, indent=2))


def optc():
    OUT.mkdir(parents=True, exist_ok=True)
    ev = pd.concat([pd.read_parquet(f, columns=["uid", "host", "time", "type"]) for f in sorted(glob.glob("data/optc/*_?.parquet"))])
    ev = ev.drop_duplicates()
    lab = pd.read_parquet("data/optc/scores_optc.parquet", columns=["uid", "date", "ataque", "hibrido", "risk_iso"])
    lab["date"] = lab["date"].astype(str)
    global POP
    K = codificar(ev)
    q = np.bincount(ev["type_id"], minlength=K) + 1.0; q /= q.sum()
    dias = dias_de(ev.copy())
    ataque = set(map(tuple, lab.loc[lab.ataque, ["uid", "date"]].to_numpy()))
    POP = Perfil(K, q).ajustar([x for u, ds in dias.items() for d, x in ds if (u, str(d)) not in ataque])
    host_of = dict(zip(ev["uid"], ev["host"]))
    filas = []
    # leave-one-day-out sobre dias benignos del propio uid (pocos dias: no hay calibracion separada)
    for uid, ds in dias.items():
        for i, (d, s) in enumerate(ds):
            otros = [x for j, (dd, x) in enumerate(ds) if j != i and (uid, str(dd)) not in ataque]
            if len(otros) >= 2:
                p = Perfil(K, q).ajustar(otros)
                cal = np.array([Perfil(K, q).ajustar([y for k, y in enumerate(otros) if k != j]).nll(x)
                                for j, x in enumerate(otros)])
                zz = (*((np.array(p.nll(s)) - cal.mean(0)) / (cal.std(0, ddof=1) + 1e-6)), p.llr(s, POP)[0])
            else:
                zz = (np.nan, np.nan, np.nan)
            # perfil de host: dias benignos de OTROS uids del mismo host (sirve para cuentas sin historial)
            h = [x for u2, ds2 in dias.items() if u2 != uid and host_of[u2] == host_of[uid]
                 for dd, x in ds2 if (u2, str(dd)) not in ataque]
            nh = Perfil(K, q).ajustar(h).nll(s)[0] if h else np.nan
            filas.append((uid, str(d), len(s), (uid, str(d)) in ataque, zz[0], zz[1], zz[2], nh))
    r = pd.DataFrame(filas, columns=["uid", "date", "n", "ataque", "z_markov", "z_sin_orden", "llr_markov", "nll_host"])
    r = r.merge(lab[["uid", "date", "hibrido", "risk_iso"]], on=["uid", "date"], how="left")
    r.to_parquet(OUT / "optc_scores.parquet")
    neg = r[~r.ataque]
    out = {"usuario_dias": int(len(r)), "positivos": int(r.ataque.sum()), "filas": []}
    for _, x in r[r.ataque].iterrows():
        f = {"uid": x.uid, "date": x.date, "n": int(x.n)}
        for col in ["z_markov", "z_sin_orden", "llr_markov", "nll_host", "hibrido", "risk_iso"]:
            v = neg[col].dropna()
            f[col] = None if pd.isna(x[col]) else round(float(x[col]), 3)
            f[col + "_percentil_neg"] = None if pd.isna(x[col]) else round(float((v < x[col]).mean() * 100), 1)
        out["filas"].append(f)
    b = r[r.uid == "SysClient0501|bantonio"][["date", "n", "ataque", "z_markov", "z_sin_orden", "llr_markov", "nll_host"]]
    out["bantonio"] = b.round(3).astype(str).to_dict("records")
    (OUT / "resultados_optc.json").write_text(json.dumps(out, indent=2, default=str))
    print(json.dumps(out, indent=2, default=str))


def selftest():
    K, q = 3, np.ones(3) / 3
    p = Perfil(K, q).ajustar([np.array([0, 1, 2] * 20)] * 5)
    habitual, raro = p.nll(np.array([0, 1, 2] * 5)), p.nll(np.array([2, 1, 0] * 5))
    assert habitual[0] < raro[0], (habitual, raro)          # el orden invertido es improbable
    assert abs(habitual[1] - raro[1]) < 1e-9               # sin orden no distingue (mismos tipos)
    assert abs(auc([2, 3], [0, 1]) - 1) < 1e-12 and abs(auc([0], [0]) - 0.5) < 1e-12
    print("selftest OK", habitual, raro)


if __name__ == "__main__":
    {"selftest": selftest, "clue": clue, "clue_online": clue_online, "clue_online_s2s3": lambda: clue_online("s2s3"), "holdout_or": holdout_or, "optc": optc}[sys.argv[1]]()
