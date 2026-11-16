"""Perfilado de completitud de CLUE-LDS crudo (data/clue.json, un evento JSON por linea).

Por campo: % de eventos donde falta, es null o es 'unknown'/vacio; cardinalidad (valores
distintos); distribucion de eventos por tipo; claves de `params`. Una sola pasada en streaming.

    python scripts/evidencia/perfilado_clue.py [--entrada data/clue.json] [--limite N]

Salida: reports/perfilado_clue/perfilado.json y perfilado.md.
"""
import argparse
import json
import time
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
CAMPOS = ["id", "time", "uid", "uidType", "type", "params", "location", "role", "isLocalIP"]
SUB_LOCATION = ["countryCode", "city", "latitude", "longitude"]
CARDINALIDAD_TOPE = 200_000  # mas alla de esto se reporta ">tope" (uid y path no se guardan enteros)


def vacio(v) -> bool:
    return v is None or v == "" or v == "unknown" or v == {} or v == []


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--entrada", type=Path, default=REPO / "data" / "clue.json")
    ap.add_argument("--limite", type=int, default=0, help="solo las primeras N lineas (prueba)")
    ap.add_argument("--salida", type=Path, default=REPO / "reports" / "perfilado_clue")
    args = ap.parse_args()

    n, t0 = 0, time.time()
    falta = Counter()  # campo ausente
    nulo = Counter()  # presente pero vacio/null/unknown
    valores = {c: Counter() for c in ["uidType", "type", "role", "isLocalIP", "location.countryCode"]}
    distintos = {c: set() for c in ["uid", "location.city"]}
    params_claves = Counter()
    claves_extra = Counter()
    fecha_min = fecha_max = None
    ids_no_crecientes, id_prev = 0, None
    with open(args.entrada, encoding="utf-8") as f:
        for linea in f:
            e = json.loads(linea)
            n += 1
            for c in CAMPOS:
                if c not in e:
                    falta[c] += 1
                elif vacio(e[c]):
                    nulo[c] += 1
            claves_extra.update(k for k in e if k not in CAMPOS)
            loc = e.get("location") or {}
            for s in SUB_LOCATION:
                if vacio(loc.get(s)):
                    nulo[f"location.{s}"] += 1
            for c in ("uidType", "type", "role", "isLocalIP"):
                valores[c][repr(e.get(c, "<falta>"))] += 1
            valores["location.countryCode"][loc.get("countryCode") or "<null>"] += 1
            for c, v in (("uid", e.get("uid")), ("location.city", loc.get("city"))):
                if len(distintos[c]) < CARDINALIDAD_TOPE:
                    distintos[c].add(v)
            params_claves.update((e.get("params") or {}).keys())
            t = e.get("time")
            if t:
                fecha_min = t if fecha_min is None or t < fecha_min else fecha_min
                fecha_max = t if fecha_max is None or t > fecha_max else fecha_max
            i = e.get("id")
            if id_prev is not None and i is not None and i <= id_prev:
                ids_no_crecientes += 1
            id_prev = i
            if n % 5_000_000 == 0:
                print(f"{n} eventos ({time.time() - t0:.0f}s)", flush=True)
            if args.limite and n >= args.limite:
                break

    pct = lambda x: round(100 * x / n, 4)  # noqa: E731
    campos_all = CAMPOS + [f"location.{s}" for s in SUB_LOCATION]
    res = {
        "entrada": str(args.entrada.relative_to(REPO) if args.entrada.is_relative_to(REPO) else args.entrada),
        "eventos": n, "segundos": round(time.time() - t0), "rango_tiempo": [fecha_min, fecha_max],
        "ids_no_crecientes": ids_no_crecientes,
        "completitud": {c: {"falta_pct": pct(falta[c]), "nulo_o_unknown_pct": pct(nulo[c]),
                            "sin_dato_pct": pct(falta[c] + nulo[c])} for c in campos_all},
        "cardinalidad": {**{c: len(v) for c, v in valores.items()},
                         **{c: (len(s) if len(s) < CARDINALIDAD_TOPE else f">{CARDINALIDAD_TOPE}") for c, s in distintos.items()}},
        "valores": {c: dict(v.most_common(15)) for c, v in valores.items() if c != "type"},
        "eventos_por_tipo": dict(valores["type"].most_common()),
        "params_claves": dict(params_claves.most_common(30)),
        "claves_fuera_de_esquema": dict(claves_extra),
    }
    args.salida.mkdir(parents=True, exist_ok=True)
    (args.salida / "perfilado.json").write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    md = [f"# Perfilado de completitud de CLUE-LDS ({res['entrada']})", "",
          f"{n:,} eventos, {res['rango_tiempo'][0]} a {res['rango_tiempo'][1]}. Generado por `scripts/evidencia/perfilado_clue.py`.", "",
          "| campo | falta (%) | null / vacío / unknown (%) | sin dato (%) | cardinalidad |", "|---|---|---|---|---|"]
    for c in campos_all:
        r = res["completitud"][c]
        md.append(f"| `{c}` | {r['falta_pct']} | {r['nulo_o_unknown_pct']} | {r['sin_dato_pct']} | {res['cardinalidad'].get(c, '')} |")
    md += ["", "## Eventos por tipo", "", "| tipo | eventos | % |", "|---|---|---|"]
    md += [f"| {t} | {v:,} | {pct(v)} |" for t, v in valores["type"].most_common()]
    md += ["", "## Valores más frecuentes", ""]
    md += [f"- `{c}`: " + ", ".join(f"{k} ({pct(v)} %)" for k, v in valores[c].most_common(8)) for c in valores if c != "type"]
    md += ["", f"Claves de `params`: " + ", ".join(f"{k} ({pct(v)} %)" for k, v in params_claves.most_common(12)),
           f"", f"ids no crecientes respecto del anterior: {ids_no_crecientes:,}."]
    (args.salida / "perfilado.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(json.dumps({k: res[k] for k in ("eventos", "segundos")}), flush=True)


if __name__ == "__main__":
    main()
