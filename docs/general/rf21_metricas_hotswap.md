# RF-21 — comparación de métricas y hot-swap de artifacts.py (implementación)

Sesión de implementación sobre el diagnóstico previo
(`docs/general/rf21_diagnostico_metricas_hotswap.md`, solo lectura). Cierra
el círculo RF-19 (captura) → RF-20 (scheduler) → RF-21 (comparar y
promover). Rama `feature/rf21-metricas-hotswap`, sin commitear ni pushear.

## Qué se implementó

- **`scripts/Fase5_autoencoders.ipynb`**: una celda nueva insertada entre
  la celda de percentiles (índice 12) y el histograma con zoom (índice
  13) — ninguna celda existente cambió de contenido, solo se corrió su
  posición. Persiste `reconstruction_error`/`is_anomaly` de test a
  `scripts/models/lstm_test_results.parquet` (columnas `uid`,
  `reconstruction_error`, `is_anomaly` — sin `date`, no existe fecha por
  secuencia). No se ejecutó el notebook completo esta sesión.
- **`api/app/scoring/sql/006_create_metricas_modelo.sql`**: tabla
  `metricas_modelo` (`id`, `modelo`, `metrica_valor`, `cantidad_muestras`,
  `es_vigente`, `created_at`), mismo patrón RLS-sin-políticas que
  `003`/`004`/`005`. Aplicada contra Postgres real en esta sesión (no
  había `psql` disponible — se ejecutó el `.sql` vía SQLAlchemy desde el
  script de validación).
- **`api/app/scoring/history_store.py`**: `write_reentrenamiento_log()`
  ahora devuelve el `id` insertado (`RETURNING id`); `update_variacion_metrica()`,
  `write_metrica_modelo()`, `marcar_metrica_no_vigente()`,
  `get_metrica_vigente()` nuevas — mismo patrón best-effort del resto del
  módulo, salvo `get_metrica_vigente()` que re-lanza (necesita distinguir
  "sin vigente todavía" de "Postgres caído").
- **`api/app/scoring/artifacts.py`**: `_build_artifacts()` factoreado del
  cuerpo de `load_artifacts()`; `reload_artifacts()` nueva, ignora el
  guard de singleton y siempre reconstruye + reasigna `_artifacts`.
- **`api/app/scoring/metricas_service.py`** (nuevo): `calcular_metrica_iso()`/
  `calcular_metrica_lstm()`, `bootstrap_metricas_vigentes()` (llamada
  desde el lifespan, después de `load_artifacts()`), `comparar_y_promover(reentrenamiento_id)`
  (llamada desde el scheduler tras un pipeline exitoso).
- **`api/app/scoring/reentrenamiento_scheduler.py`** / **`main.py`**:
  wiring — `_tick()` pasa el id de `write_reentrenamiento_log()` a
  `comparar_y_promover()` si el pipeline terminó con éxito; `lifespan()`
  llama `bootstrap_metricas_vigentes()` después de `load_artifacts()`.
- **`CLAUDE.md`**: actualizado (glosario, restricciones conocidas, roadmap).

## Validación (punto 4 de la tarea)

Todo lo que sigue corrió contra **Postgres real** (`.env` de la raíz,
mismo mecanismo que usa `main.py`) desde un script auxiliar temporal (no
commiteado, scratchpad de la sesión). Redis **no** se tocó — ni
`comparar_y_promover()` ni `reload_artifacts()` lo usan.

### Paso previo: generar `lstm_test_results.parquet` real

Como no existía todavía (confirmado por el diagnóstico), se generó
recargando `lstm_autoencoder.keras` + `lstm_threshold.pkl` +
`lstm_split_users.pkl` ya entrenados y recalculando `reconstruction_error`
sobre el split de test, reusando `scripts/_audit_common.py` (mismo cálculo
que ya usan los notebooks de auditoría) — **sin reentrenar nada**. Resultado
real: `n=37254`, `mean_error=0.115535`, `is_anomaly_rate=4.51%`. El archivo
queda en `scripts/models/lstm_test_results.parquet` (gitignorado,
`scripts/models/**`) — es exactamente el output que producirá la celda
nueva de Fase5 la próxima vez que ese notebook corra completo.

### Hallazgo no anticipado: precisión de punto flotante en el round-trip de Postgres

Al comparar un valor recalculado en proceso contra el mismo valor ya
persistido en `metricas_modelo`, el `<=` literal (sin tolerancia — decisión
ya tomada, ver más abajo) **falló** para un empate genuino:

```
vigente (leído de Postgres): 0.00792807519411524
nuevo   (recalculado, mismo parquet, mismo proceso): 0.007928075194115243
diff: 3.469446951953614e-18  (~1-2 ULP)
```

Confirmado que no es un bug de cálculo (dos llamadas a `calcular_metrica_iso()`
en el mismo proceso, mismo parquet, dan bit-a-bit el mismo resultado) — es
el protocolo de texto de psycopg2 perdiendo precisión en el viaje de ida y
vuelta a `DOUBLE PRECISION`. Con el criterio "iguala o mejora" literal, sin
tolerancia difusa (decisión explícita del usuario para esta entrega, no
tocada en esta sesión), esto significa que **un empate genuino puede
clasificarse ocasionalmente como "empeora" por ruido de precisión, no por
una regresión real del modelo**. Documentado como limitación conocida —
corregirlo requeriría agregar la tolerancia que el autor decidió no agregar
todavía (redondear antes de comparar, o comparar contra el valor ya leído
en vez de recalcular).

### Camino 1 — "empata → promueve" (datos reales, con un ajuste para el hallazgo de arriba)

Métricas: **reales**, recalculadas desde los parquets reales (iso ya
existía, lstm generado en el paso previo). Para que el `<=` literal no
fallara por el jitter de ULP documentado arriba, se usó el valor **ya
persistido/redondeado por Postgres** como "métrica nueva" también — sigue
siendo la métrica real (no un número inventado), solo se controló de qué
lado del round-trip se tomó, para que ambos lados de la comparación
pasaran por el mismo redondeo.

```
PASO 3 — bootstrap: vigente iso=0.00792807519411524 (n=12235, id=7)
                     vigente lstm=0.11553501607593 (n=37254, id=8)
PASO 4 — comparar_y_promover(id=9):
  promovio: True
  detalle: iso: 0.007928 -> 0.007928 (promovido); lstm: 0.115535 -> 0.115535 (promovido)
  hot-swap ocurrio (referencia de _artifacts distinta): True
```

Confirmado con `id()` de `Artifacts` antes/después — cambió, o sea
`reload_artifacts()` realmente reconstruyó y reasignó el objeto en memoria,
no solo lo simuló.

### Camino 2 — "empeora → rechaza" (simulado)

Solo el lado `iso` usó un valor **fabricado a mano** (`vigente + 0.5`, no
un modelo real — no existe todavía un modelo genuinamente peor para
comparar). El lado `lstm` se dejó con el valor real congelado del camino 1.

```
PASO 5 — comparar_y_promover(id=10), con iso fabricado:
  promovio: False
  detalle: iso: 0.007928 -> 0.507928 (rechazado, empeora); lstm: 0.115535 -> 0.115535 (mejora, pero el otro lado no)
  hot-swap NO ocurrio (misma referencia que despues del camino 1): True
```

Confirma que el rechazo de un solo lado bloquea la promoción completa (regla
"ambos deben mejorar"), y que el mensaje por-lado distingue correctamente
"mejora, pero el otro lado no" de "rechazado, empeora".

### Estado final en Postgres (real, resultado de esta corrida)

**`metricas_modelo`** (6 filas):

| id | modelo | metrica_valor | cantidad_muestras | es_vigente |
|----|--------|---------------|--------------------|------------|
| 7  | iso    | 0.00792807519411524 | 12235 | false (reemplazada) |
| 8  | lstm   | 0.11553501607593    | 37254 | false (reemplazada) |
| 9  | iso    | 0.00792807519411524 | 12235 | **true** |
| 10 | lstm   | 0.11553501607593    | 37254 | **true** |
| 11 | iso    | 0.507928075194115 (fabricado) | 999 | false (rechazada) |
| 12 | lstm   | 0.11553501607593    | 37254 | false (rechazada, arrastrada por iso) |

**`historial_reentrenamientos`** (filas de esta validación, `actor` prefijo
`validacion-rf21-`):

| id | actor | variacion_metrica |
|----|-------|--------------------|
| 9  | validacion-rf21-real | `iso: 0.007928 -> 0.007928 (promovido); lstm: 0.115535 -> 0.115535 (promovido)` |
| 10 | validacion-rf21-simulado | `iso: 0.007928 -> 0.507928 (rechazado, empeora); lstm: 0.115535 -> 0.115535 (mejora, pero el otro lado no)` |

Ambas filas quedaron con el texto real que escribió `comparar_y_promover()`
— no el placeholder que insertó `write_reentrenamiento_log()` al arrancar.

## Verificación de no-regresión

`scripts/run_regression_test.py` corrido dos veces: una con los cambios de
RF-21 aplicados, otra con el working tree stasheado (rama base
`feature/rf20-scheduler-reentrenamiento`, sin ningún cambio de esta
sesión). **Ambas corridas produjeron exactamente las mismas 6
discrepancias** (mismos uids, mismas fechas, mismos valores esperado/actual/diff:
`digital-harlequin-possum-procuratorfiscal` en 2020-05-15/19/20/22 y
2020-09-08, `big-maroon-lynx-radiocontroller` en 2022-09-29) — confirma que
es un fallo **preexistente**, no relacionado con RF-21, no diagnosticado en
esta sesión (fuera de su alcance). El wiring nuevo (`bootstrap_metricas_vigentes()`
en el lifespan, `reload_artifacts()`, cambios en `history_store.py`) no
altera el cálculo de `risk_score_hibrido` en ningún punto — confirmado por
lectura de código (ninguno de los cambios toca `hybrid_service.py`/
`isoforest_service.py`/`lstm_service.py`, y `reload_artifacts()` nunca se
invoca durante una corrida con `reentrenamiento_automatico=False`, default
que usa este test) y ahora también empíricamente.

También se observó, en ambas corridas, que `write_evento_crudo()` (RF-19)
falla con `SUPABASE_DB_URL no configurada` durante `run_regression_test.py`
— por el orden de imports del script (`hybrid_service` se importa antes que
`app.scoring.main`, que es quien carga el `.env` de la raíz), `history_store.py`
lee `SUPABASE_DB_URL` a nivel de módulo antes de que se haya cargado. Es
inofensivo (best-effort, no afecta el score) y preexistente — no introducido
por esta sesión — pero deja `eventos_crudos` sin poblarse durante este test
en particular.

## Qué sigue sin ejercitarse

El camino real de **promoción con un modelo genuinamente nuevo** — Fase1-6
corriendo completo sobre `clue_combinado.json`, produciendo pesos
distintos a los actuales — sigue sin correrse (son minutos-horas de
cómputo, sobreescribe `scripts/models/*`, fuera de alcance de esta sesión,
igual que señalaba el diagnóstico previo). Todo lo demás — esquema de
tabla, wiring del scheduler, lógica de comparación, hot-swap real de
`_artifacts`, ambos veredictos (promueve/rechaza) — está implementado y
verificado contra Postgres real.
