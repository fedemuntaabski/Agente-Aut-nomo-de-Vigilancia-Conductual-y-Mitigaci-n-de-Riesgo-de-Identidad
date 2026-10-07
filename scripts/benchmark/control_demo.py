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
    python scripts/benchmark/control_demo.py --candidato   # vigente vs ganador de candidatos.py
    python scripts/benchmark/control_demo.py --candidato --json data/benchmark/candidatos/confirmatoria.json
    python scripts/benchmark/control_demo.py --artifacts-dir artifacts_v2   # otro set (p. ej. v2), combinacion de su config

--artifacts-dir: carga los artefactos de esa raiz (puntuar.cargar_artefactos) con su
feature_set; en v2 la hora local de avg_hour/off_hours sale de SCORING_ZONA_HORARIA
(default America/Argentina/Buenos_Aires). Corre las 3 escenas.

--candidato: captura por evento los componentes de process_event (risk ISO y su
feature_dict, error de cada chunk cerrado y sus filas, risk personal iso/lstm, w_personal)
y recalcula offline el score del ganador (data/benchmark/candidatos/ganador.json) en el
punto donde hoy se combina, con el blend personal intacto. Escenas: caso_bajo_riesgo,
demo_exfil B (siempre AR) y A (VPN RU desde el ciclo 7).
"""
from __future__ import annotations

import argparse
import json
import pickle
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


NIVELES = ["bajo", "medio", "alto", "critico"]


def capturar(artifacts, eventos: list[tuple[int, dict]]) -> list[dict]:
    """process_event real (FakeRedis) + captura de componentes por evento."""
    from app.scoring import hybrid_service as hs
    from app.scoring.features import ISOFOREST_FEATURE_COLS
    from app.scoring.redis_state import reset_state

    cap: dict = {}
    orig = {k: getattr(hs, k) for k in ("score_isoforest", "update_lstm_buffer", "personal_risk_percentile", "_peso_personal")}

    def iso(fd, a):
        cap["fd"], cap["iso"] = dict(fd), orig["score_isoforest"](fd, a)
        return cap["iso"]

    def buf(st, f, a):
        nuevo, r = orig["update_lstm_buffer"](st, f, a)
        cap["chunk"] = (st.buffer + [f.as_vector()], r.reconstruction_error) if r.completed else None
        return nuevo, r

    def pers(base, cols, fd):
        v = orig["personal_risk_percentile"](base, cols, fd)
        cap["p_iso" if cols is ISOFOREST_FEATURE_COLS else "p_lstm"] = v
        return v

    def peso(n, u):
        cap["w"] = orig["_peso_personal"](n, u)
        return cap["w"]

    for k, f in (("score_isoforest", iso), ("update_lstm_buffer", buf), ("personal_risk_percentile", pers), ("_peso_personal", peso)):
        setattr(hs, k, f)
    try:
        uid = "verif-demo-vpn"
        reset_state(uid)
        filas = []
        for ciclo, e in eventos:
            cap.update(chunk=None, p_lstm=None)
            r = hs.process_event(uid, e, artifacts)
            filas.append({"ciclo": ciclo, "n": r["total_events"], "tipo": e["type"], "fecha": e["time"][:10],
                          "pais": e["location"]["countryCode"], "fd": cap["fd"], "risk_iso": cap["iso"].risk_score_iso,
                          "anom_iso": cap["iso"].is_anomaly, "chunk": cap["chunk"], "p_iso": cap["p_iso"],
                          "p_lstm": cap["p_lstm"], "w": cap["w"], "prod_hibrido": r["risk_score_hibrido"],
                          "prod_nivel": r["nivel_sugerido"]})
        return filas
    finally:
        for k, f in orig.items():
            setattr(hs, k, f)


def recalcular(filas: list[dict], artifacts, cfg: dict, umbrales: dict) -> list[dict]:
    """Score del candidato evento a evento, en el punto de combine_weighted_average.
    La demo transcurre en un solo dia UTC: el decay (C) no actua (ancla vacia)."""
    import numpy as np
    from app.scoring.artifacts import score_common
    from app.scoring.isoforest_service import score_isoforest
    from app.scoring.lstm_service import _score_chunk
    from app.scoring.personal_baseline_service import blend_con_personal

    assert len({f["fecha"] for f in filas}) == 1, "la demo cruza de dia: el decay no es trivial"
    d1 = cfg["D"] == "D1"
    tag = "neutral" if d1 else "vigente"
    refs = {"A0": artifacts.lstm_user_mean_error_train_reference}
    for a, nom in (("A1", "media"), ("A2", "max")):
        with open(REPO / f"data/benchmark/candidatos/lstm_{a.lower()}_{nom}_dia_train_reference_{tag}.pkl", "rb") as fh:
            refs[a] = pickle.load(fh)
    errores, vistos, pais_flag, out = [], set(), False, []
    for i, f in enumerate(filas):
        if d1:
            r = score_isoforest({**f["fd"], "n_distinct_countries": 1.0}, artifacts)
            risk_iso, anom_iso = r.risk_score_iso, r.is_anomaly
        else:
            risk_iso, anom_iso = f["risk_iso"], f["anom_iso"]
        if f["chunk"] is not None:
            filas_c, err = f["chunk"]
            if d1:
                err = _score_chunk([v[:6] + [0.0] + v[7:] for v in filas_c], artifacts)
            errores.append(err)
        lstm = None
        if errores:
            est = {"A0": np.mean(errores), "A1": np.mean(errores), "A2": np.max(errores)}[cfg["A"]]
            lstm = float(score_common.to_risk_percentile(np.array([est]), refs[cfg["A"]], True)[0])
        anom_lstm = lstm is not None and lstm > 95.0
        iso_aj = blend_con_personal(risk_iso, f["p_iso"], f["w"])
        if lstm is None or cfg["B"] == "B3":
            s = iso_aj
        else:
            l_aj = blend_con_personal(lstm, f["p_lstm"], f["w"])
            s = {"B0": 0.5 * iso_aj + 0.5 * l_aj, "B1": 0.8 * iso_aj + 0.2 * l_aj, "B2": max(iso_aj, l_aj)}[cfg["B"]]
        lv = sum(s >= umbrales[k] for k in ("medio", "alto", "critico"))
        if anom_iso or anom_lstm:
            lv = max(lv, 2)
        if d1:
            # regla de pais nuevo, version por evento: pais conocido no visto en eventos
            # previos (con >=1 evento previo); queda activa el resto del dia.
            p = f["pais"]
            if i > 0 and p and p != "unknown" and p not in vistos:
                pais_flag = True
            vistos.add(p)
            if pais_flag:
                lv = max(lv, 3 if anom_iso else 2)
        out.append({**f, "c_risk_iso": risk_iso, "c_anom_iso": anom_iso, "c_lstm": lstm, "c_chunks": len(errores),
                    "c_score": s, "c_nivel": NIVELES[lv], "c_pais_nuevo": pais_flag})
    return out


def tabla_candidato(nombre: str, filas: list[dict], ciclos: int) -> None:
    print(f"\n### {nombre} — ultimo evento de cada ciclo\n")
    print("| ciclo | n | pais | risk_iso | anom_iso | p_iso | w | chunks | risk_lstm | vigente prod | nivel prod | candidato | nivel cand. | pais nuevo |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for c in range(ciclos + 1):
        f = [x for x in filas if x["ciclo"] == c][-1]
        print(f"| {c} | {f['n']} | {f['pais']} | {f['c_risk_iso']:.1f} | {f['c_anom_iso']} | {vdemo.fmt(f['p_iso'])} | {f['w']:.2f} | "
              f"{f['c_chunks']} | {vdemo.fmt(f['c_lstm'])} | {f['prod_hibrido']:.1f} | {f['prod_nivel']} | "
              f"{f['c_score']:.1f} | {f['c_nivel']} | {f['c_pais_nuevo']} |")
    for col in ("prod_nivel", "c_nivel"):
        nv = [x[col] for x in filas]
        print(f"{col}: { {n: nv.count(n) for n in NIVELES if n in nv} }; max={max(nv, key=NIVELES.index)}")


def main_candidato(ruta: str) -> None:
    artifacts = vdemo.load_artifacts()
    g = json.loads((REPO / ruta).read_text(encoding="utf-8"))
    vig_cfg = {"A": "A0", "B": "B0", "C": "C1", "D": "D0"}
    u_vig = {k: v[0] for k, v in artifacts.config["umbrales"].items() if k != "bajo"}
    escenas = {"caso_bajo_riesgo": (secuencia_bajo_riesgo(), CICLOS),
               "demo_exfil B (siempre AR)": (vdemo.secuencia(False), vdemo.CICLOS),
               "demo_exfil A (VPN RU desde ciclo 7)": (vdemo.secuencia(True), vdemo.CICLOS)}
    print(f"candidato {g['cfg']} umbrales {g['umbrales']}; vigente calibrado {g['vigente_calibrado']}")
    for nombre, (evs, ciclos) in escenas.items():
        cap = capturar(artifacts, evs)
        for x in recalcular(cap, artifacts, vig_cfg, u_vig):  # el recalculo del vigente reproduce produccion
            assert abs(x["c_score"] - x["prod_hibrido"]) < 1e-6 and x["c_nivel"] == x["prod_nivel"], (nombre, x["n"])
        for etiqueta, cfg, u in (("vigente, umbrales calibrados", vig_cfg, g["vigente_calibrado"]),
                                 ("candidato, umbrales calibrados", g["cfg"], g["umbrales"])):
            tabla_candidato(f"{nombre} — {etiqueta}", recalcular(cap, artifacts, cfg, u), ciclos)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--candidato", action="store_true")
    ap.add_argument("--json", default="data/benchmark/candidatos/ganador.json",
                    help="con --candidato: json con cfg/umbrales/vigente_calibrado (ganador.json o confirmatoria.json)")
    ap.add_argument("--artifacts-dir", type=Path, default=None)
    args = ap.parse_args()
    if args.candidato:
        return main_candidato(args.json)
    if args.artifacts_dir is not None:
        import puntuar  # noqa: E402  (mismo cargador que el benchmark)
        artifacts = puntuar.cargar_artefactos(args.artifacts_dir.resolve())
        print(f"artefactos: {args.artifacts_dir} | feature_set={artifacts.config.get('feature_set', 'v1')}")
        tabla("caso_bajo_riesgo.py (8 ciclos, AR)", vdemo.correr(artifacts, False, secuencia_bajo_riesgo()), CICLOS)
        tabla("demo_exfil variante B (14 ciclos, siempre AR)", vdemo.correr(artifacts, False), vdemo.CICLOS)
        tabla("demo_exfil variante A (VPN RU desde ciclo 7)", vdemo.correr(artifacts, True), vdemo.CICLOS)
        return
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
