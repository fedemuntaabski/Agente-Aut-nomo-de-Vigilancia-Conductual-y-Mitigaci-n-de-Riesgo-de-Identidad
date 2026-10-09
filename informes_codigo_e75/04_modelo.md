# E75 / 04: cifras de modelo del capítulo 10 con el juego vigente

Fecha: 2026-10-09. Rama `revision-codigo-e75`, sin commits ni push. Diagnóstico de solo lectura: no se modificó ningún script, notebook ni artefacto, no se reentrenó, y nada corrió contra Supabase, Upstash, SMTP, Gemini ni AWS. Lo único nuevo en el repo es este informe y `informes_codigo_e75/modelo/`.

**Juego vigente:** corrida del 02/09 con las referencias de percentil del 06/10. En esta PC los MD5 coinciden con `docs/e75/x2b_origen_cifras.md` §1 y no cambiaron después de las corridas:

| Grupo | Archivo | MD5 |
|---|---|---|
| `scripts/models` | `isolation_forest.joblib` | `70d292c1` |
| | `isoforest_test_results.parquet` | `1fe5c778` |
| | `lstm_autoencoder.keras` | `02171124` |
| | `lstm_threshold.pkl` | `45ba87ba` |
| | `lstm_test_results.parquet` | `abed2035` |
| `models/score_hibrido` | `config_score_hibrido.json` | `7dbf6050` |
| | `iso_train_reference.pkl` | `f147b1e7` |
| | `lstm_user_mean_error_train_reference.pkl` | `bea169bb` |
| `data/feature` (snapshot) | `scaler_isoforest.pkl` | `43e58164` |
| | `scaler_lstm.pkl` | `52e4ae39` |
| | `type_encoding.pkl` | `f039f8c5` |
| Salidas de Fase6 (snapshot) | `score_hibrido_final.csv` | `9380aa16` |

## Cómo se corrió (y por qué así)

**Datos de esta PC:**
- En `data/` solo está `clue.json`. Los artefactos vigentes de `data/feature/` y `data/processed/score_hibrido/` están únicamente en `scripts/models_snapshot_20261006/`.
- ⚠️ Las referencias de percentil de ese snapshot son las **viejas** (`bc74…`, `98c4…`). Las vigentes son las de `models/score_hibrido/` en la raíz.
- `clean_valid_*.parquet` solo está en la Papelera (carpeta `data` borrada), en su versión del **23/08**: 8.494.589 eventos, contra 8.494.616 del juego vigente.
- La diferencia son los 27 duplicados de dos uids (X5 §4), y **no afecta al replay**:
  - `digital-harlequin-possum-procuratorfiscal` tiene 24 eventos (48 con los duplicados) y 1 día de test, así que queda fuera de los candidatos por tener menos de 50 eventos y menos de 5 días de test.
  - `big-maroon-lynx-radiocontroller` tiene 59.249 eventos, así que queda fuera por pasar de 4.000.
  - Se comprobó con el resultado: reproduce X4/X5 exacto (ver abajo).
- `data/benchmark/ampliado/` **no existe en esta PC** (se buscó en G:, E: y el perfil del usuario).

**Mirror de solo lectura:**
- Los scripts fijan `REPO = parents[2]`, y `curva_umbral.py` escribe en `reports/`. Para no tocar el repo, se armó un mirror en el scratchpad con copias exactas (`cmp` idéntico) de:
  - `api/`, `_score_common.py` y `_audit_common.py`;
  - los 4 scripts de análisis y `scripts/benchmark/metricas.py`;
  - los artefactos vigentes y el `clean_valid` del 23/08.
- El mirror **no tiene `.env`**, así que no se puede leer ninguna credencial real.

**Script nuevo** `informes_codigo_e75/modelo/e75_04_modelo.py`:
- Importa los scripts originales sin cambiarlos.
- Su único agregado es un *wrapper* de `validacion_escenarios.correr` que registra el `risk_score_hibrido` de cierre de cada (uid, día).
- Entorno: `SCORING_FAKE_REDIS=1` y `REDIS_URL=redis://127.0.0.1:1/0`; `SUPABASE_*`, `UPSTASH_*`, `SCORING_*_KEY`, SMTP y Gemini vacíos; `IAM_PROVIDER=none` y scheduler apagado.
- Los errores `No se pudo persistir eventos_crudos` del log son esperables (sin Postgres).

| Paso | Comando | Duración |
|---|---|---|
| Cuantiles del híbrido | `E75_MIRROR=<mirror> .venv/Scripts/python informes_codigo_e75/modelo/e75_04_modelo.py cuantiles` | 4 s |
| Pearson + métricas sin etiquetas | `... e75_04_modelo.py pearson` | 7 s |
| Replay 10.6 (15 uids, semilla 42) | `... e75_04_modelo.py replay` (→ `validacion_escenarios.main()`, `--out-dir informes_codigo_e75/modelo/replay`) | 4 min 12 s |
| Curva completa | `... e75_04_modelo.py curva` | 3 s |

Entorno: Windows 10 19045, Python 3.12.3 (`.venv`, TF 2.16.1). Variable usada: `PYTHONIOENCODING=utf-8`.

---

## 1. De dónde sale cada cifra

| Cifra (sección) | Script / notebook | Artefactos que lee | ¿Juego vigente? | Cómo se corre |
|---|---|---|---|---|
| ISO 0,81 %, LSTM 4,18 %, error medio 0,1225, umbral 0,1180, Jaccard 0,111 (10.5) | `scripts/analysis/metricas_sin_etiquetas.py` | `scripts/models/{isoforest,lstm}_test_results.parquet`, `lstm_threshold.pkl`, `models/score_hibrido/*` | Sí, si se corre hoy; las cifras viejas (0,79 % / 3,99 %) eran del 23/08 | `.venv/Scripts/python scripts/analysis/metricas_sin_etiquetas.py` (solo stdout) |
| Mediana 42,0 / p95 69,3 / p99 82,8 (10.5) | Celda 32 de `scripts/Fase6_score_hibrido.ipynb`; **no hay script**. Re-ejecutar Fase6 sobrescribe artefactos | `data/processed/score_hibrido/score_hibrido_final.csv` (02/09) | Sí | Lectura de cuantiles (subcomando `cuantiles`) |
| Pearson IF↔LSTM (10.5) | `scripts/analysis/x4_cifras_vigentes.py::correlacion()` | `data/processed/score_hibrido/{isoforest,lstm}_risk_full.parquet` y la referencia LSTM de la raíz | Sí | `.venv/Scripts/python scripts/analysis/x4_cifras_vigentes.py` (también necesita `data/benchmark`) o el subcomando `pearson` |
| Escenarios E1-E4, atribuibles y tasa en días normales (10.6) | `scripts/analysis/validacion_escenarios.py` (replay in-process por `POST /eventos`, FakeRedis) | La API completa con los artefactos vigentes, `data/processed/clean_valid_*.parquet` y `isoforest_test_results.parquet` | Sí | `validacion_escenarios.py --n-uids 15 --seed 42` (escribe en `reports/validacion_escenarios/` salvo `--out-dir`) |
| Curva por umbral (10.6) | `scripts/analysis/curva_umbral.py` | Los CSV de la fila anterior | Sí | `curva_umbral.py` (escribe en `reports/`) |
| Benchmark HOLDOUT (10.7) | `scripts/benchmark/generar_escenarios.py --run ampliado` → `puntuar.py --run ampliado --tag v1_holdout --holdout` → `metricas.py ... --holdout` | Artefactos vigentes, `clean_valid` y `data/benchmark/ampliado/{mundos,escenarios}.parquet` | Sí (puntuado el 08/10 con el v1) | **HOLDOUT es de un solo uso**: `metricas.py` se niega a repetirlo si `manifest.json` ya registra el uso, y escribe en `data/benchmark/`. No se volvió a correr |

**Ojo con el replay:** el `reports/validacion_escenarios/` que hay hoy en el repo es la corrida del **04/10** con el juego del 23/08 (4 atribuibles, 16,8 %). **No es la vigente.** La vigente está ahora en `informes_codigo_e75/modelo/replay/`.

---

## 2. Marcador (a): correlación de Pearson IF↔LSTM

| Conjunto | n | Pearson r | p | Spearman ρ | p |
|---|---|---|---|---|---|
| **Usuarios con cobertura completa (IF y LSTM), todos sus días**: riesgo ISO = media de `risk_score` por usuario; riesgo LSTM = percentil de la media del error de reconstrucción (método X4) | **234 usuarios** | **−0,2183** | **7,7·10⁻⁴** | −0,2179 | 7,9·10⁻⁴ |
| Usuarios presentes en **ambos parquets de test** (el mismo cruce que usa `metricas_sin_etiquetas.py` para el híbrido) | 15 usuarios | −0,4099 | 0,13 | −0,3435 | 0,21 |
| Contraste por usuario-día con el LSTM repetido (no son observaciones independientes) | 60.022 / 1.615 días | −0,1717 / −0,1585 | — | — | — |

**Qué conjunto usar.** El resto de la tabla se mide sobre los conjuntos de test de cada modelo: 12.236 usuario-días IF y 37.254 secuencias LSTM. Esos conjuntos solo comparten **15 usuarios**, porque IF usa un split temporal y LSTM un split por usuario. Con n=15 la correlación (−0,41) no es significativa (p=0,13). Se recomienda citar la de 234 usuarios y aclarar el conjunto. Es el mismo n que tenía la cifra anterior (−0,20).

**Texto propuesto (celda):** `−0,22 (Pearson; 234 usuarios con cobertura completa, p < 0,001)`

**Nota al pie o al texto (opcional):** "Restringida a los 15 usuarios presentes en ambos conjuntos de test, r = −0,41 (p = 0,13, no significativa)."

---

## 3. Marcador (b): las tres detecciones atribuibles de 10.6.2

Replay vigente (umbral 70: `score_max ≥ 70` con `score_previo < 70`). El script verifica que coinciden la definición por puntaje y la definición por nivel (`atribuible_alto`).

| Usuario (seudónimo CLUE-LDS) | Escenario | Puntaje previo → máximo | Nivel previo → máximo | Cobertura | Regla de piso | Variables de la explicación |
|---|---|---|---|---|---|---|
| `civilian-gray-weasel-garagemanager` | E4 combinado | 64,4 → **70,6** | medio → **alto** | completa (IF + LSTM) | no | `off_hours_ratio` (+2,1), `avg_hour` (−2,1), `type_entropy` (−1,6) |
| `vivacious-aquamarine-prawn-streettrader` | E2 fuera de horario | 68,8 → **72,9** | medio → **alto** | completa (IF + LSTM) | no | `avg_hour` (−2,4), `off_hours_ratio` (+2,1), `type_entropy` (−1,6) |
| `vivacious-aquamarine-prawn-streettrader` | E4 combinado | 68,8 → **72,8** | medio → **alto** | completa (IF + LSTM) | no | `off_hours_ratio` (+2,1), `avg_hour` (−2,1), `type_entropy` (−1,6) |

Ninguna llegó a crítico (0/60). Las tres explicaciones son 100 % de variables de IsolationForest. Con el juego anterior había una cuarta (E1, `civilian-gray-weasel`, 65,4 → 70,1) que con el vigente desaparece.

**Texto propuesto:** "Las tres detecciones atribuibles corresponden a dos usuarios con cobertura completa (IsolationForest y LSTM): `civilian-gray-weasel-garagemanager` en el escenario combinado (de 64,4 a 70,6) y `vivacious-aquamarine-prawn-streettrader` en los escenarios fuera de horario y combinado (de 68,8 a 72,9 y 72,8). Las tres cruzan apenas el límite de alto (70), sin regla de piso, y se explican solo por variables de IsolationForest (`off_hours_ratio`, `avg_hour`, `type_entropy`)."

---

## 4. Marcador (c): curva completa

**¿Se puede?** Sí, sin reentrenar y sin servicios reales.
- `dias_normales.csv` guarda solo el nivel, pero el replay es determinista.
- Se lo volvió a correr con un *wrapper* que guarda el `risk_score_hibrido` de cierre de cada (uid, día). Es el último evento del día, el mismo criterio con el que el script asigna el nivel.
- `curva_umbral.tasa_base()` ya soportaba una columna de puntaje, y con ella calcula la curva completa sin cambios.
- Control de reproducción contra X4 (otra PC, 08/10), todo idéntico:
  - atribuibles 0/1/0/2 y la detección atribuible en los 11 umbrales;
  - tasa por nivel ≥ alto de 100/650, con 79/553 en cobertura completa y 21/97 en parcial;
  - puntajes de la tabla del §3.

**Tabla** (`informes_codigo_e75/modelo/curva_completa.csv` / `.md`). Detección atribuible por escenario, como % de 15 usuarios. Días sin inyección con puntaje de cierre ≥ t, como % de usuario-días.

| t | E1 exfiltración | E2 fuera de horario | E3 cambio de país | E4 combinado | Días sin inyección (total) | Cobertura completa | Cobertura parcial |
|---|---|---|---|---|---|---|---|
| 40 | 6,7 (1/15) | 6,7 (1/15) | 0,0 (0/15) | 6,7 (1/15) | 98,9 (643/650) | 100,0 (553/553) | 92,8 (90/97) |
| 45 | 6,7 (1/15) | 6,7 (1/15) | 0,0 (0/15) | 6,7 (1/15) | 96,6 (628/650) | 98,9 (547/553) | 83,5 (81/97) |
| 50 | 13,3 (2/15) | 13,3 (2/15) | 13,3 (2/15) | 13,3 (2/15) | 88,5 (575/650) | 91,3 (505/553) | 72,2 (70/97) |
| 55 | 13,3 (2/15) | 26,7 (4/15) | 20,0 (3/15) | 33,3 (5/15) | 71,1 (462/650) | 73,6 (407/553) | 56,7 (55/97) |
| 60 | 13,3 (2/15) | 26,7 (4/15) | 13,3 (2/15) | 26,7 (4/15) | 45,1 (293/650) | 45,4 (251/553) | 43,3 (42/97) |
| 65 | 13,3 (2/15) | 26,7 (4/15) | 26,7 (4/15) | 33,3 (5/15) | 26,3 (171/650) | 24,9 (138/553) | 34,0 (33/97) |
| 70 | 0,0 (0/15) | 6,7 (1/15) | 0,0 (0/15) | 13,3 (2/15) | 14,2 (92/650) | 12,8 (71/553) | 21,6 (21/97) |
| 75 | 0,0 (0/15) | 6,7 (1/15) | 0,0 (0/15) | 6,7 (1/15) | 5,2 (34/650) | 4,3 (24/553) | 10,3 (10/97) |
| 80 | 0,0 (0/15) | 0,0 (0/15) | 0,0 (0/15) | 0,0 (0/15) | 1,9 (12/650) | 1,1 (6/553) | 6,2 (6/97) |
| 85 | 0,0 (0/15) | 6,7 (1/15) | 0,0 (0/15) | 6,7 (1/15) | 0,1 (1/650) | 0,2 (1/553) | 0,0 (0/97) |
| 90 | 0,0 (0/15) | 0,0 (0/15) | 0,0 (0/15) | 0,0 (0/15) | 0,0 (0/650) | 0,0 (0/553) | 0,0 (0/97) |

**Puntaje contra nivel en t=70.**
- El puntaje numérico da **14,2 %** (12,8 % en completa, 21,6 % en parcial).
- El nivel ≥ alto da **15,4 %** (14,3 % y 21,6 %).
- Los 8 días de diferencia son de la `regla_piso`: días con puntaje < 70 que suben a alto porque un modelo marcó anomalía. Los 8 son de cobertura completa.
- En t=90 ambos dan 0 %.
- Las cifras de 14,3 % y 21,6 % de la tesis son **por nivel** y siguen siendo correctas si se aclara que incluyen el piso.

**Lectura de la zona 55-65.** Es donde la detección atribuible llega al máximo (33,3 % en E4 con t=55 y t=65). Pero ahí el 26-71 % de los usuario-días sin inyección también supera el umbral. En t=70 la tasa base baja a 14 % y la detección cae a 0-13 %. No hay umbral que separe bien: las curvas de detección quedan por debajo o a la par de la tasa base en todo el rango.

**Figura:**
- Archivos: `informes_codigo_e75/modelo/curva_umbral_completa.pdf` (vectorial) y `.png` (300 dpi).
- Se generó con `curva_umbral.grafico()` sin modificar: mismo estilo que la figura actual (16 × 9 cm, 9 pt, sin título).
- La línea negra de "Días sin inyección ≥ umbral" ahora es continua de 40 a 90.
- Para la tesis hay que copiar el PDF a `images/pruebas/curva_umbral.pdf` del repo de LaTeX. No se hizo, porque está fuera de este repo.

**Texto propuesto (reemplaza el marcador):** "Con el puntaje de cierre de cada día, la tasa de días sin inyección que superan el umbral cae de 98,9 % con t=40 a 71,1 % con t=55, 26,3 % con t=65, 14,2 % con t=70 y 0 % con t=90. En la zona de 55 a 65, donde la detección atribuible alcanza su máximo (33,3 % en el escenario combinado), entre una cuarta parte y dos tercios de los días normales también superarían el umbral. En ningún umbral la detección atribuible supera con claridad a la tasa de alertas sobre días normales. (Con el nivel de cierre, que incluye la regla de piso, la tasa en t=70 es 15,4 %.)"

---

## 5. Coherencia con los números ya escritos en la tesis

| Cifra en la tesis | Recalculado hoy | Estado |
|---|---|---|
| Mediana 42,0 | 41,95 (61.284 usuario-días, 909 uids) | Coincide (redondeo) |
| p95 69,3 | 69,34 | Coincide |
| p99 82,8 | 82,81 | Coincide |
| 13,3 % de detección en el escenario combinado (t=70) | E4 2/15 = 13,3 % | Coincide |
| 14,3 % de alertas, cobertura completa | 79/553 = 14,29 % por **nivel** (con piso); 12,8 % por puntaje | Coincide. Aclarar que es por nivel ≥ alto |
| 21,6 % de alertas, cobertura parcial | 21/97 = 21,65 % (igual por nivel que por puntaje) | Coincide |
| ISO 0,81 %, LSTM 4,18 %, Jaccard 0,111 (si están en la tabla) | 99/12.236 = 0,81 %; 1.558/37.254 = 4,18 %; 6/54 = 0,111 | Coincide |
| HOLDOUT (ROC-AUC, recall, FPR) | **No reverificable en esta PC**: no existe `data/benchmark/ampliado/`, y HOLDOUT es de un solo uso. Valores de referencia verificados contra el CSV el 08/10 en la otra PC (`docs/e75/x2b_origen_cifras.md` §4, `x4_cifras.md` §3): ROC-AUC del híbrido S2 k=10 sin país **0,80 [0,76–0,84]**; recall ≥ alto S2 k=5 con país **0,99 [0,98–1,00]**; FPR ≥ alto del híbrido en los negativos HOLDOUT **4,3 %** (253/5.894); FPR ISO ≥ 70 **0,31 [0,19–0,44]** | Comparar a mano con la tesis; no tengo el `.tex` |

**Diferencias y avisos:**
1. **"CLUE-LDS más 92 eventos reales del agente" es incorrecto** (X5 §4, confirmado allí por conteo). Ninguno de los 92 es un evento real del agente: 65 son de uids de test o verificación, que no llegan a los datos limpios, y 27 son reproducciones de eventos de CLUE que entran como duplicados. Texto sugerido: "CLUE-LDS (50.522.931 eventos; 8.494.616 tras la limpieza), con 27 eventos duplicados por reproducciones de prueba, sin efecto práctico".
2. **Pearson:** si la tabla dice "mismo conjunto que el resto", ese conjunto común tiene solo 15 usuarios (r=−0,41, no significativa). La cifra robusta es la de 234 usuarios (§2).
3. **La tasa de 14,3 % / 21,6 % es por nivel, con regla de piso.** Si la tesis la presenta como "puntaje ≥ 70", la cifra correcta es 12,8 % / 21,6 % (total 14,2 % en vez de 15,4 %).
4. **La figura actual de la curva** (por nivel, solo los puntos 70 y 90) queda reemplazada por la curva completa de arriba. Los valores de detección atribuible no cambian.
5. **Fuera de esta PC:** `reports/validacion_escenarios/` local es del juego 23/08 (04/10) y no sirve como fuente. El `data/` de esta PC no tiene los artefactos de `feature/` ni las salidas de Fase6 vigentes: solo están en `scripts/models_snapshot_20261006/`. Si se restaura un `data/feature` del 26/08 en el repo, la API cargaría escaladores que no corresponden al modelo.

## No corrido

- **HOLDOUT** (`puntuar.py --holdout`, `metricas.py --holdout`, `x4_cifras_vigentes.precision_holdout()`): falta `data/benchmark/ampliado/`, escriben en `data/benchmark/` y HOLDOUT es de un solo uso.
- **`x4_cifras_vigentes.py` completo:** su `main` llama a `precision_holdout()`. Se usó solo `correlacion()`.
- **`curva_umbral.pais()`:** sobre el `clean_valid` del 23/08 daría 8.494.589 eventos en vez de 8.494.616, así que no se usó. El dato de 99,95 % de país `unknown` sigue siendo el de X4.

## Salidas

`informes_codigo_e75/modelo/`:
- `e75_04_modelo.py`
- `curva_completa.csv` y `curva_completa.md`
- `curva_umbral_completa.pdf` y `.png`
- `replay/`: `resultados.csv`, `dias_normales.csv`, `dias_normales_score.csv`, `manifiesto.csv` y `resumen.csv`
