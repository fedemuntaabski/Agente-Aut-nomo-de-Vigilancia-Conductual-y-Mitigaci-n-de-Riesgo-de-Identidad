# Hallazgos y changelog de sesión — API (PDP), serie 3

Sesión del **2026-08-05**, previa a la entrega del 50% (18/08). Alcance: **solo verificación**,
cero cambios de código funcional en `agent/`, `api/app/` o `frontend/src/`. Objetivo único:
confirmar que el nuevo `SUPABASE_DB_URL` (Session Pooler de Supabase) conecta de verdad contra
Postgres, después de que la sesión del 2026-08-04 dejara documentado que la conexión directa
estaba bloqueada por IPv6 (`docs/api/dependencias_upstash_supabase.md` §3.1).

Fuera de alcance explícito de esta sesión, por pedido: RF-17 end-to-end desde el dashboard
(crear/editar políticas) y `scripts/run_regression_test.py` (falta un artefacto para correrlo,
ya sabido).

## 1. Qué se cambió (por el autor, antes de esta sesión)

`SUPABASE_DB_URL` en el `.env` de la raíz pasó de la conexión **directa** al **Session Pooler**:

| | Antes (2026-08-04) | Ahora (2026-08-05) |
|---|---|---|
| Host | `db.kfpmfvrfggaqeeiyujnt.supabase.co` | `aws-1-sa-east-1.pooler.supabase.com` |
| Puerto | 5432 | 5432 (Session mode) |
| Usuario | `postgres` | `postgres.kfpmfvrfggaqeeiyujnt` |
| Familia IP | IPv6-only → sin ruta desde esta red | IPv4 |

La password **no** se transcribe en este documento ni en ningún otro archivo generado. Comando
usado para confirmar el host sin exponerla:

```
$ grep -o '@[^/]*' .env
@aws-1-sa-east-1.pooler.supabase.com:5432
@caring-caiman-181890.upstash.io:6379"
```

Contiene `pooler.supabase.com` y ya no aparece `db.<project_ref>.supabase.co` → punto 1 del
pedido confirmado. (La segunda línea es el host de Upstash, no de Postgres.)

## 2. Conexión cruda: `get_engine()` + `SELECT 1` — **conecta**

Script temporal en el scratchpad de la sesión (no versionado): `load_dotenv()` del `.env` de
raíz **antes** de importar el módulo, porque `api/app/scoring/history_store.py:17` lee
`SUPABASE_DB_URL` a nivel de módulo (`os.getenv`), no dentro de una función. Corrido con
`.venv/Scripts/python.exe`, con `psycopg2` real (no mock).

Salida exacta:

```
[cfg] user=postgres.kfpmfvrfggaqeeiyujnt  host=aws-1-sa-east-1.pooler.supabase.com:5432
[cfg] postgres_configurado=True
[eng] dialect=postgresql driver=psycopg2
[eng] psycopg2=2.9.9 (dt dec pq3 ext lo64) file=...\.venv\Lib\site-packages\psycopg2\__init__.py
[2] SELECT 1 -> 1  (1.138s)
```

- **Resultado del `SELECT 1`: `1`** (valor exacto, `repr()` del escalar devuelto).
- **1.138 s**, midiendo desde antes de `get_engine()` → incluye construcción del engine, resolución
  DNS, handshake TLS y el primer `connect()`. Las queries siguientes bajan a ~50 ms (ver §5).
- Driver confirmado real: `psycopg2 2.9.9` cargado desde el venv del proyecto.
- Comparación con 2026-08-04: aquella corrida no llegaba nunca a ejecutar SQL
  (`psycopg2.OperationalError: ... failed: timeout expired` a los ~3 s, el
  `connect_timeout` de `history_store.py:37`).

Datos extra del servidor, en la misma corrida:

```
[extra] version: 17.6
[extra] inet_server_addr: 2600:1f1e:90b:a702:4d61:440a:ba56:8539
[extra] current_user: postgres
```

Nota sobre `inet_server_addr()`: devuelve una IPv6 porque es la dirección del **backend de
Postgres visto desde pgbouncer**, dentro de la red de Supabase. El salto que importa —
cliente → pooler — es IPv4, que es justamente lo que destraba el bloqueo. `current_user` es
`postgres` (el pooler mapea `postgres.<project_ref>` al rol real).

## 3. Flujo real de la API — `list_historial_uids()` OK, `list_audit_entries()` falla

Las dos funciones que consumen `GET /usuarios/historial` y `GET /config/auditoria`, llamadas
directo (mismo script, misma sesión):

```
[3a] list_historial_uids(limit=1) -> ['big-maroon-lynx-radiocontroller']  (0.208s)
[3b] FALLO (0.253s)
```

**3a — `list_historial_uids(limit=1)`: OK.** Devuelve un uid real de la base, en 0.208 s.
Esto es exactamente el probe que usa `GET /health` (`routes.py:281`).

**3b — `list_audit_entries()`: falla, pero NO por la conexión.** Error exacto (raíz del
traceback, `history_store.py:176`):

```
psycopg2.errors.UndefinedTable: relation "historial_politicas" does not exist
LINE 3:         FROM historial_politicas
                     ^
```

y su envoltorio SQLAlchemy:

```
sqlalchemy.exc.ProgrammingError: (psycopg2.errors.UndefinedTable) relation "historial_politicas" does not exist
[SQL:
        SELECT form, actor, before_json, after_json, created_at
        FROM historial_politicas
        ORDER BY created_at DESC
        LIMIT %(limit)s
        ]
[parameters: {'limit': 50}]
```

Precedido del log propio del módulo, `No se pudo listar historial_politicas` — es el
`logger.exception(...)` de `history_store.py:178` antes del `raise` deliberado (línea 179).

**Hallazgo nuevo:** la migración `api/app/scoring/sql/002_create_historial_politicas.sql`
**nunca se aplicó** en la base real. Confirmado por enumeración directa del schema:

```
[tablas] ['historial_scores']
```

Sólo existe `historial_scores` (creada por `sql/001_create_historial_scores.sql`). El propio
`.sql` 002 lo dice en su comentario de cabecera: *"Ejecutar UNA VEZ manualmente (SQL editor de
Supabase o `psql "$SUPABASE_DB_URL" -f 002_create_historial_politicas.sql`)"* — no hay Alembic,
las migraciones son a mano, y esta quedó pendiente.

**Consecuencia silenciosa, no obvia:** `write_audit_entry()` (`history_store.py:130-158`) traga
su excepción igual que `write_closed_day()` (líneas 157-158). Es decir: hoy cada `PUT /config/*`
exitoso intenta auditar, falla contra la tabla inexistente, y **loguea sin romper nada** — la
auditoría de RF-17 se está escribiendo en el vacío sin que ningún endpoint devuelva error.

No se aplicó la migración en esta sesión: escribir en la base externa real es decisión del
autor, y el pedido era de solo verificación.

## 4. API real levantada + `GET /health` — `postgres_ok:true`

El puerto 8001 no estaba escuchando (`netstat -ano | grep 8001` → vacío), así que fue arranque,
no restart:

```
$ cd api && ../.venv/Scripts/python.exe -m uvicorn app.scoring.main:app --port 8001
```

(sin `--reload`, para dejar el log limpio). `api/.env` no existe, así que el `load_dotenv()` de
`api/app/scoring/main.py:17` resuelve al `.env` de la raíz — el mismo que se verificó en §1.
Arranque: 16 s hasta `Application startup complete` (carga de artefactos ML + TensorFlow).

Respuesta **completa** de `GET /health` (`curl -s http://127.0.0.1:8001/health`):

```json
{"status":"healthy","artefactos_cargados":true,"redis_ok":true,"redis_modo":"real","postgres_configurado":true,"postgres_ok":true,"detalle":{"isolation_forest":true,"scaler_isoforest":true,"lstm_autoencoder":true,"scaler_lstm":true,"type_encoding":true,"lstm_threshold":true,"config_score_hibrido":true,"train_references":true}}
```

```
[tiempo_total=1.467868s http=200]
```

- `postgres_configurado: true` ✓
- **`postgres_ok: true` ✓** — antes de esta sesión era `false` (ver
  `docs/api/salud_diagnostico_20260803.md:152` y `docs/api/hallazgos_api_1.md:86`).
- Bonus: `redis_modo: "real"` (Upstash) y los 8 artefactos ML en `true` — el sistema entero
  quedó verde en la misma corrida.
- El 1.47 s del primer `/health` es el arranque en frío del pool; las tres llamadas siguientes:
  `0.252s`, `0.248s`, `0.245s`.

### 4.1. Los dos endpoints que dependen de Postgres, vía HTTP real

Con `X-API-Key` (tier lectura, tomada del `.env`, no transcrita):

```
$ curl -s -H "X-API-Key: ***" "http://127.0.0.1:8001/usuarios/historial?limit=5"
{"items":[{"uid":"big-maroon-lynx-radiocontroller"},{"uid":"demo-pfi"},{"uid":"digital-harlequin-possum-procuratorfiscal"},{"uid":"structural-teal-starfish-homeeconomist"}],"total":4,"postgres_ok":true}
[total=0.255889s http=200]

$ curl -s -H "X-API-Key: ***" http://127.0.0.1:8001/config/auditoria
{"items":[],"postgres_ok":false}
[total=0.208606s http=200]
```

`GET /usuarios/historial` — **4 uids reales leídos de Postgres**, `postgres_ok:true`. Es la
pestaña "Con historial" del dashboard (`HistorialUsuariosPage.tsx:11-18`, que cortaba con
`ErrorState "Postgres no disponible..."` cuando el flag venía en `false`).

`GET /config/auditoria` — `postgres_ok:false`, por la tabla faltante de §3, no por la conexión.
La degradación de `routes.py:234-236` funciona exactamente como está documentada.

Contenido real de `historial_scores` (consulta directa, para saber qué se puede mostrar):

```
[historial_scores] filas: 1922
[historial_scores] rango fechas: (2017-07-07, 2026-07-29)
    {'uid': 'big-maroon-lynx-radiocontroller', 'n': 1909, 'desde': 2017-07-07, 'hasta': 2022-09-28}
    {'uid': 'demo-pfi', 'n': 2, 'desde': 2026-07-28, 'hasta': 2026-07-29}
    {'uid': 'digital-harlequin-possum-procuratorfiscal', 'n': 7, 'desde': 2020-05-15, 'hasta': 2021-02-16}
    {'uid': 'structural-teal-starfish-homeeconomist', 'n': 4, 'desde': 2017-12-11, 'hasta': 2017-12-14}
```

## 5. Comportamiento del pooler: latencias y warnings

Latencias medidas contra `sa-east-1` (mismo engine, `pool_size=2, max_overflow=3,
pool_pre_ping=True`, `history_store.py:32-38`):

```
[lat] SELECT 1 #1: 101.2 ms      (conexión ya abierta, primera query)
[lat] SELECT 1 #2: 50.1 ms
[lat] SELECT 1 #3: 48.6 ms
[lat] SELECT 1 #4: 51.8 ms
[lat] SELECT 1 #5: 55.5 ms
[lat] conexion nueva #1: 201.7 ms   (checkout del pool + pool_pre_ping)
[lat] conexion nueva #2: 201.1 ms
[lat] conexion nueva #3: 200.6 ms
```

Estable, sin outliers: ~50 ms por query sobre conexión viva, ~200 ms por conexión nueva. Es
RTT de red a São Paulo, no sobrecarga del pooler.

**Warnings: ninguno relevante.** Grep de `warn|error|prepared|duplicate|invalidat|Traceback`
sobre el log de uvicorn: los únicos matches son dos líneas informativas de TensorFlow al
arrancar (`oneDNN custom operations are on...`), más el `Traceback` del `UndefinedTable` de §3.
Cero warnings de SQLAlchemy o psycopg2.

Sobre la preocupación específica de prepared statements: **no aplica en Session mode.** El
problema típico (`prepared statement "S_1" already exists` / `DuplicatePreparedStatement`) es de
pgbouncer en **transaction mode** (puerto 6543), donde una conexión de cliente se multiplexa
sobre backends distintos entre transacciones. En Session mode (5432) la conexión backend queda
asignada a la sesión completa, así que el estado de sesión —prepared statements incluidos—
se preserva. Verificado empíricamente además de teóricamente: cero coincidencias en el log.

## 6. Estado de RF-17 después de esta sesión

**Antes (2026-08-04):** Parcial — *"código completo, verificación end-to-end contra Postgres
real sigue sin poder confirmarse desde esta máquina/red"*.

**Ahora (2026-08-05):** el bloqueo de conectividad **está resuelto y verificado**: engine crudo,
funciones del módulo y endpoints HTTP reales, todos contra la Supabase real vía pooler IPv4.

Queda un pendiente distinto, mucho más chico y accionable: **aplicar
`api/app/scoring/sql/002_create_historial_politicas.sql` a mano** en el SQL editor de Supabase.
Hasta que eso pase, `GET /config/auditoria` seguirá devolviendo `postgres_ok:false` y la vista
`/auditoria` del dashboard seguirá mostrando su `ErrorState` (`AuditoriaPage.tsx:63`), aunque
Postgres esté perfectamente sano.

Resumen del cambio de estado:

| Componente RF-17 | 2026-08-04 | 2026-08-05 |
|---|---|---|
| Conexión a Postgres real | ✗ timeout IPv6 | ✓ conecta (Session Pooler) |
| `historial_scores` legible | no verificable | ✓ 1922 filas, 4 uids |
| `postgres_ok` en `/health` | `false` | ✓ `true` |
| Tabla `historial_politicas` | no verificable | ✗ no existe (migración 002 pendiente) |
| Auditoría de políticas end-to-end | ✗ | ✗ (bloqueada solo por la tabla) |

## 7. Comandos corridos, en orden

```
grep -o '@[^/]*' .env                                    # §1
netstat -ano | grep 8001                                 # vacío -> API no corriendo
.venv/Scripts/python.exe <scratchpad>/verif_pooler.py    # §2, §3
cd api && ../.venv/Scripts/python.exe -m uvicorn app.scoring.main:app --port 8001   # §4
curl -s http://127.0.0.1:8001/health                     # §4
curl -s -H "X-API-Key: ***" "http://127.0.0.1:8001/usuarios/historial?limit=5"      # §4.1
curl -s -H "X-API-Key: ***" http://127.0.0.1:8001/config/auditoria                  # §4.1
.venv/Scripts/python.exe <scratchpad>/verif_pooler2.py   # §5, conteo de filas
```

Ambos scripts de verificación vivieron en el scratchpad temporal de la sesión, no en el repo:
son de un solo uso y quedan reproducibles desde este documento. Archivos del repo modificados en
esta sesión: solo `docs/api/dependencias_upstash_supabase.md`, este archivo y `docs/README.md`.
