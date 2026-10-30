"""R2 del quinto /goal (11e_protocolo_goal5.md): ¿el orden aporta en el Markov? Datos reales, sin etiquetas.

Por usuario-dia: LLR normal (orden 2 con backoff, como la API), LLR con los eventos permutados dentro del dia (3
semillas, perfil sin permutar) y LLR sin orden (unigramas tipo x franja). Perfil en linea sin congelamiento, ventana 90
dias, minimo 3. Paralelo por usuario, un shard parquet por worker.

    python scripts/analysis/orden_markov.py selftest
    python scripts/analysis/orden_markov.py clue DIR_SALIDA [WORKERS]
    python scripts/analysis/orden_markov.py lanl DIR_ORDEN DIR_SALIDA [WORKERS]
"""
import glob
import json
import pickle
import sys
from collections import Counter, deque
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts"))
import _score_common as sc  # noqa: E402

SEMILLAS = (0, 1, 2)
TOP_LANL, FIN_REF_LANL = 200, 15
CORTE = "2021-08-02"


def transiciones(seq):
    a, b, out = sc.MARKOV_INICIO, sc.MARKOV_INICIO, Counter()
    for c in seq:
        out[(a, b, c)] += 1
        a, b = b, c
    return out


def llr_seq(seq, perfil, pop, q, memo_p, memo_u):
    """Igual a export_markov_reference.llr_dia, con memo de logp (mismas transiciones se repiten mucho)."""
    a, b, tot = sc.MARKOV_INICIO, sc.MARKOV_INICIO, 0.0
    for c in seq:
        k = (a, b, c)
        lp = memo_p.get(k)
        if lp is None:
            lp = memo_p[k] = sc.markov_logp(pop, q, a, b, c)
        lu = memo_u.get(k)
        if lu is None:
            lu = memo_u[k] = sc.markov_logp(perfil, q, a, b, c)
        tot += lp - lu
        a, b = b, c
    return tot / len(seq)


def llr_sin_orden(s, uni, uni_pop, q):
    """12_ §1: la misma razon con la distribucion de simbolos, sin transiciones."""
    lu = np.log((uni[s] + q[s]) / (uni.sum() + 1.0))
    lp = np.log((uni_pop[s] + q[s]) / (uni_pop.sum() + 1.0))
    return float((lp - lu).mean())


def puntuar_usuario(dias, pop, uni_pop, q, desde, memo_p):
    """dias = [(ordinal de fecha, ndarray de simbolos)] en orden. Devuelve filas (dia, n, normal, perm0-2, sin_orden)."""
    K = len(q)
    perfil_t, uni, vent, filas = Counter(), np.zeros(K), deque(), []
    for d, s in dias:
        while vent and d - vent[0][0] > sc.MARKOV_VENTANA_DIAS:
            _, t_v, s_v = vent.popleft()
            perfil_t.subtract(t_v)
            np.subtract.at(uni, s_v, 1)
        if len(vent) >= sc.MARKOV_MIN_DIAS and d >= desde:
            perfil = sc.markov_conteos({k: n for k, n in perfil_t.items() if n > 0})
            memo_u = {}
            normal = llr_seq(s.tolist(), perfil, pop, q, memo_p, memo_u)
            perms = [llr_seq(np.random.default_rng([seed, d]).permutation(s).tolist(), perfil, pop, q, memo_p, memo_u)
                     for seed in SEMILLAS]
            filas.append((d, len(s), normal, *perms, llr_sin_orden(s, uni, uni_pop, q)))
        t = transiciones(s.tolist())
        vent.append((d, t, s))
        perfil_t.update(t)
        np.add.at(uni, s, 1)
    return filas


def worker(args):
    shard, ctx_path, salida = args
    ctx = pickle.loads(Path(ctx_path).read_bytes())
    pop = sc.markov_conteos(ctx["pop_t"])
    uni_pop = np.zeros(len(ctx["q"]))
    for (_, _, c), n in ctx["pop_t"].items():
        uni_pop[c] += n
    memo_p, filas = {}, []
    ev = pd.read_parquet(shard)
    for u, g in ev.groupby("user", sort=False, observed=True):
        dias = [(int(d), gd["s"].to_numpy()) for d, gd in g.groupby("day", sort=True)]
        filas += [(u, *f) for f in puntuar_usuario(dias, pop, uni_pop, ctx["q"], ctx["desde"], memo_p)]
    out = pd.DataFrame(filas, columns=["user", "day", "n", "normal", "perm0", "perm1", "perm2", "sin_orden"])
    out.to_parquet(salida, index=False)
    return len(out)


def correr(ev, ctx, dir_sal, workers):
    dir_sal = Path(dir_sal)
    (dir_sal / "shards").mkdir(parents=True, exist_ok=True)
    ctx_path = dir_sal / "ctx.pkl"
    ctx_path.write_bytes(pickle.dumps(ctx))
    vol = ev.groupby("user", observed=True).size().sort_values(ascending=False)
    carga, asign = np.zeros(workers), {}
    for u, n in vol.items():  # balanceo goloso por eventos
        i = int(carga.argmin())
        asign[u] = i
        carga[i] += n
    ev = ev.assign(w=ev["user"].astype(str).map(asign).astype("int8"))
    tareas = []
    for i, g in ev.groupby("w"):
        p = dir_sal / "shards" / f"in_{i}.parquet"
        g.drop(columns="w").to_parquet(p, index=False)
        tareas.append((str(p), str(ctx_path), str(dir_sal / "shards" / f"out_{i}.parquet")))
    del ev
    with Pool(workers) as pool:
        print("filas por shard", pool.map(worker, tareas, chunksize=1), flush=True)
    return pd.concat([pd.read_parquet(t[2]) for t in tareas], ignore_index=True)


def clue(dir_sal, workers=8):
    ref = json.loads((REPO / "models/score_hibrido/markov_reference.json").read_text(encoding="utf-8"))
    dev = json.loads((REPO / "data/benchmark/ampliado/manifest.json").read_text(encoding="utf-8"))["dev"]
    fs = sorted(glob.glob(str(REPO / "data/processed/clean_valid_*.parquet"))) + \
        sorted(glob.glob(str(REPO / "data/processed/clean_low_activity_*.parquet")))
    ev = pd.concat([pd.read_parquet(f, columns=["uid", "time", "id", "type"], filters=[("uid", "in", dev)]) for f in fs], ignore_index=True)
    ev = ev.sort_values(["uid", "time", "id"], kind="mergesort")
    idx = {t: i for i, t in enumerate(ref["tipos"])}
    otro = idx[sc.MARKOV_OTRO]
    hora = ev["time"].dt.tz_convert(sc.TZ_DATOS).dt.hour.to_numpy()
    s = [sc.markov_simbolo(idx.get(t, otro), h) for t, h in zip(ev["type"], hora)]
    fecha = ev["time"].dt.date
    x = pd.DataFrame({"user": ev["uid"].to_numpy(), "day": [d.toordinal() for d in fecha], "s": np.array(s, dtype=np.int32)})
    print(len(x), "eventos", x.user.nunique(), "usuarios", flush=True)
    ctx = {"pop_t": {(a, b, c): n for a, b, c, n in ref["pop"]}, "q": np.array(ref["q"]),
           "desde": pd.Timestamp(CORTE).toordinal()}
    r = correr(x, ctx, dir_sal, workers)
    r["date"] = [pd.Timestamp.fromordinal(d).date().isoformat() for d in r["day"]]
    r.to_parquet(Path(dir_sal) / "puntajes.parquet", index=False)
    print(json.dumps(metricas(r), indent=1))


def lanl(dir_orden, dir_sal, workers=8):
    """Solo dias 1-30 (11d_ enmienda 1): vocabulario y poblacion con dias 1-15; se evalua dias 16-30."""
    fs = sorted(Path(dir_orden).glob("wls_day-*.parquet"))
    assert len(fs) == 30, len(fs)
    top = Counter()
    partes = []
    for f in fs:
        d = pd.read_parquet(f)
        d = d[d.user.str.match(r"^User\d+$")]
        d["day"] = (d.time // 86400 + 1).astype("int16")
        assert d.day.max() <= 30
        if d.day.min() <= FIN_REF_LANL:
            top.update(d.proceso[d.day <= FIN_REF_LANL].value_counts().to_dict())
        d["user"] = d["user"].astype("category")
        partes.append(d)
    idx = {p: i for i, (p, _) in enumerate(top.most_common(TOP_LANL))}
    otro = len(idx)
    K = (otro + 1) * sc.MARKOV_FRANJAS
    cod = []
    for d in partes:
        tipo = d.proceso.map(idx).fillna(otro).astype("int32").to_numpy()
        hora = ((d.time % 86400) // 3600).to_numpy()
        cod.append(pd.DataFrame({"user": d.user.astype(str).to_numpy(), "day": d.day.to_numpy(), "time": d.time.to_numpy(),
                                 "s": tipo * sc.MARKOV_FRANJAS + hora * sc.MARKOV_FRANJAS // 24}))
    del partes
    ev = pd.concat(cod, ignore_index=True)
    del cod
    ev = ev.sort_values(["user", "time"], kind="stable").drop(columns="time").reset_index(drop=True)
    ev["user"] = ev["user"].astype("category")
    print(len(ev), "eventos", ev.user.nunique(), "usuarios", flush=True)
    ref = ev[ev.day <= FIN_REF_LANL]
    q = np.bincount(ref.s, minlength=K) + 1.0
    q /= q.sum()
    a, b = ref.groupby(["user", "day"], observed=True).s.shift(1), ref.groupby(["user", "day"], observed=True).s.shift(2)
    t = pd.DataFrame({"a": a.fillna(sc.MARKOV_INICIO).astype("int32"), "b": b.fillna(sc.MARKOV_INICIO).astype("int32"), "c": ref.s.astype("int32")})
    t = t.rename(columns={"a": "b", "b": "a"})[["a", "b", "c"]]  # a = s[-2], b = s[-1]
    pop_t = {tuple(k): int(n) for k, n in zip(*(lambda g: (g.index.tolist(), g.to_numpy()))(t.value_counts()))}
    del ref, t, a, b
    print("poblacion", len(pop_t), "transiciones", flush=True)
    r = correr(ev, {"pop_t": pop_t, "q": q, "desde": FIN_REF_LANL + 1}, dir_sal, workers)
    r.to_parquet(Path(dir_sal) / "puntajes.parquet", index=False)
    print(json.dumps(metricas(r), indent=1))


def metricas(r):
    v = np.log1p(r["n"])
    perm = [c for c in r if c.startswith("perm")]
    sp = lambda a, b: round(float(pd.Series(a).corr(pd.Series(b), method="spearman")), 4)  # noqa: E731
    por_p = [sp(r["normal"], r[c]) for c in perm]
    # por usuario, para no leer la dispersion entre usuarios como orden
    du = pd.DataFrame({c: r[c] - r.groupby("user")[c].transform("mean") for c in ["normal", *perm, "sin_orden"]})
    return {"usuario_dias": int(len(r)), "usuarios": int(r.user.nunique()),
            "spearman_normal_permutado": {"media": round(float(np.mean(por_p)), 4), "rango": [min(por_p), max(por_p)]},
            "spearman_normal_sin_orden": sp(r["normal"], r["sin_orden"]),
            "spearman_intra_usuario_permutado": round(float(np.mean([sp(du["normal"], du[c]) for c in perm])), 4),
            "spearman_intra_usuario_sin_orden": sp(du["normal"], du["sin_orden"]),
            "spearman_log_volumen": {c: sp(r[c], v) for c in ("normal", "perm0", "sin_orden")}}


def selftest():
    q = np.array([0.5, 0.5])
    pop_t = {(-1, -1, 0): 5, (-1, 0, 1): 5, (0, 1, 0): 5, (1, 0, 1): 5}
    pop = sc.markov_conteos(pop_t)
    t = transiciones([0, 1, 0])
    assert t[(-1, -1, 0)] == 1 and t[(-1, 0, 1)] == 1 and t[(0, 1, 0)] == 1
    from export_markov_reference import llr_dia, transiciones as t0
    assert dict(t) == t0([0, 1, 0])
    perfil = sc.markov_conteos(transiciones([1, 1, 0, 1, 1]))
    assert abs(llr_seq([0, 1, 1], perfil, pop, q, {}, {}) - llr_dia([0, 1, 1], perfil, pop, q)) < 1e-12
    dias = [(i, np.array([0, 1, 0, 1])) for i in range(1, 6)]
    uni_pop = np.array([10.0, 10.0])
    f = puntuar_usuario(dias, pop, uni_pop, q, 0, {})
    assert [x[0] for x in f] == [4, 5]  # minimo 3 dias
    assert abs(llr_sin_orden(np.array([0, 1]), np.array([5.0, 5.0]), uni_pop, q)) < 1e-9
    print("selftest OK")


if __name__ == "__main__":
    a = sys.argv
    if a[1] == "selftest":
        selftest()
    elif a[1] == "clue":
        clue(a[2], int(a[3]) if len(a) > 3 else 8)
    else:
        lanl(a[2], a[3], int(a[4]) if len(a) > 4 else 8)
