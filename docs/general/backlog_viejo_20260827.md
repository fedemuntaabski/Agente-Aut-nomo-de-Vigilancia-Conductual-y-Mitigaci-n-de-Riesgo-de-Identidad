# Backlog viejo — 4 items cerrados/actualizados (2026-08-27)

Rama `fix/backlog-viejo`, sin commitear. Cuatro tareas puntuales de backlog acumulado. Resumen del estado real encontrado en cada una.

---

## 1. Diagnóstico de `scoring:config:acciones` — no se tocó

Consulta directa contra Redis (Upstash, key `scoring:config:acciones`):

```json
{"bajo": "alertar", "medio": "alertar", "alto": "terminar_procesos", "critico": "terminar_y_denegar"}
```

**Idéntico al default** definido en `api/app/scoring/config_store.py:95-100` (`ACCIONES_DEFAULT`). Un matiz: la key **existe** en Redis (no es ausencia de override cayendo al default en memoria) — en algún momento se hizo un `PUT /config/acciones` con exactamente estos valores, o el bootstrap la sembró así. Sin impacto práctico: el sistema se comporta igual que si no hubiera override.

**No se modificó nada** — queda documentado para que el autor decida si le importa la distinción "key explícita vs. default implícito", o si lo deja así.

## 2. Credenciales reales redactadas en `docs/general/auditoria_codigo_pre50.md`

**No era `api/.env.example`** — ese archivo ya estaba limpio (placeholders) desde hace rato. El leak real estaba en el doc de auditoría que citaba el diff textual con los valores de verdad. Redactado (confirmado con `grep`, 0 ocurrencias restantes en el archivo):

- Bloque diff (líneas ~44-61): `SMTP_USER`/`SMTP_FROM` (email de terceros), `SMTP_PASSWORD` (App Password Gmail), `GEMINI_API_KEY` → reemplazados por placeholders (mismo estilo que `api/.env.example`) o `[REDACTED - ver este doc]`.
- Tabla (líneas 25-28): los dos emails de terceros que estaban sin truncar → truncados (`ss…ky@gmail.com`), igual que ya estaban `SMTP_PASSWORD`/`GEMINI_API_KEY` en esa misma tabla.

**No se tocó** `fedemunta@gmail.com` en ningún doc — es el email del propio autor, usado a propósito como destinatario de notificaciones en toda la documentación de demo, no una credencial filtrada. Confirmado con el autor antes de arrancar.

**Hallazgo adicional, no pedido pero relevante**: `api/.env` (el real, no el example) todavía tiene `SMTP_PASSWORD=TU_APP_PASSWORD_DE_GMAIL` — **la misma App Password que estaba filtrada en el doc viejo, todavía en uso hoy**. El `GEMINI_API_KEY` sí parece haber sido rotado en algún momento (el valor en `.env` no coincide con el que estaba filtrado). Recomendación sin cambios respecto al diagnóstico original: rotar la App Password de Gmail — sigue siendo la misma que anduvo dando vueltas en texto plano.

**Pendiente separado, no resuelto acá**: la App Password vieja y la Gemini key vieja siguen visibles en commits pasados de `api/.env.example` (historial de git). Reescribir esa historia (`filter-branch`/BFG) es una operación destructiva con force-push — decisión aparte que el autor tiene que tomar explícitamente. Alternativa más simple: rotar ambas credenciales del lado real de Google (las invalida para cualquiera que las encuentre en el historial), independientemente de si se limpia el historial o no.

## 3. `historial_scores` — el problema ya no existe hoy

Estado documentado en sesiones previas: tabla en 0 filas pese a una secuencia (`historial_scores_id_seq`) que ya había pasado por >10k inserts. Causa del vaciado de 2026-08-10 había quedado como "hallazgo abierto" (nada en el código del repo puede vaciar la tabla completa — confirmado por auditoría previa, `docs/general/prueba_historial_scores.md:167-182`). Ningún doc después de 2026-08-11/25 había vuelto a chequear el row count en vivo.

**Chequeo en vivo hoy**:

```sql
SELECT COUNT(*) FROM historial_scores;   -- 1929
SELECT last_value, is_called FROM historial_scores_id_seq;  -- (26867, true)
```

**La tabla tiene 1929 filas.** El problema descripto (0 filas) **ya no está presente** — el `write_closed_day` (upsert on `(uid, fecha)` al cerrar día calendario) viene funcionando desde entonces. La causa puntual del vaciado de 2026-08-10 sigue sin identificarse (no se investigó de nuevo acá, no hace falta si el síntoma ya no está), pero no es un problema activo hoy.

De referencia, `eventos_crudos` (RF-19, tabla separada) tiene 30 filas — consistente con lo último documentado, sin drift.

## 4. Referencia vieja de `notif_cooldown` — colapsada en `docs/api/arquitectura_api.md`

Los dos puntos que tenían el patrón "texto viejo + párrafo 'Corrección (auditoría pre-50%...)' pegado después" se reescribieron en un párrafo único y directo, sin el relato de "esto describía el mecanismo anterior":

- **§3.1, paso 17**: ahora dice directo que el gate es `get_notif_niveles().get(nivel_sugerido, False)` (por nivel, independiente de `accion_id`, configurable vía `PUT /config/notificaciones`), antes de entrar al detalle del cooldown/SMTP que ya estaba bien.
- **§3.6**: mismo colapso — un párrafo que dice que el PUT setea tanto `emails_admin` como `notif_niveles` (el gate real), sin el aparte de corrección.

Nada del contenido técnico cambió — solo se eliminó la duplicación texto-viejo/corrección-parche.

---

## Verificación

- `grep` de los 3 valores reales (`ssantiagomociulsky`, `TU_APP_PASSWORD_DE_GMAIL`, `AQ.Ab8RN6Kv...`) sobre `docs/general/auditoria_codigo_pre50.md`: 0 ocurrencias.
- `git diff --stat` toca solo: `docs/general/auditoria_codigo_pre50.md`, `docs/api/arquitectura_api.md`, `docs/general/backlog_viejo_20260827.md` (nuevo). Nada en `agent/`, `api/app/`, `frontend/`.
- No se commiteó nada — queda para que el autor revise el diff.
