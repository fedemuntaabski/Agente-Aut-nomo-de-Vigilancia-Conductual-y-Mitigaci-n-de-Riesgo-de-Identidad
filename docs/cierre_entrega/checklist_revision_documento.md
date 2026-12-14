# Checklist de revisión del documento final

Documento revisado: `C:\Users\User\Documents\GitHub\PFI-Latex`, commit `70eae78` ("Actualizacion metricas", 13/12/2026), leído en solo lectura. Código de referencia: rama `entrega/cierre-1612` (base `04755c7`) y las corridas del 14/12 de `cifras_validacion.md`.

Insumo previo: `docs/relevamiento/relevamiento_metricas.md` (hecho sobre `43dfb75`). El commit `70eae78` ya resolvió la mayoría de sus puntos; al final hay una tabla con lo que quedó resuelto, para no volver a revisarlo.

Cómo leer cada ítem: **dónde** (capítulo `archivo.tex:línea`, sección) · **dice** (cita corta) · **problema** · **cambio mínimo**. Los números de línea son de `70eae78`. Las secciones se numeran como en el PDF: 6 Diseño UX (`e50_diseno_ux`), 7 UML (`e50_uml`), 8 Arquitectura, 9 Datos, 10 Producto, 11 Pruebas, 14 Conclusiones.

Criterios: solo problemas reales; cambio mínimo; no se tocan la estructura, las secciones ni las tablas; en las secciones 6 a 11, sin fechas ni cronología; la sección 2 (Metodología) conserva fechas y cronograma.

---

## A. Actualización (afirmaciones que no coinciden con el código)

### A1. Ya incorrectas hoy

- [ ] **10 Producto, despliegue** (`producto.tex:131`).
  - Dice: «Desde el 8 de noviembre de 2026, la instancia ejecuta el camino por defecto de Isolation Forest con detección de novedad; la release vigente (14 de noviembre de 2026) incluye todas las correcciones…».
  - Problema: la instancia corre una release posterior, la del 08/12 (`7879c08`), con IF sin país, regla de ubicación, novedad informativa, puerta de línea base y detector de exposición. Además, son fechas dentro de la sección 10.
  - Cambio mínimo: «La instancia ejecuta el camino por defecto descrito en la sección 9.3 e incluye todas las correcciones descritas en esta memoria, entre ellas…» (sin fechas).
- [ ] **6 Diseño UX, introducción** (`e50_diseno_ux.tex:2`).
  - Dice: «el motor de scoring, que en el camino por defecto combina Isolation Forest con la detección de novedad de recurso».
  - Problema: la novedad es informativa y no "se combina" en el puntaje; faltan la regla de ubicación y las otras dos reglas.
  - Cambio mínimo: «que en el camino por defecto puntúa con Isolation Forest y aplica reglas de nivel (sección 9.3)».
- [ ] **7 UML, integración IAM** (`e50_uml.tex:80`).
  - Dice: «implementaciones para el proveedor simulado, Keycloak y Microsoft Entra ID».
  - Problema: el proveedor simulado se retiró del código. Hoy hay Keycloak, Entra y la opción "none", que no es una clase (`iam_providers.py:7-12`). El diagrama `04c_clases_api_iam_auth` ya no lo tiene.
  - Cambio mínimo: «implementaciones para Keycloak y Microsoft Entra ID».
- [ ] **8 Arquitectura** (`arquitectura.tex:63` y `:71`).
  - Dicen: «admite proveedores IAM simulados, Keycloak y Microsoft Entra ID» y «la API consulta un proveedor IAM simulado o Keycloak».
  - Problema y cambio: el mismo que en `e50_uml.tex:80`. Sacar "simulados" / "simulado o".
- [ ] **7 UML, clases de scoring** (`e50_uml.tex:70`).
  - Dice: el orquestador «aplica el decaimiento temporal, la regla de piso y la regla de ubicación».
  - Problema: también aplica la puerta de línea base y el detector de exposición.
  - Cambio mínimo: agregar «, la puerta de línea base propia y el detector de exposición». Revisar si la figura `fig:diagrama-clases-api-scoring` los muestra; si no, una frase alcanza.
- [ ] **14 Conclusiones, trabajo futuro** (`conclusiones.tex:81`).
  - Dice: «agregar un límite de intentos en el inicio de sesión del panel».
  - Problema: ya existe, por usuario (10 fallos y 900 s; la tabla de limitaciones `producto.tex:238` ya lo dice bien).
  - Cambio mínimo: «agregar un límite de intentos por dirección en el inicio de sesión del panel».
- [ ] **14 Conclusiones, trabajo futuro** (`conclusiones.tex:72`).
  - Dice: «hacer confirmar por un analista externo el etiquetado provisional».
  - Problema: el etiquetado ya lo revisó una analista (sección 11.6). Lo pendiente es un segundo analista independiente; hubo uno parcial, sobre 100 de 403 casos, con kappa 0,389 (commit `04755c7` de este repo).
  - Cambio mínimo: «completar la revisión del etiquetado con un segundo analista independiente».
- [ ] **11.2 Cobertura** (`pruebas.tex:534` y tabla `tab:cobertura-codigo`).
  - Dice: API «95,36 %».
  - Problema: medido hoy con `scripts/cobertura_local.ps1` da **95,55 %** de líneas (94,42 % combinado). El agente da **93,71 %** (93,15 % combinado), que coincide con el documento.
  - Cambio mínimo: en la fila API de `tab:cobertura-codigo` (`pruebas.tex:147`), sentencias 3.338 → 3.640, líneas 95,36 → 95,55 y combinado 94,13 → 94,42; en `pruebas.tex:534`, 95,36 → 95,55. En la fila Agente: sentencias 1.124 → 1.240 y combinado 92,32 → 93,15 (las líneas, 93,71, no cambian). Revisar también la fila Total de esa tabla, si la hay.
- [ ] **11.5 Evaluación del modelo** (`pruebas.tex:281`).
  - Dice: «evalúa los dos detectores aprendidos del camino por defecto, Isolation Forest y la detección de novedad de recurso».
  - Problema: la detección de novedad no es un modelo aprendido (cuenta recursos nuevos contra un cuantil móvil) y en el camino por defecto es informativa.
  - Cambio mínimo: «evalúa los dos detectores del camino por defecto que se calibran sobre CLUE-LDS, Isolation Forest y la detección de novedad de recurso (esta última informativa)».

### A2. Cambian por las Fases 2 a 4 de este cierre

Se completan cuando terminen esas fases: los valores nuevos quedan en `cifras_validacion.md`. Si una fase no cambia nada, el ítem se tacha.

- [ ] **Cantidad de pruebas: frontend 112 → 128 (archivos 13 → 15); total 941 → 957** (596 + 233 + 128). Cambiar en todas sus apariciones:
  - `summary.tex:5` («Las 941 pruebas automatizadas»);
  - `abstract.tex:5` («The 941 automated tests»);
  - `pruebas.tex:58` («941 … 596 de la API, 233 del agente y 112 del frontend»), y la tabla `tab:inventario-pruebas` con la cantidad de archivos (13 del frontend);
  - tabla `tab:ejecucion-pruebas` (fila del frontend);
  - `pruebas.tex:162` («una suite propia de 112 pruebas»);
  - `pruebas.tex:534` (síntesis del capítulo 11);
  - `conclusiones.tex:32` (tabla de objetivos, fila 9).
- [ ] **Cobertura del frontend: 98,3 % → 99,28 % de líneas; 97,11 % → 98,1 % de sentencias** (ramas 93,55 %), en `pruebas.tex:162`, `conclusiones.tex:32` y la tabla `tab:cobertura-codigo`.
  - Problema: la Fase 2 agregó un piso de cobertura al frontend (`vite.config.ts`: líneas 95 %, ramas 90 %), así que la frase «queda fuera del umbral» (`pruebas.tex:162`, `conclusiones.tex:32`) pasa a ser falsa.
  - Cambio mínimo: «con su propio piso de cobertura (95 % de líneas)».
- [ ] **CI** (sección 11.2, párrafo de la integración continua): sumar «con piso de cobertura» al trabajo `frontend`. La Fase 2 lo agregó: `npm test` falla por debajo del 95 % de líneas o del 90 % de ramas.
- [ ] **Pantallas y mensajes** (sección 6, Diseño UX). La Fase 3 cambió la vista «Por qué pasó esto» (`fase3_mejoras.md`):
  - ahora explica la regla de ubicación, el detector de exposición y la puerta de línea base;
  - la novedad aparece como «Recursos usados por primera vez», un dato de contexto sin barra de intensidad;
  - el texto de la regla de piso ya no dice «dos modelos».

  Qué revisar en el documento:
  - `e50_diseno_ux.tex:125`: ahora es cierto. Solo cambiar «uno de los modelos» por «Isolation Forest» (ítem B).
  - Si alguna sección describe «Señales que se desviaron» con la novedad como señal, agregar «y, aparte, los recursos usados por primera vez, como contexto».
  - Las figuras de la sección 6 (`mockup-detalle-real.png` y `mockup-umbrales-real-*.png`) no muestran esa vista: siguen siendo válidas.
- [ ] **Anexo H, Contenido de la entrega** (`appendix/contenido_entrega.tex`): no cita rutas salvo `README.md`, así que la Fase 4 no lo afecta, porque no se mueven carpetas. Dos ajustes de contenido:
  - si el paquete de datos se entrega en el nivel A o B (ver `fase1_checklist_entrega_y_videos.md` §1.2), la frase «los eventos de CLUE-LDS limpios y clasificados por usuario» deja de ser cierta y hay que cambiarla por lo que realmente va;
  - conviene nombrar los dos archivos (`UMBRAL_codigo.zip` y `entrega_dataset.zip`) para que el lector los identifique.
- [x] **Rutas citadas con `\texttt{}`**: la Fase 4 no movió carpetas y solo borró `capturas_e75/`, que el LaTeX no cita. Ninguna ruta del documento cambia.

---

## B. Claridad de conceptos

Orden de lectura usado: Resumen → 1 → 2 (Metodología) → 3 (Estado del arte) → 4 → 5 → 6 → 7 → 8 → 9 → 10 → 11 → 12 → 13 → 14.

- [ ] **"Camino por defecto": se usa 74 veces y se define recién en 9.3** (`datos.tex:77`).
  - Primeras apariciones: Metodología (`metodologia.tex:122`, tabla de decisiones), Estado del arte (`chapter02.tex`), Diseño UX (`e50_diseno_ux.tex:2`) y UML (`e50_uml.tex:60`).
  - Cambio mínimo: en la primera aparición fuera de una tabla (`chapter02.tex`, primera mención), una nota al pie: «Camino por defecto: el conjunto de modelos y reglas que el sistema usa sin configuración adicional; se detalla en la sección 9.3». En las tablas de Metodología alcanza con esa nota.
- [ ] **"DEV/HOLDOUT": se usa desde Metodología** (`metodologia.tex:45`, cronograma) **y se define en 9.3.x** (`datos.tex:126`).
  - Cambio mínimo: en `metodologia.tex:45`, «una partición DEV/HOLDOUT fija (usuarios de desarrollo y usuarios reservados para una única evaluación final; sección 9.3)». Es una tabla: si no entra, nota al pie.
- [ ] **"Regla de piso" no tiene una definición propia.**
  - Primeras apariciones: `metodologia.tex:126`, `e50_diseno_ux.tex:125`, `e50_uml.tex:70` y `datos.tex:132`. La definición aparece de pasada recién en 10.2.2 (`producto.tex:58`: «una regla de piso que lo eleva a alto cuando Isolation Forest marca una anomalía»).
  - Además, `e50_diseno_ux.tex:125` dice «activada porque uno de los modelos detectó una anomalía»: en el camino por defecto el único modelo es Isolation Forest.
  - Cambio mínimo: agregar la regla a la enumeración de 9.3 (`datos.tex:77`), «…y con la regla de piso, que eleva el nivel a alto cuando Isolation Forest marca el día como anómalo», y en `e50_diseno_ux.tex:125` cambiar «uno de los modelos» por «Isolation Forest».
- [ ] **"Línea base personal" y "línea base propia" son dos cosas distintas con casi el mismo nombre.**
  - La línea base personal es el promedio de Welford con peso de hasta 0,7: `chapter04.tex:29`, `e50_uml.tex:60`, `producto.tex:58`, `producto.tex:214`.
  - La línea base propia es la puerta que baja a medio: `datos.tex:77`, `producto.tex:58`, `pruebas.tex:434`. Las dos aparecen en la misma oración en `producto.tex:58`.
  - Cambio mínimo:
    - llamar siempre a la segunda «puerta de línea base» (ya es el nombre en 16 de 19 apariciones) y eliminar «línea base propia» sin "puerta";
    - en `datos.tex:77`, aclarar entre paréntesis: «(distinta de la línea base personal que pondera el puntaje, sección 10.2.2)».
- [ ] **"Detección de novedad" (28 apariciones) y "novedad de recurso" (11).** Es el mismo componente con dos nombres, y a veces aparece como «detector de novedad».
  - Cambio mínimo: dejar «detección de novedad de recurso» en la definición (`datos.tex:131`) y en el Resumen, y «detección de novedad» en el resto. Revisar que en ningún lugar diga «detector de novedad» como si fuera otro componente.
- [ ] **"Regla de ubicación"**: el primer uso es en `e50_diseno_ux.tex:125` y la definición, en 9.3.3 (`datos.tex:135`). Va bien porque `e50_diseno_ux.tex:125` ya explica «que muestra el país nuevo». Sin cambio.
- [ ] **"Percentil con rango medio"**: aparece en el Resumen (`summary.tex:5`), en Estado del arte (`chapter02.tex:289`) y en 11/14 dentro de la fórmula «sin la puerta de línea base, el percentil con rango medio ni el detector de exposición». Solo se explica en una celda de la tabla de mejoras (`pruebas.tex:436`: «Corrige el percentil cuando hay empates»); en 9.3, donde se describe la calibración (`datos.tex:126`), no se dice qué es.
  - Cambio mínimo: una oración en 9.3.1 (Isolation Forest): «Cuando varios días de entrenamiento tienen el mismo puntaje, el percentil se toma en el medio del bloque de empates (percentil con rango medio)».
- [x] **"Triage"**: aparece en `metodologia.tex:81` («etiquetado de triage») y se explica en su primera mención fuera de tablas (`pruebas.tex:387`: «si un analista abriría el caso»). Sin cambio.
- [ ] **"Versión 1"**: se usa desde Estado del arte (`chapter02.tex:279`) y Arquitectura (`arquitectura.tex:24`); queda claro recién en 9.3.4. Cambio mínimo: en la primera mención, «la versión 1 del sistema (Isolation Forest con LSTM Autoencoder)».

---

## C. Redacción

- [ ] **Fórmula repetida** «sin la puerta de línea base, el percentil con rango medio ni el detector de exposición»: aparece **14 veces**, en `summary.tex:5`, `chapter02.tex:289`, `datos.tex:126`, `pruebas.tex` (8 veces, entre ellas 338, 397, 458 y 536) y `conclusiones.tex` (3 veces: 25, 47 y 61).
  - Problema: alarga las oraciones con cifras clave y en el Resumen nombra tres componentes que el lector todavía no conoce.
  - Cambio mínimo:
    - definirla una sola vez en 11.7, por ejemplo: «HOLDOUT se evaluó con la configuración previa a las tres últimas reglas (sin la puerta de línea base, el percentil con rango medio ni el detector de exposición)»;
    - en el resto, «(configuración previa, sección 11.7)»;
    - en el Resumen y el Abstract, «del 1,05 % en una única evaluación sobre el conjunto reservado, con una configuración previa».
- [ ] **Resumen** (`summary.tex:5`).
  - Dice: «El modelo combina Isolation Forest … con una regla explícita de ubicación y una detección de novedad de recurso, entrenados con registros reales».
  - Problema: la regla de ubicación no se entrena, y la novedad no se "combina" porque es informativa.
  - Cambio mínimo: «El modelo, Isolation Forest sobre la actividad diaria entrenado con registros reales del conjunto CLUE-LDS, se complementa con una regla explícita de ubicación y una detección de novedad de recurso que solo informa». El mismo ajuste en `abstract.tex:5`.
- [ ] **Resumen** (`summary.tex:5`).
  - Dice: «la tasa de días en nivel alto es del 1,06 %».
  - Problema: en el resto del documento es la «tasa de falsos positivos en nivel alto»; dos nombres para la misma cifra.
  - Cambio mínimo: usar el mismo nombre que en 11.5 o agregar «(días sin incidente que llegan a nivel alto)».
- [ ] **9.3, enumeración del camino por defecto** (`datos.tex:77`, una oración de 111 palabras).
  - Problema: enumera cinco componentes con una subordinada cada uno; cuesta seguirla.
  - Cambio mínimo: partirla en dos: «El camino por defecto puntúa con Isolation Forest, que evalúa la actividad agregada por día. Cuatro reglas ajustan el nivel o la explicación: la regla de ubicación…; la detección de novedad de recurso…; la puerta de línea base…; y el detector de exposición…». El contenido no cambia.
- [ ] **9.3.1, variables** (`datos.tex:79`, 76 palabras). Es una lista de ocho variables en una oración. Cambio mínimo: ninguno obligatorio; si se toca, separar la lista con punto y coma.
- [ ] **7 UML, clases de scoring** (`e50_uml.tex:70`, 103 palabras). Enumera clases con explicación de cada una. Cambio mínimo: cortar en dos después de «la regla de ubicación».
- [ ] **11.7, HOLDOUT** (`pruebas.tex:397`, 71 palabras): queda resuelto con el primer ítem de esta sección.
- [ ] **11, síntesis** (`pruebas.tex:536`, 89 palabras) y **14.2** (`conclusiones.tex:47`, 73 palabras): dos oraciones casi iguales con las mismas cifras. Cambio mínimo: aplicar el primer ítem de esta sección y, si sigue larga, cortar después de «el LSTM».
- [ ] **14.3, trabajo futuro** (`conclusiones.tex:71`, 95 palabras): el protocolo del piloto en una sola oración. Cambio mínimo: cortar después de «(cuatro de línea base y dos de…)».
- [ ] **10.2.5, promoción del IF vigente** (`producto.tex:92`).
  - Dice: «El modelo anterior provenía de una corrida manual de reentrenamiento del segundo incremento… la restauración automática ante un rechazo se incorporó después. Su adopción como vigente hasta este reentrenamiento fue…».
  - Problema: es cronología dentro de la sección 10, que debe describir el funcionamiento actual.
  - Cambio mínimo: dejar solo la primera oración («El Isolation Forest vigente se reentrenó … y se promovió con el criterio de no inferioridad») y mover o resumir el resto, si se quiere conservar, a la sección 2 (Metodología), donde las fechas están permitidas.
- [ ] **11.6, título** «Revisión ciega provisional de las alertas» (`pruebas.tex:385`). El contenido ya dice que una analista lo revisó. "Provisional" hoy confunde. Cambio mínimo: «Revisión ciega de las alertas».

---

## D. Fechas y cronología en las secciones 6 a 11

- [ ] `producto.tex:131`: «Desde el 8 de noviembre de 2026» y «(14 de noviembre de 2026)». Se resuelve con el ítem A1 de despliegue.
- [ ] `producto.tex:92`: «del segundo incremento», «se incorporó después», «hasta este reentrenamiento». Se resuelve con el ítem de 10.2.5 de la sección C.
- No encontré otras fechas (dd/mm o "de 2026") en las secciones 6 a 11. Expresiones como «en la configuración anterior» (`datos.tex:132`) describen una opción de configuración, no cronología: se pueden dejar.

---

## E. Puntos del relevamiento ya resueltos en `70eae78`

No hace falta revisarlos de nuevo:

| Tema | Estado en `70eae78` |
|---|---|
| FPR 1,81 → 1,06 % (Resumen, Abstract, 3, 11.5, 11.7, 14) | Resuelto. Las apariciones de 1,81 % que quedan (`producto.tex:92`, `pruebas.tex:393`, `:430`, `:458`) son de configuraciones anteriores y están rotuladas como tales |
| Latencia 13,5 → 13,33 ms; nube 3,1 → 2,8 s; 20 viajes | Resuelto |
| 801/563/203/35 pruebas; frontend 34,9 % | Resuelto (941/596/233/112; 98,3 %). Confirmado por corrida el 14/12 |
| CI en `startup_failure` | Resuelto |
| Precisión 14 de 111 → 13 de 65; "un solo etiquetador" | Resuelto en 11.6 y 14 (queda `conclusiones.tex:72`, ítem A1) |
| 34 → 36 endpoints; 16 → 19 tipos de clave de Redis | Resuelto (`arquitectura.tex:38`, `datos.tex:246`). Conteo en el código: 36 |
| Límite de intentos en la tabla de limitaciones | Resuelto (`producto.tex:238`; queda `conclusiones.tex:81`, ítem A1) |
| "Camino por defecto final" para HOLDOUT | Resuelto (se rotula «sin la puerta…»; ver C, primer ítem) |
| Regla de piso con la cláusula de novedad (`producto.tex:58`) | Resuelto |
| "Ninguna mejora se promovió" / 15 de 15 | Resuelto (14 de 15) |
| Duración de la regresión | Resuelto (unos 26 minutos). La corrida del 14/12 tardó 37 min porque corrió en paralelo con otras suites; no hace falta cambiarlo |
