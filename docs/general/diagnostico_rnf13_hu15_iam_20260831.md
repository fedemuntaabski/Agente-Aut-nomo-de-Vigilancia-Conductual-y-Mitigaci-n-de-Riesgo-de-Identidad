# Diagnóstico: RNF-13 (TLS), HU-15/RNF-11 (explicabilidad), integración IAM

Fecha: 2026-08-31
Rama: `analysis/rnf13-hu15-iam-diagnostico`
Tipo: diagnóstico de solo lectura, sin cambios de código. 3 items de alcance nuevo, post-entrega-50%, sin restricción de alcance para esta etapa.

Los 3 ejes se documentan por separado. Sin recomendaciones cruzadas entre ejes.

---

## Eje 1 — RNF-13: canal seguro agente→API (TLS)

### Estado actual

- `agent/api_client.py`: `ScoringClient` usa `requests.Session` estándar. Único header seteado: `X-API-Key`. Ningún `verify=`, `cert=` ni parámetro TLS en ningún punto — ni para forzar ni para deshabilitar verificación. Único parámetro de red pasado es `timeout`.
- `agent/config.py:49`: `DEFAULT_API_URL = "http://localhost:8001"` — default HTTP plano. La URL solo se puede overridear vía `--api-url` (CLI, `agent/main.py:86`), no hay env var dedicada.
- `agent/main.py:250`: única instanciación de `ScoringClient` en todo el agente — confirmado que no hay ningún otro canal HTTP paralelo (`post_event`, `confirmar_accion`, `reset_uid` pasan todos por ahí).
- Nota de mapeo: lo que el pedido llama "RNF-13" corresponde documentalmente a **RF-02** del catálogo formal (`docs/general/requerimientos_funcionales_50porciento.md:38-39`, CU-01): *"El agente debe enviar cada evento capturado a la API mediante un canal seguro y de baja latencia..."*. (El "RF-13" que existe en el repo es otro requisito — catálogo de acciones/alta de reglas, no relacionado a TLS.)

### Esto no es un gap nuevo — es reversión de una decisión de alcance ya tomada

TLS/mTLS agente↔API está declarado **explícitamente fuera de alcance** en múltiples lugares:
- `agent/main.py:21` (docstring): "FUERA DE ALCANCE: TLS mutuo, firma de la respuesta del PDP, tier de API key propio del agente".
- `README.md:422`: "No hay TLS mutuo ni firma de respuestas del PDP."
- `docs/agente/ronda1_agente_cambios.md:12,177` y `ronda2_agente_cambios.md:33`: "Transporte seguro agente↔API (TLS/mTLS) → Fuera de alcance, excluido a propósito" / regla fija "no tocar X-API-Key/TLS/IAM".
- Todos los checklists de cumplimiento (`verificacion_requerimientos_50.md`, `checklist_cumplimiento_50.md`, `checklist_cumplimiento_actual_20260827.md`, `diagnostico_estado_real_20260825.md`, `estado_casos_de_uso.md`) registran RF-02 como "Parcial", gap aceptado por decisión de alcance (filosofía #5 de CLAUDE.md), no bug.

Dato aparte: Redis (Upstash, `rediss://`) y SMTP ya usan TLS en otros tramos del sistema — el hueco es específicamente el tramo agente↔API (y también frontend↔API, mencionado en `docs/general/puntos_criticos_demo.md:10-13`).

### Despliegue actual

- Local/dev: `uvicorn app.scoring.main:app --reload --port 8001` directo (`README.md:223`).
- Docker: `docker_config/Dockerfile.api:10` — mismo Uvicorn directo dentro del contenedor, sin proxy delante.
- Cero menciones en todo el repo a AWS, ALB, API Gateway, CloudFront, Nginx o Caddy — la migración a AWS es contexto nuevo que el autor trae a esta sesión, no algo ya evaluado en el repo.
- Confirmado: sin reverse proxy hoy (`docs/general/relevamiento_validacion_esquema.md:43`).

### Opciones de despliegue AWS que terminan TLS nativamente

Contexto fijo: front + API se mudan a AWS; Redis (Upstash) y Postgres (Supabase) siguen externos, sin mudarse — cualquier opción evaluada solo necesita resolver el tramo público hacia la API (y el front), no tocar la conectividad saliente hacia Redis/Postgres (que ya es TLS de punta a punta vía `rediss://`/`sslmode` de Supabase, sin cambios).

| Opción | Cómo termina TLS | Esfuerzo nuevo | Dependencias nuevas | Impacto en RF-02/RF-03 |
|---|---|---|---|---|
| **ALB + ACM** delante de la API en ECS/Fargate o EC2 | ALB termina TLS con certificado gestionado por ACM (gratis, auto-renovación) | Medio: requiere contenedorizar (ya existe `Dockerfile.api`) o correr en EC2, configurar target group, security groups, Route53 si hay dominio propio | ALB, ACM, Route53 (si dominio propio) | RF-02 pasa a "Cumplido" en el tramo público; RF-03 (resiliencia ante falla de comunicación) no cambia — el agente sigue con su buffer JSONL/reintentos igual, solo cambia el esquema de URL |
| **API Gateway (HTTP API) + dominio propio + cert ACM** delante de la API | API Gateway termina TLS, cert ACM asociado a un custom domain | Medio-alto: requiere integrar API Gateway con el backend (VPC Link si la API no es pública, o integración HTTP directa si lo es), más piezas de configuración que un ALB para este caso de uso simple | API Gateway, ACM, Route53 | Igual que ALB en el resultado, pero más superficie de configuración sin beneficio adicional claro dado que no hay necesidad de throttling/API keys de Gateway (la API ya tiene su propio esquema de auth por header) |
| **CloudFront delante** (de la API o del front, o de ambos) | CloudFront termina TLS en el edge con cert ACM (debe estar en us-east-1) | Medio: sirve bien para el front (assets estáticos, cache), agrega valor limitado delante de una API con lógica de negocio en tiempo real (eventos, scoring) — no es el patrón típico para tráfico agente→API | CloudFront, ACM (us-east-1), posiblemente S3 si el front se sirve como estático | Resuelve TLS igual que las anteriores, pero introduce una capa de cache que hay que asegurarse de no aplicar sobre endpoints de escritura (`POST /eventos`) — mismo resultado con más cuidado necesario |
| **Nginx/Caddy + Let's Encrypt** en una EC2 sola (API y proxy en la misma instancia o instancias separadas) | Caddy: TLS automático out-of-the-box (renueva solo). Nginx: requiere certbot configurado aparte | Bajo si es una sola EC2 (más simple de operar que las opciones gestionadas), pero requiere mantener el proxy vivo (parte de la responsabilidad operativa pasa al autor, no a AWS) | Ninguna dependencia AWS nueva más allá de la EC2 misma; sí depende de mantener Caddy/Nginx actualizado | Igual resultado en RF-02; RF-03 sin cambios. Menor "vendor lock-in" en AWS pero mayor esfuerzo operativo manual (parches, reinicios, monitoreo del proxy) |

Lectura sin comprometerse a una recomendación de implementación (fuera de alcance de este diagnóstico, es mapa de opciones): dado que Redis/Postgres ya quedan fuera de AWS y no hay necesidad de features de Gateway (rate limiting, API keys de AWS, etc. — la API ya resuelve su propia auth), **ALB+ACM** y **Nginx/Caddy en EC2 sola** son las dos opciones con menor sobre-ingeniería relativa al resto de la arquitectura (coherente con filosofía #5 de CLAUDE.md, "no sobre-invertir en robustez productiva sin decisión consciente"). API Gateway agrega complejidad sin beneficio claro para este caso; CloudFront tiene mejor encaje delante del front que de la API.

### Costo del lado del agente

- Cambiar `DEFAULT_API_URL`/`--api-url` de `http://` a `https://` alcanza para que `requests` valide el certificado — `verify=True` es el default de la librería, y ya se confirmó que no hay ningún `verify=False` en `api_client.py` hoy. No hace falta tocar el cliente HTTP para el caso de un certificado válido emitido por una CA pública (ACM, Let's Encrypt).
- Único caso que sí requeriría cambio de código: si se optara por un certificado autofirmado o una CA privada (no aplica a ninguna de las 4 opciones AWS de arriba, todas usan CAs públicas) — ahí sí haría falta pasar `verify=<path-al-CA-bundle>` en `api_client.py`.
- Timeouts (`timeout_sec`, ya existente) no deberían necesitar ajuste solo por agregar TLS — el overhead del handshake TLS es marginal frente a los timeouts ya configurados para llamadas HTTP normales.

### RNF-12 (proceso nativo por dispositivo, sin componente hosteado)

Confirmado explícitamente: ninguna de las 4 opciones de arriba toca el patrón del agente. El cambio completo vive del lado servidor (dónde termina TLS) y en la URL base que el agente usa para hablar con ese servidor. El agente sigue siendo un proceso nativo Windows corriendo en el endpoint del usuario, sin ningún componente del agente movido a la nube — la migración de front+API a AWS es ortogonal a este patrón.

---

## Eje 2 — HU-15/RNF-11: explicabilidad

### Hallazgo que cambia el planteo del pedido: esto ya está implementado

A diferencia de lo que el pedido asume ("hoy sin RF que la cubra" no aplica acá — sí hay algo, y no es solo insumo crudo, es una implementación funcionando), el sistema **ya calcula y expone explicación legible**:

- `api/app/scoring/hybrid_service.py` ya construye, por evento, un bloque de campos XAI: `explicacion` (vía `explainability.py::explicar_features`), `motivo` (texto armado con `construir_motivo()`), `w_iso_efectivo`, `regla_piso_aplicada` (booleano que compara el nivel con y sin piso), `personal_baseline_n`.
- `api/app/scoring/schemas.py:71-101`: `FeatureContribucion(feature, z_score, direccion)` y `EventoScoreOut.explicacion: list[FeatureContribucion] | None`, más los 4 campos XAI adicionales, todos opcionales con default `None` — ya siguiendo el patrón no-breaking de extensión de contrato.
- Frontend: `UserScoreCard.tsx` ya recibe `explicacion` y `motivo`, y renderiza un bloque "Por qué: ..." combinando el motivo con la contribución por feature. `UserDetailPage.tsx` ya pasa esos datos desde `useUserScore(uid)`.
- Documentación dedicada ya existe: `docs/api/xai_y_reentrenamiento.md` (documento completo), y los checklists de cumplimiento (`checklist_cumplimiento_50.md:43`, `verificacion_requerimientos_50.md:93`) marcan **RNF-11 como "Implementado"**.

Esto significa que la pregunta real para el autor no es "cómo construyo explicabilidad desde cero" sino "cuál de los gaps remanentes vale la pena cerrar" (ver debajo). El resto de este eje se reformula en esos términos.

### Qué se calcula hoy que sirve de insumo (y ya se usa)

- `isoforest_service.py`: `decision_function_raw`, `is_anomaly`, `risk_score_iso` (percentil). No calcula feature-importance nativo dentro del propio servicio de scoring — pero `feature_dict_desde(state)` (helper agregado específicamente para XAI) reconstruye las 8 features del día sin reprocesar eventos, y es lo que alimenta la explicación actual vía z-score contra el scaler de entrenamiento.
- `lstm_service.py`: `lstm_risk_user` (percentil de error de reconstrucción acumulado) e `is_anomaly_lstm_user`. El error de reconstrucción es un escalar único por chunk — no hay descomposición por feature de secuencia. `docs/api/xai_y_reentrenamiento.md:300-305` ya documenta esto como limitación conocida: **sin explicación para LSTM**.
- `personal_baseline_service.py`: `_feature_z()` (z-score contra baseline Welford personal por feature) y `personal_risk_percentile()` (agregado RMS→percentil). El detalle por feature del lado personal se calcula pero se descarta — solo sobrevive el agregado. Esto es justamente la pieza que ya existe y que haría falta reexponer si se quisiera "explicación vs. tu propio historial" en vez de solo "vs. población de entrenamiento" (que es lo que hace `explicar_features()` hoy).
- `hybrid_service.py::regla_piso_aplicada()`: ya compara el nivel con y sin piso — el dato de "si la regla de piso disparó y por qué modelo" ya está disponible como booleano expuesto.

### Dónde se registra cada evento (RF-09) y si hay lugar para extender sin romper contrato

- `history_store.py::write_closed_day()`: inserta en `historial_scores` (Postgres) solo `uid, fecha, risk_score_hibrido, nivel_sugerido, cobertura, accion_sugerida` — **sin `explicacion`, sin motivo, sin z-scores**. Confirmado también en `xai_y_reentrenamiento.md:315-317`.
- `history_store.py::write_evento_crudo()` (RF-19): persiste el payload crudo del evento, no el resultado de scoring — no sirve para reconstruir una explicación retroactiva sin reprocesar contra los artefactos vigentes al momento del evento (que además pueden haber cambiado si hubo un reentrenamiento/hot-swap de por medio, ver `metricas_modelo` en CLAUDE.md).
- Conclusión factual: la explicación existe solo **en vivo** (recalculada en cada consulta del estado actual, `routes.py:152-155` para `GET /usuarios/{uid}/score`). No hay explicación histórica persistida — es un gap real, no una limitación de diseño necesaria (el contrato Pydantic ya tolera agregar un campo, `EventoScoreOut` ya lo demuestra con los campos opcionales existentes).

### Enfoques posibles para los gaps remanentes (no para "construir XAI", que ya existe)

1. **Persistir `explicacion`/`motivo` en `historial_scores`**: agregar columna(s) JSONB a la tabla, escribirlas en `write_closed_day()`. Costo bajo (migración simple, mismo patrón append-only ya usado en el resto del repo) — resuelve la falta de explicación retroactiva sin tocar el pipeline de cálculo en vivo. No introduce latencia nueva (el cálculo ya ocurre, solo se persiste lo que ya se calculó).
2. **Explicación para LSTM**: más costoso — requeriría algún mecanismo de atribución sobre el espacio de error de reconstrucción (ej. contribución por feature al error, no solo el escalar agregado). Riesgo de latencia mayor que el enfoque actual de ISO (z-score simple), y menor precedente en el repo (no hay ningún cálculo parcial hoy que sirva de base, a diferencia de ISO). CLAUDE.md ya señala explícitamente que XAI en tiempo real puede introducir latencia — este es el punto donde ese riesgo es más real.
3. **z-score personal en vez de (o además de) poblacional**: la pieza ya existe (`_feature_z` en `personal_baseline_service.py`), solo está descartada tras el agregado RMS. Costo relativamente bajo — es reexponer un cálculo ya hecho, no uno nuevo. Consistente con la limitación ya documentada en `xai_y_reentrenamiento.md:306-310`.
4. (Mencionado por completitud, no evaluado en profundidad porque no hay antecedente en el repo) **SHAP o similar**: el repo señala explícitamente "no hace falta SHAP" como comparación negativa en `explainability.py:3-6` — no hay integración real, y dado el enfoque ya funcional basado en z-score, introducir SHAP sería una re-arquitectura del mecanismo de explicación existente, no una extensión.

### Impacto en el dashboard

- Ya hay un lugar natural: `UserScoreCard.tsx` (detalle por uid) — extenderlo con más campos (ej. explicación LSTM cuando exista) es incremental, no requiere componente nuevo.
- El listado (`UsersListPage.tsx`, alimentado por `UsuarioResumen`) **no** expone explicación hoy — `UsuarioResumen` en `schemas.py` no tiene ese campo. Si se quisiera mostrar algo (ej. un ícono o resumen corto) en el listado, hace falta extender `UsuarioResumen` y el endpoint `GET /usuarios` — hoy alcanza con `GET /usuarios/{uid}/score` para el detalle.
- No hay visualización gráfica (`xai_y_reentrenamiento.md:322-323` lo confirma) — solo texto. Agregar un gráfico (tipo barras de contribución) sería trabajo de frontend puro, sin requerir cambios de la API si el dato ya viaja como lista de `FeatureContribucion`.

---

## Eje 3 — Integración con IAM tradicional

### Acotando el concepto (no hay RF/HU que lo defina hoy)

Confirmado por relevamiento: cero menciones a IAM/IdP/SSO/OIDC/SAML/Azure AD/Okta como requisito real en todo el repo. Todas las menciones existentes son **notas de exclusión de alcance**, nunca una definición positiva de qué se esperaría:
- `README.md:418-421` y `agent/collectors.py:278-281` (docstring de `AppAccessCollector`): mencionan que detectar intentos de acceso a sistemas externos "requeriría integrarse con... IAM", fuera de alcance.
- `docs/agente/arquitectura_agent.md:730-735`, `ronda1_agente_cambios.md:11-12,178`, `ronda2_agente_cambios.md:33,101,156,206`: "no tocar IAM" como regla explícita repetida en varias rondas de cambios del agente; línea 206 de `ronda2` lo deja anotado como "candidato para una tercera ronda si se decide entrar a integración con IAM" — es decir, ya estaba anticipado como una decisión futura, no descartada.

Esto confirma que el trabajo de este eje empieza literalmente por definir el alcance, como ya intuía el pedido. Las 3 interpretaciones planteadas por el autor son efectivamente distintas entre sí y cubren el espacio razonable:

**(a) Delegar autenticación de usuarios humanos en un IdP externo (SSO/OIDC)**
- Problema que resuelve: reemplaza el login actual del dashboard, que hoy es una tabla hardcodeada de 2 usuarios (`auth.py::authenticate()`, passwords desde env vars con default `"admin"`/`"operador"` en modo no-estricto — el propio docstring del código dice "sin base de datos, sin hashing fuerte, sin alta/baja de usuarios").
- Distancia de la arquitectura actual: alta. Requiere reescribir el flujo de login (`frontend/src/pages/LoginPage.tsx`, `dashboardAuth.ts`) para hablar OIDC/SAML en vez de POST directo a `/auth/login`, más lógica nueva en la API para validar tokens de un IdP externo. Es el cambio más invasivo de las 3.
- ¿Necesita IAM real para probarse?: sí, o al menos un IdP de prueba real (Azure AD free tier, Okta dev tenant, Keycloak local) — un mock no demuestra el flujo OIDC real (redirect, token exchange, validación de firma), que es justamente la parte no trivial.

**(b) La API consulta a un IAM externo datos de rol/departamento para enriquecer el contexto del evento**
- Problema que resuelve: llena el hueco ya documentado de "rol"/"departamento" ausente en el dataset (ver abajo) — permitiría, a futuro, reglas o features que consideren rol del usuario monitoreado.
- Distancia de la arquitectura actual: baja-media. El campo `role` **ya existe en el contrato** (`EventoIn.role: str | None`, `schemas.py`), solo que el agente lo hardcodea a `None` siempre (`collectors.py::EventFactory.build`). No requiere tocar el pipeline de scoring en sí (rol no es feature de los modelos hoy, según CLAUDE.md — sería un enriquecimiento de contexto, no un cambio de modelo).
- ¿Necesita IAM real?: no necesariamente — se puede simular con un servicio mock (ej. un JSON estático o endpoint fake que devuelva rol/departamento por uid) para la demo, sin comprometer la arquitectura real de scoring.

**(c) El sistema expone/consume eventos de riesgo hacia un IAM/IdP para acceso condicional**
- Problema que resuelve: cerraría el círculo hacia un caso de uso más "Zero Trust" real (el riesgo calculado influye en decisiones de acceso de otro sistema) — es el más alineado con la ambición declarada del proyecto en su descripción general, pero también el más lejano de lo construido.
- Distancia de la arquitectura actual: alta. Hoy no hay ningún consumidor externo de `nivel_sugerido`/`risk_score_hibrido` fuera del propio dashboard — construir esto requiere tanto exponer un evento/webhook nuevo del lado API como tener (o simular) un IAM capaz de consumirlo y reaccionar, lo cual es doble trabajo nuevo sin precedente en el repo.
- ¿Necesita IAM real?: para probarse de verdad, sí — sin un consumidor real (o al menos un mock razonablemente fiel a cómo un IdP real consumiría esto, ej. vía webhook + política de acceso condicional simulada), es difícil demostrar que "funciona" más allá de loguear que se emitió el evento.

### Campo "rol" en el dataset/contrato — misma limitación que RF-12/RF-13

Confirmado explícitamente, cita literal de `docs/general/requerimientos_funcionales_50porciento.md:75-76`:

> RF-12: "...(Nota de alcance: la dimensión "rol"/"departamento" fue evaluada y descartada para esta entrega, por no existir esa información en el dataset CLUE-LDS ni en el contrato de evento; queda como extensión futura.)"
> RF-13: "(Misma nota de alcance que RF-12: sin dimensión "rol" en esta entrega.)"

Sí, la misma limitación aplica acá: el contrato (`EventoIn.role`) tiene el campo, pero ni el dataset CLUE-LDS ni el agente (`collectors.py`, que lo hardcodea a `None`) lo pueblan hoy. Cualquier interpretación que dependa de "rol" (fundamentalmente la (b)) parte de este mismo hueco ya señalado — no es una limitación nueva de este eje, es la misma ya conocida, ahora relevante para un caso de uso distinto.

### Lectura de viabilidad a escala PFI (sin recomendación de implementación — solo mapa)

- **(b)** es la que menos distancia tiene de lo ya construido y la única que se puede demostrar de forma creíble con un mock simple (no requiere infraestructura de terceros ni reescribir el login) — es la interpretación con menor esfuerzo relativo de las 3.
- **(a)** es factible pero cara: reescribe una pieza que ya funciona (login actual) por una integración más compleja, y para demostrarse de verdad necesita un IdP real de prueba, no un mock — mayor riesgo de consumir tiempo sin que el resultado agregue algo central al objetivo del PFI (que es el scoring de riesgo conductual, no la gestión de identidad en sí).
- **(c)** es la más alineada con la ambición "Zero Trust" de la descripción del proyecto, pero es la más cara y la que menos tiene apoyo en el código existente — sería, en la práctica, construir dos piezas nuevas (emisor + consumidor simulado) para un caso de uso que hoy no tiene ningún precedente ni siquiera parcial en el repo.

---

## Preguntas para el autor (por eje, sin mezclar)

**Eje 1 (TLS/AWS):**
1. ¿La EC2/ALB correría en la misma cuenta/VPC donde eventualmente podrían vivir Redis/Postgres si algún día dejan de ser externos, o se asume que van a seguir siendo externos indefinidamente? Afecta si conviene ya dejar preparada una VPC con salida controlada o si no vale la pena anticiparlo.
2. ¿Ya hay un dominio propio registrado, o hay que contemplar ese costo/tiempo dentro del trade-off de cada opción (ACM requiere validación de dominio)?

**Eje 2 (explicabilidad):**
3. Dado que ya está implementado, ¿cuál de los gaps remanentes es el que realmente le interesa cerrar para la entrega final: (i) explicación para LSTM, (ii) explicación retroactiva/histórica persistida, o (iii) exponerla también en el listado de usuarios? Priorizar uno cambia mucho el esfuerzo — (i) es el más caro y con más riesgo de latencia, (ii) es el más barato.

**Eje 3 (IAM):**
4. ¿La intención real es demostrar la interpretación (b) con datos mockeados (bajo esfuerzo, encaja bien con el resto del proyecto), o hay intención de integrar de verdad contra un IdP de prueba (Azure AD free tier, Okta dev tenant) para alguna de las otras interpretaces? Esto determina si el trabajo es de una sesión o de varias.
