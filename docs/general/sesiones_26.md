# Sesión 26 — Escena nueva: `NetworkCollector` / `public_share_accessed`

Fecha: 2026-08-16. Cierra el gap identificado en `sesiones_24.md` (RF-01/HU-01,
"colector de red"): ninguna escena de demo disparaba un evento orgánico de
`NetworkCollector` — el "VPN" de `demo_exfil.py --vpn` siempre fue metadata
sobre eventos de filesystem, nunca una conexión de red real. Script nuevo:
`scripts/caso_conexion_red.py`. No se tocó `hybrid_service.py` ni ninguna
constante de negocio.

## Diseño

Mismo patrón que `caso_app_no_monitoreada.py` (preflight, reset, arranque
manual del agente en otra terminal, monitor con `max_nivel_orden` visto). El
mecanismo de captura: el propio script levanta un listener TCP local por
loopback (`127.0.0.1`) y se conecta a sí mismo — sin terceros, sin internet,
cero comportamiento impredecible (lección de `outlook-marker-inestable-vs-notepad`).
Un puerto nuevo por ciclo (`51000+i`, nunca reusado) para que la tupla
`(pid,ip,puerto)` que diffea `NetworkCollector` sea siempre nueva por diseño,
sin depender del timing exacto del poll del agente (1.0s) ni de la ventana del
Debouncer (2.0s).

Confirmado en código antes de escribir nada: evento generado
`type="public_share_accessed"` (`agent/collectors.py:60`), no está en
`EVENTOS_RECURSO_SENSIBLE` (`hybrid_service.py:58`) → ablandado a
`accion_id="alertar"` mientras `total_events<20`. `isLocalIP`/`role` no se leen
en ningún lado del scoring — el único efecto real es indirecto (diversidad de
tipos/países en IsoForest, features temporales/continuidad en LSTM). Por eso
el objetivo default del script es `medio`, no `alto` — para eso hace falta
combinar con `--vpn`, mismo mecanismo ya existente en `demo_exfil.py`.

## Hallazgo de diseño confirmado en vivo (no verificable solo leyendo código)

Sondeado aparte antes de la corrida completa: cliente y servidor del socket
corren en el mismo PID sobre loopback, así que
`psutil.Process(pid).net_connections()` efectivamente ve **dos** tuplas
`ESTABLISHED` distintas por ciclo (lado cliente: puerto remoto fijo del ciclo;
lado servidor/`accept`: puerto remoto efímero asignado por el SO al cliente) —
confirmado con un probe aislado antes de tocar el agente real:

```
pid=13788 conexiones ESTABLISHED con raddr: 2
  laddr=(127.0.0.1, 51500) raddr=(127.0.0.1, 59782)
  laddr=(127.0.0.1, 59782) raddr=(127.0.0.1, 51500)
```

## Bug real encontrado y corregido durante la validación: preflight se auto-bloqueaba

`marcador_en_uso()` replica el matching exacto de `NetworkCollector`
(substring sobre cmdline completo). Al arrancar el agente real con
`--process-marker caso_conexion_red.py`, el **propio cmdline del agente**
contiene ese string (como valor del argumento) — el preflight, tal como estaba
escrito, lo detectaba como "otro proceso ya tiene el marcador" y abortaba
siempre que el agente ya estuviera corriendo. Esto habría bloqueado cualquier
segunda corrida/re-take mientras el agente de la toma anterior siguiera vivo
en su terminal — un escenario realista de grabación, no un caso de borde.

Fix aplicado: `_es_proceso_agente()` excluye del chequeo cualquier proceso
cuyo cmdline contenga `agent.main` (es el agente, no un conflicto real) antes
de evaluar el marcador. `scripts/caso_conexion_red.py`, funciones
`_es_proceso_agente`/`marcador_en_uso`.

## Validación end-to-end real (agente real + API real, Redis real vía Upstash)

- API: `.venv/Scripts/python.exe -m uvicorn app.scoring.main:app --port 8001`
  desde `api/`, `.env` real (`SCORING_FAKE_REDIS=0`, confirmado). Sin
  `docker compose` (ver memoria `docker-compose-api-roto`).
- `GET /config/acciones` verificado antes de sacar conclusiones (protocolo
  obligatorio, no confiar en memoria de sesión anterior):
  `{"bajo":"alertar","medio":"alertar","alto":"terminar_procesos","critico":"terminar_y_denegar"}`
  — coincide con `ACCIONES_DEFAULT`, sin override activo.
- Agente real: `python -m agent.main --uid demo-conexion-red --process-marker
  caso_conexion_red.py --dry-run-enforcement --api-url http://127.0.0.1:8001`.
- Reset limpio del uid antes de cada corrida (`POST /usuarios/{uid}/reset`,
  confirmado `200 {"reset":true}`).

### Corrida 1 — sin VPN, 25 ciclos (comportamiento default)

```
+30 evento(s) -> nivel=medio score=66.85 accion=alertar
nivel maximo observado: medio
```

Confirmado en el log del agente: **34 eventos `public_share_accessed`** reales
(no simulados) para 25 ciclos — más que el mínimo garantizado por diseño (25,
un lado cliente por ciclo), consistente con el hallazgo de las dos tuplas por
ciclo, aunque no exactamente 50 (algunos ciclos solo alcanzaron a registrar un
lado antes de que la conexión se cerrara). Nivel `medio` como predijo el
diseño por analogía estructural con `caso_app_no_monitoreada.py` (repetir
siempre el mismo tipo de evento sube el score de forma asintótica sin superar
`medio` sin un segundo factor).

### Corrida 2 — con `--vpn RU --vpn-desde-ciclo 13`, 25 ciclos

Alcanzó nivel `alto` (score 77.75). **Con un caveat honesto**: en el momento
exacto de esa lectura, el evento más reciente procesado por la API no fue
necesariamente uno de los eventos de red del ciclo VPN sino un evento de
`app_enabled`/`app_disabled` generado como ruido de fondo por procesos cortos
lanzados por el propio entorno de validación (ver sección siguiente) — la
escalada a `alto` combinando red+VPN es plausible y consistente con el
mecanismo, pero esta corrida puntual no aísla limpiamente la atribución. Antes
de grabar la variante VPN, repetir esta corrida en una máquina sin procesos de
fondo ajenos a la escena.

### Contaminación real observada: ruido de `ProcessCollector`, no de `NetworkCollector`

Durante la validación, el propio proceso de testing (llamadas cortas
`python -c "...load_dotenv()..."` usadas para leer las API keys sin
imprimirlas, y comandos de diagnóstico) generó eventos `app_enabled`/
`app_disabled` — `ProcessCollector` no tiene ningún filtro (`agent/collectors.py:193-227`,
ya documentado como ruido de fondo en
`docs/general/diagnostico_viabilidad_escenas_demo_adicional.md`). Este ruido
contaminó las lecturas de score entre corridas, pero **no contaminó el propio
mecanismo de `NetworkCollector`**: en ningún momento apareció un evento
`public_share_accessed` que no viniera del PID marcado — la separación por
`scope="marked"` se sostuvo. Confirma la hipótesis del diseño original (punto
5 del pedido): el riesgo de "ruido" de esta escena específica, a diferencia
del caso histórico de `ProcessCollector`, es estructuralmente bajo porque
`NetworkCollector` sí filtra por proceso — el ruido que sí apareció es un
problema ya conocido y preexistente de un colector distinto, no algo que esta
escena introduce.

**Recomendación operativa para la grabación real**: no correr scripts ni
comandos de diagnóstico ajenos a la escena mientras el agente esté sondeando
— mismo consejo ya documentado en `DEMO.md` ("cerrar procesos de fondo que
generen muchos eventos"), reconfirmado aquí con evidencia concreta.

## Limpieza

`python -m agent.main --revert` (revierte ACL + limpia `country_override.txt`/
`islocalip_override.txt`), `POST /usuarios/demo-conexion-red/reset`, agente y
API detenidos.

## Estado y recomendación

**Apta para grabar, con dos ajustes ya aplicados y uno pendiente de re-confirmación:**

1. El mecanismo central (socket loopback controlado, captura real por
   `NetworkCollector`, tipo `public_share_accessed`) funciona end-to-end
   contra agente y API reales — no es una promesa teórica, se validó con
   eventos reales en el log.
2. El bug de preflight (auto-bloqueo contra el propio agente) ya está
   corregido en el script.
3. Pendiente antes de grabar: repetir la Corrida 2 (`--vpn`) en una máquina
   limpia, sin procesos de diagnóstico corriendo en paralelo, para confirmar
   con atribución limpia que la combinación red+VPN llega a `alto` por el
   mecanismo esperado y no por ruido coincidente. La Corrida 1 (default, sin
   VPN) no tiene esta duda — quedó limpia.
