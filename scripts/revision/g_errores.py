"""G, fase C: diagnostico de errores del vigente con las dos rondas (mismas definiciones que c_errores.py).

Por caso etiquetado (union): linea base propia (p90 de 30 dias activos previos, maximo previo), ritmo de rafaga,
evento de grupo, z poblacional del scaler del IF y feature dominante, componente de la alerta y, como descripcion
(NO como detector: copia la regla del protocolo), si el dia tiene un link publico o un cambio de permisos publico.
Escribe reports/revision_modelos/g/errores_*.csv y data/sandbox/20261207/g/casos_errores.parquet.

    python scripts/revision/g_errores.py
"""
import json
import pickle
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
OUT = REPO / "reports/revision_modelos/g"
SB = REPO / "data/sandbox/20261207/g"
GRUPOS = {
    "lecturas": ["file_accessed"], "escrituras": ["file_written", "file_created", "file_updated"],
    "borrados": ["file_deleted", "deleted_from_trashbin"],
    "admin": ["user_added_to_group", "user_created", "user_removed_from_group", "quota_changed", "user_became_groupadmin",
              "group_created", "user_deleted", "password_changed", "app_enabled", "email_changed", "app_disabled"],
    "login_failed": ["login_failed"],
}
PUBLICO = ["shared_link", "public_share_update_permission", "public_share_password_changed", "public_share_expiration_date_changed"]
IF_COLS = ["n_events", "n_distinct_types", "n_distinct_countries", "n_file_events", "n_login_events", "avg_hour",
           "off_hours_ratio", "type_entropy"]


def dias():
    ev = pd.read_parquet(REPO / "data/sandbox/20261111/etiquetado/eventos_dev.parquet", columns=["uid", "time", "type", "path"])
    ev["date"] = ev["time"].dt.strftime("%Y-%m-%d")
    GRUPOS["comparticion"] = sorted(t for t in ev.type.unique() if "share" in t)
    GRUPOS["publico"] = PUBLICO
    ev["raiz"] = ev["path"].fillna("").str.extract(r"^/?([^/]+)")[0]
    ev = ev.sort_values(["uid", "time"])
    ev["dt"] = ev.groupby("uid")["time"].diff().dt.total_seconds()
    d = ev.groupby(["uid", "date"]).agg(n_events=("type", "size"), rafaga=("dt", lambda s: float((s < 2).mean()))).reset_index()
    for g, ts in GRUPOS.items():
        d = d.merge(ev[ev.type.isin(ts)].groupby(["uid", "date"]).size().rename(g), on=["uid", "date"], how="left")
    d = d.fillna({g: 0 for g in GRUPOS}).sort_values(["uid", "date"]).reset_index(drop=True)
    for col in ["n_events", "lecturas", "escrituras", "borrados", "comparticion", "rafaga"]:
        p90, mx = [], []
        for _, g in d.groupby("uid", sort=False):
            v = g[col].to_numpy(float)
            for i in range(len(v)):
                prev = v[max(0, i - 30):i]
                p90.append(np.quantile(prev, 0.9) if len(prev) else np.nan)
                mx.append(v[:i].max() if i else np.nan)
        d[f"{col}_p90"], d[f"{col}_max"] = p90, mx
    d["dias_previos"] = d.groupby("uid").cumcount()
    r = ev.dropna(subset=["raiz"]).groupby(["date", "raiz"]).uid.nunique().rename("u").reset_index()
    er = ev.dropna(subset=["raiz"])[["uid", "date", "raiz"]].drop_duplicates().merge(r, on=["date", "raiz"])
    d = d.merge(er.groupby(["uid", "date"]).u.max().sub(1).rename("otros_usuarios_misma_raiz").reset_index(), on=["uid", "date"],
                how="left").fillna({"otros_usuarios_misma_raiz": 0})
    # dias con link publico en DEV (para dimensionar, no para detectar)
    return d


def resumen(g):
    return pd.Series({"n": len(g), "normal_para_el_usuario": int(g.normal.sum()), "record_eventos": int(g.record.sum()),
                      "rafaga_habitual": int(g.rafaga_habitual.sum()), "evento_de_grupo": int(g.grupo.sum()),
                      "historia_<5d": int((g.dias_previos < 5).sum()), "categoria_automatizacion": int((g.categoria == "automatizacion").sum()),
                      "dia_con_link_publico": int((g.publico > 0).sum()), "U34": int((g.usuario == "U34").sum()),
                      "mediana_dia/p90_propio": float(g.ratio.median()), "mediana_z_max": float(g.z_max.median())})


def main():
    u = pd.read_parquet(SB / "etiquetas_unidas.parquet")
    u = u[u.veredicto != "no_se_puede_saber"]
    d = dias()
    vig = pd.read_parquet(REPO / "data/benchmark/ampliado/scores_rev_vigente.parquet")
    x = u.merge(d, on=["uid", "date"], how="left", validate="1:1").merge(
        vig[["uid", "date"] + [c for c in IF_COLS if c not in ("n_events", "n_distinct_countries")]], on=["uid", "date"])
    sc = pickle.load(open(REPO / "data/feature/scaler_isoforest.pkl", "rb"))
    z = pd.DataFrame(sc.transform(x.assign(n_distinct_countries=1)[IF_COLS].to_numpy()), columns=IF_COLS, index=x.index)
    z = z.drop(columns="n_distinct_countries")
    x["feature_z_max"], x["z_max"] = z.abs().idxmax(axis=1), z.abs().max(axis=1)
    x["ratio"] = x.n_events / x.n_events_p90.replace(0, np.nan)
    x["record"] = x.n_events > x.n_events_max
    x["normal"] = (x.ratio <= 1.5) & ~x.record
    x["rafaga_habitual"] = (x.rafaga >= 0.5) & (x.rafaga_p90 >= 0.5)
    x["grupo"] = x.otros_usuarios_misma_raiz >= 2
    x["resultado"] = np.select([x.vigente & x.y, x.vigente & ~x.y, ~x.vigente & x.y], ["TP", "FP", "FN"], "TN")
    x.to_parquet(SB / "casos_errores.parquet", index=False)
    OUT.mkdir(parents=True, exist_ok=True)
    t = {}
    t["por_resultado"] = x.groupby("resultado").apply(resumen).reset_index()
    t["por_resultado_y_ronda"] = x.groupby(["ronda", "resultado"]).apply(resumen).reset_index()
    fp = x[x.resultado == "FP"]
    t["fp_por_categoria"] = fp.groupby("categoria").apply(resumen).reset_index().sort_values("n", ascending=False)
    t["fp_por_componente"] = fp.groupby("componente").apply(resumen).reset_index()
    t["feature_dominante"] = pd.crosstab(x.feature_z_max, x.resultado).reset_index()
    t["fp_por_usuario"] = fp.usuario.value_counts().rename_axis("usuario").rename("FP").reset_index()
    pos = x[x.y]
    t["positivos_por_categoria"] = pd.crosstab(pos.categoria, pos.resultado).reset_index()
    cols = ["caso_id", "ronda", "bloque", "usuario", "date", "resultado", "categoria", "confianza", "nivel_decay", "hibrido_decay",
            "risk_iso", "anom_iso", "componente", "ratio", "record", "feature_z_max", "z_max", "publico", "comparticion",
            "dias_previos", "D1", "D1b", "comentario"]
    t["fn"] = x[x.resultado == "FN"][cols]
    t["fp_r2"] = x[(x.resultado == "FP") & (x.ronda == "R2")][cols]
    t["tp"] = x[x.resultado == "TP"][cols]
    for k, v in t.items():
        v.to_csv(OUT / f"errores_{k}.csv", index=False, float_format="%.3f", lineterminator="\n")
    # link publico como descripcion: tasa de positivos con y sin link publico, en la union y en DEV
    desc = {"dias_dev_con_link_publico": int((d.publico > 0).sum()), "dias_dev": len(d),
            "union_con_link_publico": {"n": int((x.publico > 0).sum()), "positivos": int(x[x.publico > 0].y.sum())},
            "union_sin_link_publico": {"n": int((x.publico == 0).sum()), "positivos": int(x[x.publico == 0].y.sum())},
            "fn_comparticion_con_link_publico": int(((x.resultado == "FN") & (x.categoria == "comparticion_externa") & (x.publico > 0)).sum()),
            "fn_total": int((x.resultado == "FN").sum())}
    (OUT / "errores_resumen.json").write_text(json.dumps(desc, indent=1), encoding="utf-8")
    pd.set_option("display.width", 300); pd.set_option("display.max_colwidth", 70); pd.set_option("display.max_columns", 40)
    for k in ["por_resultado", "por_resultado_y_ronda", "fp_por_categoria", "fp_por_componente", "feature_dominante", "positivos_por_categoria"]:
        print("==", k); print(t[k].to_string(index=False))
    print("== fp_por_usuario"); print(t["fp_por_usuario"].head(8).to_string(index=False))
    print("== fn"); print(t["fn"].drop(columns="comentario").to_string(index=False))
    print("== fp_r2"); print(t["fp_r2"].to_string(index=False))
    print(json.dumps(desc, indent=1))


if __name__ == "__main__":
    main()
