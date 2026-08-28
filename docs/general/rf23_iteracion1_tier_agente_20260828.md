# RF 2.3 — Iteración 1: tier `require_agent_key` para POST /eventos

**Fecha**: 2026-08-28
**Rama**: `feature/auth-tier-agente` (desde `analysis/auth-por-agente`), sin commit — a cargo del autor.
**Basado en**: `docs/general/diagnostico_auth_por_agente_20260828.md` (esquema actual, mapa de endpoints, opciones de storage) y `docs/general/diagnostico_auth_por_agente_parte2_20260828.md` (identidad de agente, impacto en el buffer de resiliencia, costo de migración de scripts, recomendación de alcance).

## Cambios exactos

### `api/app/scoring/auth.py`
- Docstring del módulo (líneas 1-16 originales): pasó de "dos tiers" a tres, documentando `SCORING_AGENT_KEY` como tier agente y aclarando explícitamente que `SCORING_ADMIN_KEY` es superset de los otros dos.
- Nueva `agent_key_configurada() -> bool`, mismo shape que `admin_key_configurada()`.
- Nueva `require_agent_key(x_api_key)`: mismo patrón exacto que `require_admin_key`/`require_api_key` — `hmac.compare_digest`, fail-open si `SCORING_STRICT_AUTH != "1"` y ninguna key del tier está configurada, 503 si `SCORING_STRICT_AUTH=1` y falta configuración. Acepta `SCORING_AGENT_KEY` **o** `SCORING_ADMIN_KEY` (admin como superset, mismo criterio que `require_api_key` ya usa con la key de dashboard). Mismatch → 401 (mismo código que `require_api_key`; `require_admin_key` usa 403 — se preservó la convención existente de cada función, no se unificó).

### `api/app/scoring/routes.py`
- Import: se agregó `require_agent_key` junto a `require_admin_key`/`require_api_key` (línea 11).
- `POST /eventos` (línea 125): `Depends(require_admin_key)` → `Depends(require_agent_key)`.
- **Confirmado por grep del archivo completo tras el cambio**: ningún otro endpoint quedó afectado. El resto de `require_admin_key` sigue intacto — `confirmar-accion` (202), `POST /usuarios/{uid}/reset` (223), `DELETE /usuarios/{uid}` (230), los seis `PUT /config/*` (umbrales 323, acciones 337, reentrenamiento 355, eventos 439, aprendizaje 456, notificaciones 473), `POST /config/reentrenamiento-log` (377) y `POST /config/auditoria` (483).

### `api/app/scoring/main.py` (no estaba en la lista original de archivos, extensión mínima justificada)
`_avisar_modos_degradados()` anunciaba "Sin SCORING_ADMIN_KEY: POST /eventos, POST /usuarios/{uid}/reset y DELETE /usuarios/{uid} quedan sin autenticacion" — con el cambio, ese enunciado quedaba impreciso (si `SCORING_AGENT_KEY` está configurada pero `SCORING_ADMIN_KEY` no, `/eventos` sigue autenticado). Se separó en dos warnings: uno para reset/delete (gobernado solo por `admin_key_configurada()`), otro específico para `/eventos` (gobernado por `agent_key_configurada() or admin_key_configurada()`, solo se dispara si ninguna de las dos está seteada). Cambio de texto de log únicamente, sin tocar lógica de negocio.

## `agent/config.py` — confirmación, sin cambios

Confirmado por lectura completa del archivo: `AgentConfig.api_key` (línea 138) ya lee `os.getenv("SCORING_AGENT_KEY") or os.getenv("SCORING_ADMIN_KEY")` — exactamente el mismo criterio admin-superset que `require_agent_key` implementa del lado API. No requirió ningún cambio; el gap que existía era puramente del lado API (la env var nunca se reconocía en `auth.py`), ya cerrado.

## `scripts/ensayo_concurrencia_redis.py`

Línea 24: `ADMIN_KEY = os.getenv("SCORING_ADMIN_KEY", "ASD")` → sin fallback. Ahora:
```python
ADMIN_KEY = os.getenv("SCORING_ADMIN_KEY")
if not ADMIN_KEY:
    sys.exit("SCORING_ADMIN_KEY no esta seteada — este script necesita la key de admin real, no hay fallback.")
```
Se agregó `import sys`. Resto del script (nombre de variable, headers, flujo de reset/disparo/score) intacto — el hallazgo era puntual a esa línea (señalado en el diagnóstico parte 2, sección 3, como el único hallazgo de riesgo real entre todos los scripts que usan las keys).

## Validación

Entorno sin Redis real disponible — se usó `SCORING_FAKE_REDIS=1` (mismo mecanismo que `run_regression_test.py`) con `fastapi.testclient.TestClient` in-process, `SCORING_AGENT_KEY`/`SCORING_ADMIN_KEY`/`SCORING_API_KEY` seteadas a valores distintos entre sí.

| Caso | Resultado | Esperado | OK |
|---|---|---|---|
| `POST /eventos` con `SCORING_AGENT_KEY` | 200 | 200 | ✅ |
| `POST /eventos` con `SCORING_ADMIN_KEY` (superset) | 200 | 200 | ✅ |
| `POST /eventos` con `SCORING_API_KEY` (tier dashboard) | 401 | 401 (no se amplió privilegio del tier dashboard) | ✅ |
| `PUT /config/umbrales` con `SCORING_AGENT_KEY` | 403 | 403 (el tier nuevo no se filtra hacia arriba) | ✅ |
| `ensayo_concurrencia_redis.py` sin `SCORING_ADMIN_KEY` | `sys.exit` con mensaje claro, exit code 1, sin request enviado | ídem | ✅ |
| Fail-open de `require_agent_key` sin ninguna key configurada, `SCORING_STRICT_AUTH` sin setear | pasa sin excepción | ídem (mismo mecanismo que `require_admin_key`/`require_api_key`, ya validado) | ✅ |
| `require_agent_key` sin keys + `SCORING_STRICT_AUTH=1` | `HTTPException(503, "...definir SCORING_AGENT_KEY o SCORING_ADMIN_KEY")` | 503 | ✅ |
| `run_regression_test.py` con keys vacías (replay offline vs. online) | **no ejecutado** — ver hallazgo abajo | — | ⚠️ |

### Hallazgo no previsto: `run_regression_test.py` no corrió en este entorno

Al ejecutarlo (`SCORING_API_KEY= SCORING_ADMIN_KEY= python scripts/run_regression_test.py`) falló con `FileNotFoundError: reports/score_hibrido/ejemplos_decaimiento.csv` — el propio docstring del script exige haber corrido antes `scripts/export_train_references.py` y `scripts/extract_user_events.py`, y esos artefactos no están presentes en este checkout. **Esto es un gap de estado del entorno preexistente, no causado por este cambio** — no se intentó regenerar esos artefactos (fuera de alcance de esta sesión, y `export_train_references.py`/`extract_user_events.py` no fueron tocados).

En su lugar se verificó el mecanismo de fail-open directamente contra `require_agent_key` (llamada in-process con las mismas env vars que usaría el harness, ver tabla arriba, filas 6-7): confirma que `require_agent_key` reutiliza exactamente `_configured()`/`strict_auth_enabled()`, el mismo helper que ya usan `require_admin_key`/`require_api_key` — no hay lógica nueva que pueda divergir del comportamiento fail-open ya validado por ese test. Queda pendiente correr `run_regression_test.py` de punta a punta una vez regenerados los artefactos de referencia, pero no hay razón para esperar que el cambio de tier lo afecte: el replay corre con las tres keys vacías, y las tres funciones de auth comparten el mismo camino fail-open.

### Otros hallazgos

- `POST /usuarios/{uid}/confirmar-accion` (routes.py:202) también lo llama el agente en la práctica (confirma ejecución de una mitigación decidida por la API), pero quedó deliberadamente fuera de esta iteración — el alcance decidido con el autor fue explícitamente solo `POST /eventos`. Sigue exigiendo `SCORING_ADMIN_KEY` completa. Candidato natural para revisar en la iteración 2 junto con la key-por-agente real.
- El texto de advertencia de arranque en `main.py` quedó desactualizado por este cambio (ver arriba) y se corrigió como parte de la misma sesión, aunque no estaba en la lista original de archivos — se documenta acá para que quede explícito que fue una extensión de alcance mínima, no un descuido.
- No se tocó `agent/api_client.py`/`agent/event_buffer.py` (clasificación 401/403 vs. 5xx) ni el storage/identidad de agente — confirmado explícitamente fuera de alcance, ver diagnóstico parte 2, iteración 2.

## Resumen

Los 3 archivos originalmente listados (`auth.py`, `routes.py`, `ensayo_concurrencia_redis.py`) más `main.py` (extensión mínima) y `CLAUDE.md` quedaron modificados. `agent/config.py` confirmado sin cambios necesarios. Todos los casos de validación de auth (7/7) pasaron con el resultado exacto esperado; el replay de regresión completo no pudo ejecutarse por un artefacto de datos faltante preexistente en este checkout, no relacionado con el cambio, y se sustituyó por una verificación directa del mismo mecanismo de fail-open ya compartido con las funciones existentes. Sin commit, sin push.
