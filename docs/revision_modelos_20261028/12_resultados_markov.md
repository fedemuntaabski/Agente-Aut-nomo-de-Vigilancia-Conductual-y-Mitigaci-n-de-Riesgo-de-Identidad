# Tercer modelo: medición del prototipo Markov por usuario (2026-10-28)

Script: `scripts/analysis/markov_usuario.py` (`selftest`, `clue`, `clue_online`, `optc`). Solo lectura; salidas en `data/sandbox/20261028/markov/` (gitignorado). SHA-256 de los 9 artefactos registrado antes (`data/sandbox/20261028_hash_inicial.json`) y verificado al final (§6). Todas las cifras [V] salvo marca.

## 1. Modelo

- Por usuario: cadena de Markov de orden 1 sobre los 44 tipos de evento de CLUE, estado inicial por día, suavizado `p(b|a) = (c_ab + α·q_b)/(c_a + α)`, α = 1, `q` = distribución poblacional de tipos de train.
- **Score final (iteración 3): `llr_markov`** = razón de log-verosimilitud media por transición entre el modelo poblacional (todos los usuarios, días ≤ 2021-08-02) y el perfil propio. Si es > 0, el día se explica peor con el perfil propio que con la población.
- **Perfil en línea:** el día *d* se puntúa con todos los días reales anteriores del usuario (mínimo 3), igual que el Welford de producción. Los días de un mundo S1 se puntúan con el perfil **anterior al inicio del ataque T**, así que no ven días reales de la ventana atacada (control de fuga).
- **Control sin orden:** `llr_sin_orden`, la misma razón con la distribución de tipos sin transiciones. Sirve para saber si el orden aporta.

## 2. Iteraciones (qué falló y por qué)

| iteración | score | S1 similar AUC | S1 disímil AUC | FPR proxy | qué pasó |
|---|---|---|---|---|---|
| 1 | z de la NLL media contra la calibración propia (perfil fijo al corte, 20 % final de train para calibrar) | 0,574 | **0,340** | 38,5 % | Invertido en disímil: los donantes disímiles tienen una mediana de **3 eventos/día** contra 65 de los negativos, y los días cortos (login) tienen NLL baja trivial. La FPR es enorme porque el perfil fijo al corte se desactualiza: las ventanas de test llegan hasta 1 año después. |
| 2 | LLR contra la población, perfil fijo | 0,468 | 0,335 | 42,8 % | El LLR corrige la longitud, pero no el envejecimiento del perfil. |
| 3 | **LLR, perfil en línea** | **0,686** | **0,904** | **2,65 %** | Funciona. |
| 3b | ídem, sin fuga de ventana (perfil < T) | 0,686 | 0,904 | 2,65 % | Mismo resultado: no había fuga apreciable. |

Lección: el perfil por usuario tiene que actualizarse en línea. Un perfil congelado en el entrenamiento no sirve para identidad.

## 3. S1 DEV, sin país, mismas filas que el benchmark (`resultados_clue_online.json`)

S1 intercambia eventos **reales** de otro usuario en una ventana de 7 días, con el método de los autores de CLUE-LDS (ver `00_supuestos_y_dudas.md`). El autor lo considera dato real. Víctimas DEV con ≥ 3 días de historia: 60 de 62. Negativos: días limpios post-corte de víctimas DEV (6.039). IC 95 % por bootstrap de víctimas; diferencias pareadas con el mismo remuestreo.

| escenario | Markov (llr) | sin orden | ISO | LSTM | híbrido (decay, prod.) | Markov − híbrido | Markov − sin orden |
|---|---|---|---|---|---|---|---|
| S1 similar | **0,686** [0,611–0,751] | 0,614 | 0,530 | 0,561 | 0,582 [0,510–0,658] | **+0,103** [0,011; 0,200] | +0,072 [−0,036; 0,176] |
| S1 disímil | **0,904** [0,865–0,937] | 0,907 | 0,674 | 0,592 | 0,691 [0,613–0,768] | **+0,213** [0,134; 0,295] | −0,004 [−0,042; 0,042] |
| S1 similar, días ≥ 10 eventos | **0,750** [0,675–0,819] | 0,636 | 0,528 | 0,548 | 0,563 | **+0,187** [0,070; 0,311] | **+0,114** [0,008; 0,211] |
| S1 disímil, días ≥ 10 eventos | **0,901** [0,803–0,969] | 0,916 | 0,475 | 0,738 | 0,754 | +0,147 [0,021; 0,302] | −0,016 |

**Recall con FPR igualada al 5 %** (umbral = p95 de los negativos de cada score; `resultados_recall_combinaciones.json`):

| escenario | Markov | híbrido (decay) | ISO | rango medio ISO + Markov | máx. ISO, Markov | rango medio híbrido + Markov | híbrido en nivel ≥ alto (prod., FPR 4,6 %) |
|---|---|---|---|---|---|---|---|
| S1 similar | **0,334** | 0,133 | 0,048 | 0,168 | 0,148 | 0,173 | 0,122 |
| S1 disímil | **0,648** | 0,107 | 0,037 | 0,445 | 0,349 | 0,411 | 0,100 |

**Lectura.**
- En sustitución de cuenta, el Markov en línea **multiplica el recall por 2,5 a 6** con la misma FPR, y la diferencia de AUC contra el híbrido de producción es significativa en los cuatro cortes.
- **El orden aporta** cuando el donante se parece a la víctima y el día tiene volumen (+0,11, IC sin el 0); cuando el donante es muy distinto, alcanza con la distribución de tipos.
- **Combinar con ISO por promedio diluye** la señal (0,648 → 0,445): repite el problema del híbrido actual. Combinar exige un esquema que no promedie a ciegas (ver §5).

## 4. OpTC (etiquetas reales, 3 positivos; `resultados_optc.json`)

| positivo | Markov z | Markov llr | perfil de host (otras cuentas del equipo) | híbrido | ISO |
|---|---|---|---|---|---|
| 0501\|bantonio 24/09 (11.253 eventos tras deduplicar) | percentil 76,7 | 24,5 | 94,1 | 96,9 | 90,6 |
| 0501\|sysadmin 24/09 | sin historia | sin historia | 44,1 | 28,1 | 75,0 |
| 0501\|administrator 24/09 | sin historia | sin historia | **100** | 6,9 | 0,6 |

- El día de ataque de bantonio queda **por encima de todos sus días benignos** en `z_markov` (0,91 contra un máximo benigno de 0,53), cosa que ISO no logra (99,8 en todos). Pero frente a la población de OpTC queda en el percentil 77 (z) o 24 (llr). Con 4-5 días de historia y 32 usuarios, la población no es una buena referencia.
- Las cuentas sin historia (sysadmin y administrator, las del RDP del atacante) no tienen perfil. El perfil del host pone a administrator en el percentil 100: **una cuenta nueva en el equipo con comportamiento raro** es una señal que hoy ningún modelo usa [I].
- Con n = 3, ninguna cifra de OpTC es concluyente. Hace falta OpTC ampliado (`08_datasets_reales.md`).

## 5. Conclusiones y decisión

1. **El tercer modelo es viable** y cubre el hueco que ISO y el LSTM dejan abierto (sustitución de cuenta).
2. **Se confirma la decisión P-04 (reemplazar al LSTM, no sumar), refinada.** El LSTM aporta poco en S1 (0,56-0,59) y Markov le gana en todos los cortes. Sumar promediando diluye. Propuesta para medir en el `/goal`: **ISO y Markov como dos detectores independientes, cada uno con su umbral calibrado a la FPR objetivo, con alerta si cualquiera dispara** (un OR con presupuesto de FPR repartido), en vez de un promedio. Hay que verificar que no se pierda lo que ISO detecta en S2/S3 (sensibilidad) y medir la FPR combinada en días reales.
3. **Requisito de diseño:** perfil en línea (actualización incremental por evento o por día, como el Welford) y estado por uid en Redis (matriz 45×44 de conteos). Sin cambio del contrato del evento: usa `type` y `time`, que ya llegan.
4. **Cold start:** con menos de 3 días no hay perfil. Para cuentas nuevas conviene un perfil de host o de grupo (§4) [I].

## 6. Combinación ISO + Markov por OR, con todos los escenarios DEV (iteración 4)

`markov_usuario.py clue_online_s2s3` puntúa S2/S3 igual que S1. S2/S3 son **sensibilidad** (sintéticos, rotulados): se miran solo para verificar que la combinación no pierda lo que ISO ya detectaba. Fuentes: `resultados_clue_online_s2s3.json`, `resultados_or_iso_markov.json`, `or_reparto_presupuesto.csv`.

**ROC-AUC por componente** (DEV, sin país): Markov S2 k=2/5/10 0,55/0,60/0,61 y S3 0,53, contra ISO 0,81/0,90/0,91 y 0,93. **Markov no ve volumen ni horario; ISO no ve identidad. Son complementarios.** Excepción: S2_archivos k=10, donde Markov da 0,92 contra 0,66 de ISO, porque la ráfaga de archivos introduce transiciones raras para el usuario.

**OR de detectores** (alerta si ISO o Markov superan su umbral; umbrales repartidos para que la FPR de la unión sea 5 % en los 6.039 negativos DEV). Recall:

| % del presupuesto para ISO | FPR unión | S1 disímil | S1 similar | S2 arch. k10 | S2 k10 | S2 k2 | S2 k5 | S3 |
|---|---|---|---|---|---|---|---|---|
| 20 % | 5,0 % | 0,614 | 0,317 | 0,824 | 0,288 | 0,179 | 0,252 | 0,066 |
| 50 % | 5,0 % | 0,560 | 0,270 | 0,790 | 0,361 | 0,234 | 0,304 | 0,174 |
| **65 %** | 5,0 % | **0,526** | **0,247** | **0,744** | **0,388** | **0,241** | **0,315** | **0,253** |
| 80 % | 5,0 % | 0,459 | 0,200 | 0,630 | 0,391 | 0,239 | 0,332 | 0,334 |
| híbrido de producción, nivel ≥ alto | 4,6 % | 0,100 | 0,122 | 0,082 | 0,190 | 0,142 | 0,182 | 0,228 |

**Lectura.**
- Con 65 % del presupuesto para ISO, el OR **supera al sistema actual en los siete escenarios** con casi la misma FPR (5,0 % contra 4,6 %). En sustitución de cuenta lo multiplica por 2 a 5; en S2 sube entre 1,7 y 2 veces; en S3 queda apenas arriba (0,253 contra 0,228).
- El reparto es una perilla de negocio: más presupuesto para Markov favorece la detección de identidad y más para ISO, la de volumen y horario.
- **Cautela:** el 65 % se eligió mirando DEV (incluidos S2/S3), así que estas cifras son optimistas. Hace falta una pasada única por HOLDOUT con el reparto fijado de antemano (F5 del `/goal`). La diferencia de FPR (+0,4 puntos) también hay que verla en HOLDOUT.
- **Decisión P-12 confirmada:** OR con presupuesto repartido, no promedio. El promedio daba 0,445 en S1 disímil y el OR al 65 %, 0,526; además el OR conserva lo que ISO detecta en S2/S3.

## 7. Pasada única por HOLDOUT (2026-10-28 09:51-09:59, protocolo `11_protocolo_holdout_markov.md`, commit `9d8a59a`)

Salida: `data/sandbox/20261028/markov/resultados_holdout_or.json`, sha256 `dfb131632f87cba595c23c236f52bb0386c58e2b050aeb2ca92757d9cfe780ee`. Marca de uso único: `HOLDOUT_USADO.json`. 49 víctimas HOLDOUT con al menos 3 días de historia (de 57), 5.796 negativos. IC 95 % por bootstrap sobre víctimas.

**Confirmatorio (umbrales fijados en DEV):**

| | ISO OR Markov | híbrido de producción ≥ alto |
|---|---|---|
| **FPR en negativos HOLDOUT** | **6,7 %** [2,5–11,8] | 3,7 % [0,9–8,2] |
| recall S1 disímil | **0,492** [0,382–0,604] | 0,170 [0,084–0,265] |
| recall S1 similar | 0,187 [0,121–0,265] | 0,115 [0,051–0,191] |
| recall S2 k2/k5/k10 (sens.) | 0,29 / 0,37 / 0,45 | 0,14 / 0,19 / 0,20 |
| recall S2_archivos k10 (sens.) | 0,82 | 0,06 |
| recall S3 (sens.) | 0,199 | 0,227 |

| ROC-AUC (sin umbral) | Markov | híbrido |
|---|---|---|
| S1 disímil | **0,913** [0,869–0,947] | 0,700 [0,652–0,752] |
| S1 similar | **0,705** [0,640–0,780] | 0,585 [0,514–0,649] |

**Veredicto según el criterio fijado: NO CONFIRMA.** El recall sube en S1, pero la FPR del OR (6,7 %) supera a la del híbrido (3,7 %) en más de 0,01. Los umbrales absolutos calibrados en DEV no se trasladan: los negativos HOLDOUT tienen una FPR propia distinta (el híbrido también pasó de 4,6 % en DEV a 3,7 %). En S3 (sensibilidad) el OR pierde 0,03, dentro del margen de 0,05.

**Lo que sí se confirma:** la ventaja de **ordenamiento** del Markov en sustitución de cuenta, que no depende del umbral: AUC 0,91 contra 0,70 y 0,71 contra 0,59. Repite lo visto en DEV (0,90 y 0,69).

**Post hoc, exploratorio, NO confirmatorio** (`holdout_posthoc_fpr_igualada.json`): recalibrando los umbrales del OR en los negativos HOLDOUT a la misma FPR del híbrido (3,7 %), el recall queda en S1 disímil 0,43 contra 0,17, S1 similar 0,15 contra 0,12, S2 0,23-0,38 contra 0,14-0,20 y S3 0,18 contra 0,23. Sugiere que la ganancia no es solo "más alertas", pero se eligió mirando HOLDOUT y no vale como evidencia.

**Consecuencia de diseño:** el umbral del OR no puede ser un valor absoluto fijo. Hay que calibrarlo por **cuantil sobre una ventana reciente de días reales** (FPR objetivo), como propone `09_ideas_y_riesgos.md` #6, y recalibrarlo en cada reentrenamiento. Ese esquema hay que validarlo en otro conjunto, porque HOLDOUT de CLUE ya está usado para este candidato: puede ser OpTC ampliado o un split temporal nuevo de CLUE.

## 8. Integridad

SHA-256 final de los 9 artefactos (`data/sandbox/20261028_hash_final.json`) **idéntico** al inicial (`cmp` sin diferencias) [V].

## 9. Actualización del `/goal` de métricas reales (2026-10-28, rama `analysis/metricas-reales`)

| pregunta | respuesta | fuente |
|---|---|---|
| ¿Se puede afinar el Markov? | Sí. Orden 2 + franja de 6 h + ventana de 90 días: AUC S1 similar 0,824 (+0,135 sobre el prototipo, IC sin 0), disímil 0,872 (−0,031, IC con 0); FPR proxy 3,1 % | `15_` |
| ¿Cómo se combina con ISO? | Máximo de percentiles calibrados (OR con reparto parejo). El promedio diluye otra vez (S1 disímil 0,64 → 0,39) | `15_` §4 |
| ¿Funciona dentro de la API? | Sí, detrás de `SCORING_TERCER_MODELO=markov`. Con el pipeline completo (calibración, decaimiento, piso) en DEV: FPR 4,4 % contra 5,6 %, S1 0,59/0,36 contra 0,11/0,12; S2 (sensibilidad) baja a la mitad | `16_` |
| ¿Sigue valiendo sin cuentas automáticas? | Sí: 0,81/0,86 sin las 6 víctimas automáticas | `15b_` |
| ¿Detecta otros ataques reales? | **No en general.** En LANL 2015 (credenciales robadas, red team real) no detecta: Markov − ISO −0,20 en HOLDOUT. La señal ahí es la novedad de destino | `18b_` |
| ¿El umbral por cuantil móvil arregla la FPR que no confirmó HOLDOUT de CLUE (§7)? | Sí: validado en LANL HOLDOUT, FPR 4,61-4,64 % para objetivo 5 % y 0,99-1,02 % para 1 % | `23_` |
| ¿Y en host Windows (OpTC)? | Pendiente: faltan el Día 1 y los días benignos de los rangos nuevos | `18_` |

Ningún resultado contradice §1-§8: el Markov sigue siendo el componente de identidad, ahora con un alcance acotado (sustitución de cuenta) y con el umbral calibrado por cuantil móvil.

**Integridad del `/goal`:** SHA-256 de los 9 artefactos de producción al final (`data/sandbox/20261028/hash_goal_final.json`) idéntico al inicial (`hash_goal_inicial.json`, a su vez igual al cierre de la sesión anterior), verificado también al final de cada fase (`hash_f0_fin` … `hash_f4b_fin`) [V]. Pendiente fuera de este `/goal`: OpTC (F4), que espera la descarga del 23/09 y de los benignos 17-22/09 (`21_`, `18_`).

## 10. Actualización del segundo `/goal` (2026-10-28, rama `analysis/limitaciones-2`)

| pregunta | respuesta | fuente |
|---|---|---|
| ¿Se recupera S2 con el flag? | En parte, quitando el decaimiento: S2 k5 0,12 → 0,15 con FPR 4,37 % y S1 0,60/0,36. El reparto fijo del presupuesto (50/50, 65/35) no: pierde S1. No aplicado (constante de negocio) | `30_` |
| ¿Umbral móvil en la API? | Sí, detrás de `SCORING_UMBRAL_MOVIL=1`, informativo. CLUE DEV con el flag: FPR 4,08 % para objetivo 5 % | `29_` |
| ¿Detector de novedad? | En la API detrás de `SCORING_DETECTOR_NOVEDAD=1`, informativo. En LANL DEV la novedad de proceso no aporta sobre la de destino | `28_` |
| ¿El Markov sobre el candidato reentrenado? | Igual que sobre el ISO vigente (FPR 4,59 %, S1 0,59/0,37) | `32_` §2 |
| ¿Costo del flag? | Ver `33_` | `33_` |

Ningún resultado contradice `15_`, `16_`, `18b_` ni `23_`.
