"""Reparto de alfa por detector, exploratorio (11d_protocolo_goal4.md, enmienda 1): solo LANL 2017 dias 1-30.

alfa_i proporcional a (alfa/3) / r_i, con r_i = FPR observada / pedida en dias <= 20; se verifica en dias 21-30 contra
el reparto alfa/3. Dias 31-90 no se leen.

    python scripts/lanl/reparto_alfa.py DIR_DIAS SALIDA.json
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest

sys.path.insert(0, str(Path(__file__).parent))
import evaluar_lanl2017 as E  # noqa: E402

CORTE = 20


def umbral_q(x, cols, qs, tipo, ventana=14, min_ref=2):
    """Como E.umbral_movil_tipo, con un cuantil por detector."""
    por = {c: np.zeros(len(x), bool) for c in cols}
    ok = np.zeros(len(x), bool)
    for d in sorted(x.day.unique()):
        dias_ref = [e for e in range(d - ventana, d) if tipo.get(e) == tipo[d]]
        ref = x[x.day.isin(dias_ref)]
        sel = (x.day == d).to_numpy()
        if ref.day.nunique() < min_ref:
            continue
        ok[sel] = True
        for c in cols:
            por[c][sel] = (x.loc[sel, c] > ref[c].quantile(qs[c])).to_numpy()
    return por, ok


def main(dir_dias, salida):
    t = pd.concat([pd.read_parquet(Path(dir_dias) / f"wls_day-{d:02d}.parquet") for d in range(1, 31)], ignore_index=True)
    t = t[t.user.str.match(r"^User\d+$") & (t.day <= 30)]
    x = E.dias_usuario(t).reset_index(drop=True)
    tipo = E.tipo_dia(x, 31)
    iso = IsolationForest(n_estimators=200, random_state=0).fit(np.log1p(x.loc[x.day <= CORTE, E.ISO_COLS]))
    x["iso_host"] = -iso.decision_function(np.log1p(x[E.ISO_COLS]))
    det = E.DET + ["iso_host"]
    res = {"usuario_dias": int(len(x)), "dias": [int(x.day.min()), int(x.day.max())]}
    for alfa in (0.05, 0.01):
        base = alfa / len(det)
        por, ok = umbral_q(x, det, {c: 1 - base for c in det}, tipo)
        dev = (x.day <= CORTE).to_numpy() & ok
        ver = (x.day > CORTE).to_numpy() & ok
        r_i = {c: float(por[c][dev].mean()) / base for c in det}
        pesos = {c: 1 / max(r_i[c], 1e-6) for c in det}
        k = alfa / sum(pesos.values())
        alfas = {c: min(k * pesos[c], alfa) for c in det}
        por2, _ = umbral_q(x, det, {c: 1 - alfas[c] for c in det}, tipo)
        o1, o2 = np.zeros(len(x), bool), np.zeros(len(x), bool)
        for c in det:
            o1 |= por[c]; o2 |= por2[c]
        res[str(alfa)] = {"r_i": {c: round(v, 3) for c, v in r_i.items()}, "alfa_i": {c: round(v, 5) for c, v in alfas.items()},
                          "fpr_verif_alfa3": round(float(o1[ver].mean()), 4), "fpr_verif_reparto": round(float(o2[ver].mean()), 4),
                          "usuario_dias_verif": int(ver.sum())}
    Path(salida).write_text(json.dumps(res, indent=1), encoding="utf-8")
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
