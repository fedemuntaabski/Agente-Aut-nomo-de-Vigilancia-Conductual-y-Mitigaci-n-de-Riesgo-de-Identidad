# E75 / 17: cierre (rama documentación de trabajo previa (no incluida))

Rama documentación de trabajo previa (no incluida) desde documentación de trabajo previa (no incluida). Base para la sesión en vivo y para el merge del gate (P3).

## 1. CI en GitHub: verificado con `gh`
Primera corrida de documentación de trabajo previa (no incluida) completa (run 38018136379) y corrida de documentación de trabajo previa (no incluida) (run 38052874308), ambas `success`. Jobs de documentación de trabajo previa (no incluida): `api` success (TOTAL 76 % combinado, umbral 75 se cumple), `agent-windows` success (88 %, umbral 85), `frontend` success, `infra` success. Las corridas `cancelled` de documentación de trabajo previa (no incluida) son pushes sucesivos que cancelaron la anterior (concurrency), no fallos. **No hizo falta ajustar `--fail-under`.**

## 2. Cambios por punto
- **Regresión (bloqueo 2):** `reports/score_hibrido/ejemplos_decaimiento.csv` copiado desde `ml_core/` y versionado. `reports/` estaba ignorado: `.gitignore` pasó a `reports/*` + excepciones para `score_hibrido/` y ese archivo (`git check-ignore` confirma que no se ignora). Script de regresión no tocado ni corrido.
- **`demo_exfil.py` (bloqueo 3):** docstring y banner dicen que `alto` solo alerta y `critico` termina y deniega. `resetear_uid` devuelve `bool`; el reporte marca "reset omitido (sin SCORING_ADMIN_KEY)" cuando no ocurrió (`demo_narracion.verificar_reset_uid` ganó el parámetro opcional `omitido`, default igual al texto anterior; los otros callers no cambian). Sin cambios de lógica de la demo.
- **HSTS:** `header Strict-Transport-Security "max-age=31536000"` en el sitio de `infra/deploy/caddy/Caddyfile`, sin `includeSubDomains`/`preload`, sin CSP. **No validado**: `caddy` no está instalado (ni `fmt` ni `validate`). Se despliega en la sesión en vivo.
- **Docs:** M3 marcado como resuelto (informe 13) en documentación de trabajo previa (no incluida) (está en la raíz, no en documentación de trabajo previa (no incluida)) y documentación de trabajo previa (no incluida); nota al pie en `05_objetivos.md` que remite a los informes 11-15.
- `scripts/benchmark/gate_promocion.py`: no tocado.

## 3. Suites y cobertura (entorno aislado, `SMTP_PORT=587`)
- `scripts/cobertura_local.ps1`: API con artefactos, **TOTAL 90 % combinado**; agente (Windows), **177 passed, TOTAL 88 % combinado**. Detalle en `reports/cobertura/resumen.md` (ignorado por git).
- API completa con artefactos (`.venv`): **335 passed**.
- API con el comando del CI (`--ignore` de 4 archivos, `--cov`): **326 passed**, 89 % combinado, `--fail-under=75` OK. **Ojo:** aquí hay artefactos en disco, no reproduce el entorno del CI sin artefactos.
- Frontend: `npm run lint` sin errores, `npm run build` OK (warning de chunk > 500 kB, conocido).
