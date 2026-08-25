# Auditoría de calidad — Fase1_analisis a Fase6_score_hibrido (pre corrida real)

Sesión **100% de solo lectura**: ningún notebook fue modificado, ninguna celda fue
ejecutada, ningún artefacto de `scripts/models/` ni de `models/score_hibrido/` fue
tocado. Se lee el código fuente de las 6 fases (`scripts/Fase1_analisis.ipynb` →
`Fase6_score_hibrido.ipynb`), los módulos compartidos `scripts/_score_common.py` /
`scripts/_audit_common.py`, `models/score_hibrido/config_score_hibrido.json`, y los
6 notebooks `Auditoria1`-`Auditoria6` (para no re-diagnosticar lo que ya investigaron).
Motivo: se viene la primera corrida real de Fase1-6 sobre `clue_combinado.json`
(RF-19/20/21 implementados, camino de promoción real nunca ejercitado).

## Corrección sobre el insumo previo citado en el pedido

Se pidió partir de `docs/general/resumen_hallazgo_rms_revision_arquitectura.md` y de
2 hallazgos atribuidos a `diagnostico_rf19_20_21_reentrenamiento_automatico.md` /
`rf21_diagnostico_metricas_hotswap.md`. Verificado por lectura completa de los 3:

- El primer archivo **no existe** en el repo (grep por nombre y por contenido
  equivalente, sin resultados). No se pudo usar como insumo.
- Los otros dos documentos existen pero **no contienen** los hallazgos de Fase2
  (`unclassified` descartado en silencio) ni de Fase3 (`StandardScaler` re-fiteado) —
  son diagnósticos de infraestructura RF-19/20/21 (fuente de eventos, scheduler,
  hot-swap de `artifacts.py`), no de calidad de Fase2/Fase3.
- Esos 2 hallazgos sí existen, ya documentados con el mismo nivel de detalle, en
  **`docs/general/diagnostico_adapter_rf19_pipeline.md`** (sesión 2026-08-22,
  sección 3). Se tratan como terreno cubierto (no se re-reportan como nuevos) y se
  evalúa si conviene resolverlos ahora en la sección de recomendación final.

---

## Fase1_analisis.ipynb

### A) Correctitud

**El criterio narrado para detectar cuentas de servicio (volumen + entropía) nunca se
implementa — el criterio final descarta la entropía por completo.** El notebook
construye la narrativa en 3 pasos: (1) calcula `entropy_bits` por uid y lo persiste en
`user_profile_entropy.csv`; (2) define `volume_threshold` (percentil 99) y
`entropy_threshold` (percentil 25) y el scatter plot rotula "candidatos a cuenta de
servicio en la esquina inferior derecha" (alto volumen **y** baja entropía) — ese
criterio combinado da **0 candidatos** (celda `69d29491`); (3) la celda siguiente
(`ff19df88`) abandona la entropía y fija `volume_threshold = 500_000` con el comentario
`# ajustar según lo que veas en la Celda E`, usando **solo volumen**. Ese es el valor
que efectivamente viaja a Fase2/Fase6 (`SERVICE_ACCOUNT_VOLUME_THRESHOLD`). El campo
`entropy_bits` queda persistido en el CSV pero **ningún notebook posterior lo lee** —
la columna es enteramente narrativa/exploratoria, no participa de ninguna
clasificación real. Evidencia: `clean_record()` (Fase2) y `classify_user()`
(Fase2/Fase6) solo comparan `row['total_events']`, nunca `row['entropy_bits']`.

**Severidad: no bloqueante.** No es un bug que rompa nada — el pipeline es
consistente en usar solo volumen de punta a punta — pero es una discrepancia real
entre lo que el notebook narra que hace (criterio dual) y lo que efectivamente
implementa (criterio simple). Vale la pena, como mínimo, ajustar el comentario/
markdown para no sugerir un criterio que no se usa.

**`volume_threshold=500_000` y `LOW_ACTIVITY_THRESHOLD` (implícito =20 en la celda
`7269890d`) son literales hardcodeados de forma independiente en 4 lugares del
repo** (Fase1 celda `ff19df88`, Fase2 celda `6c0321be`, Fase6 celda 2, y
`Auditoria1_usuarios_faltantes.ipynb` celda `e8ca5815`) — ningún archivo los define
una sola vez para que los demás importen. Hoy son consistentes (los 4 usan
literalmente `500_000` y `20`) pero es puro mantenimiento manual: nada impide que una
futura recalibración cambie uno sin actualizar los otros 3, produciendo `entity_category`/
`cobertura` divergentes de forma silenciosa (no hay ningún assert cruzado entre
notebooks que lo detectaría, salvo los asserts puntuales de `Auditoria1`/`Fase6` que
validan cantidades ya conocidas de antemano — 291/234/674 — y fallarían recién ahí,
no en el punto de la divergencia real).

**Severidad: no bloqueante para esta corrida** (los 4 valores están sincronizados hoy,
confirmado por lectura), **pero de bajo costo de arreglo** — se resolvería con una
constante compartida (ej. en `_score_common.py`, que ya cumple ese rol para otros
parámetros de Fase6) y sin tocar la lógica de ningún notebook.

### B) Supuestos metodológicos

- **`SERVICE_ACCOUNT_VOLUME_THRESHOLD=500_000` y `LOW_ACTIVITY_THRESHOLD=20`**: ambos
  fijados por inspección visual de una tabla/gráfico (celdas `01f2365c`, `36ca71e9`),
  no por un criterio cuantitativo (sweep, CV). Mismo nivel de rigor que `CLAUDE.md` ya
  documenta para `w_iso`/`vida_media_dias`/umbrales — consistente con la filosofía del
  proyecto, no es un hallazgo nuevo, solo se confirma que aplica también a estos dos.
  Evidencia que haría falta para cambiarlos: una distribución de servicio conocida
  (ninguna existe, dataset no etiquetado) o al menos un sweep de sensibilidad como el
  que Fase6 sí aplica a `w_iso`/`vida_media_dias` (celdas 21 y 25-29) — hoy Fase1 no
  tiene ese sweep para estos dos umbrales.
- **Muestreo estratificado con `STEP=33`** (celda `a8344558`) para el análisis
  exploratorio: 1 de cada 33 líneas, sin bootstrap ni verificación de que la muestra
  preserve proporciones de `uidType`/`type` respecto al dataset completo. Para
  gráficos exploratorios (no alimenta ningún artefacto persistido) esto es aceptable;
  se menciona porque **si en el futuro alguna decisión de umbral se basara en esta
  muestra en vez de en los pases completos**, sería un punto a revisar — hoy no es el
  caso (los umbrales finales vienen de los pases completos por Counter, celdas
  `56e410f7`/`e9fc3a9d`).

### C) Optimización de performance

**Un pase completo del archivo de 50.5M líneas es redundante y se puede eliminar sin
cambiar ningún resultado.** El notebook hace 3 pases completos independientes sobre
`clue.json`: `count_lines()` (celda `a6d3be7d`, ~23s, solo para un `total=` de tqdm),
el `Counter` de `user_counts` (celda `56e410f7`, ~1m52s), y el
`defaultdict(Counter)` de `user_type_counts` por tipo (celda `e9fc3a9d`, ~1m55s). El
segundo pase es estrictamente redundante: `total_events_uid = sum(type_counter.values())`
en la celda de entropía (`deca6ed8`) ya deriva, a partir del tercer pase, exactamente
el mismo total por uid que calcula el segundo pase por separado. Eliminar la celda
`56e410f7` ahorra ~2 minutos sobre 50.5M líneas sin tocar ningún valor final (el CSV
de salida no usa `user_counts` para nada que no pueda derivarse de
`user_type_counts`).

---

## Fase2_limpieza.ipynb

### A) Correctitud

Sin hallazgos nuevos de correctitud más allá de lo ya documentado en
`docs/general/diagnostico_adapter_rf19_pipeline.md` (sección 3): `clean_record()`
descarta silenciosamente (`if category == 'unclassified': continue`) cualquier uid
que no esté en `user_profile_entropy.csv`. Confirmado por lectura directa de la
celda `11ea7fd0`. Ver sección de recomendación final — es el hallazgo más relevante
de todo el pedido dado que la corrida real está por ocurrir.

Verificado como correcto (no es un bug): el orden de `clean_record()` (celda
`314b8193`) chequea `uidType=='ipaddress'` antes que la membresía en los sets
`service_accounts`/`valid_users`/`low_activity_users` — no hay conflicto posible
porque esos 3 sets se construyeron únicamente a partir de uids con `uidType=='name'`
(Fase1, celda `e9fc3a9d`).

### B) Supuestos metodológicos

Nada nuevo más allá de lo ya cubierto en A) de Fase1 (los umbrales se heredan sin
cambios).

### C) Optimización de performance

Las celdas de verificación (`b6960d9b` y `3ad7e42a`) leen **todos** los parquets
generados **dos veces cada una** (una vez para `sample = pd.read_parquet(files[0])` +
otra pasada completa `sum(pd.read_parquet(f).shape[0] for f in files)`, y la celda
siguiente repite el mismo patrón de conteo desde cero) solo para obtener el número de
filas por archivo. Esto relee ~50M filas de Parquet completas dos veces adicionales
solo para contar. `pyarrow.parquet.ParquetFile(f).metadata.num_rows` da el mismo
número leyendo solo el footer del archivo (sin decodificar ninguna columna) —
no cambia ningún resultado, solo evita I/O de datos que se descartan inmediatamente.

---

## Fase3_engineering.ipynb

### A) Correctitud

**Los dos `StandardScaler` (LSTM y Isolation Forest) se fitean sobre la población
completa, antes de que exista ningún split train/test — fuga de normalización
(distinta del hallazgo ya conocido de "no se reusan entre corridas").** Evidencia:

- Celda `b4dde309`: `scaler = StandardScaler(); X_flat_scaled = scaler.fit_transform(X_flat)`
  sobre las **169,737** secuencias completas. El split usuario-nivel 70/15/15 (train/
  val/test) recién ocurre después, en `Fase5_autoencoders.ipynb` celda 3 — es decir,
  la media/desvío usados para escalar cada secuencia de train ya están influenciados
  por las secuencias de los usuarios que terminarán en val/test.
- Celda `761762b6`: mismo patrón con `scaler_iso.fit_transform(agg_features[feature_cols])`
  sobre las **61,283** filas uid-día completas, antes del split temporal (percentil 80
  de fecha) que aplica `Fase4_forest.ipynb` celda `382e0c07`.

Esto es distinto del hallazgo ya documentado en
`diagnostico_adapter_rf19_pipeline.md` (que es sobre re-fitear en cada *corrida* en
vez de reusar el `.pkl` guardado para *inyección incremental futura*). Este es un
problema **dentro de la misma corrida**: el propio test set de esta ejecución
contamina la escala que ve el modelo en train. Es el patrón clásico de fuga de
preprocesamiento (no de etiquetas — acá no hay etiquetas — sino de estadísticos de
escala).

**Severidad: no bloqueante para la primera corrida de RF-21 específicamente**
(la comparación "modelo nuevo iguala/mejora al vigente" sigue siendo justa si *ambas*
corridas — la vigente y la nueva — tienen la misma fuga, ya que se cancela al
comparar métricas calculadas con la misma metodología), **pero sí afecta la validez
absoluta de las métricas de Fase4/Fase5** (train/test look más parecidos entre sí de
lo que serían con un split limpio) y del gap train/val ya investigado en
`Auditoria4_train_val_loss.ipynb` (que concluyó que el gap se explica por tamaño de
cola larga, no por fuga — pero esa auditoría no contempló esta fuga de escalado
específicamente, porque el _rango_ de valores no cambia demasiado con este tipo de
fuga, solo el punto de referencia). Documentar como deuda conocida; no urge resolver
antes de esta corrida.

### B) Supuestos metodológicos

- **`SEQUENCE_LENGTH=50` fijo, ventanas no solapadas** (celda `66d1049f`): sin
  evidencia de sweep sobre este parámetro. Descarta hasta 49 eventos finales por
  usuario (el resto de la división entera) y no genera secuencias solapadas (que
  darían más datos de entrenamiento a costa de secuencias correlacionadas). Trade-off
  no documentado en el notebook. Evidencia que haría falta antes de cambiarlo: un
  sweep de `SEQUENCE_LENGTH` vs. `reconstruction_error` de validación, análogo al que
  Fase6 sí hace para `w_iso`/`vida_media_dias`.
- **`parse_params()` por tipo de evento** (celda `47c008bc`): extrae campos ad-hoc
  según `event_type` con un `if/elif` cerrado sobre los tipos conocidos hoy (44 tipos
  distintos, celda `261cecce`); un tipo de evento nuevo (posible con
  `eventos_crudos`/`clue_combinado.json`, que agrega eventos reales del agente) caería
  en el `else` genérico (`other_params_count`), perdiendo cualquier campo específico
  sin ningún error ni warning. No es un bug (el `else` está ahí a propósito) pero es
  un punto ciego silencioso frente a datos nuevos — justo el escenario de la corrida
  que se viene.

### C) Optimización de performance

- **`df_valid.apply(parse_params, axis=1)`** (celda `47c008bc`) sobre **8,494,589**
  filas — aplicación fila por fila en Python puro (`json.loads` + branching por tipo)
  es órdenes de magnitud más lento que vectorizar por grupos de `event_type` (ej.
  `df.groupby('type').apply(...)` con extracción vectorizada de `params_json` vía
  `pd.json_normalize` por grupo, o al menos aplicar `json.loads` una sola vez con
  `.map` en vez de dentro de una función `apply(axis=1)` que además reconstruye un
  dict por fila). No cambia ningún resultado, es puro costo de CPU evitable.
- **`build_sequences()` filtra el DataFrame completo por cada uid dentro de un loop**
  (celda `66d1049f`: `df[df['uid'] == uid]` para cada uno de los 291 uids únicos,
  sobre un DataFrame de 8.49M filas) — esto es O(usuarios × filas) en vez de
  O(filas): un único `df_valid.groupby('uid')` (ya se sabe que `df_valid` está
  ordenado por `['uid','time']` desde la celda `caf4c849`) evita ~291 escaneos
  completos del DataFrame. No cambia el resultado (mismo agrupamiento, mismo orden),
  solo el costo.

---

## Fase4_forest.ipynb

### A) Correctitud

Sin hallazgos de correctitud. El split temporal (percentil 80 de `date`, celda
`382e0c07`), el entrenamiento (`contamination=0.02`, `random_state=42`, celda
`b8605801`) y la persistencia (celdas `1ebf43c8`/`728c6398`) hacen exactamente lo que
narran. Confirmado además por `Auditoria3_normalizacion_scores.ipynb`, que reconstruye
el mismo split y reproduce el mismo `train_scores`/`test_scores` de forma
independiente sin discrepancias.

### B) Supuestos metodológicos

- **`contamination=0.02` fijo**: sin dataset etiquetado no hay forma de validarlo
  contra una tasa real de comportamiento anómalo — es una estimación inicial
  declarada como tal en el propio comentario del notebook (`# estimación inicial: 2%
  de comportamiento anómalo esperado`). Coherente con el resto de constantes de
  negocio del proyecto (mismo criterio que `w_iso`/umbrales, sin evidencia empírica
  propia). No hay sweep de sensibilidad de `contamination` en ningún notebook — a
  diferencia de `w_iso`/`vida_media_dias` en Fase6, este parámetro no tiene ni
  siquiera un sweep informativo. Evidencia que haría falta: mismo tipo de sweep
  informativo que Fase6 ya aplica a otros parámetros (separación anómalos/normales
  para `contamination` candidato en, ej., `[0.01, 0.02, 0.05]`), sin que eso
  implique cambiar el valor sin evidencia adicional.
- **Split temporal por percentil 80 de fecha global** (no por usuario): usuarios con
  poca actividad concentrada después del `split_date` (2021-08-02) quedan
  íntegramente en test sin ninguna fila de referencia en train para ese usuario en
  particular — el modelo de IsoForest es poblacional (no per-usuario) así que esto no
  rompe nada funcionalmente, pero es una asimetría de cobertura temporal por usuario
  no documentada ni cuantificada en el notebook.

### C) Optimización de performance

Ninguna: `n_jobs=-1` ya está seteado en `IsolationForest`, y el resto de las celdas
son de tamaño trivial (61,283 filas). Sin hallazgos.

---

## Fase5_autoencoders.ipynb

### A) Correctitud

**El target de reconstrucción es "móvil": se recalcula cada época a partir del mismo
embedding que se está entrenando, sin backprop directo a través de esa ruta.**
Evidencia, celdas `e916b509` + `f8cb5fee`: `embedding_extractor` comparte la misma
capa (`type_embedding`) que el encoder del autoencoder. Dentro del loop de
entrenamiento, **en cada época** se recalcula `Y_train = get_target(X_type_train,
X_num_train)` usando `embedding_extractor.predict(...)` (no diferenciable, congela el
gradiente para esa ruta) con los pesos de embedding **ya actualizados** por la época
anterior, y luego se entrena una época más contra ese nuevo target. El propio
comentario del notebook admite que esto no es el enfoque estándar
("más simple y estándar... target obtenido de una pasada forward previa"). Esto
introduce el riesgo teórico de que el embedding colapse hacia una representación de
baja varianza (más fácil de reconstruir, bajando el MSE reportado sin que el modelo
aprenda estructura secuencial real) — el notebook no monitorea la norma/varianza del
embedding a lo largo de las épocas para descartar esto. **PLAUSIBLE, no confirmado**:
no se ejecutó ningún código para verificar si el colapso ocurrió realmente en el
entrenamiento ya guardado; es un riesgo de diseño identificado por lectura de código,
no un bug verificado en los pesos actuales.

**Severidad: no bloqueante para esta entrega** (el modelo actual funciona y sus
scores pasan los tests de sanidad de `Auditoria3` — monotonía, separación
anómalos/normales), **pero sí relevante antes de re-entrenar con datos nuevos**: si
el próximo entrenamiento muestra una caída de loss anormalmente rápida o un
`reconstruction_error` con rango mucho más chico que el actual (min 0.0002, max
55.14), es la primera hipótesis a chequear. Recomendación de mínima, sin tocar el
notebook ahora: agregar una celda de diagnóstico (norma L2 del embedding por época)
la próxima vez que se entrene, no antes.

### B) Supuestos metodológicos

- **Umbral de anomalía = percentil 95 del error de reconstrucción de *train*, nunca
  de *val*** (celda `d299d036`): existe un split de validación (35 usuarios, 20,741
  secuencias) que hoy se usa **únicamente** para early stopping (celda `f8cb5fee`) —
  nunca para calibrar el umbral. Como el modelo se ajustó directamente sobre train,
  su error ahí es sistemáticamente más optimista que sobre datos no vistos; usar val
  (que no participó del ajuste de pesos, solo de la selección de la época) sería una
  referencia más honesta para el umbral. `Auditoria4_train_val_loss.ipynb` ya investigó
  el gap train/val loss en profundidad y concluyó que se explica por tamaño de
  población/cola larga, no por fuga — pero esa auditoría no evaluó específicamente si
  el umbral de anomalía debería calibrarse contra val en lugar de train, que es un
  punto distinto (calibración de umbral, no diagnóstico de gap). Evidencia que haría
  falta: recalcular el umbral con `percentile(val_error, 95)` y comparar la tasa de
  falsos positivos resultante en test contra la actual (4.77%).
- **`EMBEDDING_DIM=8`, `LATENT_DIM=32`, arquitectura de 2 capas LSTM por lado**: sin
  sweep de arquitectura. Mismo criterio de transparencia que el resto — punto de
  partida razonado, no validado empíricamente.

### C) Optimización de performance

**La celda de entrenamiento recalcula `Y_train`/`Y_val` completos en cada una de las
60 épocas posibles** (celda `f8cb5fee`), lo cual es *necesario* dado el diseño de
target móvil descripto en A) — no es una optimización libre de cambiar el resultado,
está acoplada a esa decisión de diseño. Se menciona acá solo para que quede explícito
que no es "cómputo evitable" en el sentido de C): es el costo inherente del enfoque
elegido, y una eventual corrección de A) (fijar el target, o congelar el embedding
tras un warmup) cambiaría tanto el resultado como el costo.

---

## Fase6_score_hibrido.ipynb

### A) Correctitud

Notebook con más autoverificación de las 6 fases: cell 37 corre asserts explícitos
contra `Auditoria2`'s `tabla_cobertura.csv` (234/674 usuarios), rango de
`risk_score_hibrido` en [0,100], ausencia de `service_account` en el output, y
cumplimiento de la regla de piso fila por fila. No se encontraron inconsistencias
entre lo narrado en las celdas markdown y el código: el orden de operaciones
(normalización por percentil → corrección del sesgo de `max` sobre secuencias por
usuario → combinación ponderada → decaimiento temporal → asignación de nivel con
regla de piso) coincide exactamente con la secuencia de celdas, y `assign_nivel_con_piso`
se invoca con los mismos 2 booleans (`is_anomaly` de IsoForest, `is_anomaly_lstm_user`
de LSTM) que documenta `CLAUDE.md` para `regla_piso`.

Verificado como correcto (mérito, no hallazgo): la corrección del sesgo de orden
estadístico de `max(risk_score)` (celdas 11-13) es un ejemplo sólido de autocrítica
metodológica dentro del propio notebook — identifica el problema (el máximo de N
variables uniformes converge a 100 con pocas decenas de secuencias,
independientemente del riesgo real) y lo corrige agregando el error crudo antes de
percentilar, con la justificación matemática explícita en la celda markdown 12.

### B) Supuestos metodológicos

Fase6 ya documenta explícitamente, dentro del propio notebook, que `w_iso=0.5`
(celda 18), `vida_media_dias=3.0` (celda 29) y los umbrales 40/70/90 (celda 31) son
elecciones cualitativas con sweeps informativos que **no las reemplazan** — mismo
criterio que ya registra `CLAUDE.md`. No hay nada nuevo que agregar más allá de
confirmar que el código hace lo que el notebook dice que hace en estos 3 puntos.

Único punto no cubierto por el propio notebook: **`LSTM_USER_PERCENTIL_PISO=95.0`**
(celda 13) — el percentil que dispara la regla de piso del lado LSTM — no tiene
ningún sweep de sensibilidad análogo al de `w_iso`/`vida_media_dias`, pese a ser un
parámetro con el mismo tipo de impacto binario (dispara o no dispara "alto" mínimo).
No bloqueante; mismo criterio de evidencia pendiente que el resto.

### C) Optimización de performance

- **`df_lstm` recomputa `reconstruction_error` para las 169,737 secuencias completas
  (train+val+test) vía un forward pass fresco del autoencoder** (celda 6), pese a que
  desde hoy (2026-08-23) existe `scripts/models/lstm_test_results.parquet`
  (agregado en Fase5 para RF-21) con el `reconstruction_error` ya calculado para las
  37,254 secuencias de test. Fase6 podría cargar esa porción desde el parquet en vez
  de recalcularla, ahorrando el forward pass sobre ~22% de las secuencias — no
  elimina el cómputo completo (train/val no están persistidos, solo test), pero es
  una ganancia parcial gratuita disponible desde hoy que el notebook no aprovecha
  (no es su culpa: el parquet es más nuevo que la última vez que se tocó esta celda).
- Los `.apply(axis=1)` de las celdas 34 (`nivel_sugerido`) y 39 (`regla_disparadora`)
  son row-wise sobre el dataset día-nivel final (908 usuarios × días, escala mucho
  menor que Fase3 — no se midió el tamaño exacto pero es del orden de decenas de
  miles de filas, no millones). Vectorizable con `np.select`/comparaciones
  booleanas directas, pero de impacto marginal dado el tamaño; se menciona por
  completitud, no por urgencia.

---

## Recomendación de orden

Ninguno de los hallazgos de A)/B) es, por evidencia de código, un bloqueante real
para ejecutar Fase1-6 por primera vez sobre `clue_combinado.json` — el pipeline hace,
de punta a punta, lo que documenta que hace, y las auditorías existentes
(`Auditoria1`-`Auditoria6`) ya validan independientemente varios de los puntos más
sensibles (usuarios faltantes, normalización, gap train/val, baseline vs. IsoForest).
Priorizado por severidad × costo:

1. **[Antes de correr, costo bajo] Confirmar el criterio de `unclassified` de Fase2
   contra `clue_combinado.json`.** Es el único punto de esta auditoría con riesgo real
   de *silenciar datos* en la corrida que se viene (ya diagnosticado en
   `diagnostico_adapter_rf19_pipeline.md`, no nuevo): si `eventos_crudos` trajo uids
   que no estaban en `clue.json` original, `user_profile_entropy.csv` (que Fase2 lee)
   quedaría desactualizado respecto al nuevo archivo combinado a menos que se
   regenere corriendo Fase1 primero sobre `clue_combinado.json` — lo cual, dado que
   Fase1→Fase2→Fase3 son secuenciales, debería ocurrir naturalmente en un "Restart &
   Run All" de punta a punta. El riesgo real es correr Fase2-6 sin haber corrido
   Fase1 primero sobre el archivo nuevo. Acción: ninguna de código, solo un
   recordatorio operativo antes de ejecutar.
2. **[No bloqueante, pero barato — hacer si hay tiempo antes de recalibrar] Extraer
   `SERVICE_ACCOUNT_VOLUME_THRESHOLD`/`LOW_ACTIVITY_THRESHOLD` a una única fuente.**
   Hoy están sincronizados; el costo de arreglarlo es bajo (una constante compartida)
   y elimina un riesgo de divergencia silenciosa para la próxima vez que alguien
   los edite.
3. **[Deuda documentada, no bloqueante] Fuga de `StandardScaler` (Fase3) sobre
   población completa antes del split.** No invalida la comparación RF-21 (ambas
   corridas comparten la misma metodología), pero sí infla ligeramente el
   optimismo de las métricas absolutas de Fase4/Fase5. Documentar y resolver en una
   sesión dedicada a Fase3, no antes de esta corrida puntual.
4. **[Deuda documentada, revisar solo si el próximo entrenamiento se ve raro]
   Target móvil del embedding LSTM (Fase5).** Riesgo teórico, no confirmado. Acción
   recomendada: agregar diagnóstico de norma de embedding la próxima vez que se
   entrene, no antes de esta corrida (no vale la pena bloquear la primera corrida
   real por un riesgo plausible-no-confirmado).
5. **[Opcional, bajo impacto] Optimizaciones de performance de la sección C)** —
   ninguna cambia el resultado; se priorizan solo si el tiempo de corrida real
   (documentado como "minutos-horas") resulta un problema práctico. La de mayor
   retorno por esfuerzo es eliminar el pase redundante de Fase1 (`user_counts`,
   ~2 min sobre 50.5M líneas) y evitar el re-fit del scaler vectorizado con `.apply`
   en Fase3 (impacto mayor, esfuerzo mayor).

No se propuso ni escribió código de fix para ninguno de estos puntos — quedan a
criterio del autor decidir cuáles abordar y cuándo.
