# Cambios de texto v7.5 → v7.6 (para pasar al LaTeX)

Fecha: 2026-10-17. Base: `Requerimientos_CasosDeUso_HistoriasUsuario_v7_5.docx` y `cierre_v7_5.md`.

Este documento lista qué hay que reescribir para que el texto no afirme nada que el sistema no hace. Cada punto trae la ubicación, el texto actual, el texto nuevo (listo para pegar) y el motivo, con la evidencia en el código.

Los textos nuevos usan `\emph{}` donde el documento ya usa cursiva. Las comillas van como ``...'' (convención de LaTeX).

## 0. Cambios de código hechos en esta sesión (no requieren texto nuevo)

Estos dos puntos eran falsos y se resolvieron en el código, así que el texto actual de RF-21, RF-29 y RF-31 queda verdadero. Solo cambia lo indicado en las secciones 1 y 2.

| # | Problema | Arreglo | Evidencia |
|---|---|---|---|
| A1 | Con el IAM caído, la sincronización UEBA→IAM (RF-31) pagaba el timeout **en cada evento** (~1 s medido), porque no guardaba las fallas en caché. | `iam_service.sincronizar_riesgo_iam` guarda la falla 60 s por usuario (`IAM_FAIL_CACHE_TTL`). | Medición con Keycloak inalcanzable: antes 2035 / 1020 / 1020… ms por evento; después 2037 / 14 / 10 / 9… ms. Tests nuevos en `test_iam_service.py` y `test_iam_eventos.py`. |
| A4 | Un merge (`1d55caf`) había sacado `export_train_references.py` del pipeline y las referencias de percentil del respaldo. El modelo nuevo se puntuaba, y se habría promovido, con las referencias del modelo viejo. | Restaurado en `reentrenamiento_scheduler.py` (cadena de comandos y `ARCHIVOS_RESPALDO`), junto con sus dos tests. | Suite de la API: 397 pasan (antes 387). |

**Texto opcional para RF-29** (más preciso, ya verdadero): agregar al final ``La falla se cachea 60 s tanto en la consulta de rol y departamento como en la sincronización del nivel (RF-31).''

---

## 1. Cambios obligatorios: el texto actual es falso

### 1.1 CU-03: tabla completa del caso de uso (A2 y A3)

**Disparador.** Actual: ``Se cumple la periodicidad configurada desde el último reentrenamiento registrado.''

Nuevo:
> Dentro de la ventana horaria configurada, se cumple la periodicidad desde el último reentrenamiento registrado (automático o manual).

**Precondiciones.** Actual: ``El reentrenamiento automático está habilitado. Existen eventos crudos nuevos desde el último entrenamiento.''

Nuevo:
> El reentrenamiento automático está habilitado (se activa por API, `PUT /config/reentrenamiento`). El planificador no comprueba que existan eventos nuevos desde el último entrenamiento.

*Motivo:* `debe_reentrenar()` solo mira el flag, la ventana y el período (`reentrenamiento_scheduler.py`). Con `eventos_crudos` vacía el pipeline corre igual, solo con CLUE.

**Flujo principal.** Nuevo:
> 1. El planificador detecta que corresponde reentrenar.
> 2. El sistema exporta todos los eventos crudos acumulados (sin fixtures, demos ni repeticiones del dataset), junto con el conjunto de datos original, al formato del \emph{pipeline}.
> 3. Se ejecuta el \emph{pipeline} de entrenamiento en procesos separados del que atiende producción.
> 4. El sistema puntúa el modelo nuevo y el vigente sobre los mismos escenarios del benchmark de detección (partición DEV).
> 5. Si el modelo nuevo no es inferior al vigente según el criterio de promoción (AUC media hasta 0,02 menor y tasa de falsos positivos en nivel alto o superior hasta 0,01 mayor), lo promueve sin reiniciar la API.
> 6. Registra el reentrenamiento con su fecha, los eventos crudos registrados y el resultado de la comparación.

*Motivo:* `export_clue_combinado.py` concatena la tabla entera, no solo los eventos nuevos. El gate es de no inferioridad con margen (`metricas_service.decidir`), no de ``iguala o mejora''.

**Flujos alternativos.** Nuevo:
> 1a. El administrador registra manualmente un reentrenamiento hecho fuera del planificador.
> 3a. Un paso del \emph{pipeline} falla: se restauran los artefactos del modelo vigente, que sigue en servicio; el intento queda registrado con la leyenda ``\emph{pipeline} en curso'', y el próximo reentrenamiento se dispara al cumplirse nuevamente el período, contado desde ese intento.
> 3b. El intento termina por una excepción antes de registrarse: no queda registro y el planificador reintenta en el chequeo siguiente (5 minutos, si sigue dentro de la ventana horaria).
> 4a. El modelo nuevo no cumple el criterio de promoción, faltan los escenarios del benchmark, su corte temporal no coincide o el puntuado falla: se conserva el vigente y se registra el motivo.

*Motivo:* el 3a anterior decía ``no se escribe ningún registro parcial''. Eso solo vale para el caso de excepción. Si un paso termina con error, `correr_reentrenamiento()` escribe la fila igual.

**Postcondición.** Actual: ``El modelo vigente es el de mejores métricas y el reentrenamiento quedó registrado.''

Nuevo:
> El modelo en servicio es el vigente anterior o, si cumplió el criterio de promoción, el nuevo; el reentrenamiento quedó registrado.

**Valor diferencial.** Actual: ``Mitiga el concept drift sin interrumpir el servicio y sin aceptar modelos peores.''

Nuevo:
> Automatiza el ciclo reentrenar–evaluar–promover sin interrumpir el servicio y sin aceptar modelos cuyo desempeño empeore más allá del margen de tolerancia. La adaptación al \emph{concept drift} es el objetivo de este ciclo, pero con la partición temporal vigente todavía no se demostró (ver limitación en RF-19).

*Motivo (A3):* Fase3 y Fase4 parten entrenamiento y prueba en el percentil 80 de las fechas, y el gate exige que el corte siga siendo 2021-08-02 (`metricas_service.precondicion`). Los eventos de producción (2026) caen siempre en prueba, así que no entran al entrenamiento. Si fueran tantos que movieran el corte, el gate rechazaría el modelo.

### 1.2 RF-19 (A3)

Actual: ``El sistema debe recopilar los eventos crudos recibidos desde el último entrenamiento para usarlos como insumo del reentrenamiento. Nota: …''

Nuevo:
> El sistema debe recopilar los eventos crudos recibidos para usarlos como insumo del reentrenamiento; cada corrida usa todos los acumulados, sin fixtures, demos ni repeticiones del dataset. Nota: los datos de producción no se anonimizan; la anonimización aplicaba al dataset de referencia.

Estado nuevo: ``Parcial — los eventos se recopilan y entran al \emph{pipeline}, pero con la partición temporal vigente (corte 2021-08-02, exigido por el criterio de promoción) quedan en el conjunto de prueba y no modifican el entrenamiento.''

### 1.3 RF-21 (A2)

Actual: ``El sistema debe promover el modelo nuevo solo si iguala o mejora las métricas del modelo vigente, reemplazándolo sin reiniciar la API.''

Nuevo:
> El sistema debe promover el modelo nuevo solo si no es inferior al vigente en el benchmark de detección (partición DEV): AUC media de los escenarios primarios sin país hasta 0,02 menor y tasa de falsos positivos en nivel alto o superior hasta 0,01 mayor. La promoción reemplaza al vigente sin reiniciar la API; ante cualquier falla de la evaluación, se conserva el vigente.

Estado: sin cambios (``Parcial — la comparación funciona; ninguna corrida real promovió un modelo todavía'').

### 1.4 RF-22 y HU-10 (A2)

En RF-22, cambiar ``eventos utilizados'' por ``eventos crudos registrados al momento del reentrenamiento''. En HU-10, criterio 1, cambiar ``eventos usados'' por lo mismo.

*Motivo:* lo que se guarda es `COUNT(*)` de toda `eventos_crudos` (`history_store.contar_eventos_crudos`). Ese número incluye los fixtures que el export descarta y no incluye CLUE.

### 1.5 HU-09 (A2 y A3)

Actual: ``…quiero que el modelo se reentrene automáticamente con los eventos nuevos y solo se reemplace si mejora, para mantener la precisión frente a cambios de comportamiento sin arriesgar el servicio.''

Nuevo:
> Como administrador de seguridad, quiero que el modelo se reentrene automáticamente y solo se reemplace si no empeora más allá de un margen, para que su actualización no arriesgue el servicio.

Criterios:
> - Dado que se cumplió el período dentro de la ventana horaria, cuando corre el planificador, entonces el \emph{pipeline} se ejecuta en procesos aparte.
> - Dado un modelo nuevo que cumple el criterio de no inferioridad, entonces reemplaza al vigente sin reiniciar la API.
> - Dado un modelo nuevo que no lo cumple, o una evaluación que falla, entonces se conserva el vigente y se registra el motivo.

### 1.6 HU-15, criterio 1, y RNF-11 (A5)

**HU-15.** Actual: ``Dado un evento evaluado, entonces su explicación y motivo se persisten en el historial.''

Nuevo:
> Dado un día cerrado, entonces la explicación y el motivo de su último evento se persisten en el historial diario; la explicación de cada evento queda en la lista de eventos recientes del usuario.

**RNF-11.** Actual: ``Cada score debe acompañarse de una justificación legible (principales features que lo explican) y persistirse en el historial.''

Nuevo:
> Cada score debe acompañarse de una justificación legible (principales features que lo explican); la del cierre de cada día se persiste en el historial.

Estado de RNF-11: sin cambios (``Parcial — cubre Isolation Forest; LSTM sin XAI'').

*Motivo:* en Postgres hay una fila por día cerrado (`historial_scores`, `write_closed_day`). La explicación por evento vive en Redis, en una lista con tope que un reset borra. RF-09 ya lo dice bien; HU-15 lo contradecía.

### 1.7 RNF-10 (A6)

Estado actual: ``Implementado''.

Nuevo estado:
> Parcial — el reentrenamiento corre en procesos separados, pero en el mismo host que la API y durante unas 2 h; su impacto en la latencia no se midió.

Actualizar el resumen: ``15 RNF — **8** Implementado, **7** Parcial (RNF-01, 03, 05, 06, 09, **10**, 11).''

*Motivo:* no hay medición de latencia durante un reentrenamiento; la auditoría v7 (`auditoria_requerimientos_v7_20260928.md`) ya lo había marcado como Parcial. Para pasarlo a Implementado haría falta repetir la medición de RNF-01 con el \emph{pipeline} corriendo en paralelo.

### 1.8 Re-login: RF-10, HU-03 y CU-01 contra RF-32 y HU-17 (A7)

**RF-10.** Actual: ``…sin requerir un nuevo inicio de sesión del usuario…''

Nuevo:
> El agente debe ejecutar localmente la acción recibida, sin cerrar la sesión del usuario en el sistema operativo, y confirmar a la API el resultado de la ejecución. El cierre de sesiones en el IAM ante nivel crítico es independiente (RF-32).

**HU-03, criterio 3.** Actual: ``Dado que el usuario sigue con la sesión abierta, entonces no se le pide un nuevo login.''

Nuevo:
> Dado que el usuario sigue con la sesión del sistema operativo abierta, entonces la acción se aplica sin cerrarla.

**CU-01, Valor diferencial.** Actual: ``…sin intermediarios ni re-login…''

Nuevo:
> Cierra el ciclo detectar→decidir→actuar en el endpoint sin intermediarios ni cierre de la sesión local, a diferencia de las soluciones que solo alertan.

### 1.9 CU-02, paso 5 (A8)

Actual: ``La API persiste la nueva política y registra la versión en la auditoría.''

Nuevo:
> La API persiste la nueva política y registra el cambio (valores anteriores y nuevos) en la auditoría.

*Motivo:* RF-17 dice ``No se numeran versiones''.

---

## 2. Ajustes recomendados (imprecisiones)

No son mentiras graves, pero un evaluador las puede objetar.

| Dónde | Cambio | Motivo |
|---|---|---|
| RF-31 y RF-32, estado | Agregar ``Entra ID implementado sin validación en vivo (sin tenant)'', igual que en RF-28. | Hoy la salvedad aparece solo en RF-28. |
| HU-17, criterio 2 | ``…el IAM cierra las sesiones abiertas del usuario y, **en Keycloak con el flujo de autenticación provisto**, le exige un segundo factor en el próximo login.'' | El segundo factor lo aplica el flujo `browser-ueba` del realm entregado. En Entra haría falta una política de Acceso Condicional que no se entrega. |
| HU-16, criterio 3, y RF-33 | Agregar: ``La consulta de rol y departamento de un usuario ya cacheado sigue usando el valor anterior hasta que vence su caché (30 min); la sincronización del nivel usa el proveedor nuevo desde el próximo evento.'' | `PUT /config/iam` no invalida el caché por usuario (`routes.put_config_iam`). |
| HU-02, criterio 2 | ``Dado un usuario que vuelve tras un período sin actividad, cuando llega su próximo evento, entonces el peso de su riesgo acumulado se reduce según el tiempo transcurrido.'' | El decaimiento solo se aplica cuando llega un evento, y pesa menos el pasado; el score no baja si el día nuevo es riesgoso (`docs/api/decaimiento_temporal.md` §6.1). |
| CU-01, flujo principal | Pasar el paso 7 (correo) a paso 5, porque el correo se envía antes de responder al agente; renumerar los siguientes. | Orden real en `hybrid_service.process_event`: correo → IAM → respuesta. |
| CU-03 / RNF-07 | Si se menciona el flag del reentrenamiento automático: ``se activa por API; el dashboard edita período y ventana horaria''. | El dashboard no tiene un control para `reentrenamiento_automatico`. |
| RF-29 | Ver el texto opcional de la sección 0. | Ahora también se cachea la falla de la sincronización. |

---

## 3. Anexo A: fila nueva

> v7.6 | CU-03, RF-19, RF-21, RF-22, HU-09 y HU-10 alineados al gate de no inferioridad y a la exportación completa (RF-19 pasa a Parcial: los eventos de producción no entran al entrenamiento con la partición temporal vigente); HU-15 y RNF-11 acotados a la persistencia por día cerrado; RNF-10 pasa a Parcial (sin medición); RF-10, HU-03 y CU-01 distinguen la sesión local de las sesiones del IAM; CU-02 paso 5 sin versiones. Código: caché de fallas en la sincronización con el IAM y restauración de las referencias de percentil en el \emph{pipeline} de reentrenamiento.

## 4. Resumen nuevo

Con todo lo anterior:

> **34 RF — 32 Implementado, 2 Parcial (RF-19, RF-21). 15 RNF — 8 Implementado, 7 Parcial (RNF-01, 03, 05, 06, 09, 10, 11).**

Si se prefiere mantener RF-19 como Implementado, la limitación de la partición temporal tiene que figurar igual en su columna de estado o en la sección de limitaciones. Lo que no puede quedar es la afirmación de que el reentrenamiento ``mitiga el concept drift'' sin esa salvedad.

## 5. Pendiente

- No se corrió el \emph{pipeline} completo con el arreglo A4 (dura unas 2 h y sobrescribe los modelos). Quedó verificado por test que la cadena termina en `export_train_references.py` y que el respaldo incluye las referencias.
- El .docx v7.5 sigue sin abrirse en Word (ver `cierre_v7_5.md`).
