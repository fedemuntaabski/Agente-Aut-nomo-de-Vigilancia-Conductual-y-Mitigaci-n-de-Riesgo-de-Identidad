# Sesiones transversales — serie 3

Continuación de `docs/general/sesiones_2.md`.

## Sesión pre-entrega del 50% — repro, RF-11 real, Upstash, reorg de docs/ (2026-08-04)

Contexto: entrega del 50% el 2026-08-18 (~14 días al momento de esta sesión). CU-01 ya confirmado funcionando end-to-end en dry-run/Redis fake. Tres bloques de trabajo: (A) validar reproducibilidad del escenario de demo + enforcement real por primera vez + actualizar el guion de demo; (B) migrar Redis de modo fake a Upstash real; (C) reorganizar `docs/general/`, que tenía demasiados archivos sueltos con nombre+fecha ad hoc mezclando contenido de varios componentes.

### Bloqueante de entorno encontrado y resuelto (no estaba en el plan original)

Antes de poder correr nada de A o B, la API no bootaba: `api/requirements.txt` tiene `tensorflow` sin pin de versión, y el entorno global de Python (compartido con otros proyectos en esta máquina) tenía instalada la 2.18.1 — incompatible con el `.keras` del LSTM autoencoder, entrenado y guardado con `tensorflow==2.16.1` (el pin real, en `scripts/requirements.txt`). Keras 3.x rompió compatibilidad de deserialización entre esas versiones.

Un primer intento de arreglarlo en el entorno global (`pip install tensorflow==2.16.1`) chocó dos veces con errores de Windows (`WinError 2`, archivos `.exe` de `Scripts/` desapareciendo a mitad del uninstall — típico de interferencia de antivirus/Defender) y dejó el entorno en un estado mixto peor que el inicial (ni la versión vieja ni la nueva importaban). Se optó por aislar: se creó un venv nuevo, `.venv-api/` (raíz del repo, gitignoreado — ver corrección de `.gitignore` más abajo), con `api/requirements.txt` + `tensorflow==2.16.1` + `numpy<2.0` explícitos. Arrancó limpio. **Recomendación para `api/requirements.txt`**: pinear `tensorflow==2.16.1` y `numpy<2.0` explícitamente ahí, igual que ya está pineado en `scripts/requirements.txt` — evita que esto vuelva a pasar en un clon nuevo. No se aplicó ese cambio a `api/requirements.txt` en esta sesión (fuera del alcance explícito de A/B/C), queda como recomendación para el autor.

### Parte A — Reproducibilidad y RF-11 con enforcement real

**A.1 — Reproducibilidad**: 3 corridas dry-run de `python scripts/demo_exfil.py --ciclos 14 --pausa 1.2 --vpn RU --vpn-desde-ciclo 7`, reseteando el usuario entre cada una:

| Corrida | Score final | Nivel | accion_id |
|---|---|---|---|
| 1 | 92.16 | critico | terminar_y_denegar |
| 2 | 89.42 | alto | terminar_procesos |
| 3 | 89.47 | alto | terminar_procesos |

Sumado a las 2 corridas históricas del 2026-08-03 con el mismo comando (88.42 alto, 92.43 critico — ver `docs/general/sesiones_1.md` y `docs/frontend/columna_accion_alertas_20260803.md`), el total es 5 corridas: **3/5 alto, 2/5 critico**. Se confirma la variabilidad ya documentada (`docs/general/sesiones_2.md`, hallazgo del `Debouncer`/ruido de apps reales) — el resultado es consistente en rango (88-93 de score) pero no en el nivel exacto que cruza. `alto` es el resultado mayoritario y el elegido como clímax del guion de demo.

**A.2 — Enforcement real (primera vez en el proyecto)**: un solo intento autorizado, agente corrido SIN `--dry-run-enforcement`. Resultado: el score saltó directo de `medio` a `critico` (98.35), sin pasar por `alto` como paso intermedio observable — mismo patrón de salto directo ya visto una vez en el ensayo E2E del 2026-08-03 (`docs/general/sesiones_2.md`). `Enforcer` ejecutó `terminar_y_denegar` real: terminó el proceso `demo_exfil.py` (marcador de cmdline) y denegó `C:\PFI_DEMO\confidencial` vía `icacls` real. El agente llamó `POST /usuarios/demo-pfi/confirmar-accion` (RF-11) con el resultado real, sin errores — `estado=ejecutado`. `python -m agent.main --revert` restauró el ACL exacto de baseline, confirmado con `icacls` antes/después.

**Hallazgo nuevo**: la denegación de carpeta alcanza también al propio agente (pierde acceso a su carpeta vigilada hasta el `--revert`) — comportamiento esperado por diseño, primera vez observado en una corrida con autorización explícita para todo el alcance. Detalle completo, incluido el análisis de por qué `terminar_procesos` mata también procesos wrapper (no solo el intérprete Python final) por el criterio de matching por substring de cmdline, en `docs/agente/hallazgos_agente_1.md` §5.

**A.3 — Guion de demo**: creado `docs/general/guion_demo_50porciento_1.md` (no existía, contrario a lo que el nombre podía sugerir — se armó de cero usando `DEMO.md` como base). Clímax fijado en `alto` (mayoría 3/5), con nota de que `critico` es alcanzable pero no garantizado. Confirmado que `/alertas` y la columna "Acción" son parte estable del guion, no incierta. Sin advertencia de `accion_id=null` (ya resuelto). Nota agregada sobre la evidencia fresca de RF-11 real para regrabar el video de respaldo.

### Parte B — Migración a Upstash real

`REDIS_URL` en `.env` ya tenía una URL Upstash real (no un placeholder, contrario a lo que documentaba `docs/api/dependencias_upstash_supabase.md` — escrito ~1h antes de que esa URL se completara). Verificada viva con un `PING` real antes de tocar nada — no hizo falta crear cuenta Upstash nueva.

- `SCORING_FAKE_REDIS` 1 → 0 en `.env`. API reiniciada. `GET /health` → `redis_modo=real`, `redis_ok=true`.
- Escenario completo de A.1 corrido contra Upstash real: score 92.27, `critico`, `terminar_y_denegar` — dentro del rango ya visto. Confirmado con un cliente Redis aparte que la key `scoring:demo-pfi` existe de verdad en Upstash.
- **Hallazgo real**: `scripts/ensayo_concurrencia_redis.py` (nuevo) disparó 20 `POST /eventos` concurrentes contra el mismo uid. 3/20 fallaron con HTTP 500 — `redis_state.py:248`, `RuntimeError` tras agotar los 5 reintentos ante `WatchError`. El mecanismo de retry funciona correctamente, pero `max_retries=5` no alcanza bajo concurrencia real contra Upstash (latencia de red real por intento, a diferencia del Redis local con el que se calibró implícitamente ese número). No corregido esta sesión (código funcional de `api/app/`, fuera de alcance salvo lo ya autorizado para A.2) — queda documentado para decidir en una sesión futura. Detalle completo en `docs/api/dependencias_upstash_supabase.md` §0.
- Plan B documentado: `SCORING_FAKE_REDIS=1` + reiniciar la API, instantáneo.
- **Estado final de la migración: Redis real (Upstash) activo, `SCORING_FAKE_REDIS=0`.**

### Parte C — Reorganización de docs/

`docs/general/` tenía 10 archivos sueltos con nombre+fecha ad hoc, varios mezclando contenido de múltiples componentes en secciones/partes distintas. Se separó cada uno según a qué componente pertenece genuinamente su contenido, usando dos series numeradas nuevas por componente (`hallazgos_<componente>_N.md`) más una serie transversal (`sesiones_N.md`, este mismo archivo es parte de ella). Los `arquitectura_<componente>.md` existentes no se tocaron en su rol de fuente de verdad vigente.

Mapa viejo → nuevo:

| Archivo original (`docs/general/`) | Destino |
|---|---|
| `RESOLUCION_BLOQUEANTES.md` §1 (`.gitignore`/`frontend/lib`) | `docs/frontend/hallazgos_frontend_1.md` §1 |
| `RESOLUCION_BLOQUEANTES.md` §2 (artefactos de modelo) | `docs/scripts/hallazgos_scripts_1.md` §1 |
| `RESOLUCION_BLOQUEANTES.md` §3 (`C:/PFI_DEMO` agente) | `docs/agente/hallazgos_agente_1.md` §1 |
| `RESOLUCION_BLOQUEANTES.md` §4 (Docker ports/`VITE_SCORING_API_KEY`) | `docs/general/sesiones_1.md` §1 |
| `RESOLUCION_BLOQUEANTES.md` §5 (`scripts/requirements.txt`) | `docs/scripts/hallazgos_scripts_1.md` §2 |
| `RESOLUCION_BLOQUEANTES.md` (pendientes + secuencia de arranque) | `docs/scripts/hallazgos_scripts_1.md` §3-4 |
| `auditoria_env_20260803.md` | `docs/general/sesiones_1.md` §2 |
| `auditoria_requerimientos_20260803.md` | `docs/general/sesiones_1.md` §3 |
| `cierre_sesion_docs_20260804.md` | `docs/general/sesiones_1.md` §4 |
| `ensayo_e2e_20260803.md` | `docs/general/sesiones_2.md` (primera mitad) |
| `ensayo_ratelimit_20260803.md` | `docs/general/sesiones_2.md` (segunda mitad) |
| `fix_isLocalIP_y_versionado_politicas_20260803.md` Parte 1 (isLocalIP, agente) | `docs/agente/hallazgos_agente_1.md` §2 |
| `fix_isLocalIP_y_versionado_politicas_20260803.md` Parte 2 (RF-17, api+frontend) | `docs/api/hallazgos_api_1.md` §3 |
| `hallazgos_hardcodeo_20260803.md` | `docs/general/sesiones_1.md` §6 |
| `housekeeping_y_frontend_20260803.md` Parte 1 (`max_events_per_minute`) | `docs/agente/hallazgos_agente_1.md` §3 |
| `housekeeping_y_frontend_20260803.md` Parte 2 (`api/.env` duplicado) | `docs/api/hallazgos_api_1.md` §4 |
| `housekeeping_y_frontend_20260803.md` Parte 3 (ensayo frontend) | `docs/frontend/hallazgos_frontend_1.md` §3 |
| `rf11_accionid_alertas_20260803.md` Parte 1 (`accion_id` null, api) | `docs/api/hallazgos_api_1.md` §1 |
| `rf11_accionid_alertas_20260803.md` Parte 2, lado api | `docs/api/hallazgos_api_1.md` §2 |
| `rf11_accionid_alertas_20260803.md` Parte 2, lado agente | `docs/agente/hallazgos_agente_1.md` §4 |
| `rf11_accionid_alertas_20260803.md` Parte 3 (`/alertas`) | `docs/frontend/hallazgos_frontend_1.md` §4 |

Archivos que ya vivían correctamente en su carpeta de componente (confirmado, no movidos): `docs/frontend/auth_alertas_401_20260803.md`, `docs/frontend/columna_accion_alertas_20260803.md`, `docs/api/salud_diagnostico_20260803.md` — un reorg parcial previo ya los había ubicado bien.

Nuevo en esta sesión: `docs/general/guion_demo_50porciento_1.md` (documento vivo de demo, no hallazgo — no entra en la serie `sesiones_N`), `docs/api/dependencias_upstash_supabase.md` actualizado (no movido, es la fuente de verdad de ese tema), `scripts/ensayo_concurrencia_redis.py` (nuevo script de validación).

Links relativos actualizados en `docs/README.md` y entre los documentos movidos — ver ese archivo para el índice completo vigente. Verificación de links rotos hecha al cierre de esta sesión (grep de rutas viejas eliminadas, cero coincidencias).

### Cambios fuera del alcance original de A/B/C, aplicados por necesidad directa

- `.gitignore`: agregada regla `.venv-*/` — `*.venv` solo matchea nombres que *terminan* en `.venv` (ej. `foo.venv`), no `.venv-api`, que apareció como untracked. Confirmado sin este fix el venv completo (cientos de MB, específico de esta máquina) hubiera quedado candidato a commitearse — nunca debe subirse, se regenera desde `api/requirements.txt`.
