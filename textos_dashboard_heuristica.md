# Textos del dashboard — evaluación heurística (Nielsen)

Rama: `fix/textos-dashboard-heuristica` (desde `analysis/curva-umbral-pfi75`). Solo `frontend/src/`. Sin commits.
Verificación: `npm run lint` (exit 0) y `npm run build` (OK, solo el aviso previo de tamaño de chunk).

## Verificaciones pedidas

### Punto 6 — "Borrar usuario (demo)"
**Ya pedía confirmación** (`window.confirm`, `UserDetailPage.tsx`). No existe un componente de diálogo en el repo. Como el pedido solo mandaba agregar un modal si NO pedía confirmación, **no se agregó modal**. Solo cambió el texto:
- Antes: `Borrar todos los datos de "<uid>" (Redis + historial en Postgres)? No se puede deshacer.`
- Ahora: `¿Borrar todos los datos de "<uid>" (estado actual e historial)? No se puede deshacer.`

Si se quiere un modal propio en lugar de `window.confirm`, es un cambio aparte (habría que crear el componente).

### Punto 7 — error cuando la API rechaza umbrales
Cómo estaba:
- **400** (rangos inválidos, conjunto de niveles, etc.): la API manda `detail` como string → `ApiError.message` → `ThresholdsForm` lo mostraba en el bloque rojo. **Se veía bien.** Además, Zod valida en el cliente antes de enviar los casos de solape/huecos.
- **422** (validación Pydantic): `detail` llega como **lista de objetos**; `new ApiError(status, lista)` lo convertía en **"[object Object]"**. Se perdía el mensaje.
- **403**: se mostraba una frase de desarrollador (`Falta configurar VITE_SCORING_ADMIN_KEY en frontend/.env…`).

Cambios: `api/client.ts` suma `detailToMessage()` (string → tal cual; lista → `msg` unidos con "; "; otra cosa → `statusText`), usado en los dos `throw` de error. No cambia llamadas, headers ni schemas. El 403 se reescribió (ver tabla).

## Decisiones que tocan el límite del pedido (para confirmar)
1. **`schemas.ts`**: se cambiaron solo los `message:` de Zod (tildes y lenguaje de operador). La validación no cambió. Se importa `nivelLabel` ahí para mostrar "Crítico" en vez de `critico` en los mensajes de rango.
2. **`client.ts`**: toque mínimo del punto 7 (formato del error, no la llamada).
3. **`nota` de reentrenamiento**: llega desde la API con `reentrenamiento_automatico=False` y `app.scoring.reentrenamiento_scheduler` (`schemas.py`). No se tocó la API: el front dejó de mostrar `nota` y muestra un texto fijo equivalente.
4. **Punto 4 (explicación)**: la explicación llega **estructurada** (`feature`, `z_score`, `direccion`), así que se hizo. El campo `motivo` sí llega armado por la API; **no se tocó**.
5. Se quitó la clase `capitalize` de los rótulos de nivel (ahora `nivelLabel()` ya capitaliza y pone la tilde).

## Cambios por archivo (viejo → nuevo)

**`lib/formatFecha.ts` (nuevo)**: `formatFechaHora()` → `toLocaleString('es-AR')` ("28/8/2026, 14:32:39"; vacío → "—"; inválido → el valor original). `formatFecha()` → `2026-08-28` → `28/8/2026` sin desfase de zona.

**`lib/featureLabels.ts` (nuevo)**: etiquetas `n_events` → Cantidad de eventos, `n_distinct_types` → Variedad de tipos de evento, `n_distinct_countries` → Países distintos, `n_file_events` → Eventos de archivos, `n_login_events` → Eventos de autenticación, `avg_hour` → Hora promedio, `off_hours_ratio` → Actividad fuera de horario, `type_entropy` → Diversidad de la actividad; y `por_encima/por_debajo` → "por encima/debajo de lo habitual".

| Archivo | Antes | Ahora |
|---|---|---|
| `UsersListPage` | Última actividad en ISO crudo | `formatFechaHora()` |
| `UsersListPage` | opciones del filtro `critico` | `nivelLabel()` → "Crítico" |
| `AlertsPage` | Última actividad en ISO crudo | `formatFechaHora()` |
| `UserDetailPage` | `Últimos hasta 20 eventos evaluados… (RF-09)… no reemplaza a ninguno de los dos.` | `Últimos eventos evaluados para este usuario, del más reciente al más antiguo. Complementa al score actual y al histórico diario de arriba.` |
| `UserDetailPage` | columna `Timestamp` con `toLocaleString()` | `Fecha y hora` con `formatFechaHora()` |
| `UserDetailPage` | explicación `n_events ↑ 2.31` | `Cantidad de eventos por encima de lo habitual` (sin valor z) |
| `UserDetailPage` | confirm con Redis/Postgres | ver punto 6 |
| `UserScoreCard` | `n_events por encima de lo habitual (z=2.31)` | `Cantidad de eventos por encima de lo habitual` |
| `UserScoreCard` | fecha de confirmación `toLocaleString()` | `formatFechaHora()` |
| `AccionesForm`, `ThresholdRangeEditor`, `NotificacionesForm` | `critico` con `capitalize` → "Critico" | `nivelLabel()` → "Crítico" |
| `NotificacionesForm` | `el email no tiene formato valido` | `El email no tiene un formato válido.` |
| `NotificacionesForm` | `ese email ya esta en la lista` | `Ese email ya está en la lista.` |
| `RetrainingPeriodForm` | `periodo_dias debe estar entre 1 y 365 dias` | `La periodicidad debe estar entre 1 y 365 días.` |
| `RetrainingPeriodForm` | `ventana_horaria debe tener formato "HH:MM-HH:MM" (24hs)` | `La ventana horaria debe tener formato "HH:MM-HH:MM" (24 hs), por ejemplo 22:00-02:00.` |
| `AprendizajeThresholdForm` | `umbral_usuario_nuevo_total_events debe estar entre…` | `El umbral de aprendizaje debe estar entre 1 y 1000 eventos.` |
| `RetrainingLogForm` | `fecha es obligatoria` / `variacion_metrica es obligatoria` / `actor no puede ser solo espacios` | `La fecha es obligatoria.` / `La variación de métrica es obligatoria.` / `El actor no puede ser solo espacios.` |
| `RetrainingLogForm` | `Postgres no disponible: no se pudo consultar el log.` | `El historial no está disponible en este momento: no se pudo consultar el log.` |
| `RetrainingLogForm` | fecha `2026-08-28` y timestamp con `toLocaleString()` | `formatFecha()` / `formatFechaHora()` |
| `ThresholdsConfigPage` | `Falta configurar VITE_SCORING_ADMIN_KEY en frontend/.env, o no coincide con SCORING_ADMIN_KEY del backend.` | `No se pudo guardar: la clave de administrador del dashboard falta o no es válida. Avisá a quien administra el sistema.` |
| `ThresholdsConfigPage` | `…en aprendizaje (CU-04).` | `…en aprendizaje.` |
| `ThresholdsConfigPage` | `Registro manual de reentrenamientos corridos (Fase4-6): fecha, eventos usados, variación de métrica.` | `Registro manual de los reentrenamientos realizados: fecha, eventos usados y variación de la métrica.` |
| `ThresholdsConfigPage` | `nota` de la API (con `reentrenamiento_automatico=False`, `app.scoring…`) | `Con el reentrenamiento automático desactivado, el reentrenamiento sigue siendo manual; si se activa, el sistema lo dispara solo.` |
| `AuditoriaPage` | `…persistido en Postgres vía POST /config/auditoria.` | `Historial de cambios de configuración: umbrales, acciones, periodicidad de reentrenamiento, notificaciones y umbral de aprendizaje.` |
| `AuditoriaPage` | `Postgres no disponible: no se pudo consultar el historial de auditoría.` | `El historial no está disponible en este momento: no se pudo consultar la auditoría.` |
| `AuditoriaPage` | fecha `toLocaleString()` | `formatFechaHora()` |
| `HistorialUsuariosPage` | `uids con historial diario cerrado en Postgres. Puede diferir del listado operacional (Redis): un uid reseteado…` | `Usuarios con historial diario cerrado. Puede diferir del listado principal: un usuario reiniciado conserva su historial acá.` |
| `HistorialUsuariosPage` | `Postgres no disponible: no se pudo consultar el historial.` | `El historial no está disponible en este momento: no se pudo consultar.` |
| `HistorialUsuariosPage` | `No hay usuarios con historial en Postgres.` | `No hay usuarios con historial.` |
| `SystemHealthPage` | tarjetas `Redis` / `Postgres` | `Estado en vivo` / `Historial` |
| `SystemHealthPage` | `OK (modo fake)` / `No configurado (dev)` | `OK (modo de prueba)` / `No configurado` |
| `SystemHealthPage` | pastilla con `healthy` / `degraded` crudos | `Saludable` / `Degradado` |
| `RiskTimeline` | eje X y tooltip con fecha ISO | `formatFecha()` (el punto "Actual" queda igual) |
| `schemas.ts` | `umbrales debe tener entre 3 y 6 niveles` | `Debe haber entre 3 y 6 niveles de riesgo.` |
| `schemas.ts` | `el umbral del primer nivel debe empezar en 0` | `El primer nivel debe empezar en 0.` |
| `schemas.ts` | `rango invalido en critico: [a, b)` | `Rango inválido en Crítico: desde a hasta b.` |
| `schemas.ts` | `los rangos deben ser contiguos… (alto=70 != critico=80)` | `Los rangos deben ser contiguos, sin huecos ni solapes: Alto termina en 70 pero Crítico empieza en 80.` |
| `schemas.ts` | `el umbral del ultimo nivel debe cubrir hasta >=100` | `El último nivel debe llegar hasta 100 o más.` |
| `schemas.ts` | `acciones debe tener entre 3 y 6 niveles` | `Debe haber entre 3 y 6 niveles con acción asignada.` |
| `api/client.ts` | `detail` lista → "[object Object]" | mensajes de `msg` (ver punto 7) |

## Verificación final (grep sobre `frontend/src`)
- Palabras del punto 1 (`Critico`, `restriccion`, `revision`, `periodica`, `invalido`, `valido`, `dias`, etc.) sin resultados en texto visible. Quedan solo `ultimoHigh` (nombre de variable) y un comentario ("confirmacion… sesion").
- `RF-`, `CU-`, `Fase`, `Postgres`, `Redis`, `POST /`, `PUT /`, `VITE_`, `reentrenamiento_automatico`, `app.scoring`: sin resultados en texto visible. Quedan solo comentarios, nombres de variable de entorno/tipos (`vite-env.d.ts`, `client.ts`, `dashboardAuth.ts`) y el campo `reentrenamiento_automatico` del schema Zod.

## No incluido (fuera del pedido, por si se quiere una segunda pasada)
- `accion_id` crudos (`terminar_y_denegar`, `alertar`) en tablas y avisos; hoy solo `AccionesForm` los traduce.
- Rótulos en inglés/técnicos: "Risk score", "UID".
- `AuditoriaPage` muestra el diff con claves y JSON crudos (`critico`, `terminar_procesos`).
- Nombres de artefactos en "Estado del sistema" (claves tal cual vienen de la API).
- Texto de `motivo` (viene armado por la API).
