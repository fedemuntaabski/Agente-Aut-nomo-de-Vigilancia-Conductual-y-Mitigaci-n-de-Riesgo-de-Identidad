# Diagnóstico: gaps de preparación AWS no cubiertos por los diagnósticos previos

**Fecha**: 2026-09-10
**Rama**: `analysis/preguntas-migracion-aws`
**Modo**: 100% solo lectura. Sin cambios de código, sin IaC, sin credenciales, sin requests a
servicios externos, sin commits. **Tampoco se corrió ningún build** (`npm run build` escribe
`frontend/dist/`) — lo que dependía de eso se reporta explícitamente como *no verificado*.

**No se está migrando.** Esto es cobertura de terreno para cuando se decida retomar.

---

## Alcance y qué NO se repite

Documentos leídos antes de escribir este:

1. `diagnostico_migracion_aws_20260902.md`
2. `diagnostico_migracion_aws_reentrenamiento_20260902.md`
3. `diagnostico_rf02_tls_agente_api_20260905.md`
4. `preguntas_abiertas_migracion_aws_20260905.md`
5. `diagnostico_mejoras_rendimiento_escalabilidad_seguridad_aws_20260909.md` (el del hallazgo 4.1)
6. `resumen_sesion_3_tareas_20260909.md`

Entre esos seis ya está cubierto de forma extensa, y **nada de eso se repite acá**: inventario de
secrets/env vars y cuáles migran a secret management; TLS agente↔API (RF-02) con sus 3 opciones y la
recomendación de timing; CORS; auth fail-open, passwords default y la admin key horneada en el
bundle; ruta de red agente→API (timeouts, retries, breaker, buffer, cadencia); tabla de timeouts y
colocación (incluido `IAM_TIMEOUT_SEC=1.0`); estado de Docker/compose y el bug de
`VITE_SCORING_API_KEY`; portabilidad del build estático y **la regla de rewrite de `BrowserRouter`**;
la existencia de `/health` y la ausencia de `/healthz`; el gap de arranque productivo (`--reload`,
workers); todo el subsistema de reentrenamiento (scheduler, subprocess, hot-swap, rutas de artifacts,
dataset de 14.8 GB, drift de requirements, ausencia de GPU); los gaps multi-instancia de
`reload_artifacts()` y de la observabilidad in-memory; el pool de Postgres desde tres ángulos; el
costo del trigger de hash chain; breaker/cache negativo de Keycloak; `iam_mock/` como cuarto
componente desplegable (hallazgo 4.1 **y** pregunta 11 de Grupo B — ya satisfecho); y las 11
preguntas abiertas de Grupo B.

Lo nuevo de este documento: **la mecánica de logging**, **el artefacto de build del frontend**, **la
semántica de probe de `/health`**, **la mecánica de secrets en runtime** (no el inventario), **la
zona horaria del scheduler**, y **el bloqueo duro de resolución de paths en la imagen actual**.

Convención de hallazgos: la de `diagnostico_mejoras_..._20260909.md` — `### N.M (Severidad) <título
afirmativo>`, cuerpo con citas `file:line`, cierre `**Recomendación**:`. Los no-hallazgos se
registran como `### N.M Confirmación — no es hallazgo`.

---

## 1. Empaquetado e imagen

### 1.1 (Alta) La imagen `Dockerfile.api` no puede arrancar: `REPO_ROOT` resuelve a `/` y ningún artefacto de modelo existe en ella

`api/app/scoring/artifacts.py:20` calcula `REPO_ROOT = Path(__file__).resolve().parents[3]`, y de ahí
derivan `FEATURE_DIR = REPO_ROOT/"data"/"feature"`, `SCRIPTS_DIR = REPO_ROOT/"scripts"` y
`SCORE_HIBRIDO_MODEL_DIR = REPO_ROOT/"models"/"score_hibrido"`. Localmente `parents[3]` es la raíz del
repo y todo resuelve.

`docker_config/Dockerfile.api` hace `WORKDIR /app` y `COPY api/ .`, así que el módulo queda en
`/app/app/scoring/artifacts.py` y **`parents[3]` = `/`**. Es decir: `FEATURE_DIR = /data/feature`,
`SCRIPTS_DIR = /scripts`, `SCORE_HIBRIDO_MODEL_DIR = /models/score_hibrido`. Ninguno existe en la
imagen — la imagen nunca copia `models/`, `data/feature/` ni `scripts/`.

El fallo es aún más temprano que la carga de artefactos: `artifacts.py:21-26` hace
`sys.path.insert(0, str(SCRIPTS_DIR))` y después `import _audit_common` / `import _score_common` **a
nivel de import del módulo**. Con `/scripts` inexistente, eso es un `ModuleNotFoundError` antes de que
el `lifespan` llegue a correr. Si se resolviera ese import, el siguiente muro es
`load_artifacts()` → `FileNotFoundError` → `raise SystemExit(1)` (`main.py:88-98`), que en ECS produce
una task que sale con código 1 y un servicio en restart loop.

`docker_config/docker-compose.yml` tapa esto con `volumes: - ../api:/app`, un bind mount del árbol de
fuentes: mecanismo puramente local, sin equivalente en AWS.

Esto es distinto del gap ya documentado sobre *dónde viven los artifacts* (bakear en la imagen vs.
disco persistente — Grupo B pregunta 10). Acá el punto es que **la imagen actual no arranca ni
siquiera con los artefactos presentes**, porque el cálculo de paths asume una estructura de repo que
`COPY api/ .` destruye. Es un bug de empaquetado independiente de la decisión de storage.

**Recomendación**: tratar `Dockerfile.api` como no funcional para cualquier prueba real, no como
"punto de partida viable con arreglos moderados" (el veredicto del diagnóstico del 09-05 se refería a
entrypoint/puerto/CMD, que sí son correctos). Antes de la primera prueba en AWS hay que decidir el
layout de la imagen: o se copia el repo completo preservando la profundidad de directorios que
`parents[3]` espera, o `REPO_ROOT` pasa a ser configurable por env var. La segunda opción es
más chica y más explícita, pero toca un módulo del hot path.

### 1.2 (Media) La API depende de dos archivos `.env` en paths relativos fijos, y su ausencia es silenciosa

`api/app/scoring/main.py:16-32` llama `load_dotenv(_ROOT_ENV)` y `dotenv_values(_API_ENV)`, con
`_ROOT_ENV = Path(__file__).resolve().parents[3]/".env"` y `_API_ENV = parents[2]/".env"`. El
comentario documenta bien por qué el path es explícito (un bug de shadowing ya reintroducido una vez,
`sesiones_7.md`).

En un contenedor: ambos archivos están gitignoreados (`.gitignore:72-76`) y **no existen en ninguna
imagen**; y por el mismo cálculo de `parents` de 1.1, apuntarían a `/.env` y `/app/.env`.
`load_dotenv` sobre un path inexistente **devuelve `False` y no loguea nada** (`verbose=True` no se
pasa), y `dotenv_values` devuelve un dict vacío. **No hay chequeo del valor de retorno ni línea de
log**: un contenedor mal configurado no recibe ninguna señal.

La buena noticia, que conviene dejar escrita porque no es obvia: `load_dotenv` usa `override=False`
por default, y el loop de `api/.env` está guardado por `and _key not in os.environ`. **Las env vars
reales del contenedor le ganan al archivo.** O sea inyectar secrets por task-definition / Secrets
Manager funciona correctamente y el `.env` faltante es un no-op inofensivo — *siempre que todas las
variables necesarias se inyecten de verdad*. El modo de falla no es un conflicto, es una ausencia
silenciosa.

**Recomendación**: no intentar meter `.env` en la imagen. Sí agregar, en el arranque, un log
explícito de qué variables críticas quedaron sin valor (hoy `_avisar_modos_degradados()` cubre solo
las de auth y el modo de Redis). Ver 4.1 para el caso concreto más peligroso.

---

## 2. Logging y observabilidad sin filesystem local persistente

Aclaración de alcance: el gap ya documentado (hallazgos 2.2/4.2 del 09-09) es sobre **métricas**
in-memory que no sobreviven a `--workers > 1` ni a múltiples instancias. Esta sección es sobre
**logs**, que es un subsistema distinto y no está cubierto en ningún documento.

### 2.1 (Media) El logging de la API es stdout-only, sin nivel configurable y sin formato estructurado

`api/app/scoring/main.py:46` es la única configuración de logging en todo `api/`:

```python
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
```

Confirmado ausente de `api/` por grep: `FileHandler`, `RotatingFileHandler`, `dictConfig`,
`fileConfig`, cualquier formatter JSON, cualquier `log_config=`/`--log-level`.

Consecuencias específicas de correr en AWS:

- **El nivel está hardcodeado.** No hay `LOG_LEVEL`/`SCORING_LOG_LEVEL` en ningún lado. Poner DEBUG
  en una task requiere cambiar código y redesplegar, no cambiar la task definition.
- **El formato no es parseable por máquina.** En CloudWatch Logs cae como string suelto; un metric
  filter o Logs Insights tendría que regexear. No hay JSON sobre el que filtrar por campo.
- **`%(asctime)s` no lleva zona horaria** y renderiza hora local naive del proceso: en la máquina del
  autor es ART, en un contenedor es UTC. Correlacionar un log de AWS contra los extractos de log que
  ya están pegados en los seis diagnósticos previos desplaza 3 horas sin aviso. (Relacionado con 5.1,
  pero es un problema distinto: acá es legibilidad, allá es comportamiento.)
- **Cada `logger.exception(...)` emite un traceback multilínea** (16 sitios solo en
  `history_store.py`, más `hybrid_service.py:420,443`, `metricas_service.py:90,114`,
  `reentrenamiento_scheduler.py:202`). La ingesta por defecto de CloudWatch es orientada a línea, así
  que cada traceback se parte en N eventos salvo que se configure un patrón multilínea en el log
  driver. Decisión que no existe en localhost, donde el traceback se lee entero en consola.

Vale decir lo positivo: stdout-only **es** la postura correcta para un contenedor (12-factor). El
hallazgo no es "falta un file handler" — es que stdout-only delega por completo la decisión de
retención al colector, y **no hay nada en el repo que especifique ese colector**: ni `--log-config` en
el CMD, ni log driver en el compose, ni grupo de logs ni días de retención declarados en ningún lado.

**Recomendación**: antes del primer deploy, decidir grupo de logs, retención (tiene costo) y patrón
multilínea. El nivel por env var es un cambio de una línea y conviene hacerlo en la misma pasada.

### 2.2 (Media) Los logs de uvicorn y los de la app conviven en el mismo stdout con formatos distintos, y el access log atribuye todo al balanceador

Nada en `api/` toca el logging de uvicorn, así que se usa su `LOGGING_CONFIG` interno, que instala sus
propios handlers **antes** de que se importe el módulo de la app — o sea `basicConfig` de 2.1 no lo
afecta. Resultado: **dos formatos intercalados en el mismo stream**, el de uvicorn
(`%(levelprefix)s %(message)s`, sin timestamp) y el de la app (con timestamp). Un solo metric filter
no puede matchear los dos.

Además, el access log por defecto de uvicorn es
`'%(client_addr)s - "%(request_line)s" %(status_code)s'`, y el CMD del Dockerfile no pasa
`--proxy-headers` ni `--forwarded-allow-ips`. Detrás de un ALB, `client_addr` es la IP privada del
balanceador: **cada línea de access log atribuiría cada request al balanceador**, no al agente que la
originó. Tampoco hay campo de latencia por request, y no se puede agregar sin un `log_config` propio.

**Recomendación**: si se termina usando un balanceador, `--proxy-headers` + `--forwarded-allow-ips` es
el mínimo para que el access log sirva de algo. Un `log_config` unificado resolvería 2.1 y 2.2 juntos.

### 2.3 (Media) No existe request id ni correlación, y el camino de error 400 de `POST /eventos` no loguea nada

Grep case-insensitive sobre `api/` de `X-Request-ID|request_id|correlation|trace`: **cero hits de
aplicación**. Hay exactamente dos middlewares (`main.py:113-118` CORS y `main.py:120-129` el límite de
tamaño de body) y **cero** `@app.exception_handler(...)`.

En `routes.py` (`post_evento`), tres clases de fallo, ninguna atribuible a un request:

1. **`ValueError`/`KeyError` → 400**: `raise HTTPException(...)` y **no se loguea nada**. El 400
   aparece solo en el access line de uvicorn, sin uid, sin motivo. En un stream agregado no se puede
   saber qué evento se rechazó ni por qué.
2. **Cualquier otra excepción → 500 con traceback crudo**, en el logger de uvicorn (formato distinto),
   sin uid ni path. Camino concreto: `get_cached_response` (`dedup_service.py:40-47`) llama
   `get_redis_client().get(...)` sin try/except, así que una caída de Upstash levanta
   `redis.exceptions.ConnectionError`, que no es `ValueError`/`KeyError` y propaga.
3. **Fallos tragados pero logueados dentro de `process_event`**: estos sí llevan `uid`, pero el
   request devuelve **200 OK** igual. Un `POST /eventos` puede responder 200 habiendo fallado en
   persistir a Postgres y en mandar el email al admin, dejando solo un traceback taggeado con `uid=`.

`uid` es el único correlador disponible, y está ausente justamente del camino 400 y del access log.
Con N agentes concurrentes no hay forma de unir un traceback con el request que lo causó.

**Recomendación**: un middleware de request id (~15 líneas, sin dependencia nueva) que lo inyecte en
el contexto de logging cubre los tres casos. Es el cambio de mayor relación valor/esfuerzo de esta
sección. Loguear el 400 antes de levantarlo es una línea.

### 2.4 Confirmación — no es hallazgo: el camino de scoring no escribe al filesystem

Grep de `open(|write_text|write_bytes|to_csv|savefig|tempfile|os.makedirs|mkdir|shutil.|json.dump|
pickle.dump|joblib.dump` sobre `api/`: los nueve `open(...)` de `artifacts.py` son todos de lectura
(carga de modelos), y no hay `matplotlib` en `api/` en absoluto. **El endpoint `POST /eventos` no
escribe nada a disco**: sin archivos temporales, sin exports, sin caché en disco. Eso es genuinamente
container-friendly y conviene decirlo.

Dos matices que no cambian el veredicto: `api/security/crypto.py:19-20` sí hace
`os.makedirs(...)` + `open(path,"wb")`, pero vive en el árbol muerto y no lo importa nadie de
`app/scoring/` (si alguna vez se activa, necesita Secrets Manager, no el filesystem del contenedor).
Y `metricas_service.py` hace `pd.read_parquet(...)` en modo lectura sobre los paths de 1.1.

---

## 3. Frontend: el artefacto de build

Nota: la regla de rewrite de `BrowserRouter` ya está documentada y **no se repite**. Esta sección es
sobre producir y parametrizar el artefacto, que es material distinto.

### 3.1 (Alta) Si falta `VITE_API_URL` en el entorno de build, el bundle se genera "con éxito" y la app queda en pantalla en blanco

`frontend/src/api/client.ts:4`, a nivel de módulo:

```ts
const API_URL = (import.meta.env.VITE_API_URL as string).replace(/\/+$/, '')
```

`import.meta.env` es sustitución textual en tiempo de build, y `vite-env.d.ts:4` la tipa como
`string` no opcional — así que el `as string` es una afirmación que el compilador no puede verificar.
Si la variable no está en el entorno de build, Vite sustituye `undefined` y
`undefined.replace(...)` lanza `TypeError` **en tiempo de evaluación del módulo**: pantalla en blanco,
sin error boundary, sin mensaje, antes de que React monte. No hay fallback, ni default, ni assert de
build.

El detalle que lo vuelve severo: el build **no falla**. Un job de CI que olvide inyectar
`VITE_API_URL` sube a S3 un artefacto "exitoso" y completamente roto.

Y la asimetría es exactamente la contraria a la deseable: `frontend/.env` está gitignoreado, así que
un checkout limpio en CI no lo tiene. `VITE_SCORING_ADMIN_KEY` ausente degrada con elegancia
(`dashboardAuth.ts:15` la trata como opcional) — **la variable peligrosa falla safe**. `VITE_API_URL`
ausente rompe todo — **la variable necesaria falla catastróficamente**.

**Recomendación**: un default o un assert explícito en `client.ts` (una línea) convierte una pantalla
en blanco en producción en un error de build legible. Es barato y elimina toda una clase de fallo de
deploy.

### 3.2 (Media) La URL del backend queda congelada en el bundle: un artefacto no puede servir dos entornos

Grep de `frontend/src/` por `config.json|runtimeConfig|window.__|process.env`: no hay fetch de
configuración al arrancar, no hay `window.__RUNTIME_CONFIG__`, no hay `<meta>` de config
(`frontend/index.html` tiene 13 líneas: charset, icon, viewport, title). Las dos únicas `VITE_*`
leídas son `VITE_API_URL` (`client.ts:4`) y `VITE_SCORING_ADMIN_KEY` (`dashboardAuth.ts:3`);
`vite.config.ts` no lee ninguna.

Consecuencia: **promover un build de staging a producción exige rebuildear, no redesplegar.** Las
salidas —(a) API en el mismo origen detrás de un solo CloudFront/ALB, de modo que `VITE_API_URL` sea
un string vacío relativo; (b) un entrypoint que reescriba un placeholder en el bundle; (c) un
`config.json` leído al boot— todas requieren cambios de código y ninguna existe hoy.

Vale marcar que la opción (a) además volvería irrelevante el manejo de `SCORING_CORS_ORIGINS`
(`main.py:112`), que hoy es una env var congelada en tiempo de import: agregar un dominio de
CloudFront a CORS requiere reinicio.

**Recomendación**: si se elige un solo dominio con la API en el mismo origen, este hallazgo y el de
CORS se cierran juntos y sin código nuevo. Conviene evaluarlo antes que las otras dos opciones.

### 3.3 (Media) `dist/` en disco es 8 días más viejo que el código, y `dev` nunca corre el type-check que el build sí corre

`frontend/package.json:8`: `"build": "tsc -b && vite build"`. `"dev": "vite"` — **sin `tsc`**. O sea
el desarrollo local nunca type-checkea.

`strict` no está seteado en ninguno de los tres `tsconfig*.json` (grep sin resultados), lo cual baja
la vara. Pero sí están activos, en `tsconfig.app.json` y `tsconfig.node.json`:

```json
"noUnusedLocals": true,
"noUnusedParameters": true,
```

Un import sin usar o un parámetro sin usar son **invisibles en `npm run dev` y error duro en
`npm run build`**. Es la causa más común de "anda en mi máquina, falla en el pipeline" en un repo
Vite+TS.

Evidencia de que nadie corrió el build recientemente: `frontend/dist/` está gitignoreado
(`frontend/.gitignore:11`, `git ls-files frontend/dist` vacío) y existe en disco solo como resto de un
build local, con fecha **2026-08-27 13:48**. El archivo más nuevo de `frontend/src/` es de
**2026-09-04 11:13** (`schemas.ts`, `UserDetailPage.tsx`, `UserScoreCard.tsx`), casi 8 días después.
**Tres archivos de fuente nunca pasaron por `tsc -b`.**

**No verificado a propósito**: no se corrió el build, porque escribe `frontend/dist/`. Que el build
pase hoy es una incógnita abierta, no un hecho, y esa incógnita es el primer paso de cualquier
pipeline.

**Recomendación**: correr `npm run build` una vez, a mano, antes de diseñar cualquier pipeline. Es
barato y elimina la incógnita de raíz. (Queda para el autor: implica escribir en el working tree.)

### 3.4 (Baja-media) `base` sin configurar fija el deploy a la raíz del dominio, y no hay ninguna intención de caché declarada

`vite.config.ts` no tiene clave `base`, así que es `'/'`, y `dist/index.html` lo confirma con URLs
absolutas de raíz (`src="/assets/index-DHfSSPPT.js"`). Funciona en la raíz de un bucket o
distribución; **se rompe en cualquier deploy bajo sub-path** (`/dashboard/`, o una regla de path de
ALB que rutee `/ui/*`), porque el browser pedirá `https://host/assets/...` igual. `base` se fija en
tiempo de build: no se puede cambiar después de producir el bundle.

Sobre caché: los assets salen con hash de contenido (`index-DHfSSPPT.js`) pero `index.html` no, y
`frontend/public/favicon.svg` se copia **sin hash** a `dist/favicon.svg`. Eso dicta una política
(`/assets/*` inmutable con TTL largo, `index.html` en `no-cache`, y el favicon en un limbo que se
queda viejo detrás de un TTL largo de CDN) que **no está declarada en ninguna parte del repo**.

**Recomendación**: decidir raíz vs. sub-path antes del primer build de deploy, porque condiciona el
artefacto. La política de caché puede quedar para el momento del deploy.

---

## 4. Health checks y semántica de probe

La existencia de `/health` y la ausencia de `/healthz` ya están cubiertas. Lo que sigue es la
semántica de *probe*, que no está en ningún documento.

### 4.1 (Alta) `/health` devuelve 200 siempre, incluso `degraded` — un balanceador lo vería sano con Redis caído y los modelos sin cargar

`routes.py`, decorador y expresión de estado, verbatim:

```python
@router.get("/health", response_model=HealthStatus)
def health() -> HealthStatus:
    ...
    status = "healthy" if (artefactos_cargados and redis_ok) else "degraded"
```

Sin `status_code=`, sin parámetro `Response`, sin `JSONResponse(status_code=...)`. **`degraded` y
`healthy` son ambos HTTP 200**; la distinción vive solo en el campo `status` del body.

Los health checks de ALB target group y los container health checks de ECS son **por código de
estado**. Un `HealthCheckPath=/health` con el matcher por defecto (200) marca el target como sano aun
con Upstash inalcanzable, los artefactos sin cargar y Supabase caído. AWS no ve `"status":
"degraded"`: ve `200`. Tal como está, el endpoint es un liveness probe que siempre dice que sí, no un
readiness probe.

Peor todavía, **Postgres no participa de la expresión**: `postgres_ok` se calcula y se reporta en el
body, pero no entra en `status`. Supabase pausado da `{"status": "healthy", "postgres_ok": false}`.
Es coherente con el diseño (Postgres es un mirror best-effort, `history_store.py:1-5`), pero
significa que la dependencia que más plausiblemente se rompe en una migración con egress de VPC es
invisible para `status`.

Y `SCORING_FAKE_REDIS=1` también da `healthy`: `_InMemoryRedis.ping()` (`redis_state.py:48-49`)
devuelve `True` incondicionalmente. Una task desplegada por error con esa variable reporta 200
`"healthy"` mientras guarda todo el estado de scoring en memoria del proceso — perdido en cada deploy
y no compartido entre tasks. El único indicio es `redis_modo: "fake"`, otra vez solo en el body.

**Recomendación**: dejar `/health` como está para el dashboard (rompe el frontend si cambia) y agregar
un path estricto separado que devuelva no-2xx cuando `status != "healthy"`, para uso exclusivo del
orquestador. Decidir explícitamente si Postgres y `redis_modo=="fake"` deben degradar *ese* endpoint,
aunque no degraden el actual.

### 4.2 (Media) `/health` hace I/O bloqueante contra dos servicios externos en cada llamada, incluido un `COUNT` sobre una tabla que crece sin límite

Cada invocación hace ocho `Path.exists()`, un round-trip a Redis, y **dos** round-trips a Postgres:
`list_historial_uids` y `contar_eventos_crudos`. Ese último es un `COUNT` sobre `eventos_crudos`, la
tabla que —según su propia entrada de glosario— crece sin retención ni poda.

Como probe de un balanceador cada 5s sobre N targets, eso son 2N queries a Supabase más N pings a
Upstash por intervalo, contra un engine de `pool_size=2, max_overflow=3`. En localhost, con un
dashboard poleando, era barato; como health check de infraestructura es una fuente de carga real
sobre servicios externos de plan chico. Se conecta con el hallazgo 4.3 del 09-09 (límite agregado de
conexiones de Supabase), pero por una vía distinta: allá era el tráfico de eventos, acá es el probe.

**Recomendación**: el endpoint estricto de 4.1 debería ser barato (artefactos + ping a Redis, sin
`COUNT`). Si `/health` se deja expuesto como está, medir su costo antes de fijar el intervalo.

### 4.3 (Media) `/health` es el único endpoint sin autenticación, y expone conteos y el inventario de artefactos

`routes.py` lo marca explícitamente como la única excepción sin auth del proyecto (el docstring de
`/health/metrics` dice que es la excepción y *no* el patrón a replicar). En AWS eso significa que
`/health` queda alcanzable por cualquiera que llegue al balanceador, y filtra
`total_eventos_crudos`, el mapa `detalle` completo de qué artefactos de modelo están presentes, y los
contadores de error. En localhost no era alcanzable desde fuera de la máquina.

`/health/metrics` sí está autenticado (`require_api_key`), así que **no sirve como health check de
ALB** — el balanceador no manda `X-API-Key` y recibiría 401 (o 503 con `SCORING_STRICT_AUTH=1`).

**Recomendación**: restringir `/health` al security group del balanceador/VPC, o aceptar la
exposición conscientemente. Es una decisión nueva que localhost no planteaba.

### 4.4 Confirmación — no es hallazgo: la app no sirve tráfico antes de cargar los artefactos

Todo lo que está antes del `yield` del `lifespan` (`main.py:69-97`) corre **antes de que uvicorn
acepte conexiones**: `_avisar_modos_degradados()`, `load_artifacts()`, `bootstrap_metricas_vigentes()`
y la creación de la task del scheduler. No hay `/ready` ni flag de readiness a nivel ASGI, pero no
hace falta: el propio ciclo de lifespan es la señal. Un `POST /eventos` no puede llegar antes de que
los artefactos estén cargados porque el socket todavía no acepta. **Comportamiento correcto, conviene
dejarlo escrito en positivo.**

Dos matices que no lo invalidan:

- `load_artifacts()` es una llamada síncrona dentro de un `lifespan` async e incluye la carga de un
  modelo Keras (TensorFlow). **Cuánto tarda no está medido en ningún lado del repo**, y es
  exactamente el número que fija el `startPeriod` de ECS y el grace period del health check. No se
  midió acá por la restricción de solo lectura.
- `get_artifacts()` en `routes.py` está **fuera** del `try`, así que si el `RuntimeError` de
  "artefactos no cargados" llegara a darse (por ejemplo con un `TestClient` sin lifespan) sale como
  500 con traceback crudo en vez de un 503 limpio. No es alcanzable bajo uvicorn normal.

---

## 5. Comportamiento dependiente del entorno de ejecución

### 5.1 (Media) La ventana horaria de reentrenamiento se interpreta en hora local del proceso: en un contenedor UTC se corre 3 horas

`reentrenamiento_scheduler.py:151` pasa `datetime.now()` —**naive, hora local del proceso**— a
`debe_reentrenar()`, que la compara contra `ventana_horaria` (`"HH:MM-HH:MM"`). Y `:164` registra la
fila de `historial_reentrenamientos` con `date.today().isoformat()`, también local.

La máquina del autor es ART (UTC-3). Un contenedor Linux corre en UTC salvo configuración explícita.
Una `ventana_horaria` de `"22:00-02:00"`, configurada pensando en "de noche, hora argentina", en AWS
dispara a las 22:00-02:00 UTC = **19:00-23:00 ART**: tres horas corridas, en silencio, sin error. Lo
mismo con la `fecha` registrada, que puede quedar un día corrida para disparos cerca de medianoche.

**Alcance acotado, verificado**: esto afecta **solo** al scheduler de reentrenamiento. El camino de
scoring está a salvo: `features.py:38` convierte el `time` del evento a UTC explícitamente
(`.astimezone(timezone.utc)`) y `schemas.py:42` usa `datetime.now(timezone.utc)`. O sea el cierre de
día, `historial_scores` y el decay **no se desplazan**. Vale decirlo porque la conclusión intuitiva
("la zona horaria está rota en todos lados") sería falsa.

Se conecta con el hecho ya documentado de que `reentrenamiento_automatico` vive en Redis con default
`False` — hoy inerte. Pero como Redis es el mismo Upstash compartido, lo que el autor haya seteado
por última vez desde localhost lo hereda cada task de AWS en su primer arranque: **el comportamiento
del contenedor no está determinado por su task definition**.

**Recomendación**: si el reentrenamiento no migra (que es la decisión vigente), esto es latente y
alcanza con documentarlo. Si alguna vez migra, o si se deja el scheduler corriendo en la API de AWS
aunque no tenga pipeline que ejecutar, fijar `TZ` en la task definition es el arreglo de un renglón;
convertir el scheduler a UTC-aware es el arreglo correcto.

### 5.2 (Media) Con más de una instancia, cada task corre su propio scheduler sin lock ni elección de líder

`main.py:91` arranca `loop_reentrenamiento_periodico()` como `asyncio.Task` en cada proceso. No hay
lock, ni flag, ni elección de líder (ya confirmado por el diagnóstico del 09-02, que verificó que el
único lock del repo es el advisory de la hash chain, a nivel Postgres y por uid).

Con N tasks de ECS, **N schedulers deciden independientemente si corresponde reentrenar**, y cada uno
dispararía su propia cadena de notebooks. `history_store.py:29-32` dice explícitamente que el diseño
asume *"proceso unico sin --workers, sin necesidad de lock"*.

Esto es distinto del gap multi-instancia ya documentado para `reload_artifacts()` (donde el problema
es que solo la instancia que reentrenó ve el modelo nuevo). Acá el problema es *el disparo duplicado*,
aguas arriba de aquel.

Detalle adicional que agrava el caso: el comentario del propio loop dice que dispara de inmediato si
ya corresponde al arrancar, en vez de esperar el primer intervalo — así que un redeploy de N tasks
puede producir N disparos simultáneos en el arranque. Y `_tick()` hace llamadas bloqueantes a Redis y
Postgres desde una corrutina sin `run_in_executor`, o sea bloquea el event loop del proceso que está
sirviendo `/eventos`.

Nota práctica: **hoy esto no puede dispararse** porque `jupyter` no está en `api/requirements.txt`, así
que en un contenedor `create_subprocess_exec("jupyter", ...)` levanta `FileNotFoundError`, que el
handler ancho del loop atrapa y reintenta cada 300s para siempre. O sea el síntoma real en AWS no
sería N reentrenamientos: sería un error recurrente cada 5 minutos en los logs de cada task.

**Recomendación**: si la API va a correr con más de una instancia, el scheduler debería quedar
desactivado por env var en el entorno AWS (decisión explícita, no herencia del valor en Redis). Se
conecta con la pregunta 9 de Grupo B, que pregunta si `reentrenamiento_automatico` queda en `False`
permanentemente — esta sección aporta la razón técnica por la que la respuesta debería ser sí
mientras no haya lock.

---

## 6. Secrets: mecánica en runtime

El inventario de *qué* secrets existen ya está hecho y no se repite. Esto es sobre *cómo* llegan al
proceso y qué pasa cuando faltan.

### 6.1 (Alta) `SUPABASE_DB_URL` ausente: la API arranca bien, sirve 200, y `/health` reporta `healthy`

`history_store.py:20` es `SUPABASE_DB_URL = os.getenv("SUPABASE_DB_URL")` — **sin default y sin
validación**. Queda en `None` y nada se queja en import time. El fallo se difiere a `get_engine()`,
que levanta `RuntimeError("SUPABASE_DB_URL no configurada")`, y ese error se atrapa en dos lugares
diseñados para tragárselo: `_con_fallback_postgres` en `routes.py` y el try/except de cada función de
escritura de `history_store.py` (16 sitios con `logger.exception`).

El resultado en AWS: olvidar `SUPABASE_DB_URL` en la task definition produce una API que **arranca
bien, responde `POST /eventos` con 200, y devuelve `/health` 200 `"status": "healthy"`** — porque
Postgres no entra en la expresión de estado (4.1). Las únicas señales son `"postgres_configurado":
false` en el body y un traceback por evento en el stream de logs.

Es el fallo silencioso de configuración más peligroso de toda la migración: el sistema *parece*
funcionar y pierde todo el historial.

**Recomendación**: es el caso concreto que justifica el log de arranque pedido en 1.2. Idealmente, que
`postgres_configurado` degrade el endpoint estricto de 4.1 — no el `/health` actual.

### 6.2 (Media) `REDIS_URL` tiene default a localhost, así que "no configurado" se disfraza de "no puedo conectar"

`redis_state.py:26`: `REDIS_URL = os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0")`. El default es
**localhost**. En un contenedor no hay Redis ahí, así que una variable sin setear no produce "falta
configuración" sino "no me puedo conectar a un Redis que no existe" — dos diagnósticos muy distintos
para el operador.

`redis.Redis.from_url` es lazy (redis-py no conecta hasta el primer comando), así que el import
funciona y la app arranca. El primer fallo real es el `scan_iter` de `agent_key_configurada()` dentro
de `_avisar_modos_degradados()` durante el lifespan, **sin try/except**, así que el arranque muere con
un traceback crudo en vez de un mensaje claro.

Nota lateral: hay `socket_connect_timeout=5` pero no `socket_timeout` ni política de retry. Una VPC
sin egress hacia Upstash colgaría 5s por intento de conexión en cada camino de request.

**Recomendación**: quitar el default de localhost o validarlo explícitamente al arrancar. Un default
que solo es correcto en la máquina de desarrollo es peor que ninguno cuando el destino es un
contenedor.

### 6.3 (Media) `SCORING_ADMIN_KEY=""` (string vacío) desactiva la auth de admin exactamente igual que si no estuviera

`auth.py:41-43`:

```python
def _configured(name: str) -> str | None:
    value = os.getenv(name)
    return value or None
```

El `value or None` hace que **un string vacío sea idéntico a "sin configurar"**. Un parámetro SSM
vacío o un desliz de templating en la task definition produce `SCORING_ADMIN_KEY=""`, y
`require_admin_key` toma la rama `if admin is None: return` — la dependencia pasa sin chequear nada, y
todos los endpoints admin (`PUT /config/*`, `POST /usuarios/{uid}/reset`, `DELETE /usuarios/{uid}`,
`POST /admin/reload-artifacts`) quedan abiertos.

El fail-open en sí ya está documentado como simplificación consciente y **no es el hallazgo**. Lo
nuevo es que **el string vacío entra por la misma puerta**: en localhost, para llegar a ese estado
había que borrar la variable a mano; en una task definition parametrizada, un valor vacío es un modo
de falla ordinario del pipeline de despliegue.

El escape es `SCORING_STRICT_AUTH=1` (`auth.py:46-47`), que convierte cada fail-open en 503. **No está
seteado en ningún lado del repo** — ni en el compose, ni en el Dockerfile. La postura por defecto de
un contenedor construido desde este repo es completamente abierta. Existe el warning de arranque
(`main.py:50-66`), pero en un grupo de CloudWatch que nadie mira en el momento del deploy es una línea
enterrada bajo tráfico INFO.

**Recomendación**: `SCORING_STRICT_AUTH=1` en la task definition de AWS, para que una
misconfiguración silenciosa se vuelva un 503 ruidoso. Es una env var, no un cambio de código.

### 6.4 (Baja-media) Con `IAM_PROVIDER` en su default, cada evento intenta conectar a `127.0.0.1:8002` dentro del contenedor

Ya está registrado como hallazgo 4.1 del 09-09 y como pregunta 11 de Grupo B; **no se repite el
análisis**. Lo único que se agrega acá es la mecánica exacta: `IAM_PROVIDER` se lee en import time
(`iam_providers.py:185`) *y* la instancia resuelta se memoíza en un global (`_iam_provider`), o sea
está doblemente congelada — cambiarla exige reemplazar la task, no solo reiniciar una conexión.

Detalle nuevo que sí vale registrar: `_keycloak_token_cache_key()` cachea el token de servicio de
Keycloak **en el Redis compartido de Upstash**, no en memoria del proceso. Si alguna vez se usa
Keycloak, un bearer token queda escrito en el mismo Redis que usa la máquina de desarrollo, y rotar
`KEYCLOAK_CLIENT_SECRET` **no invalida el token cacheado** (la clave de caché depende de
`KEYCLOAK_CLIENT_ID`, que no cambia).

**Recomendación**: si se adopta Keycloak, la rotación del secret necesita además un borrado explícito
de esa clave de Redis. Anotarlo ahora evita un debug confuso después.

### 6.5 Confirmación — no es hallazgo: la distinción lazy/import-time de `os.getenv` no ayuda a rotar secrets en AWS

Vale registrarlo porque es una conclusión contraintuitiva. Las keys de auth (`SCORING_API_KEY`,
`SCORING_ADMIN_KEY`, `SCORING_STRICT_AUTH`, `ADMIN_PASSWORD`, `OPERADOR_PASSWORD`) se leen **en cada
request** (`auth.py`), mientras que `SUPABASE_DB_URL`, `REDIS_URL` y las de IAM se leen en import time
y además memoízan su cliente (`_engine`, `_redis_client`, `_iam_provider`).

Podría parecer que las primeras se rotan sin reinicio. **No en un contenedor**: no hay forma de
cambiar el entorno de un proceso en ejecución en ECS. Rotar cualquier secret es reemplazar la task,
sin importar cuándo se lea. La lectura lazy solo importa para el comportamiento de los tests.

Conclusión práctica: no vale la pena refactorizar nada por rotación. Lo que sí vale es asumir que
**toda rotación de secret es un redeploy**, y que las de Postgres/Redis lo son doblemente (env
congelada + cliente memoizado).

---

## 7. Recomendación priorizada — por dónde arrancar

1. **1.1** — la imagen no arranca. Cualquier prueba real en AWS está bloqueada detrás de esto, y es
   independiente de toda decisión de arquitectura. Primero.
2. **6.1 + 6.3 + 4.1 juntos** — misma sesión: son la tríada "el sistema parece sano y no lo está".
   Un endpoint estricto de probe + `SCORING_STRICT_AUTH=1` + un log de arranque de config faltante
   cierran los tres, y ninguno requiere decidir nada de arquitectura.
3. **3.3** — correr `npm run build` una vez a mano. Barato, y elimina la incógnita que bloquea
   cualquier diseño de pipeline. (No se hizo acá por la restricción de solo lectura.)
4. **3.1** — una línea en `client.ts` que convierte una pantalla en blanco en producción en un error
   de build legible.
5. **2.3** — middleware de request id. El mejor valor/esfuerzo de la sección de observabilidad, sin
   dependencias nuevas.
6. **3.2 + CORS** — decidir mismo-origen vs. dominios separados. Es una decisión de arquitectura, no
   una tarea, y conviene tomarla antes de construir el primer artefacto de deploy.
7. **5.1 y 5.2** — latentes mientras el reentrenamiento no migre. Documentados, sin acción inmediata.
8. **2.1 / 2.2 / 3.4 / 4.2 / 4.3 / 6.2 / 6.4** — decisiones necesarias en el momento del deploy, no
   antes.

Las preguntas nuevas que salen de acá y requieren decisión del autor se agregaron al Grupo B de
`docs/general/preguntas_abiertas_migracion_aws_20260905.md` (ítems 12 a 17).
