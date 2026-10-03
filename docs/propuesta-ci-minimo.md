# Propuesta de CI mínimo

Fecha: 2026-10-03. Rama: `docs/propuesta-ci`. Análisis de solo lectura: no se modificó ningún workflow, config ni infra, y no se ejecutó nada. Los YAML de este documento son snippets, no archivos reales.

Complementa a `docs/auditoria-github-actions.md` (auditoría completa de `.github/`); acá no se repite, solo se enfoca en el CI mínimo.

## Veredicto

**No hace falta proponer un CI desde cero: `.github/workflows/ci.yml` ya existe y es, casi punto por punto, el CI mínimo pedido** (frontend, api, infra; sin deploy, sin credenciales AWS, sin OIDC, sin ECR; `contents: read`). Lo que corresponde es ajustarlo, no rehacerlo:

1. Corregir 3 comentarios desactualizados (sin tocar lógica).
2. Pinear las 4 actions por SHA (hoy tags mayores móviles).
3. Agregar `.github/dependabot.yml` (no existe) para mantener esos SHA y las dependencias sin trabajo manual.
4. Decidir si los 4 tests del agente que ya corre en Linux se quedan o se sacan para ser estrictamente mínimo (recomendación: quedan, son baratos).

Nada de esto depende de CloudFront.

## 1. Estado actual de `.github/`

Existe un único archivo: `.github/workflows/ci.yml`. No hay `dependabot.yml`, `CODEOWNERS`, templates ni otros workflows.

| # | Elemento | Acción | Prioridad | Esfuerzo |
|---|---|---|---|---|
| 1 | 3 jobs paralelos (`frontend`, `api`, `infra`), `timeout-minutes`, `concurrency` con `cancel-in-progress`, caché npm/pip con `cache-dependency-path` | MANTENER | n/a | n/a |
| 2 | `permissions: contents: read`, sin `secrets.*`/`vars.*`, sin `pull_request_target`, sin interpolación en `run:` | MANTENER | n/a | n/a |
| 3 | Infra: `fmt -check -recursive` + `init -backend=false` + `validate` | MANTENER | n/a | n/a |
| 4 | Comentario `ci.yml:52-53`: "tensorflow, numpy y pandas no tienen pin" — hoy `api/requirements.txt` pinea `tensorflow==2.16.1`, `numpy==1.26.4`, `pandas==2.2.2` | MODIFICAR | Baja | Bajo |
| 5 | Comentario `ci.yml:49`: Python 3.11 "el de `docker_config/Dockerfile.api`" — Docker está deprioritizado; la referencia real es la EC2 (ver sección 2) | MODIFICAR | Baja | Bajo |
| 6 | `api/requirements.txt`: "standalone, sin CI" sobre pytest; ya hay CI | MODIFICAR | Baja | Bajo |
| 7 | Actions por tag mayor (`checkout@v4`, `setup-node@v4`, `setup-python@v5`, `setup-terraform@v3`) | MODIFICAR (SHA) | Baja | Bajo |
| 8 | `.github/dependabot.yml` ausente | AGREGAR | Baja | Bajo |
| 9 | Trigger `push` sin filtro, sin `pull_request` | MANTENER; al usar PRs, `push` filtrado a `main` + `pull_request` | Media (cuando haya PRs) | Bajo |

## 2. Propuesta (CI mínimo)

Ningún job necesita secretos, AWS ni red hacia la EC2.

### 2.1 Frontend

`npm ci` + `npm run lint` (`oxlint`) + `npm run build` (`tsc -b && vite build`).

**`VITE_API_URL` en el build de CI: `/api`.** Es el valor de `frontend/.env.aws` (modo de build de AWS) y el que ya usa el CI. No depende de ningún host ni de CloudFront, no hornea una URL real en un artefacto que nadie despliega desde CI, y `VITE_SCORING_ADMIN_KEY` queda vacío (así la clave de admin nunca entra al bundle). Duplicar el valor en `ci.yml` y en `.env.aws` es aceptable; si divergieran, el build de CI seguiría compilando.

### 2.2 API

**Una sola versión de Python: 3.11.** Justificación contra lo que corre en la EC2:

- La EC2 (AL2023) instala `python3.11` por `dnf` y arma el venv con `python3.11 -m venv` (`infra/user_data.sh.tftpl`, líneas 5-19 y 71). Es la versión de producción.
- Los pins de `api/requirements.txt` (`tensorflow==2.16.1`, `numpy==1.26.4`, `scipy==1.13.0`, `scikit-learn==1.4.2`, `pandas==2.2.2`) son compatibles con 3.11; TensorFlow 2.16 soporta 3.9 a 3.12.
- Coincide con `docker_config/Dockerfile.api` (`python:3.11-slim`), aunque Docker esté deprioritizado.
- Una matriz de versiones no aporta: el alcance es una combinación fija.

Pasos: `pip install -r api/requirements.txt` y `python -m pytest api/tests -p no:cacheprovider` con `SCORING_FAKE_REDIS=1` (y sin `SUPABASE_DB_URL`: `api/tests/conftest.py` ya fuerza `SUPABASE_DB_URL`, `SMTP_HOST` y `GEMINI_API_KEY` a vacío y hace fallar cualquier intento de conectar a Postgres).

Tests excluidos: ver sección 4.

### 2.3 Infra

`terraform fmt -check -recursive`, `terraform init -backend=false -input=false`, `terraform validate`, con `working-directory: infra`. Sin `plan` (state local, sin credenciales). `ci.yml` fija `terraform_version: "1.16.4"` mientras `infra/versions.tf` exige `>= 1.5` y provider `aws ~> 5.60`: no es un error, pero CI solo valida contra esa versión. Anotarlo, no cambiarlo.

### 2.4 Transversal

- **Permisos del `GITHUB_TOKEN`:** `contents: read` a nivel workflow, sin elevar en ningún job (ya es así).
- **Actions pinneadas por SHA** (con el tag como comentario) y Dependabot para actualizarlas.
- **Caché:** `cache: npm` y `cache: pip` con `cache-dependency-path` (ya está).

### 2.5 Snippets

Pin por SHA (los SHA son placeholders; resolver los vigentes al implementar):

```yaml
      - uses: actions/checkout@<SHA_DE_v4> # v4
      - uses: actions/setup-python@<SHA_DE_v5> # v5
        with:
          python-version: "3.11" # igual que la EC2 (python3.11 en AL2023)
          cache: pip
          cache-dependency-path: api/requirements.txt
```

`.github/dependabot.yml` (mínimo, mensual para no generar ruido):

```yaml
version: 2
updates:
  - package-ecosystem: github-actions
    directory: /
    schedule: { interval: monthly }
  - package-ecosystem: npm
    directory: /frontend
    schedule: { interval: monthly }
```

Pip y terraform quedan afuera a propósito en el mínimo: los pins de `tensorflow`/`numpy`/`pandas` son deliberados y un PR automático sobre ellos pide revisión manual; se pueden sumar después.

## 3. Qué queda afuera y por qué

| Fuera del CI | Motivo |
|---|---|
| **Deploy automático** (API o frontend) | La EC2 está apagada salvo en demos, así que no hay destino al cual desplegar de forma continua. Cada `terraform apply` lo autoriza el autor a mano. Cambiar `user_data` reemplaza la instancia, así que un deploy que toque infra no es inofensivo. La API se despliega hoy por Session Manager con los scripts de `infra/deploy/`, sin SSH. Un deploy automático exigiría OIDC, un rol IAM y un entorno con aprobación: todo lo que se pidió excluir. |
| **Tests del agente** (`agent/tests`) | El agente es Windows-only por decisión de alcance (`icacls`, `psutil` sobre procesos reales). 6 de los 10 archivos no corren en Linux. El CI actual ya corre 4 archivos neutros al SO (`test_no_reversible`, `test_confirmacion_estado`, `test_event_buffer_oserror`, `test_event_factory_contract`). Un runner `windows-latest` cubriría el resto pero queda fuera del mínimo; no se verificó que pasen allí. |
| **`ml_core`** | Entrenamiento offline con servicio propio, no auditado en profundidad según `CLAUDE.md`; sin consumidor en CI. |
| **`scripts/` y notebooks** (`Fase1`–`Fase6`, `Auditoria*`, `run_regression_test.py`) | Necesitan datasets y artefactos de modelo no versionados (`data/` pesa decenas de GB; reentrenar es manual y sobreescribe `scripts/models/*`). Los notebooks además importan TensorFlow de forma incompatible con ejecutar dentro del proceso de la API. |
| **`terraform plan`** | State local, sin backend remoto ni credenciales: un plan sin state sería engañoso. |
| **Build de imagen Docker / ECR** | Docker deprioritizado; `docker-compose.yml` no se mantiene. |

## 4. Tests que se excluyen (artefactos ausentes de git)

En git solo está `models/score_hibrido/config_score_hibrido.json`. No están versionados `scripts/models/**` (`.gitignore:66`), ni los `.pkl` (`*.pkl`, `.gitignore:50`). El `lifespan` de `api/app/scoring/main.py` llama a `load_artifacts()` y, si falta un archivo, hace `raise SystemExit(1)` (líneas 76-91).

Se excluyen estos 4 archivos (misma lista que ya usa `ci.yml`), que ejercitan el arranque real o el scoring completo:

| Archivo | Por qué |
|---|---|
| `api/tests/test_health_ready.py` | `/health/ready` contra la app completa con lifespan real (`with TestClient(app)`) |
| `api/tests/test_historial_scores_explicacion.py` | `POST /eventos` con scoring real (IsoForest + LSTM) |
| `api/tests/test_hybrid_service_backdated.py` | `POST /eventos` con scoring real, eventos backdated |
| `api/tests/test_reload_artifacts_endpoint.py` | `POST /admin/reload-artifacts` con lifespan real |

**Cómo excluirlos: `--ignore=` en el workflow.** Es lo que ya hay: cero cambios de código, no toca los demás tests. `ci.yml` (líneas 55-58) además documenta que uno de esos tests aborta toda la sesión de pytest con `INTERNALERROR`, no solo falla; un `skip` por marker no cubre un abort durante la carga.

Alternativa, solo como snippet (no recomendada ahora porque obliga a tocar `conftest.py`): un marker `requiere_artefactos` con skip automático si falta `scripts/models`:

```python
# api/tests/conftest.py (propuesta, NO aplicada)
import pathlib, pytest

_HAY_MODELOS = (pathlib.Path(__file__).parents[2] / "scripts" / "models" / "isolation_forest.joblib").exists()

def pytest_collection_modifyitems(config, items):
    if _HAY_MODELOS:
        return
    skip = pytest.mark.skip(reason="faltan artefactos de modelo (no versionados)")
    for item in items:
        if "requiere_artefactos" in item.keywords:
            item.add_marker(skip)
```

Ventaja del marker: el mismo test corre solo en local con modelos y se saltea en CI sin lista aparte. Costo: editar 4 tests y que el skip no ayuda si el aborto ocurre al importar.

## 5. Hacer ahora vs. después de CloudFront

**Hacer ahora (no depende de CloudFront):**

1. Corregir los 3 comentarios desactualizados (filas 4-6 de la sección 1).
2. Pinear actions por SHA.
3. Agregar `.github/dependabot.yml`.
4. (Cuando se empiecen a usar PRs) `on: push: branches: [main]` + `pull_request`, para no duplicar corridas.

**Después de CloudFront / infra remota (no se implementa ahora):** backend remoto de state, rol OIDC, `terraform plan` en PRs, deploy del frontend (S3 + invalidación de CloudFront), smoke test post-deploy contra el dominio. Nada de esto aplica mientras la EC2 siga apagada y el apply sea manual.

## 6. Supuestos y cosas que no pude verificar

- **No ejecuté el CI ni vi el historial de corridas.** No sé si hoy pasa en verde ni cuánto tarda. El comentario de `ci.yml` dice "verificado localmente en un preflight sobre un clon limpio"; lo tomé como dato, no lo reproduje.
- **Inconsistencia que no pude cerrar leyendo:** el `lifespan` hace `SystemExit(1)` si faltan artefactos, y varios tests que NO están excluidos también usan `with TestClient(app)` (ej. `test_config_umbrales_put.py`, `test_auditoria_api.py`, `test_config_atomicidad.py`). Que esos pasen en un clon sin modelos solo se explica si algo neutraliza `load_artifacts` antes (no encontré un `conftest` ni un fixture compartido que lo haga; `test_deploy_flags.py` lo hace solo para sí mismo). Por eso la lista de 4 archivos la tomo del `ci.yml` existente, no la re-derivé por completo. Hay que correr el CI en un clon limpio para confirmar qué se necesita ignorar de verdad.
- **No consulté la EC2** (apagada, y el MCP de AWS falló al conectar). La versión de Python de producción sale de `infra/user_data.sh.tftpl` (`dnf install python3.11`), no de la instancia viva.
- **No vi la configuración del repo en GitHub:** branch protection, secret scanning, si Dependabot ya está activo desde la UI, permisos por defecto del token. Siendo repo privado, las corridas consumen minutos incluidos del plan; no verifiqué el plan ni el consumo.
- **No medí el tiempo de instalación de TensorFlow**, que es previsiblemente lo más lento del job `api`.
- **No leí el audit previo** de la rama `analysis/preguntas-migracion-aws` (desactualizado en región, deploy y security group); los comandos de build/test los verifiqué directamente contra `frontend/package.json`, `api/requirements.txt` y `ci.yml`.
- **Los SHA de las actions no se calcularon**; los snippets usan placeholders.
- **No verifiqué que Terraform `1.16.4` exista** como release ni su interacción con `aws ~> 5.60`; se tomó del archivo.
- **No verifiqué que los 6 tests del agente restantes pasen en `windows-latest`.**
