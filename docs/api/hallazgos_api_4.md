# Hallazgos y changelog de sesión — API (PDP), serie 4

Sesión del **2026-08-05** (posterior a la serie 3, mismo día), previa a la entrega del 50%
(18/08). Alcance: **verificación end-to-end de RF-17** después de que el autor aplicara a mano la
migración 002 en el SQL Editor de Supabase. Cero cambios de código funcional en `agent/`,
`api/app/**.py` o `frontend/src/`; el único archivo de código tocado es la migración `.sql`
(ver §7).

Continúa directamente de `docs/api/hallazgos_api_3.md`, que cerró con la conectividad a Postgres
resuelta pero la tabla `historial_politicas` inexistente → `list_audit_entries()` con
`UndefinedTable`, `GET /config/auditoria` degradando a `postgres_ok:false` y toda escritura de
auditoría perdiéndose en silencio.

## 1. Qué se cambió (por el autor, antes de esta sesión)

En el SQL Editor de Supabase, a mano:

1. El contenido de `api/app/scoring/sql/002_create_historial_politicas.sql` (tabla + índice).
2. Un `ALTER TABLE historial_politicas ENABLE ROW LEVEL SECURITY;` que **no estaba** en el
   archivo versionado. Esa divergencia archivo↔base se corrigió en esta sesión (§7).

Sin cambios en `.env`, ni en la config de Upstash, ni en artefactos de modelo.

## 2. Estructura real de la tabla en la base — coincide con la migración

Script temporal en el scratchpad (no versionado), mismo patrón que la serie 3: `load_dotenv()`
del `.env` de raíz **antes** de importar, porque `history_store.py:17` lee `SUPABASE_DB_URL` a
nivel de módulo. Corrido con `.venv/Scripts/python.exe`, solo `SELECT`s.

**Columnas** (`information_schema.columns`, schema `public`):

```
{'column_name': 'id',          'data_type': 'bigint',                   'is_nullable': 'NO',  'column_default': "nextval('historial_politicas_id_seq'::regclass)"}
{'column_name': 'form',        'data_type': 'text',                     'is_nullable': 'NO',  'column_default': None}
{'column_name': 'actor',       'data_type': 'text',                     'is_nullable': 'YES', 'column_default': None}
{'column_name': 'before_json', 'data_type': 'jsonb',                    'is_nullable': 'YES', 'column_default': None}
{'column_name': 'after_json',  'data_type': 'jsonb',                    'is_nullable': 'NO',  'column_default': None}
{'column_name': 'created_at',  'data_type': 'timestamp with time zone', 'is_nullable': 'NO',  'column_default': 'now()'}
```

Las 6 columnas esperadas, en orden, con los tipos y la nullability exactos del `.sql`
(`BIGSERIAL PK`, `form NOT NULL`, `actor` nullable, `before_json` nullable, `after_json NOT NULL`,
`created_at TIMESTAMPTZ NOT NULL DEFAULT now()`). Cero columnas de más.

**Índices** (`pg_indexes`):

```
historial_politicas_pkey           CREATE UNIQUE INDEX ... USING btree (id)
idx_historial_politicas_created_at CREATE INDEX ... USING btree (created_at DESC)
```

El índice pedido existe **y conserva el `DESC`**, que es lo que importa: `list_audit_entries()`
ordena por `created_at DESC` (`history_store.py:169`).

**Tablas presentes en `public`:** `historial_politicas`, `historial_scores` — la primera ya no
falta (en la serie 3 la enumeración devolvía solo `['historial_scores']`).

## 3. RLS — habilitado, sin políticas, sin romper el acceso de la API

```
{'relname': 'historial_politicas', 'relrowsecurity': True, 'relforcerowsecurity': False, 'owner': 'postgres'}
pg_policies WHERE tablename='historial_politicas' -> (0 filas)
SELECT current_user, session_user -> {'current_user': 'postgres', 'session_user': 'postgres'}
PostgreSQL 17.6 on x86_64-pc-linux-gnu
```

Lectura de esto, que es exactamente el comportamiento buscado:

- `relrowsecurity=true` → RLS habilitado.
- **0 políticas** → para cualquier rol sujeto a RLS (`anon`, `authenticated`, las claves públicas
  de Supabase) la tabla **deniega todo**: sin política que permita, no hay fila visible ni
  insertable. Es el default deseado para una tabla de auditoría.
- `relforcerowsecurity=false` **+** `owner='postgres'` **+** `current_user='postgres'` → la
  conexión de la API entra como owner y **no** está forzada a RLS, así que mantiene acceso
  completo. Esto es lo que hace que RLS "on sin políticas" no rompa nada del lado del PDP
  (confirmado empíricamente en §5: se insertó y se leyó sin tocar ninguna política).

Consecuencia práctica: la superficie de exposición vía API pública de Supabase (`SUPABASE_ANON_KEY`
del `.env`) queda cerrada para esta tabla, mientras que el camino legítimo (API → Session Pooler
como `postgres`) sigue funcionando. `historial_scores` no fue tocada en esta sesión y sigue sin
RLS.

## 4. Re-prueba de lo que fallaba en la serie 3

| Prueba | Serie 3 (antes) | Serie 4 (ahora) |
|---|---|---|
| `list_audit_entries(limit=5)` in-process | `psycopg2.errors.UndefinedTable: relation "historial_politicas" does not exist` | **OK**, `type=list len=0` en **0.211 s**, sin excepción |
| `GET /config/auditoria` (API real, pre-escritura) | `{"items":[],"postgres_ok":false}` | **`{"items":[],"postgres_ok":true}`**, 200, 0.236 s |

`len=0` / `items:[]` es el resultado correcto en ese momento: la tabla se acababa de crear
(`SELECT count(*) -> 0`). Lo que cambió es que **ya no hay excepción**, que es lo que la ruta usa
para distinguir "sin historial" de "Postgres caído" (`routes.py:232-236`).

API levantada como en la serie 3, sin `--reload`:
`cd api && ../.venv/Scripts/python.exe -m uvicorn app.scoring.main:app --port 8001`.

## 5. Escritura end-to-end — la fila **sí** persiste

### 5.1. Hallazgo previo: ningún `PUT /config/*` audita por sí solo

Antes de diseñar la prueba: **ninguno de los tres `PUT /config/*` llama a `write_audit_entry()`**
(`routes.py:181`, `195`, `209` — solo persisten en Redis vía `config_store`). El único caller
server-side es `POST /config/auditoria` (`routes.py:220-226`). La auditoría es *client-triggered*:
el frontend dispara ese POST en el `onSuccess` de cada mutación de config
(`frontend/src/lib/auditLog.ts:30-38`, invocado desde `useUmbrales.ts:13`, `useAcciones.ts:13`,
`useReentrenamiento.ts:13`).

Por eso la prueba replica el **par** PUT + POST tal como lo emite el dashboard, no un PUT aislado
(un PUT aislado no habría escrito ninguna fila, ni antes ni después de la migración). Ver §6 para
la consecuencia arquitectónica.

### 5.2. Secuencia ejecutada

Endpoint elegido: `/config/reentrenamiento`, el menos crítico para la demo (no toca umbrales ni
mapeo de acciones; además su PUT no programa nada, `routes.py:211-212`). Todo con
`X-API-Key: <SCORING_ADMIN_KEY>` (key no transcrita).

```
GET  /config/reentrenamiento  -> 200  periodo_dias=30      (valor ORIGINAL)
PUT  /config/reentrenamiento  -> 200  periodo_dias=31      (valor de prueba)
POST /config/auditoria        -> 200  form=reentrenamiento, actor=verificacion-rf17
SELECT ... FROM historial_politicas   (evidencia, abajo)
PUT  /config/reentrenamiento  -> 200  periodo_dias=30      (REVERT)
POST /config/auditoria        -> 200  (auditoría del revert)
GET  /config/reentrenamiento  -> 200  periodo_dias=30      -> [REVERT OK] True
```

`before`/`after` se mandaron con el objeto completo de config, igual que hace React Query en el
dashboard (`periodo_dias` + `reentrenamiento_automatico` + `nota`).

### 5.3. La fila insertada, completa

```json
{
  "id": 1,
  "form": "reentrenamiento",
  "actor": "verificacion-rf17",
  "before_json": {
    "nota": "Preferencia de periodicidad. El reentrenamiento es manual: no hay pipeline de entrenamiento reutilizable en el repositorio.",
    "periodo_dias": 30,
    "reentrenamiento_automatico": false
  },
  "after_json": {
    "nota": "Preferencia de periodicidad. El reentrenamiento es manual: no hay pipeline de entrenamiento reutilizable en el repositorio.",
    "periodo_dias": 31,
    "reentrenamiento_automatico": false
  },
  "created_at": "2026-08-05T14:31:06.337397+00:00"
}
```

La fila del revert quedó como `id=2` (`before_json.periodo_dias=31 → after_json.periodo_dias=30`,
`created_at=2026-08-05T14:31:07.691487+00:00`). Ambas son cambios reales que efectivamente
ocurrieron, así que el rastro es consistente, no ruido.

Lo verificado acá: `write_audit_entry()` (`history_store.py:130-158`) **ya no falla en silencio**.
Antes su `except Exception: logger.exception(...)` tragaba el `UndefinedTable` y el endpoint
devolvía 200 igual — o sea el 200 del POST **no era** evidencia de persistencia. Por eso la
comprobación se hizo con un `SELECT` directo contra la tabla, no confiando en el status HTTP.

**Estado de la config de demo:** `periodo_dias=30`, idéntico al valor previo a la prueba
(confirmado por el `GET` final). Umbrales y acciones nunca se tocaron.

## 5.4. `GET /config/auditoria` post-escritura

```json
{
  "items": [
    {"form": "reentrenamiento", "actor": "verificacion-rf17",
     "before": {"periodo_dias": 31, ...}, "after": {"periodo_dias": 30, ...},
     "timestamp": "2026-08-05T14:31:07.691487+00:00"},
    {"form": "reentrenamiento", "actor": "verificacion-rf17",
     "before": {"periodo_dias": 30, ...}, "after": {"periodo_dias": 31, ...},
     "timestamp": "2026-08-05T14:31:06.337397+00:00"}
  ],
  "postgres_ok": true
}
```

200 en 0.220 s. Ya no es `[]`: 2 items, **más reciente primero** (el revert arriba), con el
renombre de campos que hace la ruta (`before_json→before`, `after_json→after`,
`created_at→timestamp`, `routes.py:237-246`). Esto es exactamente lo que consume
`AuditoriaPage.tsx` en el dashboard.

## 6. `GET /health` consolidado final

```json
{
  "status": "healthy",
  "artefactos_cargados": true,
  "redis_ok": true,
  "redis_modo": "real",
  "postgres_configurado": true,
  "postgres_ok": true,
  "detalle": {
    "isolation_forest": true,
    "scaler_isoforest": true,
    "lstm_autoencoder": true,
    "scaler_lstm": true,
    "type_encoding": true,
    "lstm_threshold": true,
    "config_score_hibrido": true,
    "train_references": true
  }
}
```

Todo en verde: 8/8 artefactos, Redis real (Upstash), Postgres configurado y respondiendo.

**Advertencia de interpretación, importante para no sobre-leer este endpoint:** el `postgres_ok`
de `/health` se prueba con `list_historial_uids(limit=1)` sobre **`historial_scores`**
(`routes.py:281`), no sobre `historial_politicas`. Por eso ya daba `true` en la serie 3, con la
tabla de auditoría inexistente. **El indicador real de RF-17 es el `postgres_ok` de
`GET /config/auditoria`**, que es el que pasó de `false` a `true` en esta sesión.

## 7. Estado de RF-17 — pasa a Implementado

| Componente RF-17 | Serie 3 (antes) | Serie 4 (ahora) |
|---|---|---|
| Conexión a Postgres real | ✓ conecta (Session Pooler) | ✓ sin cambios |
| Tabla `historial_politicas` | ✗ no existe | ✓ existe, 6 columnas + índice `created_at DESC` |
| RLS sobre la tabla | — | ✓ `relrowsecurity=true`, 0 políticas, owner con acceso |
| `list_audit_entries()` | ✗ `UndefinedTable` | ✓ devuelve `list`, 0.211 s |
| `GET /config/auditoria` | ✗ `postgres_ok:false` | ✓ `postgres_ok:true` |
| `write_audit_entry()` persiste | ✗ tragaba el error, escribía al vacío | ✓ fila real en la base (id=1, id=2) |
| Auditoría de políticas end-to-end | ✗ | ✓ escritura + lectura verificadas |

**RF-17: Parcial → Implementado.** La pestaña `/auditoria` del dashboard se puede mostrar en la
demo del 18/08 con confianza: ya no cae en el `ErrorState` de `AuditoriaPage.tsx:63`, y muestra
entradas reales persistidas en Supabase.

**Salvedades que conviene poder explicar si el evaluador pregunta** (no son bugs a arreglar hoy,
son límites conocidos del diseño actual):

1. **La auditoría depende del cliente.** Un `PUT /config/*` hecho por fuera del dashboard (curl,
   script, otro cliente) **no deja ningún rastro**, porque el POST de auditoría lo emite el
   frontend. Un enforcement server-side (llamar a `write_audit_entry()` dentro de cada PUT)
   cerraría el hueco, pero es un cambio de código funcional en la API — fuera del alcance de esta
   sesión de verificación.
2. **`actor` no está verificado.** Es una etiqueta que manda el cliente (en el dashboard, un hash
   FNV-1a no criptográfico de la key, `auditLog.ts:9-21`). No hay identidad real de usuario: es
   coherente con el supuesto ya documentado en `CLAUDE.md` de que no existe bootstrap de identidad.
3. **`write_audit_entry()` sigue siendo best-effort silencioso.** Si Postgres se cae, el POST
   devuelve 200 igual y la entrada se pierde sin aviso al cliente. Es deliberado (no tumbar el
   flujo de config por una falla de auditoría), pero significa que un 200 en `POST /config/auditoria`
   nunca es prueba de persistencia — de ahí que esta verificación se hiciera con `SELECT` directo.

## 8. Cambio de código de esta sesión

Único archivo de código modificado: `api/app/scoring/sql/002_create_historial_politicas.sql`, al
que se le agregó, con autorización explícita del autor, la sentencia que ya estaba aplicada en la
base pero no versionada:

```sql
ALTER TABLE historial_politicas ENABLE ROW LEVEL SECURITY;
```

Motivo: que el archivo reproduzca el estado real de la base si alguien recrea el proyecto desde
cero. Idempotente y **no se re-ejecutó nada** contra Supabase — el estado ya estaba aplicado.

## 9. Comandos corridos, en orden

```
.venv/Scripts/python.exe <scratchpad>/verif_rf17_step1.py   # §2, §3, §4 (list_audit_entries)
cd api && ../.venv/Scripts/python.exe -m uvicorn app.scoring.main:app --port 8001   # API, sin --reload
until curl -s http://127.0.0.1:8001/health; do sleep 1; done                        # espera arranque (~16s, TensorFlow)
.venv/Scripts/python.exe <scratchpad>/verif_rf17_step3.py   # §4 (HTTP), §5, §5.4, §6
```

`verif_rf17_step1.py` hace solo `SELECT`s (`information_schema`, `pg_indexes`, `pg_class`,
`pg_policies`) más `list_audit_entries()`. `verif_rf17_step3.py` usa `requests` contra
`127.0.0.1:8001` con `X-API-Key` leída del `.env`, y `get_engine()` para el `SELECT` de evidencia.
Ambos vivieron en el scratchpad temporal, no en el repo: son de un solo uso y quedan reproducibles
desde este documento. El proceso de uvicorn se apagó al terminar.

Archivos del repo modificados en esta sesión: `api/app/scoring/sql/002_create_historial_politicas.sql`,
`docs/api/dependencias_upstash_supabase.md`, este archivo y `docs/README.md`. Nada bajo `agent/`,
`api/app/**.py` ni `frontend/src/`.
