# Evaluación controlada de detección con casos sintéticos etiquetados

*Resumen para el informe LaTeX. Rama `analysis/metricas-clasificacion`, base `a2a6f41`, 2026-10-19. Convertir con `pandoc evaluacion_controlada_latex_20261019.md -o evaluacion_controlada.tex`.*

## 1. Objetivo y alcance

Medir la capacidad de detección de IsolationForest (ISO), del autoencoder LSTM y del score híbrido sobre casos sintéticos con etiqueta de referencia conocida, mediante matriz de confusión y métricas de clasificación. Los casos sintéticos se usan **solo para evaluar**: no entran al entrenamiento ni al reentrenamiento, y no se modificó ningún artefacto de modelo, umbral ni lógica de producción. Los resultados describen la capacidad del sistema frente a los escenarios probados; no estiman la detección de amenazas reales.

## 2. Metodología

### 2.1 Escenarios

Benchmark previo (S1 a S3, con y sin país) y escenarios nuevos de esta rama (S4 a S7, solo víctimas DEV y país habitual):

| ID | Etiqueta | Construcción |
|---|---|---|
| S1 | 1 | Sustitución de cuenta (eventos de otro usuario del dataset) |
| S2 | 1 | Exfiltración inyectada (k = 2, 5, 10; S2\_archivos sin compartición) |
| S3 | 1 | Actividad fuera de horario |
| S4\_secuencia | 1 | Tipos de evento permutados dentro de cada día; horas, conteos y país intactos |
| S5\_pico\_corto | 1 | Por día activo, ráfaga de 5 veces los eventos de archivo habituales en 5 minutos o menos |
| S6\_control\_identidad | 0 | Ventana original sin modificar |
| S7\_control\_benigno | 0 | Ventana corrida +1 h con 10 % de eventos duplicados |

Los mundos S4 a S7 son deterministas: cada uno usa `Random("semilla|víctima|ventana|escenario")` y reutiliza las ventanas DEV del run `ampliado`, sin modificar el generador original (cuyo consumo de RNG protege los sha256 del HOLDOUT registrado). Se omitieron 29 mundos S4 sin tipos distintos que permutar. Mundos generados: 639.

### 2.2 Unidad de evaluación y umbrales

Unidad: usuario-día para ISO, LSTM, híbrido e híbrido con decay; chunk de 50 eventos para `lstm_seq`. **Las matrices de confusión de `lstm_seq` no son comparables con las de usuario-día** (distinto denominador). `lstm_seq` es exploratorio: en producción el LSTM por chunk no tiene umbral operativo.

| Modelo | Regla de alerta (umbral de producción, sin ajustar) |
|---|---|
| ISO | `IsolationForest.predict == -1` (contaminación 0,02) |
| LSTM | riesgo de usuario > 95 con al menos un chunk cerrado |
| Híbrido | nivel en {alto, crítico} (umbral 70 + regla de piso); $w_{iso} = 0{,}5$ |
| Híbrido + decay | igual, con decaimiento (vida media 3 días) |
| `lstm_seq` | error de reconstrucción > p95 de entrenamiento (exploratorio) |

Clase positiva = caso anómalo (etiqueta 1). Los negativos son los días originales de las mismas víctimas; los controles S6 y S7 se reportan aparte para no contar dos veces los mismos días. Precision, F1 y similares valen n/d cuando el denominador es 0. ROC-AUC y PR-AUC usan scores continuos (percentiles de ranking, no probabilidades). Los intervalos de confianza del 95 % son bootstrap por víctima (semilla base 42, un generador independiente por celda, 300 remuestreos, todos válidos).

### 2.3 Separación entrenamiento/evaluación e integridad

Los modelos se cargan desde los artefactos existentes: sin `fit`, sin notebooks `Fase*`, sin `export_clue_combinado` (una prueba lo verifica sobre el código fuente). Los datos son posteriores al corte de IsolationForest (2021-08-03). El subconjunto principal es `sin_insample_v1` (32 víctimas), que excluye a las víctimas del entrenamiento del LSTM v1; el subconjunto `todas` (62 víctimas) es optimista para el LSTM.

Antes y después del puntuado se calculó el SHA-256 de los 9 artefactos; resultado: **iguales** (`integridad_vigente.json`).

| Artefacto | SHA-256 (primeros 16) |
|---|---|
| `isolation_forest` | `8de938982e309557` |
| `lstm_autoencoder` | `d5f12c899e0eee48` |
| `scaler_isoforest` | `631698514d3fcc73` |
| `scaler_lstm` | `51b7f52e44c83b86` |
| `type_encoding` | `c88416d5d7f505fd` |
| `lstm_threshold` | `15bb00ffc4b7a4ac` |
| `config_score_hibrido` | `ddd6e60e705114a5` |
| `iso_train_reference` | `95d41f5700268a7e` |
| `lstm_user_mean_error_train_reference` | `3bab9693a0d0a32e` |

## 3. Resultados (evaluación controlada S4 a S7, solo DEV)

### 3.1 Subconjunto principal `sin_insample_v1`

| Modelo | Unidad | Escenario | TP | FP | TN | FN | Precision | Recall | F1 | Especif. | Accuracy | Bal. acc. | ROC-AUC [IC 95%] | PR-AUC |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| IsolationForest | usuario-dia | TODOS | 15 | 21 | 3572 | 639 | 0,417 | 0,023 | 0,043 | 0,994 | 0,845 | 0,509 | 0,56 [0,50; 0,61] | 0,206 |
| IsolationForest | usuario-dia | S4_secuencia | 1 | 21 | 3452 | 305 | 0,045 | 0,003 | 0,006 | 0,994 | 0,914 | 0,499 | 0,49 [0,43; 0,55] | 0,079 |
| IsolationForest | usuario-dia | S5_pico_corto | 14 | 21 | 3572 | 334 | 0,400 | 0,040 | 0,073 | 0,994 | 0,910 | 0,517 | 0,62 [0,56; 0,69] | 0,172 |
| LSTM (usuario-día) | usuario-dia | TODOS | 1 | 0 | 3593 | 653 | 1,000 | 0,002 | 0,003 | 1,000 | 0,846 | 0,501 | 0,54 [0,47; 0,60] | 0,184 |
| LSTM (usuario-día) | usuario-dia | S4_secuencia | 0 | 0 | 3473 | 306 | n/d | 0,000 | 0,000 | 1,000 | 0,919 | 0,500 | 0,53 [0,45; 0,60] | 0,106 |
| LSTM (usuario-día) | usuario-dia | S5_pico_corto | 1 | 0 | 3593 | 347 | 1,000 | 0,003 | 0,006 | 1,000 | 0,912 | 0,501 | 0,55 [0,47; 0,62] | 0,117 |
| Híbrido | usuario-dia | TODOS | 65 | 151 | 3442 | 589 | 0,301 | 0,099 | 0,149 | 0,958 | 0,826 | 0,529 | 0,57 [0,52; 0,62] | 0,196 |
| Híbrido | usuario-dia | S4_secuencia | 8 | 76 | 3397 | 298 | 0,095 | 0,026 | 0,041 | 0,978 | 0,901 | 0,502 | 0,52 [0,46; 0,57] | 0,088 |
| Híbrido | usuario-dia | S5_pico_corto | 57 | 151 | 3442 | 291 | 0,274 | 0,164 | 0,205 | 0,958 | 0,888 | 0,561 | 0,64 [0,58; 0,70] | 0,149 |
| Híbrido + decay | usuario-dia | TODOS | 46 | 121 | 3472 | 608 | 0,275 | 0,070 | 0,112 | 0,966 | 0,828 | 0,518 | 0,56 [0,51; 0,63] | 0,191 |
| Híbrido + decay | usuario-dia | S4_secuencia | 2 | 36 | 3437 | 304 | 0,053 | 0,007 | 0,012 | 0,990 | 0,910 | 0,498 | 0,51 [0,46; 0,58] | 0,086 |
| Híbrido + decay | usuario-dia | S5_pico_corto | 44 | 121 | 3472 | 304 | 0,267 | 0,126 | 0,172 | 0,966 | 0,892 | 0,546 | 0,62 [0,56; 0,69] | 0,146 |
| LSTM (chunk, exploratorio) | chunk-50-eventos | TODOS | 74 | 319 | 12288 | 1659 | 0,188 | 0,043 | 0,070 | 0,975 | 0,862 | 0,509 | 0,68 [0,57; 0,77] | 0,180 |
| LSTM (chunk, exploratorio) | chunk-50-eventos | S4_secuencia | 29 | 308 | 12238 | 806 | 0,086 | 0,035 | 0,049 | 0,975 | 0,917 | 0,505 | 0,62 [0,51; 0,76] | 0,083 |
| LSTM (chunk, exploratorio) | chunk-50-eventos | S5_pico_corto | 45 | 319 | 12288 | 853 | 0,124 | 0,050 | 0,071 | 0,975 | 0,913 | 0,512 | 0,73 [0,60; 0,81] | 0,119 |

### 3.2 Controles negativos (`sin_insample_v1`)

| Modelo | Control | FP | TN | Especificidad |
|---|---|---|---|---|
| IsolationForest | S6_control_identidad | 1 | 347 | 0,997 |
| IsolationForest | S7_control_benigno | 2 | 356 | 0,994 |
| LSTM (usuario-día) | S6_control_identidad | 0 | 348 | 1,000 |
| LSTM (usuario-día) | S7_control_benigno | 0 | 358 | 1,000 |
| Híbrido | S6_control_identidad | 26 | 322 | 0,925 |
| Híbrido | S7_control_benigno | 29 | 329 | 0,919 |
| Híbrido + decay | S6_control_identidad | 22 | 326 | 0,937 |
| Híbrido + decay | S7_control_benigno | 19 | 339 | 0,947 |

### 3.3 Subconjunto `todas` (incluye víctimas en el entrenamiento del LSTM v1)

| Modelo | Unidad | Escenario | TP | FP | TN | FN | Precision | Recall | F1 | Especif. | Accuracy | Bal. acc. | ROC-AUC [IC 95%] | PR-AUC |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| IsolationForest | usuario-dia | TODOS | 34 | 80 | 6047 | 1225 | 0,298 | 0,027 | 0,050 | 0,987 | 0,823 | 0,507 | 0,57 [0,52; 0,62] | 0,217 |
| IsolationForest | usuario-dia | S4_secuencia | 10 | 80 | 5577 | 564 | 0,111 | 0,017 | 0,030 | 0,986 | 0,897 | 0,502 | 0,50 [0,46; 0,54] | 0,093 |
| IsolationForest | usuario-dia | S5_pico_corto | 24 | 80 | 6047 | 661 | 0,231 | 0,035 | 0,061 | 0,987 | 0,891 | 0,511 | 0,64 [0,59; 0,70] | 0,167 |
| LSTM (usuario-día) | usuario-dia | TODOS | 8 | 21 | 6106 | 1251 | 0,276 | 0,006 | 0,012 | 0,997 | 0,828 | 0,501 | 0,56 [0,51; 0,60] | 0,207 |
| LSTM (usuario-día) | usuario-dia | S4_secuencia | 3 | 21 | 5636 | 571 | 0,125 | 0,005 | 0,010 | 0,996 | 0,905 | 0,501 | 0,56 [0,50; 0,60] | 0,120 |
| LSTM (usuario-día) | usuario-dia | S5_pico_corto | 5 | 21 | 6106 | 680 | 0,192 | 0,007 | 0,014 | 0,997 | 0,897 | 0,502 | 0,58 [0,52; 0,62] | 0,135 |
| Híbrido | usuario-dia | TODOS | 171 | 471 | 5656 | 1088 | 0,266 | 0,136 | 0,180 | 0,923 | 0,789 | 0,529 | 0,59 [0,55; 0,64] | 0,217 |
| Híbrido | usuario-dia | S4_secuencia | 40 | 279 | 5378 | 534 | 0,125 | 0,070 | 0,090 | 0,951 | 0,870 | 0,510 | 0,54 [0,50; 0,58] | 0,106 |
| Híbrido | usuario-dia | S5_pico_corto | 131 | 471 | 5656 | 554 | 0,218 | 0,191 | 0,204 | 0,923 | 0,850 | 0,557 | 0,66 [0,61; 0,71] | 0,163 |
| Híbrido + decay | usuario-dia | TODOS | 113 | 341 | 5786 | 1146 | 0,249 | 0,090 | 0,132 | 0,944 | 0,799 | 0,517 | 0,58 [0,53; 0,63] | 0,206 |
| Híbrido + decay | usuario-dia | S4_secuencia | 19 | 194 | 5463 | 555 | 0,089 | 0,033 | 0,048 | 0,966 | 0,880 | 0,499 | 0,54 [0,49; 0,60] | 0,103 |
| Híbrido + decay | usuario-dia | S5_pico_corto | 94 | 341 | 5786 | 591 | 0,216 | 0,137 | 0,168 | 0,944 | 0,863 | 0,541 | 0,64 [0,58; 0,70] | 0,152 |
| LSTM (chunk, exploratorio) | chunk-50-eventos | TODOS | 181 | 562 | 17121 | 2291 | 0,244 | 0,073 | 0,113 | 0,968 | 0,858 | 0,521 | 0,73 [0,63; 0,82] | 0,219 |
| LSTM (chunk, exploratorio) | chunk-50-eventos | S4_secuencia | 64 | 522 | 17053 | 1135 | 0,109 | 0,053 | 0,072 | 0,970 | 0,912 | 0,512 | 0,70 [0,58; 0,81] | 0,108 |
| LSTM (chunk, exploratorio) | chunk-50-eventos | S5_pico_corto | 117 | 562 | 17121 | 1156 | 0,172 | 0,092 | 0,120 | 0,968 | 0,909 | 0,530 | 0,76 [0,66; 0,84] | 0,143 |

### 3.4 Lectura

- Con el umbral de producción el recall es bajo para ambos escenarios nuevos y todos los modelos (híbrido 0,10; ISO 0,02; LSTM por día cercano a 0). No se ajustaron umbrales sobre estos casos.
- S4: ISO no puede verlo por construcción (ROC-AUC cercano a 0,5). A nivel chunk el AUC del LSTM es algo mayor al azar, con recall bajo; coherente con la baja sensibilidad al orden del LSTM v1.
- S5: detección débil. No se investigó si el agregado diario de ISO diluye una ráfaga de minutos.
- El híbrido es el único que alerta con frecuencia, a costa de falsos positivos (especificidad 0,92 a 0,95 en los controles).

## 4. Auditoría de consistencia

- **S6 frente a los días originales.** Las 685 filas de S6 coinciden con los días originales por (usuario, fecha): 0 duplicados, 0 huérfanos y 0 diferencias en eventos, scores ISO y LSTM, chunks acumulados, híbrido, decay, niveles y alertas. Los 26 falsos positivos del híbrido en S6 (26/348 = 7,5 %) son exactamente los del día original; en el resto de los días de las mismas víctimas la tasa es 125/3245 = 3,9 %. La hipótesis de ventanas más activas no se sostiene (mediana de eventos 68 contra 83). Pesa el agrupamiento por usuario: 16 de los 26 falsos positivos provienen de 2 de 32 víctimas; sin ellas la tasa es 3,1 % en S6 y 2,3 % en los días originales.
- **Paridad de ISO con Fase 6.** 61 284 días comparados; la diferencia máxima de `decision_function` (0,218) corresponde a **un solo día**; mediana 0, media $3{,}6 \times 10^{-6}$, 0 predicciones binarias distintas. Causa: un evento con `countryCode` nulo (el conteo con pandas lo ignora, el acumulador lo cuenta aparte de `unknown`); día anterior al corte, fuera de la evaluación.
- **Reproducibilidad.** Una segunda corrida del puntuado produjo scores y errores por chunk idénticos; `clasificacion.py` con la misma semilla produce un `confusion_vigente.csv` idéntico byte a byte.
- **HOLDOUT intacto.** Los hashes de `ampliado/` y de los usos registrados del HOLDOUT no cambiaron; los scores del run controlado no contienen víctimas HOLDOUT.
- 18 pruebas automatizadas aprobadas (métricas contra cálculo manual, denominadores cero, empates, bootstrap, regresión S6, paridad ISO, cardinalidad, aislamiento del entrenamiento).

## 5. HOLDOUT (evaluación final del sistema en producción)

El HOLDOUT (57 víctimas con escenarios) se usó **una única vez** el 08/10/2026 (commit `82c298c`, registro y sha256 en `manifest.json["holdout_usos"]`) para evaluar el sistema vigente a día cerrado, con los mismos umbrales de producción. **Esta rama no volvió a usarlo ni lo modificó**; los escenarios S4 a S7 solo existen para DEV. ISO se entrenó con split temporal (resultados limpios); el LSTM v1 es in-sample para 47 de las 57 víctimas (cifras optimistas para el LSTM).

### 5.1 Detección por escenario (HOLDOUT, 57 víctimas; IC 95 % bootstrap por víctima)

| Escenario | País | ISO ROC-AUC | LSTM ROC-AUC | Híbrido ROC-AUC [IC 95%] | Híbrido recall ≥ alto | Híbrido FPR ≥ alto |
|---|---|---|---|---|---|---|
| S1\_disimil | sin\_pais | 0,62 [0,52; 0,70] | 0,62 [0,56; 0,67] | 0,71 [0,65; 0,76] | 0,22 [0,13; 0,32] | 0,05 [0,02; 0,10] |
| S1\_disimil | con\_pais | 0,62 [0,53; 0,70] | 0,64 [0,59; 0,70] | 0,73 [0,68; 0,78] | 0,24 [0,17; 0,33] | 0,05 [0,02; 0,10] |
| S1\_similar | sin\_pais | 0,46 [0,37; 0,55] | 0,56 [0,51; 0,61] | 0,56 [0,48; 0,62] | 0,15 [0,09; 0,22] | 0,05 [0,02; 0,10] |
| S1\_similar | con\_pais | 0,46 [0,37; 0,54] | 0,61 [0,55; 0,66] | 0,59 [0,52; 0,66] | 0,17 [0,11; 0,25] | 0,05 [0,02; 0,10] |
| S2\_k2 | sin\_pais | 0,76 [0,70; 0,82] | 0,57 [0,53; 0,61] | 0,80 [0,76; 0,84] | 0,28 [0,19; 0,37] | 0,05 [0,02; 0,10] |
| S2\_k2 | con\_pais | 1,00 [0,99; 1,00] | 0,66 [0,62; 0,71] | 0,95 [0,93; 0,97] | 0,96 [0,92; 0,99] | 0,05 [0,02; 0,10] |
| S2\_k5 | sin\_pais | 0,85 [0,80; 0,91] | 0,61 [0,57; 0,65] | 0,86 [0,82; 0,89] | 0,37 [0,26; 0,49] | 0,05 [0,02; 0,10] |
| S2\_k5 | con\_pais | 1,00 [1,00; 1,00] | 0,72 [0,69; 0,76] | 0,96 [0,94; 0,98] | 1,00 [0,99; 1,00] | 0,05 [0,02; 0,10] |
| S2\_k10 | sin\_pais | 0,88 [0,82; 0,93] | 0,62 [0,58; 0,66] | 0,87 [0,83; 0,91] | 0,41 [0,30; 0,53] | 0,05 [0,02; 0,10] |
| S2\_k10 | con\_pais | 1,00 [1,00; 1,00] | 0,76 [0,72; 0,81] | 0,96 [0,94; 0,98] | 1,00 [0,99; 1,00] | 0,05 [0,02; 0,10] |
| S2\_archivos\_k2 | sin\_pais | 0,50 [0,46; 0,55] | 0,57 [0,53; 0,61] | 0,58 [0,54; 0,62] | 0,09 [0,05; 0,13] | 0,05 [0,02; 0,10] |
| S2\_archivos\_k2 | con\_pais | 1,00 [0,99; 1,00] | 0,66 [0,62; 0,71] | 0,95 [0,93; 0,97] | 0,85 [0,77; 0,93] | 0,05 [0,02; 0,10] |
| S2\_archivos\_k5 | sin\_pais | 0,54 [0,50; 0,60] | 0,61 [0,57; 0,65] | 0,64 [0,61; 0,68] | 0,12 [0,07; 0,19] | 0,05 [0,02; 0,10] |
| S2\_archivos\_k5 | con\_pais | 1,00 [0,99; 1,00] | 0,72 [0,69; 0,77] | 0,96 [0,94; 0,97] | 0,88 [0,80; 0,95] | 0,05 [0,02; 0,10] |
| S2\_archivos\_k10 | sin\_pais | 0,59 [0,53; 0,65] | 0,63 [0,59; 0,67] | 0,68 [0,64; 0,73] | 0,15 [0,08; 0,23] | 0,05 [0,02; 0,10] |
| S2\_archivos\_k10 | con\_pais | 1,00 [0,99; 1,00] | 0,76 [0,72; 0,81] | 0,96 [0,94; 0,98] | 0,93 [0,87; 0,97] | 0,05 [0,02; 0,10] |
| S3 | sin\_pais | 0,90 [0,85; 0,95] | 0,56 [0,51; 0,60] | 0,88 [0,85; 0,91] | 0,41 [0,29; 0,56] | 0,05 [0,02; 0,10] |
| S3 | con\_pais | 0,90 [0,85; 0,95] | 0,59 [0,55; 0,63] | 0,89 [0,86; 0,92] | 0,44 [0,31; 0,58] | 0,05 [0,02; 0,10] |

### 5.2 Carga de alertas sobre días limpios

| Base | Modelo | Usuario-días | Usuarios | Nivel ≥ alto | Nivel crítico |
|---|---|---|---|---|---|
| negativos\_HOLDOUT | iso | 5894 | 57 | 0,31 [0,19; 0,44] | 0,05 [0,02; 0,09] |
| negativos\_HOLDOUT | lstm | 5894 | 57 | 0,08 [0,03; 0,14] | 0,03 [0,01; 0,07] |
| negativos\_HOLDOUT | hibrido | 5894 | 57 | 0,05 [0,02; 0,10] | 0,00 [0,00; 0,01] |
| negativos\_HOLDOUT | hibrido\_decay | 5894 | 57 | 0,04 [0,02; 0,09] | 0,00 [0,00; 0,00] |
| poblacion\_test | iso | 12236 | 262 | 0,26 [0,20; 0,34] | 0,04 [0,02; 0,07] |
| poblacion\_test | lstm | 12236 | 262 | 0,09 [0,05; 0,14] | 0,02 [0,01; 0,04] |
| poblacion\_test | hibrido | 12236 | 262 | 0,07 [0,04; 0,10] | 0,00 [0,00; 0,01] |
| poblacion\_test | hibrido\_decay | 12236 | 262 | 0,05 [0,03; 0,09] | 0,00 [0,00; 0,00] |

### 5.3 Lectura

- Sin país, el híbrido alcanza ROC-AUC 0,80 a 0,87 en S2 con k = 2 a 10 y 0,88 en S3; en la toma de cuenta (S1) 0,56 a 0,71. Con país inyectado (S2) llega a 0,95 a 0,96, porque el país actúa como interruptor de ubicación en ISO y LSTM v1.
- ISO sostiene volumen y horario (S3 0,90; S2 sin país 0,76 a 0,88) y está cerca del azar en S1. El híbrido con decay ordena peor que el híbrido sin decay en S2 y S3.
- El recall con nivel ≥ alto sin país es bajo (0,28 a 0,41 en S2 con compartición, 0,41 en S3), con falsos positivos de 0,05 en negativos HOLDOUT y nivel crítico en 0,00.

## 6. Limitaciones

- Detectar sintéticos no demuestra detectar anomalías reales desconocidas.
- Brecha de dominio: los modelos se entrenaron con CLUE-LDS (colaboración en la nube), no con telemetría del agente.
- El país domina ISO y LSTM v1; los escenarios nuevos se evalúan sin país a propósito.
- Evaluación a día cerrado, distinta del agregado parcial online; no se reproduce la línea base personal.
- Los datos solo traen país: no hay IP ni recurso/archivo inusual representables (solo tipos `file_*`).
- Pocos usuarios (32 víctimas) y ventanas agrupadas por víctima: los intervalos son anchos y su cobertura es incierta.
- Un chunk de `lstm_seq` es positivo si contiene al menos un evento modificado (en S5 incluye chunks mayormente benignos).
- S7 usa un corrimiento fijo de +1 h (no ±1 h) para no mover eventos antes del inicio de la ventana.

## 7. Reproducción

Requiere insumos locales no versionados (`data/processed/clean_*`, `data/benchmark/ampliado/`).

```
python scripts/benchmark/generar_controlados.py
python scripts/benchmark/puntuar.py --run controlado --tag vigente
python scripts/benchmark/clasificacion.py --run controlado
SUPABASE_DB_URL= python -m pytest api/tests/test_clasificacion_benchmark.py
```

Fuentes de los números: `data/benchmark/controlado/confusion_vigente.csv`, `integridad_vigente.json`, `manifest.json`; `data/benchmark/ampliado/metricas_v1_holdout.csv`, `carga_alertas_v1_holdout.csv`, `manifest.json`; informe completo en `docs/analysis/evaluacion_controlada_sintetica_20261019.md` y `docs/analysis/informe_final_modelos.md`.
