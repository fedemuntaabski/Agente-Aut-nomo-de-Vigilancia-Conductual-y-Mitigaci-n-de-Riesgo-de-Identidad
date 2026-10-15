# Keycloak local: el UEBA como complemento del IAM

Realm reproducible (`realm-ueba-demo.json`) para mostrar la integración en los
dos sentidos:

- **IAM → UEBA** (RF-28): la API lee `role`/`department` del usuario
  (`KeycloakIAMProvider.resolve`).
- **UEBA → IAM**: en cada **cambio** de nivel la API escribe el nivel en el
  atributo `ueba_risk_level` del usuario; en `critico` además cierra todas sus
  sesiones (`KeycloakIAMProvider.aplicar_riesgo`, `iam_service.sincronizar_riesgo_iam`).
  El flujo de login `browser-ueba` del realm exige OTP si
  `ueba_risk_level` es `alto` o `critico` (condición nativa
  *Condition - user attribute*, sin código custom en Keycloak). Si el usuario
  no tiene OTP, Keycloak le pide enrolarlo (QR) antes de entrar.

El usuario ve `Rol`, `Departamento` y `Nivel de riesgo UEBA` en su consola de
cuenta pero no puede editarlos (user profile: edición solo admin, validado por
el servidor).

Validado el 2026-10-14 con Keycloak 26.8.1 + Java 21.

## Levantar

**Cada máquina necesita su propia instalación** de Keycloak (no vive en el
repo: solo el realm). Atajo, desde la raíz del repo (requiere Java 21+; instala
si falta el zip, copia el realm y arranca en primer plano, ver
`instalar_keycloak.ps1`):

```
powershell -ExecutionPolicy Bypass -File iam_keycloak\instalar_keycloak.ps1
```

Después, solo el paso 4 (`.env`) y los usuarios de abajo. Los pasos manuales
equivalentes:

1. Descargar `keycloak-26.8.1.zip` de
   https://github.com/keycloak/keycloak/releases y descomprimir (ej. `C:\keycloak-26.8.1`).
2. Copiar `realm-ueba-demo.json` a `C:\keycloak-26.8.1\data\import\`.
3. Arrancar (PowerShell):

   ```
   $env:KC_BOOTSTRAP_ADMIN_USERNAME="admin"; $env:KC_BOOTSTRAP_ADMIN_PASSWORD="<elegir>"
   C:\keycloak-26.8.1\bin\kc.bat start-dev --import-realm
   ```

   `start-dev` usa H2 en disco: el import solo corre si el realm no existe.
   Para volver al estado inicial, borrar el realm en la consola admin
   (`http://127.0.0.1:8080/admin`) y reiniciar con `--import-realm`.

4. `.env` de la raíz (no `api/.env`):

   ```
   IAM_PROVIDER=keycloak
   KEYCLOAK_BASE_URL=http://127.0.0.1:8080
   KEYCLOAK_REALM=ueba-demo
   KEYCLOAK_CLIENT_ID=scoring-api
   KEYCLOAK_CLIENT_SECRET=ueba-demo-secret-solo-local
   ```

**Credenciales de demo, solo local**: el secret de `scoring-api` y la password
`Demo-1234` de los usuarios están fijos en el JSON para que el realm sea
reproducible. Fuera de una máquina local, rotarlos.

## Usuarios

| username     | Rol           | Departamento |
|--------------|---------------|--------------|
| `demo-pfi`   | Analista      | Seguridad    |
| `analista-1` | Analista      | Finanzas     |
| `analista-2` | Desarrollador | Tecnologia   |

El `uid` que reporta el agente/script de demo tiene que ser igual al
`username` de Keycloak (ej. `--uid demo-pfi`). Un uid sin usuario en el realm
se evalúa igual, sin contexto IAM y sin sincronizar nada.

## Escena de demo

Guion completo de grabación, ensayado: **Escena 7** de
`docs/general/manual_grabacion_6_escenas.md`. Entre tomas,
`scripts/reset_iam_demo.py --uid demo-pfi` deja al usuario sin
`ueba_risk_level`, sin OTP y sin sesiones (el reset de la API no toca Keycloak).

## En AWS y con varios IAM (probado en la EC2 el 2026-10-15, falta la toma con celular)

- Keycloak corre en la misma EC2 que la API, detrás de Caddy en `https://<host>/auth`:
  `infra/deploy/instalar_keycloak.ps1` y luego `instalar_caddy.ps1`. Los secretos (admin, client
  secret, password de usuarios demo) se generan en la instancia en `/etc/scoring/keycloak.env`; la
  consola admin no se publica (404), se accede por Session Manager port-forward al `:8080`.
- Varios IAM: `IAM_PROVIDER=keycloak,keycloak:socio` (cadena en orden de precedencia). El nombrado
  lee `KEYCLOAK_SOCIO_BASE_URL/REALM/CLIENT_ID/CLIENT_SECRET`. Un uid presente en dos IAM toma el primero.
- La API local y la de AWS comparten Redis: hacer `POST /usuarios/{uid}/reset` al cambiar de entorno.

## Límites conocidos

- Sync solo en transición de nivel; si Keycloak está caído, se reintenta en el
  próximo evento del uid (no hay cola). Nunca bloquea `POST /eventos`.
- `POST /usuarios/{uid}/reset` no toca Keycloak: usar `scripts/reset_iam_demo.py`.
- `alto` no corta la sesión en curso, solo exige OTP en el próximo login.
- Es la Admin REST API de Keycloak, no un estándar de señales de riesgo. La
  evolución estándar sería OpenID Shared Signals Framework / CAEP.
