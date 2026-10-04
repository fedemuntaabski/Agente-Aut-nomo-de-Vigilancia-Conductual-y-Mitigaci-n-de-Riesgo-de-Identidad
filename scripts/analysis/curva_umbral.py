"""Curva umbral vs deteccion/alertas (PFI 75). Solo lee los CSV de validacion_escenarios y los parquets.

NO re-corre el replay ni toca config. Ver reports/validacion_escenarios/curva_umbral_pfi75.md.

    .venv/Scripts/python scripts/analysis/curva_umbral.py
"""
from __future__ import annotations

import glob
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
import pyarrow.compute as pc  # noqa: E402
import pyarrow.parquet as pq  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
OUT = REPO / "reports" / "validacion_escenarios"
UMBRALES = range(40, 95, 5)
ESC = ["E1_exfiltracion", "E2_fuera_de_horario", "E3_cambio_pais", "E4_combinado"]
T_ALTO, T_CRIT = 70, 90  # limites inferiores de alto/critico en config_score_hibrido.json
COLS_SCORE_DIA = {"score", "risk_score_hibrido", "score_cierre"}


def detect(res: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for t in UMBRALES:
        row = {"umbral": t}
        for e in ESC:
            d = res[res.escenario == e]
            row[f"{e}_atribuible_pct"] = 100 * ((d.score_max >= t) & (d.score_previo < t)).mean()
            row[f"{e}_detectado_pct"] = 100 * (d.score_max >= t).mean()
            row[f"{e}_previo_ya_pct"] = 100 * (d.score_previo >= t).mean()
        rows.append(row)
    return pd.DataFrame(rows)


def tasa_base(dn: pd.DataFrame, curva: pd.DataFrame) -> list[str]:
    """Con score por dia: curva completa. Sin el: solo puntos de nivel (t=70 alto, t=90 critico)."""
    nota = []
    col = next((c for c in dn.columns if c in COLS_SCORE_DIA), None)
    grupos = {"total": dn, "completa": dn[dn.cobertura == "completa"], "parcial": dn[dn.cobertura == "parcial"]}
    for nombre, d in grupos.items():
        curva[f"base_{nombre}_pct"] = float("nan")
        for t in UMBRALES:
            if col:
                v = 100 * (d[col] >= t).mean()
            elif t == T_ALTO:
                v = 100 * (d["nivel"].isin(["alto", "critico"])).mean()  # incluye regla_piso: cota superior
            elif t == T_CRIT:
                v = 100 * (d["nivel"] == "critico").mean()
            else:
                continue
            curva.loc[curva.umbral == t, f"base_{nombre}_pct"] = v
        nota.append(f"{nombre}: n={len(d)}")
    nota.append("curva completa" if col else "SIN score por dia: solo t=70 (nivel>=alto) y t=90 (nivel=critico)")
    return nota


def pais() -> dict:
    n = n_unk = n_null = n_vacio = 0
    for f in sorted(glob.glob(str(REPO / "data" / "processed" / "clean_valid_*.parquet"))):
        c = pq.read_table(f, columns=["location_country"]).column("location_country")
        n += len(c)
        n_null += c.null_count
        s = pc.utf8_trim_whitespace(pc.cast(c, "string"))
        n_vacio += pc.sum(pc.equal(s, "")).as_py() or 0
        n_unk += pc.sum(pc.equal(pc.utf8_lower(s), "unknown")).as_py() or 0
    malo = n_unk + n_null + n_vacio
    return {"eventos": n, "unknown": n_unk, "nulos": n_null, "vacios": n_vacio, "total_unknown_o_vacio": malo,
            "pct": 100 * malo / n}


def grafico(c: pd.DataFrame, ruta: Path) -> None:
    fig, ax = plt.subplots(figsize=(9, 5.5), facecolor="white")
    for e in ESC:
        ax.plot(c.umbral, c[f"{e}_atribuible_pct"], marker="o", label=f"{e} (detección atribuible)")
    b = c.dropna(subset=["base_total_pct"])
    ax.plot(b.umbral, b.base_total_pct, marker="s", color="black", ls="--" if len(b) > 2 else "none",
            label="Tasa base: días normales ≥ umbral" + (" (solo puntos disponibles)" if len(b) <= 2 else ""))
    ax.axvline(T_ALTO, color="gray", ls=":", label="t = 70 (límite inferior de «alto»)")
    ax.set_xlabel("Umbral t sobre el score híbrido (0–100)")
    ax.set_ylabel("Porcentaje (%)")
    ax.set_title("Detección atribuible por escenario vs. tasa base de alertas normales")
    ax.set_facecolor("white")
    ax.grid(alpha=0.3)
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(ruta, dpi=300, facecolor="white")


def main() -> None:
    res = pd.read_csv(OUT / "resultados.csv")
    dn = pd.read_csv(OUT / "dias_normales.csv")
    curva = detect(res)
    nota = tasa_base(dn, curva)
    curva.round(2).to_csv(OUT / "curva_umbral.csv", index=False)
    grafico(curva, OUT / "curva_umbral.png")
    p = pais()
    print(curva.round(1).to_string(index=False))
    print("tasa base:", "; ".join(nota))
    print("pais:", json.dumps(p))


if __name__ == "__main__":
    main()
