# Análisis de integración de un IAM real

Rama: `docs/analisis-iam` · Base: `94693ce` · Análisis read-only: no se tocó código, config ni infra.

Convención de fuentes: **[R]** = sale del repo (con archivo/sección). **[S]** = supuesto o conocimiento general sobre un proveedor, **no verificado contra el repo ni contra documentación vigente del proveedor**. Precios, planes gratuitos y límites de proveedores son [S] y deben revisarse antes de decidir.

---

## 1. Resumen ejecutivo y recomendación

**Recomendación única: no integrar un IAM real todavía.** Mantener el adaptador `IAMProvider` + mock como entregable, cerrar la validación en vivo de Keycloak (único pendiente real de RF-28) y resolver los dos huecos de autenticación que sí tienen requerimiento (RNF-03/HU-14) sin agregar un IdP.

Razones:

1. **Lo que el repo exige de IAM ya está cumplido por el adaptador.** RF-28/29/30 y HU-16 piden rol y departamento desde un proveedor IAM vía adaptador con Mock y Keycloak, con cache de 30 min y fail-safe. Verificación: Implementado; Keycloak queda como "requiere verificación en vivo" porque solo se probó con HTTP mockeado [R: `docs/verificacion/00_resumen.md:56-58`].
2. **No hay requerimiento de SSO, OIDC, SAML, SCIM, MFA ni acceso condicional** [R: búsqueda en el reporte de requerimientos; RF-13 incluso descartó la dimensión "rol" en umbrales]. Integrar un IdP completo sería scope nuevo sin respaldo.
3. **El único requerimiento de identidad parcial es RNF-03/HU-14** (login del dashboard con credencial fija, passwords obligatorias en `.env` (defaults rechazados), fail-open, key en `sessionStorage`) [R: `00_resumen.md:66,131`]. Su arreglo mínimo (M6, esfuerzo S) no necesita IdP.
4. **El score UEBA no consume señales de un IdP** y el contrato del evento es invariante [R: CLAUDE.md]. Conectar eventos de login del IdP al scoring obligaría a cambiar contrato y reentrenar: fuera de alcance.
5. **La infra AWS no está lista para un flujo OIDC con redirect HTTPS.** CloudFront está definido pero la distribución no existe en el state; no hay dominio, ACM ni TLS agente→API [R: `infra/README.md:10-11`, `frontend.tf`, `terraform.tfstate`].

Si el evaluador exigiera sesión por usuario real (M2, esfuerzo L), la opción con menor costo marginal es **Keycloak**, porque el adaptador ya existe y sirve en local sin CloudFront. Ver §7.

---

## 2. Requerimientos relevantes

Fuente: `docs/requerimientos/Requerimientos_CasosDeUso_HistoriasUsuario_v7.docx` (v7.1, 3-oct-2026) y estado según `docs/verificacion/00_resumen.md`. El docx no tiene líneas; `¶N` = N-ésimo párrafo del `document.xml`.

| ID | Texto (literal o resumido) | Estado verificado |
|---|---|---|
| RF-02 (¶29) | "El agente debe enviar los eventos … por un canal autenticado, identificándose con una clave propia por agente, y conservarlos en un buffer local cuando la API no esté disponible." | Parcial: sin TLS (RNF-13); sin validación cruzada `agent_id`↔key (hallazgo M1) |
| RF-17 (¶122) | Cambios de política en historial append-only "con … identificador del actor (hash de la clave, no de la persona)". | Implementado; actor = tier de clave, no persona (M2) |
| RF-28 (¶195) | La API consulta a un proveedor IAM el rol y departamento "mediante un adaptador (IAMProvider) con implementaciones Mock y Keycloak, seleccionable por configuración (por defecto desactivado)". | Implementado; Keycloak sin validar en vivo (RVV) |
| RF-29 (¶200) | Respuesta del IAM cacheada (TTL 30 min); ante falla, "el scoring debe continuar sin el contexto IAM (fail-safe)". | Implementado |
| RF-30 (¶205) | Rol y departamento quedan como último valor por usuario y viajan en la respuesta del evento; no se persiste por evento. | Implementado |
| HU-16 (¶474) | "…que el sistema tome el rol y el departamento del usuario desde el IAM de la organización…". | Cumple; Keycloak real sin verificar |
| RNF-03 (¶224) | "Toda operación de configuración debe requerir autenticación de administrador; el dashboard requiere inicio de sesión." | **Parcial**: login con credencial fija (M6) |
| HU-14 (¶464) | Acceso al dashboard y a la configuración requiere autenticación. | Cumple; falla abierto sin `SCORING_ADMIN_KEY` |
| HU-07 (¶425) | Consultar auditoría de cambios, "saber cuándo y qué cambió, y con qué nivel de clave". | Cumple criterios; el título original pedía "quién" (D10) |
| RNF-05 (¶232) | Ante caída de la API o errores de autenticación el agente no se detiene; buffer, reintentos y circuit breaker. | Parcial |
| RNF-09 (¶248) | Eventos crudos con hash chain y validación en ingesta. | Parcial (M4) |
| RNF-13 | TLS. | Fuera de la verificación [R: `diagnostico_rnf13_hu15_iam_20260831.md`] |
| CU-01 (¶276, ¶288) | "El agente está instalado y autenticado ante la API con su clave"; clave rechazada → circuit breaker. | — |
| CU-02 (¶308, ¶318) | "El administrador inició sesión en el dashboard"; sesión o clave inválidas → se rechaza. | — |

**No existen** requerimientos de MFA, SSO, SAML, SCIM, federación ni acceso condicional [R].

Hallazgos de verificación abiertos que tocan identidad [R: `00_resumen.md:126-131`]: M1 (agent_id sin validar, esfuerzo M), M2 (actor = tier, esfuerzo L), M6 (defaults admin/admin, esfuerzo S; passwords por defecto ya rechazadas en `fix/m6-login-defaults`). La propia verificación ofrece para M2 una alternativa sin IdP: corregir el texto de HU-07 (D10, `00_resumen.md:167`).

---

## 3. Estado actual

### 3.1 Mock IAM
- `iam_mock/main.py`: FastAPI standalone, puerto 8002, dataset cargado una vez al arrancar. `GET /health`; `GET /Users/{uid}` → `{id, role, department}`, 404 si no existe. Sin auth. Contrato "pensado para ser intercambiable por un IdP real" (`main.py:36`).
- `iam_mock/dataset.json`: 3 uids (`digital-harlequin-possum-procuratorfiscal`, `obedient-vermilion-lemur-clerk`, `test-uid`).

### 3.2 Adaptador en la API
- `api/app/scoring/iam_providers.py`: `IAMProvider` (Protocol) con `resolve(uid) -> (role, department)`; levanta ante falla y no cachea. Implementaciones: `MockIAMProvider` (GET al mock, timeout 1.0 s) y `KeycloakIAMProvider` (client-credentials → `GET /admin/realms/{realm}/users?username=&exact=true`; lee `attributes.role` y `attributes.department` como **atributos custom**, no roles nativos; token de servicio cacheado en Redis con margen 30 s). Dispatch por `IAM_PROVIDER` ∈ {`mock`, `keycloak`, `none`}; **default `none`**. Azure AD solo en docstring.
- `iam_service.py`: `resolver_rol_departamento(uid)`: con `none` devuelve `(None, None)`; cache `scoring:iam_cache:{uid}` TTL 1800 s; falla cacheada 60 s; atrapa toda excepción.
- Uso: `hybrid_service.py:455-472` (después de `update_state`, no bloquea el enforcement); expuesto en `EventoScoreOut` y `GET /usuarios/{uid}/score`; frontend lo muestra en `UserScoreCard.tsx:62-64`. **No es feature de ningún modelo.** `UsuarioResumen` (listado) no lo expone.
- Keycloak: `docs/general/setup_keycloak_local_iam.md` (sin Docker, `kc.bat start-dev`, client confidencial con service account). Nunca corrió contra instancia real: 16 tests con HTTP mockeado [R: `hu16_iam_adapter_keycloak.md`].

### 3.3 Autenticación de la API (`api/app/scoring/auth.py`)
- Header `X-API-Key`, comparación `hmac.compare_digest`, tres tiers: `require_api_key` (lectura), `require_agent_key` (`POST /eventos`, `POST /usuarios/{uid}/confirmar-accion`), `require_admin_key` (config, reset, delete, reload).
- Agent keys por agente: hash SHA-256 en Redis `scoring:agent_key:{hash}` → `{agent_id, enabled, created_at, label}`; alta/revocación con `scripts/manage_agent_key.py` y log en `historial_agent_keys`. El admin sigue como bypass por env var. Sin validación cruzada `agent_id` (M1).
- Fail-open si no hay keys configuradas; `SCORING_STRICT_AUTH=1` lo convierte en 503 y rechaza passwords por defecto.
- Login del dashboard: `POST /auth/login` con dos usuarios hardcodeados (`admin`, `operador`), passwords `ADMIN_PASSWORD`/`OPERADOR_PASSWORD` obligatorias en `.env` (sin ellas, o con `admin`/`operador`, el login se rechaza siempre; rama `fix/m6-login-defaults`); devuelve la key del tier.

### 3.4 Frontend
- `LoginPage.tsx` → `/auth/login`; key y rol en `sessionStorage` (`lib/dashboardAuth.ts`); gate `ProtectedShell` en `App.tsx`. Roles: `admin` y `operador` (solo lectura en `ThresholdsConfigPage.tsx`). La key viaja como `X-API-Key`.
- `frontend/.env` hornea `VITE_SCORING_ADMIN_KEY` en el bundle (dev); `.env.aws` la deja vacía.

### 3.5 Agente
- Usa `SCORING_AGENT_KEY` (fallback admin). `agent_id` viaja en `params`. Circuit breaker 401/403 (umbral 3). `role` del evento siempre `None`.
- Eventos de sesión: solo `login_successful` (al arrancar el agente) y `logout_occured` (en `KeyboardInterrupt`); **no** refleja logins reales del SO ni de un IdP, y no emite `login_failed`/`login_attempt` aunque `features.py:16` los cuenta en `n_login_events`.

### 3.6 Infra (Terraform)
- us-east-2; EC2 `t3.small` apagada por default (IMDSv2, gp3 30 GB, EIP); SG de ingreso solo desde el prefix list de CloudFront en :8001; S3 deploy + frontend; SSM SecureString (11 parámetros, ninguno de Keycloak/IAM); acceso por SSM, sin SSH.
- **CloudFront**: definido en `frontend.tf` (OAC, 2 functions, distribución con `/*`→S3 y `/api/*`→EC2 por HTTP) pero **la distribución no está en el state** y el README dice "CloudFront no se creó". Sin dominio, ACM, Route53, ALB, WAF.
- `user_data.sh.tftpl` fija `SCORING_STRICT_AUTH=1`, `DISABLE_SCHEDULER=1`, `DISABLE_DOCS=1`; **no** fija `IAM_PROVIDER` (queda `none`; el mock no se despliega).
- Costos de lista sin verificar [R: `infra/README.md:225-241`]: ~USD 6/mes apagada (EBS + EIP), + ~USD 0.0208/h `t3.small` encendida.
- Inconsistencia detectada: README:9 dice `t3.micro`, el código dice `t3.small`.

### 3.7 Diagnóstico previo de alcance
`diagnostico_rnf13_hu15_iam_20260831.md` distingue tres interpretaciones de "integración IAM": (a) SSO/OIDC para el dashboard [esfuerzo alto, requiere IdP real]; (b) enriquecimiento rol/departamento [bajo-medio, mockeable] — **elegida e implementada**; (c) riesgo → IdP para acceso condicional [alto, sin precedente]. Este análisis parte de ahí.

---

## 4. Comparativa

Esfuerzo relativo a este repo: S ≈ horas–1 día, M ≈ varios días, L ≈ 1–2+ semanas. Todas las columnas de proveedor son [S] salvo "Cubre RF-28 hoy" que es [R]. "Dep. AWS/CloudFront" se refiere a lo necesario para el flujo de login web del dashboard, no para el enriquecimiento rol/depto server-to-server.

| Opción | Hosting | Protocolos [S] | Rol/depto para RF-28 (cómo) [S] | Login dashboard (RNF-03) | Dep. CloudFront / AWS pendiente | Esfuerzo | Lock-in [S] | Costo [S] |
|---|---|---|---|---|---|---|---|---|
| **Mock actual** | Local | HTTP propio | Dataset JSON (3 uids) | No | No | — (hecho) | Ninguno | 0 |
| **Keycloak** | Self-host | OIDC, SAML | Atributos custom + Admin REST (**ya implementado**) | Sí (OIDC) | Sí para HTTPS estable en AWS; **no** en local | S (validar RF-28) / M (OIDC dashboard) | Bajo | 0 licencia; cómputo propio (JVM, memoria significativa en una `t3.small` ya ocupada) |
| **AWS Cognito** | Gestionado | OIDC, SAML federado | `custom:role`/`custom:department` leídos con `AdminGetUser` (boto3 + permiso IAM nuevo + provider nuevo) | Sí (hosted UI / OIDC) | Sí: callback HTTPS (localhost aparte); hosted UI sin dominio propio usa dominio de Cognito | M | Medio-alto (AWS) | Tier gratuito por MAU (revisar vigencia) |
| **IAM Identity Center** | Gestionado | SAML/OIDC para apps, SCIM | Atributos de usuario vía Identity Store API | Orientado a acceso de personal a cuentas/apps AWS, no a usuarios finales de una app | Sí; además requiere AWS Organizations | L | Alto | Sin cargo propio |
| **Auth0** | SaaS | OIDC, SAML | `app_metadata` vía Management API (provider nuevo) | Sí | Redirect HTTPS (localhost aparte) | M | Alto | Plan gratuito con límites |
| **Okta** | SaaS | OIDC, SAML, SCIM | Perfil (`title`, `department`) vía Users API (provider nuevo) | Sí | Ídem | M | Alto | Tenant developer / pago |
| **Microsoft Entra ID** | SaaS | OIDC, SAML, SCIM | Graph: `jobTitle`, `department` nativos (provider nuevo) | Sí | Ídem | M | Alto (ecosistema MS) | Tier gratuito de directorio |
| **Authentik** | Self-host | OIDC, SAML, SCIM, LDAP | Atributos de usuario vía API (provider nuevo) | Sí | Ídem Keycloak | M | Bajo | 0 licencia; requiere Postgres+Redis propios |
| **Zitadel** | Self-host o cloud | OIDC, SAML | Metadata de usuario vía API (provider nuevo) | Sí | Ídem | M | Bajo-medio | Cloud con plan gratuito / self-host 0 |
| **Ory (Kratos+Hydra)** | Self-host o cloud | OIDC (Hydra); identidades (Kratos) | `traits` vía Admin API (provider nuevo) | Sí, pero requiere armar UI de login/consentimiento | Ídem | L | Bajo | 0 licencia; más piezas que operar |

Notas:
- Para **RF-28** el único proveedor con provider ya escrito es Keycloak [R]. Cualquier otro suma un `IAMProvider` nuevo (~1 clase + entrada en el dispatch de `get_iam_provider()`, patrón descrito en CLAUDE.md "Extender `IAMProvider`").
- El adaptador devuelve solo `(role, department)`: cualquier IdP con atributos equivalentes encaja sin tocar `iam_service.py` ni el scoring.
- Dex/FusionAuth/Keycloak-derivados no se evalúan: no aportan diferencia para este alcance.

---

## 5. Detalle por opción

Estructura común. **Integración**: cómo entraría. **Agente PEP**: qué cambia (en todos los casos salvo que se indique, **nada**: sigue con su agent key por hash; ningún IdP lo exige y RF-02 ya está resuelto con claves propias). **Frontend**. **Infra**. **UEBA**.

### 5.0 Patrón de integración común (si se decidiera avanzar)
- **Enriquecimiento (RF-28)**: server-to-server, ya resuelto por el adaptador. No requiere validar tokens de usuarios.
- **Login del dashboard (RNF-03, opcional)**: OIDC authorization-code + PKCE desde el SPA; el SPA obtiene un token de acceso del IdP; la API lo validaría contra JWKS del IdP en una dependencia nueva (junto a `require_api_key`/`require_admin_key` en `auth.py`) y derivaría el tier de un claim/grupo (`admin`/`operador`). Hoy esto **no existe**: el cambio es nuevo en `auth.py`, `routes.py` (`/auth/login` pasaría a ser innecesario) y frontend (`LoginPage`, `dashboardAuth.ts`, `client.ts`).
- Esto sí cerraría M2 (actor por persona en `historial_politicas`), pero toca invariantes de auth documentadas en CLAUDE.md y el hash del actor en el historial.

### 5.1 Keycloak
- **Integración**: RF-28 ya hecho (client-credentials + Admin API + atributos custom). Pendiente: correrlo en vivo (`setup_keycloak_local_iam.md`) con 1–3 usuarios con atributos `role`/`department` y contrastar cache y fail-safe (apagar Keycloak y verificar `(None, None)` sin romper `POST /eventos`). Para login dashboard: client público con PKCE + validación JWT en la API.
- **Frontend**: solo si se hace login OIDC.
- **Infra**: en local, nada. En AWS, [S] la `t3.small` (2 GB) comparte hoy RAM con TensorFlow + API; correr Keycloak ahí es riesgo de memoria → instancia aparte (costo) o no desplegarlo. Para HTTPS estable depende de CloudFront/ALB+ACM (pendientes). Agregar a Terraform: parámetros SSM `KEYCLOAK_*` (hoy no existen) y `IAM_PROVIDER=keycloak` en `user_data.sh.tftpl` (hoy ausente; cambiar el user_data reemplaza la instancia).
- **Riesgos**: operar un servicio Java stateful; secreto del client; atributos custom no son roles nativos (semántica distinta, ya documentada).
- **UEBA**: Keycloak genera eventos de login (éxito/fallo) [S], pero nada en el repo los ingesta. Ver §5.10.
- **Esfuerzo**: S (validar RF-28) / M (OIDC dashboard). **Lock-in**: bajo.

### 5.2 AWS Cognito
- **Integración**: user pool con atributos custom `role`/`department`; `CognitoIAMProvider` con `boto3.admin_get_user` (la API en EC2 ya tiene instance profile; habría que sumar permiso `cognito-idp:AdminGetUser`, hoy la política solo tiene `ssm:GetParameter(s)` y `s3:Get/List`). Login: hosted UI/OIDC; la API valida JWT con el JWKS del pool.
- **Infra**: Terraform nuevo (user pool, app client, dominio); la mejor integración con SSM/IAM existentes. Callback HTTPS → depende de CloudFront o de URL estable.
- **Riesgos**: lock-in AWS; `boto3` es dependencia nueva en la API (CLAUDE.md pide minimizar dependencias); el `uid` del monitoreo (`hostname-usuario OS`) **no es** un usuario de Cognito → necesita mapeo uid→username que hoy no existe (aplica a **todos** los IdP, ver §8).
- **Esfuerzo**: M. **Lock-in**: medio-alto.

### 5.3 AWS IAM Identity Center
- Pensado para acceso de personal a cuentas y apps AWS [S]. No encaja como directorio de usuarios monitoreados ni como login de un SPA propio sin una app SAML/OIDC registrada; requiere AWS Organizations (el repo menciona un SCP, o sea que hay una Organization, pero no se verificó que Identity Center esté habilitable [S]). **Esfuerzo L, valor bajo.** Descartado.

### 5.4 Auth0
- Management API para leer `app_metadata`; login OIDC estándar. SaaS externo: secretos nuevos, dependencia de red/cuota del plan gratuito [S]. Mismo mapeo uid→usuario. **M**, lock-in alto. Sin ventaja sobre Keycloak para un PFI que ya tiene el adaptador hecho.

### 5.5 Okta
- Users API (`profile.title/department` [S]). Perfil corporativo clásico; tenant developer limitado. **M**, lock-in alto. Misma conclusión.

### 5.6 Microsoft Entra ID
- Graph expone `jobTitle` y `department` como campos nativos [S]: es el caso donde el provider es más trivial (sin atributos custom). Requiere tenant y app registration; el docstring de `iam_providers.py` ya describe este diseño (el stub se eliminó). Sin tenant real en el proyecto [S: no hay evidencia en el repo], no es validable. **M**.

### 5.7 Authentik / 5.8 Zitadel / 5.9 Ory
- Equivalentes funcionales a Keycloak con otra API [S]. Ninguno tiene provider; cada uno agrega un servicio self-host más. Ory además exige construir las pantallas de login. No aportan nada que Keycloak no cubra para el alcance, y descartan el trabajo ya hecho. Descartados.

### 5.10 Conexión con el scoring UEBA (aplica a todas)
- Hoy: el IdP **no** alimenta el score. Rol/depto son contexto de display; ningún modelo los lee [R].
- Señales posibles (login fallido, MFA, geolocalización, sesión) requerirían: (i) un canal de ingesta nuevo hacia la API (hoy el único es `POST /eventos` del agente), (ii) mapear al vocabulario CLUE-LDS de 44 tipos que usaron los modelos, (iii) o cambiar el contrato y reentrenar. Es la interpretación (c) del diagnóstico y viola dos invariantes de CLAUDE.md (contrato del evento; "ningún componente distinto de la API escribe en Redis/Postgres" no se viola si pasa por la API, pero el feature set sí cambia).
- Lo único realista dentro del contrato: que el agente emita `login_failed`/`login_attempt` desde eventos reales del SO. Eso es captura del PEP, **no IAM**, y no tiene requerimiento hoy.
- La conclusión sobre "Zero Trust" en la defensa se apoya mejor en lo que sí existe: key por agente revocable con circuit breaker (RF-02/RNF-05), historial de claves y auditoría, que en un IdP no integrado.

---

## 6. Crítica: ¿vale la pena un IAM real ahora?

**No.** Argumentos:

1. **Costo/beneficio contra requerimientos.** El único requerimiento de identidad con estado Parcial que un IdP resolvería es RNF-03 (y de rebote M2). Pero RNF-03 puede pasar de Parcial a Implementado sin IdP (§7, MV), y M2 tiene una salida de redacción explícita (D10).
2. **El valor para la defensa ya está en el adaptador**, no en el IdP concreto: patrón Protocol + dos implementaciones + selector por env var + cache + fail-safe, todo testeado. Un segundo provider real no cambia el argumento arquitectónico; cierra un RVV si es Keycloak.
3. **Riesgo operativo desproporcionado.** Cada IdP agrega un servicio, secretos, caminos de fallo en demo y, en AWS, dependencia de componentes que no existen (CloudFront/dominio/ACM). CLAUDE.md prioriza que el sistema permanezca "demo-able" y minimizar dependencias.
4. **El alcance del PFI declara explícitamente** que la auth real queda sin roadmap ("Antes de habilitar autenticación real … no hay roadmap definido"; fail-open como simplificación documentada). Integrar un IdP exige decisión consciente del autor.
5. **Mapeo uid→identidad inexistente.** `uid` = `hostname-usuarioOS` (o el uid del dataset CLUE). Ningún IdP real conoce esos identificadores: hoy el mock resuelve porque su dataset se armó con los mismos uids. Con un IdP real hay que definir cómo se relacionan (SCIM, atributo, convención): decisión de diseño sin requerimiento.
6. **Lo que se ve bien en el papel** (SSO, MFA, SCIM, acceso condicional) no está respaldado por RF/RNF/HU; sumarlo es scope nuevo.

Contra-argumento honesto: si el tribunal evalúa "Zero Trust" estrictamente, la identidad por persona (M2) y el binding key↔agent_id (M1) pesan. M1 (S–M) sí tiene sentido y no necesita IdP.

---

## 7. Plan por fases

### Fase 0 — Mínimo viable (recomendada, sin infra nueva, sin scope nuevo)
Cada punto está respaldado por un requerimiento o hallazgo ya registrado.
1. **Validar Keycloak en vivo** (RF-28/HU-16, RVV): seguir `setup_keycloak_local_iam.md`, probar caché, fail-safe con Keycloak apagado y atributo parcial. Cierra el único pendiente de RF-28. Esfuerzo S. Requiere `IAM_PROVIDER=keycloak` local (nada en AWS).
2. **Documentar el mock como contrato** del `IAMProvider` (ya lo es en código; falta dejarlo explícito en docs si el autor lo quiere). Opcional.
3. **M6 (RNF-03)**: rechazar passwords por defecto también sin `STRICT_AUTH` o dejarlo declarado como limitación. Esfuerzo S. *Es un cambio de código: no se hizo aquí.*
4. **M2 vs. D10**: decidir con el autor entre (a) corregir el texto de HU-07 a "con qué nivel de clave" (esfuerzo mínimo, ya propuesto en la verificación) o (b) sesión por persona (L).
5. **M1** (opcional, M): comparar `agent_id` resuelto de la key con `params.agent_id`. Mejora el argumento Zero Trust sin IdP; CLAUDE.md lo marca como diferido.

### Fase 1 — Completa (condicional: solo si el autor/evaluador exige sesión por persona)
1. Elegir Keycloak (adaptador existente; OIDC local sin CloudFront).
2. Dependencia en la API: validación JWT/JWKS en `auth.py`; claims→tier; mantener `X-API-Key` para agentes y compatibilidad (no romper `ensayo_demo_pep.py`/`demo_exfil.py`).
3. Frontend: login OIDC PKCE; quitar `VITE_SCORING_ADMIN_KEY` del bundle.
4. Auditoría: `actor` = subject del token en `historial_politicas` (cierra M2 y D10).
5. Para AWS: **bloqueado por** CloudFront o ALB+ACM, dominio, hosting de Keycloak (instancia aparte), parámetros SSM `KEYCLOAK_*`, `IAM_PROVIDER` en user_data. Marcar esto como dependiente de soporte/infra pendiente.

### Fuera de alcance (explícito)
- SAML, SCIM, MFA, federación social, acceso condicional, riesgo→IdP (interpretación (c)), ingesta de eventos del IdP al scoring.
- IAM Identity Center, Auth0, Okta, Entra, Authentik, Zitadel, Ory: sin ventaja sobre lo ya implementado.
- TLS agente→API (RNF-13): decisión aparte (ALB+ACM o proxy), no es IAM.
- Cualquier cambio del contrato del evento o del feature set por señales de identidad.

---

## 8. Riesgos

| Riesgo | Impacto | Mitigación |
|---|---|---|
| Keycloak en vivo expone diferencias con el mock (p. ej. atributos como listas, usuario inexistente) | Bajo-medio | Fase 0.1; el fail-safe ya cubre errores |
| IdP real sin mapeo uid→usuario | Alto si se integra | Definir convención antes de cualquier provider real; hoy no hay requerimiento |
| Memoria de la EC2 `t3.small` al sumar Keycloak [S] | Medio | No desplegar en esa instancia |
| Cambiar `user_data` reemplaza la instancia | Medio | Agrupar cambios en un solo `apply` |
| Introducir validación JWT rompe demos con `X-API-Key` | Medio | Mantener ambos mecanismos en Fase 1 |
| Fail-open en el login actual | Alto en entorno real | `STRICT_AUTH=1` (ya fijado en la EC2) + M6 |
| Lock-in con Cognito/Auth0/Okta/Entra | Medio | Mantener la interfaz `IAMProvider` como frontera |
| Dependencia nueva (`boto3`, `python-jose`/`pyjwt`) | Bajo | CLAUDE.md: minimizar dependencias; evaluar si ya hay una disponible antes de sumar |

---

## 9. Supuestos y cosas que no pude verificar

- **Todo lo de proveedores** (protocolos, planes gratuitos, precios, atributos nativos de Graph/Okta/Cognito/Identity Center, requisitos de callback HTTPS, uso de memoria de Keycloak) es [S]: conocimiento general, no leído en documentación vigente ni en el repo. Revisar antes de citar en la defensa.
- **Keycloak nunca corrió contra instancia real** en este repo; sólo tests con HTTP mockeado [R].
- **Requerimientos**: el docx se leyó vía agente de exploración (sin líneas; citas por `¶N`). El texto de RF-27 no se extrajo literal; el resumen de verificación (`00_resumen.md:55,177`) lo cita en la propuesta D20. No es relevante para identidad.
- **Costos de infra** son "precios de lista sin verificar" [R: `infra/README.md:225-241`].
- **CloudFront**: el estado se infiere del `terraform.tfstate` local y el README; no se consultó AWS (las credenciales del MCP de AWS fallaron en esta sesión). Soporte lo está resolviendo según el pedido.
- **Habilitación de IAM Identity Center / AWS Organizations**: no verificada; solo hay evidencia de un SCP restrictivo [R: `infra/README`].
- **No ejecuté nada**: ni tests, ni Keycloak, ni el mock. Todo afirmado sobre comportamiento viene de lectura de código/docs por exploración.
- No auditado: `ml_core/`, `legacy/`, ni la rama `analysis/agent-key-storage`.
- Inconsistencia a corregir por el autor (no afecta la conclusión): `infra/README.md:9` dice `t3.micro`, el Terraform dice `t3.small`.
