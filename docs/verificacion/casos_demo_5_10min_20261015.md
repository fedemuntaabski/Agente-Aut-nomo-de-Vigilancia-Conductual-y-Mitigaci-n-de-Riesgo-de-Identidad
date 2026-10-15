# Casos de demo — 5 a 10 minutos

Derivado de `plan_demo_ajustado_20261015.md`. Cada caso usa solo lo que se ejecutó con éxito en la revisión del 2026-10-15. Todos los comandos desde la raíz del repo con `.venv\Scripts\python.exe`; API en `http://127.0.0.1:8001` (o la URL de AWS, nunca las dos a la vez: comparten Redis y Supabase). Umbrales vigentes hoy en Redis: 40/60/90 y aprendizaje 21 (se decidió no tocarlos).

## Guion mínimo (≈ 8 min)

| # | Min | Caso | Qué se ve | Requerimientos |
|---|---|---|---|---|
| 0 | — | Preparación (antes de grabar) | API sana, config sin desvíos | — |
| 1 | 1,0 | Arquitectura en una frase | PEP en el host, PDP en la API, IAM como segundo PEP | RNF-04 |
| 2 | 1,0 | Control: actividad normal | Nivel bajo/medio, acción `alertar` | RF-03, RF-05, RF-07 |
| 3 | 1,5 | Usuario nuevo en aprendizaje | Badge "En aprendizaje n/21"; nivel informado, acción atenuada | RF-23..27, HU-11..13 |
| 4 | 2,5 | Exfiltración hasta crítico | Score sube, `critico`, `terminar_y_denegar`, proceso terminado, carpeta denegada | RF-01..11, HU-01..04 |
| 5 | 1,0 | Explicabilidad | Top-3 features por evento en el detalle | RNF-11, HU-05 |
| 6 | 1,0 | IAM: contexto y retorno | Rol/departamento; badge "IAM: crítico · sesiones cerradas" | RF-28..32, HU-16/17 |
| 7 | 1,0 | Política y auditoría | Rechazo de PUT inválido, cambio aplicado y auditado | RF-12..14, RF-17, HU-06/07 |

Si sobra tiempo (10 min): caso 8 (resiliencia). Si falta: omitir 5 y 7.

## Preparación (antes de grabar)

```powershell
# una sola API contra Redis/Supabase reales
cd api; ..\.venv\Scripts\python.exe -m uvicorn app.scoring.main:app --port 8001   # esperar ~30 s
curl.exe http://127.0.0.1:8001/health                        # redis_modo real, postgres_ok true
curl.exe -H "X-API-Key: <ADMIN>" http://127.0.0.1:8001/config/reentrenamiento   # reentrenamiento_automatico false
cd frontend; npm run dev                                     # login con rol admin ANTES de abrir deep-links
dir C:\PFI_DEMO\country_override.txt C:\PFI_DEMO\islocalip_override.txt 2>nul    # no debe existir
```

`C:\PFI_DEMO\event_buffer.jsonl` vacío. Una sola API y un solo agente vivos (ver `manual_grabacion_6_escenas.md` §0bis).

## Casos

### Caso 2 — Control de actividad normal
- **Comando**: agente `--uid usuario-normal-demo --watch-dir C:/PFI_DEMO/normal --country AR --hora-simulada 11 --dry-run-enforcement` y `scripts/caso_bajo_riesgo.py`.
- **Esperado**: solo `bajo`/`medio`, `accion_id=alertar`; el script falla (exit 1) si cruza a `alto`.
- **Decir**: "la actividad cotidiana no dispara enforcement".
- **No decir**: que el score es siempre `bajo`; los umbrales vivos son 40/60/90 y puede pasar por `medio`.

### Caso 3 — Cold-start (escena nueva, sin script nuevo)
- **Preparación**: `POST /usuarios/test-demo-nuevo/reset` (con `X-API-Key` admin; 404 si no existe, es normal).
- **Acción**: enviar 3 eventos con `curl` o el agente (`--uid test-demo-nuevo`): primero `app_enabled`, luego `file_created`.
- **Esperado, medido el 2026-10-15**: el primer evento sale `alto` (≈76) en aprendizaje por baseline poblacional; con todos los niveles mapeados a otra acción, `app_enabled` devuelve `alertar` (atenuado) y `file_created`/`file_deleted` devuelven la acción real (recurso sensible). En el evento 21 `en_aprendizaje` pasa a `false`.
- **Decir**: "el nivel se informa siempre; lo que se ablanda es la acción, salvo en archivos". Mostrar el badge en `/usuarios/test-demo-nuevo`.
- **Cuidado**: para mostrar la diferencia de acción hay que cambiar temporalmente `/config/acciones` (todos a `suspender_proceso`) y **restaurar** (`bajo/medio/alto: alertar`, `critico: terminar_y_denegar`). Si no, mostrar solo el badge y el `motivo`.
- **Uids `test-*`**: los excluye el export de reentrenamiento; borrar al terminar con `DELETE /usuarios/test-demo-nuevo`.

### Caso 4 — Exfiltración hasta crítico (clímax)
- **Preparación**: `POST /usuarios/demo-pfi/reset`.
- **Comandos**:
  ```powershell
  # Terminal 1
  python -m agent.main --uid demo-pfi --country AR --hora-simulada 11 --api-url http://127.0.0.1:8001 --allow-admin-key --dry-run-enforcement
  # Terminal 2
  python scripts/demo_exfil.py --ciclos 14 --pausa 1.2 --vpn RU --vpn-desde-ciclo 4 --uid demo-pfi --api-url http://127.0.0.1:8001 --no-notify --no-abrir-navegador
  ```
- **Esperado, medido hoy**: medio durante los primeros ciclos → `critico` ~98 al activarse el VPN → `terminar_y_denegar`; después decae a `alto` y vuelve a `alertar`. **No** garantizar `alto` sostenido.
- **Enforcement real**: no repetirlo en vivo. Mostrar el log de la corrida real del 2026-10-15 (`ACL previa guardada`, `terminar_y_denegar`, `demo_exfil` terminado con exit 15, carpeta con `(N)`). Si se hace real: ejecutar `--revert` desde una consola **elevada** (hoy `icacls /restore` da 1300 y el revert cae a `/remove:d`).
- **Limpieza**: `python -m agent.main --revert`.

### Caso 5 — Explicabilidad
- **Dónde**: detalle del usuario, columna de explicación de la tabla de eventos recientes y `UserScoreCard`.
- **Esperado**: p.ej. `n_distinct_countries z=10,29 por encima`, `avg_hour`, `type_entropy`.
- **Decir** (corregido por la revisión): son desvíos respecto de la distribución de **entrenamiento**, no del historial propio del usuario (RNF-11, Parcial). Cubre IsolationForest, no el LSTM.

### Caso 6 — IAM bidireccional
- **Opción local (mock, rol y departamento)**: `iam_mock` en 8002 con `IAM_PROVIDER=mock`; `test-uid` devuelve `Operador SOC · Seguridad`. No escribe riesgo (el mock es no-op).
- **Opción Keycloak (recomendada)**: Escena 7 del manual (local o AWS). Medido en AWS: tras el caso 4 con `uid=demo-pfi`, `GET /usuarios/demo-pfi/score` devuelve `role=Analista, department=Seguridad, iam_nivel=critico, iam_sesiones_revocadas=true`.
- **Antes de la toma**: `scripts/reset_iam_demo.py --uid demo-pfi` (hoy `demo-pfi` quedó en `critico` sin OTP en el Keycloak de AWS). En AWS: API local apagada, `manage_agent_key.py alta <agent_id> --uid demo-pfi` y exportar `SCORING_AGENT_KEY`.
- **Sin verificar aún**: el cierre real de la sesión en la consola de Keycloak y el OTP en el re-login (necesita navegador y celular). Ensayarlo antes de grabarlo.
- **Decir**: Keycloak es un segundo PEP de identidad; la API sigue siendo el único PDP. `alto` no corta la sesión en curso, solo endurece el próximo login.
- **Extra de 20 s**: en `/umbrales` → "Proveedores de identidad (IAM)" mostrar el proveedor desplegado y **Probar conexión** (en AWS dio ok, 987 ms). No agregar proveedores en vivo: la config de Redis la comparten API local y AWS.

### Caso 7 — Política y auditoría
- **Comando**: `scripts/demo_umbrales_config.py --api-url http://127.0.0.1:8001` (restaura solo) o desde `/umbrales`.
- **Esperado, medido hoy**: `PUT` solapado → 400 "los rangos deben ser contiguos, sin huecos ni solapes"; menos de 3 o más de 6 niveles → 422; acción inválida → 400 con las válidas listadas; cambio válido aplicado y `GET` coincide; todo queda en `/auditoria`.
- **No abrir en cámara** la entrada de auditoría de IAM (se ve como `[object Object]`, `AuditoriaPage.tsx:236`).

### Caso 8 (opcional) — Resiliencia
- **Acción**: con el agente en marcha, apagar la API o revocar la key del agente.
- **Esperado, medido hoy**: con la key revocada, el agente loguea "credencial revocada o invalida" y a los **3** `401` abre el circuit breaker; los eventos se guardan en `event_buffer.jsonl` y el reenvío pasa a sondeo cada 5 min.
- **Decir**: el agente sigue vigilando y guardando, pero **no aplica acciones** sin el veredicto de la API (PEP/PDP).
- **Limpieza**: vaciar `C:\PFI_DEMO\event_buffer.jsonl` y reiniciar el agente con una key vigente.

## Preguntas probables y respuestas

- *¿Es en tiempo real?* El cómputo del scoring sí; extremo a extremo con Redis y Postgres reales se midió ~0,9 s local y ~3 s hacia la EC2.
- *¿El agente decide?* No: solo ejecuta lo que decide la API (RNF-04); se vio en el caso 8.
- *¿Se anonimiza o cifra?* No. Hay TLS agente↔API (probado: `http` fuera de loopback se rechaza) y cadena de hashes en `eventos_crudos` (intacta en los 14 uid).
- *¿Qué no está probado?* Reentrenamiento y promoción de un modelo nuevo (RF-21), Entra ID, correo de notificación y OTP en el re-login.

## Cierre de la toma

```powershell
python -m agent.main --revert
curl.exe -X POST -H "X-API-Key: <ADMIN>" http://127.0.0.1:8001/usuarios/demo-pfi/reset
python scripts/reset_iam_demo.py --uid demo-pfi          # solo si se usó Keycloak
# confirmar /config/acciones = bajo/medio/alto alertar, critico terminar_y_denegar
# AWS: infra\deploy\apagar.ps1
```
