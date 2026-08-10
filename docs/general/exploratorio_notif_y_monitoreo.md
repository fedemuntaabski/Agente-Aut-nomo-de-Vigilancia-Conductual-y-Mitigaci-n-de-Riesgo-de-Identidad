# Exploratorio: notificar_admin (SMTP) y alcance de monitoreo del agente

Sesión solo-lectura, sin cambios de código ni de configuración. Fecha: 2026-08-10.

## 1. Configuración de `notificar_admin`: ¿de dónde a dónde manda el mail?

### Hallazgos verificados

- **Shadowing `.env` (raíz vs `api/.env`)**: reconfirmado, sigue vigente el fix documentado en `sesiones_7.md`. `api/app/scoring/main.py:25-30` carga primero el `.env` de raíz completo (`load_dotenv`), y luego lee `api/.env` con `dotenv_values` copiando a `os.environ` **solo** las keys `SMTP_*`/`GEMINI_*` que no estén ya seteadas. El `.env` de raíz no define ningún `SMTP_*`, así que no hay conflicto real hoy: `api/.env` gana sin oposición.
- **`SMTP_FROM` hoy** (`api/.env:14-18`): `SMTP_FROM=fedemunta@gmail.com`, junto a `SMTP_HOST=smtp.gmail.com`, `SMTP_USER=fedemunta@gmail.com`, `SMTP_PASSWORD` seteado (no vacío).
- **`emails_admin` hoy — confirmado en vivo**, leyendo directo la key Redis `scoring:config:emails_admin` (GET, sin levantar API, sin escribir nada):
  ```
  {"emails_admin": ["fedemunta@gmail.com"]}
  ```
  Coincide con lo documentado en `sesiones_16.md:138-141` (se dejó una sola dirección real tras probar con dos) y con `plan_testing_funcional_inyector.md:79-86` (sesión 2026-08-09, runtime state consistente).
- **Código de armado del mail** (`api/app/scoring/notifications.py:273-357`): `remitente = os.getenv("SMTP_FROM", user)` (línea 294) → `msg["From"] = remitente` (345); `emails = get_emails_admin()` (280) → `msg["To"] = ", ".join(emails)` (346). No hay ninguna lógica adicional que redirija el destinatario. Falla silenciosa: catch genérico (línea 355) solo loguea, nunca interrumpe `POST /eventos`.
- **`emails_admin` — dueño del código**: `api/app/scoring/config_store.py:131` (`EMAILS_ADMIN_REDIS_KEY = "scoring:config:emails_admin"`), default `[]` si la key no existe (136-137). `GET/PUT /config/notificaciones` en `api/app/scoring/routes.py:288-299`; `PUT` reemplaza la lista completa, no hace merge.

### Hallazgo no pedido, pero relevante

`docs/general/plan_testing_funcional_inyector.md:96-112` (sesión 2026-08-09) registra **0/122 envíos reales exitosos** de `notificar_admin`, todos con:
```
(535, b'5.7.8 Username and Password not accepted...')
```
Gmail rechazando las credenciales de `api/.env`. Coincide con memoria ya guardada de sesiones anteriores. El archivo `api/.env` en disco tiene mtime posterior (2026-08-10) a esa sesión fallida — posible rotación de password desde entonces — pero **no hay evidencia en código ni en docs de que el problema se haya resuelto**. No se debe asumir que el envío funciona hoy sin una prueba de humo real (no se hizo en esta sesión: enviar un mail real es un efecto no reversible y quedaba fuera de alcance de "solo lectura").

### Opinión / recomendación

- Confirmado: `SMTP_FROM` y la única entrada de `emails_admin` son hoy la misma dirección (`fedemunta@gmail.com`). Es válido y esperado para esta entrega — es la única casilla real de la que dispone el autor para verificar. En un escenario real, `From` normalmente sería una casilla de sistema (`alertas@empresa.com`) y `emails_admin` la del equipo de seguridad, direcciones distintas. Vale dejarlo anotado en la documentación para que quede claro que la coincidencia es una simplificación de alcance, no una limitación de diseño.
- Antes del 18/08, recomendado un smoke-test real de envío (fuera de esta sesión) para saber si el 535 sigue vigente o si la rotación de password ya lo resolvió. Si sigue fallando, `notificar_admin` sigue siendo una acción válida (no rompe `POST /eventos`, solo loguea el fallo) pero no cumple su función end-to-end — vale que quede explícito en el manual de demo si no se llega a confirmar antes.

## 2. ¿El agente monitorea toda la máquina o solo la carpeta de la demo?

### Hallazgos verificados, por colector (`agent/collectors.py`)

- **`FileSystemCollector`** (líneas 111-190): scopeado a `watch_dir`, default `DEMO_ROOT/confidencial` (`agent/config.py:19-20,120,126`). Único colector con límite real de ruta.
- **`ProcessCollector`** (líneas 193-227): barre **toda la máquina** vía `psutil.process_iter()` (línea 208), sin ningún filtro — cada PID nuevo/desaparecido se convierte en `Signal`.
- **`AppAccessCollector`** (líneas 234-288): también recorre `psutil.process_iter()` completo (línea 267), pero filtra por allowlist de 12 nombres antes de generar evento — `DEFAULT_APP_MARKERS` (`agent/config.py:29-35`: 7z, winrar, dropbox, onedrive, outlook, thunderbird, etc.).
- **`NetworkCollector`** (líneas 291-372): modo default `NETWORK_SCOPE_MARKED` (scopeado a `process_markers`); modo `NETWORK_SCOPE_ALL` sin filtro salvo propio-PID/propio-usuario — el propio docstring reconoce que ese modo trae más ruido.
- **Poll interval**: único para los 4 colectores, `agent/main.py:214-219`, `time.sleep(cfg.poll_interval_sec)`, default 1.0s (`agent/config.py:51`).

### `Debouncer` — qué limita y qué no

`agent/collectors.py:74-102`: cooldown por `dedup_key` (2.0s) + cap rolling de 180 eventos/min (`agent/config.py:52-58`). Se aplica **después** de que cada colector ya corrió su `.poll()` completo (`agent/main.py:214-219`) — limita solo lo que se **envía** a la API. No reduce el costo interno de recorrer `psutil.process_iter()`/`net_connections()`, que corre completo, sin acotar, en cada ciclo de 1s, independientemente de cuánto filtre después el debounce.

### ¿Diseño deliberado o accidente?

- Es exactamente la misma causa que ya está anotada en el checklist de cumplimiento: `docs/general/checklist_cumplimiento_50.md:34`, RNF-02 "Parcial" — "los 3 colectores recorren `psutil.process_iter()` completo cada ciclo, costo no acotado ni medido". No hay hallazgo adicional más allá de eso.
- `DEMO_ROOT` como scope de seguridad está documentado en `CLAUDE.md:53,59`, pero explícitamente para **enforcement** ("Que el agente actúe solo dentro de `DEMO_ROOT`"), no para el alcance de captura de los colectores. No hay ninguna justificación escrita de por qué `ProcessCollector`/`NetworkCollector` escanean todo el sistema — es cómo quedó implementado, no una decisión documentada.
- Consistente con `docs/general/guion_demo_50porciento_1.md:70-72`: recomienda cerrar apps de fondo (OneDrive, Dropbox, clientes de mail) antes de la demo para reducir ruido en la curva de score — confirma que ese ruido es justamente consecuencia de que `AppAccessCollector` ve actividad real de escritorio. Comportamiento esperado y ya documentado, con workaround operativo, no bug.

### Opinión / recomendación (separada de los hallazgos)

**a) ¿Problema práctico para testear hoy?** Sí genera ruido/carga innecesaria para pruebas limpias en la máquina del autor. Ya existe alternativa documentada y no siempre usada: `scripts/simulator.py`, que reproduce contra la API real (`POST /eventos`, puerto 8001) los historiales ya extraídos de CLUE-LDS (`data/clue.json`) — mecanismo pensado para pruebas controladas y reproducibles sin depender de qué esté abierto en la máquina. (`LANL_DATA_PATH`/`INJECTOR_RATE` del `.env` de raíz son configuración muerta, solo leída por `legacy/app/config.py`, no importado — no es esta la alternativa vigente.) Recomendación: usar `simulator.py` para pruebas de regresión/curva de score, reservar `agent.main --dry-run-enforcement` en vivo para validar la captura real y la demo en sí.

**b) ¿Problema de diseño de fondo para un uso real (CU-04/futuro)?** Son dos preguntas distintas y ambas ciertas a la vez, sin contradecirse:
  - Que `ProcessCollector`/`NetworkCollector` vean toda la actividad del endpoint es **correcto por diseño** para un EDR/UEBA real — no tendría sentido que solo mirara una carpeta predefinida, el objetivo es detectar comportamiento anómalo en todo el host.
  - Que `psutil.process_iter()` corra sin acotar en cada ciclo de 1s **sí sería un problema de costo a escala** — no está medido (RNF-02 Parcial), y es exactamente el tipo de optimización (sampling, cache incremental, ajustar poll interval) que se dejaría para una iteración productiva futura, no para este alcance de PFI.

No se aplicó ningún cambio de código ni de configuración en esta sesión.
