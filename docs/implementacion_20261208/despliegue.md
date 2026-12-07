# Fase 6: despliegue en AWS (07/12/2026, 19:03–19:26 UTC)

Autorizado por el goal. Secuencia: `revisar_gastos.ps1` → `prender.ps1` → `empaquetar_api.ps1` → `desplegar_api.ps1` → `desplegar_frontend.ps1` → verificación por SSM y replay A3 → demo de punta a punta → latencia → `apagar.ps1` → `estado.ps1` → `revisar_gastos.ps1`. No hizo falta rollback.

| paso | resultado | fuente |
|---|---|---|
| gastos antes | VERDE: instancia stopped, USD 1,21 en el mes (límite 20) | `revisar_gastos.ps1 -SoloRegionPrincipal` |
| prender | running, SSM Online, `/health/ready` por HTTPS 200 (`https://3-147-149-208.sslip.io`) | `prender.ps1` |
| release | **`20261207-160450-5148463`** (commit `5148463`), `release.tar.gz` 2,11 MB, sha256 `610f605d0728…`, 13 artefactos (10 obligatorios) | `empaquetar_api.ps1` (* ver nota) |
| instalar | `current` → `/opt/scoring/releases/20261207-160450-5148463` (anterior `20261116-165354-75f9703`, conservada para rollback); requirements sin cambios; `/health/ready` OK | `desplegar_api.ps1` |
| frontend | `20261207-160601` activo en `/srv/pfi-frontend-releases/` (solo cambia el rótulo de auditoría `cuentas_servicio`) | `desplegar_frontend.ps1` |
| servicio | `active`, `/health/ready` 200 por loopback | SSM |
| Python y librerías | 3.11.16; numpy 1.26.4, pandas 2.2.2, scipy 1.13.0, scikit-learn 1.4.2, joblib 1.4.2 (iguales a local salvo Python 3.12.3) | SSM |
| artefactos | **13 de 13 iguales** a los locales (sha256), entre ellos `config_score_hibrido.json` `1203b9ee9d58…` (con `puerta_linea_base`), `iso_train_reference` `6c92437f03db…`, `iso_calibracion` `0e1ca0f963ec…`, IF `18dd062051f0…` | SSM + `sha256sum` local |
| código | `hybrid_service.py`, `exposicion_service.py`, `linea_base_service.py` y `_score_common.py` iguales a `git archive` del commit de la release (CRLF, como siempre) | SSM + `git archive` |
| flags del modelo en el proceso | **ninguna** → default: D1 y 3d encendidos (`SCORING_PUERTA_LINEA_BASE` y `SCORING_DETECTOR_EXPOSICION` sin setear), 3c apagada, camino iso, ubicación `critico`, novedad informativa. Otras: `SCORING_STRICT_AUTH=1`, `IAM_PROVIDER=keycloak`, `NOTIF_COOLDOWN_SEC=600` | `/proc/<pid>/environ` |
| config viva (Redis) | umbrales 40/70/90; acciones: crítico `terminar_y_denegar`, resto `alertar`; notificación solo crítico; aprendizaje 21; **`cuentas_servicio`: sin clave (lista vacía, default)** | SSM |
| endpoint nuevo | `GET /api/config/cuentas_servicio` sin key → 401 (existe y exige auth; una ruta inexistente da 404) | `curl` |
| **replay A3, paridad EC2 contra local** | 689 eventos (los 684 reales de C224 + 5 de host con `archivos_abiertos`), flags y config vivas en los dos lados: **0 diferencias de nivel, acción o piso; máx. \|Δ score\| 0,0** (la release anterior tenía 7 Δ de hasta 0,387 por los empates del percentil: D5 los eliminó). La exposición dispara en la EC2 igual que en local | `scripts/revision/a3_replay.py`, `a3_comparar.py`; `data/sandbox/20261208/` (no versionado) |
| **demo de punta a punta en la nube** (Lucía, `demo/ensayo_completo.ps1`, agente en esta PC contra la EC2) | `preparar_estado.ps1`: 7 usuarios en bajo. Desde el ataque: medio 24 s, **crítico 31,5 s** (país simulado RU, regla de ubicación), **`terminar_y_denegar` confirmado 42,7 s**; ventana del ataque cerrada; `Sueldos 2026` denegada; Keycloak: sesiones de Lucía 1 → 0 y `ueba_risk_level=critico`; reversión OK. Resultado: OK (255 s) | `reports/implementacion_20261208/demo_nube_ensayo_completo.txt` |
| latencia en la nube | `POST /eventos` p95 **3.671 ms** (media 3.547, p50 3.482, 100 eventos, 0 errores); RTT `GET /health` media 1.392 ms (la medición anterior: 3.110 ms p95 con RTT 1.318 ms) | `scripts/evidencia/bench_aws_resultado_20261207.json` |
| apagar | `stopped` confirmado por `apagar.ps1` y por `estado.ps1`; gastos VERDE (USD 1,21) | `apagar.ps1`, `estado.ps1`, `revisar_gastos.ps1` |

* `empaquetar_api.ps1` falló la primera vez porque, lanzado desde Git Bash, tomó `/usr/bin/tar` en vez del `tar.exe` de Windows. Se repitió con `C:\Windows\System32` primero en el PATH (no se tocó el script). Lo mismo para el resto de los `.ps1`.

## Notas

- **Latencia en la nube +18 %** (3.110 → 3.671 ms de p95) con RTT casi igual. Causas probables, no aisladas: `tipos_declarados` (3b) lee `scoring:config:cuentas_servicio` en Upstash en cada evento (`SCORING_CONFIG_CACHE_SEG` vale 0), y el estado de rutas de 3d crece con los eventos CLUE con `path` del benchmark (blob más grande por WAN). Con eventos del agente no hay rutas. Queda para el próximo goal: cache de config o leer la lista junto con el estado.
- **Datos que quedaron en la nube**: la demo dejó a Lucía en crítico (como cualquier ensayo; `reset_toma.ps1` la vuelve a bajo) y el benchmark de latencia dejó el uid de prueba `test-aws-lat-1` (el export de reentrenamiento filtra `test-*`). La key temporal `aws-lat-agent` se revocó al terminar.
- Correo de la demo: `notif_niveles` = solo crítico, así que el ensayo mandó la notificación configurada a los dos administradores de la demo, igual que los ensayos del 16/11.
- La demo de `demo_exfil.py` (`demo-pfi`) en la nube no se corrió: la demo vigente es la de `demo/` (pedido del autor, 07/12).
