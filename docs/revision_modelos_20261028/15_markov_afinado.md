# F1: Markov afinado en CLUE, solo DEV (2026-10-28)

Protocolo: `11_protocolo.md` §1 (commit `351691c`, antes de medir). Script: `scripts/analysis/markov_variantes.py` (`selftest`, `grilla`, `elegir`, `combinar`). Salidas en `data/sandbox/20261028/f1/` (gitignorado). HOLDOUT de CLUE no se tocó. SHA-256 de los 9 artefactos igual al inicio y al final de la fase (`hash_f1_ini.json`, `hash_f1_fin.json`) [V]. Todas las cifras [V] salvo marca.

## 1. Control: la variante del prototipo se reproduce

`o1_f0_vtodo_a1.0_min3` (orden 1, sin franja, historia completa, α 1, mínimo 3): S1 similar 0,6856, disímil 0,9036, FPR proxy 2,65 % sobre 11.868 días reales de test. `12_resultados_markov.md` reporta 0,686 / 0,904 / 2,65 %. Coincide.

## 2. Grilla (48 variantes, `grilla.json`)

Las 48 cumplen FPR proxy ≤ 5 % (rango 2,4-3,4 %). Las mejores por AUC media de S1 sin país:

| variante | AUC media | S1 similar | S1 disímil | FPR proxy |
|---|---|---|---|---|
| orden 2, franja, 90 días, α 0,5, mín. 3 | 0,8491 | 0,827 | 0,872 | 3,0 % |
| **orden 2, franja, 90 días, α 1, mín. 3 (elegida)** | **0,8481** | **0,824** | **0,873** | **3,1 %** |
| orden 2, franja, 90 días, α 2, mín. 3 | 0,8475 | 0,822 | 0,873 | 3,1 % |
| orden 1, franja, 90 días, α 0,5, mín. 3 | 0,8405 | 0,800 | 0,881 | 3,2 % |
| orden 1, sin franja, 90 días, α 2, mín. 3 | 0,8308 | 0,741 | 0,920 | 2,8 % |
| prototipo (orden 1, sin franja, completa, α 1, mín. 3) | 0,7946 | 0,686 | 0,904 | 2,7 % |

Las tres primeras difieren en menos de 0,005; por la regla de desempate (α = 1 es lo más simple) queda **orden 2 + franja de 6 h + ventana de 90 días, α 1, mínimo 3 días** (`eleccion.json`). Tiempo por pasada: 25-31 s.

Qué aporta cada perilla (mirando la grilla, sin elegir con esto):
- **Ventana de 90 días** es la mejora más grande y aparece en todas las combinaciones: el perfil de un usuario que cambia de hábitos envejece, igual que en la iteración 1 del prototipo.
- **Franja horaria** sube mucho S1 similar (el donante parecido hace lo mismo, pero a otra hora) y cuesta un poco en S1 disímil.
- **Orden 2** suma 0,01-0,03 sobre orden 1 con franja.
- α y el mínimo de días casi no mueven nada; mínimo 7 pierde ~0,006 porque deja afuera usuarios.

## 3. Elegida contra prototipo y contra el sistema actual (mismas filas, `combinaciones.json`)

60 víctimas DEV, 5.989 negativos (días limpios post-corte). ROC-AUC [IC 95 % bootstrap sobre víctimas]:

| escenario | Markov elegido | prototipo | ISO | híbrido de producción | elegido − prototipo | elegido − híbrido |
|---|---|---|---|---|---|---|
| **S1 similar** | **0,824** [0,772–0,872] | 0,688 | 0,534 | 0,585 | **+0,135** [0,078; 0,192] | **+0,238** [0,166; 0,311] |
| **S1 disímil** | **0,872** [0,825–0,918] | 0,904 | 0,671 | 0,685 | −0,031 [−0,079; 0,015] | **+0,187** [0,086; 0,286] |
| S2 k2 / k5 / k10 (sens.) | 0,32 / 0,25 / 0,21 | 0,55 / 0,60 / 0,61 | 0,81 / 0,89 / 0,91 | 0,73 / 0,77 / 0,78 | | |
| S2_archivos k10 (sens.) | 0,46 | 0,92 | 0,66 | 0,66 | | |
| S3 (sens.) | 0,87 | 0,52 | 0,93 | 0,78 | +0,35 | +0,10 |

**Lectura.**
- En sustitución de cuenta (la métrica válida) el Markov afinado mejora S1 similar en +0,135 con IC sin el 0 y no empeora S1 disímil de forma significativa. Frente al híbrido de producción, +0,19 a +0,24.
- **S2 se invierte (AUC < 0,5).** El score es la LLR **media por transición**: inyectar muchas transiciones típicas del propio usuario (S2 repite eventos reales del usuario) baja el promedio. El prototipo ya era casi ciego a S2 (0,55-0,61); la ventana de 90 días y la franja lo empujan debajo de 0,5. Markov mide identidad, no volumen: el volumen lo cubre ISO (0,81-0,91). Por eso la combinación con ISO es obligatoria (§4) y el promedio no sirve.
- S3 (horario reubicado) pasa de 0,52 a 0,87 porque la franja horaria vuelve sensible al Markov a la hora del día.
- S2/S3 son sintéticos: no deciden nada, solo verifican la combinación.

## 4. Combinaciones con ISO, FPR total 5 % sobre los negativos DEV

Recall (`combinaciones.json`; IC por víctima en el JSON):

| detector | FPR | S1 similar | S1 disímil | S2 k2 / k5 / k10 (sens.) | S2_arch. k10 (sens.) | S3 (sens.) |
|---|---|---|---|---|---|---|
| híbrido de producción ≥ alto | 4,6 % | 0,121 | 0,085 | 0,13 / 0,17 / 0,18 | 0,07 | 0,22 |
| ISO solo | 5,0 % | 0,049 | 0,038 | **0,23 / 0,38 / 0,44** | 0,14 | 0,50 |
| Markov elegido solo | 5,0 % | **0,510** | **0,717** | 0,02 / 0,01 / 0,01 | 0,10 | 0,61 |
| (a) OR, cada uno a 2,5 % | 4,7 % | 0,348 | 0,628 | 0,13 / 0,21 / 0,24 | 0,12 | 0,64 |
| (a′) OR, reparto 50/50 con unión = 5 % (cuantil 2,67 %) | 5,0 % | 0,363 | 0,635 | 0,14 / 0,22 / 0,26 | 0,12 | 0,67 |
| (b) máximo de percentiles | 5,0 % | 0,363 | 0,634 | 0,14 / 0,22 / 0,26 | 0,12 | 0,66 |
| (c) promedio de percentiles (control) | 5,0 % | 0,266 | 0,385 | 0,09 / 0,07 / 0,05 | 0,15 | 0,82 |
| referencia `12_` §6: OR prototipo, 65 % para ISO | 5,0 % | 0,247 | 0,526 | 0,24 / 0,32 / 0,39 | 0,74 | 0,25 |

**Lectura.**
- (a′) y (b) son prácticamente iguales: con dos detectores, el máximo de percentiles es un OR con reparto parejo. Contra el sistema actual, con la misma FPR, el recall en sustitución de cuenta pasa de 0,12 a 0,36 (similar) y de 0,09 a 0,64 (disímil).
- El promedio (c) diluye otra vez: S1 disímil 0,39 contra 0,64. Confirma P-12.
- **Chequeo de sensibilidad (protocolo):** todas las combinaciones pierden más de 0,05 de recall contra ISO solo en S2 k2/k5/k10 (0,14-0,26 contra 0,23-0,44), porque ISO pasa de 5 % a 2,7 % de presupuesto. Contra el **híbrido de producción** no pierden: 0,14/0,22/0,26 contra 0,13/0,17/0,18. Es la perilla de negocio ya descripta en `12_` §6: más presupuesto para ISO recupera S2 y cuesta identidad. Con el reparto 50/50 fijado en el protocolo, la combinación gana en S1 y S3 y queda igual o mejor que producción en S2.
- S2_archivos k10 cae de 0,74 (OR del prototipo) a 0,12: era la única fortaleza del prototipo en S2 y se pierde con la ventana y la franja. Sensibilidad, sin peso en la decisión, pero queda anotado.

## 5. Explicación (XAI)

Cada día puntuado guarda las 3 transiciones con mayor `log p_pob − log p_usuario` (columna `xai` de `scores_elegida_xai.parquet` y `combinaciones_dev.parquet`). Ejemplos de positivos S1 con ≥ 20 eventos:

- `helpless-plum-llama-clergyman` 21/08/2021: `admin_settings_changed@00-06 -> admin_settings_changed@00-06 (+236,6); …@06-12 -> …@06-12 (+231,3); …@18-24 -> …@18-24 (+226,6)`: el día atacado tiene ráfagas de cambios de configuración a toda hora, que esa víctima nunca hizo.
- Días de un solo evento: `inicio -> login_attempt@06-12 (+11,6)`: un login a una hora en la que el usuario nunca empezó el día.

Es explicable en lenguaje de analista ("hizo X a una hora/secuencia que nunca hace") y sale del mismo cálculo del score.

## 6. Decisión

- Variante para F2 (API) y para el reentrenamiento (F3). En LANL (F4b) se mantiene la variante fijada en el protocolo antes de F1 (orden 1, α 1, historia completa), para no elegir con resultados. Variante elegida: **orden 2, franja de 6 h (hora de Viena para CLUE, local para otros dominios), ventana de 90 días, α 1, mínimo 3 días**.
- Combinación con ISO: **OR con presupuesto repartido**, implementado como **máximo de percentiles calibrados** (b): un solo umbral, más simple de calibrar por cuantil móvil y equivalente a (a′).
- No contradice `12_resultados_markov.md`: mejora S1 similar, mantiene S1 disímil dentro del IC, y reafirma que el promedio diluye.
- Cautela: todo es DEV con escenarios ya mirados; la elección de variante ya no es independiente de DEV. La validación va a datos nuevos (LANL, OpTC).

## 7. Nota: referencia de producción con regla de piso

**Aclaración (octavo `/goal`):** el 5,46 % de esta nota es v1 con piso, en las filas DEV de esta fase. Coincide por azar con el 5,46 % de `50_`, que es ISO + Markov + N1 offline. No son la misma cifra.

En las tablas de arriba (y en `12_resultados_markov.md`), "híbrido de producción ≥ alto" es `hibrido_decay >= 70`, **sin** la regla de piso. El nivel real de producción (`nivel_decay`, con piso) en las mismas filas DEV da FPR **5,46 %** y recall S1 similar 0,125, S1 disímil 0,091, S2 k2/k5/k10 0,16/0,22/0,26, S2_archivos 0,11, S3 0,24 (`data/sandbox/20261028/f1/hibrido_con_piso_dev.json`) [V]. En el período de test de ISO (12.236 usuario-días) la FPR con piso es 5,09 % y sin piso 4,44 % [V]. La conclusión no cambia: con FPR menor (5,0 %) el candidato tiene 3 veces el recall en S1 similar y 7 veces en S1 disímil.
