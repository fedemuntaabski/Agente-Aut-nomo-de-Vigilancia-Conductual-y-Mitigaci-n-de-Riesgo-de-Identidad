#!/usr/bin/env bash
# Pipeline Fase1-6 (+referencias) de punta a punta en sandbox, kernel limpio por notebook (nbconvert), sin tocar
# data/ ni scripts/models/. Dos raices: e2e (scalers globales, v1 tal cual) y sct (v1 con scalers solo-train).
#   bash scripts/evidencia/e2e_sandbox.sh     (desde la raiz del repo, Git Bash)
# Reanudable: salta los pasos que ya figuran como "FIN <paso> OK" en e2e_logs/progreso.log; el paso que se corto a la
# mitad se repite entero. Para empezar de cero: borrar data/sandbox/20261023/e2e, sct y e2e_logs.
set -u
cd "$(dirname "$0")/../.."
S=$(pwd)/data/sandbox/20261023; L=$S/e2e_logs; mkdir -p $L
export SUPABASE_DB_URL= SCORING_FAKE_REDIS=1 PYTHONUTF8=1 PYTHONIOENCODING=utf-8 PFI_LOW_MEM=1
export PFI_USER_PROFILE=$S/e2e/user_profile_entropy.csv PFI_PROCESSED_DIR=$S/e2e/processed
PY=.venv/Scripts/python.exe
mkdir -p $S/e2e/processed
paso() { # paso <root> <nombre> <cmd...>
  local root=$1 nombre=$2; shift 2; local t0=$(date +%s)
  grep -q "FIN $nombre OK" $L/progreso.log 2>/dev/null && { echo "salto $nombre (ya OK)"; return 0; }
  echo "$(date '+%F %T') INICIO $nombre" >> $L/progreso.log
  if PFI_OUTPUT_ROOT=$root "$@" > $L/$nombre.log 2>&1; then
    echo "$(date '+%F %T') FIN $nombre OK $(( $(date +%s)-t0 ))s" >> $L/progreso.log
  else
    echo "$(date '+%F %T') FIN $nombre FALLO $(( $(date +%s)-t0 ))s" >> $L/progreso.log; exit 1
  fi
}
nb() { local root=$1 f=$2 tag=$3; mkdir -p $root/notebooks
  paso $root ${tag}_$f $PY scripts/evidencia/medir_ram.py $L/ram_${tag}_$f.json -- $PY -m jupyter nbconvert --to notebook --execute \
    --ExecutePreprocessor.timeout=-1 --ExecutePreprocessor.kernel_name=python3 --output-dir $root/notebooks scripts/$f.ipynb; }
E=$S/e2e; C=$S/sct
nb $E Fase1_analisis e2e
nb $E Fase2_limpieza e2e
nb $E Fase3_engineering e2e
nb $E Fase4_forest e2e
nb $E Fase5_autoencoders e2e
nb $E Fase6_score_hibrido e2e
paso $E e2e_refs $PY scripts/export_train_references.py
export PFI_SCALER_TRAIN_ONLY=1
nb $C Fase3_engineering sct
nb $C Fase4_forest sct
nb $C Fase5_autoencoders sct
nb $C Fase6_score_hibrido sct
paso $C sct_refs $PY scripts/export_train_references.py
echo "$(date '+%F %T') TODO OK" >> $L/progreso.log
