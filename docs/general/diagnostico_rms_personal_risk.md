# Diagnóstico — agregación RMS de z-scores en `personal_baseline` (2026-08-26)

Rama `analysis/rms-personal-risk`. Diagnóstico puro, sin cambios de código — cero archivos tocados
bajo `api/`, `agent/`, `frontend/`, `scripts/`. Continúa `docs/general/sesiones_45.md`,
`sesiones_46.md` y `sesiones_48.md` (leídas en su totalidad para esta sesión), que investigaron el
mismo problema a partir de un caso puntual de regresión (`big-maroon-lynx-radiocontroller`). Este
documento (1) explica la matemática en términos simples, (2) releva todas las alternativas
razonables — las 4 ya prototipadas más 2 nuevas — y (3) agrega lo que faltaba: un análisis de
impacto a escala de **población real** (908 uids, 61283 filas uid-día), no solo los 2 casos
puntuales ya documentados.

## 1. Por qué el RMS no colapsa cerca de 0 — la matemática simple

`_rms_percentile` (`personal_baseline_service.py:64-73`) hace, por cada lado (iso/lstm):

```
z_i = (x_i - mean_i) / std_i        # un z-score por feature, contra el Welford personal del uid
rms = sqrt( sum(z_i^2) / k )        # RMS de los k z-scores que calificaron (n>=2, var>0)
percentil = 100 * (2*Phi(rms) - 1)  # CDF normal, dos colas
```

**Con una sola variable (k=1)**, un evento típico tiene `z ≈ N(0,1)` — valores cerca de 0 tan
seguido como valores lejos, simétrico. El mapeo de dos colas `100*(2Φ(|z|)-1)` da percentil ~50
para `|z|` típico (~0.67, la mediana de una `|N(0,1)|`) — funciona razonablemente bien.

**Con k variables independientes**, `rms` ya no puede ser negativo — es la raíz de un promedio de
cuadrados, siempre ≥0. Su distribución es una chi escalada (`sqrt(chi²(k)/k)`), con media:

```
E[RMS(k)] = sqrt(2/k) * Γ((k+1)/2) / Γ(k/2)
```

| k | E[RMS(k)] |
|---|---|
| 1 | 0.798 |
| 2 | 0.886 |
| 3 | 0.921 |
| 4 | 0.940 |
| 5 | 0.952 |
| 6 | 0.960 |
| 7 | 0.966 |
| 8 | 0.971 |

Para k moderado (7-8), `E[RMS(k)] ≈ 0.97` — **no ≈0**. Un evento perfectamente típico en las 8
features a la vez todavía produce un `rms` cercano a 1, y `100*(2*Φ(1)-1) ≈ 68` — el mapeo de dos
colas, pensado para una variable simétrica alrededor de 0, no tiene sentido aplicado a una cantidad
que ya es siempre positiva por construcción.

**Esto coincide con lo ya documentado**: Monte Carlo de sesión 46 (k=7, z's iid) dio mediana
simulada **66.1** (iso) / **65.9** (lstm) — consistente con `100*(2Φ(0.966)-1) ≈ 67`. El caso real
(`big-maroon-lynx-radiocontroller`, evento único) dio percentil 57-58, algo más bajo que el iid
teórico — esperable, porque las features reales están correlacionadas (ver sección 3), lo cual
reduce la dispersión efectiva del RMS.

## 2. Alternativas relevadas

### Ya prototipadas (sesiones 46/48, scratch fuera del repo, nunca aplicadas a disco)

| Opción | Fórmula | Resuelve | Trade-off nuevo | Invasividad |
|---|---|---|---|---|
| **A — subtract_onetail** | `rms - E_RMS[k]` → `100*Φ(x)` | Recentra el caso maduro (diff 17.85→8.36, -53%) | **Empeora ~2x** la rampa temprana (`total_events<20`) — el ruido de un Welford con `n` chico se amplifica al remapear a una cola | Baja: reemplaza `_rms_percentile`, requiere tabla `E_RMS[k]` precalculada (k=1..8) |
| **B — chi² CDF, df=k naive** | `100*chi2.cdf(k*rms², df=k)` | Ya resuelve mejor que A sin constante de recentrado (diff 3.34, rampa 16.24 — mejor que sin parche) | Asume features independientes — no lo son (ver abajo) | Baja: una línea, sin tabla, `scipy.stats.chi2` |
| **B_eff — chi² CDF, df=k_eff** | `100*chi2.cdf(k*rms²/c, df=k_eff)`, `k_eff`/`c` de Satterthwaite-Welch sobre la matriz de correlación real | **Mejor variante evaluada en sesión 48**: diff maduro 0.92 (-95%), rampa 16.90 (≈igual a sin parche) — sin necesitar gating | Requiere `k_eff`/`c` estimados y **por lado** (difieren: 3.92 iso / 5.97 lstm en sesión 48 con k=7) — ver sección 3, esta sesión encuentra que además **no son estables entre estimaciones** | Media: requiere estimar/mantener `k_eff` por lado y por `k` posible (1-8) |
| **C/D — gating por madurez** | Usa fórmula actual si `total_events<20`, la corregida si no | Evita que A/B_eff toquen el régimen de rampa | Innecesario si se elige B_eff (sesión 48: B_eff sin gating ya no empeora la rampa) — solo tendría sentido con A | Baja: un `if` sobre umbral ya existente |

### Nuevas, evaluadas analíticamente en esta sesión (no prototipadas con Monte Carlo/regression test)

| Opción | Qué resuelve | Qué trade-off nuevo introduce | Invasividad |
|---|---|---|---|---|
| **Máximo en vez de RMS** (`max(\|z_i\|)`) | No diluye una feature fuertemente anómala entre 7 normales — sensible a un solo outlier | Pierde exactamente lo que RMS captura mejor: anomalías **distribuidas** en varias features levemente desviadas cada una (ninguna sola dispara el máximo, pero juntas sí son atípicas) — cambia la semántica de "riesgo combinado" a "peor feature", decisión de negocio, no solo técnica | Mínima: una línea en `_rms_percentile`, pero el mapeo a percentil también cambia (max de k `\|N(0,1)\|` tiene su propia distribución, mediana ≈ percentil de la Gumbel de extremos, no de la chi) |
| **Percentil empírico rank-based** (mismo criterio que `score_common.to_risk_percentile` del lado poblacional) | Sería exacto — no depende de ninguna asunción de normalidad ni de independencia | Requiere guardar historial de scores crudos por uid, no solo Welford (n, mean, m2) — **cambia la estructura de datos de `PersonalBaselineState`**, no solo la fórmula. Es justamente lo que el diagnóstico original de Fase 1 descartó por ese motivo (ver `docs/general/diagnostico_baseline_personal_por_usuario.md`) | Alta: nueva estructura persistida en Redis, nueva lógica de mantenimiento (ventana/TTL del historial), mucho más invasivo que cualquier otra opción de esta tabla |
| **Ponderar por confiabilidad de feature** (peso ∝ `n` del Welford de cada feature, o inversamente ∝ varianza del estimador de la media) | Ataca **directo** la causa que sesión 48 identificó para por qué A empeora en rampa: con `n` chico, `mean`/`var` del Welford están mal estimados, y esta opción les da menos peso en vez de tratarlas igual que una feature con `n` grande | Introduce una constante de ponderación nueva sin evidencia empírica propia (mismo patrón de transparencia que `W_PERSONAL_MAX`/`DRIFT_THRESHOLD_STD` en `hybrid_service.py`/`drift_service.py`) — y una fórmula de ponderación en sí (¿lineal en `n`? ¿usando el error estándar del Welford?) que también requeriría su propio Monte Carlo para validar que no introduce un sesgo nuevo | Media: toca `_feature_z`/`_rms_percentile` para pasar `n` junto con `z`, sin cambiar la estructura de `PersonalBaselineState` |

**No evaluadas más a fondo en esta sesión** (fuera de alcance, quedan como candidatas futuras si B_eff no se adopta): combinar B_eff con ponderación por confiabilidad (atacaría los dos mecanismos de sesgo — el estructural del RMS y el de `n` chico — a la vez, pero serían dos fuentes de "sin evidencia empírica" apiladas).

## 3. Análisis de impacto real a escala de población (nuevo en esta sesión)

Sesiones 46/48 solo midieron 2 uids puntuales (el caso de regresión maduro y un caso de rampa).
Esta sesión corrió un script standalone (fuera del repo, scratchpad de sesión — reimplementa la
matemática de `_feature_z`/`_rms_percentile` **sin importar código de `api/`**) sobre datos reales:
`data/feature/isoforest_features.parquet` (908 uids, 61283 filas uid-día, 8 features iso) cruzado
con `scripts/models/isoforest_test_results.parquet` (12235 filas con etiqueta `is_anomaly` real del
modelo). Solo lado ISO — el lado LSTM necesitaría reprocesar el stream crudo de eventos (14.86 GB,
`data/clue.json`) para reconstruir las 8 features de secuencia por evento, fuera de alcance de
tiempo de esta sesión; para LSTM se sigue confiando en la evidencia real ya generada en sesión 48
(67532 eventos reales pooled de 3 uids, `k_eff=5.97`).

**Correlación real entre las 8 features ISO, a escala de toda la población** (no solo 1 uid maduro
como en sesión 48): confirma que no son independientes (`n_events`↔`n_file_events` r=0.824,
`n_distinct_types`↔`type_entropy` r=0.713, `n_events`↔`n_login_events` r=0.561,
`avg_hour`↔`off_hours_ratio` r=-0.345), pero con una estructura distinta a la de sesión 48 (pooled
de 1 uid en el tiempo). `k_eff` (Satterthwaite-Welch) sobre esta matriz poblacional: **5.64** (k=8)
— contra el 3.92 (k=7) de sesión 48. **Hallazgo nuevo importante**: `k_eff` no es una constante
universal — depende de si se estima entre-uids (esta sesión, cross-sectional) o dentro-de-un-uid a
lo largo del tiempo (sesión 48) — son dos preguntas estadísticas distintas y dan números distintos.
Esto confirma y refuerza la advertencia que sesión 48 ya había dejado en su sección de
recomendación: "requeriría estimar `k_eff` para cada `k` posible, con una población más amplia" —
esta sesión aporta esa población más amplia, pero el resultado es que **el `k_eff` correcto depende
de qué construyó la variación que se mide**, no hay un único número a calibrar una sola vez.

**Cobertura del baseline personal en la población real**: de 908 uids, solo **329 (36%)** llegan a
tener alguna vez `n≥2` con varianza `>0` en al menos 1 feature (condición mínima para que
`personal_risk_percentile` deje de devolver `None`) — la mediana de filas-por-uid en el dataset es
**1** (la mayoría de los uids casi no tienen historial en esta ventana). El problema de esta sesión
**no afecta a la mayoría de los uids de la población** simplemente porque la mayoría nunca acumula
suficiente historial personal para que el blend tenga efecto — afecta al subconjunto de uids con
uso sostenido.

**Distribución del percentil personal para días genuinamente normales** (`is_anomaly=False`,
n=11898 uid-días con etiqueta real, 153 uids distintos):

| | mediana | p25 | p75 | % de días con percentil >50 | >66 | >80 |
|---|---|---|---|---|---|---|
| RMS actual (sin parche) | **52.2** | 41.3 | 64.8 | 55.4% | 23.2% | 10.8% |
| chi² con `k_eff=5.64` (B_eff, esta sesión) | 22.4 | 8.0 | 49.8 | 24.9% | 18.0% | 12.9% |

**Matiz importante frente a la intuición de sesión 46**: a escala de población real, la mediana
actual (52.2) queda **mucho más cerca de 50** que la mediana teórica iid (66.1) — la correlación
real entre features (que reduce la dispersión efectiva) amortigua bastante el sesgo agregado. Pero
sigue habiendo cola pesada: **~23% de los días genuinamente normales caen con percentil personal
>66**, y ~11% caen >80 — eso sí es un sesgo hacia arriba con peso real (≈2760 uid-días de los 11898
medidos), aunque el número agregado (mediana) sea menos alarmante que el 66 puramente teórico.

**El sesgo real está concentrado en usuarios inmaduros, no en los maduros** — este es el hallazgo
más importante de esta sesión, y va en contra de dónde sesión 46/48 pusieron el foco (el caso que
motivó todo el diagnóstico era un usuario **maduro**, 59248 eventos):

| madurez (días de historial propio acumulados) | n días | mediana RMS actual | mediana chi² (B_eff) |
|---|---|---|---|
| 3-5 | 185 | **79.0** | 80.4 |
| 6-10 | 214 | 64.3 | 52.5 |
| 11-20 | 309 | 60.1 | 41.5 |
| 21-50 | 628 | 55.9 | 31.6 |
| 51-100 | 814 | 54.3 | 29.0 |
| 100+ | 9748 | 51.2 | 20.2 |

Con `total_events` chico (3-5 días), la mediana real es **79-80/100 para comportamiento
genuinamente normal** — peor que el 66 teórico iid, y peor que cualquier bucket maduro. Esto
coincide con la varianza de Welford mal estimada con `n` chico (denominador `n-1` inestable), no
con el mecanismo estructural del RMS en sí — es la misma causa raíz que sesión 48 identificó para
por qué la Opción A empeoraba la rampa. **B_eff aplicado con un `k_eff` global único NO arregla esto
— lo empeora levemente en el bucket más inmaduro (80.4 vs 79.0) y lo sobre-corrige fuerte en el
maduro (20.2 vs el ~50 ideal)**: un `k_eff` calibrado a escala poblacional agregada no representa
bien a ningún régimen de madurez en particular, es un promedio que no le sirve bien a ninguno de los
dos extremos.

## 4. Recomendación (no aplicada — decisión queda en el usuario)

1. **El problema es real y tiene peso medible** (~23% de días normales con percentil personal >66,
   concentrado en usuarios de pocos eventos, no en los maduros) — no es solo el artefacto de un caso
   de regresión aislado.
2. **B_eff (chi² CDF con `k_eff`) sigue siendo la dirección más sólida matemáticamente** (usa la
   forma distribucional correcta del estadístico, sin necesitar gating) — pero esta sesión muestra
   que un **`k_eff` único y global no generaliza bien entre regímenes de madurez**. Antes de llevarlo
   a producción, haría falta decidir entre: (a) estimar `k_eff` **por bucket de madurez** además de
   por lado y por `k` — más superficie de constantes sin evidencia empírica propia acumuladas, o
   (b) combinar B_eff con la idea de **ponderar por confiabilidad de feature** (sección 2) para que
   el propio `k_eff`/RMS ya tenga en cuenta la incertidumbre de `n` chico en vez de corregirla con
   gating o con una tabla de constantes por bucket.
3. **Ninguna alternativa relevada, incluida B_eff, cierra el problema de raíz para usuarios
   inmaduros** — la varianza de Welford con `n` chico es una causa distinta (aunque relacionada) al
   problema estructural del RMS, y ninguna de las fórmulas de agregación evaluadas la resuelve por sí
   sola.
4. Dado el criterio de este proyecto (cambios a parámetros de negocio requieren evidencia
   documentada, no intuición — `CLAUDE.md`), mi lectura es que **todavía no hay evidencia suficiente
   para elegir una única variante con confianza** — hay evidencia suficiente para descartar A (peor
   en rampa, confirmado dos veces) y para preferir la familia B/B_eff sobre A, pero el ajuste fino de
   `k_eff` necesita una validación específica por régimen de madurez antes de fijarse como constante
   de negocio. Si tuviera que priorizar una sola línea de trabajo siguiente, sería community B_eff +
   ponderación por confiabilidad combinadas, en vez de B_eff sola.

## Estado final

- `git status --porcelain` antes/después de esta sesión: sin cambios netos bajo `api/`, `agent/`,
  `frontend/`, `scripts/` — confirmado.
- Script de análisis (`rms_impact_analysis.py`) vive fuera del repo, scratchpad de sesión — mismo
  criterio que sesiones 46/48, no comiteado ni dejado en `scripts/`.
- Este archivo es la única adición dentro del repo — no comiteado, queda pendiente de confirmación
  explícita del usuario.
