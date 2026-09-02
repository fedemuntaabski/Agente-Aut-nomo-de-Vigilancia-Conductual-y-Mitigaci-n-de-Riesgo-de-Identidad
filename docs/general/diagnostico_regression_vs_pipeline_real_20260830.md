# Diagnóstico: ¿qué corrida de 4.5h fue — (A) `run_regression_test.py` o (B) pipeline real Fase1-6? (2026-08-30)

Investigación read-only, sin ejecución de ningún test ni cambio de código/config/DB.

## Qué se encontró (Fase 1)

### 1. Git state
- Rama real al momento de la investigación: `feature/agent-key-storage` (el snapshot
  inicial de la sesión decía `analysis/observabilidad-health` — desactualizado, a
  confirmar por qué con el autor).
- Working tree limpio salvo 3 untracked: `data.rar` (~1.06GB), `models.rar` (~277KB),
  `scripts.rar` (~2.6MB), timestamps 28/08 16:42–16:46 (parecen backup local de esa
  fecha, contenido no verificado).
- Último commit: `a13c5b2` "cambios agente", 30/08 09:10. Nada posterior.
- `feature/agent-key-storage` y `analysis/observabilidad-health` divergen en `c20a3a3`
  (28/08); cada una tiene commits post-28/08 ausentes en la otra (ver sección 4).

### 2. Ninguna corrida de (A) o (B) después del 25/08 dura 4.5h
- **(B)**: `historial_reentrenamientos` sigue en 3 filas (id 6, 14, 15). La más reciente
  sigue siendo id=15 (25/08, `scheduler-automatico`, baseline ya confirmado). **No hubo
  ninguna corrida de (B) después.**
- **(A)**: no hay registro de una corrida real de 4.5h en ningún branch/doc. Lo que sí
  hay, documentado en memoria propia (no en `docs/general/`, por eso el agent de
  exploración no lo encontró al buscar solo en el repo):
  - 28/08: pipeline Fase1-6 + `export_train_references.py` corrido completo sobre
    `clue.json` (no `clue_combinado.json`), ~1h12min, sin errores.
  - Con esos artefactos, se corrió `run_regression_test.py`: cortado a mano a los
    ~55min (~22%, 13188/59249 eventos) porque la proyección real era ~3-3.5h más —
    total proyectado **~4-4.5h**, muy por encima del baseline histórico de 989s
    (~16.5min) para los mismos 3 uids. Causa aparente: insert síncrono a
    `eventos_crudos` contra Supabase real por evento, con `OperationalError`
    intermitentes swallowed. 2 de 3 uids ya coincidían exacto con el baseline; el
    tercero (`big-maroon-lynx-radiocontroller`) no llegó a procesarse. Test quedó
    abierto.

### 3. Bloqueante nuevo, posterior a esa nota
`docs/general/agent_key_storage_implementacion_20260828.md` (commit `a13c5b2`, 30/08)
documenta que **hoy `run_regression_test.py` falla de inmediato**, no por lentitud:
incompatibilidad `starlette==0.27.0` (su `TestClient` llama `httpx.Client(app=...)`) vs
`httpx==0.28.1` (removió ese kwarg). Falla en el constructor de `TestClient`, antes de
ejercitar cualquier score. Mismo fallo rompe `pytest api/tests`
(`test_hybrid_service_backdated.py`). Documentado como preexistente, no arreglado.

### 4. Código cambiado desde cada baseline
Ancestros comunes a ambas ramas activas que tocan scoring desde el 25/08: `aac4eb8`,
`6f45b5c` (RF19+20+21), `d032923`, `70f5f92` (rf13 — cambió el ordenamiento de niveles en
`assign_nivel_con_piso`, que vive en `scripts/_score_common.py`, no en
`api/app/scoring/`), `70bf9ec` (rf24), `87009c0`, `4a87e27`. Ya integrados, sin romper
nada por sí solos.

No cruzados entre ramas (relevante si se decide correr B a futuro):
- `analysis/observabilidad-health` tiene `9ee54ce` "Corrida de las Fases V2" (28/08
  16:40), ausente en `feature/agent-key-storage`.
- `feature/rf20-rf21-corrida-automatica-real` tiene `df2f139` (28/08), reescritura
  masiva de los 6 notebooks — no mergeado en ninguna rama activa.
- Rama actual tiene `310b74b` "2.5 observabilidad" (28/08), ausente en
  `analysis/observabilidad-health`.

### 5. Entorno
- venv OK: numpy 1.26.4, tensorflow 2.16.1 (coinciden con `scripts/requirements.txt`).
- `scripts/models/` completo (6 artefactos).
- API no estaba corriendo (8001/8000 sin respuesta) — no se levantó.
- Postgres (Supabase pooler) y Redis (Upstash) — conexión Postgres real confirmada,
  solo lectura.

### 6. `eventos_crudos` — hallazgo con impacto en (B), no solo housekeeping
- COUNT real: **12,596** filas (vs 30 en el baseline B del 25/08).
- Coincide de cerca con los 13,188 eventos que alcanzó a procesar la corrida cortada de
  (A) del 28/08 — probable que esa corrida haya insertado su replay contra el Postgres
  real (`write_evento_crudo()` es incondicional en `process_event()`, y el test pega
  contra la API con Postgres real, no un mock).
- Impacto: `export_clue_combinado.py` (adapter que alimenta Fase1-6 en cada corrida
  automática de B) lee de `eventos_crudos`. Si está contaminada con replay de test, la
  próxima corrida de (B) exportaría datos reales+replay mezclados. No confirmado al
  100% (inferencia por coincidencia de números, no se leyó contenido de filas) —
  recomendado confirmar antes de la próxima corrida real de (B).

### 7. Housekeeping (solo listado, nada tocado)
- 13 uids `smoketest-*`/`test-*` en `eventos_crudos`, 158 filas: `auth-tier-test`,
  `smoketest-hashchain-1787926620`, `test_rf24_verificacion`, `test-buffer-uid`,
  `test-dedup-uid`, `test-hybrid-backdated-uid`, `test-rf13-default-uid`, `test-rf13-uid`,
  `test-uid-1`, `xai-test-completa`, `xai-test-parcial`, `xai-test-piso`,
  `xai-test-piso-burst`.
- `historial_reentrenamientos` id=14 (`manual-corrida-real`, 23/08): `cantidad_eventos =
  50,522,931` — no creíble, ya señalado en CLAUDE.md, solo re-confirmado.
- **Candidato nuevo, más urgente**: posibles ~13k filas de replay de
  `run_regression_test.py` mezcladas en `eventos_crudos` (sección 6) — no distinguibles
  por uid, requieren cruzar por `ts`/rango de fecha del 28/08 para aislarlas.

## Conclusión

1. **Test pendiente real: (A)**, `run_regression_test.py`. (B) sigue en su único
   baseline del 25/08, sin cambios ni corridas nuevas.
2. **Las 4.5h no fueron una corrida real que tardó eso** — es la proyección total de una
   corrida de (A) del 28/08, cortada a mano al 22% (55min reales + ~3-3.5h proyectados).
   Ya diagnosticado en su momento (causa: insert síncrono a Postgres real por evento).
3. **No está en condiciones de ejecutarse hoy**: `run_regression_test.py` está roto por
   incompatibilidad `starlette==0.27.0`/`httpx==0.28.1`, falla antes de tocar el score.
   Bloqueante real, no arreglado en ninguna sesión previa.

## Qué se ejecutó

Nada. Solo lectura: git, docs, código, venv, Postgres real (`SELECT` únicamente, sesión
read-only). No se corrió ningún test, no se tocó config, no se levantó la API de forma
persistente, no se modificó ni borró ninguna fila.

## Decisión pendiente del autor

- **Opción 1**: pinnear `httpx<0.28` (o ajustar `starlette`), confirmar que
  `pytest api/tests` y `run_regression_test.py` levantan, y recién ahí correr (A)
  monitoreado.
- **Opción 2**: no tocar el entorno todavía; dejar la ejecución de (A) para una sesión
  aparte, una vez decidido el fix de dependencias.
- Independiente de la opción elegida: confirmar si `eventos_crudos` está contaminada
  con las ~13k filas de replay (sección 6) antes de la próxima corrida real de (B).
