# Fix entorno Python + script gap 5.A listo para correr — sesión de implementación

Fecha: 2026-08-27. Rama `fix/entorno-python`, creada desde `analysis/entorno-python` (no desde
`main` — ver nota de branch abajo). Nada de esto está commiteado todavía; pendiente de
confirmación explícita del autor.

## Nota de branch (hallazgo no previsto)

El pedido original era ramificar desde `main`. Al hacerlo, `main` resultó ser un commit inicial
casi vacío (`abb678e`, 2 archivos trackeados: `.gitignore` y `LICENSE`) — todo el proyecto real
(435 archivos: `CLAUDE.md`, `agent/`, `api/`, `scripts/`, etc.) vive en `analysis/entorno-python`
y otras ramas `analysis/*`/`feature/*`/`fix/*`, nunca mergeadas a `main`. Confirmado con el autor
en la sesión: se ramificó `fix/entorno-python` desde `analysis/entorno-python` en su lugar. No se
perdió ni se tocó nada — el `checkout` a `main` no borró contenido, solo lo dejó como untracked
temporalmente (recuperado al volver a `analysis/entorno-python`). Vale la pena que el autor decida
en algún momento si `main` debe recibir un merge real; queda fuera del alcance de esta tarea.

## Parte 1 — Fix de entorno

### Cambios aplicados

1. **`.vscode/settings.json`** (nuevo) con `python.defaultInterpreterPath` apuntando a
   `.venv/Scripts/python.exe`.
2. **`scripts/install_agent_task.ps1:14-17`**: `Get-Command pythonw.exe` (PATH bare) reemplazado
   por `Join-Path $repoRoot ".venv\Scripts\pythonw.exe"` + `Test-Path`, con el mismo `throw` si
   falta.
3. **`scripts/run_agent_task.cmd`**: sacado de git (`git rm --cached`) y agregado a `.gitignore`.

### Hallazgo adicional durante la validación (no estaba en el diagnóstico original)

`.gitignore:101` tenía `.vscode/` completo ignorado desde antes de esta sesión — el
`.vscode/settings.json` nuevo del punto 1 **nunca se hubiera commiteado** tal cual estaba. Se
corrigió a:
```
.vscode/*
!.vscode/settings.json
```
(ignora el resto de `.vscode/` — workspace files, launch.json personal, etc. — pero trackea
`settings.json`). Sin este ajuste, el punto 1 del fix habría quedado sin efecto en cualquier clon
nuevo del repo.

### Resultado real de la validación (verificado, no asumido)

- **`python -c "import numpy, tensorflow, psycopg2"` (bare, shell nuevo de PowerShell, sin activar
  nada)**: sigue fallando exactamente como antes —
  `AttributeError: np.complex_ was removed in the NumPy 2.0 release` contra `C:\Python312`. Es el
  resultado esperado: este fix no toca el PATH del sistema, y no debe hacerlo.
- **`.venv\Scripts\python.exe` explícito**: `numpy 1.26.4, tensorflow 2.16.1, psycopg2 2.9.9` —
  sigue sano, sin regresiones.
- **`.vscode/settings.json`**: JSON válido, verificado por parseo (`json.load`). **No se verificó
  visualmente en la UI de VS Code** (esta sesión no tiene forma de abrir/inspeccionar la ventana
  de VS Code) — la verificación quedó acotada a "el archivo es correcto y VS Code lo va a leer
  según su comportamiento documentado de `python.defaultInterpreterPath`", no a un screenshot real
  del selector de intérprete. Recomendado: el autor confirma una vez abriendo el repo.
- **`install_agent_task.ps1`**: no se ejecutó de punta a punta (registrar una Tarea Programada de
  Windows es una acción con efecto en el sistema, fuera de lo que corresponde probar en esta
  sesión). Se verificó la lógica de `Test-Path` por separado contra la ruta real de `.venv` (existe
  → `True`) y contra una ruta inventada (no existe → `False`, mensaje de `throw` coherente:
  `pythonw.exe no encontrado en <ruta>. Crear/reparar el venv del proyecto primero.`).

## Parte 2 — Script de replay gap 5.A

### Archivo nuevo

`scripts/analysis/gap_5a_replay.py`, extraído del Apéndice de
`docs/general/gap_5a_dia_intermedio_20260826.md`. Cambios respecto al original de scratch:

- `REPO_ROOT` relativo (`Path(__file__).resolve().parents[2]`) en vez de absoluto hardcodeado.
- **Batching de la inferencia LSTM** (única optimización aplicada de las 3 sugeridas — ver
  sección siguiente sobre las otras dos).
- Flags `--uids` (lista explícita) y `--limit-uids` (primeros N alfabéticos) para correr sobre una
  muestra.
- Flag `--verify-parity`: corre también el camino secuencial original (sin batchear, llamando
  `lstm_service.update_lstm_buffer` tal cual) sobre la misma muestra y compara resultado a
  resultado.
- Supresión del `UserWarning` de sklearn (`X does not have valid feature names...`) que
  `score_isoforest` dispara en cada evento — solo en este script, no en
  `api/app/scoring/isoforest_service.py`. Sin esto, la salida de consola se ahoga en gigabytes de
  texto duplicado (medido: 2 uids/~50k eventos generaron un log de 7.8MB solo de warnings).

`api/app/scoring/lstm_service.py` **no se tocó** — el batching vive enteramente en el script
nuevo, reusando `compute_lstm_user_risk()` de producción sin reimplementar su fórmula (ver
docstring del script para el diseño de las 2 pasadas).

### Validación de correctitud — paridad exacta confirmada

Corrida sobre 3 uids (8.599 eventos, 170 chunks LSTM) con `--verify-parity`:

```
diferencia maxima en blend (float): 0.00e+00
is_anomaly_iso distintos: 0
is_anomaly_lstm_user distintos: 0
coverage distinto: 0
```

El batching produce resultados **bit-idénticos** al camino secuencial original. (Nota: la primera
corrida de este chequeo, sobre 1 uid, reportó 49 discrepancias en los booleanos con blend igual —
era un falso positivo del propio script de verificación: `pandas` compara `NaN != NaN` como
`True`, y 49 = eventos antes de completarse el primer chunk de 50, todos con flags en `None` en
ambos lados. Corregido en `verificar_paridad()` tratando `None`/`None` como coincidencia antes de
volver a correr — la corrida de 8.599 eventos ya usa la versión corregida.)

### Tiempos medidos y extrapolación a la corrida completa

Dos muestras independientes, mismo orden de magnitud:

| Muestra | Eventos | Pasada 1 (ISO sin batchear + bookkeeping) | Chunks LSTM | Inferencia LSTM batcheada |
|---|---|---|---|---|
| 3 uids | 8.599 | 79.8s (9.28 ms/evento) | 170 | 1.0s |
| 10 uids | 26.413 | 227.1s (8.60 ms/evento) | 523 | 1.9s |

Tasa combinada (35.012 eventos, 306.9s): **8.77 ms/evento** para la Pasada 1 (ISO), **239
chunks/s** para la inferencia LSTM batcheada.

Extrapolación lineal a los **8.494.589 eventos / 169.737 chunks** del dataset completo:

- **Pasada 1 (ISO, sin batchear — fuera del alcance de esta tarea): ≈ 20,7 horas.**
- Inferencia LSTM batcheada: ≈ 11,8 minutos.
- Pasada 2 (ensamblado, sin modelo): ≈ 2 minutos.
- **Total estimado con el batching aplicado: ≈ 20,9 horas** (rango aproximado 18-25h dado que la
  extrapolación es lineal desde una muestra de 35.012 eventos — 0,4% del total — y la distribución
  de eventos por uid está muy sesgada: mediana ~1.084 eventos, un uid llega a 494.260).

**Hallazgo importante, distinto de lo esperado por la sesión previa**: el documento de
`analysis/gap-5a-dia-intermedio` estimaba el costo total original (sin ningún batching) en
"30-90+ minutos", basado en observación parcial de una corrida interrumpida — nunca llegó a medir
el costo de la Pasada ISO por separado. La medición limpia de esta sesión (sin el ruido de
warnings de sklearn que probablemente dominaba esa observación parcial) muestra que:

- El costo real total *sin ningún batching* habría sido **~25,8 horas** (20,7h de ISO + ~5,1h de
  LSTM sin batchear, extrapolado de la comparación secuencial vs. batcheada de la muestra de 3
  uids), no 30-90 minutos.
- El batching de LSTM aplicado en esta sesión **sí cumple su objetivo** — reduce esa porción de
  ~5,1h a ~12 minutos, un ~25x de mejora, verificado con paridad exacta — pero el cuello de botella
  real y dominante del script completo es el **scoring ISO sin batchear**, que esta tarea
  explícitamente dejó fuera de alcance (`sin cambiar la lógica de scoring en sí, solo LSTM`).

### Corrida completa: NO lanzada en esta sesión (según lo pedido)

## Aprobación necesaria antes de lanzar la corrida completa

1. **Tiempo real esperado: ~21 horas, no minutos.** Con el batching de LSTM aplicado, la corrida
   completa sigue siendo un proceso de un día completo, dominado por IsolationForest sin batchear.
   Esto cambia la naturaleza de la decisión: no es "dejarlo corriendo un rato en esta sesión", es
   un proceso de fondo de larga duración (overnight o más) en una máquina que se pueda dejar
   prendida y sin interrupciones.
2. **Alternativa a considerar antes de lanzar**: aplicar también la 3ª optimización sugerida en
   `gap_5a_dia_intermedio_20260826.md` ("vectorizar el lado ISO... manteniendo el resultado
   idéntico a `update_daily_aggregate`") reduciría significativamente esas ~20,7 horas — pero esa
   optimización **no se pidió ni se aplicó en esta tarea**, y tocaría un camino de código distinto
   (`isoforest_service.py`/`update_daily_aggregate`, con más superficie de riesgo de romper
   paridad). Requiere decisión explícita del autor sobre si vale la pena antes de invertir ~21h de
   cómputo, o si se lanza tal cual.
3. **El script es de solo lectura sobre los artefactos existentes** (`scripts/models/*.joblib`,
   `*.keras`, `data/feature/*.pkl`) — no reentrena ni sobreescribe nada de eso, solo produce 3
   parquets nuevos en `scripts/analysis/` (gitignorados). Confirmado por lectura del código: nunca
   llama a ningún método de escritura/fit sobre los artefactos, solo `.transform()`/`.predict()`/
   `.decision_function()`.
4. **Nada de esto está commiteado** — Parte 1, Parte 2, ni este documento. Pendiente de
   confirmación explícita del autor antes de cualquier `git add`/`git commit`.
