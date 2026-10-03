# HU-16: patrón adaptador IAMProvider + KeycloakIAMProvider (+ stub Azure AD, eliminado después)

> **Nota 2026-10-03**: este documento es el log de la sesión del 2026-08-31 y se conserva tal cual salvo por esta nota. Dos cosas cambiaron después: (1) el stub `AzureADIAMProvider` (Tarea C) se eliminó en la limpieza ponytail — hoy `IAM_PROVIDER` acepta `mock`, `keycloak` y `none`, y Azure AD solo queda descrito en el docstring de `iam_providers.py`; (2) el default de `IAM_PROVIDER` pasó de `"mock"` a `"none"` y las fallas del provider **sí** se cachean ahora, como `(None, None)` con TTL corto (`IAM_FAIL_CACHE_TTL`, 60 s, `iam_service.py`), separado del TTL de éxitos (1800 s). Ver `CLAUDE.md` (bullets "Extender `IAMProvider`" y "Latencia IAM síncrona").

Fecha: 2026-08-31
Rama: `feature/iam-adapter-keycloak` (creada desde `feature/hu15-iam-b`)
Contexto: HU-15/Eje 3 (b) (ver `docs/general/hu_iam_mock_role_department.md`) dejó enriquecimiento de rol/departamento contra un mock IAM propio (`iam_mock/`), con la resolución de nombre de campo, cache y fail-safe todo mezclado en un único `iam_service.py`. Esta sesión separa eso en patrón adaptador para poder enchufar un IAM real sin reescribir cache/fail-safe, agrega Keycloak como primer proveedor real, y deja un stub de Azure AD como evidencia de extensibilidad para la defensa del PFI.

Antes de arrancar: se reescribieron (rebase local) los 2 commits previos de `feature/hu15-iam-b` que tenían `Co-Authored-By: Claude Sonnet 5` (pedido explícito del autor, sin relación con esta HU). `feature/iam-adapter-keycloak` se creó sobre esa historia ya reescrita — los 3 commits originales siguen vivos (`feature/iam-adapter-keycloak~3` es el tip reescrito), solo cambiaron de nombre de rama. La rama local `feature/hu15-iam-b` se borró. **Pendiente del autor** (bloqueado por credenciales de git en este entorno, sin acceso interactivo a `/dev/tty`):

```
git push --force-with-lease origin feature/iam-adapter-keycloak~3:feature/hu15-iam-b
git push origin --delete feature/hu15-iam-b
```

La primera línea sube la historia reescrita (sin `Co-Authored-By`) a `origin/feature/hu15-iam-b`; la segunda borra esa rama remota (después de la primera, si el objetivo final es que no quede rastro, alcanza con correr solo la segunda línea directamente — la primera es únicamente si se quiere conservar la rama remota pero limpia en vez de borrarla).

## Tarea A — Refactor a patrón adaptador (commit `refactor(iam): patron adaptador IAMProvider...`)

### Hecho

1. **`api/app/scoring/iam_providers.py`** (nuevo): `IAMProvider` (`Protocol`, único método `resolve(uid) -> (role, department)` — cada implementación hace SOLO la llamada cruda, sin cache ni swallow de excepciones). `MockIAMProvider` envuelve el `requests.get(f"{IAM_MOCK_URL}/Users/{uid}")` que antes vivía en `iam_service.py`, sin cambiar el contrato HTTP de `iam_mock/`. `get_iam_provider()`: singleton liviano (mismo criterio que `redis_state.get_redis_client()`, sin lifespan wiring), dispatch por `IAM_PROVIDER` (default `"mock"`; cualquier otro valor no soportado aún → `ValueError`, evita referencias adelantadas a clases que Tarea B/C todavía no definían en ese commit).
2. **`api/app/scoring/iam_service.py`** (reescrito): mantiene `resolver_rol_departamento(uid)` como entry point público, ahora un wrapper delgado — cache Redis sin cambios de lógica (`scoring:iam_cache:{uid}`, `IAM_CACHE_TTL_SECONDS=1800`) + `try/except Exception` alrededor de `get_iam_provider().resolve(uid)` que nunca deja escapar nada.
3. **`hybrid_service.py`**: sin cambios — import y call site (líneas 435-452) idénticos, `resolver_rol_departamento` conserva firma y contrato "nunca levanta". El `try/except` propio que ya tenía ahí se dejó (defense-in-depth, protege contra una futura regresión en `iam_service.py` sin costo real).
4. **Primeros tests automatizados de IAM del repo** (no existía ninguno): `api/tests/test_iam_service.py` (cache hit corta antes de llamar al provider; cache miss llama y cachea; provider que levanta excepción → `(None, None)` sin propagar) y `api/tests/test_iam_providers.py` (mock 200/404, `RequestException` propaga sin swallow, singleton). Sin dependencia nueva — `pytest` + `monkeypatch`, mismo criterio que el resto de `api/tests/`.
5. **CLAUDE.md**: bullet "Mock IAM" reescrito como "Mock IAM + patrón adaptador", reflejando el split de módulos.

### Validado

- `pytest api/tests/test_iam_service.py api/tests/test_iam_providers.py` → 9/9 pasan.
- `pytest api/tests/` completo → 2 fallas preexistentes, sin relación (`test_historial_scores_explicacion.py`, `test_hybrid_service_backdated.py`, ambas por incompatibilidad de versión `httpx`/`starlette.TestClient` — `Client.__init__() got an unexpected keyword argument 'app'` — no tocan `iam_service.py`/`iam_providers.py`, no introducidas por este refactor).
- Sin cambio de comportamiento observable con `IAM_PROVIDER=mock`/sin setear: confirmado por lectura (call site de `hybrid_service.py` intacto) — no se repitió la validación manual end-to-end contra `iam_mock/` corriendo (ya cubierta en `hu_iam_mock_role_department.md`), cubierta en su lugar por los tests nuevos de mock 200/404/excepción.

## Tarea B — KeycloakIAMProvider (commit `feat(iam): KeycloakIAMProvider...`)

### Hecho

1. **`iam_providers.py`**: env vars `KEYCLOAK_BASE_URL` (default `http://localhost:8080`), `KEYCLOAK_REALM`, `KEYCLOAK_CLIENT_ID`, `KEYCLOAK_CLIENT_SECRET` (nunca hardcodeado). `KeycloakIAMProvider.resolve(uid)`: token de servicio (`_get_service_token()`, client-credentials grant contra `/realms/{realm}/protocol/openid-connect/token`) + `GET /admin/realms/{realm}/users?username={uid}&exact=true` con `Authorization: Bearer`. `role`/`department` se leen de `attributes.role`/`attributes.department` (Keycloak los devuelve como lista aunque el atributo sea single-value — desenvueltos), **independientemente uno del otro** (a diferencia del mock, todo-o-nada: un usuario con solo uno de los dos atributos devuelve ese valor y `None` en el faltante).
2. Cache del token de servicio **separado** del cache de rol/departamento (mismo patrón epoch-en-valor de `dedup_service.py`), TTL derivado del `expires_in` real de la respuesta del token endpoint, con margen fijo de refresh (`KEYCLOAK_TOKEN_REFRESH_MARGIN_SEC=30`, sin evidencia empírica propia).
3. **`redis_state.py`**: nuevo `IAM_KEYCLOAK_TOKEN_KEY_PREFIX = "iam_keycloak_token:"`, excluido en `list_uids()` — sin esto, la key del token aparece como uid fantasma y `load_state()` revienta con `WRONGTYPE` (mismo bug ya resuelto para `dedup:`/`agent_key:`/`iam_cache:`).
4. Distinción documentada en el docstring de la clase: `role`/`department` son atributos CUSTOM del usuario, no los "roles" nativos de Keycloak (autorización, concepto distinto).
5. **`docs/general/setup_keycloak_local_iam.md`** (nuevo): pasos completos desde cero — descarga standalone sin Docker, `kc.bat start-dev`, realm de prueba, client confidencial con service account + roles `manage-users`/`view-users`, 2-3 usuarios con atributos custom `role`/`department` en la pestaña Attributes (no Role mapping).
6. **CLAUDE.md**: bullet "Configuración: fija vs. runtime" extendido con las env vars de Keycloak y las constantes nuevas.
7. Tests: unwrap de listas de atributos, usuario no encontrado, atributo parcial faltante, admin API caída (propaga, no swallow — responsabilidad del provider), cache de token (reuso sin refetch + refetch tras expirar con epoch pre-seedeado en el pasado).

### Validado

- `pytest api/tests/test_iam_providers.py` (con las adiciones de Keycloak) → 16/16 pasan, todo con HTTP mockeado (`monkeypatch`), sin Keycloak real corriendo.
- `pytest api/tests/` completo → 21/23 (mismas 2 fallas preexistentes de Tarea A, sin cambios).

### Pendiente

- **Validación en vivo contra un Keycloak real no se corrió en esta sesión** — el autor no tenía una instancia levantada. `docs/general/setup_keycloak_local_iam.md` deja los pasos listos; falta correr el matrix de 3 casos (uid encontrado / uid sin atributo o ausente / Keycloak caído) contra una instancia real antes de dar el proveedor por completamente probado end-to-end.

## Tarea C — Stub AzureADIAMProvider (commit `feat(iam): stub AzureADIAMProvider...`) — eliminado después, ver la nota del título

### Hecho

1. **`iam_providers.py`**: `AzureADIAMProvider.resolve()` levanta `NotImplementedError` siempre — instanciable (no rompe si `IAM_PROVIDER=azure_ad` se setea sin querer), solo `.resolve()` falla. Docstring documenta qué haría falta real (tenant id, client id/secret, grant app-only contra `login.microsoftonline.com`, `GET https://graph.microsoft.com/v1.0/users/{uid}`, campos NATIVOS `jobTitle`/`department` — sin atributos custom ni desenvolver listas, a diferencia de Keycloak). `get_iam_provider()` gana el branch `elif IAM_PROVIDER == "azure_ad"`.
2. **CLAUDE.md**: nueva sección "Extender `IAMProvider`" (secc. "Restricciones y limitaciones conocidas"), contrastando Keycloak (auth real, atributos custom) vs. stub Azure AD (campos nativos) como los dos ejemplos concretos de qué suele diferir entre proveedores.
3. Tests: dispatch a `AzureADIAMProvider` vía `IAM_PROVIDER=azure_ad`, `resolve()` levanta `NotImplementedError`.

### Validado

- `pytest api/tests/test_iam_providers.py` → 18/18 pasan.

### Pendiente

- No implementado de verdad — es evidencia de extensibilidad, explícitamente fuera de alcance de esta entrega. No se probó contra ningún tenant Azure AD real.

## Fuera de alcance de esta sesión (todas las tareas)

- Ningún cambio a `w_iso`/`vida_media_dias`/umbrales/`regla_piso` — IAM sigue sin ser feature de ningún modelo.
- `scripts/run_regression_test.py` no se corrió — no requerido (IAM no toca el pipeline de scoring), confirmado por lectura de que `hybrid_service._mutate` no cambió en ninguna de las 3 tareas.
- `UsuarioResumen`/`GET /usuarios` (listado) sigue sin exponer rol/departamento — ya estaba fuera de alcance desde HU-15/Eje 3 (b), sin cambios en esta sesión.
- Un cuarto proveedor real (Okta, Google Workspace, etc.) — el patrón adaptador ya lo soporta agregando una clase + un branch de dispatch, pero no se pidió para esta entrega.
