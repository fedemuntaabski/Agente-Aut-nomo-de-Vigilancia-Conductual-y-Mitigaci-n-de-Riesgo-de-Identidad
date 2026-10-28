#!/usr/bin/env bash
# Extrae cada wls_day-XX apenas descarga.log lo marca OK (2 a la vez). Termina cuando aparece FIN y no queda nada.
cd "$(dirname "$0")/../.."
D=data/Dataset/lanl2017; O=data/sandbox/20261028b/g5/dias; mkdir -p $O
while true; do
  for k in $(grep -a " OK " $D/descarga.log 2>/dev/null | awk '{print $3}'); do
    [ -f $O/wls_day-$k.parquet ] || [ -f $O/.en_curso_$k ] && continue
    [ $(ls $O/.en_curso_* 2>/dev/null | wc -l) -ge 2 ] && break
    touch $O/.en_curso_$k
    ( .venv/Scripts/python -I scripts/lanl/extraer_wls.py $D/wls_day-$k.bz2 $O 2>> data/sandbox/20261028b/g5/extraccion.log; rm -f $O/.en_curso_$k ) &
  done
  grep -q FIN $D/descarga.log 2>/dev/null && [ -z "$(ls $O/.en_curso_* 2>/dev/null)" ] && [ $(ls $O/*.parquet 2>/dev/null | wc -l) -ge $(grep -ac " OK " $D/descarga.log) ] && break
  sleep 20
done
echo FIN >> data/sandbox/20261028b/g5/extraccion.log
