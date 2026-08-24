# Verificación pendiente — POLL_INTERVAL_MS=2000 (2026-08-24)

Continúa `sesiones_34.md` (2026-08-17), que bajó `POLL_INTERVAL_MS` de 7000 a 2000 y dejó pendiente
la confirmación visual en navegador real por falta de herramienta de automatización de navegador
en esa sesión.

## 1. Documentación — hecho

Se sincronizó el valor (2000, no 7000) en los docs que se autodeclaran "estado actual"/"como está
hoy" y que habían quedado desactualizados desde el cambio del 2026-08-17:

- `CLAUDE.md:30` — nota agregada con la fecha y motivo del cambio.
- `docs/frontend/arquitectura_frontend.md` — 9 ocurrencias (líneas 72, 102-107, 156, 314, 412, 492,
  523, 667/670).
- `arquitectura_actual.md` — 2 ocurrencias (líneas 90, 109).

**Sin tocar, deliberadamente** (auditorías fechadas *antes* del 2026-08-17, donde 7000 era el valor
real observado ese día — cambiarlo falsearía la auditoría): `docs/frontend/hallazgos_frontend_1.md`
(08-03), `hallazgos_frontend_2.md` (08-06), `review_funcionamiento_frontend.md` (08-08),
`docs/general/checklist_cumplimiento_50.md` (08-09), `docs/scripts/hallazgos_scripts_2.md` (08-06).
Tampoco se tocó la narración histórica de creación del archivo en
`arquitectura_frontend.md:15,727` (31-jul-2026, correctamente dice 7000).

Re-grep de `7000|7s|7 segundos` sobre `docs/**/*.md` y `CLAUDE.md` confirma que no queda ninguna
ocurrencia fuera de las listas de arriba.

## 2. Verificación de cadencia real — bloqueada, sin intentar workaround

Plan: levantar API real (Redis/Postgres reales vía Upstash/Supabase, `.env` de la raíz) +
`npm run dev`, y medir server-side (logs de acceso de uvicorn) la cadencia de requests durante
~60s con la página de detalle de usuario abierta.

**Bloqueo encontrado al levantar la API** (`cd api && python -m uvicorn app.scoring.main:app --port
8001`):

```
File "...\scripts\_audit_common.py", line 10, in <module>
    from tensorflow.keras.models import Model, load_model
...
File "...\tensorflow\python\ops\numpy_ops\np_dtypes.py", line 30, in <module>
    complex_ = np.complex_
AttributeError: `np.complex_` was removed in the NumPy 2.0 release. Use `np.complex128` instead.
```

Causa: `api/requirements.txt` no fija versión de `numpy` ni `tensorflow` (líneas 17/19); el venv
instalado en esta máquina tiene un `numpy` 2.x demasiado nuevo para el `tensorflow` instalado, que
internamente sigue usando `np.complex_` (removido en NumPy 2.0). No relacionado con el cambio de
`POLL_INTERVAL_MS` — es un problema de entorno preexistente.

No se intentó ningún fix (ni `pip install "numpy<2"` en el venv, ni tocar `requirements.txt`) — el
autor pidió resolverlo por su cuenta y avisar. Queda pendiente retomar la verificación de cadencia
real (paso 2 del plan) una vez la API pueda levantarse.

## 3. Verificación visual en navegador — sigue pendiente

Sin cambios respecto a `sesiones_34.md`: no hay herramienta de automatización de navegador
(Playwright/Chrome DevTools MCP u otra) disponible en este entorno — confirmado por búsqueda antes
de empezar esta sesión. La confirmación visual (parpadeo, requests colgados) sigue sin resolverse.
