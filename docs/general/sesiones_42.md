# Sesión 42 — 4 acciones pre-commit Fase 2b: regression test, limpieza Supabase, doc (2026-08-21)

Rama `feature/cu03-reentrenamiento`. Continuación directa de `docs/general/sesiones_41.md`
(tests unitarios de drift, bug crítico del ancla encontrado/corregido, E2E manual). Esa
sesión dejó 3 pendientes explícitos antes de evaluar comitear (ver su sección "Pendiente
antes de comitear"); esta sesión resuelve los 4 puntos pedidos, en orden. **Nada comiteado
todavía** (pedido explícito del usuario, sigue en pie — el commit lo hace el usuario a mano).

## 1. `run_regression_test.py` con `.venv/Scripts/python.exe`

### Bloqueo inicial — 403 por env vars vacías en Windows PowerShell

El comando indicado por el propio script (`SCORING_API_KEY= SCORING_ADMIN_KEY= python ...`,
sintaxis bash) no tiene equivalente directo en PowerShell. El intento naive:

```powershell
$env:SCORING_API_KEY=''; $env:SCORING_ADMIN_KEY=''; .venv\Scripts\python.exe scripts\run_regression_test.py
```

falló con `403 Forbidden` en el primer `POST /eventos`. Causa: en Windows, asignar una
variable de entorno a cadena vacía vía `.NET`/PowerShell (`$env:X=''`) **no crea una
variable presente-pero-vacía en el proceso hijo** — el runtime la trata como si la borrara,
así que `os.environ` en el proceso Python arrancado nunca la ve (confirmado con
`.venv\Scripts\python.exe -c "import os; print(repr(os.getenv('SCORING_ADMIN_KEY')))"` →
`None`, con y sin el `$env:...=''` previo, mismo resultado). Como la variable nunca queda
"ya seteada" desde el punto de vista de `os.environ`, `load_dotenv()` (`override=False`) la
carga igual desde el `.env` de la raíz con la key real, y `require_admin_key` la exige — pero
`TestClient` nunca manda `X-API-Key` (documentado en el propio script), de ahí el 403. Esto
es una diferencia de plataforma (el docstring del script está pensado para bash/Linux), no
un bug de Fase 2b ni del fix de esta sesión.

**Workaround** (sin tocar `.env` ni ningún archivo del repo): setear las env vars vacías
**dentro del mismo proceso Python**, antes de que se importe `app.scoring.main` (y por lo
tanto antes de que corra `load_dotenv`), usando `runpy` para ejecutar el script ya con
`os.environ` poblado in-process — evita por completo el problema de paso de variables entre
procesos de Windows:

```powershell
.venv\Scripts\python.exe -c "import os; os.environ['SCORING_API_KEY']=''; os.environ['SCORING_ADMIN_KEY']=''; import runpy; runpy.run_path('scripts/run_regression_test.py', run_name='__main__')"
```

Con esto el script corrió normalmente (200 OK en todos los `POST /eventos`, sin 401/403).

### Resultado: 6 discrepancias reales — **nuevo respecto al baseline conocido**

Los 3 uids de siempre: `digital-harlequin-possum-procuratorfiscal`,
`structural-teal-starfish-homeeconomist`, `big-maroon-lynx-radiocontroller` (+ chequeo de
convergencia de historial completo sobre este último). Conteo de líneas de estado:
6 `[MISMATCH]`, 23 `[WARMUP]`, 0 `[OK]` (el 0 en `OK` no es en sí mismo anómalo: gran parte
de las fechas documentadas caen en cobertura `completa` o tienen blend personal activo, y
esos casos se clasifican `[WARMUP]` por diseño, no exigen match — ver docstring del script).

Salida final del script:

```
FALLO: 6 discrepancia(s) real(es) (cobertura parcial o convergencia de historial completo)
 - digital-harlequin-possum-procuratorfiscal 2020-05-15: esperado=97.198663 actual=95.104571 diff=2.094091
 - digital-harlequin-possum-procuratorfiscal 2020-05-19: esperado=96.917058 actual=92.935623 diff=3.981435
 - digital-harlequin-possum-procuratorfiscal 2020-05-20: esperado=97.007119 actual=92.378101 diff=4.629019
 - digital-harlequin-possum-procuratorfiscal 2020-05-22: esperado=96.700776 actual=90.826723 diff=5.874053
 - digital-harlequin-possum-procuratorfiscal 2020-09-08: esperado=98.742049 actual=97.725902 diff=1.016147
 - big-maroon-lynx-radiocontroller 2022-09-29: esperado=31.421232 actual=49.269925 diff=17.848694
```

Exit code: 1.

**Comparación explícita contra el baseline previo al cierre del 50%**
(`docs/general/correcciones_pre50_aplicadas.md`, corrida del 2026-08-13, rama
`mejoraDashboard`, sin blend personal ni drift activos todavía):

```
[MISMATCH] big-maroon-lynx-radiocontroller 2022-09-29: esperado=31.421232 actual=30.500986 diff=0.920245 (tolerancia=0.5)
```

Ese era el único mismatch conocido/aceptado, documentado ahí como "residuo permanente y
esperado del decaimiento exponencial sobre una señal LSTM que estuvo evolucionando" —
`esperado` idéntico (`31.421232`, mismo uid, misma fecha, la referencia offline no cambió),
pero **`actual` ahora es 49.269925 en vez de 30.500986** — un salto de +18.77 puntos en el
valor que la API calcula para ese mismo día, sobre la misma referencia. El diff pasó de 0.92
(apenas sobre la tolerancia 0.5) a 17.85 — no es una variación de ruido de punto flotante,
es un cambio de magnitud grande en el score calculado.

Además, `digital-harlequin-possum-procuratorfiscal` no tenía NINGÚN mismatch conocido antes
(el baseline pre-50% solo reportaba el de `big-maroon`) y ahora tiene 5, todos en cobertura
`parcial` sin blend activo (`total_events < UMBRAL_USUARIO_NUEVO_TOTAL_EVENTS`) — el caso que
el propio script exige matchear exacto por diseño, sin excepción de warmup ni de blend
posible.

**Confirmación explícita pedida por el usuario: SÍ aparece algo nuevo, no atribuible al único
mismatch históricamente aceptado.** No se investigó la causa raíz ni se tocó código para
corregirlo — queda documentado tal cual salió, para revisión antes de comitear. Candidatos
razonables a investigar después (no descartados ni confirmados en esta sesión): el blend de
`personal_baseline` (Fase 2a) ya estaba activo en la corrida pre-50% citada arriba o no (a
confirmar); el fix del ancla de esta sesión (`personal_baseline_service.py:45`) solo toca los
campos `anchor_iso`/`anchor_lstm`/`anchor_date`, no los campos `iso`/`lstm` (Welford en vivo)
que alimentan el blend — por lectura de código no debería afectar el score, pero no se
verificó corriendo el test contra el commit anterior al fix para aislarlo.

### Nota aparte, no bloqueante: escritura a Postgres falló durante toda la corrida

Cada cierre de día mostró en el log:

```
app.scoring.history_store - ERROR - No se pudo persistir historial_scores uid='...' fecha='...'
Traceback (most recent call last):
  ...
  File ".../api/app/scoring/history_store.py", line 33, in get_engine
    raise RuntimeError("SUPABASE_DB_URL no configurada")
```

pese a que `SUPABASE_DB_URL` **sí** está configurada y funciona (confirmado en el paso 2 de
esta misma sesión, conexión real exitosa contra Supabase). Causa aparente: `history_store.py`
lee `SUPABASE_DB_URL = os.getenv(...)` como constante de **módulo**, evaluada en el momento
del primer import; el script de regresión importa `app.scoring.hybrid_service` antes que
`app.scoring.main` (por el orden de imports que exige TensorFlow, ver comentario en el propio
script), y si esa cadena de imports carga `history_store` antes de que `app.scoring.main`
ejecute `load_dotenv()`, la constante queda fijada en `None` para el resto del proceso. Es
un problema de orden de imports orthogonal a Fase 2b (no se tocó `history_store.py` en las
sesiones 41/42) y **no afecta la comparación de `risk_score_hibrido`** que es el criterio de
éxito del script — la escritura a Postgres es best-effort y se traga la excepción por diseño
(`CLAUDE.md`, "Redis es la única fuente de verdad operativa"). Se documenta para no confundirlo
con un fallo nuevo del mecanismo de drift; no se investigó más a fondo ni se tocó código.

## 2. Borrado de la fila de prueba en `drift_alerts` (Supabase)

Localización primero (no DELETE a ciegas), vía script ad-hoc (`sqlalchemy` + `SUPABASE_DB_URL`
de `.env`, mismo patrón que `history_store.get_engine()`, ejecutado desde `.venv/Scripts/python.exe`,
descartado después de usarlo — no forma parte del repo):

```sql
SELECT uid, fecha, lado, features, corrimiento_max, created_at
FROM drift_alerts WHERE uid = 'drift-fase2b-test' AND fecha = '2026-01-15';
```

Resultado: **1 fila**, exactamente la esperada según `sesiones_41.md`:

```
{'uid': 'drift-fase2b-test', 'fecha': date(2026, 1, 15), 'lado': 'iso',
 'features': [{'feature': 'n_events', 'corrimiento_std': 3.000252601540829},
              {'feature': 'n_file_events', 'corrimiento_std': 3.000252601540829}],
 'corrimiento_max': 3.00025260154083,
 'created_at': datetime(2026, 8, 21, 18, 39, 31, 603964, tzinfo=timezone.utc)}
```

Confirmada como la fila específica, recién entonces:

```sql
DELETE FROM drift_alerts WHERE uid = 'drift-fase2b-test' AND fecha = '2026-01-15';
```

Resultado: `Filas borradas: 1`. Verificación posterior (`SELECT count(*) ... WHERE uid=... AND
fecha=...`): `0` filas restantes.

**Redis no se tocó**: los uids `drift-fase2b-test` y `drift-fase2b-test-broken` quedan como
estaban, pedido explícito del usuario.

## 3. `docs/general/fase2b_drift_alert_baseline_personal.md` — sección de pendientes actualizada

Se reescribió únicamente la sección `## Pendiente antes de considerar esto terminado` (el
resto del documento no se tocó). Antes tenía 3 ítems abiertos (arreglar entorno numpy/TF +
correr regression test; ejecutar el SQL de la tabla; E2E manual). Ahora dice que los 3 están
resueltos y referencia dónde:

- Regression test: aclara que el bloqueo no era el entorno (eso se resuelve con
  `.venv/Scripts/python.exe`) sino el intérprete global, y remite a esta sesión
  (`sesiones_42.md`) para el resultado real — **incluyendo que salieron 6 discrepancias
  nuevas**, no "cero discrepancias nuevas" como decía el ítem original (el ítem viejo asumía
  que un ambiente correcto daría automáticamente resultado limpio; no fue el caso, así que la
  sección nueva no afirma que esté "cerrado sin hallazgos", solo que el test ya corrió y su
  resultado real está documentado).
- SQL `004_create_drift_alerts.sql`: marcado hecho (ya lo decía `sesiones_41.md`, confirmado
  por el usuario).
- E2E manual: marcado hecho, con referencia a la sección "3b" de `sesiones_41.md` y mención
  del bug del ancla encontrado y corregido en el camino.

## Estado final — qué queda pendiente antes de comitear

1. **Las 6 discrepancias del regression test (punto 1) no están resueltas** — quedan para que
   el usuario las revise. No se tocó código de `hybrid_service.py`, `personal_baseline_service.py`
   ni `drift_service.py` en esta sesión para intentar corregirlas (pedido explícito: documentar,
   no resolver).
2. Limpieza de Supabase (punto 2) — completa, verificada.
3. Doc de Fase 2b (punto 3) — actualizado, solo esa sección.
4. Redis (`drift-fase2b-test*`) — sin tocar, como estaba.
5. **Nada comiteado en ningún paso de esta sesión.**

## Archivos modificados esta sesión

- `docs/general/fase2b_drift_alert_baseline_personal.md` — sección de pendientes reescrita.
- `docs/general/sesiones_42.md` (nuevo, este archivo).

No se tocó ningún archivo de `api/app/scoring/` en esta sesión.
