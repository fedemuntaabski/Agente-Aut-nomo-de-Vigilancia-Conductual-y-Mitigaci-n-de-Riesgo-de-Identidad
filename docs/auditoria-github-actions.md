# Auditoría de GitHub Actions

Fecha: 2026-10-03. Alcance: todo lo que hay en `.github/`. Auditoría de solo lectura: no se modificó ningún workflow ni se ejecutó nada. Los YAML de este documento son snippets de ejemplo, no archivos reales.

## 1. Resumen ejecutivo

**Veredicto: el CI actual tiene sentido y es proporcionado para un PFI.** Hay un único workflow (`ci.yml`) con tres jobs (frontend, api, infra). Es conservador en seguridad: permisos mínimos, sin secretos, sin AWS, sin `pull_request_target`, sin interpolaciones en `run:`. Cachea dependencias, tiene `timeout-minutes` y cancela corridas duplicadas.

Lo que le falta no es corregir errores, es cubrir huecos baratos:

1. No hay `.github/dependabot.yml`: ninguna revisión de dependencias ni de las propias actions.
2. No hay escaneo de secretos (el repo versiona varios `.env*`).
3. El agente (Windows-only) tiene 6 de 10 archivos de test sin cobertura en CI.
4. Las actions están pinneadas por tag mayor, no por SHA (ya es un TODO en el propio archivo).
5. No corre en `pull_request` (decisión consciente y documentada, correcta mientras no se usen PRs).
6. Comentarios desactualizados (ver sección 3.8).

`terraform plan` y deploy **no** son viables hoy ni dependen solo de CloudFront: no hay backend remoto de state ni rol OIDC. Quedan en el bloque "después de CloudFront".

Nada de lo propuesto en "Hacer ahora" asume que CloudFront existe.

## 2. Inventario de `.github/`

Contenido completo de `.github/` (verificado con listado de archivos): un solo archivo, `workflows/ci.yml`. No existen composite actions, `dependabot.yml`, `CODEOWNERS`, templates de PR/issues ni otros workflows.

### Workflow `CI` (`.github/workflows/ci.yml`)

| Aspecto | Detalle |
|---|---|
| Disparadores | `push` (todas las ramas, sin filtro) y `workflow_dispatch` |
| Permisos | `contents: read` a nivel workflow (mínimo) |
| Concurrencia | grupo `workflow-ref`, `cancel-in-progress: true` |
| Secretos / variables | Ninguno (`secrets.*`, `vars.*` no se usan). Único env: `VITE_API_URL=/api` (build), `SCORING_FAKE_REDIS=1` (tests) |
| AWS / credenciales | No usa. Sin OIDC ni claves estáticas, porque no hay deploy |
| Actions usadas | `actions/checkout@v4`, `actions/setup-node@v4`, `actions/setup-python@v5`, `hashicorp/setup-terraform@v3` (tags mayores, sin SHA) |

| Job | Componente | Timeout | Qué hace |
|---|---|---|---|
| `frontend` | `frontend/` | 15 min | Node 24, caché npm, `npm ci`, `npm run lint` (oxlint), `npm run build` (`tsc -b && vite build`) |
| `api` | `api/`, parte de `agent/` | 30 min | Python 3.11, caché pip, `pip install -r api/requirements.txt`, pytest de `api/tests` con `SCORING_FAKE_REDIS=1` ignorando 4 archivos que necesitan artefactos de modelo; luego `pip install psutil` y pytest de 4 archivos de `agent/tests` |
| `infra` | `infra/` | 15 min | Terraform 1.16.4: `fmt -check -recursive`, `init -backend=false`, `validate` |

Los jobs son independientes entre sí (corren en paralelo, sin `needs`).

## 3. Evaluación

### 3.1 Cobertura

| Área | Cubierto hoy | No cubierto |
|---|---|---|
| Lint | Frontend (oxlint) | Python (api/agent/scripts) |
| Tests | API (24 archivos menos 4 ignorados), agente (4 de 10) | 4 tests API (requieren artefactos no versionados), 6 tests agente (Windows-only), `scripts/run_regression_test.py` |
| Build | Frontend (`tsc` + vite) | Imagen Docker (deprioritizada, correcto no cubrir) |
| Seguridad | Nada específico | Escaneo de dependencias, de secretos |
| Terraform | fmt, validate | `plan` (inviable hoy, ver 3.6) |
| Deploy | No existe | Bloqueado por CloudFront / OIDC |
| Dependencias | No existe | Dependabot / renovación |

### 3.2 Redundancia y tiempos

- Sin redundancia entre jobs. Cada uno toca un componente distinto.
- `push` sin filtro de ramas más un futuro `pull_request` duplicaría corridas; el archivo ya lo advierte. Con `concurrency` el costo es bajo, pero conviene el filtro de ramas al sumar PRs.
- Caché de npm y pip: presente y con `cache-dependency-path` correcto.
- El job `api` instala `tensorflow==2.16.1` (varios cientos de MB) solo para correr tests que, en su mayoría, no necesitan cargar modelos. Es el job más lento y la principal fuente de tiempo. Mitigarlo implicaría separar requirements de test: no se recomienda ahora (ver 4, descartados).
- No hay pasos que "nunca corren" ni que fallen siempre. No se verificó el historial de corridas reales (ver sección 6).

### 3.3 Permisos del `GITHUB_TOKEN`

Correcto: `contents: read` a nivel workflow, ningún job lo eleva. Mantener.

### 3.4 Pinning de acciones

Las 4 actions usan tag mayor móvil (`@v4`, `@v5`, `@v3`). Riesgo de cadena de suministro bajo (son actions oficiales de `actions/` y `hashicorp/`), pero un tag es reescribible. Pinear por SHA es la práctica recomendada; es esfuerzo bajo si se delega la actualización a Dependabot (`github-actions`).

### 3.5 Secretos e inyección

- No usa secretos: nada que filtrar.
- Ningún `run:` interpola `${{ github.event.* }}` ni input controlable por un atacante: no hay riesgo de script injection hoy. El único input externo es `workflow_dispatch`, que no define inputs.
- No usa `pull_request_target`: correcto. No introducirlo.
- Archivos sensibles: `infra/.gitignore` excluye `*.tfstate`, `*.tfvars`, `tfplan*`, `*.binary`; no hay tfstate ni tfvars rastreados en git (verificado con `git ls-files`). Están presentes en el disco local de la rama (`infra/terraform.tfstate`, `terraform.tfvars`, `tfplan_check.binary`), lo cual es esperable y no aparece en el repo.
- Rastreados: `.env.example` (raíz, `api/`, `frontend/`), `frontend/.env.aws` (sin secretos; deja `VITE_SCORING_ADMIN_KEY=` vacío a propósito) y `infra/terraform.tfvars.example`. Sin valores reales a la vista, pero un escaneo de secretos automatizado es la red de seguridad barata para el futuro.

### 3.4b OIDC vs claves estáticas

No hay deploy ni credenciales AWS hoy, así que la pregunta no aplica todavía. Cuando se agregue deploy, debe usar OIDC (`id-token: write` + `aws-actions/configure-aws-credentials` con `role-to-assume`), no claves estáticas guardadas como secretos.

### 3.6 Terraform

- `terraform fmt` + `init -backend=false` + `validate`: correcto y suficiente para el estado actual.
- `terraform plan` en CI **no es viable hoy**: el state es local (`infra/versions.tf` lo dice explícitamente: sin bucket remoto ni locking) y el CI no tiene credenciales AWS. Un `plan` sin state remoto produciría un plan contra "nada" y sería engañoso.
- `terraform_version: "1.16.4"` fijado en CI vs `required_version = ">= 1.5"` en `versions.tf`: no es un error, pero conviene dejar anotado que CI valida solo contra esa versión.

### 3.7 Tests del agente

El agente es Windows-only por decisión de alcance. CI corre solo 4 de 10 archivos en Linux porque son independientes del SO (psutil y subprocess falseados). Los 6 restantes (`test_circuit_breaker`, `test_collectors_snapshot`, `test_config_demo_root`, `test_enforcement_revert`, `test_event_buffer_4xx`, `test_process_filter`) no corren en ningún CI. Un job `windows-latest` los cubriría tal cual se usan. No se verificó que pasen allí (ver sección 6).

### 3.8 Inconsistencias de documentación detectadas

- El comentario en `ci.yml` ("tensorflow, numpy y pandas no tienen pin en api/requirements.txt") y la línea equivalente en `CLAUDE.md` están desactualizados: `api/requirements.txt` hoy pinea `tensorflow==2.16.1`, `numpy==1.26.4`, `pandas==2.2.2`. Lo que sí es cierto es que la imagen Docker puede resolver versiones distintas según su propio flujo; el CI no.
- `api/requirements.txt` dice "standalone, sin CI" sobre pytest; ya existe CI.
- `ci.yml` define `VITE_API_URL: /api` de build; es coherente con `frontend/.env.aws`, pero está duplicado en dos sitios.

## 4. Tabla de hallazgos

| # | Hallazgo | Acción | Prioridad | Esfuerzo | Justificación |
|---|---|---|---|---|---|
| 1 | Estructura de 3 jobs paralelos, timeouts, caché, concurrency | MANTENER | n/a | n/a | Proporcionado al alcance; sin redundancias |
| 2 | `permissions: contents: read`, sin secretos, sin `pull_request_target`, sin interpolación en `run:` | MANTENER | n/a | n/a | Postura segura; no tocar |
| 3 | No existe `dependabot.yml` | AGREGAR | Media | Bajo | Cubre "escaneo de dependencias" sin pipeline nuevo; además mantiene actions al día |
| 4 | Sin escaneo de secretos | AGREGAR | Media | Bajo | Hay varios `.env*` rastreados y el proyecto maneja API keys (`SCORING_*_KEY`, SMTP, Keycloak); es la red de seguridad barata |
| 5 | Actions por tag móvil, no SHA | MODIFICAR | Baja | Bajo | Hacerlo junto con Dependabot para no mantener SHAs a mano |
| 6 | 6 tests del agente sin CI | AGREGAR (job `windows-latest`) | Media | Medio | El agente es Windows-only; es lo único del PEP que no se prueba donde corre. Verificar primero que pasen |
| 7 | Sin trigger `pull_request` | MODIFICAR (cuando se usen PRs) | Media | Bajo | Hoy push-only es correcto; al usar PRs agregar `pull_request` y filtrar `push` a `main` para no duplicar |
| 8 | Comentarios y docs desactualizados (pin de TF/numpy, "sin CI") | MODIFICAR | Baja | Bajo | Evita que un lector asuma algo falso |
| 9 | `terraform_version` fijo vs `required_version >= 1.5` | MANTENER (anotar) | Baja | Bajo | No es un error; documentar que CI valida solo esa versión |
| 10 | Auditoría de dependencias (`pip-audit`, `npm audit`) | AGREGAR, solo informativo | Baja | Bajo | Útil pero ya cubierto en buena parte por Dependabot; no bloqueante |
| 11 | Sin lint de Python | AGREGAR opcional (`ruff check`) | Baja | Bajo | Barato, pero hay que decidir reglas; no urgente |
| 12 | `terraform plan` en PRs | AGREGAR, después | Media | Alto | Requiere backend remoto + rol OIDC; no viable hoy |
| 13 | Deploy automático (S3 + CloudFront, API) | AGREGAR, después | Baja | Alto | Bloqueado por CloudFront; hoy el deploy es manual con scripts en `infra/deploy/`, coherente con un PFI de un operador |
| 14 | 4 tests de API ignorados | MANTENER | n/a | n/a | Necesitan artefactos de modelo no versionados; ignorarlos es lo correcto |

### Descartado por sobreingeniería

- Matriz multi-OS o multi-versión de Python/Node: el alcance es una combinación fija.
- CodeQL / SAST completo: ruido y tiempo para el alcance del PFI.
- Build de imagen Docker en CI: Docker está deprioritizado según `CLAUDE.md`.
- Artifacts de cobertura, badges, reportes: sin consumidor.
- Separar requirements de test para evitar instalar TensorFlow: ahorraría minutos pero agrega un archivo más que mantener.
- `scripts/run_regression_test.py` en CI: necesita artefactos de modelo y datos no versionados.

## 5. Plan

### Hacer ahora (sin depender de CloudFront)

Orden sugerido: 1, 2, 3 (mínimo viable); 4 y 5 opcionales.

**1. Dependabot** (hallazgos 3 y 5). Archivo nuevo, no toca workflows:

```yaml
# .github/dependabot.yml
version: 2
updates:
  - package-ecosystem: github-actions
    directory: /
    schedule: { interval: monthly }
  - package-ecosystem: pip
    directory: /api
    schedule: { interval: monthly }
    # tensorflow/numpy/pandas están pinneados a propósito: revisar a mano
    open-pull-requests-limit: 3
  - package-ecosystem: npm
    directory: /frontend
    schedule: { interval: monthly }
  - package-ecosystem: terraform
    directory: /infra
    schedule: { interval: monthly }
```

Ceiling: genera PRs que hay que mirar; con `monthly` y límite de 3 el ruido es bajo.

**2. Escaneo de secretos** (hallazgo 4). Un job más en `ci.yml`:

```yaml
  secrets:
    runs-on: ubuntu-latest
    timeout-minutes: 10
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0 # historial completo, sino gitleaks solo ve el último commit
      - uses: gitleaks/gitleaks-action@v2
        env:
          GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}
```

Verificar antes si `gitleaks-action` exige licencia para repos de organización (para cuenta personal es gratis). Si hay dudas, alternativa sin licencia: instalar el binario `gitleaks` y correr `gitleaks detect --redact`. Pinear por SHA al agregarlo.

**3. Comentarios y docs desactualizados** (hallazgo 8). Corregir el comentario de pin en `ci.yml`, el "sin CI" de `api/requirements.txt` y la línea de `CLAUDE.md`.

**4. (Opcional) Job de tests del agente en Windows** (hallazgo 6). Probar primero localmente que los 6 archivos pasan sin dependencias del host real:

```yaml
  agent-windows:
    runs-on: windows-latest
    timeout-minutes: 15
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.11"
          cache: pip
          cache-dependency-path: agent/requirements.txt
      - run: pip install -r agent/requirements.txt pytest
      - run: python -m pytest agent/tests -v --tb=short -p no:cacheprovider
```

Ceiling: los tests de enforcement pueden tocar `icacls` o procesos reales; si lo hacen, el job será frágil en un runner efímero. Si pasa localmente en un perfil limpio, adelante; si no, descartar y dejar los 4 de Linux.

**5. (Opcional, al empezar a usar PRs) Trigger `pull_request`** (hallazgo 7):

```yaml
on:
  push:
    branches: [main]
  pull_request:
  workflow_dispatch:
```

Con esto las ramas de trabajo se validan vía PR y no se duplican corridas.

### Después de CloudFront

Estos pasos asumen infra que todavía no existe; **no hacerlos hasta que CloudFront esté y se pueda confirmar el comportamiento real del sitio**.

**A. Backend remoto de state** (S3 + locking). Prerequisito de cualquier `plan` en CI. Hoy el state es local por decisión consciente (stack de un solo operador); cambiarlo es decisión del autor.

**B. Rol OIDC de GitHub Actions** (IAM role con trust policy sobre `token.actions.githubusercontent.com`, restringido a repo y rama). Sin claves estáticas.

**C. `terraform plan` solo-lectura en PRs**, con permisos mínimos:

```yaml
  plan:
    if: github.event_name == 'pull_request'
    runs-on: ubuntu-latest
    permissions:
      contents: read
      id-token: write
      pull-requests: write # solo si se quiere comentar el plan
    steps:
      - uses: actions/checkout@v4
      - uses: hashicorp/setup-terraform@v3
      - uses: aws-actions/configure-aws-credentials@v4
        with:
          role-to-assume: arn:aws:iam::<ACCOUNT_ID>:role/<ROL_PLAN_SOLO_LECTURA>
          aws-region: <REGION>
      - run: terraform -chdir=infra init -input=false
      - run: terraform -chdir=infra plan -input=false -lock=false
```

El rol de plan debe ser de solo lectura. No usar `pull_request_target`.

**D. Deploy del frontend** (build → `aws s3 sync` → invalidación de CloudFront), solo desde `main`, detrás de un `environment` con aprobación manual. Hoy el deploy es manual con `infra/deploy/desplegar_frontend.ps1`; automatizarlo solo vale la pena si el deploy manual duele.

**E. Smoke test post-deploy** contra el dominio de CloudFront (`curl` a `/` y `/api/health`).

## 6. Supuestos y cosas que no pude verificar

- **No se ejecutó el CI ni se vio el historial de corridas.** No sé si los jobs pasan hoy, cuánto tardan realmente ni si hay fallas intermitentes. Los tiempos de 3.2 son estimaciones por lectura, no mediciones.
- **No vi la configuración del repo en GitHub**: branch protection, secretos del repo, settings de Actions (permisos por defecto del token, aprobación de forks), ni si Dependabot o secret scanning nativo de GitHub ya están activados desde la UI. Ese último punto cambia la prioridad del hallazgo 4: si el secret scanning nativo está activo, gitleaks aporta menos.
- **No verifiqué que los 6 tests del agente restantes pasen en un runner Windows limpio.** Podrían depender de procesos reales del host, `icacls` o rutas locales.
- **No verifiqué licenciamiento de `gitleaks-action`** para este repo (cuenta personal, `fedemuntaabski`): para organizaciones requiere licencia.
- `agent/requirements.txt` existe (verificado); no revisé que su contenido alcance para correr los 6 tests restantes.
- **No tengo información del estado de CloudFront ni de qué resuelva soporte.** Todo el bloque "después de CloudFront" es provisional y puede cambiar según cómo quede el origen/dominio.
- **Los SHA de las actions no se calcularon**: los snippets usan tags para legibilidad; al implementar hay que resolver el SHA vigente de cada action.
- **El `terraform_version` 1.16.4 se tomó del archivo tal cual**; no verifiqué que esa versión exista en releases oficiales ni cómo se comporta con el provider `aws ~> 5.60`.
- Los archivos locales sin versionar (`infra/terraform.tfstate`, `terraform.tfvars`, `tfplan_check.binary`) existen en el disco pero no están en git; no los leí. Si alguna vez se commitearan, el state contiene valores en claro.
