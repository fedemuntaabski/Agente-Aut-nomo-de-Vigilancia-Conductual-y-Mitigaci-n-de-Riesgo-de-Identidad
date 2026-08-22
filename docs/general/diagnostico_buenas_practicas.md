# Diagnóstico de buenas prácticas — `agent/`, `api/`, `frontend/`

Fecha: 2026-08-21. Auditoría read-only, sin cambios aplicados. Alcance: `agent/` (PEP), `api/` (PDP), `frontend/` (dashboard). Fuera de alcance: `documentacion/`, `.tex`, `demo_50/`, Docker, lógica de scoring (w_iso/umbrales/regla_piso/IsoForest/LSTM) — hallazgos que tocan esos temas se documentan como estado, no como propuesta de cambio.

## Resumen ejecutivo

| Carpeta | Alta | Media | Baja |
|---|---|---|---|
| agent/ | 5 | 3 | 4 |
| api/ | 1 | 4 | resto |
| frontend/ | 1 | 5 | 6 |

Hallazgos alta prioridad, cross-cutting:
- **`agent/` sostiene la credencial admin completa** (`SCORING_AGENT_KEY` nunca se implementó del lado API, agente cae siempre a `SCORING_ADMIN_KEY`) — host comprometido = control admin total sobre `/eventos` y `/reset` de cualquier uid.
- **`agent/main.py --api-key` en línea de comando** — key visible a cualquier proceso local vía `tasklist`/Process Explorer.
- **DEMO_ROOT check solo en startup, no en tiempo de uso** — reparse point/junction post-arranque puede sacar `icacls` fuera de scope declarado.
- **`agent/main.py --revert` retorna exit 0 aunque el revert de ACL falle** — bug confirmado, cadena completa abajo.
- **Cero tests en `agent/`** — módulo que ejecuta `icacls`/terminación de procesos reales sin ninguna cobertura.
- **`api/.env` con credenciales reales** (SMTP Gmail App Password + Gemini key) en disco, no trackeado por git pero a un `git add -f` de leak.
- **`VITE_SCORING_ADMIN_KEY` horneado en bundle Vite** si se setea en build — visible en devtools (riesgo de misconfiguración de deploy, ya documentado por los devs).

---

## `agent/` (Policy Enforcement Point)

### Seguridad

1. **`agent/config.py:28,102-104` — `SCORING_AGENT_KEY` no existe del lado API.** `api/app/scoring/auth.py` solo reconoce `SCORING_API_KEY` (dashboard) y `SCORING_ADMIN_KEY` (admin). El agente siempre termina autenticando con el key admin completo — mismo nivel que puede resetear cualquier uid. Ya listado como fuera de alcance en `agent/main.py:21`. **[alta]** — Fix propuesto: implementar tier de key propio del agente en `auth.py` con scope limitado a `POST /eventos`, o documentar explícitamente que no hay aislamiento de privilegio agente/admin.

2. **`agent/main.py:83-84` — key admin pasado como argumento CLI `--api-key`.** Visible en línea de comando a cualquier proceso/usuario local (confirmado uso real en `docs/agente/hallazgos_agente_1.md:41`). **[alta]** — Fix propuesto: eliminar el flag CLI, forzar solo `.env`/variable de entorno de proceso.

3. **`agent/config.py:17` — `.env` cargado en cleartext sin chequeo de permisos de archivo.** Aceptable para demo, pero es el mismo key admin. **[media]**

4. **`agent/enforcement.py:384-408` (`_deny_path`) y `178-198` (`revert`) — TOCTOU en scope DEMO_ROOT.** `AgentConfig.validate()` (`config.py:141-145`) chequea `protected_path` contra `DEMO_ROOT` solo al arrancar. `_deny_path`/`revert` corren `icacls` sobre el `Path` crudo sin re-resolver. Un junction/reparse point creado después del arranque (usuario local, sin admin) puede redirigir `icacls` fuera de `DEMO_ROOT`. **[alta]** — Fix propuesto: re-resolver y re-validar `protected_path` contra `DEMO_ROOT` inmediatamente antes de cada llamada a `icacls`.

5. **`agent/config.py:147-161` (`validate`) — `watch_dirs` nunca se valida contra DEMO_ROOT** (solo `is_dir()`), a diferencia de `protected_path`. `--watch-dir`/`AGENT_WATCH_DIRS` puede apuntar a cualquier carpeta del disco, filtrando nombres de archivo de ahí a la API. **[media]** — Fix propuesto: aplicar el mismo bound-check que `protected_path`.

6. **`agent/enforcement.py:145-158`/`241`/`282` — matching de proceso por substring de línea de comando**, sin anchor/regex en `--process-marker`/`--app-marker` (`main.py:90-95`). Riesgo de terminar procesos legítimos con marker mal elegido. **[baja]** — diseño aceptado documentado en `enforcement.py:26-28`.

7. **`agent/api_client.py:32-33` — key solo en memoria (header de `requests.Session`), nunca logueado.** Buena práctica, sin hallazgo. [informational]

### Calidad

8. **`agent/main.py:243-253` (`--revert`) — bug confirmado: exit code siempre 0.** Cadena: `Enforcer.revert()` (`enforcement.py:187-192`) atrapa `CalledProcessError`/`TimeoutExpired`/`OSError` de `icacls /remove:d`, loguea con `logger.error`, retorna `[]` — sin flag de fallo. `main.py:245-253` no branchea sobre lista vacía: sigue con `resume_suspended_processes()`, borra los archivos override, loguea INFO, `return 0` incondicional. No existe camino para exit code no-cero en esta rama. **[alta]** — Fix propuesto: que `Enforcer.revert()` retorne o levante indicación explícita de fallo, y que `main.py` mapee eso a exit code ≠0.

9. **`agent/main.py:145-149` (`_estado_confirmacion`) — no distingue "ya aplicado" (no-op idempotente) de "falló realmente"**, reporta ambos como `estado="fallido"` a `/confirmar-accion`. Corrompe el registro de auditoría consumido por API/dashboard. **[media]** — Fix propuesto: distinguir explícitamente ambos casos, o exponer un tercer estado (`"ya_aplicado"`).

10. **`agent/enforcement.py:93-99` y `agent/collectors.py:65-71` — `_normalized_account_name` duplicado verbatim** en dos módulos. **[baja]**

11. **Duplicación de patrón de filtrado de procesos en 5 lugares**: `enforcement.py:222-262` (`_terminate_marked_processes`), `enforcement.py:264-316` (`_suspend_marked_processes`), `collectors.py:351-375` (`NetworkCollector._matched_pids`), `collectors.py:229-246`/`294-307` (`ProcessCollector`/`AppAccessCollector`). Mismo workaround de `psutil.process_iter()` explicado en 3 comentarios copy-paste distintos. **[media]** — Fix propuesto: extraer helper compartido de iteración/filtro de procesos.

12. **`agent/collectors.py` (576 líneas, archivo más grande de `agent/`) mezcla 4 responsabilidades**: 4 collectors, `EventFactory`, simulación de tiempo demo, simulación de país/isLocalIP demo (~140 líneas). **[baja]**

13. **`agent/main.py:189-224` (`run`) combina setup, loop de polling y shutdown en una función**, sin unidades testeables por separado. **[baja]**

14. **Cero archivos de test en `agent/`.** Ningún módulo (`collectors.py`, `enforcement.py`, `config.py`, `api_client.py`, `main.py`) tiene cobertura — incluye lógica security-relevant como el bound-check de DEMO_ROOT y el bug de exit code de `--revert`. **[alta]** — Fix propuesto: al menos tests unitarios sobre `Enforcer.revert`/`_deny_path` y `AgentConfig.validate`.

### Mantenibilidad

15. **`agent/enforcement.py:1-17`, `main.py:173-177` — acoplamiento a contrato API sin validación de schema.** Los 6 `accion_id` están hardcodeados como espejo manual de `ACCION_ID` en `hybrid_service.py` (comentario lo declara explícito). `main.py` lee `verdict.get(...)` como dict crudo, sin pydantic ni chequeo de forma del lado agente. Confirmado que los nombres de campo coinciden hoy con `EventoScoreOut` (`schemas.py:64-70`) — sin drift actual, pero sin contrato compartido que lo garantice a futuro. **[media]** — Fix propuesto: modelo pydantic/dataclass compartido o generado, o al menos test de regresión que falle si el shape cambia.

16. **`agent/config.py:19,25,73` — mezcla de config externalizada y hardcodeada.** `DEMO_ROOT = Path("C:/PFI_DEMO")` (línea 19) sin override por env/CLI — y es justo el valor que gatilla el chequeo de seguridad de scope. `DEFAULT_API_URL`/`DEFAULT_MAX_EVENTS_PER_MINUTE` solo overrideables por CLI, no env. **[baja]**

17. Docstrings de `main.py:1-26`, `enforcement.py:19-39`, `collectors.py:1-35` son fuertes y documentan explícitamente varias limitaciones de alcance (sin persistencia como servicio Windows, sin retry/backoff, sin mTLS, sin tier de key propio, Windows-only) — trade-offs conscientes, no blind spots. El bug de `--revert` y el gap de tier de key no están en esa lista explícita, por lo que sí leen como no intencionales. [informational — fortaleza]

18. Estructura de `agent/` (5 módulos, una responsabilidad por archivo) es limpia y consistente, aparte de la nota de cohesión de `collectors.py`. `requirements.txt` mínimo y consistente con imports reales. [informational]

---

## `api/` (Policy Decision Point)

### Seguridad

1. **`api/.env:16-22` — credenciales reales en texto plano**: `SMTP_USER`/`SMTP_PASSWORD` (Gmail App Password real) y `GEMINI_API_KEY` real. Confirmado no trackeado por git (`.gitignore:9` excluye `.env`, `git ls-files` solo muestra `.env.example`) — no hay leak en historial remoto, pero está a un `git add -A`/`-f` accidental de exponerse. **[alta]** — Fix propuesto: rotar ambas credenciales igual (higiene estándar tras haber estado en texto plano en disco), y agregar un pre-commit hook o `git-secrets` que bloquee commitear `.env`.

2. **`api/.env.example:2-4,21-22`** — solo placeholders, caso ya conocido, sin problema real. [informational]

3. **`docker_config/docker-compose.yml:12-13` — `HMAC_SECRET_KEY=dev_secret_key`/`ANONYMIZATION_SALT=dev_salt` hardcodeados**, coincide con los defaults hardcodeados en los módulos muertos `hmac_integrity.py`/`anonymization.py`. No explotable hoy (módulos sin importar), pero es una trampa lista si alguien los integra sin notar. **[baja, condicionado a hallazgo #6]**

4. Sin otros secrets hardcodeados en `.py` de `api/`. `api/security/crypto.py:8-9,19-22` autogenera y persiste key material en `api/security/keys/*.bin` al importarse si falta — código muerto hoy, riesgo real si se activa sin confirmar que esos archivos quedan fuera de git. **[baja, código muerto]**

5. **`api/app/scoring/auth.py:46-76` — fail-open confirmado, coincide exactamente con CLAUDE.md.** `require_api_key`/`require_admin_key` no exigen key si `SCORING_API_KEY`/`SCORING_ADMIN_KEY` no están seteadas, salvo `SCORING_STRICT_AUTH=1` (fail-closed, 503). Comparación con `hmac.compare_digest` — timing-safe. Warning de arranque en `main.py:52-57`. [informational — comportamiento documentado, no defecto]

6. `require_api_key` acepta también el key admin (diseño de dos tiers documentado en docstring). Nota para el reporte: key admin leakeado da acceso de sobra a nivel dashboard también. **[baja, by design]**

7. Los 20 endpoints de `routes.py` tienen `Depends(require_api_key)`/`require_admin_key` consistentemente. Únicos sin auth: `GET /health` y `POST /auth/login` — intencional (bootstrap/health check). [informational]

8. **`POST /eventos` validado con pydantic (`schemas.py:14-54`)** — `id`, `time` (ISO8601), `uid` (no vacío, sin control chars, sin colisión de prefijo/sufijo de key Redis), `uidType`/`type` validados. `params`/`location` quedan como dict libre por diseño (contrato lo posee `agent/collectors.py`). Downstream (`hybrid_service.py:144-183`) accede al dict ya validado — no es bypass. [informational — sin defecto]

9. **Módulos de seguridad muertos confirmados** (`anonymization.py`, `hmac_integrity.py`, `crypto.py`) — cero imports fuera de sí mismos, coincide con CLAUDE.md. Riesgo real es de confusión: `anonymization.py`/`hmac_integrity.py` hardcodean secrets dev-only con comentarios tipo "en producción cargar desde env" que suenan a código activo. `crypto.py` es el más "production-shaped" (carga/genera keys de archivos, docstrings de Identity Protection) — el más fácil de confundir con código vivo. **[media]** — Fix propuesto: mover a `_dead_code/` o agregar banner de módulo bien visible tipo "NO INTEGRADO — no usar sin agregar tests".

10. **Dependencias**: `fastapi==0.104.1`/`pydantic==2.4.2` (fin 2023, hay releases de seguridad posteriores). **`python-jose` sin pin de versión y sin ningún import en el código** (grep completo sin resultados) — dependencia muerta que carga CVEs conocidos (ej. CVE-2024-33663) sin ningún beneficio funcional, dado que la auth es `X-API-Key` crudo, no JWT. **[media]** — Fix propuesto: quitar `python-jose` de `requirements.txt`. `cryptography`/`tensorflow`/`sqlalchemy`/`requests` sin pin (floating latest) — riesgo de reproducibilidad, no de seguridad directa. **[baja]** Sin lockfile ni `pip-audit`/`safety` configurado. **[baja]**

### Calidad

11. **`hybrid_service.py:136-309` — `process_event`/`_mutate` es una función/closure de ~170 líneas con 8+ responsabilidades** (cierre de día, buffer LSTM, agregado IsoForest, explicabilidad, cobertura, blend de baseline personal, mutación de baseline, rotación de ancla de drift, asignación de nivel, resolución de acción, ensamblado de respuesta). Bien documentada (el docstring explica por qué debe quedar como closure único — semántica WATCH/MULTI/EXEC), pero igual grande. **[media]** — Fix propuesto: descomponer en pasos internos más chicos dentro del mismo closure, sin romper la semántica de retry.

12. **`routes.py` — 490 líneas / 20 endpoints en un módulo plano**, sin sub-routers por concern (`/config/*` mezclado con usuarios/scoring/auth). **[baja]** — Fix propuesto: separar en `routes_config.py`/`routes_usuarios.py`/`routes_auth.py`, todos montados en el mismo `include_router`.

13. **Manejo de errores consistente, sin `except:` desnudo en ningún lado de `api/`.** `history_store.py` distingue explícitamente "traga el error" (escrituras best-effort) de "no traga, relanza" (lecturas que deben reportar Postgres caído) — patrón bien pensado, no swallowing silencioso. [informational — fortaleza]

14. **`api/app/scoring/main.py:3-4` — docstring desactualizado/confuso**: dice que la app es independiente de `api/app/main.py` ("que falla al importarse sin credenciales de Supabase") — ese archivo no existe en absoluto en el repo (confirmado). CLAUDE.md:128 repite el mismo framing. **[baja]** — Fix propuesto: corregir texto a "no existe" en vez de implicar un archivo presente-pero-roto.

15. **Cobertura de tests: existe `api/tests/test_drift_service.py`** (144 líneas, 5 tests, sin I/O real) — contradice el supuesto de que `run_regression_test.py` es el único test. Resto de `api/app/scoring/` (hybrid_service, redis_state, notifications, config_store, personal_baseline_service, isoforest_service, lstm_service, routes, auth) sin cobertura unitaria. **[media]** — Fix propuesto: extender el patrón de `test_drift_service.py` (aislado, sin I/O) a al menos `personal_baseline_service.py` y `redis_state.py`.

16. `api/app/utils/__init__.py` — paquete vacío, solo docstring, sin otros archivos. **[baja]**

17. Sin bloques de código comentado ni `TODO`/`FIXME`/`HACK`. Naming consistente español-dominio + inglés-técnico. [informational — fortaleza]

### Mantenibilidad

18. Grafo de dependencia `routes.py` → `hybrid_service.py` → resto, unidireccional y limpio. Un import diferido documentado en `redis_state.py:341-356` (`push_recent_event`) para evitar circularidad con `config_store.py` — comentado explícitamente, no trampa oculta. **[baja]**

19. 6 módulos acceden directo a los dataclasses de `redis_state.py` (`hybrid_service`, `personal_baseline_service`, `drift_service`, `config_store`, `notifications`, `routes`) — acoplamiento típico de pipeline stateful, no bug. **[baja]**

20. **"Fija vs runtime" — código coincide exactamente con CLAUDE.md, sin drift.** Verificado línea por línea contra CLAUDE.md:74-80 (constantes fijas en `hybrid_service.py`/`drift_service.py`, runtime-editables persistidas en `scoring:config:*` vía `config_store.py`, SMTP nunca runtime-editable). [informational — verificación]

21. Docstrings de `drift_service.py`, `personal_baseline_service.py`, `hybrid_service.py`, `config_store.py` explican el porqué de dependencias de orden no obvias (ej. blend antes de mutar baseline, rotación después de Fase 1). Fortaleza real. [informational]

22. Estructura consistente en los 15 módulos de `api/app/scoring/`. Única rareza estructural: split entre `api/app/security/` y `api/security/` (dos carpetas distintas para código muerto equivalente) — ya señalado en CLAUDE.md:138. **[baja]**

---

## `frontend/`

### Seguridad

1. **`frontend/src/lib/dashboardAuth.ts:3,15` — key admin puede hornearse en el bundle Vite** vía `VITE_SCORING_ADMIN_KEY`, visible en devtools si se setea en build de producción. Los devs ya lo documentan en `.env.example:8-9`. Riesgo real es de misconfiguración de deploy, no del estado actual del repo. **[alta]** — Fix propuesto: nunca permitir que esta env var llegue a un build de producción; si se necesita auth admin desde el dashboard, resolverla server-side (proxy) en vez de bundlearla.

2. **`frontend/.env:2` — key demo real committeada al working tree local**, correctamente excluida por `.gitignore:11`, sin leak en git. Es la raíz del patrón del hallazgo anterior. **[media]**

3. Sin acceso directo a Redis/Postgres desde `frontend/` — confirmado por grep, todo pasa por `fetch` contra `VITE_API_URL` + zod. [informational — invariante respetada]

4. Sin `dangerouslySetInnerHTML`/`innerHTML`/`eval`/`new Function` en todo `frontend/src` — sin riesgo XSS encontrado. [informational]

5. **`frontend/src/pages/UserDetailPage.tsx:30` — botón "Borrar usuario (demo)"** (`DELETE /usuarios/{uid}`), marcado por los propios devs como DEMO/DEV-ONLY a remover antes de release real (comentarios en `UserDetailPage.tsx:24-26,58-59`, `api/usuarios.ts:11-13`, `hooks/useDeleteUsuario.ts:1-3`). Gateado solo por `window.confirm` + mismo tier de key que otras escrituras. **[media]** — Fix propuesto: remover antes de cualquier entrega que no sea la demo interna, o gatearlo detrás de un flag de build separado.

6. Validación client-side pre-submit presente y razonable en todos los forms de config (`ThresholdsForm`, `AccionesForm`, `NotificacionesForm`, `RetrainingPeriodForm`, `RetrainingLogForm`) vía zod — server sigue siendo fuente de verdad. [informational]

### Calidad

7. **Mapeo "nivel → ícono/color/label" duplicado casi idéntico en 5 archivos**: `RiskBadge.tsx:5-25`, `DemoToast.tsx:9-19`, `RecentActivityPanel.tsx:7-18`, `NotificacionesForm.tsx:10-23`, `UserScoreCard.tsx:28-33`. Ya hay drift real: `RecentActivityPanel`/`DemoToast` usan íconos de fallback distintos (`ShieldAlert` vs `Siren`). **[media]** — Fix propuesto: extraer a un único módulo `lib/riskLevelStyles.ts`.

8. **`NIVEL_PESO` (orden de severidad) duplicado en 3 lugares** con formas ligeramente distintas: `riskDiff.ts:34`, `UsersListPage.tsx:18` (idéntico, declarado aparte), `AlertsPage.tsx:16` (parcial, solo 2 keys). **[media]** — Fix propuesto: centralizar en un único export.

9. `riskDiff.ts` (162 líneas) + `DemoNotificationsProvider.tsx` (140 líneas) + `demoNotifications.ts` + `useDemoEvents.ts` ≈ 370 líneas de lógica custom para una feature cosmética de demo — el bloque de mayor complejidad propia del frontend. No inmanejable, pero desproporcionado. **[baja]**

10. `frontend/README.md` — README boilerplate de Vite/React sin tocar, sin documentación específica del proyecto. **[baja]**

11. Manejo de errores consistente vía React Query (`isPending`/`isError`/`error` en todas las páginas) y try/catch en forms. Único swallow intencional y documentado: `auditLog.ts:36-38` (falla de auditoría no debe revertir un config write ya exitoso), logueado con `console.error`. Inconsistencia menor: algunos estados de error parcial (`ThresholdsConfigPage.tsx:105-108,134-137,156-160`) muestran un `<p>` plano en vez del componente `ErrorState` compartido — visible igual, no silencioso. **[baja]**

12. Sin código muerto/comentado, sin `TODO`/`FIXME`. Tamaños de archivo razonables (máximo 185 líneas). Sin suite de test — confirmado, coincide con invariante del proyecto. [informational]

### Mantenibilidad

13. **`demoNotifications.ts:37` — `ACCIONES_FUERTES` hardcodea client-side qué `accion_id` cuentan como "fuertes"** (usado para decidir intensidad de notificación/orden). El enum completo de `accion_id` en `types/schemas.ts:121-128` tiene 6 valores, solo 2 marcados acá — si el backend agrega una acción destructiva nueva, el frontend la sub-clasifica en silencio. Es el caso más claro de lógica de clasificación/decisión viviendo en frontend en vez de venir del payload de la API. **[media]** — Fix propuesto: que la API incluya un flag booleano de severidad en el payload en vez de que el frontend mantenga su propia lista.

14. **`riskDiff.ts:31,63-94` — motor de decisión secundario para "qué es un evento notable"** (nuevo usuario en riesgo, transición de nivel, delta de score ≥ `SCORE_DELTA_MIN=5` en `demoNotifications.ts:19`). No recalcula score/umbrales del backend, pero introduce un umbral propio sin trazabilidad a config del lado API (a diferencia de `umbrales`/`acciones`/`reentrenamiento`, que sí son admin-configurables). **[media]** — Fix propuesto: si esta lógica de notificación pasa a ser más que demo, exponer `SCORE_DELTA_MIN` como config runtime en vez de constante client-side.

15. **`types/schemas.ts:91-119` — reimplementación client-side de reglas de validación del backend** (`_validate_umbrales`: rangos contiguos, arranca en 0, termina ≥100; y `VENTANA_HORARIA_RE`). Comentado explícitamente como réplica intencional para fail-fast UX, servidor sigue siendo fuente de verdad — pero sin fuente única compartida, puede driftear si cambian las reglas Python sin actualizar el espejo TS. **[media]** — Fix propuesto: si el drift se vuelve un problema real, considerar generar el schema TS desde el modelo pydantic (fuera de alcance inmediato).

16. `LearningProgressBadge.tsx:12` — calcula `pct` (porcentaje de progreso) client-side a partir de `total_events`/`umbral_aprendizaje`, pero lee `en_aprendizaje` tal cual sin recalcularlo — consistente con lo esperado. Nota menor de pureza, no hallazgo de negocio. **[baja]**

17. Sin URLs hardcodeadas fuera de `api/client.ts:4` (`VITE_API_URL` centralizado). `POLL_INTERVAL_MS` centralizado en `lib/queryConfig.ts:1`, reusado por todos los hooks de polling. Magic numbers de notificaciones demo centralizados en `demoNotifications.ts:19-31` (aunque `SCORE_DELTA_MIN` en sí es cuestionable por el punto 14). [informational — buen patrón, parcialmente compensado por el hallazgo de arriba]

18. Estructura `api/ → hooks/ → pages/|components/` consistente, sin componente que llame `fetch` directo salvo vía hooks. Naming uniforme (`use<Noun>`, `<Noun>Form/Page/Badge`). [informational — fortaleza estructural]

19. `dashboardAuth.ts:5-13`/`App.tsx:84-90` — gate de `/login` es explícitamente cosmético (chequea `sessionStorage`, no valida contra backend), bien documentado en varios archivos. Mantiene una segunda noción de "logueado" que debe permanecer en sync con la auth real solo por convención, sin contrato forzado. **[baja]**

---

## Notas de alcance

- Ningún hallazgo de este documento propone cambios a `w_iso`, `vida_media_dias`, umbrales, `regla_piso` ni al peso IsoForest/LSTM — se documenta el estado del código donde aplica (ej. confirmación de que "fija vs runtime" coincide con CLAUDE.md), no una recomendación de ajuste.
- Ningún hallazgo referencia `documentacion/`, el `.tex`, `demo_50/` ni Docker (la única mención a `docker_config/docker-compose.yml` es incidental, por ser la config del propio contenedor de `api/`, y su severidad es baja y condicionada).
- Todos los file:line fueron verificados por lectura directa de código por los agentes de exploración, no inferidos.
