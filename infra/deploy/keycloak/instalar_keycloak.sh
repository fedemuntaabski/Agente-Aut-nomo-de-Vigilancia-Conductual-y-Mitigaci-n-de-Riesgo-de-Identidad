#!/bin/bash
# ---------------------------------------------------------------------------
# Instala Keycloak en la EC2 (misma instancia que la API, detras de Caddy en /auth).
# Corre COMO ROOT, EN la instancia, via SSM Run Command (lo lanza
# infra/deploy/instalar_keycloak.ps1).
#
# Uso: instalar_keycloak.sh <host> <ruta_realm.json>
#
# Idempotente. Que hace:
#   1. Java 21 (Corretto) y Keycloak $KC_VERSION en /opt/keycloak (checksum SHA-1 oficial);
#   2. usuario de sistema `keycloak`, datos H2 en /opt/keycloak/data (persisten en el EBS);
#   3. SECRETOS NUEVOS en /etc/scoring/keycloak.env (0600 root; solo se generan si no
#      existen): password de admin, client secret de `scoring-api`, password de los
#      usuarios demo. Nunca se imprimen: leerlos por Session Manager;
#   4. realm ueba-demo importado con esos secretos (el import solo corre si el realm
#      no existe todavia);
#   5. unit keycloak.service (loopback :8080, relative path /auth, proxy de Caddy);
#   6. drop-in de scoring-api: IAM_PROVIDER=keycloak + KEYCLOAK_* (no secretas) y el
#      client secret via EnvironmentFile. NO se toca /etc/scoring/config.env ni user_data.
# ---------------------------------------------------------------------------
set -euo pipefail

# limitacion conocida: version fija; para subirla, cambiar KC_VERSION (el checksum sale del release).
KC_VERSION="26.8.1"

HOST="${1:?falta host}"
REALM_ORIGEN="${2:?falta ruta del realm}"

log() { echo "[instalar_keycloak] $*"; }
die() { echo "[instalar_keycloak] ERROR: $*" >&2; exit 1; }

[ "$(id -u)" -eq 0 ] || die "tiene que correr como root"
[[ "$HOST" =~ ^[0-9]+-[0-9]+-[0-9]+-[0-9]+\.sslip\.io$ ]] || die "host invalido: $HOST"
[ -f "$REALM_ORIGEN" ] || die "no existe $REALM_ORIGEN"
[ -f /etc/systemd/system/scoring-api.service ] || die "no existe la unit scoring-api"

# ---------------------------------------------------------------------------
# 1. Java y Keycloak
# ---------------------------------------------------------------------------
if ! command -v java >/dev/null 2>&1; then
  log "instalando Java 21"
  dnf install -y java-21-amazon-corretto-headless >/dev/null
fi
java -version 2>&1 | grep -q '"21' || die "se necesita Java 21 (Keycloak $KC_VERSION)"

if [ ! -x /opt/keycloak/bin/kc.sh ]; then
  TMP="$(mktemp -d /var/tmp/kc-XXXXXX)"
  trap 'rm -rf "$TMP"' EXIT
  BASE_URL="https://github.com/keycloak/keycloak/releases/download/$KC_VERSION"
  ZIP="keycloak-$KC_VERSION.zip"
  log "bajando $ZIP"
  curl -fsSL --retry 3 -o "$TMP/$ZIP" "$BASE_URL/$ZIP"
  curl -fsSL --retry 3 -o "$TMP/$ZIP.sha1" "$BASE_URL/$ZIP.sha1"
  [ "$(sha1sum "$TMP/$ZIP" | awk '{print $1}')" = "$(awk '{print $1}' "$TMP/$ZIP.sha1")" ] \
    || die "el checksum de $ZIP no coincide"
  log "checksum verificado"
  command -v unzip >/dev/null 2>&1 || dnf install -y unzip >/dev/null
  unzip -q "$TMP/$ZIP" -d "$TMP"
  rm -rf /opt/keycloak
  mv "$TMP/keycloak-$KC_VERSION" /opt/keycloak
fi

# ---------------------------------------------------------------------------
# 2-3. Usuario y secretos
# ---------------------------------------------------------------------------
id keycloak >/dev/null 2>&1 || useradd --system --home-dir /opt/keycloak --shell /sbin/nologin keycloak

ENVF=/etc/scoring/keycloak.env
if [ ! -f "$ENVF" ]; then
  gen() { head -c 24 /dev/urandom | base64 | tr -d '/+=\n' | cut -c1-24; }
  umask 077
  cat > "$ENVF" <<EOF
KC_BOOTSTRAP_ADMIN_USERNAME=admin
KC_BOOTSTRAP_ADMIN_PASSWORD=$(gen)
KEYCLOAK_CLIENT_SECRET=$(gen)
KC_DEMO_PASSWORD=$(gen)
EOF
  chown root:root "$ENVF"
  log "secretos generados en $ENVF (leer por Session Manager; no se imprimen)"
fi
set -a; . "$ENVF"; set +a

# ---------------------------------------------------------------------------
# 4. Realm con los secretos de esta instancia (solo se importa si no existe)
# ---------------------------------------------------------------------------
install -d -o keycloak -g keycloak -m 0750 /opt/keycloak/data/import
sed -e "s/ueba-demo-secret-solo-local/$KEYCLOAK_CLIENT_SECRET/" \
    -e "s/Demo-1234/$KC_DEMO_PASSWORD/g" "$REALM_ORIGEN" > /opt/keycloak/data/import/realm-ueba-demo.json
chown keycloak:keycloak /opt/keycloak/data/import/realm-ueba-demo.json
chmod 0600 /opt/keycloak/data/import/realm-ueba-demo.json
# Keycloak reconstruye lib/quarkus en el primer arranque: necesita escribir en todo /opt/keycloak.
chown -R keycloak:keycloak /opt/keycloak

# ---------------------------------------------------------------------------
# 5. Unit de Keycloak. start-dev (H2 en disco): simplificacion de demo declarada,
#    el modo `start` productivo pide una base real. Heap acotado: comparte 2-4 GB
#    con TensorFlow.
# ---------------------------------------------------------------------------
cat > /etc/systemd/system/keycloak.service <<EOF
[Unit]
Description=Keycloak (IAM de la demo, detras de Caddy en /auth)
After=network-online.target
Wants=network-online.target

[Service]
User=keycloak
Group=keycloak
EnvironmentFile=$ENVF
Environment=JAVA_OPTS_KC_HEAP=-Xms256m -Xmx768m
ExecStart=/opt/keycloak/bin/kc.sh start-dev --import-realm --http-enabled=true --http-host=127.0.0.1 --http-port=8080 --http-relative-path=/auth --hostname=https://$HOST/auth --proxy-headers=xforwarded
Restart=on-failure
RestartSec=5
TimeoutStartSec=180
LimitNOFILE=65536

[Install]
WantedBy=multi-user.target
EOF

# ---------------------------------------------------------------------------
# 6. Drop-in de scoring-api (aparte del override.conf de Caddy)
# ---------------------------------------------------------------------------
install -d -m 0755 /etc/systemd/system/scoring-api.service.d
cat > /etc/systemd/system/scoring-api.service.d/iam.conf <<'EOF'
[Service]
Environment=IAM_PROVIDER=keycloak
Environment=KEYCLOAK_BASE_URL=http://127.0.0.1:8080/auth
Environment=KEYCLOAK_REALM=ueba-demo
Environment=KEYCLOAK_CLIENT_ID=scoring-api
EnvironmentFile=/etc/scoring/keycloak.env
EOF

systemctl daemon-reload
systemctl enable keycloak >/dev/null 2>&1
systemctl restart keycloak

log "esperando el realm (hasta 150 s)"
for _ in $(seq 1 50); do
  if curl -fs "http://127.0.0.1:8080/auth/realms/ueba-demo/.well-known/openid-configuration" >/dev/null; then
    systemctl restart scoring-api
    log "OK: Keycloak activo; realm ueba-demo sirve en https://$HOST/auth (tras actualizar Caddy)"
    exit 0
  fi
  sleep 3
done
journalctl -u keycloak -n 40 --no-pager >&2
die "el realm ueba-demo no respondio"
