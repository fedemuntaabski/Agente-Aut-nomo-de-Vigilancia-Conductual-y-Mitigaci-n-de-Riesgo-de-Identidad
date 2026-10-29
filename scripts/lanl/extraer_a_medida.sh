#!/usr/bin/env bash
# Extrae cada (env O, LOG, X para otra corrida) wls_day-XX apenas descarga.log lo marca OK (N a la vez, default 2). Termina cuando aparece FIN y no queda nada.
cd "$(dirname "$0")/../.."
D=data/Dataset/lanl2017; O=${O:-data/sandbox/20261028b/g5/dias}; LOG=${LOG:-$D/descarga.log}; X=${X:-data/sandbox/20261028b/g5/extraccion.log}; mkdir -p $O
while true; do
  for k in $(grep -a " OK " $LOG 2>/dev/null | awk '{print $3}'); do
    [ -f $O/wls_day-$k.parquet ] || [ -f $O/.en_curso_$k ] && continue
    [ $(ls $O/.en_curso_* 2>/dev/null | wc -l) -ge ${N:-2} ] && break
    touch $O/.en_curso_$k
    ( .venv/Scripts/python -I scripts/lanl/extraer_wls.py $D/wls_day-$k.bz2 $O 2>> $X; rm -f $O/.en_curso_$k ) &
  done
  grep -q FIN $LOG 2>/dev/null && [ -z "$(ls $O/.en_curso_* 2>/dev/null)" ] && [ $(ls $O/*.parquet 2>/dev/null | wc -l) -ge $(grep -ac " OK " $LOG) ] && break
  sleep 20
done
echo FIN >> $X
