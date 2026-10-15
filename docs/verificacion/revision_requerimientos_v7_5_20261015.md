# Revisión del código contra los requerimientos v7.5 — 2026-10-15

Contrasta el repo (HEAD `2e08973`, rama `fix/p1-auth-dedup`) con `docs/requerimientos/requerimientos_v7_5_para_latex.md` y `Requerimientos_CasosDeUso_HistoriasUsuario_v7_5.docx`. Solo lectura sobre el código; lo único que se escribió fue documentación y datos de prueba, ya limpiados (ver §6).

**Niveles de evidencia**: **E** = estático (lectura de código, `archivo:línea`, hecha por 3 revisiones independientes); **S** = suites (pytest, lint, build); **L** = corrida viva local (API + Redis y Supabase reales, agente real); **A** = corrida viva en AWS (EC2, HTTPS, Keycloak). Veredictos: Cumple / Parcial / No cumple / No verificado.

**No se pudo verificar aquí** (el autor no puede correr notebooks ni reentrenar): RF-19 a RF-22 en vivo (solo E + tests), pipeline Fase1-6, camino de promoción con un modelo genuinamente nuevo. Tampoco se abrió el dashboard en un navegador (sin herramienta de navegador en la sesión): RF-16, RF-26, RF-33, RNF-15 y HU-05/12/16 quedan en E + build/lint.

## 1. Resumen ejecutivo

- Suites: API **387 passed** (`.venv`, `SUPABASE_DB_URL=` vacío), agente **177 passed**, frontend `lint` y `build` OK. Con el Python global la API no corre (numpy 2.x: `np.complex_`); hay que usar `.venv`.
- Demo viva: el ciclo captura → decisión → persistencia → enforcement → confirmación → IAM funciona de punta a punta, local y en AWS (detalle §4).
- El md v7.5 declara **33 RF Implementado + 1 Parcial**. La revisión propone **bajar o matizar** varios: RF-01, RF-17, RF-19, RF-23, RNF-01 (con Postgres y Redis reales es otra cosa), RNF-10; y corregir redacciones concretas (CU-01 2b, CU-03 3a, CU-02 paso 5). Ver §3 y §5.
- Hallazgo más importante para la demo: **latencia con infraestructura real**. Local contra Upstash + Supabase: p50 921 ms, p95 1197 ms, p99 1467 ms (n = 300). El p95 de 14,9 ms del md es Redis en memoria sin Postgres; el md lo dice, pero conviene que la demo y el documento no sugieran "tiempo casi real" sin este dato.
- Estado de configuración real compartido (Redis): umbrales **40/60/90** (no 40/70/90) y umbral de aprendizaje **21** (no 20). El requerimiento y la demo hablan de 40/70/90 y 20. Ver §5, D1.

## 2. Pruebas ejecutadas

| Prueba | Resultado |
|---|---|
| `pytest agent/tests` | 177 passed |
| `pytest api/tests` (`.venv`, `SCORING_FAKE_REDIS=1`, `SUPABASE_DB_URL=`) | 387 passed |
| `npm run lint` / `npm run build` | OK; bundle 823 kB (aviso de chunk > 500 kB, ya conocido) |
| `scripts/ensayo_demo_pep.py` (in-process, Redis falso) | OK: bajo → medio → alto (#15) → crítico (#44), `terminar_y_denegar`, confirmación expuesta en `GET /score` |
| `scripts/verify_hash_chain.py` (Supabase real) | "cadena hash intacta en los 14 uid(s)" |
| `scripts/run_regression_test.py` | **No corrido** (ver §7) |

## 3. Matriz RF / RNF / HU

Estado md = lo que declara el v7.5. "Propuesta" solo cuando difiere.

### Agente y scoring (CU-01)

| ID | Estado md | Veredicto | Evidencia | Observaciones |
|---|---|---|---|---|
| RF-01 | Implementado | **Parcial** (propuesta) | E, L | Procesos/apps/red/archivos existen. Pero: lecturas de archivo no generan señal (`collectors.py:33-34`); solo una carpeta vigilada dentro de `DEMO_ROOT`; red solo de procesos con marcador salvo `--network-scope all`; apps = allowlist de 12; denylist y coalescencia descartan ruido; `Debouncer` descarta por ventana de 2 s y tope 180/min. No captura contenido (cumple). |
| RF-02 | Implementado | **Cumple** | E, L, A | Key propia por agente (`manage_agent_key.py alta`), https obligatorio fuera de loopback (verificado: `http://` rechazado con "fuera de loopback ... solo se acepta https://"), buffer JSONL. El bypass por admin key es solo `--allow-admin-key` con la API en loopback, más estricto que el md. |
| RF-03 | Implementado | **Cumple** | E, L | Híbrido 50/50 con cobertura completa; parcial = solo ISO (`w_iso_efectivo=1.0`, visto en vivo). Se mezcla además con baseline personal (no mencionado en RF-03). |
| RF-04 | Implementado | **Cumple** | E | Decay al cerrar día; score provisional dentro del día. Evento con fecha anterior al día en curso no cierra día (no cubierto en el md). |
| RF-05 | Implementado | **Cumple** | E, L | `100.0001` verificado. Umbrales vigentes en Redis: 40/60/90 (D1). |
| RF-06 | Implementado | **Cumple** | E | La regla ve solo `is_anomaly` poblacional (sin blend personal). |
| RF-07 | Implementado | **Cumple** | E, L, A | Mapeo vigente: bajo/medio/alto → alertar, crítico → terminar_y_denegar (L y A). |
| RF-08 | Implementado | **Cumple** | E | 6 acciones en `config_store`. |
| RF-09 | Implementado | **Cumple, con matices** | E | `GET /score` recalcula la explicación desde el agregado en vez de leer la guardada; `write_closed_day` traga errores de Postgres (un día se pierde en silencio); por evento solo hay lo de Redis (30 recientes). |
| RF-10 | Implementado | **Cumple, con matices** | E, L | Confirmación vista en vivo (`last_confirmacion_accion_id=terminar_y_denegar`). Solo confirma las 4 acciones con efecto local, nunca en dry-run, y si el POST falla no se reintenta ni bufferiza. |
| RF-11 | Implementado | **Cumple, con matices** | E, L | Revert real probado, pero `icacls /restore` falló con código 1300 y cayó al respaldo `/remove:d` (quita *todas* las denegaciones del usuario en el árbol). Reanudación de procesos por exe + estado, no por PID. Reversión solo por CLI. |

### Panel y políticas (CU-02)

| ID | Estado md | Veredicto | Evidencia | Observaciones |
|---|---|---|---|---|
| RF-12 | Implementado | **Cumple** | L | Solape → 400 "los rangos deben ser contiguos... (75.0 != 70.0)". Mensaje dice "contiguos" aun para solapes. |
| RF-13 | Implementado (A) | **Cumple (alcance A)** | E, L | <3 y >6 niveles → 422; cambio de conjunto sin acciones → 400. Nombres de nivel cableados: `ACCION_SUGERIDA` (4), `NIVELES_REVOCAN_SESION={"critico"}`, `NOTIF_NIVELES_DEFAULT`: con otros nombres RF-32 nunca cierra sesiones. |
| RF-14 | Implementado | **Cumple** | L | Nivel inexistente y acción inválida → 400 con mensaje específico. |
| RF-15 | Implementado | **Cumple, con matices** | E | Cooldown por uid, no por (uid, nivel): un correo "medio" bloquea 10 min el aviso "crítico". Default `notif_niveles`: solo `medio`. Envío síncrono (SMTP 3 s + Gemini hasta 6 s). Correo no probado en vivo (se usó `--no-notify`). |
| RF-16 | Implementado | **Cumple** | E | Sin navegador. La tabla del listado no tiene columna de historial (hay página aparte); `UsersListPage.tsx:147` usa `colSpan={6}` con 7 columnas. |
| RF-17 | Implementado | **Parcial** (propuesta) | E, L | Auditoría vista en vivo. Es best-effort (sin Postgres el cambio se aplica y no se audita), "append-only" por convención (sin REVOKE), actor = FNV-1a de 32 bits (no hash criptográfico), con keys fijas no se ve el nivel de clave (HU-07 lo pide), y `PUT /config/eventos` y `POST /config/reentrenamiento-log` no se auditan. |

### Ciclo de vida del modelo (CU-03) — sin ejecución en vivo

| ID | Estado md | Veredicto | Evidencia | Observaciones |
|---|---|---|---|---|
| RF-18 | Implementado | **Cumple, con defecto** | E, L | Validaciones 1–365 y `HH:MM-HH:MM` verificadas (400). Un `PUT` sin `ventana_horaria` la borra (mientras `reentrenamiento_automatico` omitido se conserva); acepta ventanas vacías (`10:00-10:00`); la hora es la local del servidor. |
| RF-19 | Implementado | **Parcial** (propuesta) | E | El md dice "desde el último entrenamiento": el export lee toda la tabla `eventos_crudos` sin filtro de fecha. Persistencia best-effort, sin retención. |
| RF-20 | Implementado | **Cumple en código; desactivado en AWS** | E | `SCORING_DISABLE_SCHEDULER=1` en la EC2; `reentrenamiento_automatico=False` hoy. |
| RF-21 | Parcial | **Parcial (coincide)** | E, S | El criterio **no** es "iguala o mejora": promueve con AUC ≥ vigente − 0,02 y FPR ≤ vigente + 0,01. `reload_artifacts()` corre síncrono en el event loop. Camino de promoción real sin ejercitar. Migración `010` pendiente de correr a mano (CLAUDE.md). |
| RF-22 | Implementado | **Cumple, con defectos** | E, L | `POST /config/reentrenamiento-log` devuelve 200 aunque no persista (fecha inválida o Postgres caído). Una carga manual reinicia el reloj del scheduler. **Dejé una fila de prueba `actor=test-rev75` en `historial_reentrenamientos` (append-only, no se puede borrar por API): ver §6.** |

### Cold-start (CU-04)

| ID | Estado md | Veredicto | Evidencia | Observaciones |
|---|---|---|---|---|
| RF-23 | Implementado | **Parcial con auth por agente** (propuesta) | E | Con key individual, un uid nuevo recibe 403 hasta re-provisionar la key con `--uid`; solo es autónomo con admin key o auth apagada. |
| RF-24 | Implementado | **Cumple** | L | Umbral 0 y 1001 → 400; 1, 1000 y 21 → 200. |
| RF-25 | Implementado | **Cumple** | L | Con todos los niveles mapeados a `suspender_proceso`: durante el aprendizaje la acción sale `alertar` en `app_enabled` y `suspender_proceso` solo en `file_created`/`file_deleted`. Atenuación del nivel: ninguna (se informa `alto` y `medio`). |
| RF-26 | Implementado | **Cumple** | E | |
| RF-27 | Implementado | **Cumple** | L | El evento N (N = 21) ya devuelve `en_aprendizaje=false`. |

### IAM (transversal)

| ID | Estado md | Veredicto | Evidencia | Observaciones |
|---|---|---|---|---|
| RF-28 | Implementado | **Cumple** | L, A | Mock: `role=Operador SOC, department=Seguridad` en la respuesta. AWS: `role=Analista, department=Seguridad` desde Keycloak. Entra solo con tests mockeados. |
| RF-29 | Implementado | **Cumple** | E | Falla cacheada 60 s; "uid desconocido" también se cachea 30 min. |
| RF-30 | Implementado | **Cumple** | L, A | Va en la respuesta y queda en el último estado. |
| RF-31 | Implementado | **Cumple** | A | Keycloak: nivel `critico` escrito (`iam_nivel=critico`). Con cadena, solo escribe en el primer proveedor que conoce al uid. |
| RF-32 | Implementado | **Cumple** | A | `iam_sesiones_revocadas=True` al llegar a crítico. Cierre real de la sesión en la consola de Keycloak y OTP en el re-login: **no verificados en esta corrida** (sin navegador ni celular). |
| RF-33 | Implementado | **Cumple, con matices** | L, E | Alta/orden/quitar por `PUT`, tope 5 (400), tipo desconocido (400), auditoría (4 entradas), `probar` OK. `probar` prueba lo **guardado**, no el borrador. El mock ignora el `base_url` que se guarda (usa `IAM_MOCK_URL`). Un `secret_env` con prefijo incorrecto se descarta sin error. **Bug de dashboard**: la auditoría IAM se muestra como `[object Object]` (`AuditoriaPage.tsx:236`). |
| RF-34 | Implementado | **Cumple** | E | Tope de 5 solo en la config de Redis (la cadena de `IAM_PROVIDER` del entorno no lo tiene). |

### No funcionales

| ID | Estado md | Veredicto | Observaciones |
|---|---|---|---|
| RNF-01 | Parcial | **Parcial, con dato nuevo** | Local con Redis y Postgres reales: p50 921 ms / p95 1197 ms / p99 1467 ms (n = 300). Cliente → EC2 por HTTPS: p50 2945 ms / p95 3047 ms / p99 3119 ms (§4.3). El md declara 14,9 / 148,9 ms (Redis en memoria, sin Postgres). |
| RNF-02 | Implementado | **Cumple (evidencia acotada)** | Cifras coinciden con `docs/e75/x3_rnf02.md`; CPU normalizada a 16 núcleos, solo dry-run, sin ráfagas. No re-medido hoy. |
| RNF-03 | Parcial | **Parcial (coincide)** | Verificado: sin key 401, key mala 403. Fail-open si no hay `SCORING_ADMIN_KEY`. Sesión vencida: lecturas dan 401 sin redirección a login. |
| RNF-04 | Implementado | **Cumple** | |
| RNF-05 | Parcial | **Parcial (coincide)** | Breaker verificado en vivo (§4.2). TTL 3 h y tope 20 000 solo editables en código. Tope descarta el evento **nuevo**. Cualquier excepción inesperada mata el agente (sin supervisor). |
| RNF-06 | Parcial | **Parcial (coincide)** | |
| RNF-07 | Implementado | **Cumple** | Config IAM se lee una vez por proceso; el PUT no propaga a otras instancias (ver D7). |
| RNF-08 | Implementado | **Cumple** | Viajan nombres de archivo y renames. |
| RNF-09 | Parcial | **Parcial (coincide)** | Hash chain verificada hoy (14 uid, intacta). Reservados incompletos: faltan `agent_key:`, `iam_cache:`, `iam_keycloak_token:`, `session:` en `RESERVED_UID_PREFIXES`. Límite de 256 KB mira solo `Content-Length`. |
| RNF-10 | Implementado | **Parcial** (propuesta) | Subproceso aparte, pero la API llama a Postgres y a `reload_artifacts()` (TensorFlow) dentro del event loop, y el pipeline compite por CPU en el mismo host. Sin medición de latencia durante un reentrenamiento. |
| RNF-11 | Parcial | **Parcial (coincide)** | Los z-scores son contra la distribución de **entrenamiento**; el correo los presenta como "de lo habitual para este usuario" (inexacto). |
| RNF-12 | Implementado | **Cumple** | Tarea programada `onlogon`, sin servicio ni supervisión. |
| RNF-13 | Implementado | **Cumple** | A: HTTPS válido, `http://` → 308; agente rechaza http fuera de loopback. |
| RNF-14 | Implementado | **Cumple, con huecos** | Dedup (check-then-set) y segundo `update_state` del IAM fuera del control optimista. `ensayo_concurrencia_redis.py` **no corrido**. |
| RNF-15 | Implementado | **Cumple, con matices** | `RiskBadge` único; algunas vistas usan solo color/ícono; la insignia IAM dice "(Keycloak)" fijo. |

### Historias de usuario

| HU | Veredicto | Nota |
|---|---|---|
| HU-01 | Parcial | CA1 vale solo para la cobertura de RF-01. |
| HU-02 | Cumple | |
| HU-03 | Cumple, con matices | Termina solo procesos con marcador en la línea de comandos. Visto en vivo: terminó `demo_exfil` (exit 15) y denegó la carpeta (`(N)`). |
| HU-04 | Cumple, con matices | Revert real probado; ver RF-11. |
| HU-05 | Cumple | |
| HU-06 | Cumple | |
| HU-07 | Parcial | Correo no probado; "nivel de clave" invisible con keys fijas. |
| HU-08 | Cumple, con defecto | Ver RF-18. |
| HU-09 | Parcial | Ver RF-21. |
| HU-10 | Parcial | El dashboard no distingue automático de manual. |
| HU-11 | Cumple | |
| HU-12 | Cumple | |
| HU-13 | Cumple | |
| HU-14 | Cumple (UI) / Parcial por entorno | Gate de UI + fail-open sin admin key. |
| HU-15 | Parcial | Una fila por **día cerrado**, no por evento (CA1 dice "un evento evaluado"). |
| HU-16 | Parcial | CA3 ("rige desde el próximo evento") no se cumple para uids con caché IAM vigente (30 min). |
| HU-17 | Cumple | |

### Casos de uso (flujos)

| Flujo | Veredicto | Nota |
|---|---|---|
| CU-01 principal | Cumple | El correo (paso 7) se envía **antes** de resolver y sincronizar el IAM (paso 4) en el código (`hybrid_service.py:459-496`). |
| CU-01 2a | Parcial | Los veredictos de eventos reenviados desde el buffer se descartan: esa mitigación nunca se aplica. |
| CU-01 2b | **Redacción errónea** | "el agente sigue vigilando y aplicando acciones localmente": sin veredicto del PDP no hay acción posible (PEP/PDP). Vigila y bufferiza; no aplica. Además el breaker abre a los **3** 401/403, y con el breaker abierto cada evento nuevo igual intenta `POST` (verificado en vivo). |
| CU-01 6a | Cumple, con matices | Si falla el POST de confirmación, el fallo no llega a la API. |
| CU-02 paso 5 | **Inconsistente** | Dice "registra la versión"; RF-17 dice "no se numeran versiones". |
| CU-02 3a | Cumple | |
| CU-03 3a | **Redacción errónea** | "no se escribe ningún registro parcial y reintenta": el código escribe siempre la fila de historial tras ejecutar el pipeline (también si falló) y eso bloquea el reintento hasta que pase el período completo. |
| CU-03 precondición | No se chequea | "existen eventos crudos nuevos": el tick no lo verifica. |
| CU-04 | Cumple, con una excepción | Ver RF-23. |

## 4. Corrida tipo demo (bitácora)

Entorno: Windows, `.venv`, Redis (Upstash) y Postgres (Supabase) **reales**; uids de prueba `test-rev75-*`, `test-uid` (mock IAM) y `demo-pfi`. API local `127.0.0.1:8001`; AWS `https://3-147-149-208.sslip.io/api`.

### 4.1 Local

1. `uvicorn app.scoring.main:app --port 8001` desde `api/` con `.venv` → `/health` healthy, `redis_modo=real`, `postgres_ok=true`, `/health/ready` 200.
2. Auth: sin key 401; `PUT` con key mala 403.
3. Config vigente leída antes de tocar nada: umbrales 40/60/90, acciones bajo/medio/alto → alertar y crítico → terminar_y_denegar, aprendizaje 21, reentrenamiento 30 días `02:00-04:00` manual, IAM `none`.
4. CU-04/RF-25 (`test-rev75-nuevo`, `test-rev75-aten`): primer evento `alto` 76,6 en aprendizaje (cold-start, limitación conocida); dedup devuelve la misma respuesta; evento N = 21 sale de aprendizaje; atenuación probada con mapeo temporal (restaurado).
5. CU-02: 9 validaciones de `PUT` (§3), todas rechazan con mensaje; `PUT` válido aplica y `GET` coincide; restauración confirmada con `GET`.
6. Agente real (sin `--dry-run-enforcement`) + `demo_exfil.py --ciclos 14 --vpn RU --vpn-desde-ciclo 4`: medio → crítico 98,5 en el evento `file_created` tras activar el VPN (el `--vpn-desde-ciclo 4` **no** se asienta en `alto` como dice el manual: saltó de `medio` a `crítico`); `ACL previa guardada`, `terminar_y_denegar` ejecutado, `demo_exfil` terminado (exit 15), carpeta con `(N)`; confirmación en `GET /score`. Luego el score decae a `alto` y la acción vuelve a `alertar`.
7. `--revert`: restauró acceso, pero por **respaldo `/remove:d`** porque `icacls /restore` devolvió 1300.
8. `verify_hash_chain.py`: intacta.
9. IAM mock (`/config/iam` hot-reload): rol/depto en el evento de `test-uid`; `probar` OK; 6 proveedores → 400; tipo `ldap` → 400; 4 entradas de auditoría `iam`; restaurado a "sin proveedores" (origen entorno).
10. Latencia: ver §4.3.

### 4.2 AWS

1. `infra/deploy/prender.ps1` (perfil `pfi`) → running, SSM online, `/health/ready` 200 por HTTPS.
2. `GET /health` healthy; `http://` → 308 a https; certificado válido (el cliente verificó TLS).
3. Key admin leída de SSM (la local es otra); `GET /config/iam`: `origen=entorno, iam_provider_env=keycloak`; `POST /config/iam/probar` → ok, 987 ms.
4. `manage_agent_key.py alta test-rev75-agent --uid demo-pfi` → agente con `SCORING_AGENT_KEY` (dry-run) + `demo_exfil.py --ciclos 14` por HTTPS: `crítico` 97,5 y `terminar_y_denegar` (dry-run); `GET /score`: `role=Analista, department=Seguridad, iam_nivel=critico, iam_sesiones_revocadas=true`.
5. `manage_agent_key.py revocar` → el agente recibe 401: *"credencial revocada o invalida"*, **breaker ABIERTO tras 3 × 401** (16:56:20), eventos bufferizados (7 líneas).
6. Limpieza: agente detenido, buffer local vaciado, `--revert` de overrides.

### 4.3 Latencia (`POST /eventos`, n = 300, 20 de calentamiento)

| Entorno | media | p50 | p95 | p99 | máx |
|---|---|---|---|---|---|
| md v7.5 (loopback, Redis en memoria, sin Postgres) | — | — | 14,9 ms | 148,9 ms | — |
| Local → Upstash + Supabase | 970 ms | 921 ms | 1197 ms | 1467 ms | 5102 ms |
| Cliente local → EC2 (HTTPS, CloudFront/Caddy → API → Upstash + Supabase) | 2960 ms | 2945 ms | 3047 ms | 3119 ms | 4374 ms |

La variación entre eventos es mínima en AWS (p50 ≈ p95): el costo es casi constante por evento, típico de sumar viajes de red fijos (cliente → EC2 en us-east-2, y desde la EC2 a Redis y a Postgres), no de cómputo. El "casi tiempo real" del RNF-01 vale para el cómputo del scoring, no para el extremo a extremo con esta topología. Esta medición incluye la distancia cliente (Argentina) → us-east-2; la latencia API → Redis/Postgres dentro de AWS no se separó.

## 5. Faltantes y discrepancias

### Discrepancias entre documentos y código
- **D1 — Config viva ≠ documentada.** Redis (compartido local/AWS) tiene umbrales 40/**60**/90 y aprendizaje **21**; el md, el manual de grabación y CLAUDE.md dicen 40/70/90 y 20. Si la demo cita 70 como frontera `alto`, no coincide. Decidir si se restauran los valores documentados (`PUT`) o se actualiza la documentación.
- **D2 — Cifras de tests.** CLAUDE.md: 353 API / 177 agente; hoy la API da 387.
- **D3 — md ↔ docx v7.5.** Contenido de RF/RNF/HU/CU idéntico salvo: (a) el docx **no tiene la sección "Actores"** (tampoco el md v7.4); (b) los textos de estado de **RF-02 están intercambiados** entre la tabla y la matriz del docx; (c) a la fila v7.4 del Anexo A le falta la última oración; (d) los criterios de aceptación del docx son viñetas (una sola lista, 42 viñetas sin reiniciar), no numerados — en especial los criterios 3 y 4 de HU-16. `cierre_v7_5.md` ya advertía que el docx no se abrió en Word.
- **D4 — CU-01 2b, CU-03 3a, CU-02 paso 5** (ver §3): redacción que el código contradice.
- **D5 — Orden de CU-01**: el correo precede a la sincronización IAM en el código.
- **D6 — Manual de grabación (Escena 2)**: dice que `--vpn-desde-ciclo 4` se asienta en `alto` sin saltar a `crítico` en 10 ciclos; en esta corrida (14 ciclos) pasó de `medio` a `crítico` directo. La variabilidad ya está documentada en el propio manual; no repetir la promesa.
- **D7 — IAM multi-proceso**: `PUT /config/iam` recarga la cadena solo en el proceso que recibe el PUT, y la config de Redis la comparten API local y AWS: `base_url` de un entorno rompe el otro (probado: por eso se restauró de inmediato).
- **D8 — Docs de demo antiguos** (`guion_demo_50porciento_1.md`, `manual_demo_18082026.md`, `puntos_criticos_demo.md`): siguen diciendo "HTTP sin TLS", login `admin/admin`, RF-13 parcial con 4 niveles fijos, `--vpn-desde-ciclo 7`, mapeo `alto → terminar_procesos`. Todo superado. Marcar como históricos.
- **D9 — Comentarios de código** llaman RF-11 a la confirmación de acción (en el md es RF-10).
- **D10 — Entra**: el cierre dice "implementado sin validación en vivo", y el propio `iam_providers.py:245` reconoce que `extensionAttribute1` y los permisos de Graph hay que confirmarlos.

### Bugs / fallas funcionales encontradas
1. `AuditoriaPage.tsx:236`: la auditoría de IAM se muestra como `[object Object]`.
2. `icacls /restore` falla (1300) y el revert cae a `/remove:d`, que borra todas las denegaciones del usuario en el árbol (aviso: el manual de la demo dice que el revert restaura la ACL exacta).
3. `POST /config/reentrenamiento-log` responde 200 sin persistir cuando Postgres falla o la fecha es inválida.
4. `PUT /config/reentrenamiento` sin `ventana_horaria` la borra.
5. `UsersListPage.tsx:147`: `colSpan={6}` con 7 columnas.
6. Sesión del dashboard vencida: lecturas dan 401 sin redirección a login.
7. Tras un `POST /eventos` con el breaker abierto el agente igual reintenta por evento (no reduce el tráfico por evento).
8. Los veredictos de eventos reenviados desde el buffer se descartan (la mitigación de esos eventos no se aplica).

### Faltantes (no implementado o no verificado)
- No verificado en vivo: CU-03 completo (reentrenamiento, promoción, hot-swap), RF-15 correo real (SMTP/Gemini), cierre de sesión real en Keycloak y OTP en re-login, Entra ID, dashboard en navegador, `run_regression_test.py`, `ensayo_concurrencia_redis.py`.
- Migración `010_metricas_modelo_gate_benchmark.sql` pendiente de correr a mano (según CLAUDE.md); sin ella, la escritura de métricas falla en silencio.
- RNF-01 sin criterio numérico definido: ninguna medición lo cumple o incumple.
- Reservados de uid incompletos (RNF-09) y límite de tamaño solo por `Content-Length`.
- Retención de `eventos_crudos`: sin política (deuda conocida).

## 6. Residuos de prueba y estado final

- **Quedan filas que no se pueden borrar por API**: `historial_reentrenamientos` (1 fila `actor=test-rev75`), `historial_politicas` (varias entradas de auditoría de la revisión, todas restauradas a su valor original), `historial_agent_keys` (alta y revocación de `test-rev75-agent`, la key quedó `enabled=false` en Redis) y `eventos_crudos` (eventos `demo-pfi`, `test-rev75-*`, `test-uid`; los `test-*` y `demo-pfi` los excluye `export_clue_combinado.py`). Quien quiera limpiar, hacerlo por SQL a mano.
- Redis: `DELETE /usuarios/` aplicado a `test-rev75-nuevo`, `test-rev75-aten`, `test-rev75-lat` y `test-uid`; `demo-pfi` queda con estado de la demo (crítico) hasta `POST /usuarios/demo-pfi/reset`. Atributo `ueba_risk_level` de `demo-pfi` en Keycloak AWS quedó en `critico` y sin OTP enrolado: correr `scripts/reset_iam_demo.py` antes de la próxima toma.
- Configuración restaurada: umbrales, acciones, aprendizaje, reentrenamiento, IAM (verificado con `GET`).
- Local: API y mock IAM apagados; agente detenido; `C:\PFI_DEMO` con `acl_backup.txt`, `confidencial\`, `event_buffer.jsonl` vacío.
- AWS: ver §8 (apagado al final).

## 7. Qué quedó sin hacer y por qué
- `scripts/run_regression_test.py`: **no terminó** (el autor pidió no volver a correrlo). La primera corrida falló con `401` porque, con las keys definidas en el `.env`, el script no envía `X-API-Key` (hallazgo: el script de regresión no funciona con auth configurada salvo vaciando `SCORING_ADMIN_KEY`, `SCORING_API_KEY` y `SCORING_AGENT_KEY`). La segunda, con auth abierta, estaba recorriendo los replays cuando se cortó por el límite de tiempo; no hay veredicto de paridad offline/online. Pendiente de correr entero.
- `ensayo_concurrencia_redis.py`: no corrido.
- RNF-02 no se re-midió.
- Dashboard: sí se revisó en navegador contra AWS (ver §7bis). Sigue sin verificar el cierre real de sesión/OTP de Keycloak (necesita su consola y el celular).
- Revisión del dashboard **solo en AWS**; no se levantó el frontend local (el autor pidió hacerlo en la nube).
- Faltó el diff de correo real (RF-15) y todo CU-03 en vivo, por la restricción del autor.

## 7bis. Dashboard en navegador (AWS, `https://3-147-149-208.sslip.io`, sesión iniciada por el autor)

| Vista | Resultado |
|---|---|
| Listado de usuarios (11) | Muestra UID, nivel, score, aprendizaje con progreso (p.ej. "En aprendizaje 8/21", "7/21"), acción, cobertura y última actividad (RF-16, RF-26: **Cumple**). |
| Detalle `demo-pfi` | Rol y departamento "Analista · Seguridad" desde Keycloak; badge "IAM: Alto"; score 77,3; texto de "Por qué"; tabla de eventos con explicación legible por evento (HU-05 c2, RNF-11, RF-30: **Cumple**). "Última acción confirmada: —" porque la corrida en AWS fue dry-run. Gráfico histórico vacío ("todavía no hay días cerrados"), como se espera. |
| Atenuación (RF-25) | En la tabla se ve un evento `Crítico` con acción `Alertar` (11:00:50, `app_enabled`) entre eventos críticos con `Terminar y denegar` sobre archivos: es la atenuación en aprendizaje. Consistente con lo medido por API. |
| Alertas | 7 usuarios Alto/Crítico, con acción sugerida. Muestra usuarios de pruebas viejas (197608, `agentid-verify-uid`, etc.). |
| `/umbrales` | Formularios de umbrales, acciones, periodicidad (30 días), ventana, aprendizaje (21), notificaciones, **panel IAM** ("Sin proveedores guardados: rige la variable de entorno IAM_PROVIDER (keycloak)", RF-33/HU-16 c4: **Cumple**) y log de reentrenamientos (RF-22). El log mezcla filas viejas con la de prueba `actor test-rev75`. |
| `/auditoria` | **Bug confirmado**: las entradas de IAM se ven como `proveedores: [object Object] → (ninguno)` (`AuditoriaPage.tsx:236`). El resto de los formularios (umbrales, acciones, aprendizaje, reentrenamiento, notificaciones) se leen bien. La descripción de la página no menciona IAM. |
| `/estado` (ruta probada) | Pantalla vacía con el menú: la ruta correcta es otra (el menú dice "Estado del sistema"); no se evaluó. |

**Hallazgo nuevo (corregido)**: la corrida local con enforcement real terminó el proceso `demo_exfil.py` (exit 15) **antes de su `finally`**, que restaura la configuración de notificaciones, y dejó `notif_niveles.medio = false` (era `true`). Se vio en la auditoría ("Medio: sí → no", sin entrada de vuelta) y se restauró a `true` por API. Consecuencia para la demo: con enforcement real (sin `--dry-run-enforcement`), `demo_exfil.py --no-notify` y `catalogo_acciones.py --no-notify` **no restauran** la config, porque el agente mata al script cuando llega a crítico. Verificar `GET /config/notificaciones` después de cada toma real.

## 8. Cierre
- **Apagado de todo**: API local, mock IAM, agente y test de regresión detenidos; EC2 `i-0b2a6179e41985b60` en estado `stopped` (confirmado por `apagar.ps1`; siguen cobrando Elastic IP y EBS, ~USD 6/mes). No quedaron procesos del proyecto en la máquina.
- **Documentos generados**: este informe y `plan_demo_ajustado_20261015.md`. No se modificó código ni los requerimientos.
- **Pendiente de decisión del autor**:
  1. Restaurar umbrales 40/70/90 y aprendizaje 20 en Redis, o actualizar la documentación (D1).
  2. Qué hacer con los requerimientos propuestos a bajar a Parcial (RF-01, RF-17, RF-19, RF-23, RNF-10) y las 3 redacciones erróneas (CU-01 2b, CU-03 3a, CU-02 paso 5).
  3. Corregir el bug de `AuditoriaPage.tsx:236` y la causa del `icacls /restore` 1300 (¿elevación?).
  4. Resetear `demo-pfi` en Keycloak AWS (`reset_iam_demo.py`) antes de la próxima toma y limpiar a mano las filas de prueba en Postgres (§6).
  5. Repetir con navegador conectado: reiniciar con `claude --continue` y verificar `/chrome`.
