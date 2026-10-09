"""Benchmark de deteccion, paso 1: genera escenarios con etiqueta conocida sobre CLUE-LDS.

Base: periodo de test temporal de IsoForest (dias posteriores al corte p80 = 2021-08-02, que queda en train).
Victimas: usuarios de los splits TEST y VAL del LSTM (lstm_split_users.pkl) con
>= MIN_DIAS_POST dias activos despues del corte. Hasta VENTANAS_POR_VICTIMA
ventanas de 7 dias por victima, no solapadas. Cada (victima, ventana, escenario,
pais) es un "mundo": historia original de la victima hasta T + ventana modificada.

Escenarios (ver docs/analysis/benchmark_deteccion_baseline_20261006.md):
    S1_similar / S1_disimil  swap de cuenta (metodo de los autores de CLUE-LDS)
    S2_k2 / S2_k5 / S2_k10   rafagas de archivo + comparticion (k x volumen tipico)
    S3                       actividad de la victima desplazada a la madrugada (Viena)
Cada uno en version sin_pais y con_pais (eventos modificados con countryCode RU).

Modo ampliado (--modo ampliado, docs/analysis/modelos_v2_20261008.md):
    victimas = TODOS los usuarios (valid + low_activity) con >= MIN_DIAS_POST dias
    activos post-corte, partidos 50/50 en DEV/HOLDOUT estratificando por cuartil de
    volumen pre-corte (seed fija); las 27 victimas del modo base van forzadas a DEV.
    Donantes S1 = cualquier usuario. Escenario extra S2_archivos_k{2,5,10}: como S2
    pero inyectando solo tipos de archivo (sin comparticion). HOLDOUT queda
    bloqueado: puntuar.py/metricas no lo leen sin --holdout.

Escribe en data/benchmark/<run>/ (gitignorado): mundos.parquet, escenarios.parquet
y manifest.json. Los eventos originales NO se copian: puntuar.py los lee de
data/processed/ y el manifiesto guarda su MD5.

    python scripts/benchmark/generar_escenarios.py [--modo base|ampliado] [--run <modo>] [--seed 42]
"""
from __future__ import annotations

import argparse
import glob
import hashlib
import json
import pickle
import random
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
CORTE = pd.Timestamp("2021-08-03", tz="UTC")  # 1er dia de test: Fase4 entrena con date <= p80 (2021-08-02)
COLS = ["uid", "time", "type", "id", "uidType", "location_country"]
FILE_TYPES = {"file_accessed", "file_written", "file_created"}  # = features.FILE_EVENT_TYPES
# Exfiltracion: lectura/copia/escritura de archivos + comparticion hacia afuera.
EXFIL_TYPES = ["file_accessed", "file_copied", "file_written", "shared_link", "shared_email", "public_share_accessed"]
EXFIL_FILE_TYPES = ["file_accessed", "file_copied", "file_written"]  # S2_archivos: S2 sin comparticion
PAIS_ATACANTE = "RU"
VENTANA = pd.Timedelta(days=7)
MIN_DIAS_POST = 5
MIN_DIAS_EN_VENTANA = 2      # = days_after de generate_test_file.py
MIN_DIAS_PRE_DONANTE = 25    # = min_days de get_user_similarity.py
VENTANAS_POR_VICTIMA = 3
KS = (2, 5, 10)


def md5(path: Path) -> str:
    h = hashlib.md5()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def cargar_validos(patrones: tuple[str, ...] = ("clean_valid_*",)) -> tuple[pd.DataFrame, list[Path]]:
    files = [Path(f) for pat in patrones for f in sorted(glob.glob(str(REPO / f"data/processed/{pat}.parquet")))]
    df = pd.concat([pd.read_parquet(f, columns=COLS) for f in files], ignore_index=True)
    df = df.sort_values(["uid", "time", "id"], kind="mergesort").reset_index(drop=True)
    return df, files


def similitud(a: dict, b: dict) -> float:
    """get_user_similarity.py con los pesos por defecto (w_count=0.3, w_events=0.7)."""
    cnt = min(a["epd"], b["epd"]) / max(a["epd"], b["epd"])
    acc = len(a["tipos"] & b["tipos"]) / len(a["tipos"] | b["tipos"])
    return 0.3 * cnt + 0.7 * acc


def perfil(ev: pd.DataFrame) -> dict:
    dias = ev["time"].dt.normalize().nunique()
    return {"epd": len(ev) / max(dias, 1), "tipos": set(ev["type"]), "dias": dias}


def elegir_ventanas(dias_post: list[pd.Timestamp], rng: random.Random) -> list[pd.Timestamp]:
    candidatos = dias_post[:]
    rng.shuffle(candidatos)
    elegidas: list[pd.Timestamp] = []
    activos = set(dias_post)
    for d in candidatos:
        if len(elegidas) == VENTANAS_POR_VICTIMA:
            break
        if sum((d + pd.Timedelta(days=i)) in activos for i in range(7)) < MIN_DIAS_EN_VENTANA:
            continue
        if any(abs(d - e) < VENTANA for e in elegidas):
            continue
        elegidas.append(d)
    return sorted(elegidas)


def rafagas(base: dict, dias: list[pd.Timestamp], T: pd.Timestamp, n: int, horas: np.ndarray,
            pais: str, rng: random.Random, tipos: list[str] = EXFIL_TYPES) -> pd.DataFrame:
    """n eventos EXFIL por dia, separados 2-10 s, arrancando a una hora tomada de la
    distribucion horaria propia de la victima. Si no entra en el dia, se adelanta el
    arranque y, si hace falta, se comprime el espaciado."""
    filas = []
    for d in dias:
        gaps = np.array([rng.uniform(2, 10) for _ in range(n)])
        inicio = d + pd.Timedelta(hours=float(rng.choice(horas))) + pd.Timedelta(minutes=rng.uniform(0, 59))
        inicio = max(inicio, T)
        fin_dia = d + pd.Timedelta(days=1) - pd.Timedelta(seconds=1)
        if inicio + pd.Timedelta(seconds=gaps.sum()) > fin_dia:
            inicio = max(fin_dia - pd.Timedelta(seconds=gaps.sum()), max(d, T))
            disponible = (fin_dia - inicio).total_seconds()
            if gaps.sum() > disponible:
                gaps *= disponible / gaps.sum()
        ts = inicio + pd.to_timedelta(np.cumsum(gaps), unit="s")
        for t in ts:
            filas.append({**base, "time": t, "type": rng.choice(tipos), "location_country": pais, "modificado": True})
    return pd.DataFrame(filas)


def madrugada(ev: pd.DataFrame) -> pd.DataFrame:
    """S3: cada dia UTC de la ventana se reubica en 02:00-05:00 hora de Viena.
    Orden preservado; rescalado lineal si el span del dia supera 3 h."""
    ev = ev.copy()
    nuevos = []
    for dia, g in ev.groupby(ev["time"].dt.normalize(), sort=True):
        l0 = pd.Timestamp(dia.strftime("%Y-%m-%d") + " 02:00").tz_localize(
            "Europe/Vienna", nonexistent="shift_forward", ambiguous=True).tz_convert("UTC")  # dias de cambio de hora
        rel = (g["time"] - g["time"].min()).dt.total_seconds()
        span = rel.max()
        if span > 3 * 3600:
            rel = rel * (3 * 3600 - 1) / span
        nuevos.append(pd.Series(l0 + pd.to_timedelta(rel, unit="s"), index=g.index))
    ev["time"] = pd.concat(nuevos)
    return ev


class Indice:
    """Acceso O(log n) a la historia de un usuario (para elegir donantes en el modo
    ampliado sin filtrar DataFrames por cada victima x ventana x usuario)."""

    def __init__(self, ev: pd.DataFrame):
        self.ev = ev
        self.t = ev["time"].values  # datetime64[ns] UTC naive
        self.dias = np.unique(ev["time"].dt.normalize().values)
        primera = ev.groupby("type", sort=False)["time"].min()
        self.tipo_desde = dict(zip(primera.index, primera.values))

    def perfil_pre(self, T: pd.Timestamp) -> dict:
        t = np.datetime64(T.tz_convert(None))
        dias = int(np.searchsorted(self.dias, t))
        n = int(np.searchsorted(self.t, t))
        return {"epd": n / max(dias, 1), "tipos": {k for k, v in self.tipo_desde.items() if v < t}, "dias": dias}

    def ventana(self, T: pd.Timestamp, Tend: pd.Timestamp) -> pd.DataFrame:
        i, j = np.searchsorted(self.t, [np.datetime64(T.tz_convert(None)), np.datetime64(Tend.tz_convert(None))])
        return self.ev.iloc[i:j]


def dividir_dev_holdout(victimas: list[str], volumen: dict[str, int], forzadas: set[str],
                        seed: int) -> tuple[list[str], list[str]]:
    """50/50 por cuartil de log(eventos pre-corte); las forzadas cuentan dentro de DEV."""
    rng = random.Random(seed)
    vol = pd.Series({u: np.log1p(volumen.get(u, 0)) for u in victimas})
    estrato = pd.qcut(vol.rank(method="first"), 4, labels=False)
    dev, hold = [], []
    for e in range(4):
        miembros = sorted(estrato[estrato == e].index)
        fz = [u for u in miembros if u in forzadas]
        resto = [u for u in miembros if u not in forzadas]
        rng.shuffle(resto)
        n_dev = max(round(len(miembros) / 2) - len(fz), 0)
        dev += fz + resto[:n_dev]
        hold += resto[n_dev:]
    return sorted(dev), sorted(hold)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--modo", choices=("base", "ampliado"), default="base")
    ap.add_argument("--run", default=None, help="default = --modo")
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()
    args.run = args.run or args.modo
    ampliado = args.modo == "ampliado"
    rng = random.Random(args.seed)
    out = REPO / "data" / "benchmark" / args.run
    out.mkdir(parents=True, exist_ok=True)

    df, files = cargar_validos(("clean_valid_*", "clean_low_activity_*") if ampliado else ("clean_valid_*",))
    split = pickle.load(open(REPO / "scripts/models/lstm_split_users.pkl", "rb"))
    type_enc = pickle.load(open(REPO / "data/feature/type_encoding.pkl", "rb"))
    assert set(EXFIL_TYPES) <= set(type_enc), "EXFIL_TYPES fuera del vocabulario"
    split_de = {u: s for s, us in split.items() for u in us}
    pool = sorted(df["uid"].unique()) if ampliado else sorted(set(split["test"]) | set(split["val"]))
    por_uid = {u: g for u, g in df[df["uid"].isin(pool)].groupby("uid", sort=True)}

    victimas = []
    for u in pool:
        if u not in por_uid:
            continue
        dias_post = sorted(por_uid[u].loc[por_uid[u]["time"] >= CORTE, "time"].dt.normalize().unique())
        if len(dias_post) >= MIN_DIAS_POST:
            victimas.append((u, [pd.Timestamp(d) for d in dias_post]))
    print(f"victimas: {len(victimas)} (test={sum(split_de.get(u)=='test' for u, _ in victimas)}, "
          f"val={sum(split_de.get(u)=='val' for u, _ in victimas)}, "
          f"train={sum(split_de.get(u)=='train' for u, _ in victimas)})")

    bench_de: dict[str, str] = {}
    if ampliado:
        forzadas = set(json.loads((REPO / "data/benchmark/base/manifest.json").read_text(encoding="utf-8"))["victimas"])
        assert forzadas <= {u for u, _ in victimas}, "victimas del modo base fuera del pool ampliado"
        volumen = {u: int((g["time"] < CORTE).sum()) for u, g in por_uid.items()}
        dev, hold = dividir_dev_holdout([u for u, _ in victimas], volumen, forzadas, args.seed)
        bench_de = {**{u: "DEV" for u in dev}, **{u: "HOLDOUT" for u in hold}}
        print(f"DEV={len(dev)} HOLDOUT={len(hold)} (forzadas a DEV: {len(forzadas)})")
        indices = {u: Indice(g) for u, g in por_uid.items()}

    mundos, escenarios = [], []
    wid = 0
    for u, dias_post in victimas:
        ev_u = por_uid[u]
        base = {"uid": u, "uidType": ev_u["uidType"].iloc[0]}
        for vi, d in enumerate(elegir_ventanas(dias_post, rng)):
            T, Tend = d, d + VENTANA  # T = 00:00 UTC del dia elegido
            pre = ev_u[ev_u["time"] < T]
            win = ev_u[(ev_u["time"] >= T) & (ev_u["time"] < Tend)]
            pais_hab = pre["location_country"].mode().iloc[0] if len(pre) else "unknown"
            dias_win = sorted(win["time"].dt.normalize().unique())
            prof = perfil(pre)

            # S1: donantes del pool (base: test/val, el LSTM v1 no vio sus secuencias;
            # ampliado: cualquier usuario, mismos criterios de los autores)
            donantes = []
            for v in pool:
                if v == u or v not in por_uid:
                    continue
                if ampliado:
                    win_v = indices[v].ventana(T, Tend)
                    if win_v["time"].dt.normalize().nunique() < MIN_DIAS_EN_VENTANA:
                        continue
                    pv = indices[v].perfil_pre(T)
                    if pv["dias"] < MIN_DIAS_PRE_DONANTE:
                        continue
                    donantes.append((similitud(prof, pv), v, win_v))
                    continue
                ev_v = por_uid[v]
                pre_v = ev_v[ev_v["time"] < T]
                win_v = ev_v[(ev_v["time"] >= T) & (ev_v["time"] < Tend)]
                if pre_v.empty or win_v["time"].dt.normalize().nunique() < MIN_DIAS_EN_VENTANA:
                    continue
                pv = perfil(pre_v)
                if pv["dias"] < MIN_DIAS_PRE_DONANTE:
                    continue
                donantes.append((similitud(prof, pv), v, win_v))
            donantes.sort(key=lambda x: (x[0], x[1]))

            variantes: list[tuple[str, pd.DataFrame, dict]] = []
            if donantes:
                for nombre, (sim, v, win_v) in (("S1_similar", donantes[-1]), ("S1_disimil", donantes[0])):
                    sw = win_v.assign(uid=u, uidType=base["uidType"], modificado=True)
                    variantes.append((nombre, sw, {"donante": v, "similitud": round(sim, 4)}))
            n_file = (pre[pre["type"].isin(FILE_TYPES)].groupby(pre["time"].dt.normalize()).size()
                      .reindex(pre["time"].dt.normalize().unique(), fill_value=0))
            base_file = max(int(n_file.median()) if len(n_file) else 0, 5)
            horas = (pre if len(pre) else win)["time"].dt.hour.to_numpy()
            for k in KS:
                variantes.append((f"S2_k{k}", None, {"base_file": base_file, "n_por_dia": k * base_file}))
            if ampliado:
                for k in KS:
                    variantes.append((f"S2_archivos_k{k}", None, {"base_file": base_file, "n_por_dia": k * base_file}))
            variantes.append(("S3", None, {}))

            for nombre, ev_mod, meta in variantes:
                for pais in ("sin_pais", "con_pais"):
                    if nombre.startswith("S1"):
                        w = ev_mod.copy()
                        if pais == "con_pais":
                            w["location_country"] = PAIS_ATACANTE
                    elif nombre.startswith("S2"):
                        iny = rafagas(base, [pd.Timestamp(x) for x in dias_win], T, meta["n_por_dia"], horas,
                                      PAIS_ATACANTE if pais == "con_pais" else pais_hab, rng,
                                      EXFIL_FILE_TYPES if nombre.startswith("S2_archivos") else EXFIL_TYPES)
                        w = pd.concat([win.assign(modificado=False), iny], ignore_index=True)
                    else:
                        w = madrugada(win).assign(modificado=True)
                        if pais == "con_pais":
                            w["location_country"] = PAIS_ATACANTE
                    w = w[["uid", "time", "type", "uidType", "location_country", "modificado"]].copy()
                    w = w.sort_values("time", kind="mergesort").reset_index(drop=True)
                    w.insert(0, "world_id", wid)
                    escenarios.append(w)
                    mundos.append({"world_id": wid, "victima": u, "split": split_de.get(u, "none"),
                                   "ventana": vi, **({"bench": bench_de[u]} if ampliado else {}),
                                   "T": T, "Tend": Tend, "escenario": nombre, "pais": pais,
                                   "pais_habitual": pais_hab, "n_eventos": len(w),
                                   "n_modificados": int(w["modificado"].sum()),
                                   "donante": meta.get("donante"), "similitud": meta.get("similitud"),
                                   "base_file": meta.get("base_file"), "n_por_dia": meta.get("n_por_dia")})
                    wid += 1

    mundos_df = pd.DataFrame(mundos)
    esc_df = pd.concat(escenarios, ignore_index=True)
    mundos_df.to_parquet(out / "mundos.parquet", index=False)
    esc_df.to_parquet(out / "escenarios.parquet", index=False)

    def sha(p: Path) -> str:
        return hashlib.sha256(p.read_bytes()).hexdigest()

    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO, capture_output=True, text=True).stdout.strip()
    manifest = {
        "args": vars(args), "commit": commit, "corte": str(CORTE.date()),
        "parametros": {"ventana_dias": 7, "min_dias_post": MIN_DIAS_POST, "min_dias_en_ventana": MIN_DIAS_EN_VENTANA,
                       "min_dias_pre_donante": MIN_DIAS_PRE_DONANTE, "ventanas_por_victima": VENTANAS_POR_VICTIMA,
                       "ks": list(KS), "exfil_types": EXFIL_TYPES, "pais_atacante": PAIS_ATACANTE,
                       "madrugada_viena": "02:00-05:00"},
        "victimas": [u for u, _ in victimas],
        **({"dev": sorted(u for u, b in bench_de.items() if b == "DEV"),
            "holdout": sorted(u for u, b in bench_de.items() if b == "HOLDOUT"),
            "estratificacion": "cuartiles de log1p(eventos pre-corte), 50/50 por estrato, seed=args.seed, "
                                "victimas de data/benchmark/base forzadas a DEV",
            "exfil_file_types": EXFIL_FILE_TYPES} if ampliado else {}),
        "salidas_sha256": {p.name: sha(p) for p in (out / "mundos.parquet", out / "escenarios.parquet")},
        "entradas_md5": {str(f.relative_to(REPO)).replace("\\", "/"): md5(f)
                         for f in files + [REPO / "scripts/models/lstm_split_users.pkl", REPO / "data/feature/type_encoding.pkl"]},
    }
    if ampliado:
        for lista in ("dev", "holdout"):
            manifest[f"{lista}_sha256"] = hashlib.sha256("\n".join(manifest[lista]).encode()).hexdigest()
    previo = out / "manifest.json"
    if previo.exists():  # el registro de usos del HOLDOUT (metricas.py --holdout) sobrevive a regenerar
        manifest["holdout_usos"] = json.loads(previo.read_text(encoding="utf-8")).get("holdout_usos", [])
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1, ensure_ascii=False), encoding="utf-8")
    print(mundos_df.groupby(["escenario", "pais"]).agg(mundos=("world_id", "size"), victimas=("victima", "nunique"),
                                                         modificados=("n_modificados", "sum")).to_string())
    print(f"escrito en {out}")


if __name__ == "__main__":
    main()
