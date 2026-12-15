"""Corre un comando y mide el pico de RAM (RSS sumado del arbol de procesos) y el tiempo.
    python scripts/evidencia/medir_ram.py SALIDA.json -- comando args...
"""
import json
import subprocess
import sys
import time

import psutil

i = sys.argv.index("--")
t0 = time.time()
import os
cmd = [os.path.abspath(a) if a.startswith(".venv") else a for a in sys.argv[i + 1:]]
p = subprocess.Popen(cmd)
root, pico = psutil.Process(p.pid), 0
limite = float(os.environ.get("MEDIR_TIMEOUT", "inf"))
while p.poll() is None:
    if time.time() - t0 > limite:
        for q in [root, *root.children(recursive=True)]:
            q.kill()
        break
    try:
        procs = [root, *root.children(recursive=True)]
        pico = max(pico, sum(q.memory_info().rss for q in procs if q.is_running()))
    except psutil.Error:
        pass
    time.sleep(0.5)
res = {"cmd": sys.argv[i + 1:], "exit": p.returncode, "cortado_por_timeout": time.time() - t0 > limite, "pico_rss_gb": round(pico / 2**30, 2), "segundos": round(time.time() - t0, 1)}
open(sys.argv[1], "w").write(json.dumps(res, indent=1))
print(res)
sys.exit(p.returncode or 0)
