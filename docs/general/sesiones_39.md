# Sesión 39 — Cold-start: entorno real, validación en vivo en_aprendizaje, fix recurso sensible

Fecha: 2026-08-20. Rama `feature/cold-start`, sin commits (esta sesión tampoco commiteó nada —
los cambios de código quedan en el working tree para revisión antes de commitear).

Objetivo: (1) confirmar entorno + conectividad real Upstash/Supabase, (2) validar en vivo
`en_aprendizaje` (true→false a los 20 eventos), (3) fix de `en_aprendizaje()` para recurso
sensible. **Se completaron los 3 pasos**, con un bloqueo intermedio en el paso 1 que el usuario
resolvió durante la sesión (ver abajo).

---

## Paso 1 — Entorno

### 1.1 — Venv

`.venv-api` (mencionado en `docs/archivo/demo_50/scripts/README.md`, archivado/histórico) **no
existe en el repo**. Único venv real: `.venv` en la raíz. Versiones ya instaladas ahí —
coinciden exactamente con lo pedido como conocido-bueno, **no hizo falta instalar nada**:

| paquete | instalado |
|---|---|
| numpy | 1.26.4 |
| tensorflow | 2.16.1 |
| psycopg2-binary | 2.9.9 |
| redis | 5.0.0 |
| python-dotenv | 1.0.0 |
| httpx | 0.25.1 (pin correcto vs. starlette pineado) |
| fastapi | 0.104.1 |
| starlette | 0.27.0 |

### 1.2 — Bloqueo intermedio (resuelto por el usuario)

Primer intento de levantar la API (`uvicorn app.scoring.main:app --host 127.0.0.1 --port 8001`,
sin overrides de env) **falló al arrancar** — no por red ni por librerías, sino porque
`scripts/models/` no existía en disco (`isolation_forest.joblib`, `lstm_autoencoder.keras`,
`lstm_threshold.pkl`, `lstm_split_users.pkl` ausentes). Ese directorio está en `.gitignore`
(líneas 46/49/63: `*.joblib`, `*.keras`, `scripts/models/**`) — nunca versionado, se genera a
mano corriendo `Fase4_forest.ipynb`/`Fase5_autoencoders.ipynb`. Se reportó el bloqueo sin
inventar workaround (instrucción explícita del usuario); el usuario cargó la carpeta
`scripts/models/` manualmente y la sesión continuó.

Nota aparte, sin bloquear nada: al cargar el `.env` raíz, `python-dotenv` reporta "could not
parse statement" en 10 líneas (separadores `====` y comentarios humanos sin `#`) — `dotenv`
las saltea y carga bien el resto de las claves. Cosmético, no afecta la ejecución.

### 1.3 — Resultado real de conectividad (con artefactos ya presentes)

```
GET http://127.0.0.1:8001/health
{"status":"healthy","artefactos_cargados":true,"redis_ok":true,"redis_modo":"real",
 "postgres_configurado":true,"postgres_ok":true,
 "detalle":{"isolation_forest":true,"scaler_isoforest":true,"lstm_autoencoder":true,
 "scaler_lstm":true,"type_encoding":true,"lstm_threshold":true,
 "config_score_hibrido":true,"train_references":true}}
```
`redis_modo: "real"` confirma Upstash real (no el stand-in en memoria). `postgres_ok: true`
confirma Supabase real. Conectividad real end-to-end, confirmada, no asumida.

---

## Paso 2 — Validación en vivo de en_aprendizaje

### 2a — `scripts/ensayo_demo_pep.py` (offline, in-process, FakeRedis)

uid `ensayo-pep` (reset antes de correr → sin historial previo). Resultado: `en_aprendizaje`
= `si (1/20)` desde el evento 1, pasa a `no` automáticamente en el evento 20, sin ningún
trigger manual. **Confirmado, sin discrepancias.**

### 2b — Contra servidor real (mismo server del paso 1, Upstash/Postgres reales)

uid fresco `smoketest-coldstart-1787253128`, 24 eventos `process_started` (no sensible), vía
un snippet ad hoc con `agent.api_client.ScoringClient` (no se editó `scripts/simulate_day_pass.py`,
que no imprime `en_aprendizaje`/`total_events`):

```
 1  en_aprendizaje=True  total_events=1  ...
19  en_aprendizaje=True  total_events=19 ...
20  en_aprendizaje=False total_events=20 ...
24  en_aprendizaje=False total_events=24 ...
```
Mismo patrón que 2a, ahora contra Redis/Postgres reales. **Confirmado, sin discrepancias.**

### 2c — Frontend (no se pudo verificar visualmente)

No hay tool de browser/screenshot disponible en esta sesión (solo `WebFetch`, que trae el shell
vacío de una SPA React, no sirve para esto). **No se verificó visualmente** el badge
`LearningProgressBadge` — se deja constancia explícita en vez de asumir que "debería andar".
Por código ya se había confirmado (exploración previa) que el componente
(`frontend/src/components/LearningProgressBadge.tsx`) oculta la barra cuando
`totalEvents >= umbral`, consistente con el corte en 20 visto en 2a/2b — pero eso es lectura de
código, no confirmación visual en navegador.

Sin discrepancias en 2a/2b → se avanzó al paso 3.

---

## Paso 3 — Fix aplicado: recurso sensible fuerza en_aprendizaje=False

**Problema** (ya diagnosticado en `docs/general/sesion_cu04_en_aprendizaje.md:63-83`):
`en_aprendizaje()` no tenía la misma excepción que ya tiene `accion_id` para
`EVENTOS_RECURSO_SENSIBLE` — el badge podía decir "en aprendizaje" mientras ya se había
disparado `terminar_y_denegar` sobre un evento sensible.

**Cambios aplicados** (working tree, sin commit):

1. `api/app/scoring/redis_state.py:179-189` — `en_aprendizaje()` ahora toma
   `es_evento_sensible: bool = False`; si es `True`, devuelve `False` sin mirar `total_events`.
   Mismo patrón que ya usaba para `umbral` (evitar import circular): el caller decide el
   booleano.
2. `api/app/scoring/hybrid_service.py:211-213` — el `_mutate` que arma la respuesta de
   `POST /eventos` pasa `event["type"] in EVENTOS_RECURSO_SENSIBLE` (misma condición ya usada
   en la línea 189 para `accion_id`, sin duplicar la lista de tipos).
3. `api/app/scoring/routes.py` — import de `EVENTOS_RECURSO_SENSIBLE` agregado junto a
   `UMBRAL_USUARIO_NUEVO_TOTAL_EVENTS` (línea 36-40). `get_score` (línea ~123-127) y
   `list_usuarios` (línea ~237-241) pasan `state.continuity.last_type in
   EVENTOS_RECURSO_SENSIBLE` — no hay "evento actual" en esos dos GET, así que la señal es el
   tipo del último evento que actualizó el estado.

**Validación del fix** (contra servidor real, Redis/Postgres reales):

- uid fresco `smoketest-sensible-1787253232`, primer evento `file_created` (sensible):
  ```
  1 file_created en_aprendizaje=False total_events=1 umbral=20 nivel=critico accion=terminar_y_denegar
  2 file_created en_aprendizaje=False total_events=2 ...
  3 file_created en_aprendizaje=False total_events=3 ...
  ```
  `en_aprendizaje=False` desde el primer evento, con `total_events` bajo — exactamente el
  escenario que el fix corrige (`accion=terminar_y_denegar` ya se dispara, y ahora el badge no
  contradice eso). **Confirmado.**

- Regresión — re-corrida completa de `ensayo_demo_pep.py`: eventos no sensibles
  (`login_successful`, `app_enabled`, `app_disabled`) siguen mostrando `si (n/20)` hasta cruzar
  el umbral igual que antes del fix; eventos sensibles (`file_created`, `file_written`,
  `file_renamed`, `file_deleted`) ahora muestran `no` desde el primer evento de ese tipo, sin
  esperar a los 20. **Sin regresión en el comportamiento normal, fix funcionando como se
  esperaba.**

---

## Paso 4 — Hallazgo post-sesión: el fix del paso 3 no se veía en el dashboard, y su fix

No estaba en el plan original — surgió porque el usuario sí pudo hacer la verificación visual
que en el paso 2c yo no pude hacer (sin tool de browser).

### 4.1 — Cómo se encontró

El usuario levantó el frontend (`npm run dev`, puerto 5173) contra la API real de la sesión
(`localhost:8001`) y abrió `smoketest-sensible-1787253232` (el uid usado para validar el fix
del paso 3: 3 eventos `file_created`, `en_aprendizaje=false` confirmado por API). El dashboard
mostraba igual el badge **"En aprendizaje (3/20)"** — contradiciendo lo que la API ya devolvía.

### 4.2 — Causa raíz

`frontend/src/components/LearningProgressBadge.tsx` nunca leía el campo `en_aprendizaje` de la
API — recalculaba la visibilidad por su cuenta, comparando `totalEvents >= umbral` adentro del
componente. Para ese uid, `3 >= 20` es falso, así que el badge se mostraba sin importar lo que
la API dijera. El fix del paso 3 era correcto en la API, pero el frontend duplicaba la lógica de
decisión en vez de consumir el campo ya expuesto — exactamente el tipo de cosa que
`CLAUDE.md` pide evitar ("el frontend solo debe cambiar para reflejar información ya expuesta
por la API").

### 4.3 — Fix aplicado (working tree, sin commit)

- `frontend/src/components/LearningProgressBadge.tsx` — nueva prop `enAprendizaje: boolean`;
  la visibilidad ahora es `if (!enAprendizaje) return null` en vez de recalcular con
  `totalEvents`/`umbral` (esos dos se siguen usando solo para el texto "X/umbral" y la barra de
  progreso, no para decidir si se muestra).
- `frontend/src/components/UserScoreCard.tsx` — nueva prop `enAprendizaje:
  EventoScoreOut['en_aprendizaje']`, la pasa al badge.
- `frontend/src/pages/UserDetailPage.tsx` — pasa `data.en_aprendizaje` a `UserScoreCard`.
- `frontend/src/pages/UsersListPage.tsx` — pasa `u.en_aprendizaje` directo al badge en la
  tabla de usuarios.

`npx tsc --noEmit` sin errores tras el cambio.

### 4.4 — Confirmación

`GET /usuarios/smoketest-sensible-1787253232/score` (con `X-API-Key`) siguió devolviendo
`en_aprendizaje:false, total_events:3, umbral_aprendizaje:20`. El usuario refrescó la página de
ese uid en el dashboard real (localhost:5173 contra localhost:8001) y **confirmó visualmente que
el badge ya no aparece**. Cierra el hallazgo del paso 2c (sin tool de browser en esta sesión) y
el gap que dejaba abierto el fix del paso 3.

---

## Resumen de archivos modificados (sin commitear)

Backend:
- `api/app/scoring/redis_state.py`
- `api/app/scoring/hybrid_service.py`
- `api/app/scoring/routes.py`

Frontend:
- `frontend/src/components/LearningProgressBadge.tsx`
- `frontend/src/components/UserScoreCard.tsx`
- `frontend/src/pages/UserDetailPage.tsx`
- `frontend/src/pages/UsersListPage.tsx`

## Hallazgos/bloqueos no previstos

- `scripts/models/` ausente al arrancar la sesión (ver 1.2) — resuelto por el usuario, no por
  un workaround del agente.
- Warnings cosméticos de `python-dotenv` en el `.env` raíz (separadores `====` sin `#`) — no
  afectan la carga de variables reales, no se tocó el archivo.
- 2c (verificación visual del frontend) no se pudo hacer por falta de tool de browser en esta
  sesión — el usuario lo hizo manualmente y así surgió el hallazgo del paso 4.
- Paso 4 (badge del frontend ignorando `en_aprendizaje`) no estaba en el plan original — se
  encontró y arregló en la misma sesión, con confirmación visual del usuario.

## Servidor de prueba

Quedó un `uvicorn` corriendo en background (`127.0.0.1:8001`, contra Redis/Postgres reales,
con los fixes de backend aplicados) para seguir probando manualmente. No se detuvo al cierre de
la sesión; avisar si se quiere bajar.

## Estado final

Sesión completa: los 3 pasos del plan original + 1 hallazgo/fix adicional (frontend), todos
confirmados en vivo contra Redis/Postgres reales y visualmente en el dashboard. **Nada
commiteado** — 7 archivos modificados en el working tree (3 backend, 4 frontend), a la espera
de revisión del usuario antes de decidir el commit.
