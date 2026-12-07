"""Matriz de confusion del detector contra la revision de la analista.

Uso (desde la raiz del repo):
  python reports/matriz_confusion/matriz_confusion.py congelar   # pasos 1-2, no lee la clave
  python reports/matriz_confusion/matriz_confusion.py matriz     # pasos 3-6, despues del commit de congelado
"""
import hashlib
import sys
from pathlib import Path

import numpy as np
import pandas as pd

RAIZ = Path(__file__).resolve().parents[2]
SALIDA = Path(__file__).resolve().parent
REVISION = RAIZ / "planilla_revision_analista.csv"
ORIGINAL = RAIZ / "docs/etiquetado/planilla_analista.csv"
CLAVE = RAIZ / "docs/etiquetado/clave.csv"
FINALES = SALIDA / "etiquetas_finales.csv"
FINALES_SHA = SALIDA / "etiquetas_finales.sha256"

N_CASOS = 403
ALERTAS_ESPERADAS = 163
VEREDICTOS = {"merece_revision", "no_merece", "no_se_puede_saber"}
CATEGORIAS = {
    "descarga_masiva", "borrado_masivo", "comparticion_externa", "permisos_admin", "fallos_login",
    "horario_atipico", "recursos_nuevos", "volumen_atipico", "automatizacion", "ninguna",
}
COLS_PROPUESTA = ["veredicto", "categoria", "categoria_2", "severidad", "confianza", "motivo", "evidencia"]


def detener(msg):
    sys.exit(f"DETENIDO: {msg}")


def leer(path):
    return pd.read_csv(path, encoding="utf-8-sig", dtype=str, keep_default_na=False)


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def validar():
    rev, ori = leer(REVISION), leer(ORIGINAL)
    for nombre, df in (("revision", rev), ("original", ori)):
        if len(df) != N_CASOS or df.caso_id.nunique() != N_CASOS:
            detener(f"{nombre}: {len(df)} filas, {df.caso_id.nunique()} caso_id unicos (esperado {N_CASOS})")
    if set(rev.caso_id) != set(ori.caso_id):
        detener(f"caso_id distintos: solo revision {sorted(set(rev.caso_id) - set(ori.caso_id))}, "
                f"solo original {sorted(set(ori.caso_id) - set(rev.caso_id))}")
    faltan = [c for c in COLS_PROPUESTA + ["usuario", "fecha", "analista_confirma", "veredicto_analista",
                                           "categoria_analista", "comentario"] if c not in rev.columns]
    if faltan:
        detener(f"faltan columnas en la revision: {faltan}")
    r, o = rev.set_index("caso_id"), ori.set_index("caso_id").loc[rev.caso_id]
    for c in COLS_PROPUESTA + ["usuario", "fecha"]:
        dif = r.index[r[c] != o[c]].tolist()
        if dif:
            detener(f"columna {c} cambio respecto de la planilla original en {len(dif)} casos: {dif[:20]}")
    errores = []
    errores += [f"{i} veredicto={v!r}" for i, v in r.veredicto.items() if v not in VEREDICTOS]
    errores += [f"{i} categoria={v!r}" for i, v in r.categoria.items() if v not in CATEGORIAS]
    errores += [f"{i} categoria_2={v!r}" for i, v in r.categoria_2.items() if v and v not in CATEGORIAS]
    errores += [f"{i} analista_confirma={v!r}" for i, v in r.analista_confirma.items() if v not in {"si", "no", ""}]
    errores += [f"{i} veredicto_analista={v!r}" for i, v in r.veredicto_analista.items() if v and v not in VEREDICTOS]
    errores += [f"{i} categoria_analista={v!r}" for i, v in r.categoria_analista.items() if v and v not in CATEGORIAS]
    no = r[r.analista_confirma == "no"]
    errores += [f"{i} analista_confirma=no sin veredicto/categoria del analista" for i, x in no.iterrows()
                if not x.veredicto_analista or not x.categoria_analista]
    if errores:
        detener("valores fuera de dominio:\n  " + "\n  ".join(errores))
    return rev


def congelar():
    rev = validar()
    conf = rev.analista_confirma
    origen = np.select([conf == "si", conf == "no"], ["confirmada", "corregida"], "no_revisada")
    corr = conf == "no"
    fin = pd.DataFrame({
        "caso_id": rev.caso_id,
        "veredicto_final": rev.veredicto.where(~corr, rev.veredicto_analista),
        "categoria_final": rev.categoria.where(~corr, rev.categoria_analista),
        "origen": origen,
    })
    SALIDA.mkdir(parents=True, exist_ok=True)
    fin.to_csv(FINALES, index=False, lineterminator="\n", encoding="utf-8")
    h = sha256(FINALES)
    FINALES_SHA.write_text(f"{h}  etiquetas_finales.csv\n", encoding="utf-8")
    c = fin.origen.value_counts()
    print(f"revisados={int((conf != '').sum())} confirmados={c.get('confirmada', 0)} "
          f"corregidos={c.get('corregida', 0)} no_revisados={c.get('no_revisada', 0)}")
    print("veredicto_final:", fin.veredicto_final.value_counts().to_dict())
    print("sha256", h)


# ---------------------------------------------------------------- pasos 3-6

Z = 1.959963984540054
SEMILLA = 20261207
REPLICAS = 2000
POS = "merece_revision"
NSPS = "no_se_puede_saber"
METRICAS = ["precision", "recall", "specificity", "npv", "f1", "accuracy"]


def wilson(k, n):
    if n == 0:
        return (np.nan, np.nan)
    p = k / n
    c = (p + Z**2 / (2 * n)) / (1 + Z**2 / n)
    m = Z * np.sqrt(p * (1 - p) / n + Z**2 / (4 * n**2)) / (1 + Z**2 / n)
    return (c - m, c + m)


def div(a, b):
    return a / b if b else np.nan


def metricas(vp, fp, fn, vn):
    """Punto + (numerador, denominador) para Wilson; F1 no es proporcion."""
    n = vp + fp + fn + vn
    return {
        "precision": (div(vp, vp + fp), vp, vp + fp),
        "recall": (div(vp, vp + fn), vp, vp + fn),
        "specificity": (div(vn, vn + fp), vn, vn + fp),
        "npv": (div(vn, vn + fn), vn, vn + fn),
        "f1": (div(2 * vp, 2 * vp + fp + fn), None, None),
        "accuracy": (div(vp + vn, n), vp + vn, n),
    }


def celdas(pred, ref, w=None):
    w = np.ones(len(pred)) if w is None else np.asarray(w, float)
    pred, ref = np.asarray(pred, bool), np.asarray(ref, bool)
    return tuple(float(w[m].sum()) for m in (pred & ref, pred & ~ref, ~pred & ref, ~pred & ~ref))


def acuerdo(tabla):
    """Kappa de Cohen (EE asintotico, Fleiss-Cohen-Everitt 1969), AC1 de Gwet, PABAK."""
    t = np.asarray(tabla, float)
    n, q = t.sum(), len(t)
    p = t / n
    fil, col = p.sum(1), p.sum(0)
    po, pe = np.trace(p), float(fil @ col)
    kappa = (po - pe) / (1 - pe)
    a = sum(p[i, i] * ((1 - pe) - (fil[i] + col[i]) * (1 - po)) ** 2 for i in range(q))
    b = (1 - po) ** 2 * sum(p[i, j] * (col[i] + fil[j]) ** 2 for i in range(q) for j in range(q) if i != j)
    c = (po * pe - 2 * pe + po) ** 2
    ee = np.sqrt(max(a + b - c, 0) / (n * (1 - pe) ** 4))
    pi = (fil + col) / 2
    pe_g = float((pi * (1 - pi)).sum() / (q - 1))
    return {"acuerdo_observado": po, "kappa": kappa, "kappa_ic_inf": kappa - Z * ee, "kappa_ic_sup": kappa + Z * ee,
            "ac1_gwet": (po - pe_g) / (1 - pe_g), "pabak": (q * po - 1) / (q - 1)}


def autocomprobar():
    lo, hi = wilson(5, 10)
    assert abs(lo - 0.2366) < 1e-4 and abs(hi - 0.7634) < 1e-4
    assert abs(wilson(0, 10)[1] - 0.2775) < 1e-4
    a = acuerdo([[20, 5], [10, 15]])  # po=0.7, pe=0.5
    assert abs(a["kappa"] - 0.4) < 1e-12 and abs(a["pabak"] - 0.4) < 1e-12
    assert abs(a["ac1_gwet"] - (0.7 - 0.495) / 0.505) < 1e-12
    assert celdas([1, 1, 0, 0], [1, 0, 1, 0]) == (1, 1, 1, 1)


def cargar():
    guardado = FINALES_SHA.read_text(encoding="utf-8").split()[0]
    if sha256(FINALES) != guardado:
        detener("etiquetas_finales.csv no coincide con el hash congelado")
    rev, fin, clave = leer(REVISION), leer(FINALES), leer(CLAVE)
    if len(clave) != N_CASOS or clave.caso_id.nunique() != N_CASOS or set(clave.caso_id) != set(fin.caso_id):
        detener(f"clave: {len(clave)} filas; faltan {sorted(set(fin.caso_id) - set(clave.caso_id))}; "
                f"sobran {sorted(set(clave.caso_id) - set(fin.caso_id))}")
    if not set(clave.alerta) <= {"True", "False"}:
        detener(f"alerta con valores inesperados: {set(clave.alerta)}")
    df = rev.merge(fin, on="caso_id", validate="1:1").merge(
        clave.rename(columns={"usuario": "usuario_clave", "origen": "origen_alerta"}), on="caso_id", validate="1:1")
    dif = df[(df.usuario != df.usuario_clave) | (df.fecha != df.date)]
    if len(dif):
        detener(f"usuario/fecha distintos entre planilla y clave: {dif.caso_id.tolist()}")
    df["alerta"] = df.alerta == "True"
    df["peso"] = df.peso.astype(float)
    df["hibrido_decay"] = df.hibrido_decay.astype(float)
    return df


def referencia(df, nsps):
    """Devuelve (mascara de casos incluidos, referencia booleana)."""
    if nsps == "excluido":
        return (df.veredicto_final != NSPS).to_numpy(), (df.veredicto_final == POS).to_numpy()
    return np.ones(len(df), bool), ((df.veredicto_final == POS) | ((df.veredicto_final == NSPS) & (nsps == "positivo"))).to_numpy()


def bootstrap(d, ref, ponderar):
    """IC percentil remuestreando usuarios (no casos)."""
    w = d.peso.to_numpy() if ponderar else np.ones(len(d))
    pred = d.alerta.to_numpy()
    usuarios, idx = np.unique(d.usuario.to_numpy(), return_inverse=True)
    por_usuario = np.zeros((len(usuarios), 4))
    for k, m in enumerate((pred & ref, pred & ~ref, ~pred & ref, ~pred & ~ref)):
        np.add.at(por_usuario[:, k], idx[m], w[m])
    rng = np.random.default_rng(SEMILLA)
    res = {m: [] for m in METRICAS}
    for _ in range(REPLICAS):
        vp, fp, fn, vn = por_usuario[rng.integers(0, len(usuarios), len(usuarios))].sum(0)
        for m, (v, *_r) in metricas(vp, fp, fn, vn).items():
            res[m].append(v)
    filas = []
    for m, vals in res.items():
        v = np.asarray(vals, float)
        ok = v[~np.isnan(v)]
        filas.append({"metrica": m, "ic_inf": np.percentile(ok, 2.5) if len(ok) else np.nan,
                      "ic_sup": np.percentile(ok, 97.5) if len(ok) else np.nan, "replicas_indefinidas": int(np.isnan(v).sum())})
    return pd.DataFrame(filas)


def fila_metricas(etiqueta, cel, wilson_ok=True):
    filas = []
    for m, (v, k, n) in metricas(*cel).items():
        lo, hi = wilson(k, n) if (wilson_ok and k is not None) else (np.nan, np.nan)
        filas.append({**etiqueta, "metrica": m, "valor": v, "ic_inf": lo, "ic_sup": hi,
                      "metodo_ic": "wilson" if wilson_ok and k is not None else "ver bootstrap.csv"})
    return filas


def tabla_md(df, cols=None):
    df = df if cols is None else df[cols]
    def fmt(x):
        if not isinstance(x, float):
            return str(x)
        return "—" if np.isnan(x) else (f"{int(x)}" if x.is_integer() else f"{x:.3f}")
    lineas = ["| " + " | ".join(df.columns) + " |", "|" + "---|" * len(df.columns)]
    lineas += ["| " + " | ".join(fmt(x) for x in fila) + " |" for fila in df.itertuples(index=False)]
    return "\n".join(lineas)


def guardar(df, nombre):
    df.to_csv(SALIDA / nombre, index=False, lineterminator="\n", float_format="%.6f", encoding="utf-8")


def matriz():
    autocomprobar()
    df = cargar()
    revisado = (df.origen != "no_revisada").to_numpy()
    n_alertas = int(df.alerta.sum())
    if n_alertas != ALERTAS_ESPERADAS:
        detener(f"la clave trae {n_alertas} alertas (el protocolo dice {ALERTAS_ESPERADAS})")
    umbral_ok = bool((df.alerta == df.nivel_decay.isin(["alto", "critico"])).all())

    # ---- paso 4: 2 poblaciones x 3 tratamientos de no_se_puede_saber x sin/ponderada
    conteos, mets = [], []
    for pob, m_pob in (("revisados", revisado), ("todos", np.ones(len(df), bool))):
        for nsps in ("excluido", "positivo", "negativo"):
            m_nsps, ref = referencia(df, nsps)
            m = m_pob & m_nsps
            d = df[m]
            for pond in ("sin_ponderar", "ponderada"):
                cel = celdas(d.alerta, ref[m], d.peso if pond == "ponderada" else None)
                et = {"poblacion": pob, "no_se_puede_saber": nsps, "ponderacion": pond}
                conteos.append({**et, "TP": cel[0], "FP": cel[1], "FN": cel[2], "TN": cel[3], "n": sum(cel)})
                mets += fila_metricas(et, cel, wilson_ok=(pond == "sin_ponderar"))
    conteos, mets = pd.DataFrame(conteos), pd.DataFrame(mets)
    guardar(conteos, "conteos.csv")
    guardar(mets, "metricas.csv")

    m_nsps, ref = referencia(df, "excluido")
    princ = revisado & m_nsps
    d, ref_p = df[princ].reset_index(drop=True), ref[princ]

    boot = pd.concat([bootstrap(d, ref_p, False).assign(ponderacion="sin_ponderar"),
                      bootstrap(d, ref_p, True).assign(ponderacion="ponderada")])
    for pond in ("sin_ponderar", "ponderada"):
        cel = celdas(d.alerta, ref_p, d.peso if pond == "ponderada" else None)
        punto = {m: v for m, (v, *_r) in metricas(*cel).items()}
        boot.loc[boot.ponderacion == pond, "valor"] = boot.loc[boot.ponderacion == pond, "metrica"].map(punto)
    boot = boot[["ponderacion", "metrica", "valor", "ic_inf", "ic_sup", "replicas_indefinidas"]]
    guardar(boot, "bootstrap.csv")

    casos_usuario = d.usuario.value_counts()
    u_max = casos_usuario.index[0]
    sin_max = d.usuario != u_max
    sm = pd.DataFrame(fila_metricas({"sin_usuario": u_max, "casos_quitados": int(casos_usuario.iloc[0])},
                                    celdas(d.alerta[sin_max], ref_p[sin_max.to_numpy()])))
    cel_sm = celdas(d.alerta[sin_max], ref_p[sin_max.to_numpy()])
    guardar(sm, "sin_usuario_max.csv")

    estr = []
    for e, g in d.groupby("estrato", sort=True):
        r = ref_p[g.index.to_numpy()]
        cel = celdas(g.alerta, r)
        fila = {"estrato": e, "peso": g.peso.iloc[0], "TP": cel[0], "FP": cel[1], "FN": cel[2], "TN": cel[3], "n": sum(cel),
                "merece_revision": int(r.sum())}
        fila.update({k: v for k, (v, *_r) in metricas(*cel).items()})
        estr.append(fila)
    estr = pd.DataFrame(estr)
    guardar(estr, "por_estrato.csv")

    from sklearn.metrics import average_precision_score, precision_recall_curve
    prec, sens, umb = precision_recall_curve(ref_p, d.hibrido_decay)
    guardar(pd.DataFrame({"umbral_hibrido_decay": np.append(umb, np.nan), "precision": prec, "recall": sens}), "curva_pr.csv")
    ap = average_precision_score(ref_p, d.hibrido_decay)
    ap_w = average_precision_score(ref_p, d.hibrido_decay, sample_weight=d.peso)
    prev = ref_p.mean()

    # ---- paso 5: acuerdo propuesta vs final (revisados)
    cats = ["merece_revision", "no_merece", "no_se_puede_saber"]
    r = df[revisado]
    t3 = pd.crosstab(pd.Categorical(r.veredicto, cats), pd.Categorical(r.veredicto_final, cats), dropna=False)
    t3.index.name, t3.columns.name = "propuesta", "final"
    t3.reset_index().rename(columns={"propuesta": "propuesta \\ final"}).to_csv(SALIDA / "acuerdo_3x3.csv", index=False, lineterminator="\n")
    ac = acuerdo(t3.to_numpy())
    tv = t3.to_numpy()
    for i, c in enumerate(cats):
        den = tv[i, :].sum() + tv[:, i].sum()
        ac[f"acuerdo_especifico_{c}"] = 2 * tv[i, i] / den if den else np.nan
    ac["n"] = int(tv.sum())
    ac_df = pd.DataFrame([{"medida": k, "valor": v} for k, v in ac.items()])
    guardar(ac_df, "acuerdo_metricas.csv")
    corr = df[df.origen == "corregida"][["caso_id", "veredicto", "veredicto_analista", "categoria", "categoria_analista", "comentario"]]
    corr = corr.rename(columns={"veredicto": "veredicto_propuesto", "categoria": "categoria_propuesta"})
    guardar(corr, "correcciones.csv")

    # ---- paso 6: listas de errores de la version principal
    cols = ["caso_id", "usuario", "fecha", "estrato", "categoria_final", "motivo", "comentario"]
    fp = d[d.alerta.to_numpy() & ~ref_p][cols].rename(columns={"comentario": "comentario_analista"})
    fn = d[~d.alerta.to_numpy() & ref_p][cols].rename(columns={"comentario": "comentario_analista"})
    guardar(fp, "falsos_positivos.csv")
    guardar(fn, "falsos_negativos.csv")

    # ---- informe
    origen = df.origen.value_counts()
    cp = conteos[(conteos.poblacion == "revisados") & (conteos.no_se_puede_saber == "excluido")]
    mp = mets[(mets.poblacion == "revisados") & (mets.no_se_puede_saber == "excluido") & (mets.ponderacion == "sin_ponderar")]
    bs = boot[boot.ponderacion == "sin_ponderar"].set_index("metrica")
    bw = boot[boot.ponderacion == "ponderada"].set_index("metrica")
    princ_tab = mp[["metrica", "valor", "ic_inf", "ic_sup"]].rename(columns={"ic_inf": "wilson_inf", "ic_sup": "wilson_sup"})
    princ_tab["boot_usuario_inf"] = princ_tab.metrica.map(bs.ic_inf)
    princ_tab["boot_usuario_sup"] = princ_tab.metrica.map(bs.ic_sup)
    princ_tab["valor_ponderado"] = princ_tab.metrica.map(bw.valor)
    princ_tab["pond_boot_inf"] = princ_tab.metrica.map(bw.ic_inf)
    princ_tab["pond_boot_sup"] = princ_tab.metrica.map(bw.ic_sup)
    sm_tab = sm[["metrica", "valor", "ic_inf", "ic_sup"]].copy()
    sm_tab["valor_principal"] = sm_tab.metrica.map(mp.set_index("metrica").valor)
    ver = mets[mets.ponderacion == "sin_ponderar"].pivot_table(index=["poblacion", "no_se_puede_saber"], columns="metrica", values="valor").reset_index()[["poblacion", "no_se_puede_saber"] + METRICAS]
    hd = d.hibrido_decay
    informe = f"""# Matriz de confusión del detector contra la revisión de la analista

Generado por `reports/matriz_confusion/matriz_confusion.py` (`congelar` y después `matriz`). Bootstrap con semilla {SEMILLA} y {REPLICAS} réplicas.

## Entradas

| archivo | sha256 |
|---|---|
| planilla_revision_analista.csv | `{sha256(REVISION)}` |
| docs/etiquetado/planilla_analista.csv | `{sha256(ORIGINAL)}` |
| reports/matriz_confusion/etiquetas_finales.csv (congelado antes de abrir la clave) | `{sha256(FINALES)}` |
| {CLAVE.relative_to(RAIZ).as_posix()} | `{sha256(CLAVE)}` |

## 1. Conteos crudos

**Revisión (paso 1).** {N_CASOS} casos. Revisados: {int(revisado.sum())}; confirmados: {origen.get('confirmada', 0)}; corregidos: {origen.get('corregida', 0)}; no revisados: {origen.get('no_revisada', 0)}. "Corregido" quiere decir `analista_confirma = no`, cambie el veredicto, la categoría o los dos (ver §3).

**Etiquetas finales.** {', '.join(f'{k}: {v}' for k, v in df.veredicto_final.value_counts().items())}. Propuesta original: {', '.join(f'{k}: {v}' for k, v in df.veredicto.value_counts().items())}.

**Clave (paso 3).** Los {N_CASOS} caso_id están en la clave y coinciden en usuario y fecha con la planilla. Alertas: {n_alertas} (esperadas: {ALERTAS_ESPERADAS}). `alerta` coincide con `nivel_decay` ∈ {{alto, critico}} en {'todos los casos' if umbral_ok else 'NO todos los casos'}. La clave trae `estrato`, `peso` y un score continuo (`hibrido_decay`).

**Matrices.** Predicción = `alerta`; referencia = `veredicto_final`; positivo = `merece_revision`. La principal es *revisados*, con `no_se_puede_saber` excluido y sin ponderar.

{tabla_md(conteos)}

Con {origen.get('no_revisada', 0)} casos no revisados y {int((df.veredicto_final == NSPS).sum())} `no_se_puede_saber` en las etiquetas finales, las seis variantes sin ponderar tienen las mismas celdas que la principal.

**Por estrato** (versión principal, sin ponderar):

{tabla_md(estr[["estrato", "peso", "n", "merece_revision", "TP", "FP", "FN", "TN"]])}

## 2. Métricas

**Versión principal.** IC 95 % de Wilson; F1 no es una proporción y no tiene IC de Wilson. Al lado van el IC por bootstrap remuestreando usuarios ({d.usuario.nunique()} usuarios) y la versión ponderada (estima la población; su IC es solo por bootstrap).

{tabla_md(princ_tab)}

Réplicas de bootstrap con métrica indefinida (denominador 0), sin ponderar: {', '.join(f'{m}={int(bs.loc[m, "replicas_indefinidas"])}' for m in METRICAS)}.

**Variantes** (valor puntual, sin ponderar; los IC están en `metricas.csv`):

{tabla_md(ver)}

**Por estrato:** en `por_estrato.csv`. Cada estrato es todo alerta o todo no alerta, así que dentro de cada uno solo se definen algunas métricas.

**Sin el usuario con más casos** ({u_max}, {int(casos_usuario.iloc[0])} casos; quedan TP={cel_sm[0]:.0f}, FP={cel_sm[1]:.0f}, FN={cel_sm[2]:.0f}, TN={cel_sm[3]:.0f}):

{tabla_md(sm_tab)}

**Score continuo.** Curva precision-recall sobre `hibrido_decay` en `curva_pr.csv` (versión principal). PR-AUC (average precision): {ap:.3f} sin ponderar y {ap_w:.3f} ponderada; la prevalencia de positivos en la muestra es {prev:.3f}. El umbral que usa el modelo es la alerta de la clave (`nivel_decay` alto o crítico), así que la matriz en ese umbral es la principal. La alerta no es un corte único de `hibrido_decay`: el mínimo entre alertas es {hd[d.alerta].min():.2f} y el máximo entre no alertas es {hd[~d.alerta].max():.2f}. No se eligió ningún umbral nuevo.

## 3. Acuerdo entre la propuesta y la analista

Veredicto propuesto contra veredicto final, solo revisados (n = {ac['n']}):

{tabla_md(t3.reset_index().astype({c: float for c in cats}))}

| medida | valor |
|---|---|
""" + "\n".join(f"| {k} | {v:.3f} |" if isinstance(v, float) else f"| {k} | {v} |" for k, v in ac.items()) + f"""

Kappa con IC 95 % por error estándar asintótico (Fleiss, Cohen y Everitt, 1969). PABAK con k = 3. El acuerdo específico de una categoría es 2·n_ii / (fila_i + columna_i): el positivo es el de `merece_revision` y el negativo el de `no_merece`.

**Efecto de ancla.** La analista revisó viendo la propuesta, así que este acuerdo mide cuánto la confirmó, no el acuerdo entre dos etiquetadores independientes.

**Correcciones** ({len(corr)}; también en `correcciones.csv`):

{tabla_md(corr)}

## 4. Listas de errores (versión principal)

- Falsos positivos: {len(fp)} en `falsos_positivos.csv`.
- Falsos negativos: {len(fn)} en `falsos_negativos.csv`.

Cada fila tiene caso_id, usuario, fecha, estrato, categoria_final, motivo (de la propuesta) y comentario de la analista. No se interpretan acá.

## 5. Limitaciones

- **Un solo analista.** La referencia es el juicio de triage de una sola persona sobre la propuesta de un único etiquetador. No hay segundo revisor independiente ni verdad de fondo (§8 del protocolo).
- **Ancla en la propuesta.** La analista vio la etiqueta propuesta antes de decidir; confirmar cuesta menos que corregir. Tanto el acuerdo como la referencia final heredan ese sesgo.
- **Desbalance y pocos positivos.** {int(ref_p.sum())} positivos sobre {len(d)} casos. El recall y el F1 se apoyan en muy pocos casos, y sus intervalos son anchos.
- **Muestra estratificada.** Las alertas están sobrerrepresentadas (peso 1 contra 2,15 a 58,5). Sin ponderar, los números describen la muestra; para estimar la población sirve la versión ponderada, que es mucho más inestable porque depende de pocos casos con peso alto.
- **Casos agrupados por usuario.** {d.usuario.nunique()} usuarios para {len(d)} casos, y {u_max} aporta {int(casos_usuario.iloc[0])}. Wilson supone casos independientes; el bootstrap por usuario y la variante sin {u_max} muestran cuánto pesa esa dependencia.
- **Circularidad (§8 del protocolo).** Volumen, horario y recurso nuevo son señales que el etiquetado mira y que el modelo también usa. El orden para decidir de §4 la reduce, pero no la elimina: el acuerdo con la alerta puede estar inflado en esas categorías.
- **Fuga previa (§8).** Antes de etiquetar se conocían conteos de alertas de 8 usuarios y 3 usuario-día de listas viejas.
"""
    (SALIDA / "informe.md").write_text(informe, encoding="utf-8", newline="\n")
    print(f"informe en {SALIDA / 'informe.md'}")


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("modo", choices=["congelar", "matriz"])
    ap.add_argument("--clave", type=Path, default=CLAVE, help="clave a cruzar (default: la del 11/11)")
    ap.add_argument("--salida", type=Path, default=SALIDA, help="carpeta de CSV e informe (default: esta)")
    ap.add_argument("--alertas-esperadas", type=int, default=ALERTAS_ESPERADAS)
    a = ap.parse_args()
    if a.modo == "congelar":
        congelar()
    else:
        CLAVE, SALIDA, ALERTAS_ESPERADAS = a.clave.resolve(), a.salida.resolve(), a.alertas_esperadas
        SALIDA.mkdir(parents=True, exist_ok=True)
        matriz()
