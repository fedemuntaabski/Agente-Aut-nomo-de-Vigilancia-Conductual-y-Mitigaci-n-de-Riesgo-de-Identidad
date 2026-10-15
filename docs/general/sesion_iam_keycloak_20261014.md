# Sesión 2026-10-14 — Integración IAM con Keycloak, Escena 7, requerimientos v7.4 y revisión completa

Relevamiento de lo hecho y de lo pendiente, para retomar en otra sesión.

## Contexto

- Presentación final del PFI: **27/10/2026** (no 20/10). La fecha no frena el avance.
- `e75/entrega` = rama del 75 % que se muestra: **no se tocó y no se toca**.
- Todo lo de esta sesión está en la rama **`feature/iam-keycloak-bidireccional`** (creada desde `feature/vista-explicacion-umbral`, HEAD `9667b77`). **Nada está commiteado**: los cambios están en el árbol de trabajo (`git status`).
- Objetivo pedido: que el UEBA se vea como **complemento de un IAM** estándar, que funcione de verdad y quede documentado para grabar la demo.

---

## 1. Qué se hizo

### 1.1 Integración IAM en los dos sentidos (código)

**IAM → UEBA** (ya existía, no se había probado contra Keycloak real): la API lee rol y departamento del usuario desde Keycloak. Ahora validado en vivo.

**UEBA → IAM** (nuevo):
- La API escribe el nivel de riesgo en el atributo `ueba_risk_level` del usuario en Keycloak **cada vez que el nivel cambia** (no en cada evento).
- En `critico`, además **cierra todas las sesiones** del usuario en Keycloak.
- Keycloak, con su propia configuración estándar (sin código propio), exige **OTP en el próximo login** si el riesgo es `alto` o `critico`.
- Si Keycloak no responde, el evento se evalúa igual y la sincronización se reintenta en el próximo evento. Nunca bloquea `POST /eventos`.
- Sin cambio del contrato del evento, del feature set ni de los modelos.

Archivos de código modificados:

| Archivo | Cambio |
|---|---|
| `api/app/scoring/iam_providers.py` | `aplicar_riesgo(uid, nivel, revocar_sesiones) -> bool` en el `Protocol`, en `KeycloakIAMProvider` (PUT del usuario completo con el atributo + `POST /logout`) y en `MockIAMProvider` (no-op, `False`). Helper `_buscar_usuario` compartido con `resolve`. Constante `ATRIBUTO_RIESGO`. |
| `api/app/scoring/iam_service.py` | `sincronizar_riesgo_iam()` (fail-safe, devuelve `True` solo si quedó escrito) y `NIVELES_REVOCAN_SESION = {"critico"}`. |
| `api/app/scoring/redis_state.py` | Campo `UserScoringState.last_iam_nivel` (+ deserialización tolerante). |
| `api/app/scoring/hybrid_service.py` | Llama a la sincronización fuera de `_mutate`, solo si el nivel cambió respecto de `last_iam_nivel`. |
| `api/app/scoring/schemas.py`, `routes.py` | `GET /usuarios/{uid}/score` expone `iam_nivel` e `iam_sesiones_revocadas`. |
| `frontend/src/components/UserScoreCard.tsx`, `pages/UserDetailPage.tsx`, `types/schemas.ts` | Badge con llave **"IAM: {nivel} · sesiones cerradas"** al lado del nivel, mismo color. Solo aparece si Keycloak realmente guardó el nivel. |
| `api/tests/test_iam_providers.py`, `test_iam_service.py`, `test_iam_eventos.py` | Tests nuevos de todo lo anterior. |

### 1.2 Keycloak reproducible y herramientas de demo

- **`iam_keycloak/realm-ueba-demo.json`**: realm `ueba-demo` listo para importar. Trae:
  - client `scoring-api` (secret de demo fijo, solo local);
  - usuarios `demo-pfi`, `analista-1`, `analista-2` (password `Demo-1234`) con rol y departamento;
  - user profile: rol, departamento y nivel de riesgo visibles para el usuario pero **solo editables por el admin** (el servidor rechaza la autoedición, verificado);
  - flujo de login `browser-ueba` con OTP condicionado por `ueba_risk_level`;
  - pantallas en español.
- **`iam_keycloak/README.md`**: cómo levantar Keycloak, variables de entorno, usuarios, límites.
- **`scripts/reset_iam_demo.py`**: deja a un usuario de Keycloak como al principio de la escena (sin nivel de riesgo, sin OTP, sin sesiones). Hace falta porque el reset de la API no toca Keycloak.
- Keycloak 26.8.1 instalado en `C:\keycloak-26.8.1` (zip en `C:\keycloak-dl`). Java 21 ya estaba instalado.

### 1.3 Escena 7 del manual de grabación

- `docs/general/manual_grabacion_6_escenas.md`: nueva **Escena 7 — Integración con el IAM (Keycloak)** con preparación, preflight por toma, guion de 6 pasos con narración, respuestas para el evaluador, limitaciones y limpieza. También se sumó el badge IAM a la tabla de "qué muestra el dashboard".
- **Ensayada de punta a punta** con agente real, `demo_exfil.py`, dashboard y consola de Keycloak en navegador. Comando validado: `demo_exfil.py --ciclos 14 --vpn RU --vpn-desde-ciclo 4`. Resultado:

```
bajo → medio → alto (score 76.5, ~17 s, sesiones = 1)
     → critico (score 92.8, sesiones = 0: Keycloak cerró la sesión) → alto
```
  F5 en la consola de Keycloak → vuelve al login; al re-loguear, Keycloak pide configurar el OTP (QR). `analista-1`, sin riesgo, entra sin OTP.

### 1.4 Documentación actualizada

- `CLAUDE.md`: bullet nuevo "IAM bidireccional, UEBA → IAM".
- `.env.example`: variables de Keycloak con los valores del realm de demo.
- `docs/general/setup_keycloak_local_iam.md`: apunta al realm importable.

### 1.5 Requerimientos v7.4

En `docs/requerimientos/` (v7.3 intacto):
- `Requerimientos_CasosDeUso_HistoriasUsuario_v7_4.docx`, `requerimientos_v7_4_para_latex.md`, `cierre_v7_4.md`.
- **RF-31** (informar nivel al IAM), **RF-32** (cerrar sesiones en crítico), **HU-17**, RF-28 validado en vivo, CU-01, matriz, resumen (32 RF: 31 Implementados, 1 Parcial), Anexo A.
- Se corrigió además que el `.docx` v7.3 no tenía la revisión del 2026-10-10 que sí estaba en el `.md` (RF-02, RNF-01, RNF-02, RNF-13). Ahora docx y md coinciden.

### 1.6 Revisión completa del sistema

`docs/analysis/revision_completa_20261014.md`: hallazgos con evidencia verificada y prioridad (P0/P1/P2) en demo, seguridad, API, modelos, frontend, IAM y repositorio. Solo lectura: no se corrigió nada de lo que lista.

### 1.7 Verificación hecha

- `pytest api/tests`: **361 pasan**.
- `npm run lint` y `npm run build` del frontend: OK.
- Realm reimportado en limpio desde el archivo: OK.
- Ensayo de la Escena 7 completo (ver 1.3). Se revirtieron los overrides de país/IP que deja el ataque y se cerraron agente, API y monitores del ensayo.
- **No se corrió**: `scripts/run_regression_test.py` (no se tocó el cálculo del score) ni `scripts/ensayo_demo_pep.py`.

---

## 2. Estado del entorno al cerrar

- Cambios **sin commit** en `feature/iam-keycloak-bidireccional`.
- Keycloak quedó corriendo en segundo plano y probablemente se cierre con la sesión. Los datos (realm, usuarios) persisten en `C:\keycloak-26.8.1\data`. Para volver a levantarlo (PowerShell):
  ```
  $env:KC_BOOTSTRAP_ADMIN_USERNAME="admin"; $env:KC_BOOTSTRAP_ADMIN_PASSWORD="<elegir>"
  C:\keycloak-26.8.1\bin\kc.bat start-dev --import-realm
  ```
  (con `realm-ueba-demo.json` copiado en `C:\keycloak-26.8.1\data\import\`; si el realm ya existe, el import se saltea).
- El `.env` de la raíz **no** tiene todavía `IAM_PROVIDER=keycloak` ni las `KEYCLOAK_*`: agregarlas para la Escena 7 (ver `iam_keycloak/README.md`).

---

## 3. Qué queda pendiente

### Avance 2026-10-15 (sin commitear)

- Hecho: pendiente 1 (ya commiteado: `d2c0d77`, `69b14c0`); 2 (mapeo y Escena 2 adaptados a `alto→alertar`, `crítico→terminar_y_denegar`, `--ciclos 14`); 3 (rutas `.\.venv\Scripts\python.exe`); 4 (auth no-ASCII, `POST /config/auditoria` borrado, TTL de dedup; en rama `fix/p1-auth-dedup`, 362 tests pasan); 5 ("sin reportar" en `UsersListPage`, `lint` y `build` OK); 6 (CLAUDE.md y glosario).
- Falta: reensayar Escena 2 y Escena 7 con celular (7, 8 del listado de abajo), limpiar a mano las claves `scoring:dedup:*` viejas sin TTL, y los puntos locales del autor (`.env`, `frontend/.env`).

### Avance 2026-10-15 (2ª tanda, commiteado en `fix/p1-auth-dedup`)

- **Código** (380 tests pasan con `SUPABASE_DB_URL=`; `lint`/`build` del frontend OK): (a) la key del cache del token de Keycloak incluye hash de `base_url+realm` (la API local y la de AWS comparten Redis); (b) `KeycloakIAMProvider` por instancia; (c) `ChainIAMProvider`: `IAM_PROVIDER` acepta lista (`keycloak,keycloak:socio`, `keycloak:NOMBRE` lee `KEYCLOAK_<NOMBRE>_*`), gana el primer IAM que conoce al uid, una falla pasa al siguiente, sin afinidad uid→provider; (d) **proveedores de IAM administrables desde el dashboard**: `GET/PUT /config/iam`, `POST /config/iam/probar`, form en `/umbrales`, hot-reload, auditoría RF-17 (form `iam`). El client secret no se guarda: el item lleva `secret_env` (variable `KEYCLOAK_*` del servidor).
- **AWS, probado el 2026-10-15**: instancia subida a **t3.medium** (`infra/terraform.tfvars`, in-place; 1,1 GB de 3,8 GB usados con TF + Keycloak, swap sin uso); Keycloak 26.8.1 en la EC2 (`instalar_keycloak.ps1`), Caddy con `/auth/*` (200 en `.well-known` y `account`, 404 en `/auth/admin/` y `/auth/realms/master/`); la Admin API con las credenciales generadas en la instancia devuelve `role/department` de `demo-pfi`; API (release `20261015-143709-b499fa3`) y frontend (`20261015-143806`) desplegados; `GET/PUT/probar /config/iam` verificados en la EC2 (probar: ok, 24 ms; `secret_env=SMTP_PASSWORD` rechazado con 400); Keycloak sobrevive a un stop/start. Bug encontrado y corregido: Keycloak necesita escribir en todo `/opt/keycloak`, no solo en `data`. La instancia quedó **apagada**.
- **Falta (lo hace el autor)**: Escena 7 en AWS con el celular (ver "Escena 7 en AWS" del manual); reensayar Escena 2 y 7 local; correr `run_regression_test.py` y `ensayo_demo_pep.py` (el score no se tocó); limpiar `scoring:dedup:*` viejas sin TTL (confirmar antes, Redis compartido); merge pedido explícitamente (no tocar `e75/entrega`); 2º IAM real distinto de Keycloak (Entra/Graph) solo si hay tenant — no implementado.
- **Datos de la instancia**: host `https://3-147-149-208.sslip.io`; los secretos (admin de Keycloak, client secret de `scoring-api`, password de los usuarios demo) están en `/etc/scoring/keycloak.env` de la EC2 (`terraform output comando_sesion` → `sudo cat`). En AWS los usuarios demo **no usan `Demo-1234`**: usan `KC_DEMO_PASSWORD` de ese archivo.
- **Límites declarados**: `start-dev` con H2 (simplificación de demo); los cambios del dashboard solo recargan el proceso que recibe el PUT y el cache de rol/depto por uid dura 30 min; la config de IAM en Redis la comparten API local y AWS (un `base_url` de un entorno no sirve en el otro).

### Pendiente en el notebook (esta tanda se hizo en Fede-PC, que tiene el `terraform.tfstate` local)

- `git fetch` + `git checkout fix/p1-auth-dedup` + `git pull` (la rama **no está pusheada**: pushear desde Fede-PC cuando lo pidas, o copiar el repo).
- Sus propios `.env` raíz (`IAM_PROVIDER`/`KEYCLOAK_*`, etc.) y `frontend/.env` con `127.0.0.1`: locales, no versionados. `terraform.tfvars` tampoco está versionado: el `instance_type = "t3.medium"` solo existe en Fede-PC.
- **No correr `terraform apply` desde el notebook**: el state vive en Fede-PC. Para `prender/apagar/estado/desplegar_*.ps1` alcanza AWS CLI con el perfil `pfi`. En Git Bash, `empaquetar_api.ps1` falla (GNU tar): correrlo desde PowerShell.
- `.venv` y `npm ci` propios; si ensaya Keycloak local, `powershell -ExecutionPolicy Bypass -File iam_keycloak\instalar_keycloak.ps1` (Java 21). Celular con Google/Microsoft Authenticator.
- No correr API local y la de AWS a la vez (Redis/Supabase compartidos); `POST /usuarios/{uid}/reset` al cambiar de entorno (`last_iam_nivel`).

### Antes del 27/10 (en orden)

1. **Commit** de esta rama (pedirlo explícitamente).
2. **[P0] Alinear el manual con el mapeo de acciones vigente**: el preflight (`manual_grabacion_6_escenas.md:95`) y la Escena 2 esperan `alto → terminar_procesos`, pero el default actual es `alto → alertar`, `critico → terminar_y_denegar`. Si se sigue el preflight al pie de la letra, se vuelve a cargar el mapeo viejo. Decidir cómo mostrar la Escena 2 y volver a ensayarla.
3. **[P0] Ruta del intérprete en el manual**: usa `C:\venvs\agente_ueba`, que no existe en esta PC (acá `.venv`). Si se graba acá, cambiarla.
4. **[P1] Arreglos chicos, en rama aparte, con test**:
   - error 500 con contraseña o key no ASCII (`hmac.compare_digest` sobre str en `auth.py`);
   - borrar `POST /config/auditoria` (sin uso y permite fabricar entradas de auditoría);
   - TTL real para las claves de dedup en Redis (hoy son el 81 % de las claves y nunca se borran).
5. **[P1] Una mejora visible para el evaluador**, a elegir: "agente sin reportar" en el dashboard, o vistos de alertas guardados en la API (hoy se pierden al cerrar la pestaña).
6. **[P1] Corregir 3 datos falsos de `CLAUDE.md`**: `legacy/` ya no existe; `tensorflow`/`numpy`/`pandas` sí están pineados; el glosario menciona `recordAuditEntry`, que no existe.
7. Cosas locales del autor: `frontend/.env` usa `localhost` en vez de `127.0.0.1`; el `.env` de la raíz tiene líneas de texto sin `#` que generan avisos de `python-dotenv`.
8. Ensayar la Escena 7 con el celular (escaneo real del QR).

### Después de la entrega / trabajo futuro para la defensa

- Login del dashboard con Keycloak (OIDC) en lugar de los 2 usuarios en memoria.
- Estándar de señales de riesgo (OpenID Shared Signals / CAEP) en vez de la Admin API de Keycloak.
- Que `POST /usuarios/{uid}/reset` limpie también `ueba_risk_level` en Keycloak.
- Cache de "uid desconocido para el IAM" (hoy cuesta una consulta por evento).
- Agente como servicio de Windows con key protegida (hoy corre con el mismo usuario que vigila).
- Límite de intentos en el login.
- Zona horaria de los modelos (requiere reentrenar).
- Actualizar dependencias (FastAPI 0.104, TF 2.16) con test de regresión.
- Limpieza del repo: 14 informes sueltos en la raíz, `docs/general` con 160 archivos, achicar `CLAUDE.md`.

Detalle y evidencia de cada punto: `docs/analysis/revision_completa_20261014.md`.
