# Diagnóstico: RF-02, canal seguro agente↔API (TLS)

**Fecha**: 2026-09-05
**Rama**: `analysis/rf02-tls-diagnostico`
**Motivo**: RF-02 exige canal seguro agente↔API — hoy plano `http://`. Inconsistencia visible dado que el proyecto se presenta como Zero Trust (NIST SP 800-207). Migración a AWS todavía sin decidir arquitectura (ver `docs/general/diagnostico_migracion_aws_20260902.md`).

Puro relevamiento de solo lectura. Sin código, sin certificados generados, sin commits. Decisión de timing e implementación queda para el autor.

---

## 1. Estado actual

**Agente** — `agent/config.py:49`: `DEFAULT_API_URL = "http://localhost:8001"`, literal. Sin env var equivalente (a diferencia de la API key). Único override: `--api-url` (`agent/main.py:86,132,250`), sin validar esquema — acepta tanto `http://` como `https://` sin chequeo.

`agent/api_client.py` (`ScoringClient`): usa `requests.Session()` (línea 47), **sin `verify=` en ningún lado** — hoy irrelevante porque el esquema es plano, pero significa que agregar TLS con un certificado no confiado por el store por defecto (autofirmado sin configurar) rompería la conexión (`SSLError`) salvo que se agregue ese parámetro. URL se arma por concatenación simple (`_request`, línea 67): `f"{self.api_url}{path}"`, sin normalización de esquema. Las 3 llamadas HTTP (`post_event`, `reset_uid`, `confirmar_accion`) comparten el mismo `_session`, así que un solo cambio de config las cubre a las 3.

**API** — sin `ssl_keyfile`/`ssl_certfile` en ningún invocación de uvicorn documentada ni en código (`docker_config/Dockerfile.api:10` incluido). Sin nginx/Caddy en el repo hoy. CORS default `http://localhost:5173` (`api/app/scoring/main.py:112`).

**Referencias hardcodeadas a `http://localhost`** que un cambio de esquema tocaría si se decide propagarlo más allá del agente:

| Archivo:línea | Valor |
|---|---|
| `scripts/demo_narracion.py:26` | `DASHBOARD_URL_DEFAULT = "http://localhost:5173"` |
| `scripts/ensayo_concurrencia_redis.py:24` | `API_URL = os.getenv("SCORING_API_URL", "http://localhost:8001")` |
| `scripts/demo_umbrales_config.py:33` | docstring de uso, `--api-url http://localhost:8001` |
| `scripts/install_agent_task.ps1:10` | `$ApiUrl = "http://localhost:8001"` |
| `scripts/run_reentrenamiento_task.py:28,68` | `DEFAULT_RELOAD_URL = "http://localhost:8001/admin/reload-artifacts"` |
| `scripts/simulate_day_pass.py:107` | `--api-url` default `http://localhost:8001` |
| `scripts/simulator.py:128` | `--api-url` default `http://localhost:8001` |
| `docker_config/docker-compose.yml:45` | `VITE_API_URL=http://localhost:8001` (frontend) |
| `.env:18` | `API_URL=http://localhost:8001/` |
| `frontend/.env:1`, `frontend/.env.example:1` | `VITE_API_URL=http://localhost:8001` |

**Sin hits** en `scripts/ensayo_demo_pep.py`, `scripts/demo_exfil.py`, `scripts/run_regression_test.py` — no embeben URL, dependen del default de `agent/config.py` o de un flag CLI propio. Las "6 escenas" no son scripts de código sino un runbook manual (`docs/general/manual_grabacion_6_escenas.md`), sin URL embebida per-escena.

Este gap ya está triple-documentado como aceptado, no es hallazgo nuevo: `estado_casos_de_uso.md:50` ("RF-02 — decisión de alcance, no bug"), `estado_casos_de_uso.md:80` (CU-01 "Parcial, arrastrado de RF-02"), y `diagnostico_migracion_aws_20260902.md` sección 2 (líneas 92-114), que ya deja la pregunta de fondo abierta: *"¿terminar TLS en un balanceador/gateway administrado de AWS, o implementarlo en la propia app? Ninguno de los dos caminos existe hoy en el código"* (líneas 368-370 de ese doc).

---

## 2. Opciones para demo local

| Opción | Mecanismo | Invasividad | Reuso en AWS |
|---|---|---|---|
| **Autofirmado + `verify=` explícito** | `openssl` genera cert+key, uvicorn los sirve directo (`--ssl-keyfile`/`--ssl-certfile`, mismo puerto 8001). Agente confía en ese cert vía nuevo parámetro `verify=<ruta-al-cert>` en `ScoringClient`. | Media: requiere tocar `agent/api_client.py` (agregar `verify=`) + `agent/config.py` (nuevo campo de config para la ruta del cert) + flags de arranque de uvicorn en README/scripts. TLS vive **en el mismo puerto** que hoy — todo caller (scripts, frontend, regression test si usa ese puerto) rompe simultáneamente si no se les toca el esquema también. | Baja: el trabajo (código de `ssl_keyfile`/`ssl_certfile` en el arranque de uvicorn) se descarta si AWS termina TLS en un ALB/gateway administrado — sería exactamente el "tirar el trabajo" que la pregunta 4 del pedido anticipaba. |
| **`mkcert`** | Instala una CA local en el trust store del SO (y de los navegadores) — certs "de confianza" sin warnings, sin tocar `verify=` porque el sistema ya confía en la CA. | Similar a la anterior en superficie de código (mismo puerto, mismo problema de blast radius), pero mejor UX si el dashboard (frontend, browser) también necesita dejar de mostrar warnings — cosa que RF-02 estrictamente no pide (es agente↔API, no browser↔API). | Igual que la anterior: atado al patrón "TLS en la propia app", no sobrevive a un ALB/ACM. |
| **Reverse proxy (Caddy) delante de la API** | Caddy en un puerto nuevo (ej. 8443) con `tls internal` (CA autofirmada propia, generada sola, sin `openssl` manual) reenvía en plano a `localhost:8001` (uvicorn sin tocar). Agente apunta a `https://localhost:8443`. | **Baja**: cero cambios en `api/` (uvicorn sigue igual, mismo puerto, mismo comando). Solo agente necesita esquema nuevo + trust del cert de Caddy (mismo `verify=` que la opción 1, pero un solo lugar de config). Al vivir en un **puerto distinto**, es aditivo — nada que ya hable a `:8001` en plano se rompe (ver sección 3). | **Alta**: es exactamente el patrón que probablemente se use en AWS (ALB/API Gateway con cert ACM termina TLS, tráfico interno a la app en plano). Migrar es "reemplazar Caddy por el ALB", no reescribir nada de la app. |

**Descarte de `verify=False`**: ninguna opción debería usar esto — desactiva validación de cert y hostname por completo, dejando el canal vulnerable a MITM igual que hoy; no cumple el objetivo de RF-02, solo lo aparenta.

---

## 3. Impacto en demo/regresión si se activa TLS

Depende de **dónde** se termina TLS:

- **Mismo puerto (autofirmado directo en uvicorn, o mkcert directo en uvicorn)**: blast radius alto — los 10 file:line de la tabla en §1 más cualquier script que hable con `:8001` (incluido lo que use `run_regression_test.py` si apunta ahí) fallan con `ConnectionError`/protocolo incorrecto en simultáneo, el mismo instante en que se activa. Requiere tocar todos a la vez para no romper la demo.
- **Puerto nuevo (reverse proxy)**: impacto nulo sobre lo existente — uvicorn sigue en `:8001` plano exactamente igual que hoy, todos los scripts de la tabla en §1 (incluidas las 6 escenas grabadas y `run_regression_test.py`) siguen funcionando sin tocarlos. Solo el agente (si se decide migrarlo) necesita el esquema/puerto nuevo. Esto convierte el cambio en **estrictamente aditivo y reversible** — se puede apagar Caddy y no queda ningún rastro en el resto del sistema.

---

## 4. Recomendación de timing

**Recomendación: esperar a la decisión de arquitectura AWS antes de implementar.**

Argumento concreto, no genérico:

- El propio diagnóstico de migración (`diagnostico_migracion_aws_20260902.md:368-370`) ya deja abierta la misma pregunta de fondo (app-level vs. gateway administrado) **sin resolver** — construir ahora obliga a apostar a una de las dos, con riesgo real de que la elegida no sea la que gane cuando se decida la arquitectura AWS. Concretamente: si se implementa "autofirmado en uvicorn" y luego AWS decide terminar en ALB+ACM, ese trabajo se descarta íntegro (cert, `ssl_keyfile`, flags de arranque, lógica de `verify=` en el agente — todo vuelve a plano del lado app, el ALB hace el trabajo).
- El gap es un **riesgo aceptado y documentado tres veces** (§1) — no hay urgencia funcional: agente y API corren en localhost/LAN durante la demo, sin tránsito por red pública. La filosofía del proyecto (CLAUDE.md, punto 10: "transparencia sobre limitaciones conocidas") ya cubre esto como limitación explícita, no oculta.
- Contra: dejarlo para después dilata que CU-01 siga marcado "Parcial" (arrastrado de RF-02) — si hay peso académico en cerrar ese caso de uso antes de la entrega, es un argumento real a favor de resolverlo ya, no cosmético.
- Si se resuelve **ahora**, la única opción que no ata el trabajo a una apuesta sobre la arquitectura AWS es el **reverse proxy en puerto nuevo** (§2, fila 3) — es aditiva, de bajo riesgo, y su forma (proxy termina TLS, app queda en plano) es literalmente el patrón que después se reemplaza por un ALB sin tocar código de nuevo. Las otras dos opciones (autofirmado/mkcert directo en uvicorn) sí tienen ese riesgo de reescritura y además fuerzan blast radius alto (§3).

**Conclusión**: si el criterio es "no atarse a una apuesta y no arriesgar la demo", esperar. Si el criterio es "cerrar CU-01 antes de la entrega académica cueste lo que cueste", la única vía de bajo regret es Caddy con `tls internal` en puerto nuevo — nunca autofirmado/mkcert directo sobre el puerto 8001 actual.

---

## 5. Si se decide "ahora": alcance mínimo viable

Vía reverse proxy (Caddy), la única opción sin blast radius y con reuso alto en AWS:

1. Instalar Caddy (binario único, sin dependencia nueva en `requirements.txt`/`package.json`, no toca imports Python/TS).
2. `Caddyfile` mínimo:
   ```
   localhost:8443 {
     reverse_proxy localhost:8001
     tls internal
   }
   ```
   `tls internal` genera y usa la CA local propia de Caddy sin pasos manuales de `openssl`.
3. `agent/config.py:49` — cambiar `DEFAULT_API_URL` a `"https://localhost:8443"` (o agregar env var nueva, mismo patrón que `SCORING_AGENT_KEY`).
4. `agent/api_client.py` — agregar parámetro `verify=` a `ScoringClient` (nuevo campo de config, ej. `--ca-cert`/env var), apuntando al cert raíz de Caddy (`caddy trust` lo exporta) — sin esto, el agente falla con `SSLError` contra un cert no reconocido por el store por defecto.
5. Scripts/`.env`/frontend de la tabla en §1: **no requieren cambio** si se mantiene el puerto 8001 plano intacto detrás del proxy — decisión explícita de no tocarlos para esta entrega mínima.

**Esfuerzo estimado**: 2-4 horas foco (instalar + Caddyfile + 1 campo de config nuevo en agente + smoke test contra `run_regression_test.py` y una escena grabada). **Riesgo**: bajo — reversible apagando Caddy y revirtiendo `DEFAULT_API_URL`; no toca contrato de evento, modelo, ni pipeline de scoring.

---

## Fuera de alcance de este diagnóstico

- Generación real de certificados o instalación de Caddy/mkcert.
- Decisión de si el frontend (browser↔API) entra también en este esfuerzo — RF-02 es estrictamente agente↔API; el gap del frontend es el mismo tipo de hallazgo pero un RF distinto de facto.
- Cualquier cambio de código, config o `.env`. Puramente lectura contra el estado del repo en `analysis/rf02-tls-diagnostico`, sin commits.
