"""Cobertura de LINEAS (sentencias) desde un `coverage json`, con umbral.

`coverage report --fail-under` y `pytest --cov-fail-under` evaluan el total
combinado (lineas + ramas) cuando la medicion tiene branch=True. La meta del
PFI (objetivo 9) se fija sobre lineas, y el combinado se informa aparte; este
script imprime ambos en markdown y sale con 2 si las lineas quedan bajo el
umbral. Lo usan el CI (.github/workflows/ci.yml) y scripts/cobertura_local.ps1.

Uso:  python scripts/cobertura_lineas.py coverage.json [--fail-under 85] [--titulo API]
"""
from __future__ import annotations

import argparse
import json
import sys


def resumen(datos: dict, titulo: str) -> tuple[float, str]:
    t = datos["totals"]
    lineas = 100.0 * t["covered_lines"] / t["num_statements"] if t["num_statements"] else 100.0
    filas = [
        f"### Cobertura {titulo}",
        "",
        "| Archivo | Stmts | Miss | % lineas | % combinado |",
        "|---|---|---|---|---|",
    ]
    for nombre, f in sorted(datos["files"].items()):
        s = f["summary"]
        pct = 100.0 * s["covered_lines"] / s["num_statements"] if s["num_statements"] else 100.0
        filas.append(f"| `{nombre}` | {s['num_statements']} | {s['missing_lines']} | {pct:.1f} | "
                     f"{s['percent_covered']:.1f} |")
    filas.append(f"| **TOTAL** | {t['num_statements']} | {t['missing_lines']} | **{lineas:.2f}** | "
                 f"{t['percent_covered']:.2f} |")
    return lineas, "\n".join(filas) + "\n"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("json_path")
    p.add_argument("--fail-under", type=float, default=0.0)
    p.add_argument("--titulo", default="")
    args = p.parse_args(argv)
    with open(args.json_path, encoding="utf-8") as f:
        lineas, texto = resumen(json.load(f), args.titulo)
    print(texto)
    if lineas < args.fail_under:
        print(f"FALLA: cobertura de lineas {lineas:.2f} % < {args.fail_under} %")
        return 2
    print(f"OK: cobertura de lineas {lineas:.2f} % (umbral {args.fail_under} %)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
