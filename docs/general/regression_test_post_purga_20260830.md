# Verificación post-purga `eventos_crudos` + corrida completa de (A) `run_regression_test.py` (2026-08-30)

Sesión de verificación, sin cambios de código de negocio. Cambios ya presentes en el
working tree (sin commitear, aplicados en sesión previa): `api/requirements.txt` pinea
`httpx==0.25.1` (fix de la incompatibilidad `starlette==0.27.0`/`httpx==0.28.1` que rompía
`TestClient`), y `scripts/run_regression_test.py` fuerza `SUPABASE_DB_URL=""` para que los
writes a Postgres durante el replay sean no-op (evita repetir la contaminación de
`eventos_crudos` que motivó la purga). No se hizo commit ni push.

## 1. Confirmación de la purga

El autor ya había ejecutado la purga (12,560 filas: 12,402 de la ráfaga de contaminación
del 28/08 + 158 `smoketest-*`/`test-*` histórico). Número esperado post-purga, derivado del
COUNT documentado el 30/08 antes de la purga (`docs/general/diagnostico_regression_vs_pipeline_real_20260830.md`,
sección 6: `COUNT=12,596`): `12,596 − 12,560 = 36`, que coincide exacto con lo que la purga
deliberadamente no tocó (27 filas de fixture fuera de ventana + 8 de `197608` + 1 de
`agentid-verify-uid`).

COUNT real ejecutado antes de correr nada (`SELECT count(*) FROM eventos_crudos` contra
`SUPABASE_DB_URL`, conexión de un solo uso, mismo patrón que `scripts/manage_agent_key.py`):

| Chequeo | Esperado | Real |
|---|---|---|
| Total | 36 | **36** |
| Ráfaga de contaminación restante (3 uids fixture, ventana 18:39–19:24 UTC 28/08) | 0 | 0 |
| Fuera de ventana (mismos 3 uids, otra fecha) | 27 | 27 (`big-maroon-lynx-radiocontroller`=3, `digital-harlequin-possum-procuratorfiscal`=24) |
| `197608` / `agentid-verify-uid` | 8 + 1 = 9 | 8 + 1 = 9 |
| `smoketest-*`/`test-*` restante | 0 | 0 |

**Purga confirmada exacta.** Se repitió el mismo COUNT total inmediatamente después de
correr (A) completo (paso 2) — sigue en **36**: el fix de `SUPABASE_DB_URL=""` efectivamente
evitó cualquier escritura nueva a la tabla durante el replay.

## 2. Corrida de (A), monitoreada de punta a punta

Comando: `SCORING_API_KEY= SCORING_ADMIN_KEY= .venv/Scripts/python.exe scripts/run_regression_test.py`,
en background, log completo a archivo, sin cortarla a mano.

- **Inicio**: 2026-08-30 15:02:39 UTC
- **Fin**: 2026-08-30 15:23:37 UTC
- **Duración real**: `20m58.086s` (medido con `time` sobre el proceso completo, coincide con
  la diferencia START/END)
- **Exit code**: 1 (falla por las 6 discrepancias ya conocidas — ver sección 3; no es una
  falla de ejecución)

El log incluye ~69,000 tracebacks benignos (`RuntimeError: SUPABASE_DB_URL no configurada`,
uno por evento vía `write_evento_crudo()`, `history_store.py` best-effort try/except ya
existente) — efecto secundario esperado del fix, confirmado inocuo por el recount de la
sección 1. Sin ningún otro error, excepción o traceback distinto en todo el log.

## 3. Comparación contra las 6 discrepancias conocidas

Resultado: **exactamente 6 discrepancias reales**, mismo uid+fecha que las ya documentadas.
**Ninguna discrepancia nueva.**

| uid | fecha | tipo conocido | esperado | actual | diff | ¿coincide con baseline? |
|---|---|---|---|---|---|---|
| digital-harlequin-possum-procuratorfiscal | 2020-05-15 | MISMATCH (rampa temprana) | 97.198663 | 95.104571 | 2.094091 | **idéntico bit a bit** al baseline conocido (`docs/general/rf19_validacion_e2e.md`) |
| digital-harlequin-possum-procuratorfiscal | 2020-05-19 | MISMATCH | 96.917058 | 92.935623 | 3.981435 | idéntico |
| digital-harlequin-possum-procuratorfiscal | 2020-05-20 | MISMATCH | 97.007119 | 92.378101 | 4.629019 | idéntico |
| digital-harlequin-possum-procuratorfiscal | 2020-05-22 | MISMATCH | 96.700776 | 90.826723 | 5.874053 | idéntico |
| digital-harlequin-possum-procuratorfiscal | 2020-09-08 | MISMATCH | 98.742049 | 97.725902 | 1.016147 | idéntico |
| big-maroon-lynx-radiocontroller | 2022-09-29 | MISMATCH (convergencia historial completo) | 31.727980 | 49.845833 | 18.117853 | **mismo uid/fecha/mecanismo, magnitud distinta** — ver nota abajo |

`structural-teal-starfish-homeeconomist`: sin ningún `[MISMATCH]`, solo `[WARMUP]` — igual
que el baseline conocido.

**Nota sobre `big-maroon-lynx-radiocontroller`**: el baseline históricamente citado
(`esperado=31.421232, actual=49.269925, diff=17.848694`, `rf19_validacion_e2e.md` y otras
sesiones) corresponde a los artefactos de modelo **previos** a la regeneración del pipeline
Fase1-6 sobre `clue.json` del 28/08 (`docs/general/regeneracion_baseline_clue_json_20260828.md`).
Esta es la **primera corrida de punta a punta de este uid con los artefactos regenerados**
— la corrida cortada del 28/08 nunca llegó a procesarlo. El `esperado` (referencia offline,
`score_hibrido_final.csv`) cambió de `31.421232` a `31.727980` porque el pipeline se
regeneró; el `actual` (online) cambió en consecuencia. Mismo uid, misma fecha, mismo
mecanismo documentado en el docstring del script (residuo permanente del decaimiento
exponencial sobre una señal LSTM que estuvo evolucionando toda la vida del usuario) — la
magnitud (18.117853 vs. 17.848694) difiere por el cambio legítimo de artefactos, no indica
un bug nuevo. Sigue superando `FULL_HISTORY_TOLERANCE=0.5` por diseño, como ya se esperaba.

Conclusión: **0 hallazgos nuevos**. Las 6 discrepancias son las 6 ya conocidas; la única
diferencia numérica (big-maroon-lynx) tiene causa identificada y no relacionada con la
purga ni con RF-13.

## 4. Impacto de RF-13 (commit `70f5f92`) en los scores

**Confirmado por lectura de código, no por asunción**: `git show 70f5f92 -- scripts/_score_common.py`
muestra que el cambio está confinado a `assign_nivel_con_piso` (reemplaza `NIVEL_ORDEN` fijo
por un orden derivado de `sorted(thresholds.items(), key=...)`). Esa función decide
únicamente el **nombre del nivel** (`nivel_sugerido`) bajo `regla_piso` — nunca participa
del cálculo de `risk_score_hibrido` (que ya está resuelto antes, en
`combine_weighted_average` + decay). `run_regression_test.py` compara exclusivamente
`risk_score_hibrido` numérico contra la referencia offline, nunca `nivel_sugerido`.

**RF-13 no puede haber movido ningún score de este test, por construcción de código** — no
solo porque esta corrida no mostró discrepancias nuevas, sino porque la función que RF-13
modificó está fuera del camino de cálculo que el test ejercita.

## 5. Nuevo baseline limpio de duración

**20m58s (1258s)** reemplaza el baseline histórico de 989s (~16.5min) citado en sesiones
previas — ese valor corresponde a una corrida anterior a la regeneración del pipeline del
28/08 sobre `clue.json`. Este es el primer run limpio, de punta a punta, sin cortar, sobre
los artefactos vigentes. La diferencia (1258s vs. 989s) es razonable dado que el dataset y
los artefactos cambiaron; no hay writes síncronos a Postgres real en esta corrida (neutral
izados por `SUPABASE_DB_URL=""`), así que no aplica la causa de lentitud diagnosticada el
28/08.

## Pendientes sin resolver (recordatorio explícito — no tocados en esta sesión)

1. **27 filas de los 3 uids de fixture fuera de la ventana de la ráfaga** (`big-maroon-lynx-radiocontroller`=3,
   `digital-harlequin-possum-procuratorfiscal`=24), de otra fecha no investigada. La purga
   no las tocó a propósito. Sin investigar origen.
2. **Destino final de `197608` (8 filas) y `agentid-verify-uid` (1 fila)**: confirmado que
   no son contaminación (`docs/general/investigacion_uids_197608_agentid_verify_20260830.md`),
   pero sigue sin decidirse si se borran como housekeeping o se dejan como evidencia — mismo
   dilema ya señalado para los uids `smoketest-*`/`test-*` en `CLAUDE.md`. Decisión
   pendiente del autor.

Ninguno de los dos pendientes afecta el resultado de esta verificación ni del test de
regresión.
