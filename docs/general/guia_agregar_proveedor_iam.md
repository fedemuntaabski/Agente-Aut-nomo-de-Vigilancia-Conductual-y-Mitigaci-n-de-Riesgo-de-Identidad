# Cómo agregar un proveedor de IAM

## Desde el dashboard (sin tocar código)
`/umbrales` → "Proveedores de IAM" → **Agregar proveedor**.

1. **En el servidor**, definir el secreto como variable de entorno con prefijo `KEYCLOAK_` o `ENTRA_` y reiniciar la API. En la EC2: `/etc/scoring/keycloak.env` (leer con `terraform output comando_sesion` + `sudo cat`).
2. **En el panel**, cargar el item. El secreto nunca se escribe en el panel: se indica el *nombre* de la variable (`secret_env`).
3. **Probar conexión**, luego **Guardar**. Rige desde el próximo evento (hot-reload del proceso que recibe el PUT).

| Tipo | Campos | `secret_env` ejemplo |
|---|---|---|
| `keycloak` | `base_url`, `realm`, `client_id` | `KEYCLOAK_SOCIO_CLIENT_SECRET` |
| `entra` | `tenant`, `client_id` | `ENTRA_ACME_CLIENT_SECRET` |
| `mock` | — | — |

Con la lista vacía rige `IAM_PROVIDER` del entorno, y el panel muestra esos proveedores como "desplegado en el servidor" (la EC2 arranca con `IAM_PROVIDER=keycloak`). El primero de la lista que conoce al uid gana; máximo 5.

## Qué cambia entre proveedores
Lo estándar es el token (OAuth2 client-credentials). El resto es propietario, por eso no existe un provider "genérico":

| | Keycloak | Entra ID (Graph) |
|---|---|---|
| Token | `/realms/{realm}/protocol/openid-connect/token` | `login.microsoftonline.com/{tenant}/oauth2/v2.0/token`, scope `graph.microsoft.com/.default` |
| role / department | atributos custom (`attributes.role`, listas) | campos nativos `jobTitle`, `department` |
| Escribir el nivel | atributo `ueba_risk_level` (PUT del usuario completo) | `onPremisesExtensionAttributes.extensionAttribute1` (PATCH) |
| Cerrar sesiones | `POST /users/{id}/logout` | `POST /users/{id}/revokeSignInSessions` |
| Estado | validado en vivo (local y EC2) | **implementado, sin validar** (sin tenant) |

Entra necesita permisos de aplicación (`User.Read.All`, `User.ReadWrite.All`, `User.RevokeSessions.All`) con consentimiento de administrador.

## Desde código (un tipo nuevo, p. ej. Okta)
1. `api/app/scoring/iam_providers.py`: clase con `resolve(uid) -> (role, department)` y `aplicar_riesgo(uid, nivel, revocar_sesiones) -> bool`. Hace solo la llamada cruda y levanta ante falla (el cache y el fail-safe están en `iam_service.py`).
2. Misma archivo: una línea en `PROVEEDORES` (tipo → factory desde el item), y la rama de sondeo en `probar_proveedores`.
3. `config_store.py`: el tipo en `IAM_TIPOS`, su validación en `_validate_iam` y el prefijo de `secret_env` en `_IAM_SECRET_ENV_RE`.
4. Si usa campos nuevos: `IAMProveedorItem` (schemas), `IAMProveedorSchema` y el form (`IamProvidersForm.tsx`).
5. Tests con `requests` mockeado (ver `api/tests/test_iam_providers.py`).

Límites vigentes: sin afinidad uid→proveedor; el cache de rol/departamento dura 30 min; la config guardada en Redis la comparten la API local y la de AWS; la Admin API es propietaria (OpenID SSF/CAEP sería el estándar, no implementado).
