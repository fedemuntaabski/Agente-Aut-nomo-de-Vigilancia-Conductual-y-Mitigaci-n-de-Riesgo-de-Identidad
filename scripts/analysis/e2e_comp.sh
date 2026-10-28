#!/usr/bin/env bash
# F3 del /goal (docs/revision_modelos_20261028/17_reentrenamiento_corregido.md): reentrenamiento completo en sandbox
# con los cambios que el plan pide adoptar juntos en el próximo reentrenamiento: clasificación de usuarios por
# comportamiento (PFI_CLASIFICACION, U-1), scalers solo con train (PFI_SCALER_TRAIN_ONLY, P-14), determinismo
# (PFI_DETERMINISTA, R-7), PFI_LOW_MEM (R-1) y la referencia Markov. Reusa el user_profile de Fase1 del e2e del 23/10.
# Sin tocar data/ ni scripts/models/. Reanudable igual que e2e_sandbox.sh.
#   bash scripts/analysis/e2e_comp.sh     (desde la raiz del repo, Git Bash)
set -u
cd "$(dirname "$0")/../.."
S=$(pwd)/data/sandbox/20261028/comp; L=$S/logs; mkdir -p $L $S/processed $S/notebooks
export SUPABASE_DB_URL= SCORING_FAKE_REDIS=1 PYTHONUTF8=1 PYTHONIOENCODING=utf-8 PFI_LOW_MEM=1 PFI_DETERMINISTA=1
export PFI_SCALER_TRAIN_ONLY=1 PFI_CLASIFICACION=comportamiento PFI_OUTPUT_ROOT=$S PFI_PROCESSED_DIR=$S/processed
export PFI_USER_PROFILE=$(pwd)/data/sandbox/20261023/e2e/user_profile_entropy.csv
export PFI_PERFIL_COMPORTAMIENTO=$(pwd)/data/sandbox/20261028/f1b/perfil_comportamiento.csv
PY=.venv/Scripts/python.exe
paso() { local nombre=$1; shift; local t0=$(date +%s)
  grep -q "FIN $nombre OK" $L/progreso.log 2>/dev/null && { echo "salto $nombre"; return 0; }
  echo "$(date '+%F %T') INICIO $nombre" >> $L/progreso.log
  if "$@" > $L/$nombre.log 2>&1; then echo "$(date '+%F %T') FIN $nombre OK $(( $(date +%s)-t0 ))s" >> $L/progreso.log
  else echo "$(date '+%F %T') FIN $nombre FALLO $(( $(date +%s)-t0 ))s" >> $L/progreso.log; exit 1; fi; }
nb() { paso $1 $PY scripts/analysis/medir_ram.py $L/ram_$1.json -- $PY -m jupyter nbconvert --to notebook --execute \
  --ExecutePreprocessor.timeout=-1 --ExecutePreprocessor.kernel_name=python3 --output-dir $S/notebooks scripts/$1.ipynb; }
nb Fase2_limpieza
nb Fase3_engineering
nb Fase4_forest
nb Fase5_autoencoders
nb Fase6_score_hibrido
paso refs $PY scripts/export_train_references.py
paso markov_ref $PY scripts/export_markov_reference.py
echo "$(date '+%F %T') TODO OK" >> $L/progreso.log
