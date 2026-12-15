# B. El vigente (lo que corre en AWS) contra las etiquetas de la analista

Fuentes: `reports/revision_modelos/b2_vigente/`, `reports/revision_modelos/b3_b5/`, `reports/revision_modelos/b6/` y bitácora. Todas las métricas contra etiquetas son **frente al juicio de triage de la analista** (403 usuario-días de CLUE DEV; 14 `merece_revision`). *Recall* significa "días que merecían revisión y fueron alertados", no detección de ataques. Sin ponderar describe la muestra; ponderado estima la población DEV post-corte (6.132 usuario-días).

## B1. Reproducción

| control | resultado | fuente |
|---|---|---|
| Default del 11/11 (artefactos de `respaldo_vigente`, novedad al nivel, sin regla de ubicación) contra `docs/etiquetado/clave.csv` | alerta igual en **403/403**; Δ máximo de `hibrido_decay` 1,4e-14 | `scripts/revision/b1_clave_vigente.py` |
| Vigente (`scores_rev_vigente`) contra la corrida del 16/11 (`scores_t4c_final_dev`) | nivel igual en **6.132/6.132**; Δ 0 | ídem |
| Alertas del vigente en DEV post-corte | **111 de 6.132 (1,81 %)**: 105 dentro de la muestra de 403 y **6 fuera**, sin etiqueta (van en la entrega 1) | ídem |

## B2. Matriz de confusión del vigente (positivo = `merece_revision`)

| versión | TP | FP | FN | TN |
|---|---|---|---|---|
| default del 11/11 (clave original) | 11 | 152 | 3 | 237 |
| **vigente (AWS)** | **11** | **94** | **3** | **295** |
| vigente, ponderado (población) | 11 | 102,05 | 62,80 | 5.956,15 |

| métrica (vigente) | sin ponderar | IC Wilson | IC bootstrap por usuario | ponderado (IC bootstrap) |
|---|---|---|---|---|
| precision | 0,105 | 0,060–0,178 | 0,050–0,222 | 0,097 (0,042–0,200) |
| recall | 0,786 | 0,524–0,924 | 0,384–1 | 0,149 (0,025–1) |
| specificity | 0,758 | 0,713–0,798 | 0,556–0,915 | 0,983 (0,960–0,994) |
| NPV | 0,990 | 0,971–0,997 | 0,975–1 | 0,990 (0,964–1) |
| F1 | 0,185 | — | 0,091–0,351 | 0,118 (0,035–0,272) |
| accuracy | 0,759 | 0,715–0,798 | 0,571–0,908 | 0,973 (0,942–0,993) |
| MCC | 0,227 | — | — | 0,107 |
| balanced accuracy | 0,772 | — | — | 0,566 |
| FPR | 0,242 | — | — | 0,017 |

El vigente mantiene los mismos 11 TP que el default del 11/11, con 58 FP menos: las 58 alertas de novedad al nivel, todas FP. El recall ponderado (0,149) se apoya en los 3 FN de estratos sin alerta con peso alto (58,5 y 2,15); su IC va de 0,025 a 1 y no sostiene ninguna conclusión. Sin el usuario con más casos (U34): precision 0,143 y recall 0,700 (`sin_usuario_max.csv`).

## B3. Por componente (DEV post-corte; precision sobre las alertas etiquetadas)

| componente | alertas en DEV | etiquetadas | TP | FP | precision (Wilson) |
|---|---|---|---|---|---|
| piso por anomalía del IF (`anom_iso` ⇒ mínimo `alto`, score < 70) | 40 | 40 | 7 | 33 | **0,175** (0,088–0,320) |
| umbral del día (`hibrido` ≥ 70) | 60 | 58 | 4 | 54 | 0,069 (0,027–0,164) |
| arrastre del decaimiento (el día no alerta, el decaimiento sí) | 11 | 7 | 0 | 7 | 0 (0–0,354) |
| regla de ubicación | 0 post-corte (36 días antes del corte) | — | — | — | no evaluable en CLUE |
| *11/11: novedad al nivel (hoy informativa)* | *58* | *58* | *0* | *58* | *0 (0–0,062)* |

CSV: `reports/revision_modelos/b3_b5/b3_componentes.csv`.

## B4. Ranking (sobre los 403)

| score | PR-AUC sin pond. | ROC-AUC sin pond. | PR-AUC pond. | ROC-AUC pond. |
|---|---|---|---|---|
| `hibrido_decay` (el que decide) | 0,289 | 0,727 | 0,095 | 0,823 |
| `hibrido` (del día, sin decaimiento) | 0,317 | 0,876 | 0,096 | 0,785 |
| `risk_iso` (IF sin calibrar) | 0,322 | 0,885 | 0,099 | 0,791 |

Prevalencia: 0,035 sin ponderar y 0,012 ponderada. precision@K y recall@K globales sobre la muestra, ordenando por `hibrido_decay`: K=10 da 0,40 y 0,29; K=105 da 0,057 y 0,43 (`b4_precision_at_k.csv`). **El presupuesto por día (precision@k por día) no se puede medir con esta muestra**: hay muy pocos casos etiquetados por día calendario. Queda para después de la entrega 1, cuyo pooling etiqueta los días de mayor score.

## B5. Carga y concentración (DEV post-corte, 63 usuarios, 423 días calendario)

| medida | vigente | default 11/11 |
|---|---|---|
| alert rate (alertas / usuario-día) | 1,81 % (111) | 2,66 % (163) |
| p90 semanal del alert rate | 5,19 % | 4,95 % |
| usuarios con alguna alerta | 25 | 30 |
| top-5 user share | **75,7 %** | 69,9 % |
| máximo de alertas de un usuario | **61** de 111 | 56 de 163 |
| días calendario con alguna alerta | 100 | 130 |

## B6. ¿Está bien implementado?

| chequeo | resultado | fuente |
|---|---|---|
| a. Servicio en proceso (`POST /eventos`, TestClient) contra `puntuar.py` | **0 diferencias** de nivel y de score en 1.923 usuario-días de 3 usuarios | `scripts/run_regression_test.py --camino iso` |
| a'. EC2 contra local (replay de 684 eventos) | 0 diferencias de nivel; 7 scores con Δ de hasta 0,39 (empates) | A3 |
| b. `iso_calibracion.json` | se reproduce exacto (49.048 días de train; nudos 80,00 / 95,02 / 99,00) | `scripts/revision/b6_correccion.py` |
| c. Fuga temporal | `iso_train_reference` = las 49.048 `decision_function` de train (≤ 2021-08-02), Δ 0; el IF se entrena con `date <= split_date` (Fase4) | ídem |
| d. `n_distinct_countries` | 0 de 10.572 nodos internos la usan (200 árboles, `max_samples` 256, `contamination` 0,02) | ídem |
| e. UTC contra Europe/Vienna | ya medido en M4 (16/11): reentrenar con hora de Viena **empeora**; no se repite | `respaldo_informes_e75/docs/mejora_modelos/m4_ablacion_if.md` |
| f. Agregado parcial (oscilación dentro del día) | ya medido el 16/11 con el default vigente: días con algún evento ≥ alto 1,55 % contra 1,21 % al cierre, 13 transitorios; no se repite | `docs/contexto/estado_modelos.md` |
| g. Suites | API **559 passed**, agente **203 passed** | `pytest api/tests` (FAKE_REDIS) y `pytest agent/tests` |
| h. Empates en `iso_train_reference` | 1.254 de 6.132 días tienen un valor empatado con ≥ 2 referencias (1.018 con ≥ 10, máximo 241). Tomar el percentil del lado izquierdo del empate mueve `hibrido_decay` hasta 0,49 y cambia **12 niveles** (todos medio ↔ bajo, cerca de 40) y **0 alertas** | `scripts/revision/b6h_puntuar_empates.py`, `b3_b5.py` |
| i. Sesgo entre entrenamiento y servicio | `decision_function` de Fase6 = la del servicio en los 6.132 días DEV post-corte (Δ 0). En los días pre-corte de DEV el chequeo de `puntuar.py` da un Δ máximo de 3,4e-3, compatible con los 27 ids duplicados que el servicio descarta y Fase6 no | ídem; salida de `puntuar.py` |
| j. Camino sin calibrar (< 3 días de historia) | usa el percentil crudo con umbrales 40/70/90: `alto` = percentil 70 de train, así que **el 30 % de los días típicos de train quedaría ≥ alto**. Es la explicación mecánica del 10 % de FPR en frío | `b6_correccion.py` |

## Veredicto por componente

| componente | veredicto | por qué |
|---|---|---|
| Despliegue (release, artefactos, configuración viva) | **correcto** | A1 a A3: commit, artefactos y umbrales iguales; sin flags |
| Cálculo en la nube contra local | **correcto con reservas** | mismos niveles; los empates del percentil mueven hasta 0,49 puntos según la plataforma (h) |
| Agregado diario y features (servicio = pipeline) | **correcto** | i; regresión a |
| IsolationForest (entrenamiento, sin fuga, sin país) | **correcto** | c, d |
| Percentil ISO (`to_risk_percentile`) | **correcto con reservas** | no es robusto a empates (h); un rango medio los eliminaría |
| Calibración con historia | **correcto** | b |
| Camino sin calibrar (frío) | **correcto con reservas (de diseño)** | j: el umbral alto cae en el percentil 70 |
| Regla de piso por anomalía del IF | **correcto**; es el componente con mejor precision (0,175) | B3 |
| Umbral del día | **correcto**; precision 0,069 | B3 |
| Decaimiento (`vida_media_dias` = 3) | **correcto como implementación; su aporte no se sostiene con estas etiquetas** | 11 alertas por arrastre, 0 de 7 merecían revisión; sin ponderar empeora el ranking (ROC-AUC 0,727 contra 0,876), ponderado lo mejora (0,823 contra 0,785) |
| Regla de ubicación | **no evaluable en CLUE** | 0 disparos post-corte; fuera de CLUE ya se midió ruidosa (limitaciones) |
| Novedad informativa | **correcto** (retirarla del nivel) | 0 de 58 TP en el 11/11 |
| Detector en conjunto, frente a la analista | precision **0,105**, recall **0,786** (sin ponderar), F1 0,185, MCC 0,227 | B2; 14 positivos, IC anchos; 75,7 % de las alertas en 5 usuarios |
