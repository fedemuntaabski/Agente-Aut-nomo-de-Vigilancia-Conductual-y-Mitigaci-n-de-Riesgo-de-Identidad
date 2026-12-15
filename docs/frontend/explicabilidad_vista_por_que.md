# Explicabilidad en el dashboard: la vista "¿Por qué este nivel?"

Ruta: `/usuarios/:uid/explicacion`. Se llega desde el botón **"¿Por qué este nivel?"** del detalle de usuario.
Rama: `feature/vista-explicacion-umbral` (2026-10-14).

## 1. Objetivo

Que un analista, o el evaluador del PFI, entienda en lenguaje llano **por qué** un usuario quedó en el nivel que muestra el dashboard: qué se desvió, cuánto, cómo evolucionó el riesgo y qué le indicó el sistema al agente. Todo eso sin tener que interpretar números sueltos (z-scores, puntajes sin referencia).

Hay una regla que atraviesa todo el diseño: **el frontend redacta, no calcula**. Cada frase sale de un campo que la API ya expone. El frontend no recalcula score, nivel, decay, piso ni acción (invariante PEP/PDP y "el frontend no contiene lógica de negocio", ver).

## 2. De dónde sale cada dato

### 2.1 La explicación en la API (PDP)

`api/app/scoring/explainability.py`, `explicar_features()`:

- Toma las 8 features del día que usa IsolationForest y las pasa por el `StandardScaler` de entrenamiento (`artifacts.scaler_isoforest`). El resultado es exactamente el **z-score de cada feature respecto de la población de entrenamiento**. No hace falta SHAP ni ningún artefacto nuevo: el vector escalado que el modelo ya consume es la explicación.
- Se queda con las features con |z| ≥ `Z_SCORE_MINIMO` (1.0), las ordena por magnitud y devuelve las 3 primeras (`TOP_N_FEATURES`), cada una con su `direccion` (`por_encima`/`por_debajo`).
- Es lectura pura: no muta estado ni afecta el scoring.
- **Solo cubre IsolationForest.** El autoencoder LSTM no tiene XAI.

### 2.2 Endpoints que usa la vista

| Endpoint | Qué aporta a la vista |
|---|---|
| `GET /usuarios/{uid}/score` | `nivel_sugerido`, `risk_score_hibrido`, `regla_piso_aplicada`, `cobertura`, `explicacion` (top 3), `accion_id`/`accion_sugerida`, `en_aprendizaje`/`total_events`/`umbral_aprendizaje`, `last_confirmacion_*` |
| `GET /usuarios/{uid}/eventos-recientes` | Últimos N eventos (30 por defecto) con `timestamp`, `tipo`, `risk_score_hibrido`, `nivel_sugerido`, `accion_id` |
| `GET /config/umbrales` | Rangos vigentes de cada nivel (de 3 a 6 niveles, RF-13) |

No se agregó ningún endpoint. La vista reusa los hooks existentes (`useUserScore`, `useUserEventosRecientes`, `useUmbrales`) con las mismas query keys, así que comparte cache con el detalle y con el poll de 2 s.

### 2.3 Frase → campo → código

| Lo que lee el usuario | Campo de la API | Dónde se arma |
|---|---|---|
| "Este usuario está en nivel **Crítico**" | `nivel_sugerido` | `nivelLabel()` (`lib/nivelDisplay.ts`) |
| "su puntaje de riesgo es **94.5 de 100**" | `risk_score_hibrido` | `formatScore()` (`lib/nivelDisplay.ts`, 1 decimal, mismo formato en todo el dashboard) |
| "y ese nivel empieza en **90**" | `umbrales[nivel][0]` | `UserExplanationPage.tsx` |
| "El modelo marcó el día como anómalo por su cuenta…" | `regla_piso_aplicada` | `UserExplanationPage.tsx` |
| "La regla de ubicación fijó el nivel mínimo en Crítico…" (y exposición, puerta de línea base, novedad al nivel) | `motivo` | `reglasDelMotivo()` (`lib/motivo.ts`) |
| "Usó por primera vez la carpeta Sueldos 2026" (sin barra: dato de contexto) | `explicacion[].feature` que empieza con "primer acceso a" | `esNovedad()` / `featureFrase()` (`lib/featureLabels.ts`) |
| "se conectó desde más países de lo habitual" | `explicacion[].feature` + `direccion` | `featureFrase()` (`lib/featureLabels.ts`) |
| "(extremadamente fuera de lo típico)" + barra | `explicacion[].z_score` | `intensidadDesvio()` / `intensidadPct()` |
| "le indicó al agente: **bloquear el acceso a la carpeta protegida**" | `accion_id` (o `accion_sugerida` si falta) | `accionTexto()` |
| "Todavía está aprendiendo… (8 de 20 eventos)" | `en_aprendizaje`, `total_events`, `umbral_aprendizaje` | `UserExplanationPage.tsx` |
| "La mayor suba fue de 38 puntos cuando el usuario **modificó un archivo**" | `eventos-recientes[].risk_score_hibrido`, `tipo` | `LecturaEvolucion` + `tipoEventoLabel()` |
| Franjas de color del gráfico | `GET /config/umbrales` | `EventRiskTimeline.tsx` + `nivelCssVar()` |
| Rombo en un punto | `accion_id` distinto de `alertar` | `EventRiskTimeline.tsx` |

## 3. Cómo se arma cada bloque

La página tiene cuatro cards, en este orden:

### 3.1 "En resumen"
Un párrafo armado con el snapshot actual, frase por frase y cada una solo si hay dato para ella:
1. Nivel + puntaje sobre 100 + límite inferior del nivel. Si los umbrales todavía no cargaron, esa última parte se omite.
2. **Aviso de nivel desfasado** (agregado en la revisión visual, Q4): si con los umbrales vigentes el puntaje cae en otra franja que el nivel informado, se aclara que el nivel lo decidió la API al llegar el último evento, por una regla de nivel o con los umbrales de ese momento, y que se recalcula con el próximo evento. Es solo una comparación para redactar el texto; no recalcula el nivel.
3. Regla de piso, si vino `regla_piso_aplicada`: el nivel no puede quedar por debajo de "alto" aunque el puntaje sea menor. Ojo: el piso solo sube hasta "alto". Un uid en "crítico" con 79 (por ejemplo `197608`) se explica por el aviso 2, porque los umbrales cambiaron después de su último evento.
4. Reglas de nivel leídas del `motivo` (`reglasDelMotivo()`): regla de ubicación, detector de exposición, puerta de línea base y novedad al nivel, cada una en una frase. Una regla no reconocida no aparece.
5. "Lo que más pesó": las frases de `featureFrase()` de las variables del modelo, cada una con su intensidad.
6. "Como contexto (no cambia el puntaje)": la novedad de recurso ("Usó por primera vez…"), separada de las señales del modelo.
7. La acción indicada al agente, en texto llano.
8. El período de aprendizaje, si corresponde, aclarando que la acción se suaviza salvo en archivos sensibles.

Con cobertura `sin_score` solo dice que todavía no hay datos suficientes.

### 3.2 "Cómo evolucionó el riesgo"
- **Lectura en texto** (`LecturaEvolucion`), sobre los eventos con score: dónde arrancó el tramo, dónde está ahora, la mayor suba entre dos eventos consecutivos (con el evento que la produjo) y el pico, si quedó por encima del valor actual. La suba y el pico solo se mencionan si superan los 5 puntos, para no narrar ruido. Con menos de 2 puntos la lectura no se muestra.
- **Gráfico** (`EventRiskTimeline`, recharts ya instalado): una línea por evento sobre franjas de fondo, una por nivel. Las franjas salen de los umbrales vigentes y nunca de una lista fija de 4 niveles. El color se asigna por posición ordinal, con el mismo criterio que los badges. Los puntos llevan el color del `nivel_sugerido` que decidió la API, y son rombos cuando la acción no fue "alertar". El tooltip muestra hora, puntaje, nivel, tipo de evento en español y "Acción sugerida por el PDP".

### 3.3 "Señales que se desviaron"
Cada feature del top 3 se muestra como:
- su frase en lenguaje llano (`featureFrase`): hay un diccionario por dirección para las 8 features de IsoForest v1. Una feature que no esté en el diccionario (por ejemplo, de v2) cae a la etiqueta genérica más "por encima/por debajo de lo habitual", sin inventar una frase;
- una **barra de intensidad** (`intensidadPct`, satura en |z| = 6);
- una **palabra** (`intensidadDesvio`): Algo (< 2), Bastante (< 3), Muy (< 5), Extremadamente (≥ 5).

Las entradas de novedad de recurso ("primer acceso a …" en `explicacion`) no son variables del modelo: no llevan barra ni intensidad y se listan aparte, bajo "Recursos usados por primera vez", con la aclaración "Dato de contexto para el analista: no suma al puntaje".

El z exacto no se muestra en pantalla: queda en el tooltip nativo (`title`) del ítem, disponible para quien lo pida. El pie aclara que la comparación es contra la población de entrenamiento, y un aviso según `cobertura` explica qué modelo cubre la explicación.

### 3.4 "Acción"
La acción en texto llano, con el `accion_id` técnico entre paréntesis. Si el agente informó una confirmación, se muestra aparte, rotulada como "informado por el agente (no verificado por la API)".

## 4. Decisiones y por qué

| Decisión | Por qué |
|---|---|
| El frontend redacta, no calcula | Separación PEP/PDP y regla "el frontend sin lógica de negocio". Si la API cambia el scoring, la vista no queda desalineada. |
| Palabras + barra en vez de z | Un z de 10.3 no le dice nada a un analista no técnico. La palabra da el orden de magnitud y la barra permite comparar señales entre sí de un vistazo. |
| Cortes 2/3/5 (y saturación en 6) | Son **cortes de redacción, no parámetros de negocio**: no afectan score, nivel ni acción. Arrancan en 1 porque es el mínimo que la API ya exige para reportar una feature. |
| "Sugerida por el PDP", nunca "ejecutada" | La API decide la clase de acción; lo que pasa en el host lo informa el agente y la API no lo verifica. |
| Ruta propia en vez de una card en el detalle | No mover el contenido del detalle que usan las 6 escenas de la demo. |
| Puntos coloreados por `nivel_sugerido`, no por la franja | El nivel lo decide la API (puede haber regla de piso). Que el color de un punto no coincida con la franja visibiliza la regla, y la card de resumen la explica. |
| Sin animación en el gráfico | Con el poll de 2 s, la línea se re-animaría en cada refetch. |
| Diccionarios con fallback al valor crudo | Una feature, un tipo de evento o una acción nuevos nunca rompen la vista ni inventan texto. |

## 5. Límites conocidos

1. **XAI solo de IsolationForest.** El LSTM (secuencias) no tiene explicación; con cobertura `completa` la vista lo aclara.
2. **Comparación poblacional, no personal.** "De lo habitual" quiere decir "de lo típico en la población de entrenamiento", no "del propio usuario". El baseline personal (Welford) no tiene XAI expuesta.
3. **Explicación del último evento.** El resumen y las señales son del snapshot actual, no de cada punto del gráfico.
4. **Ventana acotada.** La lectura y el gráfico ven solo los últimos N eventos (30 por defecto, configurable con `PUT /config/eventos`).
5. **Sin cobertura por evento.** `eventos-recientes` no la trae; el aviso de cobertura refleja solo el estado actual.
6. **Confirmación del agente.** Es solo la última, no está vinculada a un evento y la API no la verifica.
7. **Limitaciones del modelo** ("Estado final de los modelos"): la señal de país domina (`n_distinct_countries`), y las horas se calculan en UTC. Si la explicación dice "trabajó más tarde de lo habitual", puede estar corrida por la zona horaria.

## 6. Cómo extenderlo

- **Feature nueva** (por ejemplo, del feature set v2): agregarla a `FEATURE_LABEL` y a `FEATURE_FRASE` (`lib/featureLabels.ts`) con sus dos direcciones. Sin eso igual se muestra con la etiqueta genérica.
- **Tipo de evento nuevo** del agente: agregarlo a `TIPO_EVENTO_LABEL`.
- **Acción nueva**: agregarla a `ACCION_TEXTO`.
- **XAI del LSTM**: requiere que la API exponga primero una explicación por secuencia (por ejemplo, error de reconstrucción por feature). Del lado frontend sería una segunda lista en "Señales que se desviaron", con su propio aviso, sin tocar el resto.
- **Explicación por punto del gráfico**: desde A1 (sesión 2026-10-03), cada entrada de `eventos-recientes` puede traer su `explicacion`. Mostrarla en el tooltip es un cambio solo de frontend.
