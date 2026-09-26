# Auditoría de mecanismos de ignore de git

Rama `analysis/preguntas-migracion-aws`, git 2.46.0.windows.1, `core.autocrlf=true`. Solo lectura. Toda afirmación viene de `git check-ignore -v`, `git ls-files` o lectura directa; lo demás dice "No verificado". No se escribió ningún valor de secreto.

Baseline `git status --porcelain` al inicio: ` M .gitignore` y `?? docs/audit-github-actions.md` (ya existían, no son míos). Ver cierre al final.

## 1. Inventario de fuentes

| Fuente | Líneas | Reglas efectivas | Último commit que la tocó | Trackeado |
|---|---|---|---|---|
| `.gitignore` (raíz) | 161 | 123 | e87b532 (2026-08-28); working tree tiene diff sin commitear (+11 líneas: Terraform y `*.pem`) | sí |
| `frontend/.gitignore` | 25 | 21 | e192316 (2026-07-17) | sí |
| `infra/.gitignore` | 18 | 9 | 34acc33 (2026-09-10) | sí |
| `.pytest_cache/.gitignore` | 2 | — | sin commits | no (lo genera pytest, se autoignora) |
| `api/.pytest_cache/.gitignore` | 2 | — | sin commits | no (ídem) |
| `.git/info/exclude` | 17 | 11 (todas `**/.claude/...` de runtime de Claude Code) | n/a | n/a |
| excludesfile global | `git config --get core.excludesFile` no devuelve nada (rc=1) | — | — | — |
| `.gitattributes` | no existe (ni en disco ni en `git ls-files`) | — | — | — |

No hay otros `.gitignore` en el árbol (búsqueda con `find` excluyendo node_modules/.venv/.git). No hay ninguno en `api/`, `agent/`, `scripts/`, `.claude/`.

Los tres `.gitignore` trackeados tienen finales de línea CRLF. Git los interpreta bien (ver 4.5 por una rareza puntual).

## 2. Análisis por archivo

| Archivo | Cubre | Reglas | Redundantes con raíz | Muertas | Preventivas | Veredicto |
|---|---|---|---|---|---|---|
| `.gitignore` raíz | entornos, dependencias, build, datos, artefactos de modelo, secretos, logs, testing, IDE/SO, temp, Jupyter, Terraform, claves | 123 | 0 (es la base) | ver 3.2 | ver 3.2 | CORREGIR: faltan `.env.staging`/`.env.production`; CRLF en línea en blanco; ver 4 y 7 |
| `frontend/.gitignore` | logs, node_modules, dist, `*.local`, `.env`, editor | 21 | 4 exactas: `*.log`, `.DS_Store`, `.env`, `.vscode/*` (más `node_modules`, `.idea` cubiertas por variantes con `/` en raíz) | 0 con evidencia de disco, ver 3.2 | `*.suo`, `*.ntvs*`, `*.njsproj`, `*.sln`, `*.sw?` (plantilla Vite) | MANTENER: es el `.gitignore` estándar de Vite y aporta `!.vscode/extensions.json`, `dist-ssr`, `*.local`, `pnpm-debug.log*` que la raíz no tiene. Podría FUSIONAR, pero no hay ganancia real |
| `infra/.gitignore` | Terraform (state, tfvars, plan, crash logs) | 9 | 6 exactas con lo que hoy tiene la raíz sin commitear: `*.tfplan`, `*.tfstate`, `*.tfstate.*`, `*.tfvars`, `*.tfvars.json`, `.terraform/` | 0 | `*.tfstate*`, `*.tfvars*`, `.terraform/`, `*.tfplan`, `crash.log`, `crash.*.log` (no hay ninguno en disco) | MANTENER: aporta `!*.tfvars.example` y `crash*.log`, que la raíz no tiene; verificado que `infra/terraform.tfvars.example` queda no ignorado. Las reglas duplicadas de la raíz son las redundantes, no éstas |
| `.git/info/exclude` | runtime de Claude Code | 11 | 0 | n/a | todas son locales por diseño | MANTENER (no es parte del repo) |

Un detalle sobre la redundancia raíz↔infra: la raíz en HEAD no tiene reglas Terraform ni `*.pem`; solo las tiene el working tree sin commitear. Con la raíz sin commitear, `infra/.gitignore` y la raíz se pisan en 6 reglas.

## 3. Atribución real de reglas

Comando: `git ls-files -o -i --exclude-standard --directory` (156 entradas) → `git check-ignore -v --stdin` (156 atribuciones). Las entradas son archivos o directorios completos ignorados, no archivos individuales dentro de node_modules/.venv.

### 3.1 Regla → cantidad de paths ignorados en disco

| Regla (archivo:línea) | Paths | Qué son |
|---|---|---|
| `.gitignore:53 *.parquet` | 107 | `data/processed/*.parquet` (105), `scripts/analysis/replay_*.parquet` (3 según lista) y similares |
| `.gitignore:151 scripts/generar_word_*.py` | 12 | scripts generadores de .docx |
| `.gitignore:14 __pycache__/` | 7 | agent, agent/tests, api/app, api/app/scoring, api/tests, iam_mock, scripts |
| `.gitignore:66 scripts/models/**` | 6 | `isolation_forest.joblib`, `lstm_autoencoder.keras`, `lstm_split_users.pkl`, `lstm_threshold.pkl`, 2 parquet de resultados |
| `.gitignore:50 *.pkl` | 6 | `data/feature/*.pkl` (4) y `models/score_hibrido/*.pkl` (2) |
| `.gitignore:160` (línea en blanco) | 3 | `data/feature/`, `data/processed/`, `scripts/models/`, rareza, ver 4.5 |
| `.gitignore:88 .pytest_cache/` | 2 | raíz y `api/` |
| `.gitignore:72 .env` | 2 | `.env`, `api/.env` |
| `.gitignore:67 reports/` | 2 | `reports/`, `ml_core/reports/` |
| `.gitignore:59 data/**/*.json` | 2 | `data/clue.json`, `data/clue_combinado.json` |
| `frontend/.gitignore:14 .env` | 1 | `frontend/.env` |
| `frontend/.gitignore:11 dist` | 1 | `frontend/dist/` |
| `frontend/.gitignore:10 node_modules` | 1 | `frontend/node_modules/` |
| `.gitignore:9 *.venv` | 1 | `.venv/` |
| `.gitignore:6 scripts/run_agent_task.cmd` | 1 | wrapper generado por `install_agent_task.ps1` |
| `.gitignore:54 *.npy` | 1 | `data/feature/lstm_sequences.npy` |
| `.gitignore:39 data/processed/*` | 1 | el directorio `data/processed/` |

Nota de método: `check-ignore -v` devuelve solo la última regla que matchea, así que una regla que otra regla más tardía tapa aparece con cero, aunque también matchee. Ejemplo: `.venv/` (línea 3) queda atribuido a `*.venv` (línea 9).

Tamaños ignorados relevantes (`du -sk`): `data/feature` 531 769 KB, `scripts/models` 3 193 KB, `models/` 389 KB.

### 3.2 Reglas con cero matches en disco

No pude hacer la prueba regla por regla contra todo el disco: el intento con `git ls-files -o -i -x <regla>` recorre node_modules, `.venv` y ~520 MB de datos y agotó los 120 s; lo cancelé. Clasificación por naturaleza de la regla, sobre lo que sí verifiqué (atribución de 3.1 y los paths hipotéticos de 5.3):

- **Preventivas** (protegen de errores futuros, no proponer borrarlas): Terraform (`*.tfstate`, `*.tfstate.*`, `*.tfvars`, `*.tfvars.json`, `.terraform/`, `*.tfplan`), `*.pem`, `*.key`, `*.bin`, `secrets/`, `api/security/keys/*`, `.env.local`, `.env.*.local`, `.env.prod`, `.env.*.prod`, `config.local.py`, `*.db`/`*.sqlite*`, `*.joblib`/`*.h5`/`*.keras` sueltos, `*.log`, `logs/`, `.DS_Store`, `Thumbs.db`, `.idea/`, `*.swp`, `.coverage`, `htmlcov/` y demás de testing, `.ruff_cache/`, `.ipynb_checkpoints`, etc.
- **Candidatas a muertas con evidencia de intención pero sin match**: `data/build_notebook.py` y `data/_cells/` (Jupyter), `.next/` (el proyecto es Vite, no Next), `downloads/`, `eggs/`, `parts/`, `sdist/`, `var/`, `wheels/`, `__pypackages__/`, `.installed.cfg`, `MANIFEST`, `.Python`, `*.so`, `*$py.class`, `vscode-settings.json`, `.cursorignore`, `.cursorindexingignore`, `.project`, `.pydevproject`, `.settings/`, `*.sublime-*`, `*.iml`, `Desktop.ini`, `$RECYCLE.BIN/`, `.AppleDouble`, `.LSOverride`, `._*`, `.Spotlight-V100`, `.Trashes`. Son plantillas genéricas de Python/macOS/Windows. Ruido, no daño. No verificado disco por disco.
- **Reglas del agente sin match hoy**: `suspended_procesos.json`, `event_buffer.jsonl`. El CLAUDE.md dice que viven en `DEMO_ROOT`, fuera del repo por defecto, así que son preventivas.
- **Con match confirmado y regla propia de datos**: `data/**/*.csv` (matchea `data/user_profile_entropy.csv`, ver 4.1).

## 4. Reglas que no funcionan

### 4.1 Trackeados que matchean una regla de ignore

`git ls-files -ci --exclude-standard` devuelve un solo archivo:

| Archivo | Tamaño | Regla | ¿Problema? |
|---|---|---|---|
| `data/user_profile_entropy.csv` | 54 KB | `.gitignore:60 data/**/*.csv` | Bajo. Está versionado desde antes de la regla; no es artefacto pesado. Decisión: pregunta 1 de la sección 8 |

`git ls-files | grep` de artefactos (`__pycache__`, `.pyc`, `.pkl`, `.parquet`, `.h5`, `.keras`, `.npy`, `.pem`, `.tfstate`, `dist/`, `node_modules/`, `.venv`, `.log`) no devuelve ninguno. Los únicos `.env*` trackeados son los tres `.env.example`.

Trackeados > 1 MB: ninguno (544 archivos trackeados en total).

### 4.2 Negaciones

- `!models/score_hibrido/config_score_hibrido.json` (línea 63): funciona. `check-ignore` con `--no-index` lo atribuye a esa negación, o sea no ignorado. Funciona porque la regla previa es `models/**/*.json` sobre archivos, no sobre el directorio `models/`.
- `!.vscode/settings.json` (línea 102): funciona, tras `.vscode/*` (contenido, no el directorio). `.vscode/settings.json` está trackeado.
- `!.vscode/extensions.json` en `frontend/.gitignore` (línea 18): funciona (`frontend/.vscode/extensions.json` atribuido a esa negación). No hay archivo en `frontend/.vscode/` trackeado.
- `!*.tfvars.example` en `infra/.gitignore` (línea 12): funciona, `infra/terraform.tfvars.example` atribuido a la negación.
- Ninguna negación quedó anulada por un directorio padre ignorado.

### 4.3 Duplicados y contradicciones

- Duplicados dentro de un mismo archivo: ninguno (`sort | uniq -d` vacío en los tres).
- Duplicados entre niveles: `frontend/.gitignore` repite de la raíz `*.log`, `.DS_Store`, `.env`, `.vscode/*`; `infra/.gitignore` repite `*.tfplan`, `*.tfstate`, `*.tfstate.*`, `*.tfvars`, `*.tfvars.json`, `.terraform/` (solo con la raíz sin commitear).
- Contradicción de nivel: la raíz ignora `.vscode/*` y permite `settings.json`; `frontend/.gitignore` ignora `.vscode/*` y permite `extensions.json`. Como el archivo anidado gana, en `frontend/` `settings.json` queda ignorado. Sin efecto práctico hoy.

### 4.4 Anclaje y sintaxis

- `.env` (línea 72), `dist`, `node_modules`, `logs` de `frontend/.gitignore` no llevan `/`, así que matchean en cualquier profundidad. Es lo que se busca.
- `*.venv` (línea 9) atribuye `.venv/` y tapa a `.venv/` (línea 3). Efecto igual, regla `*.venv` es rara.
- `.env.*.local`, `.env.*.prod`: cubren solo esos sufijos. **No cubren `.env.staging` ni `.env.production`** (ver 5.3).
- `*.bin` (línea 70) y `*.key` (línea 71) son amplios; pueden ocultar binarios/llaves legítimos. Sin match hoy.
- `data/processed/*` y `data/**/*.json`, `*.csv`, `*.png` se pisan con `*.parquet` etc., sin conflicto.
- Comentario en la misma línea que una regla: ninguno. Espacios finales: ninguno (con `cat -A`).
- Mayúsculas/minúsculas en Windows: `core.ignorecase` no lo consulté ("No verificado"); ninguna regla depende de mayúsculas.

### 4.5 Rareza: línea en blanco CRLF (`.gitignore:160`)

`git check-ignore -v data/feature/ scripts/models/ data/processed/` atribuye esos tres directorios a `.gitignore:160:` con patrón vacío. Ese número de línea es una línea en blanco entre `*.tfplan` (159) y `# Claves`. `docs/`, `agent/`, `api/`, `frontend/src/`, `data/`, `scripts/` **no** se ven ignorados por esa regla (verificado). La causa: probablemente un patrón vacío generado por la línea en blanco con CRLF que git deja como entrada vacía. **Causa exacta: No verificado.** Efecto práctico: ninguno observable, esos directorios ya se ignoran por otras reglas. Conviene normalizar los finales de línea de `.gitignore` a LF o borrar la línea en blanco.

### 4.6 Orden

- `.claude/skills/ui-ux-pro-max/` (línea 148) ignora esa skill local; verificado por `check-ignore`.
- La regla nueva Terraform de la raíz (líneas 152-159) está después de `scripts/generar_word_*.py`, sin interacción con otras.
- Sin reglas posteriores que anulen anteriores por error.

## 5. Lo que falta

### 5.1 Untracked no ignorados

`git ls-files --others --exclude-standard` devuelve solo `docs/audit-github-actions.md`. Clasificación: decisión pendiente (es un documento de trabajo suyo, ver git status inicial). Nada más queda sin ignorar ni sin trackear.

### 5.2 Trackeados que por naturaleza no deberían estarlo

Ninguno con evidencia. Trackeados no textuales o dudosos: `iam_mock/dataset.json` (dataset de test double, intencional), `data/summary_of_work.md`, `data/user_profile_entropy.csv` (ver 4.1), `.claude/skills/**` (ver 6.2).

### 5.3 Paths hipotéticos (`git check-ignore -v --no-index`)

| Path | Ignorado | Regla (archivo:línea) | ¿Correcto? |
|---|---|---|---|
| `infra/terraform.tfstate` | sí | `infra/.gitignore:3 *.tfstate` | sí |
| `infra/terraform.tfstate.backup` | sí | `infra/.gitignore:4 *.tfstate.*` | sí |
| `infra/terraform.tfvars` | sí | `infra/.gitignore:10 *.tfvars` | sí |
| `infra/.terraform/` | sí | `infra/.gitignore:5 .terraform/` | sí |
| `infra/.terraform.lock.hcl` | no | ninguna | sí (debe versionarse) |
| `infra/terraform.tfvars.example` | no | `infra/.gitignore:12 !*.tfvars.example` | sí |
| `clave.pem` | sí | `.gitignore:162 *.pem` (solo working tree, no en HEAD) | sí, pero no está commiteada la regla |
| `.env` | sí | `.gitignore:72 .env` | sí |
| `.env.staging` | **no** | ninguna | **no**: hueco |
| `.env.production` | **no** | ninguna | **no**: hueco |
| `.env.example` | no | ninguna | sí |
| `api/.env` | sí | `.gitignore:72 .env` | sí |
| `frontend/.env` | sí | `frontend/.gitignore:14 .env` | sí |
| `scripts/run_agent_task.cmd` | sí | `.gitignore:6` | sí |
| `frontend/dist/` | sí | `frontend/.gitignore:11 dist` | sí |
| `frontend/node_modules/` | sí | `frontend/.gitignore:10 node_modules` | sí |
| `.venv/` | sí | `.gitignore:9 *.venv` | sí |
| `__pycache__/x.pyc` | sí | `.gitignore:14 __pycache__/` | sí |
| `scripts/models/x.pkl` | sí | `.gitignore:66 scripts/models/**` | sí |
| `models/score_hibrido/config_score_hibrido.json` | no | `.gitignore:63 !models/score_hibrido/config_score_hibrido.json` | sí |
| `data/x.csv` | sí | `.gitignore:60 data/**/*.csv` | sí |
| `x.log` | sí | `.gitignore:84 *.log` | sí |
| `.DS_Store` | sí | `.gitignore:107` | sí |
| `Thumbs.db` | sí | `.gitignore:117` | sí |
| `.vscode/settings.json` | no | `.gitignore:102 !.vscode/settings.json` | sí (está trackeado) |
| `.idea/` | sí | `.gitignore:103 .idea/` | sí |

Dos resultados no correctos: `.env.staging`, `.env.production`.

Aclaración sobre `clave.pem`: en HEAD la raíz no tiene `*.pem` ni reglas Terraform (`git show HEAD:.gitignore`); hoy solo `infra/.gitignore` cubre Terraform y solo dentro de `infra/`. Un `.pem` o `.tfstate` fuera de `infra/` quedaría sin proteger hasta commitear el diff actual.

## 6. Impacto en CI y despliegue (solo observaciones)

### 6.1 Ignorados que el código o tests referencian y no existirían en un checkout limpio

Referencias encontradas por `grep` en `api/app/scoring/*.py` y `api/tests/test_hybrid_service_backdated.py` a `scripts/models`, `data/feature`, `score_hibrido`, `clue.json`. Si los tests necesitan cada archivo puntual: No verificado.

| Path | Tamaño / cantidad | Regla |
|---|---|---|
| `scripts/models/isolation_forest.joblib`, `lstm_autoencoder.keras`, `lstm_split_users.pkl`, `lstm_threshold.pkl`, `isoforest_test_results.parquet`, `lstm_test_results.parquet` | 3 193 KB (dir) | `.gitignore:66 scripts/models/**` |
| `data/feature/*` (`isoforest_features.parquet`, `lstm_sequences.npy`, `scaler_isoforest.pkl`, `scaler_lstm.pkl`, `sequence_uid_map.pkl`, `type_encoding.pkl`) | 531 769 KB | `.gitignore:53 *.parquet`, `:54 *.npy`, `:50 *.pkl` |
| `models/score_hibrido/iso_train_reference.pkl`, `lstm_user_mean_error_train_reference.pkl` | dir 389 KB | `.gitignore:50 *.pkl` |
| `data/clue.json`, `data/clue_combinado.json` | no medido | `.gitignore:59 data/**/*.json` |
| `data/processed/*.parquet` | 105 archivos | `.gitignore:53 *.parquet`, `:39 data/processed/*` |
| `scripts/analysis/replay_*.parquet` | 3 | `.gitignore:53 *.parquet` |
| `.env`, `api/.env`, `frontend/.env` | — | `.gitignore:72 .env`, `frontend/.gitignore:14 .env` |

`models/score_hibrido/config_score_hibrido.json` sí existiría (trackeado).

### 6.2 `.claude/`

Trackeado: solo `.claude/skills/**` (104 archivos, ~716 KB: banner-design, brand, design, design-system, slides, ui-styling; SKILL.md, references, scripts .cjs/.py, csv de datos). No hay otros subdirectorios de `.claude/` trackeados. Se ignora aparte `.claude/skills/ui-ux-pro-max/` (`.gitignore:148`) y `.git/info/exclude` cubre el runtime de Claude Code.

## 7. Propuesta de estructura recomendada (NO aplicada)

**Archivos**
- Mantener `.gitignore` raíz (corregido), `frontend/.gitignore` e `infra/.gitignore`. Con la raíz corregida, `infra/.gitignore` sigue aportando `!*.tfvars.example` y `crash*.log`, así que no se fusiona ni se elimina.
- No hay `.gitignore` para eliminar del repo. Los dos `.pytest_cache/.gitignore` son generados y ya se autoignoran.
- Normalizar CRLF→LF del `.gitignore` raíz (elimina la rareza de 4.5).

**Contenido propuesto del `.gitignore` raíz** (N = nueva, E = existía; las sin marca en bloque son E):

```gitignore
# ===== Entornos y dependencias =====
.venv/
venv/
env/
ENV/
*.venv
.venv-*/
.python-version
node_modules/
__pycache__/
*.py[cod]
build/
dist/
*.egg-info/
*.egg

# ===== Secretos y entornos locales =====
.env
.env.*
!.env.example                 # N (reemplaza .env.local/.env.*.local/.env.prod/.env.*.prod)
*.key
*.pem                         # N (hoy sin commitear)
secrets/
api/security/keys/*
config.local.py

# ===== Terraform (preventivo) =====        # N: bloque hoy sin commitear
*.tfstate
*.tfstate.*
*.tfvars
*.tfvars.json
!*.tfvars.example
.terraform/
*.tfplan
crash.log
crash.*.log
# .terraform.lock.hcl SE VERSIONA

# ===== Datos y artefactos de ML =====
data/raw/*
data/processed/*
*.joblib
*.pkl
*.h5
*.keras
*.parquet
*.npy
data/**/*.json
data/**/*.csv
data/**/*.png
models/**/*.json
!models/score_hibrido/config_score_hibrido.json
models/**/*.csv
models/**/*.png
scripts/models/**
reports/
*.db
*.sqlite
*.sqlite3

# ===== Logs, testing, temp =====
logs/
*.log
*.log.*
.pytest_cache/
.coverage
htmlcov/
.ruff_cache/
temp/
tmp/
.cache/

# ===== IDE y SO =====
.vscode/*
!.vscode/settings.json
.idea/
*.swp
*.swo
*~
.DS_Store
Thumbs.db

# ===== Proyecto =====
scripts/run_agent_task.cmd
scripts/generar_word_*.py
suspended_procesos.json
event_buffer.jsonl
.ipynb_checkpoints
.claude/skills/ui-ux-pro-max/
```

Reglas que se propone quitar por ser ruido genérico sin match (candidatas, a decidir; ver 3.2): `.next/`, `downloads/`, `eggs/`, `parts/`, `sdist/`, `var/`, `wheels/`, `__pypackages__/`, `.installed.cfg`, `MANIFEST`, `.Python`, `*.so`, `*$py.class`, `develop-eggs/`, `.eggs/`, `pip-wheel-metadata/`, `share/python-wheels/`, plantillas de macOS/Windows/Sublime/Eclipse, `.cursorignore`, `.cursorindexingignore`, `vscode-settings.json`, `data/_cells/`, `data/build_notebook.py`. No propongo tocar ninguna preventiva.

**Trackeados a sacar del índice (`git rm --cached`) para que la config surta efecto:** solo `data/user_profile_entropy.csv` (54 KB), y únicamente si la pregunta 1 responde que no debe versionarse. Con `!.env.example` no hay que sacar ningún `.env.example`.

## 8. Riesgos y preguntas abiertas

### Riesgos

| Severidad | Riesgo | Ubicación |
|---|---|---|
| Alto | Las reglas Terraform y `*.pem` de la raíz **no están commiteadas** (en HEAD no hay). Un `terraform.tfstate` o un `.pem` fuera de `infra/` se versionaría, y `infra/.gitignore` no lo cubre | `.gitignore:152-162` (working tree) vs `git show HEAD:.gitignore` |
| Medio | `.env.staging` y `.env.production` **no** están ignorados (`.env.*.local`/`.env.*.prod` no matchean) | `.gitignore:73-76` |
| Medio | Un checkout limpio no tiene modelos, scalers ni datos: `scripts/models/**`, `data/feature`, `models/score_hibrido/*.pkl`, `data/clue*.json` | `.gitignore:50,53,54,59,66` |
| Bajo | `data/user_profile_entropy.csv` trackeado pero cubierto por `data/**/*.csv`; una edición futura se versiona igual, sin aviso | `.gitignore:60` |
| Bajo | Línea en blanco CRLF genera atribución de patrón vacío sobre 3 directorios | `.gitignore:160` |
| Bajo | `*.bin` y `*.key` amplios: podrían ocultar binarios o llaves legítimos | `.gitignore:70-71` |
| Bajo | `frontend/.gitignore` y raíz ignoran `.vscode/*` con excepciones distintas | `frontend/.gitignore:17-18`, `.gitignore:102` |

### Preguntas para decidir

1. `data/user_profile_entropy.csv`: ¿es intencionalmente trackeado (entonces conviene una negación explícita) o quedó de antes de la regla (entonces `git rm --cached`)?
2. ¿Querés commitear ya el diff de `.gitignore` raíz (Terraform y `*.pem`) o esperar?
3. ¿Aceptás cambiar `.env.local`/`.env.*.local`/`.env.prod`/`.env.*.prod` por `.env.*` con `!.env.example`?
4. ¿Se quiere limpiar las reglas genéricas de plantilla sin match (3.2) o dejarlas?
5. ¿`docs/audit-github-actions.md` va a commitearse o queda como nota local?
6. ¿Normalizamos los `.gitignore` a LF (afecta el diff de las tres archivos por `core.autocrlf=true`)?

## Cierre

`git status --porcelain` final debe ser idéntico al inicial. Verificación en el chat.
