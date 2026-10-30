# Índice de `docs/`

Este archivo ordena todo lo que hay en `docs/` por qué tan vigente está cada documento, para
que quede claro qué leer para entender el estado actual del sistema y qué es solo registro
histórico. Fuente de verdad de invariantes y convenciones del proyecto: `CLAUDE.md` (raíz del
repo), no este índice. Limitaciones, modelos, configuración, testing y decisiones, que antes
estaban en `CLAUDE.md`, viven en [`contexto/`](contexto/); las menciones a esas secciones en
documentos anteriores apuntan ahí.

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
| [api/dependencias_upstash_supabase.md](api/dependencias_upstash_supabase.md) | Estado real de Redis (fake vs. Upstash) y Postgres/Supabase (conectividad, degradación), verificado con conexión real el 2026-08-05 (Postgres conecta vía Session Pooler, §3.2) |
| [frontend/arquitectura_frontend.md](frontend/arquitectura_frontend.md) | `frontend/` — dashboard, config editor |
| [frontend/review_funcionamiento_frontend.md](frontend/review_funcionamiento_frontend.md) | Auditoría independiente de `frontend/`, mismo nivel de vigencia que la de arriba |
| [scripts/arquitectura_scripts.md](scripts/arquitectura_scripts.md) | `scripts/` — pipeline offline, demo, regresión |
| [data/arquitectura_data.md](data/arquitectura_data.md) | `data/` — datasets crudos/derivados |
| [models/arquitectura_models.md](models/arquitectura_models.md) | `models/` + `scripts/models/` — artefactos de modelo |
| [data/diagnostico_pipeline_datos.md](data/diagnostico_pipeline_datos.md) | Diagnóstico cross-cutting de staleness entre `data/`, `scripts/models/` y `models/score_hibrido/` |
| [archivo/arquitectura_actual.md](archivo/arquitectura_actual.md) | Mapa rápido de la estructura completa del repo (todos los subsistemas), snapshot generado 2026-08-19 |
| [general/requerimientos_funcionales_50porciento.md](general/requerimientos_funcionales_50porciento.md) | Documento fuente de requerimientos: RF-01..27, RNF-01..12, CU-01..04, HU-01..14 |

## 2. Changelogs históricos — `docs/agente/`

Registro de qué se hizo en una ronda de trabajo puntual, por qué y cómo se verificó. **No se
actualizan para reflejar refactors posteriores** — son historia, no estado actual. Para el
estado actual siempre preferir la tabla de arriba.

| Documento | Qué registra |
|---|---|
| [agente/ronda1_agente_cambios.md](agente/ronda1_agente_cambios.md) | Ronda 1 de `agent/`: delegación de `accion_id` a la API, `NetworkCollector`, `watch_dirs` configurables, logging rotado |
| [agente/ronda2_agente_cambios.md](agente/ronda2_agente_cambios.md) | Ronda 2 de `agent/`: mapeo `nivel`→`accion_id` hot-configurable, mejoras de `NetworkCollector`, `AppAccessCollector` de exfiltración. Tiene una nota de corrección al inicio — una ruta de artefactos que documenta quedó superada, ver `arquitectura_models.md` |

## 3. Logs de sesión — series numeradas por subsistema, más `docs/general/` para lo transversal

Registro de sesiones de trabajo concretas sobre hallazgos puntuales. Útiles para entender
*por qué* el código quedó como quedó, no para entender el estado actual (para eso, la sección
1). Reorganizado el 2026-08-04: en vez de un archivo suelto por sesión con nombre+fecha ad hoc,
cada subsistema tiene una serie numerada `hallazgos_<subsistema>_N.md` — cuando un número se
acerca a quedar muy largo, arranca el siguiente en vez de seguir agregando. `docs/general/`
sigue siendo para lo genuinamente transversal (toca 2+ subsistemas de forma inherente al tema,
no solo por accidente de una sesión puntual), también como serie numerada (`sesiones_N.md`).
Ningún hallazgo se perdió en esta reorganización — es un merge/split de contenido, no un
resumen; ver `docs/general/sesiones_3.md` para el mapa completo viejo→nuevo.

| Documento | Qué cubre |
|---|---|
| [agente/hallazgos_agente_1.md](agente/hallazgos_agente_1.md) | Creación de `C:/PFI_DEMO` opt-in, fix de `isLocalIP` real (RF-01), default de `max_events_per_minute` 40→180, RF-11 lado agente, primera validación end-to-end con enforcement REAL (2026-08-04) |
| [api/hallazgos_api_1.md](api/hallazgos_api_1.md) | Fix de `accion_id` null en `GET /usuarios/{uid}/score`, RF-11 lado API (contrato, endpoint), RF-17 (versionado de políticas), limpieza de `api/.env` duplicado, artefactos de modelo faltantes |
| [api/hallazgos_api_2.md](api/hallazgos_api_2.md) | Auditoría de evidencia de código del score híbrido (IsoForest+LSTM): modelos reales vs. dummy, features consumidos, origen de `w_iso`/umbrales/decay, resolución de 3 hallazgos + sweep informativo de sensibilidad. Movido desde `docs/agente/` (el contenido audita `api/app/scoring/`, no `agent/`) |
| [api/hallazgos_api_3.md](api/hallazgos_api_3.md) | Verificación de la conexión real a Postgres vía Session Pooler de Supabase (2026-08-05): `SELECT 1` real, `postgres_ok` de `GET /health` pasa a `true`, latencias y ausencia de warnings del pooler, y el hallazgo de la migración `sql/002_create_historial_politicas.sql` sin aplicar |
| [api/hallazgos_api_4.md](api/hallazgos_api_4.md) | Verificación end-to-end de RF-17 tras aplicar la migración 002 (2026-08-05): estructura de `historial_politicas` + índice + RLS confirmados en la base real, `list_audit_entries()` y `GET /config/auditoria` ya sin `UndefinedTable`, fila de auditoría persistida de verdad, y RF-17 pasando de Parcial a **Implementado** |
| [api/hallazgos_api_5.md](api/hallazgos_api_5.md) | Auditoría de estado real (2026-08-06): 17 rutas reales de `api/`, gap confirmado sin implementar de `DELETE /usuarios/{uid}` (con contrato propuesto), variables de entorno leídas, verificación en vivo de Redis/Postgres/auth con la API real corriendo |
| [api/hallazgos_api_6.md](api/hallazgos_api_6.md) | Implementación (2026-08-06) de los dos gaps de `_5`: RF-09 pasa de Parcial a **Implementado** (acotado a los últimos 20 eventos por uid) vía `GET /usuarios/{uid}/eventos-recientes`, y `DELETE /usuarios/{uid}` (herramienta de limpieza para pruebas/demo, borra Redis + `historial_scores`) |
| [frontend/hallazgos_frontend_1.md](frontend/hallazgos_frontend_1.md) | Bug de `.gitignore` que borraba `frontend/src/lib/`, RF-17 lado frontend, ensayo de frontend contra corrida real, alcance confirmado de `/alertas` (transitorio, sin persistencia) |
| [scripts/hallazgos_scripts_1.md](scripts/hallazgos_scripts_1.md) | Artefactos de modelo faltantes (generación vs. pendiente manual), `scripts/requirements.txt` incompleto, pendientes de Docker, secuencia de arranque en clon limpio |
| [scripts/hallazgos_scripts_4.md](scripts/hallazgos_scripts_4.md) | Corrige la conclusión de `_3` ("no se encontró ningún bug real") — 2 bugs reales en `demo_exfil.py` (`--pausa` negativa sin atrapar, `--ciclos<=0` falso positivo), fix confirmado, limpieza de un archivo huérfano, y 5 casos de prueba nuevos (SIGINT a mitad de ciclo, `--pausa` bajo el poll interval del agente, corrida larga, carpeta de solo lectura, valores no numéricos) |
| [general/sesiones_1-10.md](general/sesiones_1-10.md) | Resumen consolidado de sesiones 1-10 (2026-08-03 a 2026-08-08): Docker/auditoría `.env`, ensayo E2E + rate-limit del Debouncer, pre-entrega 50% (reproducibilidad, enforcement real, Upstash, reorg de `docs/`), fix de concurrencia Redis, acciones `suspender_proceso`/`notificar_admin`, cierre SMTP Mailtrap, verificación pre-entrega y fix de shadowing de `.env`, debounce de notificaciones |
| [general/sesiones_11-20.md](general/sesiones_11-20.md) | Resumen consolidado de sesiones 11-20 (2026-08-08 a 2026-08-16): cierre de hallazgos menores, recalibración del talking point de demo a 6/6 "alto", narrativa Gemini en `notificar_admin`, migración SMTP a Gmail, activación del login como gate del dashboard, diagnósticos de puerto/cold-start, y arranque de la saga de escenas de demo adicionales |
| [general/sesiones_21-30.md](general/sesiones_21-30.md) | Resumen consolidado de sesiones 21-30 (2026-08-16): resto de la saga de escenas de demo — descarte de `outlook.exe` real, inventario de cobertura RF/HU/CU, cierre de gaps de config (`alto→alertar`, `NetworkCollector`, umbrales runtime), escenas nuevas de red y umbrales, y consolidación final en `manual_grabacion_6_escenas.md` |
| [general/guion_demo_50porciento_1.md](general/guion_demo_50porciento_1.md) | Guion operativo para la demo de la entrega del 50% — documento vivo, no un log de sesión |
| [api/salud_diagnostico_20260803.md](api/salud_diagnostico_20260803.md) | Diagnóstico y fix de `GET /health`: Postgres no se chequeaba, artefactos ML se chequeaban solo en memoria y no contra el filesystem |
| [api/xai_y_reentrenamiento.md](api/xai_y_reentrenamiento.md) | Explicabilidad (top-3 features por z-score) y periodicidad de reentrenamiento hot-configurable (sin scheduler real) — vigente, describe una feature que sigue como está |
| [frontend/frontend_key_auditoria_alertas.md](frontend/frontend_key_auditoria_alertas.md) | Frontend: sacar la API key del bundle de Vite, auditoría client-side de config, vista de alertas |
| [frontend/auth_alertas_401_20260803.md](frontend/auth_alertas_401_20260803.md) | 401 en `/alertas`: `get()` del cliente HTTP no mandaba la API key, a diferencia de `put()`. Fix de una línea en `frontend/src/api/client.ts` |
| [frontend/columna_accion_alertas_20260803.md](frontend/columna_accion_alertas_20260803.md) | Agrega `accion_sugerida` a `GET /usuarios` para que la columna "Acción" aparezca también en `/alertas` y no solo en el detalle de usuario |
| [frontend/notificaciones_demo_20260805.md](frontend/notificaciones_demo_20260805.md) | Capa visual/de notificación para la demo (toasts `sonner`, notificaciones de escritorio nativas, pulso de fila, panel de actividad reciente): puramente aditiva, sin llamadas nuevas a la API ni cambio del polling de 7s, con los flags para apagar cada pieza en `frontend/src/lib/demoNotifications.ts` |
| [frontend/login_admin_gate_historia.md](frontend/login_admin_gate_historia.md) | **Fusión de 3 (2026-08-07)** de lo que antes eran `login_admin_tier_fix.md`, `verificacion_login_y_fix_403_readonly.md` y `umbrales_login_gate_reversion.md`. Secuencia completa: se implementó login + gate en `/umbrales` (Parte 1/3) → se verificó end-to-end y se corrigió 401 vs 403 para el tier operador (Parte 2/3) → se revirtió el gate por fricción de entorno, código intacto pero desconectado (Parte 3/3). **La Parte 3/3 es el estado vigente de `/umbrales` hoy** |
| [frontend/explicabilidad_vista_por_que.md](frontend/explicabilidad_vista_por_que.md) | Cómo funciona la vista "¿Por qué este nivel?" (`/usuarios/:uid/explicacion`): XAI de la API → frase en lenguaje llano, tabla frase → campo → código, decisiones y límites (solo IsoForest, z poblacional, ventana de N eventos) |
| [frontend/sesion_vista_explicacion_umbral_20261014.md](frontend/sesion_vista_explicacion_umbral_20261014.md) | Bitácora de la sesión del logo UMBRAL y la vista de explicación: diagnóstico de endpoints, decisiones, gaps y checklist manual |
| [frontend/revision_visual_20261014.md](frontend/revision_visual_20261014.md) | Revisión visual de todo el dashboard en Chrome: 6 quick wins aplicados (login distingue 401 de error de red, eje 100.0001, aviso nivel/score desfasados, `PageHeader` unificado, título UMBRAL) y propuestas P1–P3 pendientes |
| [general/post_75.md](general/post_75.md) | Pendientes después de la entrega del 75 % y la demo del 20/10: seguridad del agente (latido, flags de demo, key cifrada), hallazgos H-b/H-c de la matriz (código vs. declarar), frontend, modelos, datos/infra y cifras del documento, con prioridad y orden sugerido |

## 4. Cómo leer esto si sos nuevo en el repo

1. Empezar por `CLAUDE.md` (raíz) — invariantes, glosario, qué no tocar.
2. Leer la sección 1 de este índice para el subsistema que te toque.
3. Si algo en el código no coincide con la sección 1, buscar en la sección 3 si hay un log de
   sesión más reciente que explique el cambio; si no, el código manda (ver "Discrepancias
   conocidas" en `CLAUDE.md`).
4. La sección 2 solo importa si necesitás entender *por qué* se tomó una decisión de diseño
   del agente, no para saber el estado actual.
