# Setup Keycloak standalone local para KeycloakIAMProvider

> **Actualizado 2026-10-14**: el camino recomendado es importar el realm
> versionado `iam_keycloak/realm-ueba-demo.json` (ver `iam_keycloak/README.md`),
> que ya trae client, usuarios, atributos, user profile y el flujo de login con
> OTP condicionado por riesgo. El alta manual de abajo queda como referencia;
> por sí sola no configura la parte UEBA → IAM (`ueba_risk_level`).

Mismo criterio que `iam_mock/`: proceso propio, sin Docker (el repo lo tiene
deprioritizado, ver CLAUDE.md). Instrucciones para Windows.

## 1. Descargar y arrancar

1. Descargar la distribucion standalone (`.zip`) desde el sitio oficial de
   Keycloak (no la imagen de contenedor).
2. Descomprimir, por ejemplo en `C:\keycloak\`.
3. Arrancar en modo dev (autoconfigura HTTP sin cert, admin bootstrap):

   ```
   cd C:\keycloak\bin
   kc.bat start-dev
   ```

4. Consola de admin: `http://localhost:8080` (crear usuario admin en el
   primer arranque si lo pide la consola).

## 2. Crear realm de prueba

En la consola admin, **no usar el realm `master`**: crear uno nuevo, ej.
`ueba-demo`.

## 3. Crear client confidencial (para el client-credentials grant)

Dentro del realm `ueba-demo`:

1. Clients → Create client.
2. Client ID: ej. `scoring-api`. Client authentication: **On** (confidencial).
3. En la pestaña **Capability config**: activar **Service accounts roles**
   (esto habilita el grant `client_credentials`).
4. Guardar. Ir a la pestaña **Credentials** del client → copiar el
   **Client secret** (va a `KEYCLOAK_CLIENT_SECRET`).
5. Ir a la pestaña **Service accounts roles** del client → **Assign role** →
   filtrar por `realm-management` → asignar `manage-users` y `view-users`
   (necesarios para que el service account pueda listar usuarios via Admin
   REST API).

## 4. Crear 2-3 usuarios con atributos custom `role`/`department`

Users → Create new user (crear 2-3, ej. `test-uid`, `analista-1`,
`analista-2`).

Para cada usuario, pestaña **Attributes** (NO la pestaña **Role mapping** --
ver nota abajo):

- Key: `role`, Value: ej. `Analista`
- Key: `department`, Value: ej. `Seguridad`

**Nota importante**: `role`/`department` van como atributos custom del
usuario, no como "roles" nativos de Keycloak (realm roles / client roles,
pestaña Role mapping). Son conceptos distintos: los roles nativos son de
AUTORIZACION (que puede hacer un usuario dentro de Keycloak/sus clients);
`role`/`department` acá son de CARGO/PUESTO (dato de negocio que la API
consulta como enriquecimiento de contexto, igual que con el mock). Ver
`KeycloakIAMProvider` (`api/app/scoring/iam_providers.py`) y CLAUDE.md.

Setear password para cada usuario si se quiere loguear manualmente a
verificar (no es necesario para el flujo de `KeycloakIAMProvider`, que solo
usa el client-credentials grant + Admin REST API, sin login de usuario).

## 5. Variables de entorno para la API

```
IAM_PROVIDER=keycloak
KEYCLOAK_BASE_URL=http://localhost:8080
KEYCLOAK_REALM=ueba-demo
KEYCLOAK_CLIENT_ID=scoring-api
KEYCLOAK_CLIENT_SECRET=<el client secret copiado en el paso 3>
```

Nunca hardcodear `KEYCLOAK_CLIENT_SECRET` ni commitearlo -- mismo criterio
que `SMTP_PASSWORD`/`GEMINI_API_KEY` (`.env`, fuera de git).

## 6. Validar

Con la API levantada con las env vars de arriba:

1. `POST /eventos` con `uid` = uno de los usuarios creados → `role`/
   `department` en la respuesta deben coincidir con los atributos seteados.
2. `uid` sin usuario correspondiente en el realm (o con un atributo faltante)
   → `role`/`department` en `None` (o parcial si falta solo uno).
3. Parar Keycloak (Ctrl+C en la consola de `kc.bat start-dev`) y repetir
   `POST /eventos` → debe seguir devolviendo 200, `role`/`department` en
   `None`, sin bloquear el scoring.
