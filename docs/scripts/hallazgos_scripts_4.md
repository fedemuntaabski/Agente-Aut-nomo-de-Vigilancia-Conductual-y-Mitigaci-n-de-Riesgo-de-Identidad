# Hallazgos y changelog de sesión — scripts/, serie 4

Sesión de trabajo (2026-08-06), continuación directa de `hallazgos_scripts_3.md`, previa a la
entrega del 50% (18/08).

## ⚠ Corrección a la conclusión de `hallazgos_scripts_3.md`

`hallazgos_scripts_3.md` §1 concluyó: *"No se encontró ningún bug real de comportamiento en este
script"* (`scripts/demo_exfil.py`). Esa conclusión quedó **superada**: en una sesión posterior
(reportada por chat, no documentada hasta ahora) se encontraron y arreglaron dos bugs reales de
comportamiento:

1. `--pausa` negativa: `time.sleep()` tira `ValueError` sin atrapar, cortando el script a mitad de
   un ciclo (explica el "se corta de forma repentina" reportado por el autor).
2. `--ciclos 0` o negativo: el script reportaba `exfiltracion completada` (exit 0) sin ejecutar
   ningún ciclo — falso positivo silencioso.

`hallazgos_scripts_3.md` queda **sin reescribir**, como registro histórico de lo que se sabía en
ese momento (una lectura completa del archivo que, en ese momento, no había ejercitado esos dos
argumentos con valores inválidos). Este documento es la fuente vigente sobre el estado de
`demo_exfil.py`.

## 1. Confirmación del fix (Parte 1)

Verificado por lectura directa de `scripts/demo_exfil.py` tal como está hoy (no se asumió el
reporte de chat) y por `git diff` contra el HEAD del repo — el cambio está aplicado y sin
commitear. En `main()`, líneas 98-101:

```python
if args.ciclos < 1:
    parser.error(f"--ciclos debe ser >= 1 (recibido: {args.ciclos})")
if args.pausa < 0:
    parser.error(f"--pausa no puede ser negativa (recibido: {args.pausa})")
```

Ambos checks corren antes de `ciclo_exfiltracion()` (primer punto de contacto con el filesystem) y
antes del banner de impresión. `parser.error()` implica exit code 2 y mensaje legible, sin
traceback. **No hizo falta tocar código en esta sesión** — el fix ya estaba completo y en el orden
correcto.

## 2. `dump_07.dat` / archivo huérfano (Parte 2)

El huérfano real encontrado en `C:/PFI_DEMO/confidencial/` no fue `dump_07.dat` (nombre recordado
de memoria en la sesión que reportó el hallazgo) sino **`dump_01.dat`** — corrección menor de
detalle, sin impacto en el análisis. Datos del archivo: 4200 bytes, creado 2026-08-06 16:25:09,
modificado 16:26:43, contenido = una sola escritura de `CONTENIDO` (sin duplicar) — consistente con
un corte a mitad de ciclo, en el paso "comprimiendo" o justo antes, ocurrido antes de que el fix de
la Parte 1 estuviera aplicado. `C:/PFI_DEMO/logs/` solo contenía `uvicorn.log`, nada del agente.

**Motivo concreto para borrarlo** (no solo prolijidad): `FileSystemCollector.__init__`
(`agent/collectors.py:119-122`) toma un snapshot de `watch_dir` al arrancar el agente y lo usa como
base para diffs. Con `dump_01.dat` ya presente en ese snapshot, la primera escritura del próximo
`ciclo_exfiltracion(carpeta, indice=1, ...)` se hubiera clasificado como **`file_written`**
(modify) en vez de **`file_created`** — restándole uno de los 4 tipos de señal de filesystem por
ciclo que el propio script necesita para el agregado diario de la demo.

**Decisión: borrado.** Ninguna razón para conservarlo (no es fixture de ningún test, no está
referenciado en ningún script ni doc). Confirmado tras el borrado: `C:/PFI_DEMO/confidencial/`
queda vacía.

## 3. Batería de pruebas nueva (Parte 3)

Distinta a los 9 casos ya corridos en la sesión anterior (ciclos 0/-1, pausa negativa/0, baseline,
vpn sin/con `--vpn-desde-ciclo`, `--vpn-desde-ciclo` > ciclos, carpeta=archivo, carpeta
inexistente — todos pasando). Ningún caso de esta batería ejercitó `terminar_y_denegar`/`icacls`
real; los casos con el agente corrieron en `--dry-run-enforcement`.

### Caso 1 — Interrupción a mitad de ciclo

**Comando:** `python scripts/demo_exfil.py --ciclos 5 --pausa 2`, interrumpido ~3s después de
arrancar.

Primer intento con `kill -INT` desde Git Bash (MSYS) **no interrumpió el proceso real**: el script
corrió los 5 ciclos completos igual (exit 130 reportado por el wrapper de bash, pero el log ya
mostraba "exfiltracion completada" — la señal POSIX emulada por MSYS no llega al proceso nativo de
Windows). Se documenta como limitación del entorno de prueba, no del script.

Segundo intento, entregando un `CTRL_C_EVENT` real de Windows (vía `subprocess` +
`CREATE_NEW_PROCESS_GROUP`, el equivalente correcto a un Ctrl+C de consola en este SO): el proceso
sí se interrumpió, dejando **`dump_02.tmp`** (4200 bytes) en la carpeta — es decir, la interrupción
cayó después del `.rename()` (paso "preparando envio") pero antes del `.unlink()` (paso "borrando
rastros"). Confirma por código y por corrida real: `main()` no tiene `except KeyboardInterrupt`
(a diferencia de `agent/main.py:211-214`, que sí lo atrapa), así que un `KeyboardInterrupt` real se
propaga sin atrapar y deja el archivo en el estado en que estaba el ciclo al momento del corte —
`.dat` huérfano si cae antes del rename, `.tmp` huérfano si cae después. Es la misma clase de
artefacto que motivó la Parte 2.

**Resultado:** exit no determinístico según en qué paso cae el corte (no hay código de salida
"propio" para este camino — lo que se observe depende del entorno/señal usada). Artefacto dejado:
`dump_02.tmp`, limpiado. **Comportamiento conocido, no arreglado en esta sesión** — agregar manejo
de `KeyboardInterrupt` con cleanup sería una extensión razonable pero no crítica antes del 18/08
(el script es una herramienta de demo operada por el presentador, no un servicio desatendido; un
huérfano post-interrupción es visible y de bajo riesgo, se limpia a mano igual que se hizo acá).

### Caso 2 — `--pausa 0.1` contra el agente real en dry-run

**Comando:** agente (`python -m agent.main --dry-run-enforcement --log-file <log>`) arrancado
primero, esperado 2s para el snapshot inicial, luego `python scripts/demo_exfil.py --ciclos 1
--pausa 0.1` contra la misma carpeta. API de scoring deliberadamente **no** levantada — evita
escribir eventos de prueba en el Redis/Postgres reales antes de la demo; el agente igual loguea la
detección de cada señal aunque el `POST /eventos` falle (`handle_signal` construye y loguea el
intento antes de fallar la llamada).

**Resultado medido:** de los 4 tipos de señal esperados por ciclo (`file_created`, `file_written`,
`file_renamed`, `file_deleted`), llegaron **2**: `file_created` y `file_deleted`. `file_written`
(la segunda escritura, paso "comprimiendo") y `file_renamed` (paso "preparando envio") **nunca se
detectaron** — el archivo pasó por escribirse dos veces, renombrarse y borrarse sin que ninguna de
esas transiciones intermedias coincidiera con un snapshot del `FileSystemCollector`; desde su
diff, `dump_01.dat` simplemente apareció (creado) y más tarde desapareció (borrado), sin rastro del
paso intermedio por `.tmp`. Confirma empíricamente, y con más severidad que la advertencia teórica
de `agent/config.py:48-50` (que habla de "una operación" perdida): con `--pausa` muy por debajo de
`--poll-interval`, se puede perder **la mayoría** de las transiciones de un ciclo, no solo una.

**Caveat honesto:** esta medición está confundida por la latencia del propio intento de POST
fallido — con la API caída, cada `POST /eventos` tardó **~4-5s** en agotar sus reintentos
(`HTTPConnectionPool ... Max retries exceeded`) antes de que `handle_signal` retorne, y como el
bucle principal de `agent/main.py` procesa las señales de un `poll()` de forma serial y síncrona
antes de volver a sondear, ese tiempo se suma al bloqueo entre sondeos — muy por encima del
`--poll-interval` de 1.0s nominal. Es decir: lo medido no aísla limpiamente "pausa 0.1 vs.
poll-interval 1.0" — también refleja que una API lenta o caída agrava el problema más allá de lo
que el poll-interval solo predeciría. Ambos factores son reales y compuestos son peor que
cualquiera por separado; no se corrió con la API real arriba (Redis/Postgres en la nube) para
aislar la variable, decisión deliberada de esta sesión para no escribir ruido de prueba en datos
reales antes del 18/08.

**Resultado:** exit N/A (agente detenido manualmente); demo_exfil exit 0; ningún artefacto dejado
en `C:/PFI_DEMO/confidencial/` (el ciclo se completó igual, solo que el agente no vio todos sus
pasos). Log de la corrida conservado en el scratchpad de la sesión, no en el repo.

### Caso 3 — `--ciclos 200 --pausa 0.2`, estabilidad

**Comando:** `python scripts/demo_exfil.py --ciclos 200 --pausa 0.2`, sin agente, cortado a los
~100s (no hacía falta terminar: bastaba ver estabilidad).

**Resultado:** en 100s se completaron 30 ciclos — cadencia real de **~3.39s/ciclo**, no los
`4×0.2=0.8s` que sugeriría solo `--pausa`: `_lanzar_auxiliar()` hace un `subprocess.run()`
**bloqueante** de `VIDA_AUXILIAR_SEG=2.5s` dentro de cada ciclo (línea 51-52), y ese tiempo domina
por sobre las 4 pausas configurables. Comparando los primeros 5 deltas entre ciclos
(`[3.407, 3.39, 3.375, 3.406, 3.375]`) contra los últimos 5 (`[3.406, 3.391, 3.39, 3.391, 3.406]`):
**sin degradación medible** — la cadencia es estable dentro de milisegundos de variación normal del
SO, sin tendencia creciente. No hay evidencia de fuga de recursos ni degradación en esta ventana.

**Resultado:** exit N/A (cortado por timeout de la sesión de prueba, no del script); artefacto
dejado: `dump_30.tmp` (mismo mecanismo que el Caso 1 — el corte cayó a mitad de ciclo), limpiado.

### Caso 4 — `--carpeta` de solo lectura

**Comando:** carpeta temporal en el scratchpad de la sesión con ACE `deny(W,WD,AD)` para el
usuario actual vía `icacls`, luego `python scripts/demo_exfil.py --carpeta <carpeta> --ciclos 1
--pausa 0.1`.

**Resultado:** exit code **2**, mensaje `>> ACCESO DENEGADO: el agente restringio la carpeta` (el
`except PermissionError` alrededor de `ciclo_exfiltracion()` en `main()`, línea ~115-117, atrapa
correctamente el `PermissionError` que lanza `origen.write_text(...)` al no tener permiso de
escritura) — **sin traceback crudo**. Verificado tras remover la ACE de denegación: la carpeta
quedó vacía, sin archivo parcial. Carpeta temporal y ACE limpiadas al terminar.

### Caso 5 — Valores no numéricos

**Comandos:**
- `python scripts/demo_exfil.py --ciclos abc` → exit **2**, `error: argument --ciclos: invalid int
  value: 'abc'` (argparse nativo).
- `python scripts/demo_exfil.py --pausa abc` → exit **2**, `error: argument --pausa: invalid float
  value: 'abc'` (argparse nativo).

Ambos rechazados en el parseo (`type=int`/`type=float`), antes de que `build_parser()` custom o
cualquier acceso a filesystem entren en juego. Sin artefactos.

## Resumen de la sesión

**Tocado:**
- `C:/PFI_DEMO/confidencial/dump_01.dat` — borrado (huérfano de una corrida anterior al fix).
- Este documento (`docs/scripts/hallazgos_scripts_4.md`) y la fila correspondiente en
  `docs/README.md` §3.

**No tocado:**
- `scripts/demo_exfil.py` — el fix de la Parte 1 ya estaba aplicado antes de esta sesión; no hizo
  falta ninguna modificación de código.
- Manejo de `KeyboardInterrupt` en `demo_exfil.py` (Caso 1) — comportamiento conocido, documentado,
  no arreglado (ver justificación en esa sección).
- Redis/Postgres reales — deliberadamente no se levantó la API durante el Caso 2, para no escribir
  eventos de prueba en los datos reales antes del 18/08.

**Veredicto:** `demo_exfil.py` queda considerado **confiable para uso repetido sin supervisión
continua** antes de la demo del 18/08, con dos matices a tener en cuenta el día de la demo:

1. Si el presentador necesita cortar una corrida a mitad de camino (Ctrl+C real de consola, no
   `kill` remoto), puede quedar un archivo `dump_NN.dat`/`.tmp` huérfano en
   `C:/PFI_DEMO/confidencial/` — visualmente inofensivo, pero conviene revisar la carpeta antes de
   la siguiente corrida (mismo motivo que motivó la Parte 2: contamina el snapshot inicial del
   agente y le resta un tipo de señal al primer ciclo siguiente).
2. Si la API de scoring está lenta o caída durante una corrida con `--pausa` chica, la pérdida de
   señales de filesystem es mayor de lo que sugiere solo comparar `--pausa` contra
   `--poll-interval` — vale la pena confirmar que la API responde con latencia normal antes de una
   demo en vivo con pausas cortas.

Ningún caso de esta sesión quedó sin resolver de forma bloqueante para la entrega del 50%.
