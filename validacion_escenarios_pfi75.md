# Validación por escenarios inyectados (PFI 75)

Rama `analysis/validacion-escenarios-pfi75`. Script: `scripts/analysis/validacion_escenarios.py`. Salidas: `reports/validacion_escenarios/{manifiesto,resultados,dias_normales,resumen}.csv`. Sin cambios a producción, notebooks ni modelos; sin reentrenar.

## Cómo interpretar estos números
Es una validación sobre **escenarios sintéticos inyectados en historiales reales** de 15 uids. **No es una métrica de precisión global**: CLUE-LDS no tiene etiquetas, no hay recall ni precision calculables, y 15 uids × 1 inyección por escenario es una muestra muy chica. La "tasa de alertas en normal" se mide sobre actividad *presuntamente* legítima (no hay ground truth: un día alto/crítico en el historial puede ser un ataque real no etiquetado). Los ataques los diseñé yo; un atacante real distinto podría ser más o menos visible.

## Método (verificado: es lo que hace el script)
- In-process (`TestClient`), `SCORING_FAKE_REDIS=1`, `SCORING_DISABLE_TIME_WINDOW=1`, `IAM_PROVIDER=none`, Supabase/SMTP/Gemini vacíos, auth sin keys. Windows 10, Python 3.12.3 (`.venv`).
- Selección: uids con eventos en `clean_valid_*.parquet`, presentes en `isoforest_test_results.parquet` con fecha ≥ 2021-08-02, ≥ 50 eventos, ≤ 4000 eventos y ≥ 5 días de test → 47 candidatos; 15 elegidos con `random.Random(42)` (10 535 eventos). Eventos reales convertidos a `EventoIn` (`location.countryCode` = `location_country` del dataset).
- Base: `reset_state` + replay completo del historial por `POST /eventos`. Uid-día = último nivel del día (día cerrado). Se cuentan solo fechas ≥ 2021-08-02.
- Inyección (día = último día del historial + 1), cada escenario sobre un **snapshot/restore** del Redis fake tomado tras el replay (assert de que el restore deja el estado byte-idéntico: pasó en los 60 casos):
  - E1: 30–60 eventos `file_created`/`file_written` alternados, 1 cada 5 s, desde 14:00Z, país habitual.
  - E2: hasta 40 eventos reales del último día de actividad, reubicados entre 02:00–05:00Z.
  - E3: esos mismos eventos a su hora original con otro país (`AT`, o `BR` si el uid ya usa `AT`).
  - E4: E1 desde 03:00Z con otro país.
  - Tipos validados contra `type_encoding.pkl` (assert).
- Niveles: orden derivado de `get_umbrales()` (bajo<medio<alto<critico). "≥ alto" incluye crítico.
- Atribuible: cruza a ≥ alto **estando antes por debajo** (nivel de la última respuesta del historial < alto). Descarta uids que ya estaban en alto por arrastre del decay.

## Resultados (verificado)
### Línea base normal (sin inyección)
650 uid-días de test (15 uids): **16.8 % (109) terminan en `alto` o `critico`**, 0 % en `critico`. Por cobertura: completa 14.6 %, parcial 28.9 %. Muy desigual entre uids: 0 % (3 uids), hasta 77.8 % (uid con 9 días). Los uids con pocos días de historial concentran la tasa alta.

### Tabla resumen (15 uids por escenario)
| escenario | uids | detectados ≥ alto (bruto) | de esos, ya en alto antes | **atribuibles ≥ alto** | detectados ≥ crítico | mediana eventos hasta alto (atribuibles) | tasa base normal (≥ alto) |
|---|---|---|---|---|---|---|---|
| E1 exfiltración | 15 | 3 | 2 | **1** | 0 | 3 | 16.8 % |
| E2 fuera de horario | 15 | 3 | 2 | **1** | 0 | 1 | 16.8 % |
| E3 cambio de país | 15 | 2 | 2 | **0** | 0 | — | 16.8 % |
| E4 combinado | 15 | 4 | 2 | **2** | 0 | 1 | 16.8 % |

(Mediana bruta de eventos hasta alto = 1 en todos, porque los 2 uids que ya estaban en `alto` alertan en el primer evento.)

### Qué explicó las detecciones
Las 4 detecciones atribuibles son de 2 uids (`civilian-gray-weasel-garagemanager`, `vivacious-aquamarine-prawn-streettrader`), cobertura completa, `regla_piso=False`, `w_iso=0.5`. Top features: E2/E4 → `off_hours_ratio` (+2.1) y `avg_hour` (≈ −2.1/−2.4), `type_entropy` (−1.6): **solo features de IsoForest**. De 60 casos, 53 tuvieron explicación 100 % IsoForest y 7 sin explicación (ninguna feature sobre `Z_SCORE_MINIMO`; 6 de esos 7 son E1). Ninguna explicación incluyó features del LSTM. La inyección eleva el score medio (+3.9 a +5.6 puntos de mediana vs. el score previo), pero casi siempre queda en `medio` (scores máx. típicos 55–70 contra umbral `alto` = 70).

### Casos NO detectados (atribuibles)
- E1: 14/15 sin cruzar a alto (incluye los 2 uids ya-alto, que no cuentan). 6 de 15 no mueven ninguna feature sobre el umbral de explicación.
- E2: 14/15; E3: 15/15 (ningún uid cruza por el cambio de país); E4: 13/15.
- Ningún escenario llegó a `critico` (0/60).
- Detalle uid por uid en `resultados.csv` (`atribuible_alto`, `nivel_max`, `score_max`, `top_features`).

## Inferido (no verificado)
- La poca sensibilidad probablemente viene de que el IsoForest trabaja con agregados **diarios** y un día con 30–60 eventos extra en un uid con historial ya ruidoso no es atípico en esas 8 features; y de que el blend con el baseline personal y el decay amortiguan. No se instrumentó para aislar la causa.
- E3 no detecta: el 99.95 % del dataset tiene país `unknown`, así que `country_changed` casi no tiene variabilidad de entrenamiento; además el país no entra al IsoForest diario en el feature set de ese lado. Hipótesis, no confirmada.
- El LSTM no aporta en estos escenarios: la inyección es corta (≤60 eventos, a lo sumo un chunk de 50) y el score LSTM acumula por chunks. Coherente con la limitación documentada en `CLAUDE.md` (salto/cobertura LSTM), no probado aquí.
- Que ningún escenario llegue a crítico sugiere que, con los umbrales actuales (40/70/90) y estos ataques, el enforcement más duro (`terminar_y_denegar`) no se dispara; con 15 uids no se puede estimar una tasa.
- La tasa base alta en uids con pocos días puede reflejar el sesgo del RMS personal documentado en `CLAUDE.md` (inmaduros) en lugar de actividad realmente sospechosa.

## Límites y no hecho
- No se calculó precision/recall, no se modificaron umbrales/pesos, no se reentrenó.
- Una sola realización por uid-escenario (seed fija); sin intervalos de confianza.
- Hora en UTC (las del dataset), sin zona horaria local del usuario.
- `reports/` está ignorado por git: los CSV quedan en disco pero no aparecen en `git status`.
- Prueba de humo previa con 2 uids confirmó el flujo antes de la corrida de 15.
