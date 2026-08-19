# Inventario de documentación — auditoría de solo lectura

Generado: 2026-08-19. Alcance: 136 archivos `.md` del repo (excluye `node_modules`, `.venv`,
notebooks, `.claude/skills/**` — esto último por ser configuración de herramienta, no
documentación de proyecto). Nada fue borrado, movido ni modificado — este documento es
puramente diagnóstico. Metodología: 3 subagentes de exploración read-only (inventario+fechas,
resumen de contenido de `docs/**`, verificación de verdad de código para login/puerto/
`notif_cooldown`/`LANL_DATA_PATH`) más lectura directa de los 14 archivos root/`demo_50/**` no
cubiertos por los subagentes.

Categorías: **(a)** VIGENTE · **(b)** DESACTUALIZADO · **(c)** HISTÓRICO/BITÁCORA (nunca se
recomienda borrar) · **(d)** DUPLICADO · **(e)** NO REFERENCIADO (no linkeado desde ningún
índice — ortogonal a las otras 4, se marca en notas).

## Resumen ejecutivo

- **136 archivos** en total. **39 referenciados** desde el grafo de índices
  (`README.md`/`docs/README.md`/`CLAUDE.md`); **97 huérfanos** (no linkeados desde ningún
  índice, aunque puedan ser vigentes igual).
- **Hallazgo principal — contradicción de "login desconectado"**: el login quedó conectado
  end-to-end en código desde el commit `27ed13a` (2026-08-09). `checklist_cumplimiento_50.md`
  y `estado_casos_de_uso.md` ya reflejan esto (auto-corregidos 2026-08-12) y **son vigentes**.
  Pero **6 archivos siguen diciendo "desconectado"**, sin corregir: `docs/frontend/arquitectura_frontend.md`,
  `docs/frontend/review_funcionamiento_frontend.md`, `docs/api/review_funcionamiento_api.md`,
  una línea de `docs/api/arquitectura_api.md`, y — hallazgo nuevo de esta auditoría, no
  reportado antes — `demo_50/README.md` y `demo_50/docs/gaps_conocidos.md` (ver sección
  dedicada abajo).
- **Puerto**: consistente en 8001 en todo el corpus vigente. Ningún doc actual dice 8000.
- **`notif_cooldown`**: cadena de corrección ya cerrada (`sesiones_10`→`_11`→`_19`); doc
  vigente coincide con código (`DELETE`/`reset` limpian el cooldown).
- **`LANL_DATA_PATH`**: muerto en código, y todo doc que lo menciona ya lo trata como muerto.
  Sin contradicción.
- Las 38 `sesiones_N.md` y los 17 `reportes/*.md` son bitácora secuencial intencional —
  categoría (c), nunca se tocan, per instrucción explícita.
- La carpeta `demo_50/` es un paquete-snapshot armado para la demo del 18/08/2026, ya pasada
  (hoy 19/08) — pasa a ser puramente histórica; 2 de sus 3 copias de documentos están
  desincronizadas de su fuente original.

---

## Tabla completa (136 archivos)

### Raíz e índices

| ruta | categoría | qué trata | confianza | notas |
|---|---|---|---|---|
| `CLAUDE.md` | (a) VIGENTE | Fuente de verdad de invariantes, filosofía y convenciones del proyecto — documento base, no evaluado contra sí mismo | alta | referenciado desde README.md |
| `README.md` | (a) VIGENTE | Índice raíz del repo, apunta a docs de arquitectura por subsistema | alta | es el índice principal |
| `docs/README.md` | (a) VIGENTE | Índice de `docs/`, separa "vigente" de "changelog histórico" de "logs de sesión" | alta | referenciado desde README.md y CLAUDE.md |
| `DEMO.md` | (a) VIGENTE | Runbook base: qué es demo-only, orden de arranque, cleanup | alta | referenciado desde README.md; duplicado exacto en `demo_50/docs/DEMO.md` (diff limpio) |
| `arquitectura_actual.md` | (a) VIGENTE | Snapshot de arquitectura real generado hoy (2026-08-19), mapa rápido de estructura de carpetas y componentes | alta | (e) no referenciado desde ningún índice todavía — candidato a linkear desde docs/README.md |
| `RESUMEN_REDISENO_FRONTEND.md` | (c) HISTÓRICO | Changelog de 4 rondas de rediseño 100% visual del dashboard (tokens, componentes nuevos, sin tocar lógica/auth) | alta | (e) no referenciado; contenido coincide con código (menciona /login, puerto 8001, sin contradicciones) |
| `auditoria_archivos_no_usados.md` | (c) HISTÓRICO | Auditoría read-only de candidatos a código muerto (legacy/, módulos security no integrados, DuckClue1.py) generada hoy | alta | (e) no referenciado; confirma invariantes de CLAUDE.md, sin contradicciones |
| `auditoria_demo_50.md` | (b) DESACTUALIZADO | Inventario de insumos para armar `demo_50/`: scripts, docs, datasets, gaps | media | (e) no referenciado. Gap 4 dice "CU-02 depende de login desconectado" — contradice código real (login conectado desde 2026-08-09) y contradice la propia corrección de `checklist_cumplimiento_50.md` del mismo día |
| `modelo_datos_pfi.md` | (a) VIGENTE | Relevamiento completo del modelo de datos: 2 tablas Postgres, 9 key patterns de Redis, con evidencia línea a línea | alta | (e) no referenciado; `notif_cooldown` descrito coincide con verdad de código |
| `xai_reversibilidad_pfi.md` | (a) VIGENTE | Relevamiento de XAI (z-score, solo IsoForest, sin LSTM) y bug de exit-code en `--revert` (RNF-06) | alta | (e) no referenciado; coincide con checklist (RNF-06 "Parcial") |
| `frontend/README.md` | (e) NO REFERENCIADO | Boilerplate genérico de plantilla Vite+React+TS, sin contenido específico del proyecto | alta | caso atípico, no encaja bien en a-d; inofensivo, no describe estado del proyecto |
| `data/summary_of_work.md` | (c) HISTÓRICO | Documentación del pipeline LANL viejo (sessionización, features de auth/proceso/DNS) — generación de dataset ya reemplazada por CLUE-LDS | alta | describe el dataset LANL, remanente no consumido por Fase1-6 según CLAUDE.md |

### `demo_50/` — paquete-snapshot de la demo 18/08/2026 (ya pasada)

| ruta | categoría | qué trata | confianza | notas |
|---|---|---|---|---|
| `demo_50/README.md` | (b) DESACTUALIZADO | Índice de la carpeta demo: orden sugerido, caso bueno/malo, catálogo de acciones | alta | Dice "el login de CU-02 sigue desconectado por decisión de alcance" — contradice código real y la propia corrección de checklist del mismo día (2026-08-12). Ahora también (c) histórico, evento ya pasó |
| `demo_50/docs/DEMO.md` | (d) DUPLICADO | Copia exacta de `DEMO.md` raíz | alta | diff limpio confirmado — sincronizada, sin info única. Ganador: `DEMO.md` raíz |
| `demo_50/docs/gaps_conocidos.md` | (b) DESACTUALIZADO | Tabla de gaps de la demo y cómo se cubrieron (caso bueno, catálogo de 6 acciones) | alta | Fila explícita: "CU-02 depende de login desconectado... Decisión de alcance, no gap a cerrar" — misma contradicción que README.md de la carpeta |
| `demo_50/docs/guion_demo_50porciento_1.md` | (d) DUPLICADO | Copia de `docs/general/guion_demo_50porciento_1.md` | media | Copia confirmada desincronizada del original (falta paso de arrancar frontend, paso de login, referencia a `puntos_criticos_demo.md`) — desactualizada como copia. Ganador: `docs/general/guion_demo_50porciento_1.md` |
| `demo_50/docs/manual_demo_18082026.md` | (d) DUPLICADO | Copia de `docs/general/manual_demo_18082026.md` | media | Mismo problema de desincronización que la anterior. Ganador: `docs/general/manual_demo_18082026.md` |
| `demo_50/evidencia/NOTA.md` | (a) VIGENTE | Nota explicando que no hay video/captura grabada para RF-11 todavía | alta | descripción precisa del estado actual (confirmado: cero video/captura en el repo) |
| `demo_50/scripts/README.md` | (a) VIGENTE | Referencia de comandos exactos para correr los scripts de demo (no son copias, los scripts no se movieron) | alta | comandos coinciden con `scripts/` real |

### `docs/agente/`

| ruta | categoría | qué trata | confianza | notas |
|---|---|---|---|---|
| `arquitectura_agent.md` | (a) VIGENTE | Snapshot de arquitectura del agente (PEP): collectors, enforcement, config, main loop | alta | referenciado; par de auditoría independiente con `review_funcionamiento_agente.md` |
| `hallazgos_agente_1.md` | (c) HISTÓRICO | Sesión: fix de `isLocalIP`, `C:/PFI_DEMO` opt-in, rate limit 40→180, primera validación E2E de enforcement real | alta | referenciado |
| `hallazgos_agente_2.md` | (c) HISTÓRICO | Sesión: audita cómo arranca el agente realmente, corrige a `arquitectura_agent.md` sobre carga de `.env` | alta | — |
| `hallazgos_agente_3.md` | (c) HISTÓRICO | Sesión: fix de crash `WinError 87` en psutil | alta | — |
| `review_funcionamiento_agente.md` | (a) VIGENTE | Auditoría independiente línea a línea de `agent/*.py`, mismo nivel de vigencia que `arquitectura_agent.md` | alta | referenciado; confirma sin cobertura de tests en `agent/` |
| `ronda1_agente_cambios.md` | (c) HISTÓRICO | Changelog: delega `accion_id` a la API, agrega `NetworkCollector`, logs rotativos | alta | referenciado |
| `ronda2_agente_cambios.md` | (c) HISTÓRICO | Changelog: mapeo runtime nivel→acción, `NetworkCollector` scope="all", `AppAccessCollector` | alta | referenciado |

### `docs/api/`

| ruta | categoría | qué trata | confianza | notas |
|---|---|---|---|---|
| `arquitectura_api.md` | (b) DESACTUALIZADO | Snapshot completo del PDP: 21 endpoints, modelo Redis/Postgres, config runtime | alta | referenciado. Una línea puntual dice login "implementado, hoy desconectado del gate de /umbrales" — stale desde 2026-08-09. Resto del documento vigente |
| `dependencias_upstash_supabase.md` | (c) HISTÓRICO | Verificación de conectividad real Redis(Upstash)/Postgres(Supabase), fix IPv6→Session Pooler | alta | referenciado |
| `hallazgos_api_1.md` | (c) HISTÓRICO | Sesión: fix bug `accion_id` null en GET /score, RF-11, RF-17 versioning | alta | referenciado |
| `hallazgos_api_2.md` | (c) HISTÓRICO | Auditoría: confirma modelos ML reales (no dummy); flags falta de calibración empírica de w_iso/umbrales/regla_piso | alta | referenciado; es la base de la sección "Configuración: fija vs runtime" de CLAUDE.md |
| `hallazgos_api_3.md` | (c) HISTÓRICO | Sesión: verificación conexión Postgres Session Pooler | alta | referenciado |
| `hallazgos_api_4.md` | (c) HISTÓRICO | Sesión: migration 002 aplicada, tabla `historial_politicas` + RLS, RF-17 completado | alta | referenciado |
| `hallazgos_api_5.md` | (c) HISTÓRICO | Auditoría: confirma gap DELETE /usuarios/{uid} inexistente | alta | referenciado |
| `hallazgos_api_6.md` | (c) HISTÓRICO | Sesión: implementa RF-09 y DELETE /usuarios/{uid}, cerrando el gap de _5 | alta | referenciado |
| `review_funcionamiento_api.md` | (b) DESACTUALIZADO | Auditoría independiente línea a línea del PDP, actualizada 2026-08-08 | alta | referenciado. Dice login "existe en el backend y funciona, pero está desconectado de la UI del dashboard" — stale desde 2026-08-09. Resto vigente (confirma 5 rutas admin-gated) |
| `salud_diagnostico_20260803.md` | (c) HISTÓRICO | Sesión: fix de /health (Postgres no chequeado, artefactos solo en memoria) | alta | referenciado |
| `xai_y_reentrenamiento.md` | (a) VIGENTE | Explica mecanismo XAI (top-3 z-score) y config de periodicidad de reentrenamiento (sin scheduler real) | alta | referenciado; living doc actualizado 2026-08-12 |

### `docs/frontend/`

| ruta | categoría | qué trata | confianza | notas |
|---|---|---|---|---|
| `arquitectura_frontend.md` | (b) DESACTUALIZADO | Snapshot del dashboard, actualizado 2026-08-08 | alta | referenciado. Dice explícitamente "/umbrales no pide login" citando comentario ya obsoleto en código — stale desde 2026-08-09 (sesiones_17). Resto del documento vigente |
| `auth_alertas_401_20260803.md` | (c) HISTÓRICO | Sesión: fix bug 401 en GET /alertas (faltaba header X-API-Key) | alta | referenciado |
| `columna_accion_alertas_20260803.md` | (c) HISTÓRICO | Sesión: agrega columna "Acción" a /alertas | alta | referenciado |
| `frontend_key_auditoria_alertas.md` | (c) HISTÓRICO | Sesión: API key fuera del bundle, audit log cliente, vista de alertas — incluye diseño de login gate luego revertido | alta | referenciado; diseño superado por `login_admin_gate_historia.md` |
| `hallazgos_frontend_1.md` | (c) HISTÓRICO | Sesión: bug de `.gitignore` que borraba `frontend/src/lib/`, confirma /alertas transitorio | alta | referenciado |
| `hallazgos_frontend_2.md` | (c) HISTÓRICO | Nota: docs/README.md declara convención de numeración que frontend nunca siguió | media | (e) no referenciado |
| `login_admin_gate_historia.md` | (c) HISTÓRICO | Historia en 3 partes: implementa login+gate, verifica E2E, luego revierte el gate (2026-08-01) | alta | referenciado. Su Parte 3/3 ("estado vigente hoy") quedó superada por `sesiones_17.md` (2026-08-09) — el propio archivo ya no refleja el estado actual, pero como registro histórico de una decisión ya tomada, se mantiene (c) |
| `notificaciones_demo_20260805.md` | (c) HISTÓRICO | Sesión: capa de notificaciones demo (toasts, desktop, pulse) — puramente aditiva | alta | referenciado |
| `review_funcionamiento_frontend.md` | (b) DESACTUALIZADO | Auditoría independiente línea a línea del dashboard, actualizada 2026-08-08 | alta | referenciado. Confirma "/umbrales sigue sin gate de login" — misma staleness que `arquitectura_frontend.md` |

### `docs/data/`

| ruta | categoría | qué trata | confianza | notas |
|---|---|---|---|---|
| `arquitectura_data.md` | (a) VIGENTE | Snapshot de `data/`: dos generaciones de dataset (LANL legacy vs CLUE-LDS activo), confirma solo 2 archivos trackeados por git | alta | referenciado |
| `diagnostico_pipeline_datos.md` | (c) HISTÓRICO | Análisis de staleness entre Fase1-6/Auditoria1-6, orden exacto de re-ejecución | alta | referenciado; diagnóstico puntual, puede haber quedado desactualizado desde entonces pero es autodescriptivo de su fecha |

### `docs/models/`

| ruta | categoría | qué trata | confianza | notas |
|---|---|---|---|---|
| `arquitectura_models.md` | (a) VIGENTE | Aclara "trampa de nombres" `models/` vs `scripts/models/`, documenta config_score_hibrido.json | alta | referenciado desde los 3 índices |

### `docs/scripts/`

| ruta | categoría | qué trata | confianza | notas |
|---|---|---|---|---|
| `arquitectura_scripts.md` | (a) VIGENTE | Snapshot de `scripts/`: demo tools, regression test, pipeline de entrenamiento, `_score_common.py`/`_audit_common.py` como dependencia real de la API | alta | referenciado |
| `hallazgos_scripts_1.md` | (c) HISTÓRICO | Sesión: artefactos de modelo faltantes bloqueaban arranque de API | alta | referenciado |
| `hallazgos_scripts_2.md` | (c) HISTÓRICO | Sesión: args reales de scripts de demo, corrige comando erróneo de `hallazgos_scripts_1.md` | alta | (e) no referenciado |
| `hallazgos_scripts_3.md` | (c) HISTÓRICO | Sesión: revisa `demo_exfil.py`/`run_regression_test.py`, concluye sin bugs reales | alta | (e) no referenciado; **superado explícitamente** por `hallazgos_scripts_4.md` |
| `hallazgos_scripts_4.md` | (c) HISTÓRICO | Sesión: corrige a `_3` — 2 bugs reales en `demo_exfil.py` (`--pausa` negativo, `--ciclos<=0`) | alta | referenciado; declara explícitamente que supera a `_3` |

### `docs/general/` — no-sesiones, no-reportes

| ruta | categoría | qué trata | confianza | notas |
|---|---|---|---|---|
| `accion1_excepcion_recurso_y_ruido_fondo.md` | (c) HISTÓRICO | Sesión: exime eventos de recurso sensible del ablandamiento "usuario nuevo", investiga ruido de fondo | alta | (e) no referenciado |
| `accion1_modo_usuario_nuevo.md` | (c) HISTÓRICO | Sesión: implementa "Acción 1" — accion_id forzado a alertar para uids con <20 eventos | alta | (e) no referenciado |
| `analisis_sistema_completo_post50.md` | (c) HISTÓRICO | Análisis de viabilidad de cold-start (CU-04): sin baseline personal, regla_piso sin warm-up | alta | (e) no referenciado |
| `auditoria_codigo_pre50.md` | (c) HISTÓRICO | Auditoría de código pre-50%: **flags secretos reales commiteados en `api/.env.example`** (Gmail App Password, Gemini key) | alta | (e) no referenciado. Hallazgo de seguridad — no verificado en esta pasada si sigue vigente, recomendado re-chequear directo |
| `auditoria_repo_pre18.md` | (c) HISTÓRICO | Inventario read-only pre-demo: candidatos a borrar (legacy/, módulos security, DuckClue1.py) | alta | (e) no referenciado; superado en cobertura por `auditoria_archivos_no_usados.md` (raíz, más reciente) |
| `checklist_cumplimiento_50.md` | (a) VIGENTE | Checklist de cumplimiento RF/RNF/HU/CU contra código, con corrección explícita de login (2026-08-12) | alta | (e) no referenciado. **Confirmado vigente en el punto de login** — ya no es la fuente de la contradicción |
| `correcciones_pre50_aplicadas.md` | (c) HISTÓRICO | Sesión: aplica fixes de `auditoria_codigo_pre50.md` (secretos redactados, comentarios de login corregidos) | alta | (e) no referenciado |
| `diagnostico_score_alto_visual.md` | (c) HISTÓRICO | Diagnóstico: score bajo/nivel "Alto" explicado por regla_piso + override stale en Redis | alta | (e) no referenciado |
| `diagnostico_viabilidad_escenas_demo_adicional.md` | (c) HISTÓRICO | Viabilidad de 2 escenas nuevas de demo (ProcessCollector no viable, AppAccessCollector sí) | alta | (e) no referenciado |
| `estado_casos_de_uso.md` | (a) VIGENTE | Cross-reference de CU-01..04 contra requerimientos y checklist, con corrección explícita de login (2026-08-12) | alta | (e) no referenciado. **Confirmado vigente en el punto de login** |
| `exploratorio_notif_y_monitoreo.md` | (c) HISTÓRICO | Exploración: confirma fix de `.env` shadowing, 0/122 envíos SMTP exitosos (momento previo al fix) | alta | (e) no referenciado |
| `fix_notificar_admin_smtp.md` | (c) HISTÓRICO | Sesión: rotación de Gmail App Password resuelve fallo SMTP 535 | alta | (e) no referenciado |
| `guion_demo_50porciento_1.md` | (c) HISTÓRICO | Guion maestro de demo con 3 tablas de resultados históricos capadas por fecha (2026-08-03/04, -07, -08) | media | referenciado. Las 3 tablas quedaron superadas por evidencia más reciente en `docs/general/reportes/*.md` — candidato a consolidación (ver recomendaciones) |
| `hoja_comandos_demo_grabada.md` | (c) HISTÓRICO | Hoja de comandos para grabar las 6 escenas de demo | alta | (e) no referenciado. **Auto-marcado "SUPERSEDIDO" por el propio autor** en su encabezado — usar `manual_grabacion_6_escenas.md` en su lugar |
| `manual_demo_18082026.md` | (a) VIGENTE | Runbook operativo del día de demo 18/08: checklist, guion escena por escena, troubleshooting | alta | (e) no referenciado; duplicado en `demo_50/docs/` con desincronización (ver esa entrada) |
| `manual_grabacion_6_escenas.md` | (a) VIGENTE | Fuente única consolidada y actual para grabar las 6 escenas de demo (reemplaza `hoja_comandos_demo_grabada.md`) | alta | (e) no referenciado |
| `parte_a_historial_y_parte_b_notif_independiente.md` | (c) HISTÓRICO | Sesión: verifica mecanismo de historial_scores (halla tabla vacía sin explicación), desacopla notificación de accion_id | alta | (e) no referenciado |
| `plan_reconciliacion_ramas.md` | (c) HISTÓRICO | Propuesta no ejecutada: confirma que no hay divergencia real de ramas a reconciliar | alta | (e) no referenciado |
| `plan_testing_funcional_inyector.md` | (c) HISTÓRICO | Sesión de testing controlado: 12 verificaciones de score, test de notificar_admin real (0/122 exitosos) | alta | (e) no referenciado |
| `prueba_historial_scores.md` | (c) HISTÓRICO | Auditoría con prueba empírica real del mecanismo de cierre de día en Postgres | alta | (e) no referenciado |
| `puntos_criticos_demo.md` | (c) HISTÓRICO | Preparación de Q&A para jurado; reconfirma el hallazgo de secretos reales en `.env.example` como urgente | alta | (e) no referenciado. Mismo hallazgo de seguridad que `auditoria_codigo_pre50.md` — no verificado en esta pasada si sigue vigente |
| `relevamiento_clases_uml.md` | (a) VIGENTE | Diagramas UML (PlantUML) de clases/objetos de agent/ + api/app/scoring/, generado 2026-08-12 | alta | (e) no referenciado |
| `relevamiento_score_hibrido_cu04.md` | (c) HISTÓRICO | Relevamiento técnico del cálculo de score híbrido para evaluación externa de viabilidad CU-04 | alta | (e) no referenciado |
| `requerimientos_funcionales_50porciento.md` | (a) VIGENTE | Documento fuente de requerimientos: RF-01..27, RNF-01..12, CU-01..04, HU-01..14 | alta | (e) no referenciado — llamativo dado que es la fuente de requerimientos; candidato a linkear desde docs/README.md |
| `verificacion_redis_real_y_demo_pfi.md` | (c) HISTÓRICO | Sesión: re-test en vivo del cierre de día contra Redis/Postgres reales | alta | (e) no referenciado |
| `verificacion_requerimientos_50.md` | (c) HISTÓRICO | Auditoría que re-verifica RF/RNF/HU y documenta explícitamente 5 contradicciones entre docs (incluida la de login) | alta | (e) no referenciado. Es el propio documento que más detalla la contradicción de login documentada arriba |

### `docs/general/sesiones_1.md` – `sesiones_38.md` (38 archivos)

Todos categoría **(c) HISTÓRICO/BITÁCORA** — bitácora secuencial intencional, nunca se
recomienda borrar ni mover, per instrucción explícita. Confianza alta en todos. Solo
`sesiones_1.md` a `sesiones_5.md` están referenciados desde `docs/README.md`; `sesiones_6.md`
a `sesiones_38.md` (e) no referenciados (patrón esperado — el índice no se actualiza fila por
fila para cada sesión nueva).

| ruta | qué trata |
|---|---|
| `sesiones_1.md` | Docker ports, auditoría `.env` (duplicado `SUPABASE_DB_URL`), auditoría RF/RNF v1 |
| `sesiones_2.md` | E2E + investigación de no-determinismo por rate-limit del Debouncer |
| `sesiones_3.md` | Pre-50%: reproducibilidad, primer enforcement real, migración Upstash |
| `sesiones_4.md` | Fix de gap de concurrencia en Redis (max_retries 5→20) |
| `sesiones_5.md` | Agrega `suspender_proceso`/`notificar_admin`, evalúa y descarta MFA/aislar_red |
| `sesiones_6.md` | Cierra verificación SMTP de notificar_admin vía Mailtrap |
| `sesiones_7.md` | Pre-entrega: reencuentra bug de `.env` shadowing (rompe también login) |
| `sesiones_8.md` | Fix permanente de `.env` shadowing, mapeo diferenciado, merge de docs de login |
| `sesiones_9.md` | Dry-run de guion completo, decide agregar escena de notificar_admin |
| `sesiones_10.md` | Agrega debounce `notif_cooldown` (600s) — introduce claim luego corregido |
| `sesiones_11.md` | **Corrige** a `_10`: DELETE no limpiaba `notif_cooldown` (verificado falso) |
| `sesiones_12.md` | 3 corridas E2E limpias, 6/6 aterrizan en "alto" |
| `sesiones_13.md` | Fixes de docs, rediseño de email de notificar_admin | 
| `sesiones_14.md` | Email con narrativa Gemini, 2 bugs reales encontrados y corregidos |
| `sesiones_15.md` | Descubre que el mail nunca llegó a inbox pese a "250 queued" (Mailtrap) |
| `sesiones_16.md` | Migra SMTP Mailtrap→Gmail |
| `sesiones_17.md` | **Activa login admin/admin como gate obligatorio del dashboard** — evento clave de esta auditoría |
| `sesiones_18.md` | Diagnóstico de confusión de puerto 8000 vs 8001 — concluye que ya estaba bien |
| `sesiones_19.md` | Diagnostica "score persiste tras DELETE" como cold-start, no bug; agrega `delete_notif_cooldown` |
| `sesiones_20.md` | Nueva escena AppAccessCollector, confirma override `alto→alertar` sigue activo |
| `sesiones_21.md` | Revisa fix "pendiente" que ya estaba implementado, sin cambios de código |
| `sesiones_22.md` | Valida escena app-access con Outlook real, la considera poco confiable |
| `sesiones_23.md` | Revierte a notepad.exe como marcador estable |
| `sesiones_24.md` | Inventario cruzado: escenas demo vs catálogo RF/HU/CU |
| `sesiones_25.md` | Revierte override stale `alto→alertar` en Redis |
| `sesiones_26.md` | Nueva escena NetworkCollector (conexión de red vía loopback) |
| `sesiones_27.md` | Nueva escena PUT /config/umbrales (RF-13/14/15/16) |
| `sesiones_28.md` | Polish de las 6 escenas; encuentra drift crítico de config sin resolver |
| `sesiones_29.md` | Convierte escenas 1 y 4 a modo agente real; documenta límite 4/6 acciones |
| `sesiones_30.md` | Consolida docs de escenas en `manual_grabacion_6_escenas.md` |
| `sesiones_31.md` | Automatiza ventanas visibles para escenas 1-3, 2 bugs encontrados y corregidos |
| `sesiones_32.md` | Fix visual escena 1; experimenta timing VPN para plateau "alto" estable |
| `sesiones_33.md` | Diagnostica screenshot con accion_id inesperado — confirma diseño, no bug |
| `sesiones_34.md` | Baja polling 7s→2s; fix de escena 4 para mostrar "alto" no logra resultado |
| `sesiones_35.md` | Confirma que no hay debounce para reintentos de terminar_procesos (gap conocido) |
| `sesiones_36.md` | Agrega sistema de reportes de auditoría estructurados a los 6 scripts de demo |
| `sesiones_37.md` | Fix de 2 bugs reales: preflight self-block escena 5, uid-reset faltante escena 2 |
| `sesiones_38.md` | Fix de reporte de escena 5 (ring-buffer saturado leído como "no corrió") |

### `docs/general/reportes/` (17 archivos)

Todos categoría **(c) HISTÓRICO** — reportes auto-generados por el tooling de `sesiones_36.md`,
uno por corrida de prueba de escena. Confianza alta. Todos (e) no referenciados (esperado,
son output de herramienta, no índice de documentación).

| ruta | escena / resultado |
|---|---|
| `1_caso_bajo_riesgo_20260817_134749.md` | Escena 1 — bajo→medio, sin anomalías |
| `1_caso_bajo_riesgo_20260817_155653.md` | Escena 1 — medio→bajo→medio, sin anomalías |
| `2_demo_exfil_20260817_135016.md` | Escena 2 — escalación completa medio→alto→critico→alto |
| `2_demo_exfil_20260817_145646.md` | Escena 2 — aterrizó en critico de entrada (bug de estado sucio, diagnosticado en sesiones_37) |
| `2_demo_exfil_20260817_145916.md` | Escena 2 — corrida de prueba post-reset manual |
| `2_demo_exfil_20260817_150210.md` | Escena 2 — corrida de prueba post-fix de auto-reset |
| `2_demo_exfil_20260817_160050.md` | Escena 2 — variante --ciclos 10 |
| `2_demo_exfil_20260817_160546.md` | Escena 2 — variante --ciclos 8 |
| `2_demo_exfil_20260817_160811.md` | Escena 2 — variante --ciclos 6 |
| `2_demo_exfil_20260817_161109.md` | Escena 2 — variante adicional |
| `2_demo_exfil_20260817_161354.md` | Escena 2 — variante adicional, ninguna aterrizó estable en "alto" |
| `3_caso_app_no_monitoreada_20260817_135328.md` | Escena 3 — alto/alertar, eventos reales confirmados |
| `4_catalogo_acciones_20260817_135721.md` | Escena 4 — confirma límite de 4/6 acciones con datos reales |
| `5_caso_conexion_red_20260817_145518.md` | Escena 5 — bug de ring-buffer saturado ("30→30 eventos") |
| `5_caso_conexion_red_20260817_150724.md` | Escena 5 — mismo bug + override VPN residual |
| `5_caso_conexion_red_20260817_152225.md` | Escena 5 — post-fix (DELETE en vez de reset), captura confirmada |
| `5_caso_conexion_red_20260818_140438.md` | Escena 5 — sin transiciones/acciones esta corrida |
| `6_demo_umbrales_config_20260817_140927.md` | Escena 6 — RF-13/15/16 demostrados |

---

## Contradicción del login — detalle

| archivo | fecha | afirmación stale (cita) | código real que la contradice |
|---|---|---|---|
| `docs/frontend/arquitectura_frontend.md` | 2026-08-08 | "`/umbrales` no pide login" / "Login desconectado (pospuesto)" | `frontend/src/App.tsx:115` monta `/login`; `App.tsx:87-90` `ProtectedShell()` redirige ahí sin sesión |
| `docs/frontend/review_funcionamiento_frontend.md` | 2026-08-08 | "`/umbrales` sigue sin gate de login" | mismo — gate activo desde commit `27ed13a` (2026-08-09) |
| `docs/api/review_funcionamiento_api.md` | 2026-08-09 | "el login... existe en el backend y funciona, pero está desconectado de la UI del dashboard" | `api/app/scoring/routes.py:384-396` `POST /auth/login` conectado; `frontend/src/pages/LoginPage.tsx` lo consume |
| `docs/api/arquitectura_api.md` (línea puntual, ~L417) | 2026-08-16 (resto del doc) | "`POST /auth/login` (implementado, hoy desconectado del gate de `/umbrales`)" | mismo — línea aislada no actualizada pese a que el resto del documento sí está vigente |
| `demo_50/README.md` | 2026-08-12 | "el login de CU-02 sigue desconectado por decisión de alcance" | mismo — y contradice la corrección de `checklist_cumplimiento_50.md` **del mismo día** |
| `demo_50/docs/gaps_conocidos.md` | 2026-08-12 | "CU-02 depende de login desconectado... Decisión de alcance, no gap a cerrar" | mismo |

Contraste — archivos que ya están **correctos**: `docs/general/checklist_cumplimiento_50.md`,
`docs/general/estado_casos_de_uso.md` (ambos corregidos 2026-08-12), y
`docs/general/verificacion_requerimientos_50.md` (documenta la contradicción explícitamente
como "Contradicción #1").

---

## Recomendación de acción

### Archivar (mover a `docs/archivo/`, no borrar)

- **`docs/general/hoja_comandos_demo_grabada.md`** — el propio autor lo marcó "SUPERSEDIDO"
  en el encabezado; `manual_grabacion_6_escenas.md` es su reemplazo vigente.
- **Carpeta `demo_50/` completa** — paquete-snapshot para la demo del 18/08/2026, ya ocurrida
  (hoy 19/08). Pasa a ser puramente histórica; archivarla completa documenta cuándo y para qué
  se armó, en vez de dejarla en la raíz como si fuera material operativo activo.

### Consolidar (fusionar 2+)

- Las 3 tablas de resultados históricos incrustadas en `docs/general/guion_demo_50porciento_1.md`
  (corridas de 2026-08-03/04, -07, -08) quedaron superadas por evidencia más confiable y
  reciente: los 17 reportes auto-generados en `docs/general/reportes/`. Recomendado: dejar el
  guion solo como script de narración/comandos, sacar las tablas obsoletas, y que
  `manual_grabacion_6_escenas.md` (ya la fuente operativa vigente) sea el único lugar con
  resultados de referencia — apuntando a `reportes/` como evidencia, no reincrustando tablas
  que se desactualizan con cada corrida nueva.

### Borrar directo

- Ninguno con evidencia suficiente de "duplicado exacto sin info única" para borrar de forma
  aislada. El único caso con diff limpio confirmado (`demo_50/docs/DEMO.md` vs `DEMO.md` raíz)
  es parte del paquete `demo_50/` recomendado para archivo completo arriba — no se recomienda
  borrarlo suelto porque rompería la coherencia del paquete-snapshot como unidad histórica.

---

## Nota metodológica

- Excluido de este inventario: contenido bajo `.claude/skills/**` (56 archivos) — es
  configuración de herramienta (Claude Code), no documentación del proyecto.
- No se hizo ninguna verificación en vivo (Redis, SMTP, Postgres) — el diagnóstico es 100%
  lectura de código y de documentación existente.
- El hallazgo de secretos reales commiteados en `api/.env.example`
  (`docs/general/auditoria_codigo_pre50.md`, `docs/general/puntos_criticos_demo.md`) no fue
  re-verificado en esta pasada — queda pendiente confirmar si sigue vigente, dado que es un
  hallazgo de seguridad, no solo de documentación.
