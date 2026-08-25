# RF-19/20/21 — limpieza de datos de prueba: ejecución

Fecha ejecución: 2026-08-23. Sesión de ejecución del borrado diagnosticado (solo lectura) en `docs/general/rf19_20_21_limpieza_pre_commit.md`. Sin ambigüedad de negocio a evaluar — solo ejecución cuidadosa contra Redis (Upstash) y Postgres (Supabase) reales, con verificación previa y posterior.

## Método

Script one-off (`limpieza_rf19_20_21.py`, fuera del repo, no commiteado) con 3 fases:
1. Verificación: compara conteos/ids reales contra lo esperado (hardcodeado desde el diagnóstico). Aborta si algo no coincide.
2. Borrado: solo si fase 1 pasa 100%.
3. Verificación final post-borrado.

Redis borrado vía funciones ya existentes en `api/app/scoring/redis_state.py` (`reset_state`, `delete_recent_events`, `delete_notif_cooldown`), no DELETE crudo. Postgres vía `DELETE ... WHERE id = ANY(:ids)` explícito (listas literales, no rangos), una transacción por tabla.

Confirmado antes de ejecutar: las keys `scoring:config:*` que el diagnóstico marcó como "posible duplicado sin investigar" son config global legítima (`config_store.py`) — no tocadas, fuera de alcance de esta sesión.

## Verificación previa (coincidió 100% con lo esperado)

- Redis: los 4 uids `smoketest-*` con sus keys presentes (`state`, `eventos`, `notif_cooldown`).
- `historial_reentrenamientos`: candidatos `[4, 5, 9, 10, 11, 12, 13]` — exacto.
- `metricas_modelo`: 12 ids presentes (7-18), `es_vigente=True` exactamente `[15, 16]`.
- `eventos_crudos`: 1 fila para `smoketest-rf19-1787420653`.

Ningún desvío respecto al diagnóstico — se procedió al borrado.

## Borrado ejecutado

**Redis** (Upstash) — 4 uids, todas sus keys (`scoring:{uid}`, `scoring:{uid}:eventos`, `scoring:{uid}:notif_cooldown`):
- `smoketest-coldstart-1787253128` (eventos len=24)
- `smoketest-rf19-1787420653` (eventos len=1)
- `smoketest-rf19-broken-1787420653` (eventos len=1)
- `smoketest-sensible-1787253232` (eventos len=3, sin notif_cooldown previo)

**Postgres** (Supabase):
- `historial_reentrenamientos`: **7 filas borradas** — ids 4, 5, 9, 10, 11, 12, 13 (actor LIKE 'validacion-rf%').
- `metricas_modelo`: **10 filas borradas** — ids 7, 8, 9, 10, 11, 12, 13, 14, 17, 18 (filtro adicional `es_vigente = false` en el DELETE, defensa extra contra tocar una fila vigente).
- `eventos_crudos`: **1 fila borrada** — uid `smoketest-rf19-1787420653`.

No tocado: `scoring:config:*` (Redis), demás uids (`catalogo-acciones-demo`, `demo-conexion-red`, `demo-pfi`, `drift-fase2b-test`, `drift-fase2b-test-broken`, `usuario-normal-demo`), `historial_scores`, `drift_alerts`, filas 15/16 de `metricas_modelo`.

## Verificación final (post-borrado)

- Redis: los 4 uids, 0 keys restantes cada uno.
- `historial_reentrenamientos`: 0 filas `validacion-rf%` restantes.
- `metricas_modelo`: ids restantes `[15, 16]`, ambas `es_vigente=True` — **intactas, sin cambios**.
- `eventos_crudos`: 0 filas restantes para el uid borrado.

Limpieza completa, sin desvíos respecto al plan. Nada commiteado — esta sesión fue solo limpieza de datos, no hay código de repo modificado.
