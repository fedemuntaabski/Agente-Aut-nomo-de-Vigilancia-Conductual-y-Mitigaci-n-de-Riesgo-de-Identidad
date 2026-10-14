# Sesión 2026-10-14: logo UMBRAL y vista "Por qué pasó esto"

Rama: `feature/vista-explicacion-umbral`, creada desde `e75/mejoraVisual`. Sin commit.
Alcance: solo `frontend/` y este documento. No se tocaron `api/`, `agent/` ni los scripts de demo, y no se agregaron dependencias.

## 1. Fase A: diagnóstico

### Endpoints por uid

| Endpoint | Fuente | Granularidad | Qué trae |
|---|---|---|---|
| `GET /usuarios/{uid}/score` | Redis, `scoring:{uid}` | Snapshot del último evento | score, `nivel_sugerido`, `cobertura` (`completa`/`parcial`/`sin_score`), `accion_sugerida`, `motivo`, `explicacion` (top-3 `{feature, z_score, direccion}`), `en_aprendizaje`/`total_events`/`umbral_aprendizaje`, `role`/`department`, `last_confirmacion_*` |
| `GET /usuarios/{uid}/eventos-recientes` | Redis, `scoring:{uid}:eventos` (LTRIM) | Por evento, solo los últimos N | `timestamp`, `tipo`, `risk_score_hibrido`, `nivel_sugerido`, `accion_id`, `detalle`, `explicacion`. **No trae cobertura por evento.** |
| `GET /usuarios/{uid}/historial` | Postgres, `historial_scores` | Por día cerrado (límite 90, máx. 365) | score, nivel, cobertura, acción, explicación y motivo del día |

- **Cap de eventos recientes**: 30 por defecto (`EVENTOS_RECIENTES_LIMITE_DEFAULT`, `config_store.py`), configurable de 1 a 200 con `PUT /config/eventos`. Un cambio solo afecta al próximo LTRIM.
- **Granularidad real**: la línea de tiempo por evento se puede armar, pero solo con los últimos N eventos. Más atrás solo hay datos por día y únicamente de días cerrados; el día en curso no aparece en el historial.
- **Resultado real del enforcement**: el gap A2 está **parcialmente cerrado**, no ausente como se esperaba. Desde la sesión 2026-10-03, `/score` expone `last_confirmacion_accion_id/_estado/_timestamp/_detalle` (estado `ejecutado|sin_cambios|fallido|parcial`, `schemas.py:419`). Tiene tres límites: es solo la **última** confirmación (se pisa en cada una), no está vinculada a un evento de la lista y es lo que **declara el agente**, sin que la API lo verifique.
- **XAI**: `explainability.explicar_features` usa solo las columnas de IsolationForest y calcula el z-score con el scaler de entrenamiento. Por lo tanto la comparación es contra la población de entrenamiento, no contra el historial del propio usuario. Umbral |z| ≥ 1.0, top 3. El LSTM no tiene XAI.
- **Librería de gráficos**: `recharts ^3.9.2` ya estaba instalada (la usa `RiskTimeline.tsx`). No hubo que sumar nada.
- **Niveles y colores**: `useNivelOrden()` → `derivarNivelOrden(umbrales)` ordena los niveles por límite inferior (de 3 a 6, RF-13). `lib/nivelDisplay.ts` asigna el estilo según la posición ordinal, y los colores son las variables CSS `--risk-{low,medium,high,critical,fifth,sixth}-{bg,text,border}` (`index.css`, con variantes oscura y clara).

## 2. Archivos

**Modificados**
- `frontend/src/App.tsx`: el logo reemplaza al ícono `ShieldHalf` con el texto "UEBA Dashboard", y se agrega la ruta `/usuarios/:uid/explicacion`.
- `frontend/src/pages/UserDetailPage.tsx`: solo un `<Link>` "Ver por qué" en la fila superior. La tabla, el histórico y la card de score quedan iguales.
- `frontend/src/lib/nivelDisplay.ts`: export nuevo `nivelCssVar()`. 0 líneas borradas.
- `frontend/src/lib/featureLabels.ts`: diccionario `FEATURE_FRASE` y export `featureFrase()`. 0 líneas borradas.

**Nuevos**
- `frontend/src/components/EventRiskTimeline.tsx`
- `frontend/src/pages/UserExplanationPage.tsx`
- este documento

**Por qué no cambia nada de lo que usan las 6 escenas**: no se tocaron `RiskTimeline`, la tabla de eventos, `RiskBadge`, `CoverageBadge`, `LearningProgressBadge`, banner y toasts (`DemoNotificationsProvider`/`useDemoEvents`) ni `queryConfig` (poll de 2s). En `nivelDisplay` y `featureLabels` solo se agregaron exports; las funciones existentes quedaron byte a byte iguales (verificado con `git diff`, sin líneas `-`). La vista nueva reusa los hooks existentes con las mismas query keys, así que comparte cache y no suma endpoints. En el header, la marca pasa de texto a imagen y el resto de la navbar sigue igual.

## 3. Decisiones y alternativas descartadas

- **Ruta propia en vez de una card dentro del detalle**: una card nueva habría corrido hacia abajo el contenido que muestran las escenas. Decisión del autor: ruta nueva más un botón.
- **Bandas por nivel**: un `ReferenceArea` por cada nivel de `GET /config/umbrales`, ordenados con `useNivelOrden()`. No hay ninguna lista fija de 4 niveles. El color sale de la posición, con el mismo criterio que los badges.
- **Marcadores**: un círculo con el color del nivel por evento, y un rombo con borde si `accion_id` existe y no es `"alertar"`. El tooltip dice "Acción sugerida por el PDP"; nunca "ejecutada".
- **Resultado del agente**: se muestra aparte, rotulado "Último resultado informado por el agente (no verificado por la API)", y solo cuando existe. Se descartó ponerlo en el gráfico porque no hay forma de asociarlo a un evento concreto.
- **Frases del "Por qué"**: diccionario para las 8 features de IsoForest v1, por dirección. Una feature que no esté en el diccionario (por ejemplo del feature set v2) cae a `featureLabel` + "por encima/por debajo de lo habitual", sin frase inventada. El z-score va como dato secundario.
- **Cobertura**: con `completa` se aclara que hay dos modelos y que la explicación cubre solo uno. Con `parcial` se muestra "En calibración" y con `sin_score`, "sin score". El estado de aprendizaje reusa `LearningProgressBadge`.
- **Sin animación** (`isAnimationActive={false}`): con un poll de 2s, la línea se re-animaría en cada refetch.
- **Descartado**: agregar una librería nueva, editar el PNG y agregar endpoints.

## 4. Gaps no resueltos

1. **Enforcement real**: solo existe la última confirmación, declarada por el agente y sin vínculo con un evento. No hay historial de resultados por evento.
2. **LSTM sin XAI**: la explicación cubre solo IsoForest; la vista lo aclara.
3. **Cap de eventos**: la línea de tiempo muestra como máximo los últimos N eventos (30 por defecto). No hay detalle por evento más atrás.
4. **Sin cobertura por evento**: `eventos-recientes` no la trae, así que el aviso de cobertura refleja solo el estado actual.
5. **z-score poblacional**: "de lo habitual" quiere decir "de lo típico en la población de entrenamiento", no "del propio usuario". La vista lo dice en el pie del bloque.
6. **El "Por qué" es del último evento**: cada evento trae su propia explicación en `eventos-recientes`, pero el bloque muestra la del snapshot actual.
7. **Historial diario sin el día en curso**: este dato no se usa en la vista nueva; sigue en el detalle.

## 5. Logo y marca vieja

- El archivo real es `frontend/public/logo_umbral.png` (no `umbral-logo.png` como decía el pedido): 1120×320, RGBA, **fondo transparente** (alpha 0 en las esquinas), no blanco.
- **Problema**: escudo y texto son azul marino, y el tema por defecto es oscuro (`ThemeToggle`, superficie `#0f172a`). Sin contenedor, en modo oscuro el logo casi no se ve.
- **Solución aplicada** (decisión del autor): el PNG sin editar dentro de una pastilla `bg-white rounded-md px-2 py-1`, con `h-8 w-auto` (32 px de alto, unos 112 px de ancho, proporción respetada). Se ve igual en los dos temas.
- **Limitación**: a 32 px, la bajada "confianza continua, después del login" queda ilegible (unos 3 px de alto de letra). Si molesta, la alternativa es una versión recortada (escudo + "UMBRAL"), que requiere editar la imagen y no se hizo.
- **Dónde sigue la marca vieja** (sin cambiar):
  - `frontend/index.html`: `<title>UEBA Dashboard</title>` y `<link rel="icon" href="/favicon.svg">`
  - `frontend/src/lib/desktopNotify.ts:60`: ícono de la notificación de escritorio `/favicon.svg`
  - `frontend/src/pages/ThresholdsConfigPage.tsx:83`: texto "del sistema UEBA"
  - `frontend/src/components/ThemeToggle.tsx`: clave de localStorage `ueba-theme` (interna, no visible)
  - Login (`AdminKeyForm.tsx`): no muestra marca, solo "Acceso a configuración"

## 6. Validación hecha

- `npm run lint` (oxlint): sin errores.
- `npm run build` (`tsc -b && vite build`): en verde. El aviso de chunk mayor a 500 kB ya existía (recharts).
- Esos son los dos pasos del job `frontend` del CI.
- **Prueba de datos contra la API local** (misma sesión, más tarde; API levantada con `SCORING_DISABLE_SCHEDULER=1` contra Redis y Supabase reales). Se verificó la forma de los datos con curl, no la UI en el navegador:
  - `catalogo-acciones-demo`: cobertura `completa`, `critico` 94.5, explicación de 3 features (`n_distinct_countries` z=10.3, …), 30 eventos (cap lleno) con acciones `denegar_carpeta`/`notificar_admin`/`terminar_y_denegar` → muestra rombos.
  - `197608`: cobertura `parcial`, `en_aprendizaje=true`, 8 eventos, todos con `alertar` → solo círculos y aviso "En calibración".
  - Umbrales vigentes: 4 niveles (`bajo/medio/alto/critico`, 0/40/70/90).
  - Ninguno de los dos tiene `last_confirmacion_*`, así que la línea del agente no aparece.
  - Las entradas de `eventos-recientes` de estos uids no traen `explicacion` (son anteriores a A1); la vista no la usa por evento.
  - `197608` figura como `critico` con score 79.4, que cae en la franja `alto`. El punto se colorea por el nivel que decidió la API (`nivel_sugerido`), así que puede verse un punto rojo dentro de la franja naranja. No es un error de la vista: el nivel lo decide la API (regla de piso o umbrales vigentes al momento del evento); conviene tenerlo presente al mostrarlo.

## 7. Checklist de verificación manual para el autor

Levantar la API y el dashboard (`npm run dev`) y revisar:

- [ ] **Logo, modo oscuro**: se ve en una pastilla blanca, sin deformar y alineado con los links de la navbar.
- [ ] **Logo, modo claro**: idem; en claro la pastilla blanca puede verse casi igual al fondo.
- [ ] Alt "UMBRAL" (inspeccionar o desactivar imágenes).
- [ ] Navbar en ancho chico: sigue con scroll horizontal como antes y el logo no se aplasta (`shrink-0`).
- [ ] **Listado de usuarios**: la tabla está igual (orden, acentos de fila, pulso, link del uid).
- [ ] **Detalle de usuario**: aparece "Ver por qué" arriba a la derecha, al lado de "Borrar usuario (demo)", y el resto está igual (card de score, histórico diario, tabla de eventos con sus 7 columnas).
- [ ] Clic en "Ver por qué" lleva a `/usuarios/<uid>/explicacion`; "Volver al detalle" regresa.
- [ ] **Uid con cobertura completa**: badges de nivel y cobertura, gráfico con franjas de color por nivel, aviso "dos modelos… cubre solo el primero".
- [ ] **Uid con cobertura parcial** (usuario nuevo): aviso "En calibración" y el badge "En aprendizaje (n/umbral)" si corresponde.
- [ ] Las **franjas** coinciden en cantidad, rango y color con los umbrales vigentes. Probar cambiando a 3 y a 5 niveles en `/umbrales` (o con `PUT /config/umbrales`) y volver a la vista.
- [ ] **Puntos**: círculo con el color del nivel; **rombo** en eventos con `accion_id` distinto de `alertar` (por ejemplo `terminar_y_denegar` en crítico).
- [ ] **Tooltip**: hora, score, nivel, tipo de evento, "Acción sugerida por el PDP: …". En ningún lado dice "ejecutada" ni "aplicada".
- [ ] Eventos `sin_score` (score nulo): hueco en la línea, sin punto.
- [ ] **Bloque "Por qué"**: frases legibles (por ejemplo "Trabajó con más archivos de lo habitual") con "z = x.x" en gris; sin desviaciones, aparece el mensaje "Ningún indicador se desvió…".
- [ ] **Bloque "Acción"**: "Acción sugerida por el PDP"; la línea del agente aparece solo si hubo confirmación y dice "(no verificado por la API)".
- [ ] Con el poll de 2s, el gráfico se actualiza sin parpadear ni re-animarse mientras corre una escena.
- [ ] Contraste de las franjas en modo claro y en oscuro: se distinguen sin tapar la línea.

## 8. Iteración 2 (mismo día): botón más visible y explicación en lenguaje llano

Pedido del autor después de probar en local: el botón tenía que notarse más y la vista tenía que explicar el porqué, en vez de mostrar números sueltos.

- **Botón** (`UserDetailPage.tsx`): mismo lugar y misma fila (la card de score no se mueve). Ahora es un botón primario relleno (`bg-brand text-white`, mismo estilo que los botones de guardar de `/umbrales`) y el texto pasa a "¿Por qué este nivel?".
- **Card "En resumen"** (nueva, arriba de todo): un párrafo armado solo con campos que ya expone `/score`. Dice el nivel, el puntaje sobre 100 y el límite inferior del nivel (sacado de los umbrales vigentes). Si vino `regla_piso_aplicada`, explica la regla de piso. Después nombra las features que más pesaron, la acción en texto llano y, cuando corresponde, el período de aprendizaje. No hay ningún cálculo de negocio en el frontend.
- **Lectura del gráfico**: una línea que dice desde qué nivel y puntaje arrancó el tramo, en cuál está ahora, cuál fue la mayor suba y con qué evento ocurrió, y cuál fue el pico, si fue más alto que el valor actual. Se arma con `eventos-recientes`. Si el cambio es menor a 5 puntos, se omite.
- **"Señales que se desviaron"**: el `z = x.x` dejó de verse. Cada señal muestra una barra de intensidad y la palabra Algo / Bastante / Muy / Extremadamente. Los cortes son 2, 3 y 5; arrancan en 1, el mínimo que ya exige la API. El z exacto queda en el tooltip (`title`).
- **Tipos de evento y acciones en español**: `tipoEventoLabel` y `accionTexto` (`lib/featureLabels.ts`). Si un valor no está en el diccionario, se muestra tal cual. `accion_sugerida` es el texto descriptivo del nivel y no un id: se usa como fallback solo si falta `accion_id`.
- `hora()` pasó de `EventRiskTimeline.tsx` a `lib/formatFecha.ts` (regla `only-export-components`).
- Validación: `npm run lint` y `npm run build` en verde.
