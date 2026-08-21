# Fase 1 — baseline personal por uid (Welford, 100% aditivo)

Implementación de la Fase 1 diagnosticada en
`docs/general/diagnostico_baseline_personal_por_usuario.md`: estado y
actualización de un baseline personal por uid (media/desvío incremental,
terna Welford `n, mean, m2`, por cada una de las 16 features). Sin blend,
sin decay propio, sin participación en `risk_score_hibrido_dia` /
`nivel_sugerido` / `accion_id` / `regla_piso` — eso queda para una fase
futura no cubierta acá.

## Cambios

### `api/app/scoring/redis_state.py`
- Import nuevo: `ISOFOREST_FEATURE_COLS`, `LSTM_SEQUENCE_FEATURES` desde `features.py` (sin ciclo — `features.py` no importa nada de `app.scoring`).
- Dataclass `WelfordStat` (`n: int`, `mean: float`, `m2: float`).
- Dataclass `PersonalBaselineState` (`iso: dict[str, WelfordStat]`, `lstm: dict[str, WelfordStat]`), inicializada con una entrada por feature.
- Campo nuevo en `UserScoringState`: `personal_baseline: PersonalBaselineState`.
- `_deserialize_baseline()` + uso en `_deserialize()`: tolerante a blobs viejos sin esta key (mismo criterio que `last_day_score`/`last_risk_score_hibrido`) y a features desconocidas (reconstruye solo las keys presentes y conocidas).

### `api/app/scoring/personal_baseline_service.py` (nuevo)
Mismo patrón de nombre que `isoforest_service.py`/`lstm_service.py` (únicos módulos que además de éste importan dataclasses de `redis_state.py`).
- `_update_welford(stat, x)`: paso incremental clásico de Welford.
- `update_personal_baseline(state, iso_feature_dict, lstm_feature_dict, is_anomaly_iso, is_anomaly_lstm_user)`: función pura. Si `is_anomaly_iso` o `is_anomaly_lstm_user` es `True`, devuelve `state` sin tocar — congela las 16 features ese evento. Si `lstm_feature_dict` es `None` (tipo de evento no visto en train, mismo guard que `update_lstm_buffer`), actualiza solo la mitad IsoForest.

### `api/app/scoring/hybrid_service.py` — `_mutate`
- `compute_lstm_user_risk(state.lstm, artifacts)` se adelanta: antes solo se calculaba dentro de la rama `coverage == COBERTURA_COMPLETA`, ahora se calcula siempre, inmediatamente después de `coverage = determine_coverage(...)`. **Sin cambio de valor**: la función ya devuelve `is_anomaly_lstm_user=False` cuando `chunks_completed == 0`, que es exactamente la condición bajo la cual `coverage.py` da `parcial` (`lstm_chunks_completed < 1`) — el valor resuelto es idéntico al que antes solo se calculaba dentro del branch `COBERTURA_COMPLETA`, solo se adelantó el momento del cálculo.
- Justo después, invocación de `update_personal_baseline` (bloque comentado explícitamente en el código como "100% aditivo... NO participa de risk_score_hibrido_dia, nivel_sugerido, accion_id ni regla_piso").
- El resto de `_mutate` (ensamblado de `risk_score_hibrido_dia`, `nivel_sugerido`, `accion_id`, `regla_piso`, response) **no se tocó**.

Grep de `personal_baseline` en `api/` confirma: único escritor `hybrid_service._mutate` (vía `update_personal_baseline`), único lugar que lee ese estado es `personal_baseline_service.py` mismo — ningún cálculo de score lo consume.

### `CLAUDE.md`
Entrada de glosario nueva (`personal_baseline`) documentando el mecanismo, la regla de congelamiento, y — punto 6 del encargo — que la reutilización futura de `UMBRAL_USUARIO_NUEVO_TOTAL_EVENTS=20` como `N_MIN` y `vida_media_dias=3.0` como decay del baseline es una **decisión de diseño ya registrada, sin evidencia empírica propia** (mismo criterio de transparencia que `regla_piso`/`w_iso`), aclarando explícitamente que el código de Fase 1 no consume ninguna de las dos constantes todavía.

### No tocado
`artifacts.py`, RF-19/20/21 (modelo poblacional), frontend/UI — confirmado, ningún archivo de esos entra en el diff.

## Validación — `scripts/run_regression_test.py`

**Bloqueado por un problema de entorno preexistente, no relacionado con este cambio, y no resuelto en esta sesión por decisión explícita del usuario ("saltear regresión, entregar sin validar").**

Evidencia de que el bloqueo es preexistente (no introducido por este diff):
1. Corrida con el intérprete global (`C:\Python312`): falla al importar TensorFlow — `AttributeError: np.complex_ was removed in the NumPy 2.0 release` (numpy 2.2.6 en `AppData\Roaming\Python\Python312\site-packages`, shadow sobre el numpy 1.26.4 pinneado que TensorFlow 2.16.1 necesita).
2. Se confirmó con `git stash -u` + rerun sobre el código **sin mis cambios**: mismo traceback exacto, mismo punto de falla. No es causado por este cambio.
3. Con el intérprete del `.venv` del proyecto (numpy 1.26.4 correcto), el import de TensorFlow y la carga de artefactos del modelo pasan sin problema — el script avanza hasta `main()`.
4. Ahí aparece un segundo bloqueo, distinto e independiente: faltan archivos locales gitignorados que el script requiere —
   `reports/score_hibrido/ejemplos_decaimiento.csv` y `reports/score_hibrido/regresion_fase7/*.jsonl` (`reports/` no está en el repo). El propio script documenta que son prerequisito de `scripts/export_train_references.py` + `scripts/extract_user_events.py`; los `.pkl`/`.json` que sí exigía `export_train_references.py` (`models/score_hibrido/{iso_train_reference.pkl,lstm_user_mean_error_train_reference.pkl,config_score_hibrido.json}`) ya estaban presentes, pero `ejemplos_decaimiento.csv` (aparentemente generado por `Fase6_score_hibrido.ipynb`) y los `.jsonl` de `regresion_fase7/` (generables vía `extract_user_events.py` + `data/clue.json`, presente, 14.8GB) no estaban en este entorno.

**Por qué se espera que el resultado sea idéntico al de siempre, aunque no se corrió**: el cambio es un side-effect puro sobre un campo (`personal_baseline`) que ningún cálculo de score lee (confirmado por grep, ver arriba). No hay ninguna ruta de código por la que este diff pueda alterar `risk_score_hibrido_dia`, `nivel_sugerido`, `accion_id` o `regla_piso` — el único reordenamiento real (adelantar `compute_lstm_user_risk`) fue verificado como equivalente al valor anterior (ver sección de `hybrid_service.py` arriba).

**Pendiente para el usuario**: correr `SCORING_API_KEY= SCORING_ADMIN_KEY= .venv/Scripts/python.exe scripts/run_regression_test.py` una vez repuestos `reports/score_hibrido/ejemplos_decaimiento.csv` y `regresion_fase7/*.jsonl` (backup local, otra máquina, o regenerando — `extract_user_events.py` es rápido vía DuckDB; `ejemplos_decaimiento.csv` requiere correr `Fase6_score_hibrido.ipynb`). Criterio de éxito: mismo veredicto que siempre — 0 `MISMATCH`, mismo patrón `[WARMUP]` esperado, convergencia de historial completo dentro de `FULL_HISTORY_TOLERANCE`.

### Validación alternativa corrida en esta sesión (no reemplaza la regresión, la complementa)
- `py_compile` sobre los 3 archivos tocados/nuevos: OK.
- Smoke test in-process (`.venv`, sin bootear la app/TensorFlow) importando `redis_state`/`personal_baseline_service`/`features` directamente, verificando:
  - `UserScoringState()` por defecto inicializa las 16 features (8 iso + 8 lstm) en `personal_baseline`.
  - `update_personal_baseline` actualiza `n`/`mean` correctamente con `is_anomaly_iso=is_anomaly_lstm_user=False`.
  - Se congela (devuelve el mismo objeto de estado, sin tocar ninguna feature) cuando `is_anomaly_iso=True` o `is_anomaly_lstm_user=True`.
  - Con `lstm_feature_dict=None` (tipo de evento no visto en train) solo se actualiza la mitad IsoForest, LSTM queda intacto.
  - Round-trip `asdict` → `json.dumps` → `json.loads` → `_deserialize_baseline` conserva los valores.
  - Backward-compat: un blob JSON sin la key `personal_baseline` (simulando estado ya persistido antes de este cambio) se deserializa sin error, con el baseline en su estado inicial (`n=0`).
  - Resultado: `SMOKE_OK`.

## Reversión

100% aditivo y reversible sin migración:
- Borrar el campo `personal_baseline` de `UserScoringState` (`redis_state.py`) y las clases `WelfordStat`/`PersonalBaselineState`.
- Borrar `api/app/scoring/personal_baseline_service.py`.
- Borrar las líneas de invocación en `_mutate` (`hybrid_service.py`) y revertir el adelanto de `compute_lstm_user_risk` si se quiere el diff mínimo (no es obligatorio revertirlo — es equivalente, pero no es necesario para la reversión funcional).
- `_deserialize()` ya tolera blobs sin la key `personal_baseline` — no hace falta limpiar Redis.

Sin commits realizados.
