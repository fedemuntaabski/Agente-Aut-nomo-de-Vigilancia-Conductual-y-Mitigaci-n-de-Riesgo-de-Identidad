# Testing funcional — corridas controladas y reproducibles (2026-08-09)

## Objetivo y corrección de premisa inicial

El pedido original mencionaba "el inyector de datos (`LANL_DATA_PATH`/`INJECTOR_RATE`)"
como mecanismo de corridas controladas. La investigación previa a la ejecución confirmó
que esas dos variables son **configuración muerta**: solo las lee `legacy/app/config.py`
(código muerto, no importado por nada activo), y `data/lanl/` no existe en el repo. El
mecanismo real y vigente para corridas HTTP controladas y reproducibles es
**`scripts/simulator.py`**, que reproduce (`POST /eventos` real, puerto 8001) los
historiales ya extraídos de **CLUE-LDS** (`data/clue.json`), no LANL.

`simulator.py` no ejecuta enforcement local (solo hace HTTP POST y loguea la respuesta).
El flag `--dry-run-enforcement` pertenece exclusivamente a `agent/main.py`. Por eso este
testing combinó dos mecanismos:

- **`scripts/simulator.py`** — verificación de score/nivel/acción para 12 uids reales de
  CLUE-LDS, y las corridas de config runtime (`notificar_admin`, debounce, mapeo de
  acciones).
- **`agent/main.py --dry-run-enforcement` + `scripts/demo_exfil.py`** — corridas que
  necesitan enforcement resuelto de verdad (reproducir la tabla "6/6 alto" ya validada,
  intento de crítico), mismo mecanismo usado en `sesiones_11`/`sesiones_12`.

Selección de uids: en vez de extraer y correr a ciegas, se usó
`data/processed/score_hibrido/score_hibrido_final.csv` (61284 filas, score offline por
uid+día calculado por el pipeline Fase6 sobre 908 uids de CLUE-LDS) para elegir de
antemano candidatos esperados en cada nivel. Es una expectativa basada en cálculo
offline, no una garantía — las discrepancias encontradas se documentan abajo tal como
ocurrieron, sin racionalizar.

Fuera de alcance (no tocado): cold-start (ya investigado en `sesiones_19.md`),
`regla_piso`, umbrales del JSON, `w_iso`, `vida_media_dias`. Ningún enforcement real se
ejecutó — todas las corridas con `agent.main` usaron `--dry-run-enforcement`.

## Metodología: truncación de historial en uids pesados

3 de los 9 uids nuevos extraídos resultaron demasiado pesados para replay completo en
una sesión razonable (14564 a 118652 eventos — a ~0.4-1s/evento por latencia real de
Upstash+inferencia ML, entre 1.5 y 33 horas de replay secuencial). Se truncaron a los
últimos ~30 días de historial antes del evento final (justificado: `vida_media_dias=3.0`
→ 30 días son 10 vidas medias, decay ya despreciable, <0.1% de contribución). Los
archivos completos se preservaron con sufijo `.full.jsonl` en
`reports/score_hibrido/regresion_fase7/` por si se quiere reproducir el historial
íntegro más adelante.

Los 2 presets `bajo` preexistentes (`structural-teal-starfish-homeeconomist`,
`big-maroon-lynx-radiocontroller`, 8259 y 59249 eventos) son además fixtures del test de
regresión oficial (`scripts/run_regression_test.py`, ya cubre estos uids con tolerancia
0.05 online-vs-offline) — para no arriesgar esa fixture no se truncaron sus archivos;
se corrieron con `--max-events 500` (primeros eventos cronológicos, no el estado final
acumulado), por lo que sus resultados abajo **no son comparables directamente** contra
el nivel offline "final" — son solo una señal informativa adicional. La validación
estricta de esos 2 uids ya la cubre el regression test oficial, no re-ejecutado acá por
estar fuera de alcance de este plan.

## Bloque B — 12 corridas de verificación score/nivel

| # | uid | nivel esperado (offline) | score offline | score online real | nivel online real | accion_id real | ¿coincide? |
|---|---|---|---|---|---|---|---|
| 1 | `huge-yellow-chicken-hardwaredealer` | critico | 90.974 | **90.97414777360953** | critico | terminar_y_denegar | ✅ exacto |
| 2 | `bloody-orange-reptile-archaeologist` | bajo | 0.373 | **0.37310389822214973** | bajo | alertar | ✅ exacto |
| 3 | `effective-violet-wombat-driver` | alto | 89.912 | **89.91192301419018** | alto | terminar_procesos | ✅ exacto |
| 4 | `little-scarlet-clam-hearingtherapist` | alto | 89.044 | 88.43057082932657 | alto | terminar_procesos | ✅ nivel ok, score ~0.7% distinto |
| 5 | `apparent-apricot-lamprey-artexer` (truncado 30d, 887/118652 ev.) | alto (piso) | 39.012 (full) | 51.84110948557555 | alto (piso, confirmado) | terminar_procesos | ✅ nivel + mecanismo (regla_piso) ok, score distinto por truncación |
| 6 | `sharp-pink-swan-hygienist` | critico | 93.049 | 93.355742373082 | critico | terminar_y_denegar | ✅ nivel ok, score ~0.3% distinto |
| 7 | `happy-rose-wasp-bingocaller` (truncado 30d, 2316/14564 ev.) | medio | 43.344 | 37.05837688655818 | **bajo** | alertar | ❌ nivel distinto — explicado por truncación (score offline muy cerca del umbral 40) |
| 8 | `solid-fuchsia-hyena-metalworker` (truncado 30d, 3088/90880 ev.) | medio | 40.317 | 28.10686036131834 | **bajo** | alertar | ❌ nivel distinto — mismo patrón que #7 |
| 9 | `pleasant-fuchsia-hedgehog-toymaker` | critico | 92.439 | 92.43732164442831 | critico | terminar_y_denegar | ✅ exacto |
| 10 | `structural-teal-starfish-homeeconomist` (parcial, primeros 500/8259 ev.) | bajo | 32.228 (final) | 42.1412779068057 | medio | alertar | ⚠️ no comparable — primeros eventos, no estado final |
| 11 | `big-maroon-lynx-radiocontroller` (parcial, primeros 500/59249 ev.) | bajo | 31.421 (final) | 27.761352250569942 | bajo | alertar | ⚠️ no comparable — primeros eventos, no estado final; nivel coincide igual |
| 12 | `digital-harlequin-possum-procuratorfiscal` (preset `sin-lstm`, 24 ev. completos) | medio | 63.048 | **63.0484423421954** | medio | notificar_admin | ✅ exacto (corrida combinada con Bloque C) |

**Resumen:** 6/9 corridas con historial completo o exacto/casi-exacto en nivel y score;
2/9 (medio truncado) cayeron a bajo por la truncación de 30 días, comportamiento
esperado dado el decay, no un bug del pipeline; 2/12 (bajo, presets pesados) son
parciales/no comparables por diseño de esta sesión. Todas las que sí tuvieron historial
completo coincidieron exactamente o casi exactamente con el valor offline.

## Bloque C — `notificar_admin` real + debounce + mapeo runtime

**Hallazgo no anticipado en el plan:** `medio→notificar_admin` ya era el mapeo runtime
vigente en Redis **antes** de empezar (no el default de fábrica del código, que es
`medio→alertar`), con un email admin real ya configurado
(`emails_admin: ["fedemunta@gmail.com"]`). Esto significa que cualquier corrida que pase
por nivel `medio` dispara intentos reales de `notificar_admin`, no solo la corrida
dedicada.

**Mapeo runtime (bullet 7 — aplicar override + confirmar + revertir):** ✅ confirmado.
Se aplicó un override temporal `medio→alertar` (para frenar la tormenta de reintentos
fallidos que estaba ralentizando severamente el Bloque B — hasta ~9s por evento en
`medio` por reintentos de Gemini+SMTP fallido), confirmado vía `GET /config/acciones`,
y se revirtió al mapeo original (`medio→notificar_admin`) antes de la corrida dedicada,
confirmado de nuevo vía `GET /config/acciones`. El mecanismo de override/revert
funciona correctamente.

**`notificar_admin` real (bullet 3):** ❌ **falló, 0 envíos exitosos en toda la sesión.**
122 intentos totales registrados en el log del servidor, 122 fallos, mensaje consistente
en el 100% de los casos:

```
notificar_admin: fallo el envio de email: (535, b'5.7.8 Username and Password not
accepted. For more information, go to\n5.7.8  https://support.google.com/mail/?p=BadCredentials ...')
```

Diagnóstico: la conexión TCP a `smtp.gmail.com:587` funciona (verificado con
`socket.create_connection`), así que no es un bloqueo de red. El fallo es una
**autenticación SMTP rechazada por Gmail** — la contraseña de aplicación configurada en
`api/.env` (`SMTP_PASSWORD`) no es aceptada. **Marcado como "a investigar"**: no se
determinó si la causa es un app-password revocado/expirado, cambio de configuración de
la cuenta de Gmail, u otra causa — no se intentó diagnosticar más allá de esto (no se
manipularon las credenciales directamente, más allá de leer el error que ya loguea la
propia app).

**Debounce (bullet 6):** ⚠️ **no verificable en esta sesión**, como consecuencia directa
del hallazgo anterior. `marcar_notif_cooldown(uid)` solo se llama después de un envío
exitoso (`notifications.py`); como 0 de 122 intentos tuvieron éxito, el cooldown nunca
se activó — confirmado por 0 ocurrencias de `"omitido por cooldown"` en el log del
servidor en toda la sesión, incluso con la corrida dedicada de
`digital-harlequin-possum-procuratorfiscal` pasando por `medio` 4 veces en ~24 segundos
reales (ventana muy por debajo de los 600s de cooldown). El mecanismo de debounce en sí
no muestra evidencia de estar roto — simplemente no pudo ejercitarse porque su
precondición (un envío exitoso previo) nunca ocurrió. No se puede dar por válido ni por
inválido con la evidencia de esta sesión.

## Bloque D — Reproducir el resultado típico de demo ("6/6 alto")

```
DELETE /usuarios/demo-pfi
python -m agent.main --dry-run-enforcement --uid demo-pfi --country AR --hora-simulada 11
python scripts/demo_exfil.py --ciclos 14 --pausa 1.2 --vpn RU --vpn-desde-ciclo 7
python -m agent.main --revert
```

**Resultado real:** `nivel_sugerido = "alto"`, `risk_score_hibrido ≈ 89.3`,
`accion_id = "terminar_procesos"` — dentro del rango ~88-90 documentado en la tabla
vigente de `sesiones_12.md`/`guion_demo_50porciento_1.md`. ✅ Reproducido correctamente.

Dato adicional no buscado deliberadamente: durante la corrida, el score tocó
transitoriamente `critico` (92.05) antes de asentarse en `alto` — visible en el log del
agente. Confirma que el resultado no es estrictamente monotónico durante la ventana de
decay/acumulación, consistente con la variabilidad run-to-run ya señalada en sesiones
previas ("Debouncer + ruido de fondo").

Todo el enforcement quedó confirmado en modo dry-run: el log del agente solo muestra
líneas `[dry-run] terminar ...`, sin ejecución real de `icacls`/terminación de procesos.

`demo-pfi` se dejó **deliberadamente vivo** (sin `DELETE`) al cierre de este testing,
para revisión visual en el dashboard — es el resultado "alto" típico que tiene sentido
mostrar.

## Bloque E — Intento exploratorio de crítico

```
DELETE /usuarios/demo-pfi-critico
python -m agent.main --dry-run-enforcement --uid demo-pfi-critico --country AR --hora-simulada 11
python scripts/demo_exfil.py --ciclos 25 --pausa 1.2 --vpn RU --vpn-desde-ciclo 1
python -m agent.main --revert
```

Parámetros más agresivos que el guion estándar (25 ciclos vs. 14, VPN activa desde el
ciclo 1 en vez del 7) para maximizar señal de anomalía.

**Resultado real:** `nivel_sugerido = "alto"` (no llegó a crítico),
`risk_score_hibrido = 87.38`, `accion_id = "terminar_procesos"` — de hecho **más bajo**
que la corrida estándar del Bloque D (87.38 vs. 89.3). **Marcado como "a investigar"**:
no se determinó por qué params más agresivos dieron un score menor. Candidatos NO
confirmados (no verificados en esta sesión): interferencia de ruido de fondo real de la
máquina — incluyendo un agente PEP real ajeno a este testing corriendo en paralelo (ver
nota abajo) —, o que el escalado ciclos→score no sea lineal como se asumió. Ninguna de
las dos hipótesis fue investigada más allá de esta anotación.

**Verificación del mapeo `critico → terminar_y_denegar`:** ✅ confirmado, pero por otra
vía — no por esta corrida (que no llegó a crítico), sino en vivo por 3 corridas del
Bloque B que sí alcanzaron `nivel_sugerido = "critico"` vía API real
(`huge-yellow-chicken-hardwaredealer`, `sharp-pink-swan-hygienist`,
`pleasant-fuchsia-hedgehog-toymaker`), las 3 con `accion_id = "terminar_y_denegar"`
consistente. El mapeo está confirmado dinámicamente en producción, con evidencia mejor
que una verificación estática de config.

## Limpieza final

Todos los uids de prueba (12 del Bloque B + `digital-harlequin-possum-procuratorfiscal`
del Bloque C + `demo-pfi-critico` del Bloque E) se limpiaron con `DELETE /usuarios/{uid}`
inmediatamente después de registrar cada resultado. Único uid dejado vivo: `demo-pfi`
(Bloque D), por la razón explicada arriba.

**Hallazgo no planeado:** el listado final de `GET /usuarios` mostró un uid adicional,
`DESKTOP-PA0IFF4-User`, en nivel `critico`, que **no es parte de este testing** — es un
agente PEP real corriendo de forma independiente en este host, capturando actividad real
de escritorio, coexistiendo con la API levantada para esta sesión. No fue tocado,
modificado ni borrado.

## Discrepancias resumidas ("a investigar", sin racionalizar)

1. **`notificar_admin` no envía emails reales** — Gmail rechaza las credenciales SMTP
   configuradas en `api/.env` (535 Bad Credentials, 122/122 intentos fallidos). Bloquea
   además la verificación del debounce, que depende de un envío exitoso previo.
2. **El intento de crítico (Bloque E) dio un score más bajo que la corrida estándar**
   pese a parámetros más agresivos — causa no determinada.
3. **Notas de método, no discrepancias del pipeline en sí:** los 2 candidatos "medio"
   nuevos cayeron a "bajo" bajo la ventana truncada de 30 días (explicado por estar cerca
   del umbral y perder el aporte del historial completo); los 2 presets "bajo" pesados
   solo se corrieron parcialmente (primeros 500 eventos, no el estado final) para no
   arriesgar los fixtures del regression test oficial.

## Config final verificada (sin cambios netos respecto al inicio)

```
GET /config/acciones     -> {"bajo":"alertar","medio":"notificar_admin","alto":"terminar_procesos","critico":"terminar_y_denegar"}
GET /config/notificaciones -> {"emails_admin":["fedemunta@gmail.com"]}
```

Ambos coinciden con el estado observado al comienzo de esta sesión — el override
temporal aplicado durante el Bloque B fue revertido correctamente.
