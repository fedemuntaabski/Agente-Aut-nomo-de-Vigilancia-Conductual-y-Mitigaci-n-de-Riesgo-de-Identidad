"""F1 del /goal: variantes del Markov en linea sobre CLUE, solo DEV (protocolo docs/revision_modelos_20261028/11_protocolo.md §1).

Extiende `markov_usuario.py clue_online` (misma referencia poblacional, mismo control de fuga, mismo LLR) con:
orden 1/2 (backoff), simbolo tipo x franja de 6 h (hora de Viena), alfa {0,5; 1; 2}, minimo de dias {3; 7} y ventana
de historia completa o de 90 dias. Una pasada por (orden, franja, ventana) puntua las 3 alfas a la vez y guarda los
dias de historia, asi el minimo se filtra despues. Solo lectura; salidas en data/sandbox/20261028/f1/.

    python scripts/analysis/markov_variantes.py selftest
    python scripts/analysis/markov_variantes.py grilla        # 8 pasadas -> scores_*.parquet + grilla.json
    python scripts/analysis/markov_variantes.py elegir        # criterio unico -> eleccion.json
    python scripts/analysis/markov_variantes.py combinar      # OR / max / promedio con ISO + XAI
"""
import json
import sys
from collections import deque
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from markov_usuario import CORTE, auc, boot_auc, boot_dif, dias_de, leer_clue  # noqa: E402

OUT = Path("data/sandbox/20261028/f1")
ALPHAS = (0.5, 1.0, 2.0)
ESC_S1 = ["S1_similar", "S1_disimil"]
ESC_SENS = ["S2_k2", "S2_k5", "S2_k10", "S2_archivos_k10", "S3"]
MIN_DIAS = 3  # minimo tecnico de la pasada; el 7 se filtra despues


class Modelo:
    """Conteos de transicion de orden 1 (y 2) con estado de inicio de dia K. Densos: K <= 176 simbolos."""

    def __init__(self, K, q, orden):
        self.K, self.q, self.orden = K, q, orden
        S = K + 1
        self.t1, self.r1 = np.zeros((S, K)), np.zeros(S)
        if orden == 2:
            self.t2, self.r2 = np.zeros((S, S, K)), np.zeros((S, S))

    def _ctx(self, s):
        K = self.K
        return np.concatenate(([K], s[:-1])), np.concatenate(([K, K], s[:-2]))[: len(s)]

    def sumar(self, s, signo=1.0):
        p1, p2 = self._ctx(s)
        np.add.at(self.t1, (p1, s), signo); np.add.at(self.r1, p1, signo)
        if self.orden == 2:
            np.add.at(self.t2, (p2, p1, s), signo); np.add.at(self.r2, (p2, p1), signo)

    def logp(self, s, a):
        p1, p2 = self._ctx(s)
        p = (self.t1[p1, s] + a * self.q[s]) / (self.r1[p1] + a)
        if self.orden == 2:
            p = (self.t2[p2, p1, s] + a * p) / (self.r2[p2, p1] + a)
        return np.log(p)


def llr(user, pop, s, a):
    return float((pop.logp(s, a) - user.logp(s, a)).mean())


def top3(user, pop, s, a, nombres):
    """XAI: las 3 transiciones (a -> b) con mayor contribucion log p_pob - log p_usuario sumada en el dia."""
    c = pop.logp(s, a) - user.logp(s, a)
    prev = np.concatenate(([user.K], s[:-1]))
    df = pd.DataFrame({"a": prev, "b": s, "c": c}).groupby(["a", "b"])["c"].sum().nlargest(3)
    nom = lambda i: "inicio" if i == user.K else nombres[i]  # noqa: E731
    return "; ".join(f"{nom(i)} -> {nom(j)} ({v:+.2f})" for (i, j), v in df.items())


def cargar(franja):
    ev = leer_clue()
    esc = pd.read_parquet("data/benchmark/ampliado/escenarios.parquet", columns=["world_id", "uid", "time", "type"])
    tipos = sorted(set(ev["type"]) | set(esc["type"]))
    idx = {t: i for i, t in enumerate(tipos)}
    nombres = list(tipos)
    for d in (ev, esc):
        d["type_id"] = d["type"].map(idx).astype(np.int64)
        if franja:
            f = (d["time"].dt.tz_convert("Europe/Vienna").dt.hour // 6).to_numpy()
            d["type_id"] = d["type_id"] * 4 + f
    if franja:
        nombres = [f"{t}@{h * 6:02d}-{h * 6 + 6:02d}" for t in tipos for h in range(4)]
    K = len(nombres)
    tr = ev[ev["time"].dt.date <= CORTE]
    q = np.bincount(tr["type_id"], minlength=K) + 1.0
    return ev, esc, K, q / q.sum(), nombres


def pasada(orden, franja, ventana, con_xai=False, alpha_xai=1.0):
    """Puntua todos los dias reales (label 0) y los de los mundos DEV sin pais (label 1). ventana None = completa."""
    ev, esc, K, q, nombres = cargar(franja)
    todos = dias_de(ev.copy())
    pop = Modelo(K, q, orden)
    for ds in todos.values():
        for d, s in ds:
            if d <= CORTE:
                pop.sumar(s)
    mundos = pd.read_parquet("data/benchmark/ampliado/mundos.parquet")
    dev = mundos[(mundos.bench == "DEV") & mundos.escenario.isin(ESC_S1 + ESC_SENS) & (mundos.pais == "sin_pais")]
    pos = dias_de(esc[esc.world_id.isin(dev.world_id)].assign(uid=lambda d: d.world_id.astype(str) + "|" + d.uid))
    T = dict(zip(dev.world_id, dev["T"].dt.date))
    pos_por_uid = {}
    for key, ds in pos.items():
        w, uid = key.split("|", 1)
        pos_por_uid.setdefault(uid, []).extend((T[int(w)], d, int(w), s) for d, s in ds)
    filas = []

    def puntuar(w, uid, d, label, s, user, nd):
        f = [w, uid, str(d), label, len(s), nd, *(llr(user, pop, s, a) for a in ALPHAS)]
        if con_xai:
            f.append(top3(user, pop, s, alpha_xai, nombres))
        filas.append(f)

    for uid, ds in todos.items():
        user, hist = Modelo(K, q, orden), deque()
        pend = sorted(pos_por_uid.get(uid, []), key=lambda t: t[0])

        def podar(hasta):
            while ventana and hist and (hasta - hist[0][0]).days > ventana:
                user.sumar(hist.popleft()[1], -1.0)

        for d, s in ds:
            while pend and pend[0][0] <= d:
                tt, dd, w, x = pend.pop(0)
                podar(tt)
                if len(hist) >= MIN_DIAS:
                    puntuar(w, uid, dd, 1, x, user, len(hist))
            podar(d)
            if len(hist) >= MIN_DIAS:
                puntuar(-1, uid, d, 0, s, user, len(hist))
            user.sumar(s); hist.append((d, s))
        for tt, dd, w, x in pend:
            podar(tt)
            if len(hist) >= MIN_DIAS:
                puntuar(w, uid, dd, 1, x, user, len(hist))
    cols = ["world_id", "uid", "date", "label", "n", "nd", *(f"llr_a{a}" for a in ALPHAS)]
    return pd.DataFrame(filas, columns=cols + (["xai"] if con_xai else []))


def base_benchmark():
    sc = pd.read_parquet("data/benchmark/ampliado/scores_v1.parquet")
    sc = sc[sc["pais"].isin(["sin_pais", "original"])]
    b = sc[["world_id", "uid", "date", "label", "escenario", "risk_iso", "risk_lstm", "hibrido", "hibrido_decay"]]
    return b.assign(date=b["date"].astype(str)).rename(columns={"uid": "victima"})


def evaluar(r, col, min_dias, base, vict):
    """FPR proxy (p95 de dias reales <= corte -> dias reales post-corte) y AUC S1 sobre las filas del benchmark."""
    r = r[r.nd >= min_dias]
    post = pd.to_datetime(r["date"]).dt.date > CORTE
    neg = r[(r.label == 0)]
    thr = neg.loc[~post[neg.index], col].quantile(0.95)
    negt = neg.loc[post[neg.index], col]
    m = r.rename(columns={"uid": "victima"}).merge(base, on=["world_id", "victima", "date", "label"], how="inner")
    m = m[(m.label == 1) | m.victima.isin(vict)]
    res = {"fpr_proxy": round(float((negt > thr).mean()), 4), "umbral_p95": round(float(thr), 4),
           "dias_test": int(len(negt))}
    for e in ESC_S1:
        x = pd.concat([m[m.escenario == e], m[m.label == 0]])
        res[e] = round(float(auc(x.loc[x.label == 1, col], x.loc[x.label == 0, col])), 4)
    res["auc_media_s1"] = round((res["S1_similar"] + res["S1_disimil"]) / 2, 4)
    return res, m


def nombre(o, f, v):
    return f"o{o}_f{int(f)}_v{v or 'todo'}"


def grilla():
    OUT.mkdir(parents=True, exist_ok=True)
    base = base_benchmark()
    mundos = pd.read_parquet("data/benchmark/ampliado/mundos.parquet")
    vict = set(mundos.loc[mundos.bench == "DEV", "victima"])
    res = json.loads((OUT / "grilla.json").read_text()) if (OUT / "grilla.json").exists() else {}
    for o in (1, 2):
        for f in (False, True):
            for v in (None, 90):
                n = nombre(o, f, v)
                p = OUT / f"scores_{n}.parquet"
                if not p.exists():
                    t0 = pd.Timestamp.now()
                    pasada(o, f, v).to_parquet(p)
                    print(n, "pasada", (pd.Timestamp.now() - t0).total_seconds(), "s", flush=True)
                r = pd.read_parquet(p)
                for a in ALPHAS:
                    for md in (3, 7):
                        k = f"{n}_a{a}_min{md}"
                        res[k], _ = evaluar(r, f"llr_a{a}", md, base, vict)
                        print(k, res[k], flush=True)
                (OUT / "grilla.json").write_text(json.dumps(res, indent=1))


SIMPLEZA = lambda k: (int(k.split("_")[0][1]), int(k.split("_")[1][1]), abs(float(k.split("_a")[1].split("_")[0]) - 1),  # noqa: E731
                      int(k.split("min")[1]), "todo" not in k)


def elegir():
    g = json.loads((OUT / "grilla.json").read_text())
    ok = {k: v for k, v in g.items() if v["fpr_proxy"] <= 0.05}
    mejor = max(v["auc_media_s1"] for v in ok.values())
    empatados = [k for k, v in ok.items() if mejor - v["auc_media_s1"] < 0.005]
    k = min(empatados, key=SIMPLEZA)
    ref = "o1_f0_vtodo_a1.0_min3"
    out = {"elegida": k, "metricas": g[k], "empatados_<0,005": sorted(empatados), "referencia_prototipo": ref,
           "metricas_referencia": g[ref], "n_variantes": len(g), "n_cumplen_fpr": len(ok)}
    (OUT / "eleccion.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))


def combinar():
    e = json.loads((OUT / "eleccion.json").read_text())
    k = e["elegida"]
    o, f, v = k.split("_")[:3]
    a, md = float(k.split("_a")[1].split("_")[0]), int(k.split("min")[1])
    r = pasada(int(o[1]), f == "f1", None if v == "vtodo" else int(v[1:]), con_xai=True, alpha_xai=a)
    r.to_parquet(OUT / "scores_elegida_xai.parquet")
    col = f"llr_a{a}"
    mundos = pd.read_parquet("data/benchmark/ampliado/mundos.parquet")
    vict = set(mundos.loc[mundos.bench == "DEV", "victima"])
    _, m = evaluar(r, col, md, base_benchmark(), vict)
    m = m.rename(columns={col: "markov"})
    proto = pd.read_parquet(OUT / "scores_o1_f0_vtodo.parquet").query("nd >= 3")
    proto = proto[["world_id", "uid", "date", "label", "llr_a1.0"]].rename(columns={"uid": "victima", "llr_a1.0": "markov_proto"})
    m = m.merge(proto, on=["world_id", "victima", "date", "label"], how="left")
    neg = m[m.label == 0]
    pct = lambda s, ref: np.searchsorted(np.sort(ref), s, side="right") / len(ref)  # noqa: E731
    for c in ("risk_iso", "markov"):
        m[f"pct_{c}"] = pct(m[c].to_numpy(), neg[c].to_numpy())
    m["max_pct"] = m[["pct_risk_iso", "pct_markov"]].max(1)
    m["prom_pct"] = m[["pct_risk_iso", "pct_markov"]].mean(1)
    neg = m[m.label == 0]
    q = lambda c, x: neg[c].quantile(1 - x)  # noqa: E731
    alertas = {
        "a_or_mitad": (m.risk_iso > q("risk_iso", 0.025)) | (m.markov > q("markov", 0.025)),
        "b_max_pct": m.max_pct > q("max_pct", 0.05),
        "c_promedio_pct": m.prom_pct > q("prom_pct", 0.05),
        "iso_solo": m.risk_iso > q("risk_iso", 0.05),
        "markov_solo": m.markov > q("markov", 0.05),
        "hibrido_alto_prod": m.hibrido_decay >= 70,
    }
    # a': cuantil comun para que la union de exactamente 5 %
    lo, hi = 0.0, 0.05
    for _ in range(40):
        x = (lo + hi) / 2
        u = ((neg.risk_iso > q("risk_iso", x)) | (neg.markov > q("markov", x))).mean()
        lo, hi = (x, hi) if u < 0.05 else (lo, x)
    alertas["a2_or_mitad_union5"] = (m.risk_iso > q("risk_iso", lo)) | (m.markov > q("markov", lo))
    rng = np.random.default_rng(42)
    g = {vv: x.index.to_numpy() for vv, x in m.groupby("victima")}
    vs = list(g)
    muestras = [np.concatenate([g[vv] for vv in rng.choice(vs, len(vs))]) for _ in range(1000)]
    res = {"elegida": k, "cuantil_a2": round(lo, 5), "negativos": int(len(neg)), "victimas": int(m.victima.nunique()),
           "fpr": {}, "recall": {}, "auc": {}}
    for nom, al in alertas.items():
        al = al.to_numpy()
        res["fpr"][nom] = round(float(al[m.label.to_numpy() == 0].mean()), 4)
        for esc in ESC_S1 + ESC_SENS:
            sel = ((m.escenario == esc) & (m.label == 1)).to_numpy()
            est = [al[i][sel[i]].mean() for i in muestras if sel[i].any()]
            res["recall"].setdefault(esc, {})[nom] = [round(float(al[sel].mean()), 3),
                                                      *np.percentile(est, [2.5, 97.5]).round(3).tolist()]
    for esc in ESC_S1 + ESC_SENS:
        x = pd.concat([m[m.escenario == esc], m[m.label == 0]])
        res["auc"][esc] = {c: [round(z, 3) for z in boot_auc(x, c)] for c in ("markov", "risk_iso", "hibrido_decay", "max_pct")}
        res["auc"][esc]["dif_markov-hibrido"] = boot_dif(x, "markov", "hibrido_decay")
        xp = x.dropna(subset=["markov_proto"])
        res["auc"][esc]["markov_proto"] = [round(z, 3) for z in boot_auc(xp, "markov_proto")]
        res["auc"][esc]["dif_markov-prototipo"] = boot_dif(xp, "markov", "markov_proto")
    res["sensibilidad_perdida_vs_iso_>0,05"] = {
        nom: [esc for esc in ESC_SENS if res["recall"][esc]["iso_solo"][0] - res["recall"][esc][nom][0] > 0.05]
        for nom in alertas}
    ej = m[m.label == 1].sort_values("markov", ascending=False)
    res["xai_ejemplos"] = ej.head(5)[["escenario", "victima", "date", "markov", "xai"]].astype(str).to_dict("records")
    m.to_parquet(OUT / "combinaciones_dev.parquet")
    (OUT / "combinaciones.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    print(json.dumps(res, indent=1, ensure_ascii=False))


def selftest():
    K, q = 3, np.ones(3) / 3
    for o in (1, 2):
        u, p = Modelo(K, q, o), Modelo(K, q, o)
        for _ in range(5):
            u.sumar(np.array([0, 1, 2] * 20))
        p.sumar(np.array([0, 1, 2, 2, 1, 0] * 10))
        assert llr(u, p, np.array([2, 1, 0] * 5), 1.0) > llr(u, p, np.array([0, 1, 2] * 5), 1.0)
        t1 = u.t1.copy(); x = np.array([2, 2, 1]); u.sumar(x); u.sumar(x, -1.0)
        assert np.allclose(t1, u.t1)  # la ventana resta exactamente lo que sumo
    # orden 2 distingue contexto que orden 1 no ve: 0 1 2 / 2 1 0 alternados
    u1, u2 = Modelo(K, q, 1), Modelo(K, q, 2)
    for m in (u1, u2):
        m.sumar(np.array([0, 1, 2, 2, 1, 0] * 30))
    s = np.array([0, 1, 0, 2, 1, 2] * 3)
    assert u2.logp(s, 1.0).mean() < u1.logp(s, 1.0).mean()
    print("selftest OK")


if __name__ == "__main__":
    {"selftest": selftest, "grilla": grilla, "elegir": elegir, "combinar": combinar}[sys.argv[1]]()
