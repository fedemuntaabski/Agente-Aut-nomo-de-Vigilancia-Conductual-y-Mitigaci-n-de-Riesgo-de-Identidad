# Estado de los modelos y métricas

Ante cualquier duda, el código es la fuente de verdad. Solo se usan datos reales: los escenarios construidos (S1–S7) y sus generadores se retiraron, y LANL 2015 se descartó como evidencia (una sola intrusión simulada, casi toda desde un host; Larroche 2026). Sin datos propios con ataques no hay recall medible: se miden FPR, carga, oscilación y cobertura.

## Camino por defecto

**IsolationForest sin país + regla de ubicación + novedad de recurso informativa + puerta de línea base propia (D1) + detector de exposición (3d)**, sin Markov ni LSTM (`SCORING_TERCER_MODELO` vacío o `iso`). Cambió el 16/11 y el 07/12 (D1, D5, 3b y 3d; release `20261207-160450-5148463`, `docs/implementacion_20261208/`).

- **IsolationForest** sobre el agregado usuario-día (8 columnas, 7 efectivas: `n_distinct_countries` fue constante en train y ningún árbol la usa; la explicación la omite. Columnas: `n_events`, `n_distinct_types`, `n_distinct_countries`, `n_file_events`, `n_login_events`, `avg_hour`, `off_hours_ratio`, `type_entropy`; ver `api/app/scoring/features.py`). Con ≥ 3 días de historia en los últimos 90 el riesgo se calibra con `models/score_hibrido/iso_calibracion.json` (cuantiles 0,80/0,95/0,99 en días reales de train, `scripts/export_iso_calibracion.py`); sin esa historia se usa ISO sin calibrar.
- **Regla de ubicación** (`ubicacion_service.py`): un país conocido que el usuario no usó en 90 días (con ≥ 3 días de historia, o con otro país conocido en la ventana) fija el nivel mínimo `SCORING_PAIS_NUEVO_NIVEL` (default `critico`; `0` la apaga) por el resto del día, con explicación y motivo.
- **Novedad de recurso** (`novedad_service.py`): recursos (destino, proceso, carpeta) que el usuario no tocó en 90 días, con ≥ 3 días de historia. Por defecto es informativa: va a la explicación y no cambia ni el score ni el nivel. Con `SCORING_DETECTOR_NOVEDAD=nivel` vuelve el comportamiento anterior: si el conteo del día supera el cuantil móvil poblacional (FPR 0,05, 30 días, mínimo 50 muestras), cuenta para `regla_piso`.
- **Decaimiento exponencial** con `vida_media_dias = 3` y umbrales 40/70/90 (`models/score_hibrido/config_score_hibrido.json`).
- **Puerta de línea base propia (D1, desde el 07/12)**: un nivel alto o crítico baja a `medio` si el día no supera 2 × el p90 propio (últimos 30 días activos) en eventos ni en ningún grupo de operación (lecturas, escrituras, borrados, compartición, admin, `login_failed`) ni es récord en alguno, con ≥ 5 días de historia. Va antes de la regla de ubicación y del detector de exposición, que conservan su piso. Parámetros en `config_score_hibrido.json` (`puerta_linea_base`); `SCORING_PUERTA_LINEA_BASE=0` la apaga. Lógica en `_score_common.py`, compartida con `puntuar.py`.
- **Percentil ISO con rango medio (D5, desde el 07/12)**: `to_risk_percentile` toma el medio del bloque de empates (tolerancia 1e-9).
- **Exposición de contenido existente hacia un destino externo nuevo (3d, desde el 07/12)** (`exposicion_service.py`): en un mismo día, contenido que ya existía expuesto a un destino externo no usado en 90 días fija el nivel mínimo `alto` con explicación y motivo. CLUE: link público con escritura sobre una ruta con historia; host: conexión a una IP global con un archivo de `DEMO_ROOT` de días anteriores abierto por el mismo proceso (`params.archivos_abiertos` del agente). `SCORING_DETECTOR_EXPOSICION=0` lo apaga.
- **Cuentas de servicio declaradas (3b, desde el 07/12)**: `PUT /config/cuentas_servicio` (admin, auditado) saca del agregado del IF los eventos de `(uid, tipo)` declarados. Lista vacía por defecto; sin editor en el frontend.
- Variantes de calibración medidas y apagadas: `SCORING_CALIBRACION_SIEMPRE`, `SCORING_DECAY_SIN_DILUIR` (`docs/implementacion_20261208/05_3c.md`).

Caminos alternativos (mismo código, misma API):

- `SCORING_TERCER_MODELO=markov`: suma un perfil de Markov por usuario (orden 2 con backoff, símbolo = tipo de evento × franja de 6 h en hora local, ventana de 90 días, mínimo 3 días). El score del día es el máximo calibrado de ISO y Markov. Requiere `models/score_hibrido/markov_reference.json` (`scripts/export_markov_reference.py`). El perfil se congela solo por anomalía de ISO.
- `SCORING_TERCER_MODELO=lstm`: versión 1 exacta, IsolationForest + autoencoder LSTM sobre secuencias de 50 eventos, combinados con `w_iso = 0,5`. Solo este camino importa TensorFlow.

## Métricas vigentes (CLUE-LDS, días reales)

Partición: usuarios DEV (63) y HOLDOUT (60), corte temporal fijo `2021-08-02` (`scripts/benchmark/generar_split.py`).

| medida | valor |
|---|---|
| FPR ≥ alto, CLUE DEV / p90 semanal | **1,06 % / 2,13 %** (07/12, D1 + D5 + 3d; 16/11: 1,81 % / 5,19 %; hasta el 15/11, con novedad al nivel e IF con país: 2,66 % / 4,95 %; con Markov + novedad: 5,37 % / 8,08 %; v1: 5,59 % / 10,09 %) |
| FPR ≥ alto, HOLDOUT / p90 semanal (default del 16/11, una corrida) | **1,05 % / 2,48 %**; crítico 0,03 % |
| Días con algún evento ≥ alto / al cierre del día, 51 usuarios DEV | **1,55 % / 1,21 %**, 13 transitorios (16/11; default anterior, 31/10: 2,66 % / 1,29 %, 53; con Markov: 14,04 % / 4,95 %) |
| Arranque en frío (FPR ≥ alto, primeros 3 días, 130 usuarios sin HOLDOUT) | **10,00 %** (IC 6,0–14,1; 16/11 y 07/12 con D1 + 3d; antes 11,43 %) |
| IF en el test de Fase 4 / IF sin calibrar como único detector en DEV | 0,83 % de anomalías (101 de 12.236) / FPR ≥ alto de 16,59 % (16/11; con país: 0,81 % / 15,17 %) |
| Evidencia externa real (no decide) | Regla de ubicación: dispara en el 1,82 % de los usuario-días en IAM-UEBA y no concuerda con la marca de Google en HEIAuthRisk (lift 0,96) (`docs/data/`) |
| Gate RF-21, candidato reentrenado contra vigente | 2,95 % contra 2,66 %: promueve (16/11). Con el default del 07/12, vigente contra vigente: 1,06 % contra 1,06 %, promueve (`docs/implementacion_20261208/08_reentrenamiento.md`) |
| Exposición (3d) en LANL 2017 | no puede dispararse (WLS no trae archivos ni conexiones salientes); cota del componente "destino nuevo": 9,02 % de usuario-días |
| HOLDOUT (usado una sola vez, v1) | FPR ≥ alto 4 % en negativos, 5 % en la población de test; crítico ~0 % |
| ISO de CLUE aplicado a telemetría de host (LANL 2017) contra un ISO de host | **53,66 % contra 4,13 %**, Spearman −0,15 (ver limitaciones) |

### Etiquetado de CLUE DEV, revisado por la analista (07/12)

Juicio de triage ("¿un analista abriría el caso?") sobre 403 usuario-días: las 163 alertas del default del 11/11 y 240 días sin alerta muestreados con peso. La analista revisó los 403: confirmó 389 y corrigió 14 (4 cambios de veredicto). Quedan **14 `merece_revision`**. Acuerdo entre la propuesta y la analista: kappa 0,870 (IC 0,745 a 0,996), con efecto de ancla porque vio la propuesta. Etiquetas congeladas en `reports/matriz_confusion/etiquetas_finales.csv` (sha256 `cbb8e5cc…`). No es verdad de ataque: *recall* es "días que merecían revisión y fueron alertados". Detalle en `docs/revision_modelos_20261207/`.

| métrica (frente al juicio de la analista; sin ponderar, IC Wilson) | default vigente (AWS, release a8d2365) | default del 11/11 |
|---|---|---|
| TP / FP / FN / TN | 11 / 94 / 3 / 295 | 11 / 152 / 3 / 237 |
| precision | **0,105** (0,060 a 0,178) | 0,067 (0,038 a 0,117) |
| recall | **0,786** (0,524 a 0,924) | 0,786 |
| specificity | 0,758 | 0,609 |
| F1 / MCC | 0,185 / 0,227 | 0,124 / 0,147 |
| ponderado (población DEV): precision / recall | 0,097 / 0,149 (IC 0,025 a 1) | 0,067 / 0,149 |
| precision por componente del vigente | piso por anomalía del IF 0,175 (7/40); umbral del día 0,069 (4/58); arrastre del decaimiento 0 (0/7) | novedad al nivel 0 (0/58) |

**Segunda ronda (07/12, a ciegas, sin propuesta):** 600 casos en dos entregas (alertas sin etiqueta, pooling por score, aleatorio estratificado y 40 repetidos de la primera ronda). Trajo **6 positivos nuevos**, ninguno alertado por el vigente; 5 son compartición pública con edición sobre contenido existente. Las 6 alertas del vigente sin etiqueta previa fueron FP. Acuerdo de la analista consigo misma en los 40 repetidos (ciega contra con propuesta): kappa 0,890 (IC 0,742 a 1), acuerdo positivo 0,929. Etiquetas congeladas en `reports/revision_modelos/f/etiquetas_e1.csv` y `etiquetas_e2.csv`.

| métrica, dos rondas (962 casos, 20 positivos; `scripts/revision/g_consolidar.py`, `scripts/implementacion/evaluar_variante.py`) | vigente hasta el 07/12 | D1 + D5 | **default del 07/12: D1 + D5 + 3d** ⚠ |
|---|---|---|---|
| TP / FP / FN | 11 / 100 / 9 | 11 / 48 / 9 | **13 / 50 / 7** |
| precision | 0,099 (Wilson 0,056 a 0,169) | 0,186 (0,107 a 0,304) | **0,206** |
| recall | 0,550 (0,342 a 0,742) | 0,550 | **0,650** |
| F1 / MCC | 0,168 / 0,198 | 0,279 / 0,297 | 0,313 / 0,344 |
| recall ponderado (6.132 días DEV) | 0,211 (0,035 a 0,833) | 0,211 | **0,250** |
| solo ronda 2: TP / FP / FN | 0 / 6 / 6 | 0 / 1 / 6 | 2 / 3 / 4 |

⚠ El aporte de 3d es parcialmente circular: el protocolo de etiquetado usa la compartición pública con edición sobre contenido existente (`docs/implementacion_20261208/06_3d.md`).

El recall de 0,786 de la primera ronda estaba inflado por su diseño (casi todos los positivos eran alertas). El recall ponderado depende de un solo positivo aleatorio: no está medido con precisión útil. Detalle: `docs/mejora_matriz_20261207/`.


### Tercera ronda y unión R1 + R2 + R3 (07/12) y análisis del 08/12

Ronda 3 a ciegas (227 casos: censo de los 77 días con link público sin etiqueta y 150 aleatorios en scores bajos): **2 positivos nuevos**, los dos de U37 y ninguno alertado; **0 de 150** en el aleatorio (Wilson sup. 2,5 %). Unión: 1.190 casos, **22 positivos**, 61 usuarios (`reports/evaluacion_comparticion/etiquetas_unidas_r3.csv`; `docs/evaluacion_comparticion_20261209/07_ronda3.md`).

| métrica del default (D1 + D5 + 3d) con la unión | valor |
|---|---|
| TP / FP / FN | **13 / 52 / 9** (65 alertas, todas etiquetadas) |
| precision | **0,200** (Wilson 0,12 a 0,31) |
| recall / recall ponderado | **0,591** / 0,591 (bootstrap por usuario 0,26 a 0,83) |
| specificity / F1 / MCC | 0,955 / 0,299 / 0,324 |
| ROC-AUC de `risk_iso` / del score final | 0,856 / 0,710 |
| sin casos de compartición (08/12) | precision 0,154, recall 0,800 (8 de 10) |
| dejando afuera un usuario (08/12) | recall de 0,50 (sin U34) a 0,68 (sin U37) |
| precision por motivo de alerta (08/12) | crítico por score 4/5 · piso `anom_iso` 7/37 · exposición 2/6 · **alto por score 70–90: 0/17** · país nuevo: 0 alertas en DEV |
| precision con presupuesto (08/12) | primeras 25 por `risk_iso`: 0,32; por score final: 0,16 |

Medidos y **no** adoptados (flags apagados o sin implementar): cola por `risk_iso` (ítem 5), D1b' (6), umbral de arranque propio (7), crítico con dos señales (10), regla U37 (pasa sus criterios, pero es casi tautológica y no hay datos donde validarla). Detalle en `docs/evaluacion_comparticion_20261209/` (`04` a `07` y `12`). La **ronda 4** se analizó el 08/12 (ver abajo).

**Ronda 4 (08/12, `13_ronda4.md`)**: 1.000 días sin etiquetar (censo de medio, top 300 de `risk_iso` en bajo y aleatorio con pesos). Origen confirmado por el autor. El control de calidad contra las fichas **no pasó** con el criterio aplicado primero (Q3 79,7 % < 80 %), así que la ronda **se informa por separado y no entra en la unión: las métricas oficiales siguen siendo las de R1–R3**. Resultado: **1 positivo** (en medio, `permisos_admin`, score 41,7). Unión R1–R4: 2.190 casos y **23 positivos**. Ponderación W4: los días etiquetados se representan a sí mismos y R4 representa los 4.942 sin etiquetar.

| métrica (default, unión R1–R4, W4; **solo sensibilidad**) | valor |
|---|---|
| TP · FP · FN | 13 · 52 · 10 |
| precision | 0,200 |
| recall ponderado | 0,565 (bootstrap 0,24–0,81) |
| specificity ponderada | 0,991 |
| F1 · MCC | 0,295 · 0,332 |
| prevalencia en los días sin etiquetar | 0,02 % |
| ROC-AUC de `risk_iso` / del score final | 0,874 / **0,882** (con R1–R3 sin ponderar: 0,817 / 0,712) |

En la sensibilidad con todo DEV representado, `risk_iso` deja de ordenar mejor que el score final. Lo que no depende de la unión: la cola de los 300 días bajos con `risk_iso` más alto da 0 positivos en R4.

**Precision del default, variante A1 (09/12, `docs/evaluacion_comparticion_20261209/15_precision.md`, preregistrada)**: bajar a medio los días en alto solo por score (70–90, sin `anom_iso`, exposición, país nuevo ni D1). Son 8 de las 17 alertas "alto por score" (las otras 9 también tienen `anom_iso`), todas FP. Resultado con R1–R3: TP 13 · FP 44 · FN 9, **precision 0,228** (default 0,200), recall igual (0,591), 57 alertas y 18 usuarios alertados (default 65 y 24). Criterios: 0 TP perdidos (pasa), precision ≥ 0,25 (**no pasa**), demos y regresión sin validar porque no se implementó. **No se implementó y el default no cambia.** ⚠ La cifra es optimista: se decidió en los mismos datos donde se vio el 0/17. La lectura laxa (las 17, incluso con `anom_iso`) daría 0,271, pero es posterior al resultado y no decide.

**Ronda 5 (10/12, `docs/evaluacion_comparticion_20261209/19_ronda5.md`, preregistrada en `16_censo_identidad.md`)**: censo de los 61 días de usuarios DEV con operaciones de identidad o permisos (todos anteriores al corte), etiquetado por la analista. Control de calidad Q1–Q4: pasa (Q3 86,9 %). **8 positivos de 61, precision 0,131** (Wilson 0,068–0,238); identidad 3/8, solo `permission_changed` 5/53 (4 de esos 5 son compartición: sacar la contraseña del link o link editable sobre ≥ 100 rutas). No llega al 0,20 preregistrado: **la regla de identidad no se diseña y la línea se cierra como límite**. Se informa por separado: las cifras oficiales siguen siendo las de R1–R3 (los días del censo no tienen score de producción). El recall del default en esta categoría no es medible.

**Segundo analista sobre R1 (14/12, `docs/evaluacion_comparticion_20261209/22_segundo_analista.md`)**: revisó 100 de los 403 casos de la ronda 1. Kappa contra la analista 0,389 (26 positivos contra 14). En 12 de sus 16 positivos nuevos la categoría es `automatizacion` habitual, que el protocolo (A2) excluye. Con sus veredictos, precision 0,200 (sin cambio) y recall 0,382. **Las cifras oficiales siguen siendo las de la analista**; queda como limitación de acuerdo entre analistas.

### Funcionamiento

| medida | valor |
|---|---|
| Latencia `POST /eventos`, local (RNF-01) | p95 13,90 ms (07/12, default nuevo; 16/11: 13,51 ms) |
| Latencia `POST /eventos`, nube (EC2 + Upstash + Supabase) | p95 **2.770 ms**, p50 2.030 ms (08/12, release `20261208-144234-7879c08`: config en cache, 10 viajes a Redis y eventos crudos escritos en un hilo aparte, 0 perdidos). Antes: 3.513 (misma sesión), 3.671 (07/12), 3.110 (16/11). El RTT de `GET /health` es ~1,3 s |
| Demo de punta a punta en la nube | 08/12, release `20261208-144234-7879c08`: crítico a 33,8 s y confirmado a 44,3 s (con `821991d`: 30,1 y 35,3 s). 07/12, release `20261207-160450-5148463`: crítico a 31,5 s del ataque y `terminar_y_denegar` confirmado a 42,7 s (16/11: 33,8–40,3 s y 46,3–49,1 s, 3 de 3 ensayos) |
| Paridad EC2 contra local (replay A3 en proceso) | 0 niveles distintos y Δ score 0,0 en 689 eventos (07/12 y 08/12; antes Δ hasta 0,387 por empates del percentil) |
| Ruido de procesos del agente con actividad de consola | 319 → 17 señales en 150 s con la coalescencia de consola (08/12, `docs/evaluacion_comparticion_20261209/10_ruido_procesos.md`) |
| Reentrenamiento automático (RF-20/21) en sandbox | 2 h 30 de punta a punta (pipeline 1 h 57, gate 32 min) |
| Tests | ver `testing.md` |

## Evidencia que sostuvo los cambios de modelo

| detector (CLUE DEV) | FPR ≥ alto solo | % de alertas en el top 5 de usuarios | Spearman con la secuencia permutada | decisión |
|---|---|---|---|---|
| ISO | 15,17 % | 59,9 % | no aplica | mantener |
| LSTM | 10,01 % | 68,2 % | 0,989 | retirar del default |
| Markov | 3,10 % | 27,4 % | 0,30 (CLUE), 0,00 (LANL 2017) | fuera del default por costo y sin evidencia de detección |
| Novedad de recurso | — | — | no aplica | en el default |

- El LSTM concentra el 95,4 % de la varianza de su riesgo entre usuarios y su cambio diario mediano es 0: marca a la persona, no al día. Sin la variable de país queda cerca del azar (ROC-AUC 0,52–0,63).
- El piso de Markov explicaba la oscilación (177 de 189 días transitorios); sacarlo del default bajó los días con algún evento ≥ alto de 14,04 % a 2,66 %.
- GUIDE_Test (otro producto) confirma que acumular detectores distintos por cuenta ordena mejor los incidentes: PR-AUC 0,493 contra 0,239. Implementado como `SCORING_COLA_CUENTA` (apagado).

## Gate de promoción (RF-21)

Tras un reentrenamiento exitoso, `metricas_service.comparar_y_promover()` puntúa candidato y vigente con `scripts/benchmark/puntuar.py` sobre los días reales post-corte de los usuarios DEV (HOLDOUT nunca entra). Promueve si la FPR ≥ alto y su p90 semanal del candidato son ≤ los del vigente + 0,01. Fail-safe si falta `data/benchmark/ampliado/manifest.json`, si el corte no es `2021-08-02` o si falla el puntuado. Si promueve, `reload_artifacts()` hace el hot-swap en la API viva. Registro en `metricas_modelo` (migración `010`).

## Limitaciones de los modelos

- **Brecha de dominio**: los modelos se entrenaron con logs de colaboración en la nube (CLUE-LDS); el agente traduce telemetría de host a ese vocabulario con otra semántica. Ninguna métrica del benchmark se transfiere al agente sin más.
- **País dentro de v1**: `n_distinct_countries` (ISO) y `country_changed` (LSTM) funcionan como interruptor de ubicación.
- **Agregado parcial**: online, ISO evalúa el agregado parcial del día en cada evento, un régimen distinto del de entrenamiento.
- **Zona horaria**: las horas se calculan en UTC; CLUE es Viena y el agente corre en Argentina.
- **Sin recall medible** en datos del dominio: ver la introducción.
