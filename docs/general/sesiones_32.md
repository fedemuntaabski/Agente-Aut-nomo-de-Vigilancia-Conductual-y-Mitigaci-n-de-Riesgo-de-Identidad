# Sesión 32 — Escena 1: visibilidad sin depender de "Fecha de modificación" + Escena 2: experimentar progresión

Fecha: 2026-08-17. Continúa `sesiones_31.md`. Dos pedidos puntuales tras probar
Escenas 1 y 2 en vivo: (1) Escena 1 no se notaba visualmente entre tomas
repetidas sin mirar la columna "Fecha de modificación" del Explorer; (2)
Escena 2 saltaba de `medio` a `crítico` sin pasar visiblemente por `alto`, y
se pidió experimentar con la pauta de eventos de `demo_exfil.py` (sin tocar
scoring) para ver si una progresión más gradual es alcanzable. `--dry-run-
enforcement` se mantuvo activo en todas las corridas.

## Escena 1 — contenido visible + nombres únicos por corrida

**Cambios** (`scripts/caso_bajo_riesgo.py`):

- `ciclo_actividad_normal` ahora recibe `run_id` (calculado una vez en
  `main()` como `time.strftime("%H%M%S")`) y `total_ciclos`. Nombre de
  archivo pasa de `nota_{indice:02d}.txt` a `nota_{run_id}_{indice:02d}.txt`
  — único por corrida, sin reciclar nombres entre tomas de ensayo.
- Contenido escrito deja de ser texto estático: ahora incluye contador de
  operación (`operacion N de M`) y hora real de escritura
  (`time.strftime('%H:%M:%S')`), tanto en la creación como en el append.
- Nueva línea de narración por operación, correlacionada con el nombre real
  del archivo (`archivo creado: nota_<run_id>_NN.txt - operacion N de M` /
  `archivo modificado: ...`).
- No se tocó la cadencia write→sleep→proceso efímero→sleep→append→sleep
  (misma estructura validada en sesiones 29/31) — solo el contenido de los
  strings y el nombre de archivo.
- `scripts/demo_narracion.py`: comentario de `abrir_explorer` extendido con
  una frase sobre orden de columna (ver más abajo, no se automatizó).

**Orden de columna en Explorer ("Fecha de modificación" descendente)**:
confirmado que no hay forma limpia de forzarlo por `subprocess.Popen`.
`explorer.exe` no acepta flag de CLI para sort, y la única vía programática
sería reescribir claves de registro no documentadas (`BagMRU`), frágiles
entre builds de Windows — se descartó por ser exactamente el tipo de hack
frágil que se pidió evitar. **Documentado como paso manual de ensayo**
(mismo patrón ya usado para posición/tamaño de ventana): fijar el orden una
vez con un clic en el header de la columna, Windows lo persiste por carpeta.

**Evidencia real** (agente real `usuario-normal-demo` vigilando
`C:/PFI_DEMO/normal`, API local real):

- Corrida 1 (`--ciclos 2 --pausa 1.0`): creó `nota_103658_01.txt` y
  `nota_103658_02.txt`. Contenido real confirmado por lectura directa del
  archivo: `apuntes de la jornada - operacion 1 de 2 - 10:37:00` seguido de
  `linea adicional 1 - actualizado 10:37:05` — visible sin mirar ninguna
  columna del Explorer, solo abriendo el archivo.
- Corrida 2, misma `--hora-simulada` (default 11), ~52s después: creó
  `nota_103750_01.txt` y `nota_103750_02.txt` — **nombres distintos a la
  corrida 1**, cero colisión, ambas corridas coexistiendo en la carpeta sin
  pisarse.
- Self-check de la propia escena (líneas 220-226, sin tocar): ambas corridas
  reportaron niveles `['bajo']` / `['bajo', 'medio']` únicamente, exit 0 —
  confirma que el cambio de contenido/nombre no alteró el timing de eventos
  que ve el agente.
- Bug real encontrado y corregido en esta misma verificación: la línea de
  narración usaba un guion largo (`—`) que la consola de Windows (Git Bash,
  codepage no UTF-8) renderiza como `�` — mojibake en vivo, contraproducente
  para una narración pensada para leerse en cámara. Cambiado a guion simple
  (`-`), consistente con el resto del archivo (sin acentos/caracteres
  especiales en los `print()`). El archivo en disco (`encoding="utf-8"`
  explícito) nunca tuvo el problema — era solo el eco en consola.

Archivos de prueba (`nota_103658_*.txt`, `nota_103750_*.txt`) borrados al
cerrar la verificación; uid `usuario-normal-demo` reseteado.

## Escena 2 — experimentos de progresión

`--vpn-desde-ciclo`, `--ciclos`, `--pausa` ya existían en `demo_exfil.py` —
las tres variantes de abajo son combinaciones de flags contra el script sin
tocar código. `--ciclo-liviano` quedó **no implementado**: no hizo falta,
las variantes B y C ya acercaron el resultado al objetivo pedido. No se tocó
`_vigilar_nivel_alto` (poll 1.5s) — sesión 29 iteración 3 ya probó 0.4s
continuo sobre el mismo mecanismo sin capturar lectura intermedia; repetirlo
acá hubiera sido retestear una hipótesis ya refutada.

Todas las corridas: uid `demo-pfi`, agente real (`--country AR --hora-
simulada 11 --dry-run-enforcement`), API local real (Redis Upstash real vía
`.env`), `--no-notify`. Reset de uid + `agent.main --revert` entre cada
variante.

### Tabla de variantes

| # | Hipótesis | `--ciclos` | `--pausa` | `--vpn` | `--vpn-desde-ciclo` | Secuencia real observada | Nivel final |
|---|---|---|---|---|---|---|---|
| A (baseline, = comando actual del manual) | Control — reproducir lo ya documentado | 10 | 1.2 | RU | 1 (desde el arranque) | `bajo` → **`crítico`** (18s después, sin pasar por `medio` ni `alto`) → decae y se asienta en **`alto`** (sostenido ≥60s, múltiples lecturas 87-88) | `alto` (87.4) |
| B | VPN gradual: activar recién cuando el score ya viene subiendo solo por archivos | 10 | 1.2 | RU | 4 | `alto` (residual, ver caveat) → `medio` → `bajo` → `medio` → `bajo` → `medio` → **`alto`** (se asienta ahí, sostenido, nunca cruza a `crítico` en toda la corrida) | `alto` (88.2, estable en 3 lecturas post-corrida) |
| C | Más ciclos, pausas más cortas, más lecturas intermedias | 20 | 1.1 (no 0.8: violaría `DEFAULT_POLL_INTERVAL_SEC=1.0` de `agent/config.py:51`, atado explícitamente por comentario a la pausa de `demo_exfil.py`) | RU | 8 | `medio` (residual) → `bajo` → `medio` → **`alto`** (se asienta ahí desde ~cycle 8, sostenido hasta el final) | `alto` (85.6, estable en 3 lecturas post-corrida) |

**Caveat de atribución** (mismo patrón que sesión 26 con `caso_conexion_red.py`):
la primera lectura de cada corrida (`alto` residual en B, `medio` residual en
C) aparece segundos después del reset/revert, antes de que el propio ciclo
del script alcance a generar su primer evento — atribuible a ruido de fondo
del `ProcessCollector` sobre procesos ya corriendo en la máquina
(`python.exe`/`bash.exe`), no al mecanismo de la escena. No se investigó más
a fondo por estar fuera de alcance (no es `hybrid_service.py` ni scoring, es
contaminación de entorno de prueba ya documentada como fenómeno conocido).

### Conclusión

**El objetivo pedido (bajo breve → medio breve → mayoría alto/crítico, sin
salto directo que se salte "alto") resultó alcanzable** con este script, en
contra de lo que sugería la lectura literal de sesión 29 — la diferencia
clave no es la resolución de sondeo (ya descartada por sesión 29 iteración
3) sino **el momento de activación del VPN**: activarlo desde el ciclo 1
(variante A) hace que el score suba tan rápido en un único evento que
sobrepasa `alto` y aterriza directo en `crítico`, para recién después decaer
y asentarse en `alto`. Retrasar la activación (variantes B y C) deja que el
score suba gradualmente solo por el patrón de archivos primero, y cuando el
VPN se activa el salto queda contenido dentro de la banda `alto` — sostenido
varios ciclos, sin tocar `crítico` en ningún momento de la corrida.

Variante B es la más simple que logra el objetivo (mismo `--ciclos`/`--pausa`
que el comando ya documentado, solo cambia `--vpn-desde-ciclo` de 1 a 4).
Variante C confirma que el resultado no depende de un ajuste fino de
`--vpn-desde-ciclo=4` específico — también funciona con más ciclos y
`--vpn-desde-ciclo=8`.

No hizo falta la alternativa de "extender Escena 4" mencionada en el pedido
original — queda descartada para este alcance, ya no es necesaria.

## Comandos finales recomendados

**Escena 1** (sin cambios de flags, ya no hace falta ningún flag nuevo — el
run-id es automático):

```
.venv/Scripts/python.exe scripts/caso_bajo_riesgo.py --api-url http://127.0.0.1:8001
```

**Escena 2** (reemplaza el comando actual del manual — mismo `--ciclos`/
`--pausa`, `--vpn-desde-ciclo` cambia de 1 a 4):

```
.venv/Scripts/python.exe -m agent.main --uid demo-pfi --country AR --hora-simulada 11 --dry-run-enforcement --api-url http://127.0.0.1:8001

.venv/Scripts/python.exe scripts/demo_exfil.py --ciclos 10 --pausa 1.2 --vpn RU --vpn-desde-ciclo 4 --uid demo-pfi --api-url http://127.0.0.1:8001 --no-notify
```

Resultado esperado en la grabación: `bajo` breve al arrancar → alternancia
breve `bajo`/`medio` durante los primeros ~3 ciclos (antes de que el VPN se
active en el ciclo 4) → `alto` sostenido desde ahí hasta el final de la toma,
sin llegar a `crítico`. Si se quiere mostrar `crítico` además, se puede
dejar correr un tramo adicional después del ciclo 10 con `--ciclos` más
alto, aunque no se validó ese estiramiento en esta sesión.

## Archivos modificados

- `scripts/caso_bajo_riesgo.py`
- `scripts/demo_narracion.py`
- `docs/general/manual_grabacion_6_escenas.md` (Escena 1: nota sobre run-id
  automático y orden de columna manual; Escena 2: `--vpn-desde-ciclo` 1→4 en
  el comando recomendado)
- `docs/general/sesiones_32.md` (este documento)

## Verificación corrida

Escena 1: 2 corridas reales contra agente PEP real + API local real,
evidencia citada arriba. Escena 2: 3 variantes reales contra agente PEP real
+ API local real (Redis Upstash real), secuencias de nivel registradas tal
cual salieron del log del agente, sin forzar ni maquillar. No se corrió
`scripts/run_regression_test.py` — ningún cambio de esta sesión tocó timing
de eventos ni lógica de scoring, solo contenido/nombre de archivo y flags de
`demo_exfil.py` ya existentes.
