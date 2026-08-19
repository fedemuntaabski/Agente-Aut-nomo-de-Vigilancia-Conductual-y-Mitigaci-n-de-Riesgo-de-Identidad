# Sesiones transversales — resumen consolidado 1-10

Resumen consolidado de `sesiones_1.md` a `sesiones_10.md` (2026-08-03 a 2026-08-08), reemplazando
esos 10 archivos individuales. Cubre desde el housekeeping inicial post-hallazgos hasta el cierre
de la ventana pre-entrega del 50% (18/08). Cada sesión: qué se hizo, bug encontrado y resolución,
decisión que quedó tomada. Donde una sesión posterior corrige a una de este rango, se indica
explícitamente con el archivo/sección que corrige.

## Sesión 1 (2026-08-03/04) — Docker, auditoría `.env`, cobertura RF/RNF, cierre de docs

Fix de `VITE_SCORING_API_KEY` en el compose (variable resultó muerta — el código usa
`VITE_SCORING_ADMIN_KEY`, que compose no reenvía; `api` del compose sigue sin arrancar por
`ModuleNotFoundError: _audit_common`, no arreglado, fuera de alcance). Auditoría completa de
archivos `.env` del repo: 5 archivos, sin duplicados aparentes en la pasada original — **esta
conclusión resultó incompleta**, corregida en la misma sesión (§5): `.env` raíz tenía
`SUPABASE_DB_URL` **duplicada** (valor real arriba, placeholder abajo sin comentar); `python-dotenv`
resuelve "última gana", así que el código siempre leía el placeholder. Corregido comentando la
línea duplicada; con el valor real activo, la conexión directa a Supabase seguía fallando por
timeout — diagnosticado como el endpoint de Supabase siendo IPv6-only sin ruta de red en el
entorno de desarrollo (no un `.env` mal completado). Auditoría de cobertura RF/RNF completa (16
Implementado/7 Parcial/4 No implementado de 27 RF) con gap principal en el módulo de
reentrenamiento (RF-19 a RF-22, sin pipeline invocable). Docker-compose corrido real: solo `redis`
y `frontend` arrancan, `api` no. Barrido de hardcodeo tipo `isLocalIP`: sin hallazgos accionables
nuevos.

## Sesión 2 (2026-08-03) — Ensayo E2E PEP/PDP y rate-limit del Debouncer

Ensayo E2E dry-run con `demo_exfil.py --ciclos 14 --vpn RU --vpn-desde-ciclo 7`: escaló a `alto`
(score ~70) y se estabilizó, nunca cruzó a `crítico`. Repetido sin dry-run (autorización puntual):
saltó directo de `medio` a `crítico` (score 97.72) en el mismo segundo, ejecutando enforcement real
(`terminar_y_denegar`: mató 2 procesos y denegó la carpeta vía `icacls`, incluso al propio agente)
— revertido con `--revert`, autorizado por el autor en el momento. **Bug encontrado y resuelto en
la misma sesión**: el no-determinismo entre las dos corridas "idénticas" se investigó aparte
(sección "Ensayo rate-limit") y se confirmó que el tope de 40 eventos/minuto del `Debouncer`
descartaba eventos de forma dependiente del timing exacto de cada corrida — cada corrida "idéntica"
en realidad veía un subconjunto distinto de eventos. Con el tope subido a 300, tres corridas dieron
trayectorias consistentes (banda de 3 puntos de score). Recomendación de subir el default de
`max_events_per_minute` de 40 a 180, aplicada en sesión aparte (`docs/agente/hallazgos_agente_1.md`
§3).

## Sesión 3 (2026-08-04) — Pre-entrega 50%: reproducibilidad, RF-11 real, Upstash, reorg de docs

Tres bloques: (A) reproducibilidad de la demo — 5 corridas del mismo comando dieron 3/5 `alto` y
2/5 `crítico` (rango de score consistente 88-93, nivel exacto variable); primer enforcement real
autorizado del proyecto, saltó directo a `crítico` (98.35) y ejecutó `terminar_y_denegar` real,
revertido con `--revert` verificado. (B) migración de Redis a Upstash real (`SCORING_FAKE_REDIS=0`)
— **bug encontrado, no corregido en esta sesión**: 20 `POST /eventos` concurrentes al mismo uid
dieron 3/20 fallos HTTP 500 (`max_retries=5` insuficiente contra latencia de red real de Upstash);
documentado, corregido en `sesiones_4.md`. (C) reorganización completa de `docs/general/` (10
archivos sueltos ad hoc) en series numeradas por componente (`hallazgos_<componente>_N.md`) más la
serie transversal `sesiones_N.md` — mapa viejo→nuevo completo documentado, sin pérdida de
contenido. Bloqueante de entorno resuelto de paso: `tensorflow` sin pin en `api/requirements.txt`
chocaba con la versión global del sistema; se creó `.venv-api/` aislado (recomendación de pinear
la versión en el requirements, no aplicada esta sesión).

## Sesión 4 (2026-08-04, tarde/noche) — Fix del gap de concurrencia Upstash + un archivo mal ubicado

**Cierra el bug documentado en `sesiones_3.md`** (concurrencia Redis real): `max_retries` subido de
5 a 20 con backoff aleatorizado en `redis_state.py:222-254`. Reverificado con 70/70 escrituras
concurrentes sin error en 3 corridas post-fix, más una demo real completa contra Upstash sin
errores 500. Estado final: RNF-07 sin gaps conocidos. Housekeeping: `docs/agente/hallazgos_agente_2.md`
(auditaba código de `api/app/scoring/`, no de `agent/`) se movió a `docs/api/hallazgos_api_2.md`
vía `git mv`, con referencias externas actualizadas (`CLAUDE.md`, un notebook, `docs/README.md`).

## Sesión 5 (2026-08-07) — `suspender_proceso`, `notificar_admin`, catálogo de acciones

**Corrección de alcance al inicio de la sesión**: el pedido original nombraba `aislar_red` como
tercera pieza, pero el cuerpo del pedido y la sección de trabajo futuro coincidían en
`notificar_admin` — confirmado con el autor antes de escribir código, `aislar_red` quedó
descartada. Agregado campo `detalle` a eventos recientes (deriva de campos ya existentes del
contrato, sin tocarlo). Acción nueva `suspender_proceso` (pausa reversible de procesos marcados,
estado persistido en disco, reanudación vía `--revert`) — verificada con efecto real sobre un
proceso descartable. Acción nueva `notificar_admin` (resuelta 100% en la API, no-op para el
agente): credenciales SMTP vía env vars, sin `SMTP_HOST` configurado solo loguea sin enviar.
**Verificación parcial**: sin credenciales SMTP disponibles en el entorno, el envío real de email
no se pudo probar esta sesión — **cerrado en `sesiones_6.md`**. MFA/`requerir_mfa` documentada como
pospuesta (tensión de diseño con RF-10, no solo falta de tiempo); `aislar_red` documentada como
evaluada y descartada. Catálogo completo de 6 acciones documentado. Regresión (`run_regression_test.py`,
corrida completa) confirmó el mismo mismatch ya conocido de no-determinismo de TensorFlow, sin
regresión nueva.

## Sesión 6 (2026-08-07) — Cierre de `notificar_admin`: SMTP real vía Mailtrap

**Cierra la verificación parcial dejada en `sesiones_5.md` §7**. Agregado bloque `SMTP_*` comentado
a `api/.env.example` (placeholders). Sin cambios en `notifications.py` — la implementación ya
seguía el patrón correcto. Hallazgo: Mailtrap Sending en modo test exige remitente bajo dominio
propio verificado; se usó el dominio demo compartido (`demomailtrap.co`), lo que además restringe
la entrega solo a la dirección dueña de la cuenta Mailtrap. Verificado en vivo: envío real sin
excepción, log confirma `email enviado`. Estado actualizado: `notificar_admin` pasa de
"verificación parcial" a "implementado y verificado con efecto real".

## Sesión 7 (2026-08-07) — Verificación pre-entrega: 3 hallazgos reales + 2 recomendaciones

Sesión de verificación de todo lo implementado hasta la fecha. **3 hallazgos reales encontrados**:
(1) `api/.env` reintroducido con placeholders rotos hace shadowing del `.env` raíz al arrancar
desde `api/` (`load_dotenv()` sin path) — afecta también `POST /auth/login`, que solo autentica con
el placeholder roto; **corregido de forma permanente en `sesiones_8.md` §1**. (2) mapeo
`nivel→acción` en Redis real tenía los 4 niveles apuntando a `alertar` (decisión explícita del
autor de dejarlo así por esta sesión) — **revertido al default diferenciado en `sesiones_8.md`
§2**. (3) `POST /eventos` acepta `uid=""` sin validar (crea usuario fantasma) — recomendación sin
aplicar. Contrato de API verificado en vivo: 21 endpoints reales (vs. 17 documentados en un
snapshot viejo), los 9 endpoints protegidos responden 401/403 correctamente. `email_admin` sin vía
de reset a `null` — segunda recomendación sin aplicar. `npm run build` limpio. Regresión: mismo
mismatch ya conocido, sin regresión nueva.

## Sesión 8 (2026-08-07/08) — Fix permanente de shadowing, mapeo diferenciado, merge de docs de login

**Cierra los 3 hallazgos de `sesiones_7.md`**. Parte 1: fix de código en `main.py` — carga
explícita del `.env` raíz por path absoluto, la capa local `api/.env` queda acotada a claves
`SMTP_*` únicamente (fix más estricto que "cargar root primero", porque sin el filtro
`ADMIN_PASSWORD` seguía filtrándose desde el placeholder roto). Verificado: login con
`admin`/default funciona, `redis_modo=real`. Mapeo `nivel→acción` restaurado al default de código
(`alto→terminar_procesos`, `crítico→terminar_y_denegar`), verificado con reproducción E2E mostrando
`accion_id=terminar_procesos` en `alto` por primera vez en una demo. Gap de auth de 9 endpoints
cerrado con evidencia real de prueba (401/403), no solo lectura de código. Los 2 hallazgos menores
de `sesiones_7.md` (uid vacío, `email_admin` sin reset) quedaron **sin aplicar**, documentados como
recomendación — **aplicados recién en `sesiones_11.md`**. Parte 2: actualización completa de los 6
documentos de "arquitectura vigente" (agente/api/frontend) contra el código real. Parte 3: fusión
de 3 logs de login en `docs/frontend/login_admin_gate_historia.md`, originales borrados tras
confirmar con el autor.

## Sesión 9 (2026-08-08) — Prep final: dry-run del guion + escenario `notificar_admin` aprobado

Dry-run completo del guion vigente: corrió sin roces, score final 89.7/`alto`/`terminar_procesos`
— cayó en `alto` (1/5 histórico) en vez del `medio` típico (4/5), dentro de la variabilidad ya
documentada. De 7 escenarios adicionales propuestos, **el autor aprobó solo `notificar_admin`**
(el resto — usuario baseline paralelo, panel de detalle, auditoría en vivo, `suspender_proceso` en
vivo, `/salud` como apertura, historial como paso fijo — quedó fuera de esta entrega). Se creó
`docs/general/manual_demo_18082026.md` como runbook operativo del día. **El talking point de "medio
típico" de esta sesión quedó desactualizado por `sesiones_12.md`** (recalibrado a "alto típico"
tras 6/6 corridas).

## Sesión 10 (2026-08-08) — Debounce de `notificar_admin`, mail enriquecido, remapeo `medio`

Motivación: `notificar_admin` no tenía cooldown (riesgo de spam si un nivel se sostenía varios
eventos). Implementado debounce de 600s (`scoring:{uid}:notif_cooldown`, implementado a nivel de
aplicación por no tener TTL nativo el stand-in fake). Mail enriquecido con explicación XAI (hasta 3
features por z-score) y timestamp, sin recomputar nada. Remapeo runtime `medio→notificar_admin`
(override en Redis, sin tocar el default de código). Verificación E2E bajo carga real: de ~329
eventos en `medio`, se mandó exactamente 1 mail, el resto correctamente omitido por cooldown.
**Hallazgo documentado que resultó incorrecto, corregido en `sesiones_11.md` §6**: esta sesión
afirmó que `DELETE /usuarios/{uid}` sí limpia `notif_cooldown` (a diferencia de `reset`) —
verificado como **falso** en la sesión siguiente, tanto por código como en vivo.
