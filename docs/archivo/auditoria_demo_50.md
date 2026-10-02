# Auditoría — insumos para `demo_50/` (entrega 18/08/2026)

> Auditoría de solo lectura. No se movió, copió ni creó nada del sistema todavía —
> este documento es el inventario y la propuesta de estructura para el PASO 2.

## 1. Scripts de simulación/demo/regresión (`scripts/`)

| Script | Qué hace | CU/RF que cubre | Fragilidad de imports si se mueve | Side-effects |
|---|---|---|---|---|
| `demo_exfil.py` | Genera actividad real de exfiltración (create/rename/delete en burst) en `C:/PFI_DEMO/confidencial`, spawnea subproceso auxiliar, opcionalmente escribe overrides VPN | CU-01 rama alto riesgo — dispara `terminar_procesos` (alto) / `denegar_carpeta` (crítico) | Alta — `sys.path` hack a `REPO_DIR = parent.parent`; necesita `agent/` como hermano directo | **REAL**: mata su propio proceso, escribe/renombra/borra archivos reales fuera del repo, deja overrides VPN activos hasta `agent.main --revert`. No repetir sin revert previo |
| `ensayo_demo_pep.py` | Rehearsal in-process del guion completo vía `TestClient(app)`, sin tocar disco/Redis real | Mismo flujo que `demo_exfil.py`, validado offline | Alta — `sys.path` a `api/` y a raíz para `app.scoring.main` y `agent.enforcement` | Seguro, idempotente. `SCORING_FAKE_REDIS=1`, resetea uid `ensayo-pep` antes de cada corrida |
| `run_regression_test.py` | Único test automatizado del repo. Compara score offline vs online replay de historiales reales | Corrección del score híbrido (no CU específico) | Alta — `sys.path` a `api/`; requiere `extract_user_events.py` + `export_train_references.py` corridos antes | Seguro/idempotente, `SCORING_FAKE_REDIS=1`. Falla si `SCORING_API_KEY`/`ADMIN_KEY` están seteadas en el shell |
| `simulator.py` | Replay HTTP real de historiales `.jsonl` contra API viva. 3 presets: `sin-lstm`, `completa`, `largo` | Validación end-to-end del pipeline scoring (agente↔API↔scoring), no ligado a una acción de enforcement específica | Alta — `sys.path` a raíz para `agent.api_client` | **REAL** contra la API apuntada. `--target upstash` consume cuota real. No idempotente sin reset previo del uid. Tiene `--dry-run` |
| `simulate_day_pass.py` | Simula N días de actividad sintética por HTTP real, valida cierre de día / `historial_scores` | Persistencia de scoring diario (no CU específico) | Alta — mismo patrón `sys.path` a raíz | **REAL** contra API. No idempotente con fechas superpuestas para el mismo uid. Tiene `--dry-run` |
| `ensayo_concurrencia_redis.py` | Dispara N `POST /eventos` concurrentes contra Redis real para RNF-07 | RNF-07 (contención) | Ninguna — standalone, solo `requests` | **REAL**, requiere `SCORING_FAKE_REDIS=0`. Resetea uid antes de correr |
| `extract_user_events.py` | Prerequisito: extrae historiales reales de `data/clue.json` vía DuckDB a `.jsonl` | Insumo de `run_regression_test.py`/`simulator.py` | Baja — sin imports locales más allá de stdlib/duckdb | Solo lectura sobre `data/clue.json`; salida idempotente |
| `export_train_references.py` | Prerequisito: exporta referencias de normalización (IsoForest/LSTM) a pickle | Insumo del cálculo de percentil de riesgo | Media — import bare `_score_common` (mismo directorio) | Solo lectura de parquet; salida idempotente |

**Nota transversal**: todos menos `ensayo_concurrencia_redis.py`, `extract_user_events.py` y `export_train_references.py` dependen de `REPO_DIR = Path(__file__).resolve().parent.parent` + `agent/`/`api/` como hermanos directos del árbol. Moverlos solos rompe los imports. Ver sección 4.

## 2. Documentos de guion/manual (`docs/general/` y raíz)

| Doc | Contenido | RF/CU |
|---|---|---|
| `docs/general/guion_demo_50porciento_1.md` | Guion maestro: comandos exactos, tablas de corridas históricas (2026-08-03/04/07/08), talking points RF-09/RF-12/RF-13, sección dedicada "Mitigación real — evidencia de respaldo para RF-11" | RF-11, CU-01 (referencia tangencial a CU-02) |
| `docs/general/manual_demo_18082026.md` | Runbook operativo escena por escena (Escena 1-7), checklist pre-demo, Escena 5 = "RF-11, evidencia de respaldo", troubleshooting | Complementa al guion, no lo reemplaza |
| `DEMO.md` (raíz) | Runbook base referenciado por ambos: qué es demo-only, orden de arranque, cleanup | Base común |

No existen variantes/versiones adicionales (`_v2`, `_final`, fechas distintas).

## 3. Evidencia grabada (video/captura) para RF-11

**No existe ninguna** en todo el repo — búsqueda de `.mp4/.mov/.webm/.avi/.mkv/.png/.jpg/.jpeg/.gif` no arrojó nada relacionado a demo/RF-11 (solo 3 PNG de reportes ML de entrenamiento, sin relación). El propio `guion_demo_50porciento_1.md` admite explícitamente que el video de respaldo referenciado está desactualizado (anterior a la implementación de RF-11) y que en su lugar hay un log de una corrida real del 2026-08-04 disponible como evidencia — pero ese log tampoco está commiteado como archivo identificable de "evidencia".

## 4. Datasets/fixtures de demo

| Item | Qué es | Dónde vive | Quién lo usa |
|---|---|---|---|
| `data/clue.json` | Dataset crudo CLUE-LDS, ~14.9GB, JSON-lines | `data/clue.json` (repo) | Solo pipeline offline: `extract_user_events.py`, `Fase1_analisis.ipynb`, `Fase2_limpieza.ipynb`. **No leído en runtime** por api/agent |
| `PFI_DEMO` / `DEMO_ROOT` | Constante hardcodeada `agent/config.py:19` (`Path("C:/PFI_DEMO")`), no env var, no archivo del repo | Fuera del árbol del repo, en la raíz del disco | Todo el enforcement del agente valida que las rutas resuelvan dentro de este scope |
| `country_override.txt` / `islocalip_override.txt` | Archivos runtime, no commiteados | Escritos por `demo_exfil.py` dentro de `C:/PFI_DEMO`, leídos por `agent/collectors.py` | Simulan impossible-travel/VPN. No auto-revertidos — requiere `agent.main --revert` |

## 5. Gaps — qué CU/RF NO tiene script o guion que lo demuestre hoy

1. **Sin caso "bueno" (usuario normal, bajo riesgo)**: ningún script ni guion muestra
   en paralelo/contraste un usuario de bajo riesgo. Los presets de `simulator.py`
   (`sin-lstm`/`completa`/`largo`) son variantes de cobertura de datos, no de nivel
   de riesgo — no sirven como "caso bueno" per se.
2. **Sin demo del catálogo completo de 6 acciones**: `demo_exfil.py` y
   `ensayo_demo_pep.py` solo ejercitan `terminar_procesos` y `denegar_carpeta`.
   `suspender_proceso`, `terminar_y_denegar`, `notificar_admin` y `alertar` no
   tienen script ni sección de guion dedicada que los dispare y muestre.
3. **Sin evidencia grabada (video/captura) para RF-11** — confirmado en sección 3,
   admitido por el propio guion existente.
4. **CU-02 depende de login desconectado**: `checklist_cumplimiento_50.md` marca
   CU-02 "Parcial" porque el login (`AdminKeyForm.tsx`, `POST /auth/login`) existe
   en código pero no está montado en ninguna ruta — decisión de alcance documentada,
   no bug. La demo de CU-02 debe arrancar directamente en el dashboard o aclarar
   explícitamente este punto en vivo.
5. **RNF-06 (reversibilidad) parcial**: `terminar_procesos` es irreversible por
   naturaleza del SO, y `agent.main --revert` siempre devuelve exit code 0 aunque
   `icacls /remove:d` falle internamente (bug documentado, no corregido). Si la
   demo muestra un revert, esta limitación debe presentarse como conocida, no
   descubrirse en vivo.

## 6. Estructura propuesta para `demo_50/`

```
demo_50/
  README.md                       [CREAR NUEVO] índice/orden de la demo
  docs/
    guion_demo_50porciento_1.md   [COPIAR] — original en docs/general/ sigue siendo la fuente
    manual_demo_18082026.md       [COPIAR]
    DEMO.md                       [COPIAR]
    gaps_conocidos.md             [CREAR NUEVO] vuelca la sección 5 de este documento
  scripts/
    README.md                     [CREAR NUEVO] referencia a los scripts reales (no movidos),
                                   con el comando exacto de invocación desde la raíz del repo
    caso_bajo_riesgo.py           [CREAR NUEVO] — cubre gap 1
    catalogo_acciones.py          [CREAR NUEVO] — cubre gap 2 (dispara las 6 acciones)
  evidencia/
    NOTA.md                       [CREAR NUEVO] explica que está vacía hasta grabar — cubre gap 3
```

### Decisión por archivo existente

| Archivo | Decisión | Motivo |
|---|---|---|
| `scripts/demo_exfil.py` | **(c) Referencia, no mover** | `sys.path` hack rompe si no es hermano directo de `agent/` |
| `scripts/ensayo_demo_pep.py` | **(c) Referencia, no mover** | Ídem, además importa `api/app/scoring/main` |
| `scripts/run_regression_test.py` | **(c) Referencia, no mover** | Ídem, es además el único test automatizado — no debe desplazarse de `scripts/` |
| `scripts/simulator.py` | **(c) Referencia, no mover** | Ídem |
| `scripts/simulate_day_pass.py` | **(c) Referencia, no mover** | Ídem |
| `scripts/ensayo_concurrencia_redis.py` | **(c) Referencia, no mover** (aunque no tiene imports frágiles, se mantiene junto al resto de `scripts/` por consistencia) | — |
| `docs/general/guion_demo_50porciento_1.md` | **(b) Copiar** | Texto puro, sin dependencias; se sigue usando desde su ubicación original también |
| `docs/general/manual_demo_18082026.md` | **(b) Copiar** | Ídem |
| `DEMO.md` | **(b) Copiar** | Ídem |
| `data/clue.json`, `PFI_DEMO`, overrides | **(c) No tocar, solo mencionar** | Son de pipeline offline / runtime fuera del repo — no pertenecen a una carpeta de demo empaquetada |
| Caso bajo riesgo | **(d) Crear nuevo — en `scripts/`, no en `demo_50/scripts/`** | Ver nota de desviación abajo |
| Catálogo de 6 acciones | **(d) Crear nuevo — en `scripts/`, no en `demo_50/scripts/`** | Ídem |
| Evidencia grabada | **(d) Crear nuevo (placeholder + nota)** | No existe ningún archivo — gap 3 sigue abierto, no se graba en esta sesión |

### Desviación respecto al árbol original de la sección 6

Los dos scripts nuevos (`caso_bajo_riesgo.py`, `catalogo_acciones.py`) se
crearon en `scripts/`, junto a los demás, en vez de `demo_50/scripts/` como
proponía el árbol original. Motivo: comparten el mismo mecanismo frágil de
imports que el resto (`sys.path` a `REPO_DIR = parent.parent`, requieren
`agent/`/`api/` como hermanos directos) — ponerlos un nivel más profundo bajo
`demo_50/` los hubiera roto de entrada. Se referencian desde
`demo_50/scripts/README.md` igual que a los 6 existentes.

## 7. PASO 2 — ejecutado

`demo_50/` creado con la estructura final:

```
demo_50/
  README.md                       [creado] indice y orden sugerido de la demo
  docs/
    guion_demo_50porciento_1.md   [copiado de docs/general/]
    manual_demo_18082026.md       [copiado de docs/general/]
    DEMO.md                       [copiado de la raiz]
    gaps_conocidos.md             [creado]
  scripts/
    README.md                     [creado] referencia a los 8 scripts reales en scripts/
  evidencia/
    NOTA.md                       [creado] explica que sigue vacia (gap 3 abierto)
```

Scripts nuevos creados y **verificados corriendo** (`.venv-api`,
`SCORING_FAKE_REDIS=1`, sin tocar Redis/Postgres real ni la máquina):

- `scripts/caso_bajo_riesgo.py` — corrida real: 26 eventos, niveles alcanzados
  `['bajo', 'medio']`, nunca `alto`/`critico` — cubre gap 1.
- `scripts/catalogo_acciones.py` — corrida real: 6/6 acciones del catálogo
  (`alertar`, `suspender_proceso`, `terminar_procesos`, `denegar_carpeta`,
  `notificar_admin`, `terminar_y_denegar`) disparadas y mapeo original
  restaurado al final — cubre gap 2.

Nota de entorno: `.venv-api` tenía `httpx` faltante y luego una versión de
`httpx` incompatible con el `starlette` pineado; se instaló `httpx==0.25.1`
(el mismo pin que ya declaraba `scripts/requirements.txt`) para poder correr y
verificar. Afecta a cualquier script que use `TestClient` (`ensayo_demo_pep.py`,
`run_regression_test.py` también lo necesitan), no es algo introducido por los
scripts nuevos.

No se tocó nada bajo `agent/`, `api/` ni `frontend/`. No se grabó evidencia
(gap 3 sigue abierto, ver `demo_50/evidencia/NOTA.md`).
