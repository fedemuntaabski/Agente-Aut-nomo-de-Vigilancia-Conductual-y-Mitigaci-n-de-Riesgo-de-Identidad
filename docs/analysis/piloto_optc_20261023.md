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
