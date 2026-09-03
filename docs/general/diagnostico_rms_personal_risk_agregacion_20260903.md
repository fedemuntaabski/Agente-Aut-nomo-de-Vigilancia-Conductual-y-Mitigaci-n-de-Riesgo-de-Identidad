# Diagnóstico — alternativas de agregación para `personal_risk` (2026-09-03)

Rama `analysis/rms-personal-risk-diagnostico`. Diagnóstico puro, sin cambios de código — cero
archivos tocados bajo `api/`, `agent/`, `frontend/`, `scripts/`, cero commits, cero reentrenamiento,
cero notebooks ejecutados. Continúa `docs/general/sesiones_45.md`, `sesiones_46.md`, `sesiones_48.md`
y `docs/general/diagnostico_rms_personal_risk.md` (leídos en su totalidad), que ya habían
identificado y cuantificado el sesgo estructural del RMS. Este documento cierra dos huecos que
esas sesiones dejaron explícitamente abiertos: (1) cuantifica con números reales la opción "máximo
en vez de RMS" (solo evaluada analíticamente hasta ahora), y (2) reproduce el análisis poblacional
con una reconstrucción independiente del historial completo (no solo el subconjunto de test),
como control cruzado de los números ya publicados.

## 0. Limitación de datos encontrada — cambia la fuente de "datos reales" del pedido original

El pedido original asumía usar `eventos_crudos` (captura real de producción, RF-19) para identificar
usuarios maduros reales. Se comprobó que:

- `eventos_crudos` tiene volumen no medido, descrito en `docs/general/rf19_captura_eventos_crudos.md`
  como "tabla chica hoy" — sin telemetría de volumen real.
- `data/clue_combinado.json` (CLUE-LDS + `eventos_crudos`, generado por
  `scripts/export_clue_combinado.py`) **no existe en el repo** — se generaría casi 100% a partir de
  CLUE-LDS puro dado el punto anterior.
- Se intentó una consulta de solo lectura (`SELECT COUNT(*)`) contra Postgres real (Supabase) para
  confirmar el volumen exacto. El TCP connect a `aws-1-sa-east-1.pooler.supabase.com:5432` es
  inmediato (<0.5s), pero el handshake TLS/protocolo Postgres nunca completa desde este entorno
  (timeout tras 10s con psycopg2, y tras 15s forzando `sslmode=require`) — restricción de red del
  entorno de este diagnóstico, no un hallazgo sobre el dato en sí. No se insistió más (no es el foco
  de esta sesión) — queda sin confirmación directa vía DB, pero la evidencia documental ya apuntaba
  a volumen insuficiente.

**Sustitución aplicada**: se usó como "dato real" (no simulado) `data/feature/isoforest_features.parquet`
(908 uids reales de CLUE-LDS, 61283 filas uid-día, 8 features ISO ya escaladas por el
`StandardScaler` poblacional) cruzado con `scripts/models/isoforest_test_results.parquet` (12235
filas con etiqueta `is_anomaly` real del modelo, de las cuales 12138 `False`/97 `True`). Es la misma
fuente que usó `docs/general/diagnostico_rms_personal_risk.md` — se reconstruyó de forma
independiente (metodología distinta, ver sección 1) como control cruzado, no como mera repetición.

Nota sobre la transformación: las features de este parquet están escaladas por un `StandardScaler`
poblacional (`mean_pop`, `std_pop` por feature, iguales para todo uid). El z-score personal es
invariante a esa transformación afín común — `z = (x_scaled - mean_scaled_uid)/std_scaled_uid ==
(x_raw - mean_raw_uid)/std_raw_uid` — así que los z-scores/percentiles calculados sobre datos
escalados son **matemáticamente idénticos** a los que darían las features crudas.

**Lado LSTM**: no se pudo extender el análisis poblacional al lado LSTM. `data/feature/lstm_sequences.npy`
(169737 secuencias de 50 eventos × 8 features, con `sequence_uid_map.pkl` para el uid de cada
secuencia) sí existe, pero no trae fecha/timestamp por evento — no hay forma de cruzarlo contra
`is_anomaly` día-a-día sin reprocesar el stream crudo (`data/clue.json`, 14.86 GB, formato JSONL) o
sin generar `lstm_test_results.parquet` (no existe en el repo, se generó ad hoc en una sesión
anterior y no se commiteó). Mismo límite ya reconocido en
`docs/general/diagnostico_rms_personal_risk.md` — sigue sin resolverse en esta sesión. Toda la
sección 2 de este documento es, como la anterior, **solo lado ISO**; el lado LSTM sigue apoyado en
la evidencia de muestra chica de sesión 48 (3 uids, 67532 eventos, `k_eff=5.97`).

## 1. Metodología de la reconstrucción de esta sesión

Script standalone (`rms_variantes_poblacion.py`, fuera del repo, scratchpad de sesión — no
comiteado, no importa nada de `api/`, reimplementa a mano `_feature_z`/`_rms_percentile` tal como
están en `personal_baseline_service.py:51-73`, verificadas por lectura directa del archivo real en
esta sesión antes de reimplementar).

Diferencia deliberada frente a `diagnostico_rms_personal_risk.md`: esa sesión solo tenía etiqueta de
anomalía para el subconjunto de test (12235 de 61283 filas) y, aparentemente, reconstruyó el Welford
solo dentro de ese subconjunto por uid. Esta sesión reconstruye el Welford sobre las **61283 filas
reales completas** de cada uid, en orden cronológico, sin gate de freeze en los días sin etiqueta de
anomalía (se asume "no anómalo, actualiza" para los días fuera del split de test — simplificación
explícita, ver más abajo por qué se acepta). El filtro de "día típico" para reportar distribuciones
se aplica al final, cruzando contra las 12235 filas sí etiquetadas.

**Resultado de este control cruzado**: `11898` filas típicas, `153` uids distintos — coincide
**exactamente** con los números de `diagnostico_rms_personal_risk.md` (11898 uid-días, 153 uids),
pese a la diferencia de metodología de freeze. La mediana del statu quo (52.4 vs 52.2 documentado) y
los percentiles (p25 41.4 vs 41.3; p75 65.1 vs 64.8) también coinciden casi exactamente. Esto es una
confirmación fuerte de que el hallazgo es robusto a esta decisión metodológica — la simplificación de
freeze no está inflando ni corrigiendo artificialmente el sesgo medido.

## 2. Las 4 opciones, medidas sobre los mismos 11898 uid-días reales (lado ISO)

Fórmulas usadas (todas reciben la misma lista de z-scores personales por evento/día, `k` = cantidad
de features que calificaron ese día, entre 1 y 8):

| Opción | Fórmula |
|---|---|
| 1. Statu quo | `rms = sqrt(sum(z_i²)/k)`; `100*(2*Φ(rms)-1)` |
| 2. `subtract_onetail` | `centered = rms - E_RMS[k]`; `100*Φ(centered)`, con `E_RMS[k] = sqrt(2/k)*Γ((k+1)/2)/Γ(k/2)` exacto (no tabla Monte Carlo — mismo valor, forma cerrada) |
| 3. Máximo en vez de RMS | `max_z = max(\|z_i\|)`; `100*(2*Φ(max_z)-1)` (mismo mapeo de dos colas que el statu quo, para comparación directa) |
| 4. `B_eff` (chi²) | `100*chi2.cdf(k*rms²/c, df=k_eff)`, `k_eff=5.64`, `c=k/k_eff=8/5.64` — constantes **poblacionales** de `diagnostico_rms_personal_risk.md` (k=8). Solo aplicable de forma justa a días con `k==8` (calibradas para ese k) — de los 11898 días típicos, `5445` tienen `k==8` |

### 2.1 Distribución sobre comportamiento típico (ideal: converger a ~50, neutro)

| Opción | n | mediana | p25 | p75 | %días >50 | %días >66 | %días >80 |
|---|---|---|---|---|---|---|---|
| 1. Statu quo (actual) | 11898 | **52.4** | 41.4 | 65.1 | 56.1% | 23.7% | 11.2% |
| 2. `subtract_onetail` | 11898 | **40.0** | 33.7 | 48.8 | 23.0% | 9.1% | 5.0% |
| 3. Máximo | 11898 | **80.6** | 65.4 | 93.4 | 92.5% | 74.0% | 51.0% |
| 4. `B_eff` (solo k=8) | 5445 | **16.7** | 4.5 | 41.0 | 19.7% | 12.7% | 7.7% |

**Hallazgo nuevo — Opción 3 (máximo) descartada de raíz**: lejos de resolver el sesgo, lo empeora
drásticamente. El máximo de `k` variables `|N(0,1)|` (parcialmente correlacionadas) crece con `k` por
teoría de valores extremos — más rápido de lo que el RMS crece con `k`. Mediana 80.6/100 para
comportamiento típico, con 92.5% de los días típicos por encima de percentil 50 y 51% por encima de
80. Es la peor de las 4 opciones en esta dimensión, no la más simple-y-suficiente que sugería la
intuición del pedido original.

`subtract_onetail` y `B_eff` sobre-corrigen en sentido contrario (van por debajo de 50), replicando a
escala poblacional lo que sesión 26/agosto ya había visto: ninguna de las 4 fórmulas evaluadas
converge limpiamente a un neutro ~50 en el agregado poblacional completo — sí lo hacen mejor que el
statu quo en el extremo (`subtract_onetail`/`B_eff` fallan por sobrecorrección, no por el mismo sesgo
hacia arriba).

### 2.2 Por bucket de madurez (días de historial real acumulado por uid)

| Bucket | n | Statu quo | `subtract_onetail` | Máximo | `B_eff` (solo k=8) |
|---|---|---|---|---|---|
| 1-5 días | 185 | 79.0 | 62.7 | 96.3 | — (0 filas con k=8) |
| 6-10 | 214 | 64.3 | 48.7 | 89.3 | — |
| 11-20 | 309 | 61.1 | 46.1 | 83.8 | — |
| 21-50 | 628 | 56.0 | 42.5 | 81.4 | — |
| 51-100 | 814 | 54.6 | 41.5 | 80.8 | 53.7 (n=22) |
| 100+ | 9748 | 51.5 | 39.4 | 80.1 | 16.6 (n=5423) |

Confirma el hallazgo ya documentado (`diagnostico_rms_personal_risk.md`): el sesgo hacia arriba del
statu quo está concentrado en usuarios **inmaduros** (79.0 en 1-5 días vs 51.5 en 100+), no en los
maduros que motivaron el caso de regresión original.

**Máximo falla en ambos regímenes** — 96.3 en el bucket más inmaduro, 80.1 incluso en el bucket más
maduro (100+ días). No hay ningún régimen de madurez donde esta opción se acerque a neutro.

**`subtract_onetail` mejora la rampa temprana en esta métrica** (62.7 vs 79.0 del statu quo en 1-5
días) — dato nuevo que matiza, sin contradecir, el hallazgo de sesión 46: la sesión 46 midió el
**diff absoluto contra un valor offline puntual** en 5 fechas específicas de un uid (`digital-harlequin`)
y encontró que `subtract_onetail` casi duplica ese diff; esta sesión mide la **distribución
poblacional de si el percentil se acerca a 50** en miles de días reales, y encuentra que
`subtract_onetail` acerca más la mediana a 50 que el statu quo en el bucket inmaduro. Ambos hallazgos
son ciertos y no se contradicen — son métricas distintas (match exacto contra un score offline
puntual vs. tendencia central de una distribución) — pero significa que la conclusión de sesión 46
("subtract_onetail empeora la rampa") **no generaliza automáticamente a "empeora el sesgo poblacional
en la rampa"**. `B_eff` no tiene datos en el bucket inmaduro con `k==8` (0 filas) — no evaluable ahí
con esta muestra.

### 2.3 Impacto en `run_regression_test.py`

Reusando los números ya medidos en sesiones previas (mismo caso de regresión, mismo criterio de
tolerancia `FULL_HISTORY_TOLERANCE=0.5`):

| Opción | Diff `big-maroon-lynx-radiocontroller` (esperado 31.42) | Suma diffs 5 fechas rampa `digital-harlequin` (`total_events<20`) | Discrepancias nuevas |
|---|---|---|---|
| 1. Statu quo (sin parche) | 17.85 | 17.59 | 0 (línea base, 6 conocidas) |
| 2. `subtract_onetail` (sesión 46, prototipo real, monkeypatch + `run_regression_test.py` real) | 8.36 (**-53%**) | 36.08 (**~2.05x peor**) | 0 (siguen siendo las mismas 6 fechas, magnitud redistribuida) |
| 4. `B_eff` (`k_eff` de muestra chica de 3 uids, sesión 48 — no el poblacional de esta sesión) | 0.92 (**-95%**) | 16.90 (≈ igual, levemente mejor) | 0 |
| 3. Máximo | **no ejecutado en esta sesión** | — | — |

**Por qué no se corrió el regression test en vivo para la Opción 3**: la evidencia de las secciones
2.1 y 2.2 ya la descarta de forma decisiva en ambas dimensiones que el regression test mediría
indirectamente (converge peor que el statu quo tanto en el caso maduro como en el caso inmaduro,
sin ninguna ventaja compensatoria) — someterla al regression test completo (que requiere levantar el
stack completo con TensorFlow, ver sección 3) no iba a cambiar la conclusión y no se justificaba el
costo. Si se quisiera el número exacto de todas formas, es reproducible con el mismo mecanismo de
monkeypatch que usó sesión 46.

**Control de entorno de esta sesión — no concluyente, mismo bloqueo de red de la sección 0**: se armó
un venv descartable (`C:\venv_rms_diag`, fuera del repo, mismo criterio que sesión 46 — necesario
porque no hay `.venv` en el repo y el Python de sistema no tiene TensorFlow/pyarrow) con las
versiones pineadas de `scripts/requirements.txt`, y se intentó correr
`scripts/run_regression_test.py` **sin ningún parche** como control antes de confiar en los números
reusados de arriba. La corrida no llegó a completarse: `write_evento_crudo` (`history_store.py:413`,
invocado incondicionalmente en cada evento desde `hybrid_service.process_event`, ver RF-19 en
`CLAUDE.md`) intenta escribir contra el mismo Postgres real (Supabase) inalcanzable desde este
entorno ya documentado en la sección 0 — con `big-maroon-lynx-radiocontroller` sola aportando 59248
eventos, un intento de conexión fallido por evento (aunque se trague la excepción como "best-effort")
vuelve la corrida completa impráctica en este sandbox. No se investigó más a fondo el manejo de esa
excepción puntual (`history_store.py`) por estar fuera del alcance de esta sesión (exclusivamente
`personal_risk`, según encargo). **No se obtuvo entonces una confirmación en vivo, en este entorno,
de que el statu quo sigue dando exactamente las 6 discrepancias documentadas** — los números de
`subtract_onetail`/`B_eff` de la tabla de arriba siguen siendo los ya publicados en sesiones 46/48
(corridos en su momento en un entorno donde esta corrida sí completaba), no una repetición en vivo de
esta sesión. Se recomienda al autor correr el control él mismo si quiere la confirmación en un
entorno con acceso real a la base.

**Verificación alternativa que sí se pudo hacer (read-only, sin red)**: dado que no se pudo confirmar
por ejecución, se revisó `git log` de los archivos involucrados desde las fechas de las sesiones 45/
46/48/26-08 (`2026-08-20` en adelante). `api/app/scoring/personal_baseline_service.py` — donde vive
toda la matemática (`_feature_z`, `_rms_percentile`, `blend_con_personal`) — **no tiene ningún commit
posterior** a los 3 de su creación (`aded683` Fase 1, `aed9282` Fase 2a, `d3df915` Fase 2b): la
fórmula que sesiones 46/48 midieron es **exactamente** la misma que se leyó y reimplementó en esta
sesión (confirmado también por lectura directa del archivo, sección 1). El único cambio posterior en
`hybrid_service.py` que toca esta zona es de RF-24 (`_peso_personal` pasó a recibir
`umbral_aprendizaje` como parámetro en vez de la constante fija `UMBRAL_USUARIO_NUEVO_TOTAL_EVENTS`)
— cambio de firma, mismo valor por defecto (20) y mismo `W_PERSONAL_MAX=0.7`, sin impacto en los
números reusados. Conclusión: **no hay evidencia de que el código haya cambiado de forma relevante**
desde que se midieron los números de `subtract_onetail`/`B_eff` que se reusan en la tabla de 2.3 — la
falta de confirmación en vivo es puramente una limitación de este entorno (red), no un motivo para
dudar de esos números.

Mismo chequeo sobre los datos de fixture del regression test (`reports/score_hibrido/regresion_fase7/`,
`ejemplos_decaimiento.csv`, `data/processed/score_hibrido/score_hibrido_final.csv`, todo lo que
`run_regression_test.py` usa como referencia offline): **sin commits desde el 2026-08-20** — tampoco
cambiaron. Código, datos y fórmula coinciden con lo que sesiones 46/48 midieron; el único elemento
que cambió es el entorno de red de esta sesión puntual, ya aislado y explicado arriba.

## 3. Recomendación

**No rediseñar la fórmula de agregación en esta entrega — documentar como limitación conocida.**

Razones, con la evidencia de las secciones 2.1-2.3:

1. **Ninguna de las 4 opciones evaluadas resuelve el problema sin introducir uno nuevo de magnitud
   comparable o peor**:
   - Statu quo: sesgo hacia arriba, concentrado en usuarios inmaduros (mediana 79 en 1-5 días).
   - `subtract_onetail`: mejora el caso maduro puntual (-53% en el caso de regresión) y, dato nuevo de
     esta sesión, mejora la tendencia central en la rampa poblacional — pero casi duplica el diff
     absoluto en las 5 fechas de regresión conocidas de rampa, y sobre-corrige la mediana poblacional
     completa a 40 (por debajo de 50).
   - `B_eff`: la dirección matemáticamente más prometedora en el caso puntual (-95%), pero
     `diagnostico_rms_personal_risk.md` ya mostró que un `k_eff` único global sobre-corrige fuerte a
     los usuarios maduros (mediana cae a 16.7-22.4 en vez de ~50) sin arreglar a los inmaduros — y
     esta sesión no tiene evidencia para bucket inmaduro con `k=8` (0 filas). Necesitaría, como mínimo,
     `k_eff` estimado por bucket de madurez antes de ser candidato serio — trabajo no trivial, con su
     propia validación pendiente.
   - Máximo: descartada — es la peor opción medida, sin matices, en ambas dimensiones.
2. **El sesgo real está concentrado en usuarios con poco historial, no en los maduros que motivaron
   el diagnóstico original** — cualquier rediseño que no distinga por régimen de madurez corre alto
   riesgo de repetir el patrón ya visto dos veces (`subtract_onetail` en sesión 46, `B_eff` global en
   `diagnostico_rms_personal_risk.md`): mejora un extremo, empeora o no toca el otro.
3. Coherente con la filosofía del proyecto (`CLAUDE.md`, "cambios a parámetros de negocio requieren
   evidencia documentada, no intuición"): la evidencia acumulada en 4 sesiones (45, 46, 48, y esta)
   es suficiente para **descartar** 3 de las 4 opciones evaluadas con confianza, pero no alcanza
   todavía para **elegir** una variante ganadora — la única dirección que no se cerró (`B_eff` +
   ponderación por confiabilidad de feature combinadas, o `B_eff` calibrado por bucket de madurez) no
   tiene ninguna medición real todavía, solo la propuesta.

**Si en el futuro se decide igual avanzar con un rediseño**, alcance/riesgo estimado:
- Archivo mínimo afectado: `api/app/scoring/personal_baseline_service.py` (`_rms_percentile`,
  posiblemente `_feature_z` si la opción elegida pondera por `n`).
- `hybrid_service.py` no necesitaría cambiar de forma si la opción nueva mantiene la firma
  `personal_risk_percentile(...) -> float | None` — el blend (`blend_con_personal`, `W_PERSONAL_MAX`)
  es agnóstico a cómo se calculó el percentil.
- Reentrenamiento de modelos: **no aplica** — esto no toca IsoForest ni LSTM, solo la capa de
  comparación contra el baseline personal (aditivo, fuera del pipeline de entrenamiento).
- Habría que re-correr `run_regression_test.py` completo (no solo los 2 uids ya conocidos) y
  documentar cualquier discrepancia nueva más allá de las 6 ya aceptadas — el criterio de éxito del
  propio script ya lo exige (`sys.exit(1)` ante cualquier mismatch no contemplado).
- El blend ISO/LSTM en sí (`combine_weighted_average`, `w_iso`) no se vería afectado — el cambio
  vive completamente aguas arriba, dentro del cálculo de `risk_score_iso_ajustado`/
  `lstm_risk_ajustado`.

## Estado final

- `git status --porcelain` bajo `api/`, `agent/`, `frontend/`, `scripts/`, `models/`: sin cambios
  netos — confirmado antes de cerrar esta sesión.
- Scripts de análisis (`rms_variantes_poblacion.py`) y el venv descartable (`C:\venv_rms_diag`) viven
  fuera del repo — no comiteados, no dejados en `scripts/`.
- Único archivo nuevo dentro del repo: este `.md` — sin commitear, pendiente de revisión del autor.
