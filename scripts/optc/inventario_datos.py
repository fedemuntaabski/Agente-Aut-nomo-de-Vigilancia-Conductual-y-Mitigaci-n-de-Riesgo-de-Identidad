"""Inventario de data/Dataset: tamano y SHA-256 por archivo -> JSON. Uso: inventario_datos.py SALIDA.json DIR..."""
import hashlib, json, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


def sha(p: Path) -> tuple[str, int, str]:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        while b := f.read(1 << 22):
            h.update(b)
    return str(p).replace("\\", "/"), p.stat().st_size, h.hexdigest()


archivos = sorted(f for d in sys.argv[2:] for f in Path(d).rglob("*") if f.is_file())
with ThreadPoolExecutor(4) as ex:
    res = list(ex.map(sha, archivos))
Path(sys.argv[1]).write_text(json.dumps([{"archivo": a, "bytes": b, "sha256": h} for a, b, h in res], indent=1), encoding="utf-8")
print(len(res), "archivos")
