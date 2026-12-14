# Fase 3 — Mejoras funcionales chicas

Fecha: 14/12/2026. Por el plazo (entrega el 16/12), implementé las tres que más valen y menos cuestan, siguiendo la recomendación del plan. Las otras dos quedan propuestas. Las tres implementadas tocan solo el frontend, llevan pruebas y se revierten archivo por archivo si no las querés.

Las candidatas del plan cambiaron al leer el código:

- "mensaje cuando la API no responde" y "estados vacíos" ya existen (`ErrorState`, `LoadingState`, `EmptyRow`, «Sin eventos registrados», «Todavía no hay datos suficientes…»);
- "reintento del agente ante errores de red" ya existe (`agent/api_client.py`).

Las reemplacé por lo que encontré en la vista «Por qué pasó esto», que es la que se ve en la demo y la que describe el documento (sección 6).

## Ordenadas por valor/esfuerzo

| # | Mejora | Valor | Esfuerzo | Estado |
|---|---|---|---|---|
| 1 | La vista «Por qué pasó esto» explica las reglas de nivel | Alto | Bajo | **Hecha** |
| 2 | La novedad de recurso se muestra como contexto, no como desvío | Alto | Bajo | **Hecha** |
| 3 | Textos heredados de la versión 1 en esa vista | Medio | Muy bajo | **Hecha** |
| 4 | Editor de cuentas de servicio en el panel | Medio | Medio | Propuesta (febrero) |
| 5 | Aviso visible cuando el panel muestra datos viejos (la API dejó de responder después de cargar) | Medio | Medio | Propuesta (febrero) |

### 1. Reglas de nivel en «Por qué pasó esto»

- **Problema.** La API explica en el campo `motivo` qué regla fijó el nivel: ubicación, exposición, puerta de línea base o novedad al nivel. Ese campo solo se veía en el detalle del usuario, en texto técnico («Nivel minimo critico por ubicacion nueva (RU), regla de ubicacion.»). En «Por qué pasó esto», un crítico por país nuevo con puntaje 86,8 se explicaba como «lo decidió la API … con la regla de piso o con la configuración de umbrales». Es falso para el camino por defecto, y contradice el documento (6, `e50_diseno_ux.tex:125`), que dice que esa vista aclara si el nivel se debe a la regla de ubicación.
- **Cambio.**
  - `frontend/src/lib/motivo.ts` (nuevo) reconoce las cuatro reglas en el `motivo` y las redacta. Ejemplo: «La regla de ubicación fijó el nivel mínimo en Crítico: el usuario apareció en un país que no usaba en los últimos 90 días (RU). El modelo no usa el país; esta regla lo evalúa aparte.»
  - `UserExplanationPage.tsx` muestra esas frases en «En resumen» y cambia «con la regla de piso o con la configuración…» por «por una regla de nivel o con la configuración…».
  - Una regla que no se reconoce simplemente no aparece: no se inventa texto.
- **Riesgo.** Bajo. Depende del texto del `motivo` que arma `hybrid_service.py`; si ese texto cambia, la frase deja de aparecer, pero no rompe nada. Las pruebas fijan los textos actuales de la API.
- **Validación.** `motivo.test.ts` (las cuatro reglas juntas, motivo vacío o sin reglas) y el caso nuevo de `usuario.test.tsx` (crítico 86,8 por RU).

### 2. Novedad de recurso como contexto

- **Problema.** La API agrega a la explicación entradas «primer acceso a carpeta:Sueldos 2026». El panel las trataba como una variable del modelo:
  - el detalle mostraba «primer acceso a carpeta:Sueldos 2026 **por encima de lo habitual**»;
  - «Señales que se desviaron» les dibujaba una barra de intensidad («Algo fuera de lo típico»).

  Eso contradice «la novedad es solo informativa», que el documento afirma y que el profesor marcó.
- **Cambio.**
  - `featureLabels.ts`: `esNovedad` y una frase de hecho, «Usó por primera vez la carpeta Sueldos 2026», sin dirección ni intensidad. También el destino de red, el programa y la conexión.
  - «Por qué pasó esto» separa las señales del modelo (con barra) de una lista «Recursos usados por primera vez — Dato de contexto para el analista: no suma al puntaje».
  - En «En resumen», una línea «Como contexto (no cambia el puntaje): …».
  - El detalle (`UserScoreCard`) usa la misma frase.
  - `minusculaInicial` evita pasar a minúsculas los nombres de carpetas.
- **Riesgo.** Bajo. Con `SCORING_DETECTOR_NOVEDAD=nivel` (camino no usado por defecto) la novedad sí puede subir el nivel; en ese caso el `motivo` lo dice y la mejora 1 lo muestra («La detección de novedad elevó el nivel…»). La frase «no suma al puntaje» es cierta en los dos modos.
- **Validación.** `motivo.test.ts` (frases por tipo de recurso, sufijo «(informativo)», tipo desconocido) y `usuario.test.tsx`: una sola barra de intensidad, la lista de recursos y la línea de contexto.

### 3. Textos de la versión 1

- **Problema.** En «Por qué pasó esto»:
  - la regla de piso decía «Uno de los **dos** modelos detectó una anomalía», cuando en el camino por defecto hay un solo modelo;
  - el aviso de cobertura parcial decía «En calibración: todavía no hay eventos suficientes para el modelo de secuencias». En el camino por defecto no hay modelo de secuencias y todos los usuarios están en cobertura parcial, así que el aviso aparecía siempre y era falso.
- **Cambio.**
  - Regla de piso: «El modelo marcó el día como anómalo por su cuenta. Cuando eso pasa (regla de piso), el sistema nunca deja el nivel por debajo de alto…».
  - Cobertura parcial: «El score usa el modelo de comportamiento del día (Isolation Forest).». El aviso de cobertura completa (camino `lstm`) no cambia.
- **Riesgo.** Muy bajo (solo texto).
- **Validación.** Las pruebas existentes de la página siguen pasando; el caso nuevo verifica el aviso de cobertura parcial.

### 4. Editor de cuentas de servicio (propuesta, febrero)

`PUT /config/cuentas_servicio` existe y está auditado, pero no tiene pantalla. Sería un formulario más en `/umbrales`, con el mismo patrón que `IamProvidersForm`. Esfuerzo: formulario, hook, esquema zod y pruebas (~3 h). Agrega una pantalla que el documento hoy no describe: hay que sumarla a la sección 6.

### 5. Aviso de datos viejos (propuesta, febrero)

Si la API deja de responder después de cargar, React Query conserva el último dato y el panel lo muestra como si fuera actual. Se podría mostrar una franja «Sin conexión con la API desde HH:MM» usando el `isError` de las consultas que se refrescan solas. Esfuerzo: ~2 h con pruebas.

## Efecto en el documento

- La sección 6 (`e50_diseno_ux.tex:125`) **pasa a ser cierta** con la mejora 1. Solo queda cambiar «uno de los modelos» por «Isolation Forest» (ítem B del checklist).
- Las capturas de «Por qué pasó esto» del documento (si las hay) no muestran estas frases. No quedan falsas: muestran un caso sin regla de ubicación. Revisalas igual (checklist A2, «Pantallas y mensajes»).
- El video 3 no cambia: se grabó antes. Con esta versión, el tramo 3:05 se vería mejor: el país aparece como motivo de la regla y no entre las señales.
