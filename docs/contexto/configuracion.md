# Configuración

Ante cualquier duda, el código es la fuente de verdad.

## Dónde va cada variable

- `.env` de la raíz: todo lo del proceso de la API (`ADMIN_PASSWORD`, `OPERADOR_PASSWORD`, `SCORING_*`, `REDIS_URL`, `SUPABASE_DB_URL`, `IAM_*`, `KEYCLOAK_*`). Plantilla: `.env.example`.
- `api/.env`: capa local opcional, **solo** `SMTP_*` y `GEMINI_*` (`api/app/scoring/main.py`). Cualquier otra variable puesta ahí se ignora. Síntoma típico: `POST /auth/login` responde 401 con el log `Login rechazado: ADMIN_PASSWORD no está definida o es el valor de ejemplo`.
- `frontend/.env`: `VITE_*` (plantilla `frontend/.env.example`).
- uvicorn se corre desde `api/` (o con `--app-dir api`): `uvicorn app.scoring.main:app`.
- En la máquina de desarrollo Windows se usa `127.0.0.1`, no `localhost`: resolver `localhost` intenta IPv6 primero y cuesta ~1–2 s por conexión.

## Constantes de negocio (fijas)

Definidas en `models/score_hibrido/config_score_hibrido.json`: `w_iso`, `vida_media_dias`, umbrales base y `regla_piso`. Cualquier cambio requiere evidencia documentada (notebook o test de regresión).

- `vida_media_dias = 3` parte de un estadístico real (mediana del intervalo de actividad de la población).
- `w_iso`, el nivel de `regla_piso` y los umbrales 40/70/90 son puntos de partida razonados en `Fase6_score_hibrido.ipynb`, sin un barrido que los calibre.

Otras constantes fijas, sin evidencia empírica propia:

| constante | valor | dónde |
|---|---|---|
| `W_PERSONAL_MAX` | 0,7 | `hybrid_service.py` (peso máximo del baseline personal) |
| `DRIFT_ROTATION_DAYS` / `DRIFT_THRESHOLD_STD` | 7 / 2,0 | `drift_service.py` |
| `INTERVALO_CHEQUEO_SEGUNDOS` | 300 | `reentrenamiento_scheduler.py` |
| `IAM_CACHE_TTL_SECONDS` | 1800 | `iam_service.py` |
| `SIN_REPORTAR_SEGUNDOS` | 900 | `routes.py` |
| `UMBRAL_APRENDIZAJE_DEFAULT` | 20 | `config_store.py` (dimensionado con la población `clean_valid` de `data/processed/`) |

## Configuración editable en runtime

Vía API o dashboard, persistida en Redis: umbrales por nivel (3 a 6 niveles), mapeo `nivel` → `accion_id`, período y ventana horaria de reentrenamiento, `reentrenamiento_automatico`, email de admin para `notificar_admin`, umbral de aprendizaje y proveedores de IAM (`GET/PUT /config/iam`, máximo 5, `keycloak`/`entra`/`mock`). El client secret de IAM nunca se guarda: cada proveedor referencia por nombre una variable `KEYCLOAK_*` del servidor.

Mapeo de acciones por defecto (`ACCIONES_DEFAULT`): `bajo`/`medio`/`alto` → `alertar`, `critico` → `terminar_y_denegar`.

## Variables de entorno del scoring

| variable | default | efecto |
|---|---|---|
| `SCORING_TERCER_MODELO` | vacío (= `iso`) | `iso`: ISO + novedad; `markov`: suma el perfil Markov (exige `markov_reference.json`); `lstm`: versión 1 |
| `SCORING_ISO_CALIBRACION` | `models/score_hibrido/iso_calibracion.json` | ruta de la calibración de ISO |
| `SCORING_MARKOV_REFERENCE` | `models/score_hibrido/markov_reference.json` | ruta de la referencia Markov |
| `SCORING_DETECTOR_NOVEDAD` | `nivel` (`0` con `lstm`) | `0` apaga, `1` solo informativo, `nivel` puede elevar al piso |
| `SCORING_NOVEDAD_NIVEL_FPR` | 0,05 | FPR objetivo del cuantil móvil (ventana 30 días, mínimo 50 muestras) |
| `SCORING_NOVEDAD_DECAIDA` | apagado | `1`: suma decaída con semivida de 3 días |
| `SCORING_PISO_MARKOV` | vacío | `0`: el anómalo Markov no eleva al piso (solo con `markov`) |
| `SCORING_COLA_CUENTA` | apagado | `1`: cola por cuenta (7 días, ≥ 2 clases), solo lectura |
| `SCORING_UMBRAL_MOVIL` | apagado | `1`: expone un umbral por cuantil móvil en `GET /usuarios/{uid}/score`, informativo |
| `SCORING_CONFIG_CACHE_SEG` | apagado | cache en proceso de las lecturas de config |
| `SCORING_DISABLE_SCHEDULER` / `SCORING_DISABLE_DOCS` | apagado | sin loop de reentrenamiento / sin `/docs` (usadas en la EC2) |
| `SCORING_FAKE_REDIS` | apagado | Redis en memoria (tests) |
| `SCORING_API_KEY` / `SCORING_AGENT_KEY` / `SCORING_ADMIN_KEY` | vacío | tiers de autenticación; sin ellas la API queda abierta |
| `IAM_PROVIDER` | `none` | `mock`, `keycloak` o `none` |

Variables del pipeline offline: `PFI_CORTE_TEMPORAL` (default `2021-08-02`), `PFI_LOW_MEM`, `PFI_DETERMINISTA`, `PFI_CLASIFICACION=comportamiento`, `PFI_ORIGEN_REENTRENAMIENTO=clue`.
