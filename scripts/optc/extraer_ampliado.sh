#!/usr/bin/env bash
# Uso: bash scripts/optc/extraer_ampliado.sh (desde la raiz). Antes: unzip -p del 2do miembro del zip AIA-651-675-...-001 a $O/miembros/.
# Extrae cada archivo OpTC ampliado (gz suelto o cada miembro de zip) a parquet, 3 en paralelo. Reanudable.
cd "$(dirname "$0")/../.."
O=data/sandbox/20261028/optc; mkdir -p $O; PY=.venv/Scripts/python.exe
lista() { for f in data/Dataset/optc_ampliado/*.gz data/Dataset/optc_ampliado/*.zip $O/miembros/*.gz; do echo "$f"; done; }
uno() { f=$1; b=$(basename "$f"); out=$O/${b%.*}.parquet
  [ -f "$out" ] && { echo "salto $b"; return; }
  $PY scripts/optc/extraer_ecar_detalle.py "$f" "$out.tmp" 2>>$O/extraccion.log && mv "$out.tmp" "$out" && echo "$(date '+%F %T') OK $b" >> $O/progreso.log || echo "$(date '+%F %T') FALLO $b" >> $O/progreso.log; }
export -f uno; export O PY
lista | xargs -P 3 -I{} bash -c 'uno "{}"'
echo "$(date '+%F %T') TODO OK" >> $O/progreso.log
