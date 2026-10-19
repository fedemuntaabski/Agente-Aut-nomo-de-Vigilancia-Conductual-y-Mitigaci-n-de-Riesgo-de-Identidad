# Diagnóstico técnico RF-19/RF-20/RF-21 — reentrenamiento automático del modelo

Diagnóstico READ-ONLY, sin código escrito ni ejecutado. Profundiza sobre el veredicto ya
registrado en `docs/general/estado_casos_de_uso.md:135-142` ("fuera de alcance — decisión
consciente") y en `docs/general/relevamiento_cu03_reentrenamiento.md` (diagnóstico previo, nivel
"existe/no existe"). Este documento va un nivel más abajo: para cada RF, qué opciones realistas
hay y qué falta resolver antes de poder diseñar implementación.

Redacción formal de referencia (`docs/general/requerimientos_funcionales_50porciento.md:87-89`):
- RF-19: recopilar eventos anonimizados desde el último entrenamiento.
- RF-20: reentrenar en un proceso aislado del que sirve producción, sin afectar el scoring en vivo.
- RF-21: promover el modelo nuevo solo si iguala o mejora las métricas del modelo vigente.

RF-22 (log manual) y RF-18 (periodicidad + ventana horaria informativa) ya implementados — ver
`docs/general/relevamiento_cu03_reentrenamiento.md` RF-18/RF-22 y `CLAUDE.md` glosario.

## Documentos de requisitos relevados

| Archivo | Rol | Vigencia |
|---|---|---|
| `docs/general/requerimientos_funcionales_50porciento.md` | Fuente de la **letra** de RF-18 a RF-22 (líneas 82-90). Encabezado: "Versión corregida 2026-08-09". | Vigente para texto de RF, **desactualizado** en el rótulo de módulo ("FUERA DE ALCANCE DEL 50%" no refleja que RF-18/22 ya se implementaron) |
| `docs/general/estado_casos_de_uso.md` | Fuente del **estado real** RF-por-RF, cruzado contra código. CU-03 líneas 94-154, "alcance mínimo agregado 2026-08-20". Commit más reciente de todo el árbol de docs de requisitos (`8578c78`, 2026-08-21). | **Vigente — es la que manda** |
| `docs/general/relevamiento_cu03_reentrenamiento.md` | Diagnóstico previo (formato de referencia), RF-18 a RF-22 a nivel "existe/no existe". | Histórico, superado en estado por `estado_casos_de_uso.md` pero correcto como diagnóstico |
| `docs/general/sesion_cu03_reentrenamiento.md` | Bitácora de implementación de RF-18/RF-22. | Vigente, complementario |
| `CLAUDE.md` | Invariantes citadas por todo lo demás; línea 67 repite el veredicto "fuera de esta entrega, decisión consciente". | Vigente, fuente de invariantes |
| `docs/README.md` | Índice; confirma jerarquía de docs y el criterio "ante discrepancia, el código manda". | Vigente |
| `inventario_documentacion.md` (raíz) | Marca ambos docs de requisitos como vigentes, previo a la sesión de CU-03. | Vigente pero superado por la fecha de `estado_casos_de_uso.md` |

No se encontró versión "v1"/vieja de casos de uso como archivo separado en el repo (la única
mención a "12 casos de uso previos" es un comentario de encabezado, sin archivo asociado).

**Conclusión:** dos documentos, no uno — `requerimientos_funcionales_50porciento.md` da el texto
exacto de los RF, `estado_casos_de_uso.md` da el estado vigente (RF-19/20/21 = fuera de alcance,
decisión consciente, no implementado). Este diagnóstico no cambia ese veredicto — lo detalla para
uso futuro.

---

## 1. Eventos crudos — qué hay hoy para "recopilar desde el último entrenamiento"

**Redis** (`api/app/scoring/redis_state.py`): confirmado que **no persiste eventos crudos como
fuente reprocesable**. Lo que existe:
- `scoring:{uid}` (key única JSON por uid, `_redis_key`) — `UserScoringState`: estado agregado
  (contadores del día en curso, último ancla híbrida, continuidad, `total_events`). Ningún
  evento individual.
- `lstm.buffer: list[list[float]]` dentro de ese mismo estado — buffer de **vectores de features
  ya transformados** (8 features), no el evento crudo de entrada; se vacía al completar un chunk
  de 50. No sirve como fuente de reentrenamiento (perdió la forma original del evento).
- `scoring:{uid}:eventos` (LIST aparte, `push_recent_event`/`list_recent_events`) — hasta
  `EVENTOS_RECIENTES_LIMITE_MAX = 200` (`config_store.py:209`, default 30) entradas JSON vía
  LPUSH+LTRIM. Es para mostrar "últimos eventos" en el dashboard (RF-09), acotado y rotativo por
  diseño — no pensado ni dimensionado como fuente de extracción para entrenamiento.

**Postgres** (`api/app/scoring/sql/`): confirmado, ninguna tabla de evento individual.
- `historial_scores` — un row por `(uid, fecha)`, `UNIQUE` constraint, agregado diario,
  sobrescrito con `ON CONFLICT ... DO UPDATE`. No hay reconstrucción de eventos individuales a
  partir de esto.
- `historial_politicas` / `historial_reentrenamientos` — logs de auditoría, no datos de evento.

**Conclusión: no hay ninguna fuente hoy con granularidad de evento y retención suficiente para
"eventos desde el último entrenamiento".** RF-19 requiere una fuente nueva de punta a punta.

**Propuesta de campos mínimos si se crea una tabla nueva (Postgres/Supabase, mismo patrón que
`historial_reentrenamientos`/`historial_politicas` — NO crear todavía, solo para discusión):**

| Campo | Tipo | Nota |
|---|---|---|
| `id` | `BIGSERIAL PK` | mismo patrón que las 3 tablas existentes |
| `uid` | `TEXT` | ¿crudo o anonimizado? — ver pregunta abierta abajo |
| `ts` | `TIMESTAMPTZ` | timestamp del evento original |
| `tipo_evento` | `TEXT` | mismo dominio que hoy usa el scoring (`type`) |
| `features` o `payload` | `JSONB` | evento ya transformado a features, o payload crudo — a decidir |
| `created_at` | `TIMESTAMPTZ DEFAULT now()` | igual que las 3 tablas existentes |

Con RLS enable-sin-políticas (mismo patrón que las 3 tablas actuales, API entra como owner).

**Pregunta abierta explícita, sin resolver acá:** el criterio de anonimización de CLUE-LDS no es
reusable — es un dataset real ya **seudonimizado** por sus autores (corrección 2026-10-17: no es sintético)
(`docs/data/arquitectura_data.md:64-66`), no hay ningún paso de anonimización real en Fase1-3
(grep `anonim|hash|sha256|md5` sobre esos 3 notebooks → sin resultados). Si RF-19 tiene que
recopilar eventos de **usuarios reales de producción** (no del dataset de entrenamiento offline),
anonimizar el uid antes de guardar es una pieza de diseño nueva, sin precedente en el repo —
queda abierta, no se resuelve en este diagnóstico.

---

## 2. Volumen / retención estimado por período de reentrenamiento (30 días default)

No existe telemetría real de producción en el repo — el sistema corre en modo demo/laboratorio,
sin historial de uso real que medir. Estimación basada en las señales concretas disponibles:

- `agent/config.py:66` — `DEFAULT_POLL_INTERVAL_SEC = 1.0`: el agente hace polling cada 1s. No
  todo poll genera evento (solo si hay diff detectado), así que esto es una cota teórica
  superior, no una tasa real: 86.400 polls/día como techo absoluto por endpoint.
- Evidencia empírica ya documentada en `docs/general/accion1_excepcion_recurso_y_ruido_fondo.md`
  (citada en `CLAUDE.md`): **sin** el denylist de ruido de sistema (`ProcessCollector`,
  `agent/config.py:DEFAULT_PROCESS_NOISE_DENYLIST`), procesos de sistema/apps ya abiertas
  agotaban el umbral `en_aprendizaje` (`UMBRAL_USUARIO_NUEVO_TOTAL_EVENTS = 20`,
  `hybrid_service.py:45`) en **1-2 minutos sin actividad real del usuario**. Es decir, del orden
  de 10-20 eventos/minuto por uid era alcanzable solo con ruido de fondo, antes del filtro.
- Con el filtro activo, la tasa real de eventos "de negocio" (acción real del usuario, no ruido
  de sistema) es más baja, pero no hay medición — el denylist "no elimina todo el ruido posible"
  (`CLAUDE.md`: "una app legítima del usuario, ej. el navegador, sigue contando").
- `EVENTOS_RECIENTES_LIMITE_MAX = 200` (`config_store.py:209`) es la única cota de diseño
  existente sobre "cuántos eventos recientes tiene sentido guardar por uid" — pensada para UI,
  no para volumen de entrenamiento, pero es la referencia de escala más cercana que dio el propio
  equipo del proyecto.

**Orden de magnitud estimado (con las salvedades de arriba, sin telemetría real):**
- Por uid activo, por día: probablemente entre decenas y unos pocos cientos de eventos "reales"
  post-filtro, con picos de miles si el filtro no cubre una fuente de ruido específica.
- Por uid, en 30 días (`periodo_dias` default): del orden de **10³ a 10⁴ eventos**.
- A nivel sistema completo: multiplicar por cantidad de agentes/uids activos simultáneos — el
  supuesto de diseño es "un agente = un usuario, un endpoint" (`CLAUDE.md`), y el alcance es
  demo/PFI, así que en un despliegue de prueba esto probablemente son pocas unidades de usuarios,
  no una población grande. Total sistema en 30 días: plausible **10³-10⁵**, ampliamente
  especulativo sin datos reales.

**Implicancia para retención/poda:** aun en el escenario conservador, no hay hoy ningún mecanismo
de poda para una tabla de eventos crudos (a diferencia de `scoring:{uid}:eventos`, que ya viene
con LTRIM incorporado). Si se crea la tabla propuesta en el punto 1, definir política de retención
(TTL, o borrado tras cada reentrenamiento exitoso) es una decisión de diseño pendiente, no
trivial de improvisar después.

---

## 3. Aislamiento del proceso de reentrenamiento — cómo están armados Fase1-6 hoy

**Los 6 notebooks son 100% manuales, sin CLI** (confirmado: cero ocurrencias de `argparse`/
`sys.argv` en Fase1-6). Se corren a mano en Jupyter ("Restart & Run All"), documentado también en
`docs/scripts/arquitectura_scripts.md:16-19` y `docs/models/arquitectura_models.md:108-119`
("No existe un comando único para reconstruir `models/`").

| Notebook | Input | Output | Nota de escala/tiempo |
|---|---|---|---|
| `Fase1_analisis.ipynb` | `data/clue.json` (14,9 GB, ~50,5M líneas, medido directo) | `data/user_profile_entropy.csv` | Sin medición de tiempo registrada |
| `Fase2_limpieza.ipynb` | `clue.json` + entropy.csv | `clean_*_NNN.parquet` (103 archivos, chunks de 500k filas) | ~14 min observados (`docs/data/diagnostico_pipeline_datos.md:33`) |
| `Fase3_engineering.ipynb` | `clean_*.parquet` (vía `glob`) | `data/feature/*` (scalers, secuencias LSTM) | Sin medición |
| `Fase4_forest.ipynb` | `isoforest_features.parquet` | `scripts/models/isolation_forest.joblib` | `random_state=42`, idempotente |
| `Fase5_autoencoders.ipynb` | `data/feature/*` | `scripts/models/lstm_autoencoder.keras` | Necesitó `--ExecutePreprocessor.timeout=-1` corriendo headless vía `nbconvert` — el timeout default de 30 min de `nbconvert` no alcanzó |
| `Fase6_score_hibrido.ipynb` | todo lo anterior + `tabla_cobertura.csv` de `Auditoria2` (assert bloqueante) | `models/score_hibrido/config_score_hibrido.json` | Depende de que `Auditoria2` haya corrido antes |

Dato de escala documentado: "reentrenar de verdad el IsoForest/LSTM... requiere TensorFlow y del
orden de minutos-horas de cómputo" (`docs/scripts/arquitectura_scripts.md:111`).

**No existe ningún orquestador** (`run_pipeline.py` o similar) — confirmado por búsqueda de
`*pipeline*`/`*orchestr*` en todo el árbol propio del repo, sin resultados. El único script no-
notebook del pipeline es `scripts/export_train_references.py`, y no reentrena nada, solo re-
exporta distribuciones ya calculadas por Fase6.

**Punto crítico para RF-19+RF-20 juntos:** Fase1-3 están cableados contra el archivo estático
`data/clue.json` (14,9 GB, dataset offline de entrenamiento original), **no** contra una fuente
de eventos incrementales de producción. Aunque se resolviera RF-19 (una tabla nueva con eventos
recientes), conectar esa tabla al pipeline Fase1-6 tal como está hoy no es automático — Fase2/3
asumen los paths y el formato de `clue.json`/`clean_*.parquet`, no una fuente incremental
distinta. Es un gap de integración adicional, no solo "correr los notebooks con datos nuevos".

**Opciones realistas para aislamiento de proceso (sin infraestructura nueva costosa):**
1. **Subprocess vía `nbconvert --execute`** (ya usado al menos una vez para Fase5, evidencia
   arriba) invocado desde un script Python simple, lanzado por un scheduler (ver punto 4). Es un
   proceso de SO totalmente separado del proceso de la API — aislamiento real, sin tocar
   arquitectura. Nota a favor: el propio código ya documenta (`run_regression_test.py:63-66`,
   `scripts/ensayo_demo_pep.py:47-49`) que TensorFlow necesita importarse antes que pandas por
   conflicto de DLL en Windows — correrlo en un proceso de SO aparte (no dentro del proceso de
   la API, que ya tiene sus propios imports cargados) evita ese problema en vez de agravarlo.
2. **APScheduler**: no está en ninguno de los 4 `requirements.txt` del repo (`agent/`, `api/`,
   `ml_core/`, `scripts/`) — sería dependencia nueva. Contradice el punto 11 de la filosofía de
   ingeniería ("minimizar dependencias nuevas") solo si hay alternativa sin costo; ver punto 4.
3. Cola/broker separado (Celery, RQ, etc.): **no evaluado como necesario** — el volumen (punto 2)
   y la cadencia (1 vez cada `periodo_dias`, default 30 días) no justifican esa infraestructura
   para el alcance PFI. Coherente con filosofía de simplicidad del proyecto.

**No se asume** que haga falta servidor/cola nueva — la superficie mínima parece ser: subprocess
+ algo que lo dispare en el momento correcto (punto 4).

---

## 4. Scheduler / disparador

**Confirmado: no existe ningún scheduler, cron ni tarea periódica en el repo hoy.** Grep de
`APScheduler`, `BackgroundTasks`, `cron`, `schedule`, `@repeat_every`, `asyncio.create_task`
(case-insensitive) sobre `api/` y `agent/` completos: **cero coincidencias de código real**. Las
únicas 2 menciones son comentarios en `config_store.py` (líneas 17 y 147) que dicen explícitamente
que `ventana_horaria`/`periodo_dias` son informativos y no disparan nada.

`APScheduler` tampoco está listado en ningún `requirements.txt` del repo (verificado en los 4:
`agent/`, `api/`, `ml_core/`, `scripts/`) — agregarlo sería dependencia nueva.

**Opciones realistas, de menor a mayor costo de infraestructura nueva:**
1. **Loop `asyncio` dentro del `lifespan` de FastAPI** (`api/app/scoring/main.py`, mismo archivo
   que ya orquesta `load_artifacts()`): un `asyncio.create_task` con un sleep/chequeo periódico
   que lee `get_periodo_reentrenamiento()`/`get_ventana_horaria()` de `config_store.py` (ya
   existen, RF-18) y, si corresponde, lanza el subprocess del punto 3. **Cero dependencias
   nuevas** — usa solo lo que ya está en `api/requirements.txt` (stdlib `asyncio`). Es la opción
   más alineada con la filosofía de "resolver primero con el stack ya presente".
2. **APScheduler** dentro del mismo proceso de la API: más expresivo para cron-like scheduling
   (respetar franja horaria con cruce de medianoche, como ya valida el regex de `ventana_horaria`
   en `config_store.py:117`), a costo de una dependencia nueva chica y bien establecida.
3. **Cron / Task Scheduler de Windows a nivel de SO**, invocando un script que golpea un endpoint
   admin nuevo (`POST /admin/reentrenar` o similar) o corre el subprocess directo. Cero
   dependencias Python nuevas, pero introduce acoplamiento con el SO del host donde corre la API
   (hoy la API no asume nada Windows-specific, a diferencia del agente — mover el disparo a un
   cron de SO rompería esa neutralidad).

**Conexión con `ventana_horaria` (RF-18, ya implementado):** cualquiera de las 3 opciones puede
leer `get_ventana_horaria()` (`config_store.py:144-148`, formato `"HH:MM-HH:MM"`, ya validado y
soporta cruce de medianoche) antes de disparar. Hoy ese campo se persiste pero nada lo lee
(confirmado, ver arriba) — conectar el disparo real a ese campo es, en sí mismo, la primera pieza
de código que le da efecto a RF-18 más allá de guardar el valor.

---

## 5. Hot-swap de `artifacts.py` + dónde guardar métricas del modelo vigente

**Mecanismo de carga confirmado (sin cambios respecto al relevamiento previo):**
- `_artifacts: Artifacts | None = None` (`artifacts.py:61`), guard simple
  `if _artifacts is not None: return _artifacts` (líneas 68-69) — no atómico, pero hoy no hay
  carrera real porque solo se llama una vez desde `lifespan`.
- `api/app/scoring/main.py`, `lifespan()` línea 65 llama `load_artifacts()`; si falla, línea 79
  `raise SystemExit(1) from exc` — el proceso ni arranca sin todos los artefactos. Confirma
  mecanismo diseñado para "cargar una vez y fallar duro", no para reemplazo en caliente.
- **Cero locks en todo `api/`**: grep de `threading.Lock`/`asyncio.Lock`/`Lock()` → 0 resultados.
  La única "concurrencia protegida" que existe hoy es el WATCH/MULTI/EXEC optimista de Redis en
  `redis_state.update_state` — mecanismo de transacción de Redis, no un lock de proceso Python,
  no aplica a `artifacts.py`.

**Opciones realistas para reemplazo en caliente sin que una request de scoring lea un modelo a
medio cargar:**
1. **Reasignación atómica de referencia** (aprovechando el GIL de CPython): construir el objeto
   `Artifacts` nuevo completo en variables locales (sin tocar `_artifacts` hasta el final), y
   recién al terminar hacer `_artifacts = nuevo_artifacts`. La reasignación de una referencia de
   módulo es atómica bajo el GIL — ningún lector puede ver un objeto a medio construir, solo el
   viejo completo o el nuevo completo. Es la opción de menor costo (no requiere lock explícito),
   pero **requiere confirmar** que `load_artifacts()` hoy construye el objeto nuevo antes de
   asignarlo (no lo muta in-place) — no verificado línea por línea en este diagnóstico, queda
   como chequeo previo antes de implementar.
2. **Lock explícito (`threading.Lock`) alrededor de la lectura en el hot path** (`get_artifacts()`
   o donde se lea `_artifacts` durante scoring): más seguro pero introduce contención en el path
   caliente de `POST /eventos`, que hoy no tiene ningún lock — riesgo de latencia agregada,
   justo lo que RF-20 pide evitar ("sin introducir latencia adicional").
3. Combinación: opción 1 para el swap (sin lock en el hot path) + un lock solo del lado de
   escritura (para que dos reentrenamientos concurrentes no pisen `_artifacts` entre sí) — el
   lado de lectura sigue sin lock.

**Dónde guardar métricas del modelo vigente para comparar antes de promover (RF-21):** mismo
Postgres, sin infraestructura nueva.
- La columna más cercana que existe hoy es `historial_reentrenamientos.variacion_metrica`
  (`sql/003...:19`, `TEXT NOT NULL`, texto libre tipo `"AUC 0.91 -> 0.93"`) — pero es **texto
  libre cargado a mano**, no estructurado, y por diseño (RF-22 versión manual) no está pensado
  para que un programa lo lea y decida promover o no. Para que RF-21 compare programáticamente,
  hace falta algo más estructurado (ej. columnas numéricas separadas `metrica_antes`/
  `metrica_despues`, o una tabla nueva de métricas por versión de modelo) — no existe hoy en
  ningún lado: ni en `historial_reentrenamientos`, ni en ningún artefacto que cargue
  `artifacts.py` (los `ARTIFACT_PATHS` son solo pesos/scalers/config de umbrales, ninguno trae
  métricas de evaluación).
- Las métricas sí se calculan hoy en Fase4/Fase5 (prints en notebook: `anomaly_score` de test,
  `train_loss`/`val_loss`, `reconstruction_error`) pero **se pierden** — no se persisten a
  archivo ni a Postgres (confirmado en el relevamiento previo, RF-21). Esto es un prerrequisito
  de RF-21 más básico que "dónde guardar la comparación": primero hay que empezar a persistir la
  métrica del lado de Fase4/5.

---

## Resumen de riesgos / preguntas abiertas, ordenado por lo que más bloquea el diseño

1. **[Bloqueante, RF-19] ¿De dónde salen los eventos reales a recopilar?** No hay fuente con
   granularidad de evento hoy, en ningún lado del sistema — no es "falta un query", es "falta la
   tabla, el flujo de escritura, y la fuente misma". Crear la tabla propuesta en el punto 1 es
   trivial en sí (mismo patrón que las 3 tablas existentes); el diseño real está en decidir qué
   escribe ahí, con qué formato (payload crudo vs. features ya transformadas), y con qué
   retención — sin eso, todo lo demás (RF-20, RF-21) no tiene con qué correr.

2. **[Bloqueante, RF-19] Anonimización de identificadores reales — sin precedente en el repo.**
   CLUE-LDS no aporta ningún criterio reusable (dataset real ya seudonimizado por sus autores,
   no sintético). Si el reentrenamiento debe correr sobre datos de producción reales, esto es una
   pieza de diseño de seguridad nueva de punta a punta, y probablemente necesita decisión
   explícita del autor antes de tocar código (coherente con `CLAUDE.md`: "Antes de habilitar...
   confirmar con el autor").

3. **[Bloqueante, RF-19+RF-20] Fase1-6 están cableados contra `clue.json`, no contra una fuente
   incremental.** Aunque exista la tabla de eventos nuevos, conectar ese insumo al pipeline
   existente (Fase2/3 asumen paths y formato del dataset offline) es un gap de integración
   propio, no cubierto por "correr los notebooks con datos nuevos".

4. **[Alto impacto, RF-20] Invariante de Redis en tensión directa con RF-19.** `CLAUDE.md` lista
   "Redis sin persistir eventos crudos" como invariante que requiere justificación explícita para
   modificar. La propuesta del punto 1 es para Postgres, no Redis, así que no la viola
   directamente — pero si en algún diseño futuro se considerara pasar por Redis como paso
   intermedio, ahí sí choca de frente y necesita decisión consciente documentada.

5. **[Medio impacto, RF-20] Hot-swap de `artifacts.py`: falta confirmar si `load_artifacts()`
   construye el objeto nuevo antes de asignarlo (necesario para que la reasignación atómica sea
   segura) — no verificado línea por línea en este diagnóstico.** Chequeo barato de hacer antes
   de diseñar el mecanismo de swap.

6. **[Medio impacto, RF-21] Falta persistir métricas del lado de Fase4/5 antes de poder
   compararlas.** Hoy se calculan y se pierden (solo prints). Es un paso previo a "dónde
   guardarlas para comparar", que además requiere estructurar `variacion_metrica` (hoy texto
   libre) o crear columnas nuevas si la comparación debe ser programática, no solo legible por un
   humano.

7. **[Bajo impacto, decisión de alcance, RF-19/20/21 en conjunto] Volumen estimado (10³-10⁵
   eventos/30 días, especulativo sin telemetría real) sugiere que sí hace falta pensar retención/
   poda desde el diseño inicial de la tabla nueva** — no hay ningún mecanismo de poda hoy fuera
   del LTRIM de `scoring:{uid}:eventos`, que no aplica a esta tabla nueva.

8. **[Bajo impacto, decisión de alcance, RF-20] Scheduler: la opción de menor costo (loop
   `asyncio` en el `lifespan`, sin dependencias nuevas) es viable y coherente con la filosofía de
   simplicidad — pero es la primera tarea periódica real de la API (hoy el cierre de día es
   reactivo, sin scheduler). Introducir el primer job periódico es un cambio de superficie, aunque
   sea chico en código, y probablemente amerita decisión explícita del autor
   (`CLAUDE.md`: "Antes de habilitar... reentrenamiento automático... no hay roadmap definido").**

Ningún punto de este diagnóstico cambia el veredicto ya registrado en `estado_casos_de_uso.md`
(RF-19/20/21 fuera de esta entrega) — es insumo para cuando se decida abordarlos, no una
propuesta de hacerlo ahora.

---

## Fuentes consultadas

- `docs/general/estado_casos_de_uso.md:94-154` (veredicto vigente CU-03)
- `docs/general/requerimientos_funcionales_50porciento.md:82-90` (redacción RF-18-22)
- `docs/general/relevamiento_cu03_reentrenamiento.md` (diagnóstico previo, formato de referencia)
- `docs/general/accion1_excepcion_recurso_y_ruido_fondo.md` (evidencia empírica de tasa de eventos)
- `docs/data/arquitectura_data.md:64-66` (CLUE-LDS, real seudonimizado)
- `docs/scripts/arquitectura_scripts.md`, `docs/models/arquitectura_models.md`,
  `docs/data/diagnostico_pipeline_datos.md` (pipeline Fase1-6, trampa de nombres `models/`)
- Código: `api/app/scoring/{artifacts,schemas,config_store,routes,redis_state,history_store,main}.py`,
  `api/app/scoring/sql/{001,002,003}_*.sql`, `agent/config.py`,
  `scripts/{Fase1_analisis,Fase2_limpieza,Fase3_engineering,Fase4_forest,Fase5_autoencoders,
  Fase6_score_hibrido}.ipynb`, `scripts/run_regression_test.py`, `scripts/export_train_references.py`,
  `scripts/requirements.txt`, `api/requirements.txt`, `agent/requirements.txt`, `ml_core/requirements.txt`,
  `data/clue.json` (medido: 14.862.210.499 bytes, 50.522.931 líneas)
