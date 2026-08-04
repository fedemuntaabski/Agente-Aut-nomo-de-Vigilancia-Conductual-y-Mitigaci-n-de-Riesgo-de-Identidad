# Índice de `docs/`

Este archivo ordena todo lo que hay en `docs/` por qué tan vigente está cada documento, para
que quede claro qué leer para entender el estado actual del sistema y qué es solo registro
histórico. Fuente de verdad de invariantes y convenciones del proyecto: `CLAUDE.md` (raíz del
repo), no este índice.

## 1. Arquitectura vigente — `docs/<subsistema>/`

Relevamientos del código tal como está hoy, mantenidos, con citas `archivo:línea`. Es lo que
hay que leer para entender un subsistema actual. Cada subsistema tiene su propia carpeta bajo
`docs/`.

| Documento | Subsistema |
|---|---|
| [agente/arquitectura_agent.md](agente/arquitectura_agent.md) | `agent/` — PEP, colectores, enforcement |
| [agente/review_funcionamiento_agente.md](agente/review_funcionamiento_agente.md) | Auditoría independiente línea-por-línea de `agent/*.py`, mismo nivel de vigencia que la de arriba |
| [api/arquitectura_api.md](api/arquitectura_api.md) | `api/` — PDP, scoring híbrido, endpoints, Redis/Postgres |
| [api/review_funcionamiento_api.md](api/review_funcionamiento_api.md) | Auditoría independiente de `api/`, mismo nivel de vigencia que la de arriba |
| [api/dependencias_upstash_supabase.md](api/dependencias_upstash_supabase.md) | Estado real de Redis (fake vs. Upstash) y Postgres/Supabase (conectividad, degradación), verificado con conexión real el 2026-08-04 |
| [frontend/arquitectura_frontend.md](frontend/arquitectura_frontend.md) | `frontend/` — dashboard, config editor |
| [frontend/review_funcionamiento_frontend.md](frontend/review_funcionamiento_frontend.md) | Auditoría independiente de `frontend/`, mismo nivel de vigencia que la de arriba |
| [scripts/arquitectura_scripts.md](scripts/arquitectura_scripts.md) | `scripts/` — pipeline offline, demo, regresión |
| [data/arquitectura_data.md](data/arquitectura_data.md) | `data/` — datasets crudos/derivados |
| [models/arquitectura_models.md](models/arquitectura_models.md) | `models/` + `scripts/models/` — artefactos de modelo |
| [data/diagnostico_pipeline_datos.md](data/diagnostico_pipeline_datos.md) | Diagnóstico cross-cutting de staleness entre `data/`, `scripts/models/` y `models/score_hibrido/` |

## 2. Changelogs históricos — `docs/agente/`

Registro de qué se hizo en una ronda de trabajo puntual, por qué y cómo se verificó. **No se
actualizan para reflejar refactors posteriores** — son historia, no estado actual. Para el
estado actual siempre preferir la tabla de arriba.

| Documento | Qué registra |
|---|---|
| [agente/ronda1_agente_cambios.md](agente/ronda1_agente_cambios.md) | Ronda 1 de `agent/`: delegación de `accion_id` a la API, `NetworkCollector`, `watch_dirs` configurables, logging rotado |
| [agente/ronda2_agente_cambios.md](agente/ronda2_agente_cambios.md) | Ronda 2 de `agent/`: mapeo `nivel`→`accion_id` hot-configurable, mejoras de `NetworkCollector`, `AppAccessCollector` de exfiltración. Tiene una nota de corrección al inicio — una ruta de artefactos que documenta quedó superada, ver `arquitectura_models.md` |

## 3. Logs de sesión — agrupados por subsistema y por `docs/general/` si son cross-cutting

Registro de una sesión de trabajo concreta sobre un hallazgo puntual. Útiles para entender
*por qué* el código quedó como quedó, no para entender el estado actual (para eso, la sección
1). `docs/general/` es para sesiones que tocan más de un subsistema a la vez (agente+API,
API+frontend+agente) y no encajan en una sola carpeta; si una sesión toca un solo subsistema
de forma predominante, vive en la carpeta de ese subsistema aunque roce otro de paso.

Cuatro de estos forman una secuencia cronológica sobre el mismo hilo de trabajo (ensayo E2E →
rate-limit → housekeeping → RF-11), cada uno continuación del anterior — no son contradictorios
entre sí. Por separado, otros tres forman una secuencia sobre login/gate en `/umbrales` donde
**el último revierte a los dos anteriores**.

| Documento | Qué registra |
|---|---|
| [general/RESOLUCION_BLOQUEANTES.md](general/RESOLUCION_BLOQUEANTES.md) | Resolución de los 5 hallazgos bloqueantes de `DEMO.md` (incluye el bug de `.gitignore` que borraba silenciosamente `frontend/src/lib/`) |
| [general/ensayo_e2e_20260803.md](general/ensayo_e2e_20260803.md) | **1/4.** Ensayo E2E del flujo agent/(PEP) contra api/(PDP) real en Windows, `SCORING_FAKE_REDIS=1`. Encontró no-determinismo severo entre corridas idénticas de `demo_exfil.py` |
| [general/ensayo_ratelimit_20260803.md](general/ensayo_ratelimit_20260803.md) | **2/4.** Investiga el no-determinismo de 1/4: el tope de eventos/minuto del `Debouncer` descartaba eventos de forma dependiente del timing, no el modelo |
| [general/housekeeping_y_frontend_20260803.md](general/housekeeping_y_frontend_20260803.md) | **3/4.** Sube el default de `max_events_per_minute` (40→180) a partir de 2/4, limpia `api/.env` duplicado, ensayo rápido de frontend contra corrida real |
| [general/rf11_accionid_alertas_20260803.md](general/rf11_accionid_alertas_20260803.md) | **4/4.** Fix de `accion_id` null en `GET /usuarios/{uid}/score` (nunca se persistía en Redis) y ajuste de alcance de `/alertas` |
| [general/auditoria_requerimientos_20260803.md](general/auditoria_requerimientos_20260803.md) | Auditoría de cobertura de todos los RF/RNF del PFI contra código real de las tres capas, excluidos los de seguridad/login a pedido explícito |
| [general/fix_isLocalIP_y_versionado_politicas_20260803.md](general/fix_isLocalIP_y_versionado_politicas_20260803.md) | Fix de RF-01 (`isLocalIP` hardcodeado → detección real + override de demo) y RF-17 (versionado de políticas, código completo pero verificación e2e bloqueada por `SUPABASE_DB_URL`) — actualiza el veredicto de ambos en `auditoria_requerimientos_20260803.md` |
| [general/auditoria_env_20260803.md](general/auditoria_env_20260803.md) | Inventario completo de todos los `.env`/`.env.example` del repo: trackeo, gitignore, secretos reales vs. placeholders. **Corrección 2026-08-04 en §5: sí había un duplicado de `SUPABASE_DB_URL` que esta auditoría no detectó** |
| [general/hallazgos_hardcodeo_20260803.md](general/hallazgos_hardcodeo_20260803.md) | Barrido rápido, no exhaustivo, de valores hardcodeados sospechosos en `agent/`, `api/app/scoring/`, `frontend/src/` — insumo sin corregir, para que el autor decida qué vale la pena tocar |
| [general/cierre_sesion_docs_20260804.md](general/cierre_sesion_docs_20260804.md) | Resuelve la contradicción sobre `SUPABASE_DB_URL` (duplicado en `.env`, no un placeholder — bloqueo real es IPv6), audita Redis/Postgres, actualiza los tres docs de arquitectura, y confirma con una corrida real que `docker compose up --build` falla en `api`/`ml_core` |
| [api/salud_diagnostico_20260803.md](api/salud_diagnostico_20260803.md) | Diagnóstico y fix de `GET /health`: Postgres no se chequeaba, artefactos ML se chequeaban solo en memoria y no contra el filesystem |
| [api/xai_y_reentrenamiento.md](api/xai_y_reentrenamiento.md) | Explicabilidad (top-3 features por z-score) y periodicidad de reentrenamiento hot-configurable (sin scheduler real) — vigente, describe una feature que sigue como está |
| [frontend/frontend_key_auditoria_alertas.md](frontend/frontend_key_auditoria_alertas.md) | Frontend: sacar la API key del bundle de Vite, auditoría client-side de config, vista de alertas |
| [frontend/auth_alertas_401_20260803.md](frontend/auth_alertas_401_20260803.md) | 401 en `/alertas`: `get()` del cliente HTTP no mandaba la API key, a diferencia de `put()`. Fix de una línea en `frontend/src/api/client.ts` |
| [frontend/columna_accion_alertas_20260803.md](frontend/columna_accion_alertas_20260803.md) | Agrega `accion_sugerida` a `GET /usuarios` para que la columna "Acción" aparezca también en `/alertas` y no solo en el detalle de usuario |
| [frontend/login_admin_tier_fix.md](frontend/login_admin_tier_fix.md) | **1/3.** Los 3 `PUT /config/*` pasan de tier dashboard a tier admin; se agrega `POST /auth/login` |
| [frontend/verificacion_login_y_fix_403_readonly.md](frontend/verificacion_login_y_fix_403_readonly.md) | **2/3.** Verificación end-to-end del login + fix de 401 vs 403 en modo solo-lectura para el tier operador |
| [frontend/umbrales_login_gate_reversion.md](frontend/umbrales_login_gate_reversion.md) | **3/3, revierte 1 y 2.** El login en `/umbrales` se desconecta por decisión del autor (fricción de entorno, no bug de lógica); `/umbrales` vuelve a comportarse sin gate, editable directo. **Este es el estado vigente de `/umbrales` hoy** — `login_admin_tier_fix.md` y `verificacion_login_y_fix_403_readonly.md` documentan un estado intermedio ya revertido |

## 4. Cómo leer esto si sos nuevo en el repo

1. Empezar por `CLAUDE.md` (raíz) — invariantes, glosario, qué no tocar.
2. Leer la sección 1 de este índice para el subsistema que te toque.
3. Si algo en el código no coincide con la sección 1, buscar en la sección 3 si hay un log de
   sesión más reciente que explique el cambio; si no, el código manda (ver "Discrepancias
   conocidas" en `CLAUDE.md`).
4. La sección 2 solo importa si necesitás entender *por qué* se tomó una decisión de diseño
   del agente, no para saber el estado actual.
