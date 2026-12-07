"""A3: arma la secuencia de eventos reales de CLUE DEV para el replay de paridad local/EC2.

Elige, entre las alertas de origen ISO de la clave del 11/11 (nivel alto, no critico), el usuario-dia con menos
eventos en la ventana [dia-7, dia] (al menos 4 dias activos para que el camino iso calibre), y escribe los eventos
en el formato de POST /eventos, en orden de tiempo, como jsonl.gz.

    python scripts/revision/a3_preparar_eventos.py data/sandbox/20261207/aws/eventos_a3.jsonl.gz
"""
import glob
import gzip
import json
import sys
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[2]
salida = Path(sys.argv[1])
clave = pd.read_csv(REPO / "docs/etiquetado/clave.csv", dtype=str, keep_default_na=False)
cand = clave[(clave.alerta == "True") & (clave.origen == "iso") & (clave.nivel_decay == "alto")]
cols = ["uid", "time", "type", "id", "uidType", "location_country", "params_json"]
files = sorted(glob.glob(str(REPO / "data/processed/clean_valid_*.parquet"))) + sorted(glob.glob(str(REPO / "data/processed/clean_low_activity_*.parquet")))
ev = pd.concat([pd.read_parquet(f, columns=cols, filters=[("uid", "in", sorted(set(cand.uid)))]) for f in files], ignore_index=True)
ev = ev.drop_duplicates("id").sort_values(["uid", "time", "id"], kind="mergesort")
ev["date"] = ev["time"].dt.strftime("%Y-%m-%d")
mejor = None
for _, c in cand.iterrows():
    fin = pd.Timestamp(c.date)
    w = ev[(ev.uid == c.uid) & (ev["date"] >= str((fin - pd.Timedelta(days=7)).date())) & (ev["date"] <= c.date)]
    if w["date"].nunique() >= 4 and (mejor is None or len(w) < len(mejor[1])):
        mejor = (c, w)
c, w = mejor
print(f"caso {c.caso_id} uid={c.uid} dia={c.date} eventos={len(w)} dias={w['date'].nunique()}")
with gzip.open(salida, "wt", encoding="utf-8") as f:
    for r in w.itertuples(index=False):
        e = {"id": int(r.id), "time": r.time.strftime("%Y-%m-%dT%H:%M:%SZ"), "uid": "pfi-revision-a3", "uidType": r.uidType,
             "type": r.type, "params": json.loads(r.params_json) if r.params_json else {}}
        if r.location_country:
            e["location"] = {"countryCode": r.location_country}
        f.write(json.dumps(e, ensure_ascii=False) + "\n")
print("bytes gz:", salida.stat().st_size)
