# Sesión 50 — k_eff/c de Opción B_eff sobre población amplia (908 uid ISO / 234 uid LSTM), read-only (2026-08-22)

Continuación de `sesiones_46.md`/`sesiones_48.md`/`sesiones_49.md`. `sesiones_48.md` estimó k_eff (Satterthwaite-Welch) y factor de escala `c=k/k_eff` para la corrección CDF chi-cuadrado de `_rms_percentile` (Opción B_eff), pero solo con **3 uid** (`reports/score_hibrido/regresion_fase7/*.jsonl`) y solo para **k=7**: `k_eff_iso=3.922378` (`c=1.784417`), `k_eff_lstm=5.974287` (`c=1.171700`). Esta sesión amplía esa evidencia a la población completa ya procesada del proyecto, cubriendo todos los valores de `k` que aparecen realmente en los datos, no solo `k=7`.

**Todo en un script standalone (`sesion50_keff_wide.py`), fuera del repo, en el scratchpad de la sesión. Nada comiteado, nada pusheado, ningún archivo de `api/`, `agent/`, `frontend/` ni `scripts/` tocado en disco** — `git status --porcelain` sobre esos 4 directorios idéntico (limpio) antes y después. Venv descartable reutilizado (`C:\venv_zagg_proto`, de sesiones 46/48/49); único cambio ahí (fuera del repo) fue instalar `pyarrow` (no estaba — se pidió el pin `16.0.0` de `scripts/requirements.txt` pero pip resolvió `25.0.1`, único wheel disponible para el intérprete del venv; sin impacto en los resultados, `pd.read_parquet` es solo lectura de columnas).

## 1. Fuente de datos

Nada se re-extrajo de `data/clue.json` (14.9GB). Se usó directamente lo que ya produce `Fase3_engineering.ipynb`, disponible en `data/feature/`:

- **ISO**: `isoforest_features.parquet` — columnas `uid, date` + las 8 de `ISOFOREST_FEATURE_COLS`, ya escalado (StandardScaler). **908 uid, 61283 filas** (uid-día).
- **LSTM**: `lstm_sequences.npy` (shape `(169737, 50, 8)`, ya escalado) + `sequence_uid_map.pkl` (lista de 169737 uid, una por secuencia). **234 uid, 169737 secuencias de 50 eventos** (verificado: ventanas consecutivas del mismo uid son disjuntas, no se solapan — confirmado comparando el último evento de una ventana contra el primero de la siguiente, `a[-1]≈b[0]` pero `a[1:]≠b[:-1]` — aplanar todas las ventanas de un uid en una sola matriz de eventos no duplica observaciones).

Nota metodológica: la correlación de Pearson es invariante a cualquier reescalado lineal por columna (`z=(x-mean)/std`) — la matriz de correlación calculada sobre estos datos ya escalados es idéntica a la que se obtendría sobre las features crudas. No es un compromiso metodológico.

## 2. Resolución del problema "k vs. patrón exacto de features"

`sesiones_48.md` definió "k=7" como un patrón específico (falta *exactamente* `n_distinct_countries`/`country_changed`) observado en un solo uid. En población amplia, uid distintos pueden tener varianza 0 en features *distintas* (uno nunca cambia de país, otro tiene `off_hours_ratio` constante porque siempre trabajó el mismo turno, etc.) — agrupar solo por cardinalidad `k` mezclaría poblaciones de features de identidad distinta bajo la misma etiqueta.

**Resolución aplicada:** por uid, se calculó la varianza muestral (`ddof=1`, mismo criterio que Welford) de cada una de las 8 features sobre todo su historial disponible (todas sus filas del parquet para ISO; todos sus eventos aplanados de todas sus secuencias para LSTM). Se aplicó el mismo guard que `_feature_z` (`api/app/scoring/personal_baseline_service.py:51-61`): `n>=2` y `variance>1e-9` (tolerancia numérica de `mc_synthetic.py`, sesión 48). Esto da, por uid, un **patrón exacto** = subconjunto de columnas calificadas — no solo su tamaño.

**Simplificación declarada:** esto usa varianza estática sobre todo el historial del uid ya procesado, no el Welford incremental real de producción (que solo ve el prefijo de eventos ya vistos hasta cada momento del historial). Aproximación razonable para caracterizar qué features "normalmente" calificarían para ese uid, no idéntica al guard en vivo.

**Refinamiento sobre el plan original** (encontrado necesario al ejecutar, no un desvío arbitrario): en vez de estimar una matriz de correlación separada por cada patrón — imposible de poolear de forma coherente entre patrones que difieren en qué columna exacta falta, ya que no comparten identidad de columna en todas las posiciones — se reprodujo exactamente el método de sesión 48: **una sola matriz de correlación poblacional completa** (todas las filas, las 8 columnas) por lado, de la cual se extrae el submatriz k×k correspondiente a cada patrón observado. El umbral de volumen por patrón pasa entonces a gobernar representatividad del patrón en la población real (cuántos uid caen en ese patrón), no la estimación de la correlación en sí — que ya está bien estimada con decenas de miles de filas pooled por lado.

## 3. Umbral de volumen mínimo

Sin derivación formal — juicio razonado, mismo nivel de honestidad epistémica que sesiones 46/48/49:

- **≥30 uid independientes** contribuyendo al patrón: regla práctica de estabilidad de correlación de Pearson bajo CLT informal.
- **≥10·k filas pooled**: regla práctica para una matriz de covarianza k×k (`k(k+1)/2` entradas únicas), más generosa que el mínimo estricto `k+1` para no-singularidad.

Si cualquiera de los dos falla, el patrón queda marcado `[INSUFICIENTE]` — sin k_eff/c de relleno.

## 4. Matrices de correlación poblacional completas (8×8)

**ISO** (61283 filas, 908 uid):

|                      | n_events | n_dist_types | n_dist_countries | n_file_ev | n_login_ev | avg_hour | off_hours | type_entropy |
|---|---|---|---|---|---|---|---|---|
| n_events             | 1.000 | 0.088 | 0.006 | 0.824 | 0.561 | 0.018 | -0.023 | -0.080 |
| n_distinct_types     | 0.088 | 1.000 | -0.008 | 0.090 | 0.011 | 0.026 | -0.150 | 0.713 |
| n_distinct_countries | 0.006 | -0.008 | 1.000 | 0.006 | 0.004 | 0.014 | -0.025 | -0.003 |
| n_file_events        | 0.824 | 0.090 | 0.006 | 1.000 | 0.009 | 0.009 | -0.032 | -0.083 |
| n_login_events       | 0.561 | 0.011 | 0.004 | 0.009 | 1.000 | 0.014 | 0.007 | -0.017 |
| avg_hour             | 0.018 | 0.026 | 0.014 | 0.009 | 0.014 | 1.000 | -0.345 | -0.007 |
| off_hours_ratio      | -0.023 | -0.150 | -0.025 | -0.032 | 0.007 | -0.345 | 1.000 | -0.025 |
| type_entropy         | -0.080 | 0.713 | -0.003 | -0.083 | -0.017 | -0.007 | -0.025 | 1.000 |

Correlaciones fuertes coherentes con sesión 48: `n_events`↔`n_file_events` (0.824, más débil que el 0.999 de sesión 48 — ver §6), `n_distinct_types`↔`type_entropy` (0.713, cerca de 0.897 de sesión 48), `avg_hour`↔`off_hours_ratio` (-0.345, bastante más débil que -0.711 de sesión 48).

**LSTM** (8,486,850 eventos aplanados, 234 uid):

|                 | type_enc | hour_sin | hour_cos | dow_sin | dow_cos | time_delta | country_ch | type_ch |
|---|---|---|---|---|---|---|---|---|
| type_encoded    | 1.000 | -0.033 | 0.147 | -0.045 | -0.001 | 0.017 | 0.029 | 0.484 |
| hour_sin        | -0.033 | 1.000 | -0.009 | -0.029 | -0.046 | 0.005 | 0.001 | -0.026 |
| hour_cos        | 0.147 | -0.009 | 1.000 | -0.115 | 0.011 | 0.001 | -0.004 | 0.069 |
| dow_sin         | -0.045 | -0.029 | -0.115 | 1.000 | 0.063 | -0.000 | 0.000 | -0.016 |
| dow_cos         | -0.001 | -0.046 | 0.011 | 0.063 | 1.000 | 0.004 | -0.005 | 0.010 |
| time_delta_sec  | 0.017 | 0.005 | 0.001 | -0.000 | 0.004 | 1.000 | 0.005 | 0.017 |
| country_changed | 0.029 | 0.001 | -0.004 | 0.000 | -0.005 | 1.000 | 1.000 | 0.032 |
| type_changed    | 0.484 | -0.026 | 0.069 | -0.016 | 0.010 | 0.017 | 0.032 | 1.000 |

`type_encoded`↔`type_changed` (0.484, cerca del 0.437 de sesión 48), `hour_sin`↔`hour_cos` (-0.009, aún más débil que el 0.174 de sesión 48).

## 5. Resultados — patrones con volumen suficiente

### ISO

| k | features que califican | falta | n_uid | n_filas | k_eff | c | mediana naive | mediana corregida |
|---|---|---|---|---|---|---|---|---|
| 3 | n_events, n_login_events, avg_hour | n_distinct_countries, n_distinct_types, n_file_events, off_hours_ratio, type_entropy | 30 | 112 | 2.479463 | 1.209939 | 46.662 | 49.107 |
| 4 | n_events, n_login_events, avg_hour, off_hours_ratio | n_distinct_countries, n_distinct_types, n_file_events, type_entropy | 32 | 968 | 3.285882 | 1.217329 | 47.429 | 49.577 |
| 6 | n_events, n_distinct_types, n_file_events, n_login_events, avg_hour, type_entropy | n_distinct_countries, off_hours_ratio | 33 | 171 | 3.971452 | 1.510782 | 45.178 | 49.344 |
| **7** | n_events, n_distinct_types, n_file_events, n_login_events, avg_hour, off_hours_ratio, type_entropy | **n_distinct_countries** | 152 | 25324 | **4.733071** | **1.478955** | 46.364 | 49.870 |
| 8 | (las 8) | — | 61 | 31289 | 5.636461 | 1.419330 | 46.584 | 49.518 |

`k=1, 2, 5`: **ningún patrón alcanzó volumen suficiente** — `[INSUFICIENTE]` explícito, sin k_eff/c reportado:
- k=1: `avg_hour` (n_uid=24, n_filas=56), `n_distinct_countries` (n_uid=1, n_filas=2).
- k=2: `avg_hour,off_hours_ratio` (n_uid=11), `n_events,n_login_events` (n_uid=2), 2 patrones más con n_uid=1.
- k=5: 7 patrones distintos observados, el mayor con n_uid=8 (`n_events,n_distinct_types,n_login_events,avg_hour,type_entropy`) — ninguno cerca de 30.
- k=7 (otros patrones, además del comparable a sesión 48): falta `n_file_events` (n_uid=13, n_filas=2057), falta `off_hours_ratio` (n_uid=3, n_filas=30) — ambos `[INSUFICIENTE]`.
- k=6 (otros patrones): n_uid=7 y n_uid=1 — `[INSUFICIENTE]`.
- k=4 (otros patrones): n_uid=9, 3, 1, 1 — `[INSUFICIENTE]`.
- k=3 (otros patrones): n_uid=2, 1 — `[INSUFICIENTE]`.

`k=0` (ninguna feature califica, uid con `n<2` filas o historial totalmente constante): **493 uid, 494 filas** — no es un caso de k_eff en absoluto: en producción, `personal_risk_percentile` devuelve `None` cuando `zs` está vacío (`personal_baseline_service.py:83-85`), equivalente a `w_personal` efectivo 0. Informativo, no una brecha de calibración.

### LSTM

| k | features que califican | falta | n_uid | n_filas | k_eff | c | mediana naive | mediana corregida |
|---|---|---|---|---|---|---|---|---|
| **7** | type_encoded, hour_sin, hour_cos, dow_sin, dow_cos, time_delta_sec, type_changed | **country_changed** | 143 | 2719800 | **6.472522** | **1.081495** | 49.244 | 49.841 |
| 8 | (las 8) | — | 67 | 5760300 | 7.464164 | 1.071788 | 48.908 | 49.415 |

`k=1, 2, 3, 4`: **nunca observados** en los 234 uid disponibles — no hay ningún uid cuya varianza colapse a tan pocas features del lado LSTM.

`k=5, 6`: observados pero `[INSUFICIENTE]`:
- k=5: `type_encoded,hour_sin,hour_cos,time_delta_sec,type_changed` (n_uid=2, n_filas=1450).
- k=6: `hour_sin,hour_cos,dow_sin,dow_cos,time_delta_sec,type_changed` (n_uid=18, n_filas=5050), `type_encoded,hour_sin,hour_cos,dow_sin,dow_cos,time_delta_sec` (n_uid=4, n_filas=250).

**Validación Monte Carlo (`z ~ MVN(0, R_sub)`, R_sub = submatriz real de la matriz de correlación poblacional, 20000 muestras, seed=50):** para todos los patrones con volumen suficiente, la mediana simulada del percentil corregido (`100*chi2.cdf(S/c, df=k_eff)`) cae en el rango 49.1–49.9 — sistemáticamente más cerca de 50 que la variante naive (`df=k` sin corregir, rango 45.2–49.2). Confirma, con datos reales de población amplia (no solo 3 uid), que el mecanismo de corrección Satterthwaite-Welch + factor de escala sigue centrando bien el estadístico para comportamiento típico — refuerza la validez **general** de la forma funcional de B_eff.

## 6. Comparación explícita contra sesión 48 (k=7)

| lado | sesión 48 (3 uid) | esta sesión (población amplia) | diferencia relativa en k_eff |
|---|---|---|---|
| ISO | k_eff=3.922378, c=1.784417 | k_eff=4.733071, c=1.478955 | **+20.7%** |
| LSTM | k_eff=5.974287, c=1.171700 | k_eff=6.472522, c=1.081495 | **+8.3%** |

**No son cercanos, especialmente del lado ISO** — se señala explícitamente, sin promediar ni descartar la diferencia. Ambas discrepancias van en la misma dirección (`k_eff` de esta sesión más alto, `c` más chico — corrección menos agresiva que la de sesión 48).

**Hipótesis no confirmada** (no se investigó, se deja consignada como tal): la matriz de correlación de sesión 48, aunque descrita como "datos reales pooled de los 3 uid", estaba dominada en la práctica por un solo uid muy activo (`big-maroon-lynx-radiocontroller`, 59249 de los 67532 eventos totales pooled = 88%) — podría estar capturando más la estructura de correlación temporal/de comportamiento de ESE uid en particular que una correlación poblacional genuina. La matriz de esta sesión, pooled sobre 908 uid (ISO) / 234 uid (LSTM) reales y diversos, es candidata a ser más representativa — pero esto no está confirmado, es una hipótesis razonable, no una prueba.

## 7. Conclusión — ¿alcanza para producción?

**No.** Razones explícitas:

1. **Discrepancia sustancial sin explicación confirmada** en el único patrón directamente comparable contra la evidencia previa (k=7): ~21% ISO, ~8% LSTM. Señal de que la estimación de k_eff/c es sensible a la composición de la muestra usada — no está estabilizada todavía, ni siquiera para el caso mejor cubierto.
2. **Cobertura de k incompleta.** De los 8 valores posibles de `k` por lado: ISO tiene evidencia con volumen suficiente para 5 de 8 (`k∈{3,4,6,7,8}`) — `k=1,2,5` quedan sin ningún patrón calibrable. LSTM cubre solo 2 de 8 (`k∈{7,8}`) — `k=1-4` ni siquiera se observan en esta población, `k=5,6` se observan pero sin volumen. El pedido original de cubrir `k=1` a `8` **no se satisface** con los datos disponibles.
3. **Para `k<7`, el patrón calibrado es uno específico entre varios observados con esa misma cardinalidad** — no representa "cualquier" caso de esa cardinalidad, solo ese subconjunto exacto de features. No es generalizable a los otros patrones del mismo `k` que quedaron `[INSUFICIENTE]`.
4. **Brecha no cuantificada entre esta aproximación (varianza estática sobre historial completo ya procesado) y el Welford incremental real de producción** (que ve solo el prefijo de eventos vistos hasta cada momento del historial de cada uid).
5. Independientemente de qué tan bien se calibre B_eff: `sesiones_49.md` ya confirmó que B_eff **no cierra** el residuo `[MISMATCH]` del caso de historial maduro (causa no relacionada — arrastre de `hybrid_anchor`/`lstm_risk_user`, confirmado por código y datos, no atribuible a `_rms_percentile`). Esta sesión no cambia esa conclusión ni la revisita.

**Lo que sí mejora respecto a sesión 48:** evidencia con volumen sólido (30-152 uid, cientos a millones de filas) para los dos valores de `k` más comunes y operativamente más relevantes (`k=7`, usuarios con historial rico salvo un país fijo; `k=8`, usuarios plenamente maduros) — si se decidiera avanzar con B_eff, estos dos casos tienen mejor respaldo que antes, aunque con números que **reemplazan, no confirman**, los de sesión 48. El resto de la tabla (`k=1-6` salvo las excepciones puntuales de arriba) sigue sin evidencia suficiente.

**Qué falta para cerrar esto, si se quisiera seguir:** (a) resolver la discrepancia de k=7 antes de fijar cualquier constante — posiblemente repetir la estimación de sesión 48 con una matriz de correlación ponderada por uid en vez de por evento/día, para no dejar que un uid muy activo domine una muestra de 3; (b) si `k=1,2,5` (ISO) o `k=1-6` (LSTM) importan en la práctica — son justamente los casos de usuarios con poco historial, el régimen `en_aprendizaje` — se necesitaría muestreo dirigido adicional, no solo lo ya procesado; (c) validar contra Welford incremental real en vez de varianza estática sobre el historial completo.

## Estado final

- `git status --porcelain` sobre `api/`, `agent/`, `frontend/`, `scripts/`: idéntico antes y después de esta sesión (limpio) — ningún archivo de producción tocado.
- Script (`sesion50_keff_wide.py`) y sus CSV de resultados/matrices de correlación viven en el scratchpad de la sesión, fuera del repo — no comiteados ni dejados en `scripts/`.
- Venv descartable reutilizado (`C:\venv_zagg_proto`); único cambio ahí fue `pip install pyarrow` (fuera del repo).
- Este archivo (`docs/general/sesiones_50.md`) es la única adición dentro del repo — **no comiteado, queda pendiente de confirmación explícita del usuario.**
- Sin veredicto sobre si aplicar B_eff a producción — la evidencia ampliada sigue sin alcanzar el estándar de "población representativa" de `CLAUDE.md`, con la discrepancia de k=7 como el hallazgo más urgente a resolver antes de dar cualquier paso más.
