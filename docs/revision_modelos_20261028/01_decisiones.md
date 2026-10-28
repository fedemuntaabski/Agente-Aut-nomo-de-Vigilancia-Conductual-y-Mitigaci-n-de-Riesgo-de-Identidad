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
| P-14 | **Tomada (28/10):** no adoptar aislada la corrección de la fuga de scalers de v1 (`sct`): −0,009 de AUC frente al v1 reentrenado, FPR igual; sumarla al próximo reentrenamiento que cambie el modelo | Adoptarla ya | Sin ganancia medida | `07_reentrenamiento.md`, actualización 28/10 |
| P-19 | **Tomada en DEV (28/10, F1):** variante del Markov = orden 2 + franja de 6 h + ventana de 90 días, α 1, mínimo 3 días; combinación con ISO = máximo de percentiles calibrados (OR con reparto parejo) | prototipo orden 1; promedio; OR 65/35 | Criterio único fijado en `11_protocolo.md` §1: AUC media S1 0,848 contra 0,795 del prototipo (S1 similar +0,135, IC sin 0), FPR proxy 3,1 %. Markov invierte S2 (sensibilidad) y por eso no puede ir solo | `15_markov_afinado.md` |
| P-13 | El autor autoriza (28/10) a ampliar el `/goal` con todo lo que mejore el modelo, documentando cada cambio y con commit + push tras cada avance | — | — | mensaje del autor |

Cada propuesta, si el autor la acepta, se pasa a "tomada" con fecha y se refleja en CLAUDE.md en el mismo cambio que la implemente (regla 7 del flujo de trabajo de CLAUDE.md).
