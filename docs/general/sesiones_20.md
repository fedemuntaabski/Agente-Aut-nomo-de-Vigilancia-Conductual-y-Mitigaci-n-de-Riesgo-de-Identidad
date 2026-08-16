# Sesión 20 — Escena demo "acceso a canal de comunicación no monitoreado" (AppAccessCollector)

Objetivo: implementar la escena adicional de demo evaluada en
`docs/general/diagnostico_viabilidad_escenas_demo_adicional.md` (idea 2, "viable con ajustes
menores"), resolver los tres ajustes pendientes que ese diagnóstico dejó abiertos, y validarla
de punta a punta contra Redis/Postgres reales.

## 1. Implementado

`scripts/caso_app_no_monitoreada.py` (nuevo). Sigue el patrón real de `demo_exfil.py` — no usa
`TestClient`/`SCORING_FAKE_REDIS=1`, no arranca ni orquesta el agente (eso sigue siendo manual,
en otra terminal) — y agrega un rol de monitor/reporter vía lecturas puras a la API
(`GET /usuarios/{uid}/score`, `GET /usuarios/{uid}/eventos-recientes`), sin escribir nunca en
Redis/Postgres directo.

- uid propio: `demo-canal-no-monitoreado` (no pisa historial de `demo-pfi`).
- Marcador default: `outlook.exe` (confirmado instalado en esta máquina, ver §2; `thunderbird.exe`
  no está instalado acá — overrideable con `--app-marker`).
- Preflight (punto 4 del pedido): chequea con `psutil.process_iter()` si el marcador ya está
  corriendo *antes* de indicarle al operador que arranque el agente; si está corriendo, avisa y
  aborta (sin eso, el agente no genera `app_enabled` porque el proceso ya estaba en su primer
  snapshot).
- No orquesta apertura/cierre de la app real — el guion asume que el operador abre y cierra
  Outlook a mano en cámara (evita tocar el perfil de correo real del usuario de forma
  automatizada, ver §3).
- No promete ni intenta ningún kill del proceso de la app (punto 5): el reporte final solo
  muestra nivel/score/acción, nunca un intento de enforcement sobre el proceso vigilado.
- Encuadre narrativo en los prints: "acceso a un canal de comunicación no monitoreado", sin
  vocabulario de exfiltración/compresión/cloud-sync.

## 2. `GET /config/acciones` contra Redis real (punto 2)

Levantada la API local (`uvicorn app.scoring.main:app --port 8001`, `.env` real del repo,
confirmado `redis_modo=real` vía `/health`) y consultado:

```
GET /config/acciones
{"bajo":"alertar","medio":"alertar","alto":"alertar","critico":"terminar_y_denegar"}
```

**El override `alto → alertar`** que `docs/general/diagnostico_score_alto_visual.md` había
documentado el 2026-08-11 (y que `sesiones_19.md`/`sesiones_9.md` decían no reconfirmado) **sigue
activo hoy**. Implicancia directa para el guion: si la escena llega a nivel "alto", lo que se va
a ver en pantalla es `accion_id=alertar` — igual que en "medio" (ver §4, además da igual en la
práctica dado el hallazgo de §4). No se modificó el mapeo — solo lectura, como pidió el punto 2.

## 3. Decisión sobre la corrida de validación (acordada con el autor)

Para no arriesgar el perfil real de Outlook de la máquina (sync, diálogos de cuenta, cierre no
limpio de un cliente de mail real), la validación de punta a punta usó `notepad.exe` como
stand-in del marcador, vía `--app-marker notepad.exe` tanto en el agente como en el script. El
script que queda en el repo para grabar sigue con default `outlook.exe`; el stand-in fue
exclusivamente para esta corrida de prueba.

Nota técnica encontrada en el camino: en Windows 11 el Notepad moderno es una app empaquetada —
`subprocess.Popen(["notepad.exe"])` lanza un stub que sale casi enseguida mientras el proceso real
queda en otro PID. `proc.terminate()` sobre el handle de `Popen` no cierra la ventana real; hubo
que ubicar el PID real vía `psutil.process_iter()` y matarlo ahí. Irrelevante para el script final
(no cierra nada programáticamente), pero documentado por si se reutiliza el patrón en otro lado.

## 4. Corrida de validación end-to-end (punto 6) — resultado

Con la API real arriba y el agente real corriendo (`--uid demo-canal-no-monitoreado
--app-marker notepad.exe --dry-run-enforcement`, uid reseteado antes de arrancar):

- **Cold-start (evento #1, `login_successful`)**: `score=23.0`, `nivel=bajo`,
  `cobertura=parcial`, `accion_id=alertar`. (Nota: una corrida previa con el mismo uid sin reset
  mostró `score=96.89`/`crítico` — era estado residual de una prueba anterior, no comportamiento
  real; confirmado reproducible el resultado limpio tras `POST /usuarios/{uid}/reset`.)
- Se generaron ~15 ciclos de apertura/cierre real del marcador (~90+ eventos `app_enabled`/
  `app_disabled`, tope de `eventos-recientes` en 30 alcanzado) a lo largo de ~7 minutos.
- **El score sube de forma asintótica y se estabiliza en nivel "medio"**, entre score ~53 y ~60,
  sin llegar nunca a "alto" dentro de la ventana de prueba. `accion_id=alertar` en todo momento
  (consistente tanto con el mapeo default de "medio" como con el override vigente de "alto", ver
  §2 — la acción mostrada no cambia aunque suba de nivel).
- **`regla_piso` nunca se disparó** (ningún modelo marcó anomalía independiente) en esta corrida.
  Contraste con el caso histórico documentado en
  `docs/general/diagnostico_score_alto_visual.md` (`app_disabled score=26.46 nivel=Alto` vía
  regla_piso): esa corrida tenía un override de país/VPN activo en simultáneo
  (`COUNTRY_OVERRIDE_FILE`/`ISLOCALIP_OVERRIDE_FILE`, mecanismo de `demo_exfil.py --vpn`). Esta
  corrida arrancó deliberadamente **sin** esos overrides (se encontraron y limpiaron restos de una
  sesión `demo_exfil.py --vpn` anterior, para tener una baseline representativa) — la hipótesis más
  probable es que el "Alto" histórico dependía del contexto de país/VPN simulado, no del evento de
  app por sí solo.
- Efecto colateral observado y digno de nota: el propio polling de monitoreo (llamadas `curl`
  repetidas) y los comandos de shell usados para orquestar la prueba generan procesos
  (`curl.exe`, `bash.exe`, etc.) que `ProcessCollector` también reporta como `app_enabled`/
  `app_disabled` genérico (mismo `event_type` que `AppAccessCollector`, sin forma de distinguir
  el origen desde la API) — coincide exactamente con el hallazgo de ruido de fondo que el
  diagnóstico ya documentaba para la idea 1. No invalida la escena (la app real sigue siendo la
  que más volumen de eventos aporta), pero explica parte de la subida gradual entre ciclos.

**Ajuste aplicado al script en base a este resultado**: `--objetivo-nivel` default cambiado de
`alto` a `medio` (alcanzable en una toma corta), con nota en el docstring y en el `--help`
explicando que llegar a "alto" de forma confiable requiere o bien muchos más ciclos de
apertura/cierre, o combinar con el mecanismo de override de país/VPN existente
(`demo_exfil.py --vpn`) — no se tocó `hybrid_service.py` ni ninguna constante de negocio.

## 5. Duración estimada de la escena para el guion de grabación

Con objetivo "medio" (nuevo default): 3-5 ciclos de apertura/cierre real de Outlook alcanzan un
score visible en el rango medio en aproximadamente 1-2 minutos (extrapolando de esta corrida,
donde ya a los primeros ~4-5 ciclos el score rondaba 45-50). Si se quiere apuntar a "alto" en
cámara, no usar solo esta escena — combinarla con el override de país/VPN ya existente o aceptar
una toma más larga (varios minutos, muchos más ciclos).
