"""F1b del /goal: usuarios de CLUE (protocolo docs/revision_modelos_20261028/11_protocolo.md §2). Solo lectura.

    python scripts/analysis/usuarios_f1b.py perfil   # perfil de comportamiento de todos los uids -> perfil_comportamiento.csv
    python scripts/analysis/usuarios_f1b.py u2u3     # metricas sin victimas automaticas (U-2) y FPR por patron (U-3)
Salidas en data/sandbox/20261028/f1b/.
"""
import glob
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).parents[1])]
from _score_common import clasificar_comportamiento  # noqa: E402
from markov_usuario import boot_auc  # noqa: E402

OUT = Path("data/sandbox/20261028/f1b")
AUTO_H2_DEV = {"big-maroon-lynx-radiocontroller", "comparative-peach-stingray-funeralfurnisher",
               "delicious-ivory-crocodile-textileengineer", "intact-gray-marlin-trademarkagent",
               "meaningful-blue-viper-tankerdriver", "smiling-lavender-guppy-herbalist"}


def perfil():
    OUT.mkdir(parents=True, exist_ok=True)
    p = pd.read_parquet("data/sandbox/20261028/clue_usuarios/perfil_usuarios.parquet")
    tops = []
    for f in sorted(glob.glob("data/processed/clean_*.parquet")):
        d = pd.read_parquet(f, columns=["uid", "type"])
        tops.append(d.groupby(["uid", "type"]).size())
    t = pd.concat(tops).groupby(level=[0, 1]).sum()
    top = (t.groupby(level=0).max() / t.groupby(level=0).sum()).rename("tipo_top_pct")
    p = p.merge(top, left_on="uid", right_index=True, how="left")
    p["cat_comportamiento"] = [
        "anonymous_ip" if ut == "ipaddress" else
        clasificar_comportamiento(r.eventos, r.dias, r.horas_dia_med, r.pct_fuera_horario, r.pct_fin_de_semana, r.tipo_top_pct)
        for ut, r in zip(p.uidType, p.itertuples())]
    p.to_csv(OUT / "perfil_comportamiento.csv", index=False)
    x = p[p.cat.isin(["valid", "service_account"])]
    tab = pd.crosstab(x.cat, x.cat_comportamiento, values=x.eventos, aggfunc=["count", "sum"])
    print(tab)
    cambia = x[(x.cat != x.cat_comportamiento) & (x.cat_comportamiento != "low_activity")]
    (OUT / "reclasificacion.json").write_text(json.dumps({
        "tabla": str(tab),
        "pasan_a_humano": cambia[cambia.cat_comportamiento == "valid"][["uid", "eventos", "dias", "horas_dia_med", "pct_fuera_horario", "pct_fin_de_semana", "tipo_top_pct"]].round(3).to_dict("records"),
        "pasan_a_maquina": cambia[cambia.cat_comportamiento == "service_account"][["uid", "eventos", "dias", "horas_dia_med", "pct_fuera_horario", "pct_fin_de_semana", "tipo_top_pct"]].round(3).to_dict("records"),
    }, indent=1, default=str))


def u2u3():
    m = pd.read_parquet("data/sandbox/20261028/f1/combinaciones_dev.parquet")
    p = pd.read_csv(OUT / "perfil_comportamiento.csv").set_index("uid")
    auto_regla = {u for u in m.victima.unique() if p.cat_comportamiento.get(u) == "service_account"}
    neg = m[m.label == 0]
    thr_max = neg.max_pct.quantile(0.95)
    res = {"auto_h2": sorted(AUTO_H2_DEV), "auto_regla_u1": sorted(auto_regla), "u2": {}}
    for nom, excl in (("todas", set()), ("sin_auto_h2", AUTO_H2_DEV), ("sin_auto_u1", auto_regla), ("solo_auto_h2", None)):
        x = m[m.victima.isin(AUTO_H2_DEV)] if excl is None else m[~m.victima.isin(excl)]
        r = {"victimas": int(x.victima.nunique()), "negativos": int((x.label == 0).sum())}
        for e in ("S1_similar", "S1_disimil"):
            y = pd.concat([x[x.escenario == e], x[x.label == 0]])
            r[e] = {c: [round(v, 3) for v in boot_auc(y, c)] for c in ("markov", "hibrido_decay")}
            pos = y[y.label == 1]
            r[e]["recall_max_pct"] = round(float((pos.max_pct > thr_max).mean()), 3)
            r[e]["recall_hibrido_alto"] = round(float((pos.hibrido_decay >= 70).mean()), 3)
        n = x[x.label == 0]
        r["fpr_max_pct"] = round(float((n.max_pct > thr_max).mean()), 4)
        r["fpr_hibrido_alto"] = round(float((n.hibrido_decay >= 70).mean()), 4)
        res["u2"][nom] = r
    # U-3: FPR por patron en el periodo de test de ISO (todos los usuarios, dias reales > corte)
    d = pd.read_parquet("data/benchmark/ampliado/dias_v1.parquet")
    d = d[pd.to_datetime(d.date) > pd.Timestamp("2021-08-02")]
    d["patron"] = d.uid.map(p.cat_comportamiento).map({"service_account": "automatico"}).fillna("humano")
    mk = pd.read_parquet("data/sandbox/20261028/f1/scores_elegida_xai.parquet").query("label == 0 and nd >= 3")
    d = d.merge(mk[["uid", "date", "llr_a1.0"]].rename(columns={"llr_a1.0": "markov"}).assign(date=lambda z: z.date.astype(str)),
                left_on=["uid", d.date.astype(str)], right_on=["uid", "date"], how="left", suffixes=("", "_m"))
    ref_iso, ref_mk = np.sort(neg.risk_iso), np.sort(neg.markov)
    pi = np.searchsorted(ref_iso, d.risk_iso, side="right") / len(ref_iso)
    pm = np.where(d.markov.isna(), 0, np.searchsorted(ref_mk, d.markov.fillna(-1e9), side="right") / len(ref_mk))
    d["alerta_candidato"] = np.maximum(pi, pm) > thr_max
    d["alerta_hibrido"] = d.hibrido_decay >= 70
    res["u3"] = {k: {"usuario_dias": int(len(g)), "usuarios": int(g.uid.nunique()),
                     "fpr_hibrido_alto": round(float(g.alerta_hibrido.mean()), 4),
                     "fpr_candidato_max_pct": round(float(g.alerta_candidato.mean()), 4),
                     "con_markov": int(g.markov.notna().sum())}
                 for k, g in [("todos", d), *d.groupby("patron")]}
    (OUT / "u2u3.json").write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    {"perfil": perfil, "u2u3": u2u3}[sys.argv[1]]()
