#!/usr/bin/env bash
# Pasos posteriores a e2e_sandbox.sh (hacerlo con la maquina en reposo para que los tiempos sean comparables):
#   1. gate RF-21 sobre DEV: control (e2e) y variante (sct) contra el vigente, y variante contra control
#   2. tiempos y paridad CPU vs GPU del LSTM (CPU Windows, CPU WSL2 y GPU WSL2)
#   bash scripts/evidencia/post_e2e.sh
set -u
cd "$(dirname "$0")/../.."
S=data/sandbox/20261023; PY=.venv/Scripts/python.exe
export SUPABASE_DB_URL= SCORING_FAKE_REDIS=1 PYTHONUTF8=1 IAM_PROVIDER=none
grep -q "TODO OK" $S/e2e_logs/progreso.log || { echo "e2e_sandbox.sh no termino"; exit 1; }
$PY scripts/benchmark/gate_promocion.py --candidato $S/e2e --vigente . > $S/gate_control_vs_vigente.log 2>&1
$PY scripts/benchmark/gate_promocion.py --candidato $S/sct --vigente . > $S/gate_sct_vs_vigente.log 2>&1
$PY scripts/benchmark/gate_promocion.py --candidato $S/sct --vigente $S/e2e > $S/gate_sct_vs_control.log 2>&1
$PY scripts/evidencia/tiempos_lstm_cpu_gpu.py $S/tiempos_cpu_win.json cpu > $S/tiempos_cpu_win.log 2>&1
W=/mnt/g/pfi/Agente-Aut-nomo-de-Vigilancia-Conductual-y-Mitigaci-n-de-Riesgo-de-Identidad
for m in cpu gpu; do
  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu-22.04 -u root -- bash -c ". $W/$S/wsl_env.sh; cd $W; /root/tf/bin/python scripts/evidencia/tiempos_lstm_cpu_gpu.py $S/tiempos_wsl_$m.json $m" > $S/tiempos_wsl_$m.log 2>&1
done
$PY scripts/evidencia/comparar_cpu_gpu.py > $S/paridad_cpu_gpu.txt 2>&1
cat $S/paridad_cpu_gpu.txt
