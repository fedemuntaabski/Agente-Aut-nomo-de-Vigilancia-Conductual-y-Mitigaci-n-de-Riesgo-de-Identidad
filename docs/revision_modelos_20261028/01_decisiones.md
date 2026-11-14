# Registro de decisiones

Formato: ID, fecha, estado (**tomada** = vigente en el repo; **propuesta** = recomendación de esta revisión, pendiente del autor), decisión, alternativas consideradas, motivo, evidencia.

## Decisiones previas vigentes (contexto)

| ID | fecha | estado | decisión | motivo | evidencia |
|---|---|---|---|---|---|
| D-01 | 2026-10-08 | tomada | Mantener set v1 (ISO + LSTM del 02/09), promedio 0,5, decaimiento 3 días, umbrales 40/70/90 | Ningún candidato superó al vigente en DEV/TEST sin romper demo o carga de alertas | `docs/analysis/informe_final_modelos.md` §6, §10 |
| D-02 | 2026-10-08 | tomada | No promover modelos v2 (sin país, split temporal, hora Viena) | Ganancia en S2 circular con el escenario; pierde en S1; FPR 7,3 % vs 5,6 % | `modelos_v2_20261008.md`; gate `gate_v2_vs_vig.log` |
| D-03 | 2026-10-08 | tomada | Gate RF-21 de no inferioridad sobre benchmark DEV | El criterio anterior no medía detección | `informe_final_modelos.md` §7 |
| D-04 | 2026-10-23 | tomada | OpTC solo para evaluación de transferencia; no reentrenar | 3 positivos; prueba de brecha de dominio | `piloto_optc_20261023.md` |
| D-05 | 2026-10-23 | tomada | Seguir en CPU para el LSTM | 67 k parámetros; ganancia GPU incierta, no determinista | `auditoria_notebooks_20261023.md` §5 |

## Decisiones propuestas en esta revisión

| ID | decisión propuesta | alternativas | motivo | evidencia / cómo verificar |
|---|---|---|---|---|
| P-01 | **Tomada (28/10, criterio del autor):** S1 (intercambio de historiales reales) cuenta como métrica con datos reales, rotulada; **S2/S3 pasan a ensayo de sensibilidad**, fuera de las métricas principales | (a) mantenerlos rotulados como hoy; (b) aceptar S1 como real | Regla del autor: nada sintético | `metricas_alternativas_sin_sinteticos_20261018.md` §2 |
| P-02 | Obtener métricas con etiquetas reales empezando por **OpTC ampliado** (más rangos de hosts, ~40 hosts atacados en 3 días) | RUU (acuerdo), TWOS (sin confirmar), LANL (solo auth) | Único dataset real con ground truth que se baja sin trámite | `data/OpTCRedTeamGroundTruth.pdf`; `08_datasets_reales.md` |
| P-03 | **Un modelo por dominio** (CLUE nube / host Windows), no mezclar en un solo entrenamiento | Mezclar CLUE + OpTC + `eventos_crudos` en un único ISO | Escalas incompatibles: mediana OpTC 3.780 eventos/uid-día, CLUE nunca llega; FPR 75 % al transferir | `piloto_optc_20261023.md` controles A/B |
| P-04 | **Tomada por delegación del autor (28/10), condicionada a la medición:** el perfil de identidad por usuario (Markov) **reemplaza** al LSTM en el score híbrido si en OpTC DEV supera al LSTM (ROC-AUC, recall a FPR 5 %) y en CLUE no empeora la FPR proxy en más de 0,01. El LSTM no se borra: queda detrás de flag como respaldo. Si Markov no gana, se mantiene el LSTM y se documenta | Sumarlo como 3er componente; ECOD; AE denso; peer groups | Sumar un componente débil diluye al bueno (híbrido S3 0,80 vs ISO 0,90); tres componentes promediados diluyen más; Markov cubre el mismo rol (secuencia) usando el orden de verdad | `04_analisis_lstm_autoencoder.md`, `06_tercer_modelo_alternativas.md` |
| P-05 | Features por **tasa y relativas al propio usuario** (eventos/hora activa, z contra historial) en el modelo de dominio host | Conteos absolutos (v1) | Conteos absolutos no transfieren entre dominios | Control A/normalizado OpTC (no alcanza solo; combinar con reentrenar en dominio) |
| P-06 | Fijar el **corte temporal** como parámetro del reentrenamiento (no p80 dinámico) | Evaluar sobre días DEV posteriores al corte del candidato | Con ~28 usuario-días nuevos el gate rechaza todo por fail-safe | `sesion_s6b_verificacion_20261008.md` A1 |
| P-07 | Reentrenamiento automático con `PFI_LOW_MEM=1` y salida a directorio de corrida (no `--inplace`) | Dejarlo como está | Fase3 sin el flag supera 16 GB [I]; `--inplace` ensucia git | `07_reentrenamiento.md` |
| P-08 | Gate RF-21 basado en **datos reales**: FPR proxy en días limpios + detección en OpTC/RUU cuando existan; S2/S3 solo como chequeo de regresión secundario | Mantener gate actual | Regla "nada sintético" | `07_reentrenamiento.md` §4 |
| P-09 | Precision@k por **revisión de analista** sobre alertas reales de CLUE como única precisión real posible dentro de CLUE | No medir precisión | CLUE no trae etiquetas | `metricas_alternativas_sin_sinteticos_20261018.md` #3 |
| P-10 | Regla explícita de **ubicación** en el motor de decisión, separada de los modelos | País dentro de features (v1) | El país decide la detección operativa, no el comportamiento | `informe_final_modelos.md` §9.1 |

| P-11 | **Tomada (28/10):** el perfil Markov debe ser **en línea** (actualización incremental), no congelado al entrenar | Perfil fijo al corte | Con perfil fijo: AUC S1 disímil 0,34 y FPR 38 %; en línea: 0,90 y 2,7 % | `12_resultados_markov.md` §2 |
| P-12 | **DEV sí, HOLDOUT no confirma por FPR (28/10):** el OR de umbrales absolutos da FPR 6,7 % contra 3,7 %; el AUC de Markov sí se confirma (0,91/0,71 contra 0,70/0,59). Rediseño: umbrales por cuantil móvil con FPR objetivo, a validar en OpTC o en un split nuevo. Propuesta original: combinar ISO y Markov como **detectores independientes con OR**, 65 % del presupuesto de FPR para ISO; supera al híbrido actual en los 7 escenarios con FPR 5,0 % contra 4,6 % | Promedio (diluye: recall 0,65 → 0,45), máximo de rangos | Promedio con un componente débil ya dañó al híbrido actual | `12_resultados_markov.md` §3, §5 |
| P-15 | **Tomada (28/10):** ECOD no es tercer modelo (S1 0,54/0,72 vs Markov 0,69/0,90; S2/S3 ≈ ISO); queda como reemplazo explicable de ISO a futuro | — | Redundante con ISO | `13_ecod_y_umbral_movil.md` §1 |
| P-16 | **Tomada en DEV (28/10), falta validar en datos nuevos:** OR ISO/Markov con umbral por cuantil móvil 30-90 días; FPR 5,25-5,32 % para un objetivo de 5 % sin etiquetas, y supera al híbrido en los 7 escenarios | Umbral absoluto (falló en HOLDOUT) | Deriva de FPR | `13_ecod_y_umbral_movil.md` §2 |
| P-17 | **Tomada (28/10):** no invertir en GPU; eficiencia vía reemplazo del LSTM (−35-55 % del pipeline, sin TF en scoring) y `PFI_LOW_MEM` en el scheduler | Medir GPU en WSL2 | GPU solo sirve al LSTM, que sale | `14_eficiencia_cpu_gpu.md` |
| P-18 | **Propuesta (28/10):** clasificar usuarios de CLUE por comportamiento, no por total de eventos (U-1), en el próximo reentrenamiento; reportar FPR separada por patrón humano/automático (U-3) | Mantener corte de 500.000 | 4 cuentas excluidas son humanas y 14 "válidas" son automáticas; FPR humana 5,1 % vs 0,9 % automática | `19_revision_usuarios_clue.md` |
| P-20 | **Tomada (28/10, F1b):** regla de clasificación por comportamiento en `_score_common.clasificar_comportamiento` (5 condiciones de máquina), aplicada en Fase2 solo con `PFI_CLASIFICACION=comportamiento`; se usa en el próximo reentrenamiento | corte por volumen (500.000) | 4 humanos intensos entran a train y 12 automáticos salen; FPR del candidato para personas 4,9 % | `15b_usuarios_clue.md` |
| P-21 | **Implementada detrás de flag (28/10, F2), default sin cambiar:** Markov en la API con `SCORING_TERCER_MODELO=markov`; sin perfil (< 3 días) el score es ISO como en v1; con perfil, máximo calibrado por nudos; LSTM apagado con el flag | calibrar también el ISO solo (rompía la demo) | DEV con pipeline completo: FPR 4,4 % contra 5,6 %, S1 0,59/0,36 contra 0,11/0,12; S2 (sens.) cae a la mitad: decidir antes de cambiar el default | `16_markov_api.md` |
| P-22 | **Confirmada en datos nuevos (28/10, F5):** umbral por cuantil móvil (ventana de 7 días, presupuesto repartido) en LANL HOLDOUT: FPR 4,61-4,64 % para objetivo 5 % y 0,99-1,02 % para 1 % | umbral absoluto | Criterio del protocolo cumplido en los dos splits | `23_validacion_umbral_movil.md` |
| P-23 | **Hallazgo (28/10, F4b):** el Markov no detecta credenciales robadas en LANL (HOLDOUT U: Markov − ISO −0,20 [−0,30; −0,11]); la rareza de destino sí (recall 0,47 con FPR 5 %, casi el triple que ISO). P-04 se acota a sustitución de cuenta. **Propuesta:** sumar "novedad por usuario" al OR (decide el autor) | dejar solo ISO + Markov | Red team real; HOLDOUT una sola pasada | `18b_lanl.md` |
| P-14 | **Tomada (28/10):** no adoptar aislada la corrección de la fuga de scalers de v1 (`sct`): −0,009 de AUC frente al v1 reentrenado, FPR igual; sumarla al próximo reentrenamiento que cambie el modelo | Adoptarla ya | Sin ganancia medida | `07_reentrenamiento.md`, actualización 28/10 |
| P-19 | **Tomada en DEV (28/10, F1):** variante del Markov = orden 2 + franja de 6 h + ventana de 90 días, α 1, mínimo 3 días; combinación con ISO = máximo de percentiles calibrados (OR con reparto parejo) | prototipo orden 1; promedio; OR 65/35 | Criterio único fijado en `11_protocolo.md` §1: AUC media S1 0,848 contra 0,795 del prototipo (S1 similar +0,135, IC sin 0), FPR proxy 3,1 %. Markov invierte S2 (sensibilidad) y por eso no puede ir solo | `15_markov_afinado.md` |
| P-13 | El autor autoriza (28/10) a ampliar el `/goal` con todo lo que mejore el modelo, documentando cada cambio y con commit + push tras cada avance | — | — | mensaje del autor |
| P-24 | **Implementada detrás de flag (28/10, segundo `/goal`, G1), informativa:** detector de novedad por usuario (`SCORING_DETECTOR_NOVEDAD=1`): destino de red, proceso y carpeta nuevos en 90 días, explicación "primer acceso a X"; no cambia score ni nivel | enchufarlo al máximo calibrado | LANL T DEV: la novedad de **proceso** no aporta sobre la rareza de destino (combinación − rareza +0,017 [−0,013; 0,051]); la de destino sí (`18b_`) | `28_novedad.md` |
| P-25 | **Implementada detrás de flag (28/10, G2), informativa:** umbral por cuantil móvil en el PDP (`SCORING_UMBRAL_MOVIL=1`), expuesto en `GET /score`; cold start 60,88 | atar `nivel_sugerido` al cuantil | CLUE DEV con el flag Markov: FPR 4,08 % para objetivo 5 % (sin piso), confirma | `29_umbral_movil_api.md` |
| P-26 | **Medida, no aplicada (28/10, G3):** con el flag Markov, quitar el decaimiento recupera parte de S2 (k5 0,12 → 0,15) sin perder S1 ni FPR (4,37 %, 0,601); el OR con reparto fijo del presupuesto (50/50, 65/35) pierde S1 | dejar el decaimiento | `vida_media_dias` es constante de negocio: decide el autor | `30_pipeline_flag.md` |
| P-27 | **Hallazgo (28/10, G6):** los +0,7 puntos de FPR del candidato `comp` son 45 días de **humanos** (máquinas: 0 FP en ambos); con el flag Markov el candidato da FPR 4,59 % y S1 0,59/0,37, igual que con el ISO vigente | — | Re-puntuado de `comp` (`scores_g6_comp`) | `32_promocion_real.md` |
| P-28 | **Implementada detrás de flag (28/10, G6):** `PFI_ORIGEN_REENTRENAMIENTO=clue` reentrena sin mezclar `eventos_crudos` del agente (R-6) | pipeline por dominio (P-03, decide el autor) | — | `32_promocion_real.md` §4 |

Cada propuesta, si el autor la acepta, se pasa a "tomada" con fecha y se refleja en CLAUDE.md en el mismo cambio que la implemente (regla 7 del flujo de trabajo de CLAUDE.md).

## Decisiones del tercer `/goal` (29/10, tomadas por el autor salvo indicación)

| id | decisión | estado | fuente |
|---|---|---|---|
| P-29 | Solo datos reales: borrar todo lo construido (S1-S7, generadores y análisis); gate RF-21 único por FPR real | **tomada** e implementada | `36_` §6 |
| P-30 | Aplicar la migración 011 (RLS en `historial_scores`) | **tomada**, aplicada en Supabase | `LIMITACIONES` §9 |
| P-31 | No agregar runner de tests al frontend | **tomada** | — |
| P-32 | Novedad de destino al nivel: solo medir y recomendar, queda apagada | **tomada** | `38_` |
| P-33 | Markov: solo ISO congela el perfil (la autocongelación duplicaba la FPR) | implementada detrás del flag (corrección de bug) | `43_` |
| P-34 | Markov a producción local (`SCORING_TERCER_MODELO=markov` en el `.env`) | **tomada** el 29/10; EC2 pendiente de aprobación | `34b_` |
| P-35 | No sumar un cuarto modelo: la carencia es la falta de etiquetas; arranque en frío con el Markov en modo poblacional en el próximo `/goal` | **tomada** | `35_` |
| P-36 | Blend personal: medido, sin cambios (decidir `W_PERSONAL_MAX` con los usuarios grandes) | abierta | `40_` |
| P-37 | Oráculo de la regresión: esperar al próximo reentrenamiento o pasarlo a `puntuar.py` | abierta | `41_` |
| P-38 | Promoción desde el planificador: terminó y promovió en sandbox; pasar el candidato a producción | abierta (autor) | `39_` |
| P-39 | Markov poblacional: descartado por el criterio de `11d_` (CLUE) y confirmado en LANL 2017; código apagado, borrarlo lo decide el autor | **tomada** (descarte); abierta (borrado) | `44_`, `46_` |
| P-40 | Calibrar ISO en cobertura parcial (variante B): FPR de frío 11,4 % → 0 % | abierta (autor) | `44_` |
| P-41 | Reparto de α por detector: descartado, no mejora | **tomada** | `46_` |
| P-42 | Datos etiquetados: opciones para decidir | abierta (autor) | `45_` |
| P-43 | LSTM: recomendar retirarlo del default (riesgo casi constante por usuario); no se borra nada | abierta (autor) | `48_` §1 |
| P-44 | Markov: pasa la prueba de orden; se mantiene sin afirmar detección; precision por etiquetado | abierta (autor) | `48_` §2, `48b_` |
| P-45 | Novedad de destino: FPR 2,40 % en host, recomendar prenderla con tope | abierta (autor) | `48_` §4 |
| P-46 | Tareas de más de 4 h pasan a otro `/goal`: blend grande diferido | **tomada** | `47_` enmienda |
| P-47 | Oscilación del nivel durante el día (14,63 % contra 6,21 %): decidir si se trata | abierta (autor) | `48_` §5.1 |
| P-48 | Candidato de sandbox: no pasar a producción por ahora (P-38) | **tomada** el 30/10 | `39_` |
| P-49 | Calibrar ISO en cobertura parcial: no adoptar por ahora, riesgo de ceguera sin etiquetas (P-40) | **tomada** el 30/10 | `44_` |
| P-50 | Borrar el código de `SCORING_MARKOV_POBLACIONAL` (P-39) | **tomada** e implementada el 30/10 | `44_`, `46_` |
| P-51 | Etiquetado: queda preparado para después (P-42) | **tomada** el 30/10 | `48b_` |
| P-52 | Novedad de destino: queda apagada; recomendación escrita, falta definir el tope (P-32, P-45) | **tomada** el 30/10 | `38_`, `48_` |
| P-53 | LSTM: el default de código sigue v1, con Markov por flag; solo se documenta (P-43) | **tomada** el 30/10 | `48_` §1 |
| P-54 | EC2: no se toca (ni Markov ni `SCORING_CONFIG_CACHE_SEG`) | **tomada** el 30/10 | `42_` |
| P-55 | Oráculo de regresión: esperar al próximo reentrenamiento (P-37) | **tomada** el 30/10 | `41_` |
| P-56 | Default de código: ISO + Markov + novedad de recurso; `SCORING_TERCER_MODELO=lstm` = v1 exacto. Revisa P-53 bajo la autorización del 30/10. Solo rama `analysis/datos-reales`; LSTM no se borra | **autónoma**, plan `49_` regla 7 | `51_` |
| P-57 | Novedad de recurso entra por criterio: N1, α 5 %, carpeta nivel 1. Revisa P-52. El α 1 % queda a un parámetro (`SCORING_NOVEDAD_NIVEL_FPR`) | **autónoma**, por regla fijada en `11f_`; a confirmar por el autor | `50_` |
| P-58 | Novedad cuenta recursos de todas las clases, no solo destinos: un solo cuantil por dominio, medido en LANL 2017 "ambos" (3,40 %) | autónoma | `50_`, `51_` |
| P-59 | TensorFlow sigue en `api/requirements.txt`: moverlo cambiaría CI e imagen de EC2 sin necesidad. Verificado que el default arranca sin él | autónoma, conservadora, reversible | `51_` §2 |
| P-60 | O3 (enmienda post hoc a `11f_`) no se implementa: no cumple recall sin caída, aunque lo perdido es azar. Decide el autor | autónoma, conservadora | `52_` |
| P-61 | Regla de memoria: ninguna carrera pesada solapada; F5 corrió en cola serial tras un corte por RAM (0,98 GB) | autónoma | `49b_` |
| P-62 | P-56 a P-59 y P-61 confirmadas; novedad con α 5 % | **tomada** el 31/10 | `50_`, `51_`, `55_` |
| P-63 | Piloto real descartado: no se consiguen participantes. La detección en el agente queda sin medir y se declara | **tomada** el 31/10 | `55_`, `LIMITACIONES_Y_ESTADO.md` §13 |
| P-64 | Merge a `main` fuera del séptimo `/goal`; se decide aparte | **tomada** el 31/10 | `55_` |
| P-65 | Blend de 20 usuarios grandes fuera del plan; `W_PERSONAL_MAX` sigue sin decidirse | **tomada** el 31/10 | `52_`, `55_` |
| P-66 | Revisa P-60: medir O4 (Markov sin piso) detrás de flag apagado antes de decidir sobre O3 | **tomada** el 31/10 | `52_`, `55_` |
| P-67 | GUIDE entra solo para probar acumulación por cuenta, no para entrenar modelos; licencia CDLA-Permissive-2.0 confirmada | **tomada** el 31/10 | `56_` |
| P-68 | El séptimo `/goal` es el último de modelos; después se congelan y se escribe | recomendación aprobada el 31/10 | `55_` |
| P-69 | Criterio de O4: razón recall/alerta en vez de "recall sin caída", escrito sabiendo el resultado y declarado; flag apagado | autónoma, conservadora | `11g_`, `58_` |
| P-70 | Corregir en el default que los días sin recursos entren al cuantil de novedad: la API no implementaba la regla validada (7,08 % contra el techo 5,59 %) | autónoma, reversible; a confirmar por el autor | `59_` |
| P-71 | F2 en dos partes: simulación exacta validada como resultado principal, replay real como comprobación, porque el replay tarda ~3 h | autónoma | `11g_`, `59_` |
| P-72 | En GUIDE decide detectores distintos, por la regla escrita; la suma decaída se reporta como secundaria (enmienda antes de abrir Test) | autónoma | `11g_`, `60_` |
| P-73 | `SCORING_NOVEDAD_DECAIDA` queda apagado y sin recomendación | autónoma | `61_` |
| P-74 | `SCORING_PISO_MARKOV`: default sin cambios; decide el autor | **pendiente del autor** | `58_` |
| P-75 | Etapa de modelos cerrada | cumple P-68 | `57_` |
| P-76 | Replay por shards con el cuantil tomado de `f2a.parquet`: comprueba todo menos el cuantil, que comprobaron F2b y F2c | autónoma, plan `62_` | `11h_`, `63_` |
| P-77 | Se mantiene la recomendación de `SCORING_PISO_MARKOV=0`: 2,98 % contra 5,37 % en CLUE DEV, con el mismo costo de recall declarado. Default sin cambios | recomendación; decide el autor (P-74) | `57_`, `63_` |
| P-78 | Gate RF-21 sin novedad: documentado, no se cambia | **pendiente del autor** | `63_` |
| P-79 | Límite de tiempo del octavo `/goal` levantado | **tomada** el 31/10 | `11h_` enmienda 1 |
| P-80 | LANL 2015 queda **fuera del todo**, ni para orientar: una sola intrusión simulada, casi toda desde un host (Larroche 2026). Consecuencia aceptada: sin recall medible en datos propios | **autor**, 31/10 | `64_`, `65_` F1 |
| P-81 | Markov se retira por flag si A2 pasa el criterio escrito. Reconfirmada sin las cifras de LANL 2015: costo medido, sin evidencia a favor. Reemplaza P-74 si pasa | **autor**, 31/10 | `65_` F2 |
| P-82 | Solo reuso declarado de LANL 2017 31-90 para FPR; nada se presenta como confirmación | **autor**, 31/10 | `65_` F8 |
| P-83 | Telemetría propia con las PC del equipo: se decide después; fuera del noveno `/goal` | **autor**, 31/10 | `64_` |
| P-84 | Prioridad: menos ruido, medible (FPR, oscilación, carga). Reemplaza "más recall", que sin LANL 2015 no se puede medir. El α de novedad no sube | **autor**, 31/10 | `64_` §3, `65_` |
| P-85 | `params` opcionales aditivos en el agente; tipos de evento y features sin cambios. Carpeta y proceso→destino informativos; solo padre→hijo puede llegar al nivel, si pasa su criterio de FPR | **autor**, 31/10 | `65_` F6 |
| P-86 | ISO de host: candidato en sandbox, sin promover | **autor**, 31/10 | `65_` F7 |
| P-87 | El gate RF-21 pasa a evaluar el default completo. Resuelve P-78 | **autor**, 31/10 | `65_` F3 |
| P-88 | Cola por cuenta en API y dashboard de solo lectura, sin cambiar nivel ni acción. Noveno `/goal` sin límite de tiempo, sin bloqueos y reanudable por fase | **autor**, 31/10 | `65_` |
| P-89 | Default A2b, no A2: sin 3 días de historia, ISO sin calibrar. A2 pasaba sus criterios pero dejaba la demo sin crítico. Se pierde el 0 % de frío | autónoma, **a confirmar por el autor** | `11i_` enmienda 2, `66_` |
| P-90 | Gate con el candidato de `g6`, sin reentrenar: el plan pide llegar hasta el gate y el pipeline ya corrió en `53_` | autónoma | `67_` |
| P-91 | Cola por cuenta: 7 días, ≥ 2 clases, flag apagado | por criterio | `68_` |
| P-92 | Popularidad no se implementa: no llega a −20 % en CLUE | por criterio | `69_` |
| P-93 | Padre→hijo informativa: semanas inestables, lectura exigente de ±50 % | por criterio | `11i_` enmienda 1, `70_` |
| P-94 | ISO de CLUE en host, razón 13: limitación grave, sin promover ISO de host | **pendiente del autor** | `71_` |
| P-95 | `.env` local sigue en `markov`: no se toca, lo cambia el autor | autónoma | `66_` |
| P-96 | RNF-02 con el agente corriendo queda para el próximo `/goal`; hay solo un micro | autónoma | `70_` |
| P-97 | Etiquetado ciego de CLUE DEV por Claude: 163 alertas + 240 sin alerta; el analista solo confirma viendo la etiqueta; entrega en CSV + fichas + página HTML. Reemplaza a `48b_` | **autor**, 11/11 | `76_` |
| P-98 | Desvíos del plan de etiquetado: piloto con días previos al corte, severidad 0 para los no revisables, usuarios `low_activity` incluidos, consistencia sobre la mitad sin etiqueta a la vista, `paquete.py` en vez de `fichas.py --html` | autónoma | `76b_` |
| P-99 | Las cifras del cruce se publican como provisionales y con nombres que no son de detección; no se toca modelo ni umbral con ellas | por regla del plan | `77_` |
| P-100 | Qué hacer con la novedad al nivel si el analista confirma 0 de 58 | **pendiente del autor** | `77_` §3, `78_` |
