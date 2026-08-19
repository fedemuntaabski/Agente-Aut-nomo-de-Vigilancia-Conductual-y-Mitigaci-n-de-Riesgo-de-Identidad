# Sesiones transversales — resumen consolidado 11-20

Resumen consolidado de `sesiones_11.md` a `sesiones_20.md` (2026-08-08 a 2026-08-16),
reemplazando esos 10 archivos individuales. Cubre desde el cierre de hallazgos menores
pre-entrega hasta el arranque de la saga de escenas de demo adicionales. Cada sesión: qué se
hizo, bug encontrado y resolución, decisión que quedó tomada. Donde una sesión posterior corrige
a una de este rango, se indica explícitamente.

## Sesión 11 (2026-08-08) — Cierre de hallazgos menores + entorno roto reparado

**Cierra dos recomendaciones sin aplicar de `sesiones_7.md`/`sesiones_8.md`**: `uid` vacío ahora
rechazado con 422 (`min_length=1`) — de paso se encontró y limpió un uid fantasma `""` ya existente
en Upstash real; `email_admin` ahora puede volver a `null` vía `PUT` (antes daba 400). **Corrige a
`sesiones_10.md` §5**: verificado, tanto por código como en vivo (3 corridas), que **ni `DELETE`
ni `reset` limpian `notif_cooldown`** — la afirmación anterior de que `DELETE` sí lo hacía era
falsa; único mecanismo real es esperar los 600s. Investigó y descartó una supuesta migración a
Gmail SMTP (nunca existió en el repo, todo seguía en Mailtrap). Entorno de ejecución roto
encontrado y resuelto: el Python global tenía `numpy` corrupto (rompía TensorFlow) y faltaba
`psycopg2-binary`; se creó y pobló `.venv/` en la raíz (documentado como "en la práctica" el que se
usa desde entonces — **esa frase resultó imprecisa, corregida en `sesiones_13.md` §2**: el venv
estaba vacío hasta esta misma sesión).

## Sesión 12 (2026-08-08) — Amplía la muestra a 6 corridas limpias: recalibra el talking point

Continuación directa de la sesión 11: 3 corridas E2E adicionales con la config final, sumando a
las 3 de la sesión anterior para una muestra de 6. **Resultado: 6/6 aterrizan en `alto`, 0/6 en
`medio`**, sobre el umbral de decisión ya fijado (4/6) antes de correr. **Corrige el talking point
de "medio típico" documentado en `sesiones_9.md`**: se actualiza a "alto es el resultado típico".
No se investigó la causa del cambio de distribución respecto a la tabla histórica (aceptado como
la misma variabilidad ya conocida del Debouncer/ruido de apps reales). Documentos actualizados:
`guion_demo_50porciento_1.md` (tabla nueva "vigente", la vieja re-etiquetada histórica, sin
borrar ninguna) y `manual_demo_18082026.md`.

## Sesión 13 (2026-08-09) — 3 cabos sueltos: Escena 6 desactualizada, nota de entorno, mail rediseñado

**Corrige a `sesiones_12.md` §5** (Escena 6 del manual quedó sin actualizar al nuevo talking point
"alto") y **corrige a `sesiones_11.md`** (nota de entorno que afirmaba el `.venv` de raíz como "el
que efectivamente se usa en la práctica" sin aclarar que estaba vacío hasta esa sesión). Rediseño
del cuerpo del mail de `notificar_admin`: de un evento aislado con z-scores crudos a un mini-informe
con encabezado en lenguaje llano, rango del nivel (leído en runtime, no hardcodeado), listado de
hasta 20 eventos recientes humanizados, y features XAI humanizadas. Verificado en vivo con datos
reales de Redis — toda la información previa se preservó, solo se reformuló.

## Sesión 14 (2026-08-09) — Narrativa Gemini en el mail + límite de eventos configurable

Dos piezas: (1) límite de `scoring:{uid}:eventos` (hardcodeado en 20) se vuelve configurable vía
`GET/PUT /config/eventos`, default 30 — frontend quedó pendiente por no ser trivial. (2) sección
narrativa del mail generada por Gemini (`gemini-3.1-flash-lite`, fallback `gemini-2.5-flash`; un
modelo asumido como fallback en un plan anterior ya no existía — 404), con fallback obligatorio al
formato mecánico si Gemini falla. **2 bugs reales encontrados y corregidos en la misma sesión**:
(1) `GEMINI_API_KEY` nunca se cargaba porque el filtro de `api/.env` solo dejaba pasar claves
`SMTP_*` — fix de una línea. (2) `UnicodeEncodeError` al mandar el mail con narrativa de Gemini
(español con tildes/ñ) porque el mensaje se armaba como string ASCII crudo — fix con
`email.mime.text.MIMEText` + UTF-8. Verificado en vivo: narrativa de Gemini generada y mail
enviado. **§5.1 de esta sesión describió mal el nivel disparador ("bajo" en vez de "medio") —
corregido con nota al pie en `sesiones_15.md` §1**.

## Sesión 15 (2026-08-09) — 3 cabos sueltos + hallazgo: el mail nunca llegó a la bandeja

**Corrige a `sesiones_14.md` §5.1**: repetido el burst con trazabilidad completa, confirmado que
el mapeo vigente ya era `medio→notificar_admin` (no `bajo`) — la oración original estaba
simplemente mal escrita, el resto de la sección era correcto. Confirmado por lectura de código
(no se pudo forzar en vivo sin arriesgar cuota) que solo un HTTP 429 dispara el fallback de modelo
Gemini. Agregado apéndice de eventos crudos al mail con narrativa Gemini (antes solo tenía la
narrativa). **Hallazgo real, no resuelto en esta sesión**: el autor confirmó que ningún mail
llegó a la bandeja real pese a que Mailtrap respondía `250 Ok: queued` — diagnóstico SMTP crudo
confirmó que el servidor acepta y encola sin error; causa más probable, el dominio de envío
(`demomailtrap.co`) no está verificado y Mailtrap en modo test restringe la entrega real
silenciosamente. **Lección explícita que gobierna sesiones posteriores**: "logueó enviado" o
"SMTP devolvió 250" no es prueba de entrega real.

## Sesión 16 (2026-08-09) — Migración a Gmail SMTP, lista de emails, sección "Qué hacer ahora"

**Responde directamente al hallazgo sin resolver de `sesiones_15.md`**: migración de transporte
Mailtrap→Gmail (sin la restricción de destinatario único). `email_admin` único pasa a
`emails_admin` (lista), con frontend trivial de agregar (la plomería genérica ya existía).
Sección nueva "Qué hacer ahora" generada por Gemini (2-4 puntos accionables, reusando el catálogo
real de acciones) con fallback mecánico fijo. Verificado: primer intento con placeholders sin
cargar dio 535 (BadCredentials) capturado sin romper la request — sirvió como caso de prueba del
camino de fallo. Con credenciales reales cargadas por el autor, el envío no tiró excepción.
**Advertencia explícita dejada abierta**: esto tampoco es prueba de entrega real por sí solo (misma
lección de `sesiones_15.md`) — falta que el autor confirme en su bandeja real.

## Sesión 17 (2026-08-09) — Activa login admin/admin como gate obligatorio del dashboard

Evento clave: el login (piezas ya construidas pero desconectadas — `AdminKeyForm`, `useLogin`,
`POST /auth/login`) se convierte en gate obligatorio de las 7 rutas del dashboard. Backend no
necesitó ningún cambio (`admin`/`admin` ya funcionaba por default, sin shadowing gracias al fix de
`sesiones_8.md`). Frontend: `hasDashboardRole()` nuevo, `LoginPage.tsx` nuevo, rutas envueltas en
`ProtectedShell`. Catch encontrado antes de tocar código: `frontend/.env` ya tenía una key de
fallback seteada que hacía que `hasDashboardKey()` diera `true` sin loguearse nadie — por eso el
gate quedó sobre un flag de rol nuevo, independiente de la key. Botón de logout agregado a pedido
del autor durante la verificación (no estaba en el plan original, resultó trivial). Verificado en
vivo por el autor (sin tooling de browser automation en el entorno del agente): redirect a
`/login` sin sesión, login correcto/incorrecto, sesión persiste al recargar, logout funciona. El
gate es de UX/routing, no un mecanismo de seguridad nuevo — la autorización real sigue siendo el
`X-API-Key` del backend, sin cambios.

## Sesión 18 (2026-08-1x) — Diagnóstico "Connection refused" agente→API: puerto ya estaba bien

Pedido original: confirmar que el agente apuntaba mal (8001 vs. "la API real en 8000") y
corregirlo. **Diagnóstico invertido respecto al pedido**: `agent/config.py` ya apuntaba
correctamente a 8001 (puerto real usado en todos lados — Dockerfile, compose, frontend, docs).
`API_PORT=8000`/`API_URL=...8000` en el `.env` raíz eran variables inertes, solo leídas por
`legacy/app/config.py` (código muerto confirmado) — habían quedado desactualizadas sin afectar
nada del flujo real. El `Connection refused` reportado era operativo (la API no estaba escuchando
en el momento del intento), no un mismatch de configuración. Único cambio: `.env` raíz alineado a
8001 para eliminar la fuente de confusión a futuro — nada tocado en `agent/` ni `api/`.

## Sesión 19 (2026-08-1x) — Diagnóstico "score 93/alto persiste tras DELETE": cold-start, no residuo

Sospecha original: `DELETE /usuarios/{uid}` no limpiaba del todo el estado. Queries en vivo contra
Redis/Postgres reales confirmaron que el uid real del autor **no tenía ningún rastro** en ninguna
de las dos bases — descarta residuo para este caso. Causa real, confirmada reproduciendo en vivo
contra un uid recién confirmado limpio: el primer evento posteado ya daba score 93/`crítico`,
porque `regla_piso` fuerza el nivel a no bajar de "alto" apenas un modelo marca anomalía
independiente, y un usuario nunca antes visto en un horario estadísticamente atípico dispara esa
condición desde el evento #1 — comportamiento esperado de un modelo no supervisado sin baseline
propia, no un bug de limpieza. **Gap real sí encontrado y corregido**: `scoring:{uid}:notif_cooldown`
no se borraba ni en `DELETE` ni en `reset` (gap preexistente desde `sesiones_10.md`/confirmado en
`sesiones_11.md`) — cerrado agregando `delete_notif_cooldown(uid)` a ambos endpoints.

## Sesión 20 (2026-08-16) — Escena nueva: acceso a app no monitoreada (`AppAccessCollector`)

Arranca la saga de escenas de demo adicionales. `scripts/caso_app_no_monitoreada.py` nuevo, marcador
default `notepad.exe` (confirmado estable). Corrida de validación E2E: cold-start en `bajo`
(23.0), sube de forma asintótica y se estabiliza en `medio` (~53-60) tras ~15 ciclos de
apertura/cierre real, sin llegar nunca a `alto` en la ventana de prueba — `regla_piso` nunca se
disparó (contraste con un caso histórico "Alto" que dependía de un override de país/VPN activo en
simultáneo, no del evento de app solo). Efecto colateral documentado: el propio polling de
monitoreo del script genera procesos que `ProcessCollector` también reporta como ruido de fondo.
Ajuste aplicado: `--objetivo-nivel` default bajado de `alto` a `medio` (alcanzable en una toma
corta). **Confirmado también en esta sesión**: el override `alto→alertar` en `GET /config/acciones`
seguía activo en Redis real — sin resolver hasta `sesiones_25.md`.
