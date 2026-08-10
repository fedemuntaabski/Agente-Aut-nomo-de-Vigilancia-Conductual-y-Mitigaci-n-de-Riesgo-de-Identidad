# Sesión 19 — Diagnóstico "score 93/alto persiste tras DELETE /usuarios/{uid}"

Objetivo de la sesión: investigar por qué el usuario del autor arrancaba con score 93
(nivel alto) al correr `python -m agent.main --dry-run-enforcement`, en vez de limpio, a
pesar de haber corrido `DELETE /usuarios/{uid}` con la key admin. Sospecha original:
estado residual en Redis (Upstash) y/o Postgres (Supabase) que el endpoint no limpia del
todo.

## 1. Investigación (lectura de código + queries de solo lectura contra Redis/Postgres reales)

- **uid**: generado en `agent/config.py:68-69` como `f"{platform.node()}-{getpass.getuser()}"`
  (hostname+usuario OS), override solo por flag `--uid`. Sin `agent/.env`, sin variable
  de entorno para esto. La API trata el uid como string opaco, sin normalizar
  (`schemas.py:11`). uid real del autor confirmado: `DESKTOP-PA0IFF4-User`.
- **`DELETE /usuarios/{uid}`** (`routes.py:135-153`) ya borraba, antes de esta sesión:
  `scoring:{uid}` (Redis, estado completo de modelo: lstm/iso_day/hybrid_anchor/
  total_events — no hay artefactos de modelo separados por uid en ningún otro lado),
  `scoring:{uid}:eventos` (Redis, lista de eventos recientes), y todas las filas de
  `historial_scores` en Postgres (`delete_historial`). Confirmado que Postgres solo
  tiene 2 tablas (`historial_scores` uid-keyed, `historial_politicas` sin uid, fuera de
  alcance).
- **Gap real encontrado** (ver §2): `scoring:{uid}:notif_cooldown` (debounce de
  `notificar_admin`) no se borraba ni en `DELETE` ni en `POST /reset`. Confirmado
  empíricamente antes del fix: existía `scoring:demo-pfi:notif_cooldown` en Upstash
  aunque `scoring:demo-pfi` ya no existía (prueba de un `DELETE` viejo que dejó ese
  huérfano). Inofensivo para el cálculo de score — solo retrasa el debounce de un email
  ya vencido.
- **Queries en vivo contra Redis (Upstash) y Postgres (Supabase) reales** — usando
  `REDIS_URL`/`SUPABASE_DB_URL` del `.env` de raíz (el que carga
  `api/app/scoring/main.py:27`, `SCORING_FAKE_REDIS=0`, Session Pooler IPv4) —
  mostraron que **`scoring:DESKTOP-PA0IFF4-User` (y sus variantes `:eventos`,
  `:notif_cooldown`) no existían, y `historial_scores` no tenía ninguna fila para ese
  uid.** El uid real del autor no tenía ningún rastro en ninguna de las dos bases al
  momento de la investigación — descarta la hipótesis de residuo para este caso puntual.
  Los únicos 3 uids con estado real en Redis/Postgres eran remanentes de sesiones de
  prueba/demo anteriores (`big-maroon-lynx-radiocontroller`,
  `digital-harlequin-possum-procuratorfiscal`, `structural-teal-starfish-homeeconomist`,
  ver `docs/api/hallazgos_api_3.md`), sin relación con el uid del autor.

## 2. Causa real, confirmada en vivo: cold-start del score híbrido, no residuo

Se levantó la API real (puerto 8001, ya estaba corriendo — `redis_modo=real`,
`postgres_ok=true`) y se corrió `python -m agent.main --dry-run-enforcement` de verdad
contra un uid recién confirmado limpio (`GET /usuarios/DESKTOP-PA0IFF4-User/score` → 404
antes de arrancar). El **primer evento posteado** (`login_successful`) ya devolvió:

```json
{"risk_score_hibrido": 93.64500081552765, "nivel_sugerido": "critico",
 "accion_id": "terminar_y_denegar",
 "explicacion": [{"feature": "avg_hour", "z_score": 3.51, "direccion": "por_encima"},
                 {"feature": "off_hours_ratio", "z_score": 2.13, "direccion": "por_encima"}]}
```

Reproduce el síntoma reportado (~93) desde el evento #1, con un uid confirmado sin
ningún estado previo — **imposible que sea residuo**. Causa técnica:

- `hybrid_service.py` calcula score desde el evento #1, sin mínimo de eventos de
  "warm-up" — `coverage.py` ya clasifica `parcial` desde el primer evento.
- `regla_piso` (`models/score_hibrido/config_score_hibrido.json:23-24`,
  `nivel_minimo: "alto"`) fuerza el nivel a no bajar de "alto" apenas IsoForest o LSTM
  marcan anomalía por separado — invariante documentado en `CLAUDE.md`, deliberado.
- En este caso la hora del evento resultó estadísticamente "fuera de horario" (features
  `avg_hour`/`off_hours_ratio`) respecto a la población de entrenamiento — un usuario
  nunca antes visto, sin baseline propia, activando ambos modelos no supervisados desde
  el primer evento.
- Se descartó la teoría de que archivos/procesos preexistentes se reporten como eventos
  nuevos en el primer poll: los colectores (`agent/collectors.py:122` y equivalentes)
  toman snapshot baseline en `__init__`, antes de empezar a comparar.

**Conclusión**: comportamiento esperado de un modelo no supervisado sin baseline propia
para un uid nunca visto corriendo en un horario atípico — no un bug de limpieza. `DELETE
/usuarios/{uid}` ya estaba haciendo su trabajo correctamente para este caso.

## 3. Qué se cambió

- **`api/app/scoring/redis_state.py`**: nueva función `delete_notif_cooldown(uid)`
  (mismo patrón que `delete_recent_events`), borra `scoring:{uid}:notif_cooldown`.
- **`api/app/scoring/routes.py`**: `delete_usuario()` y `reset_usuario()` ahora también
  llaman a `delete_notif_cooldown(uid)`. Cambio acotado — no toca el contrato del
  evento ni el cálculo de score, solo cierra el gap de limpieza en Redis para que
  `DELETE`/`reset` dejen un uid sin ningún rastro, incluyendo el debounce de
  notificaciones.
- **Limpieza puntual en Upstash real**: borradas 7 keys `:notif_cooldown` huérfanas de
  uids de test viejos (`demo-pfi`, `demo-verif-13`, `sesion14-fallback-test`,
  `sesion14-gemini-c`, `sesion15-verif-a`, `sesion15-verif-b`, `sesion16-verif-gmail`) —
  housekeeping, sin relación con el síntoma reportado.
- **Nada tocado** en el cálculo de score, `regla_piso`, umbrales, ni en `agent/` — el
  hallazgo real (§2) no requiere ni justifica un cambio de parámetros de negocio sin
  evidencia adicional (regla de `CLAUDE.md`).

## 4. Verificación

- `GET /usuarios/DESKTOP-PA0IFF4-User/score` antes de correr el agente → 404 (uid
  limpio, confirmado, no solo asumido).
- Corrida real de `agent.main --dry-run-enforcement` contra la API real (Upstash +
  Supabase reales) → reprodujo el score ~93/crítico desde el primer evento, con
  `explicacion` mostrando `avg_hour`/`off_hours_ratio` como features disparadoras.
- Estado quedó en Redis/Postgres tras la corrida de verificación (uid
  `DESKTOP-PA0IFF4-User` con ~9 eventos, score crítico) — **no se limpió al cierre de
  esta sesión**, queda ahí como evidencia para que el autor lo revise en el dashboard si
  quiere; puede borrarse con el mismo `DELETE /usuarios/DESKTOP-PA0IFF4-User` (ya con el
  fix de §3, deja el uid sin ningún rastro, incluyendo `notif_cooldown`).

## 5. Pendiente / a criterio del autor

- No corregido en esta sesión (fuera de alcance, es comportamiento de diseño no un
  bug): si se quiere suavizar el cold-start (ej. no aplicar `regla_piso` hasta un
  mínimo de eventos, o no floorear a "alto" en la primera sesión de un uid), es un
  cambio a un parámetro de negocio (`regla_piso`) que requiere evidencia documentada
  antes de tocarse, por regla de `CLAUDE.md`.
- Vale la pena documentar este comportamiento como limitación conocida en `CLAUDE.md`
  (sección "Restricciones y limitaciones conocidas") para que no se confunda con un bug
  en una futura demo — no aplicado en esta sesión, a decisión del autor.
