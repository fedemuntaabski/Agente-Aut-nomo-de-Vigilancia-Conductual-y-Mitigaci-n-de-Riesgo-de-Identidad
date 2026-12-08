# 18. Cierre del goal del 09/12: precision, censo de identidad y CI

Plan: `G:\pfi\plan_goal_precision_identidad.md`. Rama `evaluacion/comparticion`, sin PR a `main`. **El default no cambió.** No se prendió AWS.

## Criterios

### Fase A (`15_precision.md`)

| criterio | cifra | estado |
|---|---|---|
| C-A1: 0 TP perdidos en R1–R3 | A1 baja 8 alertas, 0 TP perdidos | **pasa** |
| C-A2: precision ≥ 0,25 | 0,228 (13/57; default 0,200) | **no pasa** |
| C-A3: demos con el flag = sin el flag | A1 no se implementó (el preregistro lo exige si falla C-A2) | **sin validar** |
| C-A4: regresión `--camino iso` con el flag apagado | no hubo flag ni cambio en la API | **sin validar** |
| A2 (exploratoria): algún subgrupo con 0 TP perdidos y precision ≥ 0,25 | A2-1 (solo ldap/login): 3 alertas, 0 TP, 0,210; A2-2 y A2-3 no tocan ninguna alerta | **no pasa** (ninguno) |

Sensibilidad con R1–R4 (`w4`): la misma diferencia (precision 0,200 → 0,228, recall 0,565 en los dos).

### Fase 1 (`16_censo_identidad.md`)

| paso | resultado | estado |
|---|---|---|
| verificar el cruce | uid, usuario y fecha cruzan bien; el "0 de 286" se explica porque esos días son **anteriores al corte**, fuera de la ventana puntuada donde se hicieron todas las rondas | **hecho**; población corregida |
| preregistro antes de muestrear | commiteado con `r5_muestra.py` | **pasa** |
| censo completo (≤ 150) | 61 casos (8 de identidad, 53 de `permission_changed`), 10 usuarios, peso 1; clave sellada `1975e00c…` | **pasa** |
| fichas sin palabras prohibidas | 61 fichas, verificadas por `fichas.py` y `f_paquete_ciego.py` | **pasa** |
| paquete en `G:\Analista\Etiquetado_ronda5\` (una entrega) + prueba del HTML | `f_prueba_html.cjs` OK | **pasa** |
| `r5_analisis.py` con control de calidad probado en una planilla de juguete | `r5_prueba_juguete.py`: 10 de 10 | **pasa** |
| resultado de la ronda 5 | la planilla no volvió (el goal no la espera) | **sin validar** |

### Fase 3 (CI de `agent-windows`)

| criterio | cifra | estado |
|---|---|---|
| CI de la rama verde en los 4 jobs | run 48136999954 (`691f8c6`): frontend, api, infra y agent-windows en verde, en la **primera** iteración (de 3 permitidas) | **pasa** |
| agente ≥ 85 % de líneas | 93,71 % local (`cobertura_lineas.py`); el job del CI aplica el mismo umbral y pasó | **pasa** |

Diagnóstico: (1) **del agente**: en el runner (elevado) `os.scandir` lista la carpeta denegada, porque `FindFirstFile` abre con intención de backup y el proceso tiene `SeBackupPrivilege` habilitado. `_deny_vigente` creía revertida la denegación y volvía a denegar en cada evento. Ahora, si el listado funciona, se confirma en la ACL (`_deny_en_acl`: busca una entrada "(N)" o "(DENY)" del usuario en la salida de `icacls`, que no se traduce). Con 12 tests nuevos (`test_enforcement_deny_vigente.py`). (2) **del entorno**: el tmp de pytest del runner trae ACEs explícitas sin herencia automática; la propagación de `icacls /deny` las convierte en heredadas (la ACL de después ya no era idéntica byte a byte) y, tras un `/restore`, una ACE explícita de permiso le gana a la denegación heredada. El fixture normaliza la ACL con `icacls /reset` antes de medir, que es la situación de una carpeta de `DEMO_ROOT`. No se salteó ningún test.

Comprobación adicional: `ensayo_demo_pep.py` (demo de Lucía) da lo mismo que la referencia: alto en el evento 15, crítico en el 41, 46 eventos, ciclo PDP→PEP cerrado.

### Fase B (`17_identidad_host.md`)

| entregable | estado |
|---|---|
| mapeo de 4720, 4726, 4728/4732/4756, 4729/4733/4757, 4723/4724 y 4738 a tipos CLUE, permisos, contrato de los dos lados, impacto en el IF y escenario de demo con criterios B-1 a B-6 | **hecho** (solo diseño, como pedía el plan) |

## Desvíos declarados

- **Población del censo**: el plan decía "días-usuario de DEV" y suponía ~63 días casi sin etiquetar en la ventana evaluada. En la ventana puntuada hay uno solo, ya etiquetado. Se tomó "DEV" como los usuarios DEV de cualquier fecha (la partición del proyecto), declarado en el preregistro antes de muestrear. Consecuencia: el recall del default en esta categoría no es medible.
- **Q3 de la ronda 5**: la prueba de juguete mostró que "usuario" y "admin" en la lista de palabras (heredada de R4) hacían pasar Q3 sin que el comentario nombrara ninguna operación. Se sacaron antes de recibir la planilla real.
- **`k_precision.py`**: después de la primera corrida se sacó la columna `uid` de los CSV de salida (los reportes versionados usan solo el seudónimo `usuario`). No cambia ninguna cifra.
- **A2**: aunque un subgrupo cumpliera, el preregistro fijó no implementarlo (comparaciones múltiples). No cumplió ninguno.
- **C-A3 y C-A4** quedan sin validar porque A1 no se implementó; no se levantó la API para la regresión.

## Recomendación al autor sobre A1

**No encender nada.** A1 quita 8 FP sin perder TP (precision 0,200 → 0,228), pero no llega al 0,25 preregistrado y la cifra es optimista (misma muestra donde se vio el patrón, 22 positivos). Antes de pensar en encenderlo habría que verificar la demo: en `ensayo_demo_pep.py` el alto de la fase de exfiltración tiene score 76–80, y si el IF no lo marca como anómalo, A1 lo bajaría a medio (C-A3 fallaría). Si el autor quiere bajar ruido en la banda 70–90, el parámetro a tocar es la **acción del alto sin señal** (aviso sin `icacls`), no el umbral de 70, y conviene decidirlo con etiquetas nuevas.

## Checklist para el PR de `evaluacion/comparticion` a `main` (decisión del autor)

- [x] CI: los 4 jobs en verde (run 48136999954).
- [x] A y B del goal del 08/12 pasaron sus criterios (`08_latencia.md`, `10_ruido_procesos.md`).
- [x] Agente: `_deny_vigente` corregido con tests; contrato JSON del evento sin cambios.
- [x] Flags: `SCORING_CRUDOS_ASYNC=1` solo en la EC2; `AGENT_COALESCER_CONSOLA` encendido; `SCORING_ARRANQUE_UMBRAL` y `SCORING_CRITICO_DOS_SENALES` apagados. No se agregó `SCORING_ALTO_SOLO_CON_SENAL`.
- [x] EC2 apagada (release `20261208-144234-7879c08`, de la rama). Después del merge, reempaquetar desde `main`.
