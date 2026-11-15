"""Verifica de punta a punta que POST /eventos aplica el decaimiento temporal.

Manda eventos de un uid en 5 dias (0, 1, 4, 5, 14) contra la API en proceso
(FakeRedis, sin Postgres, sin ventana de tiempo) y recalcula el score esperado
con w = 1 - 0.5**(delta_dias/vida_media). Falla (assert) si no coincide.
Correr desde la raiz: .venv/Scripts/python.exe scripts/evidencia/verificar_decaimiento.py
Doc: docs/api/decaimiento_temporal.md
"""
import os, sys
from datetime import datetime, timedelta, timezone
sys.path.insert(0, "api")
for k in ("SCORING_API_KEY","SCORING_ADMIN_KEY","SCORING_AGENT_KEY","SUPABASE_DB_URL","GEMINI_API_KEY","SMTP_HOST"):
    os.environ[k] = ""
os.environ.update(SCORING_FAKE_REDIS="1", SCORING_DISABLE_TIME_WINDOW="1", SCORING_DISABLE_SCHEDULER="1", IAM_PROVIDER="none")
from fastapi.testclient import TestClient
from app.scoring.main import app
from app.scoring.redis_state import load_state, reset_state
UID = "verif-decay-uid"
reset_state(UID)
base = datetime.now(timezone.utc).replace(hour=10, minute=0, second=0, microsecond=0) - timedelta(days=20)
# (dia offset, cantidad eventos, pais)
plan = [(0, 30, "RU"), (1, 5, "AR"), (4, 5, "AR"), (5, 5, "AR"), (14, 5, "AR")]
n = 0
import json
VIDA = json.load(open("models/score_hibrido/config_score_hibrido.json"))["vida_media_dias"]
with TestClient(app) as c:
    for d, cant, pais in plan:
        for i in range(cant):
            n += 1
            t = base + timedelta(days=d, minutes=i * 7)
            ev = {"id": n, "time": t.isoformat().replace("+00:00", "Z"), "uid": UID, "uidType": "username",
                  "type": "file_created" if i % 2 else "app_enabled",
                  "params": {"file": f"f{i}.txt"} if i % 2 else {"process": "x.exe"},
                  "location": {"countryCode": pais}, "isLocalIP": False}
            r = c.post("/eventos", json=ev).json()
            st = load_state(UID)
            if i == 0 or i == cant - 1:
                a = st.hybrid_anchor
                # recomputo independiente
                if a.date is None:
                    exp = st.last_day_score
                else:
                    delta = (t.date() - datetime.fromisoformat(a.date).date()).days
                    w = 1 - 0.5 ** (max(delta, 0) / VIDA)
                    exp = w * st.last_day_score + (1 - w) * a.score
                print(f"dia+{d:2d} ev{i+1:2d}/{cant} pais={pais} dia_crudo={st.last_day_score:6.2f} "
                      f"ancla=({a.date},{'-' if a.score is None else round(a.score,2)}) "
                      f"score={r['risk_score_hibrido']:6.2f} esperado={exp:6.2f} nivel={r['nivel_sugerido']}")
                assert abs(exp - r["risk_score_hibrido"]) < 1e-9
print("OK: score API == formula de decaimiento en todos los puntos")
