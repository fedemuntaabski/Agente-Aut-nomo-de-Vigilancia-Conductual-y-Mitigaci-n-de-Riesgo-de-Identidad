# Hallazgos y changelog de sesión — scripts/ y flujo de pruebas, serie 3

Sesión de trabajo (2026-08-06), previa a la entrega del 50% (18/08). Revisión de dos herramientas
de prueba/demo para dejarlas confiables antes de la entrega: `scripts/demo_exfil.py` y
`scripts/run_regression_test.py`. Cambios reales de código (no read-only), verificados
empíricamente contra el entorno actual, no solo por lectura.

## 1. `scripts/demo_exfil.py` — ¿está bien hecho? ¿forma más eficiente de correrlo?

Archivo leído completo (107 líneas antes del cambio). Args revisados uno por uno contra el código:

| Flag | Hace lo que dice | Nota |
|---|---|---|
| `--carpeta` | Sí | valida `is_dir()` antes de arrancar, sin efectos secundarios raros |
| `--ciclos` | Sí | controla directamente el `range(1, ciclos+1)` |
| `--pausa` | Sí | usado en los 4 `time.sleep()` por ciclo |
| `--vpn` | Sí | escribe `country_override.txt` / `islocalip_override.txt` bajo `DEMO_ROOT` |
| `--vpn-desde-ciclo` | Parcialmente — ver discrepancia abajo | |

### ⚠ DISCREPANCIA (ya conocida, no nueva) — help text de `--vpn-desde-ciclo`

El help decía "ciclo a partir del cual se activa" (sugiere activación progresiva/rango), pero el
código usa igualdad exacta: `if args.vpn and indice == args.vpn_desde_ciclo` (línea 91). Ya estaba
documentado en `docs/scripts/arquitectura_scripts.md:487-488`. En la práctica el comportamiento es
equivalente a "a partir de" porque el override, una vez escrito, no se revierte solo — permanece
activo en todos los ciclos siguientes. No es un bug de comportamiento, solo de redacción.

**Fix aplicado** (trivial, sin riesgo, sin tocar lógica): reescrito el string de `help=` en
`build_parser()` para reflejar el comportamiento real ("ciclo en el que se activa el país simulado
(match exacto; una vez activado permanece así)").

### Actividad generada — suficiente y realista

Cada ciclo genera, en orden: crear archivo → modificar (overwrite) → spawnear proceso auxiliar
efímero (`_lanzar_auxiliar`, aporta `app_enabled`/`app_disabled`) → renombrar `.dat`→`.tmp` →
borrar. Cuatro tipos de señal de filesystem + un par de señales de proceso por ciclo — suficiente
diversidad para el agregado diario del scoring. Ningún ciclo/pausa desperdicia tiempo sin aportar
señal nueva.

Las pausas SÍ importan y están correctamente dimensionadas: `agent/config.py:48-50` documenta
explícitamente que `DEFAULT_POLL_INTERVAL_SEC = 1.0` debe quedar por debajo de `--pausa` (default
1.5) para que el polling del agente no se pierda una operación que se deshace dentro del mismo
ciclo.

### Modo rápido recomendado para iteración de desarrollo

Objetivo: verificar rápido que el flujo agente↔API↔frontend funciona, **no** reproducir niveles
alto/crítico (para eso ya existe el escenario largo: `--ciclos 14 --pausa 1.2 --vpn RU
--vpn-desde-ciclo 7`).

```
python scripts/demo_exfil.py --ciclos 1 --pausa 1.2
```

Un solo ciclo ya genera create/modify/rename/delete de filesystem + un par de eventos de proceso —
señal suficiente para el smoke test, en ~5 segundos de wall time. `--pausa 1.2` mantiene el margen
sobre `DEFAULT_POLL_INTERVAL_SEC=1.0` documentado en `agent/config.py`.

**Fix aplicado**: agregado como nota en el docstring del propio script (bloque `Uso:`), sin tocar
los valores default.

### Nota de comportamiento (no bug, agregada al docstring)

Los archivos de override de VPN no se revierten solos al terminar el script — quedan activos hasta
un `python -m agent.main --revert`. Se documentó para que corridas repetidas en modo rápido (sin
`--vpn`) no hereden sin querer un override activo de una corrida `--vpn` anterior.

### Conclusión

No se encontró ningún bug real de comportamiento en este script — solo una imprecisión de texto de
ayuda (ya conocida) y una oportunidad de documentar un modo de uso más eficiente para desarrollo.

## 2. Diagnóstico de `scripts/run_regression_test.py` — por qué "parece colgarse"

Archivo leído completo (226 líneas antes del cambio). Diagnóstico contra código + entorno real de
esta máquina, no solo por lectura — con corridas empíricas acotadas (sin esperar los ~17 minutos de
un replay completo).

### 2.1 No le falta log de progreso — ya existe

Contrario a la premisa inicial: el script ya imprime progreso cada `PROGRESS_EVERY = 500` eventos
(líneas ~77-80 y ~110-116 del código antes del cambio), con `elapsed`/`ms por evento` y
`flush=True`, más líneas `[OK]`/`[MISMATCH]`/`[WARMUP]`/`[FALTA]` por cada fecha comparada. No se
tocó nada acá — la instrumentación ya cumple lo que se pedía agregar.

### 2.2 `ejemplos_decaimiento.csv` — presente hoy, pero frágil en clones nuevos

`reports/score_hibrido/ejemplos_decaimiento.csv` **existe** en este checkout (confirmado, mtime de
hoy) — no es la causa del problema en esta máquina. Sigue gitignorado (`reports/` completo,
`.gitignore:64`), así que en un clon nuevo que no haya corrido antes
`scripts/export_train_references.py` y `scripts/extract_user_events.py` (ya lo pide el propio
docstring del script) el script fallaría temprano con `FileNotFoundError` al llamar
`pd.read_csv(DECAIMIENTO_CSV)` como primera línea de `main()` — antes de cualquier output útil.
Esto ya estaba documentado en el script; no se agregó nada nuevo acá.

### 2.3 ⚠ Causa real más probable, confirmada empíricamente

El `.env` de la raíz tiene `SCORING_API_KEY` y `SCORING_ADMIN_KEY` seteadas con valores no vacíos.
`api/app/scoring/main.py:17` llama `load_dotenv()` al importar, y el script importa
`from app.scoring.main import app` — heredando esas keys en el proceso. El `TestClient` nunca manda
header `X-API-Key`.

**Confirmado con dos corridas reales:**

- Con las keys del `.env` tal como están: primer `POST /eventos` devuelve `403 Forbidden`,
  `resp.raise_for_status()` lanza `httpx.HTTPStatusError` de inmediato — el script corta con
  traceback en el primer evento del primer uid, antes de cualquier log de progreso (que recién
  imprime en el evento 500).
- Con `SCORING_API_KEY=` y `SCORING_ADMIN_KEY=` vacías solo en esa terminal (sin tocar el `.env`):
  la API loguea `WARNING - Sin SCORING_API_KEY ni SCORING_ADMIN_KEY: la API corre SIN autenticacion`
  (comportamiento fail-open documentado en `CLAUDE.md`), los `POST /eventos` devuelven `200 OK`, y
  el script avanza normalmente.

**No es un cuelgue** — es un fallo temprano e inmediato, pero sin ninguna pista en el propio mensaje
de error de que la causa son las API keys. Fácil de leer como "roto" sin este diagnóstico.

**Fix aplicado** (solo comentario, sin tocar lógica): agregada una nota al docstring del módulo
explicando que hay que correr con `SCORING_API_KEY`/`SCORING_ADMIN_KEY` vacías en el entorno de la
terminal (aunque el `.env` de la raíz tenga valores reales, porque `load_dotenv()` no pisa una env
var ya seteada), con el comando de ejemplo.

### 2.4 Velocidad

La corrida completa de convergencia de historial (~59k eventos, ~17 min estimado en sesión
anterior) es lenta por diseño — son round-trips reales contra Redis/Postgres. Ya es visible vía el
progreso existente (§2.1) — no requiere ningún cambio de código.

### Conclusión

El diagnóstico de "se cuelga" fue **descartado**: el script no cuelga, ya tiene progreso visible, y
la causa real y confirmada del "no funciona" es el 403 por las API keys reales del `.env`, ahora
documentado en el propio script.

## Resumen de la sesión

**Tocado:**
- `scripts/demo_exfil.py` — help text de `--vpn-desde-ciclo` corregido; nota de modo rápido y nota
  de comportamiento de VPN override agregadas al docstring
- `scripts/run_regression_test.py` — nota sobre `SCORING_API_KEY`/`SCORING_ADMIN_KEY` vacías
  agregada al docstring

**No tocado:**
- Lógica de `ciclo_exfiltracion`, `_lanzar_auxiliar`, valores default de `demo_exfil.py`
- Lógica de comparación/tolerancia de `run_regression_test.py`, ni el sistema de progreso existente
  (ya cumplía lo pedido)

**Verificado empíricamente** (no solo por lectura): 403 con keys reales, 200 OK con keys vacías —
ambos confirmados con corridas reales acotadas, sin esperar los 17 minutos completos.
