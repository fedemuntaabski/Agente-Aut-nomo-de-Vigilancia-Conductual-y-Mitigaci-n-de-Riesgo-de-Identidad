# Sesión de verificación pre-entrega 50% (2026-08-07)

Sesión de **verificación**, no de feature nueva. Objetivo: confirmar que todo lo implementado en
sesiones anteriores (CU-01 completo, CU-02 en su mayoría, `suspender_proceso`, `notificar_admin`,
`DELETE /usuarios/{uid}`, RF-09) sigue funcionando de cara a la entrega del 18/08, separando
siempre **hallazgo real verificado** de **recomendación sin aplicar**. Ninguna acción de
enforcement real (`icacls`/terminar proceso real) — todo con `--dry-run-enforcement`.

## Resumen ejecutivo

Lo verificado hoy confirma que el sistema sigue en buen estado para la demo: el pipeline completo
event→score→nivel→acción→dashboard funciona en dry-run, los 21 endpoints reales responden con el
contrato esperado (auth, validación, 4xx limpios), y la única regresión conocida
(`big-maroon-lynx-radiocontroller`) sigue siendo la misma no-regresión documentada.

Se encontraron **3 hallazgos reales verificados** de severidad baja-media (ninguno bloqueante para
la demo tal como está el guion hoy) y **2 recomendaciones sin aplicar** que quedan a criterio del
autor. El más relevante para el 18/08 es el mapeo `nivel→acción`, que **se decidió dejar como
está** (los 4 niveles apuntan a `alertar`) — la demo mostrará escalamiento de score y nivel, pero
no acción de enforcement diferenciada a partir de `alto`.

## 1. Sanity de entorno

**Hallazgo real verificado — bug de `.env` reintroducido.** `api/.env` existe de nuevo
(gitignored, se creía limpiado tras `hallazgos_api_1.md`) con `SCORING_FAKE_REDIS=1`,
`SCORING_ADMIN_KEY=TU_ADMIN_KEY_ACA` (placeholder roto) y `ADMIN_PASSWORD` sin definir (cae al
default de código). Al arrancar la API tal como indica el guion (`cd api && uvicorn ...`),
`load_dotenv()` toma `api/.env` primero y pisa el `.env` raíz:

- Antes del fix: `GET /health` → `redis_modo=fake`, `postgres_configurado=false`,
  `postgres_ok=false`. Reproducido en vivo, mismo mecanismo que `hallazgos_api_1.md`.
- Efecto colateral no documentado antes: **`POST /auth/login` con `admin`/`admin` (el default
  documentado en `auth.py`) devuelve 401** — el login real solo funciona hoy con el placeholder
  roto `TU_PASSWORD_ACA` de `api/.env`, porque ese archivo también pisa `ADMIN_PASSWORD`.
- Workaround aplicado para el resto de la sesión (no modifica archivos): exportar
  `REDIS_URL`/`SUPABASE_DB_URL`/`SCORING_API_KEY`/`SCORING_ADMIN_KEY`/`SCORING_FAKE_REDIS` del
  `.env` raíz al shell antes de `uvicorn`. Con eso: `redis_modo=real`, `postgres_ok=true`.
- **No se tocó `api/.env`** (tiene un token SMTP de Mailtrap que parece real) — queda a decisión
  del autor si se borra, se renombra a `.env.local.example`, o se documenta como setup válido
  para pruebas SMTP locales. Recomendación sin aplicar: si se mantiene para uso local, agregarle
  al menos `ADMIN_PASSWORD`/`SCORING_ADMIN_KEY` con los mismos valores del `.env` raíz para que no
  reintroduzca este bug la próxima vez que alguien arranque la API desde `api/`.

Venvs confirmados sin cambios: `.venv-api` (Python 3.12.3) para `api/`, `.venv` raíz (Python
3.12.3) para `agent/`+`scripts/`.

## 2. Mapeo nivel→acción

**Hallazgo real verificado.** `GET /config/acciones` en vivo devolvió los 4 niveles apuntando a
`alertar` — coincide con lo que ya advertía `guion_demo_50porciento_1.md`. El default de código
(`ACCIONES_DEFAULT` en `config_store.py:78-83`) es distinto (`alto→terminar_procesos`,
`critico→terminar_y_denegar`), lo que confirma que alguien lo pisó en Redis con un `PUT` explícito
— el log de `GET /config/auditoria` muestra el cambio exacto, hecho hoy 2026-08-07 a las 12:52:25,
de la config diferenciada a la actual (todo `alertar`).

**Decisión del autor durante esta sesión: dejarlo como está.** No se aplicó el `PUT` propuesto.
Queda documentado como pendiente abierto: la demo del 18/08, tal como está configurada hoy, mostrará
escalamiento de score/nivel hasta `alto` (confirmado en la sección 6) pero la columna "Acción" en
`/alertas` va a decir `alertar` incluso en `alto`, no `terminar_procesos`. Si se quiere mostrar
enforcement diferenciado en la demo, hay que aplicar el `PUT /config/acciones` antes del 18/08.

No se probó el refresh del frontend ante este cambio porque no se aplicó el cambio.
Comportamiento ya confirmado por lectura de código: `useAcciones.ts` no tiene polling ni botón de
refresh manual (`staleTime` default de React Query) — un cambio de config se refleja al navegar a
`/umbrales` (remount) o al recuperar foco de la pestaña, no en vivo con la pestaña ya abierta. No
es un bug, es el comportamiento esperado dado cómo está armado el hook.

## 3. Regresión y tests

`SCORING_API_KEY= SCORING_ADMIN_KEY= python scripts/run_regression_test.py` (venv raíz,
`SCORING_FAKE_REDIS=1` forzado por el propio script). Corrida completa (~17 min, 59249 eventos de
`big-maroon-lynx-radiocontroller` incluidos), exit code 1.

**Único `[MISMATCH]` de la corrida:**
```
big-maroon-lynx-radiocontroller 2022-09-29: esperado=31.421232 actual=30.500986 diff=0.920245 (tolerancia=0.5)
```
Mismo uid, misma fecha, mismo diff (`0.920245`) que el ya documentado en `hallazgos_api_6.md` y
reconfirmado como no-regresión en `sesiones_5.md` (ruido numérico TF/oneDNN, entorno sin GPU).
**Confirmado: no es un hallazgo nuevo**, es el mismo caso conocido reproducido idéntico. Todo el
resto de la corrida (incluyendo varios `[WARMUP]` esperables en los primeros días de historial de
usuarios con poco dato — comportamiento normal, no fallas) pasó `[OK]`.

No existen carpetas `test/`/`tests/` ni archivos `test_*.py` propios del proyecto fuera de
`.venv*` y de scaffolding de plugins de Claude Code — no hay suite pytest para correr. N/A,
confirmado por búsqueda exhaustiva, no es un gap nuevo.

## 4. Contrato de la API — 21 endpoints reales

`hallazgos_api_5.md` (base) documenta 17 endpoints; el código actual tiene **21**. Diferencia:
faltaba la fila `GET/PUT /config/notificaciones` en esa tabla (omisión de documentación, esos
endpoints ya existían) y se sumó `DELETE /usuarios/{uid}` (implementado después, documentado en
`hallazgos_api_6.md`). No es un gap funcional, solo una tabla desactualizada — no se tocó
`hallazgos_api_5.md` porque es un snapshot de auditoría de una sesión pasada, no un documento vivo.

Verificado en vivo, contra la API real (Redis/Postgres reales, tras el workaround de la sección 1):

| Endpoint | Auth sin key | Auth key incorrecta | Camino feliz | Error 4xx |
|---|---|---|---|---|
| `POST /eventos` | 403 ✓ | 403 (dashboard key en endpoint admin) ✓ | 200, score devuelto ✓ | 422 limpio en payload malformado (`params` no-dict) ✓ |
| `GET /usuarios/{uid}/score` | 401 ✓ | 401 (key inválida) ✓ | 200 ✓ | 404 uid inexistente ✓ |
| `POST /usuarios/{uid}/confirmar-accion` | — | — | 200 ✓ (schema real: `accion_id`,`estado`,`detalle`,`timestamp`) | 422 si falta `timestamp` ✓ |
| `POST /usuarios/{uid}/reset` | — | — | 200 ✓ | — |
| `DELETE /usuarios/{uid}` | — | 403 (dashboard key) ✓ | 204→200 con body de confirmación, uid limpiado de `/usuarios` ✓ | 404 uid inexistente, mensaje limpio ✓ |
| `GET /usuarios/{uid}/eventos-recientes` | — | — | 200 ✓ | — |
| `GET /usuarios/{uid}/historial` | — | — | 200 ✓ | — |
| `GET /usuarios/historial` | — | — | 200 ✓ | — |
| `GET /usuarios` | 401 ✓ | 401 ✓ | 200 ✓ | — |
| `GET/PUT /config/umbrales` | — | — | 200 ✓ | 400 en rango con hueco (`"deben ser contiguos"`) ✓ |
| `GET/PUT /config/acciones` | — | 403 (PUT con dashboard key) ✓ | 200 ✓ | 400 `accion_id` inválida, mensaje con valores válidos ✓ |
| `GET/PUT /config/reentrenamiento` | — | — | 200 ✓ | 400 `periodo_dias` fuera de `[1,365]` ✓ |
| `GET/PUT /config/notificaciones` | — | — | 200 ✓ | 400 email mal formado, mensaje con el valor recibido ✓ |
| `POST/GET /config/auditoria` | — | — | 200 ✓ (schema real: `form`,`before`,`after`,`actor`) | 422 en schema incorrecto (no se probó 4xx de negocio, no aplica) |
| `GET /health` | sin auth (esperado) | — | 200 ✓ | — |
| `POST /auth/login` | sin auth (esperado) | — | ver hallazgo §1 (solo placeholder roto autentica hoy) | 401 credenciales inválidas ✓ (schema real: `username`,`password`) |

**Hallazgo real verificado — `uid` vacío aceptado sin validar.** `POST /eventos` con
`"uid": ""` devuelve **200**, no 4xx. `EventoIn.uid` (`schemas.py:11`) es un `str` plano sin
`min_length`. Severidad baja (no rompe nada, pero crea un usuario fantasma `uid=""` navegable
desde `/usuarios`); recomendación sin aplicar: agregar `min_length=1` al campo si se quiere
cerrar esto antes de la entrega final (no se tocó — es un cambio de contrato, no un fix de una
línea trivial per las reglas de esta sesión).

**Hallazgo real verificado — `email_admin` no se puede volver a `null` vía API una vez
seteado.** `PUT /config/notificaciones` con `email_admin: null` devuelve 400 ("es requerido");
`set_email_admin()` (`config_store.py:136-138`) solo acepta `str`. No hay endpoint para
deshabilitar la notificación sin editar Redis directo. Se dejó la key limpia manualmente al cierre
de esta prueba (ver nota de limpieza abajo) para no dejar el config real del proyecto con un email
de test cargado. Recomendación sin aplicar: agregar soporte para `email_admin: null` como forma
de deshabilitar, si se considera necesario para el flujo operativo real.

Eventos con `type` desconocido (`tipo_que_no_existe_xyz`) no rompen nada — 200, se computa un
score bajo por comportamiento no reconocido, consistente con lo esperado.

**Nota de higiene:** todo el estado de prueba generado durante esta sección (`uid` de prueba,
`email_admin` de test, entrada de auditoría de prueba) se limpió sobre el Redis/Postgres reales
antes de cerrar la sesión — no queda basura de test en el estado operativo.

## 5. Resiliencia

- `SCORING_FAKE_REDIS=1`: la API arranca sin problema (ya observado como efecto colateral del
  hallazgo de la sección 1 — bajo ese modo, `artefactos_cargados=true`, `redis_ok=true`,
  `status=healthy`). Confirmado, no rompe nada.
- `notificar_admin` sin `SMTP_HOST`: re-confirmado por lectura de código
  (`notifications.py:24-29` — guarda `if not email or not host: ... return`, nunca lanza), no se
  repitió el envío real (ya verificado con Mailtrap en `sesiones_6.md`).
- Evento con `params` malformado (string en vez de dict): 422 limpio, no 500. Evento con `type`
  desconocido: 200, no rompe ni corrompe el estado del uid (confirmado leyendo el estado después).
- `DELETE /usuarios/{uid}` sobre uid inexistente: 404 limpio, mensaje claro, re-confirmado.

## 6. End-to-end del flujo de la demo (dry-run)

Reproducido paso a paso desde `guion_demo_50porciento_1.md` § "Orden recomendado": API arrancada
con el workaround de la sección 1 (`redis_modo=real`), `C:\PFI_DEMO\confidencial` vacío antes de
empezar, agente en `--dry-run-enforcement --uid demo-pfi --country AR --hora-simulada 11`,
`scripts/demo_exfil.py --ciclos 14 --pausa 1.2 --vpn RU --vpn-desde-ciclo 7`.

Resultado: score escaló de ~58 (login) a **89.7, nivel `alto`, cobertura `completa`**, con
`accion_id=alertar` en todo el recorrido (consecuencia directa del mapeo sin diferenciar, sección
2). El log final de `demo_exfil.py` confirma `"exfiltracion completada (el agente no intervino)"`
— dry-run respetado, sin tocar el filesystem real. `agent.main --revert` restauró ACL, limpió
overrides de país/IP simulados; `POST /usuarios/demo-pfi/reset` limpió el estado en Redis. Ningún
paso del guion requirió intervención manual no documentada — el guion es ejecutable tal como está
escrito hoy, siempre que se aplique el workaround del `.env` de la sección 1 antes de arrancar la
API.

No se llegó a probar el cierre de día (paso opcional del guion) ni se repitió el log de RF-11 en
vivo, tal como indica el guion.

## 7. Frontend

`npm run build` (`tsc -b && vite build`): **pasa limpio**, sin errores de tipos. Único warning es
de tamaño de chunk (`770 kB`), no bloqueante y preexistente, no relacionado a esta sesión.

Las 7 rutas reales (`/`, `/usuarios/:uid`, `/historial`, `/alertas`, `/umbrales`, `/auditoria`,
`/salud`) fueron verificadas a nivel HTTP contra el dev server + la API real: las 7 responden 200,
sin errores en el log del servidor de desarrollo. **Limitación honesta:** este entorno no tiene
navegador ni herramienta de automatización de browser disponible (no hay Playwright/`chromium-cli`
instalado, y no se instaló uno nuevo ex-profeso para no sumar una dependencia fuera del alcance
del proyecto) — el chequeo de errores de **consola del navegador** en sí (fetches que fallan en
silencio, warnings de React, etc.) no se realizó y queda como verificación manual pendiente del
autor antes de la demo, no se debe dar por confirmado a partir de este documento.

## 8. Consistencia documentación vs. código

- **Fix de una línea aplicado:** `frontend/src/vite-env.d.ts:5` tipaba `VITE_SCORING_API_KEY`
  (nombre viejo, no usado en ningún lado real del código) en vez de `VITE_SCORING_ADMIN_KEY` (el
  que efectivamente usan `dashboardAuth.ts` y `ThresholdsConfigPage.tsx`). Corregido y confirmado
  que `npm run build` sigue pasando tras el cambio.
- `docs/general/sesiones_1.md` (checklist RF-01–RF-27): **revisado, sigue coherente.** La
  sospecha inicial de que estuviera desactualizado por no mencionar `suspender_proceso`/
  `notificar_admin` no se sostuvo al revisar el detalle — esas son variantes nuevas de
  `accion_id` dentro de RF-10/RF-11 (Mitigación), que ya estaban marcados **Implementado** antes
  de esas adiciones; no son un RF nuevo que falte agregar a la tabla. No se tocó el archivo.
- `hallazgos_api_5.md`: discrepancia de conteo de endpoints (17 documentados vs 21 reales) ya
  cubierta en la sección 4 — es una omisión de tabla de una sesión pasada (snapshot), no se
  actualiza retroactivamente por convención del proyecto (`docs/<subsistema>/` son snapshots).

## 9. Tabla semáforo

| Área | Estado | Motivo |
|---|---|---|
| API | 🟡 Amarillo | Funciona correctamente una vez aplicado el workaround del `.env`; el bug de shadowing es real y reproducible hoy, hay que recordarlo el día de la demo. `uid` vacío sin validar y `email_admin` no clareable son hallazgos menores, no bloqueantes. |
| Agente | 🟢 Verde | Flujo dry-run completo, `--revert` y reset funcionan correctamente, sin sorpresas. |
| Frontend | 🟡 Amarillo | Build limpio, rutas responden; falta confirmación visual de consola de navegador (no se pudo hacer en este entorno). |
| Docs | 🟢 Verde | Checklist RF sigue coherente; discrepancias encontradas son menores y ya contextualizadas. |
| Demo (18/08) | 🟡 Amarillo | Ejecutable tal como está el guion hoy, pero el mapeo `nivel→acción` sigue sin diferenciar (decisión del autor) — la demo no mostrará enforcement escalonado a menos que se cambie antes del 18/08. |

## Hallazgos reales verificados (resumen)

1. `api/.env` shadowea `.env` raíz al arrancar desde `api/` — reproduce el bug de
   `hallazgos_api_1.md`, ahora también afecta `POST /auth/login` (solo el placeholder roto
   autentica hoy).
2. `POST /eventos` acepta `uid=""` sin rechazar (200, no 4xx).
3. `PUT /config/notificaciones` no permite volver `email_admin` a `null` una vez seteado.

## Recomendaciones sin aplicar (a criterio del autor)

- Mapeo `nivel→acción`: aplicar el `PUT /config/acciones` diferenciado
  (`alto→terminar_procesos`, `critico→terminar_y_denegar`) antes del 18/08 si se quiere mostrar
  enforcement escalonado en la demo. Decisión pendiente, no aplicada esta sesión por indicación
  explícita del autor.
- `api/.env`: decidir si se borra, se documenta como setup local válido para pruebas SMTP, o se
  completa con los mismos valores del `.env` raíz para no reintroducir el shadowing.
- Agregar `min_length=1` a `EventoIn.uid` si se quiere cerrar la validación de uid vacío.
- Agregar soporte de `email_admin: null` en `PUT /config/notificaciones` si se necesita poder
  deshabilitar la notificación vía API.
- Confirmar visualmente (navegador real) la ausencia de errores de consola en las 7 rutas del
  frontend antes de la demo — no verificado en este entorno.
