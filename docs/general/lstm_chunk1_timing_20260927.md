# Timing real del cierre del primer chunk LSTM (50 eventos)

Follow-up puntual a `docs/general/diagnostico_critico_hibrido_iso_lstm_20260927.md`,
sección 3 ("Ventana de exposición en cobertura parcial"). Esa sección dejó pendiente el
cálculo directo sobre datos reales y estimó por proxy usando la medición de
`umbral_aprendizaje=20`. Este documento corre ese cálculo. No repite las secciones 1, 2, 4,
5 o 6 del diagnóstico previo — es exclusivamente esto.

**Nota sobre el script de `umbral=20`**: se buscó explícitamente en el repo (grep
repo-wide, `git log --diff-filter=D` sobre `scripts/analysis/`) para adaptarlo en vez de
escribir uno nuevo. No existe — `docs/general/rf24_25_umbral_aprendizaje_configurable.md`,
Parte 0, lo etiqueta literalmente "script ad-hoc, solo lectura, no versionado". No había
nada para adaptar. Se escribió un script nuevo (`scripts/analysis/lstm_chunk1_timing.py`)
siguiendo el patrón de solo-lectura de `scripts/analysis/gap_5a_replay.py` (mismo origen de
datos, mismo criterio de no tocar producción, mismo tipo de output gitignorado).

## 1. Confirmado por cálculo directo

**Metodología**: sobre los mismos 291 uids / 8.494.589 eventos de
`data/processed/clean_valid_*.parquet` usados en la medición de `umbral=20` (misma fuente,
población idéntica — la comparación de la sección 2 es directa, sin reajustar nada). Por
uid, ordenado cronológicamente: se cuentan eventos *elegibles* para el buffer LSTM
(`type_encoded = type_encoding.get(tipo) is not None`, regla exacta de
`update_lstm_buffer`, `lstm_service.py:29-34` y `features.py:91` — un evento con tipo nunca
visto en train no entra al buffer y no cuenta). El chunk1 cierra en el evento elegible
número 50. `delta_horas` = timestamp de ese evento menos timestamp del primer evento
crudo del uid (así se mide la ventana de exposición real completa, no solo desde el primer
evento elegible).

**Resultado, población completa (291 uids)**:

| Métrica | Valor |
|---|---|
| uids que cierran chunk1 (≥50 eventos elegibles) | 234 / 291 (80.4%) |
| uids que NUNCA cierran chunk1 | 57 / 291 (19.6%) |
| — de esos, por `raw_total_events < 50` | 57 / 57 (100%) |
| — de esos, por `raw_total_events ≥ 50` pero elegibles `< 50` | 0 / 57 (0%) |

La divergencia teórica entre "50 eventos crudos" y "50 eventos elegibles" (código
confirmado más arriba) **no se manifestó en esta población**: ningún uid tiene suficientes
eventos crudos pero insuficientes elegibles. El filtro de tipo-nunca-visto-en-train no
afecta el resultado sobre estos datos reales — dato confirmado, no asumido.

**Distribución de `delta_horas`, solo sobre los 234 uids que cierran chunk1**:

| Percentil | Horas | Días |
|---|---|---|
| min | 0.01 h | ~0 |
| p25 | 7.81 h | 0.33 |
| mediana | 191.12 h | 7.96 |
| p75 | 790.08 h | 32.92 |
| p90 | 2053.06 h | 85.54 |
| p99 | 18439.18 h | 768.30 |
| max | 31847.75 h | 1326.99 |

Output completo por-uid en `scripts/analysis/lstm_chunk1_timing.parquet` (gitignorado, no
versionado — igual criterio que los outputs de `gap_5a_replay.py`).

## 2. Comparación explícita contra `umbral_aprendizaje=20`

| Métrica | umbral=20 (proxy previo) | umbral=50 (medido acá) | Ratio 50/20 |
|---|---|---|---|
| p25 | 0.58 h (35 min) | 7.81 h | **13.5x** |
| mediana | 68.5 h (~2.9 días) | 191.12 h (~8.0 días) | 2.79x |
| p90 | 2231.7 h (~93 días) | 2053.06 h (~85.5 días) | **0.92x** |

(291 uids en ambas mediciones — misma fuente, sin necesidad de reajuste poblacional.)

## 3. Interpretación

Lo siguiente es lectura, no cálculo directo.

El diagnóstico previo asumió razonable escalar el proxy de `umbral=20` por ~2.5x
(50/20) para estimar el orden de magnitud de 50. Los datos reales muestran que esa
escala lineal **no es uniforme a lo largo de la distribución**:

- En la **mediana**, el escalado real (2.79x) queda cerca de lo asumido (2.5x) — el
  proxy no estaba mal ahí.
- En el **p25**, el escalado real (13.5x) es muy superior al lineal — los uids de alta
  actividad, que cierran el umbral de 20 casi de inmediato (35 min), no escalan igual de
  rápido a 50: tardan casi 8 horas. El proxy subestimó fuerte la cola rápida.
- En el **p90**, el escalado real es **menor a 1** (0.92x) — contraintuitivo: el p90 de
  llegar a 50 eventos es *menor* en horas absolutas que el p90 de llegar a 20. Esto no es
  un error de cálculo: son la misma población pero el conjunto de uids que definen cada
  percentil no es el mismo corte de la distribución acumulada en cada caso (a 50 eventos,
  el 19.6% que nunca llega queda directamente afuera del percentil "de los que cierran",
  mientras que a 20 eventos el 100% de la población los alcanza — comparar percentiles
  entre dos denominadores poblacionales distintos no es una comparación como-con-como
  perfecta, y ese es precisamente el punto: la cola lenta de la población en `umbral=50` no
  está en la tabla de percentiles, está en el 19.6% que nunca cierra).

**¿Sostiene o cambia la lectura de la sección 3 del diagnóstico previo?** La sostiene, y
la refuerza con un dato que el proxy no podía dar: **19.6% de la población real nunca
cierra el primer chunk LSTM** dentro del período observado en `clean_valid_*` — para ese
subconjunto la cobertura no es "parcial por un tiempo", es parcial indefinidamente en la
práctica, sin componente de secuencia (LSTM) jamás. Combinado con la mediana real de ~8
días (vs. ~2.9 días del proxy de 20) para el resto, la ventana de exposición confirmada es
más larga en el caso típico y estructuralmente permanente en casi 1 de cada 5 uids reales
— el diagnóstico previo, si algo, fue conservador al llamarla "no trivial" para un objetivo
Zero Trust.
