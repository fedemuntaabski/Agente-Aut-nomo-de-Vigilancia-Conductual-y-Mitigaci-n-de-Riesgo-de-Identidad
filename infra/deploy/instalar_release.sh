#!/bin/bash
# ---------------------------------------------------------------------------
# Instala una release de la API en la EC2. Corre COMO ROOT, EN la instancia, via
# SSM Run Command (lo lanza infra/deploy/desplegar_api.ps1).
#
# Uso: instalar_release.sh <release_id> <bucket_deploy> [region] [minutos_salud]
#
# Que hace:
#   1. baja release.tar.gz y su .sha256 de s3://<bucket>/releases/<id>/ y verifica;
#   2. extrae en /opt/scoring/releases/<id> y verifica SHA256SUMS (artefactos);
#   3. crea/actualiza /opt/scoring/venv SOLO si cambio el hash de requirements;
#   4. chown a `scoring`, cambia el symlink /opt/scoring/current de forma atomica
#      y reinicia scoring-api;
#   5. espera /health/ready en 127.0.0.1:8001 (el arranque de TensorFlow es lento);
#      si falla vuelve a la release anterior, reinicia y sale con error;
#   6. conserva las 2 ultimas releases.
#
# Limitacion: el rollback restaura el symlink, NO el venv. Si la release nueva
# cambio los requirements y falla, el venv ya quedo con las dependencias nuevas.
#
# Estructura (ver infra/user_data.sh.tftpl):
#   /opt/scoring/venv/  /opt/scoring/releases/<id>/  /opt/scoring/current -> releases/<id>
#
# No imprime secretos: los logs de journalctl se filtran (usuario:clave@host).
# ---------------------------------------------------------------------------
set -euo pipefail

ID="${1:?falta release_id}"
BUCKET="${2:?falta bucket_deploy}"
REGION="${3:-us-east-2}"
ESPERA_MIN="${4:-10}"

BASE=/opt/scoring
REL="$BASE/releases/$ID"
PUERTO="${PUERTO:-8001}"
MARCA_REQ="$BASE/venv/.requirements.sha256"

log() { echo "[instalar_release] $*"; }
die() { echo "[instalar_release] ERROR: $*" >&2; exit 1; }

[ "$(id -u)" -eq 0 ] || die "tiene que correr como root"
[[ "$ID" =~ ^[0-9]{8}-[0-9]{6}-[0-9a-f]{7}$ ]] || die "release_id invalido: $ID"
[ -f /etc/scoring/.bootstrap-ok ] || die "falta /etc/scoring/.bootstrap-ok: el bootstrap de user_data no termino"
id scoring >/dev/null 2>&1 || die "no existe el usuario scoring"

TMP="$(mktemp -d /var/tmp/release-XXXXXX)"
trap 'rm -rf "$TMP"' EXIT

# ---------------------------------------------------------------------------
# 1. Descarga y verificacion del tar.gz
# ---------------------------------------------------------------------------
log "bajando s3://$BUCKET/releases/$ID/"
aws s3 cp "s3://$BUCKET/releases/$ID/release.tar.gz" "$TMP/release.tar.gz" --region "$REGION" --only-show-errors
aws s3 cp "s3://$BUCKET/releases/$ID/release.tar.gz.sha256" "$TMP/release.tar.gz.sha256" --region "$REGION" --only-show-errors
(cd "$TMP" && sha256sum -c --quiet release.tar.gz.sha256) || die "el sha256 de release.tar.gz no coincide"
log "release.tar.gz verificado"

# ---------------------------------------------------------------------------
# 2. Extraccion (en un directorio temporal y mv: nunca queda una release a medias)
# ---------------------------------------------------------------------------
mkdir -p "$BASE/releases"
if [ -e "$REL" ]; then
  [ "$(readlink -f "$BASE/current" 2>/dev/null || true)" != "$(readlink -f "$REL")" ] || die "la release $ID ya es la activa"
  log "la release $ID ya existia, se reemplaza"
  rm -rf "$REL"
fi
EXTRAER="$BASE/releases/.tmp-$ID"
rm -rf "$EXTRAER"
mkdir -p "$EXTRAER"
tar -xzf "$TMP/release.tar.gz" -C "$EXTRAER"
mv "$EXTRAER" "$REL"

(cd "$REL" && sha256sum -c --quiet SHA256SUMS) || die "algun artefacto no coincide con SHA256SUMS"
[ -f "$REL/api/app/scoring/main.py" ] || die "la release no trae api/app/scoring/main.py"
[ -f "$REL/scripts/_score_common.py" ] || die "la release no trae scripts/_score_common.py"
log "artefactos verificados"

# ---------------------------------------------------------------------------
# 3. venv: solo si cambiaron los requirements
# ---------------------------------------------------------------------------
HASH_REQ="$(tr -d '[:space:]' < "$REL/requirements.sha256")"
HASH_REAL="$(sha256sum "$REL/api/requirements.txt" | cut -d' ' -f1)"
[ "$HASH_REQ" = "$HASH_REAL" ] || die "requirements.sha256 no coincide con api/requirements.txt"

if [ ! -x "$BASE/venv/bin/pip" ] || [ ! -f "$MARCA_REQ" ] || [ "$(tr -d '[:space:]' < "$MARCA_REQ")" != "$HASH_REQ" ]; then
  log "instalando dependencias (varios minutos: TensorFlow)"
  # /tmp es tmpfs (RAM) en AL2023: pip descarga ahi ruedas de cientos de MB.
  export TMPDIR="/var/tmp/pip-$ID"
  mkdir -p "$TMPDIR"
  [ -d "$BASE/venv" ] || python3.11 -m venv "$BASE/venv"
  rm -f "$MARCA_REQ"
  "$BASE/venv/bin/pip" install --no-cache-dir --no-input --progress-bar off -q -r "$REL/api/requirements.txt"
  echo "$HASH_REQ" > "$MARCA_REQ"
  rm -rf "$TMPDIR"
  unset TMPDIR
  log "dependencias instaladas"
else
  log "requirements sin cambios: se reutiliza el venv"
fi

chown -R scoring:scoring "$REL" "$BASE/venv"

# Cache de config en proceso (item 11, -6 viajes a Redis por evento). Un solo uvicorn: un PUT /config la vacia
# en el mismo proceso, asi que no se ve config vieja. Idempotente. No va en user_data: cambiarlo reemplaza la instancia.
grep -q '^SCORING_CONFIG_CACHE_SEG=' /etc/scoring/config.env || echo 'SCORING_CONFIG_CACHE_SEG=5' >> /etc/scoring/config.env
# Eventos crudos a Postgres en un hilo aparte (item 11, ~3 viajes de ~124 ms menos por evento). Mismo criterio.
grep -q '^SCORING_CRUDOS_ASYNC=' /etc/scoring/config.env || echo 'SCORING_CRUDOS_ASYNC=1' >> /etc/scoring/config.env

# ---------------------------------------------------------------------------
# 4. Activacion: symlink atomico + reinicio
# ---------------------------------------------------------------------------
PREVIA="$(readlink -f "$BASE/current" 2>/dev/null || true)"
ln -sfn "$REL" "$BASE/current.new"
mv -T "$BASE/current.new" "$BASE/current"
log "current -> $REL (anterior: ${PREVIA:-ninguna})"

systemctl restart scoring-api

# ---------------------------------------------------------------------------
# 5. Salud
# ---------------------------------------------------------------------------
sano=0
limite=$(( $(date +%s) + ESPERA_MIN * 60 ))
while [ "$(date +%s)" -lt "$limite" ]; do
  if curl -fsS -m 5 "http://127.0.0.1:$PUERTO/health/ready" >/dev/null 2>&1; then
    sano=1
    break
  fi
  sleep 5
done

if [ "$sano" -ne 1 ]; then
  echo "[instalar_release] ERROR: /health/ready no respondio 200 en $ESPERA_MIN minutos" >&2
  echo "[instalar_release] ultimas lineas del servicio (credenciales filtradas):" >&2
  journalctl -u scoring-api -n 40 --no-pager 2>&1 | sed -E 's#://[^@/ ]*@#://***@#g' >&2 || true
  if [ -n "$PREVIA" ] && [ "$PREVIA" != "$(readlink -f "$REL")" ] && [ -d "$PREVIA" ]; then
    log "volviendo a la release anterior: $PREVIA"
    ln -sfn "$PREVIA" "$BASE/current.new"
    mv -T "$BASE/current.new" "$BASE/current"
    systemctl restart scoring-api
    # La release fallida se borra: si quedara, la retencion de "las 2 ultimas"
    # descartaria a la buena en el proximo deploy.
    rm -rf "$REL"
    die "la release $ID no arranco; se restauro la anterior (el venv NO se revierte)"
  fi
  systemctl stop scoring-api || true
  rm -rf "$REL"
  die "la release $ID no arranco y no hay release anterior; se detuvo scoring-api"
fi
log "/health/ready OK"

# ---------------------------------------------------------------------------
# 6. Retencion: se conservan las 2 ultimas (por nombre = por fecha) y la activa
# ---------------------------------------------------------------------------
ACTIVA="$(readlink -f "$BASE/current")"
n=0
while IFS= read -r d; do
  n=$((n + 1))
  [ "$n" -le 2 ] && continue
  [ "$(readlink -f "$d")" = "$ACTIVA" ] && continue
  log "borrando release vieja: $d"
  rm -rf "$d"
done < <(find "$BASE/releases" -mindepth 1 -maxdepth 1 -type d -name '[0-9]*' | sort -r)
find "$BASE/releases" -mindepth 1 -maxdepth 1 -type d -name '.tmp-*' -exec rm -rf {} + 2>/dev/null || true

log "OK: release $ID activa"
