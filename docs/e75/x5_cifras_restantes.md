# E75 / X5: cifras restantes con el juego de modelos vigente

Fecha: 2026-10-08. Rama `analysis/e75-x5`, creada desde `analysis/e75-x4` (`f0fc9ad`). Juego vigente: corrida del 02/09 con referencias de percentil regeneradas el 06/10 (ver `docs/e75/x2b_origen_cifras.md` §1).

Todo es de solo lectura:
- No se reentrenó ni se re-ejecutó ningún notebook.
- Nada corrió contra AWS, Redis ni Postgres reales (`SUPABASE_DB_URL=` vacío).
- El `.keras` se cargó solo para llamar a `count_params()`.
- Los MD5 de los 32 archivos controlados (artefactos del juego vigente, salidas de Fase6, `data/feature/*`, `lstm_split_users.pkl`, benchmark y CSV de la validación) dieron **iguales antes y después**, y `clue_combinado.json` conservó tamaño y mtime.
- Lo único que escribe el script son las dos figuras.

Script nuevo: `scripts/analysis/x5_cifras_restantes.py`.

| Paso | Comando | Duración |
|---|---|---|
| Todo (incluye contar las líneas de los dos JSON de 14 GB) | `SUPABASE_DB_URL= .venv/Scripts/python scripts/analysis/x5_cifras_restantes.py` | 39 s |
| Chequeo de duplicados de §4 | consulta ad hoc sobre `clean_valid_*.parquet` (código en la sesión, no versionado) | ~20 s |

La validación por escenarios **no se volvió a correr**: `reports/validacion_escenarios/` existe y es la corrida X4 de hoy (08/10 16:20; `validacion_escenarios.py --n-uids 15 --seed 42` con el juego vigente, 162 s; ver `docs/e75/x4_cifras.md`).

Niveles de certeza:
- **Confirmado**: sale de un script sobre artefactos o salidas del juego vigente.
- **Inferido**: hay un razonamiento intermedio.
- **No disponible**: el dato del 02/09 no quedó guardado en ningún lado.

---

## 1. Validación por escenarios (10.6)

Fuente: `reports/validacion_escenarios/resultados.csv` (60 casos = 15 usuarios × 4 escenarios), `curva_umbral.csv` y `dias_normales.csv`.

| Dato | Anterior (23/08) | Vigente | Certeza |
|---|---|---|---|
| (a) Suba de la mediana del puntaje durante la inyección (rango entre escenarios) | 3,9 a 5,6 puntos | **3,5 a 5,6 puntos** (E1 3,5; E3 4,3; E4 5,4; E2 5,6) | Confirmado |
| (b) Máximo mediano durante la inyección (rango) | 63,7 a 65,8 | **63,5 a 65,6** (E3 63,5; E1 64,0; E2 64,2; E4 65,6) | Confirmado |
| (c) Origen de las explicaciones | todas de IsolationForest | **todas de IsolationForest**: 53 casos con explicación, 139 menciones de variables, 0 del LSTM. Variables: `type_entropy` 48, `avg_hour` 37, `off_hours_ratio` 37, `n_distinct_types` 17 | Confirmado |
| (d) Casos sin ninguna variable sobre el umbral de explicación | 7 de 60 | **7 de 60** (6 en E1, 1 en E3) | Confirmado |
| (e) Umbral 40: usuarios con el puntaje ya por encima antes de inyectar | 93,3 % | **93,3 % (14/15)**, igual en los 4 escenarios (es el mismo puntaje previo) | Confirmado |
| (f) Días sin inyección en nivel crítico | 0 | **0 de 650** (en alto o más: 100/650 = 15,4 %) | Confirmado |

**Definición de (a).** Es la mediana, dentro de cada escenario, de la suba por usuario (`score_max − score_previo`). Tomando en cambio la diferencia entre la mediana del máximo y la mediana del puntaje previo, el rango sería 4,9 a 7,0. Los CSV del 23/08 no se conservaron, así que no se puede verificar cuál de las dos definiciones usó el documento. La primera se elige porque su extremo superior (5,6) coincide con el valor anterior. Mediana del puntaje previo: 58,6.

**(g) Las tres detecciones atribuibles con umbral 70.** Son dos usuarios. Coinciden la definición por puntaje (`score_max ≥ 70` con `score_previo < 70`) y la definición por nivel (`atribuible_alto`); el script lo verifica con un assert.

| Usuario | Escenario | Cobertura | Puntaje previo → máximo | Regla de piso | Variables de la explicación |
|---|---|---|---|---|---|
| U1 | E4 combinado | completa | 64,4 (medio) → 70,6 (alto) | no | `off_hours_ratio` (+2,1), `avg_hour` (−2,1), `type_entropy` (−1,6) |
| U2 | E2 fuera de horario | completa | 68,8 (medio) → 72,9 (alto) | no | `avg_hour` (−2,4), `off_hours_ratio` (+2,1), `type_entropy` (−1,6) |
| U2 | E4 combinado | completa | 68,8 (medio) → 72,8 (alto) | no | `off_hours_ratio` (+2,1), `avg_hour` (−2,1), `type_entropy` (−1,6) |

U1 y U2 son los mismos dos usuarios que figuran en `validacion_escenarios_pfi75.md` (raíz). Con el modelo anterior había un cuarto caso atribuible, en E1, que con el vigente desaparece.

---

## 2. Figura de la curva de sensibilidad

![Curva de sensibilidad por umbral, juego vigente](figuras/curva_umbral_vigente.png)

- Archivos: `docs/e75/figuras/curva_umbral_vigente.pdf` (vectorial) y `.png` (300 dpi).
- Se generó con `curva_umbral.grafico()` (`scripts/analysis/curva_umbral.py`), sin modificarla, a partir de `curva_umbral.csv` de la corrida vigente.
- El estilo es el mismo que el anterior: 16 × 9 cm, fuente de 9 pt, sin título.
- El PNG es idéntico byte a byte al `reports/validacion_escenarios/curva_umbral.png` que generó X4. El PDF difiere solo en metadatos (fecha de creación); el tamaño es el mismo.
- Los valores de la curva están en `docs/e75/x4_cifras.md` §2.

---

## 3. Entrenamiento del juego vigente (cap. 8)

**Fuente.** Los artefactos del 02/09:
- `data/feature/isoforest_features.parquet`, `lstm_sequences.npy` y `sequence_uid_map.pkl`, de 02/09 11:12-11:13;
- `scripts/models/lstm_split_users.pkl` y `lstm_autoencoder.keras`, de 02/09 11:32;
- `data/processed/score_hibrido/*`, de 02/09 11:38.

**Advertencia: los outputs de los notebooks del 02/09 no están en git en ninguna revisión.** Ese día se corrió `nbconvert --inplace` (`docs/general/rf21_promocion_real_intento2_20260902.md`), pero esos outputs nunca se commitearon. Lo que hay en el repo:
- En HEAD, Fase4 y Fase5 tienen outputs del **17/07**.
- En `df2f139` hay outputs del **25/08**, pero sin las líneas del entrenamiento de Fase5.
- **Ninguna revisión tiene outputs del 23/08.**

Las cifras "anteriores" que tiene hoy el documento (111.742 y 20.741 secuencias, época 22, val_loss 0,0805) **son de la corrida del 17/07**, no de la del 23/08.

| Dato | Anterior | Vigente | Cómo | Certeza |
|---|---|---|---|---|
| (a) Usuario-días de IsolationForest | 49.048 train + 12.235 test = 61.283 (17/07) | **49.048 train + 12.236 test = 61.284** (909 usuarios, corte 2021-08-02) | `isoforest_features.parquet` con el mismo corte que Fase4 (celda 2: cuantil 0,8 de `date`, `date <= corte`). El test coincide con `isoforest_test_results.parquet` (12.236) y el total con `isoforest_risk_full.parquet` (61.284) | Confirmado |
| (b) Secuencias LSTM de train / validación / test | 111.742 / 20.741 / 37.254 (17/07) | **111.743 / 20.741 / 37.254** (169.738 en total; usuarios 163 / 35 / 36) | Dos caminos independientes que coinciden: `lstm_split_users.pkl` + `sequence_uid_map.pkl`, y la columna `split` de `lstm_risk_full.parquet` | Confirmado |
| (c) Cantidad de parámetros | 67.375 | **67.375** (todos entrenables) | `model.count_params()` sobre `lstm_autoencoder.keras` | Confirmado |
| (c) Época de detención | 22 (17/07) | **no disponible** | Solo quedó en los outputs del notebook del 02/09, que no se guardaron. No hay `lstm_history.json` (Fase5 lo escribe solo en v2) | No disponible |
| (c) Pérdida de validación final | 0,0805 (17/07) | **no disponible** | Igual que la anterior. No se recalculó con el modelo guardado porque el objetivo de entrenamiento (`get_target`) usa el embedding de cada época, así que el valor no sería el mismo que reportó el entrenamiento | No disponible |

Lectura: el juego vigente tiene 1 usuario-día más en test y 1 secuencia más en train que la corrida del 17/07, y el resto es igual. Para el documento, los tres conteos y la cantidad de parámetros pueden citarse como del juego vigente. La época de detención y la val_loss no: se pueden omitir, o citarse como de una corrida anterior con la misma arquitectura y semilla, aclarándolo.

---

## 4. Eventos de entrenamiento

| Dato | Valor | Fuente | Certeza |
|---|---|---|---|
| Archivo de entrada de Fase1 | `data/clue_combinado.json` | `DATA_PATH` en `scripts/Fase1_analisis.ipynb`; mtime del JSON 02/09 10:27, anterior a `clean_valid_*` (02/09 10:32-10:36) y a los artefactos | Confirmado |
| Líneas de entrada | **50.523.023** = 50.522.931 de `clue.json` + **92** extra | conteo de líneas de ambos archivos (script) | Confirmado |
| ¿Los 92 son eventos reales del agente? | **No.** 25 de uid `197609` y 8 de `197608` (uid numérico, `$UID` de Git Bash); 25 de `smoketest-aprendizaje-…`; 3 de `test-hybrid-backdated-uid` y 3 de `test-hu15-explicacion-uid` (tests); 1 de `agentid-verify-uid` (verificación manual); 24 de `digital-harlequin-possum-procuratorfiscal` y 3 de `big-maroon-lynx-radiocontroller` (reproducciones de eventos de CLUE-LDS con su `time` original) | se clasificaron las últimas 92 líneas con `motivo_exclusion()` de `scripts/export_clue_combinado.py`, el filtro que se agregó el 06/10. Con ese filtro hoy no entraría ninguno de los 92 | Confirmado |
| Eventos después de la limpieza (Fase2) | **8.494.616** en `clean_valid_*.parquet` | script | Confirmado |
| De los 92, cuáles llegaron a los datos limpios | Los 65 de uids de test, numéricos o de verificación: **0 filas**. Las 27 reproducciones de CLUE: **sí, como duplicados**. Cada una de las 27 claves (uid, time, type) aparece 2 veces en `clean_valid` | consulta ad hoc sobre `clean_valid_*.parquet` | Confirmado |

**Conclusión.** El juego vigente se entrenó con `clue_combinado.json` (50.523.023 eventos de entrada), pero **ninguno de los 92 eventos extra es un evento real del agente**. Lo que llegó a entrenamiento es CLUE-LDS más 27 eventos de CLUE duplicados. Esos 27 duplicados explican exactamente la diferencia de `clean_valid` registrada en X2b (8.494.616 hoy contra 8.494.589 en la otra PC). La formulación "CLUE-LDS más 92 eventos reales del agente" no es correcta. Se puede reemplazar por "CLUE-LDS (50.522.931 eventos; 8.494.616 tras la limpieza), con 27 eventos duplicados por reproducciones de prueba, sin efecto práctico". El efecto de 27 eventos sobre 8,5 M no se midió; se asume despreciable (inferido).
