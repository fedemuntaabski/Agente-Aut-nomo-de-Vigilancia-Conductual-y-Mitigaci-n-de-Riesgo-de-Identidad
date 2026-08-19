# Resumen histórico de reportes de auditoría (escenas 1-6)

Tabla consolidada de los 18 reportes auto-generados por el tooling de auditoría de las 6 escenas
de demo (introducido en `sesiones_36.md`, fuera del rango consolidado en `sesiones_21-30.md`).
Reemplaza los archivos individuales de `docs/general/reportes/` salvo los 6 ganadores (uno por
escena, el más reciente): `1_caso_bajo_riesgo_20260817_155653.md`, `2_demo_exfil_20260817_161354.md`,
`3_caso_app_no_monitoreada_20260817_135328.md`, `4_catalogo_acciones_20260817_135721.md`,
`5_caso_conexion_red_20260818_140438.md`, `6_demo_umbrales_config_20260817_140927.md`, que quedan
en el árbol como evidencia primaria y no se resumen acá — ver la fila correspondiente para su
resultado.

Dos corridas encontraron bugs reales de la infraestructura de demo (no del scoring): un bug de
**estado sucio** en Escena 2 y un bug de **ring-buffer saturado** en Escena 5. Ambos están
documentados con causa y fix en `sesiones_37.md`/`sesiones_38.md` (fuera del rango 1-30, no
tocadas por esta consolidación) — el detalle de causa+fix se preserva íntegro acá para que quede
rastreable aunque se borren los reportes individuales.

## Escena 2 — bug de estado sucio (`demo-pfi` sin reset entre corridas)

`scripts/demo_exfil.py` no tenía ningún mecanismo de reset de uid (a diferencia de las escenas 3 y
5, que sí resetean por default). El uid `demo-pfi` arrastraba estado de corridas anteriores en la
misma sesión de trabajo, apilando `n_distinct_countries` sin reset entre medio — esto hacía que
corridas con el mismo comando exacto aterrizaran directo en `crítico` desde el primer dato
observado, sin que los 10 ciclos configurados hubieran generado esa señal por sí solos.
**Diagnosticado y corregido en `sesiones_37.md` §2**: se portó a `demo_exfil.py` el mismo patrón de
reset que ya tenía `caso_conexion_red.py` — flag `--reset`/`--no-reset` (default `True`), función
`resetear_uid()` llamada al arranque de `main()`. Prueba decisiva: mismo comando exacto, uid
reseteado a mano → secuencia `medio→bajo→medio`, nunca crítico
(`2_demo_exfil_20260817_145916.md`); confirmado de nuevo confiando solo en el default nuevo
(`2_demo_exfil_20260817_150210.md`).

## Escena 5 — bug de ring-buffer saturado (`eventos-recientes: 30 -> 30`)

Los reportes `5_caso_conexion_red_20260817_145518.md` y `..._150724.md` mostraban
`GET /usuarios/{uid}/eventos-recientes: 30 -> 30` como si el agente no hubiera capturado ningún
evento nuevo durante la corrida. Causa real: el ring buffer de eventos recientes (límite
configurable, 30 por default desde `sesiones_14.md`) ya estaba lleno de corridas anteriores —
entraban eventos nuevos, pero el conteo total se mantenía en 30 porque los viejos se expulsaban al
mismo ritmo (`LTRIM`), así que comparar solo el conteo total antes/después leía "no corrió" cuando
en realidad sí había captura real. No es un bug de captura de `NetworkCollector`, es un bug de cómo
el reporte interpretaba la métrica. `..._150724.md` sumó además un hallazgo aparte: un override de
país/IP colgado de otra corrida en una escena que no usa VPN (anomalía marcada explícitamente en
el propio reporte). Corregido en `sesiones_38.md` (fuera de rango) — evidencia física del fix:
`5_caso_conexion_red_20260817_152225.md`, que sí refleja captura confirmada (`1 -> 26 eventos`)
tras el ajuste, aunque con una discrepancia nueva y menor detectada ahí mismo (reset de uid
reportado como verificado pero el `GET` posterior devolvió 200 con estado en vez del 404
esperado).

## Tabla completa

| Archivo original | Escena | Fecha/hora | Resultado / hallazgo |
|---|---|---|---|
| `1_caso_bajo_riesgo_20260817_134749.md` | 1 — jornada normal | 2026-08-17 13:47 | bajo→medio, sin agente verificado en la corrida, sin anomalías |
| `1_caso_bajo_riesgo_20260817_155653.md` **(ganador, no se borra)** | 1 — jornada normal | 2026-08-17 15:56 | medio→bajo→medio, sin anomalías; `notif_niveles.medio=True` vigente al cierre |
| `2_demo_exfil_20260817_135016.md` | 2 — exfiltración | 2026-08-17 13:50 | escalación completa medio→alto→crítico→alto, sin anomalías (corrida previa al bug de estado sucio) |
| `2_demo_exfil_20260817_145646.md` | 2 — exfiltración | 2026-08-17 14:56 | **bug de estado sucio**: aterrizó directo en crítico (90.9) desde el primer dato — ver sección dedicada arriba |
| `2_demo_exfil_20260817_145916.md` | 2 — exfiltración | 2026-08-17 14:59 | corrida de prueba post-reset manual, confirma causa del bug (medio→bajo→medio, sin crítico) |
| `2_demo_exfil_20260817_150210.md` | 2 — exfiltración | 2026-08-17 15:02 | corrida de prueba post-fix de auto-reset por default, confirma fix (bajo→medio) |
| `2_demo_exfil_20260817_160050.md` | 2 — exfiltración | 2026-08-17 16:00 | variante `--ciclos 10`, alcanzó alto y crítico en la misma corrida |
| `2_demo_exfil_20260817_160546.md` | 2 — exfiltración | 2026-08-17 16:05 | variante `--ciclos 8`, alcanzó alto, no crítico |
| `2_demo_exfil_20260817_160811.md` | 2 — exfiltración | 2026-08-17 16:08 | variante `--ciclos 10`, alcanzó crítico |
| `2_demo_exfil_20260817_161109.md` | 2 — exfiltración | 2026-08-17 16:11 | variante `--ciclos 8`, alcanzó crítico |
| `2_demo_exfil_20260817_161354.md` **(ganador, no se borra)** | 2 — exfiltración | 2026-08-17 16:13 | variante `--ciclos 6`, alcanzó crítico; ninguna de las variantes de esta tanda aterrizó estable en "alto" |
| `3_caso_app_no_monitoreada_20260817_135328.md` **(ganador, no se borra)** | 3 — app no monitoreada | 2026-08-17 13:53 | alto/`alertar`, agente corrió de verdad (2→5 eventos confirmados), sin anomalías |
| `4_catalogo_acciones_20260817_135721.md` **(ganador, no se borra)** | 4 — catálogo de acciones | 2026-08-17 13:57 | confirma el límite de 4/6 acciones con datos reales (`suspender_proceso`, `alertar`, `denegar_carpeta`, `notificar_admin`; `terminar_procesos`/`terminar_y_denegar` no aparecen dentro de esta escena, ver `sesiones_29.md`) |
| `5_caso_conexion_red_20260817_145518.md` | 5 — conexión de red | 2026-08-17 14:55 | **bug de ring-buffer saturado** (`30 -> 30`) — ver sección dedicada arriba |
| `5_caso_conexion_red_20260817_150724.md` | 5 — conexión de red | 2026-08-17 15:07 | mismo bug de ring-buffer + override de país/IP residual de otra corrida (anomalía marcada en el reporte) |
| `5_caso_conexion_red_20260817_152225.md` | 5 — conexión de red | 2026-08-17 15:22 | post-fix, captura confirmada (`1 -> 26` eventos); discrepancia menor nueva en verificación de reset de uid |
| `5_caso_conexion_red_20260818_140438.md` **(ganador, no se borra)** | 5 — conexión de red | 2026-08-18 14:04 | sin transiciones ni acciones registradas en esta corrida puntual; `notif_niveles.medio=True` vigente al cierre |
| `6_demo_umbrales_config_20260817_140927.md` **(ganador, no se borra)** | 6 — umbrales configurables | 2026-08-17 14:09 | RF-13/15/16 demostrados vía `PUT`/`GET` reales, sin uid ni acciones (no aplica a esta escena) |
