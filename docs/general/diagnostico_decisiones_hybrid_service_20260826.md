# Diagnóstico de impacto: 5.A / 5.B / 5.C de `hybrid_service.py`

Rama `analysis/decisiones-hybrid-service`, creada desde `analysis/arquitectura-general` (mismo commit `1aeec65` que `analysis/correlacion-iso-lstm`). **Diagnóstico puro, sin cambios de código.** Continúa `docs/general/diagnostico_arquitectura_general_20260826.md`, que dejó 3 hallazgos en `hybrid_service.py` confirmados solo por lectura de código (5.A, 5.B, 5.C) y recomendó explícitamente repetir el ejercicio de medición de impacto poblacional que ya se hizo para el sesgo del RMS (`docs/general/diagnostico_rms_personal_risk.md`) antes de tocar cualquier fórmula. Esta sesión cierra esa brecha para 5.A y 5.B; 5.B resultó más difícil de acotar de lo previsto en el plan inicial de esta sesión, y **5.A dio un resultado bien distinto del hipotetizado originalmente** — ver sección 1.

Todas las funciones de fórmula (`apply_temporal_decay`, `assign_nivel`, `combine_weighted_average`) se reutilizan tal cual desde `scripts/_score_common.py`, nunca reimplementadas. Ningún dato usado requirió reprocesar `data/clue.json` (14.86 GB) — se usaron los parquets ya derivados (`data/processed/score_hibrido/isoforest_risk_full.parquet`, `lstm_risk_full.parquet`, `data/user_profile_entropy.csv`, `data/processed/clean_valid_*.parquet`, `data/feature/type_encoding.pkl`). Script de medición en scratch (no comiteado, ver "Estado final").

---

## 1. 5.A — El piso no sobrevive al decay, solo la etiqueta

**Mecanismo** (`hybrid_service.py:275` persiste `state.last_day_score` pre-piso como ancla; `assign_nivel_con_piso`, líneas 283-286, solo relabela la respuesta del evento actual). La hipótesis original: "si el blend numérico da 30 pero `is_anomaly_iso` o `is_anomaly_lstm_user` disparó, el evento se muestra como alto pero el ancla arranca desde 30 mañana."

### 1.1 Lado IsoForest puro (`COBERTURA_PARCIAL`, antes de que el LSTM complete su primer chunk): estructuralmente inerte

Se simularon dos cadenas de ancla sobre los 61.283 registros uid-día reales (908 uids, `isoforest_risk_full.parquet`), usando `apply_temporal_decay` real: (a) la actual — el ancla se alimenta con `risk_score_iso` crudo; (b) una corrección hipotética — el ancla se alimenta con `max(risk_score_iso, 70.0)` en los días donde `is_anomaly_iso=True`, simulando "el ancla incorpora el piso."

**Resultado: 0 de 61.283 filas divergen (0.00%).** La razón no es que el problema no exista, es que **es matemáticamente imposible en este lado**: `is_anomaly_iso` y `risk_score_iso` provienen ambos de la misma `decision_function_raw` de IsolationForest — uno es un umbral de contaminación (~2%) sobre esa función, el otro es su percentil-transform (`to_risk_percentile`, `_score_common.py:31-38`). Verificado empíricamente: de los 1.078 uid-días con `is_anomaly_iso=True`, el `risk_score_iso` mínimo observado es **98.0** (mediana 99.0). Es decir, un día que IsoForest marca anómalo **siempre** tiene ya un `risk_score_iso` muy por encima de 70 — el escenario "score bajo pero anómalo" no ocurre en el lado ISO puro, por construcción, no por casualidad de los datos.

### 1.2 Lado combinado (`COBERTURA_COMPLETA`, blend 50/50 iso+lstm): acá sí vive el problema real

El mismo patrón se repite en el lado LSTM aislado: de 169.737 chunks evaluados (234 uids, `lstm_risk_full.parquet`), 6.520 tienen `is_anomaly_lstm_user=True`, con `risk_score` (percentil del error de reconstrucción) mínimo 96.2 (mediana 98.0) — también auto-consistente.

Pero el score que persiste como ancla bajo `COBERTURA_COMPLETA` no es el de un solo modelo: es `combine_weighted_average(risk_iso, risk_lstm, w_iso=0.5)` — un promedio 50/50 (`hybrid_service.py:267-269`). Un día puede tener **un** lado disparando el piso (~97-99 de ese lado) mientras el **otro** lado, ese mismo día, da un valor bajo — y el blend sí puede quedar por debajo de 70 aunque el evento se muestre como "alto" en pantalla. No existe en los parquets derivados una clave común (uid+fecha) para unir ambos lados evento a evento sin reprocesar el stream crudo (mismo hueco que el diagnóstico del RMS ya aceptó para el lado LSTM) — así que esto se estima **analíticamente, bajo supuesto de independencia entre ambos modelos** (premisa de diseño explícita en `CLAUDE.md`: "cubren dos tipos de anomalía... modelos no supervisados"), no con una medición unida exacta:

| Lado disparador | Score propio en el disparo (mediana real) | Umbral que necesita el OTRO lado para que blend&nbsp;&lt;&nbsp;70 | P(marginal, población) de que el otro lado esté por debajo |
|---|---|---|---|
| IsoForest dispara | 99.0 | LSTM &lt; 41.0 | **43.4%** |
| LSTM dispara | 98.0 | ISO &lt; 42.0 | **41.1%** |

Bajo el supuesto de independencia entre modelos (no verificado con datos unidos, pero es la premisa de diseño del propio proyecto), **~4 de cada 10 eventos que disparan el piso por un solo lado plausiblemente persisten un ancla por debajo de "alto"** al día siguiente — el escenario que 5.A describe no es raro, es sustancial, pero **solo en el camino combinado**, que además no cubre a toda la población: solo 234 de 908 uids (25.8%) tienen historial suficiente para llegar a `COBERTURA_COMPLETA` en este dataset (los que alguna vez completaron ≥1 chunk LSTM de 50 eventos).

### Alternativas

| Opción | Qué resuelve | Trade-off nuevo | Invasividad |
|---|---|---|---|
| Persistir el ancla ya con el piso aplicado (`closed_day_score = max(score, umbral_bajo_de_nivel_piso)` antes de `_fold_in_closed_day`) | El ancla nunca decae por debajo de lo que el piso ya indicó | El piso deja de ser "solo una etiqueta de display" — ahora tiene memoria persistente, cambia el comportamiento de decay para todos los días subsiguientes, no solo el evento puntual. Requiere decidir *qué* valor usar como piso numérico (¿el mínimo del rango "alto" = 70? ¿el score real del evento, ya de por sí ~97-99?) | Media — toca `_fold_in_closed_day`/`_mutate`, no el contrato del evento ni el modelo |
| Persistir un flag booleano adicional (`ancla_tocó_piso_ese_día`) sin tocar el valor numérico, y mostrarlo en el dashboard/explicabilidad | Transparencia: el analista ve que hubo un evento de piso aunque el ancla numérica no lo refleje, sin cambiar el decay | No resuelve el problema de fondo (el ancla sigue decayendo "como si no hubiera pasado nada") — solo lo hace visible | Baja — un campo nuevo, sin tocar la fórmula |
| Dejarlo como está, documentando explícitamente que el piso es una protección de *visualización del evento puntual*, no de memoria del sistema | Cero riesgo de romper el decay calibrado (aunque sin calibración empírica propia, es el comportamiento ya validado contra la demo) | El comportamiento contraintuitivo persiste: un evento "alto" en pantalla puede ir seguido de un "bajo" al día siguiente sin que haya pasado nada, en el ~40% de casos donde el otro modelo no acompaña | Ninguna |

---

## 2. 5.B — `w_personal` no refleja qué tan sólido es el Welford que pondera

**Mecanismo confirmado leyendo `_mutate` completo** (`hybrid_service.py:154-316`): `update_personal_baseline` se invoca **una vez por evento recibido**, no una vez por día — así que, en principio, `total_events` y el `n` del Welford avanzan al mismo ritmo... salvo por el freeze: se congela por completo (ambos lados, ISO y LSTM) si `is_anomaly_iso or is_anomaly_lstm_user` en ese evento (`personal_baseline_service.py:38-39`), y el lado LSTM además solo actualiza si `type_encoded is not None` (`hybrid_service.py:227-229`).

### Medición: `frozen_fraction` (proxy, cota inferior) en uids ya "maduros"

Cruzando `total_events` (`data/user_profile_entropy.csv`, 908/908 matcheados) con la fracción de días marcados `is_anomaly_iso=True` por uid (`isoforest_risk_full.parquet`) — un proxy día-nivel de "cuánto del historial quedó congelado", no evento-nivel exacto (ese requeriría reprocesar el stream crudo para reconstruir el agregado diario evento a evento, fuera de alcance, mismo criterio que el resto de este documento):

- **291 de 908 uids (32.0%)** ya alcanzan `w_personal` en su techo (`total_events ≥ 20` → `W_PERSONAL_MAX=0.7`).
- De esos 291, `frozen_fraction` (días anómalos / días totales) tiene mediana **0**, media **1.6%**, p90 **4.3%**, máximo **50%**.
- **114 de 291 (39.2%)** tienen al menos un día congelado; **26 de 291 (8.9%)** superan el 5% de sus días congelados.
- Esto es una **cota inferior**: solo cuenta el freeze por el lado ISO (día-nivel). El freeze real también ocurre por `is_anomaly_lstm_user` evento a evento (sin fecha en los parquets derivados, no unible sin reprocesar) — el `n` real del Welford está, como mínimo, tan bajo como lo medido acá, probablemente más.

| Bucket `total_events` | uids | `w_personal` mediana | `frozen_fraction` mediana |
|---|---|---|---|
| 1-5 | 437 | 0.070 | 0.0 |
| 6-20 | 180 | 0.315 | 0.0 |
| 21-50 | 57 | 0.700 | 0.0 |
| 51-100 | 22 | 0.700 | 0.0 |
| 100+ | 124 | 0.700 | 0.0 |

La mediana es 0 en todos los buckets — el problema no es un desvío típico, está **concentrado en la cola** (el 8.9% de uids maduros con >5% de días congelados), consistente con el patrón ya visto en el sesgo del RMS ("la varianza de un Welford con `n` chico está mal estimada... causa distinta pero relacionada").

### Gate LSTM (`type_encoded is not None`): medido, resultó empíricamente inerte para esta población

Se verificó cobertura del vocabulario (`data/feature/type_encoding.pkl`, 44 tipos) contra los eventos crudos reales: **0% fuera de vocabulario** en `clean_valid_*.parquet` (8.494.589 eventos, 17 archivos, 44/44 tipos matcheados) y en `anonymous_ip`/`low_activity`. `clean_service_account` mostró 4.25% fuera de vocabulario (muestra de 5 de 84 archivos) — pero las cuentas de servicio superan `SERVICE_ACCOUNT_VOLUME_THRESHOLD` (500k eventos) en la práctica y reciben `COBERTURA_SIN_SCORE` (`_sin_score_response`), donde `personal_baseline` no aplica. **Conclusión: el segundo gate de 5.B (vocabulario LSTM) no es un problema real hoy** — el vocabulario fue construido desde el mismo dataset de usuarios válidos, cobertura total. Podría volverse relevante si aparecen tipos de evento nuevos no vistos en entrenamiento, pero eso no está ocurriendo en este dataset.

### Alternativas

| Opción | Qué resuelve | Trade-off nuevo | Invasividad |
|---|---|---|---|
| Ponderar `w_personal` por el `n` real del Welford (mínimo entre ambos lados, o por lado) en vez de `total_events` | Alinea el peso del blend con cuánta evidencia real respalda el baseline que pondera | El diagnóstico de arquitectura general ya señaló que este tipo de fix es **algebraicamente inerte del lado ISO en el RMS** porque las 8 features de un lado comparten un único `n` — acá el mismo argumento no aplica igual (5.B es sobre el peso del *blend*, no sobre la agregación RMS entre features), pero sigue exigiendo decidir qué `n` usar cuando ISO y LSTM tienen `n` distintos (¿mínimo? ¿promedio? ¿un peso por lado en vez de uno global?) | Media — toca `_peso_personal` y su firma, no el contrato del evento |
| Dejar `w_personal` como está, pero exponer el `n` real del Welford en la explicabilidad (XAI) para que el analista vea cuándo el peso "0.7" descansa en poca evidencia | Transparencia sin tocar la fórmula de riesgo | No resuelve el problema, solo lo hace auditable | Baja |
| No hacer nada — aceptar que en la cola (~9% de uids maduros) el blend pondera de más un baseline delgado, documentando el trade-off | Cero riesgo de tocar una fórmula ya validada contra la demo | El sesgo de cola persiste sin mitigación, igual que el sesgo del RMS quedó sin fix aplicado | Ninguna |

---

## 3. 5.C — Asimetría de tasa base entre los dos triggers del piso

Sin medición nueva: es una decisión de negocio, no un bug cuantificable (mismo veredicto que el diagnóstico previo). `is_anomaly_iso` calibra al ~2% (`contamination`, heredado de Fase4); `is_anomaly_lstm_user` al top 5% (`LSTM_USER_PERCENTIL_PISO=95.0`, `lstm_service.py:20`) — confirmado también empíricamente arriba (sección 1.2): la tasa de disparo LSTM observada en el dataset (6.520/169.737 ≈ 3.84%) es más alta que la de ISO (1.078/61.283 ≈ 1.76%), consistente con la asimetría de diseño.

### Alternativas

| Opción | Qué resuelve | Trade-off nuevo | Invasividad |
|---|---|---|---|
| Igualar ambos triggers al 2% (bajar sensibilidad LSTM) | Ambos modelos contribuyen al piso con la misma tasa base — el OR deja de estar sesgado hacia el LSTM | Menos eventos LSTM disparan el piso — si el LSTM captura un tipo de anomalía real que el 5% actual sí detectaba, se pierde sensibilidad ahí | Baja — un solo valor de config |
| Igualar ambos al 5% (subir sensibilidad ISO) | Mismo objetivo, en la otra dirección | Más eventos ISO disparan el piso — más `terminar_procesos`/`denegar_carpeta` por falsos positivos del lado ISO | Baja |
| Mantener la asimetría, pero documentarla como decisión consciente (ej. "LSTM detecta patrones más sutiles, amerita mayor sensibilidad") | No cambia nada del comportamiento actual, solo cierra la brecha de documentación que señaló el diagnóstico previo | Ninguno — es la opción de menor riesgo si la asimetría fue, de hecho, una decisión implícita razonable | Ninguna (solo `CLAUDE.md`) |
| Ponderar el OR de forma desigual en vez de igualar tasas (ej. exigir que el disparo LSTM sea "más extremo" dentro de su propia cola para contar igual que un disparo ISO) | Reconoce la asimetría de tasas base sin igualar los percentiles de calibración de cada modelo | Introduce un parámetro nuevo sin evidencia empírica propia — mismo patrón de deuda de calibración que el resto del pipeline (`w_iso`, `vida_media_dias`, umbrales) | Media |

---

## 4. Tabla priorizada final

| Hallazgo | Impacto medido | Evidencia | Acción sugerida |
|---|---|---|---|
| 5.A (camino combinado, `COBERTURA_COMPLETA`) | **Alto** — ~41-43% de disparos de piso por un solo modelo (estimación analítica, no unión exacta) plausiblemente persisten un ancla por debajo de "alto" | Empírica (marginales reales) + analítica (independencia entre modelos, no verificada con datos unidos) | Decisión de diseño explícita: ¿el ancla debe incorporar el piso? Ver preguntas 1-2 |
| 5.A (camino ISO puro, `COBERTURA_PARCIAL`) | **Nulo** — 0.00% de divergencia en 61.283 filas reales, estructuralmente imposible | Empírica, exacta | Ninguna — descartar como preocupación en este camino específico |
| 5.B | **Medio-bajo, concentrado en cola** — 8.9% de uids maduros con >5% de días congelados (cota inferior, solo lado ISO) | Empírica (proxy día-nivel), con hueco reconocido del lado LSTM evento-nivel | Ver pregunta 3 |
| 5.B (gate vocabulario LSTM) | **Nulo hoy** — 0% fuera de vocabulario en usuarios válidos | Empírica, exacta | Ninguna — vigilar si aparecen tipos de evento nuevos a futuro |
| 5.C | N/A — decisión de negocio, no bug | Empírica solo en confirmar la asimetría de tasas (1.76% vs 3.84% observado) | Ver pregunta 4 |

---

## Preguntas — requieren decisión del autor antes de escribir código

1. **¿El ancla numérica (`hybrid_anchor`) debe incorporar el piso, o el piso se queda como una regla de solo-visualización del evento puntual, como hoy?** Si la respuesta es "sí, debe incorporarlo": el hallazgo de la sección 1.2 muestra que esto importa sobre todo en el camino combinado (`COBERTURA_COMPLETA`), donde ~4 de cada 10 disparos de piso por un solo modelo dejan un ancla que decae desde un valor bajo. En el camino ISO puro (`COBERTURA_PARCIAL`) el problema no existe — no haría falta tocar nada ahí.

2. **Si el ancla debe incorporar el piso, ¿con qué valor?** ¿El mínimo del rango "alto" (70.0, el borde del umbral)? ¿El score real del lado que disparó (que empíricamente ronda 97-99, mucho más agresivo)? ¿Algo intermedio? Cada opción cambia cuánto "memoriza" el sistema un evento de piso frente al siguiente día de actividad normal.

3. **¿Vale la pena rediseñar `_peso_personal` para usar el `n` real del Welford en vez de `total_events`, sabiendo que el impacto medido hoy es modesto y concentrado en una cola chica (8.9% de uids maduros, y eso es cota inferior)?** Alternativa de menor esfuerzo: solo exponer el `n` real en la explicabilidad, sin tocar la fórmula del peso.

4. **¿La asimetría de tasa base entre IsoForest (2%) y LSTM (5%) fue una decisión intencional (el LSTM debería ser más sensible) o un efecto secundario no discutido de heredar un percentil "ajustable" sin re-derivarlo?** Pregunta de negocio pura — no requiere evidencia empírica adicional para decidir, solo una decisión declarada. Si la respuesta es "no fue intencional", ¿converge a 2%, a 5%, o se documenta la asimetría como consciente sin cambiar nada?

5. Confirmar límite de alcance: esta sesión midió con los parquets ya derivados, sin reprocesar `data/clue.json`. La medición de 5.A/5.B en el camino combinado usa un supuesto de independencia entre modelos (no verificado con datos unidos evento a evento) y un proxy día-nivel para el freeze de 5.B. **¿Amerita una sesión futura que reprocese el stream crudo para una medición exacta y unida, o esta rigurosidad (empírica donde es posible + analítica explícitamente marcada donde no) alcanza para decidir?**

---

## Estado final

Sin cambios de código en `agent/`, `api/`, `frontend/` ni `scripts/`. Único archivo nuevo: este documento. El script de medición (`measure_5a_5b.py`) y el chequeo de vocabulario (`check_oov_other_categories.py`) viven en el directorio de scratch de la sesión, fuera del repo — no se comitean, mismo criterio que las sesiones previas de diagnóstico. Este documento queda pendiente de confirmación del autor antes de que cualquiera de sus alternativas se implemente.
