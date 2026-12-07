# C. Diagnóstico de errores del vigente con las dos rondas

Fuente: `scripts/revision/g_errores.py` (mismas definiciones que `c_errores.py`: "normal para el usuario" = día ≤ 1,5 × p90 de eventos de sus 30 días activos previos y sin récord; z poblacional = scaler del IF; evento de grupo = ≥ 2 otros usuarios en la misma carpeta raíz el mismo día). Tablas: `reports/revision_modelos/g/errores_*.csv` y `errores_resumen.json`. Unión de 962 casos (sin R296).

Aviso de circularidad: el protocolo define `merece_revision` contra la línea base propia y con reglas de compartición (§4). Que los errores se expliquen por esas variables es en parte consecuencia de cómo se etiquetó.

## 1. Tamaño de cada patrón (dos rondas)

| resultado | n | normal para el usuario | récord | ráfaga habitual | evento de grupo | historia &lt; 5 d | categoría automatizacion | día con link público | U34 | mediana día / p90 propio | mediana z máx. |
|---|---|---|---|---|---|---|---|---|---|---|---|
| TP | 11 | 1 | 3 | 10 | 10 | 0 | 0 | 3 | 4 | **32,5** | **12,3** |
| FP | 100 | **64 (64 %)** | 10 | 17 | 33 | 10 | **63 (63 %)** | 5 | **57** | 0,94 | 1,64 |
| FN | 9 | 5 | 1 | 2 | 5 | 0 | 0 | **7 (78 %)** | 0 | 1,45 | 2,98 |
| TN | 842 | 747 | 30 | 160 | 333 | 67 | 351 | 61 | 28 | 0,71 | 1,55 |

"Día con link público" = el día tiene al menos un `shared_link`, `public_share_update_permission`, `public_share_password_changed` o `public_share_expiration_date_changed`. Es una descripción, no un detector (copiaría la regla del §4).

Solo la ronda 2: FP 6 (6 normales para el usuario, 5 de U34, 5 `automatizacion`, mediana 0,02 de su p90); FN 6 (5 con link público, 4 normales para el usuario por volumen).

## 2. ¿Se confirman los patrones de `03_errores.md`?

| patrón (ronda 1) | ronda 1 | dos rondas | ¿se confirma? |
|---|---|---|---|
| 1. Automatismo propio (U34) genera la mitad de los FP | 52 de 94 FP | **57 de 100 FP**; 63 FP con categoría `automatizacion` | **sí** (5 de los 6 FP nuevos son de U34, reintentos de login de cliente) |
| 2. FP en días normales para el usuario | 58 de 94 (62 %) | **64 de 100 (64 %)** | **sí**; los 6 FP nuevos lo son (mediana 0,02 de su p90) |
| 3. Entropía y horario empujan FP, no TP | `type_entropy` + `avg_hour` + `off_hours_ratio` dominan 58 FP, 0 TP | **64 FP, 0 TP** | **sí** |
| 4. El decaimiento solo arrastra FP | 7 FP, 0 TP | **11 FP** por arrastre, 0 TP; **3 de los 6 FP nuevos** son arrastre (bloque A) | **sí** |
| 5. FN por compartición pública sobre contenido existente | 2 de 3 FN | **7 de 9 FN** (78 %) | **sí, y es el patrón dominante de FN** |
| 6. Evento de grupo no separa | 10 de 11 TP, 32 de 94 FP | 10 de 11 TP, 33 de 100 FP | sí |
| 7. Poca historia en FP | 9 FP | 10 FP | sí |

**Positivos por categoría:** compartición externa 10 (TP 3, **FN 7**), descarga masiva 6 (TP 5, FN 1), borrado masivo 4 (TP 3, FN 1). El vigente detecta bien los episodios de volumen (8 de 10) y casi nada de compartición (3 de 10).

## 3. Los FN, uno por uno

| caso | ronda | categoría | conf. | nivel | `hibrido_decay` | `risk_iso` | día / p90 propio | feature dominante | link público | D1b |
|---|---|---|---|---|---|---|---|---|---|---|
| C138 | R1 | comparticion_externa | — | medio | 64,7 | 92,4 | 0,40 | n_distinct_types | 6 | no |
| C223 | R1 | descarga_masiva | — | medio | 47,2 | 95,1 | 6,0 (récord) | type_entropy | 0 | **sí** |
| C349 | R1 | comparticion_externa | — | bajo | 34,9 | 68,9 | 3,4 | n_distinct_types | 3 | no |
| R082 | R2 | comparticion_externa | 1 | medio | 48,4 | 95,1 | 1,09 | n_distinct_types | 4 | no |
| R222 | R2 (C) | comparticion_externa | 1 | bajo | 26,4 | 40,6 | 0,50 | n_distinct_types | 3 | no |
| R236 | R2 | comparticion_externa | 2 | medio | 47,8 | 95,6 | 0,36 | n_distinct_types | 4 | no |
| R321 | R2 | comparticion_externa | 2 | medio | 47,0 | 94,4 | 1,90 | n_distinct_types | 3 | no |
| R344 | R2 | comparticion_externa | 2 | medio | 65,8 | 96,8 | 1,45 | n_distinct_types | 4 | no |
| S066 | R2 (E) | borrado_masivo | 2 | medio | 44,5 | 82,3 | 5,97 | avg_hour | 0 | **sí** |

Lectura:

- **Compartición (7 FN).** El IF sí los ve raros: `risk_iso` (percentil sin calibrar) entre 92 y 97 en 5 de 7, y la feature dominante es `n_distinct_types` (los tipos de compartición suman tipos al día). Pero el híbrido calibrado los deja en **medio (44 a 66)**: el día no es raro en volumen, entropía ni horario, y la calibración baja el percentil del IF. El agregado no sabe que hubo un link público con edición, ni sobre qué contenido: **la semántica que usa la analista no está en las features**.
- **Volumen propio (C223, S066).** Episodios fuertes para el usuario (6 veces su p90) y moderados para la población. Los dos los recupera D1b, que es parcialmente circular. C223 cambió de veredicto en la etiqueta ciega (§2 de `03_matriz_consolidada.md`).
- **U54 concentra 3 FN** (R222, R236, R344): links públicos con edición sobre su carpeta principal, que repite.

## 4. FP de la ronda 2 (todos del bloque A, alertas del vigente sin etiqueta previa)

| caso | usuario | componente | día / p90 propio | comentario de la analista |
|---|---|---|---|---|
| R135 | U34 | arrastre por decaimiento | 0,01 | reintentos de login de cliente (96), sin tocar datos |
| R166 | U34 | arrastre por decaimiento | 0,01 | solo logins (11 eventos) |
| R202 | U56 | arrastre por decaimiento | 0,30 (1 día de historia) | LDAP, logins y 1 lectura |
| R269 | U34 | arrastre por decaimiento | 0,01 | reintentos de login (123) |
| R464 | U34 | umbral del día | 0,04 | reintentos de login (304) |
| R482 | U34 | umbral del día | 0,02 | reintentos de login (187) |

Son el patrón 1 y el 4 de nuevo: días casi vacíos de U34 arrastrados o puntuados por su rareza poblacional. D1 saca 5 de 6 (R202 queda porque tiene &lt; 5 días de historia).

## 5. Patrones nuevos

1. **Compartición pública con edición sobre contenido existente** pasa de patrón secundario (2 FN) a **causa principal de FN** (7 de 9, 5 de los 6 positivos nuevos). Los comentarios de los positivos nuevos repiten la fórmula del protocolo: "link público con edición total (permissions=31) sobre /…, con N rutas previas (≥ 100)".
2. **La calibración aplana la señal del IF en compartición:** 5 FN con `risk_iso` ≥ 92 terminan en medio. No vale en general: el pooling por `risk_iso` (149 casos) dio 4 positivos, la misma tasa que los otros scorers.
3. **Los positivos de compartición son de confianza baja** (R082 y R222 con 1; el resto con 2): es la categoría donde la analista más duda.
