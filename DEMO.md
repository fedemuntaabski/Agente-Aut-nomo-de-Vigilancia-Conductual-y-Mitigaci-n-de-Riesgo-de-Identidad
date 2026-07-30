# DEMO.md — qué es puesta en escena y qué es el sistema real

Este documento es la **fuente única de verdad** sobre la demostración en vivo del agente
PEP. Lista todo lo que existe *únicamente para que la demo salga bien* y lo separa del
comportamiento del sistema en cualquier condición.

Criterio de inclusión de cada ítem: **¿esto existe solo para que la demostración salga
bien, o existiría igual en un uso real del sistema?** Si la respuesta es "solo para la
demo", está acá.

El procedimiento operativo de la demo está en el `README.md` (sección "Agente PEP" →
"Demo en vivo"). Este archivo no lo repite: explica qué significa cada paso.

## Índice

| # | Ítem | Veredicto |
|---|---|---|
| 1 | [`--hora-simulada`](#1---hora-simulada) | **Solo demo** — herramienta de testing, nunca default |
| 2 | [Umbral de `alto` bajado](#2-umbral-de-alto-bajado-desde-thresholdsconfigpage) | **Solo demo** — pero usa una capacidad real del PDP |
| 3 | [Cierre de día vía `curl`](#3-cierre-de-día-vía-curl-con-timestamp-del-día-siguiente) | **Paso manual solo demo** — sobre comportamiento real del sistema |
| 4 | [Presupuesto de <50 eventos](#4-presupuesto-de-50-eventos--cerrar-aplicaciones-de-fondo) | **Limitación real del sistema** — la demo la expone, no la crea |
| 5 | [Orden de reversión](#5-orden-de-reversión-obligatorio) | **Solo demo** — pero es requisito funcional, no buena práctica |
| 6 | [País simulado (`--vpn`)](#6-país-simulado---vpn--country_overridetxt) | **Solo demo** — simulación declarada de la IP de salida |
| 7 | [Escenario y entorno](#7-escenario-y-entorno-de-demo) | **Solo demo** — salvo `DEMO_ROOT`, que es diseño de seguridad real |
| 8 | [Modos degradados de la API](#8-modos-degradados-de-la-api-señalizados-al-arrancar) | **No es demo** — configuración de entorno, anunciada en el log |

---

## 1. `--hora-simulada`

**Qué es.** Flag de `agent/main.py` que sella cada evento con una hora local argentina
declarada en vez de la hora real de la máquina. Implementado en
[`time_provider`](agent/collectors.py#L256): calcula **una** vez el desfase contra el
reloj real y lo aplica a cada lectura, así la hora queda clavada pero minutos y segundos
siguen corriendo — los eventos quedan ordenados y `time_delta_sec` (que alimenta al LSTM)
conserva los intervalos reales.

**Por qué existe.** Sin el flag, el score depende de `avg_hour` y `off_hours_ratio` del
agregado diario, y la curva de la demo cambia según la hora a la que se la corra:

| Hora local | Calentamiento | Fase exfiltración | Con país simulado |
|---|---|---|---|
| 09:00 | `bajo` (6.5) | no pasa de `medio` | `critico` (98.3) |
| 11:00 | `bajo` (17-24) | `alto` en el evento #28 | `critico` (98.6) |
| 16:00 | ya arranca en `alto` (76) | `alto` | `critico` (99.1) |
| 19:00 | ya arranca en `critico` | `critico` | `critico` |

Es decir: sin override la ventana utilizable sería 10:00-13:00. El flag elimina esa
dependencia del horario de la defensa. Es **una herramienta de testing/demostración, no
una feature del producto**.

**Cómo se activa y desactiva.** Solo por línea de comandos
(`python -m agent.main --uid demo-pfi --hora-simulada 11`). **Nunca es el default**: el
valor por defecto de `AgentConfig.hora_simulada` es `None`
([`agent/config.py:58`](agent/config.py#L58)), y con `None` el proveedor de tiempo es
`_reloj_real`, es decir `datetime.now(timezone.utc)`. Sin el flag el comportamiento es
**idéntico al del agente sin modificar** (verificado en el informe de la corrida de punta
a punta). Cuando el flag está activo, el agente lo anuncia con un `WARNING` explícito al
arrancar ([`agent/main.py:132-134`](agent/main.py#L132-L134)):

```
Timestamps SIMULADOS: los eventos se sellan a las 11:00 hora argentina,
no con la hora real de la maquina
```

**Qué pasa si se usa fuera de la demo.** Falsea los timestamps de auditoría: el agregado
diario queda calculado sobre una hora que nunca ocurrió y los scores dejan de ser
auditables contra los logs del sistema operativo. En un despliegue real no debe existir la
posibilidad de que el endpoint declare su propia hora.

**No debe aparecer como forma recomendada de uso** en la documentación general del agente.
Su lugar es este documento y la sección de demo del README, siempre marcado como valor
declarado.

> **¿Siempre, o solo demo?** Solo demo. Sin el flag el agente usa la hora real y se
> comporta exactamente como el agente sin modificar.

---

## 2. Umbral de `alto` bajado desde `ThresholdsConfigPage`

**Qué es.** Antes de la fase de exfiltración se bajan los umbrales de `nivel_sugerido`
desde el dashboard (`frontend/src/pages/ThresholdsConfigPage.tsx`), que llama a
`PUT /config/umbrales` ([`api/app/scoring/routes.py:115`](api/app/scoring/routes.py#L115)).

**Por qué existe.** En la máquina real la curva medida es `bajo` (~20) → `medio` (~48) →
`critico` (~97): el cambio de país mueve el score de ~48 a ~97 en un solo evento, así que
el escalón `alto` intermedio es transitorio y no se llega a ver. Bajar el umbral lo vuelve
un paso visible de la demostración.

**Por qué es legítimo.** El PDP es configurable en caliente **por diseño**: los umbrales
se persisten en Redis bajo `scoring:config:umbrales` con fallback al JSON de artefactos
([`api/app/scoring/config_store.py`](api/app/scoring/config_store.py)), y el agente
dispara por `nivel_sugerido`, nunca por el número
([`agent/main.py:110-118`](agent/main.py#L110-L118)). No hace falta tocar código, reiniciar
la API ni reentrenar. Mostrar eso *es* una de las capacidades del sistema. Lo específico
de la demo no es el mecanismo, es **el valor**.

**Valores.**

| Nivel | Default (`models/score_hibrido/config_score_hibrido.json`) | Demo |
|---|---|---|
| `bajo` | `[0.0, 40.0)` | `[0.0, 40.0)` |
| `medio` | `[40.0, 70.0)` | `[40.0, 45.0)` |
| `alto` | `[70.0, 90.0)` | `[45.0, 90.0)` |
| `critico` | `[90.0, 100.0001)` | `[90.0, 100.0001)` |

Criterio del valor de demo: `alto.low` debe quedar por debajo del ~48 que alcanza la fase
de exfiltración. `45.0` deja margen sin anular el nivel `medio`.

**Cómo se activa y desactiva.** Se activa desde `ThresholdsConfigPage` antes del paso 4
del guion. Se revierte cargando de nuevo la columna "Default" de la tabla de arriba en la
misma pantalla (equivalente: `PUT /config/umbrales` con esos rangos).

> **Importante:** `POST /usuarios/{uid}/reset` **no** revierte los umbrales — `reset_state`
> limpia el estado de un uid, no la configuración global. Los umbrales viven en Redis bajo
> `scoring:config:umbrales` y hay que devolverlos a mano.

**Qué pasa si se usa fuera de la demo.** `[45.0, 90.0)` **no es el valor recomendado de
producción**. Con `alto` empezando en 45, el PEP termina procesos de su allowlist ante
actividad apenas por encima de lo normal, y el nivel `medio` queda reducido a una franja
de 5 puntos.

> **¿Siempre, o solo demo?** El **mecanismo** de reconfiguración en caliente es real y
> permanente. El **valor bajado** es exclusivo de la demo y debe revertirse al default
> cuando termina.

---

## 3. Cierre de día vía `curl` con timestamp del día siguiente

**Qué es.** Después del paso 5 del guion se envía a mano un `POST /eventos` con `time`
puesto en la fecha UTC del día siguiente, para que la corrida de la demo aparezca en la
pestaña de historial del dashboard.

**Por qué existe.** `historial_scores` solo se escribe cuando el día calendario **cierra**,
es decir cuando llega el primer evento de otra fecha UTC
([`write_closed_day`](api/app/scoring/history_store.py#L36)). Una demo que ocurre entera
dentro del mismo día no deja fila en Postgres y la pestaña de historial no muestra nada.
El `curl` fuerza ese cierre sin esperar a mañana.

**Esto refleja el comportamiento real y ya documentado del sistema**, no es un truco
oculto: Redis es la única fuente de verdad operacional y Postgres es un espejo de agregado
diario que se escribe al cerrar el día. Lo único exclusivo de la demo es **inyectar el
evento a mano** en lugar de esperar el cierre natural. No hay código nuevo en el agente
para esto.

**Cómo se ejecuta.**

```bash
# reemplazar <manana> por la fecha UTC siguiente (YYYY-MM-DD)
curl -X POST -H "X-API-Key: $SCORING_ADMIN_KEY" -H "Content-Type: application/json" \
  http://localhost:8001/eventos \
  -d '{"id":1,"time":"<manana>T12:00:00Z","uid":"demo-pfi","uidType":"name",
       "type":"logout_occured","params":{},"location":{"countryCode":"AR"},
       "role":null,"isLocalIP":true}'
```

**Precondición: el agente ya tiene que estar detenido** (Ctrl+C). Si sigue corriendo, sus
eventos posteriores cierran también el día sintético y dejan una segunda fila con la fecha
de mañana.

**Qué pasa si se usa fuera de la demo.** Inyecta un evento con fecha futura en el estado
del uid, adelantando artificialmente el cierre de día. El `POST /usuarios/{uid}/reset` del
paso de reversión limpia ese estado residual; sin reset, el uid queda con un día abierto en
el futuro y los eventos reales de mañana se mezclan con él.

> **¿Siempre, o solo demo?** El cierre de día por cambio de fecha UTC es comportamiento
> permanente del sistema. **Provocarlo con un `curl` es un paso manual exclusivo del guion
> de demostración.**

---

## 4. Presupuesto de <50 eventos / cerrar aplicaciones de fondo

**Qué es.** La instrucción de cerrar aplicaciones de fondo antes de arrancar el agente y de
usar `demo_exfil.py --ciclos 2` o `--ciclos 3` en vez de los 5 por defecto.

**Por qué existe — y qué es en realidad.** No es un capricho del guion: es una
**limitación de diseño del `ProcessCollector`**
([`agent/collectors.py:181`](agent/collectors.py#L181)), que compara snapshots de PIDs de
*toda la máquina* y reporta cualquier proceso que arranque o termine, no solo los del
escenario de la demo. Con el equipo en reposo son ~5-10 eventos/minuto; con Docker Desktop
arrancando, un navegador y varias terminales abriéndose de fondo, el guion cruza los 50
eventos antes de la fase de país simulado.

**La causa concreta, para nombrarla en la defensa: el colector observa a nivel máquina y el
enforcer actúa a nivel identidad.** `ProcessCollector._snapshot` recorre `psutil.process_iter`
sin filtrar, mientras que `Enforcer._terminate_marked_processes` **sí** descarta los procesos de
otros usuarios ([`agent/enforcement.py:143`](agent/enforcement.py#L143)). Acotar el colector al
mismo usuario vigilado es la mejora natural y alinearía ambos con el modelo identidad-céntrico
del sistema (el `uid` es una identidad, no un equipo). **Queda fuera del alcance de esta
entrega**: no por el costo del código (~10 líneas), sino porque cambia la línea base de eventos
y con ella todos los números ya medidos y documentados — la curva `bajo (~20) → medio (~48) →
critico (~97)`, los hitos `alto` en el evento #28 y `critico` en el #41 del ensayo, y las tablas
de este documento y del README.

Nota sobre heurísticas descartadas: filtrar "procesos iniciados después del arranque del agente"
**no aportaría nada** — el colector ya reporta sólo PIDs nuevos respecto del snapshot anterior,
así que todo lo que reporta ya nació después del arranque. Y filtrar por ventana de tiempo
tampoco: lo que se cruza es el **acumulado diario** de 50, no el caudal, que ya está acotado por
el `Debouncer`.

**Qué cambia al cruzar los 50 eventos — y esto es comportamiento real del motor:**

1. Se completa un chunk LSTM (`SEQUENCE_LENGTH = 50`,
   [`lstm_service.py:19`](api/app/scoring/lstm_service.py#L19); ventana no solapada, igual
   que en el entrenamiento de Fase 3).
2. `determine_coverage` pasa de `parcial` a `completa`
   ([`coverage.py:26`](api/app/scoring/coverage.py#L26)).
3. El score deja de ser IsoForest puro y pasa a combinar IsoForest + LSTM. En la corrida
   medida, el score final baja de ~97 (`critico`) a ~73 (`alto`) y **el escalón de
   denegación de carpeta no llega a dispararse**.

**Cómo se aplica.** Antes de la demo: cerrar aplicaciones de fondo; usar `--ciclos 2|3`;
verificar en el log del agente que la cobertura sigue siendo `parcial` al llegar al país
simulado. El ensayo (`scripts/ensayo_demo_pep.py`) avisa explícitamente si el guion cruza
los 50 eventos. El `Debouncer` (40 eventos/minuto,
[`agent/config.py:33`](agent/config.py#L33)) acota el **caudal**, no el total acumulado del
día.

**Para la defensa — no minimizar esto como "instrucción de demo".** Si en producción un
usuario supera los 50 eventos en el día (cosa normal), se completa el chunk, la cobertura
pasa a `completa` y el score incorpora el error de reconstrucción del LSTM. Eso es
**comportamiento real y esperado del motor híbrido**: cambia el score porque cambia la
información disponible, exactamente como en el diseño de Fase 2/6. Lo que la demo hace es
mantenerse deliberadamente en cobertura `parcial` para que la curva sea reproducible.

> **¿Siempre, o solo demo?** El corte en 50 eventos y el cambio de cobertura son
> comportamiento **permanente y real** del sistema. La instrucción de mantenerse por debajo
> es del guion, y existe porque el `ProcessCollector` capta toda la máquina — una
> limitación real de la PoC, no una puesta en escena.

---

## 5. Orden de reversión obligatorio

El orden es: **(1) Ctrl+C en el agente → (2) `--revert` → (3) `reset`**.

```bash
# 1. Ctrl+C en la terminal del agente
# 2. restaurar la ACL y limpiar el pais simulado
python -m agent.main --revert
# 3. limpiar el estado del uid
curl -X POST -H "X-API-Key: $SCORING_ADMIN_KEY" http://localhost:8001/usuarios/demo-pfi/reset
```

**Qué cambió.** Antes del fix de `_deny_vigente` este orden era una buena práctica. Desde
el fix es un **requisito funcional**. El motivo: el PEP ahora verifica si la denegación
sigue aplicada **consultando la máquina**, no solo su memoria
([`agent/enforcement.py:111`](agent/enforcement.py#L111)). Eso es correcto y necesario
—`--revert` corre en otro proceso, así que sin esa verificación el agente creería que la
carpeta sigue denegada y no podría volver a denegarla al repetir la demo sin reiniciarse—
pero implica que un agente vivo pelea contra la reversión:

- **Revertir con el agente corriendo y el uid todavía en `critico`** → el agente detecta
  que la denegación ya no está vigente y la vuelve a aplicar en el evento siguiente.
- **Resetear con el agente corriendo y el país simulado todavía activo** → el día nuevo
  acumula `RU` y después `AR`; dos países en el mismo día vuelven a dar `critico`, y el
  agente deniega la carpeta otra vez.

Por eso el paso 1 (detener el agente) tiene que completarse antes del paso 2, y el paso 2
(que además borra `country_override.txt`) antes del paso 3.

**Además: resetear siempre antes de relanzar el agente.** Si el agente arranca con el uid
todavía en `critico`, deniega la carpeta en su primer evento.

**Si el agente terminó sin Ctrl+C** (kill, crash, cierre de la consola) con la denegación ya
aplicada, hay que correr `--revert` igual antes de relanzarlo. Si no, el arranque aborta con:

```
Configuracion invalida: La carpeta vigilada no existe: C:\PFI_DEMO\confidencial
```

El mensaje engaña: la carpeta existe, lo que falta es el acceso. `AgentConfig.validate` usa
`watch_dir.is_dir()` ([`agent/config.py:61`](agent/config.py#L61)) y `pathlib` devuelve `False`
tanto si la carpeta no existe como si no se la puede leer. **Falla cerrado, que es lo correcto**,
pero conviene reconocer el síntoma en vivo.

**Durante el paso `critico`, el agente pierde visión del filesystem — y es esperado.** Por
defecto `watch_dir == protected_path == C:\PFI_DEMO\confidencial`
([`agent/config.py:16-17`](agent/config.py#L16-L17)) y la denegación se aplica al principal
actual, que es también el que corre el agente. Desde ese momento el `FileSystemCollector` no
puede leer la carpeta y lo informa **una sola vez**:

```
Sin acceso a C:\PFI_DEMO\confidencial: la denegacion del enforcement alcanza tambien al
agente. No se detectan cambios de archivos hasta revertirla
```

El `ProcessCollector` sigue funcionando, así que el agente sigue enviando eventos. Al revertir,
el colector recupera el acceso y lo registra (`Se recupero el acceso a ...`). En un despliegue
real el agente correría como cuenta de servicio, excluida de la denegación aplicada al usuario.

**Verificación.** Abrir `C:\PFI_DEMO\confidencial` después del paso 3. El historial en
Postgres **no** se borra con el reset, por diseño: la corrida queda registrada para
mostrarla en la pestaña de historial.

**`acl_backup.txt` se descarta al revertir con éxito**, igual que `country_override.txt`. La
reversión normal usa `icacls /remove:d`, que quita exactamente la entrada agregada, así que una
vez restaurada la ACL el backup ya no representa nada: conservarlo dejaría el fallback
`icacls /restore` ([`agent/enforcement.py:21-27`](agent/enforcement.py#L21-L27)) apuntando al
estado de una demo anterior. Borrarlo obliga a `_backup_acl` a regrabar la línea de base real en
la próxima denegación, sin pasos manuales.

**Se conserva cuando todavía hace falta.** `revert` borra el backup sólo después de que
`icacls /remove:d` salió bien. Si la reversión falla (o corre con `--dry-run-enforcement`, o la
carpeta protegida no existe), sale antes y el archivo queda intacto para el fallback manual
`icacls /restore`.

> **¿Siempre, o solo demo?** El procedimiento de reversión es exclusivo de la demo (en
> producción no se "revierte" una mitigación legítima con un flag de CLI). La **causa** del
> orden obligatorio es comportamiento real del PEP: reaplica la política mientras el uid
> siga en `critico`, que es exactamente lo que debe hacer.

---

## 6. País simulado (`--vpn` / `country_override.txt`)

**Qué es.** `python scripts/demo_exfil.py --vpn RU` escribe el código de país en
`C:/PFI_DEMO/country_override.txt`; el agente lo lee en cada evento mediante
[`resolve_country`](agent/collectors.py#L273) y lo declara en lugar del `--country`
configurado.

**Por qué existe.** Es la señal que lleva el score a `critico` (~97): dos países distintos
en el mismo día es la anomalía más fuerte para el IsolationForest. Sin ella no hay forma de
provocar una denegación de carpeta en vivo desde una sola máquina.

**Es una simulación declarada, no un engaño.** Un agente productivo resolvería el país
desde su IP pública (o desde el proveedor de identidad). La PoC lo declara por archivo
porque montar una VPN real está fuera de alcance. El README y el docstring de
`agent/config.py` ya lo dicen; acá queda registrado como ítem de demo.

**Cómo se activa y desactiva.** Se activa con `--vpn RU` (opcionalmente
`--vpn-desde-ciclo N`). Se limpia con `python -m agent.main --revert`, que borra el archivo
de override ([`agent/main.py:159-160`](agent/main.py#L159-L160)).

**Qué pasa si se usa fuera de la demo.** Si el archivo queda en disco, el agente sigue
declarando `RU` en todas las corridas siguientes: el uid vuelve a `critico` solo, la
carpeta se deniega sin causa real, y los scores del día quedan contaminados.

**Por eso el agente lo anuncia**, igual que hace con `--hora-simulada`. `country_provider`
([`agent/collectors.py:287`](agent/collectors.py#L287)) emite un `WARNING` cada vez que el país
declarado **cambia** —no en cada evento— e incluye el primer evento de una corrida que arranca
con el archivo ya en disco:

```
Pais SIMULADO: los eventos se declaran desde RU por C:\PFI_DEMO\country_override.txt,
no desde el configurado (AR)
```

Al borrarse el override, el agente lo registra también (`Pais declarado de vuelta en el
configurado (AR)`). Sin el archivo no aparece ninguna línea: el caso normal es silencioso.

> **¿Siempre, o solo demo?** Solo demo. Sin el archivo de override, el agente declara el
> país de `--country` (default `AR`). La **reacción** del motor a dos países en un día es
> comportamiento real del IsolationForest.

---

## 7. Escenario y entorno de demo

**Qué es.** Los artefactos que existen únicamente para tener algo que demostrar:

- `scripts/demo_exfil.py` — escenario de exfiltración simulada.
- `scripts/ensayo_demo_pep.py` — ensayo in-process contra el motor real, sin tocar la
  máquina ni Redis.
- `C:\PFI_DEMO\confidencial` — carpeta vigilada y protegida.
- El marcador `demo_exfil` en `DEFAULT_PROCESS_MARKERS`
  ([`agent/config.py:22`](agent/config.py#L22)) — la allowlist local del PEP. En un
  despliegue real la allowlist sería otra (y sería política de la organización).

**Qué de esto NO es demo.** Dos cosas de este entorno son diseño de seguridad real y deben
defenderse como tal:

- **`DEMO_ROOT` acota qué puede denegar el enforcement.** `AgentConfig.validate` rechaza
  cualquier `--protected-path` que no resuelva dentro de `C:/PFI_DEMO`
  ([`agent/config.py:67-71`](agent/config.py#L67-L71)), de modo que un error de tipeo no
  puede denegar el acceso a una carpeta arbitraria del sistema. El nombre dice "DEMO" pero
  la restricción es estructural.
- **La API nunca indica qué proceso terminar**: solo devuelve un nivel. El objetivo lo
  elige el agente desde su allowlist local. El canal es HTTP plano sin firma de respuesta,
  así que sin esa separación quien suplantara a la API obtendría ejecución arbitraria en el
  endpoint. El match es por marcador de línea de comandos, nunca por nombre de intérprete,
  y se excluyen el PID propio y los procesos de otros usuarios
  ([`agent/enforcement.py`](agent/enforcement.py)).

**Qué pasa si se usa fuera de la demo.** `demo_exfil.py` crea, modifica, renombra y borra
archivos reales en la carpeta que reciba por `--carpeta`. No debe apuntarse a una carpeta
con datos que importen.

> **¿Siempre, o solo demo?** Los scripts, la carpeta y el marcador de allowlist son solo
> demo. El acotamiento por `DEMO_ROOT` y la separación de responsabilidades PDP/PEP son
> restricciones reales del diseño, no decoración de la demostración.

---

## 8. Modos degradados de la API (señalizados al arrancar)

**Qué es.** Comportamientos de `api/` que dependen del entorno y tienen el default correcto,
pero cambian el funcionamiento del sistema. No son artefactos de demo — están acá porque
comparten el defecto que este documento persigue: configuración que cambia el comportamiento
sin anunciarse. **Ya no son silenciosos:** `_avisar_modos_degradados`
([`app/scoring/main.py`](api/app/scoring/main.py)) los grita en el arranque de la app, igual
que hacen `--hora-simulada` y el país simulado en el agente. El comportamiento no cambió; sólo
dejó de ser invisible.

- **`SCORING_FAKE_REDIS=1`** ([`redis_state.py`](api/app/scoring/redis_state.py) →
  `fake_redis_activo`) sustituye Redis por un stand-in en memoria del proceso. Lo usan
  `scripts/ensayo_demo_pep.py` y `scripts/run_regression_test.py`, que lo setean in-process; el
  riesgo es que quede seteada en el entorno del servidor. Al arrancar:

  ```
  WARNING - SCORING_FAKE_REDIS=1: Redis esta sustituido por un stand-in en memoria del
  proceso. El estado NO persiste al reiniciar la API y NO se comparte entre workers
  ```

- **Auth *fail-open* sin ninguna key** ([`auth.py`](api/app/scoring/auth.py) →
  `keys_configuradas`): si ni `SCORING_API_KEY` ni `SCORING_ADMIN_KEY` están seteadas,
  `require_api_key` y `require_admin_key` pasan sin validar. Es deliberado (evita fricción en dev
  y en el test de regresión in-process), pero un despliegue con el `.env` mal cargado queda
  abierto. Al arrancar:

  ```
  WARNING - Sin SCORING_API_KEY ni SCORING_ADMIN_KEY: la API corre SIN autenticacion, todos
  los endpoints quedan abiertos
  ```

- **Auth *fail-open* parcial**: con `SCORING_API_KEY` seteada pero sin `SCORING_ADMIN_KEY`, las
  lecturas quedan protegidas y las escrituras no. Es el mismo defecto, más difícil de notar:

  ```
  WARNING - Sin SCORING_ADMIN_KEY: POST /eventos y POST /usuarios/{uid}/reset quedan sin
  autenticacion
  ```

**Verificación antes de la demo:** revisar las primeras líneas del log de arranque de la API —
si no aparece ninguno de los tres WARNING, el entorno está completo. `GET /health` devuelve
`redis_ok`, pero **no** distingue el Redis real del stand-in: el log de arranque sí.

> **¿Siempre, o solo demo?** Ninguno es de demo. Los defaults son los correctos (Redis real,
> auth activa cuando hay keys) y siguen intactos: lo único que se agregó es el aviso.

---

## Checklist post-demo

Dejar el sistema en estado de producción:

- [ ] Agente detenido (Ctrl+C).
- [ ] `python -m agent.main --revert` ejecutado (ACL restaurada + `country_override.txt` y
      `acl_backup.txt` borrados).
- [ ] `POST /usuarios/demo-pfi/reset` ejecutado.
- [ ] **Umbrales devueltos al default** desde `ThresholdsConfigPage`
      (`bajo [0,40) / medio [40,70) / alto [70,90) / critico [90,100.0001)`) — el reset no
      los toca.
- [ ] `C:\PFI_DEMO\confidencial` accesible al abrirla.
