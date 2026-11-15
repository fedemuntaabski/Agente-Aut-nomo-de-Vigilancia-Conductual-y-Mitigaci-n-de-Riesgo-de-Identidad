# E75 / 14: ensayo E2E y demo con valores por defecto (D5)

Fecha: 2026-10-09, entre las 22:40 y las 23:25 ART. Rama documentación de trabajo previa (no incluida), que sale de documentación de trabajo previa (no incluida) (`2d0e321`). No hice push.

No hubo nada con efecto real. Todo corrió con este entorno aislado: `SCORING_FAKE_REDIS=1`, `REDIS_URL=redis://127.0.0.1:1/0`, `IAM_PROVIDER=none` y `SCORING_DISABLE_SCHEDULER=1`. Además dejé vacías `SUPABASE_*`, `UPSTASH_*`, `SCORING_{API,ADMIN,AGENT}_KEY`, `ADMIN_PASSWORD`, `OPERADOR_PASSWORD`, `SMTP_{HOST,USER,PASSWORD,FROM}`, `GEMINI_API_KEY` y `KEYCLOAK_CLIENT_SECRET`.

- `main.py:32` usa `load_dotenv` sin `override`, así que una variable vacía en el entorno gana sobre el `.env` real. Lo confirma `/health`: `redis_modo=fake`, `postgres_configurado=false`.
- `SMTP_PORT` lo dejé sin definir, no vacío. Vacío rompe `int('')` en los tests de SMTP (ver §6). Fuera del test lo toma de `api/.env`, sin efecto porque `SMTP_HOST` está vacío.
- No corrí icacls ni terminé ningún proceso. El agente corrió con `--dry-run-enforcement` y con `AGENT_DEMO_ROOT` apuntando a un temporal.

## 1. Cambios

| Commit | Archivo | Qué cambió |
|---|---|---|
| `8190d57` | `agent/collectors.py:46, 518-540` | `time_provider`: si la hora simulada todavía no llegó en el día UTC, usa la del día anterior. Ver §4.1. |
| `8190d57` | `agent/tests/test_event_factory_contract.py:46-66` | 2 tests: hora simulada ya pasada (se sella hoy) y hora futura (se sella el día anterior, nunca en el futuro). |
| `0d63f3a` | `scripts/ensayo_demo_pep.py` (reescrito, 305 líneas) | Ver §2. |
| `0d63f3a` | `api/tests/test_e2e_pdp_pep.py` (nuevo, 88 líneas) | Ver §3. |
| (informe) | `DEMO.md` (+4 líneas) | Comportamiento nuevo de `--hora-simulada` y del ensayo. |
| (informe) | `informes_codigo_documentación de trabajo previa (no incluida) | Este informe. |

Mutación del fix del agente: sin las 2 líneas nuevas de `time_provider`, `test_event_factory_contract.py` da `1 failed, 4 passed`. Con el fix pasa.

## 2. `scripts/ensayo_demo_pep.py`

**Antes.** Por defecto fallaba con 422. En documentación de trabajo previa (no incluida) el script se tapaba solo con `os.environ.setdefault("SCORING_DISABLE_TIME_WINDOW", "1")`. Lo reproduje con la ventana activa (`SCORING_DISABLE_TIME_WINDOW=0`):

```
httpx.HTTPStatusError: Client error '422 Unprocessable Entity' for url 'http://testserver/eventos'
rc=1
```

**Causa.** `base_simulada(11, ahora)` da hoy a las 14:00 UTC. A las 22:47 ART (01:47 UTC del día siguiente) eso queda 12 h en el futuro, por encima del límite de 5 min de `TIME_MAX_FUTURE` (`schemas.py:17`).

**Cambio.** La ventana de la API no se tocó.
- Saqué el `setdefault` de `SCORING_DISABLE_TIME_WINDOW`.
- `base_en_ventana(base, eventos, ahora)` (línea 152) retrocede días enteros, misma hora del día, hasta que el último evento del guion (base + 45 s × n) no quede en el futuro según el reloj real. Siempre queda a menos de 1 día, muy lejos del límite de 90 días.
- `--hora-art` sigue sin afectar el resultado, porque el desplazamiento se mide contra el reloj real.
- Probé los 7 días de la semana (de 2026-10-03 a 2026-10-09) con la misma curva: los hitos y el score máximo (91,14) son idénticos. El día que elige no cambia el resultado.

**Verificación del ciclo completo.** Antes el script mostraba la acción del fallback legacy del agente (`alto→terminar`), no la de la API. Ahora recorre el código real del agente:
- **Captura:** `EventFactory.build`, con proveedores de hora, país e IP local del guion.
- **Decisión:** `POST /eventos` sobre `TestClient`.
- **Acción:** `agent.main.handle_signal` → `Enforcer._apply_accion`. `EnforcerFalso` (línea 73) hereda de `Enforcer` y solo reemplaza los efectos sobre el SO: `_terminate_marked_processes`, `_suspend_marked_processes`, `_deny_path` y `_deny_vigente`. Esto verifica el despacho real de `accion_id` y la idempotencia de la denegación.
- **Confirmación:** `_confirmar_accion` del agente → `POST /usuarios/{uid}/confirmar-accion`, y después se lee en `GET /usuarios/{uid}/score`.

`ClienteInProcess` (línea 102) expone lo que `handle_signal` usa de `ScoringClient`. Un 4xx no se bufferiza: el ensayo falla.

`verificar()` (línea 201) devuelve la lista de fallos. Con algún fallo, `rc=1`. Chequea:
- cada evento tiene puntaje y un nivel válido;
- `accion_id` es la configurada para el nivel (o `alertar` si `en_aprendizaje`);
- se alcanzan `alto` y `critico`;
- el primer `terminar_y_denegar` produce los efectos terminar y denegar en el PEP;
- la carpeta se deniega una sola vez;
- hay al menos una confirmación, la última con estado `ejecutado`, y `GET /score` expone esa misma confirmación.

**Salida con valores por defecto, sin la variable, a las 22:58 ART** (`rc=0`, resumida):

```
Reloj de la maquina simulado: 22:00 ART
Eventos sellados desde 2026-10-09 14:00 UTC (11:00 ART) por --hora-simulada
  #  fase          tipo           pais  score  nivel    aprendizaje  accion_id           efecto en el PEP
  1  calentamiento login_successful AR    51.83  medio    si (1/20)    alertar             -
  2  calentamiento file_written   AR    10.51  bajo     si (2/20)    alertar             -
 ...
 15  exfiltracion  file_renamed   AR    71.91  alto     si (15/20)   alertar             -
 ...
 41  vpn           file_created   RU    86.80  alto     no           alertar             -
 43  vpn           app_enabled    RU    89.45  alto     no           alertar             -
 44  vpn           app_disabled   RU    90.03  critico  no           terminar_y_denegar  terminar+denegar
 45  vpn           file_renamed   RU    90.59  critico  no           terminar_y_denegar  terminar
 46  vpn           file_deleted   RU    91.14  critico  no           terminar_y_denegar  terminar
  primer 'bajo': evento #2
  primer 'medio': evento #1
  primer 'alto': evento #15
  primer 'critico': evento #44
  eventos totales: 46 (cobertura 'parcial')
  confirmaciones del agente: 3; ultima en GET /score: terminar_y_denegar / ejecutado
  OK: captura -> decision -> accion -> confirmacion (ciclo PDP->PEP cerrado).
```

La curva coincide con la documentada en documentación de trabajo previa (no incluida) (#2, #1, #15, #44). Lo que cambió es la columna de acción: ahora refleja `ACCIONES_DEFAULT` (`alto→alertar`, `critico→terminar_y_denegar`), que es la política vigente. La discrepancia que señalaba ese mismo §2 queda resuelta.

Variantes, todas con `rc=0`:

| Variante | Resultado |
|---|---|
| `--hora-art 16` | Misma curva que la de defaults |
| `--hora-art 6` | Misma curva que la de defaults |
| `--sin-override` (eventos a las 22:51 ART del día anterior) | `alto` en el #1, `critico` en el #14 |

## 3. Test E2E `api/tests/test_e2e_pdp_pep.py`

- **Cuándo corre.** `pytestmark = skipif(not _artefactos_reales())`, mismo criterio que `test_score_confirmacion.py`. Con artefactos corre; sin ellos se saltea.
- **Importaciones.** El script y el agente se importan dentro de una fixture. En el job `api` del CI, `psutil` se instala recién después del pytest de la API, y un import a nivel de módulo rompería la colección.
- **Ventana de tiempo.** La fixture `client` hace `monkeypatch.delenv("SCORING_DISABLE_TIME_WINDOW")`, así que el test corre con la ventana activa.

| Test | Qué verifica |
|---|---|
| `test_ciclo_pdp_pep_completo` | `verificar(res) == []`. Además: 46 eventos; `alto` antes que `critico`; el primer crítico pide `terminar_y_denegar` con efectos exactos `["terminar", "denegar"]`; la denegación ocurre una sola vez; antes del primer crítico no hay efectos; una confirmación por cada veredicto confirmable; el detalle exacto de la primera confirmación; `last_confirmacion_*` en `GET /score`. |
| `test_ventana_de_tiempo_sigue_rechazando_eventos_futuros` | Un evento 10 min en el futuro sigue dando 422. El E2E entra en la ventana sin debilitarla. |

Salida con artefactos (`SCORING_REPO_ROOT=<REPO>`):

```
tests/test_e2e_pdp_pep.py::test_ciclo_pdp_pep_completo PASSED
tests/test_e2e_pdp_pep.py::test_ventana_de_tiempo_sigue_rechazando_eventos_futuros PASSED
0.57s call     tests/test_e2e_pdp_pep.py::test_ciclo_pdp_pep_completo
2 passed, 108 warnings in 6.72s
```

## 4. `demo_exfil.py --ciclos 14 --pausa 1.2 --vpn RU --vpn-desde-ciclo 7`

### 4.1 Hallazgo previo: el agente de la demo perdía todos los eventos de noche y de mañana

`DEMO.md` arranca el agente con `--hora-simulada 11`. `time_provider` fijaba el desplazamiento hacia hoy a las 14:00 UTC.

- Antes de las 11:00 ART, cada evento salía más de 5 min en el futuro. Por ejemplo, a las 10:00 ART salía 1 h adelantado.
- Después de las 21:00 ART el día UTC cambia y el desfase pasaba a ser de hasta 14 h hacia adelante.
- La API devolvía 422 y el agente descartaba el evento por ser rechazo definitivo (`es_rechazo_definitivo`, `main.py:209`). El dashboard no mostraba nada.

Arreglado en `8190d57` (§1). La verificación en vivo de §4.3 corrió a las 22:55 ART con `--hora-simulada 11`: 168 eventos, todos con 200 y ningún 4xx en el log de la API. Sin el fix, a esa hora habrían sido todos 422.

### 4.2 Qué toca `demo_exfil.py` (revisado antes de correrlo)

- **No corre icacls ni termina procesos.** Eso lo hace el agente, salvo con `--dry-run-enforcement`.
- **Escribe en `--carpeta`** (default `DEMO_ROOT/confidencial`): crea, modifica, renombra y borra `dump_NN.*`.
- **Escribe overrides de país e IP** en `DEMO_ROOT/country_override.txt` y `DEMO_ROOT/islocalip_override.txt`. No los revierte.
- **Abre ventanas:** el navegador y `explorer.exe`, salvo con los flags `--no-abrir-*`.
- **Guarda un reporte** en documentación de trabajo previa (no incluida), salvo con `--no-guardar-reporte`.
- **Por HTTP:** `POST /usuarios/{uid}/reset` solo si hay `SCORING_ADMIN_KEY`. Lee `/config/notificaciones` y `/usuarios/{uid}/score`. Con `--no-notify` escribe `PUT /config/notificaciones`.

Conclusión: es seguro con `AGENT_DEMO_ROOT` en un temporal, el agente en dry-run y una API con FakeRedis.

### 4.3 Corrida (OK, rc=0)

**API.** Uvicorn sobre el código del worktree, levantado desde `api/` con el entorno aislado y `SCORING_REPO_ROOT=<REPO>`, en `127.0.0.1:18765`.
- El puerto 8765 lo descarté: otro proceso que compartía la carpeta temporal escribía en el mismo log y le llegaban POST ajenos (`uid='demo-pfi'` desde el worktree `seguridad-b`).
- `/config/acciones`: `bajo/medio/alto→alertar`, `critico→terminar_y_denegar`.
- `/config/notificaciones`: `emails_admin=[]`, `medio=true`.

**Agente:**

```
AGENT_DEMO_ROOT=<carpeta temporal>/d5_ensayo/demo_root python -m agent.main --uid demo-e2e-d5 --country AR \
  --hora-simulada 11 --api-url http://127.0.0.1:18765 --dry-run-enforcement
```

**Escenario:**

```
AGENT_DEMO_ROOT=... python scripts/demo_exfil.py --ciclos 14 --pausa 1.2 --vpn RU --vpn-desde-ciclo 7 \
  --uid demo-e2e-d5 --api-url http://127.0.0.1:18765 --no-abrir-navegador --no-abrir-explorer --no-guardar-reporte
```

**Resultado** (`rc=0`, duración 01:42). Secuencia de niveles del reporte de auditoría:

```
22:55:58  nivel=bajo     score=30.1   accion_id=alertar
22:55:59  nivel=alto     score=70.9   accion_id=alertar
22:56:01  nivel=medio    score=68.9   accion_id=alertar
22:56:04  nivel=alto     score=74.6   accion_id=alertar
22:56:54  nivel=critico  score=92.7   accion_id=terminar_y_denegar
22:56:55  nivel=alto     score=80.2   accion_id=alertar
22:57:08  nivel=critico  score=95.1   accion_id=terminar_y_denegar
22:57:11  nivel=alto     score=82.0   accion_id=alertar
```

**Log del agente:**
- 168 veredictos: 14 de cada tipo de archivo, 59 `app_enabled`, 51 `app_disabled` y 1 `login_successful`.
- En el primer crítico, `[dry-run] terminaria python.exe (pid=…)` (el `demo_exfil`) y `[dry-run] denegaria <temp>/confidencial`.

**Estado final en `GET /score`:** `alto`, 83,1, `cobertura=completa`, `total_events=117`. Explicación top-3: `n_distinct_countries` (z=10,29), `n_distinct_types` y `type_entropy`.

**Sin efectos residuales:**
- `os.scandir` sobre la carpeta temporal: sin DENY.
- Los overrides quedaron en el temporal.
- Ningún email: `SMTP no configurado, se omite envio real`.

Observaciones de la corrida:
1. **Ruido de fondo.** Esta máquina tenía muchas sesiones de Python abiertas: hubo 110 eventos `app_*`, la cobertura pasó a `completa` y el nivel oscila entre crítico y alto. En la demo real, el primer crítico ya termina `demo_exfil` y deniega la carpeta, así que la oscilación no se ve.
2. **El marcador `demo_exfil` también matchea al shell que lanzó el script** (`bash.exe` y `env.exe` aparecen en "terminaria"), porque su línea de comandos lo contiene. Desde una terminal interactiva de PowerShell no pasa: la línea de comandos del shell no contiene el script. Con un wrapper (`.bat` o `bash -c`), el agente también lo terminaría.
3. **El reporte de auditoría dice "reset uid: ejecutado - verificado, DISCREPANCIA"**, aunque sin `SCORING_ADMIN_KEY` el reset se omitió. `demo_exfil.py` pasa `hecho=args.reset`, no si el reset ocurrió de verdad. Es cosmético; no lo toqué.

## 5. `scripts/run_regression_test.py` (no lo arreglé, solo lo corrí)

**Insumos:**
- Las rutas son relativas al propio script (`REPO_DIR = Path(__file__).parent.parent`), no a `SCORING_REPO_ROOT`. Solo los artefactos de modelo pasan por `SCORING_REPO_ROOT`.

| Insumo | Estado en REPO |
|---|---|
| `reports/score_hibrido/regresion_fase7/<uid>.jsonl` | Está. |
| `reports/score_hibrido/ejemplos_decaimiento.csv` | **No está.** Hay una copia en `ml_core/reports/score_hibrido/ejemplos_decaimiento.csv`, con 8 fechas de harlequin, 5 de structural-teal y 15 de big-maroon. Sus valores esperados coinciden con los citados en documentación de trabajo previa (no incluida) (p. ej., 2020-05-19 = 96,917058). |
| `data/processed/score_hibrido/score_hibrido_final.csv` | Está, restaurado en D1. |
| Artefactos de modelo | En `REPO/scripts/models` y `REPO/models/score_hibrido`. |

**Cómo lo corrí sin modificarlo.** Con un wrapper en la carpeta temporal que carga el script del worktree y reasigna las 3 constantes de ruta antes de llamar a `main()`. El acceso a `data/` es solo lectura. Usé el entorno aislado; el script fija internamente `SCORING_FAKE_REDIS=1` y `SCORING_DISABLE_TIME_WINDOW=1`.

**Resultado:**

**Sí corre con data/: `rc=1`, `FALLO: 6 discrepancia(s) real(es)`.** Siguen siendo 6, los mismos 6 casos (uid y fecha) que en la corrida del 2026-09-28. Tardó unos 26 min de pared (22:52 → 23:18 ART): unos 23 min la convergencia de big-maroon (59.249 eventos a ~23 ms/evento) y el resto los replays truncados. Hubo 23 `[WARMUP]`, que no cuentan como falla.

| uid | fecha | esperado | actual hoy | diff hoy | diff 2026-09-28 |
|---|---|---|---|---|---|
| digital-harlequin-possum-procuratorfiscal | 2020-05-15 | 97.198663 | 95.151913 | 2.046750 | 2.094091 |
| ídem | 2020-05-19 | 96.917058 | 92.942753 | 3.974305 | 3.981435 |
| ídem | 2020-05-20 | 97.007119 | 92.321981 | 4.685139 | 4.629019 |
| ídem | 2020-05-22 | 96.700776 | 90.805810 | 5.894966 | 5.874053 |
| ídem | 2020-09-08 | 98.742049 | 97.660272 | 1.081776 | 1.016147 |
| big-maroon-lynx-radiocontroller | 2022-09-29 | **33.992771** | 50.525383 | 16.532612 | 18.056616 (esperado 31.421232) |

Lectura:
- **Harlequin.** Los 5 casos de cobertura `parcial` con blend personal inactivo siguen fallando por diferencias de 1 a 6 puntos. Los valores "actual" se movieron entre 0,01 y 0,07 respecto del 2026-09-28. Esto es consistente con un cambio de artefactos o de código entre esas fechas (p. ej., la sesión de cierre de modelos del 2026-10-08), pero no lo atribuí.
- **Big-maroon.** Cambió el valor **esperado** (31,42 → 33,99): el `score_hibrido_final.csv` restaurado en D1 no es el mismo que usó la corrida del 2026-09-28. Mientras eso no se resuelva, el diff de big-maroon no es comparable entre las dos corridas.
- **Conclusión para la tesis:** el gate offline-online **sigue sin estar en verde** contra el criterio de 0,05 y 0,5. Las 5 discrepancias de harlequin están documentadas como efecto del blend personal de Fase 2a; la de big-maroon sigue sin atribuir.

## 6. Validación

Comandos ejecutados (`<PY>` = `.venv/Scripts/python.exe` de REPO; `<ENV>` = entorno aislado del encabezado):

| Comando | Resultado |
|---|---|
| `cd api && <ENV> SCORING_REPO_ROOT=<REPO> <PY> -m pytest tests -q -p no:cacheprovider` | **222 passed**, 0 failed, 0 skipped (220 previos + 2 E2E) |
| ídem, solo `tests/test_e2e_pdp_pep.py -v` | 2 passed. Corren, no se saltean. |
| `cd api && <PY> -m pytest tests -q` con los 4 `--ignore` del CI, sin `SCORING_REPO_ROOT` (worktree sin `data/` ni modelos) | 198 passed, **15 skipped** (13 previos + los 2 E2E). Así queda en el CI. |
| `<PY> -m pytest agent/tests -q -p no:cacheprovider` | **88 passed** (86 + 2 nuevos) |
| `<ENV> <PY> scripts/ensayo_demo_pep.py` (sin `SCORING_DISABLE_TIME_WINDOW`) | rc=0 |
| Script original con la ventana activa | rc=1, 422. Reproducción del bug. |

Nota: en la primera corrida de la suite de la API dejé `SMTP_PORT=` vacío y fallaron 4 tests de `test_notificaciones_smtp.py` (`int('')`). No es una regresión: esos tests ponen `SMTP_HOST` pero toman el puerto del entorno. Sin `SMTP_PORT` vacío pasan. Esa misma corrida dio 2 errores en el E2E, porque `@dataclass` exige que el módulo esté en `sys.modules`; lo corregí en la fixture.

## 7. Riesgos para la demo del 20/10

1. **(Resuelto en esta rama, falta mergear.)** Si el agente corre con `--hora-simulada 11` antes de las 11:00 ART o después de las 21:00 ART, pierde todos los eventos (§4.1). Si la rama no entra, la demo tiene que hacerse entre las 11:05 y las 21:00 ART.
2. **El crítico se alcanza con poco margen en el ensayo:** 90,03 contra el umbral de 90 en el evento #44. Cualquier cambio en los artefactos de modelo, en `w_iso` o en el umbral puede dejar el guion en `alto`. El E2E lo detecta: falla si no se alcanza `critico`.
3. **Con el mapeo vigente, `alto` no ejecuta nada (`alertar`).** Solo `critico` (`terminar_y_denegar`) termina `demo_exfil` y deniega la carpeta. Hay textos desactualizados que dicen lo contrario:
   - el docstring de `demo_exfil.py` ("termina este proceso cuando el nivel de riesgo llega a 'alto'");
   - el banner "NIVEL ALTO ALCANZADO -- cortar grabacion aca si el objetivo es mostrar terminar_procesos".

   Hace falta `--vpn RU` para llegar a crítico. El fallback legacy del agente (`NIVEL_TERMINAR_PROCESO="alto"`) solo actúa si la API no manda `accion_id`.
4. **Ruido de fondo.** Con muchos procesos en la máquina, la cobertura pasa a `completa` y la curva cambia (§4.3, obs. 1). Antes de la demo, cerrar las sesiones de desarrollo y los navegadores, como ya pide `DEMO.md`.
5. **Notificaciones.** `notif_niveles.medio=true` en el default. Contra Redis real con `emails_admin` cargado y SMTP configurado, la demo manda emails reales. Usar `--no-notify` (requiere `SCORING_ADMIN_KEY`).
6. **Sin `SCORING_ADMIN_KEY` en la terminal de `demo_exfil`, el uid no se resetea** y puede arrancar ya en alto o crítico.

## 8. Pasos manuales para la sesión en vivo

1. Ensayo previo, sin tocar la máquina: `python scripts/ensayo_demo_pep.py` → debe terminar en `OK: ... ciclo PDP->PEP cerrado` (rc=0). Opcionalmente: `cd api && pytest tests/test_e2e_pdp_pep.py`.
2. Levantar la API (`cd api && uvicorn app.scoring.main:app --port 8001`) y verificar `GET /health` → `artefactos_cargados=true`.
3. Confirmar `GET /config/acciones` (`critico→terminar_y_denegar`) y `GET /config/notificaciones`. Decidir `--no-notify`.
4. Verificar que existe `C:\PFI_DEMO\confidencial`, sin DENY previo. Si hay uno de una corrida anterior: `python -m agent.main --revert`.
5. Terminal 1, desde una terminal interactiva (no desde un wrapper con `demo_exfil` en la línea de comandos): `python -m agent.main --uid demo-pfi --country AR --hora-simulada 11`. En el log, el primer `login_successful -> score=...` tiene que salir sin un `Evento descartado ... status=422`.
6. Terminal 2, con `SCORING_ADMIN_KEY` definida: `python scripts/demo_exfil.py --ciclos 14 --pausa 1.2 --vpn RU --vpn-desde-ciclo 7 [--no-notify]`. Esperar el banner de alto y después el crítico: la ventana de `demo_exfil` se cierra y aparece `ACCESO DENEGADO`.
7. En el dashboard: nivel, explicación (`n_distinct_countries` arriba) y la última confirmación de acción (`terminar_y_denegar / ejecutado`).
8. Cierre: detener el agente; `python -m agent.main --revert`; `POST /usuarios/demo-pfi/reset`; restaurar los umbrales si se cambiaron.

## 9. Texto propuesto para la tesis (objetivo 9, parte de pruebas de integración)

> La integración entre el punto de decisión (API) y el punto de aplicación (agente) se valida con una prueba de extremo a extremo automatizada (`api/tests/test_e2e_pdp_pep.py`). La prueba reproduce el guion de la demostración en el mismo proceso: 46 eventos de calentamiento, exfiltración de archivos y salida por un país simulado. Usa el código real del agente para construir cada evento, interpretar el veredicto y confirmar la acción, y la API real con los modelos entrenados para decidir. Solo se reemplazan los efectos sobre el sistema operativo (terminar procesos y denegar la carpeta) por un registro en memoria. La prueba verifica cuatro puntos. Primero, que cada evento recibe puntaje, nivel y una acción coherente con la política configurada. Segundo, que el nivel escala hasta `alto` y `crítico`. Tercero, que en `crítico` el agente ejecuta la terminación y la denegación (esta última una sola vez). Cuarto, que la confirmación del agente queda registrada y expuesta por la API. Los eventos respetan la ventana temporal que la API exige (no más de 5 minutos en el futuro ni más de 90 días en el pasado), sin desactivarla. La misma secuencia está disponible como ensayo ejecutable antes de la demostración (`scripts/ensayo_demo_pep.py`). La prueba requiere los artefactos de modelo, que no están versionados. Por eso corre en el entorno local y no en la integración continua, donde se omite.

Si se cita la regresión offline-online: ver §5. El gate de `run_regression_test.py` sigue sin estar en verde contra su criterio de 0,05, y hay que declararlo como limitación conocida, no como prueba superada.

## 10. Bloqueos

Ninguno que haya frenado el trabajo. Quedan dos decisiones para el autor:

- **Insumo de la regresión.** ¿Se copia `ml_core/reports/score_hibrido/ejemplos_decaimiento.csv` a `reports/score_hibrido/`? ¿O se hace que el script acepte las rutas por argumento? No lo hice porque la tarea era no arreglar el script. **Recomendación:** copiar el CSV y versionarlo; pesa 3 kB.
- **Textos de `demo_exfil.py`** (docstring y banner que hablan de terminar en `alto`) y la marca "ejecutado" del reset omitido. **Recomendación:** corregirlos antes del 20/10. Son cambios de texto sin riesgo; no los incluí porque exceden D5.
