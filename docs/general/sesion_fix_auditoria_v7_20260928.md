# Sesión fix auditoría v7: 4 arreglos de prioridad alta/media (2026-09-28)

> **Insumo**: `docs/general/auditoria_requerimientos_v7_20260928.md` (§1 puntos 2, 3a y 5; RF-28/29).
> **Rama**: `fix/auditoria-v7-altas`. Sin commit ni push: los hace el autor.
> **Nada con efecto real**: pytest y regresión corrieron in-process con `SUPABASE_DB_URL=`,
> `SMTP_*=`, `GEMINI_API_KEY=`, `SCORING_*_KEY=`, `SCORING_FAKE_REDIS=1` y `AGENT_DEMO_ROOT` en el
> scratchpad de la sesión. No se tocó `infra/`, `.github/workflows/` ni los notebooks Fase1-6. No se
> corrió terraform ni aws CLI.

---

## 0. Rama base

**Elegida**: commit `556c6b8` ("infra cambios"). Evidencia:

| Criterio | Resultado |
|---|---|
| `git log --all --date-order` | `556c6b8` (2026-09-28) es el commit más reciente de todo el repo |
| `git branch -a --contains c9c42b7` (commit que agrega `.github/workflows/ci.yml`) | solo `analysis/preguntas-migracion-aws`, `origin/analysis/preguntas-migracion-aws` y `analysis/auditoria-requerimientos-v7` |
| `git branch -a --contains 21706d7` (pin de versiones exactas en `api/requirements.txt`) | las mismas 3 |
| `git ls-tree HEAD infra/` | presente (`main.tf`, `iam.tf`, `secrets.tf`, `user_data.sh.tftpl`, ...) |
| `git rev-parse` | las 3 ramas apuntan al mismo commit, `556c6b8e5376...` |
| `main` / `origin/main` | `abb678e`: atrasada, sin CI ni infra |
| `feature/*` y el resto de `analysis/*` | todas anteriores (la más nueva es `analysis/rf02-tls-diagnostico`, del 2026-09-05) |

Aprobada por el autor. Se creó con `git switch -c fix/auditoria-v7-altas 556c6b8`.

`docs/general/auditoria_requerimientos_v7_20260928.md` **no existe en ninguna rama**: está sin trackear
en el working tree. Sobrevive al cambio de rama, así que no hubo que copiarlo. Tampoco se commiteó.
`.claude/settings.json` (modificado) y `docs/requerimientos/` (sin trackear) ya estaban así antes de
la sesión y no se tocaron.

---

## Arreglo 1: `PUT /config/umbrales` y `acciones`/`notif_niveles` (RF-13, auditoría §1 punto 2)

**Decisión.** Si el conjunto de niveles nuevo difiere del vigente, el `PUT` se rechaza con 400 y el
mensaje *"cambiar los niveles de umbrales (de [...] a [...]) requiere enviar 'acciones' y
'notif_niveles' para los niveles nuevos en el mismo PUT"*. Se acepta solo si el mismo body plano trae
las claves reservadas `acciones` y `notif_niveles` (formato elegido por el autor). En ese caso:

1. Se validan contra los umbrales **nuevos**, con los `_validate_acciones`/`_validate_notif_niveles`
   que ya existían.
2. Recién después se escriben las 3 keys en un único `MSET` de Redis: es atómico, todo o nada.

Si las keys no cambian, el comportamiento es el de antes. `acciones` y `notif_niveles` son opcionales
y, si vienen, también se validan y se escriben en el mismo `MSET`. `acciones` y `notif_niveles` pasan a
ser nombres de nivel reservados. El body actual del frontend (`ThresholdsForm`, solo rangos, 4 niveles
planos) sigue siendo válido y el response sigue siendo `UmbralesConfig` plano, sin cambios en el
frontend (lo cubre un test).

**Defensa en `hybrid_service`.** Las dos lecturas `get_acciones()[nivel_sugerido]` pasan a
`_accion_para_nivel()`. Si el nivel no tiene acción, usa `"alertar"` y loguea un warning, en vez de
`KeyError`, que terminaba en HTTP 400 y dejaba el evento sin persistir. `notif_niveles` ya se leía con
`.get(..., False)`, así que no hizo falta tocarlo.

**Archivos (commit 1):**
- `api/app/scoring/schemas.py`: `UmbralesPutIn` + `UMBRALES_PUT_CLAVES_RESERVADAS`. De paso, comentario
  obsoleto de `AuditoriaEntryIn.form` (faltaba `'notificaciones'`).
- `api/app/scoring/config_store.py`: `set_umbrales(umbrales, nivel_minimo_piso, umbrales_vigentes,
  acciones=None, notif_niveles=None)`. De paso, docstring obsoleto de `get_ventana_horaria` ("informativa").
- `api/app/scoring/redis_state.py`: `_InMemoryRedis.mset`.
- `api/app/scoring/routes.py`: `put_config_umbrales` recibe `UmbralesPutIn`.
- `api/app/scoring/hybrid_service.py`: `_accion_para_nivel` + `ACCION_SIN_MAPEO`. De paso, comentario
  obsoleto `W_PERSONAL_MAX=1.0` → `0.7`.
- `api/tests/test_config_umbrales_put.py` (nuevo).
- `docs/general/glosario_dominio.md`: entrada `nivel_sugerido`.

**Tests nuevos** (`test_config_umbrales_put.py`, 7/7 passed):

| Test | Verifica |
|---|---|
| `test_cambio_de_niveles_sin_acciones_devuelve_400_y_no_cambia_nada` | cambio de keys sin `acciones` → 400; las 3 keys de Redis quedan intactas |
| `test_cambio_de_niveles_con_acciones_y_notif_validos_persiste_los_tres` | 5 niveles + `acciones` + `notif_niveles` → 200; los `GET` devuelven los 3 nuevos |
| `test_acciones_invalidas_devuelve_400_y_no_cambia_nada` | `accion_id` inexistente → 400; nada cambia |
| `test_acciones_con_niveles_viejos_devuelve_400_y_no_cambia_nada` | `acciones` con las keys viejas → 400; nada cambia |
| `test_solo_rangos_se_comporta_como_antes` | solo rangos → 200; `acciones` intacta |
| `test_body_actual_del_frontend_sigue_valido_con_4_niveles` | body plano de 4 niveles → 200, response plano |
| `test_evento_en_nivel_sin_accion_usa_alertar_y_no_devuelve_400` | `acciones={}` → `POST /eventos` 200, `accion_id="alertar"`, warning logueado |

---

## Arreglo 2: el agente y los 4xx (RNF-05, auditoría §1 punto 5)

**Decisión.** Nueva función `es_rechazo_definitivo(exc)` (`agent/api_client.py`): devuelve True para un 4xx que no sea
401/403 ni 408/429.

| Respuesta | `handle_signal` | `flush_pending` |
|---|---|---|
| 401 / 403 | bufferiza y alimenta el breaker (**sin cambios**, decisión de diseño previa) | corta el flush (sin cambios) |
| 408, 429, 5xx, red/timeout | bufferiza (sin cambios) | corta el flush (sin cambios) |
| otro 4xx (400, 413, 422...) | **no bufferiza**: warning con uid, tipo, `time` y status | **descarta** con el mismo warning y **sigue** con el siguiente |

`ScoringClient._request` no cambió: 408 y 429 siguen sin reintento inmediato dentro de la llamada, igual
que antes. Lo único que cambia es que se bufferizan.

**Archivos (commit 2):**
- `agent/api_client.py`: `TRANSIENT_4XX_STATUS_CODES`, `es_rechazo_definitivo`.
- `agent/main.py`: `handle_signal`. De paso, header obsoleto (listaba como fuera de alcance la cola
  persistente, los reintentos y el tier de key propio, que ya existen).
- `agent/event_buffer.py`: `flush_pending` y su docstring.
- `agent/tests/test_event_buffer_4xx.py` (nuevo).

**Tests nuevos** (`test_event_buffer_4xx.py`, 13/13 passed):
- `test_4xx_definitivo_no_entra_al_buffer[400|413|422]`: no se bufferiza y el log trae uid y status.
- `test_auth_transitorios_y_red_siguen_bufferizandose[401|403|408|429|500|503|red]`: se bufferiza
  como antes.
- `test_flush_422_en_el_medio_no_frena_a_los_demas`: [ok, 422, ok] → se envían 1 y 3 y el buffer queda
  vacío.
- `test_flush_descarta_422_y_corta_en_5xx`: [422, 503, x] → queda [503, x].
- `test_flush_401_en_el_medio_sigue_cortando`: comportamiento previo.

Los 47 tests previos de `agent/tests/` pasan (total: 60).

---

## Arreglo 3: modelo rechazado en disco (RF-21, auditoría §1 punto 3a)

### Relevamiento

**(a) Qué lee `load_artifacts()`** (`artifacts._build_artifacts` + `_audit_common.load_autoencoder`):

| Archivo | Carpeta |
|---|---|
| `isolation_forest.joblib`, `lstm_autoencoder.keras`, `lstm_threshold.pkl` | `scripts/models/` |
| `scaler_isoforest.pkl`, `scaler_lstm.pkl`, `type_encoding.pkl` | `data/feature/` |
| `config_score_hibrido.json`, `iso_train_reference.pkl`, `lstm_user_mean_error_train_reference.pkl` | `models/score_hibrido/` |

**(b) Qué escribe el pipeline** (`export_clue_combinado.py` + `nbconvert --execute --inplace`
Fase1-6, relevado leyendo el código de las celdas, sin modificarlas):

| Paso | Escribe |
|---|---|
| `export_clue_combinado.py` | `data/clue_combinado.json` |
| Fase1 | `data/user_profile_entropy.csv` |
| Fase2 | `data/processed/*.parquet` y `*.csv` |
| Fase3 | `data/feature/type_encoding.pkl`, `scaler_lstm.pkl`, `scaler_isoforest.pkl`, `lstm_sequences.npy`, `sequence_uid_map.pkl`, `isoforest_features.parquet` |
| Fase4 | `scripts/models/isolation_forest.joblib`, `isoforest_test_results.parquet` |
| Fase5 | `scripts/models/lstm_autoencoder.keras`, `lstm_threshold.pkl`, `lstm_split_users.pkl`, `lstm_test_results.parquet` |
| Fase6 | `models/score_hibrido/config_score_hibrido.json`; `data/processed/score_hibrido/*`; `reports/score_hibrido/*` |
| todos | el propio `.ipynb` (outputs, por `--inplace`) |

Fase6 **no** escribe `iso_train_reference.pkl` ni `lstm_user_mean_error_train_reference.pkl`: los
calcula en memoria y esos archivos los genera `scripts/export_train_references.py`.

**(c) Qué usa `comparar_y_promover()`**: la métrica **nueva** sale de
`scripts/models/isoforest_test_results.parquet` y `scripts/models/lstm_test_results.parquet`. La
**vigente** sale de Postgres (`metricas_modelo`, `es_vigente=True`), no de archivos.
`bootstrap_metricas_vigentes()` lee los mismos dos parquets cuando no hay vigente.

**Set de backup = ((a) ∪ (c)) ∩ (b)**, en `reentrenamiento_scheduler.ARCHIVOS_RESPALDO`:

| Archivo | Tamaño hoy |
|---|---|
| `scripts/models/isolation_forest.joblib` | 1 841 848 B |
| `scripts/models/lstm_autoencoder.keras` | 874 373 B |
| `scripts/models/isoforest_test_results.parquet` | 121 852 B |
| `scripts/models/lstm_threshold.pkl` | 116 B |
| `scripts/models/lstm_test_results.parquet` | no existe todavía (Fase5 no corrió con la celda de RF-21) |
| `data/feature/type_encoding.pkl` | 943 B |
| `data/feature/scaler_isoforest.pkl` | 858 B |
| `data/feature/scaler_lstm.pkl` | 641 B |
| `models/score_hibrido/config_score_hibrido.json` | 514 B |
| **Total** | **2 841 145 B (~2.7 MiB)**, más el parquet LSTM de test cuando exista |

Para el EBS de la EC2 esto es despreciable: se conserva un solo backup a la vez, así que el techo es
~3 MB más el parquet LSTM. Estos tamaños son los de esta máquina. Con los datos regenerados, el autor
debería volver a medirlos en la otra (ver la prueba de abajo).

### Decisión (backup y restauración, sin staging ni cambios a notebooks)

Nueva función `reentrenamiento_scheduler.correr_reentrenamiento(actor, fecha) -> (exito, promovio)`,
compartida por los dos caminos:

1. `respaldar_artefactos()`: borra los backups previos y copia (`shutil.copy2`) los archivos del set
   que existen a `scripts/models_backup/<AAAAMMDDTHHMMSS>/<ruta relativa>`.
2. Pipeline → `contar_eventos_crudos` → `write_reentrenamiento_log` → `comparar_y_promover`, este
   último solo si el pipeline terminó bien. Mismo orden que antes.
3. En un `finally`:
   - si promovió: borra el backup;
   - si no (rechazo, fallo del pipeline, excepción o `CancelledError`): `restaurar_artefactos()`, que
     copia de vuelta y **borra** los archivos del set que no existían al respaldar (por ejemplo, un
     `lstm_test_results.parquet` creado por la corrida rechazada). Queda logueado con warning:
     *"Artefactos restaurados desde ... (el modelo nuevo no se promovio)"*.

Se aplica a los dos caminos:
- `_tick()` del loop de la API.
- `scripts/run_reentrenamiento_task.py`, la variante standalone/AWS. Sus exit codes y el `POST
  /admin/reload-artifacts` no cambian.

La lógica duplicada entre ambos (pipeline + log + comparar) quedó en una sola función.

`scripts/models_backup/` se agregó a `.gitignore` (aprobado por el autor). Hacía falta porque el backup
incluye `config_score_hibrido.json`, que está versionado.

**Archivos (commit 3):**
- `api/app/scoring/reentrenamiento_scheduler.py`
- `scripts/run_reentrenamiento_task.py`
- `.gitignore`
- `api/tests/test_reentrenamiento_backup.py` (nuevo)

**Tests nuevos** (`test_reentrenamiento_backup.py`, 6/6 passed). Usan archivos falsos en `tmp_path`
como raíz del repo; pipeline, `history_store` y `metricas_service` están mockeados. No corre Fase1-6.

| Test | Verifica |
|---|---|
| `test_rechazo_restaura_originales_intactos` | SHA-256 idénticos a los originales, el archivo creado por la corrida se borró, queda 1 backup |
| `test_promocion_deja_los_nuevos_y_borra_el_respaldo` | quedan los archivos nuevos y no queda backup |
| `test_pipeline_fallido_restaura_sin_comparar` | `exito=False` → restaura y no llama a `comparar_y_promover` |
| `test_excepcion_o_cancelacion_en_el_pipeline_restaura[RuntimeError\|CancelledError]` | restaura y re-levanta la excepción |
| `test_dos_rechazos_seguidos_conservan_un_solo_respaldo` | conserva solo el último backup |

**Límites conocidos (no resueltos):**
- Un SIGKILL, o un SIGTERM sin handler, saltea el `finally` y deja el disco a medio pisar. El backup
  queda en `scripts/models_backup/` para restaurar a mano. Queda marcado con un comentario `ponytail:`
  en el código.
- Si `comparar_y_promover` levanta **después** de `reload_artifacts()` (por ejemplo, una escritura a
  Postgres que no esté protegida), `promovio` queda en False y el disco se restaura al modelo viejo
  mientras la memoria ya tiene el nuevo. Se corrige con un reinicio. Hoy es improbable porque las
  escrituras de `history_store` son best-effort.
- En la imagen Docker, `scripts/models` se monta read-only: ahí el pipeline tampoco podría escribir. No
  cambia nada respecto de antes.

### Prueba real para mañana (otra máquina, datos regenerados)

Objetivo: confirmar que, tras un **rechazo**, los hashes de los artefactos no cambiaron.

1. Estado previo:
   - la API corriendo con Redis y Postgres reales (el scheduler vive en ese proceso);
   - `metricas_modelo` con una fila vigente por modelo (el `lifespan` corre
     `bootstrap_metricas_vigentes()`).

   Anotar los vigentes:
   ```sql
   SELECT modelo, metrica_valor, es_vigente, created_at FROM metricas_modelo ORDER BY id DESC LIMIT 6;
   ```
2. Hashes de antes (PowerShell, desde la raíz del repo):
   ```powershell
   $archivos = "scripts/models/isolation_forest.joblib","scripts/models/isoforest_test_results.parquet",
     "scripts/models/lstm_autoencoder.keras","scripts/models/lstm_threshold.pkl",
     "scripts/models/lstm_test_results.parquet","data/feature/scaler_isoforest.pkl",
     "data/feature/scaler_lstm.pkl","data/feature/type_encoding.pkl",
     "models/score_hibrido/config_score_hibrido.json"
   $archivos | ForEach-Object { if (Test-Path $_) { Get-FileHash $_ -Algorithm SHA256 } else { "$_ NO EXISTE" } } |
     Out-File antes.txt
   Get-ChildItem $archivos -ErrorAction SilentlyContinue | Measure-Object Length -Sum   # tamaño del backup
   ```
3. Forzar un rechazo **sin tocar el pipeline**: bajar a mano la métrica vigente de IsoForest para que
   cualquier modelo nuevo "empeore".
   ```sql
   UPDATE metricas_modelo SET metrica_valor = 0 WHERE modelo = 'iso' AND es_vigente;
   ```
   Anotar el valor original para poder volver atrás.
4. Disparar una corrida con cualquiera de los dos caminos:
   - `python scripts/run_reentrenamiento_task.py`, con `reentrenamiento_automatico=True`, una ventana
     que incluya la hora actual y el período vencido; o
   - dejar que el scheduler de la API dispare con esa misma config.

   Tarda ~1 h 50 min.
5. Qué mirar en el log:
   - `Artefactos respaldados en ...scripts\models_backup\<ts>`;
   - `comparar_y_promover: modelo nuevo rechazado, sin hot-swap`;
   - `Artefactos restaurados desde ... (el modelo nuevo no se promovio)`.
6. Hashes de después, comparados contra los de antes:
   ```powershell
   $archivos | ForEach-Object { if (Test-Path $_) { Get-FileHash $_ -Algorithm SHA256 } else { "$_ NO EXISTE" } } |
     Out-File despues.txt
   Compare-Object (Get-Content antes.txt) (Get-Content despues.txt)   # vacío = sin cambios
   ```
   Si `lstm_test_results.parquet` figuraba como `NO EXISTE` antes, tiene que seguir así.
7. `scripts/models_backup/` tiene que tener exactamente **una** carpeta con el timestamp de la corrida.
   `historial_reentrenamientos` tiene que tener la fila nueva con `variacion_metrica` = "... rechazado,
   empeora".
8. Restaurar la métrica de iso con el valor anotado en el paso 3:
   ```sql
   UPDATE metricas_modelo SET metrica_valor = <valor original> WHERE modelo = 'iso' AND es_vigente;
   ```
9. Opcional, camino de promoción: repetir sin el paso 3. Si promueve, los hashes **deben** cambiar y
   `scripts/models_backup/` no debe existir. Ojo: esto deja el modelo nuevo como vigente (CLAUDE.md
   pide confirmarlo antes).

---

## Arreglo 4: IAM apagable + cache de fallas (RF-28/29)

### Reporte previo (solo lectura)
- **Provider por defecto hoy**, sin la variable definida: `"mock"` (`iam_providers.py:185`,
  `os.getenv("IAM_PROVIDER", "mock")`).
- **`infra/`**: `IAM_PROVIDER=mock` aparece fijado explícito en `infra/user_data.sh.tftpl:74`, que es
  el `.env` que el user_data escribe en la EC2, junto a `IAM_MOCK_URL=http://127.0.0.1:8002`. **No** es
  un parámetro SSM (en `infra/*.tf` no hay ningún `IAM_PROVIDER`). `infra/README.md:309` lo documenta
  como limitación conocida: el mock no se despliega en AWS.
- **`.env.example`** (raíz): no define `IAM_PROVIDER`. Los `.env`/`api/.env` locales tampoco.
- **Consecuencia**: el cambio de default **no afecta a la EC2**, que sigue en `mock` explícito. Ahí la
  mejora que aplica es el cache de fallas: cada uid paga el timeout como máximo una vez por minuto, no
  en cada evento. Para apagar el IAM en AWS hay que cambiar esa línea a `IAM_PROVIDER=none`. **No se
  hizo** (infra fuera de alcance): queda como recomendación al autor.

### Decisión
- **Nuevo valor `IAM_PROVIDER=none`**: `resolver_rol_departamento()` devuelve `(None, None)` antes de
  tocar cache o provider. No consulta la red, no lee ni escribe Redis y cuesta ~0 ms. No hay clase de
  provider para `none`: el short-circuit vive en `iam_service`, la capa compartida.
- **Cambio de default**: si `IAM_PROVIDER` no está definida o está vacía, el valor es `"none"` (antes
  `"mock"`), porque el IAM todavía no está integrado. Quien quiera el mock local tiene que setear
  `IAM_PROVIDER=mock` explícito.
- **Cache de fallas**: una excepción del provider se cachea como `(None, None)` con TTL
  `IAM_FAIL_CACHE_TTL` (env var, default 60 s), separado del TTL de éxito (`IAM_CACHE_TTL_SECONDS`,
  1800 s). Mismo patrón epoch-en-valor y misma key Redis. El warning se sigue logueando en cada falla
  real, no en cada evento cacheado.

**Archivos (commit 4):**
- `api/app/scoring/iam_providers.py`: default y docstring.
- `api/app/scoring/iam_service.py`: short-circuit `none`, `IAM_FAIL_CACHE_TTL_SECONDS`, `_store_cached(..., ttl)`
  y docstring (antes decía "solo se cachean respuestas exitosas").
- `api/tests/test_iam_service.py`:
  - fixture autouse que fija `IAM_PROVIDER="mock"`: sin ella, los 4 tests existentes caerían en el
    short-circuit del nuevo default;
  - 2 tests nuevos.
- `api/tests/test_iam_providers.py`:
  - test nuevo del default, parametrizado;
  - `test_get_iam_provider_default_es_mock` renombrado a `test_get_iam_provider_dispatch_mock`: el
    nombre quedaba falso y el cuerpo no cambió.
- `scripts/ensayo_latencia_componentes_pipeline.py` y `scripts/ensayo_profile_pipeline_real.py`:
  `os.environ.setdefault("IAM_PROVIDER", "mock")` antes de los imports de `app.*` (ver abajo).

**Efecto colateral del cambio de default, corregido en la sesión de cierre.** Al revisar el diff
aparecieron dos consumidores de `IAM_PROVIDER` por fuera de la API. Ninguno tenía la variable
seteada, así que el cambio de default los afectaba:
- `ensayo_latencia_componentes_pipeline.py:138` llama a `get_iam_provider()` directo. Con `none`
  levantaba `ValueError: IAM_PROVIDER desconocido: 'none'` en el bench 4/4.
- `ensayo_profile_pipeline_real.py` mide a propósito la rama del mock. Con `none`, `iam_service` no
  llamaba a ningún provider y la medición cambiaba sin avisar.

Ambos fijan ahora `mock` con `setdefault`, así que conservan su comportamiento previo, y una
`IAM_PROVIDER` explícita sigue ganando. Decisión del autor. Verificado con `py_compile` y
chequeando que, sin la variable, `get_iam_provider()` devuelve `MockIAMProvider`. No se corrieron
los ensayos: necesitan Redis, Postgres y el mock reales.

En el resto del repo no hay otros consumidores: `get_iam_provider()` solo lo llama `iam_service`
(que corta antes en `none`). El frontend (`UserScoreCard.tsx`) ya oculta `role`/`department`
cuando vienen nulos.

**Tests nuevos** (22/22 passed entre los dos archivos: 18 previos + 4 nuevos):
- `test_provider_none_no_llama_al_provider`: el provider no se llama y no se escribe cache.
- `test_falla_se_cachea_con_ttl_corto_y_reintenta_al_vencer`:
  - la primera falla llama 1 vez;
  - dentro del TTL no vuelve a llamar;
  - vencido el TTL, reintenta y cachea el éxito.
- `test_default_sin_env_var_es_none[None|""]`: corre en un subproceso, porque `IAM_PROVIDER` se lee al
  importar el módulo, y un `reload` dentro de pytest reemplazaría clases y el singleton para el resto de
  la sesión.

---

## CLAUDE.md

Solo se actualizaron los puntos que cambian:
- Bullet "Mock IAM + patrón adaptador": default `none`.
- Bullet "Latencia IAM síncrona": `IAM_PROVIDER=none`, `IAM_FAIL_CACHE_TTL`, la nota sobre infra y
  los dos ensayos que fijan `mock`.
- Configuración, bullet `IAM_CACHE_TTL_SECONDS`: default `none` y `IAM_FAIL_CACHE_TTL`.
- Bullet CU-03/RF-19/20/21: backup y restauración de modelos.
- Bullet "Resiliencia agente↔API": manejo de 4xx definitivos.
- Sección "Testing": los archivos y conteos de tests quedaban obsoletos con los tests nuevos.

La validación de umbrales quedó en la entrada `nivel_sugerido` del glosario (`docs/general/glosario_dominio.md`,
que CLAUDE.md importa).

**Agrupación para commits**: `CLAUDE.md` mezcla los 4 arreglos en un solo archivo. O va en un 5.º
commit "docs", o se parte con `git add -p`.

---

## Salidas

### pytest (entorno neutralizado)

```
python -m pytest api/tests -q
49 passed, 32 warnings in 15.10s
```
32 previos + 7 (umbrales) + 6 (backup) + 4 (IAM) = 49. Los warnings son los mismos de la auditoría:
sklearn "X does not have valid feature names" y la deprecación de httpx en TestClient.

```
python -m pytest agent/tests -q      (AGENT_DEMO_ROOT en el scratchpad)
60 passed in 2.50s
```
47 previos + 13 nuevos.

Las dos suites se volvieron a correr en la sesión de cierre, ya con los scripts de ensayo tocados:
`49 passed, 32 warnings in 13.14s` y `60 passed in 2.28s`.

### Regresión (`scripts/run_regression_test.py`)

**Referencia usada.** La §8 de la auditoría no tiene resultado de regresión (quedó
`REGRESSION_RESULT_PLACEHOLDER`): su corrida y las dos de la primera parte de esta sesión se cortaron
a las 20:31, al cerrarse las sesiones, sin llegar al final. Por decisión del autor se comparó contra
dos cosas:
- el log parcial de la auditoría (código pre-fix, `IAM_PROVIDER=azure_ad`), en el tramo que llegó a
  cubrir;
- la última corrida completa documentada, `docs/general/sesiones_44.md` (commit `aed9282`,
  2026-08-21).

**Comando** (in-process, mismo intérprete Python 3.12 que la auditoría). Un wrapper en el
scratchpad pone `os.environ[k] = ""` para `SUPABASE_*`, `SMTP_*`, `GEMINI_API_KEY`,
`SCORING_API_KEY/ADMIN_KEY/AGENT_KEY`, `REDIS_URL`, `UPSTASH_*` e `IAM_MOCK_URL`, fija
`SCORING_FAKE_REDIS=1` e `IAM_PROVIDER=none`, y corre
`runpy.run_path("scripts/run_regression_test.py", run_name="__main__")`. Tardó 58 min, de los
cuales ~32 fueron una pausa entre los eventos 17 000 y 17 500 de la convergencia (la máquina se
suspendió). No afecta el resultado.

```
FALLO: 6 discrepancia(s) real(es) (cobertura parcial o convergencia de historial completo)
 - digital-harlequin-possum-procuratorfiscal 2020-05-15: esperado=97.198663 actual=95.104571 diff=2.094091
 - digital-harlequin-possum-procuratorfiscal 2020-05-19: esperado=96.917058 actual=92.935623 diff=3.981435
 - digital-harlequin-possum-procuratorfiscal 2020-05-20: esperado=97.007119 actual=92.378101 diff=4.629019
 - digital-harlequin-possum-procuratorfiscal 2020-05-22: esperado=96.700776 actual=90.826723 diff=5.874053
 - digital-harlequin-possum-procuratorfiscal 2020-09-08: esperado=98.742049 actual=97.725902 diff=1.016147
 - big-maroon-lynx-radiocontroller 2022-09-29: esperado=31.421232 actual=49.477848 diff=18.056616
```

Con `IAM_PROVIDER=none` no hubo ni una línea de `iam_service` en el log (el provider no se llamó).

**Comparación:**

| Tramo | Contra | Resultado |
|---|---|---|
| Replays de digital-harlequin, structural-teal y big-maroon hasta 2017-07-21 (32 líneas: 5 `MISMATCH` + todos los `WARMUP`) | log parcial de la auditoría (pre-fix) | **idéntico byte a byte** (`diff` vacío) |
| Los 5 `MISMATCH` de digital-harlequin | `sesiones_44.md` | idénticos |
| Convergencia big-maroon 2022-09-29 | `sesiones_44.md`: `actual=49.269925 diff=17.848694` | **distinto**: `actual=49.477848 diff=18.056616` |

**La convergencia de big-maroon es lo único nuevo. Se reporta sin arreglar y sin atribuir.** Sigue
siendo `MISMATCH` (lo es desde Fase 2a), pero el valor cambió respecto de agosto. Lo que se sabe,
solo por lectura:
- **No es un cambio de modelo.** Los artefactos (`scripts/models/`, `data/feature/`,
  `models/score_hibrido/`) y los datos de regresión (`reports/score_hibrido/`,
  `score_hibrido_final.csv`) tienen fecha 2026-07-17 a 2026-08-05, anterior a `sesiones_44`.
- **Hay 17 commits** en el camino del score entre `aed9282` y `556c6b8`: Fase 2b drift, rf13, rf24,
  hu-15, iam, `efadf9d`, `6a86be2` y otros.
- **Lo que esta sesión cambió en ese camino** es solo `_accion_para_nivel`, que devuelve el mismo
  `accion_id` cuando el nivel tiene mapeo, y el IAM, que no es feature.
- **Todo el tramo que la auditoría alcanzó a cubrir es idéntico al pre-fix.**

Lo más probable es que la diferencia sea previa a esta sesión, pero **no está verificado**. Para
atribuirla hay que correr solo la convergencia sobre `556c6b8` limpio, en un `git worktree` con las
carpetas de datos gitignoreadas enlazadas (~25-30 min). No se hizo.

---

## Preguntas abiertas

1. **AWS**: ¿cambiar `infra/user_data.sh.tftpl:74` a `IAM_PROVIDER=none`? No se tocó infra en esta sesión.
2. **Artefactos desalineados tras un rechazo, fuera del set de backup** (se respetó la regla "(a)∪(c) ∩ (b)"):
   - `scripts/models/lstm_split_users.pkl`: no lo lee la API, pero sí `_audit_common.load_lstm_split_arrays`
     (notebooks de auditoría).
   - Los intermedios de `data/feature/` (`lstm_sequences.npy`, `isoforest_features.parquet`,
     `sequence_uid_map.pkl`).
   - `data/processed/score_hibrido/*` y `reports/score_hibrido/*`.
   - Los `.ipynb` reescritos por `--inplace`.

   Tras un rechazo, todos estos quedan con lo que produjo la corrida rechazada. ¿Se suman al backup?
   `data/feature/lstm_sequences.npy` puede pesar bastante.
3. **Promoción sin refrescar las referencias de percentil**: Fase6 no escribe `iso_train_reference.pkl`
   ni `lstm_user_mean_error_train_reference.pkl`, y el pipeline no corre `export_train_references.py`.
   Una promoción real carga un modelo nuevo contra referencias de percentil del modelo viejo. Es
   preexistente y no lo introdujo esta sesión. ¿Se agrega `export_train_references.py` como último paso
   de `construir_comandos_pipeline()`?
4. **SIGTERM en `run_reentrenamiento_task.py`** (job ECS o cron): hoy no hay handler. ¿Vale la pena
   convertir SIGTERM en cancelación para que corra el `finally` de restauración?
5. **Convergencia de big-maroon distinta a la de `sesiones_44`** (`49.477848` hoy vs. `49.269925`
   en agosto; ver "Regresión"). ¿Se corre la convergencia sobre `556c6b8` limpio para atribuirla, o
   se documenta como deriva previa sin verificar? Tampoco está cargado el resultado de la §8 de la
   auditoría (`REGRESSION_RESULT_PLACEHOLDER`).
6. **Warning por evento en un nivel sin acción**: con un Redis desalineado previo a este fix, se loguea
   en cada evento de ese nivel. Se dejó así a propósito, para que sea visible. ¿Alcanza, o se prefiere
   un chequeo al arrancar?
