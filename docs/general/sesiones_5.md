# Sesiones transversales — serie 5

## 1. Re-verificación CU-01/CU-02 para la entrega del 50% (2026-08-06)

Sesión read-only, cero cambios de código. Objetivo: confirmar contra el código de **hoy** (no
contra auditorías previas) que CU-01 tiene flujo completo (RF-01 a RF-11) y revisar RF-14 a
RF-16 de CU-02, con foco especial en RF-03/RNF-05 (tolerancia a fallo de red) y RF-09
(persistencia por evento). RNF-03/RNF-04 y todo aspecto de autenticación quedaron
explícitamente fuera de alcance, a pedido del autor — no evaluados.

Metodología: 4 exploraciones read-only independientes en paralelo sobre `agent/collectors.py`,
`agent/api_client.py`, `agent/main.py`, `api/app/scoring/routes.py`, `api/app/scoring/
config_store.py`, `api/app/scoring/hybrid_service.py` y `api/app/scoring/history_store.py`.

### Resultado: sin drift respecto a la auditoría de `sesiones_1.md` §3

Los cuatro puntos investigados coinciden exactamente, evidencia archivo:línea incluida, con lo
ya documentado en `docs/general/sesiones_1.md` §3 (auditoría 2026-08-03, actualizada
2026-08-04). No se encontró ninguna regresión ni ningún hallazgo nuevo en estos puntos:

- **RF-01 (`isLocalIP`)** — sigue **Implementado**. `detect_real_is_local_ip()`
  (`agent/collectors.py:464-485`) calcula por rangos RFC1918 reales sobre
  `psutil.net_if_addrs()`, con fallback a `True` si no puede enumerar interfaces. Override de
  demo vía `islocalip_override.txt` (`agent/collectors.py:488-525`, path en
  `agent/config.py:46`), consumido por `scripts/demo_exfil.py --vpn` (línea 90-94). Mismo
  mecanismo que documentó `docs/agente/hallazgos_agente_1.md` §2 al momento del fix original.
- **RF-03 / RNF-05** — sigue **Implementado**. `agent/main.py:158-162` captura
  `requests.RequestException` alrededor de `client.post_event()`, loguea con `logger.error` y
  hace `return` sin cortar el loop principal (`run()`, `agent/main.py:201-215`). Mismo patrón
  para la confirmación de RF-11 (`agent/main.py:148-151`). Caveat ya conocido, no nuevo: sin
  retry/backoff/cola, un evento caído durante un outage se pierde en vez de reintentarse — fuera
  de alcance explícito según el docstring del módulo (`agent/main.py:20-21`).
- **RF-09** — sigue **Parcial**. Redis (`scoring:{uid}`) guarda solo el snapshot más reciente,
  pisado en cada evento (`redis_state.py` `update_state`, 222-248). Postgres
  (`historial_scores`, vía `write_closed_day()`, `history_store.py:42-77`) solo persiste al
  cierre de día, una fila por `(uid, fecha)`, **sin `accion_id`** (confirmado ausente en
  `HistorialScoreItem`, `schemas.py:63-69`). No existe registro individual por evento
  (timestamp + score + `accion_id`) en ningún lado — ni "vivo" ni histórico.
- **RF-14/15/16** — los tres siguen **Implementado**. Endpoints dedicados
  (`api/app/scoring/routes.py:181-217`); validación de negocio real más allá del tipado de
  Pydantic en `api/app/scoring/config_store.py`: umbrales sin solapamiento/gaps y `critico`
  ≥100 (`_validate_umbrales`, 44-58), `accion_id` contra whitelist `ACCIONES_VALIDAS` (62,
  81-88), `periodo_dias` acotado 1-365 (29-30, 103-108) — cada `set_*` llama a su validador
  antes de escribir a Redis, rechazo vía `ValueError` → HTTP 400. RF-16: `hybrid_service.py:
  137,143` relee config de Redis en cada `process_event`, sin caché de arranque.

**Decisión sobre RF-09**: se deja documentado como limitación conocida, sin aplicar fix en esta
sesión — decisión explícita del autor. Implementar un registro por evento chocaría con el
invariante ya escrito en `CLAUDE.md` ("Postgres es un mirror de solo agregados diarios: nunca
se relee para decidir el score en vivo") y requiere una decisión de arquitectura aparte, no un
fix quirúrgico.

## 2. CU-02 — alcance sin dimensión "rol", decisión formal para el hito del 50%

`docs/general/sesiones_1.md` §3 ya venía marcando RF-12/RF-13 como **Parcial**, con la nota "la
dimensión rol mencionada en RF-12/RF-13 no existe en ningún punto del sistema". Esta sección
deja constancia explícita, para el evaluador, de que ese recorte es una **decisión de alcance
consciente para la entrega del 50%**, no un bug no detectado ni una omisión accidental.

Motivo (dado por el autor): el agente nunca reportó rol real — `agent/collectors.py:380` envía
`"role": None` de forma incondicional, confirmado hoy sin cambios. Agregar la dimensión rol de
forma genuina implicaría una feature nueva completa, no un fix chico: captura del dato en el
agente, persistencia en Redis/Postgres, un motor de política extendido (`score + rol → acción`
en vez de `score → acción`), y filtro por rol/departamento/criticidad en el dashboard. Ninguna
de esas cuatro piezas existe hoy en ningún subsistema.

**CU-02 se entrega para el hito del 50% con alcance `score → acción`**, sin la dimensión rol.
No se tocó código relacionado a rol en esta sesión.

## 3. Checklist de cierre — estado confirmado hoy (2026-08-06)

CU-01:

| RF | Estado | Nota |
|---|---|---|
| RF-01 | Implementado | Re-confirmado, sin cambios |
| RF-02 | Parcial | No re-verificado en esta sesión (fuera del foco pedido) — ver `sesiones_1.md` §3 |
| RF-03 | Implementado | Re-confirmado, sin cambios |
| RF-04–08 | Implementado | No re-tocado esta sesión — ver `sesiones_1.md` §3 |
| RF-09 | Parcial | Re-confirmado; gap real, documentado, sin fix por decisión del autor |
| RF-10 | Implementado | No re-tocado esta sesión — ver `sesiones_1.md` §3 |
| RF-11 | Implementado | No re-tocado esta sesión — ver `sesiones_1.md` §3 |

CU-02:

| RF | Estado | Nota |
|---|---|---|
| RF-12 | Parcial | Alcance deliberado, sin dimensión rol — ver §2 |
| RF-13 | Parcial | Alcance deliberado, sin dimensión rol — ver §2 |
| RF-14 | Implementado | Re-confirmado, sin cambios |
| RF-15 | Implementado | Re-confirmado, sin cambios |
| RF-16 | Implementado | Re-confirmado, sin cambios |

RNF-03/RNF-04: excluidos de esta sesión a pedido explícito del autor, no evaluados.
