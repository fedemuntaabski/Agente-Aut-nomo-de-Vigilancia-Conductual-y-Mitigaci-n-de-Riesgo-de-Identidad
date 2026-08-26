# Evidencia positiva del fix 5.A (piso del ancla) — test aislado

## Motivo

`scripts/run_regression_test.py` corrió 0/1923 uid-día con diferencia entre el código con y sin el
fix 5.A (`hybrid_service.py:294-304`, `ANCLA_PISO_MINIMO = 70.0`). El propio doc de la sesión de
implementación (`docs/general/feature_piso_ancla_y_xai_20260826.md`) reconoce que el fixture de 15 uids
no ejercita el caso decisivo, y que hace falta un uid/día construido a mano donde el piso dispare en el
**último evento del día** — único caso donde 5.A cambia lo que efectivamente se persiste en
`state.hybrid_anchor` (`state.last_day_score` se sobreescribe en cada evento sin memoria de eventos
anteriores del mismo día, así que un disparo intermedio seguido de un evento normal no queda protegido
por este fix — confirmado leyendo `hybrid_service.py` en esta sesión, fuera de alcance arreglarlo acá).

## Aislamiento verificado

Test nuevo: `api/tests/test_hybrid_service_5a_ancla_piso.py`. Corre `hybrid_service.process_event`
(función real, sin reimplementar `_mutate`/`_fold_in_closed_day`) con:

- `SCORING_FAKE_REDIS=1` (Redis en memoria) — sin Redis real.
- Sin `SUPABASE_DB_URL` — `write_closed_day`/`write_drift_alerts`/`write_evento_crudo` son best-effort,
  no tumban el test (confirmado leyendo `history_store.py`).
- Sin `TestClient`/`app.scoring.main`/`load_artifacts()` — un `Artifacts` armado a mano
  (`config`/`type_encoding` reales, resto `None`), sin tocar `.joblib`/`.keras`/`data/feature/`/
  `data/processed/score_hibrido/`.
- `score_isoforest`, `compute_lstm_user_risk`, `update_lstm_buffer`, `explicar_features` monkeypatcheados
  en el namespace de `hybrid_service` (únicos colaboradores que tocarían modelos reales) — la lógica bajo
  prueba (`_mutate`/`_fold_in_closed_day`) corre sin modificar.

Nota de entorno (no relacionada con el diseño del test): el Python global (`C:\Python312`) tiene una
instalación de numpy corrupta (metadata de 1.26.4 y 2.2.6 coexistiendo, resolviendo a 2.2.6 en runtime),
incompatible con `tensorflow==2.16.1` (`np.complex_` removido en NumPy 2.0) — rompe el *collection* de
`test_hybrid_service_backdated.py` también, confirmando que es un problema de entorno preexistente, no
del test nuevo. El `.venv` del proyecto tiene numpy 1.26.4 limpio; correr con `.venv/Scripts/python.exe`
lo evita.

## Escenario

uid nuevo, `uidType="username"`, evento `"file_created"`. `chunks_completed` forzado a 1 desde el evento 1
(mock de `update_lstm_buffer`) para que los 3 eventos caigan en `COBERTURA_COMPLETA`.

| Evento | Fecha/hora | is_anomaly_iso | risk_score_iso | lstm_risk_user | blend (0.5/0.5) |
|---|---|---|---|---|---|
| 1 | 2026-02-10T09:00Z | False | 50.0 | 50.0 | 50.0 |
| 2 (último de D) | 2026-02-10T18:00Z | **True** | 20.0 | 50.0 | **35.0** |
| 3 (D+1, cierra D) | 2026-02-11T09:00Z | False | 50.0 | 50.0 | 50.0 |

Como es el primer cierre de día del uid (`hybrid_anchor.date is None`), `_fold_in_closed_day` persiste el
score sin decay — permite comparar por igualdad exacta, no por tolerancia.

## Resultado (pytest real, `.venv`, 2026-08-26)

```
tests/test_hybrid_service_5a_ancla_piso.py::test_con_fix_el_ancla_no_queda_por_debajo_de_alto PASSED
tests/test_hybrid_service_5a_ancla_piso.py::test_sin_fix_el_ancla_queda_diluida_por_debajo_de_alto PASSED
2 passed, 15 warnings in 5.23s
```

| Corrida | `last_day_score` (evento 2) | `hybrid_anchor.score` (tras cierre) |
|---|---|---|
| **Con fix** (`ANCLA_PISO_MINIMO=70.0`) | `70.0` | `70.0` (≥ 70, nivel "alto") |
| **Sin fix** (simulado con `ANCLA_PISO_MINIMO=-inf`, mismo código real) | `35.0` | `35.0` (< 70, se hubiera diluido) |

El "sin fix" no es una reimplementación: se corre la misma función real con el floor parcheado a un
valor inerte (`max(x, -inf) == x`), reproduciendo exactamente la rama pre-5.A
(`state.last_day_score = float(risk_score_hibrido_dia)`). El par de corridas confirma que el test
distingue con/sin el fix, no solo que "pasa".

## Conclusión

Evidencia directa y positiva: cuando el piso dispara en el último evento del día en `COBERTURA_COMPLETA`,
5.A evita que el ancla persistida (`state.hybrid_anchor`, lo que alimenta el decaimiento del día
siguiente) quede por debajo de "alto" (70.0). Sin el fix, la misma secuencia de eventos persiste 35.0 —
la anomalía puntual se hubiera diluido en el decaimiento del día siguiente, exactamente el problema que
5.A fue diseñado para corregir.

## Hallazgo de scope (no corregido acá)

5.A **no** cubre el caso "anomalía intermedia + evento normal posterior en el mismo día": `state.last_day_score`
se sobreescribe en cada evento sin memoria de eventos anteriores, así que un piso disparado a mitad del
día queda igualmente diluido si el último evento del día es normal con blend bajo — con o sin el fix. No
se implementó corrección para esto en esta sesión (fuera de alcance de la tarea pedida); queda como nota
para evaluar si amerita un fix aparte (ej. un "máximo del día" en vez de un valor puntual por evento).
