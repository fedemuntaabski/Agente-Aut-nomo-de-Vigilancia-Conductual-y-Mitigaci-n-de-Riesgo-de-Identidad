"""Piloto OpTC, controles A (volumen a la tasa del agente) y B (linea base del propio usuario).

Entrada: parquets de extraer_ecar_detalle.py. Mismo puntuado que puntuar_optc.py (funciones de
scripts/benchmark/puntuar.py), sin reentrenar ni tocar artefactos (sha256 antes/despues).

Condiciones (cada una sobre los mismos uid-dia):
  base   eventos como extraer_ecar.py (flujos: solo el primero por host/pid/destino/puerto)
  A      FILE WRITE/MODIFY por (uid, archivo, minuto) y FLOW por (uid, pid, destino, puerto, minuto)
  B      z de las 8 features ISO del uid-dia contra los otros dias del mismo uid (Welford, n>=2, var>0, RMS)
  norm   conteos llevados a la mediana de horas activas (eventos / horas con >=1 evento), sobre base y sobre A
  tz     base con el dia cortado en hora local (-04:00) en vez de UTC
  C      agregado por hora de bantonio y sysadmin (SysClient0501)

    python scripts/optc/controles_optc.py SALIDA_DIR data/sandbox/20261023/det_*.parquet
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(REPO / "scripts" / "benchmark"), str(REPO / "api")]
import puntuar as P  # noqa: E402  (importa tensorflow antes que pandas)

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from app.scoring.features import ISOFOREST_FEATURE_COLS  # noqa: E402
from app.scoring.personal_baseline_service import _feature_z, _rms_percentile, _update_welford  # noqa: E402
from app.scoring.redis_state import WelfordStat  # noqa: E402

ATAQUE_DIA, ATAQUE_HOST = "2019-09-24", "SysClient0501"
ATAQUE_USERS = {"bantonio", "sysadmin", "administrator"}
CONTEOS = ["n_events", "n_file_events", "n_login_events"]  # features ISO que escalan con el volumen


def puntuar(ev: pd.DataFrame, a) -> pd.DataFrame:
    """Idem puntuar_optc.main: uid-dia con risk_iso, risk_lstm, hibrido y nivel."""
    ev = P.preparar(ev.sort_values(["uid", "time", "id"], kind="mergesort").reset_index(drop=True))
    dias, chunks = [], []
    for uid, g in ev.groupby("uid", sort=True):
        dias += [{"uid": uid, **r} for r in P.agregados_diarios(g)]
        flujo, ch = P.FlujoLstm(a.type_encoding), []
        for t, tipo, pais in zip(g["time_py"], g["type"], g["location_country"]):
            flujo.evento(t, tipo, pais, False, ch)
        chunks += [(uid, c[0].isoformat(), c[1]) for c in ch]
    df = pd.DataFrame(dias)
    horas = ev.assign(date=ev["time_str"].str[:10], h=ev["time_str"].str[11:13]).groupby(["uid", "date"])["h"].nunique()
    df = df.merge(horas.rename("horas_activas").reset_index(), on=["uid", "date"], how="left")
    return finalizar(df, chunks, a)


def finalizar(df: pd.DataFrame, chunks: list, a) -> pd.DataFrame:
    df = P.puntuar_iso(df, a)
    err = P.errores_chunks([c[2] for c in chunks], a)
    ch = pd.DataFrame({"uid": [c[0] for c in chunks], "fin": [c[1] for c in chunks], "err": err})
    por_uid = {u: g for u, g in ch.groupby("uid")}
    df["chunks_cum"], df["risk_lstm"] = 0, np.nan
    for uid, idx in df.groupby("uid").groups.items():
        if uid in por_uid:
            g = por_uid[uid]
            n, r = P.lstm_por_dia(list(df.loc[idx, "date"]), list(g["fin"]), g["err"].to_numpy(), a)
            df.loc[idx, "chunks_cum"], df.loc[idx, "risk_lstm"] = n, r
    df = P.hibrido(df, a)
    df["hibrido_decay"] = np.nan
    for uid, idx in df.groupby("uid").groups.items():
        df.loc[idx, "hibrido_decay"] = P.decay(df.loc[idx, "date"], df.loc[idx, "hibrido"], a.config["vida_media_dias"])
    df["nivel_decay"] = P.niveles(df, "hibrido_decay", a)
    df["host"], df["user"] = df["uid"].str.split("|").str[0], df["uid"].str.split("|").str[1]
    df["ataque"] = (df["date"] == ATAQUE_DIA) & (df["host"] == ATAQUE_HOST) & df["user"].isin(ATAQUE_USERS)
    return df


def normalizar(df: pd.DataFrame, a) -> pd.DataFrame:
    """Re-puntua solo el IsolationForest con los conteos llevados a la mediana de horas activas.
    ISO y hibrido (con LSTM tal cual) -- no hay forma de reescalar los chunks LSTM por hora."""
    ref = df["horas_activas"].median()
    d = df.copy()
    for c in CONTEOS:
        d[c] = d[c] / d["horas_activas"] * ref
    d = P.puntuar_iso(d, a)
    d = P.hibrido(d, a)
    d["nivel_decay"] = d["nivel"]
    d.attrs["horas_ref"] = float(ref)
    return d


def baseline_propio(df: pd.DataFrame) -> pd.DataFrame:
    """Control B: percentil personal (0-100) de cada uid-dia contra los OTROS dias no-ataque del mismo uid.
    Misma logica que personal_baseline_service: Welford, n>=2, varianza>0, RMS -> CDF dos colas."""
    pers, nz = [], []
    for _, fila in df.iterrows():
        otros = df[(df.uid == fila.uid) & (df.date != fila.date) & ~df.ataque]
        if len(otros) < 2:
            pers.append(np.nan), nz.append(0)
            continue
        zs = []
        for c in ISOFOREST_FEATURE_COLS:
            st = WelfordStat()
            for x in otros[c]:
                st = _update_welford(st, float(x))
            z = _feature_z(st, float(fila[c]))
            if z is not None:
                zs.append(z)
        pers.append(_rms_percentile(zs) if zs else np.nan)
        nz.append(len(zs))
    out = df.copy()
    out["personal"], out["n_feat_z"] = pers, nz
    return out


def resumen(df: pd.DataFrame, col: str, nombre: str) -> dict:
    base = df[~df.ataque]
    pos = df[df.ataque]
    r = {"condicion": nombre, "uid_dias": len(df), "mediana_eventos": float(df["n_events"].median()),
         "mediana_eventos_neg": float(base["n_events"].median())}
    if col != "personal":
        r["fpr_alto"] = float(base["nivel"].isin(["alto", "critico"]).mean())
        r["fpr_critico"] = float((base["nivel"] == "critico").mean())
    ref = base[col].dropna()
    for _, p in pos.iterrows():
        r[f"{p.user}_valor"] = None if pd.isna(p[col]) else round(float(p[col]), 2)
        r[f"{p.user}_pct"] = None if pd.isna(p[col]) else round(float((ref < p[col]).mean() * 100), 1)
        r[f"{p.user}_nivel"] = p.get("nivel")
    return r


def horas_c(ev: pd.DataFrame, a) -> pd.DataFrame:
    """Control C: un agregado por (uid, hora UTC) para bantonio y sysadmin en SysClient0501, todos los dias."""
    sel = ev[ev.uid.isin([f"{ATAQUE_HOST}|bantonio", f"{ATAQUE_HOST}|sysadmin"])].copy()
    sel = P.preparar(sel.sort_values(["uid", "time"], kind="mergesort"))
    sel["hora"] = sel["time"].dt.floor("h")
    filas = []
    for (uid, hora), g in sel.groupby(["uid", "hora"]):
        filas.append({"uid": uid, "hora": hora, **P.agregados_diarios(g)[0]})
    d = pd.DataFrame(filas)
    d = P.puntuar_iso(d, a)
    # ataque: 13:00-15:30 -04:00 del 24/09 = 17:00-19:30 UTC
    d["en_ataque"] = (d.hora >= pd.Timestamp("2019-09-24 17:00", tz="UTC")) & (d.hora < pd.Timestamp("2019-09-24 20:00", tz="UTC"))
    return d


def main(salida: str, rutas: list[str]) -> None:
    out = Path(salida)
    out.mkdir(parents=True, exist_ok=True)
    rutas_art = dict(P.ARTIFACT_PATHS)
    antes = P.integridad.hashes(rutas_art)
    a = P.cargar_artefactos(REPO)
    P.FS, P.TZ = P.feature_set_de(a.config), a.config.get("zona_horaria_datos")
    assert P.FS == "v1"

    ev = pd.concat([pd.read_parquet(r) for r in rutas], ignore_index=True).drop_duplicates("id")
    print(f"{len(ev)} eventos, {ev.uid.nunique()} uid", flush=True)
    base_ev = ev[ev.type.ne("public_share_accessed") | ev.flow_primero]
    ev["minuto"] = ev["time"].dt.floor("min")
    es_w = ev.type.eq("file_written")
    es_f = ev.type.eq("public_share_accessed")
    a_ev = ev[~(es_w | es_f) | ~ev.duplicated(["uid", "type", "clave", "minuto"], keep="first")]
    print(f"base {len(base_ev)} | A {len(a_ev)} eventos", flush=True)

    res, dfs = [], {}
    for nombre, e in (("base", base_ev), ("A", a_ev)):
        d = puntuar(e, a)
        dfs[nombre] = d
        d.to_parquet(out / f"scores_{nombre}.parquet", index=False)
        for col, tag in (("hibrido", "hibrido"), ("risk_iso", "risk_iso")):
            res.append(resumen(d, col, f"{nombre}/{tag}"))
        n = normalizar(d, a)
        dfs[nombre + "_norm"] = n
        res.append({**resumen(n, "hibrido", f"{nombre}+norm/hibrido"), "horas_ref": n.attrs["horas_ref"]})
        b = baseline_propio(d)
        dfs[nombre + "_B"] = b
        b.to_parquet(out / f"scores_{nombre}_B.parquet", index=False)
        res.append(resumen(b, "personal", f"{nombre}+B/personal"))
        bn = baseline_propio(normalizar(d, a).assign(ataque=d["ataque"]))  # B sobre tasas por hora activa
        res.append(resumen(bn, "personal", f"{nombre}+norm+B/personal"))
        # B sobre conteos dividios por horas activas (sin reescalar a la mediana: z es invariante a la escala)
    # tz local: dia cortado en -04:00
    loc = base_ev.assign(time=base_ev["time"] - pd.Timedelta(hours=4))
    dl = puntuar(loc, a)
    res.append(resumen(dl, "hibrido", "base+tz_local/hibrido"))
    dl.to_parquet(out / "scores_base_tzlocal.parquet", index=False)
    # C
    c = horas_c(base_ev, a)
    c.to_parquet(out / "scores_C_horas.parquet", index=False)
    for uid, g in c.groupby("uid"):
        otros = g[~g.en_ataque]["risk_iso"]
        for _, f in g[g.en_ataque].iterrows():
            res.append({"condicion": f"C/{uid}/{f.hora:%m-%d %H}Z", "eventos": int(f.n_events), "risk_iso": round(float(f.risk_iso), 1),
                        "pct_vs_otras_horas": round(float((otros < f.risk_iso).mean() * 100), 1), "n_otras": len(otros)})
    P.integridad.verificar(antes, rutas_art, out / "integridad_controles.json")
    (out / "resultados_controles.json").write_text(json.dumps(res, indent=1, default=str), encoding="utf-8")
    print(pd.DataFrame(res).to_string(), flush=True)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
