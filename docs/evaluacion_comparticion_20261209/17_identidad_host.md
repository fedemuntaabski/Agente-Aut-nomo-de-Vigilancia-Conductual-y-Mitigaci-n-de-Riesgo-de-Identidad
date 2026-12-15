# 17. Eventos de identidad en el host (fase B: solo diseño)

Plan: `G:\pfi\plan_goal_precision_identidad.md`, fase B. **No se implementa en este goal**: cambia el contrato JSON del evento y exige permisos nuevos en el host. Queda para una decisión del autor.

## Por qué

El sistema se llama "riesgo de identidad", pero en el host el agente solo ve procesos, archivos y red. Las operaciones de identidad (altas y bajas de cuentas, cambios de grupo y de contraseña) no llegan nunca a la API. En CLUE sí existen (`user_added_to_group`, `user_deleted`, `email_changed`, …), y el único positivo de la ronda 4 fue de ese tipo (`email_changed` en una cuenta de 3 días, score 41,7, sin alerta). El censo de la ronda 5 (`16_censo_identidad.md`) va a decir si vale la pena una regla sobre ellas.

## Mapeo del log de Seguridad de Windows a los tipos de CLUE

Se usan **solo tipos que ya existen en el vocabulario de CLUE**, para que el modelo y la línea base D1 los reconozcan sin reentrenar.

| evento de Windows | qué registra | tipo CLUE | `params` |
|---|---|---|---|
| 4720 | se creó una cuenta de usuario | `user_created` | `user` (cuenta creada) |
| 4726 | se eliminó una cuenta de usuario | `user_deleted` | `user` |
| 4728 / 4732 / 4756 | se agregó un miembro a un grupo de seguridad global / local / universal | `user_added_to_group` | `user`, `group` |
| 4729 / 4733 / 4757 | se quitó un miembro de un grupo de seguridad | `user_removed_from_group` | `user`, `group` |
| 4724 | intento de restablecer la contraseña de **otra** cuenta | `password_changed` | `user` (cuenta destino) |
| 4723 | intento de cambiar la contraseña propia | `password_changed` | `user` |
| 4738 | se cambió una cuenta de usuario | `fullname_changed` solo si cambió `DisplayName`; el resto de los atributos **no se emite** (no tienen equivalente en CLUE) | `user` |

En todos: `uid` = el usuario vigilado del host (como el resto de los eventos del agente), `params.actor` = `SubjectUserName` del evento. Si el actor no es el usuario vigilado (otro administrador, `SYSTEM`), el evento se emite igual con `params.actor` distinto: la decisión de a quién atribuirlo queda en la API. El agregado a `Administradores` lleva además `params.grupo_privilegiado = true` (4732 con el SID `S-1-5-32-544`), el análogo de `user_became_groupadmin` de CLUE.

## Permisos que necesita el agente

- **Leer el log de Seguridad**: el agente corre como el usuario, sin elevar. La opción mínima es agregar esa cuenta al grupo local **"Lectores del registro de eventos"** (`S-1-5-32-573`); no hace falta ser administrador ni `SeSecurityPrivilege`.
- **Política de auditoría**: Windows no registra estos eventos por defecto en una edición Pro sin dominio. Hay que activar `auditpol /set /subcategory:"User Account Management" /success:enable` y `/subcategory:"Security Group Management"` (un paso más del instalador del agente, con administrador, una sola vez).
- Sin el permiso, el colector escribe **una** advertencia y se desactiva, sin cortar al resto del agente (el mismo patrón que `_deny_abandonado` en `enforcement.py`).

## Captura (agente)

Un colector nuevo en `agent/collectors.py` con el mismo patrón de polling + diff: `wevtutil qe Security /q:"*[System[(EventID=4720 or …)]]" /f:xml` desde el último `EventRecordID` visto (marcador en disco, como `event_buffer.jsonl`), cada 5 s. Usa `wevtutil` por subprocess para no sumar `pywin32` a las dependencias. El XML se parsea con `xml.etree` (`TargetUserName`, `SubjectUserName`, `MemberSid`, `TargetSid`).

## Cambio del contrato (los dos lados a la vez)

La regla del proyecto es que el contrato `agent/collectors.py` ↔ `api/app/scoring/features.py` no se cambia de un solo lado. Este cambio toca:

1. **Agente**: tipos nuevos en lo que emite (todos del vocabulario CLUE) y la forma de sus `params` (tabla de arriba).
2. **API**: `EventoIn` ya acepta cualquier `type`, así que no hay cambio de esquema. Sí cambian: la explicación (`_derivar_detalle`, para mostrar "alta de usuario X" en el dashboard), los tests de contrato de los dos lados y la documentación del contrato. Si el autor aprueba la regla de identidad (alternativa 2, depende de la ronda 5), va en `hybrid_service.py` detrás de un flag apagado.
3. **Historial**: los eventos entran a la cadena de hashes como cualquier otro; sin migración.

## Impacto sobre el feature set del IF

- `n_events`: +1 por evento (despreciable en un día del host, que tiene cientos).
- `n_distinct_types` y `type_entropy`: suben levemente el día que aparece un tipo nuevo. En CLUE estos tipos son rarísimos (≈ 20 eventos de identidad en cinco años de DEV), así que el IF los trata como una variación menor de esas dos features, **no como una señal fuerte**. No se espera que un evento de identidad cambie el nivel por sí solo.
- `n_file_events`, `n_login_events`, horario: sin cambio (no están en `FILE_EVENT_TYPES` ni en `LOGIN_EVENT_TYPES`).
- **D1** (línea base propia): estos tipos ya están en el grupo `admin` de `GRUPOS_LINEA_BASE` (`_score_common.py`). Un día con un alta de grupo en un usuario que nunca hizo una es récord del grupo `admin` y **no baja a medio por D1**. Es el único lugar donde hoy tendrían efecto.
- Conclusión: con el modelo actual, ver estos eventos sirve para **la explicación y la auditoría**, no para el nivel. Para que cambien el nivel hace falta una regla explícita (alternativa 2).

## Escenario de demo y criterios

Escenario (en la VM de demo, con el agente corriendo como Lucía y una consola de administrador aparte):

```
net user pfi_tmp Clave.Tmp.123 /add
net localgroup Administradores pfi_tmp /add
net user pfi_tmp /delete
```

| id | criterio |
|---|---|
| B-1 | el agente emite `user_created`, `user_added_to_group` (con `grupo_privilegiado = true`) y `user_deleted` en ≤ 2 ciclos de polling (≤ 10 s) |
| B-2 | la API los acepta (2xx), entran al historial con la cadena de hashes válida y el dashboard los muestra en la explicación |
| B-3 | sin la regla de identidad, el nivel y la acción son los mismos que sin esos eventos (documenta que el IF no los pesa) |
| B-4 | `demo_exfil.py` (con y sin VPN) y `ensayo_demo_pep.py` llegan al mismo nivel y acción que antes del cambio |
| B-5 | sin "Lectores del registro de eventos", el agente escribe una sola advertencia y sigue capturando lo demás |
| B-6 | agente ≥ 85 % de líneas; la regresión `--camino iso` da 0 diferencias |

Costo estimado: medio–alto (colector + parser + instalador + tests de los dos lados + una corrida de demo con administrador). **Decisión del autor**; tiene más sentido si la ronda 5 justifica una regla de identidad.
