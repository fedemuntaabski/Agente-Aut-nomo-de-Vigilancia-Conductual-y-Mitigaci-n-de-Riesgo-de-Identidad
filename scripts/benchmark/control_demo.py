"""Benchmark de deteccion, paso 4: control de la demo.

¿La actividad normal del agente queda en bajo/medio, o tambien en alto? Reproduce
OFFLINE (FakeRedis, en proceso, sin Postgres) la secuencia que el agente emitiria
durante `scripts/caso_bajo_riesgo.py` (defaults: 8 ciclos, pausa 2 s, --hora-simulada
11 ART, pais AR) y la compara con la variante B de demo_exfil (siempre AR) de
scripts/analysis/verificacion_demo_vpn_country_changed.py, reusando su correr().

Traduccion de caso_bajo_riesgo.ciclo_actividad_normal segun agent/collectors.py:
al arrancar login_successful + app_enabled (agente); por ciclo file_created (nota
nueva), app_enabled/app_disabled (python.exe efimero de 2,5 s; python.exe no esta en
la denylist ni en la lista de coalescencia) y file_written (linea agregada), separados
por la pausa. Aproximacion: el agente real sondea (~1 s) y puede sumar otros eventos.

    python scripts/benchmark/control_demo.py
"""
from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts" / "analysis"))

import verificacion_demo_vpn_country_changed as vdemo  # noqa: E402  (fija el entorno FakeRedis/sin Postgres)

CICLOS, PAUSA, VIDA_EFIMERO = 8, 2.0, 2.5  # defaults de caso_bajo_riesgo.py
INICIO = datetime(2026, 10, 6, 14, 0, 0, tzinfo=timezone.utc)  # 11:00 ART (--hora-simulada 11)


def secuencia_bajo_riesgo() -> list[tuple[int, dict]]:
    eventos: list[tuple[int, dict]] = []

    def ev(ciclo: int, tipo: str, ts: datetime) -> None:
        eventos.append((ciclo, {
            "id": len(eventos) + 1, "time": ts.strftime("%Y-%m-%dT%H:%M:%SZ"), "uid": "verif-demo-vpn",
            "uidType": "name", "type": tipo, "params": {"agent_id": "verif-demo-vpn"},
            "location": {"countryCode": "AR"}, "role": None, "isLocalIP": True,
        }))

    t = INICIO
    ev(0, "login_successful", t)
    ev(0, "app_enabled", t + timedelta(seconds=1))
    t += timedelta(seconds=2)
    for c in range(1, CICLOS + 1):
        ev(c, "file_created", t)
        ev(c, "app_enabled", t + timedelta(seconds=PAUSA))
        ev(c, "app_disabled", t + timedelta(seconds=PAUSA + VIDA_EFIMERO))
        ev(c, "file_written", t + timedelta(seconds=2 * PAUSA + VIDA_EFIMERO))
        t += timedelta(seconds=3 * PAUSA + VIDA_EFIMERO)
    return eventos


def tabla(nombre: str, filas: list[dict], ciclos: int) -> None:
    cols = ["ciclo", "n", "pais", "risk_iso", "anom_iso", "risk_lstm", "chunks", "hibrido", "nivel", "piso"]
    print(f"\n### {nombre} — ultimo evento de cada ciclo\n")
    print("| " + " | ".join(cols) + " |")
    print("|" + "---|" * len(cols))
    for c in range(ciclos + 1):
        f = [x for x in filas if x["ciclo"] == c][-1]
        print("| " + " | ".join(vdemo.fmt(f[k]) for k in cols) + " |")
    niveles = [x["nivel"] for x in filas]
    print(f"\nmax hibrido={max(x['hibrido'] for x in filas):.1f}; niveles: "
          f"{ {n: niveles.count(n) for n in sorted(set(niveles))} } de {len(filas)} eventos; "
          f"primer evento en alto o mas: n={next((x['n'] for x in filas if x['nivel'] in ('alto', 'critico')), '—')}")


def main() -> None:
    artifacts = vdemo.load_artifacts()
    bajo = vdemo.correr(artifacts, False, secuencia_bajo_riesgo())
    exfil_b = vdemo.correr(artifacts, False)
    tabla("caso_bajo_riesgo.py (8 ciclos, AR)", bajo, CICLOS)
    tabla("demo_exfil variante B (14 ciclos, siempre AR)", exfil_b, vdemo.CICLOS)
    print("\n### caso_bajo_riesgo, evento a evento\n")
    print("| n | ciclo | tipo | risk_iso | hibrido | nivel |")
    print("|---|---|---|---|---|---|")
    for x in bajo:
        print(f"| {x['n']} | {x['ciclo']} | {x['tipo']} | {x['risk_iso']:.1f} | {x['hibrido']:.1f} | {x['nivel']} |")


if __name__ == "__main__":
    main()
