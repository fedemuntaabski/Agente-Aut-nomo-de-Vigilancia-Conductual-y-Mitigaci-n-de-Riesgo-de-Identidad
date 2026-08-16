# Sesión 30 — Manual final de grabación (documento único) + verificación de transparencia del dashboard

Fecha: 2026-08-16. Punto de partida: sesión 29 dejó las 6 escenas
validadas contra Redis real (Escenas 1 y 4 convertidas a agente real,
`--no-notify` agregado a Escena 2, hallazgo de que Escena 4 demuestra 4/6
acciones de forma confiable), pero la documentación operativa quedó
fragmentada en `docs/general/hoja_comandos_demo_grabada.md` — un archivo en
capas con secciones que se contradicen entre sí (ver punto 1). Esta sesión
es exclusivamente documentación y verificación de solo lectura: no se tocó
`hybrid_service.py`, ninguna constante de negocio (`w_iso`,
`vida_media_dias`, umbrales, regla de piso, `ACCIONES_DEFAULT`), no se tocó
`agent/`, `api/` (salvo lectura), ni `frontend/` (salvo lectura). No se
ejecutó ningún script ni se levantó la API/el frontend en esta sesión — toda
la consolidación se hizo a partir de evidencia real ya citada en sesiones
20-29.

## 1. Consolidación en un manual único

Se creó `docs/general/manual_grabacion_6_escenas.md`, reemplazando
`hoja_comandos_demo_grabada.md` como documento operativo de referencia (ese
archivo se marcó con un banner de "SUPERSEDIDO" al principio, no se borró —
queda como historial de cómo se llegó al estado actual, mismo criterio de
preservación que ya usa el proyecto para otros docs de sesión).

**Contradicciones resueltas al unificar**:
- **Puerto**: el archivo viejo mezclaba `:8001` (la mayoría de las
  secciones) con `:8002` (evidencia puntual de sesión 29, motivada por esa
  sesión detectando otra instancia ya corriendo en `:8001` — no un
  estándar). El manual nuevo estandariza `:8001` en todos los comandos
  (coincide con `DEFAULT_API_URL` de `agent/config.py`).
- **Estado "simulado" vs. "agente real" para Escenas 1/4**: una sección del
  archivo viejo decía explícitamente "se mantienen simuladas (decisión, no
  olvido)"; una sección posterior (la que sí refleja sesión 29) ya las
  mostraba con agente real, sin que la primera sección se corrigiera. El
  manual nuevo tiene una sola versión, la de agente real, sin residuos de
  la decisión anterior.
- Se agregó un paso de preflight que no estaba explícito en ningún lado:
  **login en el dashboard antes de abrir cualquier deep-link** — la ruta
  de detalle de usuario está detrás de `ProtectedShell`
  (`frontend/src/App.tsx`), sin sesión activa el deep-link cae en `/login`.

El manual nuevo mantiene la estructura pedida por escena: objetivo,
preflight exacto, comandos Terminal 1/Terminal 2 copiables sin
placeholders, qué mirar en el dashboard, resultado esperado (con advertencia
de ventana transitoria para Escenas 2 y 4), limpieza, y para Escena 4 una
línea explícita y no oculta de la limitación 4/6.

## 2. Advertencia de concurrencia

Agregada al principio del manual (Sección 0), en base al hallazgo real de
sesión 29: `/config/acciones` y `/config/notificaciones` son namespaces
globales en Redis, no por-uid — nunca correr dos scripts que toquen esa
config al mismo tiempo, ni en ensayo. Y: un puerto distinto no aísla los
datos (confirmado en sesión 29, una instancia en `:8002` seguía pegando
contra el mismo Redis que otra sesión en `:8001`) — confirmar que ninguna
otra sesión/terminal/proceso propio esté corriendo contra la misma
API/Redis real antes de grabar.

## 3. Verificación de transparencia del dashboard

**Restricción encontrada esta sesión**: no hay ninguna herramienta de
automatización de navegador (Playwright/Selenium/captura de pantalla)
disponible en este entorno — `ToolSearch` sobre "playwright browser
screenshot" no devolvió nada utilizable para automatizar un dashboard React
con JS en vivo (`WebFetch` no sirve para esto, es para contenido estático/
markdown). Por lo tanto, siguiendo la rama de fallback del pedido:

- **No se corrió ninguna escena de punta a punta ni se generaron
  screenshots** — no se inventó una confirmación visual que no se pudo
  producir.
- Se dejó una nota explícita en el manual (antes de la Escena 1): pendiente
  que el autor confirme en un ensayo propio que el dashboard, dentro de su
  ventana de poll de 7s, efectivamente muestra el evento recién llegado en
  la tabla, el score subiendo en el gráfico, el cambio de badge de nivel, y
  el texto de explicación actualizado — antes de dar la toma final por
  buena.

**Diagnóstico de código (solo lectura) — qué expone realmente el dashboard**:

Investigado `frontend/src/pages/UserDetailPage.tsx` y sus componentes hijos
(`UserScoreCard.tsx`, `RiskBadge.tsx`, `CoverageBadge.tsx`,
`RiskTimeline.tsx`), y los hooks/endpoints que consumen
(`useUserScore`→`GET /usuarios/{uid}/score`, `useUserHistorial`→
`GET /usuarios/{uid}/historial`, `useUserEventosRecientes`→
`GET /usuarios/{uid}/eventos-recientes`):

| Elemento | ¿Lo muestra? | Detalle |
|---|---|---|
| `risk_score_hibrido` | Sí | número en `UserScoreCard`, y graficado en `RiskTimeline` (línea, eje Y 0-100, punto de hoy marcado provisional) |
| `nivel_sugerido` | Sí | `RiskBadge`, tanto en la tarjeta superior como por fila en la tabla de eventos |
| `cobertura` | Sí | `CoverageBadge` |
| Explicabilidad (XAI) | Sí, básica | `explicacion[]` (feature, z_score, dirección) renderizado como lista de texto plano "Por qué: {feature} por encima/debajo de lo habitual (z=...)" — sin gráfico de contribuciones |
| `accion_id`/acción disparada | Parcial | la tabla de eventos sí muestra `accion_id` crudo por fila; la tarjeta superior solo tiene `accion_sugerida` como texto libre, sin badge dedicado |
| Lista de eventos cruda | Sí | tabla de hasta 20 filas: timestamp, tipo, score, nivel, accion_id, detalle |
| Desglose IsolationForest vs. LSTM | **No** | cero referencias en todo `frontend/src` (confirmado por grep) — el frontend solo consume el score ya fusionado (`risk_score_hibrido`), sin exponer los dos componentes del score híbrido por separado |
| Polling | 7s | `POLL_INTERVAL_MS` (`frontend/src/lib/queryConfig.ts:1`), idéntico en los 3 hooks |

**Conclusión para el autor** (no se implementa nada de esto acá, solo se
reporta): el dashboard ya cubre score + nivel + cobertura + explicación por
z-score + gráfico de evolución + tabla de eventos crudos — cumple buena
parte del objetivo de "no caja negra". El gap concreto, si se quiere ir más
allá, es que **no hay ningún desglose visual de IsolationForest vs. LSTM**
(el score que llega al frontend ya está fusionado) ni un badge dedicado de
acción — ambos requerirían either que la API exponga ese desglose (cambio
de contrato, no solo de frontend) o una decisión consciente de que la
explicación por z-score ya es suficiente para el objetivo del PFI.

**Advertencia de timing agregada al manual**: el poll del dashboard (7s) es
5-17x más lento que los hilos de sondeo internos de los propios scripts de
demo (0.4-1.5s), que ya tienen dificultad para capturar la ventana
transitoria de nivel `alto` (ver Escena 4 más abajo). El dashboard tiene
todavía menos probabilidad de mostrarla en pantalla en el instante exacto —
se documentó explícitamente para que quien grabe no dependa del dashboard
como única fuente de verdad en ese momento puntual.

## 4. Preguntas para el autor — reconfirmadas, sin resolver

Mismas 3 preguntas de `sesiones_29.md`, más una cuarta que ya estaba latente
en discusiones anteriores (Escena 7/historial). Ninguna se decide acá:

1. ¿`notif_niveles.alto=True` (activo en Redis real desde antes de sesión
   28, sin rastro documentado de cuándo se activó) es intencional, o hay
   que revertirlo al default (`{"bajo":false,"medio":true,"alto":false,"critico":false}`)?
2. ¿La Escena 4 (catálogo de acciones) entra en el guion final de grabación
   sabiendo que demuestra 4/6 acciones de forma confiable (no 6/6), o se
   deja fuera / se muestra solo si preguntan?
3. ¿Login como Escena 0 de apertura, sí o no?
4. ¿Escena 7 (historial/auditoría de políticas, RF-17) queda definitivamente
   afuera del guion de 6 escenas, o se evalúa agregar una séptima más
   adelante? (`sesiones_24.md` ya la marcó como "a confirmar", nunca
   implementada.)

## Archivos tocados

- `docs/general/manual_grabacion_6_escenas.md` — nuevo, documento único y
  consolidado.
- `docs/general/hoja_comandos_demo_grabada.md` — banner de "SUPERSEDIDO"
  agregado al principio, sin borrar el resto (queda como historial).
- `docs/general/sesiones_30.md` (este archivo).

Sin cambios en `agent/`, `api/` (solo lectura), `frontend/` (solo lectura).
Sin ejecución de scripts ni de la API/frontend en esta sesión — toda la
consolidación se hizo a partir de evidencia real ya citada en sesiones
20-29, sin necesidad de repetirla.
