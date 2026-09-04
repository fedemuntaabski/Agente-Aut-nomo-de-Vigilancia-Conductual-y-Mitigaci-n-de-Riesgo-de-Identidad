# Diagnóstico RMS `personal_risk` — ronda final: B_eff calibrado por bucket de madurez (2026-09-04)

Rama: `analysis/rms-beff-por-madurez`. Continúa `sesiones_45.md`, `sesiones_46.md`, `sesiones_48.md`
y `diagnostico_rms_personal_risk_agregacion_20260903.md`. Sesión de solo lectura/medición — ningún
archivo de producción tocado, sin reentrenamiento, sin commits (los hace el autor).

## 0. Objetivo y tensión a resolver

El 01/09/2026 se decidió "rediseñar la fórmula de `personal_risk_percentile` antes de la entrega
final". El diagnóstico del 03/09 recomendó lo contrario ("documentar como limitación, no
rediseñar"), sin ganador claro entre 4 opciones evaluadas. Esta sesión evalúa la única dirección
identificada y no medida todavía: `B_eff` (chi², Satterthwaite-Welch) con `k_eff` estimado **por
bucket de madurez** en vez de una constante global, extendido para ser evaluable en **cualquier
`k`** (1-8), no solo `k==8` como en la ronda anterior (que solo cubría 5445/11898 filas típicas).

**Resultado adelantado**: el candidato **no cumple el criterio de aceptación** y se descarta. Ver
§4 y §5.

## 1. Metodología

### 1.1 Dataset y reconstrucción (reusando la metodología ya validada, script reimplementado)

El script `rms_variantes_poblacion.py` de la sesión del 03/09 no existe en el repo ni en git
history (era scratchpad no commiteado — confirmado por `git log --all` vacío para ese nombre).
Se reimplementó desde cero en el scratchpad de esta sesión (`rms_beff_por_madurez.py`, no
commiteado) siguiendo la misma metodología documentada:

- `data/feature/isoforest_features.parquet` (908 uids, 61283 filas, 8 features ISO escaladas:
  `n_events, n_distinct_types, n_distinct_countries, n_file_events, n_login_events, avg_hour,
  off_hours_ratio, type_entropy`).
- `scripts/models/isoforest_test_results.parquet` (12235 filas con `is_anomaly` real —
  predicción de `IsolationForest.predict()`, no ground truth verdadero; 12138 `False` / 97
  `True` — confirmado por `verificacion_is_anomaly_origen.md`).
- Welford reconstruido cronológicamente por uid sobre las 61283 filas completas, asumiendo "no
  etiquetado → no anómalo → actualiza" para los días sin label (misma simplificación deliberada
  que la sesión anterior).
- Se computa `z` por feature (gate `n>=2`, varianza `>0`) **antes** de actualizar el Welford con
  el día actual, y el Welford solo se actualiza si el día no es anómalo (proxy del freeze gate
  real, que en producción usa `is_anomaly_iso OR is_anomaly_lstm_user`; acá solo hay señal ISO).
- Filtro a "días típicos": filas etiquetadas con `is_anomaly==False` y al menos 1 feature
  calificando → **11898 uid-días típicos, 153 uids**.

### 1.2 Control de reconstrucción (pasó)

Antes de confiar en el candidato nuevo, se verificó que el script reproduce los números ya
publicados el 03/09:

| Métrica | 03/09 (referencia) | Esta sesión (reconstrucción independiente) |
|---|---|---|
| n filas típicas | 11898 | 11898 |
| uids | 153 | 153 |
| mediana statu quo | 52.4 | 52.442 |
| mediana `subtract_onetail` | 40.0 | 40.047 |
| mediana `max` | 80.6 | 80.570 |
| mediana `B_eff` global (k=8, n=5445) | 16.7 | 16.709 (n=5445) |

Coincide exactamente. El bucketing por madurez tuvo un ajuste durante esta sesión: usar el `n` del
Welford *antes* de actualizar (días previos estrictos) daba bucket "1-5" con n=237, no ~185 como
el 03/09. Se corrigió a "días de historial incluyendo el día actual" (`n_antes + 1`), que reprodujo
los tamaños de bucket del 03/09 con desvío ≤1 fila (186 vs 185, 215 vs 214, 309 vs 309, 627 vs
628, 815 vs 814, 9746 vs 9748 — la diferencia de 1-2 filas es reconstrucción independiente, no
error de método). Bucketing final: 1-5, 6-10, 11-20, 21-50, 51-100, 100+ días de historial.

### 1.3 Extensión de `B_eff` a cualquier `k`, por bucket (metodología del candidato nuevo)

1. Por cada bucket de madurez, matriz de correlación 8×8 completa (Pearson, pairwise) sobre todas
   las filas típicas de ese bucket.
2. Por cada fila individual, se identifica el subconjunto real de `k` features que calificaron ese
   día (mismo gate `n>=2`, varianza `>0`).
3. Se extrae la submatriz `k×k` correspondiente de la matriz del bucket (paso 1) y se calcula
   `k_eff` de esa submatriz vía Satterthwaite-Welch (`k_eff = (Σλ)²/Σλ²` sobre sus eigenvalues) —
   generaliza el mismo método ya usado para `k_eff` global (`diagnostico_rms_personal_risk.md`,
   `k_eff=5.64` para `k=8` población completa) a cualquier subconjunto real de tamaño `k`.
4. `B_eff` de esa fila = `100 * chi2.cdf(k*rms²/c, df=k_eff)`, `c = k/k_eff`.

Esto sí logra el objetivo técnico explícito del pedido (evaluable en `k` 1-8, no solo `k==8`) —
la tabla de cobertura por bucket confirma filas con `k` de 1 a 8 evaluadas en los buckets
inmaduros, y predominantemente `k∈{4,7,8}` en el bucket 100+ (ver §3).

## 2. Resultado — población completa

| Variante | n | mediana | p25 | p75 | %>50 | %>66 | %>80 |
|---|---|---|---|---|---|---|---|
| 1. Statu quo | 11898 | 52.44 | 41.44 | 65.07 | 56.1% | 23.7% | 11.2% |
| 2. `subtract_onetail` | 11898 | 40.05 | 33.69 | 48.85 | 23.0% | 9.1% | 5.0% |
| 3. Max | 11898 | 80.57 | 65.35 | 93.38 | 92.5% | 74.0% | 51.0% |
| 4. `B_eff` global (k=8 only) | 5445 | 16.71 | 4.55 | 40.99 | 19.7% | 12.7% | 7.7% |
| **5. `B_eff` por bucket (candidato nuevo)** | **11898** | **23.51** | **8.80** | **50.83** | **25.5%** | **18.4%** | **13.1%** |

El candidato nuevo sí cubre las 11898 filas (vs 5445 de la opción 4), pero su mediana poblacional
(23.5) está tan lejos de 50 como la opción 4 (16.7) — mismo patrón de sobre-corrección general.

## 3. Resultado — por bucket de madurez (la comparación que decide)

| Bucket | n | Statu quo | `subtract_onetail` | Max | `B_eff` global (k=8) | **`B_eff` por bucket (nuevo)** |
|---|---|---|---|---|---|---|
| 1-5 | 186 | 78.39 | 62.14 | 96.17 | — (n=0) | **79.43** |
| 6-10 | 215 | 64.31 | 48.91 | 89.59 | — (n=0) | 52.10 |
| 11-20 | 309 | 60.99 | 45.92 | 83.17 | — (n=0) | 43.32 |
| 21-50 | 627 | 56.14 | 42.69 | 81.56 | — (n=0) | 32.86 |
| 51-100 | 815 | 54.56 | 41.44 | 80.76 | 53.71 (n=22) | 30.73 |
| 100+ | 9746 | 51.50 | 39.43 | 80.12 | 16.61 (n=5423) | 21.19 |

Distancia a 50 (|mediana−50|), statu quo vs. candidato nuevo:

| Bucket | Statu quo | Candidato nuevo | ¿Mejora? |
|---|---|---|---|
| 1-5 | 28.39 | **29.43** | **No — empeora** |
| 6-10 | 14.31 | 2.10 | Sí |
| 11-20 | 10.99 | 6.68 | Sí |
| 21-50 | 6.14 | 17.14 | No — empeora |
| 51-100 | 4.56 | 19.27 | No — empeora |
| 100+ | 1.50 | 28.81 | No — empeora, drástico |

`k_eff` estimado por bucket (candidato nuevo): 1-5→3.21 (media), 6-10→3.95, 11-20→3.81,
21-50→4.20, 51-100→3.93, 100+→5.05. Los buckets inmaduros tienen `k_eff` más bajo que el global
(5.64) — un chi² con menos grados de libertad efectivos es más sensible: para un mismo `rms`
produce percentiles más extremos, no menos. Esto es la causa mecánica de por qué el candidato no
mejora el bucket 1-5: la corrección chi² amplifica en vez de atenuar quí, exactamente donde más
se necesitaba atenuar.

## 4. Aplicación del criterio de decisión (los 3 puntos, explícito)

1. **¿Se acerca más a 50 que el statu quo en el bucket 1-5?** No. 79.43 vs 78.39 — empeora
   (distancia 29.43 vs 28.39). **Falla.**
2. **¿No se aleja de 50 más que el statu quo en ningún otro bucket?** No. Se aleja
   dramáticamente en 21-50 (6.14→17.14), 51-100 (4.56→19.27) y 100+ (1.50→28.81) — el bucket
   100+ (82% de la población total, n=9746/11898) pasa de estar prácticamente calibrado
   (distancia 1.5) a estar groseramente sesgado (distancia 28.8). **Falla.**
3. **¿Impacto en `run_regression_test.py`?** No evaluado en vivo — mismo bloqueo de red hacia
   Supabase de la sesión anterior (`write_evento_crudo`, RF-19, TLS no completa desde este
   sandbox). Sustituto: `git log` confirma `personal_baseline_service.py` sin commits desde
   `aded683`/`aed9282`/`d3df915` (sin cambios). Los fixtures de regresión (`ejemplos_decaimiento.csv`
   y el resto de `reports/score_hibrido/`) están bajo `.gitignore` (`reports/` — confirmado por
   `git check-ignore`), así que `git log` no puede confirmar su fecha de modificación; no se
   verificó por otra vía dado que el punto es discutible: como el candidato ya falla los puntos 1
   y 2 de forma decisiva, y ningún archivo de producción fue tocado en esta sesión, este punto
   queda **moot** — no hay nada que regresar.

**Los 3 puntos no se cumplen simultáneamente (de hecho, ni el 1 ni el 2 se cumplen individualmente).**

## 5. Conclusión explícita

El candidato `B_eff` por bucket de madurez **no es genuinamente mejor** que el statu quo. Cumple
el objetivo técnico secundario (evaluable en cualquier `k`, no solo `k==8` — cobertura completa de
las 11898 filas típicas, ver §3), pero no resuelve el problema que motivó la ronda: en el bucket
más inmaduro (1-5 días) queda igual de sesgado que el statu quo (empeora levemente), y en los
buckets maduros — que concentran el 82% de la población — introduce una sobre-corrección mucho
peor que la que ya tenía el statu quo, reproduciendo y agravando el defecto que ya había mostrado
`B_eff` global en la ronda anterior. Calibrar `k_eff` por bucket no arregla el mecanismo de fondo:
un chi² con pocos grados de libertad efectivos (los buckets inmaduros tienen `k_eff` más bajo, no
más alto) amplifica en vez de atenuar la dispersión — el efecto es opuesto al que se necesitaba.

Con esto se agotan las 5 direcciones evaluadas en las 3 sesiones de este hilo (`sesiones_45/46/48`,
`diagnostico_rms_personal_risk_agregacion_20260903.md`, esta): statu quo RMS, `subtract_onetail`,
`max`, `B_eff` global (k=8 only), `B_eff` por bucket. Ninguna converge a ~50 en ambos regímenes de
madurez simultáneamente sin introducir un problema comparable o peor en el otro extremo.

**Decisión recomendada**: sostener el statu quo (`_rms_percentile` en
`personal_baseline_service.py`) sin cambios, y actualizar la decisión del 01/09/2026 de "rediseñar
antes de la entrega final" a **"documentar como limitación conocida"** — consistente con la
recomendación del diagnóstico del 03/09 y ahora respaldada por evidencia adicional de que ni
siquiera la dirección más prometedora identificada (`B_eff` calibrado por madurez) cierra la
brecha. No se evaluaron variantes adicionales (ponderación, interpolación de `k_eff`, mezcla con
50 por madurez global) porque el pedido de esta sesión fue explícito: si el primer candidato falla
claramente el criterio, no hace falta inventar una quinta/sexta opción para agotar el tema — la
razón del descarte ya queda documentada arriba (§3-4) y es mecánica, no un artefacto de
calibración que otra variante de la misma familia (chi²/Satterthwaite-Welch) pudiera resolver.

**No hay más rondas planeadas después de esta**, según el alcance acordado para esta sesión. Si en
el futuro aparece evidencia genuinamente nueva (p. ej. un dataset con ground truth real, o una
familia de fórmulas distinta a RMS/chi² no evaluada todavía) se puede reabrir la discusión — pero
no como parte de este hilo de trabajo.

## 6. Archivos de esta sesión

- Script (scratchpad, no commiteado):
  `rms_beff_por_madurez.py` — reimplementación completa de la metodología del 03/09 + candidato
  nuevo, con control de reconstrucción incorporado (imprime los 4 valores conocidos en la misma
  corrida).
- Salidas CSV (scratchpad, no commiteadas): `rms_beff_por_madurez_rows.csv` (11898 filas, columnas
  `uid, date, prior_days, hist_days, k, bucket, statu_quo, subtract_onetail, max_opt, beff_global,
  beff_bucket, k_eff_row`), `rms_beff_por_madurez_bucket_summary.csv` (tabla del §3).
- Ningún archivo de producción (`api/`, `agent/`, `frontend/`) fue modificado. Ningún commit
  realizado.
