"""G6 del segundo /goal: por que la FPR del candidato `comp` sube 0,7 puntos (6,30 % contra 5,57 %, 17_ §4.2).

Re-puntua nada: lee scores_g6_comp.parquet (puntuar.py --artifacts-dir data/sandbox/20261028/comp --tag g6_comp) y
scores_v1.parquet (vigente). El scores_gate_candidato.parquet del 28/10 lo pisaron los gates posteriores.
Separa los negativos del gate (dias limpios post-corte de victimas DEV, label 0, como gate_promocion.py) por patron
del uid: maquina = service_account por volumen que no esta en `service_humanos`, o `valid` en `valid_maquina`
(reclasificacion de 15b_, data/sandbox/20261028/clue_usuarios/reclasificacion.json); humano = el resto de valid.
Solo lectura. Salida: data/sandbox/20261028b/g6/fpr_por_patron.json
"""
import json
from pathlib import Path

import pandas as pd

B = Path("data/benchmark/ampliado")
U = Path("data/sandbox/20261028/clue_usuarios")
rec = json.loads((U / "reclasificacion.json").read_text())
perfil = pd.read_parquet(U / "perfil_usuarios.parquet")[["uid", "cat"]]
mundos = pd.read_parquet(B / "mundos.parquet")
vict = set(mundos[(mundos.bench == "DEV") & (mundos.pais == "sin_pais")].victima)
maq = set(rec["valid_maquina"]) | (set(perfil.uid[perfil.cat == "service_account"]) - set(rec["service_humanos"]))
res = {}
for rol, tag in (("candidato_comp", "g6_comp"), ("vigente", "v1")):
    s = pd.read_parquet(B / f"scores_{tag}.parquet")
    neg = s[(s.label == 0) & s.uid.isin(vict) & (pd.to_datetime(s.date) > pd.Timestamp("2021-08-02"))]
    neg = neg.drop_duplicates(["uid", "date"])
    neg = neg.assign(patron=neg.uid.map(lambda u: "maquina" if u in maq else "humano"),
                     alto=neg.nivel_decay.isin(["alto", "critico"]))
    res[rol] = {"total": {"n": int(len(neg)), "fpr": round(float(neg.alto.mean()), 4)}}
    for p, g in neg.groupby("patron"):
        res[rol][p] = {"n": int(len(g)), "uids": int(g.uid.nunique()), "fpr": round(float(g.alto.mean()), 4),
                       "falsos_positivos": int(g.alto.sum())}
    top = neg[neg.alto].uid.value_counts().head(8)
    res[rol]["uids_con_mas_fp"] = {u: int(n) for u, n in top.items()}
Path("data/sandbox/20261028b/g6").mkdir(parents=True, exist_ok=True)
Path("data/sandbox/20261028b/g6/fpr_por_patron.json").write_text(json.dumps(res, indent=1))
print(json.dumps(res, indent=1))
