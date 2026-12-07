"""C: analisis de errores del vigente (FP y FN frente a la analista) y contraste con el default del 11/11.

Por cada uno de los 403 casos calcula, desde los eventos reales (cache eventos_dev.parquet de la ronda 1):
- desvio respecto de la linea base PROPIA: dia / p90 de los 30 dias activos previos (eventos, lecturas, escrituras,
  borrados, comparticion, admin, login_failed), y si el dia es el maximo historico del usuario;
- desvio POBLACIONAL: z del scaler del IF por feature (lo que mira el modelo) y la feature de mayor |z|;
- ritmo: fraccion de eventos a menos de 2 s del anterior (rafagas) y si el usuario ya tenia ese ritmo;
- evento de grupo: cuantos OTROS usuarios tocaron ese mismo dia las mismas carpetas raiz.
Cruza con categoria_final, motivo y comentario de la analista. Escribe reports/revision_modelos/c_errores/.

    python scripts/revision/c_errores.py
"""
import hashlib
import json
import pickle
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
OUT = REPO / "reports/revision_modelos/c_errores"
OUT.mkdir(parents=True, exist_ok=True)
FIN = REPO / "reports/matriz_confusion/etiquetas_finales.csv"
assert hashlib.sha256(FIN.read_bytes()).hexdigest().startswith("cbb8e5cc")
A = ["alto", "critico"]
GRUPOS = {
    "lecturas": ["file_accessed"], "escrituras": ["file_written", "file_created", "file_updated"],
    "borrados": ["file_deleted", "deleted_from_trashbin"],
    "comparticion": ["shared_link_created", "shared_link_accessed", "public_share_accessed", "share_created",
                     "shared_with_user", "shared_with_group", "shared_link", "share_permissions_changed"],
    "admin": ["user_added_to_group", "user_created", "user_removed_from_group", "quota_changed", "user_became_groupadmin",
              "group_created", "user_deleted", "password_changed", "app_enabled", "email_changed", "app_disabled"],
    "login_failed": ["login_failed"],
}

ev = pd.read_parquet(REPO / "data/sandbox/20261111/etiquetado/eventos_dev.parquet", columns=["uid", "time", "type", "path"])
ev["date"] = ev["time"].dt.strftime("%Y-%m-%d")
tipos = sorted(ev.type.unique())
comp = [t for t in tipos if "share" in t]  # todos los tipos de comparticion presentes
GRUPOS["comparticion"] = comp
ev["raiz"] = ev["path"].fillna("").str.extract(r"^/?([^/]+)")[0]
ev = ev.sort_values(["uid", "time"])
ev["dt"] = ev.groupby("uid")["time"].diff().dt.total_seconds()
dia = ev.groupby(["uid", "date"]).agg(n_events=("type", "size"), rafaga=("dt", lambda s: float((s < 2).mean())),
                                      rutas=("path", "nunique")).reset_index()
for g, ts in GRUPOS.items():
    c = ev[ev.type.isin(ts)].groupby(["uid", "date"]).size().rename(g)
    dia = dia.merge(c, on=["uid", "date"], how="left")
dia = dia.fillna({g: 0 for g in GRUPOS}).sort_values(["uid", "date"]).reset_index(drop=True)

# linea base propia: p90 de los 30 dias activos previos y maximo historico
for col in ["n_events", *GRUPOS, "rafaga"]:
    p90, mx = [], []
    for _, g in dia.groupby("uid", sort=False):
        v = g[col].to_numpy()
        for i in range(len(v)):
            prev = v[max(0, i - 30):i]
            p90.append(np.quantile(prev, 0.9) if len(prev) else np.nan)
            mx.append(v[:i].max() if i else np.nan)
    dia[f"{col}_p90_propio"] = p90
    dia[f"{col}_max_previo"] = mx
dia["dias_previos"] = dia.groupby("uid").cumcount()

# evento de grupo: otros usuarios que tocaron la misma raiz el mismo dia
r = ev.dropna(subset=["raiz"]).groupby(["date", "raiz"]).uid.nunique().rename("usuarios_raiz").reset_index()
er = ev.dropna(subset=["raiz"])[["uid", "date", "raiz"]].drop_duplicates().merge(r, on=["date", "raiz"])
grupo = er.groupby(["uid", "date"]).usuarios_raiz.max().sub(1).rename("otros_usuarios_misma_raiz").reset_index()
dia = dia.merge(grupo, on=["uid", "date"], how="left").fillna({"otros_usuarios_misma_raiz": 0})

clave = pd.read_csv(REPO / "data/sandbox/20261207/clave_vigente.csv")
fin = pd.read_csv(FIN)
plan = pd.read_csv(REPO / "planilla_revision_analista.csv", encoding="utf-8-sig", dtype=str, keep_default_na=False)
ctl = pd.read_parquet(REPO / "data/benchmark/ampliado/scores_rev_control_1111.parquet")[["uid", "date", "nivel_decay"]]
vig = pd.read_parquet(REPO / "data/benchmark/ampliado/scores_rev_vigente.parquet")
x = clave.merge(fin, on="caso_id").merge(plan[["caso_id", "motivo", "comentario"]], on="caso_id") \
    .merge(dia, on=["uid", "date"], how="left").merge(ctl.rename(columns={"nivel_decay": "nivel_1111"}), on=["uid", "date"]) \
    .merge(vig[["uid", "date", "n_distinct_types", "n_file_events", "n_login_events", "avg_hour", "off_hours_ratio", "type_entropy"]],
           on=["uid", "date"])
x["y"] = x.veredicto_final == "merece_revision"
x["alerta_1111"] = x.nivel_1111.isin(A)
x["resultado"] = np.select([x.alerta & x.y, x.alerta & ~x.y, ~x.alerta & x.y], ["TP", "FP", "FN"], "TN")

# z poblacional (scaler del IF) y feature dominante
sc = pickle.load(open(REPO / "data/feature/scaler_isoforest.pkl", "rb"))
cols = ["n_events", "n_distinct_types", "n_distinct_countries", "n_file_events", "n_login_events", "avg_hour", "off_hours_ratio", "type_entropy"]
xx = x[cols[:2]].assign(n_distinct_countries=1)[cols[:3]].join(x[cols[3:]])
z = pd.DataFrame(sc.transform(xx[cols].to_numpy()), columns=cols, index=x.index).drop(columns="n_distinct_countries")
x["feature_z_max"] = z.abs().idxmax(axis=1)
x["z_max"] = z.abs().max(axis=1)
x["ratio_eventos_vs_p90_propio"] = x.n_events / x.n_events_p90_propio.replace(0, np.nan)
x["record_eventos"] = x.n_events > x.n_events_max_previo
x["normal_para_el_usuario"] = (x.ratio_eventos_vs_p90_propio <= 1.5) & ~x.record_eventos
x["rafaga_habitual"] = (x.rafaga >= 0.5) & (x.rafaga_p90_propio >= 0.5)
x["grupo"] = x.otros_usuarios_misma_raiz >= 2
x.to_csv(OUT / "c_casos_403.csv", index=False)

def resumen(g):
    return pd.Series({"n": len(g), "normal_para_el_usuario": int(g.normal_para_el_usuario.sum()),
                      "record_eventos": int(g.record_eventos.sum()), "rafaga_habitual": int(g.rafaga_habitual.sum()),
                      "evento_de_grupo": int(g.grupo.sum()), "sin_historia_<5d": int((g.dias_previos < 5).sum()),
                      "mediana_ratio_vs_p90_propio": float(g.ratio_eventos_vs_p90_propio.median()),
                      "mediana_z_max_poblacional": float(g.z_max.median())})

t_res = x.groupby("resultado").apply(resumen).reset_index()
t_res.to_csv(OUT / "c_por_resultado.csv", index=False, float_format="%.3f")
fp = x[x.resultado == "FP"]
t_cat = fp.groupby(["categoria_final"]).apply(resumen).reset_index().sort_values("n", ascending=False)
t_cat.to_csv(OUT / "c_fp_por_categoria.csv", index=False, float_format="%.3f")
t_comp = fp.groupby(["componente"]).apply(resumen).reset_index()
t_comp.to_csv(OUT / "c_fp_por_componente.csv", index=False, float_format="%.3f")
t_feat = pd.crosstab(x.feature_z_max, x.resultado)
t_feat.to_csv(OUT / "c_feature_dominante.csv")
t_user = fp.groupby("usuario").size().sort_values(ascending=False).rename("FP").reset_index()
t_user["acumulado"] = t_user.FP.cumsum() / t_user.FP.sum()
t_user.to_csv(OUT / "c_fp_por_usuario.csv", index=False, float_format="%.3f")
fn = x[x.resultado == "FN"][["caso_id", "usuario", "date", "estrato", "categoria_final", "nivel_decay", "hibrido_decay", "risk_iso",
                             "anom_iso", "ratio_eventos_vs_p90_propio", "record_eventos", "feature_z_max", "z_max", "motivo"]]
fn.to_csv(OUT / "c_fn.csv", index=False, float_format="%.3f")
tp = x[x.resultado == "TP"][["caso_id", "usuario", "date", "categoria_final", "componente", "hibrido_decay", "ratio_eventos_vs_p90_propio",
                             "record_eventos", "feature_z_max", "z_max", "motivo"]]
tp.to_csv(OUT / "c_tp.csv", index=False, float_format="%.3f")
pd.set_option("display.width", 250); pd.set_option("display.max_colwidth", 90)
for n, t in (("por resultado", t_res), ("FP por categoria de la analista", t_cat), ("FP por componente", t_comp),
             ("feature dominante (z poblacional) x resultado", t_feat), ("FP por usuario (top 8)", t_user.head(8)),
             ("FN", fn), ("TP", tp)):
    print("==", n); print(t.to_string(index=False) if not isinstance(t, pd.DataFrame) or n != "feature dominante (z poblacional) x resultado" else t.to_string())
