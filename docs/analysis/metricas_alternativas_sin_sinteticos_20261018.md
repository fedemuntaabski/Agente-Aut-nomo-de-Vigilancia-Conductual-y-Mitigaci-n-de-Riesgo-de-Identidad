# Métricas alternativas sin datos sintéticos y estatus del holdout (2026-10-18)

Complementa `informe_discrepancias_tesis_pruebas_20261018.md`, `informe_final_modelos.md` y `sesion_metricas_clasificacion_20261016.md`. Solo diseño y diagnóstico: no se ejecutó ni se reentrenó nada.

## 1. El problema

IsolationForest y el LSTM autoencoder son no supervisados y CLUE-LDS no trae etiquetas de ataque. Toda métrica de clasificación (ROC-AUC, recall, precisión, F1, matriz de confusión) necesita un positivo conocido. Hoy esos positivos se fabrican con el benchmark (`scripts/benchmark/generar_escenarios.py`). Si el criterio es "no presentar valores sintéticos como métricas del sistema", esas cifras deben salir del cuerpo de resultados o rotularse como validación por inyección. Lo que sigue propone qué medir en su lugar y qué sigue siendo legítimo.

## 2. ¿El holdout es sintético?

Respuesta corta: **la partición no lo es; las etiquetas sí.**

| Componente | Natural/real | Sintético |
|---|---|---|
| Historial de cada víctima (`clean_valid_*`, CLUE-LDS) | Real (hBOX, Viena, 2017-2022) | — |
| Días negativos (limpios, posteriores al corte) | Real, asumidos "no ataque" (proxy) | — |
| S1 sustitución de cuenta | Eventos reales de otro usuario | La etiqueta "ataque" es artificial (`generar_escenarios.py:261-265`) |
| S2 exfiltración (k=2/5/10) | — | Ráfagas inyectadas: tipos al azar, separación 2-10 s, volumen = k × mediana diaria (`:102-121,266-287`) |
| S3 fuera de horario | Eventos reales | Reubicados linealmente a 02:00-05:00 Viena (`:124-138`) |
| País "RU" (variante con país) | — | Inyectado en los eventos modificados |
| Partición DEV/HOLDOUT | Sorteo estratificado de víctimas reales (`dividir_dev_holdout`, `:163-178`), 63/60 (62/57 con ventana válida) | — |

Qué significa "holdout" aquí: un conjunto de víctimas apartado, no tocado durante las decisiones de diseño y usado una sola vez (08/10; `manifest.json["holdout_usos"]`). Protege contra el sobreajuste a DEV, no contra la naturaleza sintética de las etiquetas. Además, el LSTM vigente fue entrenado con partición por usuario y 47 de 57 víctimas HOLDOUT están en su entrenamiento, por lo que para ese componente el holdout está contaminado (optimista). IsolationForest sí tiene split temporal limpio.

Consecuencia para la redacción: los ROC-AUC 0,58-0,80 y recall 12-30 % son **detección de perturbaciones propias sobre historiales reales**, no precisión frente a ataques reales. `pruebas.tex:342,410` y `chapter04.tex:379` ya lo dicen; hace falta mantener esa frase en `conclusiones.tex:31,80-84` y resúmenes.

Qué métricas del benchmark no dependen de la inyección:
- **FPR sobre días limpios** reales (proxy: supone que esos días no son ataques).
- Carga de alertas (`carga_alertas_*.csv`).
- Paridad online/offline (`run_regression_test.py`): consistencia, no detección.

Qué depende de la prevalencia artificial (≈31 % positivos en `P_sin`, 8-9 % en el esquema por día de HOLDOUT): precisión, F1, exactitud, PR-AUC. Recall, especificidad, FPR y ROC-AUC no dependen de la prevalencia, pero sí de cómo se diseñó la perturbación.

## 3. Alternativas

Ordenadas de mayor a menor valor para la tesis. "Dato" es lo que hay que tener; "Sintético" indica si introduce etiquetas fabricadas.

| # | Métrica | Qué mide | Dato requerido | Sintético | Esfuerzo | Qué afirmación respalda | Límite |
|---|---|---|---|---|---|---|---|
| 1 | **Tasa de alertas y carga por usuario-día** (≥ alto, ≥ crítico), por cobertura y madurez | Cuánto ruido genera el sistema en operación real | Días reales de test de CLUE-LDS (ya) y, si hay, del agente | No | Bajo (hecho: `carga_alertas_*.csv`, 15,4 % en 15 usuarios) | Operabilidad: "carga razonable para un SOC" | No dice si las alertas son correctas |
| 2 | **FPR proxy con IC bootstrap por usuario** sobre días reales | Tasa de falso positivo asumiendo normalidad | CLUE-LDS días limpios (ya: 4-5 % híbrido, 0 crítico) | No (suposición declarada) | Bajo (hecho) | Control de falsas alarmas | Si hay ataques reales ocultos, subestima/sobrestima |
| 3 | **Revisión por analista (precisión@k)** | De las k alertas más altas, cuántas el analista juzga justificadas | Muestra de alertas altas/críticas reales (CLUE-LDS o agente) + 2 revisores humanos | No (juicio humano) | Medio: construir hoja de evaluación, 50-100 casos | Precisión real en el dominio; kappa entre revisores | Subjetivo, costoso; sin "verdad" externa |
| 4 | **Estabilidad temporal / drift de scores** (PSI, KS entre ventanas; persistencia de nivel por usuario) | Si el score es estable ante comportamiento estable | Series reales por usuario (ya existen) | No | Bajo-medio | Robustez y baja volatilidad del score | Estabilidad ≠ corrección |
| 5 | **Consistencia entre modelos** (Pearson −0,22, Jaccard 0,111, acuerdo ISO↔LSTM) | Complementariedad y concordancia | Salidas de ambos modelos (ya) | No | Hecho | Justifica el modelo híbrido (o su límite) | Sin etiqueta no dice quién acierta |
| 6 | **Sensibilidad/robustez**: ablación de features (p. ej. país), permutación de secuencia (Spearman 0,989 medido), umbrales | Qué señales usa el modelo y cuánto cambia | Modelos + datos reales | No | Bajo-medio | Transparencia de qué detecta realmente | No es exactitud |
| 7 | **Explicabilidad**: % de eventos con explicación (top-3), fidelidad top-k (neutralizar la feature y ver caída de score), estabilidad de la explicación entre corridas | Calidad de la explicación (objetivo declarado del PFI) | Eventos reales + `explainability.py` | No | Medio | XAI cumple función, no solo se muestra | LSTM sin explicación (RNF-11 parcial) |
| 8 | **Telemetría real del agente**: sesiones de usuarios de prueba en uso normal (varios días) → FPR en el dominio real del agente | FPR fuera del dominio CLUE-LDS | Agente corriendo en 2+ hosts reales | No (negativos reales); positivos solo por bitácora de actividades realmente ejecutadas | Medio-alto (tiempo calendario) | Cierra la brecha de dominio de la tesis | Pocos usuarios; sin ataques reales |
| 9 | **Operacionales en AWS**: latencia extremo a extremo por tramo, memoria, arranque frío, costo mensual, disponibilidad con la instancia encendida | Desempeño del despliegue | Instancia EC2 + CloudWatch/script cliente | No | Bajo-medio | RNF-01/02, viabilidad de costo | Ver §4 |
| 10 | **Validación externa con insider real** (CERT r4.2 u otro con ataques reales etiquetados) | Transferencia del enfoque a ataques reales | Dataset público con etiquetas | No (etiquetas del dataset, aunque ese dataset en sí es simulado) | Alto (nuevo adapter + reentrenar/evaluar) | Capacidad de detección real | Dominio distinto; los modelos v1 no son directamente aplicables. Trabajo futuro |
| 11 | **Metaanálisis de la lista actual de benchmark**, rotulado "validación por inyección" | Sensibilidad ante perturbaciones conocidas | Benchmark (ya) | **Sí** (inyección) | Hecho | Capacidad de detectar *estos* patrones | No usar como "precisión del sistema" |

Combinación recomendada para la tesis (sin crear datos nuevos):
1. Reportar #1, #2, #5, #6 y #7 como **métricas de comportamiento observacional** (sin etiquetas).
2. Mantener #11 solo como "ensayo de sensibilidad" con título y advertencia explícitos, nunca en tablas de "precisión" o "exactitud".
3. Agregar #9 con los datos de AWS que ya existen (§4).
4. Declarar #3, #8 y #10 como trabajo futuro, o ejecutar #3 en pequeño si hay tiempo (30-50 alertas con dos revisores es viable en una tarde y es la única forma de tener una precisión no sintética).

## 4. AWS: qué entra y cómo medirlo

Hoy en el repo (`docs/verificacion/revision_requerimientos_v7_5_20261015.md:174-181`, `infra/README.md`):
- Latencia `POST /eventos` (n=300): local → Upstash + Supabase p95 1197 ms; cliente (Argentina) → EC2 us-east-2 p95 3047 ms (media 2960 ms, máx 4374 ms). No se separó API→Redis/Postgres dentro de AWS.
- Memoria ~1,1 GB de 3,8 GB (t3.medium con TF y Keycloak); costo solo estimado para `t3.small`.

Lo que conviene agregar (todo medible sin etiquetas):
1. **Latencia por tramo desde dentro de la EC2** (`curl` a `127.0.0.1:8001/eventos` y, aparte, ping/consulta a Upstash y Supabase). Separa red cliente-región del costo de servicios gestionados. Si la API→servicios es ~2,9 s, el cuello es la ubicación de Upstash/Supabase, no la computación.
2. **Percentiles bajo concurrencia** (1, 5, 20 clientes) contra la EC2, para sostener o refutar `RNF-14` en la nube.
3. **CPU/memoria de la API sola** durante la corrida (psutil o CloudWatch), análogo a RNF-02 pero en `t3.medium`.
4. **Arranque en frío**: tiempo desde `systemctl start` hasta `/health/ready` = 200.
5. **Costo mensual** de `t3.medium` + EIP + EBS con la política "apagada fuera de demo": estimar con precios de lista y horas reales de encendido (hoy solo hay una cuenta para `t3.small`).
6. **Disponibilidad**: declararla "no medida; instancia apagada por diseño", no inventar un SLA.
7. Rotular cada cifra con su entorno: `aislado/loopback`, `local→servicios gestionados`, `cliente→EC2`.

Esto reclasifica la meta RNF-01 (p95 ≤ 500 ms): se cumple para el cómputo (14,9 ms) y no se cumple extremo a extremo con esta topología (1197 ms y 3047 ms). Hay que decidirlo explícitamente (definir la meta por capa o declarar el incumplimiento); el repo ya lo concluye en esos términos.

## 5. Qué decir en la tesis (texto de apoyo)

- "No existen etiquetas de ataques reales en CLUE-LDS. Las métricas de detección (ROC-AUC, recall) se obtienen sobre escenarios inyectados con etiqueta conocida y miden la capacidad de detectar esas perturbaciones, no la precisión frente a ataques reales. El conjunto HOLDOUT es una partición de víctimas reales reservada para una única evaluación; sus etiquetas son igualmente inyectadas."
- "Las únicas medidas que no dependen de inyección son la tasa de falsos positivos sobre días reales (suponiendo que son normales), la carga de alertas, la consistencia entre modelos y las métricas operacionales."
- "La precisión y el F1 dependen de la prevalencia del benchmark (≈31 %) y no se extrapolan a producción."

## 6. Pendiente de decisión del autor

1. ¿Se saca ROC-AUC/recall del cuerpo de resultados o se mantiene con el rótulo de validación por inyección? (Recomendado: mantener con rótulo, más #1/#2/#5/#6/#7 como métricas principales.)
2. ¿Se hace la revisión por analista (#3) en pequeño?
3. ¿Se mide en AWS (§4) antes de la entrega? Cada medición requiere la instancia encendida y toca el Redis/Supabase compartidos con la API local: confirmar que `reentrenamiento_automatico=False` y que no corra la API local a la vez.
