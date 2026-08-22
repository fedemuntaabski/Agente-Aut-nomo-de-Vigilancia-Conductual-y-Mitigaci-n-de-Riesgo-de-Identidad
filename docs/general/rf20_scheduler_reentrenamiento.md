# RF-20 — scheduler/disparador de reentrenamiento

Rama: `feature/rf20-scheduler-reentrenamiento` (creada desde
`feature/rf19-adapter-clue-combinado`). Nada commiteado.

## Alcance de esta sesión

Dar efecto real a `reentrenamiento_automatico` (antes un campo Pydantic
leído y descartado, ver `docs/general/diagnostico_rf19_20_21_reentrenamiento_automatico.md`):
un loop periódico en la API decide, con `periodo_dias`/`ventana_horaria`
(RF-18) ya existentes, cuándo corresponde reentrenar y arma el subprocess
que correría el pipeline (`export_clue_combinado.py` + Fase1-6). RF-21
(comparar métricas y hacer hot-swap de `artifacts.py` en la API viva)
queda explícitamente fuera — el scheduler solo dispara y registra, nunca
recarga modelos.

No se corrió Fase1-6 real (minutos-horas de cómputo, sobreescribe
`scripts/models/*`). Se validó la lógica de decisión contra Redis/Postgres
reales y se corrió una prueba de wiring del subprocess con un comando
corto/fallido (no la pipeline real), confirmada por el autor.

## Qué se implementó

- `api/app/scoring/config_store.py`: `get_reentrenamiento_automatico()` /
  `set_reentrenamiento_automatico()`, mismo patrón read-modify-write que
  `periodo_dias`/`ventana_horaria` sobre la key Redis
  `scoring:config:reentrenamiento`.
- `api/app/scoring/schemas.py` + `routes.py`: `GET`/`PUT
  /config/reentrenamiento` hacen round-trip completo de los 3 campos (antes
  el flag se leía y se tiraba).
- `api/app/scoring/history_store.py`: `get_ultimo_reentrenamiento()`
  (última fila de `historial_reentrenamientos`) y `contar_eventos_crudos()`
  (`COUNT(*)` de `eventos_crudos`).
- `api/app/scoring/reentrenamiento_scheduler.py` (nuevo, import-light a
  propósito — solo stdlib):
  - `debe_reentrenar(ahora, periodo_dias, ventana_horaria, ultima_fecha, automatico)`:
    decisión pura. Historial vacío → tratado como vencido (no deja el flag
    inerte en un deploy nuevo). `ventana_horaria=None` → sin restricción.
  - `construir_comandos_pipeline()`: arma (no ejecuta) la cadena
    `export_clue_combinado.py` + `nbconvert --execute` sobre
    `Fase1_analisis.ipynb`→`Fase6_score_hibrido.ipynb`, cada uno con
    `--ExecutePreprocessor.timeout=-1` (precedente Fase5).
  - `ejecutar_pipeline_reentrenamiento(comandos=None)`: corre cada paso
    como proceso de SO separado (`asyncio.create_subprocess_exec`, no
    bloqueante) — aislado del proceso que sirve `/eventos` por el
    conflicto de import TensorFlow/pandas en Windows. `comandos`
    inyectable solo para pruebas de wiring.
  - `loop_reentrenamiento_periodico()`: chequea cada
    `INTERVALO_CHEQUEO_SEGUNDOS` (=300, fijo). Check-then-sleep. `except
    Exception` amplio por tick (es una `asyncio.Task` fire-and-forget sin
    supervisor).
- `api/app/scoring/main.py`: `lifespan` arranca el loop como
  `asyncio.create_task(...)` después de `load_artifacts()`, y lo cancela
  limpio en un `finally` — primer cleanup real que tiene este `lifespan`
  (antes terminaba en `yield` sin nada después) y primer job periódico
  real de toda la API (confirmado por grep: cero
  `asyncio.create_task`/`APScheduler`/`BackgroundTasks`/`cron` previos en
  `api/`/`agent/`).
- `CLAUDE.md`: glosario (`ventana_horaria`/`reentrenamiento_automatico`
  reescrito con el mecanismo real), restricciones conocidas (RF-19/RF-20
  implementados, RF-21 sigue afuera), configuración fija vs. runtime
  (`reentrenamiento_automatico` a la lista runtime-editable,
  `INTERVALO_CHEQUEO_SEGUNDOS` a la de constantes fijas), y la línea
  obsoleta de "cuándo pedir confirmación al autor" corregida.

## Bug real encontrado y corregido en la validación

`historial_reentrenamientos.created_at` es `TIMESTAMPTZ` — Postgres lo
devuelve tz-aware (UTC). `datetime.now()` (usado para `ahora`) es naive.
La primera corrida de la validación end-to-end contra Postgres real
crasheó:

```
TypeError: can't subtract offset-naive and offset-aware datetimes
```

en `_periodo_vencido`. Sin esa validación contra datos reales (en vez de
solo datetimes sintéticos), este bug habría llegado a producción: el loop
real habría muerto en el primer tick con `reentrenamiento_automatico=True`
y al menos una fila ya en la tabla.

Fix: `_a_naive_local(dt)` en `reentrenamiento_scheduler.py` — convierte a
hora local (`dt.astimezone().replace(tzinfo=None)`) antes de comparar, en
vez de tratar el UTC de Postgres como si ya fuera hora local (que
introduciría un sesgo de varias horas, aceptable para un umbral en días
pero incorrecto de todos modos).

## Escenarios de decisión probados (resultados reales)

### Parte A — lógica pura, sin I/O (`debe_reentrenar` standalone)

11/11 PASS:

| Caso | Resultado |
|---|---|
| `automatico=False` (con cualquier otro input) | `False` ✓ |
| historial vacío (`ultima_fecha=None`) | `True` (vencido) ✓ |
| período no vencido (5/30 días) | `False` ✓ |
| período vencido (31/30 días) | `True` ✓ |
| ventana normal `09:00-18:00`, dentro (14:30) | `True` ✓ |
| ventana normal, fuera (20:00) | `False` ✓ |
| ventana cruza medianoche `22:00-02:00`, dentro (01:00) | `True` ✓ |
| ventana cruza medianoche, fuera (12:00) | `False` ✓ |
| combinado (ventana + vencido) | `True` ✓ |
| `ultima_fecha` tz-aware (UTC), vencido | `True` ✓ (regresión del bug) |
| `ultima_fecha` tz-aware (UTC), reciente | `False` ✓ (regresión del bug) |

### Parte B — contra Redis (Upstash) y Postgres (Supabase) REALES, sin mocks

4/4 PASS. `reentrenamiento_automatico`/`periodo_dias`/`ventana_horaria`
pisados vía los setters reales y restaurados al final (`try/finally`).
`ultima_fecha` leída de `historial_reentrenamientos` real, salvo el
escenario (a) — ver nota de contaminación abajo.

- **(a)** `automatico=True` (real) + ventana `00:00-23:59` (real, cubre
  ahora) + `ultima_fecha=None` (**simulado**, representa deploy nuevo — la
  tabla ya no estaba vacía al momento de esta corrida) → `True` (dispara)
  — PASS
- **(b)** `automatico=True` (real) + ventana `01:00-01:05` (real, NO cubre
  ~19:09 UTC) + `ultima_fecha` real → `False` — PASS
- **(c)** `automatico=True` (real) + ventana cubre ahora (real) +
  `periodo_dias=30` (real) contra `ultima_fecha` real (de hace minutos) →
  `False` (no vencido) — PASS
- **(d)** `automatico=False` (real) → `False` — PASS

Config real restaurada al final, confirmado con lectura posterior:
`periodo_dias=30`, `ventana_horaria="02:00-04:00"`,
`reentrenamiento_automatico=False` (idéntico al estado inicial).

### Ruteo HTTP — `GET`/`PUT /config/reentrenamiento`

Confirmado con `TestClient` real (`with TestClient(app) as client:`,
mismo patrón que `scripts/run_regression_test.py`; lifespan real corrió,
scheduler incluido): `PUT` con `reentrenamiento_automatico` invertido se
refleja en la respuesta del propio `PUT` y en un `GET` posterior; se
restauró al valor original y se confirmó con un último `GET`. PASS.

## Confirmación: NO se corrió Fase1-6 real

`construir_comandos_pipeline()` arma la cadena real pero **nunca se
invocó** esta sesión. Cero archivos tocados en `scripts/models/*` ni
`models/score_hibrido/*`.

## Prueba de wiring ejecutada (confirmada por el autor — NO es Fase1-6 real)

`ejecutar_pipeline_reentrenamiento(comandos=...)` corrida una vez, con
`comandos` reemplazado por un único paso de prueba:

```python
[sys.executable, "-c", "print('wiring-test RF-20, no es Fase1-6 real'); sys.exit(1)"]
```

(sale con `returncode=1` a propósito). Resultado real:

- El subprocess corrió como proceso de SO separado, imprimió su output, y
  `ejecutar_pipeline_reentrenamiento` devolvió
  `exito=False, detalle="fallo en paso '...python.exe' (returncode=1)"`.
- `contar_eventos_crudos()` real devolvió `1` (estado real de
  `eventos_crudos` en ese momento).
- Se insertó una fila real en `historial_reentrenamientos`:
  `actor="scheduler-automatico"`, `cantidad_eventos=1`,
  `variacion_metrica="no capturada — ver hallazgo RF-21 en el diagnostico previo, Fase4/5 no persisten metricas todavia"`
  (string exacto pedido, sin inventar un número).
- Cero archivos tocados en `scripts/models/*`/`models/score_hibrido/*` — el
  comando de prueba no toca disco.

## Estado de `historial_reentrenamientos` después de la sesión

Tabla vacía al empezar (0 filas) → **3 filas** al terminar:

1. `actor="validacion-rf20"` — fila de marca de la primera corrida de la
   validación end-to-end (crasheó por el bug de timezone antes de imprimir
   resultados, pero el insert de esa corrida ya había ocurrido).
2. `actor="validacion-rf20"` — misma fila de marca, segunda corrida (antes
   de simplificar el script para no reinsertar en corridas siguientes).
3. `actor="scheduler-automatico"` — fila real de la prueba de wiring.

Append-only por diseño, mismo criterio que `eventos_crudos`/`drift_alerts`
— no se borró ninguna. Identificables por `actor`
(`validacion-rf20`/`scheduler-automatico`), ninguna es un reentrenamiento
real.

## Nota de contaminación entre corridas

La primera corrida de la validación B insertó una fila real ANTES de
crashear por el bug de timezone. Por eso, en la segunda corrida, el
escenario (a) ("historial vacío → vencido") ya no se podía reproducir
contra el estado real sin insertar otra fila más — se simuló
`ultima_fecha=None` explícitamente ahí (única pieza no-real de los 4
escenarios de la Parte B, marcada como tal en el script). El resto es
100% real.

## Qué no se hizo (a propósito)

- RF-21: comparación de métricas + hot-swap de `artifacts.py` en el
  proceso vivo de la API. El scheduler nunca recarga modelos.
- Correr Fase1-6 real sobre `clue_combinado.json` (paso manual, ya
  documentado en `docs/general/rf19_adapter_clue_combinado.md`, sigue sin
  ejecutarse).
- No se commiteó ni pusheó nada.
