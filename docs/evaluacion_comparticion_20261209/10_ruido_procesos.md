# 10. Ítem 9 (alternativa B): ruido de procesos del agente — preregistro y resultado

Preregistrado el 08/12/2026, antes de tocar `agent/`. El contrato JSON del evento no cambia: el agente manda **menos** eventos `app_enabled`/`app_disabled`, con la misma forma.

## Diagnóstico (medido antes de diseñar)

`scripts/evidencia/medir_ruido_procesos.py`: el `ProcessCollector` real (denylist y coalescencia por defecto), sin requests HTTP, sondeo de 1 s, clasificando cada señal por dueño, sesión de Windows y si algún ancestro es un shell o consola.

| condición | señales | de dónde |
|---|---|---|
| reposo, 180 s | **2** | `SearchProtocolHost`/`SearchFilterHost` (indexador) |
| actividad de consola, 150 s (`git`, `rg` y `python` efímero en bucle, 38 vueltas) | **323** (~2 por segundo) | 308 del **mismo usuario**, 310 en la **sesión interactiva**; 233 con un shell como ancestro (los cierres no se clasifican: el proceso ya no existe). `python.exe` 150, `bash.exe` 89, `sleep.exe` 74 |

Lectura: en reposo el ruido es despreciable. El ruido que llevó la demo del 07/12 a crítico sin VPN (`docs/implementacion_20261208/07_validacion.md`) es la actividad de consola del operador. Filtrar por dueño o por sesión **no** lo separa (es del mismo usuario y de la misma sesión; además ese filtro se descartó en septiembre porque tapaba señal legítima, `agent/config.py`). Lo que lo separa es el **ancestro shell**.

## Diseño

`ProcessCollector` agrega una tercera vía, junto a la denylist y la coalescencia de navegadores: un proceso **nuevo** cuyo ancestro (hasta 8 niveles) es un shell o consola (`DEFAULT_PROCESS_CONSOLE_PARENTS`: bash, sh, cmd, powershell, pwsh, Windows Terminal, OpenConsole, mintty) se **coalesce por nombre**, como los navegadores: un `app_enabled` cuando el nombre pasa de 0 a ≥ 1 procesos de consola y un `app_disabled` cuando vuelve a 0 durante 2 sondeos. El agente y sus ancestros no cuentan para el grupo (son anteriores al arranque y nunca se reportan): sin esto `python.exe` quedaría siempre activo y el auxiliar efímero de `demo_exfil.py` dejaría de aportar su par de eventos. Una consola abierta desde el escritorio (padre `explorer.exe`) **se sigue reportando** por PID; lo que se colapsa es lo que corre adentro. Opción `AGENT_COALESCER_CONSOLA` (`0` la apaga).

## Criterios (fijados antes de medir)

| # | criterio | umbral |
|---|---|---|
| P1 | misma actividad de consola (150 s) con el agente nuevo | señales ≤ 20 % de las del agente actual en la misma corrida |
| P2 | procesos sin ancestro shell | se emiten igual que hoy (tests) |
| P3a | `demo_exfil.py` real en el host, **sin VPN**, con actividad de consola en paralelo, agente **actual** | control: se espera que llegue a crítico (reproduce el problema) |
| P3b | ídem con el agente **nuevo** | **no llega a crítico** |
| P3c | `demo_exfil.py` con `--vpn RU --vpn-desde-ciclo 3` y ruido, agente nuevo | crítico y `terminar_y_denegar` ejecutado, como hoy |
| P4 | `scripts/ensayo_demo_pep.py` (guiones por defecto y largo sin VPN) | mismos niveles que en `07_validacion.md` |
| P5 | suite del agente | verde, líneas ≥ 85 % |

Decisión preregistrada: si P1–P5 pasan, la opción queda **encendida por defecto**. Si alguno falla, queda apagada y documentada.

## Resultado (08/12/2026)

| # | resultado | criterio | estado |
|---|---|---|---|
| P1 | 1.ª versión (histéresis de 2 sondeos): 98 de 317 señales (**31 %**); final: **17 de 319 (5,3 %)** en una corrida nueva | ≤ 20 % | **pasa tras dos ajustes declarados** (abajo) |
| P2 | procesos del escritorio, consolas abiertas desde `explorer.exe`, ancestro ilegible y cadenas de más de 8 niveles se siguen reportando por PID | igual que hoy | pasa (15 tests en `agent/tests/test_ruido_consola.py`) |
| P3a | control, agente sin coalescencia, sin VPN, con ruido: **crítico** por un `app_enabled` de ruido (score 93,97), `terminar_y_denegar` ejecutado; 8 eventos descartados por el tope de 180/min | reproduce el problema | sí |
| P3b | agente nuevo, sin VPN, con ruido: máximo **alto** (score final 79,8), 0 descartes, 24 eventos | no llega a crítico | **pasa** |
| P3c | agente nuevo, `--vpn RU --vpn-desde-ciclo 3`, con ruido: **crítico** (regla de ubicación, `isLocalIP=False`), proceso terminado y carpeta denegada; reversión OK (ACL sin denegaciones) | como hoy | **pasa** |
| P4 | `ensayo_demo_pep.py` por defecto: alto #15, crítico #41, 46 eventos, ciclo PDP→PEP cerrado | igual a `07_validacion.md` | pasa (el ensayo emite eventos guionados: el cambio no lo alcanza) |
| P5 | 221 passed; líneas **93,38 %** (`collectors.py` 99,5 %) | ≥ 85 % | pasa |

**Decisión preregistrada aplicada: coalescencia de consola encendida por defecto** (`AGENT_COALESCER_CONSOLA=0` la apaga).

### Ajustes posteriores al preregistro (declarados)

Los dos salieron de mirar por qué P1 fallaba, no de buscar un número. Cada uno se midió con una corrida **nueva**:

1. **Histéresis propia de los grupos de consola: 10 sondeos** (`CONSOLE_ZERO_POLLS`, ~10 s) en lugar de los 2 de los navegadores. En una consola las herramientas se alternan y cada nombre falta unos segundos entre vuelta y vuelta. Con 2 sondeos `python.exe` seguía emitiendo; con 10 pasó de 150 a 1. Costo: el `app_disabled` de un grupo de consola llega hasta ~10 s tarde.
2. **Herramientas de Git Bash/MSYS huérfanas**: el `fork`+`exec` de MSYS deja el `ppid` apuntando a un proceso intermedio que ya terminó (`sleep.exe` → `parent()` = `None`). Un proceso **sin padre vivo** cuyo ejecutable está en `...\usr\bin\` bajo una ruta con `git`, `msys` o `cygwin` se trata como de consola. Era el ruido de la validación del 07/12 (`grep`, `tail`). Un huérfano fuera de esas rutas se sigue reportando por PID.

### Límites

- Polling de 1 s: procesos de menos de 1 s siguen sin verse (con o sin este cambio).
- Un atacante que lanza su herramienta desde una consola deja **un** `app_enabled` por nombre en lugar de uno por proceso. Se pierde la cuenta de repeticiones, no el hecho. Las herramientas de exfiltración de `DEFAULT_APP_MARKERS` siguen con `AppAccessCollector`, por PID y sin coalescer, y el marcador del enforcement no cambia.
- Si hay otro `python.exe` de larga vida lanzado desde una consola (por ejemplo, la API local), el auxiliar efímero de `demo_exfil.py` queda dentro de ese grupo y no aporta su par. En P3b eso no impidió llegar a alto.
- No se probó en la EC2 (el agente no corre ahí) ni en la demo de Lucía en la nube; la demo de Lucía depende de la regla de ubicación y de eventos de archivo.

Evidencia: `reports/evaluacion_comparticion/ruido_procesos_*.json`, `reports/evaluacion_comparticion/ruido_p3/` (logs del agente y del escenario).
