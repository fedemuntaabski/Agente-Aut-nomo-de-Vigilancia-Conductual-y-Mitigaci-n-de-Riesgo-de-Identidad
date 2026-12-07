# C. Análisis de errores del vigente

Fuente: `scripts/revision/c_errores.py`, que calcula por caso desde los eventos reales de la ronda 1 (`eventos_dev.parquet`). Tablas en `reports/revision_modelos/c_errores/`. Definiciones:

- **Normal para el usuario:** el día tiene ≤ 1,5 veces el p90 de eventos de sus 30 días activos previos y no es su récord.
- **z poblacional:** el del scaler del IF, que es lo que mira el modelo.
- **Evento de grupo:** otros ≥ 2 usuarios tocaron ese día la misma carpeta raíz.

Aviso de circularidad: el protocolo (§4) define `merece_revision` contra la línea base propia (p90 de 30 días). Que los errores se expliquen por "normal para el usuario" es en parte consecuencia de cómo se etiquetó. Igual es el criterio de triage que se pidió.

## Tamaño de cada patrón

| resultado | n | normal para el usuario | récord de eventos | ritmo de ráfaga habitual | evento de grupo | < 5 días de historia | mediana día / p90 propio | mediana z máx. poblacional |
|---|---|---|---|---|---|---|---|---|
| TP | 11 | 1 | 3 | 10 | 10 | 0 | **32,5** | **12,3** |
| FP | 94 | **58 (62 %)** | 10 | 17 | 32 | 9 | **0,98** | 1,69 |
| FN | 3 | 1 | 1 | 1 | 2 | 0 | 3,40 | 1,55 |
| TN | 295 | 269 | 13 | 65 | 106 | 21 | 0,75 | 1,55 |

**Variable que domina el z poblacional** (la de mayor |z|) contra el resultado:

| feature | TP | FP | FN | TN |
|---|---|---|---|---|
| `n_file_events` | 6 | 14 | 0 | 0 |
| `n_events` | 2 | 1 | 0 | 3 |
| `n_distinct_types` | 3 | 14 | 2 | 98 |
| `type_entropy` | 0 | **36** | 1 | 89 |
| `avg_hour` | 0 | **14** | 0 | 44 |
| `off_hours_ratio` | 0 | **8** | 0 | 61 |
| `n_login_events` | 0 | 7 | 0 | 0 |

## Patrones

1. **Un automatismo propio genera la mitad de las alertas (U34).** Es una cuenta con `login_attempt` cada 32 segundos, unos 900 eventos por día de un solo tipo (entropía 0). En DEV tiene **61 de las 111 alertas** del vigente y en la muestra **52 de los 94 FP** (55 %). la analista los clasificó como `automatizacion`: es el ritmo de siempre de esa cuenta. El IF poblacional ve un día de un solo tipo con mucho volumen y lo marca.
2. **La mayoría de los FP son días normales para el usuario:** 58 de 94 (62 %), contra 1 de 11 TP. Los TP están muy por encima de su propia línea base (mediana 32 veces su p90); los FP, en ella (0,98).
3. **Entropía y horario empujan FP, no TP.** `type_entropy`, `avg_hour` y `off_hours_ratio` dominan en 58 FP y en ningún TP. El volumen de archivos domina en 8 de 11 TP.
4. **El decaimiento solo arrastra FP:** 7 FP por arrastre, todos días normales para el usuario (mediana 0,12 de su p90), y ningún TP.
5. **FN.** Dos de tres (C138, C349) son **compartición pública sobre contenido existente**, una semántica que el agregado no tiene (M3 intentó `n_share_events` y no se transfirió al host). El tercero (C223) es una **descarga de 792 archivos de una carpeta nueva, 6 veces su p90 y su récord**: poco para la población, mucho para el usuario.
6. **El evento de grupo no separa** con esta definición amplia: aparece en 10 de 11 TP y en 32 de 94 FP. El caso de C013, C156 y C295 (tres usuarios bajan la misma carpeta nueva en el mismo minuto) es más estrecho, y ninguno de los tres es alerta del vigente.
7. **Poca historia:** 9 FP con menos de 5 días previos. Coincide con el camino sin calibrar (B6j).

## Contraste con el default del 11/11

Los 58 FP extra del 11/11 eran la novedad al nivel (0 TP). Los 11 TP son los mismos en los dos.

## Hipótesis para D

- **H1 (patrones 1, 2 y 5):** comparar con la línea base propia baja los FP de rutina sin perder TP, y recupera FN como C223.
- **H2 (patrón 1):** reconocer el ritmo de máquina que el usuario ya tenía (periodicidad de un solo tipo) baja las alertas de U34 y de cuentas parecidas.
- **H3 (patrón 3):** un IF sin `type_entropy` ni variables horarias pierde FP sin perder TP.
- **H4 (patrón 4):** que el decaimiento no pueda llevar a alerta un día que por sí solo no alerta baja FP sin perder TP.
- **H5 (B6h):** el percentil con rango medio elimina la dependencia de la plataforma.
- **H6:** un modelo supervisado simple con validación cruzada por usuario estima cuánto margen hay (techo).
