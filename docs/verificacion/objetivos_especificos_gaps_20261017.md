# Objetivos específicos: qué no se cumple todavía (2026-10-17)

Rama `analysis/metricas-clasificacion` (HEAD `5b6fedf`). Solo lectura: código actual más los informes y las mediciones ya registradas en el repo (`informes_codigo_e75/`, `docs/verificacion/e75_objetivos_vs_codigo.md`, `docs/e75/x3_rnf02.md`, `docs/analysis/sesion_metricas_clasificacion_20261016.md`). No se repitieron mediciones.

**Veredictos:** Cumple / Parcial / No cumple / No verificable en el repo.

## Resumen

| # | Objetivo | Veredicto | Motivo principal |
|---|---|---|---|
| 1 | Agente: metadatos, TLS, credencial individual, ≤5 % CPU, ≤150 MB | **Parcial** | La API sigue aceptando la clave de administración en el nivel agente, sin atarla a `agent_id` ni a `uid` |
| 2 | Modelo híbrido evaluado contra las metas de `sec:metas-modelo` | **No verificable** (y probablemente Parcial) | Las metas numéricas no están en el repo. Sin país inyectado, el recall del híbrido es bajo |
| 3 | Score 0-100, continuidad, decaimiento, p95 ≤ 500 ms local | Cumple | p95 14,9 ms (n = 1000) |
| 4 | Respuesta graduada y reversible | Cumple | Salvedades menores (ver abajo) |
| 5 | Panel con explicación y configuración en caliente | Cumple | La explicación cubre solo IsolationForest |
| 6 | Reentrenamiento periódico con gate de no inferioridad y período de aprendizaje | **Parcial** | La promoción de un modelo genuinamente nuevo nunca se ejercitó, y el reentrenamiento automático no se puede activar desde el panel |
| 7 | Credenciales, TLS verificado, credencial ligada, sesiones revocables | **Parcial** | Mismo bypass de la clave admin que en el objetivo 1. En loopback se acepta `http://` |
| 8 | Análisis según la Ley 25.326 y la normativa laboral | **No verificable en el repo** | El análisis no existe en el repo. Hay controles requeridos sin implementar que el texto debe declarar |
| 9 | Cobertura ≥ 85 % de líneas, pruebas E2E y evaluación de usabilidad | **Parcial** | La cobertura y las pruebas E2E cumplen. **No hay evaluación de usabilidad del panel** |

---

## Objetivo 1: agente (Parcial)

**Cumple:**
- **Solo metadatos.** `agent/collectors.py`; lo fija el test `agent/tests/test_event_factory_contract.py`.
- **TLS obligatorio fuera de loopback** (`exigir_https_fuera_de_loopback`, `agent/api_client.py:58-66`), sin `verify=False` en ningún lado.
- **Key individual y revocable.** Se guarda como hash en Redis, se valida contra `agent_id` y `uids` (`auth.autorizar_agente`, 403) y se administra con `scripts/manage_agent_key.py alta|revocar`.
- **Consumo.** CPU media 0,09 % (máximo 0,16 %) y RSS máximo 33,25 MB, en 30 min con 360 muestras (`docs/e75/x3_rnf02.md`).

**No cumple o queda abierto:**
1. **La clave de administración funciona como credencial de agente sin ligadura.** `require_agent_key` (`api/app/scoring/auth.py:179-180`) acepta `SCORING_ADMIN_KEY` y devuelve `None`, y en ese caso `autorizar_agente` no restringe `agent_id` ni `uid`. El agente la usa con `--allow-admin-key` (solo en loopback), y la usan todos los scripts `caso_*` de la demo. El objetivo dice "credencial individual… ligada a su identidad y a los usuarios que monitorea": este camino no la cumple.
   - *Opción A (código, chico):* que `require_agent_key` rechace la admin key cuando `SCORING_STRICT_AUTH=1` (como en la EC2). La demo local no cambia.
   - *Opción B (texto):* declarar la admin key como bypass explícito para la demo local.
2. **Fail-open.** Sin `SCORING_ADMIN_KEY` y sin ninguna agent key provisionada, el nivel agente queda abierto (`auth.py:185-195`). En la EC2 no aplica, porque ahí `SCORING_STRICT_AUTH=1`.
3. **El consumo se midió solo con carga baja**: `--dry-run-enforcement`, 0 eventos `file_*`, sin ráfaga tipo `demo_exfil` y en un único equipo de 16 núcleos lógicos. Con 4 núcleos, el porcentaje normalizado sería ≈ ×4 (todavía < 1 %). El texto debería declarar estas condiciones.

## Objetivo 2: modelo híbrido (No verificable; probablemente Parcial)

**Cumple:**
- Entrenamiento sobre CLUE-LDS (público, CC BY 4.0), con IsolationForest y LSTM AE (`scripts/Fase1`–`Fase6`).
- Benchmark con escenarios inyectados (S1, S2 y S3, con y sin país) y HOLDOUT usado una sola vez, el 2026-10-08 (`data/benchmark/ampliado/manifest.json["holdout_usos"]`).

**Abierto:**
1. **Las metas de la sección `sec:metas-modelo` no están en el repo**: no hay `.tex` del documento ni ningún markdown con ese rótulo. No se puede afirmar que se cumplen; hay que contrastarlas a mano con estas cifras:
   - **DEV, `P_sin`, corte ≥ 70 (nivel ≥ alto)**, de `sesion_metricas_clasificacion_20261016.md` §3:

     | Modelo | Recall | FPR | ROC-AUC |
     |---|---|---|---|
     | Híbrido v1 | 0,36 | 0,08 | 0,84 |
     | Híbrido + decay | 0,25 | 0,06 | 0,77 |
     | IsolationForest | 0,88 | 0,23 | 0,88 |

   - **HOLDOUT, híbrido en producción** (CLAUDE.md, "Estado final de los modelos"):
     - ROC-AUC sin país: S2 0,75-0,80, S3 0,80, S1 0,58-0,68.
     - Recall ≥ alto sin país: **0,12-0,30**. Con país inyectado: ≥ 0,91.
     - FPR ≥ alto: 4 %. Crítico: ~0 %.
   - **Sustitución de cuenta (S1):** ROC-AUC 0,55-0,63, cerca del azar, en todos los modelos.
2. **Si la meta de detección es un recall de alrededor de 0,5 o más sin país, no se cumple.** La detección "con país" sale de un interruptor de ubicación, no del comportamiento (limitación documentada).
3. **Precisión con prevalencia real.** Con prevalencia ≤ 1 %, la precisión a ≥ 70 cae a 2-5 % (`tab_sensibilidad_prevalencia`). Si la meta se expresa en precisión, hay que aclarar la prevalencia.

**Acción:** pegar en el documento la tabla meta contra valor medido. Si alguna meta no se alcanza, reportarlo así, como pide el propio objetivo ("informando… frente a las metas").

## Objetivo 3: puntaje (Cumple)

- Puntaje 0-100 por construcción y umbrales sobre `[0, 100.0001)`.
- Continuidad en Redis (`UserScoringState`) y decaimiento con vida media de 3 días.
- **p95 14,9 ms**, p99 148,9 ms, n = 1000, medido extremo a extremo desde el cliente en loopback (`scripts/analysis/bench_rnf01_resultado.json`). El objetivo acota la medición a "entorno local", así que cumple.
- **Salvedades a declarar:**
  - Se midió con Redis en memoria, sin Postgres y con IAM `none`.
  - El envío SMTP con Gemini es síncrono dentro de `POST /eventos` y puede sumar varios segundos en los eventos que notifican. No entró en la medición.
  - No hay test que acote el puntaje a 0-100 sobre la salida de `POST /eventos`.

## Objetivo 4: respuesta graduada (Cumple)

- Catálogo `alertar`, `suspender_proceso`, `terminar_procesos`, `denegar_carpeta` y `terminar_y_denegar` (`agent/enforcement.py`).
- La reanudación de la suspensión persiste entre ejecuciones.
- `/save` → `/deny` → `/restore` desde el respaldo, con `/remove:d` solo como fallback logueado.
- "No reversible" declarado para la terminación de procesos.
- El texto del objetivo ya condiciona la restauración exacta a correr con privilegios de administrador, que coincide con lo observado en vivo (`informes_codigo_e75/18_en_vivo.md`).
- **Salvedades menores:**
  - Los tests de ACL usan un `subprocess.run` falso: `icacls` real solo se probó a mano.
  - La reanudación busca procesos por ejecutable y estado STOPPED, sin volver a verificar el marcador.
  - El fallback del agente sin `accion_id` conserva el mapeo viejo (`alto→terminar_procesos`).

## Objetivo 5: panel (Cumple)

- Explicación por evento y del score actual (`UserScoreCard.tsx` y `UserDetailPage.tsx`).
- Umbrales, acciones, notificaciones y aprendizaje se leen de Redis en cada evento.
- **Salvedades a declarar:**
  - La explicación cubre solo IsolationForest (RNF-11 Parcial).
  - Las credenciales SMTP son variables de entorno y cambiarlas requiere reiniciar la API.
  - No se pueden agregar ni quitar niveles desde la UI.

## Objetivo 6: reentrenamiento (Parcial)

**Cumple:**
- Pipeline en subprocesos de SO (`reentrenamiento_scheduler.py`, `asyncio.create_subprocess_exec`).
- Gate de no inferioridad: AUC ≥ vigente − 0,02 y FPR ≤ vigente + 0,01 (`metricas_service.py`), con fail-safe y respaldo/restauración de artefactos.
- Período de aprendizaje configurable (default 20, rango 1-1000).
- Migración 010 aplicada el 2026-10-10 (`informes_codigo_e75/21_cifras_finales.md` §6; CLAUDE.md todavía la da por pendiente, así que está desactualizado en ese punto).

**No cumple o queda abierto:**
1. **Nunca se promovió un modelo genuinamente nuevo producido por Fase1-6.** Solo se demostró el gate contra sí mismo (promueve) y contra `artifacts_v2` (rechaza). La única corrida automática real (id = 15, 2026-08-25) se hizo con el criterio viejo y no promovió. El mecanismo existe; el camino de promoción completo no tiene evidencia.
2. **"Periódico" no se puede activar desde el panel.** `ThresholdsConfigPage` edita `periodo_dias` y `ventana_horaria`, pero no `reentrenamiento_automatico`: el campo solo existe en `types/schemas.ts` y en `AuditoriaPage`. Con el flag en `False` (el default), el período no tiene efecto. Hoy solo se activa con `PUT /config/reentrenamiento` directo.
   - *Opción:* agregar un checkbox en el formulario de reentrenamiento (frontend, chico).
3. **En la EC2 el scheduler está apagado** (`SCORING_DISABLE_SCHEDULER=1`) y los notebooks no se despliegan: el reentrenamiento periódico solo corre en local.

## Objetivo 7: seguridad (Parcial)

**Cumple:**
- TLS con certificado verificado (Caddy con ACME en la EC2, `requests` con `verify=True`).
- Token de sesión opaco de 8 h con logout real (`auth.crear_sesion` y `POST /auth/logout`). El navegador no recibe ninguna key.
- Agent key ligada a `agent_id` y `uids`.
- mTLS declarado como extensión.

**No cumple o queda abierto:**
1. **El bypass de la admin key en el nivel agente** (mismo punto 1 del objetivo 1) contradice "credencial individual ligada…".
2. **En loopback se acepta `http://`** (demo local). Es coherente con "fuera de loopback", pero el objetivo no lo acota: conviene agregar "en el despliegue".
3. **Fail-open en local** sin keys configuradas (documentado como simplificación de desarrollo).
4. Las sesiones vencidas sin uso quedan en Redis hasta la próxima lectura (no hay TTL nativo). Ya no autorizan nada, así que es menor.

## Objetivo 8: Ley 25.326 y normativa laboral (No verificable en el repo)

- **El análisis no está en el repo.** El grep de "25.326" solo encuentra menciones en `informes_codigo_e75/05_objetivos.md` y en dos documentos de infraestructura. Si está en el documento LaTeX, este punto se cierra ahí.
- **Controles implementados** (pueden citarse como "implementados en el prototipo"):
  - minimización: solo metadatos, sin contenido, pantalla ni teclado;
  - enforcement acotado a `DEMO_ROOT`;
  - autenticación por niveles y auditoría de cambios de configuración (RF-17);
  - cadena de hashes sobre `eventos_crudos` (migración 007);
  - período de aprendizaje con acción atenuada;
  - prompt de Gemini delimitado, saneado y truncado, con la key en header (`notifications.py:30-37`).
- **Controles requeridos para producción que el prototipo no tiene** (el texto debe listarlos como no implementados):
  1. **Seudonimización:** `uid` = `hostname-usuario` se guarda crudo en Redis, en `eventos_crudos` y en `historial_scores`. Los módulos de anonimización se eliminaron.
  2. **Retención:** `eventos_crudos` crece sin límite y no hay poda (`sql/005_create_eventos_crudos.sql:23`, "DEFERIDO").
  3. **Transferencia a un tercero y al exterior:** el bloque `<datos>` que se manda a Gemini incluye el **`uid` sin seudonimizar** y los nombres de archivo y proceso de los eventos (`notifications.py:232-240`). Supabase está en `sa-east-1` y la EC2 en `us-east-2`.
  4. Aviso o consentimiento informado al empleado, y política de uso (normativa laboral). No hay nada en el sistema.
  5. Registro de accesos a los datos personales: el panel no audita lecturas, solo cambios de configuración.
  6. Derechos de acceso, rectificación y supresión: `DELETE /usuarios/{uid}` borra Redis, pero **no** `eventos_crudos` ni `historial_scores`.
- *Opción barata (código, chico):* seudonimizar `uid` dentro del bloque `<datos>` de Gemini (por ejemplo `u-<hash corto>`). El mail ya lleva el uid en su bloque fijo.

## Objetivo 9: pruebas (Parcial)

**Cumple:**
- **Cobertura de líneas:** API **93,91 %** y agente **89,34 %** (`scripts/cobertura_local.ps1`, `informes_codigo_e75/21_cifras_finales.md` §5). Cada componente supera el 85 %.
- **Extremo a extremo:** `api/tests/test_e2e_pdp_pep.py`, que va del agente real a la API real con modelos reales y enforcement con efectos falsos. Además, los scripts de demo `ensayo_demo_pep.py` y `demo_exfil.py`.

**No cumple o queda abierto:**
1. **No hay evaluación de usabilidad del panel.** RNF-15 dice textualmente "sin evaluación heurística formal documentada" (`docs/requerimientos/requerimientos_v7_5_para_latex.md:133`). La "revisión del dashboard en AWS" (`08c7cad`) es una verificación funcional contra requerimientos, no de usabilidad. **Es el único incumplimiento claro y sin ambigüedad de toda la lista.**
   - *Opción mínima, sin código:* evaluación heurística de Nielsen (10 heurísticas × pantallas, con severidad 0-4) y/o un SUS con 3-5 usuarios sobre 4-5 tareas (ver riesgo de un usuario, explicar por qué, cambiar un umbral, cambiar una acción, revisar la auditoría). Guardarlo en `docs/frontend/evaluacion_usabilidad.md`.
2. **El CI no mide el 85 %.** El job `api` corre sin artefactos, con umbral de 74 % combinado. La evidencia del 85 % es local (`cobertura_local.ps1`). Alcanza si el texto dice "medida localmente con los artefactos de modelo".
3. **El frontend no tiene tests**, aunque el objetivo solo exige cobertura en la API y el agente.
4. **Las pruebas E2E corren in-process**: no cubren HTTP real, TLS, auth por agent key ni `icacls` real.

---

## Prioridad sugerida

| Prioridad | Tarea | Tipo | Esfuerzo |
|---|---|---|---|
| 1 | Evaluación de usabilidad (obj. 9) | Documento | ½-1 día |
| 2 | Tabla de metas contra lo medido (obj. 2) | Documento | Chico |
| 3 | Análisis de la Ley 25.326 con la lista de controles faltantes (obj. 8), si todavía no está en el LaTeX | Documento | Medio |
| 4 | Rechazar la admin key en el nivel agente con `SCORING_STRICT_AUTH=1`, o declararla como bypass de demo (obj. 1 y 7) | Código o texto | Chico |
| 5 | Checkbox `reentrenamiento_automatico` en el panel (obj. 6) | Frontend | Chico |
| 6 | Seudonimizar `uid` en el prompt de Gemini (obj. 8) | Código | Chico |
| 7 | Declarar en el texto: promoción real sin ejercitar, consumo medido con carga baja, latencia con Redis en memoria | Texto | Chico |
