# Requerimientos, Casos de Uso e Historias de Usuario

Agente autónomo UEBA / Zero Trust con score dinámico de confianza

Proyecto Final de Ingeniería

Versión 7.5 — 15 de octubre de 2026

Nota sobre esta versión: reconstruida a partir del historial de versiones (v2 a v6), la documentación del PFI y el estado del repositorio registrado a septiembre de 2026, sin el archivo v6 a la vista. Los puntos cuya redacción es nueva están listados en el Anexo B para contrastarlos contra la v6.


## 1. Alcance del relevamiento

Este documento define el análisis funcional del sistema propuesto: un agente local (PEP) que recolecta telemetría de actividad, una API central (PDP) que calcula un score dinámico de riesgo con un modelo híbrido Isolation Forest + LSTM Autoencoder y decide la acción, y un dashboard para visualizar el estado de los usuarios y administrar las políticas. La arquitectura sigue los lineamientos de NIST SP 800-207 (separación entre punto de decisión y punto de aplicación de políticas).

El análisis se organiza en cuatro casos de uso que cubren la lógica de negocio completa: detección y mitigación (CU-01), ajuste de políticas (CU-02), reentrenamiento periódico (CU-03) y alta de usuarios con período de aprendizaje (CU-04). La integración con sistemas IAM se trata como módulo transversal (Keycloak integrado y validado en vivo; Microsoft Entra ID implementado, sin validación en vivo).

Cada requerimiento indica su estado de implementación. Las limitaciones que persisten se declaran en la columna de estado: promoción real de un modelo mejor aún sin ejercitar, explicabilidad limitada a Isolation Forest y latencia medida solo en local (Redis en memoria, sin Postgres).

Convención de estados: Implementado (cumple lo especificado), Parcial (cumple con una limitación declarada), No implementado, No verificable (no hay criterio medible).


## Actores

Extraídos literalmente de los campos "Actor principal" de los CU y de los roles "Como…" de las HU.

| CU | Actor principal (literal) |
|---|---|
| CU-01 | Agente local (PEP) — actor secundario: API de scoring (PDP) |
| CU-02 | Administrador de seguridad |
| CU-03 | Planificador del sistema — actor secundario: administrador |
| CU-04 | Agente local / API — actor secundario: administrador |

Roles que enuncian las historias de usuario: administrador de seguridad; analista de seguridad.

## 2. Requerimientos funcionales


### Módulo 1 — Agente local y recolección de telemetría (CU-01)

| ID | Requerimiento | Prioridad | Estado | CU que soporta | HU |
|---|---|---|---|---|---|
| RF-01 | El agente local (PEP) debe ejecutarse en segundo plano y recolectar metadatos de actividad del usuario: procesos ejecutados, accesos a archivos y carpetas, aplicaciones utilizadas y conexiones a recursos de red. No captura contenido, pantallas ni pulsaciones de teclado. Los metadatos incluyen nombres de archivo y de proceso, IP y puerto remotos y el identificador host-usuario. | Alta | Implementado | CU-01 | HU-01 |
| RF-02 | El agente debe enviar los eventos recolectados a la API central por un canal autenticado, identificándose con una clave propia por agente, y conservarlos en un buffer local cuando la API no esté disponible. | Alta | Implementado — https obligatorio fuera de loopback (ver RNF-13); la clave de administración sigue aceptada como bypass del nivel agente | CU-01 | HU-01 |


### Módulo 2 — Motor de scoring y decisión (PDP) (CU-01)

| ID | Requerimiento | Prioridad | Estado | CU que soporta | HU |
|---|---|---|---|---|---|
| RF-03 | La API debe calcular, para cada evento recibido, un score de riesgo en escala 0–100 mediante el modelo híbrido Isolation Forest + LSTM Autoencoder. Con cobertura completa se combinan ambos modelos (50/50); con cobertura parcial (el usuario aún no completó una secuencia de 50 eventos de tipo conocido para el LSTM) se usa solo Isolation Forest. Los identificadores de tipo IP y las cuentas de volumen muy alto (más de 500 000 eventos) quedan sin score. | Alta | Implementado | CU-01 | HU-02 |
| RF-04 | El score debe mantener continuidad entre sesiones del mismo usuario y aplicar un decaimiento temporal del riesgo acumulado según el tiempo transcurrido sin actividad. El decaimiento se aplica al cerrar cada día calendario; dentro del día el score es provisional y no modifica el acumulado. | Alta | Implementado | CU-01 | HU-02 |
| RF-05 | La API debe asignar a cada evento un nivel de riesgo a partir de los umbrales vigentes (por defecto: bajo [0,40), medio [40,70), alto [70,90), crítico [90,100], implementado como [90,100.0001) para que el score 100 tenga nivel). | Alta | Implementado | CU-01 | HU-02 |
| RF-06 | La API debe aplicar una regla de piso que eleve el nivel mínimo cuando al menos uno de los dos modelos marca anomalía, evitando que el blend diluya una señal fuerte. | Media | Implementado | CU-01 | HU-02 |
| RF-07 | La API debe devolver al agente, en la respuesta del evento, la acción de mitigación correspondiente al nivel asignado según el mapeo nivel→acción vigente. Mapeo por defecto: bajo, medio y alto → alertar; crítico → terminar_y_denegar (configurable, RF-14). | Alta | Implementado | CU-01 | HU-03 |


### Módulo 3 — Respuesta adaptativa y mitigación (CU-01)

| ID | Requerimiento | Prioridad | Estado | CU que soporta | HU |
|---|---|---|---|---|---|
| RF-08 | El sistema debe ofrecer un catálogo de acciones de mitigación: alertar, terminar_procesos, denegar_carpeta, terminar_y_denegar, suspender_proceso (reversible) y notificar_admin (no ejecuta nada en el agente; el correo lo dispara la configuración de niveles que notifican, RF-15). | Alta | Implementado | CU-01 | HU-03 |
| RF-09 | El estado vigente de cada usuario (último score, nivel, acción y explicación) y una lista acotada de eventos recientes (score, nivel, acción y explicación) se mantienen en Redis. El historial diario (Postgres) guarda una fila por día cerrado con score, nivel, acción sugerida, explicación y motivo del último evento del día. Los eventos crudos se persisten uno por uno, sin score. | Alta | Implementado | CU-01 | HU-05, HU-15 |
| RF-10 | El agente debe ejecutar localmente la acción recibida, sin requerir un nuevo inicio de sesión del usuario, y confirmar a la API el resultado de la ejecución. | Alta | Implementado | CU-01 | HU-03 |
| RF-11 | El agente debe permitir revertir las acciones de enforcement aplicadas (restitución de permisos de carpeta, reanudación de procesos suspendidos). | Media | Implementado — terminar_procesos no es reversible por limitación del SO (ver RNF-06) | CU-01 | HU-04 |


### Módulo 4 — Panel de administración y gestión de políticas (CU-02)

| ID | Requerimiento | Prioridad | Estado | CU que soporta | HU |
|---|---|---|---|---|---|
| RF-12 | El administrador debe poder modificar desde el dashboard los umbrales que delimitan cada nivel de riesgo, con validación de rangos contiguos y sin solapamiento. Nota de alcance: la dimensión "rol" en los umbrales fue descartada. | Alta | Implementado | CU-02 | HU-06 |
| RF-13 | El administrador debe poder definir la cantidad de niveles de riesgo (entre 3 y 6), cuyo orden se deriva de los umbrales configurados. Nota de alcance: reglas libres sin orden (motor de reglas) quedan fuera de alcance. La cantidad de niveles se define por API (PUT /config/umbrales junto con acciones y notif_niveles); el dashboard edita los rangos de los niveles existentes pero no agrega ni quita niveles, y el nivel alto no puede eliminarse (regla de piso). | Media | Implementado (alcance A) | CU-02 | HU-06 |
| RF-14 | El administrador debe poder configurar qué acción de mitigación se ejecuta para cada nivel de riesgo, validada contra los niveles vigentes. | Alta | Implementado | CU-02 | HU-06 |
| RF-15 | El administrador debe poder configurar qué niveles de riesgo disparan una notificación por correo, con un intervalo mínimo entre notificaciones por usuario (debounce). | Media | Implementado | CU-02 | HU-07 |
| RF-16 | El dashboard debe mostrar el listado de usuarios monitoreados con su score, nivel, estado de aprendizaje e historial, y el detalle de eventos recientes de cada uno. | Alta | Implementado | CU-02 | HU-05 |
| RF-17 | Cada cambio de política (umbrales, acciones, notificaciones, reentrenamiento y umbral de aprendizaje) debe registrarlo la API en un historial append-only con fecha, valores anteriores y nuevos e identificador del actor (hash de la clave, no de la persona), consultable en una vista de auditoría. No se numeran versiones ni se restauran. | Media | Implementado | CU-02 | HU-07 |


### Módulo 5 — Ciclo de vida del modelo y reentrenamiento (CU-03)

| ID | Requerimiento | Prioridad | Estado | CU que soporta | HU |
|---|---|---|---|---|---|
| RF-18 | El administrador debe poder configurar la periodicidad (1–365 días) y la ventana horaria del reentrenamiento, y el sistema debe persistir esa configuración. | Baja | Implementado — el planificador solo dispara dentro de la ventana horaria configurada | CU-03 | HU-08 |
| RF-19 | El sistema debe recopilar los eventos crudos recibidos desde el último entrenamiento para usarlos como insumo del reentrenamiento. Nota: los datos de producción no se anonimizan; la anonimización aplicaba al dataset de referencia. | Alta | Implementado | CU-03 | HU-09 |
| RF-20 | El reentrenamiento debe ejecutarse en un proceso aislado del que atiende producción, disparado por un planificador cuando se cumple la periodicidad configurada. | Alta | Implementado | CU-03 | HU-09 |
| RF-21 | El sistema debe promover el modelo nuevo solo si iguala o mejora las métricas del modelo vigente, reemplazándolo sin reiniciar la API. | Alta | Parcial — la comparación funciona; ninguna corrida real promovió un modelo todavía | CU-03 | HU-09 |
| RF-22 | El sistema debe registrar cada reentrenamiento (fecha, eventos utilizados, variación de métricas, actor) y mostrarlo en el dashboard; también admite carga manual. | Baja | Implementado | CU-03 | HU-10 |


### Módulo 6 — Alta de usuario nuevo y cold-start (CU-04)

| ID | Requerimiento | Prioridad | Estado | CU que soporta | HU |
|---|---|---|---|---|---|
| RF-23 | El sistema debe dar de alta automáticamente a un usuario no visto previamente al recibir su primer evento, sin intervención del administrador. | Alta | Implementado | CU-04 | HU-11 |
| RF-24 | Todo usuario nuevo debe quedar en estado "en aprendizaje" hasta acumular un umbral de eventos configurable en runtime (por defecto 20, rango 1–1000). El umbral es también el N_MIN del baseline personal: modificarlo mueve el score numérico, y subirlo reingresa a aprendizaje a quien ya había salido. | Alta | Implementado | CU-04 | HU-11, HU-12 |
| RF-25 | Durante el aprendizaje, el sistema debe atenuar la acción de mitigación (no el nivel informado), forzándola a "alertar", salvo para eventos sobre recursos sensibles, que se tratan con la política normal. Recurso sensible son los eventos de archivo (file_created, file_written, file_renamed, file_deleted), decididos solo por el tipo de evento reportado. El texto descriptivo por nivel (accion_sugerida) no es la acción ejecutada, y la notificación por correo no se atenúa por diseño: el administrador debe enterarse igual. | Alta | Implementado | CU-04 | HU-11 |
| RF-26 | El dashboard debe indicar qué usuarios están en aprendizaje y su progreso respecto del umbral, consumiendo el estado que expone la API. | Media | Implementado | CU-04 | HU-12 |
| RF-27 | La transición de "en aprendizaje" a monitoreo normal debe ser automática al alcanzar el umbral (el evento número N, con N igual al umbral, ya se evalúa sin atenuación). | Media | Implementado | CU-04 | HU-13 |


### Módulo 7 — Integración con sistemas IAM (transversal)

| ID | Requerimiento | Prioridad | Estado | CU que soporta | HU |
|---|---|---|---|---|---|
| RF-28 | La API debe consultar a uno o más proveedores IAM externos el rol y departamento del usuario monitoreado para mostrar el contexto organizacional del usuario, mediante un adaptador (IAMProvider) con un registro de tipos (Mock, Keycloak y Microsoft Entra ID), seleccionable por configuración (por defecto desactivado; en el despliegue AWS, Keycloak activo). Limitación conocida: consulta síncrona con timeout corto en caché miss. | Media | Implementado — Keycloak validado en vivo (26.8.1; local 2026-10-14 y EC2 2026-10-15); Entra ID implementado sin validación en vivo (sin tenant) | Transversal | HU-16 |
| RF-29 | La respuesta del IAM debe cachearse (TTL 30 min) y, ante falla o indisponibilidad del proveedor, el scoring debe continuar sin el contexto IAM (fail-safe); la falla se cachea 60 s para no pagar el timeout en cada evento. | Media | Implementado | Transversal | HU-16 |
| RF-30 | El contexto obtenido del IAM (rol y departamento) debe quedar como último valor por usuario y viajar en la respuesta del evento evaluado; no se persiste por evento. | Baja | Implementado | Transversal | HU-16 |
| RF-31 | En cada cambio de nivel de riesgo de un usuario, la API debe informar el nuevo nivel al proveedor IAM configurado (Keycloak: atributo ueba_risk_level del usuario; Entra ID: extensionAttribute1), para que el IAM pueda aplicar sus propias políticas de acceso (por ejemplo, exigir un segundo factor en el próximo login con riesgo alto o crítico). La sincronización no debe bloquear ni alterar la evaluación del evento (fail-safe): si el IAM no responde, se reintenta en el próximo evento del usuario. | Media | Implementado | Transversal | HU-17 |
| RF-32 | Cuando el nivel de un usuario llega a crítico, la API debe solicitar al proveedor IAM el cierre de todas las sesiones abiertas de ese usuario (Keycloak: logout; Entra ID: revokeSignInSessions). Con nivel alto no se cierran sesiones: solo se endurece el próximo login. | Media | Implementado | Transversal | HU-17 |
| RF-33 | El administrador debe poder agregar, ordenar, probar y quitar proveedores IAM desde el dashboard, sin reiniciar la API. El secreto del proveedor no se guarda: se referencia por el nombre de una variable de entorno del servidor. Cada cambio queda auditado (RF-17). Sin proveedores guardados rige la configuración del entorno, que el dashboard muestra como desplegada. | Media | Implementado | Transversal | HU-16 |
| RF-34 | Con varios proveedores IAM (máximo 5), la API debe consultarlos en orden de precedencia: gana el primero que conoce al usuario y la falla de uno pasa al siguiente. | Media | Implementado | Transversal | HU-16 |


## 3. Requerimientos no funcionales

| ID | Categoría | Requerimiento | Estado |
|---|---|---|---|
| RNF-01 | Rendimiento | La evaluación de un evento debe completarse en tiempo casi real, sin demora perceptible para la toma de decisión. | Parcial — medido extremo a extremo desde el cliente (n = 1000, 2026-10-09): p95 14,9 ms, p99 148,9 ms; en loopback con Redis en memoria y sin Postgres, sin medición en la EC2 |
| RNF-02 | Eficiencia | El agente debe ser liviano y no degradar el uso normal del equipo. | Implementado — umbral ≤ 5 % de CPU y ≤ 150 MB de RSS; medido 30 min (2026-10-08): CPU media 0,09 %, RSS máx. 33,3 MB, con mitigaciones simuladas y sin ráfagas |
| RNF-03 | Seguridad | Toda operación de configuración debe requerir autenticación de administrador; el dashboard requiere inicio de sesión. | Parcial — login con credencial fija |
| RNF-04 | Seguridad / arquitectura | El agente no toma decisiones de riesgo por sí mismo: solo ejecuta lo que decide el PDP (separación PEP/PDP según NIST SP 800-207). | Implementado |
| RNF-05 | Disponibilidad | Ante caída de la API o errores de autenticación, el agente no debe detenerse: los eventos no enviados se conservan en un buffer local acotado (TTL 3 h, tope 20 000; los descartes se registran) y se reenvían al restablecerse la conexión, con reintentos y circuit breaker. | Parcial — hay descarte por TTL y tope |
| RNF-06 | Reversibilidad | Las acciones de mitigación deben poder revertirse siempre que el sistema operativo lo permita. | Parcial — terminar_procesos no reversible |
| RNF-07 | Configurabilidad | Umbrales, acciones, notificaciones, umbral de aprendizaje y reentrenamiento deben modificarse en runtime, sin redeploy. | Implementado |
| RNF-08 | Privacidad | El agente recolecta solo metadatos de actividad; no captura contenido de archivos, mensajes, pantallas ni teclado. | Implementado |
| RNF-09 | Integridad y trazabilidad | Los eventos crudos deben almacenarse con encadenamiento de hashes verificable y validación de tipos, formato, ventana temporal, identificadores reservados y tamaño en la ingesta (los campos desconocidos se ignoran). | Parcial — verificación manual de la cadena ejecutada (2026-08-28) sin test automatizado ni inmutabilidad; esquema no estricto |
| RNF-10 | Aislamiento | El reentrenamiento no debe afectar la disponibilidad ni la latencia del servicio de scoring en producción. | Implementado |
| RNF-11 | Explicabilidad | Cada score debe acompañarse de una justificación legible (principales features que lo explican) y persistirse en el historial. | Parcial — cubre Isolation Forest; LSTM sin XAI |
| RNF-12 | Portabilidad / despliegue | El agente corre como un proceso nativo por dispositivo (Windows), sin servidor propio ni contenedores. | Implementado |
| RNF-13 | Confidencialidad en tránsito | La comunicación agente↔API debe viajar cifrada mediante TLS (TLS simple; mTLS fuera de alcance). | Implementado — Caddy con certificado verificado en la EC2; el agente exige https fuera de loopback y no desactiva la verificación (en loopback acepta http para la demo local) |
| RNF-14 | Concurrencia | El motor de scoring debe atender eventos concurrentes de múltiples usuarios manteniendo el estado de cada usuario consistente e independiente. | Implementado — actualización optimista con WATCH/MULTI/EXEC y reintentos; ensayo de concurrencia sobre Redis. |
| RNF-15 | Usabilidad | El dashboard debe representar el nivel de riesgo de cada usuario con indicadores visuales consistentes (color y etiqueta) en todas las vistas, para priorizar de un vistazo. | Implementado — componente único de insignia de nivel reutilizado en las vistas; sin evaluación heurística formal documentada. |


## 4. Casos de uso


### CU-01 — Detección de desviación conductual y mitigación automática en el endpoint

| Campo | Descripción |
|---|---|
| Actor principal | Agente local (PEP) — actor secundario: API de scoring (PDP) |
| Disparador | El usuario realiza una actividad en el equipo monitoreado (ejecuta un proceso, accede a un archivo, abre una aplicación o se conecta a un recurso de red). |
| Precondiciones | El agente está instalado y autenticado ante la API con su clave.<br>Los modelos están cargados en la API. |
| Flujo principal | 1. El agente captura el evento y lo envía a la API.<br>2. La API valida el esquema, descarta reenvíos duplicados, actualiza el estado del usuario y persiste el evento crudo (best-effort, después de actualizar el estado).<br>3. La API calcula el score híbrido, combinado con el baseline personal del usuario, aplica decaimiento temporal y asigna el nivel según los umbrales y la regla de piso.<br>4. La API genera la explicación del score, determina la acción según el mapeo nivel→acción y, si hay un proveedor IAM configurado (por defecto ninguno, IAM_PROVIDER=none; en el despliegue AWS, Keycloak), resuelve rol y departamento del usuario con caché y fail-safe; es contexto que se muestra en el dashboard, no una variable del modelo. Si el nivel cambió, informa el nuevo nivel al IAM (y en crítico pide cerrar las sesiones del usuario).<br>5. La API responde al agente con score, nivel y acción.<br>6. El agente ejecuta la acción localmente y confirma el resultado.<br>7. Si el nivel está configurado para notificar, la API envía un correo al administrador (de forma síncrona, antes de responder al agente; si falla, no afecta la respuesta). |
| Flujos alternativos | 2a. La API no está disponible: el agente guarda el evento en el buffer local y reintenta.<br>2b. La clave del agente es rechazada: se abre el circuit breaker y el reenvío del buffer pasa a sondeo cada 5 minutos; el agente sigue vigilando y aplicando acciones localmente.<br>3a. El usuario es nuevo: se aplica CU-04.<br>6a. La acción falla en el SO: el agente informa el error y queda registrado. |
| Postcondición | El evento queda registrado con score, nivel, acción y explicación; la mitigación quedó aplicada o registrada como fallida. |
| Requerimientos | RF-01 a RF-11, RF-28 a RF-34 |
| Historias de usuario | HU-01 a HU-04, HU-15, HU-16, HU-17 |
| Valor diferencial | Cierra el ciclo detectar→decidir→actuar en el endpoint sin intermediarios ni re-login, a diferencia de las soluciones que solo alertan. |


### CU-02 — Ajuste de umbrales y políticas de respuesta

| Campo | Descripción |
|---|---|
| Actor principal | Administrador de seguridad |
| Disparador | El administrador necesita adaptar la sensibilidad del sistema o la respuesta ante cada nivel de riesgo. |
| Precondiciones | El administrador inició sesión en el dashboard. |
| Flujo principal | 1. El administrador consulta el estado de los usuarios y la configuración vigente.<br>2. Modifica umbrales, cantidad de niveles, acciones por nivel o niveles que notifican.<br>3. El dashboard envía la configuración a la API.<br>4. La API valida la coherencia (rangos contiguos, 3–6 niveles, acciones y regla de piso consistentes con los niveles).<br>5. La API persiste la nueva política y registra la versión en la auditoría.<br>6. Los eventos siguientes se evalúan con la política nueva. |
| Flujos alternativos | 4a. La configuración es inválida: la API rechaza el cambio con un mensaje específico y la política vigente no se modifica.<br>3a. La clave de administrador no es válida: la API rechaza la operación. La sesión del dashboard es solo un control de la interfaz (HU-14); la autorización real la valida la API con la clave. |
| Postcondición | La política nueva está activa sin reiniciar servicios y el cambio queda auditado. |
| Requerimientos | RF-12 a RF-17 |
| Historias de usuario | HU-05 a HU-07, HU-14 |
| Valor diferencial | Permite ajustar el sistema a distintos contextos de seguridad sin tocar código. |


### CU-03 — Reentrenamiento periódico del modelo

| Campo | Descripción |
|---|---|
| Actor principal | Planificador del sistema — actor secundario: administrador |
| Disparador | Se cumple la periodicidad configurada desde el último reentrenamiento registrado. |
| Precondiciones | El reentrenamiento automático está habilitado.<br>Existen eventos crudos nuevos desde el último entrenamiento. |
| Flujo principal | 1. El planificador detecta que corresponde reentrenar.<br>2. El sistema exporta los eventos nuevos al formato del pipeline de entrenamiento.<br>3. Se ejecuta el pipeline de entrenamiento en un proceso aislado.<br>4. El sistema compara las métricas del modelo nuevo contra las del vigente.<br>5. Si iguala o mejora, promueve el modelo nuevo sin reiniciar la API.<br>6. Registra el reentrenamiento con fecha, eventos usados y variación de métricas. |
| Flujos alternativos | 4a. El modelo nuevo empeora: se conserva el vigente y se registra el rechazo.<br>3a. El proceso se interrumpe: no se escribe ningún registro parcial y el planificador reintenta en el ciclo siguiente.<br>1a. El administrador registra manualmente un reentrenamiento hecho fuera del planificador. |
| Postcondición | El modelo vigente es el de mejores métricas y el reentrenamiento quedó registrado. |
| Requerimientos | RF-18 a RF-22 |
| Historias de usuario | HU-08 a HU-10 |
| Valor diferencial | Mitiga el concept drift sin interrumpir el servicio y sin aceptar modelos peores. |


### CU-04 — Alta de usuario nuevo y período de aprendizaje (cold-start)

| Campo | Descripción |
|---|---|
| Actor principal | Agente local / API — actor secundario: administrador |
| Disparador | Llega el primer evento de un identificador de usuario no registrado. |
| Precondiciones | El agente está operativo en el equipo del usuario nuevo. |
| Flujo principal | 1. La API detecta que el usuario no existe y crea su estado.<br>2. El usuario queda "en aprendizaje" según el umbral configurado.<br>3. Los eventos se evalúan normalmente, pero la acción de mitigación se atenúa.<br>4. El dashboard muestra al usuario en aprendizaje con su progreso.<br>5. Al alcanzar el umbral, el usuario pasa automáticamente a monitoreo normal. |
| Flujos alternativos | 3a. El evento afecta un recurso sensible: se aplica la política normal sin atenuación.<br>2a. El administrador modifica el umbral: el cambio aplica desde el evento siguiente. |
| Postcondición | El usuario sale del aprendizaje y se le aplica la acción del mapeo sin atenuación. Su cobertura de score puede seguir siendo parcial hasta completar 50 eventos para el LSTM (RF-03). |
| Requerimientos | RF-23 a RF-27 |
| Historias de usuario | HU-11 a HU-13 |
| Valor diferencial | Reduce falsos positivos iniciales, una limitación reportada en el estado del arte. |


## 5. Historias de usuario

Formato: "Como [rol], quiero [funcionalidad], para [beneficio]", con criterios de aceptación en forma Dado / Cuando / Entonces.


### Épica 1 — Detección y respuesta en el endpoint (CU-01)


#### HU-01

Como administrador de seguridad, quiero que el agente recolecte en segundo plano la actividad de procesos, archivos, aplicaciones y red de cada equipo, para contar con la información necesaria para evaluar el comportamiento sin interrumpir al usuario.


**Criterios de aceptación:**

1. Dado un agente instalado, cuando el usuario ejecuta un proceso o accede a un archivo, entonces el evento llega a la API con uid, tipo y timestamp.
2. Dado que la API no responde, cuando se genera un evento, entonces queda en el buffer local y se envía al restablecerse la conexión.
3. Dado cualquier evento, entonces no incluye contenido de archivos, capturas ni teclas.

#### HU-02

Como administrador de seguridad, quiero que cada evento reciba un score de riesgo y un nivel, para saber en tiempo casi real cuánto se desvía un usuario de su conducta esperada.


**Criterios de aceptación:**

1. Dado un evento válido, cuando la API lo evalúa, entonces devuelve un score entre 0 y 100 y el nivel que corresponde a los umbrales vigentes.
2. Dado un usuario que vuelve tras un período sin actividad, entonces su riesgo acumulado se reduce por decaimiento temporal.
3. Dado que al menos uno de los dos modelos marca anomalía, entonces el nivel no queda por debajo del piso (por defecto, alto).

#### HU-03

Como administrador de seguridad, quiero que el agente aplique automáticamente la acción definida para cada nivel, para contener un posible compromiso sin depender de una intervención manual.


**Criterios de aceptación:**

1. Dado un nivel mapeado a terminar_y_denegar, cuando el evento se evalúa, entonces el agente termina el proceso y deniega el acceso a la carpeta.
2. Dado que la acción se ejecuta, entonces el agente confirma el resultado a la API.
3. Dado que el usuario sigue con la sesión abierta, entonces no se le pide un nuevo login.

#### HU-04

Como administrador de seguridad, quiero revertir las acciones de mitigación aplicadas, para restituir el acceso ante un falso positivo.


**Criterios de aceptación:**

1. Dado un permiso de carpeta denegado, cuando ejecuto la reversión, entonces el permiso original se restituye.
2. Dado un proceso suspendido, cuando ejecuto la reversión, entonces el proceso se reanuda.
3. Dado un proceso terminado, entonces el resultado de la acción indica que no es reversible (en el detalle de la confirmación y en el log del agente).

### Épica 2 — Panel de administración y políticas (CU-02)


#### HU-05

Como administrador de seguridad, quiero ver en el dashboard el estado de riesgo de cada usuario y su historial, para priorizar qué casos revisar.


**Criterios de aceptación:**

1. Dado que ingreso al dashboard, entonces veo cada usuario con score, nivel y estado de aprendizaje.
2. Cuando abro el detalle de un usuario, entonces veo sus eventos recientes con la explicación de cada score.

#### HU-06

Como administrador de seguridad, quiero configurar umbrales, cantidad de niveles y acción por nivel, para adaptar el sistema al contexto de seguridad de la organización.


**Criterios de aceptación:**

1. Dado un cambio de umbrales válido, cuando lo guardo, entonces los eventos siguientes se evalúan con los nuevos rangos.
2. Dado un cambio con rangos solapados, menos de 3 o más de 6 niveles, o una acción para un nivel inexistente, entonces el cambio se rechaza con un mensaje específico.

#### HU-07

Como administrador de seguridad, quiero recibir notificaciones por correo en los niveles que elija y consultar la auditoría de cambios, para enterarme de los casos relevantes y saber cuándo y qué cambió, y con qué nivel de clave.


**Criterios de aceptación:**

1. Dado un nivel marcado para notificar, cuando un usuario lo alcanza, entonces recibo un correo con score, nivel y eventos recientes, como máximo uno por intervalo mínimo por usuario (10 minutos por defecto, variable de entorno NOTIF_COOLDOWN_SEC).
2. Dado un cambio de política, entonces queda registrado con fecha y valores en la vista de auditoría.

### Épica 3 — Ciclo de vida del modelo (CU-03)


#### HU-08

Como administrador de seguridad, quiero configurar cada cuánto y en qué franja horaria se reentrena el modelo, para que el reentrenamiento no interfiera con el entorno productivo.


**Criterios de aceptación:**

1. Dado un período entre 1 y 365 días y una ventana HH:MM-HH:MM válida, cuando los guardo, entonces quedan persistidos.
2. Dado un valor fuera de rango o con formato inválido, entonces se rechaza.

#### HU-09

Como administrador de seguridad, quiero que el modelo se reentrene automáticamente con los eventos nuevos y solo se reemplace si mejora, para mantener la precisión frente a cambios de comportamiento sin arriesgar el servicio.


**Criterios de aceptación:**

1. Dado que se cumplió el período, cuando corre el planificador, entonces el pipeline se ejecuta en un proceso aparte.
2. Dado un modelo nuevo con métricas iguales o mejores, entonces reemplaza al vigente sin reiniciar la API.
3. Dado un modelo nuevo peor, entonces se conserva el vigente.

#### HU-10

Como administrador de seguridad, quiero ver el historial de reentrenamientos, para auditar cómo evolucionó el modelo.


**Criterios de aceptación:**

1. Dado un reentrenamiento finalizado, entonces veo en el dashboard fecha, eventos usados, variación de métricas y actor.
2. Dado un reentrenamiento hecho a mano, entonces puedo registrarlo manualmente.

### Épica 4 — Alta de usuarios y cold-start (CU-04)


#### HU-11

Como administrador de seguridad, quiero que los usuarios nuevos se den de alta solos y pasen un período de aprendizaje con acciones atenuadas, para evitar bloquear a alguien solo por no tener historial.


**Criterios de aceptación:**

1. Dado un uid nuevo, cuando llega su primer evento, entonces se crea su estado en aprendizaje.
2. Dado un usuario en aprendizaje, entonces la acción se atenúa pero el nivel informado no cambia.
3. Dado un evento sobre un recurso sensible, entonces se aplica la política normal.

#### HU-12

Como administrador de seguridad, quiero ver qué usuarios están en aprendizaje y su progreso, y ajustar el umbral, para saber de qué scores puedo fiarme todavía.


**Criterios de aceptación:**

1. Dado un usuario en aprendizaje, entonces el dashboard muestra un indicador con eventos acumulados sobre el umbral.
2. Dado un umbral entre 1 y 1000, cuando lo guardo, entonces aplica desde el evento siguiente.

#### HU-13

Como administrador de seguridad, quiero que la salida del aprendizaje sea automática, para no tener que habilitar manualmente a cada usuario.


**Criterios de aceptación:**

1. Dado un usuario que alcanza el umbral, entonces pasa a monitoreo normal y el indicador desaparece del dashboard.

### Épica 5 — Requerimientos transversales


#### HU-14

Como administrador de seguridad, quiero que el acceso al dashboard y a la configuración requiera autenticación, para que nadie sin autorización modifique las políticas.


**Criterios de aceptación:**

1. Dado que no inicié sesión, entonces no accedo al dashboard.
2. Dada una operación de configuración sin clave de administrador válida, entonces la API la rechaza.

#### HU-15

Como analista de seguridad, quiero que la explicación de cada score quede guardada en el historial, para poder justificar una decisión tiempo después, aunque el modelo se haya reentrenado.


**Criterios de aceptación:**

1. Dado un evento evaluado, entonces su explicación y motivo se persisten en el historial.
2. Dado un reentrenamiento posterior, entonces las explicaciones ya guardadas no se recalculan.

#### HU-16

Como administrador de seguridad, quiero que el sistema tome el rol y el departamento del usuario desde el IAM de la organización, para ver en el dashboard el contexto organizacional que ya existe.


**Criterios de aceptación:**

1. Dado un proveedor IAM configurado, cuando llega un evento de un uid sin caché, entonces la API consulta rol y departamento y los cachea.
2. Dado que el IAM no responde, entonces el evento se evalúa igual, sin contexto IAM.
3. Dado que el administrador agrega, reordena o quita un proveedor desde el dashboard, entonces rige desde el próximo evento, sin reiniciar la API, y el cambio queda auditado.
4. Dado un proveedor configurado en el servidor y ninguno guardado, entonces el dashboard lo muestra como desplegado y permite probar su conexión.

#### HU-17

Como administrador de seguridad, quiero que el IAM de la organización reciba el nivel de riesgo que calcula el sistema, para que el acceso de un usuario sospechoso se endurezca con las políticas que el IAM ya tiene (segundo factor, cierre de sesión), sin reemplazar al IAM.


**Criterios de aceptación:**

1. Dado un proveedor IAM configurado, cuando el nivel de un usuario cambia, entonces la API escribe el nuevo nivel en el IAM; si el nivel no cambia, no vuelve a escribirlo.
2. Dado que el nivel llega a crítico, entonces el IAM cierra las sesiones abiertas del usuario y, en el próximo login, le exige un segundo factor.
3. Dado que el IAM no responde, entonces el evento se evalúa igual y la sincronización se reintenta en el próximo evento del usuario.

## 6. Matriz de trazabilidad

| RF | Caso de uso | Historia de usuario | Estado |
|---|---|---|---|
| RF-01 | CU-01 | HU-01 | Implementado |
| RF-02 | CU-01 | HU-01 | Implementado — https fuera de loopback (ver RNF-13) |
| RF-03 | CU-01 | HU-02 | Implementado |
| RF-04 | CU-01 | HU-02 | Implementado |
| RF-05 | CU-01 | HU-02 | Implementado |
| RF-06 | CU-01 | HU-02 | Implementado |
| RF-07 | CU-01 | HU-03 | Implementado |
| RF-08 | CU-01 | HU-03 | Implementado |
| RF-09 | CU-01 | HU-05, HU-15 | Implementado |
| RF-10 | CU-01 | HU-03 | Implementado |
| RF-11 | CU-01 | HU-04 | Implementado — terminar_procesos no es reversible por limitación del SO (ver RNF-06) |
| RF-12 | CU-02 | HU-06 | Implementado |
| RF-13 | CU-02 | HU-06 | Implementado (alcance A) |
| RF-14 | CU-02 | HU-06 | Implementado |
| RF-15 | CU-02 | HU-07 | Implementado |
| RF-16 | CU-02 | HU-05 | Implementado |
| RF-17 | CU-02 | HU-07 | Implementado |
| RF-18 | CU-03 | HU-08 | Implementado — el planificador solo dispara dentro de la ventana horaria configurada |
| RF-19 | CU-03 | HU-09 | Implementado |
| RF-20 | CU-03 | HU-09 | Implementado |
| RF-21 | CU-03 | HU-09 | Parcial — la comparación funciona; ninguna corrida real promovió un modelo todavía |
| RF-22 | CU-03 | HU-10 | Implementado |
| RF-23 | CU-04 | HU-11 | Implementado |
| RF-24 | CU-04 | HU-11, HU-12 | Implementado |
| RF-25 | CU-04 | HU-11 | Implementado |
| RF-26 | CU-04 | HU-12 | Implementado |
| RF-27 | CU-04 | HU-13 | Implementado |
| RF-28 | Transversal | HU-16 | Implementado — Keycloak validado en vivo; Entra ID sin validación en vivo |
| RF-29 | Transversal | HU-16 | Implementado |
| RF-30 | Transversal | HU-16 | Implementado |
| RF-31 | Transversal | HU-17 | Implementado |
| RF-32 | Transversal | HU-17 | Implementado |
| RF-33 | Transversal | HU-16 | Implementado |
| RF-34 | Transversal | HU-16 | Implementado |

Resumen: 34 RF — 33 Implementado, 1 Parcial (RF-21). 15 RNF — 9 Implementado, 6 Parcial (RNF-01, 03, 05, 06, 09, 11).


## Anexo A — Historial de versiones

| Versión | Cambios |
|---|---|
| v2 | 12 casos de uso (versión previa). |
| v3 | Reducción a 4 CU; RF-01 incluye aplicaciones y red; RF-19 y RF-24 alineados al estado real; RNF-13 y HU-15 nuevos. |
| v4 | RNF-13 acotado a TLS simple; HU-15 ajustada al estado real (persistencia histórica); nota IAM con interpretación elegida. |
| v5 | Módulo 7: RF-28 a RF-30 y HU-16 (integración IAM). |
| v6 | RF-28 actualizado: patrón adaptador y Keycloak. |
| v7 (esta) | Reconstrucción completa con estados a sep-2026: RF-13 pasa a 3–6 niveles configurables; RF-18 incluye ventana horaria; RF-20/21 con planificador y comparación de métricas; RF-24 configurable en runtime; RNF-05 y RNF-09 reflejan buffer/circuit breaker y hash chain; RF-02 incluye clave por agente. |
| v7.1 | RF-24/25/28/30 reescritos; correcciones de RF-03 a RF-17 y RNF-02, 05, 09, 12 tras la verificación. |
| v7.2 | RF-07: mapeo nivel→acción por defecto; RF-18: la ventana horaria la aplica el planificador; CU-01 paso 4 (IAM opcional) y CU-02 3a (la sesión es un gate de UI, la API valida la clave); aclaración de las prioridades de RF-01 a RF-17 (Anexo B). |
| v7.3 | RNF-14 (concurrencia) y RNF-15 (usabilidad) nuevos; RNF-09 refleja la verificación manual de la cadena de hashes ejecutada el 2026-08-28. |
| v7.3 (rev. 2026-10-10) | RF-02 y RNF-13 pasan a Implementado (TLS con Caddy, https obligatorio en el agente fuera de loopback); RNF-01 pasa a Parcial y RNF-02 a Implementado con las mediciones E75 (`scripts/analysis/bench_rnf01_resultado.json`, `docs/e75/x3_rnf02.md`). |
| v7.4 | Módulo 7: RF-31 y RF-32 (el sistema informa el nivel de riesgo al IAM; en crítico pide cerrar sesiones) y HU-17; RF-28 validado en vivo contra Keycloak; CU-01 paso 4 incluye la sincronización con el IAM. El .docx incorpora también la revisión del 2026-10-10, que antes solo estaba en este archivo. |
| v7.5 | Módulo 7 revisado: RF-28 (varios proveedores y registro de tipos; Entra ID implementado sin validar en vivo; Keycloak activo en el despliegue AWS), RF-29 (cache de fallas), RF-31/32 (atributo y cierre de sesión por proveedor; alto no cierra sesiones), RF-33 (administración desde el dashboard) y RF-34 (cadena de proveedores) nuevos; HU-16 con dos criterios más. |


## Anexo B — Puntos reconstruidos a contrastar con la v6

- El texto exacto de RF-03 a RF-11 y la división de HU-01 a HU-07 entre las épicas 1 y 2: el reparto por ID es coherente con la trazabilidad conocida, pero la redacción es nueva.
- Los títulos de RNF-02, RNF-05, RNF-07, RNF-08, RNF-09 y RNF-10: se conoce el estado de RNF-01, 02, 03, 04, 06, 10, 11, 12 y 13; el resto se completó con lo implementado.
- RF-30: la v6 lo incluía, pero no quedó registrado su texto exacto.
- Prioridades de RF-01 a RF-17: fueron asignadas por criterio del autor según su aporte al ciclo detectar→decidir→actuar (Alta: núcleo; Media/Baja: complementarios) y no están respaldadas por la v6; solo las de RF-18 a RF-22 están confirmadas. A revisar en especial RF-16 (Alta) y RF-06 (Media).
