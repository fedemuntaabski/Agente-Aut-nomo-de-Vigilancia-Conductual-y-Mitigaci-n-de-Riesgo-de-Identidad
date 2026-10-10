# E75 / 17: cierre (rama `e75/entrega`)

Rama `e75/entrega` desde `e75/cobertura`. Base para la sesión en vivo y para el merge del gate (P3).

## 1. CI en GitHub: NO verificado
`gh` no está instalado en esta máquina y el repo es privado (la API pública de Actions devuelve 404 sin token). No pude leer ninguna corrida de `api`, `agent-windows`, `frontend` ni `infra`, así que **no se tocó `--fail-under`** (queda 75 en `api`, 85 en `agent-windows`). Estado de cada job: **desconocido**. Pendiente del autor: pegar el log de la primera corrida; si `api` falla solo por el umbral (3.11 vs 3.12), bajar `--fail-under` al valor medido redondeado hacia abajo (`.github/workflows/ci.yml:88`). Medición local sin artefactos del informe 15: 75,7 % combinado.

## 2. Cambios por punto
- **Regresión (bloqueo 2):** `reports/score_hibrido/ejemplos_decaimiento.csv` copiado desde `ml_core/` y versionado. `reports/` estaba ignorado: `.gitignore` pasó a `reports/*` + excepciones para `score_hibrido/` y ese archivo (`git check-ignore` confirma que no se ignora). Script de regresión no tocado ni corrido.
- **`demo_exfil.py` (bloqueo 3):** docstring y banner dicen que `alto` solo alerta y `critico` termina y deniega. `resetear_uid` devuelve `bool`; el reporte marca "reset omitido (sin SCORING_ADMIN_KEY)" cuando no ocurrió (`demo_narracion.verificar_reset_uid` ganó el parámetro opcional `omitido`, default igual al texto anterior; los otros callers no cambian). Sin cambios de lógica de la demo.
- **HSTS:** `header Strict-Transport-Security "max-age=31536000"` en el sitio de `infra/deploy/caddy/Caddyfile`, sin `includeSubDomains`/`preload`, sin CSP. **No validado**: `caddy` no está instalado (ni `fmt` ni `validate`). Se despliega en la sesión en vivo.
- **Docs:** M3 marcado como resuelto (informe 13) en `estado_producto_pfi75.md` (está en la raíz, no en `docs/general/`) y `docs/verificacion/00_resumen.md`; nota al pie en `05_objetivos.md` que remite a los informes 11-15.
- `scripts/benchmark/gate_promocion.py`: no tocado.

## 3. Suites y cobertura (entorno aislado, `SMTP_PORT=587`)
- `scripts/cobertura_local.ps1`: API con artefactos, **TOTAL 90 % combinado**; agente (Windows), **177 passed, TOTAL 88 % combinado**. Detalle en `reports/cobertura/resumen.md` (ignorado por git).
- API completa con artefactos (`.venv`): **335 passed**.
- API con el comando del CI (`--ignore` de 4 archivos, `--cov`): **326 passed**, 89 % combinado, `--fail-under=75` OK. **Ojo:** aquí hay artefactos en disco, no reproduce el entorno del CI sin artefactos.
- Frontend: `npm run lint` sin errores, `npm run build` OK (warning de chunk > 500 kB, conocido).
