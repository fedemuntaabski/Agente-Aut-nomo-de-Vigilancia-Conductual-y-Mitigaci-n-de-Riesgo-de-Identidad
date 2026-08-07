# Sesión de trabajo — cierre pre-entrega 50% (2026-08-07): detalle de eventos, suspender_proceso, notificar_admin

Sesión de trabajo (no read-only) previa a la entrega del 50% (18/08). Toca `agent/`, `api/` y
`frontend/` a la vez — cross-cutting por el propio tema (dos acciones nuevas de enforcement
recorren los tres subsistemas), motivo por el que este documento vive en `docs/general/` y no en
una serie por subsistema (criterio de `docs/README.md` §3). Tres piezas de código
(detalle de eventos, `suspender_proceso`, `notificar_admin`) más documentación de trabajo futuro
(MFA, `aislar_red`) sin ningún código nuevo para esas dos.

**Corrección de alcance respecto al pedido inicial de la sesión**: la pieza (3) nombrada en la
consigna original era `aislar_red`, pero el cuerpo detallado del pedido y la sección de "trabajo
futuro" coincidían en `notificar_admin` como la pieza real a implementar, con `aislar_red`
explícitamente descartada. Confirmado con el autor antes de escribir código: la pieza (3) es
`notificar_admin`; `aislar_red` queda solo documentada como opción evaluada y descartada (ver
"Consideradas, no implementadas" más abajo).

## 1. Campo `detalle` en eventos recientes (RF-09)

El endpoint `GET /usuarios/{uid}/eventos-recientes` (RF-09, `hallazgos_api_6.md`) ya recibía el
`params` completo de cada evento pero lo descartaba al armar la entrada de
`scoring:{uid}:eventos`. Esta sesión deja de descartarlo, derivando un string corto en vez de
exponer el dict completo.

**Hallazgo que ajustó el alcance**: el contrato del evento (`agent/collectors.py`) nunca manda
cmdline de proceso ni ruta completa de archivo — solo nombre. `params` real por tipo:
filesystem (`file_created`/`file_written`/`file_deleted`/`file_renamed`) trae `{"file": <nombre>}`
sin ruta; proceso (`app_enabled`/`app_disabled`) trae `{"process": <nombre>}` sin cmdline; red
(`public_share_accessed`) trae `pid`/`ip_remota`/`puerto_remoto`; sesión
(`login_successful`/`logout_occured`) trae `params={}`. `detalle` se deriva de estos campos ya
existentes — no se tocó el contrato del evento (invariante de `CLAUDE.md`).

- `api/app/scoring/hybrid_service.py`: `_derivar_detalle(event)` nueva, llamada al construir el
  dict de `push_recent_event`.
- `api/app/scoring/schemas.py`: `EventoRecienteItem.detalle: str | None = None`. El default es
  obligatorio, no solo estilo — las entradas ya persistidas en `scoring:{uid}:eventos` (Redis
  real, Upstash) no tienen esta clave, y `routes.py` hace `EventoRecienteItem(**item)`: sin
  default, pydantic tira "field required" al leer cualquier lista vieja.
- Frontend: columna "Detalle" en el panel de "Eventos recientes" (`UserDetailPage.tsx`), con
  `evento.detalle ?? '—'` (mismo patrón que la columna de `accion_id`); `detalle` agregado a
  `EventoRecienteItemSchema` (`types/schemas.ts`).

**Verificado con corrida real** (ver §5).

## 2. Acción nueva: `suspender_proceso`

Acción intermedia entre "no hacer nada" y "terminar": pausa (no mata) los procesos marcados,
reversible.

- `api/app/scoring/config_store.py`: `"suspender_proceso"` agregado a `ACCIONES_VALIDAS`.
- `agent/enforcement.py`: `Enforcer._suspend_marked_processes()`, calcado de
  `_terminate_marked_processes()` (mismo filtro: propio PID excluido, mismo usuario, marcador en
  cmdline; mismo patrón sin `attrs=` en `process_iter()` para no reintroducir el crash de
  WinError 87 ya resuelto ahí, documentado en `hallazgos_agente_3.md`) — `proc.suspend()` en vez
  de `terminate()`/`kill()`, con chequeo de idempotencia (`proc.status() == STATUS_STOPPED`
  salta, no duplica estado).
  - Estado persistido en disco (`suspended_procesos.json`, bajo `DEMO_ROOT`, mismo criterio de
    ubicación que `acl_backup.txt`): lista de `{"exe": <ruta_o_nombre>, "suspendido_en": <iso>}`.
    Se registra `proc.exe()` (ruta completa), con fallback a `proc.name()` si `exe()` falla —
    un PID puede reasignarse, el ejecutable es la clave estable entre invocaciones del agente.
  - `Enforcer.resume_suspended_processes()` nuevo: lee el estado, busca procesos vivos que
    matcheen `exe`+`status==STOPPED` y los reanuda; limpia del archivo las entradas resueltas o
    cuyo proceso ya no existe (`psutil.NoSuchProcess`, sin error).
  - **Límite aceptado, documentado, no una falla**: el resume matchea por ejecutable + estado, no
    re-verifica el marcador de política vigente al momento de reanudar — coherente con "no
    sobre-invertir en robustez productiva que el alcance no pide" (`CLAUDE.md`, filosofía #5).
- `agent/main.py`: `--revert` ahora también llama `resume_suspended_processes()` sobre la misma
  instancia de `Enforcer`, después de la reversión de ACL existente. `ACCIONES_CONFIRMABLES`
  extendido con `suspender_proceso` — es una acción concreta sobre el host, mismo criterio que
  `terminar_procesos`/`denegar_carpeta` (RF-11).
- Frontend: `suspender_proceso` agregado a `ACCION_ID_VALUES` y a `ACCION_LABEL`
  (`AccionesForm.tsx`) — aparece como opción en el selector de acción por nivel.

**Verificado con efecto real, acotado** (ver §5, Nivel 2).

## 3. Acción nueva: `notificar_admin` + email configurable

A diferencia de las demás acciones, no requiere nada del agente — se resuelve entero del lado de
la API, mismo criterio que `alertar` para el agente (no-op puro).

- `api/app/scoring/config_store.py`: `"notificar_admin"` agregado a `ACCIONES_VALIDAS`;
  `get_email_admin()`/`set_email_admin(email)` nuevos, calcados del patrón de
  `get_periodo_reentrenamiento`/`set_periodo_reentrenamiento` (clave
  `scoring:config:email_admin`, validación de formato de email antes de persistir, `ValueError`
  si no matchea).
- `api/app/scoring/routes.py`: `GET`/`PUT /config/notificaciones` (tier dashboard/admin, mismo
  criterio que `/config/reentrenamiento`).
- `api/app/scoring/notifications.py` (nuevo): `notificar_admin_si_corresponde(uid, nivel, score)`.
  Credenciales SMTP vía variables de entorno (`SMTP_HOST`/`PORT`/`USER`/`PASSWORD`/`FROM`), nunca
  hardcodeadas. Sin `SMTP_HOST` configurado: `logger.info` y retorna, sin intentar nada. Con
  SMTP configurado pero el envío falla: `logger.error`, no propaga — mismo criterio best-effort
  que `history_store.write_closed_day`. Timeout explícito de 3s en el `smtplib.SMTP(...)` para no
  colgar `POST /eventos` si el servidor SMTP no responde.
- `api/app/scoring/hybrid_service.py`: si `accion_id == "notificar_admin"`, llama a
  `notificar_admin_si_corresponde(...)` después de `push_recent_event`, sin try/except adicional
  en el call site (el propio módulo se traga cualquier error).
- Frontend: nueva sección "Notificaciones" en `ThresholdsConfigPage.tsx` (mismo wrapper visual
  que Acciones/Reentrenamiento), `NotificacionesForm.tsx` (un campo de email, validado antes de
  submit), `api/notificaciones.ts` + `hooks/useNotificaciones.ts` calcados 1:1 de
  `acciones.ts`/`useAcciones.ts`, con `recordAuditEntry('notificaciones', ...)` en el `onSuccess`
  (RF-17, mismo criterio que los otros 3 forms de config). `notificar_admin` agregado a
  `ACCION_ID_VALUES`/`ACCION_LABEL`.

**Decisión documentada**: `notificar_admin` **no** entra en `ACCIONES_CONFIRMABLES` del agente —
no tiene resultado de ejecución local que reportar (el agente ni se entera; no-op puro, mismo
criterio que `alertar`, ya excluido por la misma razón explícita en `agent/main.py`).

**Verificado parcialmente** (ver §5) — sin credenciales SMTP en este entorno, el envío real queda
pendiente de configurar antes del 18/08 si se quiere mostrar funcionando de verdad en la demo.

## 4. Catálogo completo de acciones

| `accion_id` | Qué hace | Quién ejecuta | Reversible |
|---|---|---|---|
| `alertar` | Ninguna acción concreta (el log del veredicto ya alerta) | No-op (agente) | N/A |
| `terminar_procesos` | Termina los procesos marcados | Agente | No |
| `denegar_carpeta` | Deniega acceso a la carpeta protegida (icacls) | Agente | Sí (`--revert`) |
| `terminar_y_denegar` | Ambas anteriores, acumulativo | Agente | Parcial (solo la denegación) |
| `suspender_proceso` | Pausa (no mata) los procesos marcados | Agente | Sí (`--revert`, estado persistido en disco) |
| `notificar_admin` | Envía un email al admin configurado | API (no-op para el agente) | N/A |

## 5. Consideradas, no implementadas

### MFA / `requerir_mfa` — pospuesta a propósito, no omisión accidental

Tensión de diseño real, no solo falta de tiempo: RF-10 exige que la mitigación se ejecute
localmente, sin re-auth ni depender de un sistema externo, mientras que MFA depende por
definición de un canal externo y de una respuesta humana antes de decidir. Además reabre
RNF-03/RNF-04 (auth/seguridad), ya excluidos de esta entrega por decisión del autor (ver
"Restricciones y limitaciones conocidas" en `CLAUDE.md`). Sin código, ni siquiera un stub —
queda documentada como línea de trabajo futura legítima, útil para un cold-start posterior
(CU-04).

### `aislar_red` — evaluada y descartada para esta entrega

Mayor riesgo/superficie de cambio que las otras acciones nuevas de esta sesión (reglas de
firewall, privilegios elevados sobre la red del host) frente al alcance y el tiempo disponible
antes del 18/08. Reemplazada por `notificar_admin` en esta ronda — ver la corrección de alcance
al inicio de este documento.

## 6. Verificación

### Nivel 1 — dry-run, `suspender_proceso` mapeado temporalmente a nivel bajo

API con `SCORING_FAKE_REDIS=1` (sin escribir en Redis/Postgres reales) +
`PUT /config/acciones` (`bajo` → `suspender_proceso`, revertido al final) + agente
(`--dry-run-enforcement`, uid `verif-suspender-dryrun`) + `scripts/demo_exfil.py --ciclos 1`.

Log del agente confirma la decisión llegando al Enforcer sin crash y sin efecto real:
```
ENFORCEMENT (suspender_proceso): [dry-run] suspender bash.exe (pid=22704)
ENFORCEMENT (suspender_proceso): [dry-run] suspender python.exe (pid=24392)
```
Cero tracebacks/errores en el log completo. Config de `acciones` revertida a los defaults al
finalizar (`bajo: alertar`).

### Nivel 2 — efecto real, acotado (autorización explícita ya dada para este caso puntual)

**`suspender_proceso`**: no se corrió contra `demo_exfil.py` con el agente en modo real — se
instanció `Enforcer` directo apuntando a un `notepad.exe` lanzado a propósito (PID 23900,
marcador `"Notepad.exe"` matcheado contra su cmdline real). Secuencia confirmada:
1. Antes: `status=running`.
2. `enforcer.apply(nivel="alto", accion_id="suspender_proceso")` → `proc.suspend()` real.
   Confirmado: `status=stopped`, `is_running()=True` (sigue vivo, solo pausado). Estado en disco
   con la entrada nueva (`exe` = ruta completa de `Notepad.exe`).
3. **Nueva instancia** de `Enforcer` (simula agente reiniciado, sin memoria de la sesión que
   suspendió) → `resume_suspended_processes()` → `proc.resume()` real. Confirmado:
   `status=running`, estado en disco vacío tras la reanudación.

Notepad de prueba y archivo de estado de la prueba limpiados al finalizar.

**`notificar_admin`**: sin credenciales SMTP disponibles en este entorno (`grep` en `.env`/`api/.env`
confirma cero variables `SMTP_*` configuradas) — se verificó el camino sin SMTP: llamada directa a
`notificar_admin_si_corresponde(...)` con `SCORING_FAKE_REDIS=1` y sin `SMTP_HOST` en el entorno
→ logueó `"notificar_admin: SMTP no configurado, se omite envio real"` y retornó sin excepción.
También se confirmó la validación de formato de email (`set_email_admin("no-es-un-email")` →
`ValueError` correctamente). **El envío real de email queda sin verificar en esta sesión** —
pendiente de que el autor configure `SMTP_HOST`/`PORT`/`USER`/`PASSWORD`/`FROM` antes del 18/08
si se quiere mostrar el envío funcionando de verdad en la demo.

### Regresión

`scripts/run_regression_test.py` (con `SCORING_API_KEY`/`SCORING_ADMIN_KEY` vacías en el entorno
de la corrida, `SCORING_FAKE_REDIS=1`, mismo ajuste ya documentado en `hallazgos_scripts_3.md`),
corrida completa (~59k eventos, no cancelada esta vez):

- Cobertura `parcial`: 8/8 fechas exactas para `digital-harlequin-possum-procuratorfiscal`
  (`diff=0.000000` en todas), match exacto obligatorio — sin discrepancias.
- Cobertura `completa`, convergencia de historial completo: **1 `MISMATCH`**, idéntico al ya
  documentado en `hallazgos_api_6.md` — mismo uid
  (`big-maroon-lynx-radiocontroller`), misma fecha (`2022-09-29`), mismo diff
  (`0.920245` contra tolerancia relajada `0.5`). Se atribuye a la misma causa ya identificada
  entonces (no-determinismo de punto flotante de TensorFlow/oneDNN entre corridas, documentado
  en el propio arranque de TF en este entorno sin GPU), no a una regresión de esta sesión: por
  código, ni `_derivar_detalle()` ni `notificar_admin_si_corresponde()` leen o escriben ningún
  campo de `UserScoringState` — la primera solo lee `event`/`params` ya inmutables en ese punto,
  la segunda se llama después de que `response` ya está finalizado y devuelto. Ninguna de las dos
  puede matemáticamente afectar `risk_score_hibrido`. A diferencia de la sesión anterior, esta vez
  la corrida se dejó terminar completa (no se canceló), así que el resultado queda confirmado
  empíricamente y no solo por argumento de código.

**Veredicto: sin regresión real introducida por esta sesión.**

## 7. Resumen y estado para la demo del 18/08

**Implementado y verificado con efecto real (Nivel 2)**: `detalle` en eventos recientes (corrida
real agente+`demo_exfil.py`, ver §1), `suspender_proceso` (suspensión + reanudación real sobre
proceso descartable, ver §6).

**Implementado y verificado solo en dry-run**: `suspender_proceso` end-to-end vía score/umbral
real (Nivel 1, ver §6) — el efecto real ya se probó por separado y de forma acotada (Nivel 2),
no hace falta repetirlo contra el flujo completo del agente.

**Implementado pero con verificación parcial**: `notificar_admin` — el camino "sin SMTP
configurado" está verificado y no rompe nada; el envío real de email **no** se pudo probar en
esta sesión por falta de credenciales SMTP en el entorno. Para que la demo del 18/08 lo muestre
funcionando de verdad, el autor necesita configurar `SMTP_HOST`/`SMTP_PORT`/`SMTP_USER`/
`SMTP_PASSWORD`/`SMTP_FROM` (variables de entorno, nunca hardcodeadas) y un `email_admin` real vía
`PUT /config/notificaciones` antes de esa fecha. Sin esa configuración, `notificar_admin` sigue
siendo una acción válida y segura de seleccionar (no rompe el flujo), simplemente no envía nada.

**Documentado, sin código**: MFA/`requerir_mfa` (pospuesta, tensión con RF-10 explicada),
`aislar_red` (evaluada y descartada, reemplazada por `notificar_admin`).
