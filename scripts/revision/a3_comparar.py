"""A3: compara los resultados compactos de la EC2 (gz+b64 de [score, nivel, accion, piso]) contra un replay local.

    python scripts/revision/a3_comparar.py ec2_compacto.b64 replay_local.json
"""
import base64
import gzip
import json
import sys

ec2 = json.loads(gzip.decompress(base64.b64decode(open(sys.argv[1]).read().strip())))
loc = [[x[1], x[2], x[3], x[4]] for x in json.load(open(sys.argv[2], encoding="utf-8"))["resultados"]]
assert len(ec2) == len(loc), (len(ec2), len(loc))
dif_nivel = [i for i, (a, b) in enumerate(zip(ec2, loc)) if a[1:] != b[1:]]
ds = [abs((a[0] or 0) - (b[0] or 0)) for a, b in zip(ec2, loc)]
print(f"eventos={len(loc)} diferencias de nivel/accion/piso={len(dif_nivel)} max|delta score|={max(ds):.3e} "
      f"eventos con delta>1e-9={sum(d > 1e-9 for d in ds)}")
for i in dif_nivel[:10]:
    print(i, ec2[i], loc[i])
