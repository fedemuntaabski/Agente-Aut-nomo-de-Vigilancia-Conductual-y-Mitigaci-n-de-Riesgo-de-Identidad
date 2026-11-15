"""Replay de equivalencia del scoring entre dos arboles de `api/` (prueba A/B).

Que compara: manda 800 eventos reales (2 uids de data/processed/clean_valid_001,
400 eventos cada uno, por orden de aparicion en el parquet, con las fechas
corridas en dias enteros para entrar en la ventana de 90 dias) por
`POST /eventos` a la API en proceso (TestClient) y guarda, por evento,
risk_score_hibrido, nivel_sugerido, accion_id, cobertura y explicacion. Imprime
el MD5 de esa salida. Con el mismo harness sobre dos arboles, MD5 igual = el
scoring es identico byte a byte. Se uso para probar que el feature set
versionado (v1/v2) no cambia v1: base e75/entrega y arbol nuevo dieron cfccf513.
El ac31d306 del informe 10 (D1) salio de otro script que se perdio: no es
comparable con este.

Uso, desde la raiz del repo (un arbol a la vez; el MD5 solo tiene sentido
contra otra corrida del mismo script):

    git archive <rev_base> api | tar -x -C <dir_base>
    .venv/Scripts/python.exe -I scripts/evidencia/replay_equivalencia_v1.py \
        --api-dir <dir_base>/api --salida base.jsonl
    .venv/Scripts/python.exe -I scripts/evidencia/replay_equivalencia_v1.py \
        --api-dir api --salida nuevo.jsonl --esperado <md5_de_la_base>

`--repo-root` (default: la raiz de este repo) es de donde se leen los
artefactos de modelo y el parquet; solo lectura. FakeRedis, sin Supabase, sin
Upstash, IAM apagado y scheduler apagado: no hay efectos fuera del proceso.
Sale con 1 si `--esperado` no coincide."""
import argparse
import hashlib
import json
import os
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
ap.add_argument("--api-dir", type=Path, required=True, help="carpeta api/ del arbol a evaluar")
ap.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[2])
ap.add_argument("--salida", type=Path, required=True, help="JSONL con la salida por evento")
ap.add_argument("--esperado", help="MD5 (o prefijo) que debe dar la salida")
args = ap.parse_args()
repo, api = args.repo_root.resolve(), args.api_dir.resolve()

for k, v in {"SCORING_FAKE_REDIS": "1", "REDIS_URL": "redis://127.0.0.1:1/0", "SUPABASE_DB_URL": "", "SMTP_HOST": "",
             "GEMINI_API_KEY": "", "SCORING_API_KEY": "", "SCORING_ADMIN_KEY": "", "SCORING_AGENT_KEY": "",
             "IAM_PROVIDER": "none", "SCORING_DISABLE_SCHEDULER": "1", "SCORING_REPO_ROOT": str(repo)}.items():
    os.environ[k] = v
sys.path.insert(0, str(api))
os.chdir(api)

import pandas as pd  # noqa: E402

d = pd.read_parquet(repo / "data/processed/clean_valid_001.parquet")
d["time"] = pd.to_datetime(d["time"], utc=True)
cnt = d.groupby("uid", sort=False).size()
uids = list(cnt[cnt >= 400].index)[:2]
ev = pd.concat([d[d.uid == u].sort_values(["time", "id"]).head(400) for u in uids])
now = datetime.now(timezone.utc)
shift = {}
for u in uids:
    e = ev[ev.uid == u]
    shift[u] = timedelta(days=int((now - e.time.max()).total_seconds() // 86400) - 1)
    assert (now - (e.time.min() + shift[u])).days < 90, "fuera de la ventana de 90 dias"

from fastapi.testclient import TestClient  # noqa: E402
from app.scoring.main import app  # noqa: E402

rows = []
with TestClient(app) as c:
    for u in uids:
        for r in ev[ev.uid == u].itertuples():
            body = {"id": int(r.id), "time": (r.time + shift[u]).strftime("%Y-%m-%dT%H:%M:%SZ"), "uid": u,
                    "uidType": r.uidType, "type": r.type,
                    "params": json.loads(r.params_json) if isinstance(r.params_json, str) and r.params_json else {},
                    "role": None if r.role in (None, "unknown") else r.role}
            if isinstance(r.location_country, str):
                body["location"] = {"countryCode": r.location_country}
            resp = c.post("/eventos", json=body)
            assert resp.status_code == 200, (resp.status_code, resp.text[:200])
            j = resp.json()
            rows.append({k: j.get(k) for k in ("risk_score_hibrido", "nivel_sugerido", "accion_id", "cobertura", "explicacion")})

args.salida.write_text("".join(json.dumps(r, sort_keys=True, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
md5 = hashlib.md5(args.salida.read_bytes()).hexdigest()
sc = [r["risk_score_hibrido"] for r in rows if r["risk_score_hibrido"] is not None]
print(f"n={len(rows)} md5={md5[:8]} cobertura={dict(Counter(r['cobertura'] for r in rows))} "
      f"niveles={dict(Counter(r['nivel_sugerido'] for r in rows))} score={min(sc):.2f}..{max(sc):.2f}")
if args.esperado and not md5.startswith(args.esperado):
    print(f"DIFIERE: esperado {args.esperado}, salio {md5[:8]}")
    sys.exit(1)
