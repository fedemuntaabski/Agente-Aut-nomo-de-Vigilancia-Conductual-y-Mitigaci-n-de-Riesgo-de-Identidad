# Fase 2: preregistro de 3b, 3c y 3d (escrito y commiteado antes de medir; 07/12/2026)

Base de comparación: **el default nuevo, D1 + D5** (`scores_impl_d1d5`: 59 alertas DEV, unión TP 11 / FP 48 / FN 9, recall ponderado 0,211). Las medidas se hacen igual que D1 (`scripts/benchmark/puntuar.py` + `scripts/implementacion/evaluar_variante.py`). HOLDOUT no se usa. Solo datos reales.

## Criterios comunes (fijados ahora)

Una variante **pasa** si cumple todos:

1. **Gate RF-21** sobre DEV post-corte: FPR ≥ alto y p90 semanal ≤ los del vigente + 0,01 (vigente: 1,81 % / 5,19 %).
2. **R1**: TP ≥ 10 y FP ≤ 70.
3. **R2**: TP ≥ el del vigente (0) y FP ≤ el del vigente (6).
4. **Unión**: TP ≥ 11 (no pierde ningún TP del default D1 + D5) y recall ponderado ≥ 0,211.
5. **Frío** (`scripts/revision/d_frio.py`, procedimiento M2): ≤ 11,00 %.
6. **Demo** (si toca el scoring en línea): `ensayo_demo_pep.py` y `demo_exfil.py` en local llegan a crítico con VPN y no quedan en crítico sin VPN.

Una variante que cumple 1–6 pero **no mejora** el default (sin menos FP en la unión ni más TP) no se promueve: queda disponible detrás de su flag, apagada. Lo que no pase queda detrás de un flag apagado y documentado. Lo que se ajuste con etiquetas se reporta como optimista; acá **nada se ajusta con etiquetas**.

## 3b. Cuentas de servicio declaradas

- **Qué**: lista `[{uid, tipos}]` editable por `GET/PUT /config/cuentas_servicio` (`config_store.py`, rol admin), con auditoría del cambio (quién, cuándo, antes y después, como el resto de `PUT /config/*`) y editor en el frontend.
- **Efecto**: un evento cuyo `(uid, type)` está declarado **no entra al agregado diario del IF**. Se guarda igual (eventos crudos, eventos recientes), sigue sumando a la línea base de D1 y sigue sujeto a la regla de ubicación y al detector de exposición (3d). Un día sin eventos no declarados no tiene fila del IF (offline: sin alerta; en línea: el evento se puntúa de forma provisional sin tocar el estado del día, como un evento atrasado).
- **Default**: lista vacía (no cambia nada). Promover = dejar la función disponible; declarar cuentas es una decisión del operador.
- **Medición**: U34 con `login_attempt` declarado (todas las fechas). **Optimista**: la elección de la cuenta y del tipo sale de la categoría de la analista (U34 = automatismo, `04_errores.md`).
- **Parámetros**: ninguno.

## 3c. Calibración y decaimiento (máximo 2 variantes, elegidas sin etiquetas)

Motivo (sin etiquetas): la calibración (`markov_calibrar`) es monótona y no cambia el orden dentro de un mismo camino, pero el camino `iso` mezcla dos escalas (percentil crudo sin 3 días de historia, calibrado con historia) y el decaimiento diluye el día actual: con 1 día de diferencia y vida media 3, el día de hoy pesa 1 − 0,5^(1/3) = 0,206 del score.

- **3c-1, calibración siempre**: `markov_calibrar` también sin 3 días de historia (una sola escala). Sin parámetros nuevos.
- **3c-2, el decaimiento no diluye el día**: score = max(score del día, score con decaimiento). El arrastre se conserva; un pico de hoy no se promedia con días previos tranquilos. Sin parámetros nuevos (cambia el uso de `vida_media_dias`: si pasa, se promueve solo con la demo verificada y queda anotado como cambio de política).
- **Medición**: orden (PR-AUC y ROC-AUC de `hibrido_decay` sobre la unión, sin ponderar; referencia D1 + D5) y matriz con los criterios 1–6. Flags: `SCORING_CALIBRACION_SIEMPRE=1` y `SCORING_DECAY_SIN_DILUIR=1` (apagados por defecto).

## 3d. Detector de exposición de contenido existente hacia un destino externo nuevo

**Definición, desde un criterio de seguridad (no desde el §4 del protocolo)**: en un mismo día, un usuario expone a un destino externo que no usó en los últimos 90 días contenido que ya existía antes de ese día. Es la forma mínima de una exfiltración: algo valioso (que ya existía) sale hacia afuera (destino externo) por un canal nuevo (no habitual). Fija un **nivel mínimo `alto`** para el resto del día, con explicación y motivo, como la regla de ubicación. Flag `SCORING_DETECTOR_EXPOSICION` (apagado si no pasa).

Una sola lógica, `exposicion_service.py`, compartida por la API y `puntuar.py`: **contenido existente** + **destino externo** + **nuevo en 90 días**. Cada fuente aporta lo que tiene:

| | CLUE (Nextcloud) | host (agente) |
|---|---|---|
| exposición a destino externo | `shared_link` o `public_share_update_permission` con `shareType` 3 (link público) y permiso de escritura (`permissions` & 14 ≠ 0: actualizar, crear o borrar) | `public_share_accessed` (conexión de red) a una IP global (`ipaddress.ip_address(ip).is_global`) |
| destino | el ítem expuesto (`itemSource`) por link público | la IP remota |
| nuevo | ese destino no apareció para el usuario en los últimos 90 días | ídem |
| contenido existente | la ruta expuesta (`path`; en `shared_link`, el último segmento de `fileTarget`) o algo debajo de ella apareció en un evento de archivo del usuario en un día anterior | el mismo proceso que abre la conexión tiene abierto un archivo de `DEMO_ROOT` creado antes de ese día |

- **Campo nuevo en `params`** (host): `archivos_abiertos` = lista de `{"file", "dias"}` (nombre y antigüedad en días de los archivos de `DEMO_ROOT` que el proceso tiene abiertos), en el evento `public_share_accessed` de `NetworkCollector`. Se cambian los dos lados con tests (`agent/collectors.py` y `exposicion_service.py`). El tipo de evento, el contrato JSON y el feature set del IF **no** cambian (es un param opcional, como `process`).
- **Parámetros fijados**: ventana 90 días (la de la regla de ubicación), escritura = bits 2, 4 u 8, nivel mínimo `alto`, "antes del día" = al menos 1 día.
- **Medición**:
  - CLUE: matriz con los criterios 1–5 (**parcialmente circular**: el protocolo de etiquetado usa la compartición pública con edición sobre contenido existente) y FPR en DEV.
  - LANL 2017 (WLS, solo host Windows): **no trae accesos a archivos ni conexiones salientes**, así que el detector no puede dispararse. Se reporta como cota superior del FPR la tasa de usuario-días con un destino de logon nuevo en 90 días (el componente "destino nuevo" solo), con los 30 días extraídos (`data/sandbox/20261030/lanl_orden/`).
  - Demo: `demo_exfil.py --exponer` (paso nuevo y opcional: con un archivo de `confidencial` creado antes de hoy abierto, abre una conexión TCP a una IP pública) tiene que disparar el detector en el host; sin `--exponer`, la demo no cambia.
- **Riesgo declarado**: en el host la señal depende de que el proceso tenga el archivo abierto en el momento del sondeo (`psutil.open_files`); leer, cerrar y después conectar no se ve. Es un límite del agente por sondeo, no del detector.
