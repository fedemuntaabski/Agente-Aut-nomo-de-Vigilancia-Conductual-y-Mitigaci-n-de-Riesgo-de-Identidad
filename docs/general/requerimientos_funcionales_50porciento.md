# Requerimientos, Casos de Uso e Historias de Usuario

> Fuente de la verdad para auditorías de cumplimiento de RF/RNF/HU. Versión corregida
> 2026-08-09 (alcance CU-03/CU-04 marcado explícitamente, sin dimensión "rol", catálogo
> de acciones real, RNF-03/04 y login excluidos de auditoría — ver notas de alcance en el
> cuerpo del documento).


Sistema UEBA Zero Trust — Agente autónomo + API de scoring + Dashboard

*Documento: Análisis Funcional · Estado: Hito 50% PFI*

*Versión alineada a 4 Casos de Uso (CU-01 a CU-04). Reemplaza las historias de usuario de la versión previa, que estaba armada sobre 12 casos de uso.*

1\. Alcance del relevamiento

El sistema se compone de tres partes que interactúan entre sí: un Agente instalado en el endpoint (Policy Enforcement Point), una API de Scoring con el motor de IA (Policy Decision Point), y un Dashboard web de administración. Este documento describe el alcance funcional completo del sistema a lo largo de sus 4 casos de uso, con fines de trazabilidad de diseño. La entrega del Hito 50% implementa y demuestra CU-01 y CU-02 en su totalidad; CU-03 (reentrenamiento periódico) y CU-04 (alta de usuario nuevo/cold-start) se documentan a nivel de requerimientos y casos de uso para dejar registrado el alcance final planificado del PFI, pero no forman parte de la implementación ni de la demo de esta entrega — quedan para la segunda mitad del proyecto. Los módulos, requerimientos e historias de usuario correspondientes a CU-03/CU-04 (secciones 2.5, 2.6 y Épicas 3-4) se marcan explícitamente como "Fuera de alcance del 50%" más abajo.

Actores del sistema

| **Actor**                   | **Tipo**           | **Rol**                                                                                                                        |
|-----------------------------|--------------------|--------------------------------------------------------------------------------------------------------------------------------|
| Administrador de Seguridad  | Humano             | Opera el dashboard: monitorea usuarios, ajusta umbrales/políticas y configura el reentrenamiento.                              |
| Usuario Monitoreado         | Humano (indirecto) | Genera actividad en su endpoint; es el sujeto de la observación, no interactúa directamente con el sistema.                    |
| Agente (PEP)                | Sistema            | Recolecta eventos y ejecuta/confirma las acciones de mitigación en el endpoint.                                                |
| Motor de Scoring / IA (PDP) | Sistema            | Calcula el score dinámico de riesgo, aplica el decaimiento temporal, decide acciones y gestiona el reentrenamiento del modelo. |
| Dashboard                   | Sistema            | Interfaz web de administración y visualización.                                                                                |

2\. Requerimientos Funcionales (RF)

Los requerimientos funcionales se organizan en 6 módulos, cada uno soportando directamente a uno de los 4 casos de uso definidos en la sección 4.

Módulo 1 · Recolección y envío de eventos (Agente) — soporta CU-01

| **ID** | **Requerimiento**                                                                                                                                                                                                                           |
|--------|---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| RF-01  | El agente debe capturar los eventos de actividad del usuario en su endpoint (procesos ejecutados, rutas de archivo accedidas) junto con metadatos de contexto (hora, IP local/externa, si la conexión ocurre dentro de la red corporativa). |
| RF-02  | El agente debe enviar cada evento capturado a la API mediante un canal seguro y de baja latencia, sin acumularlo en una cola local.                                                                                                         |
| RF-03  | El agente debe continuar monitoreando sin interrupción cuando el envío de un evento falla por un problema de comunicación.                                                                                                                  |

Módulo 2 · Cálculo de score dinámico y decisión de riesgo (API / PDP) — soporta CU-01

| **ID** | **Requerimiento**                                                                                                                                                                                                                                                                                                                                   |
|--------|-----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| RF-04  | La API debe recuperar el historial y la línea base de comportamiento del usuario al recibir cada evento.                                                                                                                                                                                                                                            |
| RF-05  | La API debe calcular un score dinámico de confianza aplicando el modelo de IA entrenado sobre el evento recibido y su contexto.                                                                                                                                                                                                                     |
| RF-06  | La API debe aplicar un decaimiento temporal sobre el riesgo acumulado previo del usuario, de forma que el comportamiento pasado pierda peso de forma gradual frente al reciente.                                                                                                                                                                    |
| RF-07  | La API debe comparar el score resultante contra el umbral de “alto riesgo” configurado para determinar si corresponde una acción de mitigación.                                                                                                                                                                                                     |
| RF-08  | La API debe responder al agente con una acción concreta de mitigación (catálogo implementado: alertar, notificar_admin, terminar_procesos, denegar_carpeta, terminar_y_denegar, suspender_proceso), mapeada por nivel de riesgo (bajo/medio/alto/critico) mediante una política configurable, en lugar de un único umbral binario de "alto riesgo". |
| RF-09  | La API debe registrar cada evento evaluado junto con su score y la acción decidida, para su posterior visualización en el dashboard.                                                                                                                                                                                                                |

> **Nota sobre RF-08 (agregada 2026-08-13, auditoría pre-50%).** Desde el commit `f2abe5a`
> (`api/app/scoring/hybrid_service.py`), para un `uid` con `state.total_events < 20` y un evento
> fuera de `EVENTOS_RECURSO_SENSIBLE` (`file_created`/`file_written`/`file_renamed`/`file_deleted`),
> `accion_id` se fuerza a `"alertar"` en lugar del mapeo configurable de `PUT /config/acciones`
> descrito arriba. Es una mitigación operativa de cold-start dentro de CU-01 (evitar
> `terminar_procesos`/`terminar_y_denegar` sobre un uid sin baseline propio) — **no** es una
> implementación de CU-04 (que requeriría una línea base personal real, ver RF-23/RF-25). Validado
> con `run_regression_test.py` sin nuevos MISMATCH; documentado en
> `docs/general/accion1_modo_usuario_nuevo.md` y `accion1_excepcion_recurso_y_ruido_fondo.md`. El
> texto de RF-08 arriba no refleja esta excepción — queda agregada acá para trazabilidad, pendiente
> de que el autor confirme el encuadre.

Módulo 3 · Ejecución de la mitigación en el endpoint (Agente) — soporta CU-01

| **ID** | **Requerimiento**                                                                                                                                                       |
|--------|-------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| RF-10  | El agente debe ejecutar localmente la acción de mitigación indicada por la API, sin requerir re-autenticación del usuario ni depender de un sistema externo (ej. SOAR). |
| RF-11  | El agente debe notificar a la API la confirmación de ejecución (o el motivo de falla) de la acción de mitigación aplicada.                                              |

Módulo 4 · Configuración de umbrales y políticas (Dashboard + API) — soporta CU-02

| **ID** | **Requerimiento**                                                                                                                                                                                                                                                                                                                                                             |
|--------|-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| RF-12  | El dashboard debe mostrar al administrador el listado de usuarios/entidades con su score de confianza actual en tiempo real, filtrable por nivel de riesgo. (Nota de alcance: la dimensión "rol"/"departamento" fue evaluada y descartada para esta entrega, por no existir esa información en el dataset CLUE-LDS ni en el contrato de evento; queda como extensión futura.) |
| RF-13  | El dashboard debe permitir al administrador modificar un umbral de riesgo existente o definir una nueva regla de política (condición de nivel de riesgo → acción). (Misma nota de alcance que RF-12: sin dimensión "rol" en esta entrega.)                                                                                                                                    |
| RF-14  | El dashboard debe enviar la actualización de política a la API mediante un endpoint de configuración dedicado.                                                                                                                                                                                                                                                                |
| RF-15  | La API debe validar la consistencia de toda política recibida (rangos no solapados, acciones reconocidas) antes de persistirla, rechazando configuraciones inválidas.                                                                                                                                                                                                         |
| RF-16  | La API debe aplicar la política actualizada a las evaluaciones de score siguientes sin requerir reinicio del agente ni de la API.                                                                                                                                                                                                                                             |
| RF-17  | El sistema debe mantener un historial de versiones de las políticas de umbral/acción, visible desde el dashboard, para su trazabilidad y auditoría.                                                                                                                                                                                                                           |

Módulo 5 · Reentrenamiento periódico del modelo (API + Dashboard) — soporta CU-03 — FUERA DE ALCANCE DEL 50%

| **ID** | **Requerimiento**                                                                                                                                                                                           |
|--------|-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| RF-18  | El dashboard debe permitir al administrador configurar la periodicidad de reentrenamiento del modelo y una ventana horaria de bajo impacto.                                                                 |
| RF-19  | La API debe recopilar, al cumplirse el disparador de reentrenamiento (automático o manual), los eventos acumulados desde el último entrenamiento. (Nota: la redacción original incluía "respetando criterios de anonimización de identificadores"; se retira porque ese paso protegía la integridad del dataset sintético CLUE-LDS específicamente, no es un requisito aplicable a los eventos reales capturados en producción para este proyecto.) |
| RF-20  | La API debe reentrenar el modelo de IA en un proceso aislado del que sirve las predicciones en producción, sin introducir latencia adicional en la evaluación de eventos en curso.                          |
| RF-21  | La API debe validar el nuevo modelo entrenado, comparando sus métricas (ej. tasa de falsos positivos) contra el modelo vigente, antes de promoverlo a producción.                                           |
| RF-22  | El sistema debe registrar un log de cada reentrenamiento (fecha, cantidad de eventos usados, variación de métricas), visible desde el dashboard.                                                            |

Módulo 6 · Alta de usuario nuevo y cold-start (Agente + API + Dashboard) — soporta CU-04 — FUERA DE ALCANCE DEL 50%

| **ID** | **Requerimiento**                                                                                                                                                                                |
|--------|--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| RF-23  | El agente debe comenzar a recolectar y reportar eventos del usuario desde el momento en que se instala/activa en su equipo.                                                                      |
| RF-24  | La API debe identificar cuándo un usuario no cuenta con línea base suficiente (por debajo de un umbral mínimo configurable de días/eventos) y marcarlo en un estado “en período de aprendizaje”. |
| RF-25  | La API debe aplicar, durante el período de aprendizaje, una política más permisiva/informativa configurable (por ejemplo, solo generar alertas sin bloquear).                                    |
| RF-26  | El dashboard debe mostrar a los usuarios en período de aprendizaje en una vista diferenciada, con un indicador de progreso hacia la línea base mínima.                                           |
| RF-27  | La API debe transicionar automáticamente al usuario del estado “en período de aprendizaje” al modo de evaluación normal al alcanzar el umbral mínimo de datos, y el dashboard debe reflejarlo.   |

3\. Requerimientos No Funcionales (RNF)

Los requerimientos no funcionales son transversales: no se atan a un único caso de uso, sino que son criterios de calidad aplicables a varios de ellos.

| **ID** | **Categoría**  | **Requerimiento**                                                                                                                                                                                                                                                                                          |
|--------|----------------|------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| RNF-01 | Rendimiento    | El cálculo del score de riesgo para un evento individual debe completarse en un tiempo que no introduzca demora perceptible en el flujo de trabajo del usuario monitoreado.                                                                                                                                |
| RNF-02 | Rendimiento    | El sondeo de señales locales por parte del agente debe tener una frecuencia configurable, sin generar un consumo de CPU/memoria perceptible en el equipo del usuario.                                                                                                                                      |
| RNF-03 | Seguridad      | Toda operación de escritura sobre estado o configuración (envío de eventos, cambios de política, disparo de reentrenamiento) debe requerir autenticación mediante clave de API. (Nota de alcance: excluido de la auditoría de cumplimiento de esta entrega, por decisión del autor.)                       |
| RNF-04 | Seguridad      | El agente no debe decidir de forma autónoma qué proceso o recurso restringir más allá de la acción indicada por la API; la decisión de riesgo debe originarse siempre en el motor de scoring central. (Nota de alcance: excluido de la auditoría de cumplimiento de esta entrega, por decisión del autor.) |
| RNF-05 | Confiabilidad  | Un evento que no pueda enviarse al motor de scoring por una falla transitoria de red no debe interrumpir el monitoreo continuo del agente.                                                                                                                                                                 |
| RNF-06 | Confiabilidad  | Las acciones de mitigación aplicadas sobre un endpoint deben poder revertirse mediante un procedimiento definido, sin dejar el equipo restringido de forma permanente.                                                                                                                                     |
| RNF-07 | Escalabilidad  | El motor de scoring debe soportar múltiples usuarios de forma concurrente, manteniendo el estado y la línea base de cada uno de forma independiente.                                                                                                                                                       |
| RNF-08 | Mantenibilidad | Los umbrales de riesgo, las reglas de política y la periodicidad de reentrenamiento deben poder modificarse desde el dashboard sin reiniciar ni redesplegar ningún componente del sistema.                                                                                                                 |
| RNF-09 | Usabilidad     | El dashboard debe representar el nivel de riesgo de cada usuario mediante indicadores visuales (color/ícono) que permitan priorizar de un vistazo.                                                                                                                                                         |
| RNF-10 | Disponibilidad | El reentrenamiento del modelo debe ejecutarse en un proceso aislado del que sirve las predicciones en producción, de forma que una falla o demora en el entrenamiento no degrade la evaluación de eventos en curso.                                                                                        |
| RNF-11 | Explicabilidad | Las decisiones de riesgo alto que derivan en una acción de mitigación deben poder acompañarse de una justificación legible (qué factores/comportamiento la motivaron), no solo un número de score.                                                                                                         |
| RNF-12 | Portabilidad   | El agente debe ser compatible con el sistema operativo Windows, dado que el escenario de despliegue objetivo son endpoints corporativos Windows.                                                                                                                                                           |

4\. Casos de Uso

CU-01 — Detección de desviación conductual y aislamiento automático del proceso

**Actor principal:** Agente local (PEP) + API (PDP)

**Disparador:** El usuario ejecuta una acción que se aparta significativamente de su línea base de comportamiento (ej. accede a una carpeta de archivos que nunca había tocado, en un horario atípico).

**Flujo principal:**

> 1\. El agente instalado en el endpoint captura el evento (proceso ejecutado, ruta de archivo accedida) junto con metadatos de contexto (hora, IP local/externa, si es red corporativa).
>
> 2\. El agente envía el evento a la API mediante un canal seguro y de baja latencia.
>
> 3\. La API recupera el historial y la línea base del usuario, calcula el score dinámico de confianza aplicando el modelo de IA (ej. Isolation Forest u otro algoritmo entrenado) y aplica el decaimiento temporal correspondiente al riesgo acumulado previo.
>
> 4\. Si el score supera el umbral de "alto riesgo" configurado, la API responde al agente con una acción concreta (ej. terminar_procesos, terminar_y_denegar).
>
> 5\. El agente ejecuta la restricción localmente (sin re-login, sin depender de un tercero como SOAR) y notifica a la API la confirmación de ejecución.
>
> 6\. El evento y la acción tomada quedan registrados para el dashboard.

**Postcondición:** El score del usuario queda actualizado; el incidente aparece en el dashboard con severidad y acción aplicada.

**Valor diferencial:** A diferencia de Sentinel/Splunk UBA/Exabeam (que detectan y alertan pero delegan la respuesta), acá el cierre del ciclo detección→decisión→acción es autónomo y ocurre en el propio endpoint.

CU-02 — Ajuste de umbrales y políticas de respuesta desde el dashboard

**Actor principal:** Administrador de seguridad (vía Dashboard) → API

**Disparador:** El administrador quiere adaptar la sensibilidad del sistema a un contexto específico (ej. un área con datos más sensibles, o para reducir falsos positivos reportados).

**Flujo principal:**

> 1\. El administrador inicia sesión en el dashboard y visualiza el listado de usuarios/entidades con su score de confianza actual en tiempo real (filtrado por nivel de riesgo).
>
> 2\. Selecciona un umbral existente (ej. "riesgo moderado: 40–60") y lo modifica, o define una nueva regla: "si nivel = alto → terminar_procesos; si nivel = critico → terminar_y_denegar".
>
> 3\. El dashboard envía la actualización a la API mediante un endpoint de configuración (ej. PUT /policies/thresholds).
>
> 4\. La API valida la consistencia de la política (rangos no solapados, acciones válidas) y la persiste, aplicándola a partir de ese momento a nuevas evaluaciones de score.
>
> 5\. El dashboard confirma visualmente el cambio y muestra un historial de versiones de política (para trazabilidad/auditoría).

**Postcondición:** Las próximas evaluaciones de riesgo usan la política actualizada sin necesidad de reiniciar el agente ni la API.

**Valor diferencial:** Resuelve directamente lo relevado en la encuesta ("¿su API debe ser agresiva o informativa?") permitiendo calibrar el sistema sin intervención de desarrollo, cerrando la brecha de "falta de explicabilidad/personalización" mencionada en las limitaciones del estado del arte.

CU-03 — Reentrenamiento periódico del modelo de IA sin afectar el entorno productivo — FUERA DE ALCANCE DEL 50%

**Actor principal:** API (motor de IA) + Dashboard (configuración)

**Disparador:** Se cumple el período de reentrenamiento configurado (ej. cada 7 días) o el administrador lo dispara manualmente.

**Flujo principal:**

> 1\. Desde el dashboard, el administrador configura la periodicidad de reentrenamiento y una ventana horaria de bajo impacto (ej. madrugada).
>
> 2\. Llegado el momento, la API recopila los eventos acumulados desde el último entrenamiento (respetando la anonimización de identificadores, similar al criterio usado en CLUE-LDS) y reconstruye/actualiza la línea base de comportamiento por usuario.
>
> 3\. El motor de IA se reentrena en un proceso paralelo/aislado del que sirve las predicciones en producción, para no introducir latencia en la evaluación de eventos en curso.
>
> 4\. Al finalizar, la API valida el nuevo modelo (ej. comparando métricas de falsos positivos contra el modelo anterior) antes de promoverlo a producción.
>
> 5\. El dashboard muestra un log del reentrenamiento: fecha, cantidad de eventos usados, variación de métricas.

**Postcondición:** El modelo se actualiza incorporando comportamientos nuevos (cambios de rol, nuevas herramientas), mitigando la degradación del modelo mencionada como limitación reportada por otros autores, sin interrumpir el monitoreo activo.

**Valor diferencial:** Aborda explícitamente el problema de "degradación del modelo ante cambios de comportamiento" documentado en el estado del arte, con un mecanismo configurable y controlado desde el dashboard.

CU-04 — Alta de un usuario nuevo y manejo del período de cold-start — FUERA DE ALCANCE DEL 50%

**Actor principal:** Agente (recolección) + API (modelo) + Dashboard (visibilidad)

**Disparador:** Se detecta actividad de un uid sin historial previo en el sistema (usuario nuevo o que cambió de rol).

**Flujo principal:**

> 1\. El agente comienza a reportar eventos del usuario apenas se instala/activa en su equipo.
>
> 2\. La API identifica que no existe línea base suficiente (por ejemplo, menos de X días/eventos acumulados) y marca al usuario con un estado especial "en período de aprendizaje" en lugar de aplicarle directamente el score de riesgo estándar.
>
> 3\. Durante ese período, la API aplica una política más permisiva/informativa configurable (ej. solo generar alertas, sin bloquear), evitando los falsos positivos típicos del cold-start señalados en la literatura (Villarreal-Vásquez et al., Benova & Hudec).
>
> 4\. El dashboard muestra a estos usuarios en una vista diferenciada (ej. "en calibración") con una barra de progreso o indicador de cuántos eventos/días faltan para tener una línea base confiable.
>
> 5\. Al completarse el umbral mínimo de datos, la API transiciona automáticamente al usuario al modo de evaluación normal, y el dashboard lo refleja.

**Postcondición:** El usuario nuevo queda bajo monitoreo estándar sin haber generado fricción/bloqueos injustificados durante su etapa inicial.

**Valor diferencial:** Traduce en un mecanismo concreto del sistema una de las limitaciones más citadas en el estado del arte (cold-start), algo que ni Sentinel, Splunk UBA ni Exabeam resuelven de forma nativa y configurable por el administrador.

5\. Historias de Usuario

Convención: “Como \<rol\>, quiero \<funcionalidad\>, para \<beneficio\>”. Los criterios de aceptación se escriben en formato Dado/Cuando/Entonces, y cada historia indica su prioridad (Alta/Media/Baja), el caso de uso del que deriva y los requerimientos que cubre.

Épica 1 — Detección y mitigación autónoma (CU-01)

HU-01 — Capturar eventos de actividad con contexto

Como agente de monitoreo, quiero capturar cada evento de actividad del usuario (proceso ejecutado, archivo accedido) junto con su contexto (hora, IP, si es red corporativa), para poder alimentar al motor de scoring con evidencia suficiente para evaluar el riesgo.

> • Dado que el usuario ejecuta una acción monitoreada, cuando el agente la detecta, entonces genera un evento con los metadatos de contexto correspondientes.
>
> • Dado que la acción se realiza fuera de la red corporativa, cuando se genera el evento, entonces el flag de red se marca como externo.

**Prioridad:** Alta · **Caso de uso:** CU-01 · **Requisitos:** RF-01

HU-02 — Enviar eventos a la API en tiempo real

Como agente de monitoreo, quiero enviar cada evento capturado a la API en tiempo real mediante un canal seguro, para que el score del usuario se actualice sin demora.

> • Dado que se generó un evento, cuando el agente lo procesa, entonces lo envía a la API mediante un canal autenticado y de baja latencia.
>
> • Dado que el envío falla por un problema de red, cuando ocurre el error, entonces el agente continúa monitoreando sin interrumpirse.

**Prioridad:** Alta · **Caso de uso:** CU-01 · **Requisitos:** RF-02, RF-03

HU-03 — Calcular el score dinámico de riesgo con decaimiento temporal

Como motor de scoring, quiero calcular el score dinámico de confianza del usuario aplicando el modelo de IA y el decaimiento temporal del riesgo previo, para reflejar tanto la desviación puntual como la tendencia reciente de comportamiento.

> • Dado que llega un evento nuevo, cuando se procesa, entonces se recupera la línea base del usuario y se calcula el score aplicando el modelo entrenado.
>
> • Dado que existe riesgo acumulado de una sesión anterior, cuando se calcula el nuevo score, entonces ese riesgo previo se pondera con el decaimiento temporal configurado.
>
> • Dado que el score resultante supera el umbral de alto riesgo, cuando se completa el cálculo, entonces se determina y devuelve una acción concreta de mitigación al agente.

**Prioridad:** Alta · **Caso de uso:** CU-01 · **Requisitos:** RF-04 a RF-09

HU-04 — Ejecutar la restricción localmente en el endpoint

Como agente instalado en el endpoint, quiero ejecutar localmente la acción de mitigación indicada por la API, para contener el riesgo de forma inmediata sin depender de un re-login ni de un sistema externo.

> • Dado que la API responde con una acción de mitigación, cuando el agente la recibe, entonces la ejecuta en el endpoint sin requerir intervención del usuario.
>
> • Dado que la acción se ejecutó correctamente, cuando finaliza, entonces el agente notifica la confirmación a la API para que quede registrada.

**Prioridad:** Alta · **Caso de uso:** CU-01 · **Requisitos:** RF-10, RF-11

Épica 2 — Configuración de umbrales y políticas (CU-02)

HU-05 — Ver listado de usuarios con score en tiempo real

Como administrador de seguridad, quiero ver el listado de usuarios con su score de confianza actual, filtrable por nivel de riesgo, para priorizar dónde ajustar la política.

> • Dado que ingreso al dashboard, cuando visualizo el listado, entonces veo el score actual de cada usuario.
>
> • Dado que aplico un filtro por nivel de riesgo, cuando lo confirmo, entonces el listado se actualiza mostrando solo los usuarios de ese nivel.

**Prioridad:** Media · **Caso de uso:** CU-02 · **Requisitos:** RF-12

HU-06 — Modificar o crear una regla de umbral/política

Como administrador de seguridad, quiero modificar un umbral existente o definir una nueva regla de política (nivel de riesgo → acción), para adaptar la sensibilidad del sistema a un contexto específico.

> • Dado que selecciono un umbral existente, cuando lo modifico y confirmo, entonces la API valida la consistencia de la política antes de persistirla.
>
> • Dado que defino una regla con rangos solapados, cuando intento guardarla, entonces la API la rechaza y el dashboard muestra el error.
>
> • Dado que la política es válida, cuando se persiste, entonces se aplica a las próximas evaluaciones sin reiniciar el agente ni la API.

**Prioridad:** Alta · **Caso de uso:** CU-02 · **Requisitos:** RF-13, RF-14, RF-15, RF-16

HU-07 — Ver historial de versiones de políticas

Como administrador de seguridad, quiero ver un historial de las versiones de política aplicadas, para poder auditar cuándo y por qué cambió la sensibilidad del sistema.

> • Dado que se guardó un cambio de política, cuando consulto el historial, entonces veo la versión anterior y la nueva con fecha de aplicación.

**Prioridad:** Media · **Caso de uso:** CU-02 · **Requisitos:** RF-17

Épica 3 — Reentrenamiento periódico del modelo (CU-03) — FUERA DE ALCANCE DEL 50%

HU-08 — Configurar periodicidad y ventana de reentrenamiento

Como administrador de seguridad, quiero configurar cada cuánto se reentrena el modelo y en qué ventana horaria, para minimizar el impacto sobre el entorno productivo.

> • Dado que ingreso una periodicidad y una ventana horaria válidas, cuando guardo, entonces la configuración se persiste.

**Prioridad:** Baja · **Caso de uso:** CU-03 · **Requisitos:** RF-18

HU-09 — Reentrenar el modelo sin afectar producción

Como motor de IA, quiero reentrenarme en un proceso aislado del que sirve las predicciones en producción, y validar mis métricas antes de reemplazar el modelo vigente, para incorporar comportamientos nuevos sin degradar la evaluación en curso.

> • Dado que se cumple el disparador de reentrenamiento, cuando comienza el proceso, entonces se recopilan los eventos acumulados desde el último entrenamiento de forma anonimizada.
>
> • Dado que el reentrenamiento finaliza, cuando se comparan las métricas del nuevo modelo contra el vigente, entonces solo se promueve a producción si iguala o mejora al modelo anterior.

**Prioridad:** Alta · **Caso de uso:** CU-03 · **Requisitos:** RF-19, RF-20, RF-21

HU-10 — Ver el log de reentrenamientos

Como administrador de seguridad, quiero ver un log de cada reentrenamiento (fecha, eventos usados, variación de métricas), para verificar que el modelo se está actualizando correctamente.

> • Dado que se completó un reentrenamiento, cuando consulto el dashboard, entonces veo el registro correspondiente con sus métricas.

**Prioridad:** Baja · **Caso de uso:** CU-03 · **Requisitos:** RF-22

Épica 4 — Alta de usuario nuevo y cold-start (CU-04) — FUERA DE ALCANCE DEL 50%

HU-11 — Marcar usuario nuevo en período de aprendizaje

Como motor de scoring, quiero identificar cuándo un usuario no tiene línea base suficiente y aplicarle una política más permisiva mientras la construye, para evitar bloqueos injustificados durante el cold-start.

> • Dado que un usuario nuevo empieza a generar eventos, cuando no alcanza el mínimo de días/eventos configurado, entonces se lo marca en estado "en período de aprendizaje".
>
> • Dado que un usuario está en período de aprendizaje, cuando se detecta una desviación, entonces se genera únicamente una alerta informativa, sin bloquear.

**Prioridad:** Alta · **Caso de uso:** CU-04 · **Requisitos:** RF-23, RF-24, RF-25

HU-12 — Ver usuarios en calibración en el dashboard

Como administrador de seguridad, quiero ver a los usuarios en período de aprendizaje en una vista diferenciada con indicador de progreso, para distinguirlos de los usuarios bajo evaluación estándar.

> • Dado que hay usuarios en período de aprendizaje, cuando abro el dashboard, entonces los veo agrupados con un indicador de cuánto falta para alcanzar la línea base mínima.

**Prioridad:** Media · **Caso de uso:** CU-04 · **Requisitos:** RF-26

HU-13 — Transicionar automáticamente a evaluación normal

Como motor de scoring, quiero transicionar automáticamente a un usuario del período de aprendizaje al modo de evaluación estándar al alcanzar la línea base mínima, para que quede bajo el mismo nivel de monitoreo que el resto sin intervención manual.

> • Dado que un usuario alcanza el umbral mínimo de datos, cuando se evalúa su próximo evento, entonces pasa a evaluación estándar y el dashboard refleja el cambio de estado.

**Prioridad:** Media · **Caso de uso:** CU-04 · **Requisitos:** RF-27

Épica 5 — Transversal

HU-14 — Autenticar operaciones sensibles con clave de API

Como responsable de seguridad del sistema, quiero que toda operación que modifique estado o configuración exija una clave de API válida, para evitar que un tercero no autorizado altere el comportamiento del sistema. (Nota de alcance: excluida de la auditoría de cumplimiento de esta entrega, por decisión del autor — ver RNF-03.)

> • Dado que se intenta enviar un evento, cambiar una política o disparar un reentrenamiento, cuando no se provee una clave válida, entonces la operación se rechaza.

**Prioridad:** Alta · **Caso de uso:** Transversal · **Requisitos:** RNF-03
