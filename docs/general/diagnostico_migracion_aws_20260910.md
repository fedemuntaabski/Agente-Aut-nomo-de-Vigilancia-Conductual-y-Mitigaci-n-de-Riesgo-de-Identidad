# Diagnóstico: migración frontend + API a AWS vía Terraform

Fecha: 2026-09-10. Sesión de solo lectura — sin cambios de código, sin Terraform, sin commits. Alcance: solo frontend (React/Vite) y API (FastAPI). Redis (Upstash) y Postgres (Supabase) quedan donde están, sin migrar — se documenta acá únicamente cómo la API se conecta a ellos desde afuera.

---

## 1. Frontend (React/Vite)

### Build
- `frontend/package.json:6-11` — script `build`: `tsc -b && vite build` (typecheck completo antes de bundlear, falla el build si hay error de tipos).
- Output dir: no hay `build.outDir` custom en `frontend/vite.config.ts` → default de Vite, `dist/` (confirmado también por `.gitignore` listando `dist`/`dist-ssr`).
- Sin postbuild step. `preview` (`vite preview`) es solo un servidor de preview local de Vite, no server de producción.

### Server-side / SSR
Ninguno. 100% SPA estático post-build:
- Sin SSR, sin `server.ts`/Express, sin Next.js, sin `vite-plugin-ssr`.
- `vite.config.ts` no tiene opciones `build.ssr`/`ssr.*`.
- El `docker-compose.yml` actual corre `npm run dev -- --host` (dev server de Vite) para el frontend — no representa un deploy de producción real, no hay Dockerfile ni servidor estático (nginx, etc.) para servir el `dist/` build.

### Variables de entorno / URLs hacia la API
Solo dos vars, ambas **build-time — horneadas en el bundle de Vite, no runtime-configurables**:

| Var | Uso | Archivo:línea |
|---|---|---|
| `VITE_API_URL` | Base URL de todas las llamadas a la API | `frontend/src/api/client.ts:4` |
| `VITE_SCORING_ADMIN_KEY` | Fallback dev-only de API key admin (X-API-Key), documentado en código como visible en devtools | `frontend/src/lib/dashboardAuth.ts:3,15` |

- Cero URLs/IPs hardcodeadas en `frontend/src` — toda resolución de base URL pasa por `client.ts:4` (`API_URL = import.meta.env.VITE_API_URL`). No hay `window.__ENV__` ni fetch de config en runtime.
- `frontend/.env` (presente en disco, real): `VITE_API_URL=http://localhost:8001`. `frontend/.env.example` usa `127.0.0.1` en vez de `localhost` a propósito (comentario cita latencia de resolución DNS en Windows).
- **Para apuntar a AWS**: alcanza con fijar `VITE_API_URL` a la URL nueva (API Gateway/ALB/App Runner/CloudFront-a-API, lo que se decida) al momento del build y volver a buildear/desplegar el `dist/`. No hay lógica adicional que tocar en código — el único punto de entrada es ese archivo.
- Nota aparte, no bloqueante: `docker_config/docker-compose.yml:51` sigue mandando `VITE_SCORING_API_KEY` (nombre viejo, retirado del código hace varias sesiones) en vez de `VITE_SCORING_ADMIN_KEY` — mismatch ya documentado en `docs/general/auditoria_seguridad_mantenibilidad_frontend.md` obs. 13. Irrelevante para AWS si no se usa ese compose file para el deploy real, pero queda para no repetir el mismo error en Terraform/variables de CI.

### Dependencias clave
React 19.2.7, Vite 8.1.1 (confirmado real, no typo), react-router-dom 7.18.1, @tanstack/react-query 5.101.2, recharts 3.9.2, zod 4.4.3, sonner, lucide-react. Sin axios, sin Next.js, sin nada server-side en las deps.

---

## 2. API (FastAPI)

### Cómo se levanta hoy
- Dev/documentado: `uvicorn app.scoring.main:app --reload --port 8001` (`README.md:219-223`, y docstring de `api/app/scoring/main.py:5`).
- Docker: `docker_config/Dockerfile.api:36` → `CMD ["uvicorn", "app.scoring.main:app", "--host", "0.0.0.0", "--port", "8001"]` — sin `--reload`, sin `--workers`, sin gunicorn en ningún lado del repo.
- Sin Procfile, sin script de arranque propio fuera de estos dos.

### Variables de entorno (todas las encontradas, agrupadas)

**Redis/Upstash:**
- `REDIS_URL` (`api/app/scoring/redis_state.py:26`, default local `redis://127.0.0.1:6379/0`) — en `.env.example` raíz aparece como `rediss://` apuntando a Upstash, confirma que la conexión hacia Upstash es una URL estándar de Redis (con TLS), sin lógica adicional — cualquier runtime en AWS que pueda salir a internet por HTTPS/TLS puede conectarse igual.
- `SCORING_FAKE_REDIS` (flag de stand-in en memoria, solo para tests/dev).

**Postgres/Supabase:**
- `SUPABASE_DB_URL` (`api/app/scoring/history_store.py:20`, conexión SQLAlchemy directa) — mismo patrón: URL de conexión estándar, sin nada AWS-específico necesario del lado API para hablarle. Fallas acá se tragan (never rompe `POST /eventos`), documentado como diseño existente.

**Auth:**
- `SCORING_API_KEY`, `SCORING_ADMIN_KEY`, `SCORING_STRICT_AUTH`, `ADMIN_PASSWORD`, `OPERADOR_PASSWORD`.
- `SCORING_AGENT_KEY` — **ya no se lee del lado API** (desde iteración 2 de auth por agente, resuelve por hash contra Redis). Sigue existiendo como env var del lado agente únicamente.

**SMTP/Gmail:** `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM`.

**LLM:** `GEMINI_API_KEY`.

**IAM:** `IAM_PROVIDER` (default `mock`), `IAM_MOCK_URL`, `KEYCLOAK_BASE_URL`, `KEYCLOAK_REALM`, `KEYCLOAK_CLIENT_ID`, `KEYCLOAK_CLIENT_SECRET`.

**Otras:** `HMAC_SECRET_KEY`, `ANONYMIZATION_SALT` (módulos no integrados igual, pero las vars existen), `SCORING_REPO_ROOT`, `SCORING_CORS_ORIGINS`, `NOTIF_COOLDOWN_SEC`, `SCORING_DISABLE_TIME_WINDOW`.

**⚠ Hallazgo de seguridad a tener en cuenta para la migración** (no se tocó el archivo, solo se leyó su existencia): `api/.env` está presente en disco, gitignored/no trackeado, con valores de aspecto real — `SMTP_USER=fedemunta@gmail.com`, un Gmail App Password de 16 caracteres, y un `GEMINI_API_KEY` poblado. Al migrar, estas credenciales **no deberían** copiarse en texto plano a ningún archivo de Terraform ni a un repo — van a AWS Secrets Manager o SSM Parameter Store, referenciadas por ARN/nombre desde la definición del servicio (ECS task def / App Runner config / lo que se elija).

### Dependencia de filesystem local
La API carga 9 artefactos al arrancar (`api/app/scoring/artifacts.py::_build_artifacts()`), todos anclados a `REPO_ROOT` (overrideable por `SCORING_REPO_ROOT`, ya seteado a `/app` en el Dockerfile):

| Artefacto | Path | Tamaño |
|---|---|---|
| isolation_forest | `scripts/models/isolation_forest.joblib` | ~1.8 MB |
| lstm_autoencoder | `scripts/models/lstm_autoencoder.keras` | ~854 KB |
| lstm_threshold | `scripts/models/lstm_threshold.pkl` | 116 B |
| scaler_isoforest | `data/feature/scaler_isoforest.pkl` | 858 B |
| scaler_lstm | `data/feature/scaler_lstm.pkl` | 641 B |
| type_encoding | `data/feature/type_encoding.pkl` | 943 B |
| config_score_hibrido | `models/score_hibrido/config_score_hibrido.json` | 514 B |
| iso_train_reference | `models/score_hibrido/iso_train_reference.pkl` | ~383 KB |
| lstm_user_mean_error_train_reference | `models/score_hibrido/lstm_user_mean_error_train_reference.pkl` | 1.4 KB |

**Total ~3.1 MB** — memoria/tamaño de instancia no es problema, cualquier instancia mínima alcanza sobrado (el consumo real de RAM en runtime va a estar dominado por TensorFlow cargado en proceso, no por el tamaño de estos archivos en disco).

Startup falla hard (`SystemExit(1)`) si falta cualquiera de estos archivos — el deploy en AWS necesita que `scripts/models/`, `data/feature/` y `models/score_hibrido/` estén disponibles en el filesystem del contenedor/instancia al arrancar. Hoy en Docker se montan como volúmenes read-only en vez de bakearse en la imagen; dado el tamaño trivial, para AWS conviene simplemente bakearlos en la imagen del contenedor (menos piezas móviles que gestionar un volumen/EFS aparte).

Sin logging a disco (solo stream/console, `logging.basicConfig` en `main.py:49`, sin `FileHandler`). `DEMO_ROOT` es un concepto exclusivo del agente PEP local — la API no lo lee ni escribe, no hay nada que compartir en filesystem entre agente y API.

### ¿Necesita correr 24/7?
Sí, con matiz. `lifespan` (`api/app/scoring/main.py:72-100`) arranca `asyncio.create_task(loop_reentrenamiento_periodico())`, que chequea cada `INTERVALO_CHEQUEO_SEGUNDOS=300` (5 min, fijo) si corresponde reentrenar. Un runtime que escale a cero entre invocaciones (Lambda clásica, o cualquier cosa que no mantenga el proceso vivo) directamente no corre ese scheduler mientras esté "apagado".

Dato relevante para decidir: `reentrenamiento_automatico` viene en `False` por default (runtime-configurable, no se activó explícitamente en ningún punto de la documentación relevada) — si el autor elige un modelo "prender solo para demo", el único efecto es que ese scheduler simplemente no corre en los intervalos apagados, sin romper nada más; el resto del sistema (scoring en vivo, enforcement, dashboard) no depende de este loop.

### Red: agente PEP ↔ API
- El agente Windows local le pega a la API por **URL hardcodeada como constante Python**: `DEFAULT_API_URL = "http://127.0.0.1:8001"` (`agent/config.py:52`), overrideable únicamente por argumento CLI `--api-url` (`agent/main.py`) — **no hay env var** para esto.
- La API key del agente sí es env var (`SCORING_AGENT_KEY` o fallback `SCORING_ADMIN_KEY`).
- Solo REST/polling. Cero WebSockets confirmado por grep en todo `api/` y `agent/`.
- **Implicancia para AWS**: apuntar el agente a la API en AWS requiere correrlo con `--api-url https://<dominio-o-endpoint-aws>` en cada invocación, o que el autor decida (fuera de alcance de esta sesión) cambiar el default en código. No es un bloqueante, es un paso operativo a no olvidar.

### CORS
`api/app/scoring/main.py:115-121` — `CORSMiddleware`, `allow_origins` desde `SCORING_CORS_ORIGINS` (coma-separado), default `http://localhost:5173` si la env var no está seteada. Métodos limitados a GET/POST/PUT/DELETE, headers `*`, sin `allow_credentials`. Para AWS: solo hace falta setear `SCORING_CORS_ORIGINS` a la URL real donde quede servido el frontend (CloudFront, S3+CloudFront, lo que se elija) — cambio trivial de una env var, no de código.

---

## 3. Infra actual real (lo que corre de verdad, no lo documentado aparte)

- **Docker confirmado roto/no prioritario**, como ya se sabía: `docker_config/docker-compose.yml:51` manda `VITE_SCORING_API_KEY` (nombre retirado del código), el servicio frontend corre `npm run dev -- --host` (dev server, no build de producción), y no existe Dockerfile para el frontend en ningún lado del repo. Coincide con la obs. 13 de `docs/general/auditoria_seguridad_mantenibilidad_frontend.md:176-180`. Nada de esto se tocó.
- Sí existe una base aprovechable: `docker_config/Dockerfile.api` — Python 3.11-slim, instala `api/requirements.txt`, copia `api/` más los helpers de `scripts/` que necesita (`_audit_common.py`, `_score_common.py`), `CMD uvicorn app.scoring.main:app --host 0.0.0.0 --port 8001`. Sirve como punto de partida real para una imagen destinada a ECS/App Runner/Fargate — con el ajuste ya mencionado de bakear los artefactos de modelo en vez de montarlos como volumen.
- `docker_config/Dockerfile.ml_core` y `Dockerfile.reentrenamiento` también existen pero son de otros subsistemas (`ml_core/`, pipeline de reentrenamiento offline) — fuera del alcance frontend+API de esta migración.
- Sin CI (`.github/workflows` no existe). Sin `Procfile`, `render.yaml`, `fly.toml`, `vercel.json`, `netlify.toml` en ningún punto del repo — no hay ningún otro script de deploy plataforma-específico ya escrito además de estos Dockerfiles.
- `api/requirements.txt`: sin `gunicorn`; `tensorflow`/`numpy`/`scipy` sin pin de versión, con drift confirmado respecto a `scripts/requirements.txt` (que sí pinea, ej. numpy 1.26.4, tensorflow 2.16.1). Riesgo de reproducibilidad de build a tener en cuenta al armar la imagen para AWS — no se corrigió acá, queda fuera de alcance de esta sesión.

---

## 4. Costo/tamaño — encuadre del escenario

Tráfico esperado real: demo ante jurado académico + algunos usuarios de prueba propios. **No** es un escenario de producción con carga real ni usuarios concurrentes a escala. Cualquier diseño de infra en Terraform (próxima sesión) debe optimizarse explícitamente para este caso — priorizar costo mínimo y simplicidad operativa por sobre alta disponibilidad, auto-scaling agresivo o redundancia multi-AZ. Esto también es coherente con la filosofía general del proyecto documentada en `CLAUDE.md` ("simplicidad sobre escalabilidad: prototipo de alcance PFI, no producto en producción").

---

## Preguntas para el autor (sin responder acá — decisión suya)

**a) ¿La API tiene que estar disponible todo el tiempo, o alcanza con "prenderla" para cuando se va a mostrar/usar?**
Afecta directamente la elección entre algo always-on (EC2/Fargate 24/7) vs. algo que escale a cero. Nota ya aclarada arriba: el scheduler de reentrenamiento automático (`loop_reentrenamiento_periodico`) simplemente no corre mientras el proceso esté apagado, y hoy `reentrenamiento_automatico` ya viene en `False` por default — así que "prender para demo" no rompe nada más allá de ese loop.

**b) ¿Ya existe cuenta de AWS creada? ¿Con qué método de facturación (free tier activo o no, tarjeta con límite)?**

**c) ¿Preferencia de región de AWS (latencia específica, o simplemente la más barata)?**

**d) ¿El dominio/URL final necesita ser fijo y propio, o alcanza con la URL que da AWS (CloudFront/App Runner/etc.) para la entrega del PFI?**

**e) ¿Terraform debe vivir como código dentro de este repo (nueva carpeta `infra/` o similar) o preferís que viva aparte?**

---

Fin del diagnóstico. Sesión siguiente (una vez respondidas las preguntas de arriba): diseño de Terraform propiamente dicho — sin código generado en esta sesión.
