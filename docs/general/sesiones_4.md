# Sesión de trabajo — cierre 2026-08-04 (tarde/noche): gap de concurrencia Upstash + reorg docs/

Sesión con dos frentes independientes: cerrar el único hallazgo pendiente de la migración a
Redis real (Upstash), y corregir un archivo mal ubicado en `docs/`. Toca `api/` (un archivo,
acotado) y `docs/`/`CLAUDE.md`; no toca `agent/` ni `frontend/src/`.

## Parte B — Gap de concurrencia en `update_state()` corregido y reverificado

Contexto: una sesión anterior hoy ya había migrado `.env` a Redis real de Upstash
(`SCORING_FAKE_REDIS=0`) y documentado un hallazgo pendiente en
`docs/api/dependencias_upstash_supabase.md` §0.4 — bajo concurrencia real (20 requests/8 workers
al mismo uid), 3/20 fallaban con HTTP 500 porque `update_state()`
(`api/app/scoring/redis_state.py`) agotaba `max_retries=5` reintentos de `WATCH/MULTI/EXEC` ante
`redis.WatchError`, algo que el stand-in en memoria (`SCORING_FAKE_REDIS=1`) nunca podía
reproducir porque su `watch()` es un no-op instantáneo.

Trabajo de esta sesión (detalle completo en `docs/api/dependencias_upstash_supabase.md` §0.6):

1. Baseline reproducido: 4/20 fallidos (consistente con el hallazgo previo).
2. Fix en `api/app/scoring/redis_state.py:222-254`: `max_retries` 5→20, más backoff aleatorizado
   con jitter creciente entre reintentos. Cambio acotado — no toca el contrato del evento ni
   ningún cálculo de scoring.
3. Reverificación: 3 corridas de `scripts/ensayo_concurrencia_redis.py` post-fix (20/8, 30/15,
   20/8 de nuevo) → 70/70 escrituras concurrentes sin error.
4. Demo real contra Upstash (`scripts/demo_exfil.py` + agente real, `uid=demo-pfi`): el score
   escaló correctamente hasta `nivel=alto`/`terminar_procesos`, momento en el que el enforcement
   real terminó el proceso de `demo_exfil.py` — comportamiento esperado del PEP (el propio
   "exfil tool" es el objetivo de la mitigación), no un fallo. Ningún error 500 de Redis en toda
   la secuencia. Estado revertido (`agent.main --revert` + reset de uid).
5. Plan B probado en vivo, no solo documentado: flip a `SCORING_FAKE_REDIS=1` + reinicio → `GET
   /health` confirma `redis_modo=fake` en ~5s (dominado por el arranque del proceso, no por el
   cambio de modo en sí). Vuelto a `0`, confirmado `redis_modo=real` de nuevo.
6. No verificado: `scripts/run_regression_test.py` no pudo correrse en este entorno — falta
   `reports/score_hibrido/ejemplos_decaimiento.csv` (artefacto gitignored, ausente en este clon).
   Gap preexistente del entorno, no causado por este cambio — el fix no toca ningún cálculo de
   score, solo el retry de escritura en Redis.

**Estado final: RNF-07 sin gaps conocidos.** `.env` queda en `SCORING_FAKE_REDIS=0` (Redis real).

## Parte C — Un archivo mal ubicado corregido

El inventario de esta sesión confirmó que `docs/general/` ya estaba correctamente organizado
desde la reorganización previa (`docs/general/sesiones_3.md` Parte C) — ningún archivo ahí mezcla
componentes por accidente. El único problema real encontrado: `docs/agente/hallazgos_agente_2.md`
(161 líneas) auditaba código de `api/app/scoring/` (score híbrido: IsoForest, LSTM, `w_iso`,
umbrales), no de `agent/`, y tampoco estaba listado en `docs/README.md`.

**Mapa viejo → nuevo de esta sesión:**

| Antes | Ahora |
|---|---|
| `docs/agente/hallazgos_agente_2.md` | `docs/api/hallazgos_api_2.md` (`git mv`, contenido íntegro, título/intro ajustados a la convención de la serie `hallazgos_api_N.md`) |

Referencias externas actualizadas al nuevo path:
- `CLAUDE.md` (sección "Configuración: fija vs. runtime").
- `scripts/Fase6_score_hibrido.ipynb` (2 celdas markdown, sustitución de texto sin re-serializar
  el notebook para no generar ruido de diff).
- `docs/README.md` §3: agregada la fila que faltaba para `api/hallazgos_api_2.md`.

Barrido final de links relativos en todo `docs/*.md` (`](...)`) → ninguno roto.

## Verificación de esta sesión

- `python scripts/ensayo_concurrencia_redis.py` × 3 corridas post-fix → 0 fallidos en las tres.
- `GET /health` → `redis_modo=real` al cierre, confirmado tras probar y revertir Plan B.
- Demo end-to-end (`demo_exfil.py` + agente real) contra Upstash real → sin errores 500, score y
  enforcement se comportaron como se espera.
- Grep de `hallazgos_agente_2` en todo el repo → cero coincidencias.
- Sweep de links relativos bajo `docs/` → cero rotos.
