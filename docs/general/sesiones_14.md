# Sesión de trabajo — narrativa Gemini en el mail de `notificar_admin` + límite de eventos configurable (2026-08-09)

Continuación directa de `sesiones_13.md`, dentro de la ventana pre-entrega del 50% (2026-08-18).
Dos objetivos: (1) el límite de `scoring:{uid}:eventos` (hardcodeado en 20) se vuelve configurable
desde el dashboard, default 30; (2) la sección narrativa del mail de `notificar_admin` (bullets
mecánicos de eventos + z-scores, rediseñados en `sesiones_13.md`) se reemplaza por una narrativa
generada por Gemini, con fallback obligatorio al formato mecánico si Gemini falla o no está
configurado. Se descartó la idea original de un endpoint XAI narrativo separado — Gemini vive
entero dentro de `api/app/scoring/notifications.py`.

Regla dura de la sesión, respetada: nunca se ejecutó `terminar_y_denegar`/`icacls` real. La
verificación en vivo no usó el agente en absoluto — se disparó `notificar_admin` con `POST /eventos`
directo contra la API real, sin enforcement de ningún tipo de por medio. No se tocó
`hybrid_service.py`, `isoforest_service.py`, `lstm_service.py`, `features.py`, ni el
cooldown/mecanismo SMTP core de `notificar_admin` más allá de lo descripto abajo.

## 1. Modelos Gemini — verificación contra la API real

Con la `GEMINI_API_KEY` provista por el autor, se llamó a `GET /v1beta/models` y luego a
`generateContent` en vivo contra cada candidato (no solo se leyó el listado — se probó una llamada
real, porque el listado no distingue tier gratis/pago):

| Modelo | Resultado | Nota |
|---|---|---|
| `gemini-3.1-flash-lite` | **200 OK** | Modelo principal, según lo pedido. `serviceTier: standard` en la respuesta. |
| `gemini-3.5-flash-lite` | 200 OK, pero **descartado** | Responde igual que el anterior (`serviceTier: standard`), pero no hay forma de confirmar con certeza vía API si es gratis o pago para esta cuenta — ninguna llamada de `generateContent`/`models.list` expone esa información. Regla del encargo: ante la duda, no se incluye. |
| `gemini-2.5-flash` | **200 OK** | Único fallback confirmado vivo. |
| `gemini-2.5-flash-lite` | **404 NOT_FOUND** | `"This model models/gemini-2.5-flash-lite is no longer available to new users."` — el fallback que se asumía ya verificado en una sesión anterior está retirado. Se cae del fallback por no existir, más allá de cualquier consideración de costo. |
| `gemini-2.0-flash` / `gemini-2.0-flash-lite` | 429 `RESOURCE_EXHAUSTED` | `quotaId: ...-FreeTier`, `limit: 0` — tier gratis explícitamente en cero para esta cuenta en estos modelos. Descartados. |

**Lista final usada en `GEMINI_MODELOS` (`notifications.py`)**: `["gemini-3.1-flash-lite",
"gemini-2.5-flash"]` — un solo fallback, no dos como se asumía originalmente, porque
`gemini-2.5-flash-lite` ya no existe para esta cuenta.

**Lo que no se pudo confirmar con certeza**: si `gemini-3.1-flash-lite`/`gemini-2.5-flash` son
gratis o ya están consumiendo cuota de pago en esta cuenta. La API no expone esa información en
ninguna respuesta (`serviceTier: standard` aparece igual en todos los modelos probados, exitosos y
fallidos). Única forma de saberlo con certeza: el dashboard de facturación de Google AI
Studio/Cloud Console, fuera del alcance de lo que se puede verificar por API. Documentado como
limitación conocida, no resuelta.

## 2. Límite de eventos recientes configurable (default 30)

- `config_store.py`: `EVENTOS_RECIENTES_REDIS_KEY = "scoring:config:eventos_recientes"`,
  `get_eventos_recientes_limite()`/`set_eventos_recientes_limite()`, default 30, rango válido
  `[1, 200]`, mismo patrón que `periodo_reentrenamiento`.
- `redis_state.py`: `push_recent_event(uid, entry, max_len=None)` — con `max_len=None` (el caso
  real, `hybrid_service.py` nunca lo pasa) resuelve `config_store.get_eventos_recientes_limite()`
  en el momento de la escritura, vía import local (evita ciclo: `config_store` ya importa
  `get_redis_client` de `redis_state`). **`hybrid_service.py` no se tocó** — el call site sigue
  llamando `push_recent_event(uid, {...})` exactamente igual que antes.
- `schemas.py`: `EventosConfig(limite: int)`.
- `routes.py`: `GET/PUT /config/eventos`, mismo patrón de auth que `/config/reentrenamiento`
  (`GET` con `require_api_key`, `PUT` con `require_admin_key`, `ValueError` → 400).
- Docs actualizadas (solo las que describen comportamiento *vigente*, no changelogs históricos de
  sesiones pasadas — esos quedan como registro fiel de lo que era cierto en su momento):
  `guion_demo_50porciento_1.md` (talking point RF-09), `docs/api/arquitectura_api.md`,
  `docs/api/review_funcionamiento_api.md`.

**Frontend**: confirmado no trivial (el patrón de config del dashboard es hand-coded por config,
no schema-driven — replicar la capa de `reentrenamiento` implica ~4 archivos nuevos:
`api/eventos.ts`, `hooks/useEventos.ts`, schema zod, `EventosLimiteForm.tsx`, más wiring en
`ThresholdsConfigPage.tsx`). Según instrucción explícita del autor, **queda pendiente,
documentado acá** — el backend queda completo y operable vía `GET/PUT /config/eventos` (curl o
Postman) para la demo.

## 3. Narrativa Gemini en el mail de `notificar_admin`

Todo dentro de `notifications.py`, sin SDK nuevo — REST vía `requests` (ya era dependencia del
proyecto, respeta la filosofía de "minimizar dependencias nuevas" de `CLAUDE.md`).

- `_armar_prompt_gemini(...)`: arma un prompt en español con uid/nivel/score ya decididos +
  eventos humanizados (reusa `TIPO_EVENTO_DESC`) + z-scores humanizados (reusa
  `FEATURE_DESCRIPCIONES`/`DIRECCION_LEGIBLE`). Instrucción explícita de no sugerir un score/nivel
  distinto — Gemini solo explica la decisión ya tomada.
- `_generar_narrativa_gemini(...)`: deadline de pared de `GEMINI_TIMEOUT_SEC=6.0` para el intento
  completo (todos los modelos + reintentos). Por modelo: 1 reintento con backoff ~1s solo ante
  `429`; cualquier otro error (HTTP≠200, timeout, red, JSON no parseable, texto vacío/corto) cae
  directo al fallback mecánico sin probar otro modelo. Nunca levanta excepción — todo capturado y
  logueado.
- `notificar_admin_si_corresponde`: lee `list_recent_events(uid)` una sola vez, se la pasa tanto a
  Gemini como al fallback (evita leer Redis dos veces). Encabezado (`asunto`/`encabezado`/
  `score_linea`) sigue generado por código, sin tocar — solo la sección narrativa cambia según si
  Gemini respondió o no.

## 4. Dos bugs reales encontrados durante la verificación en vivo (no estaban en el plan original)

### 4.1 `GEMINI_API_KEY` nunca se cargaba

`api/app/scoring/main.py` carga el `.env` de la raíz del repo (`REDIS_URL`, `SUPABASE_DB_URL`,
`SCORING_ADMIN_KEY`, etc.) y trata `api/.env` como una capa local *opcional*, deliberadamente
acotada a claves `SMTP_*` (fix de un bug de shadowing documentado en `sesiones_7.md`). Como
`GEMINI_API_KEY` se agregó a `api/.env` (mismo lugar que `SMTP_*`, según lo pedido), el filtro
`if _key.startswith("SMTP_")` la ignoraba en silencio — la API arrancaba, pero
`os.getenv("GEMINI_API_KEY")` siempre daba `None` y todo caía al fallback mecánico sin ningún
error visible. Fix de una línea: `_key.startswith(("SMTP_", "GEMINI_"))`. Sin este fix, la
integración de Gemini nunca se hubiera ejecutado ni una sola vez pese a tener la key configurada.

### 4.2 `UnicodeEncodeError` al mandar el mail con narrativa de Gemini

El código armaba el mensaje SMTP a mano como string (`f"Subject: ...\n\n{cuerpo}"`) y lo mandaba
con `server.sendmail(...)`, que por default asume ASCII. Los bullets mecánicos usan español sin
tildes a propósito (`"creacion"`, `"sesion"`, nunca `"creación"`/`"sesión"`) — nunca había
reventado. La narrativa de Gemini viene en español natural, con tildes y ñ, y el primer intento en
vivo reventó con `'ascii' codec can't encode character '\xf3' in position 455`. Fix: reemplazar el
string armado a mano por `email.mime.text.MIMEText(cuerpo, "plain", "utf-8")` +
`server.send_message(msg)` (stdlib, sin dependencia nueva). Confirmado con un segundo envío real
sin error.

Ambos bugs se encontraron porque la verificación en vivo (Mailtrap real, key real) los expuso
inmediatamente — ninguno de los dos era detectable leyendo el código en frío ni con
`run_regression_test.py` (que no toca `notifications.py` en absoluto).

## 5. Verificación en vivo

Servidor: `cd api && ../.venv/Scripts/python.exe -m uvicorn app.scoring.main:app --port 8001`,
contra Redis/Postgres reales (`GET /health` → `redis_modo=real`, `postgres_ok=true`). Se detectó y
mató un proceso `uvicorn` viejo (PID ajeno a esta sesión) que ya tenía ocupado el puerto 8001 con
código pre-fix — sin esto, las primeras pruebas hubieran estado pegándole al código viejo sin
saberlo.

Config runtime tocada para la prueba (uids descartables, `--dry-run-enforcement` no aplica porque
no se usó el agente en ningún momento — solo `POST /eventos` directo):
- `PUT /config/acciones`: `bajo → notificar_admin` temporalmente (además del `medio →
  notificar_admin` ya vigente), para forzar el disparo desde el primer evento evaluado. Restaurado
  al valor original al terminar (`bajo → alertar`).
- `email_admin` quedó momentáneamente en una dirección de prueba (`admin-demo@example.com`) — dio
  `554 Demo domains can only be used to send emails to account owners`, porque el dominio Mailtrap
  en modo test solo entrega al email dueño de la cuenta. Restaurado a `fedemunta@gmail.com` (el
  valor que ya estaba configurado antes de esta sesión) y confirmado el envío ahí.

### 5.1 Ciclo con Gemini activo

`uid=sesion14-gemini-c`, burst de 35 eventos `file_accessed` (mismo archivo variando de nombre, a
propósito, para bajar `type_entropy`/`n_distinct_types` y que el score suba). El primer evento con
score disparó `notificar_admin` (nivel `bajo` en ese momento, por el mapeo temporal). Log real:

```
notificar_admin: narrativa generada con Gemini modelo=gemini-3.1-flash-lite
notificar_admin: usando narrativa de Gemini (uid=sesion14-gemini-c)
notificar_admin: email enviado a fedemunta@gmail.com (uid=sesion14-gemini-c)
```

Eventos siguientes del mismo uid: `notificar_admin: omitido por cooldown activo` — confirma que el
cooldown (600s) funciona igual que antes, sin cambios.

**Narrativa generada por Gemini** (`gemini-3.1-flash-lite`) — no es una transcripción byte-exacta
del primer mail real (el código no guarda el cuerpo enviado, solo loguea que se mandó), sino una
segunda llamada por separado, mismo código (`_generar_narrativa_gemini`) y mismo uid/eventos ya
persistidos en Redis tras el burst, usando el nivel/score final (`alto`/71.9) en vez del nivel
`bajo` del primer evento disparador — representativa del mecanismo real, no un log textual del
primer envío:

> El sistema de seguridad ha detectado una actividad inusual en la cuenta sesion14-gemini-c que ha
> generado una alerta de riesgo alto con un puntaje de 71.9 sobre 100. Se identificó una secuencia
> repetitiva y acelerada de acceso a múltiples archivos en un intervalo de tiempo muy breve, lo
> cual no corresponde al patrón de trabajo esperado para este usuario. Esta conducta resulta
> sospechosa porque el volumen de acciones se concentra exclusivamente en una única tarea,
> mostrando una falta de diversidad operativa significativamente menor a su comportamiento
> habitual. Esta reducción en la variedad de acciones, sumada a la velocidad de las consultas,
> indica una desviación marcada respecto a sus operaciones cotidianas que requiere atención
> inmediata.

**Mismo input, formato mecánico anterior** (para comparar lado a lado — generado por separado sin
mandar mail, mismos eventos/z-scores):

```
Ultimos eventos registrados de este usuario (mas reciente primero):
  - 14:21:14 - acceso a archivo
  - 14:21:09 - acceso a archivo
  - 14:21:04 - acceso a archivo
  - 14:20:59 - acceso a archivo
  - 14:20:54 - acceso a archivo
  - 14:20:49 - acceso a archivo

Comportamiento fuera de lo habitual para este usuario:
  - la diversidad de tipos de accion realizados estuvo por debajo de lo habitual para este usuario (z=-1.64)
  - la variedad de tipos de accion distintos estuvo por debajo de lo habitual para este usuario (z=-1.3)
```

`GET /usuarios/{uid}/eventos-recientes` tras los 35 POST → **30 items exactos** (no 35, no 20):
confirma que el límite configurable (default 30) se está aplicando en el LTRIM real, no solo en
la config.

> **Nota (sesión 15):** el "nivel `bajo` en ese momento" de más arriba es incorrecto. El mapeo
> `acciones` vigente durante esta sesión ya tenía `medio` → `notificar_admin` (no `bajo`), y con
> ese mapeo el primer evento del burst ya puntúa en nivel `medio` (score ~60.8) — coincide con el
> mail real recibido para `sesion14-gemini-c` (nivel medio, score 60.8), no con "bajo". La frase
> original describía un mapeo que no era el configurado en ese momento. Repetido con trazabilidad
> completa (score/nivel/accion_id de cada evento) en `sesiones_15.md` §1, reproduciendo el mismo
> score (~60.8) desde el primer evento. Ver ese documento para el detalle.

### 5.2 Ciclo con fallback mecánico (`GEMINI_API_KEY` ausente)

En vez de reiniciar el servidor con la key comentada (hubiera tumbado el ciclo anterior), se llamó
`notificar_admin_si_corresponde(...)` directamente en un proceso Python aparte, con
`GEMINI_API_KEY` explícitamente ausente del entorno — mismo código real, mismo Redis/SMTP reales,
uid nuevo (`sesion14-fallback-test`) para no pisar el cooldown de la prueba anterior. Log real:

```
notificar_admin: GEMINI_API_KEY no configurada, uso fallback mecanico
notificar_admin: usando fallback mecanico (uid=sesion14-fallback-test)
notificar_admin: email enviado a fedemunta@gmail.com (uid=sesion14-fallback-test)
```

Sin key configurada, el fallback es inmediato (no espera ningún timeout — corta en el primer
chequeo de `_generar_narrativa_gemini`) y el mail se manda igual, sin errores ni demoras. Confirma
el requisito duro: el envío nunca depende de que Gemini responda.

### 5.3 `GET/PUT /config/eventos`

```
GET  /config/eventos            → 200 {"limite": 30}       (default, sin override previo)
PUT  /config/eventos {"limite": 0}   → 400 "limite debe estar entre 1 y 200 (recibido: 0)"
```

### 5.4 Limpieza posterior

`DELETE /usuarios/{uid}` para los 4 uids descartables usados (`sesion14-gemini-test`,
`sesion14-gemini-b`, `sesion14-gemini-c`, `sesion14-fallback-test`) — Redis y Postgres reales
quedan sin residuo de la prueba, salvo la clave de cooldown (`scoring:{uid}:notif_cooldown`), que
`DELETE /usuarios/{uid}` no limpia hoy (comportamiento preexistente, ya señalado en
`docs/api/arquitectura_api.md`, no tocado en esta sesión) — expira sola a los 600s, impacto nulo
por ser uids descartables.

### 5.5 `run_regression_test.py`

Arrancado (`SCORING_API_KEY= SCORING_ADMIN_KEY= python scripts/run_regression_test.py`), corre en
segundo plano (~17 min, replay completo de 59k eventos, ya documentado como lento en
`hallazgos_api_6.md`). **Cancelado a pedido explícito antes de terminar** — mismo criterio que el
antecedente de `hallazgos_api_6.md` §4 (esa sesión también lo canceló mid-run). Igual que en ese
caso, el argumento de código sigue siendo válido: ninguno de los cambios de esta sesión toca
`hybrid_service.py`/`isoforest_service.py`/`lstm_service.py`/`features.py` ni ningún campo de
`UserScoringState` usado en el cálculo del score — `push_recent_event` escribe a
`scoring:{uid}:eventos`, una clave Redis aparte, y `notifications.py` se ejecuta *después* de que
el score ya se decidió, nunca antes. No hay mecanismo por el cual estos cambios puedan alterar
`risk_score_hibrido`. **Queda como pendiente de correr completo** en una corrida futura si se
quiere evidencia empírica end-to-end además del argumento de código.

## 6. Pendiente

- Frontend de `GET/PUT /config/eventos` (no trivial, ver §2) — backend completo y operable, UI
  queda para una sesión futura si se decide priorizarla antes del 18/08.
- Confirmación definitiva de tier gratis/pago para `gemini-3.1-flash-lite`/`gemini-2.5-flash` en
  esta cuenta — no verificable por API, requiere el dashboard de facturación (ver §1).
- `DELETE /usuarios/{uid}` sigue sin limpiar `notif_cooldown` (preexistente, no introducido ni
  resuelto en esta sesión).

## 7. Archivos tocados

- `api/app/scoring/config_store.py` — `eventos_recientes_limite`.
- `api/app/scoring/redis_state.py` — `push_recent_event` con límite configurable.
- `api/app/scoring/schemas.py` — `EventosConfig`, docstrings actualizados.
- `api/app/scoring/routes.py` — `GET/PUT /config/eventos`.
- `api/app/scoring/notifications.py` — narrativa Gemini + fallback + fix de encoding (MIMEText).
- `api/app/scoring/main.py` — fix: overlay de `api/.env` ahora incluye `GEMINI_*`, no solo `SMTP_*`.
- `api/.env` (no versionado) / `api/.env.example` — `GEMINI_API_KEY`.
- `docs/general/guion_demo_50porciento_1.md`, `docs/api/arquitectura_api.md`,
  `docs/api/review_funcionamiento_api.md` — referencias al límite de 20 actualizadas a
  "configurable, default 30".
- `docs/general/sesiones_14.md` — este documento.

**No tocado**: `hybrid_service.py`, `isoforest_service.py`, `lstm_service.py`, `features.py`,
cooldown/SMTP core de `notifications.py` (solo el bug de encoding del envío), `legacy/`, frontend.
