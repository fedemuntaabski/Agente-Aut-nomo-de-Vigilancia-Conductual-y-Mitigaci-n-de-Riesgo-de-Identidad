# Revisión de modelos, tercer modelo, reentrenamiento y datasets reales (2026-10-28)

Rama `analysis/piloto-optc-controles` (revisión) y `analysis/metricas-reales` (`/goal`). Esta carpeta junta todo lo de la revisión pedida el 28/10: si IsolationForest y el autoencoder LSTM están bien planteados, qué tercer modelo conviene, cómo está el reentrenamiento, qué limita las métricas (ROC-AUC, recall) y cómo avanzar con datasets **reales, nunca sintéticos**.

**Alcance:** análisis, documentos y un prototipo medido del tercer modelo (`12_resultados_markov.md`, solo lectura). No se reentrenó nada, no se tocaron artefactos de producción (`scripts/models/*`, `models/score_hibrido/*`, `data/feature/*`, `data/processed/*`). Los experimentos quedan planificados en `10_plan_goal.md` para correr con `/goal`.

**Marcas:** [V] = cifra verificada en una corrida anterior, con su fuente; [I] = inferencia o propuesta sin medir.

## Índice

| archivo | contenido |
|---|---|
| `00_supuestos_y_dudas.md` | Supuestos tomados y preguntas abiertas al autor |
| `01_decisiones.md` | Registro de decisiones (tomadas y propuestas) |
| `02_metricas_antes_despues.md` | Métricas vigentes con fuente, qué es válido bajo "no sintético", columnas "después" a completar |
| `03_analisis_isolation_forest.md` | Diagnóstico de IsolationForest |
| `04_analisis_lstm_autoencoder.md` | Diagnóstico del autoencoder LSTM |
| `05_analisis_hibrido.md` | Combinación, decaimiento, regla de piso, baseline personal |
| `06_tercer_modelo_alternativas.md` | Alternativas evaluadas y recomendación |
| `07_reentrenamiento.md` | Revisión del pipeline automático (RF-20/21) |
| `08_datasets_reales.md` | Cómo conseguir métricas con ataques reales |
| `09_ideas_y_riesgos.md` | Ideas sueltas y riesgos |
| `10_plan_goal.md` | Prompt `/goal` listo para pegar |
| `13_ecod_y_umbral_movil.md` | Segunda alternativa medida (ECOD, redundante con ISO) y umbral por cuantil móvil (FPR 5,3 % sin etiquetas) |
| `14_eficiencia_cpu_gpu.md` | CPU vs GPU: por qué no conviene la GPU y dónde está la ganancia real |
| `19_revision_usuarios_clue.md` | **Revisión de usuarios de CLUE**: 12 "cuentas de servicio" con 83 % de los eventos, clasificación por volumen y no por comportamiento, víctimas automáticas en el benchmark |
| `20_datasets_alternativos_livianos.md` | **Otro dataset real y liviano**: LANL 2015 (CC0, red team real, 7,2 GB) y SEA de Schonlau |
| `12_resultados_markov.md` | **Medición del tercer modelo (Markov en línea)**: iteraciones, S1, OpTC, decisión |

### `/goal` de métricas reales (rama `analysis/metricas-reales`, 28/10)

| archivo | contenido |
|---|---|
| `11_protocolo.md` | Protocolo fijado antes de medir (F1, F1b, F3, F4, F4b, F5) y su enmienda 1 |
| `21_inventario_datos.md` | Inventario con SHA-256 de OpTC, LANL y SEA; qué falta descargar de OpTC |
| `15_markov_afinado.md` | F1: grilla de 48 variantes; gana orden 2 + franja + 90 días (AUC S1 0,85); máximo de percentiles con ISO |
| `15b_usuarios_clue.md` | F1b: clasificación por comportamiento detrás de flag, métricas sin víctimas automáticas, FPR por patrón |
| `16_markov_api.md` | F2: Markov en la API detrás de `SCORING_TERCER_MODELO=markov`; pipeline completo en DEV, tests, regresión y demos |
| `17_reentrenamiento_corregido.md` | F3: pipeline en 16 GB, corte fijo, determinismo, gate real detrás de flag |
| `18_optc_ampliado.md` | F4: extracción y ground truth hechos; comparación en espera de Día 1 y benignos |
| `18b_lanl.md` | F4b: LANL 2015, red team real; Markov no detecta credenciales robadas, la rareza de destino sí |
| `18c_sea.md` | F4c: SEA salteado (etiquetas construidas, sin licencia) |
| `23_validacion_umbral_movil.md` | F5: umbral por cuantil móvil confirmado en LANL HOLDOUT |
| `22_revision_iso_lstm.md` | Respuesta al pedido del autor: ¿ISO y LSTM están bien planteados? |
| `11f_protocolo_goal6.md`, `49b_bitacora_goal6.md` | Sexto `/goal`: protocolo y bitácora |
| `50_tercer_modelo.md` | Novedad de recurso como tercer modelo |
| `51_retiro_lstm.md` | Juicio en LANL 2017 e implementación del retiro |
| `52_oscilacion.md` | La oscilación viene del piso Markov |
| `53_reentrenamiento_sin_lstm.md` | Pipeline sin Fase5 |
| `54_veredicto_goal6.md`, `55_plan_goal_7.md` | Veredicto y plan siguiente, reescrito el 31/10 |
| `56_guide.md` | Ficha de GUIDE: incidentes reales etiquetados; qué sirve y qué no |

## Séptimo `/goal` (31/10)
Plan `55_`, protocolo `11g_`, bitácora `55b_`, resultados `58_` a `61_`, veredicto `57_`. Etapa de modelos cerrada.

## Octavo `/goal` (31/10)
Plan `62_`, protocolo `11h_`, bitácora `62b_`, resultados `63_cierre_pendientes.md`: replay real completo sin diferencias, O4 en todo DEV, gate sin novedad.

## Noveno `/goal` (31/10)

Hecho. Protocolo `11i_`, bitácora `65b_`, estado `65c_`. Resultados: `66_markov_retiro.md`, `67_gate_novedad.md`, `68_cola_cuenta.md`, `69_novedad_popularidad.md`, `70_senal_agente.md`, `71_iso_host.md`, `72_pasada_lanl2017.md`. Veredicto `73_veredicto_goal9.md`. Próximo plan `74_plan_goal_10.md`.

Investigación `64_investigacion_mejoras.md`, plan `65_plan_goal_9.md`, decisiones P-80 a P-88. Reabre la etapa de modelos: LANL 2015 fuera, Markov a retirar si pasa el criterio, señal nueva del agente, cola por cuenta y gate alineado.

## Etiquetado ciego de CLUE DEV (11 al 13/11)

Hecho; falta la confirmación del analista. Plan `76_plan_etiquetado.md`, protocolo `11j_protocolo_etiquetado.md` (reemplaza a `48b_`), bitácora `76b_`, estado `76c_`. Resultado **provisional** `77_etiquetado_resultado.md`; datos en `etiquetado/` (`etiquetas_claude.csv`, `clave.csv`, `cruce.md`, `planilla_analista.csv`). Siguiente: `78_plan_confirmacion_etiquetas.md`. Decisiones P-97 a P-100.

## Conclusión en cinco líneas

1. **IsolationForest está bien planteado** para el dominio CLUE; tiene defectos corregibles (zona horaria, scaler, país como interruptor, corte temporal dinámico) pero es el que sostiene la detección.
2. **El LSTM no cumple su función:** no usa el orden de los eventos, depende del país y del volumen, y sin país rinde cerca del azar. Promediarlo con ISO baja el AUC.
3. **Tercer modelo medido:** perfil de identidad por usuario (Markov en línea sobre tipos de evento, razón de verosimilitud contra la población). En sustitución de cuenta con historiales reales (S1 DEV) llega a ROC-AUC 0,69/0,90 contra 0,58/0,69 del híbrido de producción, y a recall 0,33/0,65 contra 0,13/0,11 con la misma FPR del 5 %. Diferencias significativas. **Reemplaza al LSTM**; se combina con ISO por OR (65 % del presupuesto de FPR para ISO). En DEV supera al sistema actual en los 7 escenarios con la misma FPR. **En HOLDOUT (pasada única) el ordenamiento se confirma (AUC S1 0,91/0,71 contra 0,70/0,59), pero el OR con umbrales fijos de DEV da 6,7 % de FPR contra 3,7 %: no confirma.** Los umbrales tienen que calibrarse por cuantil sobre días recientes.
4. **Métricas válidas sin sintéticos:** en CLUE, S1 (intercambio de historiales reales, aceptado por el autor) y la FPR sobre días reales. S2/S3 quedan como sensibilidad. Para ataques reales del dominio Windows hace falta OpTC ampliado (red team humano, ~40 hosts atacados).
5. **El reentrenamiento automático tiene problemas concretos**: probablemente no entra en 16 GB (no activa `PFI_LOW_MEM`), reescribe los notebooks versionados, su gate se apoya en escenarios sintéticos y se bloquea con cualquier dato nuevo.
