# Sesión 53 — Housekeeping acumulado: 4 ítems de diagnóstico (2026-09-01)

Diagnóstico read-only sobre 4 ítems acumulados, pedido explícito del autor. Dos
son fixes triviales de una línea (aplicados directo, bajo riesgo, aprobados de
antemano); dos requerían verificación contra Redis/Postgres reales antes de
decidir. Rama `feature/iam-adapter-keycloak`. **Sin commit** — cambios quedan
en working tree.

## Fix 1 — `DROP TRIGGER IF EXISTS` faltante en migración 007

`api/app/scoring/sql/007_add_hash_chain_eventos_crudos.sql:118`. El trigger
`trg_eventos_crudos_hash_chain` (sobre `eventos_crudos`, hash chain de RF 2.2)
era el único objeto del archivo sin forma idempotente — el resto (extensión,
columnas, índice, función) ya usaba `IF NOT EXISTS` / `CREATE OR REPLACE`.
Agregada la línea:

```sql
DROP TRIGGER IF EXISTS trg_eventos_crudos_hash_chain ON eventos_crudos;
```

inmediatamente antes del `CREATE TRIGGER`. Cosmético, sin riesgo — la
migración ahora es re-ejecutable sin error de "trigger ya existe".

## Fix 2 — frase desactualizada sobre `notif_cooldown` en `docs/api/arquitectura_api.md`

`docs/api/arquitectura_api.md:72`, tabla de archivos de `api/app/scoring/`. La
fila de `notifications.py` seguía enmarcando el disparo del mail como atado a
`accion_id="notificar_admin"` — framing previo al desacople de
`parte_a_historial_y_parte_b_notif_independiente.md`. El resto del mismo
documento (líneas 204 y 375-377) ya documentaba correcto que el gate real es
`notif_niveles[nivel_sugerido]`, independiente de `accion_id` — esta sola fila
había quedado sin actualizar y contradecía al resto del archivo.

Corregida para decir que el envío está "gateado por `notif_niveles[nivel_sugerido]`
(independiente de `accion_id` — desacoplado en
`parte_a_historial_y_parte_b_notif_independiente.md`)". Resto de la fila
(SMTP_HOST, cooldown, cuerpo del mail) sin cambios — ya estaba correcto.

## Ítem 3 — `historial_scores` en 0 filas: investigado, sin causa raíz; tabla ya repoblada

Contexto: la tabla había sido detectada en 0 filas pese a tener >10k filas
insertadas históricamente (mecanismo de upsert confirmado sin bugs). Nunca se
había investigado la causa.

**Investigación de código** (migraciones `001`-`009`, `history_store.py`,
`scripts/`): sin ningún `DROP`/`TRUNCATE`/`DELETE` masivo en todo el repo.
Las 9 migraciones que tocan la tabla son aditivas/idempotentes
(`CREATE TABLE IF NOT EXISTS`, `ALTER TABLE ... ADD COLUMN IF NOT EXISTS`). El
único delete path es `delete_historial(uid)` (`history_store.py:136`, `DELETE
FROM historial_scores WHERE uid = :uid`), siempre scoped a un uid, colgado del
endpoint admin-gated `DELETE /usuarios/{uid}` — no puede vaciar la tabla
entera. Ya había sido investigado dos veces antes sin resultado
(`docs/general/parte_a_historial_y_parte_b_notif_independiente.md`, sesión
2026-08-10, y `docs/general/prueba_historial_scores.md`, sesión 2026-09-01
más temprano el mismo día) — ambas cerraron como hallazgo abierto sin causa
identificada. La secuencia `historial_scores_id_seq` en 10362 al momento del
primer hallazgo confirma que hubo ~10k+ filas reales antes del vaciado, no una
tabla nunca poblada.

**Verificación en vivo (esta sesión)**: `SELECT COUNT(*) FROM historial_scores;`
contra Postgres real (Supabase) da **1931 filas** — la tabla **ya no está en
0**, se repobló entre la última doc (2026-09-01, seguía en 0) y ahora.

**Sin fix aplicado**: la causa del vaciado original sigue sin identificarse en
código — ningún camino del repo puede haberlo hecho. Queda como hallazgo
cerrado por repoblación natural (tráfico normal vía `POST /eventos` cerrando
días), no por causa raíz resuelta. Si vuelve a vaciarse, sigue siendo
sospechosa una acción manual fuera de la app (SQL directo en Supabase,
TRUNCATE a mano, restore) — sin rastro de quién/cuándo en ninguna sesión
documentada.

## Ítem 4 — uids de prueba y filas de prueba en `historial_reentrenamientos`: limpiado

**`historial_reentrenamientos`**: verificación en vivo (`SELECT id, actor,
fecha, cantidad_eventos, variacion_metrica FROM historial_reentrenamientos
ORDER BY id;`) mostró solo 3 filas existentes (las filas
`validacion-rf20`/`validacion-rf21`/`validacion-rf21-fix-*` de sesiones RF-20/21
ya no estaban — limpiadas en algún punto anterior no documentado como evento
de borrado explícito):

| id | actor | fecha | cantidad_eventos | veredicto |
|---|---|---|---|---|
| 6 | scheduler-automatico | 2026-08-22 | 1 | prueba — `variacion_metrica` en placeholder sin actualizar, valores coinciden con un wiring-test documentado (`docs/general/rf20_scheduler_reentrenamiento.md:144-165`, comando reemplazado por un stub que imprime "wiring-test RF-20, no es Fase1-6 real") |
| 14 | manual-corrida-real | 2026-08-23 | 50522931 | prueba confirmada — cantidad de eventos fabricada, no coincide con ningún dato real del sistema (`eventos_crudos` tenía 30 filas en ese momento; ver `docs/general/diagnostico_rf19_20_21_reentrenamiento_automatico.md:84-112`) |
| 15 | scheduler-automatico | 2026-08-25 | 30 | **real** — coincide exacto con `COUNT(*) FROM eventos_crudos`, corrida 100% automática de punta a punta (RF-20+RF-21+RF-22), evidencia documentada en `docs/general/rf20_rf21_corrida_automatica_real_20260825.md:52-68` |

Confirmado con el autor antes de borrar. Ejecutado `DELETE FROM
historial_reentrenamientos WHERE id IN (6, 14);` — 2 filas borradas. Tabla
queda con una sola fila, la real (`id=15`).

**Uids `smoketest-coldstart-1787253128` / `smoketest-sensible-1787253232`**
(de la sesión de CU-04, `docs/general/sesiones_39.md`): según
`docs/general/diagnostico_estado_real_20260825.md:232-235`, ya habían sido
confirmados ausentes de Redis en esa sesión (cero coincidencias en dump
completo — TTL expirado o purgados por Upstash, nada para limpiar
manualmente). **No se pudo reconfirmar en vivo en esta sesión**: el intento
de inspeccionar `REDIS_URL` para conectar fue bloqueado por el clasificador
de permisos del entorno (no relacionado a riesgo real de la acción en sí,
sino a la política de exposición de variables de entorno). Queda pendiente
una reconfirmación en vivo si se quiere cerrar del todo — evidencia disponible
apunta a que ya no están.

## Resumen de estado al cierre

- Migración 007: re-ejecutable.
- `docs/api/arquitectura_api.md`: consistente en la descripción del gate de notificaciones.
- `historial_scores`: 1931 filas, activa de nuevo — causa del vaciado histórico sigue sin resolver, sin código responsable identificado.
- `historial_reentrenamientos`: 1 fila (`id=15`, real).
- `smoketest-*` en Redis: sin verificación en vivo esta sesión, evidencia previa (2026-08-25) dice que ya no existen.
