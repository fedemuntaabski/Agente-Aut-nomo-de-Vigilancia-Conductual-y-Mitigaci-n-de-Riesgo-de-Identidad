# Evaluación de modelos: veredicto del quinto `/goal` (R1-R7, 30/10)

Plan `47_`, protocolo `11e_` (commit `aec8e85`, antes de medir), con enmiendas 1 y 2. Salidas en `data/sandbox/20261030/g5/`. **Lo medido en LANL 2015 DEV y LANL 2017 días 1-30 es exploratorio**: DEV ya se había mirado y no queda conjunto de confirmación. Sin datos construidos. Cifras [V] salvo marca. Los veredictos son recomendaciones: decide el autor.

## 0. Veredicto

| detector | recomendación | evidencia | qué no se pudo saber |
|---|---|---|---|
| **ISO** | **mantener** | sin país y con variables de producción sigue sobre el azar en ataque real: ROC-AUC 0,777 [0,727; 0,823] y 0,763 [0,662; 0,843]; igual que el ISO por tasa. Quitar país no cambia ningún día | recall real con este mapeo fuera de autenticación; si el dominio del agente se comporta igual |
| **LSTM** | **retirar del default** (se confirma la hipótesis, con la salvedad de §1) | marca a la persona, no al día: 95,4 % de la varianza entre usuarios, cambio mediano día a día 0,0; sin medición de ataques | si sus 423 alertas exclusivas valen algo: requiere R6 |
| **Markov** | **mantener; no degradar por R2**. Sin evidencia de que detecte | su puntaje depende del orden (Spearman 0,30 y 0,00, muy lejos de 0,95) y sus alertas son las menos concentradas (27 % en 5 usuarios) | si detecta algo: 0 TP en LANL 2015, y en CLUE hace falta R6 |
| **Novedad de destino** | **mantener; recomendar prenderla para host, con tope** | FPR 2,40 % [2,30; 2,50] en LANL 2017 días 1-30, bajo el 5 %; es la mejor señal contra ataques reales | no actúa en CLUE; no medida en el agente |

Resultado nuevo más relevante, fuera de las hipótesis: **la FPR del usuario-día subestima lo que ejecuta el agente** (§5.1): 6,21 % al cierre del día contra 14,63 % de días que tocan ≥ alto en algún evento.

## 1. R1. Ablación en días reales de CLUE DEV
Fuente `r1.json`. 6.132 usuario-días, 63 usuarios. **Corrección previa**: `scores_h5_markov_vigente.parquet`, que indicaba `47_`, es la corrida anterior al arreglo del congelamiento (11,29 %); se regeneró (`scores_g5_markov.parquet`, enmienda 2). Control: FPR 4,47 % contra 4,48 % publicado (`43_`; un día de diferencia, 274 contra 275, por empezar en otra fuente) y p90 7,26 % exacto. Sin etiquetas: **toda alerta cuenta como falso positivo; esto no dice cuál detecta mejor**.

| variante | FPR ≥ alto | p90 semanal | alertas | usuarios con alerta | % en top 5 usuarios | Spearman log-volumen |
|---|---|---|---|---|---|---|
| ISO solo | 15,17 % | 24,53 % | 930 | 45 | 59,9 % | 0,29 |
| LSTM solo | 10,01 % | 17,48 % | 614 | 19 | 68,2 % | −0,24 |
| Markov solo | 3,10 % | 5,79 % | 190 | 51 | 27,4 % | −0,10 |
| ISO + LSTM (v1) | 5,59 % | 10,09 % | 343 | 38 | 67,1 % | −0,08 |
| ISO + Markov (producción local) | 4,47 % | 7,26 % | 274 | 56 | 38,0 % | 0,00 |

Los "solo" no son comparables entre sí en magnitud: ISO y LSTM no están calibrados para operar solos, y el Markov usa los nudos de calibración. Sirven para ver solapamiento.

| exclusivas (solo ese detector, entre los tres) | n | % de sus alertas | con más de un país | en el 20 % de mayor volumen | con feature ≥ 1 σ |
|---|---|---|---|---|---|
| ISO | 745 | 80,1 % | 0 % | 72,4 % | 78,5 % |
| LSTM | 423 | 68,9 % | 0 % | 3,3 % | 65,0 % |
| Markov | 123 | 64,7 % | 0 % | 8,9 % | 68,3 % |

Jaccard: ISO-LSTM 0,116; ISO-Markov 0,033; LSTM-Markov 0,055; v1-producción 0,232. Los detectores son casi disjuntos: ninguno es redundante en alertas.

**% con explicación**: es una aproximación fijada en `11e_` (feature diaria con |z| ≥ 1). No mide la explicación propia del LSTM ni la del Markov. No sirve para distinguirlos.

**LSTM, lectura con salvedad.** Tomado al pie de la letra, el criterio de `47_` podría leerse a favor de mantenerlo: da alertas que ningún otro da, y no vienen de país ni de volumen alto. Esa lectura no se sostiene por un diagnóstico **posterior a ver R1, no previsto en el protocolo** y por eso declarado (`diag_lstm.py`):
- 95,4 % de la varianza de `risk_lstm` está entre usuarios;
- su cambio absoluto mediano de un día al siguiente es **0,0** (Markov 10,3; ISO 11,7), porque es una media acumulada;
- sus alertas caen en 19 usuarios, y 5 concentran el 68 %.

Es decir: la alerta exclusiva del LSTM es "este usuario es así", no "hoy pasó algo", y por eso no da una explicación útil del día. Si el autor prefiere la lectura literal, R6 lo resuelve.

## 2. R2. ¿El orden aporta en el Markov?
`r2_clue.json`, `r2_lanl.json`. Referencia de CLUE: `markov_reference.json`; LANL: días 1-15, 201 tipos. Sin congelamiento. Control de paridad contra `risk_markov`: **0,998** (≥ 0,99, 5.992 días). LANL verificado completo: 91.396 de 91.396 usuario-días esperados, sin duplicados (el padre se cortó por RAM después de escribir los shards).

| | CLUE DEV (6.008 usuario-días, 61 usuarios) | LANL 2017, días 16-30 (91.396, 8.788 usuarios) |
|---|---|---|
| Spearman normal - permutado (media de 3 semillas, entre corchetes el rango) | **0,30** [0,29; 0,31] | **0,00** [−0,00; 0,01] |
| Spearman normal - sin orden | **−0,16** | **0,60** |
| Intra-usuario, permutado / sin orden | 0,20 / −0,04 | −0,01 / 0,59 |
| Spearman con log-volumen: normal / permutado / sin orden | 0,22 / −0,10 / −0,38 | 0,22 / −0,01 / 0,05 |

**Criterio**: abandonar si ambos Spearman ≥ 0,95. No se cumple en ninguno de los dos datasets: **el Markov pasa la prueba que el LSTM no pasó** (0,989).

**Qué significa y qué no.** Que el puntaje cambie al permutar prueba que el modelo usa el orden, no que el orden detecte. El perfil se aprendió con días ordenados, así que un día permutado da transiciones raras por construcción: la prueba es más fácil de pasar para un Markov que para un autoencoder. El LSTM la falló aun así; el Markov la pasa, nada más. En LANL el control sin orden correlaciona 0,60: una parte de lo que mide es distribución de procesos, y un perfil de frecuencias captaría parte de la señal, sin llegar a reemplazarla. El signo negativo en CLUE (−0,16) indica que allí orden y frecuencias miden cosas distintas [I].

## 3. R3. ISO de producción frente a ataques reales
`r3_lanl.json`, `r3_r5_clue.json`. Controles: el ISO por tasa reproduce 0,787 y 0,747 de `18b_`. `n_distinct_countries` y `n_file_events` no tienen análogo en autenticación (constantes).

| split | positivos | detector | ROC-AUC | PR-AUC | recall FPR 1 % | recall FPR 5 % |
|---|---|---|---|---|---|---|
| T_DEV | 155 | ISO por tasa | 0,787 [0,739; 0,829] | 0,0027 | 0,077 | 0,200 |
| | | **ISO producción** | **0,777 [0,727; 0,823]** | 0,0037 | 0,090 | **0,239 [0,144; 0,331]** |
| U_DEV | 83 | ISO por tasa | 0,747 [0,646; 0,827] | 0,0011 | 0,072 | 0,193 |
| | | **ISO producción** | **0,763 [0,662; 0,843]** | 0,0018 | 0,084 | **0,277 [0,113; 0,410]** |

Diferencia de AUC producción − tasa: −0,010 [−0,039; 0,019] (T) y 0,016 [−0,034; 0,062] (U): sin diferencia. **Se cierra el hueco 2 de `47_`**: las variables de producción también enfrentan ataques reales, y rinden como las de tasa. Sigue valiendo la advertencia de `18b_`: parte de esa señal es volumen. La rareza sigue muy por encima en precision (PR-AUC 0,027 y 0,036).

**País en CLUE**: 0 de 6.132 días tienen más de un país; neutralizar la variable cambia 0 días. En estos días reales el "interruptor de país" no actúa: la dependencia documentada sale de escenarios ya retirados y de lo que aprendió el LSTM, no de alertas reales de DEV [I]. No dice nada sobre un viaje real.

## 4. R4. Subir la detección sin modelo nuevo (exploratorio)
`r4_lanl2015.json`, `r4_lanl2017.json`. Usuario-día, IC bootstrap por usuario. Prevalencia T 0,074 %, U 0,032 %.

| variante | α | T: recall | T: precision | T: alertas/día | U: recall | U: precision | U: alertas/día |
|---|---|---|---|---|---|---|---|
| OR base | 5 % | 0,355 | 0,0059 | 408,5 | 0,325 | 0,0023 | 223,8 |
| **novedad decaída (V4)** | 5 % | **0,555 [0,439; 0,651]** | 0,0079 | 474,7 | **0,602 [0,397; 0,766]** | 0,0040 | 235,7 |
| acuerdo de 2 (V2) | 5 % | 0,077 | 0,0036 | 146,9 | 0,072 | 0,0014 | 79,6 |
| OR base | 1 % | 0,174 | 0,0121 | 96,8 | 0,157 | 0,0048 | 50,7 |
| **novedad decaída (V4)** | 1 % | **0,284 [0,181; 0,393]** | **0,0197** | 97,0 | **0,325 [0,136; 0,496]** | **0,0107** | 47,5 |
| acuerdo de 2 (V2) | 1 % | 0,032 | 0,049 [0; 0,129] | 4,4 | 0,036 | 0,028 | 2,0 |
| tope 10 por día (V3) | — | 0,039 | 0,024 | 10 | 0,060 | 0,0091 | 10 |
| tope 50 por día (V3) | — | 0,136 | 0,0168 | 50 | 0,157 | 0,0047 | 50 |

Por usuario-semana (V1, positivo = semana con ataque), α 5 %: recall 0,44 con precision 0,0084 (T) y 0,44 con 0,0034 (U), ~1.580 y ~920 alertas por semana. α 1 %: 0,22 con 0,0156 y 0,22 con 0,0068. p@10 en días con ataque: rareza decaída 0,10 y 0,11 contra rareza 0,08 y 0,07; ISO y Markov 0.

- **Novedad decaída**: con α 1 % y la misma carga que el OR, multiplica recall y precision por 1,6 (T) a 2,1 (U). Es lo único que mejora sin pagar en otro lado. Atacados alertados: 33 de 91 (T), 21 de 46 (U), mediana 0 días.
- **Acuerdo de 2**: da la mejor precision (hasta 4,9 %) pero con recall ~0,03: pierde casi todo. No sirve como regla de alerta.
- **Tope diario**: 10-50 alertas por día, con precision parecida a la de α 1 %.
- **Precision sigue 🔴**: la mejor combinación útil es ~1 ataque cada 50 alertas (T) o 90 (U). **Ninguna mejora está confirmada**: no hay datos para confirmar.

Carga en LANL 2017 (días 4-30, 186.441 usuario-días): novedad decaída FPR 4,91 % (α 5 %) y 0,98 % (α 1 %), 339 y 67 alertas/día: el umbral móvil la calibra bien. Acuerdo de 2: 1,41 % y 0,13 %. Regla de `38_`: **FPR 2,40 % [2,30; 2,50]**, 165,5 alertas/día, contra 2,2 % en la referencia: se sostiene.

## 5. R5. Limitaciones medidas

### 5.1 Agregado parcial E.1 (`r5_e1.json`)
Replay por `POST /eventos`, camino de producción local, 43 usuarios DEV con ≤ 20.000 eventos, 88.984 eventos, 2.222 usuario-días post-corte.

| medida | valor |
|---|---|
| FPR ≥ alto, último evento del día | 6,21 % |
| **Días con ≥ alto en algún evento** | **14,63 %** |
| Días con alerta transitoria (alto durante el día, bajo al cierre) | 187 (8,4 %) |
| Eventos en ≥ alto, por tramo del día: 1.º / 2.º / 3.º / 4.º cuarto | 7,7 % / 6,8 % / 6,3 % / 6,4 % |
| Días con alguna alerta: ≤ 5 eventos / > 50 eventos | 13,2 % / 10,8 % |

Por hora UTC, el estado al cierre de cada hora va de 0,7 % a 4,5 %, sin patrón claro: no hay una hora mala. **El problema no es la hora, es que el nivel oscila durante el día.** El agente lee `accion_id` en cada evento, así que la cifra operativa es la de 14,63 % [I sobre el efecto en el agente; V sobre el nivel]. Son usuarios chicos, que dan más falsos positivos que la población DEV, y esta unidad no se compara directo con el 4,47 %. Toda FPR de días cerrados de este repo tiene el mismo sesgo a la baja.

### 5.2 Zona horaria (`r3_r5_clue.json`)
`avg_hour` y `off_hours_ratio` en hora de Viena, sin reentrenar: 152 días cambian de nivel (2,48 %), con FPR igual (4,47 % contra 4,48 %), 10 alertas salen y 9 entran; p90 7,48 % contra 7,26 %. **No urge corregirla**: reordena pocos días y no cambia la carga. Lo que no se mide es el agente en Argentina.

### 5.3 Blend grande y arranque en frío
Blend grande diferido al `/goal` siguiente por pedido del autor (más de 4 h). Arranque en frío: depende de la decisión 2.

### 5.4 No medibles con lo disponible
Brecha de dominio con el agente, recall en CLUE, exfiltración real, captura por sondeo. Para las dos primeras hace falta un piloto (`45_`).

## 6. R6
Preparado sin ejecutar: `48b_protocolo_etiquetado.md`, 120 alertas exclusivas, 40 por detector, a ciegas. Es la única forma de juzgar LSTM y Markov en CLUE.

## 7. Evidencia por dominio
| dominio | dato | qué da | qué no da |
|---|---|---|---|
| Nube, colaboración | CLUE | FPR, solapamiento, carga | detección: no hay ataques |
| Autenticación | LANL 2015 | detección contra red team humano | telemetría de host; confirmación (HOLDOUT usado) |
| Host Windows | LANL 2017 | FPR y carga sobre procesos y logons | detección: no hay ataques |
| Agente propio | ninguno | — | todo: ninguna cifra se transfiere sin piloto |

## 8. Qué se puede afirmar en la tesis
**Demostrado:**
- FPR cerca del 5 % en días reales de CLUE (4,47 %) y calibración del umbral móvil sin etiquetas en datos nuevos.
- En LANL 2015, un ISO con las variables de producción ordena por encima del azar (AUC 0,76-0,78), y la novedad de destino es la mejor señal contra credenciales robadas.
- El LSTM de producción no usa el orden (Spearman 0,989) y su riesgo por usuario es casi constante en el tiempo.
- La FPR medida a día cerrado subestima el nivel que se ve evento a evento.

**No demostrado, no afirmar:**
- Que el Markov detecte ataques reales: pasa la prueba de orden, pero no hay evidencia de detección (0 TP en LANL 2015).
- Que ISO + Markov detecte mejor que v1: solo baja la FPR.
- Ninguna tasa de detección del agente ni de CLUE.
- Que V4 mejore: exploratorio, sin confirmación.
- Precisión operativa: es 🔴 en todas las variantes.
- Extender cifras de un dominio a otro.

## 9. Enmiendas y desvíos
- Fuente de R1 reemplazada (protocolo, "Corrección de fuente").
- Enmienda 1: blend grande diferido. Enmienda 2: `markov_dev.py`, por los cortes de `puntuar.py` por RAM.
- Diagnóstico de estabilidad del LSTM: **posterior a ver R1**, declarado arriba.
- El "% con explicación" quedó como aproximación diaria; no diferencia detectores.
- Guardián de RAM: 3 cortes (RAM mínima 2,21 GB), ninguna corrida con resultado parcial se usó.

## 10. Verificación de cierre
Con el código final (`593db73`, flag poblacional borrado): API 517 passed, agente 190 passed, demo PEP OK (evento 15 alto, 44 crítico), regresión idéntica a la del 29/10 (convergencia 0,31; las 6 fechas de `41_`, por eso el script termina con código 1), SHA-256 de los 9 artefactos iguales al inicio y al final (`hash_inicial.json`, `hash_final.json`). Producción por defecto sin cambios.

Decisiones del autor del 30/10: P-48 a P-55 (`01_`). Blend grande diferido: `49_plan_goal_6.md`.
