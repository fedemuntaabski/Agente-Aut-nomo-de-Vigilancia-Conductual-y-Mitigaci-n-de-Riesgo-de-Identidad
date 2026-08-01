# Índice de `docs/`

Este archivo ordena todo lo que hay en `docs/` por qué tan vigente está cada documento, para
que quede claro qué leer para entender el estado actual del sistema y qué es solo registro
histórico. Fuente de verdad de invariantes y convenciones del proyecto: `CLAUDE.md` (raíz del
repo), no este índice.

## 1. Arquitectura vigente — `docs/arquitectura/`

Relevamientos del código tal como está hoy, mantenidos, con citas `archivo:línea`. Es lo que
hay que leer para entender un subsistema actual.

| Documento | Subsistema |
|---|---|
| [arquitectura/arquitectura_agent.md](arquitectura/arquitectura_agent.md) | `agent/` — PEP, colectores, enforcement |
| [arquitectura/arquitectura_api.md](arquitectura/arquitectura_api.md) | `api/` — PDP, scoring híbrido, endpoints, Redis/Postgres |
| [arquitectura/arquitectura_frontend.md](arquitectura/arquitectura_frontend.md) | `frontend/` — dashboard, config editor |
| [arquitectura/arquitectura_scripts.md](arquitectura/arquitectura_scripts.md) | `scripts/` — pipeline offline, demo, regresión |
| [arquitectura/arquitectura_data.md](arquitectura/arquitectura_data.md) | `data/` — datasets crudos/derivados (nuevo) |
| [arquitectura/arquitectura_models.md](arquitectura/arquitectura_models.md) | `models/` + `scripts/models/` — artefactos de modelo (nuevo) |

## 2. Changelogs históricos — `docs/arquitectura/`

Registro de qué se hizo en una ronda de trabajo puntual, por qué y cómo se verificó. **No se
actualizan para reflejar refactors posteriores** — son historia, no estado actual. Para el
estado actual siempre preferir la tabla de arriba.

| Documento | Qué registra |
|---|---|
| [arquitectura/ronda1_agente_cambios.md](arquitectura/ronda1_agente_cambios.md) | Ronda 1 de `agent/`: delegación de `accion_id` a la API, `NetworkCollector`, `watch_dirs` configurables, logging rotado |
| [arquitectura/ronda2_agente_cambios.md](arquitectura/ronda2_agente_cambios.md) | Ronda 2 de `agent/`: mapeo `nivel`→`accion_id` hot-configurable, mejoras de `NetworkCollector`, `AppAccessCollector` de exfiltración. Tiene una nota de corrección al inicio — una ruta de artefactos que documenta quedó superada, ver `arquitectura_models.md` |

## 3. Logs de sesión — `docs/`

Registro de una sesión de trabajo concreta sobre un hallazgo puntual. Útiles para entender
*por qué* el código quedó como quedó, no para entender el estado actual (para eso, la sección
1). Tres de estos forman una secuencia sobre el mismo tema y **el último revierte a los dos
anteriores** — no son contradictorios entre sí, son pasos de una misma decisión:

| Documento | Qué registra |
|---|---|
| [RESOLUCION_BLOQUEANTES.md](RESOLUCION_BLOQUEANTES.md) | Resolución de los 5 hallazgos bloqueantes de `DEMO.md` (incluye el bug de `.gitignore` que borraba silenciosamente `frontend/src/lib/`) |
| [frontend_key_auditoria_alertas.md](frontend_key_auditoria_alertas.md) | Frontend: sacar la API key del bundle de Vite, auditoría client-side de config, vista de alertas |
| [xai_y_reentrenamiento.md](xai_y_reentrenamiento.md) | Explicabilidad (top-3 features por z-score) y periodicidad de reentrenamiento hot-configurable (sin scheduler real) — vigente, describe una feature que sigue como está |
| [login_admin_tier_fix.md](login_admin_tier_fix.md) | **1/3.** Los 3 `PUT /config/*` pasan de tier dashboard a tier admin; se agrega `POST /auth/login` |
| [verificacion_login_y_fix_403_readonly.md](verificacion_login_y_fix_403_readonly.md) | **2/3.** Verificación end-to-end del login + fix de 401 vs 403 en modo solo-lectura para el tier operador |
| [umbrales_login_gate_reversion.md](umbrales_login_gate_reversion.md) | **3/3, revierte 1 y 2.** El login en `/umbrales` se desconecta por decisión del autor (fricción de entorno, no bug de lógica); `/umbrales` vuelve a comportarse sin gate, editable directo. **Este es el estado vigente de `/umbrales` hoy** — `login_admin_tier_fix.md` y `verificacion_login_y_fix_403_readonly.md` documentan un estado intermedio ya revertido |

## 4. Cómo leer esto si sos nuevo en el repo

1. Empezar por `CLAUDE.md` (raíz) — invariantes, glosario, qué no tocar.
2. Leer la sección 1 de este índice para el subsistema que te toque.
3. Si algo en el código no coincide con la sección 1, buscar en la sección 3 si hay un log de
   sesión más reciente que explique el cambio; si no, el código manda (ver "Discrepancias
   conocidas" en `CLAUDE.md`).
4. La sección 2 solo importa si necesitás entender *por qué* se tomó una decisión de diseño
   del agente, no para saber el estado actual.
