# Piloto de transferencia a telemetría Windows real (DARPA OpTC), 2026-10-23

**Pregunta.** ¿Los modelos vigentes (entrenados con CLUE-LDS) distinguen un ataque real de un red team humano en telemetría de host, sin reentrenar? Es una prueba de transferencia, no una medida de eficacia: 3 positivos no permiten ROC ni recall, y no se mezcla con las cifras de CLUE-LDS.

## Datos
- OpTC, rango de hosts AIA-501-525 (25 hosts, SysClient0501-0525), eCAR. Dominio público; ver `DATASETS.md`.
- Día de ataque: 24/09/2019 (Day 2 del ground truth), 09:00 a 25/09 09:00, dos archivos (65,7 M y 30,1 M de líneas, con solape en la hora 09-10, deduplicado por `id`). Benigno: tres trozos de pocas horas de los días 19, 21 y 22/09 y un cuarto archivo de 20,5 M de líneas, sin fecha en el nombre.
- Ground truth (`data/OpTCRedTeamGroundTruth.pdf`): phishing a `bantonio` en SysClient0501 10:28, agente 10:36, RDP con `sysadmin` 13:19, compresión 13:31, exfiltración de `export.zip` 13:44, cierre de RDP 15:28. Solo se observa la primera etapa; los saltos a SysClient0974 y 0005 están en otros rangos de hosts.

## Método
1. `scripts/optc/extraer_ecar.py`: eCAR → vocabulario CLUE con la tabla de `agent/collectors.py` (FILE create/modify/write/rename/delete, PROCESS create/terminate, FLOW saliente, USER_SESSION login/logout). Se descartan lecturas de archivo, cuentas `NT AUTHORITY\*`/DWM/UMFD/`X$`, procesos de la denylist del agente y flujos repetidos (pid, destino, puerto). País `unknown`. 96,3 M de líneas → 2,69 M eventos, 32 uids (`host|usuario`).
2. `scripts/optc/puntuar_optc.py`: usa las funciones de `scripts/benchmark/puntuar.py` (agregado usuario-día, chunks LSTM de 50, híbrido, decay, regla de piso), sin Redis ni Postgres. sha256 de los 9 artefactos verificado antes y después: sin cambios (`data/optc/integridad_optc.json`).
3. Positivos: `bantonio`, `sysadmin` y `administrator` en SysClient0501 el 24/09. Negativos: el resto (160 usuario-días).

## Resultados (163 usuario-días)
| uid | día | eventos | riesgo ISO | híbrido | nivel |
|---|---|---|---|---|---|
| 0501\|bantonio (ataque) | 24/09 | 14.384 | 99,8 | 68,6 | alto |
| 0501\|sysadmin (ataque) | 24/09 | 8.581 | 99,7 | 62,4 | alto |
| 0501\|administrator (ataque) | 24/09 | 53 | 66,8 | 54,2 | medio |
| 0501\|bantonio (sin ataque) | 22/09 | 59.349 | 99,8 | 68,6 | alto |
| 0501\|bantonio (sin ataque) | 23/09 | 32.277 | 99,8 | 68,6 | alto |

- Percentil del híbrido de los tres positivos frente a los 160 restantes: 6,9 / 96,9 / 28,1.
- **FPR proxy** (usuario-días sin ataque): 75 % en nivel ≥ alto, 2,5 % crítico, 72 % con `anom_iso`. En días con ≥ 1.000 eventos (113 usuario-días): 98 % ≥ alto.
- El día de ataque de `bantonio` no se distingue de sus propios días benignos (22 y 23/09): mismo riesgo ISO y mismo nivel.

## Lectura
- **No transfiere.** Un usuario de OpTC genera miles de eventos de archivo por día; CLUE nunca llega a esa escala, así que IsolationForest marca como extremos a casi todos (`n_events`, `n_file_events`). El nivel alto no discrimina el ataque.
- Es la brecha de dominio señalada en el informe de modelos (§8), medida ahora con telemetría de host real: el vocabulario se puede traducir, la escala y la semántica del evento no.
- El LSTM aporta poco: casi todos los usuarios con volumen alto caen en 35-37 de riesgo LSTM.

## Limitaciones
- 3 positivos de 1 host y 1 día; ataque externo (APT con cuenta comprometida), no insider; solo la primera etapa.
- Los trozos benignos son de pocas horas, no días completos; los días 19 y 20/09 tienen 164 y 776 eventos de mediana y no son comparables con el 24/09.
- Los eventos eCAR de bajo nivel (cada `WRITE`/`MODIFY` cuenta) inflan el volumen frente a lo que emitiría el agente; no se probó deduplicar escrituras por archivo y minuto.
- Zona horaria: se convierte a UTC (el ataque es de 10:00 a 15:30 -04:00 = 14:00 a 19:30 UTC) y el agregado diario corta a las 00:00 UTC; no se evaluó el efecto.

## Qué no se hizo
Reentrenar o recalibrar con OpTC, deduplicar escrituras, y ningún cambio a los modelos de producción.

---

# Controles A y B (2026-10-23, rama `analysis/piloto-optc-controles`)

Pregunta: ¿la brecha del piloto es de escala (volumen de eventos eCAR) o de semántica? Mismos 163 usuario-días y mismos 3 positivos; mismo puntuado (`scripts/benchmark/puntuar.py`); modelos sin cambios (SHA-256 de los 9 artefactos igual antes y después: `data/sandbox/20261023/controles/integridad_controles.json`, `"iguales": true`). Cifras [V] salvo marca [I]; fuente: `data/sandbox/20261023/controles/resultados_controles.json` y `scores_*.parquet` (corrida `scripts/optc/controles_optc.py`).

## Método
- Re-extracción de los eCAR crudos con `scripts/optc/extraer_ecar_detalle.py`, que conserva archivo, pid, destino y puerto. Control de reproducibilidad [V]: filtrando `flow_primero`, los 6 parquets recuperan exactamente los mismos `id` que `data/optc/*.parquet` (2.694.272 eventos en total; 0 diferencias).
- **A (volumen a la tasa del agente)**: FILE WRITE/MODIFY únicos por (uid, archivo, minuto) y FLOW únicos por (uid, pid, destino, puerto, minuto).
- **B (línea base propia)**: z de cada una de las 8 features ISO del usuario-día contra los *otros* días no-ataque del mismo uid (Welford, n ≥ 2, varianza > 0, RMS → percentil de dos colas; funciones importadas de `personal_baseline_service.py`). `n_distinct_countries` es constante (`unknown`) y queda sin z: 6 de 8 features califican. Solo 30 de 32 uids tienen ≥ 2 días; `sysadmin` y `administrator` no tienen otros días benignos en SysClient0501, así que B solo se puede medir para `bantonio`.
- **Normalizado**: `n_events`, `n_file_events` y `n_login_events` divididos por las horas activas del uid-día (horas con ≥ 1 evento) y llevados a la mediana (10 h). El LSTM no se reescala.

## Resultados (percentil = % de los 160 negativos con score menor; empates cuentan como no menores)
| Condición | mediana eventos/uid-día (neg.) | FPR ≥ alto | FPR crítico | híbrido admin / **bantonio** / sysadmin (nivel) | percentil admin / **bantonio** / sysadmin |
|---|---|---|---|---|---|
| Base | 3.780 | 75,0 % | 2,5 % | 54,2 medio / **68,6 alto** / 62,4 alto | 6,9 / **96,9** / 28,1 |
| A | 2.052 (mediana total 3.810 → 2.201) | 56,9 % | 2,5 % | 48,4 medio / **69,8 alto** / 67,5 alto | 5,6 / **95,0** / 44,4 |
| Base + normalizado | 3.813 | 86,3 % | 2,5 % | 62,9 medio / **68,6 alto** / 62,5 alto | 26,9 / **96,9** / 26,9 |
| A + normalizado | 2.136 | 66,9 % | 3,1 % | 55,5 medio / **69,8 alto** / 67,6 alto | 3,8 / **95,0** / 44,4 |
| Base, día cortado en hora local (-04:00) | 3.909 | 81,5 % | 0,5 % | 39,3 bajo / **68,6 alto** / 62,1 alto | 0,5 / **96,7** / 26,6 |

Control B, solo `bantonio` (score personal 0-100 contra sus otros días):
| Condición | 24/09 (ataque) | 22/09 | 23/09 | percentil de 24/09 entre los 159 negativos con baseline | negativos con score ≥ el del 24/09 |
|---|---|---|---|---|---|
| B (base) | 77,8 | 96,6 | 61,0 | 56,0 | 70 de 159 |
| A + B | 78,7 | 96,4 | 61,5 | 54,7 | 72 de 159 |
| B, baseline sin el 25/09 (post-ataque) | 71,5 | — | — | — | — |
| B normalizado (base / A) | 78,4 / 79,6 | | | 61,6 / 62,3 | |

Hechos del día de ataque de `bantonio` [V]: 14.384 eventos el 24/09 contra 59.349 el 22/09 y 32.277 el 23/09; es decir, el día del ataque no es el de mayor volumen. Todas las features ISO de ese uid ya están en la cola extrema (`risk_iso` 99,6-99,8 los días 19, 20, 22, 23 y 24).

Control C (agregado por hora, ventana del ataque 17:00-19:59 UTC del 24/09, `risk_iso` de la hora y percentil frente a las otras horas del mismo uid): `bantonio` 99,4 / 99,2 / 97,0 (percentiles 84 / 79 / 33 de 63 horas), `sysadmin` 99,6 / 98,8 / 73,9 (percentiles 100 / 100 / 25 de 12 horas). El modelo está entrenado sobre agregados diarios, así que esto es solo una exploración [I].

Zona horaria [V]: todos los eventos eCAR vienen con offset `-04:00`; el ataque (10:28-15:28 locales) cae entre 14:28 y 19:28 UTC, dentro de un único día UTC (24/09) y también dentro de un único día local, por lo que el corte diario no lo parte. Cortar el día en hora local cambia el número de usuario-días (187) y baja el híbrido de `administrator` a nivel bajo porque sus 53 eventos se reparten, sin cambiar la conclusión sobre `bantonio` (68,6 → 68,55).

## Lectura
- **A reduce el volumen y la FPR (75 % → 57 % de ≥ alto) pero no la brecha.** Deduplicar escrituras y flujos por minuto baja la mediana de 3.810 a 2.201 eventos por usuario-día, aún mucho más que lo que ve CLUE; `bantonio` sigue en nivel alto con el mismo híbrido (68,6 → 69,8) y no se separa de sus días 22 y 23 (mismo nivel). La escala sola no explica la saturación [I].
- **B no separa el ataque.** El 24/09 queda en 77,8, por debajo del 22/09 (96,6) y por encima del 23/09 (61,0); en el percentil 56 de los negativos (70 de 159 negativos puntúan igual o más). Pesa el baseline: sus otros días tienen variabilidad enorme (1.821 a 59.349 eventos), así que casi nada es extremo contra sí mismo, y el sesgo estructural del RMS de dos colas documentado en documentación de trabajo previa (no incluida) (mediana ~75 en los 159 negativos) sube el nivel base. No es evidencia a favor ni en contra del componente personal: con un único uid medible y 4-5 días de historial, B tiene poco poder [I].
- **Normalizar por horas activas no ayuda** (la FPR sube a 86 %): los trozos benignos cubren pocas horas y reescalar a 10 h los lleva a la cola.
- **Conclusión**: ni bajar el volumen, ni comparar contra el propio usuario, ni normalizar la cobertura hace que el modelo vigente separe el 24/09 de bantonio. "No transfiere sin reentrenar" queda más firme; no se ajustaron umbrales ni features. Con 3 positivos no hay ROC ni recall.

## Limitaciones de estos controles
- 3 positivos en 1 host y 1 día; B solo evaluable en 1 de los 3.
- Los días 19, 20 y 25/09 de `bantonio` son parciales (horas sueltas); el 25/09 es posterior al ataque y podría no ser benigno (sensibilidad: sin él, B baja a 71,5).
- La deduplicación de A es una aproximación al agente (que sondea por diff cada pocos segundos), no una réplica de `collectors.py`.
- Ejecución local: `.venv` (Python 3.12.3, TF 2.16.1 solo CPU).
