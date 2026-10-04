# Cierre v7.2 — requerimientos, casos de uso e historias de usuario

Rama `docs/requerimientos-v7-2` (desde `fix/alineaciones-pfi75`). Sin commit ni push. Código sin tocar.

**Entregables**
- `docs/requerimientos/Requerimientos_CasosDeUso_HistoriasUsuario_v7_2.docx` (copia del v7; el original quedó intacto, mismo SHA-256).
- `docs/requerimientos/requerimientos_v7_2_para_latex.md` (30 RF, 13 RNF, 4 CU, 16 HU; textos literales del docx, verificados celda por celda).
- Este archivo.

**Punto de partida**: el `.docx` del repo ya era la v7.1 por dentro (portada "Versión 7.1 — 3 de octubre de 2026"; D1–D27 de `docs/verificacion/00_resumen.md` ya aplicadas). La v7.2 cierra lo que seguía abierto más tres correcciones nuevas.

## 1. Cambios aplicados

| # | Dónde | Cambio | Origen del texto |
|---|---|---|---|
| 1 | Portada | "Versión 7.1 — 3 de octubre de 2026" → "Versión 7.2 — 4 de octubre de 2026" | Pedido |
| 2 | Anexo A | Fila nueva **v7.2** (mismo formato que v7.1) | **Redactado por mí — revisar** |
| 3 | RF-07 | Se agrega: "Mapeo por defecto: bajo, medio y alto → alertar; crítico → terminar_y_denegar (configurable, RF-14)." | **Redactado por mí — revisar** (mapeo tomado de `alineaciones_pfi75.md` y confirmado en Redis por `redis_alineado_pfi75.md`; no hizo falta `[[MAPEO PENDIENTE]]`) |
| 4 | RF-18 (§2 y matriz §6) | Estado "Implementado — la ventana horaria es informativa" → "Implementado — el planificador solo dispara dentro de la ventana horaria configurada" | **Redactado por mí — revisar**. Evidencia: `reentrenamiento_scheduler.py:187`, `debe_reentrenar` devuelve `False` si `not _dentro_de_ventana(...)` |
| 5 | CU-01 paso 4 (C13) | Agrega el enriquecimiento opcional de rol/departamento vía IAM: solo si hay proveedor configurado (por defecto `IAM_PROVIDER=none`), con caché y fail-safe; contexto mostrado, no variable del modelo | Propuesta de C13 en `00_resumen.md` §6, ampliada con lo pedido |
| 6 | CU-02 flujo alt. 3a (C14) | "La clave de administrador no es válida: la API rechaza la operación. La sesión del dashboard es solo un control de la interfaz (HU-14); la autorización real la valida la API con la clave." | Propuesta de C14 ("aclarar que la sesión es un gate de UI y la API valida la clave"), redacción mía |
| 7 | Anexo B, viñeta de prioridades (D28/C15) | Pasa de "solo están confirmadas las de RF-18 a RF-22" a: prioridades de RF-01..17 asignadas por criterio del autor según su aporte al ciclo detectar→decidir→actuar, sin respaldo de la v6; se pide revisar RF-16 (Alta) y RF-06 (Media) | **Redactado por mí — revisar**. `00_resumen.md` D28 solo dice "Confirmar o sacar la nota", no trae texto |

**Sin cambio (verificado)**
- **RF-19**: el docx no contiene "anonimizados"; su nota ya dice que los datos de producción no se anonimizan. El código lo respalda: no existen `api/app/security/` ni `api/security/` (`alineaciones_pfi75.md`, Tarea 4a) y `uid` se guarda crudo en `eventos_crudos` (`005_create_eventos_crudos.sql:9`). El grep de `anonim` en `api/app/scoring` solo encuentra ese comentario del SQL.
- **Resumen de la matriz (§6)**: "30 RF — 28 Implementado, 2 Parcial…" sigue coherente con los estados de las tablas; no se tocó.

**Verificación del docx**: diff de texto v7→v7.2 limitado a las 7 líneas de arriba; mismas 14 tablas; zip íntegro; convertido a PDF con LibreOffice (16 páginas): portada y Anexos A/B se ven con el formato original (estilos, sombreado alterno de la tabla).

## 2. Para tu revisión / pendientes que noto

- Anexo A todavía rotula la v7 como "v7 (esta)"; ahora la última es la v7.2. No lo cambié (no estaba pedido).
- La "Nota sobre esta versión" de la portada sigue diciendo "reconstruida… sin el archivo v6 a la vista"; no se tocó.
- **Divergencia agente/API en el mapeo**: el agente conserva el fallback `alto→terminar_procesos` cuando la API no manda `accion_id` (`agent/enforcement.py:64`, `NIVEL_TERMINAR_PROCESO="alto"`). El documento describe el mapeo de la API; en ese caso borde el agente actuaría distinto. No se menciona en el docx.
- Notificaciones por correo: el default es solo `medio` (`NOTIF_NIVELES_DEFAULT`); no lo incluí en RF-07 para no mezclar con RF-15.

## 3. Equivalencias documento del 50 % → v7.2

Fuente del 50 %: `docs/general/requerimientos_funcionales_50porciento.md` (IDs viejos RF-01..27, RNF-01..12, HU-01..14). Mapeo por contenido; **[I]** = inferido (el requerimiento viejo se reparte, se fusiona o desaparece).

### 3.1 Requerimientos funcionales

| ID 50 % | Idea del requerimiento viejo | ID v7.2 | Nota |
|---|---|---|---|
| RF-01 | Capturar procesos y archivos con metadatos de contexto | RF-01 | v7.2 suma aplicaciones y red; aclara qué no se captura |
| RF-02 | Enviar cada evento por canal seguro, sin cola local | RF-02 | Se invierte: v7.2 exige clave por agente **y buffer local**; el canal cifrado pasa a RNF-13 (no implementado) |
| RF-03 | Seguir monitoreando si falla el envío | RF-02 [I] | Cubierto por el buffer local de RF-02 y por RNF-05 |
| RF-04 | Recuperar historial y línea base al recibir el evento | RF-04 [I] | v7.2 RF-04: continuidad entre sesiones + decaimiento; la línea base personal aparece en CU-01 paso 3 |
| RF-05 | Score dinámico con el modelo entrenado | RF-03 | Modelo híbrido IsolationForest + LSTM |
| RF-06 | Decaimiento temporal | RF-04 | |
| RF-07 | Comparar contra el umbral de "alto riesgo" | RF-05, RF-06 [I] | Umbral binario reemplazado por niveles (RF-05) y regla de piso (RF-06) |
| RF-08 | Responder con acción mapeada por nivel | RF-07, RF-08 | RF-07 la respuesta y el mapeo; RF-08 el catálogo de acciones |
| RF-09 | Registrar evento con score y acción | RF-09 | v7.2 precisa qué vive en Redis y qué en Postgres |
| RF-10 | Ejecutar la acción localmente sin re-login | RF-10 | |
| RF-11 | Confirmar la ejecución a la API | RF-10 | v7.2 funde ejecución y confirmación |
| RF-12 | Dashboard: listado de usuarios con score | RF-16 | **Cambio de número**: RF-12 en v7.2 es la edición de umbrales |
| RF-13 | Modificar umbral o definir regla (nivel → acción) | RF-12, RF-13, RF-14 | Se divide: umbrales, cantidad de niveles, acción por nivel |
| RF-14 | Enviar la política por endpoint dedicado | RF-12 / RF-14 [I] | Sin ID propio: pasó a detalle de implementación |
| RF-15 | Validar consistencia de la política | RF-12, RF-14 [I] | Validación de rangos en RF-12, de acciones en RF-14; CU-02 paso 4 |
| RF-16 | Aplicar la política sin reiniciar | RNF-07 [I] | También CU-02 paso 6 y postcondición |
| RF-17 | Historial de versiones de políticas | RF-17 | v7.2: log append-only; sin numeración ni restauración |
| RF-18 | Periodicidad y ventana horaria | RF-18 | |
| RF-19 | Recopilar eventos desde el último entrenamiento | RF-19 | Anonimización retirada (ya lo decía la nota del 50 %) |
| RF-20 | Reentrenar en proceso aislado | RF-20 (y RNF-10) | v7.2 RF-20 agrega el planificador |
| RF-21 | Validar el modelo nuevo contra el vigente | RF-21 | |
| RF-22 | Log de reentrenamientos | RF-22 | v7.2 suma "actor" y carga manual |
| RF-23 | Agente reporta desde la instalación | RF-23 [I] | v7.2 RF-23 es el alta automática al primer evento; lo de la instalación queda en RF-01 |
| RF-24 | Detectar usuario sin línea base | RF-24 | Umbral de eventos configurable en runtime (sin componente de días) |
| RF-25 | Política permisiva en aprendizaje | RF-25 | Solo atenúa la acción a "alertar"; recurso sensible exceptuado |
| RF-26 | Dashboard de usuarios en aprendizaje | RF-26 | |
| RF-27 | Transición automática | RF-27 | |

### 3.2 Requerimientos no funcionales

| ID 50 % | Categoría y tema | ID v7.2 | Nota |
|---|---|---|---|
| RNF-01 | Rendimiento (score sin demora perceptible) | RNF-01 | Sigue "No verificable" |
| RNF-02 | Rendimiento (sondeo configurable, bajo consumo) | RNF-02 | v7.2 lo recategoriza como Eficiencia y pierde "frecuencia configurable" |
| RNF-03 | Seguridad (escrituras con clave de API) | RNF-03 | v7.2 suma el inicio de sesión del dashboard |
| RNF-04 | Seguridad (el agente no decide) | RNF-04 | |
| RNF-05 | Confiabilidad (falla transitoria no interrumpe) | RNF-05 | v7.2 detalla buffer, TTL y circuit breaker |
| RNF-06 | Confiabilidad (acciones reversibles) | RNF-06 (y RF-11, HU-04) [I] | |
| RNF-07 | Escalabilidad (multiusuario concurrente) | — [I] | Sin equivalente en v7.2; el RNF-07 actual es otra cosa (configurabilidad) |
| RNF-08 | Mantenibilidad (política modificable sin reiniciar) | RNF-07 | **Cambio de número** |
| RNF-09 | Usabilidad (indicadores visuales de nivel) | — [I] | Sin equivalente; RF-16 cubre el listado con nivel pero no el requisito visual. El RNF-09 actual es integridad |
| RNF-10 | Disponibilidad (reentrenamiento aislado) | RNF-10 | Recategorizado como Aislamiento |
| RNF-11 | Explicabilidad | RNF-11 | |
| RNF-12 | Portabilidad (Windows) | RNF-12 | |

### 3.3 Historias de usuario

| ID 50 % | Título viejo | ID v7.2 | Nota |
|---|---|---|---|
| HU-01 | Capturar eventos con contexto | HU-01 | |
| HU-02 | Enviar eventos a la API en tiempo real | HU-01 [I] | Criterios 1 y 2 de HU-01 (llegan a la API; buffer ante caída) |
| HU-03 | Score dinámico con decaimiento | HU-02 | **Cambio de número** |
| HU-04 | Ejecutar la restricción localmente | HU-03 | **Cambio de número** |
| HU-05 | Listado de usuarios con score | HU-05 | |
| HU-06 | Modificar o crear regla de umbral/política | HU-06 | |
| HU-07 | Historial de versiones de políticas | HU-07 | v7.2 suma notificaciones por correo |
| HU-08 | Periodicidad y ventana de reentrenamiento | HU-08 | |
| HU-09 | Reentrenar sin afectar producción | HU-09 | |
| HU-10 | Log de reentrenamientos | HU-10 | |
| HU-11 | Marcar usuario nuevo en aprendizaje | HU-11 | |
| HU-12 | Usuarios en calibración en el dashboard | HU-12 | v7.2 suma ajustar el umbral |
| HU-13 | Transición automática | HU-13 | |
| HU-14 | Autenticar operaciones con clave de API | HU-14 | |

### 3.4 IDs v7.2 sin origen en el documento del 50 %

- **RF**: RF-11 (revertir acciones; en el 50 % solo existía RNF-06), RF-15 (notificación por correo), RF-28, RF-29 y RF-30 (IAM; v5 en adelante).
- **RNF**: RNF-08 (privacidad), RNF-09 (integridad y trazabilidad), RNF-13 (TLS; v3 en adelante).
- **HU**: HU-04 (revertir acciones), HU-15 (explicación persistida), HU-16 (IAM).
- **CU**: el 50 % ya tenía CU-01 a CU-04; CU-01 cambió de título ("…aislamiento automático del proceso" → "…mitigación automática en el endpoint").
