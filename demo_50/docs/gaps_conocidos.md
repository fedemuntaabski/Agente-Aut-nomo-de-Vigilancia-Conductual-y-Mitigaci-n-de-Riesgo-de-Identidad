# Gaps conocidos de la demo del 50%

Ver `auditoria_demo_50.md` (raíz del repo) para el inventario completo. Resumen
de qué faltaba y cómo se cubrió en esta carpeta:

| Gap | Estado | Cómo se cubre |
|---|---|---|
| Sin caso "bueno" (usuario normal, bajo riesgo) en contraste con el de alto riesgo | **Cubierto** | `scripts/caso_bajo_riesgo.py` (ver `demo_50/scripts/README.md`) — jornada normal, se mantiene en `bajo`/`medio`, nunca dispara enforcement |
| Sin demo del catálogo completo de 6 acciones (`alertar`, `terminar_procesos`, `denegar_carpeta`, `terminar_y_denegar`, `suspender_proceso`, `notificar_admin`) | **Cubierto** | `scripts/catalogo_acciones.py` — reconfigura el mapeo nivel→acción en 2 pasadas y muestra las 6 |
| Sin evidencia grabada (video/captura) para RF-11 | **Abierto** | No se graba en esta sesión — usar la sección "Mitigación real — evidencia de respaldo para RF-11" de `guion_demo_50porciento_1.md` (log de la corrida real del 2026-08-04) hasta que se regrabe |
| CU-02 depende de login desconectado (`AdminKeyForm.tsx` existe pero no está montado en ninguna ruta) | **Decisión de alcance, no gap a cerrar** | Arrancar la demo de CU-02 directo en el dashboard, aclarando en vivo que el login queda para una entrega futura |
| RNF-06: `terminar_procesos` es irreversible por diseño de SO; `agent.main --revert` no reporta fallos reales de `icacls` | **Decisión de alcance, no gap a cerrar** | Si se muestra un revert en la demo, presentarlo como limitación conocida, no como sorpresa |

Los dos primeros gaps eran los únicos accionables con código nuevo — ambos
tienen script propio, verificado corriendo en `.venv-api` (`SCORING_FAKE_REDIS=1`,
sin tocar Redis/Postgres reales ni la máquina).
