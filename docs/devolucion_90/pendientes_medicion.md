# Pendientes de medición con el default del 16/11: protocolo y resultados

Responde a `pendientes_medicion_codigo.md` (raíz del repo). El default vigente es el IF sin país, más la regla de ubicación en `critico`, más la novedad informativa (`t4_modelo.md`).

## Protocolo (escrito y commiteado antes de medir)

Reglas:
- Solo datos reales (CLUE-LDS). **No se toca HOLDOUT.**
- No se cambia código de producción; los scripts de medición van en `data/sandbox/20261116/pend/` o en `scripts/evidencia/`.
- Se calcula el SHA-256 de `models/score_hibrido/*`, `scripts/models/*` y `data/feature/*.pkl` antes (`data/sandbox/20261116/pend/hash_antes.txt`) y después. Si cambia, la medición se invalida.
- **Control antes de cada cifra nueva:** cuando hay un script previo, primero se lo corre con los artefactos anteriores (`data/sandbox/20261116/respaldo_vigente/`, en una copia en sandbox) y tiene que reproducir la cifra vieja (±0,05 puntos). Si no la reproduce, esa cifra se frena y se informa, sin dar la nueva.
- No se itera. Se hace una corrida por cifra; si falla por una causa técnica (y no por el resultado), se repite y se registra.
- El resultado se publica sea cual sea. Ninguna cifra decide un cambio de default en este trabajo.

Criterio y método por ítem:

| # | Método | Control | Qué se reporta |
|---|---|---|---|
| 1 | `data/sandbox/20261031/g8/replay_g8.py` adaptado al default (sin el cuantil de `g7`: la novedad es informativa). Son los mismos 51 usuarios, post-corte desde el 2021-08-03 | Los artefactos anteriores con novedad al nivel deben dar 2,66 / 1,29 | % de días con algún evento ≥ alto y % de días que cierran en alto. La fecha de origen es el 31/10, no el 15/11 |
| 2 | `data/sandbox/20261030/frio/medir_frio.py`, columna A (ISO crudo), sobre los 130 usuarios de frío genuino (sin HOLDOUT) | Los artefactos anteriores deben dar 11,43 % | FPR ≥ alto en los primeros 3 días, con IC |
| 3 | `scripts/evidencia/metricas_sin_etiquetas.py` sobre `isoforest_test_results.parquet` vigente | Ninguno (lo regeneró T4c) | Tasa de anomalías del IF en test (n de 12.236) |
| 4 | Lo mismo que dio 15,17 % (R1 de `48_`), es decir ISO sin calibrar como único detector en DEV | Los artefactos anteriores deben dar 15,17 % | FPR ≥ alto |
| 5 | Lectura de `scripts/evidencia/bench_rnf01_resultado_iso_20261116.json` | — | Máximo y eventos/s |
| 6 | `bench_rnf01` con 2 semillas más (43, 44), los mismos n, warmup y uids | — | p95 y máximo por semilla |
| 7 | `scripts/demo_exfil.py` local, en dos variantes: sin VPN y `--vpn RU`. **Criterio previo:** sin VPN se espera que no pase de medio (~57, `demo/ensayos.md`); con VPN, el crítico tiene que venir de la regla de ubicación | — | Evento y score en que llega a alto y a crítico, motivo y acción |
| 8–10 | EC2 con la release `20261116-103416-4e85d1d`: `demo/reset_toma.ps1`, agente real, suite en la instancia y rearranque. **La instancia se apaga con `apagar.ps1` siempre** | — | Tiempo a crítico, acción y reversión; resultado de la suite; segundos hasta listo |
| 11 | `scripts/cobertura_local.ps1` más `coverage combine` de API y agente | — | Líneas + ramas del total |
| 12 | Clon limpio del HEAD en sandbox, con los flags de `.github/workflows/ci.yml` | — | Aprobadas, omitidas y cobertura |
| 13 | `pytest --collect-only` y filtro por la fixture `camino_v1` | — | Funciones y casos |
| 14 | Lectura de `frontend/src/components/badges.test.tsx` | — | Sí o no, y qué cubre |
| 15 | Etiquetado provisional de las 8 alertas que el modelo sin país agrega (T4c), con el protocolo de `docs/etiquetado/`, en un archivo aparte, sin tocar las etiquetas congeladas | — | (14 + k) / 111 con IC bootstrap por usuario, rotulado "provisional, pendiente de analista" |

## Resultados

Todo del 16/11, sobre el código del commit `bae1b53`, que no cambió código de producción hasta el cierre. Las salidas están en `data/sandbox/20261116/pend/`, que no se versiona.

### #1. Días con algún evento ≥ alto / días que cierran en alto (51 usuarios DEV)

Replay real por `POST /eventos` de los mismos 51 usuarios (462.024 eventos puntuados), con los días posteriores al 2021-08-03.

| | días con algún evento ≥ alto | días que cierran en alto | transitorios | algún evento crítico |
|---|---|---|---|---|
| Control (artefactos anteriores, novedad al nivel, sin regla) | 2,66 % | 1,29 % | 53 | 0,08 % — **reproduce exacto** |
| **Vigente** | **1,55 %** | **1,21 %** | **13** | 0,10 % |
| … usuarios chicos (43) / medianos (8) | 2,34 % / 0,48 % | 1,80 % / 0,42 % | 12 / 1 | |

- La oscilación dentro del día casi desaparece: la brecha entre "algún evento" y "cierre" pasa de 1,37 a 0,34 puntos.
- Scripts: `n1/replay.py` (copia de `g9/replay_g9.py` con el modo `ctrl` por `SCORING_REPO_ROOT`) y `n1/compara.py`. El control corrió en 6 shards (`n1/replay6.py`, mismos usuarios y mismo código) para acortar el tiempo. Salidas: `n1/compara_{nuevo,ctrl6}.json`.
- **El 2,66 / 1,29 es del 31/10** (novena iteración), no del 15/11.

### Integridad

SHA-256 de `models/score_hibrido/*`, `scripts/models/*` y `data/feature/*.pkl`: **iguales antes y después** (`hash_antes.txt` = `hash_despues.txt`). Las mediciones no tocaron artefactos ni código de producción.

### #2. Arranque en frío (FPR ≥ alto en los primeros 3 días, 130 usuarios sin HOLDOUT)

| | valor |
|---|---|
| Control (artefactos anteriores) | 11,43 %, 24 alertas: **reproduce exacto** |
| **Vigente** | **10,00 %** (21 de 210 días; IC 95 % 6,0 a 14,1, bootstrap por usuario); crítico 0,95 %; 20 usuarios con alerta |
| Regla de ubicación en frío | 0 disparos |
| Script / salida | `n2/frio.py`, derivado de `data/sandbox/20261030/frio/medir_frio.py` sin Markov → `n2/resultado_{ctrl,nuevo}.json` |

En frío no hay calibración (falta historia), así que la columna A (ISO crudo) y el default (D) coinciden.

### #3. Tasa de anomalías del IF en test (Fase 4, temporal)

**101 de 12.236 = 0,83 %** (antes 99 = 0,81 %, con el modelo con país). Queda **por debajo de la meta del 1 al 3 %**, igual que antes. Jaccard IF–LSTM 0,109 (antes 0,111).

`scripts/evidencia/metricas_sin_etiquetas.py` → `n3_metricas_sin_etiquetas.txt`.

### #4. FPR ≥ alto del IF sin calibrar como único detector (DEV, 6.132 días)

| | FPR ≥ alto | p90 semanal | alertas | % en el top 5 | crítico |
|---|---|---|---|---|---|
| Control (`scores_gate_vigente`, armado de R1) | 15,17 % | 24,53 % | 930 | 59,9 % | 1,40 % — **reproduce exacto** |
| **Vigente** (`scores_t4c_final_dev`, IF sin país) | **16,59 %** | **27,10 %** | **1.017** | 58,5 % | 2,45 % |

`n4/iso_solo_scores.py`. Un primer armado, desde `isoforest_risk_full.parquet`, dio 14,94 % en el control y no reproducía. Se descartó como método, no por su resultado: el de R1 toma el riesgo puntuado evento a evento por `puntuar.py`.

### #5. Latencia local del 16/11: máximo y rendimiento

Máximo **54,12 ms**; **78,5 eventos/s** secuenciales. Ya estaba en `scripts/evidencia/bench_rnf01_resultado_iso_20261116.json`.

### #6. Repeticiones con otras semillas (camino `iso`, n = 1.000, warmup 50, 5 uids)

| semilla | p95 | p99 | máximo | eventos/s |
|---|---|---|---|---|
| 42 (16/11) | 13,51 ms | 15,61 ms | 54,12 ms | 78,5 |
| 43 | 13,05 ms | 13,90 ms | 55,43 ms | 80,8 |
| 44 | 13,34 ms | 13,96 ms | 53,94 ms | 80,0 |

El máximo cae **siempre en el evento 280** (en la semilla 42 era `file_written`; en la 43 y la 44, `app_disabled`). Es un costo sistemático en ese punto del guion, no ruido: lo esperable es el primer cierre de día, que no se verificó. Sin ese evento, ningún valor pasa de 22 ms. Salida: `n6_bench_seed{43,44}.json`.

### #7. Cadena de decisión (guion de `demo_exfil`, en proceso)

`scripts/ensayo_demo_pep.py` corre el motor real y el código real del agente, con un enforcer en memoria y Redis falso, y `SCORING_TERCER_MODELO=iso` explícito. Logs: `n7_con_vpn.log` y `n7_sin_vpn.log`.

| variante | primer medio | primer alto | primer crítico | acción | resultado |
|---|---|---|---|---|---|
| **con VPN `RU`** (default del guion) | evento 1 | evento 15 (75–79) | **evento 41, el primero desde RU (score 77,4)** | `terminar_y_denegar`, 6 confirmaciones, la última `ejecutado` | **OK**: ciclo PDP→PEP cerrado |
| **sin VPN** (`--ciclos-vpn 0`) | evento 1 | evento 15 (75–79) | **no llega** | solo `alertar` | el script sale con "no alcanza critico" |

- **El crítico sale de la regla de ubicación**, no del modelo: el score es 77,4, menor que 90.
- **El criterio previo falló en un punto:** esperaba que sin VPN no pasara de medio (~57, `demo/ensayos.md`), y el guion en proceso llega a **alto**. La diferencia es que este guion no siembra historia: sin 3 días previos, el ISO va sin calibrar. La demo de la nube siembra 12 días, y con el ISO calibrado queda en ~57. Ninguna de las dos variantes llega a crítico sin cambio de país.
- El docstring del script ("el país simulado lleva a crítico (~98) por dos países en el IsolationForest") **quedó desactualizado**: hoy el crítico viene de la regla, con un score de ~77–90.

### #8. Agente real contra la EC2 (release `20261116-103416-4e85d1d`)

Procedimiento: `infra/deploy/prender.ps1`, `demo/reset_toma.ps1`, `demo/iniciar_agente.ps1`, `demo/ensayo_completo.ps1` y `infra/deploy/apagar.ps1` (confirmado `stopped`). Log: `n8_ensayo.log`.

| hito, desde el ataque | 16/11, release nueva | antes (3 ensayos, release anterior) |
|---|---|---|
| medio | 22,9 s (42,2) | — |
| alto | **no pasó por alto** (de medio a crítico) | 21,4–33,8 s |
| **crítico** | **34,2 s, score 50,2** | 33,8–40,3 s, score 89,5–91,6 |
| agente confirma `terminar_y_denegar` | **38,0 s** | 46,3–49,1 s |
| ventana del ataque cerrada / carpeta denegada | sí / sí | sí / sí |
| sesión de Keycloak revocada | sí (1 → 0) | sí |
| reversión | OK (`icacls /restore` sale con 1300 y se usa `/remove:d`, lo conocido) | OK |

- **El crítico ahora sale de la regla de ubicación** (score 50,2, muy por debajo de 90), como anticipaba T4c.
- **No comparable 1:1:** se apagó el correo durante el ensayo, para no mandar mails reales a terceros, y se restauró después (`critico: true`). Antes, el evento crítico armaba el correo dentro del request (~3 s de Gemini + SMTP). Eso explica parte de la confirmación más rápida.
- Una corrida, no tres.

**Hallazgo abierto:** después del reset, los 6 compañeros quedaron en `critico` con score 37–38 y motivo "Piso aplicado. Score ISO calibrado.", sin "ubicación nueva" en el motivo ni en la explicación. `regla_piso` tope en `alto`, y la regla de ubicación agrega su motivo en todos los eventos del día. Ninguna de las dos explica el crítico visible. Por eso `preparar_estado.ps1` termina con "Usuarios fuera de bajo" (Lucía sí quedó en bajo, y el ensayo corrió). **Hay que investigarlo antes de grabar la demo:** el panel muestra 6 críticos sin causa visible.

### #9. Suite en la instancia (release nueva)

**506 aprobadas, 4 omitidas, 7 con error** (antes 496 / 4 / 7). Cobertura de la API: **91,53 % de líneas / 90,00 % combinada** (antes 91,38 / 89,63). Python 3.11.

- Los 7 errores son esperables: 5 archivos fallan en la recolección porque la release no empaqueta los scripts offline (`manage_agent_key`, `export_markov_reference`, etc.), y 2 pruebas e2e necesitan el agente, que no va en la release.
- Aislamiento: Supabase, Upstash, keys, SMTP y Gemini vacíos (`load_dotenv` no pisa variables definidas), Redis en memoria, `PYTHONDONTWRITEBYTECODE=1`, sin caché.
- `coverage` y `pytest-cov` se instalaron temporalmente en `/tmp/covpkgs` (no en el venv de producción) y se borraron al final.

### #10. Rearranque de la instancia

**43,3 s** desde `reboot-instances` hasta `/api/health/ready` 200 por HTTPS (antes 41 s), con la caída observada. Una medición.

### #11. Cobertura combinada del total (API + agente, con artefactos)

| | líneas | combinada (líneas + ramas) |
|---|---|---|
| API | 95,35 % | 94,10 % |
| Agente | 92,97 % | 92,32 % |
| **Total** | **94,75 %** (4.222 de 4.456) | **93,64 %** (ramas: 964 de 1.082) |

Suites: 557 y 203 aprobadas. `scripts/cobertura_local.ps1` y `coverage combine` → `n11/combinado.json`.

### #12. Copia limpia con la configuración de CI (sin artefactos, 4 archivos ignorados)

**515 aprobadas y 33 omitidas** (igual que el texto). Cobertura de la API: **87,45 % de líneas y 85,53 % combinada** (Python 3.12). Reemplaza el 87,60 / 85,73 del 14/11.

**Riesgo:** pasa el `--fail-under=85` por **0,53 puntos**, y el propio `ci.yml` declara unos 2 puntos menos en Python 3.11. Si GitHub Actions vuelve a correr, es probable que este job falle por cobertura. Salida: `n12_ci.log`, `n12_cov.json`.

### #13. Pruebas que fijan el camino v1

**16 funciones en 6 archivos y 18 casos recolectados** (2 parametrizadas). El "18" del texto es correcto si se cuentan casos. Conviene escribir "18 casos (16 funciones)". Salida: `n13_collect.txt`.

### #14. ¿Vitest cubre `LearningProgressBadge` (RF-26)?

**Sí.** `frontend/src/components/badges.test.tsx:44-55` tiene 2 pruebas: no se muestra fuera del aprendizaje, y muestra el progreso con tope en 100 %. Hay que corregir en `pruebas.tex` el "se verifica a mano".

### #15. Etiquetado provisional de las alertas nuevas del IF sin país

- De las 8 alertas que el modelo sin país agrega, **2 ya estaban etiquetadas** en la muestra de días sin alerta (C090 y C329, `no_merece`). Las otras 6 se etiquetaron con el protocolo, mezcladas con 6 días señuelo de los mismos usuarios (lote N01–N12).
- **Las 12 quedaron `no_merece`**: son el automatismo de `login_attempt` cada ~32 s y la sincronización ldap.
- **Resultado: 14 de 111 = 12,6 %** (IC 95 % 7,0 a 28,8, bootstrap por 25 usuarios). Las 111 alertas del default tienen etiqueta; 1 es `no_se_puede_saber`.
- **Limitación:** el lote no fue ciego. El etiquetador vio las fechas objetivo antes de etiquetar, y los señuelos solo dan contraste. Provisional, pendiente de analista.
- Archivos: `n15/etiquetas_n15.csv` (sha256 en `n15/etiquetas_n15.sha256`), `n15/clave_n15.csv`, fichas en `n15/fichas/`.

### Hallazgos de la revisión del documento

- **#1:** el 2,66 / 1,29 es del **31/10** (novena iteración, `data/sandbox/20261031/g9/replay_g9.py`), no del 15/11 como dice `estado_modelos.md`. Y "51 usuarios DEV" es un subconjunto de los 63.
- **#2:** el 11,43 % es del 30/10 y no se había re-medido en el novena iteración.
- **#7:** con el IF sin país, la exfiltración sola llega a ~57 (medio). Sin `--vpn`, no hay alto ni crítico.
- El `.env` local tiene `SCORING_TERCER_MODELO=markov`. Las mediciones fijan `iso` explícito, pero una API levantada a mano con ese `.env` corre el camino Markov, no el default.
