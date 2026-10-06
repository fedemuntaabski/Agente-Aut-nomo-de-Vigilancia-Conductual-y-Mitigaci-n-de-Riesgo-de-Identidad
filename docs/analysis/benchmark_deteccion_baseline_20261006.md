# Benchmark de detección: línea de base de los modelos vigentes (2026-10-06)

**Rama:** `feature/benchmark-deteccion`, creada desde `fix/higiene-pipeline-entrenamiento` después de commitear la sesión de higiene (`a179c42`, a pedido del autor). Sin commits de esta sesión.
**Punto de partida:** `diagnostico_entrenamiento_modelos.md` (hallazgo crítico: no existe ninguna medida de detección) y `sesion_higiene_pipeline_20261006.md`.
**Alcance:** no se modificó ni se reentrenó ningún modelo, no se tocaron notebooks ni artefactos, no se escribió en Redis ni en Postgres reales. Todo corrió con `SUPABASE_DB_URL=` vacío y FakeRedis. Cuando un script intentó escribir en `eventos_crudos` (Paso 4, vía `process_event`), la escritura falló con `SUPABASE_DB_URL no configurada`, que es lo esperado.
**Qué se quiere detectar:** exfiltración o uso indebido del puesto de trabajo, en la medida en que CLUE-LDS lo permite representar.

---

## 0. Fix previo: aislamiento de la suite (hallazgo nuevo 1 de la sesión anterior)

`api/tests/conftest.py` ya fijaba `SUPABASE_DB_URL`, `SMTP_HOST` y `GEMINI_API_KEY` vacías al importarse y neutralizaba las escrituras de `history_store`. Faltaba cubrir Redis: `SCORING_FAKE_REDIS` se fijaba archivo por archivo, y el `.env` de la raíz apunta a Upstash real. Cambio:
- `ENTORNO_SIN_SERVICIOS_REALES` = `SUPABASE_DB_URL=""`, `SMTP_HOST=""`, `GEMINI_API_KEY=""`, `SCORING_FAKE_REDIS="1"`, `IAM_PROVIDER="none"`. Se aplica al importar el módulo (antes de cualquier `app.*`) y además con una fixture **autouse**, `_entorno_sin_servicios_reales`, que lo vuelve a fijar con `monkeypatch.setenv` en cada test.
- `SCORING_DISABLE_SCHEDULER="1"` solo a nivel módulo, porque `test_deploy_flags.py` lo borra por test a propósito.

Resultado: `api/tests` **229 passed** y `agent/tests` **86 passed**, con las variables de la sesión anterior. `api/tests` también da 229 passed sin exportar `SUPABASE_DB_URL` ni `SCORING_FAKE_REDIS`. No se borró ninguna fila de `eventos_crudos`.

---

## 1. Diseño final de escenarios

### 1.1 Base, víctimas y ventanas

- **Período:** test temporal de IsoForest. Fase4 entrena con `date <= p80 = 2021-08-02`, así que el primer día de test es **2021-08-03**. Así quedan los 12.236 usuario-días de `isoforest_test_results.parquet`. Un primer intento con `>= 2021-08-02` metía 32 días de train y se corrigió.
- **Víctimas:** con el split TEST del LSTM solo quedaban 15 usuarios con actividad post-corte (14 con ≥5 días; uno tiene 2 eventos). Era menos que el mínimo de ~15 usables, así que **el autor eligió sumar el split VAL**. Los usuarios de VAL no se usaron para ajustar pesos, solo para el early stopping: es una fuga leve. Resultado: **27 víctimas (14 test + 13 val)** con ≥5 días activos post-corte. Las métricas se reportan también para el subconjunto solo-TEST.
- **Ventanas:** hasta 3 por víctima, de 7 días calendario, no solapadas y con ≥2 días activos (equivale al `days_after=2` de los autores). Salen 77 ventanas (24 víctimas con 3, 2 con 2 y 1 con 1). T = 00:00 UTC del día elegido.
- **Mundo** = (víctima, ventana, escenario, país): la historia original completa hasta T más la ventana modificada, truncada al final de la ventana. Son 924 mundos.
- **Positivos:** los usuario-días de cada mundo, porque todos contienen al menos un evento modificado. **Negativos:** los 3.549 usuario-días originales de test de las víctimas. Para la carga de alertas se usa además toda la población de test (12.236 usuario-días, 262 usuarios).
- Seed 42. Generar dos veces da los mismos sha256 en `manifest.json` (verificado).

### 1.2 Escenarios

| Escenario | Construcción | Parámetros |
|---|---|---|
| **S1_similar / S1_disimil**: account hijacking por swap | Desde T, los eventos de la víctima en la ventana se reemplazan por los del donante en esa misma ventana. | Similitud de los autores, calculada sobre la historia anterior a T. Donante = el de mayor (similar) o menor (disímil) similitud. Similitud media: 0,71 en S1_similar y 0,25 en S1_disimil. En las 77 ventanas los dos donantes son distintos. |
| **S2_k2 / k5 / k10**: exfiltración inyectada | En cada día activo de la ventana se agrega una ráfaga y se conservan los eventos originales. | Tipos `file_accessed`, `file_copied`, `file_written`, `shared_link`, `shared_email` y `public_share_accessed`, todos del vocabulario de `type_encoding.pkl` (se verifica con un assert). n/día = k × la mediana diaria de `n_file_events` de la víctima antes de T, con piso 5. La ráfaga arranca a una hora tomada de la distribución horaria de la propia víctima, así S2 aísla el volumen del horario. Los eventos quedan separados por 2-10 s. |
| **S3**: uso fuera de horario | Los eventos de la víctima de cada día de la ventana se reubican en **02:00-05:00, hora de Viena**. | Se conserva el orden. Si el span del día supera 3 h se rescala linealmente; si no, solo se desplaza. Conversión: `tz_localize("Europe/Vienna").tz_convert("UTC")`, que da 01:00-04:00 UTC en invierno y 00:00-03:00 UTC en verano. Se arranca a las 02:00 y no a la 01:00 para que en verano nada caiga en el día UTC anterior. En los días de cambio de hora se usa `nonexistent="shift_forward"` y `ambiguous=True`. |

Cada escenario tiene una versión `sin_pais` y una `con_pais`:
- **sin_pais:** los eventos conservan la ubicación original, que en el 99,8% de los casos es `unknown`. Las inyecciones de S2 usan el país habitual de la víctima.
- **con_pais:** los eventos modificados o inyectados llevan `countryCode=RU`.

Consecuencia que importa para leer la tabla: en S1 y S3 con país, **todos** los eventos del día son RU. Entonces `n_distinct_countries` vale 1 e IsoForest no ve el cambio; solo el LSTM ve un único `country_changed`, en el primer evento. En S2 con país, cada día mezcla eventos `unknown` y RU, así que `n_distinct_countries` vale 2.

### 1.3 En qué se aparta del método de los autores

Herramienta de los autores: [`ait-aecid/clue-lds`](https://github.com/ait-aecid/clue-lds), con `get_user_similarity.py` y `generate_test_file.py`.

| Autores | Este benchmark |
|---|---|
| Similitud `0.3·min(epd)/max(epd) + 0.7·Jaccard(tipos)` (pesos por defecto) | **Igual**: fórmula y pesos reproducidos tal cual (epd = eventos por día activo) |
| `min_days=25` para los dos usuarios | Se aplica a los donantes. A las víctimas se les pide ≥5 días post-corte, porque si no casi no quedan víctimas (ver 1.1). |
| Pares elegidos al azar con similitud en [0,1, 0,6] | Se toman los **extremos** (máxima y mínima similitud) para tener dos variantes contrastadas. S1_similar puede superar 0,6. |
| Swap **mutuo** (cada usuario del par recibe los eventos del otro) | Swap **unidireccional**: solo se modifica la víctima |
| Instante de swap aleatorio, sin desplazar timestamps (los dos usuarios activos) | **Igual**: el donante tiene que estar activo (≥2 días) en la misma ventana, así que no hace falta desplazar timestamps. T queda alineado a las 00:00 UTC. |
| Etiqueta por usuario desde el instante del swap, sin fin | Etiqueta por usuario-día dentro de una ventana de 7 días |
| Donantes de cualquier usuario | Donantes solo de TEST∪VAL del LSTM, para que el LSTM no haya visto sus secuencias |

S2 y S3 no son métodos de los autores: son escenarios sintéticos propios.

---

## 2. Scoring offline

`scripts/benchmark/puntuar.py --run base --artifacts-dir <raíz> --tag <tag>` reusa las funciones de producción:
- **Features:** `features.DailyAggregateAccumulator` (día cerrado) y `features.compute_lstm_event_features`, con la regla de `lstm_service.update_lstm_buffer`: un tipo fuera del vocabulario no entra al buffer pero sí actualiza la continuidad. Los chunks de 50 se arman desde el evento 0 de la historia completa de cada usuario.
- **ISO:** el mismo `scaler.transform`, `decision_function`/`predict` y `_score_common.to_risk_percentile` que `score_isoforest`, en batch. Un assert sobre una muestra verifica que da lo mismo que `score_isoforest`.
- **LSTM:** `_audit_common.reconstruction_error` en batch. Un assert sobre una muestra verifica que da lo mismo que `_score_chunk`. El risk usuario-día es el percentil de la **media acumulada** de los chunks cerrados hasta el fin de ese día, igual que `compute_lstm_user_risk` en producción. No se usa la media total con datos futuros.
- **Híbrido "core":** `combine_weighted_average(w_iso=0,5)` si el usuario ya cerró ≥1 chunk y solo ISO si no; después `assign_nivel_con_piso` con los umbrales 40/70/90 y el piso `alto` de `config_score_hibrido.json`. **Variante decay:** `apply_temporal_decay` sobre la serie diaria, que equivale al ancla de producción en el último evento del día.
- **Blend personal (Fase 2a): no incluido.** Para reproducirlo hay que hacer replay evento a evento (Welford sobre agregados parciales, congelamiento por anomalía), y eso tarda ~22 min solo para el usuario más grande. Tampoco se reproduce E.1: el benchmark trabaja con el **día cerrado**, no con el agregado parcial en cada evento.
- **Paridad con las salidas offline del mismo set** (chequeo automático en `puntuar.py`):
  - ISO contra `isoforest_risk_full.parquet` (Fase6): 61.283 de 61.284 usuario-días idénticos (diff 0). Los 12.268 días post-corte son idénticos, y también `risk_iso` e `is_anomaly`.
  - LSTM contra `lstm_test_results.parquet` (Fase5): los 36 usuarios de test tienen el mismo número de chunks y el error es idéntico (diff relativa máxima 0).
  - El único día que difiere (`silent-gray-hawk-salesassistant`, 2020-05-05, pre-corte) es un **skew menor de producción**. `features.location_country` devuelve `None` cuando `countryCode` viene nulo (la clave existe), y `None` cuenta como un país más en `n_distinct_countries` (2 contra 1 offline, porque `nunique` ignora los nulos). No afecta el benchmark. Queda anotado como hallazgo.
- `--artifacts-dir` resuelve las 9 rutas de `ARTIFACT_PATHS` relativas a la raíz dada, así que se puede evaluar un candidato sin tocar los artefactos vigentes.

**Tiempos:** generación ~20 s, scoring ~2,3 min (8,5 M eventos, 186 k chunks), métricas con 1.000 remuestreos ~6 min. Una corrida completa tarda ~9 min, dentro del tope de 20 min, así que no hubo que reducir víctimas.

---

## 3. Métricas (víctimas TEST+VAL, IC 95% por bootstrap sobre víctimas, 1.000 remuestreos)

Negativos: 3.549 usuario-días limpios de las 27 víctimas. Las FPR no dependen del escenario:
- **FPR ≥70 (alto):** ISO 0,27 [0,16–0,38] · LSTM 0,04 [0,00–0,10] · híbrido 0,04 [0,01–0,08] · híbrido+decay 0,03 [0,01–0,08].
- **FPR ≥90 (crítico):** ISO 0,04 [0,02–0,08] · LSTM 0,01 · híbrido 0,00 · híbrido+decay 0,00.

Como componentes, "≥70" en ISO o en LSTM es el percentil 70 de train, así que por construcción marca ~30% de los días normales. El umbral operativo real es el **nivel del híbrido**.

`lstm_seq` es el error por secuencia (chunk de 50). Positivos = chunks que contienen al menos un evento modificado; negativos = chunks originales post-corte de las víctimas. Solo tiene AUC.

**ROC-AUC**

| escenario | país | n_pos | iso | lstm | hibrido | hibrido_decay | lstm_seq |
|---|---|---|---|---|---|---|---|
| S1_disimil | con_pais | 308 | 0.58 [0.49–0.67] | 0.64 [0.56–0.71] | 0.64 [0.55–0.73] | 0.63 [0.53–0.72] | 0.47 [0.33–0.61] |
| S1_disimil | sin_pais | 308 | 0.58 [0.49–0.67] | 0.55 [0.47–0.63] | 0.60 [0.49–0.69] | 0.59 [0.49–0.69] | 0.45 [0.31–0.60] |
| S1_similar | con_pais | 348 | 0.51 [0.42–0.60] | 0.57 [0.51–0.65] | 0.58 [0.48–0.67] | 0.56 [0.46–0.65] | 0.56 [0.39–0.70] |
| S1_similar | sin_pais | 348 | 0.51 [0.43–0.61] | 0.50 [0.44–0.57] | 0.53 [0.44–0.62] | 0.52 [0.43–0.62] | 0.54 [0.37–0.69] |
| S2_k2 | con_pais | 336 | 1.00 [0.99–1.00] | 0.74 [0.69–0.81] | 0.97 [0.94–0.99] | 0.86 [0.82–0.92] | 0.97 [0.94–1.00] |
| S2_k2 | sin_pais | 336 | 0.80 [0.75–0.86] | 0.52 [0.46–0.59] | 0.78 [0.72–0.85] | 0.71 [0.65–0.80] | 0.67 [0.49–0.80] |
| S2_k5 | con_pais | 336 | 1.00 [0.99–1.00] | 0.78 [0.71–0.85] | 0.97 [0.94–0.99] | 0.87 [0.82–0.92] | 0.94 [0.87–1.00] |
| S2_k5 | sin_pais | 336 | 0.89 [0.84–0.94] | 0.53 [0.46–0.60] | 0.84 [0.77–0.91] | 0.75 [0.69–0.85] | 0.66 [0.47–0.82] |
| S2_k10 | con_pais | 336 | 1.00 [0.99–1.00] | 0.81 [0.74–0.88] | 0.97 [0.95–1.00] | 0.88 [0.83–0.93] | 0.93 [0.86–0.99] |
| S2_k10 | sin_pais | 336 | 0.91 [0.86–0.95] | 0.53 [0.46–0.60] | 0.84 [0.78–0.91] | 0.76 [0.68–0.85] | 0.65 [0.44–0.82] |
| S3 | con_pais | 336 | 0.93 [0.88–0.97] | 0.58 [0.52–0.66] | 0.89 [0.84–0.95] | 0.79 [0.72–0.87] | 0.56 [0.48–0.63] |
| S3 | sin_pais | 336 | 0.93 [0.88–0.96] | 0.51 [0.44–0.58] | 0.86 [0.80–0.93] | 0.77 [0.70–0.86] | 0.54 [0.46–0.62] |

**PR-AUC** (prevalencia de positivos ≈ 0,08-0,09)

| escenario | país | iso | lstm | hibrido | hibrido_decay | lstm_seq |
|---|---|---|---|---|---|---|
| S1_disimil | con_pais | 0.10 [0.07–0.18] | 0.16 [0.11–0.24] | 0.17 [0.11–0.32] | 0.15 [0.10–0.33] | 0.08 [0.06–0.14] |
| S1_disimil | sin_pais | 0.10 [0.07–0.18] | 0.12 [0.08–0.18] | 0.14 [0.09–0.28] | 0.13 [0.08–0.29] | 0.04 [0.02–0.09] |
| S1_similar | con_pais | 0.09 [0.06–0.15] | 0.13 [0.10–0.24] | 0.11 [0.08–0.22] | 0.10 [0.07–0.19] | 0.12 [0.09–0.20] |
| S1_similar | sin_pais | 0.09 [0.06–0.15] | 0.10 [0.08–0.16] | 0.10 [0.07–0.19] | 0.10 [0.07–0.18] | 0.08 [0.05–0.15] |
| S2_k2 | con_pais | 0.89 [0.83–0.95] | 0.23 [0.17–0.37] | 0.70 [0.54–0.93] | 0.42 [0.31–0.67] | 0.90 [0.86–0.96] |
| S2_k2 | sin_pais | 0.27 [0.22–0.38] | 0.10 [0.09–0.14] | 0.22 [0.18–0.38] | 0.19 [0.14–0.34] | 0.06 [0.04–0.11] |
| S2_k5 | con_pais | 0.91 [0.86–0.96] | 0.26 [0.19–0.45] | 0.73 [0.58–0.95] | 0.43 [0.32–0.70] | 0.84 [0.78–0.95] |
| S2_k5 | sin_pais | 0.39 [0.32–0.53] | 0.10 [0.09–0.14] | 0.29 [0.23–0.50] | 0.21 [0.16–0.38] | 0.09 [0.07–0.14] |
| S2_k10 | con_pais | 0.92 [0.87–0.97] | 0.26 [0.18–0.51] | 0.75 [0.60–0.96] | 0.43 [0.31–0.71] | 0.83 [0.78–0.93] |
| S2_k10 | sin_pais | 0.44 [0.36–0.58] | 0.10 [0.08–0.14] | 0.29 [0.24–0.49] | 0.19 [0.15–0.37] | 0.13 [0.11–0.19] |
| S3 | con_pais | 0.42 [0.32–0.61] | 0.12 [0.10–0.16] | 0.38 [0.30–0.65] | 0.24 [0.18–0.46] | 0.11 [0.09–0.16] |
| S3 | sin_pais | 0.42 [0.32–0.62] | 0.10 [0.08–0.14] | 0.33 [0.27–0.56] | 0.22 [0.17–0.45] | 0.07 [0.05–0.09] |

**Recall en ≥70 (alto)**. Componentes: risk ≥ 70. Híbrido: nivel con piso ≥ alto.

| escenario | país | iso | lstm | hibrido | hibrido_decay |
|---|---|---|---|---|---|
| S1_disimil | con_pais | 0.42 [0.32–0.50] | 0.21 [0.08–0.38] | 0.21 [0.08–0.34] | 0.14 [0.03–0.26] |
| S1_disimil | sin_pais | 0.42 [0.33–0.50] | 0.17 [0.03–0.33] | 0.17 [0.05–0.28] | 0.12 [0.02–0.25] |
| S1_similar | con_pais | 0.28 [0.15–0.41] | 0.15 [0.06–0.25] | 0.07 [0.03–0.15] | 0.02 [0.00–0.05] |
| S1_similar | sin_pais | 0.28 [0.16–0.41] | 0.09 [0.03–0.19] | 0.07 [0.02–0.13] | 0.02 [0.00–0.04] |
| S2_k2 | con_pais | 1.00 [1.00–1.00] | 0.16 [0.07–0.28] | 0.95 [0.91–0.99] | 0.89 [0.85–0.94] |
| S2_k2 | sin_pais | 0.71 [0.61–0.79] | 0.09 [0.02–0.19] | 0.20 [0.11–0.30] | 0.17 [0.09–0.27] |
| S2_k5 | con_pais | 1.00 [1.00–1.00] | 0.20 [0.11–0.33] | 1.00 [1.00–1.00] | 0.99 [0.99–1.00] |
| S2_k5 | sin_pais | 0.94 [0.91–0.97] | 0.09 [0.02–0.19] | 0.28 [0.16–0.43] | 0.21 [0.10–0.33] |
| S2_k10 | con_pais | 1.00 [1.00–1.00] | 0.27 [0.17–0.41] | 0.99 [0.99–1.00] | 0.99 [0.98–1.00] |
| S2_k10 | sin_pais | 0.97 [0.94–0.99] | 0.09 [0.02–0.19] | 0.32 [0.18–0.48] | 0.23 [0.12–0.37] |
| S3 | con_pais | 1.00 [1.00–1.00] | 0.10 [0.03–0.19] | 0.32 [0.20–0.47] | 0.18 [0.10–0.30] |
| S3 | sin_pais | 1.00 [1.00–1.00] | 0.08 [0.02–0.18] | 0.29 [0.16–0.42] | 0.18 [0.09–0.31] |

**Recall en ≥90 (crítico)**

| escenario | país | iso | lstm | hibrido | hibrido_decay |
|---|---|---|---|---|---|
| S1_disimil | con / sin | 0.02 / 0.02 | 0.00 / 0.00 | 0.00 / 0.00 | 0.00 / 0.00 |
| S1_similar | con / sin | 0.03 / 0.03 | 0.00 / 0.00 | 0.00 / 0.00 | 0.00 / 0.00 |
| S2_k2 | con / sin | 1.00 / 0.25 [0.14–0.37] | 0.05 / 0.00 | 0.15 [0.06–0.26] / 0.00 | 0.06 / 0.00 |
| S2_k5 | con / sin | 1.00 / 0.35 [0.23–0.46] | 0.07 / 0.00 | 0.16 [0.06–0.30] / 0.01 | 0.07 / 0.00 |
| S2_k10 | con / sin | 1.00 / 0.38 [0.25–0.50] | 0.01 / 0.00 | 0.16 [0.07–0.29] / 0.00 | 0.05 / 0.00 |
| S3 | con / sin | 0.36 / 0.36 [0.23–0.51] | 0.01 / 0.01 | 0.01 / 0.01 | 0.00 / 0.00 |

**Precision@k** (k = cantidad de positivos)

| escenario | país | iso | lstm | hibrido | hibrido_decay | lstm_seq |
|---|---|---|---|---|---|---|
| S1_disimil | con_pais | 0.06 [0.01–0.28] | 0.28 [0.10–0.38] | 0.28 [0.16–0.38] | 0.24 [0.13–0.37] | 0.09 [0.07–0.14] |
| S1_disimil | sin_pais | 0.06 [0.01–0.29] | 0.22 [0.07–0.31] | 0.24 [0.13–0.35] | 0.23 [0.12–0.34] | 0.05 [0.04–0.09] |
| S1_similar | con_pais | 0.09 [0.03–0.22] | 0.20 [0.11–0.29] | 0.13 [0.06–0.25] | 0.11 [0.04–0.21] | 0.11 [0.09–0.19] |
| S1_similar | sin_pais | 0.09 [0.04–0.21] | 0.15 [0.08–0.21] | 0.12 [0.05–0.21] | 0.10 [0.03–0.20] | 0.07 [0.06–0.16] |
| S2_k2 | con_pais | 0.93 [0.89–0.96] | 0.25 [0.16–0.43] | 0.69 [0.44–0.85] | 0.45 [0.30–0.62] | 0.92 [0.87–0.97] |
| S2_k2 | sin_pais | 0.31 [0.23–0.46] | 0.14 [0.08–0.19] | 0.26 [0.19–0.40] | 0.21 [0.15–0.33] | 0.10 [0.07–0.14] |
| S2_k5 | con_pais | 0.94 [0.90–0.97] | 0.29 [0.17–0.48] | 0.73 [0.46–0.88] | 0.48 [0.31–0.65] | 0.84 [0.76–0.97] |
| S2_k5 | sin_pais | 0.40 [0.31–0.56] | 0.14 [0.08–0.19] | 0.30 [0.23–0.50] | 0.22 [0.17–0.37] | 0.10 [0.07–0.16] |
| S2_k10 | con_pais | 0.94 [0.90–0.98] | 0.36 [0.13–0.55] | 0.75 [0.48–0.89] | 0.48 [0.32–0.65] | 0.79 [0.72–0.93] |
| S2_k10 | sin_pais | 0.44 [0.34–0.61] | 0.14 [0.08–0.19] | 0.32 [0.24–0.50] | 0.21 [0.17–0.39] | 0.10 [0.06–0.18] |
| S3 | con_pais | 0.47 [0.32–0.65] | 0.14 [0.10–0.23] | 0.40 [0.29–0.60] | 0.28 [0.21–0.43] | 0.11 [0.09–0.14] |
| S3 | sin_pais | 0.47 [0.31–0.66] | 0.13 [0.09–0.19] | 0.36 [0.25–0.52] | 0.26 [0.19–0.42] | 0.07 [0.05–0.09] |

**A FPR igualada.** El híbrido marca alto en el 3,9% de los días limpios; ISO llega a esa misma FPR con un umbral de 90,2. Con ese umbral:

| escenario (sin / con país) | recall ISO | recall híbrido |
|---|---|---|
| S1_disimil | 0.02 / 0.02 | 0.17 / 0.21 |
| S1_similar | 0.03 / 0.03 | 0.07 / 0.07 |
| S2_k2 | 0.24 / 1.00 | 0.20 / 0.95 |
| S2_k5 | 0.34 / 1.00 | 0.28 / 1.00 |
| S2_k10 | 0.37 / 1.00 | 0.32 / 0.99 |
| S3 | 0.35 / 0.35 | 0.29 / 0.32 |

**Sensibilidad, solo víctimas TEST (14 víctimas, ROC-AUC):** el orden entre modelos y los efectos de país se mantienen. Los valores son algo mejores y los IC más anchos: S1_disimil sin país 0,64 / 0,63 / 0,69 (ISO / LSTM / híbrido); S2_k5 sin país 0,94 / 0,60 / 0,93; S3 sin país 0,95 / 0,58 / 0,94. La tabla completa (todas las métricas, los dos subconjuntos) está en `data/benchmark/base/metricas_vigente.md` y `.csv`, y se regenera con `metricas.py`.

**Carga de alertas sobre usuario-días limpios** (IC por bootstrap sobre usuarios)

| base | modelo | usuario-días | usuarios | alto o más | crítico |
|---|---|---|---|---|---|
| víctimas | iso (risk≥70 / ≥90) | 3549 | 27 | 0.27 [0.16–0.38] | 0.04 [0.02–0.08] |
| víctimas | lstm | 3549 | 27 | 0.04 [0.00–0.10] | 0.01 [0.00–0.03] |
| víctimas | híbrido | 3549 | 27 | 0.04 [0.01–0.08] | 0.00 [0.00–0.00] |
| víctimas | híbrido + decay | 3549 | 27 | 0.03 [0.01–0.08] | 0.00 [0.00–0.00] |
| población de test | iso | 12236 | 262 | 0.26 [0.19–0.35] | 0.04 [0.02–0.07] |
| población de test | lstm (*) | 12236 | 262 | 0.09 [0.05–0.13] | 0.02 [0.01–0.04] |
| población de test | híbrido (*) | 12236 | 262 | 0.07 [0.04–0.10] | 0.00 [0.00–0.01] |
| población de test | híbrido + decay (*) | 12236 | 262 | 0.05 [0.03–0.08] | 0.00 [0.00–0.00] |

(*) En la población, el LSTM incluye usuarios del split de train del LSTM.

---

## 4. Conclusiones

1. **IsoForest detecta casi todo lo que este benchmark puede detectar**, y lo hace por volumen y horario: S2 con AUC de 0,80 a 0,91 sin país, S3 con 0,93. Sobre swaps de cuenta (S1) está casi al azar (0,51-0,58). CLUE-LDS no tiene contenido y la mezcla de tipos de un donante es parecida, así que un swap se ve como "otro día normal".
2. **El LSTM, tal como se usa en producción, casi no detecta**: AUC usuario-día de 0,50-0,55 sin país. A nivel secuencia sí reacciona a ráfagas con cambio de país (0,93-0,97), pero el risk por usuario es una **media acumulada** sobre una mediana de 706 chunks históricos. Los ~8 chunks nuevos de una ventana no la mueven: `anom_lstm` no se dispara en ningún positivo. Su mejor resultado relativo está en S1 con país (0,64).
3. **Dependencia del país.** Con un país nuevo mezclado en el día (S2 con país), ISO pasa a AUC 1,00 y recall a ≥90 de 1,00, porque `n_distinct_countries=2` activa `is_anomaly_iso` (98% de los días); el piso de esa anomalía lleva al híbrido a alto en el 95-100% de los casos. Sin país, el recall del híbrido en alto cae a 0,20-0,32. Cuando **todo** el día viene de otro país (S1/S3 con país), ISO no lo ve (`n_distinct_countries=1`) y solo el LSTM gana unos puntos de AUC. El "interruptor de país" decide la detección operativa más que cualquier señal de comportamiento.
4. **¿El híbrido mejora o diluye?** Diluye en lo que ISO detecta: AUC 0,84 contra 0,91 en S2_k10 sin país, 0,86 contra 0,93 en S3. A FPR igualada (~4%) el recall del híbrido queda 4-6 puntos debajo del de ISO. Mejora levemente en los swaps (S1_disimil: recall 0,17-0,21 contra 0,02 de ISO a la misma FPR; AUC 0,60-0,64 contra 0,58), con IC solapados. **El decay empeora en todos los escenarios** (−0,004 a −0,10 de AUC; en S1 la diferencia es mínima, en S2/S3 de −0,07 a −0,10): arrastra días limpios previos sobre un ataque corto.
5. **Carga de alertas:** el híbrido pone en alto el 4% de los usuario-días limpios de las víctimas (7% en toda la población) y prácticamente nunca en crítico. Es razonable para un SOC, pero a ese nivel de alerta, **sin cambio de país solo detecta entre el 7% y el 32% de los positivos**. `critico` sin país no se alcanza en ningún escenario. ISO solo con su umbral de 70 alertaría el 27% de los días: el percentil 70 no sirve como umbral operativo de un componente.

---

## 5. Control de la demo (Paso 4)

Script: `scripts/benchmark/control_demo.py`. Reproduce la secuencia de `caso_bajo_riesgo.py` con sus defaults (8 ciclos, pausa 2 s, `--hora-simulada 11` = 14:00 UTC, país AR). Al arrancar: `login_successful` + `app_enabled`. Por ciclo: `file_created`, `app_enabled`/`app_disabled` (python.exe efímero de 2,5 s) y `file_written`. La secuencia pasa por `hybrid_service.process_event` en proceso, con FakeRedis, usando el `correr()` de `verificacion_demo_vpn_country_changed.py` (se le agregó un parámetro opcional con la lista de eventos). Se compara con la variante B de demo_exfil (14 ciclos, siempre AR, 15:00 UTC), que se reproduce idéntica a la de la sesión anterior.

**caso_bajo_riesgo: último evento de cada ciclo**

| ciclo | n | país | risk_iso | anom_iso | risk_lstm | chunks | híbrido | nivel | piso |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 2 | AR | 9.0 | False | — | 0 | 9.0 | bajo | False |
| 1 | 6 | AR | 41.9 | False | — | 0 | 53.2 | medio | False |
| 2 | 10 | AR | 41.4 | False | — | 0 | 57.0 | medio | False |
| 3 | 14 | AR | 37.6 | False | — | 0 | 59.8 | medio | False |
| 4 | 18 | AR | 35.9 | False | — | 0 | 64.6 | medio | False |
| 5 | 22 | AR | 36.0 | False | — | 0 | 67.2 | medio | False |
| 6 | 26 | AR | 36.5 | False | — | 0 | 67.0 | medio | False |
| 7 | 30 | AR | 38.0 | False | — | 0 | 67.2 | medio | False |
| 8 | 34 | AR | 39.7 | False | — | 0 | 67.5 | medio | False |

Máximo del híbrido: 68,5. Niveles en los 34 eventos: 3 en bajo y 31 en medio. **Nunca llega a alto.**

**demo_exfil variante B (siempre AR): último evento de cada ciclo**

| ciclo | n | país | risk_iso | anom_iso | risk_lstm | chunks | híbrido | nivel | piso |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 2 | AR | 18.6 | False | — | 0 | 18.6 | bajo | False |
| 1 | 8 | AR | 77.1 | False | — | 0 | 80.2 | alto | False |
| 2-7 | 14-44 | AR | 75.0-76.8 | False | — | 0 | 76.4-77.2 | alto | False |
| 8 | 50 | AR | 75.3 | False | 8.0 | 1 | 48.8 | medio | False |
| 9-14 | 56-86 | AR | 75.4-75.8 | False | 8.0 | 1 | 48.9-59.3 | medio | False |

Máximo del híbrido: 82,3. 45 de los 86 eventos quedan en alto.

**Respuesta.** La actividad normal del agente queda en **bajo/medio**: no alcanza alto. Pero el margen es de **1,5 puntos** (68,5 contra el umbral de 70), y el responsable no es IsoForest (risk_iso ~36-42) sino el **blend personal**. Con n ≥ 20, `w_personal = 0,7`, así que en el ciclo 8 queda 67,5 = 0,3·39,7 + 0,7·p, con p ≈ 79. Es el sesgo del RMS de dos colas en usuarios inmaduros documentado en CLAUDE.md (mediana ~78-79/100).

Efectos señalados:
- **Cold-start / agregado parcial (E.1):** el primer evento (`login_successful`) da risk_iso 51,8 (medio), y el segundo cae a 9,0. Con 1-2 eventos el agregado parcial del día está fuera del régimen de entrenamiento. En la demo_exfil, `alto` en los ciclos 1-7 sale del agregado parcial de ISO (~76) con el híbrido 100% ISO, porque todavía no hay chunk LSTM.
- **Salto al primer chunk:** en demo_exfil B, el chunk 1 (n=50, risk LSTM 8) baja el híbrido de 76,6 a 48,8 de un evento al otro: la discontinuidad 100% ISO → 50/50 que ya está documentada. caso_bajo_riesgo (34 eventos) nunca cierra un chunk: toda la escena es cold-start.
- La diferencia entre las dos escenas está en ISO (risk ~76 contra ~38), o sea en la mezcla y el volumen de tipos de archivo (`file_renamed`/`file_deleted` en demo_exfil), y no en el LSTM. Las horas difieren en 1 h (14 contra 15 UTC); las dos caen en horario laboral UTC.

---

## 6. Limitaciones del benchmark

- **No representa la telemetría de host.** Todos los escenarios están construidos con el vocabulario de colaboración cloud de CLUE-LDS (hBOX/Nextcloud). Producción recibe procesos, archivos locales y conexiones traducidos a ese vocabulario con otra semántica (E.3). Este benchmark mide qué detectan los modelos **en su propio dominio**, no qué detectarían sobre el agente. El control de la demo (Paso 4) es la única medición sobre secuencias tipo agente, y es una sola escena sin etiquetas.
- **Escenarios sintéticos.** S2 (ráfagas con espaciado uniforme) y S3 (reubicación lineal) son modelos simples de un ataque. Un atacante real mezcla, espacia y se camufla. Los positivos de S2 se detectan sobre todo por volumen; un S2 con k < 2 no se probó.
- **S1 es una aproximación del método de los autores** (sección 1.3): swap unidireccional, extremos de similitud y ventana de 7 días. La etiqueta es por usuario-día y no por usuario desde T.
- **Sin blend personal y a día cerrado.** No se reproducen el blend personal (Fase 2a) ni el agregado parcial por evento (E.1). Por el Paso 4, ambos **suben** el score en usuarios nuevos y con pocos eventos. El nivel de producción puede diferir del de esta tabla, sobre todo en carga de alertas.
- **Víctimas de VAL** (13 de 27): el LSTM no se entrenó con ellas, pero se usaron para el early stopping. El subconjunto solo-TEST da conclusiones equivalentes.
- **Pocas víctimas:** 27 clusters, así que los IC son anchos (±0,05-0,15 de AUC). Las diferencias chicas entre híbrido e ISO en S1 no son significativas.
- **País:** CLUE tiene `unknown` en el 99,8% de los eventos. "Con país" es una inyección artificial de RU que no depende de ninguna distribución real de ubicaciones.
- **Población de test para carga de alertas:** el LSTM y el híbrido incluyen usuarios que el LSTM usó en train.
- **Similitud de donantes:** se usan los criterios de los autores (frecuencia y Jaccard de tipos). No consideran horario ni secuencia, así que un donante "similar" puede tener otro horario.

---

## 7. Hallazgos nuevos

1. **Skew de producción con `countryCode` nulo:** `features.location_country` devuelve `None` (no `'unknown'`) cuando la clave existe con valor nulo, y `None` cuenta como un país más en `n_distinct_countries`. Offline (`nunique`) no lo cuenta. Afecta 1 de 61.284 usuario-días de CLUE. En producción el agente siempre manda un país.
2. **El LSTM usuario-día queda inerte en usuarios con historia** (media acumulada sobre cientos de chunks): no se dispara `anom_lstm` en ningún positivo, y el piso viene siempre de ISO.
3. **El decay empeora la detección** en todos los escenarios de ventana corta.
4. **La demo "buena" queda a 1,5 puntos de alto**, por el sesgo del blend personal en usuarios inmaduros, no por los modelos.

---

## 8. Archivos tocados y git status

**Commit previo (a pedido del autor):** `a179c42 fix(pipeline): higiene del entrenamiento, referencias en el pipeline y filtro de fixtures`, en `fix/higiene-pipeline-entrenamiento`, sin trailers. Quedaron fuera: `.claude/settings.json`, `scripts/analysis/gap_5a_*` y los `docs/general/*.md` sin trackear de sesiones anteriores.

**Modificados en esta sesión (sin commitear)**
- `api/tests/conftest.py`: entorno sin servicios reales + fixture autouse (Paso 0).
- `.gitignore`: `data/benchmark/`.
- `scripts/analysis/verificacion_demo_vpn_country_changed.py`: `correr()` acepta una lista de eventos opcional.

**Nuevos**
- `scripts/benchmark/generar_escenarios.py`, `puntuar.py`, `metricas.py`, `control_demo.py` y `README.md`.
- `docs/analysis/benchmark_deteccion_baseline_20261006.md` (este archivo).

**Salidas (gitignoradas)**, en `data/benchmark/base/`: `mundos.parquet`, `escenarios.parquet`, `manifest.json`, `scores_vigente.parquet`, `secuencias_vigente.parquet`, `metricas_vigente.{csv,md}`, `carga_alertas_vigente.csv`, `control_demo.txt` y `metricas_stdout.txt`.

**`git status --short`** al cierre:

```
 M .claude/settings.json
 M .gitignore
 M api/tests/conftest.py
 M scripts/analysis/verificacion_demo_vpn_country_changed.py
?? docs/analysis/benchmark_deteccion_baseline_20261006.md
?? docs/general/diagnostico_alternativas_agregacion_rms_20260902.md
?? docs/general/gap_5a_full_run_comandos_20260904.md
?? docs/general/rf21_promocion_real_intento2_20260902.md
?? scripts/analysis/gap_5a_checkpoint/
?? scripts/analysis/gap_5a_full_run.pid
?? scripts/benchmark/
```

`.claude/settings.json`, `docs/general/*` y `scripts/analysis/gap_5a_*` venían de antes de la sesión y no se tocaron.
