# Mediciones en AWS para la tesis (2026-10-18)

Instancia `i-0b2a6179e41985b60` (t3.medium, us-east-2), perfil `pfi`, cuenta 996918499646. Encendida 15:24:59 y apagada 15:52:17 (hora local -0300), unos 27 min. Confirmada `stopped` con `describe-instances`. `revisar_gastos.ps1`: VERDE, gasto del mes USD 3,59 sobre un límite de USD 20 (17,9 %).
Cliente de las mediciones: PC con Windows 10, Python 3.12.3, ubicada en Argentina (dato del autor). Commit del repositorio al medir: `6b26f52`, rama `analysis/mediciones-aws-20261018`.

## 1. Release y artefactos desplegados

Comandos por SSM (`AWS-RunShellScript`, solo lectura), 2026-10-18 18:26 UTC.

| Dato | Valor |
|---|---|
| Release activa (`readlink /opt/scoring/current`) | `20261015-143709-b499fa3` (commit `b499fa30445769da28c42dfe149d7cc8955a4fa0`, armada 2026-10-15T17:37:09Z) |
| Releases en disco | `20261015-142444-5204033` y `20261015-143709-b499fa3` |
| Python en la EC2 | 3.11.16 |
| Servicios (`systemctl`) | `scoring-api`, `caddy` y `keycloak` activos; uvicorn en `127.0.0.1:8001`, Caddy en `:80` y `:443` |
| Flags (`/etc/scoring/config.env`) | `SCORING_DISABLE_SCHEDULER=1`, `SCORING_DISABLE_DOCS=1` |

**La documentación decía otra cosa.** `informe_discrepancias_tesis_pruebas_20261018.md` (§5) citaba `c8c52f2` y `e75_matriz_trazabilidad.md:33` / `post_75.md:20` citaban `e1e7450`. Lo que corre es `b499fa3`. Todos son anteriores al commit actual (`6b26f52`).

Hashes SHA-256 de los artefactos en la EC2 (`sha256sum`) y en el disco local (`sha256sum`, 2026-10-18): **los 6 coinciden**.

| Artefacto | Prefijo SHA-256 | Fecha del archivo en la EC2 |
|---|---|---|
| `scripts/models/isolation_forest.joblib` | `8de938982e30…` | 2026-09-02 |
| `scripts/models/lstm_autoencoder.keras` | `d5f12c899e0e…` | 2026-09-02 |
| `data/feature/scaler_isoforest.pkl` | `631698514d3f…` | 2026-09-02 |
| `data/feature/scaler_lstm.pkl` | `51b7f52e44c8…` | 2026-09-02 |
| `models/score_hibrido/iso_train_reference.pkl` | `95d41f570026…` | 2026-10-06 |
| `models/score_hibrido/lstm_user_mean_error_train_reference.pkl` | `3bab9693a0d0…` | 2026-10-06 |

Es decir, la EC2 sirve el set v1 vigente (modelos del 02/09 con referencias regeneradas el 06/10), el mismo que el disco local. Eso responde la duda del informe: el código es más viejo que el actual, los modelos son los finales.

## 2. Health y seguridad

Desde la PC con `curl.exe`, TLS verificado (`ssl_verify_result=0`), 2026-10-18 ~15:30.

| Prueba | Resultado |
|---|---|
| `GET https://3-147-149-208.sslip.io/api/health/ready` | 200 |
| `GET /api/health` | 200, `healthy`, artefactos cargados, `redis_modo: real`, `postgres_ok: true`, `errores_redis_total: 0`, `errores_postgres_total: 0` |
| `GET /` (dashboard) | 200 |
| `http://3-147-149-208.sslip.io/` | 308 hacia `https://…/` |
| `/api/docs`, `/api/openapi.json` | 404 |
| `http://3.147.149.208:8001/` | sin respuesta (timeout a los 8 s) |
| Certificado | Let's Encrypt (YE2), válido del 2026-10-06 al 2027-01-04 |
| `POST /api/eventos` sin key | 401 |
| `POST /api/eventos` con key falsa | 401 |
| `POST /api/eventos` con key de agente válida | 200 (320 de 320) |
| Key de agente tras `revocar` | revocada en Redis (`enabled=false`, `manage_agent_key.py revocar`); el rechazo posterior no se volvió a probar contra la API |

No se repitió el 403 por `uid` ajeno ni el circuit breaker del agente (ya medidos el 15/10 en `revision_requerimientos_v7_5_20261015.md` §4.2).

## 3. Latencia de `POST /eventos`

Script: `scripts/analysis/bench_aws_latencia.py` (resultado crudo en `scripts/analysis/bench_aws_resultado.json`). Método de la medición del 15/10: una sesión HTTP, `perf_counter` por request, 20 de calentamiento y 300 medidos. **Eventos reales**: las primeras 320 líneas del primer uid de `data/clue.json` (tipo, params y location tal cual); se re-estampa `time` a "ahora" y se usa el uid `test-aws-lat-1` con `params.agent_id=aws-lat-agent` (la API rechaza eventos de más de 90 días). Nada sintético. Corrida 2026-10-18 15:32 a 15:49 (-0300), Argentina hacia us-east-2 por HTTPS (Caddy, API, Upstash y Supabase).

| Entorno | n | media | p50 | p95 | p99 | máx |
|---|---|---|---|---|---|---|
| Esta corrida: cliente a EC2 | 300 | 3051 ms | 3036 ms | **3110 ms** | 3362 ms | 4057 ms |
| 15/10: cliente a EC2 (`revision_requerimientos_v7_5` §4.3) | 300 | 2960 ms | 2945 ms | 3047 ms | 3119 ms | 4374 ms |
| 15/10: local a Upstash + Supabase | 300 | 970 ms | 921 ms | 1197 ms | 1467 ms | 5102 ms |

Errores: 0 de 320. Eventos medidos por tipo: `file_accessed` 101, `file_written` 45, `login_attempt` 36, `login_successful` 36, `file_created` 25, `file_updated` 20, `file_deleted` 11, `shared_link` 10, `unshared_link` 9, `shared_user` 3, `unshared_user` 2, `deleted_from_trashbin` 2.

Qué se puede decir sobre la red y qué no:
- `GET /api/health` x20 (sin scoring, pero con ping a Redis y consulta a Postgres): p50 1284 ms, media 1318 ms, mín 1279 ms. No es un viaje de red puro.
- `GET /api/health/metrics` al terminar (latencia interna de `process_event()` en la API, últimas 100 muestras): **promedio 2489 ms, p95 2501 ms**. Es el ~82 % de los 3051 ms de media que ve el cliente; el resto (~560 ms) sería el viaje cliente-EC2-cliente más Caddy.
- Por lo tanto el costo está **dentro de la EC2**, no en la distancia al cliente. El cómputo local del scoring es de milisegundos (14,9 ms en entorno aislado); lo que suma segundos son las idas y vueltas a Upstash y Supabase. Dato que ayuda a interpretarlo: la URL de Supabase del `.env` es `aws-1-sa-east-1.pooler.supabase.com` (São Paulo), mientras que la EC2 está en us-east-2. La región de Upstash no consta en el repositorio. Esa hipótesis se midió después: cada comando a Redis y a Postgres tarda ~124 ms desde la EC2 y un evento hace unos 20 viajes secuenciales (2480 ms estimados contra 2489 ms medidos); ver `latencia_componentes_aws_20261018.md`.
- Consecuencia para RNF-01 (p95 de 500 ms o menos): no se cumple extremo a extremo en la nube con esta topología (3110 ms), igual que el 15/10. Sí vale para el cómputo en entorno aislado (14,9 ms).

## 4. Cobertura de pruebas en la EC2

Qué se hizo: copia en `/tmp/covrun` de la release activa, sin tocar `/opt/scoring`; dependencias de cobertura en `/tmp/covlibs` (`pip --target`); `pytest api/tests --cov` con el Python de la API y los artefactos reales, en entorno aislado (`SCORING_FAKE_REDIS=1`, sin Supabase, SMTP ni Gemini, `SCORING_DISABLE_SCHEDULER=1`) y con `nice -n 19`. Memoria disponible antes: 2525 MB (mínimo exigido: 1500). Todo se borró al final; `/health/ready` siguió en 200 y el tarball auxiliar de S3 se eliminó.

**Se probaron las pruebas que trae la release `b499fa3`** (38 archivos), no las del commit actual: estas apuntan a código posterior a esa release y el primer intento con ellas dio 3 errores de colección (por ejemplo `test_iam_providers`).

| Resultado en la EC2 (release `b499fa3`) | Valor |
|---|---|
| Pruebas | **372 pasadas, 3 omitidas, 3 con error** (de 378), 27,22 s |
| Errores | `test_manage_agent_key.py` y las 2 de `test_e2e_pdp_pep.py`: importan `scripts/manage_agent_key.py` y `scripts/ensayo_demo_pep.py`, que la release no incluye a propósito (solo `_audit_common.py` y `_score_common.py`) |
| Cobertura, líneas + ramas | **91,71 %** (2691 sentencias, 2514 cubiertas; 578 ramas, 484 cubiertas) |

Para comparar con el commit actual en local con artefactos (`cobertura_local.ps1`): API 94,72 % de líneas y 93,48 % de líneas + ramas, 446 pruebas pasadas. La diferencia es de versión del código (2691 contra 2784 sentencias) y de que 3 pruebas no pueden correr en la EC2, no del entorno. Conclusión: correr la cobertura en AWS no agrega información sobre la calidad de las pruebas; sirve para confirmar que el código desplegado pasa su propia suite con los artefactos reales y que las dependencias de la EC2 (Python 3.11.16) alcanzan.

## 5. Efectos en servicios compartidos

- Redis (Upstash): key de agente `aws-lat-agent` dada de alta y **revocada** (hash `4765089838df…`); estado `scoring:test-aws-lat-1` borrado con `DELETE /usuarios/test-aws-lat-1` (204; `GET /score` posterior 404; no figura en `GET /usuarios`).
- Supabase: `total_eventos_crudos` pasó de **1164 a 1484 (+320 filas** del uid `test-aws-lat-1`). `eventos_crudos` es append-only y no se borra; `export_clue_combinado.motivo_exclusion()` excluye los uids `test-*` del reentrenamiento. Además, 2 filas en `historial_agent_keys` (alta y revocación).
- La key de agente y la key admin (leída de SSM con `--with-decryption`, autorizado por el autor) solo existieron en variables de entorno de la sesión; no se escribieron en archivos ni en este informe.

## 6. Texto sugerido para el LaTeX

> En la instancia desplegada (t3.medium, us-east-2) el p95 de `POST /eventos` medido desde un cliente en Argentina fue de 3,1 s (n = 300, con eventos reales del dataset). La API informa 2,5 s promedio dentro de `process_event()`, de modo que la mayor parte del tiempo se consume en las llamadas desde la instancia a Redis (Upstash) y a PostgreSQL (Supabase, región São Paulo), no en el cómputo del modelo (14,9 ms en entorno aislado) ni en la distancia al cliente. La meta de RNF-01 (p95 de 500 ms o menos) se cumple para el cómputo del scoring, pero no extremo a extremo con esta topología.

## 7. Qué no se midió

Throughput y concurrencia en AWS, uso de CPU y memoria de la API sola bajo carga, tiempo por llamada a Redis y a Postgres desde la EC2, disponibilidad (la instancia se apaga por diseño), y el 403 por uid ajeno y el breaker en esta sesión.
