# Revisión visual del dashboard (2026-10-14)

Rama: `feature/vista-explicacion-umbral`. Pedido del autor: revisar el front entero, visualmente, y proponer mejoras. Además de este informe, se aplicaron los quick wins que cumplían tres condiciones: tamaño chico, cambios solo de presentación y sin mover nada de lo que muestran las 6 escenas de la demo.

## Método

- La UI real se revisó en Chrome contra la API local (puerto 8001, Redis y Supabase reales) y `npm run dev`, con capturas de todas las rutas: `/login`, `/`, `/usuarios/:uid` (`catalogo-acciones-demo`, crítico con cobertura completa), `/usuarios/:uid/explicacion` (ese uid y `197608`, parcial y en aprendizaje), `/historial`, `/alertas`, `/umbrales`, `/auditoria` y `/salud`. Se miró el tema oscuro en todas; el tema claro, en el listado y en la explicación.
- En paralelo se leyó el código de cada página.
- **No se verificó el ancho móvil**: la ventana de Chrome estaba maximizada y no aceptó el cambio de tamaño. Lo que se dice sobre móvil sale de leer el código.
- No se tocó nada destructivo: ni "Borrar usuario" ni ningún guardado en `/umbrales`.

Esfuerzo: S (< 1 h), M (medio día), L (más). "Escenas" = la pantalla aparece en el guion de la demo y conviene no moverla sin ensayar.

## Quick wins aplicados

| # | Pantalla | Problema | Cambio | Archivo |
|---|---|---|---|---|
| Q1 | Login | Cualquier fallo (red, CORS, 5xx) mostraba "Usuario o contraseña inválidos". Pasó en esta misma sesión: la pestaña abierta en `127.0.0.1:5173` quedaba bloqueada por CORS (la API solo acepta `localhost:5173`) y parecía un problema de contraseña. | Ahora el mensaje distingue tres casos: 401 (credenciales), otro status de la API, o sin conexión, y en este último indica revisar `VITE_API_URL`/`SCORING_CORS_ORIGINS`. | `pages/LoginPage.tsx`, `components/AdminKeyForm.tsx` |
| Q2 | Explicación, gráfico | El eje Y mostraba **"100.0001"**: el último nivel termina en 100.0001 y la franja extendía el dominio. | Las franjas se cortan en 100 y el eje usa ticks fijos 0/25/50/75/100. | `components/EventRiskTimeline.tsx` |
| Q3 | Explicación, gráfico | El rótulo "Crítico" quedaba tapado por el último punto. | Los rótulos de franja pasan afuera, a la derecha del área (margen derecho de 56 px). | `components/EventRiskTimeline.tsx` |
| Q4 | Explicación, resumen | `197608`: "nivel **Crítico**, puntaje 79, ese nivel empieza en 90", sin más contexto. La frase de la regla de piso solo justifica "alto", no "crítico". El nivel se fijó el 28/8 con otra configuración de umbrales. | Si el puntaje cae en otra franja que el nivel informado, se agrega: "Con los umbrales vigentes, un puntaje de 79 cae en la franja Alto. El nivel Crítico lo decidió la API al llegar el último evento (fecha), con la regla de piso o con la configuración de umbrales de ese momento. Se recalcula con el próximo evento." Solo compara para redactar; el nivel lo sigue decidiendo la API. | `pages/UserExplanationPage.tsx` |
| Q5 | Historial, Auditoría, Estado del sistema | Cada página armaba su título distinto (`h1` suelto, descripción en `text-xs` o `text-sm`, sin ícono), mientras que Usuarios y Umbrales usan `PageHeader`. | Las tres usan `PageHeader` (ícono igual al de la navbar, título y descripción). En Estado del sistema se agregó una descripción que antes no tenía. | `pages/HistorialUsuariosPage.tsx`, `pages/AuditoriaPage.tsx`, `pages/SystemHealthPage.tsx` |
| Q6 | Pestaña del navegador | El título seguía siendo "UEBA Dashboard" y el idioma `lang="en"`. | El título pasa a "UMBRAL" y el idioma a `lang="es"`. No hay scripts que dependan del título viejo (verificado por grep). | `index.html` |

Validación: `npm run lint` y `npm run build` en verde. Las capturas posteriores confirman Q2 a Q5. Q1 se verificó por código: el caso CORS reproduce un `fetch` rechazado, que no es `ApiError`.

### Segunda tanda (mismo día, aprobada por el autor)

| # | Hallazgo | Cambio | Archivo |
|---|---|---|---|
| Q7 | P1-1, listado: nivel y score que no coinciden | Si el score cae en otra franja que el nivel, aparece un ícono `Info` junto al score con tooltip ("con los umbrales vigentes este puntaje cae en X; el nivel Y lo decidió la API…"). El helper `franjaDeScore()` es compartido con el aviso Q4. | `pages/UsersListPage.tsx`, `lib/nivelDisplay.ts` |
| Q8 | P1-2, detalle: tabla de eventos con ids crudos | Tipo en español ("Abrió una aplicación") y acción con etiqueta corta ("Terminar y denegar"); el id técnico queda en el tooltip. `ACCION_LABEL` se movió de `AccionesForm` a `lib/featureLabels.ts` (`accionLabel`) para que haya un solo diccionario. | `pages/UserDetailPage.tsx`, `lib/featureLabels.ts`, `components/AccionesForm.tsx` |
| Q9 | P2-1, listado: columna Acción de 3 renglones | Texto en `text-xs`, con el texto completo en el tooltip. **Parcial**: `GET /usuarios` no trae `accion_id`, solo el texto descriptivo, así que no se puede mostrar la etiqueta corta sin tocar la API. Las tildes faltantes siguen pendientes del lado API. | `pages/UsersListPage.tsx` |

Las tres tocan pantallas que aparecen en las escenas (no cambia el layout, sí el texto): **ensayar el guion antes de la próxima demo**.

### Tercera tanda (mismo día, aprobada por el autor)

| # | Hallazgo | Cambio | Archivo |
|---|---|---|---|
| Q10 | P3-2/P3-3, colores del gráfico | Cada franja lleva un borde con su color `-border` (en oscuro, medio y alto tenían rellenos casi iguales). Los puntos usan tokens nuevos `--risk-*-dot`: en oscuro, igual al color de texto; en claro, tonos 500 (antes casi negros, y medio y crítico no se distinguían). `nivelCssVar` acepta el tipo `'dot'`. | `index.css`, `lib/nivelDisplay.ts`, `components/EventRiskTimeline.tsx` |
| Q11 | P2-5, Auditoría ilegible | Una línea por campo cambiado, con etiquetas en español: los niveles con `nivelLabel`, las acciones con `accionLabel` y los campos con `CAMPO_LABEL`. Los rangos se muestran como "70 a 90", los booleanos como sí/no y las listas separadas por comas. Un sub-objeto (`notif_niveles`) se abre en una línea por nivel. Valor anterior tachado → valor nuevo. El nombre técnico queda en el tooltip. Sin cambios en la API. | `pages/AuditoriaPage.tsx` |
| Q12 | P2-7, Historial de una columna | Grilla de links (1, 2 o 3 columnas según el ancho), porque `GET /usuarios-historial` solo trae el uid. | `pages/HistorialUsuariosPage.tsx` |
| Q13 | P2-6, Umbrales desparejo | El techo del último nivel se muestra como "100" fijo, de solo lectura (`highFixed`). El valor real (100.0001, la API exige > 100) viaja intacto en el `PUT`, así que ya no se puede guardar un techo inválido desde la UI. Las tres cards del medio pasan a una fila (`lg:grid-cols-3`) y "Acción por nivel" ya no se centra verticalmente (eso dejaba el hueco de arriba). Se sacó "UEBA" de la descripción. | `components/ThresholdRangeEditor.tsx`, `components/ThresholdsForm.tsx`, `pages/ThresholdsConfigPage.tsx` |
| Q14 | P3-6, botón de notificaciones | Estilo neutro igual al de `ThemeToggle`, más un punto verde cuando el permiso está concedido. | `components/NotificationPermissionButton.tsx` |
| Q15 | P2-2, decimales | `formatScore()` (1 decimal) en el listado, la card de score, la tabla de eventos, el tooltip del gráfico y la vista de explicación. Antes había 2 decimales en unos lugares y enteros en otros. | `lib/nivelDisplay.ts` y las vistas que muestran score |
| Q16 | P2-3, histórico casi vacío | Con menos de 2 días cerrados, la card muestra una frase ("Todavía no hay días cerrados…" o "Un solo día cerrado (fecha): score X") en lugar del gráfico de un punto. Con 2 días o más, igual que antes. | `pages/UserDetailPage.tsx` |
| Q17 | Columna "Explicación" de eventos | Usa `featureFrase()` ("Se conectó desde más países de lo habitual"), igual que la vista de explicación, en vez de "Países distintos por encima de lo habitual" en monoespaciado. | `pages/UserDetailPage.tsx` |

**No se aplicaron, a propósito:**
- P1-3 ("Por qué" de la card de score): es lo más visible del detalle en todas las escenas y el botón "¿Por qué este nivel?" ya cubre la necesidad. Queda para después de ensayar.
- P2-4 (encabezado de Alertas): mueve la tabla en una pantalla de las escenas y solo aporta consistencia.

### Cuarta tanda: edición de umbrales (pedido del autor)

| # | Problema | Cambio | Archivo |
|---|---|---|---|
| Q18 | Al escribir "80" en "Alto desde", el "8" intermedio dejaba a Alto por debajo de Medio. El formulario recalculaba el orden de los niveles con cada tecla, las filas se reordenaban y el arrastre de contigüidad iba al vecino equivocado. | (1) El orden de los niveles se deriva una sola vez de la config cargada y queda fijo mientras se edita. (2) Cada campo aplica el valor recién al salir (Tab o click afuera) o con Enter; Esc descarta. (3) Al aplicar se valida que el límite quede entre el del nivel de abajo y el de arriba. Si no, se rechaza con un mensaje ("Alto desde tiene que ser mayor que 40 y menor que 90…") y el campo vuelve a su valor. Así Alto nunca puede quedar por debajo de Medio. La contigüidad automática (el "hasta" del vecino sigue al "desde") se mantiene. | `components/ThresholdRangeEditor.tsx` (`NumeroInput`), `components/ThresholdsForm.tsx` |

Verificado en Chrome, con todo pedido distinto de GET bloqueado durante la prueba (no se guardó nada):
- "80" en Alto desde: a mitad de camino no se movió nada; al aplicar, Medio pasó a "hasta 80".
- "30" en Alto desde + Enter: rechazado con mensaje.
- "95" en Medio hasta: rechazado.
- Esc: descarta lo escrito.

Al recargar, la config real seguía en 40/70/90. La validación del submit (`UmbralesConfigWithRulesSchema`) y la de la API no cambiaron.

**Alertas quedó sin cambiar** a propósito, aunque tiene el mismo problema que Q5: aparece en las escenas y `PageHeader` bajaría la tabla unos 20 px. Ver P2-4.

## Hallazgos pendientes (propuestas)

### P1: afectan la lectura de lo que decide el sistema

1. ~~**Listado: nivel y score que no coinciden a simple vista.**~~ Aplicado (Q7). `FEDE-PC-FEDE` aparece en **Alto** con 48.20, `demo-conexion-red` en **Bajo** con 54.55 y `drift-fase2b-test` en **Medio** con 68.78. Ocurre por lo mismo que Q4 (el nivel se decide por evento, con piso y con los umbrales de ese momento; el score se muestra tal cual), pero en la pantalla principal no hay ninguna pista. Un evaluador lo lee como un bug. *Propuesta*: un ícono de info en la celda cuando el score cae fuera de la franja del nivel, con el mismo texto de Q4 en el tooltip. **S, toca escenas** (aparece en la tabla del listado).
2. ~~**Detalle: tabla de eventos con valores técnicos crudos.**~~ Aplicado (Q8). Las columnas Tipo (`app_disabled`) y Acción (`terminar_y_denegar`) muestran identificadores. Ya existen `tipoEventoLabel()` y `accionTexto()` (`lib/featureLabels.ts`). *Propuesta*: texto en español, con el id en el tooltip. **S, toca escenas** (el guion puede nombrar los ids; confirmar con el autor).
3. **Detalle: el "Por qué" de la card de score es una sola línea de 11 px con todo junto** ("Score combinado ISO/LSTM. Países distintos por encima de lo habitual; …"). *Propuesta*: ahora que existe la vista de explicación, reemplazar esa línea por las frases de `featureFrase()` o sacarla y dejar el botón. **S, toca escenas.**

### P2: consistencia y escaneabilidad

1. **Listado: columna Acción de tres renglones.** Parcial (Q9). El texto descriptivo largo ("Alerta inmediata y restriccion preventiva de permisos hasta revision.") duplica la altura de cada fila. Además le faltan tildes, pero el texto viene de la API (`ACCION_SUGERIDA`, `hybrid_service.py`), así que corregirlas es un cambio del lado PDP. *Propuesta*: mostrar el texto corto de `accionTexto(accion_id)` y el descriptivo en el tooltip, y corregir las tildes en la API. **S + S (API), toca escenas.**
2. ~~**Decimales inconsistentes.**~~ Aplicado (Q15). El listado y el detalle muestran el score con 2 decimales (94.55); la explicación, redondeado (95). *Propuesta*: elegir un formato (entero o 1 decimal) en un helper de `lib/` y usarlo en todo el front. **S.**
3. ~~**Detalle: "Histórico de score" casi vacío.**~~ Aplicado (Q16). Con un solo punto ("Actual"), el gráfico ocupa ~150 px para mostrar un punto suelto. *Propuesta*: con menos de 2 días cerrados, reemplazar el gráfico por una línea de texto ("Todavía no hay días cerrados; el score de hoy es X"). **S, toca escenas.**
4. **Alertas: encabezado propio** (ver Q5). Además, el texto explicativo de 3 líneas en `text-xs` es difícil de leer. *Propuesta*: `PageHeader` con descripción corta y el detalle en un `Info` desplegable. **S, toca escenas.**
5. ~~**Auditoría: diffs en JSON crudo y con nombres internos** (`notif_niveles`, `umbral_usuario_nuevo_total_events`, `{"alto":false,...}`).~~ Aplicado (Q11). *Propuesta*: usar las etiquetas en español que ya tienen los formularios de `/umbrales` y mostrar los cambios como "Medio: ✓ → ✗". **M.**
6. ~~**Umbrales: diseño desparejo.**~~ Aplicado (Q13). La card "Acción por nivel" tiene un espacio vacío arriba, el "Umbral de aprendizaje" ocupa media fila con la otra mitad vacía, y el cierre del último nivel se ve como "hasta 100.0001". *Propuesta*: grilla de 2 columnas pareja y mostrar el último "hasta" como 100 (de solo lectura). Esto último requiere cuidado, porque el valor se reenvía en el `PUT`. Ya estaba registrado como deuda de duplicación (`auditoria_frontend_20260826.md`, 2.2). **M.**
7. ~~**Historial: la tabla tiene una sola columna (UID).**~~ Aplicado (Q12). Queda una tabla ancha casi vacía. *Propuesta*: sumar "días cerrados" y "último día" si la API ya los expone; si no, lista simple sin tabla. **S/M.**

### P3: pulido

1. **Logo: la bajada es ilegible** ("confianza continua, después del login", ~3 px de alto). Ya estaba anotado en la bitácora de la sesión. *Propuesta*: una versión recortada (escudo + "UMBRAL"). Requiere editar el PNG. **S.**
2. ~~**Tema oscuro: las franjas "medio" y "alto" se confunden**~~ Aplicado (Q10). en el gráfico de la explicación (ámbar 12 % y naranja 14 % sobre `#0f172a`). *Propuesta*: subir la opacidad de las variables `-bg` solo para el gráfico, o usar `-border` como relleno. **S.**
3. ~~**Tema claro: los puntos del gráfico se ven casi negros.**~~ Aplicado (Q10). Usan `--risk-*-text`, que en claro es muy oscuro (`#991b1b`, `#854d0e`), así que medio y crítico casi no se distinguen. *Propuesta*: usar `-border` o un tono intermedio para los puntos en claro. **S.**
4. **Colores de los niveles 5 y 6** siguen marcados como "PROPUESTOS, pendientes de aprobación visual" en `index.css`. Hay que aprobarlos o cambiarlos. **S.**
5. **Favicon y notificación de escritorio** siguen con `/favicon.svg` genérico. Además queda el texto "del sistema UEBA" en `ThresholdsConfigPage.tsx`. Ver la lista en la bitácora de la sesión, §5. **S.**
6. ~~**Botón de notificaciones de la navbar**~~ Aplicado (Q14).: el fondo verde destaca más que la navegación y no queda claro qué indica. *Propuesta*: el estilo neutro de `ThemeToggle` más un punto de color para el estado. **S.**
7. **Móvil (sin verificar visualmente)**: por código, la navbar tiene `overflow-x-auto` (scroll horizontal con 6 links y el logo) y las tablas usan `TableShell` con `overflow-x-auto`, así que no deberían romper el layout. Igual conviene verificarlo a ~390 px con la ventana sin maximizar. Para una demo en notebook alcanza; para un uso real del SOC haría falta un menú colapsable. **M.**

## Lo que ya está bien (no tocar)

- Paleta por posición ordinal (de 3 a 6 niveles) aplicada igual en badges, acentos de fila, franjas y puntos.
- Badges de nivel, cobertura y aprendizaje legibles en los dos temas.
- Estados de carga y error presentes en todas las páginas (`LoadingState`/`ErrorState`).
- Foco visible global (`:focus-visible`) y `prefers-reduced-motion` respetado, incluido el pulso de la demo.
- La vista de explicación: el autor la validó en esta sesión. Detalle en [explicabilidad_vista_por_que.md](explicabilidad_vista_por_que.md).

## Orden sugerido si se sigue

1. P1-1 y P1-3: el desfase nivel/score es lo primero que un evaluador va a preguntar. Hay que ensayar las escenas después.
2. P2-1 y P1-2: textos en español en las tablas (usan helpers que ya existen).
3. P3-2 y P3-3: contraste del gráfico (solo CSS).
4. El resto según el tiempo disponible.
