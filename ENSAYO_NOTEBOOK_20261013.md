# Ensayo demo en la notebook, 2026-10-13 (parcial, pendiente de repetir)

Estado al cierre: **EC2 apagada** (`stopped`, 16:06), prendida 15:48:01 a 16:05:29 (~17,5 min). Agente detenido. Sin commits. Este archivo no está commiteado.

Máquina: `LAPTOP-7E9NKCHE`, rama `e75/entrega`, HEAD `3667012` (igual a origin; el `d560079` del guion no existe en ningún remoto, era un error de tipeo). `agent_id`: `LAPTOP-7E9NKCHE-feder`. Host: `3-147-149-208.sslip.io`. Instancia `i-0b2a6179e41985b60`.

## Resultado por paso

| Paso | Estado | Evidencia |
|---|---|---|
| 0 Preflight | OK con reservas | Python 3.12.10; artefactos presentes; `mundos`/`escenarios.parquet` coinciden con sha256 del manifest; EC2 `stopped`; `acl_antes.txt` guardado |
| 1 Prender EC2 | OK | 15:48:01, `/api/health/ready` = 200 |
| 2 Clave admin SSM | OK | tiene valor real (64 caracteres), no PLACEHOLDER |
| 3 Agente | OK (tras corregir) | primer intento 401 y breaker abierto; relanzado con clave nueva, 0 errores |
| 4 Exfiltración | OK | primer `critico` 16:00:06 con score 94,33 y `terminar_y_denegar` |
| 5 Reversión | **FALLÓ** | `icacls /restore` exit 1300 (consola no elevada); se usó el respaldo `/remove:d` |
| 6 Apagar | OK | `estado.ps1`: stopped |

## Datos de la corrida

- Primer `critico`: evento `file_renamed`, score **94,33** (esperado 97,06), `accion_id=terminar_y_denegar`, `isLocalIP=False`, país simulado RU. El score depende del historial de `demo-pfi` en la nube, no es un fallo.
- Enforcement en el log: proceso `python.exe` (pid 2640) terminado, `acl_backup.txt` guardado, acceso denegado a `C:\PFI_DEMO\confidencial`. `icacls` mostró `LAPTOP-7E9NKCHE\feder:(OI)(CI)(N)`.
- Después del critico, el score bajó por decay (96,5 a 77,4 en ~70 s, nivel `alto`).
- Tras `--revert` (respaldo `/remove:d`): `Compare-Object` de `acl_antes.txt` contra `acl_despues.txt` sin diferencias; `country_override.txt` e `islocalip_override.txt` limpiados; `acl_backup.txt` sigue en `C:\PFI_DEMO`.
- Archivos de apoyo, fuera del repo: `$HOME\ensayo_pfi\` (`agente.log`, `acl_antes.txt`, `acl_despues.txt`).

## Errores textuales y resolución

1. `ModuleNotFoundError: No module named 'requests'`: `.venv` sin dependencias. Resuelto con `uv pip install -r agent/requirements.txt`.
2. `aws` no reconocido: AWS CLI no instalado. Resuelto con `winget install Amazon.AWSCLI` (2.37.13). Hay que hacer `$env:Path += ";C:\Program Files\Amazon\AWSCLIV2"` en cada consola. Perfil `pfi` configurado por el usuario.
3. `401 Client Error: Unauthorized for url: .../api/eventos` y `Circuit breaker ABIERTO: 3 respuestas 401 consecutivas`: la clave del agente no existía en el Redis de la nube. Resuelto con `manage_agent_key.py revocar` y `alta LAPTOP-7E9NKCHE-feder --uid demo-pfi --label demo` (clave nueva, empieza con `N0Sy…`).
4. `ModuleNotFoundError: No module named 'redis'` en `manage_agent_key.py`: faltaban `redis==5.0.0`, `sqlalchemy==2.0.52` y `psycopg2-binary==2.9.9` (las versiones de `api/requirements.txt`). Instalados con uv.
5. `fallo icacls /restore: … returned non-zero exit status 1300`: la consola donde se corrió `--revert` no estaba elevada (`net session` dio `Access is denied`, `Medium Mandatory Level`). **No resuelto.**

## Discrepancias con `informes_codigo_e75/19_demo_paso_a_paso.md`

- La guía dice que la key de `LAPTOP-7E9NKCHE-feder` ya estaba dada de alta, pero la clave que tenía el usuario no era válida en la nube (la original se perdió, se muestra una sola vez). Hubo que revocar y recrear.
- La guía no dice que el `.venv` de la notebook necesita `redis`, `sqlalchemy` y `psycopg2-binary` para `manage_agent_key.py`, ni que hace falta el AWS CLI y agregarlo al PATH.
- La guía no marca que el agente (paso 3) y el `--revert` (paso 5) tienen que correr en una consola elevada; sin elevar, el `/restore` falla.
- Score del primer critico 94,33 contra 97,06 de la guía.

## Pendiente / no verificado

- Repetir el ciclo con **consola de administrador** (agente y `--revert`) para ver `ACL restaurada desde acl_backup.txt`.
- Número de ciclo del primer critico y `rc=15` de `demo_exfil`: salen de la consola de `demo_exfil`, no del log del agente; no se registraron.
- `session:end` no aparece en el log del agente (solo `Detencion solicitada`); no se sabe si es un evento del lado API.
- Tamaños de artefactos contra el inventario: `docs/verificacion/e75_inventario_zip.md` no existe en el repo.
- Paso 0i (`ensayo_demo_pep.py`): no se corrió.
- Un `.env` tiene líneas que `python-dotenv` no puede parsear (líneas 1, 6, 8, 10, 14, 20, 25, 29, 32 y 34). No se abrió.
- Estado de `demo-pfi` en la nube (Redis y Postgres): conserva historial de esta corrida; no se reseteó.

## Higiene de credenciales

- La clave del agente `N0Sy…` quedó visible en la conversación con el asistente. Conviene `revocar` y volver a dar de alta antes del 20/10.
- Después del 20/10: borrar el perfil `pfi` de la notebook y rotar la access key en IAM.
