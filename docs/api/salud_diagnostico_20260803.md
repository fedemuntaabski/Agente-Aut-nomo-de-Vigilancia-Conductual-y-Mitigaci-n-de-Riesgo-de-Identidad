# Diagnóstico y fix de `/salud` (`GET /health`) — 2026-08-03

## Contexto

El autor vio `/salud` en el dashboard (`http://localhost:5173/salud`) mostrando
todo en verde y sospechó que algunos chequeos podían ser placeholders en vez
de verificaciones reales al momento de la consulta — especialmente relevante
porque todos los ensayos hasta ahora corrieron con `SCORING_FAKE_REDIS=1`.

Aclaración de nombres: `/salud` es solo el path de la ruta de React
(`frontend/src/App.tsx:75`); el endpoint real que consulta es
`GET /health` (`frontend/src/api/health.ts:5-7`), servido por
`api/app/scoring/routes.py`.

## Diagnóstico — estado ANTES del fix

### 1. Redis — chequeo real, pero no distinguía fake de real

`routes.py:230-234` (antes del fix) llamaba `get_redis_client().ping()` en
cada request — **esto sí era un chequeo real al momento de la consulta**, no
cacheado. El problema: `get_redis_client()`
(`api/app/scoring/redis_state.py:91-100`) devuelve una instancia de
`_InMemoryRedis` cuando `SCORING_FAKE_REDIS=1`
(`fake_redis_activo()`, `redis_state.py:85-88`), y
`_InMemoryRedis.ping()` (`redis_state.py:39-40`) **siempre devuelve `True`**.

Resultado: `redis_ok: true` era indistinguible entre "Redis real conectado" y
"stand-in en memoria activo". Como todas las sesiones de ensayo corrieron en
modo fake, la pantalla nunca mostró otra cosa que este falso-positivo de
"Redis real" — **sospecha del autor confirmada**.

### 2. Postgres — no chequeado en absoluto en `/health`

`/health` no mencionaba Postgres/Supabase de ninguna forma. Sí existe
conectividad real ya wireada en el proyecto:

- `api/app/scoring/history_store.py:16` — `SUPABASE_DB_URL = os.getenv(...)`
- `history_store.py:21-33` — `get_engine()`, motor SQLAlchemy cacheado con
  `pool_pre_ping=True`
- `history_store.py:74-88` — `list_historial_uids()`, usado por el endpoint
  `GET /usuarios/historial` (`routes.py:127-141`), que sí hace un chequeo
  real de Postgres (`postgres_ok`) pero acotado a esa ruta, no a `/health`.
- `history_store.py:36-71` — `write_closed_day()` (usado por
  `hybrid_service.py` al cerrar un día) traga cualquier error de Postgres
  silenciosamente — **por diseño**: Postgres es un mirror de historial no
  crítico, su caída nunca debe tumbar `POST /eventos`. No es un bug.

Como el motor de conexión ya existía y ya se reutilizaba en otra ruta, este
gap entraba en la categoría "chico y contenido" — **sospecha del autor
confirmada**, y se corrigió reusando la infraestructura existente (ver
abajo).

### 3. Artefactos ML — chequeo real, pero sobre memoria, nunca contra el filesystem

`routes.py:213-228` (antes del fix) no era hardcodeado ni una lista estática
fingiendo `OK`: cada entrada de `detalle` evaluaba de verdad el objeto
cargado (`artifacts.isolation_forest is not None`, `bool(artifacts.config)`,
`len(...) > 0`, etc.). Pero esos objetos vienen de
`get_artifacts()` (`api/app/scoring/artifacts.py:92-95`), que devuelve el
singleton `_artifacts` seteado **una sola vez** en `load_artifacts()`
(`artifacts.py:50-89`), llamado desde el lifespan de FastAPI al arrancar.

No había ningún `os.path.exists()` contra el filesystem al momento de la
consulta. Como la carga es todo-o-nada al arrancar (si falta un artefacto,
`load_artifacts()` levanta `FileNotFoundError` y el proceso ni siquiera
llega a aceptar requests), en la práctica los 8 items de `detalle` eran
`True` durante toda la vida del proceso una vez arrancado con éxito — nunca
detectaban que un archivo hubiera sido movido/borrado **después** del
arranque. **Sospecha del autor confirmada, con matiz**: no era hardcodeo, era
un chequeo real pero congelado al momento del arranque, no de la consulta.

## Fix aplicado

Los 3 gaps entraron en la categoría "chico y contenido" porque toda la
conectividad de base (cliente Redis, motor SQLAlchemy de Postgres, paths de
artefactos) ya existía y estaba wireada en el proyecto — el fix fue
exponerla en `/health`, no crear conectividad nueva.

### A. `api/app/scoring/artifacts.py`

Se agregó `ARTIFACT_PATHS: dict[str, Path]` con el path real de cada uno de
los 9 archivos (8 items de `detalle` + el path de `lstm_autoencoder.keras`,
que antes se cargaba vía `audit_common.load_autoencoder()` sin exponer su
path):

```python
ARTIFACT_PATHS = {
    "isolation_forest": scripts/models/isolation_forest.joblib,
    "lstm_autoencoder": scripts/models/lstm_autoencoder.keras,
    "scaler_isoforest": data/feature/scaler_isoforest.pkl,
    "scaler_lstm": data/feature/scaler_lstm.pkl,
    "type_encoding": data/feature/type_encoding.pkl,
    "lstm_threshold": scripts/models/lstm_threshold.pkl,
    "config_score_hibrido": models/score_hibrido/config_score_hibrido.json,
    "iso_train_reference": models/score_hibrido/iso_train_reference.pkl,
    "lstm_user_mean_error_train_reference": models/score_hibrido/lstm_user_mean_error_train_reference.pkl,
}
```

### B. `api/app/scoring/history_store.py`

Se agregó `postgres_configurado() -> bool` (`return bool(SUPABASE_DB_URL)`)
para distinguir "no configurado" (esperable en dev) de "configurado pero
inalcanzable" (problema real).

### C. `api/app/scoring/routes.py` — `health()`

- Cada entrada de `detalle` ahora es `<objeto cargado> and
  ARTIFACT_PATHS[...].exists()` — verificación real contra el filesystem en
  cada request, no solo el flag en memoria.
- `redis_modo: "real" | "fake"` — usa `fake_redis_activo()` (ya existía en
  `redis_state.py`, no se usaba en `/health`).
- `postgres_ok: bool` — reusa exactamente el mismo patrón try/except que ya
  usaba `/usuarios/historial` (`list_historial_uids(limit=1)` contra
  `SQLAlchemyError`/`RuntimeError`), sin duplicar lógica nueva.
- `postgres_configurado: bool` — informativo, ver arriba.

**Decisión de diseño explícita**: `status` (`healthy`/`degraded`) sigue
calculándose solo con `artefactos_cargados and redis_ok`, **sin incluir
Postgres**. Justificación: por arquitectura del proyecto (CLAUDE.md),
Postgres es un mirror de historial no crítico — su caída nunca debe tumbar
`POST /eventos` ni, por extensión, marcar el sistema entero como degradado
en el dashboard. `postgres_ok`/`postgres_configurado` quedan como campos
informativos aparte, no afectan `status`. Esto quedó confirmado en la
prueba: con Postgres inalcanzable, `status` se mantuvo `"healthy"`.

Todo el chequeo nuevo está envuelto en el mismo estilo de try/except que ya
degradaba a `False` sin levantar 500 — no se introdujo riesgo nuevo de
arranque roto.

### D. Frontend (solo refleja campos ya expuestos por la API, sin lógica nueva)

- `frontend/src/types/schemas.ts` — `HealthStatusSchema` extendido con
  `redis_modo`, `postgres_configurado`, `postgres_ok`, todos `.optional()`
  por prudencia (Zod no-strict ya toleraba campos nuevos sin romper el
  contrato existente).
- `frontend/src/pages/SystemHealthPage.tsx` — el label de Redis pasa a
  mostrar `OK (modo fake)` cuando `redis_ok && redis_modo === 'fake'`, `OK`
  si es real. Se agregó una línea nueva de Postgres al lado de
  Redis/Artefactos: `No configurado (dev)` si no hay `SUPABASE_DB_URL`, si
  no `OK`/`Caído` según `postgres_ok`.

## Verificación realizada

1. API levantada con `..\.venv\Scripts\python.exe -m uvicorn
   app.scoring.main:app --port 8001` y `SCORING_FAKE_REDIS=1` (mismo modo de
   todos los ensayos previos), puerto 8001 confirmado libre antes de
   arrancar. Startup limpio, sin errores.
2. `GET /health` respondió:
   ```json
   {"status":"healthy","artefactos_cargados":true,"redis_ok":true,
    "redis_modo":"fake","postgres_configurado":true,"postgres_ok":false,
    "detalle":{"isolation_forest":true,"scaler_isoforest":true,
    "lstm_autoencoder":true,"scaler_lstm":true,"type_encoding":true,
    "lstm_threshold":true,"config_score_hibrido":true,
    "train_references":true}}
   ```
   - `redis_modo:"fake"` ahora es explícito — antes era indistinguible de
     `"real"`.
   - `postgres_configurado:true` (el autor tiene `SUPABASE_DB_URL` en
     `.env` raíz) pero `postgres_ok:false` — el chequeo real detectó que
     Postgres no es alcanzable desde este entorno (posible proyecto Supabase
     pausado o restricción de red). **Esto es un hallazgo, no un bug del
     fix**: confirma que el chequeo es real (no siempre `True`) y que
     `status` se mantuvo `"healthy"` sin verse afectado — degradación
     graciosa confirmada, sin 500, sin tumbar el arranque.
3. Caso feliz de artefactos: los 8 `detalle[...]` dieron `True` con los
   archivos reales presentes — no se rompió lo que ya andaba.
4. Caso negativo (sin tocar archivos reales): script standalone que importó
   `ARTIFACT_PATHS` y comparó contra un path inventado
   (`isolation_forest_DOES_NOT_EXIST.joblib`) en el mismo directorio real —
   los 9 paths reales dieron `exists=True`, el inventado dio `exists=False`.
   Confirma que la lógica de `Path.exists()` distingue presente/ausente de
   verdad.
5. Proceso de prueba detenido al terminar (`taskkill /F /PID 11908`), puerto
   8001 confirmado sin `LISTENING` al cierre.
6. No se tocó el agente ni `demo_exfil.py` — no hacía falta para este fix.

## Qué queda pendiente / hallazgo abierto (no es parte de este fix)

`postgres_ok:false` en el entorno de desarrollo del autor con
`SUPABASE_DB_URL` configurada — el chequeo nuevo lo hizo visible por primera
vez (antes `/health` ni lo miraba). No se investigó la causa raíz (proyecto
Supabase pausado, credenciales vencidas, red/firewall) porque es un problema
de infraestructura externa, no de este fix de `/health`. Si esto afecta la
demo: como `status` no depende de Postgres, no debería impedir que el
dashboard general muestre `"healthy"` — pero si se quiere mostrar historial
cerrado (`GET /usuarios/historial`) en la demo, conviene confirmar
conectividad a Supabase antes.
