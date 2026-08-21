# Diagnóstico técnico — baseline personal por usuario (estadísticas incrementales por uid)

Diagnóstico READ-ONLY, sin código escrito ni ejecutado. Evalúa la factibilidad de agregar, además
de las estadísticas poblacionales actuales, una media/desvío incremental por feature y por uid
("baseline personal"), mezclada con la referencia poblacional con peso creciente hacia lo personal
a medida que el usuario acumula eventos. Mismo formato que
`docs/general/diagnostico_rf19_20_21_reentrenamiento_automatico.md`. No cambia ningún veredicto
vigente de `estado_casos_de_uso.md` — es insumo para una decisión futura, no una propuesta de
implementación inmediata.

Investigación realizada sobre código real: `api/app/scoring/{hybrid_service,isoforest_service,
lstm_service,coverage,features,artifacts,redis_state,history_store,routes}.py`,
`api/app/scoring/sql/*.sql`, `scripts/_score_common.py`, `scripts/Fase3_engineering.ipynb`,
`data/feature/*`, `models/score_hibrido/config_score_hibrido.json`.

---

## 1. Dónde se calculan hoy los z-scores/anomalías, y punto de inserción del blend

`hybrid_service.py` **no toca scalers directamente**. La orquestación vive en
`process_event(uid, event, artifacts)` (`hybrid_service.py:113`), que envuelve un mutador puro
`_mutate(state)` (`hybrid_service.py:127`) pasado a `redis_state.update_state()` (WATCH/MULTI/EXEC,
reintentable hasta 20 veces — `_mutate` debe ser puro respecto a I/O externo).

Dentro de `_mutate`, el cálculo delega en dos servicios separados:
- `score_isoforest(feature_dict, artifacts)` (`hybrid_service.py:161` → `isoforest_service.py:76-89`)
- `compute_lstm_user_risk(state.lstm, artifacts)` (`hybrid_service.py:167` → `lstm_service.py:69-79`)

Ambos terminan en `score_common.to_risk_percentile(...)` (`scripts/_score_common.py:31-38`) — un
**percentil empírico rank-based** contra una referencia poblacional fija (`artifacts.iso_train_
reference` / `artifacts.lstm_user_mean_error_train_reference`, arrays cargados una vez al arrancar,
`artifacts.py:93-96`). No es un z-score `(x-μ)/σ` en sentido estricto, pero cumple el mismo rol de
"normalizar contra la población" — es el punto conceptual donde encajaría una referencia personal.

**Fórmula del score híbrido** (`hybrid_service.py:166-176`):
```python
coverage = determine_coverage(uid_type, state.total_events, state.lstm.chunks_completed)
if coverage == COBERTURA_COMPLETA:
    lstm_risk = compute_lstm_user_risk(state.lstm, artifacts)
    risk_score_hibrido_dia = combine_weighted_average(
        iso_result.risk_score_iso, lstm_risk.lstm_risk_user, artifacts.config["w_iso"]
    )
else:
    risk_score_hibrido_dia = iso_result.risk_score_iso  # 100% IsoForest, sin blend
```
`combine_weighted_average` (`scripts/_score_common.py:41-42`): `w_iso * risk_iso + (1-w_iso) *
risk_lstm`, `w_iso = 0.5` (config JSON). Luego decay exponencial (`_fold_in_closed_day`,
`hybrid_service.py:68-76`, half-life `vida_media_dias=3.0`) y `regla_piso`
(`score_common.assign_nivel_con_piso`, `hybrid_service.py:184-187`, nunca baja de `alto` si
`is_anomaly_iso` o `is_anomaly_lstm_user`).

**8 features IsoForest** (`features.py:25-28`, agregado diario vía `DailyAggregateAccumulator`):
`n_events, n_distinct_types, n_distinct_countries, n_file_events, n_login_events, avg_hour,
off_hours_ratio, type_entropy`.

**8 features LSTM** (`features.py:19-22`, por-evento, secuencia de 50 sin solapar):
`type_encoded, hour_sin, hour_cos, dow_sin, dow_cos, time_delta_sec, country_changed,
type_changed`.

**Punto exacto de inserción del blend**: dentro de `_mutate`, entre el cálculo de `iso_result`/
`lstm_risk` (`hybrid_service.py:160-167`, donde `feature_dict` y ambos outputs de modelo ya están
en scope) y el ensamblado de `risk_score_hibrido_dia` (`hybrid_service.py:168-176`). Dos formas
posibles, sin implementar:
- (a) computar un percentil/z-score personal desde `feature_dict` contra un baseline por-uid,
  mezclarlo con `iso_result.risk_score_iso`/`lstm_risk.lstm_risk_user` **antes** de la línea 168, o
- (b) agregar un tercer término a `combine_weighted_average` (hoy toma solo `w_iso` + 2 scores;
  necesitaría esquema de 3 pesos).

Cualquiera de las dos requiere nuevo estado por-uid (acumuladores Welford por feature) agregado a
`UserScoringState` (`redis_state.py:154-177`) y una función de actualización pura análoga a
`update_daily_aggregate` (`isoforest_service.py:48-59`), invocada desde `_mutate` antes de la
rama de `coverage` (línea 166).

---

## 2. Dónde viven los scalers poblacionales — estructura a replicar

- `data/feature/scaler_isoforest.pkl` (858 bytes) y `data/feature/scaler_lstm.pkl` (641 bytes):
  ambos `sklearn.StandardScaler`, serializados con `pickle` crudo (no `joblib.dump`, aunque
  algunos loaders usan `joblib.load` — compatible porque joblib deserializa pickles planos).
- **Fit único, batch, sobre toda la población** — confirmado en `Fase3_engineering.ipynb`: dos
  fits independientes de `StandardScaler().fit_transform(...)`, uno sobre `agg_features[feature_cols]`
  (IsoForest, 61.283 filas (uid, fecha)) y otro sobre `X_sequences.reshape(-1, 8)` (LSTM, 169.737
  secuencias × 50 pasos). Ningún otro notebook (`Fase5`, `Fase6`, `_audit_common.py`) vuelve a
  hacer `.fit()` — solo cargan y usan `.transform()`/`.inverse_transform()`.
- Carga en `artifacts.py`: `ARTIFACT_PATHS` (`artifacts.py:34-44`) mapea 9 artefactos a paths;
  `load_artifacts()` (`artifacts.py:64-110`) hace **todos** los `open()`/`pickle.load()`/
  `joblib.load()`/`json.load()` primero, y solo después de que todos tienen éxito construye
  `Artifacts(...)` en una sola expresión y lo asigna a `_artifacts` (línea 98) — confirmado
  construcción atómica, no mutación parcial (dato que el diagnóstico previo de RF-19/20/21 había
  dejado como "no verificado", ahora confirmado con lectura completa del archivo).
- `.gitignore` excluye `*.pkl`/`*.joblib`/`*.h5`/`*.keras`/`*.npy` — ningún scaler está versionado
  en git; solo `models/score_hibrido/config_score_hibrido.json` tiene excepción explícita.

**Para replicar la misma estructura a nivel personal**: no aplica el mismo patrón "artefacto
estático cargado una vez al iniciar" — un baseline personal es, por definición, mutable en el hot
path (crece con cada evento del uid). El paralelo correcto no es "otro `.pkl` en `data/feature/`"
sino un **nuevo campo de estado vivo** en la estructura que ya se actualiza por evento
(`UserScoringState`, ver punto 3) — los scalers poblacionales y el baseline personal son
conceptualmente distintos: uno es artefacto de entrenamiento offline inmutable, el otro es estado
operativo online.

---

## 3. Dónde persistir la estadística personal — Redis vs. Postgres

**`UserScoringState`** (`redis_state.py:154-177`, clave única `scoring:{uid}`, JSON vía
`dataclasses.asdict`) ya tiene 29 campos nombrados entre el nivel superior y 4 dataclasses
anidadas (`ContinuityState`, `LstmState`, `IsoDayState`, `HybridAnchorState`), incluyendo
colecciones de tamaño variable (`lstm.buffer: list[list[float]]`, `iso_day.type_counts: dict`,
`iso_day.distinct_types/distinct_countries: list`). Agregar ~16-32 floats fijos (media+desvío por
cada una de 8+8 features) más un contador de muestras es un incremento chico y de tamaño
**constante** relativo a lo que ya existe.

**Costo de I/O ya presente en el hot path** (`POST /eventos`): ya son 4-6 round-trips de red por
evento —
- `update_state()` (`redis_state.py:324-359`): `WATCH` + `GET` + `MULTI`/`SET`/`EXEC`, con
  reintentos (`max_retries=20`, backoff jitter `0.005-0.02s`, ajustado específicamente por latencia
  real observada contra Upstash, según comentario en el propio archivo).
- `push_recent_event()` (`redis_state.py:271-291`): `LPUSH` + `LTRIM` sueltos (no pipelineados).

Confirmado que Postgres **nunca se relee en scoring en vivo**: en `history_store.py`, todas las
funciones que hacen `SELECT` (`list_historial_uids`, `get_historial`, `list_audit_entries`,
`list_reentrenamiento_log`, `delete_historial`) se invocan solo desde endpoints de `routes.py`
ajenos a `POST /eventos` (historial, auditoría, log de reentrenamiento). Lo único que toca
Postgres dentro de `process_event()` es un `INSERT` (`write_closed_day`, línea 229 de
`hybrid_service.py`), disparado reactivamente solo al cerrar un día calendario — no por evento.

**Comparación**:

| | Redis (extender `UserScoringState`) | Postgres (tabla nueva) |
|---|---|---|
| Latencia | Cero costo adicional de round-trip — se escribe en el mismo `SET` ya existente dentro de `update_state()`, solo agrega aritmética CPU al `mutate_fn` ya en memoria | Requeriría un round-trip nuevo por evento (o batch), en tensión directa con el patrón actual ("Postgres solo se escribe reactivamente, una vez por día, nunca por evento") |
| Consistencia con arquitectura | Coherente con "Redis es la única fuente de verdad operativa" (CLAUDE.md) — el baseline es estado vivo que decide el score en tiempo real | Rompe el patrón "Postgres = mirror de agregados diarios, nunca insumo de decisión en vivo" — sería la primera vez que Postgres alimenta una decisión de scoring |
| Falla del servicio | Si Redis cae, ya cae todo el scoring — no agrega nuevo punto de falla | `history_store.py` está diseñado para tragarse fallas de Postgres sin tumbar `POST /eventos` (try/except swallow) — pero si el baseline personal es Postgres y es parte de la decisión, no podría tragarse la falla sin afectar el score, lo cual contradice ese diseño |
| Tamaño de payload | Crece con cada uid, ya es JSON completo leído/escrito por evento — el baseline agrega tamaño fijo | Postgres no tiene ese límite, pero tampoco lo necesita: no hay razón de diseño para separar esto del resto del estado vivo |

**Conclusión de este punto**: Redis, extendiendo `UserScoringState`, es la opción coherente con la
arquitectura ya vigente — el baseline personal es estado operativo que participa de la decisión en
vivo, exactamente el rol que Redis ya cumple. Postgres como fuente del baseline violaría el
invariante "Postgres nunca se relee para decidir el score en vivo" (CLAUDE.md) sin justificación
clara — no se descarta un espejo de solo lectura en Postgres para auditoría/visualización
(mismo patrón que `historial_scores`), pero **no** como fuente operativa.

---

## 4. Mecanismo de actualización incremental — ¿existe algo tipo Welford?

**Confirmado: no existe.** Grep repo-completo (`api/`, `scripts/`, `ml_core/`) de
`welford|running_mean|running_var|incremental.*mean|M2` (case-insensitive) da un único match, en
`Fase6_score_hibrido.ipynb`, que es falso positivo (`M2` es metadata de figura matplotlib, no
variable de algoritmo).

Lo más cercano que existe hoy:
- `LstmState.error_sum / chunks_completed` (`lstm_service.py:73`, estado en `redis_state.py:126-130`):
  media corrida de un **escalar** (error de reconstrucción), sin término de varianza.
- `DailyAggregateAccumulator` (`features.py:101-156`, usado por `isoforest_service.py:48-59`):
  sumas incrementales **por día**, resetean en cada cambio de fecha (`isoforest_service.py:53-54`)
  — no es cross-day, no sirve de base directa para un baseline persistente.

Ninguno de los dos es un par media/varianza (terna Welford `n, mean, M2`) por feature. Un baseline
personal tendría que construirse desde cero — no hay código reusable para extender directamente.

**Costo computacional**: confirmado bajo. La actualización Welford por feature es aritmética
constante (`n += 1; delta = x - mean; mean += delta/n; M2 += delta*(x-mean)`), ejecutada en Python
puro dentro del `mutate_fn` que ya corre en memoria por evento (sin I/O adicional si se persiste
junto con el resto del `UserScoringState`, ver punto 3). Con 16 features (8+8) son 16 repeticiones
de esa aritmética por evento — coste CPU despreciable frente al I/O de red ya dominante en el hot
path (4-6 round-trips Redis por evento, ver punto 3). **No se espera impacto real de latencia.**

---

## 5. Interacción con cobertura y "modo usuario nuevo"

**Cobertura (`coverage.py`) es un switch binario, no una rampa gradual** —dato que corrige la
premisa del enunciado original ("100% IsoForest → blend 50/50" sí existe, pero como salto
discreto, no gradual):
```python
def determine_coverage(uid_type, total_events, lstm_chunks_completed):
    if uid_type == "ipaddress": return COBERTURA_SIN_SCORE
    if total_events > SERVICE_ACCOUNT_VOLUME_THRESHOLD: return COBERTURA_SIN_SCORE
    if lstm_chunks_completed >= 1: return COBERTURA_COMPLETA
    return COBERTURA_PARCIAL
```
(`coverage.py:26-33`). Antes del primer chunk LSTM completo (50 eventos válidos), cobertura es
`parcial` → 100% IsoForest, sin blend. Después, `completa` → `w_iso=0.5` fijo, tampoco gradual.

**"Modo usuario nuevo"** (`UMBRAL_USUARIO_NUEVO_TOTAL_EVENTS=20`, `hybrid_service.py:45,189-194`):
opera en **capa distinta** — solo ablanda `accion_id` (a `"alertar"`), nunca `nivel_sugerido` ni
`risk_score_hibrido`. Excepción ya vigente: eventos sobre `EVENTOS_RECURSO_SENSIBLE` nunca se
ablandan, sin importar `total_events`.

**Relación con el baseline personal — complementa, no reemplaza, pero exige coordinación**:
- No reemplaza cobertura ni modo usuario nuevo — son mecanismos ortogonales (cobertura decide qué
  modelos participan del score; modo usuario nuevo decide qué acción de enforcement se ejecuta; el
  baseline personal propuesto ajustaría el score numérico en sí).
- **Tensión a resolver**: con pocos eventos, un baseline personal es estadísticamente pobre (media
  y desvío calculados sobre `n` chico no son confiables) — es exactamente el mismo problema de
  fondo que ya motivó `UMBRAL_USUARIO_NUEVO_TOTAL_EVENTS` para enforcement. Habría que decidir si
  el peso personal en el blend debe permanecer ~0 hasta pasar ese mismo umbral (reusándolo) o un
  umbral propio nuevo — no evaluado en este diagnóstico, pregunta abierta.
- **`regla_piso` no debería verse afectada** — hoy solo mira `is_anomaly_iso`/
  `is_anomaly_lstm_user` (banderas booleanas de los modelos, no el score numérico blend). Si el
  blend personal se implementa como ajuste al score antes de `combine_weighted_average`, no toca
  automáticamente la regla de piso — hay que confirmar explícitamente que se mantenga así, mismo
  criterio ya aplicado con `en_aprendizaje` (que tampoco toca `regla_piso`, según CLAUDE.md).

---

## 6. Fórmula de blend — dos opciones para discusión, sin implementar

**Opción A — peso lineal por cantidad de muestras**:
```
w_personal = min(n_eventos_uid / N_MIN, 1.0) * W_PERSONAL_MAX
score_ajustado = w_personal * z_personal + (1 - w_personal) * z_poblacional
```
Simple, interpretable, mismo espíritu que el "ramp gradual" que el enunciado original suponía ya
existente (y que hoy no existe en `coverage.py`, ver punto 5) — sería la primera vez que el
sistema implementa efectivamente una rampa gradual en vez de un switch binario.

**Opción B — shrinkage tipo Bayesiano/James-Stein**:
```
μ_efectiva = (n · μ_personal + k · μ_poblacional) / (n + k)
```
`k` = pseudo-conteo poblacional fijo (cuántas "muestras equivalentes" pesa la referencia
poblacional). Más estándar en literatura de baselines UEBA — converge suave a personal sin
necesitar un corte duro como `N_MIN`.

**Ambas dejan pendiente, sin resolver acá**:
- Definir `N_MIN` (opción A) o `k` (opción B) — mismo estándar que ya exige CLAUDE.md para
  constantes de negocio (`w_iso`, `vida_media_dias`, umbrales): "cambios a estas constantes
  requieren evidencia documentada (notebook o test de regresión)", no se puede fijar a mano.
- Si conviene reusar `UMBRAL_USUARIO_NUEVO_TOTAL_EVENTS=20` como ancla del peso personal (mismo
  criterio de "cuándo confiar en el uid") en vez de introducir una constante nueva — reduciría
  superficie conceptual, a costa de acoplar dos decisiones que hoy son independientes.
- Ninguna opción define aún si el baseline personal debe tener su propio decay temporal (¿mismo
  `vida_media_dias=3.0` que ya existe, o uno propio, dado que el propósito es distinto: decay del
  score mide "qué tan reciente es el riesgo", decay del baseline mediría "qué tan vigente es el
  comportamiento normal del uid"?) — pregunta abierta, ver resumen final.

---

## 7. Impacto en RF-21 (comparar métricas antes de promover)

El baseline personal es una **estadística continua, actualizada por evento, sin artefacto
discreto versionado** — no hay "modelo nuevo" en el sentido de RF-21: no hay checkpoint, no hay
swap de archivo (`.pkl`/`.joblib`/`.keras`), no hay comparación antes/después de una versión
promovible. El mecanismo de RF-19/20/21 (recopilar eventos → reentrenar aislado → promover si
mejora métricas) aplica al **modelo poblacional único** (IsoForest, LSTM, sus scalers) — el
baseline personal, tal como se plantea acá, vive en una capa completamente distinta (estado
operativo por-uid en Redis, actualizado inline en el hot path, sin ciclo de entrenamiento
separado).

**El diagnóstico previo de RF-19/20/21 no cambia** — seguía siendo, y sigue siendo, exclusivamente
sobre el modelo poblacional (`docs/general/diagnostico_rf19_20_21_reentrenamiento_automatico.md`).
El baseline personal no introduce un "modelo nuevo" que ese mecanismo deba cubrir.

**Sí abre un riesgo nuevo, no cubierto por ese diagnóstico ni por RF-19/20/21**: al no tener ciclo
de promoción/rollback, un baseline personal corrupto (drift genuino del uid, outlier persistente,
o el caso más sensible — un uid comprometido que sostiene comportamiento malicioso el tiempo
suficiente para que el baseline lo "normalice", reduciendo sensibilidad futura del propio sistema
a ese comportamiento) no tiene mecanismo de reset ni de detección. Es un riesgo estructural
distinto de "reentrenar el modelo poblacional" — más parecido a un problema de "envenenamiento
lento de estado online" que no tiene precedente ni mecanismo de mitigación en el código actual.

---

## Resumen de riesgos / preguntas abiertas, ordenado por lo que más bloquea el diseño

1. **[Bloqueante, diseño] Riesgo de "self-poisoning" del baseline.** Un uid comprometido que actúa
   mal de forma sostenida corre su propio baseline hacia lo malicioso, reduciendo sensibilidad
   futura — sin mecanismo hoy (ni propuesto) de detección, reset o invalidación del baseline
   personal. Es el riesgo de diseño más serio del enfoque completo — cualquier propuesta de
   implementación futura debería resolver esto antes de escribir código, no después.

2. **[Bloqueante, evidencia] Definir `N_MIN`/`k` de la fórmula de blend (punto 6) requiere
   evidencia empírica**, mismo estándar ya exigido en CLAUDE.md para `w_iso`/`vida_media_dias`/
   umbrales — no hay dataset etiquetado ni sweep hoy que lo respalde; fijarlo "a ojo" repetiría el
   mismo gap ya documentado para esas constantes (`docs/api/hallazgos_api_2.md`, sección 3).

3. **[Alto impacto, diseño] Umbral de confianza mínima del baseline vs. `UMBRAL_USUARIO_NUEVO_
   TOTAL_EVENTS`.** Con `n` chico el baseline personal es ruido, no señal — sin resolver si
   reusa el umbral de 20 eventos ya existente o necesita uno propio (punto 5). Decisión de diseño
   antes de tocar código, no trivial de improvisar.

4. **[Medio impacto, diseño] Decay propio del baseline vs. reutilizar `vida_media_dias`.** No
   evaluado en este diagnóstico si el propósito (vigencia del comportamiento normal) justifica una
   constante de decay separada de la que ya usa el score híbrido (vigencia del riesgo). Requeriría
   su propia evidencia si se decide separarlo (punto 6).

5. **[Medio impacto, arquitectura] Confirmar que `regla_piso` queda intacta.** El blend personal,
   si se inserta antes de `combine_weighted_average` (punto 1), no debería tocar
   `is_anomaly_iso`/`is_anomaly_lstm_user` — hay que verificarlo explícitamente en el diseño final,
   mismo criterio ya aplicado con `en_aprendizaje` (que tampoco afecta `regla_piso`).

6. **[Bajo impacto, operacional] Tamaño del payload Redis por uid.** El incremento estimado
   (~16-32 floats + contador) es chico frente al payload ya existente (29 campos, con colecciones
   variables) y frente al I/O de red ya dominante (4-6 round-trips por evento) — no se identificó
   ningún límite práctico de Upstash que esto pudiera rozar, pero tampoco se midió directamente en
   este diagnóstico (queda como chequeo barato antes de implementar, no bloqueante).

7. **[Bajo impacto, alcance] Este diagnóstico no cambia el veredicto vigente de RF-19/20/21**
   (fuera de esta entrega, decisión consciente) — el baseline personal es una feature
   conceptualmente separada, sin ciclo de promoción de modelo, y no depende de que RF-19/20/21 se
   resuelvan primero.

---

## Fuentes consultadas

- `docs/general/diagnostico_rf19_20_21_reentrenamiento_automatico.md` (formato de referencia)
- `docs/general/estado_casos_de_uso.md`, `CLAUDE.md` (invariantes, estándar de evidencia para
  constantes de negocio)
- Código: `api/app/scoring/{hybrid_service,isoforest_service,lstm_service,coverage,features,
  artifacts,redis_state,history_store,routes}.py`, `api/app/scoring/sql/{001,002,003}_*.sql`,
  `scripts/_score_common.py`
- `scripts/Fase3_engineering.ipynb` (fit de `scaler_isoforest`/`scaler_lstm`)
- `data/feature/{scaler_isoforest.pkl,scaler_lstm.pkl,type_encoding.pkl}`,
  `models/score_hibrido/config_score_hibrido.json`
- Grep repo-completo: `welford|running_mean|running_var|incremental.*mean|M2` (case-insensitive,
  sin resultados reales — un falso positivo en metadata de notebook)
