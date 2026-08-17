# Sesión 36 — Reporte de auditoría estandarizado por escena

Fecha: 2026-08-17. Pedido: reemplazar la práctica de documentar cada corrida
en un `.md` narrativo de sesión por un reporte estructurado que cada script
de escena imprime (y guarda) solo al terminar, con el mismo formato en las
6 escenas, listo para pasar a revisión sin releer una sesión completa. No se
tocó `hybrid_service.py` ni ninguna constante de negocio. No se cambió el
comportamiento/timing de ninguna escena — todo lo agregado es output y
verificaciones de solo lectura al cierre de la corrida.

## 1. Diseño final

`scripts/demo_narracion.py` ganó un bloque nuevo (dataclasses + funciones),
sin tocar nada de lo que ya tenía (banners, apertura de navegador/explorer):

- **`AuditoriaEscena`**: contenedor mutable que cada script crea al arrancar
  (`iniciar_auditoria(escena, nombre, *, uid, api_url, comando_agente=None)`)
  y va llenando durante la corrida.
- **`registrar_transicion(run, nivel, score, accion_id, *, sub_secuencia=None)`**:
  agrega una fila al historial de niveles. Se inserta dentro de un
  `if nivel != anterior:` que ya existía en cada loop de polling — no cambia
  el intervalo de sondeo ni ninguna condición de corte. `sub_secuencia` es lo
  que permite que `catalogo_acciones.py` (2 pasadas, mapeo nivel→acción
  distinto en cada una) tenga **un solo** reporte con 2 sub-secuencias
  adentro ("pasada 1"/"pasada 2"), no 2 reportes separados.
- **`verificar_*`** (`verificar_reset_uid`, `verificar_overrides_vpn`,
  `verificar_acl_carpeta`, `verificar_notif_restaurado`,
  `verificar_config_acciones_restaurado`): cada una hace una llamada
  HTTP/`icacls`/`Path.exists()` real de cierre y agrega el resultado a
  `run.limpieza` — nunca "se llamó el comando", siempre el resultado de un
  chequeo posterior. Ocurren después de que la lógica de la escena ya
  terminó, así que no es un cambio de timing del escenario.
- **`reporte_auditoria(run, *, api_key=None, guardar=True)`**: la función
  pedida. Cierra `run.fin_ts`, dispara su propio `GET /health` (para
  `redis_modo`) y su propio `GET /config/notificaciones` de solo lectura
  (para la sección 5, independiente de si el script tocó notificaciones o
  no), arma el texto con las 7 secciones fijas, lo imprime, y si `guardar`
  lo escribe en `docs/general/reportes/<escena>_<timestamp>.md` (carpeta
  creada on-demand). **Nunca lanza excepción** — corre en un `finally`, así
  que un fallo de reporte no puede romper el cierre real de la escena.
- Campos que un script genuinamente no puede confirmar con lo que ya
  registró en el momento (comando exacto tipeado por el operador en la otra
  terminal, si el agente corrió in-process, si el enforcement fue real o
  dry-run) quedan literal **"no verificado en esta corrida"** — nunca un
  valor asumido.

### Formato (idéntico en las 6 escenas)

7 secciones fijas, mismo orden siempre, secciones que no aplican a una
escena imprimen literalmente **"no aplica a esta escena"** en vez de
omitirse:

1. Identificación (escena, uid, comando del agente, inicio/fin, duración)
2. Infraestructura real (agente separado, API por HTTP real, `redis_modo`,
   si el agente corrió esta vez según eventos)
3. Secuencia de niveles observada (transiciones, no cada evento)
4. Acción(es) disparada(s) (accion_id por transición + enforcement real/dry-run)
5. Notificaciones (notif_niveles vigente al cierre, `--no-notify`, si pudo
   dispararse un email)
6. Limpieza (reset/overrides VPN/ACL/config, cada uno con su verificación
   real)
7. Anomalías (lista libre, vacía si no hubo nada raro)

## 2. Wireado en las 6 escenas — confirmado

| Escena | Script | Wireado |
|---|---|---|
| 1 | `caso_bajo_riesgo.py` | `iniciar_auditoria` tras el primer banner, `registrar_transicion` en `_vigilar_score`, `verificar_reset_uid`/`verificar_overrides_vpn`/`verificar_acl_carpeta` + `reporte_auditoria` al cierre |
| 2 | `demo_exfil.py` | `_vigilar_nivel_alto` generalizado (antes solo avisaba 1 vez al cruzar a alto, ahora registra cada transición manteniendo el aviso especial); overrides VPN con `revertir_por_diseno=True`; `verificar_notif_restaurado` cuando `--no-notify`; todo en el `finally` existente |
| 3 | `caso_app_no_monitoreada.py` | Cambio estructural: `monitorear()` gana parámetro `run` y `codigo` se captura explícito en `main()` antes del `finally` (antes hacía `return monitorear(...)` directo dentro del `try`, sin punto de enganche); eventos antes/después vía `consultar_eventos_recientes` ya existente |
| 4 | `catalogo_acciones.py` | `correr_pasada()` gana `run` (mismo objeto en las 2 pasadas → 2 sub-secuencias); `verificar_reset_uid` con etiqueta por pasada; `verificar_config_acciones_restaurado` nueva (mismo patrón que notif) |
| 5 | `caso_conexion_red.py` | Cambio estructural: `main()` no tenía ningún `try/finally` (llamadas secuenciales planas) — se introdujo uno nuevo envolviendo `ejecutar_ciclos()` + `monitorear()`; `ejecutar_ciclos()` ahora devuelve si activó la VPN de verdad |
| 6 | `demo_umbrales_config.py` | El más simple: sin uid/niveles/notif, `reporte_auditoria` solo aporta el chequeo de `/health` sobre el `ok`/restauración que el script ya calculaba en su propio `finally` verificado (único script que ya hacía "limpieza verificada" antes de esta sesión) |

Los 6 scripts ganaron `--no-guardar-reporte` (`demo_narracion.agregar_flag_reporte`).

`python -m py_compile` sobre los 7 archivos tocados (`demo_narracion.py` +
6 escenas) sin errores antes de correr nada real.

## 3. Validación con corridas reales

API levantada vía `.venv` en host (`docker-compose` roto, ver memoria
`docker-compose-api-roto`): `../.venv/Scripts/python.exe -m uvicorn
app.scoring.main:app --port 8001`. `GET /health` confirmó `redis_modo:"real"`
antes de arrancar.

### 3.1. Escena 6 — `demo_umbrales_config.py` (sin agente)

```
.venv/Scripts/python.exe scripts/demo_umbrales_config.py --api-url http://localhost:8001 --no-abrir-navegador
```

Reporte generado (idéntico al guardado en
`docs/general/reportes/6_demo_umbrales_config_20260817_125439.md`):

```
================================================================
  REPORTE DE AUDITORIA - ESCENA 6: umbrales configurables
================================================================

## 1. Identificacion
  escena:              6/6 - umbrales configurables
  uid:                 no aplica a esta escena
  comando del agente:  no aplica a esta escena
  inicio:              12:54:39
  fin:                 12:54:42
  duracion:            00:02

## 2. Infraestructura real
  agente separado (no in-process): si (estructural: este script nunca lanza el agente in-process)
  API por HTTP real:   si (fuente: todas las llamadas de este script son requests.* contra http://localhost:8001)
  redis_modo durante la corrida: real  (fuente: GET /health al cierre)
  agente corrio esta vez (eventos): no verificado en esta corrida

## 3. Secuencia de niveles observada
  no aplica a esta escena

## 4. Accion(es) disparada(s)
  no aplica a esta escena
  enforcement real vs dry-run: no verificado en esta corrida

## 5. Notificaciones
  no aplica a esta escena

## 6. Limpieza
  no aplica a esta escena

## 7. Anomalias
  (ninguna)
================================================================
```

Confirmado: secciones 3/4/5/6 en "no aplica a esta escena" de forma
consistente, sección 2 solo con el chequeo de `/health` (sin uid), resultado
final del script (`RF-13/15/16 demostrados...`) intacto, impreso después del
reporte.

### 3.2. Escena 1 — `caso_bajo_riesgo.py` (con agente real)

Agente real levantado aparte:

```
.venv/Scripts/python.exe -m agent.main --uid usuario-normal-demo --watch-dir C:/PFI_DEMO/normal --country AR --hora-simulada 11 --dry-run-enforcement --api-url http://localhost:8001
```

Script (corrida corta de validación, `--ciclos 3`):

```
.venv/Scripts/python.exe scripts/caso_bajo_riesgo.py --api-url http://localhost:8001 --ciclos 3 --pausa 2 --no-abrir-navegador --no-abrir-explorer
```

Reporte generado (idéntico al guardado en
`docs/general/reportes/1_caso_bajo_riesgo_20260817_125613.md`):

```
================================================================
  REPORTE DE AUDITORIA - ESCENA 1: jornada normal (bajo riesgo)
================================================================

## 1. Identificacion
  escena:              1/6 - jornada normal (bajo riesgo)
  uid:                 usuario-normal-demo
  comando del agente:  no verificado en esta corrida (comando sugerido impreso: "python -m agent.main --uid usuario-normal-demo --watch-dir C:\PFI_DEMO\normal --country AR --hora-simulada 11 --dry-run-enforcement")
  inicio:              12:56:13
  fin:                 12:56:46
  duracion:            00:33

## 2. Infraestructura real
  agente separado (no in-process): si (estructural: este script nunca lanza el agente in-process)
  API por HTTP real:   si (fuente: todas las llamadas de este script son requests.* contra http://localhost:8001)
  redis_modo durante la corrida: real  (fuente: GET /health al cierre)
  agente corrio esta vez (eventos): no verificado en esta corrida

## 3. Secuencia de niveles observada
    12:56:19  nivel=medio    score=60.2   accion_id=alertar
    12:56:26  nivel=bajo     score=35.2   accion_id=alertar

## 4. Accion(es) disparada(s)
    12:56:19  nivel=medio    accion_id=alertar
    12:56:26  nivel=bajo     accion_id=alertar
  enforcement real vs dry-run: no verificado en esta corrida

## 5. Notificaciones
  notif_niveles vigente: {'bajo': False, 'medio': True, 'alto': False, 'critico': False}  (fuente: GET /config/notificaciones al cierre)
  --no-notify:            no
  email disparado:        posible (niveles ['medio'] con notif_niveles=True) - no verificado en esta corrida

## 6. Limpieza
  reset uid: POST /usuarios/usuario-normal-demo/reset ejecutado - verificado, DISCREPANCIA  (fuente: GET /usuarios/usuario-normal-demo/score -> 200 (uid con estado tras reset))
  overrides pais/IP: no aplica a esta escena
  ACL carpeta: sin restriccion DENY detectada (esperado, dry-run-enforcement) - verificado OK  (fuente: icacls C:\PFI_DEMO\normal)

## 7. Anomalias
  (ninguna)
================================================================
```

**Nota sobre la "DISCREPANCIA" en reset uid**: no es un bug del reporte, es
un artefacto real de cómo se armó esta corrida de validación. Para poder
correr todo de forma no interactiva, el agente se arrancó en background
~3s **antes** de correr el script (en vez de esperar al prompt "Presionar
Enter cuando el agente ya esté corriendo..." como exige el guión real de
demo de dos terminales). El agente ya estaba sondeando cuando el script hizo
su `POST /reset` de preflight, así que para cuando `verificar_reset_uid`
disparó el `GET` de confirmación, el agente ya había vuelto a postear un
evento y el uid ya no estaba en 404. Esto confirma que la verificación
funciona como se diseñó: detecta y reporta con precisión un estado real que
no coincide con lo esperado, en vez de asumir que el reset surtió efecto
porque el `POST` devolvió 200. En una corrida siguiendo el guión real
(reset → *después* arrancar el agente) esto no debería reproducirse.

## 4. Entregable

- `scripts/demo_narracion.py`: `AuditoriaEscena`/`TransicionNivel`/`ItemLimpieza`,
  `iniciar_auditoria`, `registrar_transicion`, `verificar_health`,
  `verificar_reset_uid`, `verificar_overrides_vpn`, `verificar_acl_carpeta`,
  `verificar_notif_restaurado`, `verificar_config_acciones_restaurado`,
  `reporte_auditoria`, `agregar_flag_reporte`.
- Wireado confirmado en `caso_bajo_riesgo.py`, `demo_exfil.py`,
  `caso_app_no_monitoreada.py`, `catalogo_acciones.py`,
  `caso_conexion_red.py`, `demo_umbrales_config.py`.
- 2 reportes reales de validación (arriba, sección 3), guardados en
  `docs/general/reportes/`.
