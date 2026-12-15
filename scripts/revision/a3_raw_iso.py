"""A3: decision_function cruda del IF y risk_iso para el agregado de un solo evento (primer evento de cada dia del
replay). Se corre igual en local y en la EC2 para ver si la diferencia de score viene de empates en la referencia.

    python a3_raw_iso.py eventos.jsonl.gz
"""
import gzip
import json
import os
import sys
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
repo_root = os.environ.get("SCORING_REPO_ROOT") or str(Path(__file__).resolve().parents[2])
sys.path.insert(0, str(Path(repo_root) / "api"))
os.environ["SCORING_FAKE_REDIS"] = "1"
import numpy as np  # noqa: E402
from app.scoring.artifacts import load_artifacts, score_common  # noqa: E402
from app.scoring.features import DailyAggregateAccumulator, columnas  # noqa: E402

a = load_artifacts()
ref = np.asarray(a.iso_train_reference)
evs = [json.loads(l) for l in gzip.open(sys.argv[1], "rt", encoding="utf-8")]
vistos = set()
for i, e in enumerate(evs):
    d = e["time"][:10]
    if d in vistos:
        continue
    vistos.add(d)
    acc = DailyAggregateAccumulator(date=d)
    acc.add_event(e, "v1", None)
    f = acc.as_feature_dict("v1")
    x = a.scaler_isoforest.transform(np.array([[f[c] for c in columnas("v1")[0]]]))
    raw = float(a.isolation_forest.decision_function(x)[0])
    risk = float(score_common.to_risk_percentile(np.array([raw]), a.iso_train_reference, higher_is_riskier=False)[0])
    empates = int(np.sum(np.abs(ref - raw) < 1e-9))
    print(json.dumps({"i": i, "dia": d, "raw": repr(raw), "risk_iso": repr(risk), "empates_ref_1e-9": empates}))
