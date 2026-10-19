# Relevamiento CU-03 — Reentrenamiento periódico del modelo (RF-18 a RF-22, HU-08/09/10)

Diagnóstico READ-ONLY. Ningún archivo de código tocado, ningún entrenamiento ejecutado. Confirma
con evidencia file:línea lo que `docs/general/estado_casos_de_uso.md:94-115` ya resumía a alto
nivel ("FUERA DE ALCANCE DEL 50%, cero código"), y arma la base para decidir alcance de la
próxima entrega, mismo patrón usado para CU-04 antes de escribir código.

Fuente de requerimientos: `docs/general/requerimientos_funcionales_50porciento.md:86-90`
(RF-18 a RF-22) y `:293-319` (HU-08 Baja, HU-09 Alta, HU-10 Baja).

---

## RF-18 — periodicidad + ventana horaria de bajo impacto

**Redacción exacta del RF** (`requerimientos_funcionales_50porciento.md:86`): *"El dashboard
debe permitir al administrador configurar la periodicidad de reentrenamiento del modelo y una
ventana horaria de bajo impacto."*

**Lo que existe:**
- `api/app/scoring/schemas.py:163-170` — `ReentrenamientoConfig`:
  ```
  periodo_dias: int
  reentrenamiento_automatico: bool = False
  nota: str = "Preferencia de periodicidad. El reentrenamiento es manual: no hay pipeline
               de entrenamiento reutilizable en el repositorio."
  ```
- `api/app/scoring/config_store.py` — `REENTRENAMIENTO_REDIS_KEY = "scoring:config:reentrenamiento"`,
  `PERIODO_REENTRENAMIENTO_DEFAULT_DIAS = 30`, min/max 1-365 días (líneas ~10-15 docstring del
  módulo, ~40-43 constantes, ~115-132 getter/setter/validador). Persiste solo
  `{"periodo_dias": dias}`.
- `api/app/scoring/routes.py:282-292` — `GET`/`PUT /config/reentrenamiento`, mismo tier
  `require_api_key` que `/config/umbrales`.
- Frontend: `frontend/src/components/RetrainingPeriodForm.tsx:54-65` — `<input type="number">`
  con min/max de `PERIODO_REENTRENAMIENTO_MIN_DIAS`/`MAX_DIAS`, único campo editable.
  `frontend/src/types/schemas.ts:139-143` — `ReentrenamientoConfigSchema` (mismos 3 campos que
  el backend). `frontend/src/pages/ThresholdsConfigPage.tsx:118-126` — usa
  `reentrenamiento.data.periodo_dias` (prop `initial`) y `reentrenamiento.data.nota` (texto
  muted); no lee `reentrenamiento_automatico`.
- `frontend/src/hooks/useReentrenamiento.ts:5-17` — `useQuery` sin `refetchInterval`: sin
  polling.

**Lo que NO existe:** ningún campo de ventana horaria en ningún nivel — no en `schemas.py`, no
en `config_store.py`, no en Redis, no en el formulario. `reentrenamiento_automatico` viaja en la
respuesta de la API pero no se renderiza ni es editable en ningún `.tsx` (confirmado por grep
sobre todo `frontend/src`, único match es la definición del schema).

**Veredicto: Parcial.** Periodicidad cubierta end-to-end (config + persistencia + UI); ventana
horaria no existe en absoluto, ni siquiera como campo informativo.

---

## RF-19 — recopilar eventos anonimizados desde el último entrenamiento

**Redacción exacta:** *"La API debe recopilar, al cumplirse el disparador de reentrenamiento
(automático o manual), los eventos acumulados desde el último entrenamiento, respetando
criterios de anonimización de identificadores."*

**Extracción por fecha de corte:** no existe. Ningún `export_events_since()` ni equivalente en
`redis_state.py` ni `history_store.py`.

**Qué hay disponible como insumo, y por qué no alcanza:**
- Redis no persiste eventos crudos — confirmado en `CLAUDE.md:76` y en el código:
  `redis_state.py` guarda solo `UserScoringState` agregado por uid, más un buffer corto de
  últimos eventos *evaluados* (no crudos de entrada) vía `push_recent_event`/`list_recent_events`,
  acotado por `EVENTOS_RECIENTES_LIMITE_MAX = 200` (`config_store.py:180`). Es ventana corta
  tipo "últimos N", no historial exportable.
- Postgres `historial_scores` es agregado diario, no evento individual: escrito con
  `write_closed_day(uid, fecha, ...)` (`history_store.py:42-77`), `ON CONFLICT (uid, fecha) DO
  UPDATE` (línea 60) — una fila por `(uid, fecha)`, sobrescrita, no append-only de eventos.
  `get_historial` (`history_store.py:112-142`) filtra por rango de fechas pero siempre devuelve
  agregados diarios.

**Anonimización — el criterio de CLUE-LDS no es reusable:**
- No hay ningún paso de anonimización de identidad en Fase1-3 (grep de
  `anonim|hash|sha256|md5` sobre `Fase1_analisis.ipynb`, `Fase2_limpieza.ipynb`,
  `Fase3_engineering.ipynb` → sin resultados).
- Razón: CLUE-LDS es un dataset real con uids ya **seudonimizados** por sus autores (corrección 2026-10-17: no es sintético) (ej.
  `yellow-chocolate-carp-busdriver`, visto también en `isoforest_test_results.parquet`) —
  `docs/data/arquitectura_data.md:64-66`. El uid ya viene "anonimizado" de fábrica porque no
  corresponde a una persona real, no porque el pipeline haya aplicado una técnica.
- Lo que sí hace el pipeline (no es anonimización, es transformación/agregación): Fase2
  (`clean_record`, celda 3) normaliza timestamp, aplana `location` a `location_country`,
  serializa `params`; Fase3 (celdas 0-3) agrega eventos crudos a features. Ninguno toca el uid.
- Consecuencia: si se necesitara anonimizar uids reales de producción, **habría que diseñar ese
  paso desde cero** — no hay criterio previo en el repo para reusar.

**Veredicto: No implementado.** Sin infraestructura de datos base (ni export, ni granularidad
de evento, ni criterio de anonimización aplicable a identificadores reales).

---

## RF-20 — proceso aislado, sin latencia adicional

**Redacción exacta:** *"La API debe reentrenar el modelo de IA en un proceso aislado del que
sirve las predicciones en producción, sin introducir latencia adicional en la evaluación de
eventos en curso."*

**Carga actual de artefactos** (`api/app/scoring/artifacts.py`):
- Mecanismo: `joblib.load` (línea 71), `pickle.load` (líneas 72-73, 77-80, 88-89, 93-96),
  `audit_common.load_autoencoder()` para el `.keras` (línea 75).
- Singleton de módulo: `_artifacts: Artifacts | None = None` (línea 61), guard
  `if _artifacts is not None: return _artifacts` (líneas 68-69). Docstring explícito: *"Llamar
  una sola vez desde el lifespan de la app; llamadas posteriores devuelven la misma instancia"*
  (líneas 65-66).
- Disparo: `api/app/scoring/main.py:60-65` — `lifespan(app: FastAPI)` llama `load_artifacts()`
  dentro de `try/except FileNotFoundError` → `raise SystemExit(1)` si falta algo (líneas 66-79):
  el proceso ni arranca sin todos los artefactos presentes.
- **Cero mecanismo de reload/hot-swap** — no hay endpoint, no hay file-watcher, no hay señal.
- Paths (`artifacts.py:20-44`): `scripts/models/` (`isolation_forest.joblib`,
  `lstm_autoencoder.keras`, `lstm_threshold.pkl` — binarios no versionados, generados corriendo
  Fase4/Fase5 a mano, según comentario `main.py:72-75`), `data/feature/` (scalers +
  `type_encoding.pkl`), `models/score_hibrido/` (config JSON + referencias de train, generados
  por `export_train_references.py`).

**Veredicto: No implementado.** Hoy "proceso aislado" significaría construir hot-swap sobre un
mecanismo explícitamente diseñado para lo contrario (carga única, fail-hard al faltar algo).

---

## RF-21 — validar métricas, promover solo si igual o mejor

**Redacción exacta:** *"La API debe validar el nuevo modelo entrenado, comparando sus métricas
(ej. tasa de falsos positivos) contra el modelo vigente, antes de promoverlo a producción."*

**Fase4 (Isolation Forest, `scripts/Fase4_forest.ipynb`):**
- Celda 4: `anomaly_score`/`is_anomaly` sobre test — solo print.
- Celda 8: % anomalías train vs test — solo print, se pierde.
- Celda 9: `results.to_parquet(MODEL_DIR / 'isoforest_test_results.parquet')` — sí persiste,
  pero es **por-fila** (uid, date, anomaly_score, is_anomaly — 12235 filas), no una métrica
  agregada. Confirmado en `docs/models/arquitectura_models.md:104`: "solo evaluación, no se
  carga en runtime".

**Fase5 (LSTM Autoencoder, `scripts/Fase5_autoencoders.ipynb`):**
- Celda 6: `train_loss`/`val_loss`/`best_val_loss` — solo en memoria y prints, no se guardan.
- Celda 7: plot de curva de entrenamiento — `plt.show()`, no se guarda a archivo.
- Celda 8: `reconstruction_error` en test (min/mean/max) — solo print.
- Celda 9: `threshold` = percentil 95 del error en train — el `%` de anomalías solo se imprime;
  el `threshold` sí se persiste (celda 11) pero es umbral operativo, no métrica de evaluación.
- Celda 11: guarda `lstm_autoencoder.keras`, `lstm_threshold.pkl`, `lstm_split_users.pkl` —
  ningún archivo de métricas.

**Estado en disco hoy** (`scripts/models/`, vía Glob): `isolation_forest.joblib`,
`isoforest_test_results.parquet` (por-fila), `lstm_autoencoder.keras`, `lstm_threshold.pkl`,
`lstm_split_users.pkl`. **Ningún JSON/CSV con métricas agregadas del modelo vigente.**

Nota aparte: `Fase6_score_hibrido.ipynb` guarda `reports/score_hibrido/sweep_w_iso.csv`
(sensibilidad del score combinado por `w_iso`), pero es sobre el score híbrido, no sobre el
rendimiento aislado de Fase4/Fase5, y vive en `reports/`, no en `scripts/models/`.

**Veredicto: No implementado.** Las métricas se calculan pero no se persisten — no hay base en
disco contra la cual comparar un modelo nuevo.

---

## RF-22 — log de reentrenamientos visible en dashboard

**Redacción exacta:** *"El sistema debe registrar un log de cada reentrenamiento (fecha,
cantidad de eventos usados, variación de métricas), visible desde el dashboard."*

**No existe** en `routes.py`, `history_store.py`, `redis_state.py` ni en ningún `.tsx` de
`frontend/src` (grep de `model_version|training_date|last_trained|accuracy|precision|recall|
f1_score|auc_roc` sobre todo `frontend/src` → sin resultados).

**`historial_politicas` es otra cosa, confirmado para no confundirlo:**
- `history_store.py:145-194` (`write_audit_entry`/`list_audit_entries`) — docstring: *"RF-17:
  registra un cambio de politica exitoso (umbrales/acciones/reentrenamiento)"* (líneas 151-152).
  Columnas: `form, actor, before_json, after_json, created_at` (líneas 160-171, 180-186).
- Frontend: `frontend/src/pages/AuditoriaPage.tsx` consume `getAuditoria()`
  (`frontend/src/api/auditoria.ts:5-7`, `GET /config/auditoria`), alimentado desde
  `frontend/src/lib/auditLog.ts:30-39` (`recordAuditEntry`) en el `onSuccess` de los 4 hooks de
  config (incluido `useReentrenamiento.ts:8-15`).
- Es decir: registra que alguien **cambió el valor de `periodo_dias`** vía `PUT
  /config/reentrenamiento` — no que ocurrió un reentrenamiento real del modelo. Confirmado
  también en `routes.py:174`: *"No toca historial_politicas (auditoría de config global, sin
  uid asociado)"*.
- Health check más cercano pero tampoco es esto: `frontend/src/pages/SystemHealthPage.tsx:24-28`
  — tarjeta "Artefactos cargados", `StatusPill` booleano (`data.artefactos_cargados`), es un
  check de si los artefactos están en memoria, no un historial con fecha/versión/métricas.
- Sin placeholders ni TODOs relacionados (grep `TODO.*reentren|TODO.*modelo` → sin resultados).

**Veredicto: No implementado**, y no hay dato real que loguear todavía — depende de que
RF-19/20/21 existan primero.

---

## (a) Tabla resumen — cobertura vs. faltante

| RF | Estado | Qué existe | Qué falta desde cero |
|----|--------|-----------|-----------|
| RF-18 | **Parcial** | `periodo_dias` persistido en Redis + UI completa (`RetrainingPeriodForm.tsx`) | Ventana horaria: campo en schema, storage, endpoint, UI |
| RF-19 | **No implementado** | — | Export de eventos por fecha de corte (choca con invariante "Redis sin eventos crudos"); criterio de anonimización de identificadores reales (no existe — CLUE-LDS no lo necesitaba) |
| RF-20 | **No implementado** | `load_artifacts()` singleton, carga única en `lifespan` | Proceso de training invocable + mecanismo de hot-swap sin romper el path de scoring en vivo |
| RF-21 | **No implementado** | Métricas se calculan en Fase4/5 pero no se persisten | Persistir métricas del modelo vigente a disco + lógica de comparación/promoción |
| RF-22 | **No implementado** | Patrón reusable (`historial_politicas`/`AuditoriaPage`/`write_audit_entry`) para copiar la forma | Estructura de datos real de eventos de reentrenamiento (depende de RF-19-21) |

---

## (b) Complejidad relativa y recomendación de alcance mínimo

Costo muy desparejo entre las tres partes:

**1. Scheduler + config (RF-18, HU-08, prioridad Baja)** — la más barata. Agregar un campo de
ventana horaria **informativo** a `ReentrenamientoConfig` (mismo patrón que `periodo_dias`:
persistido en Redis, sin lógica real detrás) es trivial y no toca ningún invariante. Un
scheduler que *de verdad lea* esa ventana y dispare algo es otra historia — ver riesgos (c.3).

**2. Proceso de entrenamiento aislado con promoción validada (RF-19-21, HU-09, prioridad
Alta)** — la parte más cara con diferencia, y es justo la de mayor prioridad formal. Requiere
construir desde cero: (i) pipeline de entrenamiento invocable por código — hoy solo hay
notebooks interactivos, ni `train.py` ni Makefile/DVC/MLflow; (ii) extracción/anonimización de
eventos de producción — choca de frente con el invariante "Redis sin persistir eventos crudos"
(`CLAUDE.md`); (iii) persistencia de métricas del modelo vigente + lógica de comparación —
ningún artefacto existe hoy; (iv) hot-swap de `artifacts.py` sin introducir carreras con el
scoring en vivo. En los hechos es construir un mini-MLOps donde hoy no hay ninguno —
desproporcionado frente a la filosofía del proyecto (`CLAUDE.md`, puntos 1 y 5: simplicidad
sobre escalabilidad, no invertir en robustez productiva sin decisión consciente).

**3. UI de log (RF-22, HU-10, prioridad Baja)** — barata en aislamiento (reusa el patrón
`AuditoriaPage`/`write_audit_entry`), pero no tiene sentido construirla antes que la parte 2:
sin un evento de reentrenamiento real, el log queda vacío o con datos falsos.

**Recomendación de alcance mínimo viable para esta entrega:**
- Completar RF-18 con ventana horaria informativa (mismo patrón ya usado, bajo costo).
- Para RF-22/HU-10: en vez de automatizar RF-19-21 completo, un **log de carga manual** — un
  formulario/endpoint donde el admin registra a mano fecha / cantidad de eventos usados /
  variación de métrica después de correr los notebooks Fase4-6 como ya hace hoy. Cumple el
  criterio de aceptación de HU-10 ("veo el registro correspondiente con sus métricas") sin
  automatizar nada.
- RF-19/20/21 (HU-09, pese a ser Alta) quedan fuera de esta entrega, documentados como decisión
  de alcance explícita — mismo patrón que RF-24/25 en CU-04 (Parcial en vez de Implementado,
  justificación registrada en `CLAUDE.md`/`estado_casos_de_uso.md`).

---

## (c) Riesgos sobre CU-01/CU-02 y preguntas para decisión del autor

**Riesgos concretos si se avanza:**
- Tocar `artifacts.py` para permitir hot-swap introduce riesgo de **carrera entre una
  evaluación de scoring en curso y un swap de artefactos**: hoy el path de `POST /eventos` lee
  `artifacts.*` asumiendo que nunca cambia después del arranque (singleton simple, sin locks).
  Verificación existente de que el path actual funciona: `docs/api/xai_y_reentrenamiento.md`
  sección "Verificación", `scripts/ensayo_demo_pep.py` exit code 0. Cualquier hot-swap necesita
  un mecanismo de versión/lock nuevo — no trivial para lo que hoy es deliberadamente simple.
- Persistir eventos crudos (RF-19) contradice textualmente un invariante listado en
  `CLAUDE.md` ("Redis sin persistir eventos crudos... nunca modificar sin justificación
  explícita").
- Un scheduler real que dispare reentrenamiento en una ventana horaria (RF-18 completo)
  introduce el primer job periódico de la API — hoy el cierre de día es reactivo, sin
  scheduler, y eso también está documentado como comportamiento actual, no solo ausencia.

**Preguntas para decisión del autor antes de escribir código** (mismo patrón que CU-04):

1. ¿CU-03 entra en el alcance de esta entrega? La fuente formal lo marca "FUERA DE ALCANCE DEL
   50%" — confirmar si este relevamiento es solo diagnóstico para después o si ya se decide
   avanzar con algo ahora.
2. Si se avanza: ¿aceptás dejar RF-19/20/21 (HU-09, Alta) fuera, reemplazado por el log manual
   de RF-22 descripto en (b)? Es la única forma de dar algo demoable sin construir un pipeline
   de training real.
3. Ventana horaria (RF-18): ¿alcanza con persistirla como campo informativo (sin scheduler que
   la lea, igual que `reentrenamiento_automatico` hoy), o el pedido implica que algo la respete
   de verdad? Ir por un scheduler real necesita decisión explícita, dado que introduce el
   primer job periódico de la API.
4. Si en algún momento se construye RF-19: ¿aceptás persistir eventos crudos (acotado o no) en
   Redis/Postgres como prerrequisito, sabiendo que viola un invariante listado explícitamente en
   `CLAUDE.md`?
5. Si en algún momento se toca `artifacts.py` para hot-swap: ¿aceptás el riesgo de concurrencia
   sobre el path de scoring en vivo de CU-01/CU-02, y que haga falta un mecanismo de
   versionado/lock nuevo, hoy inexistente?

---

## Fuentes consultadas

- `docs/api/xai_y_reentrenamiento.md` (sección 2, decisión de diseño de la config actual)
- `docs/general/estado_casos_de_uso.md:94-115` (estado previo de CU-03)
- `docs/general/requerimientos_funcionales_50porciento.md:86-90,293-319` (RF-18-22, HU-08/09/10)
- `docs/data/arquitectura_data.md:64-69` (CLUE-LDS, real seudonimizado)
- `docs/models/arquitectura_models.md:104` (`isoforest_test_results.parquet`)
- Código: `api/app/scoring/{artifacts,schemas,config_store,routes,redis_state,history_store,main}.py`,
  `frontend/src/{components/RetrainingPeriodForm.tsx,pages/{ThresholdsConfigPage,AuditoriaPage,
  SystemHealthPage}.tsx,hooks/useReentrenamiento.ts,api/{reentrenamiento,auditoria}.ts,
  lib/auditLog.ts,types/schemas.ts}`, `scripts/{Fase1_analisis,Fase2_limpieza,Fase3_engineering,
  Fase4_forest,Fase5_autoencoders}.ipynb`, `scripts/export_train_references.py`,
  `scripts/models/` (listado de artefactos)
