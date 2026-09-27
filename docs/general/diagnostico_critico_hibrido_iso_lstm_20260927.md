# Diagnóstico crítico: diseño híbrido IsolationForest + LSTM Autoencoder

Fecha: 2026-09-27. Alcance: solo lectura — sin reentrenar, sin tocar hiperparámetros, sin código de fix. Rama de trabajo: `analysis/preguntas-migracion-aws` (working tree limpio). Investigación realizada contra código de `api/app/scoring/`, `scripts/`, `docs/`, notebooks `Fase3`-`Fase6`, y los parquets de `scripts/models/`.

Insumos ya cerrados, no repetidos salvo referencia puntual: análisis de correlación IsoForest/LSTM (rama `analysis/correlacion-iso-lstm`, 234 uids, Pearson r≈-0.20, Spearman ρ≈-0.20, p<0.01), decisión sobre RMS de `personal_risk_percentile`, decisión de la iteración 5.A.

Cada sección separa **Confirmado (código/datos)** de **Juicio/análisis** tal como se pidió.

---

## 1. Qué anomalía detecta un modelo y el otro no

### Confirmado (código/datos)

Los feature sets son completamente disjuntos:

- **IsoForest** — agregado diario por `uid+date`, 8 columnas (`api/app/scoring/features.py:25-28`):
  `n_events, n_distinct_types, n_distinct_countries, n_file_events, n_login_events, avg_hour, off_hours_ratio, type_entropy`.
- **LSTM** — por evento, dentro de una secuencia/buffer no solapado de 50 eventos, 8 columnas (`features.py:19-22`):
  `type_encoded, hour_sin, hour_cos, dow_sin, dow_cos, time_delta_sec, country_changed, type_changed`.

Ningún nombre de columna se repite entre ambos conjuntos. IsoForest no tiene ninguna feature de orden/transición (no ve secuencia); LSTM no tiene ninguna feature de volumen/alcance agregado (no ve cuántos países o tipos distintos hubo en el día, solo si el evento actual cambió de país/tipo respecto al anterior).

**Caso concreto real, con caveat de dataset obligatorio**: usando `scripts/models/isoforest_test_results.parquet` y `lstm_test_results.parquet` (15 uids en común entre ambos — **no** son los 234 uids de la correlación oficial, esos viven en `data/processed/score_hibrido/isoforest_risk_full.parquet`/`lstm_risk_full.parquet`, generados y no versionados en git):

| uid | ISO: días marcados | LSTM: reconstruction_error medio | LSTM: secuencias marcadas |
|---|---|---|---|
| `icy-crimson-carp-book-keeper` | 0/33 (ninguno) | 2.50 (el más alto de la muestra) | 7/9 |
| `good-blush-tyrannosaurus-ambulancecontroller` | 2/239 | 0.063 (el más bajo de la muestra) | 51/3303 (~1.5%) |

`icy-crimson-carp-book-keeper` es un ejemplo limpio de "LSTM capta algo que el agregado diario de IsoForest no ve en absoluto" — reconstruction error muy por encima del resto de la cohorte, cero días marcados del lado ISO.

`good-blush-tyrannosaurus-ambulancecontroller` es un caveat, no un ejemplo limpio: con 3303 secuencias, ~1.5% sobre un umbral p95-de-train es cercano al ruido base esperado por múltiples comparaciones — por eso el `is_anomaly_lstm_user` de producción usa el percentil del error medio por usuario, no "cualquier secuencia individual sobre el umbral" (confirmado en `Fase6_score_hibrido.ipynb` celda 13 y `lstm_service.py`).

No se dispone de atribución a nivel de feature en los parquets de test (solo score/flag escalar) — no es posible decir con evidencia de datos "qué feature específica" disparó cada caso.

### Juicio/análisis

Clasificación conceptual del tipo de anomalía que cada modelo cubre:

- **IsoForest** → anomalías de **volumen/alcance agregado**: exfiltración masiva en un día, acceso desde países nuevos, ráfagas de eventos, actividad fuera de horario acumulada. Es fuerte donde "cuánto" o "cuán disperso" es la señal.
- **LSTM** → anomalías de **secuencia/orden**: una transición atípica entre tipos de evento, timing irregular dentro de una sesión, un patrón de navegación fuera de lo normal aunque el volumen total del día sea bajo. Es fuerte donde "en qué orden" es la señal — exactamente lo que un agregado diario promedia y diluye.

La complementariedad es real por diseño de features (no hay overlap), pero el análisis de correlación ya cerrado (r≈-0.20) solo dice "no hay redundancia fuerte", no cuantifica esta complementariedad por tipo de anomalía — este ejemplo ilustra el mecanismo, no lo prueba estadísticamente sobre la población completa.

---

## 2. Respaldo empírico del 50/50

### Confirmado (código/datos)

`w_iso = 0.5`, fijo, en `models/score_hibrido/config_score_hibrido.json`. Aplicado en `combine_weighted_average(risk_iso, risk_lstm, w_iso=0.5)` (`scripts/_score_common.py:41-42`), invocado solo en la rama de cobertura completa (`api/app/scoring/hybrid_service.py:341-346`).

**Sí existe** razonamiento cualitativo documentado más allá de "sin evidencia empírica" — dos fuentes:

1. `Fase6_score_hibrido.ipynb`, celda 18 ("Decisión: promedio ponderado 0.5/0.5"): *"Se elige promedio ponderado sobre máximo/ruido-OR porque ninguno de los dos modelos domina en poder discriminativo (gap anómalos-normales ~50 puntos ambos)... Máximo y ruido-OR heredan el sesgo hacia arriba de cualquiera de los dos componentes con solo que uno se dispare... El promedio es el estándar de ensamble más simple de defender."*
2. `scripts/generar_word_score_hibrido.py:83-90`, mismo argumento, en texto para el informe final.

**Sí existe** además un sweep informativo posterior (`docs/api/hallazgos_api_2.md` §4, candidatos `w_iso ∈ [0.3, 0.4, 0.5, 0.6, 0.7]`, 234 usuarios) — pero: se hizo **después** de fijar 0.5 (no lo determinó), y el propio doc admite que es metodológicamente circular (compara contra los flags de anomalía que los mismos modelos producen) y **no reemplaza** la decisión original. Conclusión textual del sweep: *"w_iso=0.5 no muestra ningún comportamiento patológico frente a los vecinos... el sweep no encontró evidencia de que otro valor sea claramente superior con esta métrica."*

`hybrid_service.py:105-107` clasifica explícitamente `w_iso` junto a constantes "sin evidencia empírica propia" — el propio código admite que no es una calibración cuantitativa (sin sweep/CV/análisis de distribución previo a la elección).

Búsqueda de commits (`git log --oneline --all`) por `w_iso`, `50/50`, `blend`: ningún commit discute cambiar o elegir estos valores — consistente con que nunca se ajustaron a mano.

### Juicio/análisis

Hay dos niveles distintos que conviene no confundir: (a) justificación cualitativa razonada — sí existe, y es más que "un número arbitrario sin pensar"; (b) respaldo empírico cuantitativo de por qué 0.5 específicamente y no 0.4 o 0.6 — no existe, y el propio proyecto lo admite. El sweep posterior no cierra ese hueco porque es circular. Esto coincide con lo que el autor ya sabía, con el matiz de que la justificación cualitativa documentada es más sustancial de lo que "sin evidencia" por sí solo sugiere — no es lo mismo "sin evidencia" que "sin razonamiento".

---

## 3. Ventana de exposición en cobertura parcial

### Confirmado (código/datos)

Cobertura completa se determina exclusivamente por `lstm_chunks_completed >= 1` (`api/app/scoring/coverage.py:26-33`), es decir, exactamente 50 eventos crudos acumulados en el buffer no solapado (`SEQUENCE_LENGTH=50`, `lstm_service.py:19`, lógica de llenado en `lstm_service.py:36-48`). **No depende de días de historial de IsoForest** — IsoForest participa siempre, recalculando sobre el acumulado parcial del día en curso (`isoforest_service.py:48-59`), sin esperar a que cierre ningún día.

No existe en el repo una medición de timing real de población para "cuánto tarda un usuario real en acumular 50 eventos". Sí existe una medición real para un umbral distinto y no relacionado (`umbral_aprendizaje=20`, gatilla `en_aprendizaje`/ablandamiento de acción, no cobertura): mediana ~68.5h (~2.9 días), p25=35 min, p90≈93 días, sobre 291 uids reales / 8.49M eventos (`docs/general/rf24_25_umbral_aprendizaje_configurable.md`, Parte 0). El único número específico para "50 eventos" encontrado es sintético/demo: ~17s inyectando tráfico artificial a `MAX_EVENTS_PER_MINUTE=180` (`docs/general/diagnostico_viabilidad_escenas_demo_adicional.md:43`) — no representa uso real.

### Juicio/análisis

Usando la distribución real del umbral de 20 como proxy de orden de magnitud (no es el mismo umbral, pero es la única referencia empírica disponible), 50 eventos es ~2.5x ese punto — plausible que la mediana real para cerrar el primer chunk LSTM esté en el rango de días, con la misma cola larga observada (p90≈93 días para el umbral de 20 sugiere que para 50 eventos el p90 podría ser de varias semanas para uids de baja actividad). No se ejecutó un cálculo directo sobre los datos reales (`clean_valid_*.parquet`) porque el pedido fue explícitamente de solo lectura sobre código/docs existentes, no de correr un script nuevo — se señala como *follow-up* pendiente, no como limitación del análisis en sí.

Respecto al objetivo Zero Trust: cobertura parcial no significa "sin score ni enforcement" — sigue habiendo score (100% IsoForest) y acción asociada. La ventana de exposición real es la ausencia del componente de secuencia (LSTM) durante ese período, que por el proxy de arriba puede extenderse de horas a semanas para usuarios de baja actividad. Para un objetivo de "detectar rápido", esa ventana no es trivial — particularmente porque las anomalías de tipo secuencia/orden (sección 1) son exactamente las que quedan sin cubrir mientras tanto.

---

## 4. Baseline personal más allá del RMS

### Confirmado (código/datos)

Mecanismos per-uid distintos del cálculo de percentil RMS (`personal_risk_percentile`, ya cerrado, no repetido):

1. **Welford incremental per-uid** de las 16 features (8 ISO + 8 LSTM), congelado si el evento fue marcado anómalo por cualquiera de los dos modelos (`personal_baseline_service.py:20-48`, guard de auto-poisoning).
2. **`blend_con_personal` + `w_personal`**: peso que rampea de 0 a `W_PERSONAL_MAX=0.7` según `min(total_events/umbral_aprendizaje, 1.0)` (`hybrid_service.py:108-112`) — un "trust ramp" per-usuario, mecanismo de consumo separado del cálculo del percentil.
3. **Drift-anchor per-uid** (`drift_service.py`): copia congelada del Welford ("ancla"), rotada cada `DRIFT_ROTATION_DAYS=7`, detecta corrimiento >`DRIFT_THRESHOLD_STD=2.0`σ respecto al ancla. Es **solo detección/auditoría** — no alimenta `risk_score_hibrido_dia`, `nivel_sugerido`, `accion_id` ni `regla_piso`.
4. **`personal_baseline_n`**: expuesto como campo XAI de diagnóstico en la respuesta de la API, sin efecto en el cálculo del score.

Confirmado que **no existen**: umbrales per-uid (los umbrales son globales/configurables vía `PUT /config/umbrales`, no por usuario), ni normalización/scaler per-uid (los scalers de IsoForest y LSTM son globales, entrenados una vez sobre la población).

**Comparación contra la propuesta original ("Fase de Inducción de Perfil")**: documentada en `docs/general/analisis_sistema_completo_post50.md` §5, contra 4 extractos citados de la propuesta ("Modelo Base Global + Fase de Inducción de Perfil + Aprendizaje Incremental + Ajuste de Umbrales, sin bloqueo directo a usuario nuevo"). **Caveat que el propio doc admite explícitamente**: el documento de propuesta original completo **no está versionado en el repo** — la comparación se hizo contra texto pegado en un chat por el autor, no contra un archivo fuente.

### Juicio/análisis

Con esa salvedad de origen de la propuesta: el punto "ajuste de umbrales en vez de bloqueo para usuario nuevo" sí está resuelto — Acción 1 / `en_aprendizaje` ablanda a `alertar` sin bloquear (salvo evento sobre recurso sensible), que es exactamente lo que la propuesta pedía. Lo que sigue sin resolver es el concepto central de "aprendizaje incremental por usuario" como eje de diseño: lo que existe (Welford + blend + drift) es un blend aditivo tardío sobre un score ya calculado contra la población, no un modelo entrenado incrementalmente por usuario desde el origen. Es una brecha parcial, no total — el proyecto avanzó genuinamente hacia personalización (Fase 1/2a/2b), pero la arquitectura de fondo (dos modelos poblacionales + ajuste aditivo) es estructuralmente distinta de "un modelo que aprende el perfil del usuario desde el principio".

---

## 5. Por qué el salto LSTM es arquitectónico, no un bug de parámetro

### Confirmado (código/datos)

Construcción de chunks (`scripts/Fase3_engineering.ipynb`, celda 7): `step = seq_len = 50` → chunks no solapados y disjuntos; `if n < seq_len: return []` → **sin padding, sin warm-up**. Cualquier remanente de eventos después del último chunk completo se descarta silenciosamente. Arquitectura del autoencoder (`Fase5_autoencoders.ipynb`, celda 4): capas `LSTM(...)` de Keras sin `stateful=True` en ningún punto → **stateless** entre chunks; encoder → `RepeatVector(50)` → decoder → reconstrucción de la secuencia completa de 50 pasos, con `reconstruction_error = MSE` sobre esa secuencia entera.

Efecto en producción: antes del evento 50, `lstm_risk_user=None`, `cobertura="parcial"`, blend=100% IsoForest. En el evento 50, `lstm_chunks_completed >= 1` pasa a verdadero **en el mismo evento** (`coverage.py:26-33`) y el blend salta a 50/50 en un solo paso — sin transición intermedia. Ejemplo numérico real documentado: salto de 93.6 → 56.8 en un evento (`docs/general/analisis_sistema_completo_post50.md` §3c).

### Juicio/análisis

El salto es inherente, no un umbral mal calibrado: no existe una señal LSTM parcial que se pueda promediar gradualmente hacia el score final, porque el autoencoder está diseñado para reconstruir la secuencia completa — no tiene noción de "reconstruction error de una secuencia incompleta". El salto es consecuencia directa de "el modelo no produce ningún score hasta que hay dato suficiente (50 eventos)", no de un parámetro de post-proceso mal puesto.

Alternativas arquitectónicas, sin implementar, cada una con su trade-off:

- **Ventana deslizante** (stride < 50, ej. 1 o 10): elimina el salto — cada evento nuevo produce un score, transición gradual. Costo: hasta 50x más cómputo de inferencia, y requiere rediseñar cómo se agregan estados semi-solapados en Redis (mayor complejidad de estado) — choca con la filosofía de simplicidad del proyecto.
- **Chunks más chicos** (ej. 10 o 20 en vez de 50): reduce el tamaño del salto y el tiempo hasta el primer score. Costo: menos contexto temporal por chunk (secuencias más cortas capturan menos patrón de comportamiento), y exige reentrenar el autoencoder con `seq_len` nueva — cambia el contrato del modelo, no es un ajuste de post-proceso.
- **Suavizado del peso en el blend** (interpolar `w_iso` desde 1.0 hacia 0.5 a medida que el buffer se llena, en vez de saltar en el evento 50): no toca la arquitectura LSTM en sí — es un cambio de post-proceso en `hybrid_service.py`/`_score_common.py`. Mitiga el síntoma visible (discontinuidad numérica) pero no resuelve que el LSTM sigue sin producir señal real hasta el evento 50 — es cosmético, no arquitectónico. Es la opción más barata de las cuatro.
- **Warm-up con estado inicial imputado** (padding + masking, o "evento promedio" de relleno): permite un score temprano de baja confianza. Costo: sesgo (el score temprano no refleja comportamiento real del usuario) y complejidad de entrenamiento (el modelo debe aprender a manejar secuencias enmascaradas).

Ninguna se recomienda para implementar — están fuera del alcance de este análisis, que es solo lectura.

---

## 6. Veredicto general

*(Esta sección es enteramente juicio/análisis — síntesis crítica de 1-5, no un hallazgo de código adicional.)*

El diseño híbrido está **razonablemente planteado** para el alcance de un PFI: dos modelos no supervisados sobre espacios de features genuinamente distintos (agregado diario vs. secuencia de eventos), con una justificación cualitativa razonada para el blend (sección 2) y un mecanismo de piso (`regla_piso`) que compensa la fragilidad de un simple promedio cuando un solo modelo dispara con fuerza. No es un ensamble improvisado.

Limitaciones reales, no cosméticas:

- **(a)** Sin dataset etiquetado, no hay forma de validar cuantitativamente si 50/50 es mejor que otra proporción — el proyecto lo admite explícitamente en el código mismo (`hybrid_service.py:105-107`). Es la postura correcta dado la falta de ground truth, no un defecto de honestidad.
- **(b)** El salto de cobertura (sección 5) es un artefacto de diseño visible en el score que llegó a producirse en el sistema real, y no estuvo documentado como comportamiento esperado hasta que un diagnóstico dedicado lo encontró. Para un sistema que se presenta con explicabilidad como objetivo de evaluación, un salto no anunciado en el número final es una debilidad genuina de UX/XAI — no es solo un detalle técnico interno.
- **(c)** La ausencia de un baseline per-usuario incremental de fondo (sección 4) deja el sistema más cerca de "detección de outliers contra una población de entrenamiento" que de "UEBA con perfil individual" en el sentido estricto del término. El nombre del proyecto promete más individualización de la que la arquitectura central entrega — mitigado parcialmente por el blend personal de Fase 2a/2b, pero no resuelto en su raíz (el blend es aditivo y tardío, no un modelo que aprende por usuario desde el origen).

¿Habría sido más apropiada otra arquitectura dado el objetivo (Zero Trust + explicabilidad, alcance PFI)? Una alternativa razonable habría sido priorizar un **baseline estadístico per-usuario como eje central desde el diseño inicial** (con un modelo poblacional solo como respaldo de cold-start para usuarios nuevos), en vez de dos modelos poblacionales combinados con personalización agregada después. Esa alternativa habría estado más alineada con lo que "UEBA" implica desde el nombre, a costa de menor cobertura de tipos de anomalía que la dualidad agregado/secuencial actual (sección 1) — un trade-off real, no una mejora estrictamente superior.

Conclusión sin forzar un problema donde no lo hay: el híbrido no está mal planteado como ensamble de dos técnicas complementarias — eso funciona y está razonado. La limitación más seria no es el 50/50 (sección 2) ni el salto de chunk (sección 5), ambos ya conocidos y documentados con distinto grado de honestidad por el propio proyecto; es la brecha de personalización de fondo (sección 4), que el proyecto mismo reconoció parcialmente en `analisis_sistema_completo_post50.md` y que sigue sin resolverse en su raíz.
