"""Evaluacion controlada, paso 1: escenarios sinteticos nuevos con etiqueta conocida.

Complementa a generar_escenarios.py (que NO se toca: agregarle variantes cambiaria el consumo
de su RNG y los sha256 de los runs ampliado/HOLDOUT ya registrados). Reusa las ventanas DEV del
run ampliado (misma victima, misma ventana de 7 dias) y deriva mundos nuevos, uno por escenario:

    S4_secuencia          1  permuta los tipos de evento dentro de cada dia (tiempos, conteos y pais intactos)
    S5_pico_corto         1  rafaga de 5x(eventos de archivo habituales) en <=5 min, tipos del perfil de la victima
    S6_control_identidad  0  la ventana original, sin modificar
    S7_control_benigno    0  ventana corrida +1 h y +10% de eventos duplicados (jitter 1-30 s)

Solo victimas DEV, solo pais habitual (sin_pais). La etiqueta de referencia vive en la columna
`etiqueta` de mundos.parquet (+ casos.csv); no entra a ninguna feature. Deterministico: cada
mundo usa Random(f"{seed}|{victima}|{ventana}|{escenario}"). Escribe SOLO en data/benchmark/<run>/.

    python scripts/benchmark/generar_controlados.py [--run controlado] [--seed 42]
    python scripts/benchmark/puntuar.py --run controlado --tag vigente
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from generar_escenarios import REPO, cargar_validos, md5  # noqa: E402

ORIGEN = "ampliado"
RUN_DEFAULT = "controlado"
K_PICO = 5
MAX_RAFAGA_SEG = 300.0
COLS_OUT = ["uid", "time", "type", "uidType", "location_country", "modificado"]

CASOS = {
    "S4_secuencia": dict(
        etiqueta=1, modelos="lstm,hibrido",
        descripcion="Tipos de evento permutados dentro de cada dia; horas, conteos y pais intactos.",
        justificacion="Orden de actividades inusual con agregado diario identico: ISO no puede verlo por construccion.",
        hipotesis="ISO ciego; LSTM podria detectar (su sensibilidad al orden esta cuestionada, informe_final_modelos s8)."),
    "S5_pico_corto": dict(
        etiqueta=1, modelos="iso,hibrido",
        descripcion=f"Por dia activo, rafaga de {K_PICO}x los eventos de archivo habituales en <=5 min, tipos del perfil propio.",
        justificacion="Volumen muy superior al habitual concentrado en minutos.",
        hipotesis="ISO deberia reaccionar (n_events, n_file_events); LSTM depende de time_delta_sec."),
    "S6_control_identidad": dict(
        etiqueta=0, modelos="iso,lstm,hibrido",
        descripcion="Ventana original de la victima sin modificar.",
        justificacion="Comportamiento normal por definicion (datos reales post-corte).",
        hipotesis="Sin alerta; cualquier alerta cuenta como falso positivo."),
    "S7_control_benigno": dict(
        etiqueta=0, modelos="iso,lstm,hibrido",
        descripcion="Ventana corrida +1 h con 10% de eventos duplicados (jitter 1-30 s).",
        justificacion="Variacion benigna menor dentro del rango normal de una persona.",
        hipotesis="Sin alerta; mide la robustez a perturbaciones pequenas."),
}


def semilla(seed: int, victima: str, ventana: int, escenario: str) -> random.Random:
    return random.Random(f"{seed}|{victima}|{ventana}|{escenario}")


def s4_secuencia(win: pd.DataFrame, rng: random.Random) -> pd.DataFrame:
    w = win.reset_index(drop=True)
    tipos = w["type"].to_numpy(dtype=object).copy()
    mod = np.zeros(len(w), dtype=bool)
    for _, idx in w.groupby(w["time"].dt.normalize(), sort=True).indices.items():
        antes = [tipos[i] for i in idx]
        despues = antes[:]
        rng.shuffle(despues)
        for i, a, d in zip(idx, antes, despues):
            tipos[i], mod[i] = d, a != d
    return w.assign(type=tipos, modificado=mod)


def s5_pico(base: dict, win: pd.DataFrame, pre: pd.DataFrame, T: pd.Timestamp, base_file: int,
            pais: str, rng: random.Random) -> pd.DataFrame:
    tipos = list(pre["type"]) or list(win["type"])
    horas = (pre if len(pre) else win)["time"].dt.hour.to_numpy()
    filas = []
    for d in sorted(win["time"].dt.normalize().unique()):
        d = pd.Timestamp(d)
        gaps = np.array([rng.uniform(0.2, 1.0) for _ in range(K_PICO * base_file)])
        if gaps.sum() > MAX_RAFAGA_SEG:
            gaps *= MAX_RAFAGA_SEG / gaps.sum()
        inicio = max(d + pd.Timedelta(hours=float(rng.choice(horas))) + pd.Timedelta(minutes=rng.uniform(0, 59)), T)
        fin_dia = d + pd.Timedelta(days=1) - pd.Timedelta(seconds=1)
        if inicio + pd.Timedelta(seconds=gaps.sum()) > fin_dia:
            inicio = max(fin_dia - pd.Timedelta(seconds=gaps.sum()), max(d, T))
        for t in inicio + pd.to_timedelta(np.cumsum(gaps), unit="s"):
            filas.append({**base, "time": t, "type": rng.choice(tipos), "location_country": pais, "modificado": True})
    return pd.concat([win.assign(modificado=False), pd.DataFrame(filas)], ignore_index=True)


def s7_benigno(win: pd.DataFrame, rng: random.Random) -> pd.DataFrame:
    w = win.assign(time=win["time"] + pd.Timedelta(hours=1), modificado=False).reset_index(drop=True)
    k = int(round(0.10 * len(w)))
    dup = w.iloc[sorted(rng.sample(range(len(w)), k))].copy()
    dup["time"] = dup["time"] + pd.to_timedelta([rng.uniform(1, 30) for _ in range(len(dup))], unit="s")
    return pd.concat([w, dup], ignore_index=True)


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", default=RUN_DEFAULT)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()
    out = REPO / "data" / "benchmark" / args.run
    assert args.run not in (ORIGEN, "base", "candidatos"), "no se pisan los runs existentes"
    out.mkdir(parents=True, exist_ok=True)

    amp = pd.read_parquet(REPO / "data/benchmark" / ORIGEN / "mundos.parquet")
    ventanas = (amp[(amp["bench"] == "DEV") & (amp["escenario"] == "S2_k2") & (amp["pais"] == "sin_pais")]
                .sort_values("world_id")[["victima", "split", "ventana", "T", "Tend", "pais_habitual", "base_file"]])
    df, files = cargar_validos(("clean_valid_*", "clean_low_activity_*"))
    por_uid = {u: g for u, g in df[df["uid"].isin(set(ventanas["victima"]))].groupby("uid", sort=True)}

    mundos, escenarios, omitidos = [], [], []
    wid = 0
    for _, v in ventanas.iterrows():
        ev_u = por_uid[v["victima"]]
        base = {"uid": v["victima"], "uidType": ev_u["uidType"].iloc[0]}
        pre = ev_u[ev_u["time"] < v["T"]]
        win = ev_u[(ev_u["time"] >= v["T"]) & (ev_u["time"] < v["Tend"])]
        if win.empty:
            continue
        for nombre, c in CASOS.items():
            rng = semilla(args.seed, v["victima"], int(v["ventana"]), nombre)
            if nombre == "S4_secuencia":
                w = s4_secuencia(win, rng)
            elif nombre == "S5_pico_corto":
                w = s5_pico(base, win, pre, v["T"], int(v["base_file"]), v["pais_habitual"], rng)
            elif nombre == "S6_control_identidad":
                w = win.assign(modificado=False)
            else:
                w = s7_benigno(win, rng)
            if c["etiqueta"] == 1 and not w["modificado"].any():
                omitidos.append({"victima": v["victima"], "ventana": int(v["ventana"]), "escenario": nombre})
                continue  # un positivo sin ningun evento alterado no es un caso positivo
            w = w[COLS_OUT].sort_values("time", kind="mergesort").reset_index(drop=True)
            w.insert(0, "world_id", wid)
            escenarios.append(w)
            mundos.append({"world_id": wid, "victima": v["victima"], "split": v["split"], "ventana": int(v["ventana"]),
                           "bench": "DEV", "T": v["T"], "Tend": v["Tend"], "escenario": nombre, "pais": "sin_pais",
                           "pais_habitual": v["pais_habitual"], "n_eventos": len(w),
                           "n_modificados": int(w["modificado"].sum()), "etiqueta": c["etiqueta"],
                           "descripcion": c["descripcion"], "justificacion": c["justificacion"],
                           "modelos_objetivo": c["modelos"], "hipotesis": c["hipotesis"]})
            wid += 1

    mundos_df, esc_df = pd.DataFrame(mundos), pd.concat(escenarios, ignore_index=True)
    mundos_df.to_parquet(out / "mundos.parquet", index=False)
    esc_df.to_parquet(out / "escenarios.parquet", index=False)
    mundos_df.drop(columns=["T", "Tend"]).to_csv(out / "casos.csv", index=False)
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO, capture_output=True, text=True).stdout.strip()
    manifest = {
        "args": vars(args), "commit": commit, "origen_ventanas": ORIGEN,
        "origen_mundos_sha256": sha(REPO / "data/benchmark" / ORIGEN / "mundos.parquet"),
        "parametros": {"k_pico": K_PICO, "max_rafaga_seg": MAX_RAFAGA_SEG, "desplazamiento_benigno_h": 1,
                       "duplicados_benigno": 0.10, "casos": CASOS},
        "n_mundos": len(mundos_df), "omitidos_sin_eventos_alterados": omitidos,
        "salidas_sha256": {p.name: sha(p) for p in (out / "mundos.parquet", out / "escenarios.parquet", out / "casos.csv")},
        "entradas_md5": {str(f.relative_to(REPO)).replace("\\", "/"): md5(f) for f in files},
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1, ensure_ascii=False), encoding="utf-8")
    print(mundos_df.groupby("escenario").agg(mundos=("world_id", "size"), victimas=("victima", "nunique"),
                                              modificados=("n_modificados", "sum")).to_string())
    print(f"omitidos: {len(omitidos)}; escrito en {out}")


if __name__ == "__main__":
    main()
