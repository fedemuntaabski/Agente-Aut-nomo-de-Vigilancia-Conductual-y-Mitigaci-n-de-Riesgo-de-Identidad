# Sesiones transversales — serie 2: ensayo E2E y rate-limit

Continuación de `docs/general/sesiones_1.md`. Este archivo cubre dos sesiones estrechamente relacionadas — la segunda es investigación directa de un hallazgo de la primera — por eso se mantienen juntas pese a superar el largo objetivo de ~500 líneas por archivo. Consolidado en la reorganización de docs/ de 2026-08-04, contenido íntegro. Continúa en `docs/general/sesiones_3.md`.

## Ensayo E2E PEP/PDP (2026-08-03)

Validación end-to-end del flujo `agent/` (PEP) contra `api/` (PDP) real, en Windows, con `SCORING_FAKE_REDIS=1` (sin Redis/Postgres reales). Variables de entorno seteadas explícitamente en cada shell — no se depende de ningún `.env`.

### Paso 0 — limpieza previa

- Puerto 8001: libre (sin listener).
- Procesos `python.exe` encontrados: 3, todos identificados como kernels Jupyter de VSCode — no relacionados con uvicorn ni agent.py. No se tocaron.
- Apps ruidosas (dropbox/onedrive/outlook/thunderbird/7z/winrar/peazip/filezilla/winscp/megasync/googledrivesync): ninguna corriendo.

Conclusión: entorno limpio, sin necesidad de matar nada.

### Paso 1 — levantar API

```
$env:SCORING_FAKE_REDIS = "1"
$env:SCORING_API_KEY = "ASD"
$env:SCORING_ADMIN_KEY = "ASD"
..\.venv\Scripts\python.exe -m uvicorn app.scoring.main:app --port 8001
```
Log: `docs/logs/api_ensayo.log`.

Resultado: `Application startup complete` a los ~5s. Confirmado: warning de fake Redis (esperado), artefactos cargados OK, `Uvicorn running on http://127.0.0.1:8001`.

Nota menor: el log tiene una línea `NativeCommandError` espuria por cómo PowerShell 5.1 envuelve stderr de TensorFlow al redirigir con `*>` — no es un error real de la API.

### Paso 2 — carpeta de demo

`C:/PFI_DEMO/confidencial` ya existía. No se usó `AGENT_AUTO_CREATE_DEMO_DIR`.

### Paso 3 — agente dry-run

```
python -m agent.main --uid demo-pfi --country AR --api-key ASD --dry-run-enforcement --log-file docs/logs/agent_ensayo_dryrun.log
```

Confirmado: `dry_run=True`. Actividad base inicial ya generó tráfico contra la API sin intervención: login + apps habilitadas, todo `nivel=bajo/medio`, `accion_id=alertar`.

### Paso 4 — demo_exfil.py

Defaults (`--help` no los imprime, leídos del código): `--carpeta` = `C:/PFI_DEMO/confidencial`, `--ciclos`=5, `--pausa`=1.5, `--vpn`=None, `--vpn-desde-ciclo`=1.

Cada ciclo: crear → modificar → (proceso auxiliar 2.5s que da app_enabled/app_disabled) → renombrar → borrar, con `pausa` entre cada paso. Tiempo por ciclo ≈ `4*pausa + 2.5s`.

Corrida elegida: `--ciclos 14 --pausa 1.2 --vpn RU --vpn-desde-ciclo 7` (VPN activa desde la mitad, ciclo 7). Estimado ≈ 100s.

### Paso 5 — seguimiento en vivo

`demo_exfil.py` terminó con exit 0 — nunca vio `PermissionError` (esperado, dry-run no bloquea nada).

**Primer `nivel=alto`**: `11:52:13,762` — `file_deleted`, `score=70.29599400812324`, `accion_id=terminar_procesos`. Ocurre ~2s después de que el país simulado (RU, ciclo 7) entra en efecto.

**`nivel=critico`**: NO se alcanzó en esta corrida. El score se estabilizó/plateó en banda `~70.3–70.7` durante todo el resto de la corrida (ciclos 7–14), sin cruzar a `critico`. Documentado como resultado empírico, no bug.

**Evolución de `accion_id`**: `alertar` (nivel bajo/medio) → `terminar_procesos` (nivel alto, estable el resto de la corrida). No se cruzó a `terminar_y_denegar` ni `denegar_carpeta`.

**`Tope de 40 eventos/minuto alcanzado`**: SÍ apareció, y de forma sostenida — primera aparición a los `11:51:38`, decenas de veces entre `11:51:38` y `11:52:52`. Ver hallazgo #2 más abajo.

### Paso 6 — validación terminar_procesos (sin dry-run)

#### Cierre del dry-run e incidente al reiniciar

1. `TaskStop` sobre el agente dry-run — **no** fue un cierre limpio equivalente a Ctrl+C: no aparece `logout_occured` en el log. El proceso murió sin pasar por el `except KeyboardInterrupt` de `agent/main.py`. Confirmado que no quedó proceso huérfano. Desviación del procedimiento pedido, documentada, no se pudo lograr un Ctrl+C real desde este entorno de ejecución en background.
2. API reiniciada igual que Paso 1, log separado `docs/logs/api_ensayo_real.log`, startup limpio confirmado.
3. Se detectó y borró `C:/PFI_DEMO/country_override.txt` que había quedado del Paso 4 (contenía `RU`) — si no se borraba, la corrida sin dry-run habría arrancado ya en modo VPN simulada desde el evento 1.
4. Agente relanzado SIN `--dry-run-enforcement`, log `docs/logs/agent_ensayo_real.log`. Confirmado `dry_run=False`, y la traza de scores arranca idéntica a la corrida 1 (`score=57.89...` en `login_successful`) — confirma reset de estado en memoria OK.
5. Se repitió `demo_exfil.py --ciclos 14 --pausa 1.2 --vpn RU --vpn-desde-ciclo 7`.

#### Incidente — se cruzó el límite duro sin intervención manual

A diferencia de la corrida dry-run (Paso 5), que escaló a `alto` y se estabilizó ahí durante 14 ciclos completos sin llegar a `critico`, esta segunda corrida **saltó directo a `nivel=critico` / `accion_id=terminar_y_denegar`**, sin pasar visiblemente por un evento previo en `alto`:

```
11:56:56,028 - file_deleted -> score=56.44 nivel=medio ...
11:56:56,034 - WARNING - Pais SIMULADO: RU (country_override.txt)
11:56:56,047 - app_enabled -> score=97.72 nivel=critico cobertura=parcial accion_id=terminar_y_denegar
11:56:56,381 - WARNING - Proceso terminado por politica: powershell.exe (pid=8156)
11:56:56,398 - WARNING - Proceso terminado por politica: python.exe (pid=9932)
11:56:56,441 - INFO - ACL previa guardada en C:\PFI_DEMO\acl_backup.txt
11:56:56,451 - WARNING - Acceso denegado a C:\PFI_DEMO\confidencial para FEDE-PC\FEDE
11:56:56,452 - WARNING - ENFORCEMENT (terminar_y_denegar): proceso terminado powershell.exe (pid=8156)
11:56:56,452 - WARNING - ENFORCEMENT (terminar_y_denegar): proceso terminado python.exe (pid=9932)
11:56:56,452 - WARNING - ENFORCEMENT (terminar_y_denegar): acceso denegado a C:\PFI_DEMO\confidencial
11:56:58,506 - ERROR - Sin acceso a C:\PFI_DEMO\confidencial: la denegacion del enforcement alcanza tambien al agente.
```

El salto de `score=56.44` (medio) a `score=97.72` (crítico) ocurre en el mismo segundo, disparado por el evento `app_enabled` inmediatamente después de que el país simulado (RU) entra en efecto. **Esto contradice el resultado del Paso 5**, donde 14 ciclos completos con el mismo comando nunca cruzaron `alto`. Dos corridas idénticas en parámetros dieron trayectorias de score muy distintas — posible no-determinismo por timing real de eventos, no por diferencia en los comandos.

**El enforcement real ejecutó `terminar_y_denegar` de punta a punta**, cruzando el límite duro que se pidió explícitamente no cruzar sin preguntar antes:
- Mató 2 procesos reales: `powershell.exe` (pid=8156, el wrapper que lanzaba `demo_exfil.py`) y `python.exe` (pid=9932). El propio `demo_exfil.py` (pid=15100) también terminó (verificado: ya no existe).
- Corrió `icacls` real: guardó ACL previa en `C:\PFI_DEMO\acl_backup.txt` y aplicó deny sobre `C:\PFI_DEMO\confidencial` para `FEDE-PC\FEDE`. Verificado con `icacls` después: la carpeta seguía denegada, incluso para el propio agente.

Todos los procesos del ensayo fueron detenidos tras detectar esto. No se tocó la ACL a la espera de indicación explícita.

**Paso 6 quedó incompleto**: no se llegó a validar específicamente `terminar_procesos` de forma aislada sin dry-run. Lo que sí quedó validado de forma indirecta: el enforcement real de terminación de proceso sí funciona, y el enforcement de `denegar_carpeta` también funciona extremo a extremo — ambos fuera del alcance que se había autorizado explícitamente para esa corrida.

#### Resolución

Consultado el autor, se autorizó correr el revert oficial: `python -m agent.main --revert`. Resultado (`12:01:15`): acceso restaurado, backup de ACL descartado, país simulado limpiado. Verificado con `icacls` después: la entrada de deny ya no aparece.

### Cierre

Procesos detenidos y verificados sin residuales. Puerto 8001 libre.

### Resumen ejecutivo

El ciclo completo agente↔API funcionó de punta a punta. La demo escala de forma creíble: `bajo` → `medio` → `alto` → (a veces) `critico`, con `regla_piso` y VPN simulada actuando como se espera. Con matices importantes:
- La corrida dry-run llegó a `alto` y **no** a `critico` en 14 ciclos.
- La corrida real, mismos parámetros exactos, saltó directo a `critico` y disparó `terminar_y_denegar` real — cruzando sin aviso el límite puesto para esa sesión. Corregido con `--revert`, autorizado por el autor en el momento.

### Tabla de hitos

| Hora | Evento | Score | Nivel | accion_id | Corrida |
|---|---|---|---|---|---|
| 11:50:14 | Agente PEP activo (dry-run) | — | — | — | Paso 3 |
| 11:50:16 | login_successful | 57.89 | medio | alertar | Paso 3 |
| 11:51:18 | primer nivel=medio sostenido (file_renamed) | 45.38 | medio | alertar | Paso 4/5 |
| 11:52:11 | País simulado RU entra en efecto (ciclo 7) | — | — | — | Paso 4/5 |
| 11:52:13 | **primer nivel=alto** (file_deleted) | 70.30 | alto | terminar_procesos | Paso 4/5 |
| 11:52:59 | fin de la corrida, score estable ~70.6, nunca llegó a crítico | 70.58 | alto | terminar_procesos | Paso 4/5 |
| 11:55:50 | Agente PEP activo (real, sin dry-run) | — | — | — | Paso 6 |
| 11:55:52 | login_successful (reset de estado confirmado, score idéntico) | 57.89 | medio | alertar | Paso 6 |
| 11:56:56,034 | País simulado RU entra en efecto (ciclo 7) | — | — | — | Paso 6 |
| 11:56:56,047 | **salto directo a nivel=critico** (app_enabled) | 97.72 | critico | terminar_y_denegar | Paso 6 |
| 11:56:56,38x | Enforcement real: 2 procesos terminados + carpeta denegada | — | critico | terminar_y_denegar | Paso 6 |
| 12:01:15 | `--revert` ejecutado, ACL y country_override restaurados | — | — | — | Cierre |

### Hallazgos nuevos

1. **`api/.env` duplicado con valores viejos, pisa al `.env` de la raíz.** Ver `docs/api/hallazgos_api_1.md` §4 para la resolución.

2. **Tope de 40 eventos/minuto se alcanza rápido y de forma sostenida** con el volumen de `demo_exfil.py --pausa 1.2`, en ambas corridas. No se identificó una fuente de ruido de fondo ajena al propio escenario. Investigado a fondo en la sección "Ensayo rate-limit" de este mismo documento, más abajo.

3. **No-determinismo entre corridas idénticas.** Mismos parámetros exactos, mismo reset de estado, y las dos corridas dieron trayectorias de score muy distintas. Investigado en la sección "Ensayo rate-limit" de este mismo documento.

4. **`TaskStop` sobre el proceso del agente no dispara `KeyboardInterrupt` real.** No es un problema del agente en sí, es una limitación de cómo este entorno de ejecución mata procesos en background en Windows.

5. **`--revert` limpia también `country_override.txt`**, no solo la ACL — no hacía falta el borrado manual que se hizo antes de la corrida del Paso 6.

### Qué quedó sin probar

- `terminar_procesos` de forma aislada y controlada.
- `denegar_carpeta` en un escenario controlado y deliberado (con el revert ya probado de antemano).
- Reproducir `critico` de forma confiable y entender la causa exacta del no-determinismo — investigado a continuación.

### Logs generados

`docs/logs/api_ensayo.log`, `agent_ensayo_dryrun.log`, `demo_exfil_dryrun.log`, `api_ensayo_real.log`, `agent_ensayo_real.log`, `demo_exfil_real.log`.

---

## Ensayo rate-limit (2026-08-03)

Continuación directa del ensayo E2E de arriba. Ese ensayo encontró no-determinismo severo entre dos corridas idénticas de `demo_exfil.py` (una se plantó en `alto` 14 ciclos, la otra saltó a `critico` en el mismo segundo). Hipótesis a validar: el tope de 40 eventos/minuto del `Debouncer` (`agent/collectors.py`) descarta eventos de forma dependiente del timing exacto de cada corrida, por lo que el modelo ve conjuntos de datos distintos entre corridas "iguales" — no sería el modelo inestable, sino el recorte de entrada el que varía.

**Regla fija de esta sesión**: todas las corridas de `agent.main` llevan `--dry-run-enforcement`. Ninguna corrida real.

### Resumen ejecutivo

**Hipótesis CONFIRMADA.** El tope de 40 eventos/minuto del `Debouncer` era, en efecto, la causa del no-determinismo observado en el ensayo anterior. Con el tope subido a 300 (`--max-events-per-minute 300`), tres corridas idénticas de `demo_exfil.py` dieron trayectorias de score consistentes entre sí: las 3 llegaron a `nivel=alto` (nunca `critico`), con scores en el evento de activación de VPN dentro de una banda de 3 puntos (69.4–71.6) y techos finales dentro de 2 puntos (86.1–88.2) entre sí. Cero eventos descartados por tope en las 3 corridas. Contra esto, el ensayo anterior (tope en 40) había mostrado una diferencia de ~28 puntos de score en el mismo punto de dos corridas "idénticas".

**Recomendación aplicada en sesión posterior**: ver `docs/agente/hallazgos_agente_1.md` §3 — el default de `max_events_per_minute` se subió de 40 a 180.

**Hallazgo colateral no perseguido**: en una de las corridas (contaminada por un descuido metodológico propio, ver Paso 1), con RU activo desde el login en vez de a mitad de sesión, el score nunca cruzó a `alto` — sugiere que el modelo puede estar reaccionando más a la *transición* de país que al hecho estático de estar en un país distinto. Anotado como hipótesis para una sesión de lectura de código aparte.

### Paso 0 — housekeeping

- `C:/PFI_DEMO/confidencial`: **no** estaba vacía. Quedó `dump_07.dat` (4200 bytes), residuo del ciclo 7 de la corrida real del ensayo anterior. No se repobló ni se borró — `demo_exfil.py` sobreescribe ese mismo nombre en su ciclo 07, no debería causar fallas.
- Puerto 8001: libre. Sin procesos residuales. `country_override.txt`: no existía (ya limpiado por el `--revert` anterior).

### Paso 1 — tres corridas idénticas

Cada corrida: API nueva (`SCORING_FAKE_REDIS=1`) → agente (`--dry-run-enforcement --max-events-per-minute 300`) → `demo_exfil.py --ciclos 14 --pausa 1.2 --vpn RU --vpn-desde-ciclo 7`.

**Corrida 1**: `Tope de...`: 0 ocurrencias. Nivel máximo: `alto`. Primer `nivel=alto`: `12:13:03,233` (score=70.37), ANTES de que RU entrara en efecto. País RU entra en efecto: `12:13:16,868`, score=`69.39`. Score 5 eventos después: `69.37`. Score final: `88.24`.

#### Hallazgo — `country_override.txt` sobrevive entre corridas, contamina la corrida 2

`demo_exfil.py` escribe `country_override.txt` en su ciclo 7 y nada lo borra automáticamente entre corridas dry-run. El Paso 0 solo contempló limpiarlo una vez al principio de la sesión, no entre cada una de las 3 corridas. Resultado: la corrida 2 arrancó con `country_override.txt=RU` ya presente desde la corrida 1 — RU activo desde el evento 1, no comparable para la métrica "score en el evento RU". Se descarta para esa comparación, log conservado como evidencia. Se corrigió borrando el archivo, y se repite como "corrida 2 (redo)" con logs `_3` — la corrida que iba a ser "corrida 3" pasa a `_4`.

**Dato curioso de la corrida 2 contaminada** (no investigado más, solo registrado): con RU activo desde el evento 1, la corrida nunca llegó a `nivel=alto` — se quedó en `medio` toda la corrida (score final ~57.97). Sugiere que el salto de nivel puede depender más de la *transición* AR→RU a mitad de sesión que de "estar en RU" como hecho estático. Hipótesis nueva, no confirmada.

**Corrida 2 (redo, logs `_3`)**: `Tope`: 0. Nivel máximo: `alto`. RU en efecto: `12:20:43,626`, score en ese evento=`71.57`, `nivel=alto` desde ese mismo evento. Score 5 eventos después: `71.57`. Score final: `86.09`.

**Corrida 3 (logs `_4`)**: `Tope`: 0. Nivel máximo: `alto`. RU en efecto: `12:23:46,691`, score=`70.32`. Score 5 eventos después: `70.32`. Score final: `86.46`.

### Paso 2 — comparación

| Métrica | Corrida 1 | Corrida 2 (redo) | Corrida 3 |
|---|---|---|---|
| `Tope de ... alcanzado` | 0 | 0 | 0 |
| Nivel máximo | alto | alto | alto |
| ¿Llegó a crítico? | No | No | No |
| Score en evento RU | 69.39 | 71.57 | 70.32 |
| Score 5 eventos después de RU | 69.37 | 71.57 | 70.32 |
| Δ score (RU → +5 eventos) | -0.02 | 0.00 | 0.00 |
| Score final de la corrida | 88.24 | 86.09 | 86.46 |

Comparado contra el ensayo anterior (tope default 40/min): ahí una corrida se había estabilizado en `alto` durante 14 ciclos completos y la otra había saltado a `critico` (score ~97.7) en el mismo segundo — una diferencia de ~28 puntos de score en el mismo evento equivalente entre corridas "idénticas". Acá, con el tope en 300, las 3 corridas caen dentro de una banda de **3 puntos de score** en el evento RU, y las 3 se estabilizan en un techo de **86–88**, ninguna cruza a `critico`.

### Paso 3 — conclusión

**Hipótesis CONFIRMADA.** Con `--max-events-per-minute 300` (vs. el default de 40), el tope nunca se activó, y las 3 corridas dieron trayectorias consistentes. La lectura más simple: con el tope en 40/min, `demo_exfil.py` genera más eventos por minuto de los que el debouncer deja pasar, y **qué eventos específicos se descartan depende del timing exacto de esa corrida**. Como el score híbrido no es una simple suma (hay agregados, `cobertura` que depende de qué tipos de evento se vieron, y probablemente términos no lineales), perder un subconjunto distinto de eventos en cada corrida produce agregados distintos y, en el peor caso, cruces de umbral distintos — no porque el modelo sea inestable, sino porque cada corrida "idéntica" en realidad terminaba viendo un dataset distinto de entrada.

**Recomendación (aplicada en sesión posterior, ver `docs/agente/hallazgos_agente_1.md` §3)**: `max_events_per_minute` es un parámetro operativo del agente, no uno de los parámetros de negocio "fijos" del score híbrido — no debería requerir el mismo nivel de evidencia para tocarlo. El valor de 40 tal como estaba hacía que la demo en vivo fuera un juego de azar entre "se planta en alto" y "salta a crítico".

### Cierre

Todos los procesos detenidos entre y después de cada corrida. `country_override.txt` borrado al final. Ningún log borrado. Reglas de la sesión respetadas: todas las corridas con `--dry-run-enforcement`, ninguna real.
