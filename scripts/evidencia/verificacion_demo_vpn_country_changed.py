"""Verificacion A (sesion 2026-10-06): ¿la deteccion de la demo VPN depende de
country_changed?

Reproduce OFFLINE la secuencia de eventos que el agente emitiria durante
    python scripts/demo_exfil.py --ciclos 14 --pausa 1.2 --vpn RU --vpn-desde-ciclo 7
y la pasa por hybrid_service.process_event() en proceso, con FakeRedis y sin
Postgres (no escribe en ninguna base real). Corre dos variantes:
    A) AR en los ciclos 1-6 y RU desde el ciclo 7 (como la demo);
    B) misma secuencia, siempre AR (sin cambio de pais).

Secuencia (traduccion de agent/collectors.py): login_successful + app_enabled
al arrancar; por ciclo file_created, file_written, app_enabled/app_disabled del
proceso auxiliar (2,5 s), file_renamed y file_deleted, separados por --pausa.
Es una aproximacion: el agente real sondea (poll ~1 s) y puede sumar eventos de
red (public_share_accessed) que aca no se modelan.

Uso (desde la raiz del repo):
    python scripts/evidencia/verificacion_demo_vpn_country_changed.py
"""
from __future__ import annotations

import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

os.environ["SCORING_FAKE_REDIS"] = "1"
os.environ["SUPABASE_DB_URL"] = ""
os.environ["SMTP_HOST"] = ""
os.environ.setdefault("IAM_PROVIDER", "none")

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "api"))

# artifacts importa tensorflow: tiene que ir antes que pandas/numpy (Windows).
from app.scoring.artifacts import load_artifacts  # noqa: E402
from app.scoring import hybrid_service  # noqa: E402
from app.scoring.redis_state import load_state, reset_state  # noqa: E402

CICLOS, PAUSA, VPN, VPN_DESDE = 14, 1.2, "RU", 7
PAIS_BASE = "AR"  # agent/config.py:DEFAULT_COUNTRY
VIDA_AUXILIAR = 2.5  # demo_exfil.VIDA_AUXILIAR_SEG
INICIO = datetime(2026, 10, 6, 15, 0, 0, tzinfo=timezone.utc)  # 12:00 ART, horario laboral


def secuencia(con_vpn: bool) -> list[tuple[int, dict]]:
    """[(ciclo, evento)]; ciclo 0 = arranque del agente y del script."""
    eventos: list[tuple[int, dict]] = []
    t = INICIO

    def ev(ciclo: int, tipo: str, ts: datetime) -> None:
        vpn_activa = con_vpn and ciclo >= VPN_DESDE
        eventos.append((ciclo, {
            "id": len(eventos) + 1,
            "time": ts.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "uid": "verif-demo-vpn",
            "uidType": "name",
            "type": tipo,
            "params": {"agent_id": "verif-demo-vpn"},
            "location": {"countryCode": VPN if vpn_activa else PAIS_BASE},
            "role": None,
            "isLocalIP": not (ciclo >= VPN_DESDE),  # igual en A y B: no es feature
        }))

    ev(0, "login_successful", t)
    ev(0, "app_enabled", t + timedelta(seconds=1))
    t += timedelta(seconds=2)
    for c in range(1, CICLOS + 1):
        ev(c, "file_created", t)
        ev(c, "file_written", t + timedelta(seconds=PAUSA))
        aux = t + timedelta(seconds=2 * PAUSA)
        ev(c, "app_enabled", aux)
        ev(c, "app_disabled", aux + timedelta(seconds=VIDA_AUXILIAR))
        ev(c, "file_renamed", aux + timedelta(seconds=VIDA_AUXILIAR))
        ev(c, "file_deleted", aux + timedelta(seconds=VIDA_AUXILIAR + PAUSA))
        t = aux + timedelta(seconds=VIDA_AUXILIAR + 2 * PAUSA)
    return eventos


def correr(artifacts, con_vpn: bool, eventos: list[tuple[int, dict]] | None = None) -> list[dict]:
    """Una fila por evento con los componentes del score. `eventos` reemplaza a
    secuencia(con_vpn) (lo usa scripts/benchmark/control_demo.py)."""
    capt: dict = {}
    orig_iso, orig_lstm = hybrid_service.score_isoforest, hybrid_service.compute_lstm_user_risk

    def iso(*a, **k):
        capt["iso"] = orig_iso(*a, **k)
        return capt["iso"]

    def lstm(*a, **k):
        capt["lstm"] = orig_lstm(*a, **k)
        return capt["lstm"]

    hybrid_service.score_isoforest, hybrid_service.compute_lstm_user_risk = iso, lstm
    try:
        uid = "verif-demo-vpn"
        reset_state(uid)
        filas = []
        for ciclo, e in (eventos if eventos is not None else secuencia(con_vpn)):
            r = hybrid_service.process_event(uid, e, artifacts)
            st = load_state(uid)
            filas.append({
                "ciclo": ciclo, "n": r["total_events"], "tipo": e["type"],
                "pais": e["location"]["countryCode"],
                "risk_iso": capt["iso"].risk_score_iso, "anom_iso": capt["iso"].is_anomaly,
                "risk_lstm": capt["lstm"].lstm_risk_user, "anom_lstm": capt["lstm"].is_anomaly_lstm_user,
                "chunks": st.lstm.chunks_completed, "cobertura": r["cobertura"],
                "hibrido": r["risk_score_hibrido"], "nivel": r["nivel_sugerido"],
                "piso": r["regla_piso_aplicada"],
            })
        return filas
    finally:
        hybrid_service.score_isoforest, hybrid_service.compute_lstm_user_risk = orig_iso, orig_lstm


def fmt(x) -> str:
    return "—" if x is None else (f"{x:.1f}" if isinstance(x, float) else str(x))


def main() -> None:
    artifacts = load_artifacts()
    res = {"A (VPN RU desde ciclo 7)": correr(artifacts, True), "B (siempre AR)": correr(artifacts, False)}
    cols = ["ciclo", "n", "pais", "risk_iso", "anom_iso", "risk_lstm", "anom_lstm", "chunks", "hibrido", "nivel", "piso"]
    for nombre, filas in res.items():
        print(f"\n### Variante {nombre} — ultimo evento de cada ciclo\n")
        print("| " + " | ".join(cols) + " |")
        print("|" + "---|" * len(cols))
        for c in range(CICLOS + 1):
            f = [x for x in filas if x["ciclo"] == c][-1]
            print("| " + " | ".join(fmt(f[k]) for k in cols) + " |")
        print(f"\nmax hibrido={max(x['hibrido'] for x in filas):.1f}; niveles: "
              f"{sorted({x['nivel'] for x in filas})}; eventos con piso: {sum(x['piso'] for x in filas)}; "
              f"eventos con anom_iso: {sum(x['anom_iso'] for x in filas)}; "
              f"con anom_lstm: {sum(x['anom_lstm'] for x in filas)}")
    a, b = res.values()
    print("\n### Eventos donde A y B difieren en nivel\n")
    for x, y in zip(a, b):
        if x["nivel"] != y["nivel"]:
            print(f"n={x['n']} ciclo={x['ciclo']} {x['tipo']}: A={x['nivel']} ({x['hibrido']:.1f}) "
                  f"B={y['nivel']} ({y['hibrido']:.1f})")


if __name__ == "__main__":
    main()
