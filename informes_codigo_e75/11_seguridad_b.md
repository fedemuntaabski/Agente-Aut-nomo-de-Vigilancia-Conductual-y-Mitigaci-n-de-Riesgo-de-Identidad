# E75 / 11: seguridad, paquete B (D2)

Rama documentación de trabajo previa (no incluida), creada desde documentación de trabajo previa (no incluida). Implementa el paquete B de `02_seguridad.md` (C2). Fecha: 2026-10-09.

Reglas respetadas:

- Nada con efecto real: ni AWS/SSM/Terraform, ni Upstash/Supabase, ni correos, ni Gemini, ni `manage_agent_key.py` contra un Redis real, ni `icacls` real.
- Tests y corridas con FakeRedis y el entorno aislado: `SCORING_FAKE_REDIS=1`, `REDIS_URL=redis://127.0.0.1:1/0`, `IAM_PROVIDER=none`, `SCORING_DISABLE_SCHEDULER=1`, y vacías las variables `SUPABASE_*`, `UPSTASH_*`, `SCORING_*_KEY`, passwords, `SMTP_*` y `GEMINI_API_KEY`.
- `main.py` y el agente cargan el `.env` raíz con `load_dotenv()` sin `override`, así que las variables ya definidas en el proceso (aunque estén vacías) ganan. `/health` lo confirmó: `redis_modo=fake`, `postgres_configurado=false`.
- No se copió ningún secreto. Las keys y passwords de las demos son ficticias y solo vivieron en el entorno del proceso.

## Commits

| Hash | Contenido |
|---|---|
| `a61547f` | Agente: solo https fuera de loopback; sin fallback a la admin key; `--allow-admin-key` |
| `b234d78` | Token de sesión opaco del dashboard, `POST /auth/logout`, frontend sin `VITE_SCORING_ADMIN_KEY` |
| `d5844e7` | Key de agente atada a `agent_id` y `uids`; `manage_agent_key.py alta --uid`; README del agente |
| `03273da` | Revisión: la auditoría RF-17 registra el rol del token; README e `infra/README.md` sin la variable eliminada |
| `0fb1054` | Revisión: `DEMO.md` y `README.md` arrancan el agente con key propia o `--allow-admin-key` |
| `37e21d2` | Guía del proyecto: decisiones de auth actualizadas |

## 1. Cambios por punto

### 1.1 Agente: solo HTTPS fuera de loopback

- `agent/api_client.py:51-66`: `LOOPBACK_HOSTS`, `es_url_loopback()` y `exigir_https_fuera_de_loopback()`. Rechaza cualquier esquema que no sea `https` salvo que el host sea `127.0.0.1`, `::1` o `localhost`, con un mensaje que lo explica.
- Se llama desde `ScoringClient.__post_init__` (`api_client.py:87`), lo que cubre también a `simulator.py` y `simulate_day_pass.py`. También desde `AgentConfig.validate_api()` (`agent/config.py:233`), que corre al final de `validate()` (`:297`), así que el error aparece al arrancar y no en el primer POST.
- `--revert` no pasa por `validate_api` (usa `validate_scope`): restaurar la ACL no necesita API ni key.

### 1.2 Agente: sin fallback a la admin key

- `agent/config.py:190-192`: `api_key` sale solo de `SCORING_AGENT_KEY`. Se agrega `allow_admin_key: bool = False`.
- `validate_api()` (`config.py:233-250`):
  - sin key y sin el flag → `ValueError` "Falta SCORING_AGENT_KEY: darla de alta con manage_agent_key.py alta <agent_id> --uid <uid>…";
  - `--allow-admin-key` con una URL que no es loopback → error.
- `agent/main.py:94` agrega el flag `--allow-admin-key`, y `:141` toma `SCORING_ADMIN_KEY` solo cuando el flag está presente. Si hay key de agente, gana.
- Los scripts que imprimen el comando del agente (`caso_app_no_monitoreada.py`, `caso_bajo_riesgo.py`, `caso_conexion_red.py`, `catalogo_acciones.py`) ahora agregan `--allow-admin-key`. Lo mismo `DEMO.md` y `README.md` (commit `0fb1054`).
- `ensayo_demo_pep.py` corre in-process y no usa el agente, así que no lo afecta.

### 1.3 Token de sesión opaco del dashboard (C2 §3, opción a)

API (`api/app/scoring/auth.py`):

- `crear_sesion(role)` (`:107`) genera `secrets.token_urlsafe(32)` y guarda `scoring:session:{sha256(token)}` → `{role, expira_epoch}`.
  - La vigencia es de 8 h (`SESION_TTL_SECONDS`, `:100`).
  - El vencimiento va como epoch en el valor, porque `_InMemoryRedis` no soporta `expire`.
  - En Redis solo queda el hash, nunca el token.
- `_rol_de_sesion()` (`:121`) devuelve el rol si el token está vigente. Si venció, borra la entrada y devuelve `None`.
- `cerrar_sesion()` (`:135`) borra la entrada.
- `require_api_key` (`:155`) acepta la key fija o un token de cualquier rol.
- `require_admin_key` (`:239`) acepta la key fija o un token de rol `admin`. Un token de operador recibe 403.
- `authenticate()` devuelve solo el rol.

API (`routes.py`, `schemas.py`, `redis_state.py`):

- `routes.py:748`: `LoginOut.api_key` es ahora el token. `schemas.py` lo declara `str`, no nullable.
- `routes.py:752`: `POST /auth/logout` responde siempre 204. Borrar un token inexistente o una key fija no tiene efecto.
- `redis_state.py:335,358`: `SESSION_KEY_PREFIX = "session:"`, que `list_uids()` excluye.
- `routes.py:138` (revisión, commit `03273da`): `_actor_desde_key` antepone `sesion-<rol>-` al hash FNV cuando la key es un token. Sin este cambio, la fila de auditoría RF-17 cambiaba de hash en cada login y ya no indicaba el tier.

Frontend:

- `lib/dashboardAuth.ts` ya no tiene `ENV_FALLBACK`, y `vite-env.d.ts` ya no declara `VITE_SCORING_ADMIN_KEY`.
- `.env.example` y `.env.aws` ya no tienen esa variable.
- `api/client.ts` agrega `logout()`, que llama a `POST /auth/logout` y tolera errores. `App.tsx` lo llama al cerrar sesión, antes de `clearDashboardKey()`.
- `infra/deploy/desplegar_frontend.ps1` conserva el chequeo de que la clave de un `frontend/.env` local viejo no aparezca en `dist/`. Ya no hace falta, pero sigue sirviendo como defensa.

### 1.4 Validación cruzada key ↔ agent_id/uid (C2 §2)

- `auth.py:160` `require_agent_key` devuelve la entrada de la key, o `None` si la request pasó por la admin key o por el fail-open.
- `auth.py:196` `autorizar_agente(entrada, uid, agent_id)` responde 403 en cuatro casos:
  - la key es vieja y no tiene `uids`. El mensaje es explícito: "Agent key dada de alta sin uids: volver a dar de alta con manage_agent_key.py alta <agent_id> --uid <uid>". No hay aceptación silenciosa;
  - `params.agent_id` es ajeno o falta;
  - el `uid` no está en la lista de la key;
  - con `entrada=None` no restringe nada (admin o fail-open).

  Cada rechazo se registra en el log con el `agent_id` de la key y el `uid` pedido.
- `routes.py:200` hace la validación en `post_evento` **antes** del dedup, para que un evento ajeno no reciba la respuesta cacheada de otro.
- `routes.py:288`: `confirmar_accion` exige que el `uid` esté entre los de la key.
- `scripts/manage_agent_key.py:137` agrega `alta --uid` (obligatorio y repetible) y guarda `uids` en la entrada. `main(argv)` se puede testear.
- `agent/README.md` §"Rechazos y circuit breaker": un 403 cuenta como error de autenticación, igual que un 401, y abre el breaker a los 3. Un 403 persistente suele ser un `--uid` o `--agent-id` distinto del que se usó en el alta.

### 1.5 Lo que no se hizo, a propósito

- mTLS, HSTS y CSP: van en D7, con Caddy.
- Cambios en Terraform y `user_data`.

## 2. Revisión punto por punto contra el prompt D2

| Requisito | Estado | Evidencia |
|---|---|---|
| http rechazado fuera de loopback, con mensaje claro | OK | `test_config_api.py::test_http_fuera_de_loopback_rechazado` (3 URLs, `AgentConfig` y `ScoringClient`) |
| Sin fallback a la admin key; error al arrancar; `--allow-admin-key` solo en loopback | OK | 6 tests en `test_config_api.py`. Comprobado también en vivo (§4.3) |
| Login devuelve un token y no la key | OK | `test_sesion_dashboard.py::test_login_devuelve_token_y_no_la_key`, `test_auth_login.py` |
| Token vencido → 401 (y se borra) | OK | `test_token_vencido_da_401_y_se_borra` |
| Operador en un endpoint de admin → 403 | OK | `test_token_operador_da_403_en_el_tier_admin` |
| Logout invalida | OK | `test_logout_invalida_el_token` |
| La key fija sigue sirviendo a los scripts | OK | `test_key_fija_sigue_funcionando_para_scripts` |
| `list_uids` excluye `session:` | OK | `test_list_uids_no_lista_sesiones` |
| Frontend sin `VITE_SCORING_ADMIN_KEY` y con logout | OK | grep sin resultados en `frontend/`; `App.tsx` |
| `require_agent_key` devuelve la entrada; validación antes del dedup | OK | `test_require_agent_key.py` (7 tests nuevos) |
| 403 por agent_id ajeno, uid ajeno y confirmación ajena | OK | `test_auth_agente.py` (6 tests nuevos) |
| Key vieja sin uids → 403 "volver a dar de alta con --uid" | OK | `test_*_key_vieja_sin_uids_da_403` (evento, confirmación y unitario) |
| Tests de `manage_agent_key.py` con FakeRedis | OK | `test_manage_agent_key.py` (3): hash y uids que la API resuelve, revocación que da 401, alta sin `--uid` que falla. `get_redis` y `_log_historial` se reemplazan, y `load_dotenv` se neutraliza al importar |
| README del agente: 403 abre el breaker | OK | `agent/README.md:17-27` |

Hallazgos de la revisión, ya corregidos:

1. La auditoría RF-17 perdía el tier del actor (corregido en `03273da`).
2. `README.md` e `infra/README.md` seguían documentando `VITE_SCORING_ADMIN_KEY` (corregido en `03273da`).
3. `DEMO.md` y `README.md` arrancaban el agente sin key ni flag: con D2, ese comando aborta (corregido en `0fb1054`).

## 3. Tests nuevos

| Archivo | Tests | Qué cubre |
|---|---|---|
| `api/tests/test_sesion_dashboard.py` (nuevo) | 9 (10 casos) | Token ≠ key, admin y operador por tier, vencido, logout, key fija, token inventado, `list_uids`, actor de auditoría |
| `api/tests/test_manage_agent_key.py` (nuevo) | 3 | Alta (hash, uids, resolución en la API, historial), revocación y alta sin `--uid` |
| `api/tests/test_require_agent_key.py` | +7 (8 casos) | Valor de retorno y `autorizar_agente` |
| `api/tests/test_auth_agente.py` | +6 (7 casos) | 403 de punta a punta por HTTP (eventos y confirmaciones) |
| `api/tests/test_auth_login.py` | 1 adaptado | El login ya no devuelve la key |
| `agent/tests/test_config_api.py` (nuevo) | 8 (13 casos) | https y loopback, falta de key, `--allow-admin-key` |

`test_config_api.py` no se agregó al job del agente en el CI, porque ese job solo corre tests verificados en Linux. Es candidato a sumarse.

## 4. Validación

### 4.1 Suites

| Comando | Resultado |
|---|---|
| `cd api && python -m pytest tests -q -p no:cacheprovider`, con artefactos (`SCORING_REPO_ROOT` = repo principal) | **248 passed**, 0 failed, exit 0 |
| Suite API como en el CI: `python -m pytest api/tests` con los 4 `--ignore` de `ci.yml`, sin `SCORING_REPO_ROOT` | **226 passed, 13 skipped**, 0 failed |
| `python -m pytest agent/tests -q` | **99 passed**, exit 0 |
| `npm run lint` (frontend) | exit 0, sin hallazgos |
| `npm run build` (frontend) | exit 0. Solo la advertencia de siempre por un chunk de más de 500 kB (recharts) |

Nota sobre el entorno: con `SMTP_PORT` vacío, 4 tests de `test_notificaciones_smtp.py` fallan por `int("")`. Es un artefacto del aislamiento, no de D2: el test no fija `SMTP_PORT`. Se corrió con `SMTP_PORT=587`, que es inocuo porque el SMTP del test es falso.

`scripts/run_regression_test.py` no corre en el worktree: le falta `reports/score_hibrido/ejemplos_decaimiento.csv`, que no está versionado. D2 no toca `hybrid_service`, `isoforest_service` ni `lstm_service`, así que no es el gate de este cambio.

### 4.2 Demos

**`scripts/ensayo_demo_pep.py`** (in-process, FakeRedis, con artefactos): exit 0. Da la misma curva de siempre:

- primer `alto` en el evento 15;
- primer `critico` en el 44 (con el país simulado RU);
- 46 eventos;
- cierre: "El guion cierra el ciclo PDP->PEP".

En esta rama el script ya fija `SCORING_DISABLE_TIME_WINDOW=1` con `setdefault`, así que no hizo falta pasarlo.

**`scripts/demo_exfil.py` con el agente real**, todo local:

- API: `uvicorn --app-dir api` en `127.0.0.1:8766`, con FakeRedis, sin Postgres y con una admin key ficticia.
- Agente: `--dry-run-enforcement --allow-admin-key --hora-simulada 11`.
- `AGENT_DEMO_ROOT` apuntaba a una carpeta temporal, así que no se tocó `C:\PFI_DEMO` ni su `event_buffer.jsonl`.
- `demo_exfil.py` no ejecuta `icacls` ni enforcement: solo escribe archivos en la carpeta vigilada.
- Antes se revisó que con `--dry-run-enforcement` el agente solo registra en el log lo que haría.

Resultado:

- **Primera corrida:** el agente autenticó, pero la API rechazó los 306 eventos con **422**: la hora simulada (11 h) cae fuera de la ventana temporal de `EventoIn`. Es el problema conocido que arregla D5, no D2.
- **Segunda corrida**, con `SCORING_DISABLE_TIME_WINDOW=1` **solo en el proceso de la API local**: 227 POST, todos 200 (eventos y confirmaciones), y ningún 401 ni 403.
  - Secuencia: `medio` → `alto` → `critico` (score 92.4, `terminar_y_denegar`) al activar la VPN.
  - Enforcement solo en dry-run.
  - Limpieza verificada por el propio reporte: reset, `notif_niveles` y ACL sin DENY.

  El reporte automático que el script escribe en documentación de trabajo previa (no incluida) se borró: no se versiona.

### 4.3 Comprobaciones en vivo contra la API local

Las passwords y keys fueron ficticias, solo en el proceso:

| Prueba | HTTP |
|---|---|
| Login admin: token de 43 caracteres, distinto de la key | 200 |
| `GET /usuarios` con token admin / token operador | 200 / 200 |
| `PUT /config/aprendizaje` con token operador / token admin | **403** / 200 |
| `POST /auth/logout`, y después `GET /usuarios` con ese token | 204, después **401** |
| `GET /usuarios` con la key fija de dashboard (scripts) | 200 |
| Agente sin `SCORING_AGENT_KEY` ni flag | Aborta: "Falta SCORING_AGENT_KEY: darla de alta con …" |
| Agente con `--api-url http://10.0.0.5:8766 --allow-admin-key` | Aborta: "fuera de loopback … solo se acepta https://" |

## 5. Pasos manuales para la sesión en vivo

Todos tienen efecto real, así que van con tu autorización. Primero apagá la API local, porque comparte Upstash y Supabase con la EC2.

1. **Volver a dar de alta las agent keys con `--uid`, contra Upstash.** Las keys actuales no tienen `uids` y desde este cambio reciben 403.
   ```powershell
   python scripts/manage_agent_key.py revocar <agent_id>
   python scripts/manage_agent_key.py alta <agent_id> --uid demo-pfi --label demo
   ```
   - `<agent_id>` tiene que ser el que manda el agente: por defecto `<host>-<usuario>` (`default_agent_id()`), o el que pases con `--agent-id`.
   - Repetí `--uid` por cada usuario vigilado con esa key.
   - Anotá la key, que se muestra una sola vez.
2. **Desplegar la API** con el código de esta rama, por el camino habitual de la EC2. No requiere `terraform apply` ni variables nuevas en SSM. La EC2 ya tiene `SCORING_STRICT_AUTH=1` y las dos keys fijas.
3. **Cargar `ADMIN_PASSWORD` y `OPERADOR_PASSWORD` reales en SSM.** Según C2 siguen en el placeholder, y sin ellas no hay login. Después, reiniciar la unit para que `fetch-secrets.sh` las tome.
4. **Desplegar el frontend:** `.\infra\deploy\desplegar_frontend.ps1`. El build `--mode aws` ya no lleva ninguna key.
5. **Probar el login** en `https://<host>`:
   - como admin: un `PUT` de umbrales da 200;
   - como operador: la página queda en solo lectura, y un `PUT` directo con su token da 403;
   - en devtools, `sessionStorage['ueba-dashboard-key']` tiene que ser un token de 43 caracteres, distinto de la admin key;
   - "Cerrar sesión" y reusar el token con curl tiene que dar 401.
6. **Agente contra la EC2:**
   ```powershell
   $env:SCORING_AGENT_KEY = '<key nueva>'
   Remove-Item Env:SCORING_ADMIN_KEY -ErrorAction SilentlyContinue
   python -m agent.main --uid demo-pfi --country AR --hora-simulada 11 --api-url https://<host>/api
   ```
   Después `python scripts/demo_exfil.py`. En el log no tiene que aparecer `Circuit breaker ABIERTO`.
7. **Rechazos (checklist C2 §6, filas "Después de B"):**
   - `POST /api/eventos` con la key nueva y `"uid":"otro"` → 403;
   - con `"params":{"agent_id":"otro"}` → 403;
   - `POST /api/usuarios/otro/confirmar-accion` con la key de agente → 403;
   - `python -m agent.main --api-url http://<host>/api` → aborta antes de enviar nada.
8. **Cierre:** como siempre (`--revert`, reset con la admin key desde tu consola, `apagar.ps1`).

## 6. Texto propuesto para la tesis

### RF-02 (envío autenticado de eventos del agente a la API)

> **Implementado.** Cada agente se autentica con una clave propia (`X-API-Key`). La API guarda solo el hash SHA-256 de la clave, en Redis, junto con el `agent_id` y la lista de usuarios (`uids`) que ese agente puede reportar. Se da de alta y se revoca con `scripts/manage_agent_key.py`, y cada alta o revocación queda registrada en una tabla append-only.
>
> La API rechaza con 403 un evento cuyo `agent_id` o `uid` no corresponde a la clave, y una confirmación de acción para un usuario ajeno. Este control corre antes de la deduplicación.
>
> Fuera de la red local, el agente solo acepta URLs `https://` y verifica el certificado del servidor. Ya no usa la clave de administración como respaldo.
>
> Un 401 o 403 abre un circuit breaker, y los eventos se guardan en un buffer local con TTL hasta que el servicio responde.

### RNF-03 (autenticación del panel)

> **Implementado.** El panel se autentica con usuario y contraseña. Las contraseñas son obligatorias: se rechazan los valores de ejemplo y los placeholders.
>
> El login devuelve un token de sesión opaco y aleatorio de 256 bits. En Redis solo se guarda su hash, con el rol y el vencimiento (8 horas). El token se invalida al cerrar sesión. El rol operador no puede usar endpoints de administración (403).
>
> Las claves fijas de los niveles de acceso no salen del servidor: no viajan al navegador ni se incluyen en el bundle del frontend. Quedan para las herramientas de línea de comandos del administrador.
>
> Limitación: el token vive en `sessionStorage`, así que un XSS podría leerlo mientras dure la sesión. La CSP que lo mitiga se agrega en el proxy (Caddy).

### Objetivo 7 reformulado

Texto original: "…cifrado en tránsito y autenticación mutua entre el agente y la API".

Propuesta:

> Proteger las credenciales del sistema y el canal entre sus componentes mediante cifrado en tránsito (TLS con certificado verificado), autenticación del agente con una credencial individual ligada a su identidad y a los usuarios que monitorea, y sesiones del panel revocables que no expongan claves de administración al navegador. La autenticación mutua a nivel TLS (mTLS) queda diseñada como extensión.

Si se llega a implementar mTLS (paquete C), se mantiene el texto original.

### Sección de seguridad (resumen para el capítulo)

> **Canal.** TLS de punta a punta con certificado de Let's Encrypt en Caddy. La redirección 308 lleva de http a https, y la API escucha solo en loopback detrás del proxy. El agente se niega a usar `http://` fuera de loopback, de modo que la credencial no puede viajar en claro ni una vez. TLS con verificación del certificado del servidor también protege la integridad de las decisiones del PDP (nivel y acción) en el camino, así que no hace falta firmar cada respuesta.
>
> **Identidad del agente.** Cada agente tiene una credencial individual y revocable, guardada solo como hash y ligada a un `agent_id` y a sus usuarios. Una clave robada no sirve para reportar eventos ni confirmar acciones de otro usuario u otro agente.
>
> **Panel.** El panel usa sesiones con token opaco, vencimiento y cierre explícito, y respeta la separación de roles. La clave maestra no llega a ningún navegador.
>
> **Secretos de producción.** Los secretos viven en SSM Parameter Store (SecureString). La instancia los lee con su rol, con IMDSv2 obligatorio.
>
> **Limitaciones declaradas.** El agente se autentica con un secreto compartido individual, no con un certificado de cliente. El mTLS con Caddy en un subdominio y una CA propia queda diseñado (C2 §5). Tampoco hay CSP ni HSTS todavía. La clave de administración sigue siendo un bypass del nivel agente, pensado para los scripts del administrador.

### Qué cierra y qué queda abierto del reclamo del profesor

| Hueco | Estado después de B |
|---|---|
| 1. Clave de administrador expuesta en el navegador | **Cerrado.** El login entrega un token de sesión con vencimiento y logout. La admin key no sale del servidor ni entra al bundle. El agente tampoco la usa como respaldo |
| 2a. Autenticación del agente | **Cerrado a nivel aplicación.** La credencial es individual, está ligada a `agent_id` y `uids`, es revocable y se rechaza fuera de https |
| 2b. Autenticación **mutua** a nivel TLS (mTLS) | **Abierto.** Diseñado (C2 §5) y pendiente para el paquete C/D7 |
| 2c. Firma de las respuestas del PDP | **No se implementa, con justificación:** TLS verificado ya garantiza autenticidad e integridad en tránsito |
| Higiene (fuera del código) | **Abierto hasta la sesión en vivo:** rotar la App Password de Gmail y sacarla de HEAD, cargar las passwords reales en SSM, confirmar que la Gemini key vieja está revocada |

## 7. Bloqueos y pendientes

- **Re-alta de keys en Upstash (efecto real):** queda para la sesión en vivo, §5, paso 1. Hasta que se haga, el agente que corre contra la EC2 recibe 403 con la key actual.
  - Opciones:
    - (a) re-alta antes de desplegar;
    - (b) aceptar transitoriamente keys sin `uids`.
  - Recomendación: (a). El prompt pide explícitamente no aceptarlas en silencio.
- **Fail-open del nivel admin:** sin `SCORING_ADMIN_KEY` (solo en desarrollo, fuera de `STRICT_AUTH`), un token de operador también pasa los endpoints de admin, porque el nivel está abierto. En la EC2 no aplica (`STRICT_AUTH=1` con las keys cargadas). Se deja así, por coherencia con el fail-open ya documentado.
- **Tokens que se acumulan:** un token que nunca se vuelve a usar ni se cierra queda en Redis, unos bytes por login, porque `_InMemoryRedis` no tiene `expire`. Está marcado como limitación conocida en `crear_sesion`. Si molesta, se puede pasar a `SET ex=` con Redis real.
- **422 de la ventana temporal con `--hora-simulada`:** lo resuelve D5. Para validar D2, la API local se corrió con `SCORING_DISABLE_TIME_WINDOW=1`.
