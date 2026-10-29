# F2: Markov en la API detrás de flag (2026-10-28)

**Producción por defecto no cambia.** Todo lo nuevo se activa solo con `SCORING_TERCER_MODELO=markov`; sin la variable, la API corre v1 exacto (la referencia Markov ni se carga).

## 1. Qué se agregó (PDP; agente y contrato del evento sin cambios)

| pieza | archivo | qué hace |
|---|---|---|
| núcleo compartido | `scripts/_score_common.py` (`markov_*`) | símbolo tipo × franja de 6 h, conteos de orden 2/1, `log p` con backoff, calibración por nudos. Una sola definición para el pipeline y la API |
| referencia poblacional | `scripts/export_markov_reference.py` → `models/score_hibrido/markov_reference.json` (bajo `PFI_OUTPUT_ROOT`) | vocabulario (+ `__otro__`), `q`, conteos poblacionales de train (≤ 2021-08-02), LLR de los días reales de train (percentil) y nudos de calibración. 1,5 min. **No es un notebook nuevo** y no pisa ninguno de los 9 artefactos |
| servicio | `api/app/scoring/markov_service.py` | estado por uid, actualización en línea, ventana de 90 días, congelamiento, score y explicación |
| estado | `UserScoringState.markov` (`redis_state.py`) | dict JSON-nativo; `None` en blobs viejos y con el flag apagado |
| carga | `Artifacts.markov` (`artifacts.py`) | se carga solo con el flag; ruta por `SCORING_MARKOV_REFERENCE` o `models/score_hibrido/markov_reference.json`. No entra en `ARTIFACT_PATHS` |
| orquestación | `hybrid_service._mutate` y `routes.get_score` | ver §2 |

Variante (elegida en F1, `15_markov_afinado.md`): orden 2 con backoff, franja de 6 h en la hora local del despliegue (`SCORING_ZONA_HORARIA`; la referencia de CLUE usa Viena), ventana de 90 días, α 1, mínimo 3 días.

## 2. Cómo decide con el flag

Por evento, dentro de `_mutate` (sin I/O):
1. **El LSTM no corre** (ni `update_lstm_buffer` ni `compute_lstm_user_risk`): sin TensorFlow en el camino de scoring.
2. `markov_service.actualizar` puntúa la transición del evento contra el perfil de los días anteriores (90 días, sin el día en curso) y acumula la **LLR media parcial del día**; al terminar el día es exactamente la LLR del pipeline (test de paridad, diferencia < 1e-12). Percentil 0-100 contra los días reales de train (`llr_ref`).
3. **Cobertura:** completa si el uid tiene ≥ 3 días de perfil; si no, parcial.
4. **Score del día:**
   - completa: `markov_calibrar(max(risk_iso_ajustado, risk_markov), nudos)` (máximo de percentiles, la combinación ganadora de F1). Los nudos son los cuantiles 0,80/0,95/0,99 del máximo en días reales de train, así que medio/alto/crítico corresponden al 20 %/5 %/1 % de los días reales antes del decaimiento. Nudos de la referencia actual: 89,1 / 97,4 / 99,5.
   - parcial: `risk_iso_ajustado` tal cual, igual que la cobertura parcial de v1. **Corrección hecha en esta fase:** la primera versión calibraba también el ISO solo; el ensayo de demo (usuario nuevo, sin historia) dejó de llegar a crítico. Con este cambio, un usuario sin perfil se puntúa exactamente como en v1.
5. Decaimiento, umbrales, regla de piso y mapeo de acción: **sin cambios**. Para el piso y el congelamiento, el "anómalo de secuencia" pasa a ser `risk_markov ≥ 95` (`MARKOV_ANOMALIA_PCT`, el 5 % superior de los días reales de train; sin evidencia propia más allá de ese presupuesto).
6. **Congelamiento:** si el evento es anómalo para ISO o para Markov, su transición no entra al perfil de los días siguientes (sí cuenta para el score del día), como `personal_baseline`.
7. **Explicación:** a las features de ISO se suman hasta 3 entradas `secuencia: <tipo@franja> -> <tipo@franja>` con su contribución a la LLR (campo `z_score` reutilizado: es un log-cociente, no un z). El esquema de `explicacion` no cambió y el dashboard ya muestra la columna, así que no hizo falta tocar el frontend. `motivo` dice "Score ISO/Markov (maximo calibrado)" o "Score 100% ISO: perfil Markov sin historia suficiente".

## 3. Pipeline integrado, offline sobre DEV sin país (`scripts/analysis/markov_api_offline.py`, `data/sandbox/20261028/f2/pipeline_offline_dev.json`)

Mismo cálculo que la API (calibración + decaimiento de 3 días sobre la línea de tiempo real del usuario y, en cada mundo, desde el último día real antes de T; piso = ISO anómalo o Markov ≥ 95). Proporción de días en nivel ≥ alto [V]:

| | candidato (flag) | producción v1 (`nivel_decay`) |
|---|---|---|
| **FPR, días limpios post-corte (6.127)** | **4,42 %** | 5,57 % |
| **S1 disímil** | **0,589** | 0,113 |
| **S1 similar** | **0,359** | 0,122 |
| S2 k2 / k5 / k10 (sens.) | 0,09 / 0,12 / 0,16 | 0,18 / 0,25 / 0,28 |
| S2_archivos k2 / k5 / k10 (sens.) | 0,06 / 0,09 / 0,09 | 0,06 / 0,08 / 0,12 |
| S3 (sens.) | 0,613 | 0,285 |
| crítico, FPR | 0,07 % | 0,08 % |

**Lectura.**
- Con el flag, la API detecta sustitución de cuenta 3 a 5 veces más con **menos** falsos positivos.
- **Costo en S2 (volumen, sintético):** cae a la mitad. El decaimiento promedia el día anómalo con días normales, y el ISO tiene que pasar el percentil 97,4 para llegar a alto con la calibración. En v1 el piso de ISO y la escala sin calibrar alcanzaban antes. Es la misma perilla de presupuesto de `12_` §6, y S2 no es métrica válida, pero queda como **limitación a decidir antes de cambiar el default**: con el flag el sistema se vuelve más de "identidad" y menos de "volumen".
- Sin el piso de Markov, el decaimiento casi apaga todo (alto sin piso: FPR 1,2 %, S1 0,20/0,13): la detección operativa la da el piso del Markov, igual que en v1 la daba el piso de ISO.

## 4. Verificación

| chequeo | resultado | fuente |
|---|---|---|
| tests nuevos (`api/tests/test_markov_service.py`, 12) | 12 passed: estado vacío y blob viejo, actualización, franja, ventana de 90 días, congelamiento, backdated, paridad exacta con el exportador, flag apagado por defecto, calibración monótona, **flag apagado: el LSTM corre y `markov_service` no se llama**, **flag prendido: cobertura por días, LSTM intacto, explicación de secuencia** | pytest |
| suite completa de la API (`SUPABASE_DB_URL=`, `SCORING_FAKE_REDIS=1`) | 485 passed, 4 skipped | `data/sandbox/20261028/f2_pytest.log` |
| paridad sparse (API/export) contra la implementación densa de F1 | diferencia máxima 2,4e-14 en 946 usuario-días de 8 usuarios | verificación ad hoc |
| `run_regression_test.py`, flag apagado | ver §5 | `data/sandbox/20261028/f2/regresion_flag_off.txt` |
| `ensayo_demo_pep.py` flag apagado / prendido | OK / OK: primer alto en el evento 15, crítico en el 44, `terminar_y_denegar` confirmado por el agente; las dos corridas dan la misma tabla (usuario nuevo = cobertura parcial = ISO) | `f2/demo_pep_flag_{off,on}.txt` |
| `demo_exfil.py` en vivo (uvicorn + agente real, `--dry-run-enforcement`, `DEMO_ROOT` en el sandbox), flag apagado / prendido | alto, `alertar`, 31 y 33 eventos / alto, `alertar`; el motivo con flag dice "perfil Markov sin historia suficiente" | `f2/demo_vivo_*` |
| SHA-256 de los 9 artefactos | iguales al inicio | `hash_f2_fin.json` |

## 5. Regresión

`run_regression_test.py` con el flag apagado (`SUPABASE_DB_URL=`, `SCORING_API_KEY=`, `SCORING_ADMIN_KEY=`, FakeRedis), salida en `data/sandbox/20261028/f2/regresion_flag_off.txt` [V]: `FALLO: 6 discrepancia(s)`, **las mismas 6 conocidas con valores idénticos** a la corrida del 23/10 (`docs/analysis/auditoria_notebooks_20261023.md`): las 5 de `digital-harlequin-possum-procuratorfiscal` en cobertura parcial (2020-05-15 diff 2,046750; 05-19 3,974305; 05-20 4,685139; 05-22 5,894966; 09-08 1,081776) y la convergencia de `big-maroon-lynx-radiocontroller` 2022-09-29 (esperado 33,992771, actual 50,525383). 23 casos [WARMUP], los esperados. Ninguna discrepancia nueva: con el flag apagado el scoring no cambió.

Suite completa después de F3 (§ en `17_`): 493 passed, 4 skipped, 1 failed: `test_iam_eventos.py::test_riesgo_se_sincroniza_con_iam_solo_en_transicion_y_reintenta_si_falla`, que **también falla en el commit base `6f0b3e7`** (worktree limpio con los mismos artefactos, misma aserción `['medio', 'alto'] == ['medio', 'medio']`). El test asume que el nivel no cambia entre el primer y el tercer evento y usa la hora actual: depende de la hora del día, no de este trabajo [V]. A las 12:45 la suite había pasado entera (485 passed). A las 15:00, después de los cambios de F3, pasó entera otra vez (494 passed, 4 skipped): el test es intermitente según la hora.

## 6. Limitaciones

- **Score parcial del día:** igual que ISO (E.1), el Markov se evalúa sobre el prefijo del día; el primer evento del día tiene una sola transición y su LLR es ruidosa.
- **Costo por evento:** el perfil se re-suma en cada evento (90 días de conteos dispersos). Para CLUE (decenas de eventos por día) es despreciable; para telemetría de host (miles por día) conviene cachearlo (comentario `ponytail:` en el servicio).
- **Cold start:** < 3 días = solo ISO. El perfil de host para cuentas nuevas (`12_` §4) no está implementado.
- **Reentrenamiento:** la referencia hay que regenerarla con el pipeline (F3 la suma después de Fase6).
- La calibración por nudos usa el ISO crudo de train, mientras que la API usa el ISO mezclado con el baseline personal (Fase 2a): mismo desajuste que ya tiene v1 con sus referencias.


> **Nota 29/10 (`43_markov_congelamiento.md`)**: la API congelaba el perfil también por la anomalía del propio Markov, cosa que la medición offline de este documento no hacía; puntuada como la API daba FPR 11,3 %. Corregido (solo ISO congela): 4,48 %, en línea con el 4,42 % de arriba.
