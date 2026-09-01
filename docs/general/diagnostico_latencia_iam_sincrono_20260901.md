# Diagnóstico: latencia IAM síncrona en POST /eventos (2026-09-01)

Diagnóstico read-only, sin cambios de código en esta sesión. Origen: sospecha de que la consulta IAM síncrona agregada en Eje 3 (b)/HU-16 (`resolver_rol_departamento()`, timeout 1.5s) introduce demora perceptible en `POST /eventos` y roza RNF-01. Se pidió ubicar el código exacto, cuantificar frecuencia real de cache-miss, evaluar opciones y recomendar — sin implementar.

## 1. Código exacto del llamado síncrono

- `api/app/scoring/routes.py:125-126` — `POST /eventos` es `def post_evento(...)`, no `async def`. Starlette lo corre en su threadpool: no bloquea el event loop, pero ocupa un worker thread mientras dura la llamada bloqueante.
- `api/app/scoring/hybrid_service.py:211` `process_event()`, también sync. Orden real dentro de la función:
  1. `update_state(uid, _mutate)` (línea 409) — scoring híbrido completo (IsoForest + LSTM + decay + regla piso) ya calculado y persistido en Redis.
  2. `push_recent_event`, `write_evento_crudo`, `write_closed_day`, `write_drift_alerts`, `notificar_admin_si_corresponde` (líneas 410-433) — todo el side-effect de negocio ya ocurrió.
  3. Recién en líneas 439-448: `resolver_rol_departamento(uid)`, el enriquecimiento IAM. Comentario en código (líneas 435-438) confirma que está deliberadamente fuera de `_mutate` porque es llamada HTTP y no puede vivir en el closure WATCH/MULTI/EXEC.
  4. Segundo `update_state` (línea 450) solo para persistir `last_role`/`last_department`.
  5. `response["role"]`/`response["department"]` seteados (líneas 451-452), recién ahí `return response`.
- **Conclusión clave**: `nivel_sugerido`/`accion_id` ya están decididos y persistidos antes de tocar IAM — el enforcement nunca espera esta llamada. Lo único que espera es la respuesta HTTP completa hacia el agente, que incluye `role`/`department` como campos informativos para el dashboard.
- `api/app/scoring/iam_service.py:57-69` `resolver_rol_departamento()`: cache-hit devuelve directo sin tocar el provider; cache-miss llama `get_iam_provider().resolve(uid)` síncrono e inline, sin threadpool ni anyio; cualquier excepción devuelve `(None, None)`, nunca propaga, nunca bloquea `POST /eventos`.
- `api/app/scoring/iam_providers.py`: ambos providers usan `requests` (bloqueante). `MockIAMProvider.resolve()`: 1 llamada HTTP, `timeout=IAM_TIMEOUT_SEC=1.5s`. `KeycloakIAMProvider.resolve()`: hasta 2 llamadas HTTP secuenciales (fetch de token de servicio + query de usuario) si el token cacheado expiró, cada una con `timeout=KEYCLOAK_TIMEOUT_SEC=1.5s` → peor caso ~3s.
- Cache: key `scoring:iam_cache:{uid}` (`IAM_CACHE_KEY_PREFIX` en `redis_state.py`), TTL=1800s (`IAM_CACHE_TTL_SECONDS`), patrón epoch-en-valor (mismo que `dedup_service`/`notif_cooldown`, por soporte de `_InMemoryRedis`). Solo se cachean respuestas exitosas — un fallo no queda pegado 30 min.

## 2. Frecuencia real de cache-miss

Sin instrumentación de hit/miss en el repo. Evidencia proxy disponible:

- Población offline CLUE-LDS: 908 uids, 61.283 filas uid-día, ~67.5 días de historia promedio por uid (`Fase6_score_hibrido.ipynb`, `diagnostico_decisiones_hybrid_service_20260826.md`). De esos, 617/908 (~68%) nunca superan 20-100 eventos en toda su historia observada → gap promedio entre eventos del orden de horas o días, muy por encima del TTL de 30 min. Si el patrón de uso fuera continuo tipo producción a esa escala, casi todo evento sería cache-miss.
- El escenario real de este proyecto no es "908 uids concurrentes en producción": es demo/PFI con 1-2 hosts de prueba (mismo criterio ya usado para `SCORING_AGENT_KEY`/circuit breaker — "volumen real, máximo 2 hosts de prueba local"). En una corrida de demo, un uid genera eventos repetidos en la misma sesión (polling del agente, intervalos de segundos) durante una ventana corta de minutos, muy por debajo del TTL de 1800s.
- Consecuencia práctica para el uso real del proyecto: **un solo cache-miss por uid por sesión de demo** (el primer evento); el TTL cubre el resto de la sesión sin volver a golpear el provider. No existe mecanismo de warming/precarga en código ni docs (confirmado por búsqueda) — todo uid arranca frío.
- No hay dato medido de "eventos por uid por ventana de 30 min" — es inferencia razonada a partir de la distribución de eventos totales por uid y del patrón de uso real del proyecto, no una medición directa.

## 3. RNF-01 — contra qué se compara

`docs/general/requerimientos_funcionales_50porciento.md:108`: *"El cálculo del score de riesgo para un evento individual debe completarse en un tiempo que no introduzca demora perceptible en el flujo de trabajo del usuario monitoreado."* Sin número (sin ms/s). Todo audit existente en el repo (`checklist_cumplimiento_50.md`, `diagnostico_estado_real_20260825.md`, `verificacion_requerimientos_50.md`) marca RNF-01 como "no verificable" — no por falta de medición, sino porque el requisito nunca tuvo definición operacional de "cumplido" (`relevamiento_observabilidad_health.md:47`: "vacío de definición, no pieza pendiente de completar con datos"). Instrumentación real ya existente: `hybrid_service.py:45-52`, `_LATENCIA_SCORING_MS` (deque de 100 muestras, incluye el tramo IAM). `/health/metrics` reportó en tráfico real `promedio_ms=681.32, p95_ms=1031.9` (atribuido a latencia de red hacia Redis/Postgres remotos; no aislado el tramo IAM específicamente).

## 4. Opciones evaluadas

**A. Enriquecimiento asíncrono (BackgroundTasks).** Guardar evento con role/department pendiente, completar en background tras responder al agente. Viable en teoría — `role`/`department` no es feature de ningún modelo (confirmado en CLAUDE.md), es puramente informativo para el dashboard. Contras: patrón nuevo (`BackgroundTasks` no usado en ningún otro lado del repo), requiere separar la respuesta del enriquecimiento, un tercer `update_state` async después de responder agrega superficie de concurrencia sin necesidad clara dado el punto 2. Complejidad/riesgo medio-alto para un beneficio ya bajo (~1 miss por sesión).

**B. Precarga/warming de cache (refresh al 80% del TTL).** Requiere job periódico nuevo (patrón `reentrenamiento_scheduler`) iterando uids activos. No resuelve el caso dominante (cold-start, primera vez que se ve un uid — la inmensa mayoría de los misses reales), porque warming solo previene expiración en usuarios ya vistos, y con TTL=1800s ≫ duración de sesión de demo la expiración intra-sesión casi no ocurre. Agrega complejidad (nuevo job, llamadas IAM no correlacionadas a eventos reales) para un problema que la evidencia dice que casi no se manifiesta. Contradice la filosofía de "no sobre-invertir sin evidencia" (CLAUDE.md, punto 5).

**C. Bajar el timeout actual (1.5s → algo menor, ej. 500ms-1s).** Cambio de una constante, bajo riesgo, sigue el patrón fail-safe ya testeado (`test_provider_levanta_excepcion_devuelve_none_none_sin_propagar`). Reduce el peor caso (provider caído/lento) de hasta ~3s (Keycloak, 2 llamadas) a un techo menor. Contra: si Keycloak real bajo carga normal tarda más que el nuevo timeout, aumenta falsos-negativos de enriquecimiento (más eventos con `role=None` por timeout espurio, no por fallo real) — mismo trade-off ya reconocido en el código para `IAM_TIMEOUT_SEC` vs `SMTP_TIMEOUT_SEC`. Bajo esfuerzo, bajo riesgo, beneficio marginal dado que el miss ya es raro.

**D. Aceptar como está, documentar como limitación conocida.** Justificación: (i) el enforcement nunca espera IAM — ya decidido y persistido antes; (ii) el cache-miss real, dado el patrón de uso del proyecto (demo, pocos hosts, TTL=1800s ≫ duración de sesión), ocurre ~1 vez por uid por sesión, no por evento; (iii) RNF-01 no tiene umbral numérico definido — no hay criterio objetivo de incumplimiento contra el cual medir; (iv) toda alternativa (A/B) agrega complejidad/dependencia nueva para un problema de impacto práctico bajo en el escenario real del proyecto.

## 5. Recomendación

Opción D como base, con el ajuste barato de opción C incluido: bajar `IAM_TIMEOUT_SEC`/`KEYCLOAK_TIMEOUT_SEC` de 1.5s a un valor menor (ej. 800ms-1s, a definir con el autor, mismo criterio de transparencia "sin evidencia empírica propia" ya usado para esas constantes) es un cambio de una línea, cero riesgo arquitectónico, y acota el peor caso sin tocar el flujo. Async (A) y warming (B) no se justifican hoy: agregan superficie nueva (`BackgroundTasks` nunca usado en el repo; scheduler nuevo) para un problema que la evidencia de uso real (demo, pocos hosts, TTL ≫ sesión) dice que es infrecuente, y quedan pocas semanas para la entrega — prioridad es no introducir riesgo nuevo sin evidencia de que hace falta. Si el proyecto escala a más uids concurrentes reales fuera del escenario demo actual, ahí sí re-evaluar A o B con datos reales de esa carga.

Esta sesión no implementó el cambio de timeout — queda para que el autor lo decida en sesión aparte, siguiendo la convención del repo ("Cuándo pedir confirmación al autor antes de avanzar").
