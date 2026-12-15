"""Ensayo en proceso de la demo del video 3 (demo/: Lucia, "Sueldos 2026") contra el motor real con Redis en memoria,
como el "diseno offline" de demo/ensayos.md: siembra con demo/sembrar.py (12 dias de hace 38-52 y la manana de hoy) y
el ataque de demo/demo_exfil_sueldos.ps1 (3 ciclos, otro pais desde el 2: file_created, file_written, app_enabled,
app_disabled, file_renamed, file_deleted, ~4 s entre pasos). Imprime nivel, score y motivo por evento.

    python scripts/implementacion/ensayo_lucia.py [--salida archivo.txt]
"""
import argparse
import os
import random
import sys
from datetime import timedelta
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
os.environ.update(SCORING_FAKE_REDIS="1", SCORING_API_KEY="", SCORING_ADMIN_KEY="", SUPABASE_DB_URL="", SMTP_HOST="",
                  IAM_PROVIDER="none", SCORING_DISABLE_SCHEDULER="1")
os.environ.setdefault("SCORING_TERCER_MODELO", "iso")
sys.path[:0] = [str(REPO / "api"), str(REPO), str(REPO / "demo")]
from fastapi.testclient import TestClient  # noqa: E402

from app.scoring.main import app  # noqa: E402
import sembrar as S  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--salida", default=None)
ap.add_argument("--semilla", type=int, default=0)
a = ap.parse_args()
random.seed(a.semilla)
hoy = S.dia_demo()
lineas = []
with TestClient(app) as c:
    c.post(f"/usuarios/{S.LUCIA}/reset")
    ev = []
    for off in S.HISTORIA_LUCIA:
        d = hoy - timedelta(days=off)
        ev += S.jornada(S.LUCIA, S.PERFIL_LUCIA, d.replace(hour=12, minute=random.randint(0, 20)), random.choice([45, 55, 65]))
    ev += S.jornada(S.LUCIA, S.PERFIL_LUCIA, hoy.replace(hour=12, minute=5), 25, corta=True)
    for e in ev:
        r = c.post("/eventos", json=e)
        r.raise_for_status()
    v = r.json()
    lineas.append(f"siembra: {len(ev)} eventos; ultimo {v['nivel_sugerido']} {v['risk_score_hibrido']:.1f}")
    t = hoy.replace(hour=13, minute=10)
    pais, local = "AR", True
    for i in range(1, 4):
        if i == 2:
            pais, local = "RU", False
        for tipo, params in (("file_created", {"file": f"envio_parte0{i}.zip", "carpeta": "Administracion/Sueldos 2026"}),
                             ("file_written", {"file": f"envio_parte0{i}.zip", "carpeta": "Administracion/Sueldos 2026"}),
                             ("app_enabled", {"process": "powershell.exe"}), ("app_disabled", {"process": "powershell.exe"}),
                             ("file_renamed", {"file": f"envio_parte0{i}_enviado.zip", "carpeta": "Administracion/Sueldos 2026"}),
                             ("file_deleted", {"file": f"envio_parte0{i}_enviado.zip", "carpeta": "Administracion/Sueldos 2026"})):
            t += timedelta(seconds=4)
            e = S._evento(S.LUCIA, S.AGENTE_LUCIA, t, tipo, **params)
            e["location"], e["isLocalIP"] = {"countryCode": pais}, local
            r = c.post("/eventos", json=e)
            r.raise_for_status()
            v = r.json()
            lineas.append(f"ciclo {i} {pais} {tipo:<13} {v['nivel_sugerido']:<8} {v['risk_score_hibrido']:6.2f} {v['accion_id']:<19} {v['motivo']}")
texto = "\n".join(lineas)
print(texto)
if a.salida:
    Path(a.salida).write_text(texto + "\n", encoding="utf-8")
