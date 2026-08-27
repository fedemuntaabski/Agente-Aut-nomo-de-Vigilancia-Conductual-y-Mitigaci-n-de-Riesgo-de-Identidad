# Diagnóstico: entorno Python roto (Python global interviniendo en vez de `.venv`)

Fecha: 2026-08-27. Rama: `analysis/entorno-python` (desde `main`). Diagnóstico read-only —
ningún fix aplicado en esta sesión.

## Motivación

Varias sesiones anteriores, verificaciones que necesitaban correr código real (ej. medir cadencia
de polling levantando la API) quedaron bloqueadas porque terminaron ejecutándose contra el Python
global del sistema (`C:\Python312`) en vez de contra `.venv` de raíz, o porque `.venv` no tenía
todo lo necesario en ese momento. Este documento releva todos los entornos existentes, identifica
la causa raíz concreta, y deja una recomendación de fix mínimo — sin aplicarlo todavía.

## 1. Entornos encontrados

### `.venv` de raíz — sano, es el canónico

`pyvenv.cfg` confirma que fue construido desde `C:\Python312\python.exe` (Python 3.12.3).
Verificado corriendo directamente:

```
.venv\Scripts\python.exe -c "import numpy, tensorflow, psycopg2; print(numpy.__version__, tensorflow.__version__, psycopg2.__version__)"
→ numpy 1.26.4, tensorflow 2.16.1, psycopg2 2.9.9 (dt dec pq3 ext lo64)
```

Coincide exactamente con lo que el proyecto espera. No hay ningún otro venv en el repo —
`.venv-api` ya estaba descartado antes de este diagnóstico, y una búsqueda amplia de
`*.venv*`/`venv*` no encontró ningún otro candidato (ni en `api/`, `agent/`, `scripts/`, `ml_core/`).

### Python global `C:\Python312` — roto para este proyecto

```
numpy      → 2.2.6   (no 1.26.4)
tensorflow → import falla: AttributeError: np.complex_ was removed in the NumPy 2.0 release
             (tensorflow 2.16.1 es incompatible con numpy 2.x)
psycopg2   → ModuleNotFoundError: No module named 'psycopg2'
```

`where python` resuelve `C:\Python312\python.exe` primero, luego `E:\Python\python.exe`.
`where py` resuelve el py launcher (`C:\Windows\py.exe`), que sin `.python-version` ni flag
`-3.x` explícito termina apuntando también a una instalación global, no a `.venv`.

### PATH actual

`.venv\Scripts` **no está en PATH** fuera de un shell donde el venv fue activado manualmente.
En PATH (usuario+sistema, duplicado): `C:\Python312\Scripts`, `C:\Python312`, `E:\Python`,
`E:\Python\Scripts` — en ese orden. `C:\Python312` queda antes que `E:\Python`, así que cualquier
`python`/`py`/`pythonw` bare en un shell nuevo sin activar el venv cae en el Python312 roto.

### Configuración de proyecto / IDE

- **No existe `.vscode/`** en el repo — cero `settings.json`, cero
  `python.defaultInterpreterPath` configurado. La selección de intérprete en VS Code (terminal
  integrado, extensión Python, kernel de Jupyter para los notebooks `Fase1`-`Fase6`) queda
  completamente sin definir, a lo que VS Code auto-detecte.
- **No existe `.python-version`** en ningún punto del repo.
- No hay `requirements.txt`/`pyproject.toml` a nivel raíz. Las dependencias están repartidas en
  4 archivos (`agent/requirements.txt`, `api/requirements.txt`, `ml_core/requirements.txt`,
  `scripts/requirements.txt`); `numpy`/`tensorflow`/`psycopg2` aparecen en `api/`, `ml_core/` y
  `scripts/requirements.txt` (no en `agent/`). `.venv` de raíz claramente combina los cuatro, pero
  eso no está documentado explícitamente en ningún archivo — se infiere por las versiones
  instaladas.
- **`README.md:166-178`** documenta correctamente que en la práctica el repo usa un único `.venv`
  en la raíz para todo (`api/`, `agent/`, `scripts/`), con `.venv/Scripts/python.exe` (o
  `../.venv/Scripts/python.exe` desde subcarpetas). Menciona la alternativa de venvs separados por
  componente solo como opción, no como lo realmente usado. Esta guía es correcta — no es la fuente
  del problema.
- **CLAUDE.md**: no menciona venv/python/activación en ningún punto.

### Scripts de arranque

- **`scripts/install_agent_task.ps1:14-17`**:
  ```powershell
  $pythonw = (Get-Command pythonw.exe -ErrorAction SilentlyContinue).Source
  if (-not $pythonw) {
      throw "pythonw.exe no encontrado en PATH. Activar el venv del proyecto primero."
  }
  ```
  Resuelve `pythonw.exe` vía PATH (bare), no una ruta explícita a `.venv`. Si el venv no está
  activado en el shell donde se corre este script, y da la casualidad de que `pythonw.exe` sí
  existe en PATH (ej. Python312 lo tiene), usaría silenciosamente el `pythonw` global roto en vez
  de fallar con el mensaje de error esperado — el `throw` solo dispara si NO hay ningún
  `pythonw.exe` en PATH, no si hay uno equivocado.
- **`scripts/run_agent_task.cmd`** committeado en el repo es un artefacto **generado y stale**, de
  otra máquina: hardcodea `cd /d "C:\Users\User\OneDrive\Escritorio\PFI\Agente-...-1"` y
  `"C:\Users\User\AppData\Local\Programs\Python\Python311\pythonw.exe"` — ninguno de los dos
  coincide con esta máquina/repo ni con `.venv`. Se regenera cada vez que se corre
  `install_agent_task.ps1` (que lo sobreescribe), pero como está committeado confunde a quien lo
  lea como referencia de cómo se invoca el agente.

## 2. Causa raíz

Nada en el repo fuerza programáticamente el uso del intérprete de `.venv`. Todo el sistema
depende enteramente de que un humano recuerde activar el venv en cada shell nuevo antes de correr
cualquier cosa:

- No hay `.vscode/settings.json` con `python.defaultInterpreterPath` como fallback para VS
  Code/Jupyter/terminal integrado.
- El único script de arranque presente (`install_agent_task.ps1`) resuelve el intérprete vía PATH
  en vez de una ruta absoluta a `.venv\Scripts\`.
- `.venv\Scripts` nunca está en PATH salvo activación manual explícita, y `C:\Python312` (roto
  para este proyecto) queda antes en el orden de PATH que cualquier otra instalación.

En un flujo agéntico — sesiones, subagentes, o llamadas de shell que abren procesos nuevos sin
heredar necesariamente el estado de activación de una sesión anterior — esta dependencia de
"humano activa el venv a mano" falla silenciosamente: en vez de simplemente funcionar o fallar
ruidosamente, cae en un Python global sutilmente incompatible (numpy 2.x rompe el import de
tensorflow; psycopg2 ni está instalado), produciendo errores confusos o comportamiento incorrecto
en vez de un error claro de "entorno equivocado".

## 3. Recomendación — fix mínimo y definitivo (no aplicado en esta sesión)

1. **Agregar `.vscode/settings.json`** con
   `"python.defaultInterpreterPath": "${workspaceFolder}/.venv/Scripts/python.exe"`. Resuelve la
   selección de intérprete para VS Code, su terminal integrado, y el kernel de Jupyter usado por
   los notebooks `Fase1`-`Fase6`, sin depender de que alguien active el venv a mano.
2. **Invocar `.venv\Scripts\python.exe`/`pythonw.exe` con ruta explícita** en cualquier
   script/comando de tooling — puntualmente `scripts/install_agent_task.ps1:14`, reemplazando el
   `Get-Command pythonw.exe` bare por una ruta relativa al repo
   (`Join-Path $repoRoot ".venv\Scripts\pythonw.exe"`), y en cualquier invocación desde una sesión
   automatizada/agente (uvicorn, pytest, scripts de `scripts/`) usar la ruta absoluta al intérprete
   de `.venv` en vez de confiar en que el shell ya tiene el venv activado.
3. **Limpiar `scripts/run_agent_task.cmd`** del control de versiones (o agregarlo a
   `.gitignore`) — es un artefacto generado por `install_agent_task.ps1`, no debería vivir
   committeado con rutas hardcodeadas de otra máquina.

Ninguno de estos tres puntos se aplicó en esta sesión — quedan como recomendación escrita,
pendientes de decisión y ejecución explícita del autor.

## 4. Conclusión — dependencia del script de gap 5.A respecto a este entorno

El script `replay_gap_5a.py` (rama `analysis/gap-5a-dia-intermedio`, medición de qué fracción de
los disparos de `regla_piso` en camino combinado corresponde a "evento intermedio tapado" vs.
"último evento del día") **no está commiteado como archivo en el repo** — solo existe reproducido
como Apéndice ("Apéndice — script de replay") dentro de
`docs/general/gap_5a_dia_intermedio_20260826.md` en esa rama; el propio documento aclara que vive
en el scratch de esa sesión, no en el repo.

El script importa y llama directamente los internals reales de scoring:

```python
from app.scoring.artifacts import _build_artifacts
from app.scoring.isoforest_service import score_isoforest, update_daily_aggregate
from app.scoring.lstm_service import compute_lstm_user_risk, update_lstm_buffer
from app.scoring.features import compute_lstm_event_features, parse_event_time
from app.scoring.coverage import COBERTURA_COMPLETA, determine_coverage
from app.scoring.redis_state import IsoDayState, LstmState
```

Re-simula el scoring híbrido evento por evento sobre ~8.49M eventos crudos leídos de
`data/processed/clean_valid_*.parquet`, invocando `score_isoforest`/`compute_lstm_user_risk` por
cada evento — esto carga y ejecuta TensorFlow (autoencoder LSTM) y scikit-learn (IsolationForest)
vía `artifacts._build_artifacts()`. No lee `historial_scores`/`eventos_crudos` de Postgres en
ningún momento; `IsoDayState`/`LstmState` se usan como objetos Python en memoria, no como
conexión viva a Redis — no necesita API ni Redis corriendo, pero sí necesita el entorno con
TensorFlow/sklearn/numpy/pandas y los artefactos de `models/score_hibrido/` en disco.

**Conclusión: el script de gap 5.A depende por completo del mismo entorno roto descripto arriba**
— no es una alternativa liviana que corra solo con pandas/psycopg2, y no puede ejecutarse contra
el Python global actual (fallaría al importar tensorflow por la incompatibilidad de numpy). Nota
adicional: la corrida nunca terminó — se interrumpió por lentitud (inferencia LSTM sin batchear,
estimado 30-90+ minutos), así que tampoco hay un resultado A/B final producido por este script
todavía, independientemente del tema de entorno.
