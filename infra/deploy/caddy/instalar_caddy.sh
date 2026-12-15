#!/bin/bash
# ---------------------------------------------------------------------------
# Instala Caddy en la EC2 (plan B, sin CloudFront). Corre COMO ROOT, EN la instancia,
# via SSM Run Command (lo lanza infra/deploy/instalar_caddy.ps1).
#
# Uso: instalar_caddy.sh <host> <email> <ruta_Caddyfile>
#
# Que hace (idempotente):
#   1. instala el binario oficial de GitHub Releases verificando el checksum oficial
#      (Caddy no esta en los repos de AL2023); si ya esta la version fijada, lo saltea;
#   2. usuario de sistema `caddy`, datos en /var/lib/caddy (persisten en el EBS),
#      /etc/caddy/Caddyfile y /etc/caddy/pfi.env (PFI_HOST, PFI_EMAIL);
#   3. unit caddy.service con CAP_NET_BIND_SERVICE;
#   4. drop-in de scoring-api: la API escucha solo en 127.0.0.1 (la unit original
#      no se edita);
#   5. caddy validate ANTES de habilitar el servicio.
# ---------------------------------------------------------------------------
set -euo pipefail

# limitacion conocida: version fija; para subirla, cambiar CADDY_VERSION (el checksum sale del release).
CADDY_VERSION="2.11.7"

HOST="${1:?falta host}"
EMAIL="${2:?falta email}"
CADDYFILE_ORIGEN="${3:?falta ruta del Caddyfile}"

log() { echo "[instalar_caddy] $*"; }
die() { echo "[instalar_caddy] ERROR: $*" >&2; exit 1; }

[ "$(id -u)" -eq 0 ] || die "tiene que correr como root"
[[ "$HOST" =~ ^[0-9]+-[0-9]+-[0-9]+-[0-9]+\.sslip\.io$ ]] || die "host invalido: $HOST"
[[ "$EMAIL" =~ ^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+$ ]] || die "email invalido"
[ -f "$CADDYFILE_ORIGEN" ] || die "no existe $CADDYFILE_ORIGEN"
[ -f /etc/systemd/system/scoring-api.service ] || die "no existe la unit scoring-api"

# ---------------------------------------------------------------------------
# 1. Binario
# ---------------------------------------------------------------------------
VERSION_ACTUAL="$(/usr/local/bin/caddy version 2>/dev/null | awk '{print $1}' | sed 's/^v//' || true)"
if [ "$VERSION_ACTUAL" = "$CADDY_VERSION" ]; then
  log "caddy $CADDY_VERSION ya instalado: no se reinstala"
else
  TMP="$(mktemp -d /var/tmp/caddy-XXXXXX)"
  trap 'rm -rf "$TMP"' EXIT
  BASE_URL="https://github.com/caddyserver/caddy/releases/download/v$CADDY_VERSION"
  TARBALL="caddy_${CADDY_VERSION}_linux_amd64.tar.gz"
  log "bajando $TARBALL (instalado: ${VERSION_ACTUAL:-ninguno})"
  curl -fsSL --retry 3 -o "$TMP/$TARBALL" "$BASE_URL/$TARBALL"
  curl -fsSL --retry 3 -o "$TMP/checksums.txt" "$BASE_URL/caddy_${CADDY_VERSION}_checksums.txt"
  # El checksum oficial de Caddy es SHA-512.
  (cd "$TMP" && grep " $TARBALL\$" checksums.txt | sha512sum -c --quiet -) || die "el checksum de $TARBALL no coincide"
  log "checksum verificado"
  tar -xzf "$TMP/$TARBALL" -C "$TMP" caddy
  install -m 0755 "$TMP/caddy" /usr/local/bin/caddy.new
  mv -f /usr/local/bin/caddy.new /usr/local/bin/caddy
  log "instalado: $(/usr/local/bin/caddy version)"
fi

# ---------------------------------------------------------------------------
# 2. Usuario, directorios y archivos de configuracion
# ---------------------------------------------------------------------------
id caddy >/dev/null 2>&1 || useradd --system --home-dir /var/lib/caddy --create-home --shell /sbin/nologin caddy
install -d -o caddy -g caddy -m 0750 /var/lib/caddy
install -d -m 0755 /etc/caddy /srv

install -m 0644 "$CADDYFILE_ORIGEN" /etc/caddy/Caddyfile
# El EnvironmentFile lleva el mail: solo root y caddy lo leen.
printf 'PFI_HOST=%s\nPFI_EMAIL=%s\n' "$HOST" "$EMAIL" > /etc/caddy/pfi.env
chown root:caddy /etc/caddy/pfi.env
chmod 0640 /etc/caddy/pfi.env

# ---------------------------------------------------------------------------
# 3. Unit de Caddy
# ---------------------------------------------------------------------------
cat > /etc/systemd/system/caddy.service <<'EOF'
[Unit]
Description=Caddy (HTTPS + dashboard + proxy a la API)
After=network-online.target scoring-api.service
Wants=network-online.target

[Service]
User=caddy
Group=caddy
EnvironmentFile=/etc/caddy/pfi.env
Environment=XDG_DATA_HOME=/var/lib/caddy
Environment=XDG_CONFIG_HOME=/var/lib/caddy
ExecStart=/usr/local/bin/caddy run --config /etc/caddy/Caddyfile --adapter caddyfile
ExecReload=/usr/local/bin/caddy reload --config /etc/caddy/Caddyfile --adapter caddyfile
AmbientCapabilities=CAP_NET_BIND_SERVICE
CapabilityBoundingSet=CAP_NET_BIND_SERVICE
NoNewPrivileges=true
Restart=on-failure
RestartSec=5
LimitNOFILE=1048576

[Install]
WantedBy=multi-user.target
EOF

# ---------------------------------------------------------------------------
# 4. Drop-in de scoring-api: bind a loopback. Se parte del ExecStart REAL de la unit
#    (no se hardcodea) y se le cambia solo el host.
# ---------------------------------------------------------------------------
EXEC_REAL="$(systemctl show scoring-api -p ExecStart --value | sed -n 's/.*path=\([^ ;]*\) ; argv\[\]=\([^;]*\) ;.*/\2/p' | head -1)"
[ -n "$EXEC_REAL" ] || die "no pude leer el ExecStart de scoring-api"
case "$EXEC_REAL" in
  *"--host 127.0.0.1"*) EXEC_NUEVO="$EXEC_REAL" ;;
  *"--host 0.0.0.0"*)   EXEC_NUEVO="${EXEC_REAL/--host 0.0.0.0/--host 127.0.0.1}" ;;
  *) die "el ExecStart de scoring-api no trae --host 0.0.0.0 ni 127.0.0.1: $EXEC_REAL" ;;
esac
install -d -m 0755 /etc/systemd/system/scoring-api.service.d
printf '[Service]\nExecStart=\nExecStart=%s\n' "$EXEC_NUEVO" > /etc/systemd/system/scoring-api.service.d/override.conf
log "scoring-api: ExecStart del drop-in = $EXEC_NUEVO"

# ---------------------------------------------------------------------------
# 5. Validar ANTES de habilitar
# ---------------------------------------------------------------------------
(set -a; . /etc/caddy/pfi.env; set +a; /usr/local/bin/caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile) \
  || die "caddy validate fallo: no se habilita el servicio"
log "Caddyfile valido"

systemctl daemon-reload
systemctl restart scoring-api
systemctl enable caddy >/dev/null 2>&1
systemctl restart caddy
sleep 3
systemctl is-active caddy >/dev/null || { journalctl -u caddy -n 40 --no-pager >&2; die "caddy no quedo activo"; }
log "OK: caddy activo en :80/:443 para $HOST"
