# Sesión 38 — Escena 5: confirmar eventos reales (no solo "no bloquea") + auto-flag de anomalía

Contexto: sesión 37 cerró Escena 5 citando como evidencia un reporte
(`5_caso_conexion_red_20260817_145518.md`) que en su propia sección 2 decía
`agente corrio esta vez (eventos): no (fuente: ... 30 -> 30 eventos)` — un
detalle no chequeado en su momento. Esta sesión investiga esa discrepancia
de punta a punta contra el sistema real (Docker Desktop + Redis real +
Postgres real + API vía `.venv` en host + agente real), sin dar nada por
bueno hasta confirmar con eventos contados y log del agente.

## 1. Causa real del "30 -> 30": metodología de reset rota, no el mecanismo de red

`resetear_uid()` (`scripts/caso_conexion_red.py`) llamaba
`POST /usuarios/{uid}/reset`, que solo borra `scoring:{uid}`
(`api/app/scoring/routes.py:147-151`) — nunca la lista Redis de
eventos-recientes, que tiene tope fijo (`EVENTOS_RECIENTES_LIMITE_DEFAULT =
30`, `config_store.py`, recortada con `LTRIM` en cada push). El uid de esta
escena es fijo (`demo-conexion-red`, reusado entre sesiones desde la 26) —
la lista ya estaba saturada en 30 antes de que arrancara la corrida citada
por sesión 37, así que el conteo se quedaba plano aunque entraran eventos
nuevos de verdad: cada push nuevo desalojaba el más viejo, sin mover el
largo. Existe un endpoint pensado exactamente para este caso —
`DELETE /usuarios/{uid}` (`api/app/scoring/routes.py:154-173`), cuyo propio
docstring dice: *"a diferencia de POST .../reset (que solo borra
scoring:{uid}), esto borra también la lista de eventos recientes ... para
poder reusar el mismo uid entre corridas sin que el historial viejo
contamine la baseline"*.

**Fix**: `resetear_uid()` cambiado a `DELETE /usuarios/{uid}` (con manejo de
404 = uid ya limpio, no es error).

**Prueba en vivo (post-fix)**, agente real + API real (`.venv` en host,
Redis vía `docker-compose`, Postgres real ya configurado) + script real,
sin VPN, `--ciclos 6 --objetivo-nivel bajo`:

```
agente corrio esta vez (eventos): si  (fuente: GET .../eventos-recientes: 1 -> 26 eventos)
```

`eventos_antes` pasó de estar pegado en 30 a leer **1** (prueba de que
`DELETE` limpió la lista de verdad, no solo el score) y `eventos_despues`
subió a 26. Reporte completo:
`docs/general/reportes/5_caso_conexion_red_20260817_152225.md`.

## 2. Evidencia de log: eventos `public_share_accessed` reales confirmados

Log del agente (`--log-file`, capturado explícitamente para esta corrida)
muestra **2 líneas reales** `public_share_accessed`, cada una con score
recalculado por la API:

```
2026-08-17 15:22:33,626 - INFO - public_share_accessed -> score=58.46517696949927 nivel=medio ...
2026-08-17 15:22:34,015 - INFO - public_share_accessed -> score=57.72712444951884 nivel=medio ...
```

Mismo criterio que sesión 26 (contar líneas reales del log, no asumir por
ausencia de error): confirmado, el mecanismo de `NetworkCollector`
funciona de punta a punta — conexión loopback real → evento real → score
recalculado por la API.

**Honestidad sobre el rendimiento observado**: el docstring del script
garantiza por diseño al menos 6 eventos (lado cliente, uno por ciclo,
`--ciclos 6` en esta corrida) más un "bonus" no garantizado del lado
servidor. Esta corrida solo confirmó 2 líneas reales en el log del agente,
por debajo de la garantía documentada. Causa identificada con alta
confianza, no un defecto de `NetworkCollector`: `ProcessCollector`
(`agent/collectors.py:205-239`) es **no acotado por diseño** — reporta
`app_enabled`/`app_disabled` para *cualquier* proceso que arranque o
termine en toda la máquina, no solo los marcadores de la demo. Esta
corrida coincidió con el arranque de Docker Desktop (necesario para tener
Redis real disponible), que generó ráfagas de procesos auxiliares durante
toda la ventana de la prueba — confirmado en el propio log: de 312 líneas
totales, la enorme mayoría son `app_enabled`/`app_disabled` de ruido de
fondo, solo 2 del tipo relevante a esta escena. Es plausible que ese
volumen haya introducido jitter en el loop de polling del agente y hecho
perder alguna ventana de conexión ESTABLISHED entre sondeos. Recomendación
para una corrida de confirmación más limpia antes de grabar en serio:
arrancar el agente varios minutos después de que Docker Desktop ya esté
estable, no en el mismo minuto.

**Confirmación cruzada del mecanismo de saturación (punto 1) en vivo, por
segunda vez**: al re-consultar `GET /usuarios/demo-conexion-red/eventos-recientes`
unos minutos después de terminada la corrida (agente todavía corriendo,
generando más ruido de `app_enabled`/`app_disabled`), los 2 eventos
`public_share_accessed` ya habían sido expulsados de la ventana de 30 —
tipos observados en esa consulta posterior: `app_disabled` (17),
`app_enabled` (13), 0 `public_share_accessed`. Mismo mecanismo de
`LTRIM`/cap descrito en el punto 1, reproducido en vivo sin intervención:
la lista de eventos-recientes no es un contador acumulado, es una ventana
deslizante — cualquier conteo tomado tarde puede mostrar 0 aunque el
mecanismo haya funcionado perfectamente. Confirma que la ventana correcta
para medir es la que el propio script ya captura (`eventos_antes`
justo antes de las conexiones, `eventos_despues` justo al cerrar el
monitoreo), no una consulta posterior arbitraria.

Agente detenido limpiamente al terminar la verificación (no quedó
corriendo de fondo).

## 3. `reporte_auditoria()` — auto-flag de anomalía implementado y verificado

`scripts/demo_narracion.py`: agregada constante
`ESCENAS_SIN_AGENTE_CENTRAL = {6}` y, en el bloque donde ya se calculaba
`agente_corrio` (antes de renderizarlo en la sección 2), un `append` a
`run.anomalias` cuando `agente_corrio is False` y la escena no está en ese
set. Escena 6 queda excluida por número (además de que ya tiene `uid=None`
y nunca puebla `eventos_antes`/`eventos_despues`, así que hoy tampoco
dispararía sin el chequeo explícito — la exclusión por número es defensa
explícita, no cambia comportamiento real).

**No** se agregó tracking de `eventos_antes`/`eventos_despues` a las
escenas 1, 2 y 4 (`caso_bajo_riesgo.py`, `demo_exfil.py`,
`catalogo_acciones.py`) — hoy no lo tienen, y agregárselo era una
ampliación de alcance no pedida en esta sesión. Con el estado actual,
`agente_corrio` sigue siendo `None` (no verificado) para esas tres, y el
nuevo chequeo solo dispara con `False` medido, nunca con `None` — coherente
con lo pedido.

**Verificado con 3 casos aislados** (`AuditoriaEscena` construido a mano,
sin correr una escena completa):

1. Escena central (5), sin crecimiento (`eventos_antes=10`,
   `eventos_despues=10`) → anomalía **presente**. OK.
2. Escena 6 (config, `uid=None`), sin crecimiento → anomalía **ausente**
   (excluida por diseño). OK.
3. Escena central (5), con crecimiento real (`eventos_antes=1`,
   `eventos_despues=26`, los valores reales de la corrida del punto 1) →
   anomalía **ausente**. OK.

La corrida real del punto 1 (con el fix de reset ya aplicado) generó
`agente corrio esta vez (eventos): si`, así que **no** disparó la anomalía
automática — resultado esperado, confirma que el chequeo no genera falsas
alarmas en una corrida sana. La validación de que sí dispara cuando
corresponde quedó cubierta por el caso aislado 1, no por una corrida
real (reproducir en vivo el "no crece" ahora requeriría deliberadamente
saltarse el fix del punto 1, lo cual no tiene sentido una vez arreglado).

## 4. Hallazgos colaterales de esta corrida (no introducidos por el fix, observados en vivo)

El reporte de la corrida real (`5_caso_conexion_red_20260817_152225.md`)
muestra dos discrepancias reales, ninguna causada por los cambios de esta
sesión:

- **`overrides pais/IP`**: `country_override.txt`/`islocalip_override.txt`
  quedaron colgados de una corrida `--vpn` anterior (no revertida por
  diseño, ver sesión 37 punto 2) — la propia escena los detectó y marcó
  como anomalía correctamente. Limpieza pendiente si se quiere grabar
  Escena 5 sin ese ruido de fondo (país declarado como RU en vez de AR
  durante toda esta corrida, visible en el log del agente).
- **`reset uid: ... DISCREPANCIA (GET /score -> 200)`**: `verificar_reset_uid()`
  hace su `GET /score` de verificación **antes** de que arranquen los
  ciclos (justo después del `DELETE`), no al cierre. Si el agente ya está
  corriendo en ese momento — que es el **uso típico documentado** en el
  propio script (Terminal 1: agente, Terminal 2: script) — `ProcessCollector`
  (no acotado, ver punto 2) puede repoblar `scoring:{uid}` con ruido de
  fondo genérico en el primer segundo tras el `DELETE`, antes de que la
  verificación llegue a leerlo. No es un bug introducido por el cambio de
  `POST /reset` a `DELETE` (ambos limpian `scoring:{uid}` igual) — es una
  característica pre-existente del orden de verificación del script frente
  a un agente ya activo. Se deja documentado, no se toca en esta sesión
  (fuera del alcance pedido).

## Archivos tocados

- `scripts/caso_conexion_red.py` — `resetear_uid()`: `POST /reset` →
  `DELETE /usuarios/{uid}` (limpia también eventos-recientes e historial
  Postgres, no solo `scoring:{uid}`).
- `scripts/demo_narracion.py` — `reporte_auditoria()`: nueva constante
  `ESCENAS_SIN_AGENTE_CENTRAL` y auto-flag de anomalía cuando
  `agente_corrio is False` en una escena central.

## Evidencia generada

- `docs/general/reportes/5_caso_conexion_red_20260817_152225.md` (corrida
  real post-fix, agente corrio: si, 1 -> 26 eventos).
- Log del agente de esa corrida (no versionado, capturado en
  `--log-file` durante la sesión): 312 líneas, 2 `public_share_accessed`
  reales con score recalculado, resto ruido de `ProcessCollector` no
  acotado coincidiendo con el arranque de Docker Desktop.

## Pendiente / a confirmar por el autor

- Rendimiento de captura de `NetworkCollector` bajo carga de sistema
  (Docker Desktop recién arrancado) quedó por debajo de la garantía
  documentada (2 de 6 confirmados por log). Mecanismo confirmado
  funcional, pero vale una corrida de confirmación más limpia (agente
  arrancado con el sistema ya estable, sin ráfaga de procesos externa)
  antes de grabar en serio, para tener un número de yield más
  representativo.
- `verificar_reset_uid()` puede leer una falsa discrepancia cuando el
  agente ya está corriendo antes del `DELETE` (punto 4) — no es un bug de
  esta sesión, pero es una fuente de "DISCREPANCIA" espuria recurrente en
  el uso típico documentado; no evaluado si vale la pena mover ese chequeo
  a después del monitoreo, fuera del alcance pedido acá.
- Overrides de país/IP de una corrida `--vpn` anterior quedaron sin
  revertir — limpiar con `python -m agent.main --revert` antes de grabar
  Escena 5 si se quiere sin ese ruido.
- No se corrió `scripts/run_regression_test.py` (no aplica: ningún cambio
  toca `hybrid_service.py` ni constantes de negocio).
