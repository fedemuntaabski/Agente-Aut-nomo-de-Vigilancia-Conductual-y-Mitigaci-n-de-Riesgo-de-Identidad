# Relevamiento de métricas y cambios para el documento formal

Base: código de la rama `evaluacion/comparticion` (HEAD `af38fc1`) contra el documento LaTeX (`PFI-Latex`, HEAD `43dfb75`). Las rutas `chapters/*.tex` son del repositorio del documento; el resto, de este repositorio. Las referencias `a8d2365:ruta` son archivos que solo existen en el historial de git.

Convenciones: **medido** = valor leído de un artefacto (JSON, CSV o modelo); **declarado** = valor escrito en un documento del repositorio, sin artefacto localizado; **[inferido]** = deducción propia.

## 1. Resumen

1. El camino por defecto suma tres componentes que el documento no describe: la puerta de línea base propia (D1), que baja a `medio` las alertas de días que no superan el volumen propio del usuario; el percentil con rango medio para los empates (D5); y el detector de exposición (3d), que fija el nivel mínimo `alto`. Además, las cuentas de servicio se declaran por API (3b).
2. Con ese camino, la tasa de falsos positivos en alto sobre DEV es **1,06 %** (p90 semanal **2,13 %**, **65** alertas), contra el 1,81 % / 5,19 % / 111 del documento. Esa cifra se repite en el Resumen, en 14.2 y en el capítulo 11.
3. HOLDOUT (1,05 %) corresponde a la configuración sin D1, D5 ni 3d. No hay corrida HOLDOUT del camino actual.
4. El etiquetado ya no es provisional: lo revisó una analista. Contra la unión de tres rondas, la precisión del camino por defecto es **13 de 65 (0,200)** y el recall frente a ese juicio de triage es **0,591**.
5. Latencia en la nube p95: **2.770 ms** (documento: 3.110 ms), con 10 viajes a Redis por evento y la escritura de eventos crudos fuera de la solicitud en la instancia. Latencia local p95: **13,33 ms** en el último artefacto (documento: 13,5 ms).
6. Pruebas: API **596**, agente **233** y frontend **112** (declarado). El frontend cubre el **98,3 %** de sus líneas. La integración continua pasa en sus cuatro trabajos, y el documento afirma que no se ejecuta.
7. El inicio de sesión del panel tiene límite de intentos: 10 fallos por usuario y bloqueo de 900 s. El documento lo declara como limitación sin resolver.
8. La API expone 36 endpoints (documento: 34). Redis suma tres tipos de clave.

## 2. Ramas y commits relevados

| rama | hashes | mergeada | tema |
|---|---|---|---|
| `modelos/mejora` (tramo no reflejado) | `78e60a5` `8a25f6e` | sí, a `integracion/main`; no a `main` | limpieza de documentos de proceso; retiro del proveedor IAM simulado (`iam_mock`) |
| `modelos/mejora` (tramo ya reflejado en el documento) | `cac64d7` `b1c9dc8` `f37a87d` `9c86c01` `a8d2365` `c0aa255` | ídem | mejoras M1–M8, cobertura CI 86,48 %, release en la instancia |
| `etiquetado/matriz-confusion` | `b90cf53` `279dab3` `840dd40` `8116c5c` `a9b8d4d` `c169f15` `4ec5223` `94b44f0` `2f532ea` `046ef1d` `f630902` `18cf727` `620b345` `8eaf8fd` `0a44ddf` `6d6d5fc` `3e04b1b` `d8bb6c9` `635269b` `33bb592` `72ea8ff` `db362a3` `55eb352` `76ecb63` | sí, a `integracion/main`; no a `main` | revisión de la analista, rondas 1 y 2, matriz de confusión, propuestas D1–D5 |
| `modelos/implementacion-d1-d5` | `0deb690` `e7b8284` `f1dc6ec` `f9f5202` `5148463` `3ed8b3f` `fcc6153` `34885d8` | ídem | implementación de D1, D5, 3b y 3d; validación; release; tests del frontend |
| `evaluacion/comparticion` | `4a6d138` `9756299` `733322d` `de037f3` `b0a8a4b` `47eed77` `6b3b7d7` `918f56a` `ed085d6` `0d90c9e` `00c9609` `18fcc2f` `821991d` `e4e82d3` `a4fb688` `b13fac4` `07ba8b5` `4f6407d` `70071a5` `d562b3f` `7879c08` `106b943` `ef55d06` `fb09e36` `5ef5705` `eedac8b` `23d4b08` `b565e98` `16ddb2c` `654cb47` `aa49271` `84d77ad` `691f8c6` `13c7341` `6f90648` `5acdea0` `1247ab2` `702ebe2` `1e6d2cd` `5b7eaac` `81688f9` `bcb41a1` `b387306` `f6cdcc7` `cb40d1f` `46d1c29` `af38fc1` | ídem (`46d1c29` y `af38fc1` sin push) | rondas 3–5, latencia en la nube, coalescencia de consola, auditoría (`821991d`), CI en verde (`691f8c6`, `eedac8b`), eventos crudos en hilo aparte (`7879c08`), cifras finales |
| `entrega/limpieza` | `82d3409` | contenida en `modelos/mejora` | limpieza de documentación, ya reflejada |
| `diag/ci-hello` | `6573d55` `92bf4e1` | no | workflow mínimo de diagnóstico de Actions; sin efecto en el producto |

## 3. Verificación de valores

### 9.3 Variables y modelos (Tabla 9.III)

| valor | en el documento | en el repo | estado | fuente |
|---|---|---|---|---|
| componentes del camino por defecto | IF sin país + regla de ubicación + novedad informativa | IF sin país + regla de ubicación + novedad informativa + D1 + D5 + 3d (+ 3b por API, lista vacía) | Cambió | `docs/contexto/estado_modelos.md:7-16`; `models/score_hibrido/config_score_hibrido.json` (`puerta_linea_base`); `api/app/scoring/exposicion_service.py` |
| LSTM y Markov fuera del camino por defecto | caminos alternativos | ídem (`SCORING_TERCER_MODELO`) | Igual | `docs/contexto/estado_modelos.md:19-22` |
| regla de ubicación: crítico, país conocido no usado en 90 días | crítico, 90 días | `VENTANA_DIAS = 90`; nivel `SCORING_PAIS_NUEVO_NIVEL`, default `critico` | Igual | `api/app/scoring/ubicacion_service.py:23`; `estado_modelos.md:10` |
| novedad solo informativa | no modifica puntaje ni nivel | ídem (`SCORING_DETECTOR_NOVEDAD=nivel` la vuelve al nivel) | Igual | `estado_modelos.md:11` |
| corte temporal | 2021-08-02 | 2021-08-02 | Igual | `scripts/benchmark/generar_split.py`; `estado_modelos.md:26` |
| usuario-días de entrenamiento / prueba | 49 048 / 12 236 | 49.048 / 12.236 | Igual | `docs/revision_modelos_20261207/02_evaluacion_vigente.md:74`; `estado_modelos.md:34` |
| árboles / contaminación del IF | 200 / 0,02 | 200 / 0,02 (modelo de la release: `n_estimators` 200, `contamination` 0.02) | Igual | `data/sandbox/20261207/aws/release/scripts/models/isolation_forest.joblib` (lectura del objeto); `scripts/evidencia/iso_sin_pais.py:58` |
| cuantiles de calibración | 0,80 / 0,95 / 0,99 | ídem; nudos 80,00 / 95,02 / 99,00 | Igual | `estado_modelos.md:9`; `02_evaluacion_vigente.md:74`; `models/score_hibrido/iso_calibracion.json` |
| historia mínima para calibrar | ≥ 3 días en los últimos 90 | ídem | Igual | `estado_modelos.md:9` |
| peso máximo de la línea base personal | 0,7 | `W_PERSONAL_MAX = 0.7` | Igual | `api/app/scoring/hybrid_service.py:146` |
| vida media del decaimiento | 3 días | `vida_media_dias: 3` | Igual | `config_score_hibrido.json` |
| umbrales | 40 / 70 / 90 | 40 / 70 / 90 | Igual | `config_score_hibrido.json` (`umbrales`) |
| DEV / HOLDOUT | 63 / 60 usuarios | 63 / 60 | Igual | `estado_modelos.md:26`; `reports/implementacion_20261208/gate_vigente_vs_vigente.json` (`n_usuarios` 63) |
| ventana del cuantil móvil de novedad | 30 días | default 30 (`SCORING_NOVEDAD_NIVEL_VENTANA`) | Igual | `api/app/scoring/novedad_service.py:163` |
| HOLDOUT usado "una sola vez con el camino por defecto final" | camino final | la corrida HOLDOUT es de la configuración sin D1, D5 ni 3d; HOLDOUT tiene 3 usos y no hay cuarto | Cambió | `docs/evaluacion_comparticion_20261209/21_cifras_entrega.md:39-42`; `chapters/datos.tex:126` |

### 11.5 Evaluación del modelo sin etiquetas (Tablas 11.VII y 11.VIII)

| valor | en el documento | en el repo | estado | fuente |
|---|---|---|---|---|
| tasa de anomalías del IF en prueba | 0,83 % (101 de 12 236) | 0,83 % (101 de 12.236) | Igual | `estado_modelos.md:34` |
| FP en alto del IF sin calibrar, DEV | 16,59 % (p90 27,10 %) | 16,59 % / 27,10 % medido sin D5; D5 cambia el percentil en empates | Requiere corrida | `a8d2365:docs/devolucion_90/pendientes_medicion.md:77`; `estado_modelos.md:34`. Script de origen (`n4/iso_solo_scores.py`) fuera del árbol |
| concentración de alertas, top 5 | 58,5 % | ídem, medido sin D5 | Requiere corrida | `a8d2365:docs/devolucion_90/pendientes_medicion.md:77` |
| cuantil móvil de novedad | 4,61–4,64 % (objetivo 5 %); 0,99–1,02 % (objetivo 1 %) | sin artefacto localizado; código de novedad sin cambios funcionales | No verificable | `api/app/scoring/novedad_service.py` (diff solo en comentarios) |
| FP en alto, camino por defecto, DEV | 1,81 % (p90 5,19 %, crítico 0,10 %, 111 alertas) | **1,06 % / 2,13 %, 65 alertas**; crítico sin artefacto | Cambió (crítico: Requiere corrida) | `reports/implementacion_20261208/criterios_3d.csv`, fila `impl_3d` (`alertas_dev` 65, `fpr_alto_dev` 0.0106, `p90_semanal` 0.0213); `gate_vigente_vs_vigente.json` (`fpr_alto` 0.010600…, `fpr_alto_semana_p90` 0.021276…) |
| HOLDOUT | 1,05 % (p90 2,48 %, crítico 0,03 %) | ídem, pero de la configuración sin D1, D5 ni 3d | Cambió (alcance) | `estado_modelos.md:31`; `21_cifras_entrega.md:39` |
| estabilidad dentro del día (51 usuarios, 462 024 eventos) | 1,55 % / 1,21 % | ídem, medido sin D1 ni 3d | Requiere corrida | `a8d2365:docs/devolucion_90/pendientes_medicion.md:39-44`; `estado_modelos.md:32` |
| latencia de cómputo p95 | 13,5 ms (tabla RNF-01: 13,51) | **13,33 ms** (último artefacto); 13,90 ms (validación del default) | Cambió | `scripts/evidencia/bench_rnf01_resultado_iso_20261209.json` (`cliente_e2e_ms.p95` 13.33); `scripts/evidencia/bench_rnf01_resultado_iso_20261207.json` (13.9) |
| latencia extremo a extremo en la nube p95 | 3 110 ms | **2.769,8 ms** | Cambió | `scripts/evidencia/bench_aws_resultado_20261208_crudos_async.json` (`post_eventos_e2e_ms.p95`) |

### 11.6 Revisión de modelos con datos reales (Tablas 11.IX y 11.X)

| valor | en el documento | en el repo | estado | fuente |
|---|---|---|---|---|
| FP en los primeros 3 días (130 usuarios) | 10,00 % (IC 6,0–14,1) | 10,00 % (21/210) con D1 + 3d | Igual | `docs/implementacion_20261208/07_validacion.md` (fila Frío); `estado_modelos.md:33` |
| precisión | 14 de 111 (12,6 %), provisional, un solo etiquetador | **13 de 65 (0,200; Wilson 0,12–0,31)**, recall 0,591, contra la unión R1–R3 revisada por la analista | Cambió | `estado_modelos.md:75-80`; `reports/evaluacion_comparticion/etiquetas_unidas_r3.csv`; `21_cifras_entrega.md:11-19` |
| alertas del camino por defecto en DEV | 111 / 0 de novedad | 65 / 0 | Cambió | `criterios_3d.csv`, fila `impl_3d` |
| regresión del puntaje | 67 066 eventos, 3 usuarios, 1 923 usuario-días, 0 diferencias | 67.066, 3, 1.923, 0 diferencias de nivel, máx. \|Δ\| 0,0 | Igual | `reports/regresion/regresion_iso.json` (`eventos`, `usuario_dias`, `diferencias_nivel`, `max_delta`, `por_usuario`) |
| duración de la regresión | unos 22 minutos | 1.572 s | Cambió | `regresion_iso.json` (`segundos`); `chapters/pruebas.tex:513` |
| GUIDE | PR-AUC 0,493 vs 0,239 | ídem | Igual | `estado_modelos.md:130` |
| LANL 2017 | 53,66 % vs 4,13 % (Spearman −0,15) | ídem | Igual | `estado_modelos.md:39`; `docs/contexto/limitaciones.md:7` |
| cola por cuenta | ≥ 2 clases en 7 días, desactivada | `MIN_CLASES = 2`; activa solo con `SCORING_COLA_CUENTA=1` | Igual | `api/app/scoring/cola_service.py:15,20` |
| mejoras evaluadas: ninguna promovida | compartición, frío y ablación no promovidas | esas tres siguen sin promover; D1, D5, 3d y 3b sí están en el camino por defecto | Cambió (alcance) | `docs/implementacion_20261208/cierre.md` (tabla "Qué quedó en el default") |
| artefactos idénticos por SHA-256 | 15 de 15 | release del cierre de mejoras: config `ddd6e60e…` = `hash_inicial.txt`; `config_score_hibrido.json` de HEAD: `1203b9ee…` (lleva `puerta_linea_base`); IF `18dd0620…` sin cambios | Cambió (14 de 15 idénticos al conjunto vigente) | `a8d2365:docs/mejora_modelos/hash_inicial.txt`; `data/sandbox/20261207/aws/release/SHA256SUMS`; `gate_vigente_vs_vigente.json` (`sha256.config_score_hibrido`); `git show HEAD:models/score_hibrido/config_score_hibrido.json` |
| demostración sin cambio de país | puntaje 89,50 (alto) | no re-medida con el mismo montaje. Ensayo en proceso, guion largo sin VPN: crítico (91,34 en el evento 81). Agente real con coalescencia de consola y ruido: máximo alto (79,8) | Requiere corrida | `reports/implementacion_20261208/ensayo_default_sin_vpn_largo.txt:83`; `docs/evaluacion_comparticion_20261209/10_ruido_procesos.md:41` |

### 11.2 Pruebas automatizadas y 11.4 Rendimiento

| valor | en el documento | en el repo | estado | fuente |
|---|---|---|---|---|
| total de pruebas | 801 (563 API + 203 agente + 35 frontend) | API 596 + agente 233 + frontend 112 = 941 [inferido: suma] | Cambió (declarado) / conteo exacto: Requiere corrida | `docs/evaluacion_comparticion_20261209/00_bitacora.md:60`; `docs/implementacion_20261208/07_validacion.md` (Frontend) |
| API con modelos, aprobadas | 563 | 596 | Cambió (declarado) | `00_bitacora.md:60` |
| API en CI (sin modelos) | 515 aprobadas, 33 omitidas | 515 / 33 | Igual (declarado) | `docs/contexto/testing.md` (sección Cobertura) |
| archivos de prueba (API / agente / frontend) | 56 / 17 / 5 | 62 / 19 / 13 | Cambió | conteo `api/tests/test_*.py`, `agent/tests/test_*.py`, `frontend/src/**/*.test.ts(x)` |
| cobertura combinada de la API en CI | 86,48 % (umbral 85 %) | sin re-medición; API local con artefactos: 88 % combinada | Requiere corrida | `a8d2365:docs/mejora_modelos/m7_explicabilidad_operacion.md:13`; `07_validacion.md` (Suite api) |
| cobertura de líneas API / agente / frontend | 95,36 % / 92,97 % / 34,92 % | API sin re-medición; agente 93,71 % (local); frontend 98,3 % | Cambió (agente, frontend) / API: Requiere corrida | `docs/evaluacion_comparticion_20261209/18_cierre.md:36`; `07_validacion.md` |
| estado de la CI | `startup_failure`, no se presenta en verde | 4 trabajos en verde (run 48136999954, `691f8c6`) | Cambió | `18_cierre.md` (Fase 3); `docs/contexto/testing.md` (CI) |
| RNF-02 CPU media / RAM media | 0,09 % / 33,02 MB | sin re-medición; el código del agente difiere del medido (`collectors.py`: coalescencia de consola, `archivos_abiertos`) | Requiere corrida | `scripts/evidencia/rnf02_agente.csv` (último commit anterior al tramo relevado) |
| RNF-01 media / p99 / máx. | 12,75 / 15,61 / 54,12 ms | 12,59 / 13,85 / 56,31 ms | Cambió | `bench_rnf01_resultado_iso_20261209.json` |
| nube: media / p50 / p99 / máx. | 3 051 / 3 036 / 3 362 / 4 057 ms (300 + 20 eventos) | 2.242,8 / 2.030,0 / 4.326,3 / 4.326,3 ms (100 + 10 eventos) | Cambió | `bench_aws_resultado_20261208_crudos_async.json` (`post_eventos_e2e_ms`, `condiciones.n`, `condiciones.warmup`) |
| viajes por evento en la nube | ~20 (16 Redis + 4 PostgreSQL) | 10 a Redis con cache de config; eventos crudos en hilo aparte (`SCORING_CRUDOS_ASYNC=1`, solo en la instancia) | Cambió | `docs/evaluacion_comparticion_20261209/08_latencia.md` (tabla Diagnóstico y segunda iteración) |
| demo en la instancia: crítico / confirmación | 34,2 s / 38,0 s | 33,8 s / 44,3 s (release `7879c08`) | Cambió | `08_latencia.md` (segunda iteración); `reports/evaluacion_comparticion/demo_nube_ensayo_20261208_crudos_async.txt` |

### 10.2.5 Reentrenamiento (RF-21)

| valor | en el documento | en el repo | estado | fuente |
|---|---|---|---|---|
| margen de no inferioridad | FP en alto y p90 semanal ≤ vigente + 0,01 | `MARGEN_FPR = 0.01` sobre `fpr_alto` y `fpr_alto_semana_p90` | Igual | `api/app/scoring/metricas_service.py:43,84-85` |
| el gate puntúa el camino por defecto completo | incluye regla de ubicación y novedad | `puntuar.py` aplica también D1, D5 y 3d a cualquier raíz de artefactos | Igual (la frase sigue siendo correcta) | `docs/implementacion_20261208/08_reentrenamiento.md:3`; `scripts/benchmark/puntuar.py` |

## 4. Cambios necesarios por sección del documento

### 9.3.1–9.3.5 Variables y modelos

- **Componentes del camino por defecto** (`chapters/datos.tex:76`). Dice: "El camino por defecto … puntúa con Isolation Forest … y lo completa con una regla explícita de ubicación … y con la detección de novedad". Correcto: el camino por defecto incluye además la puerta de línea base propia (D1: una alerta alto o crítico baja a `medio` si el día no supera 2 × el p90 propio de 30 días activos en ningún grupo de operación ni es récord; requiere ≥ 5 días de historia) y el detector de exposición (3d: contenido existente expuesto a un destino externo no usado en 90 días fija el nivel mínimo `alto`). Por qué: la enumeración omite dos componentes que cambian el nivel. Alcance: agregar los dos componentes a esa enumeración.
- **Frase de 9.3.2** (`datos.tex:127`). Dice: "La regla de ubicación y la detección de novedad no modifican el puntaje: la primera fija un nivel mínimo y la segunda solo se informa". Sigue siendo correcta para esos dos componentes, pero no menciona D1 (baja el nivel) ni 3d (fija un mínimo). Alcance: solo si la enumeración anterior no alcanza; ampliar esta frase no es obligatorio [inferido].
- **HOLDOUT** (`datos.tex:126`). Dice: "una sola vez con el camino por defecto final". Correcto: la corrida HOLDOUT es de la configuración sin D1, D5 ni 3d; el camino por defecto actual no tiene corrida HOLDOUT. Por qué: "final" ya no describe la configuración evaluada. Alcance: la expresión "camino por defecto final".

### 9.5 Modelo de datos

- **Cantidad de tipos de clave en Redis** (`datos.tex:246`). Dice: "Redis almacena dieciséis tipos de clave". Correcto: hay tres patrones más: `scoring:config:cuentas_servicio`, `scoring:config:uids` (SET de uids con estado) y `scoring:login_fail:{usuario}` (intentos fallidos de inicio de sesión). Por qué: la cifra quedó corta. Alcance: la cifra. El total exacto depende del criterio de conteo del documento [inferido: 19].

### 10.2.2 Motor de scoring

- **Regla de piso** (`chapters/producto.tex:58`). Dice: "con una regla de piso que lo eleva a alto cuando Isolation Forest marca una anomalía o cuando la cantidad de recursos nuevos del día supera el cuantil poblacional". Correcto: en el camino por defecto la novedad es informativa y no participa de la regla de piso. Sobre el nivel actúan además la puerta D1 (baja a `medio`), la regla de ubicación (mínimo crítico) y el detector 3d (mínimo alto). Por qué: la cláusula de novedad describe la configuración con novedad al nivel, que no es la del camino por defecto; D1 y 3d faltan. Alcance: la cláusula "o cuando la cantidad de recursos nuevos … poblacional" y la mención de D1 y 3d en esa misma oración.

### 10.2.7 Control de acceso

- **Cantidad de endpoints** (`producto.tex`, tabla de niveles de acceso). Dice: "La API expone 34 endpoints"; Consulta 16; Administración 12. Correcto: 36; Consulta 17 (`GET /config/cuentas_servicio`); Administración 13 (`PUT /config/cuentas_servicio`). Por qué: dos endpoints nuevos. Alcance: las tres cifras. Fuente: conteo de decoradores `@router` en `api/app` (34 en `a8d2365`, 36 en HEAD).

### 10.5 Limitaciones conocidas

- **Fila "Sin límite de intentos en el inicio de sesión del panel"** (`producto.tex:238`). Dice: "Un atacante con acceso al panel puede probar contraseñas sin restricción de frecuencia". Correcto: tras 10 fallos seguidos de un usuario existente, el inicio de sesión se rechaza durante 900 s, por usuario y no por dirección (`api/app/scoring/auth.py`: `LOGIN_MAX_FALLOS = 10`, `LOGIN_BLOQUEO_SEG = 900`). Por qué: la limitación ya no aplica tal como está escrita. Alcance: la fila; lo único que queda abierto es el límite por dirección.
- **Fila "Latencia en la nube"** (`producto.tex:246`). Dice: "Percentil 95 de 3\,110\,ms por evento". Correcto: 2.770 ms. Por qué: valor distinto. Alcance: la cifra.

### 11.2 Pruebas automatizadas

- **Inventario** (`chapters/pruebas.tex:58` y tabla `tab:inventario-pruebas`). Dice: "801 pruebas automatizadas: 563 de la API, 203 del agente y 35 del frontend"; archivos 56 / 17 / 5. Correcto (declarado): API 596, agente 233, frontend 112, total 941 [inferido]; archivos 62 / 19 / 13. Por qué: cifras distintas. Alcance: las cifras. Conviene confirmarlas con la corrida indicada en §7.
- **Tabla de resultados** (`tab:ejecucion-pruebas`). Dice: API 563, agente 203, frontend 35. Correcto: 596 / 233 / 112 aprobadas (declarado). Alcance: las tres cifras. La fila "515 aprobadas, 33 omitidas" sigue igual.
- **Integración continua** (`pruebas.tex`, párrafo de la última corrida). Dice: "las corridas terminan en `startup_failure` … la integración continua no puede presentarse en verde". Correcto: los cuatro trabajos (frontend, api, infra y agent-windows) pasan en la rama de entrega (run 48136999954). Por qué: la afirmación es falsa. Alcance: ese párrafo, reducido a la afirmación de que los cuatro trabajos pasan.
- **Tabla de cobertura y párrafo del frontend** (`tab:cobertura-codigo`, `pruebas.tex` "El dashboard tiene una suite propia de 35 pruebas, que cubre el 34,92 %"). Correcto: frontend 112 pruebas, 98,3 % de líneas (sentencias 97,11 %). Agente: 93,71 % de líneas. API: requiere corrida. Por qué: valores distintos. Alcance: las cifras de esas filas y del párrafo. "Queda fuera del umbral" sigue siendo correcto, porque la CI del frontend no aplica umbral [inferido de `testing.md`].

### 11.4 Rendimiento

- **Tabla RNF-01** (`tab:rnf01`). Dice: media 12,75, p95 13,51, p99 15,61, máx. 54,12 ms. Correcto (último artefacto): media 12,59, mediana 12,45, p95 13,33, p99 13,85, máx. 56,31 ms. Alcance: las cifras. El rendimiento secuencial no figura en el artefacto: requiere corrida o queda como está.
- **Latencia en la nube** (`pruebas.tex:233-235`). Dice: p95 3 110 ms (media 3 051, mediana 3 036, p99 3 362, máx. 4 057; 300 + 20 eventos) y "Un evento requiere unos 20 viajes secuenciales: 16 a Redis … y 4 a PostgreSQL". Correcto: p95 2.769,8 ms, media 2.242,8, mediana 2.030,0, p99 4.326,3, máx. 4.326,3 (100 + 10 eventos). En la instancia hay 10 viajes a Redis por evento (cache de configuración de 5 s y la lista de eventos en un pipeline), y el evento crudo se escribe en PostgreSQL en un hilo aparte, fuera de la solicitud. Por qué: valores y mecanismo distintos. Alcance: las cifras y la oración del conteo de viajes. La explicación (16 + 4) × 124 ms deja de cuadrar con la medición: corregir esa oración.
- **Verificación del despliegue, ítem "Agente real"** (`pruebas.tex`, lista `description`). Dice: crítico a los 34,2 s y confirmación a los 38,0 s. Correcto con la release de la instancia (`7879c08`): crítico a 33,8 s y confirmación a 44,3 s. Por qué: la instancia corre otra release. Alcance: las dos cifras. El resto del ítem (Keycloak, reversión) no se re-verificó con el mismo detalle: ver §7.

### 11.5 Evaluación del modelo sin etiquetas

- **Detectores evaluados** (`pruebas.tex:280`). Dice: "evalúa los dos detectores del camino por defecto, Isolation Forest y la detección de novedad". Correcto: el camino por defecto tiene además el detector de exposición (3d). Alcance: la cifra "dos" y la enumeración. Alternativa mínima: acotar la frase a "los dos detectores aprendidos" [inferido].
- **Tabla 11.VII, columna Lectura, fila del IF sin calibrar**. Dice: "La baja al 1,81 % del camino por defecto". Correcto: 1,06 %. Alcance: la cifra. Los valores 16,59 % y 58,5 % requieren corrida por D5 (§7).
- **Tabla 11.VIII (`tab:metas-modelo`)**:
  - FP en alto en DEV: 1,81 % (p90 5,19 %) → 1,06 % (p90 2,13 %).
  - HOLDOUT "(camino por defecto)": la corrida es de la configuración sin D1, D5 ni 3d. Alcance: la etiqueta de la fila, o una nueva corrida HOLDOUT (decisión del autor, §7).
  - Estabilidad 1,55 % / 1,21 %: medida sin D1 ni 3d; requiere corrida.
  - Latencia p95: 13,5 → 13,33 ms.
  - Nube: 3 110 → 2.770 ms.
- **Párrafo "Resultado de la versión 1"** (`pruebas.tex:338`). Dice: "el ruido … bajó del 5,59 % (versión 1) al 1,81 % en DEV, con 1,05 % en HOLDOUT". Correcto: 1,06 % en DEV; 1,05 % en HOLDOUT corresponde a otra configuración. Alcance: la cifra de DEV y el alcance de la de HOLDOUT.

### 11.6 Revisión de modelos con datos reales

- **Tabla 11.IX (`tab:efecto-default`), columna del vigente**. Dice: encabezado "Vigente: IF sin país + regla de ubicación + novedad informativa"; FP 1,81 % / 5,19 %; alertas 111 / 0; estabilidad 1,55 % / 1,21 %. Correcto: el vigente incluye D1, D5 y 3d; FP 1,06 % / 2,13 %; alertas 65 / 0; estabilidad requiere corrida; frío 10,00 % (igual). Alcance: el encabezado y las cifras.
- **Revisión de las alertas** (`pruebas.tex:387-389`). Dice: "El etiquetado es provisional: lo hizo un solo etiquetador, sin confirmación de un analista externo"; "la precisión provisional es de 14 de 111 (12,6 %)". Correcto: la analista revisó los 403 casos (confirmó 389 y corrigió 14; kappa 0,870 con la propuesta). Con tres rondas (1.190 casos, 22 positivos), el camino por defecto da TP 13 / FP 52 / FN 9: precisión 0,200 (Wilson 0,12–0,31), recall 0,591. Sigue siendo juicio de triage de una sola analista, no verdad de ataque. Por qué: lo de "sin analista" es falso y la precisión es otra. Alcance: la frase del etiquetador y la cifra 14 de 111 → 13 de 65. Las cifras de la configuración con novedad al nivel (14 de 162) pueden quedar como dato de ese momento.
- **Evaluación única en HOLDOUT** (`pruebas.tex:395-397`). Dice: "El camino por defecto final se evaluó una sola vez sobre HOLDOUT". Correcto: la evaluación corresponde a la configuración sin D1, D5 ni 3d. Alcance: la expresión "camino por defecto final".
- **Mejoras evaluadas** (`tab:mejora-modelos` y la oración siguiente). Dice: "Ninguna mejora del modelo se promovió: los artefactos finales son idénticos a los iniciales (SHA-256, 15 de 15 archivos)". Correcto: D1, D5 y 3d están en el camino por defecto y 3b está disponible por API. El conjunto vigente difiere del registrado en `config_score_hibrido.json` (14 de 15 idénticos), y el IF no cambia. Por qué: la oración afirma que nada se promovió. Alcance: filas nuevas en la tabla existente para D1, D5, 3d y 3b (contenido en §6 de `docs/implementacion_20261208/cierre.md`), y acotar la oración a las mejoras de compartición, frío y ablación.

### 11.7 Evaluación del camino por defecto

- `pruebas.tex:450`. Dice: "la tasa de falsos positivos en nivel alto es del 1,81 %, con un percentil 90 semanal de 5,19 % y un 0,10 % en crítico; sobre HOLDOUT … es del 1,05 % …; la configuración anterior, del 2,66 %". Correcto: 1,06 % y 2,13 %; crítico requiere corrida; HOLDOUT de otra configuración; la configuración sin D1, D5 ni 3d da 1,81 %, y la de IF con país y novedad al nivel, 2,66 %. Alcance: las cifras y el alcance de HOLDOUT.

### 11.9 Decisiones tomadas a partir de los resultados (Tabla 11.XI)

- **Fila de `localhost`**. Dice: "(fenómeno distinto de los 3,1 s medidos en la nube)". Correcto: 2,8 s (p95 2.769,8 ms). Alcance: la cifra.

### 11.10 Limitaciones de las pruebas

- **Frontend**. Dice: "Las 35 pruebas del frontend cubren el 34,9 % de sus líneas". Correcto: 112 pruebas, 98,3 %. Alcance: las cifras.
- **Etiquetas**. Dice: "La evaluación del modelo carece de etiquetas: no hay recall medible en datos del dominio". Correcto: hay etiquetas de triage de una analista sobre DEV (recall 0,591 frente a ese juicio); no hay etiquetas de ataque. Alcance: "carece de etiquetas" → "carece de etiquetas de ataque".
- **HOLDOUT**. Dice: "una sola vez con el camino por defecto final". Alcance: igual que en 9.3.
- **Duración de la regresión**. Dice: "en unos 22 minutos". Correcto: 1.572 s (unos 26 minutos). Alcance: la cifra.

### 14.2 Resultados principales

- `chapters/conclusiones.tex:43`: "percentil 95 de latencia de cómputo de 13,5 ms" → 13,33 ms.
- `conclusiones.tex:47`: "bajó del 5,59 % de la versión 1 al 1,81 % en DEV, con un 1,05 % en la única evaluación sobre HOLDOUT" → 1,06 %; HOLDOUT de otra configuración.

Estas cifras también aparecen en el Resumen/Abstract y en el capítulo 11.

### Resumen / Abstract

- `chapters/summary.tex:5` y `chapters/abstract.tex:5`:
  - "1,81 % en el conjunto de desarrollo" → 1,06 %.
  - "1,05 % en una única evaluación sobre el conjunto reservado": de otra configuración (alcance como en 11.5).
  - "percentil 95 de 13,5 ms" → 13,33 ms.
  - "Las 801 pruebas automatizadas" → total actual (requiere confirmar el conteo).

## 5. Filas candidatas para la Tabla 11.XI

Ninguna. Las decisiones sobre D1, D5, 3d y 3b se registran en la tabla de mejoras evaluadas (11.6), y la Tabla 11.XI solo necesita la corrección de cifra indicada en §4.

## 6. Sin ubicación

Afirmaciones incorrectas fuera de las secciones de la lista (mismo cambio que su sección de origen):

- `chapters/chapter02.tex:289` (comparación del estado del arte): "FPR en nivel alto: 1,81 % en DEV y 1,05 % en HOLDOUT" → 1,06 %; HOLDOUT de otra configuración.
- `conclusiones.tex:24-32` (cumplimiento de objetivos):
  - fila 2: 1,81 %;
  - fila 3: 13,5 ms y 3,1 s;
  - fila 9: 801 / 563 / 203 / 35, frontend 34,9 %.
- `conclusiones.tex:61-63` (valor del sistema): 1,81 %; "14 de 111 con el vigente (12,6 %)"; "con un solo etiquetador".
- `conclusiones.tex:72` (trabajo futuro): "hacer confirmar por un analista externo el etiquetado provisional". El etiquetado ya está revisado por una analista; lo pendiente es un segundo analista.
- `conclusiones.tex:81`: "agregar un límite de intentos en el inicio de sesión del panel". Existe por usuario; falta por dirección.
- `pruebas.tex:526-528` (síntesis del capítulo 11): 801 / 563 / 203 / 35; "La integración continua no se ejecuta …"; 3,1 s y "unos 20 viajes"; 1,81 %.
- `chapters/e50_uml.tex:80`: "implementaciones para el proveedor simulado, Keycloak y Microsoft Entra ID". El proveedor simulado (`iam_mock`) no existe; quedan Keycloak y Entra (`8a25f6e`, `api/app/scoring/iam_providers.py`). Revisar también el diagrama `docs/diagramas/04c_clases_api_iam_auth.tex`.

Cambios del código que no vuelven incorrecta ninguna afirmación:

- Coalescencia de procesos de consola en el agente (`a4fb688`, `agent/collectors.py`, `agent/config.py`). La frase de 10.2.1 sobre los navegadores sigue siendo correcta. No requiere cambio.
- Parámetro `archivos_abiertos` en los eventos de red (`f1dc6ec`, `agent/collectors.py:515-539`). Sigue siendo metadato; la tabla 9.4 sigue siendo correcta. No requiere cambio.
- `_deny_vigente` confirma la denegación leyendo la ACL en procesos elevados (`691f8c6`, `agent/enforcement.py`). No requiere cambio.
- Escritura atómica del buffer del agente, SET de uids para `GET /usuarios`, `/health` con estimación del conteo y TensorFlow en `requirements-lstm.txt` (`821991d`). No requiere cambio.
- Eventos crudos en un hilo aparte solo en la instancia (`7879c08`, `api/app/scoring/history_store.py`). Se pierden los encolados si el proceso muere. No vuelve falsa ninguna afirmación de 10.5. No requiere cambio.
- Variantes medidas y apagadas por flag: `SCORING_CALIBRACION_SIEMPRE`, `SCORING_DECAY_SIN_DILUIR`, crítico con dos señales y umbral de arranque propio (`f1dc6ec`, `47eed77`, `6b3b7d7`). El camino por defecto no cambia. No requiere cambio.
- Rondas 3 a 5 de etiquetado, A1 (alto solo por score) y regla de identidad: resultados negativos, sin cambios en el sistema. No requiere cambio.
- D5 (percentil con rango medio, `0deb690`): no hay frase sobre empates en el documento. No requiere cambio.
- Cuentas de servicio declaradas (3b): el criterio de 9.2 sobre cuentas de servicio en producción sigue siendo correcto. Afecta 10.2.7 (endpoints) y 9.5 (claves), ya listados. No requiere cambio adicional.
- `diag/ci-hello`: sin efecto en el producto. No requiere cambio.

## 7. No verificado

- **Artefactos de modelo en la raíz de este checkout.** `scripts/models/isolation_forest.joblib` (`8de93898…`) e `models/score_hibrido/iso_train_reference.pkl` (`95d41f57…`) son los del IF con país (iguales a `data/sandbox/20261207/raiz_vieja/`): el modelo usa `n_distinct_countries` en 189 de 9.850 cortes, y el vigente, en 0. El vigente (`18dd0620…`, `6c92437f…`) está en `data/sandbox/20261207/aws/release/`, que es la release del cierre de mejoras. Su `config_score_hibrido.json` no tiene `puerta_linea_base`: no debe copiarse sobre el versionado. Las cifras de este relevamiento salen de corridas con el IF vigente (`data/benchmark/ampliado/integridad_*.json`, `gate_vigente_vs_vigente.json`). La regresión y el ensayo de la demo corridos en este checkout después de la copia de datos no confirman el modelo vigente [inferido]. Falta `models/score_hibrido/markov_reference.json`.
- **Crítico en DEV del camino por defecto** (documento: 0,10 %). Sin artefacto. Comando: `python scripts/benchmark/puntuar.py --tag crit_default` con los artefactos vigentes, y luego la proporción de días DEV en `critico`.
- **Estabilidad dentro del día con D1 y 3d.** El script de replay (`n1/replay.py`) no está versionado ni en el árbol. Requiere reconstruirlo o pedir la medición.
- **IF sin calibrar y concentración top 5 con D5.** Comando: `python scripts/benchmark/puntuar.py --tag iso_solo` en modo IF solo [inferido: el script original `n4/iso_solo_scores.py` no está en el árbol].
- **Cuantil móvil de novedad (4,61–4,64 %; 0,99–1,02 %).** Sin artefacto ni documento localizado en el repositorio.
- **HOLDOUT del camino actual.** Exige un cuarto uso de HOLDOUT (`python scripts/benchmark/puntuar.py --holdout`). Es una decisión del autor.
- **Conteo exacto de pruebas.**
  - API: `cd api; SCORING_FAKE_REDIS=1 SUPABASE_DB_URL= python -m pytest --collect-only -q`.
  - Agente: `python -m pytest agent/tests --collect-only -q`.
  - Frontend: `cd frontend; npm test`.
  - Las cifras 596 / 233 / 112 son declaradas.
- **Cobertura de la API** (líneas, combinada y CI limpia 86,48 %). Comando: `powershell scripts/cobertura_local.ps1` y el job `api` sobre copia limpia.
- **RNF-02 con el agente actual.** Comando: `python scripts/evidencia/bench_rnf02_agente.py --name agent.main --duration 1800 --csv rnf02.csv`, con el agente en `--dry-run-enforcement`.
- **Demostración sin cambio de país (89,50).** No re-medida con el mismo montaje (agente real, `demo_exfil.py` guion largo). Comando: `python scripts/demo_exfil.py` con el agente vivo y sin `--vpn`.
- **Rendimiento secuencial local (78,5 eventos/s).** No está en el artefacto `bench_rnf01_resultado_iso_20261209.json`.
- **Ítems de la verificación del despliegue distintos de la demo** (rearranque 43,3 s, suite en la instancia 506 / 4 / 7). No re-medidos con la release actual de la instancia.
