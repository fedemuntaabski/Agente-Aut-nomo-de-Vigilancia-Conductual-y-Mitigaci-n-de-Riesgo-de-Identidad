# Revisión de una crítica externa sobre la partición de datos (17/10/2026)

Un revisor externo (otra IA) evaluó las particiones de entrenamiento y la estrategia de evaluación. Este documento contrasta cada punto con el repo, mide lo que faltaba medir y propone qué hacer.

Script nuevo, solo lectura (sin TensorFlow ni DB, ~10 s): `scripts/analysis/concentracion_split_lstm.py`. Artefactos: el set vigente del 02/09 (`data/processed/score_hibrido/lstm_risk_full.parquet`, `isoforest_risk_full.parquet`, `scripts/models/isoforest_test_results.parquet`, `scripts/models/lstm_threshold.pkl`).

## 1. Resumen

- La crítica es **correcta en lo metodológico**. Sobre los datos para entrenar coincidimos: no faltan, ni para IsolationForest (49.048 usuario-días, 8 variables) ni para el LSTM (111.743 secuencias para 67.375 parámetros).
- De sus seis puntos, **cuatro ya estaban resueltos y documentados** en `informe_final_modelos.md`: el benchmark con etiqueta (§4.1), el bootstrap por víctima (§4.5), el HOLDOUT usado una sola vez (§4.3) y la evaluación de ISO, LSTM e híbrido sobre las mismas víctimas (§5).
- Hay **dos puntos abiertos**, y los dos son más graves de lo que dice la crítica:
  1. **El split test del LSTM es mucho menos diverso de lo que sugiere "36 usuarios"**: 3 usuarios tienen el 50 % de las secuencias y el tamaño efectivo es de ~7 usuarios. La tasa de anomalía global (4,18 %) la deciden esos pocos usuarios.
  2. **La fuga del LSTM en el benchmark**: el LSTM vigente vio en entrenamiento a 47 de las 57 víctimas HOLDOUT y a 30 de las 62 DEV. Visto desde el split de IsolationForest, 85 de los 262 usuarios del período de test de ISO son de entrenamiento del LSTM.
- Ninguno de los dos cambia la conclusión del informe: **sin país, el LSTM está cerca del azar** (AUC 0,52-0,63). La fuga lo favorece, y aun así no detecta. Lo que sí cambia es **cómo hay que presentar las cifras del LSTM**.

## 2. Punto por punto

| # | afirmación de la crítica | veredicto | estado en el repo |
|---|---|---|---|
| 1 | El volumen de IsolationForest es adecuado | correcto | — |
| 2 | `contamination=0,02` es un umbral, no prueba que haya un 2 % de anomalías | correcto | **resuelto**: escenarios S1/S2/S3 con etiqueta conocida (informe §4.1), ROC-AUC, recall y FPR (§4.4) |
| 3 | Los usuario-días no son independientes | correcto | **resuelto**: IC 95 % por bootstrap sobre víctimas, no sobre días (§4.5) |
| 4 | El LSTM tiene secuencias suficientes, pero 36 usuarios de test limitan la generalización | correcto, y la limitación es peor | **abierto hasta hoy**. Ver §3.1-3.2: n efectivo ≈ 7 |
| 5 | Los splits distintos (ISO temporal, LSTM por usuario) dificultan evaluar el híbrido; solo 15 usuarios en común | correcto (el 15 se confirma) | **parcial**: el benchmark ya evalúa los tres modelos sobre las mismas víctimas, pero el LSTM es in-sample para buena parte de ellas (§3.3) |
| 6 | Hace falta una validación independiente (casos, escenarios sintéticos) | correcto | **resuelto**: benchmark DEV/HOLDOUT, HOLDOUT usado una vez el 08/10 (§4.3, §5) |

Hay cosas que la crítica no ve:
- **El corte temporal de ISO no es fijo**: es el p80 de las fechas. Con unos 28 usuario-días nuevos se corre (informe §7, "Fragilidad del corte temporal").
- **Train y test de ISO comparten 109 usuarios.** No es una fuga: IsolationForest es un modelo poblacional y un split temporal reproduce el despliegue real, donde los usuarios ya existían. Pero también quiere decir que **153 de los 262 usuarios de test de ISO no aparecen en su entrenamiento**: el test de ISO mezcla generalización temporal con generalización a usuarios nuevos.
- **146 de los 262 usuarios de test de ISO no tienen ninguna secuencia LSTM** (menos de 50 eventos). Para ellos, el híbrido es ISO puro. Es la misma limitación de cobertura que describe CLAUDE.md ("Salto de cobertura... chunk LSTM").

## 3. Mediciones nuevas

### 3.1 Concentración de secuencias por usuario

| split | usuarios | secuencias | top-1 | top-5 | top-10 | usuarios que juntan el 50 % | mediana por usuario | Gini | n efectivo (1/HHI) |
|---|---|---|---|---|---|---|---|---|---|
| train | 163 | 111.743 | 6,2 % | 26,9 % | 45,8 % | 12 | 49 | 0,80 | 31,9 |
| val | 35 | 20.741 | 21,6 % | 68,7 % | 88,3 % | 3 | 78 | 0,75 | 8,6 |
| test | 36 | 37.254 | 26,5 % | 70,4 % | 90,3 % | 3 | 195 | 0,77 | 7,0 |

El 70/15/15 por usuarios da 66/12/22 en secuencias, como anticipaba la crítica. Lo más importante es la columna "n efectivo": **test equivale a ~7 usuarios con el mismo peso, y val a ~9.** Un solo usuario tiene 9.885 secuencias de test (26,5 %).

### 3.2 Estabilidad entre usuarios

Umbral de anomalía = p95 del error en train = 0,1180.

| split | tasa global | tasa media por usuario | p10 / p50 / p90 por usuario | usuarios con tasa 0 |
|---|---|---|---|---|
| train | 4,32 % | 40,1 % | 1,8 / 27,3 / 100 % | 6 |
| val | 3,95 % | 36,7 % | 1,1 / 18,5 / 100 % | 1 |
| test | 4,18 % | 28,2 % | 1,5 / 11,9 / 100 % | 2 |

Sensibilidad en test, quitando a los usuarios con más secuencias:

| se quitan | usuarios | secuencias | tasa de anomalía | error medio |
|---|---|---|---|---|
| nadie | 36 | 37.254 | 4,18 % | 0,1225 |
| top-1 | 35 | 27.369 | 5,34 % | 0,1612 |
| top-3 | 33 | 16.103 | 6,79 % | 0,1057 |
| top-5 | 31 | 11.020 | 7,67 % | 0,1210 |
| top-10 | 26 | 3.621 | 13,39 % | 0,2745 |

- **IC 95 % de la tasa de test, con bootstrap por usuario**: [2,67 %; 7,20 %]. El 4,18 % que se reporta con dos decimales tiene en realidad un intervalo de casi 3:1.
- **La tasa por usuario depende del volumen**: el Spearman entre las secuencias de un usuario y su tasa de anomalía es −0,67. Los 8 usuarios con menos de 10 secuencias tienen una tasa media del 80 %, y los 12 con menos de 50, del 61,5 %.
- **Lectura**: la cifra global del LSTM describe sobre todo a los 3-5 usuarios muy activos. El modelo reconstruye bien a quien tiene mucha actividad y marca casi todo de quien tiene poca. Esto confirma, por otra vía, una limitación que ya estaba documentada: "su riesgo usuario-día está confundido con el volumen de actividad" (CLAUDE.md, "Estado final de los modelos"; informe §8).

### 3.3 Solapamiento de usuarios entre las dos particiones

| conjunto | usuarios |
|---|---|
| ISO total / train / test | 909 / 756 / 262 |
| ISO-train ∩ ISO-test | 109 |
| LSTM total (con ≥ 1 secuencia de 50) | 234 |
| ISO-test ∩ LSTM-train | **85** |
| ISO-test ∩ LSTM-val | 16 |
| ISO-test ∩ LSTM-test | **15** (confirma la crítica) |
| ISO-test sin secuencias LSTM | 146 |

Todo cálculo del híbrido sobre el período de test de ISO (por ejemplo, la FPR del 5 % de la Tabla 5.3 del informe) usa un LSTM que vio en entrenamiento a 85 de esos usuarios, en todo su período 2017-2022. En el benchmark, la fuga es de 47/57 víctimas HOLDOUT y 30/62 DEV (informe §8).

## 4. Cómo resolverlo, de menor a mayor costo

### (a) Ya hecho: citarlo en la tesis
- La unidad de evaluación es la víctima, no el día ni la secuencia: el bootstrap por víctima (§4.5) es la respuesta directa al punto 3 de la crítica.
- La evaluación es común: el benchmark puntúa ISO, LSTM e híbrido sobre las mismas víctimas y los mismos días, con un corte temporal único (2021-08-02). Eso responde al punto 5 de "evaluar sobre un conjunto común".
- La validación es independiente: los escenarios con etiqueta y el HOLDOUT, usado una sola vez, con el sha256 registrado en `data/benchmark/ampliado/manifest.json`.
- Ya existe una cifra del LSTM fuera de muestra: 32 víctimas DEV que no estaban en su entrenamiento, con entre 0,02 y 0,08 menos de AUC (informe §5, lectura 5).

### (b) Barato: solo redacción y tablas
1. Incluir las tablas de §3.1-3.2 en el capítulo de datos, junto a 163/35/36 y 111.743/20.741/37.254.
2. Reportar la tasa de test del LSTM **con su IC por usuario** ([2,7; 7,2] %), no como un número suelto.
3. En toda cifra del LSTM o del híbrido, separar **in-sample** (víctimas de LSTM-train) de **fuera de muestra**. Para el benchmark esto ya está calculado (informe §5, lectura 5; `scripts/benchmark/comparar_v1_v2.py` sabe qué víctimas son de train).
4. Aclarar que "N secuencias" no son N ejemplos independientes: los chunks de un mismo usuario están correlacionados, y el tamaño que importa es el número de usuarios, o el efectivo (~7 en test).

### (c) Medio: propuesto, no ejecutado
**Reentrenar el LSTM con las variables v1 y split temporal en el mismo corte 2021-08-02.** El experimento v2 (informe §6.4) ya hizo el split temporal, pero cambió las variables al mismo tiempo (sin país, hora de Viena, escaladores, compartición), así que su resultado no aísla el efecto del split. Un "v1-temporal" respondería una sola pregunta: ¿cuánto de la AUC del LSTM v1 es fuga?
- Costo: una corrida de Fase3 + Fase5 con el split cambiado (del orden de horas en CPU) y dos `puntuar.py` sobre DEV (~4 min cada uno). En artefactos aparte (patrón `artifacts_v2/`), **sin tocar `scripts/models/`**.
- Evaluarlo solo en DEV. **HOLDOUT ya se usó**: cualquier cifra nueva sobre HOLDOUT tiene que declararse explícitamente como no confirmatoria.
- Expectativa, según la evidencia DEV fuera de muestra: bajaría entre 0,02 y 0,08 de AUC desde un punto ya cercano al azar. No cambiaría ninguna decisión: el LSTM seguiría sin promoverse como detector de comportamiento.
- Además, el split temporal resuelve de raíz la incompatibilidad con ISO: los dos modelos tendrían el mismo corte, y el conjunto común sería todo el período de test.

### (d) Ya propuesto aparte
Fijar el corte de ISO como fecha constante, en vez de usar el p80 de las fechas (informe §7; documento S6B, A1).

## 5. Texto sugerido para la defensa

> El volumen de datos alcanza para entrenar ambos modelos; la limitación está en demostrar que funcionan. Por eso la unidad de evaluación es la víctima y no el evento: los intervalos se calculan por bootstrap sobre usuarios, y los modelos se comparan sobre un benchmark común con escenarios de ataque de etiqueta conocida y un HOLDOUT de víctimas evaluado una sola vez. El split por usuario del LSTM evita que su test propio incluya personas vistas en entrenamiento, pero tiene dos costos que reportamos: el test equivale en la práctica a unos 7 usuarios, porque tres concentran la mitad de las secuencias, y el LSTM conoce a parte de las víctimas del benchmark. Por eso sus cifras se presentan separadas entre usuarios vistos y no vistos. Incluso con esa ventaja, sin el atributo de país el LSTM queda cerca del azar, y esa es la conclusión que sostenemos.

## 6. Qué sigue abierto

- La fuga in-sample del LSTM en el benchmark y en la FPR sobre el período de test de ISO. Mitigada con la separación in-sample/fuera de muestra, no eliminada; eliminarla requiere (c).
- El tamaño efectivo del test del LSTM es de ~7 usuarios. No se arregla repartiendo de otra forma los mismos 234 usuarios: el desbalance es propio de los datos. Un split estratificado por volumen, o ponderar por usuario al reportar, solo redistribuiría el problema.
- La dependencia de la tasa de anomalía del LSTM respecto del volumen del usuario (§3.2). Ya era una limitación conocida, ahora cuantificada por usuario.
- Los 146 usuarios de test de ISO sin secuencias LSTM, que el híbrido evalúa como ISO puro.
