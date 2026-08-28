# Diagnóstico: resiliencia del agente ante pérdida de conectividad con la API

Sesión de solo lectura (2026-08-28, rama `analysis/resiliencia-agente-diagnostico`). Sin cambios de comportamiento. Objetivo: entender el estado actual antes de diseñar un buffer/cola de reintento.

## 1. Dónde y cómo el agente envía eventos hoy

`ScoringClient._request()` en [agent/api_client.py:44-49](../../agent/api_client.py#L44-L49) hace el HTTP call real, vía `requests.Session` (`self._session.request(...)`). Librería: **`requests`** ([agent/api_client.py:13](../../agent/api_client.py#L13)), no `httpx`/`urllib`. Llamada **síncrona/bloqueante** — no hay `asyncio`/`await` en `agent/`, el loop principal en `agent/main.py` es `while True` bloqueante.

`ScoringClient.post_event(event)` ([agent/api_client.py:67-71](../../agent/api_client.py#L67-L71)) llama `self._request("POST", "/eventos", json=event)` y `resp.raise_for_status()`.

## 2. Qué pasa concretamente si la llamada falla

`handle_signal()` en [agent/main.py:164-172](../../agent/main.py#L164-L172):

```python
try:
    verdict = client.post_event(event)
except requests.RequestException as exc:
    logger.error("No se pudo enviar el evento %s: %s", signal.event_type, exc)
    return
```

`requests.RequestException` cubre `ConnectionError`, `Timeout`, y (vía `raise_for_status()`) `HTTPError` para respuestas no-2xx. Fallas DNS también salen como `ConnectionError`.

**Comportamiento: log + descarte silencioso.** El evento se pierde, el proceso sigue vivo, el loop principal continúa al siguiente ciclo. Sin re-raise, sin crash. Mismo patrón en `_confirmar_accion()` ([agent/main.py:158-161](../../agent/main.py#L158-L161)).

## 3. Reintento ya existente

Sí, pero limitado — solo a nivel transporte y solo para `ConnectionError`, dentro de `_request()` ([agent/api_client.py:44-65](../../agent/api_client.py#L44-L65)):

```python
attempts = max(1, self.connect_retry_attempts + 1)
for attempt in range(1, attempts + 1):
    try:
        return self._session.request(method, url, timeout=self.timeout_sec, **kwargs)
    except requests.ConnectionError as exc:
        if attempt >= attempts:
            raise
        backoff = self.connect_retry_backoff_sec * (2 ** (attempt - 1))
        jitter = random.uniform(0.0, 0.05)
        time.sleep(backoff + jitter)
```

Defaults: `connect_retry_attempts=2`, `connect_retry_backoff_sec=0.25` ([agent/api_client.py:26-27](../../agent/api_client.py#L26-L27)) → hasta 2 reintentos con backoff exponencial + jitter, 3 intentos totales.

**Limitación clave**: solo cubre `ConnectionError`. No cubre `Timeout` ni respuestas no-2xx — esas se propagan vía `raise_for_status()` fuera del loop de retry, directo a `handle_signal`, donde se loguean y descartan sin reintentar. No hay reintento a nivel de `handle_signal`/loop principal.

## 4. Buffer, cola o persistencia intermedia existente

**Ninguno.** El propio docstring de `agent/main.py` lo documenta como fuera de alcance del PoC ([agent/main.py:18-22](../../agent/main.py#L18-L22)):

```
FUERA DE ALCANCE (prueba de concepto, extensiones futuras):
  - persistencia como servicio de Windows / arranque automático
  - cola persistente, reintentos con backoff, resiliencia a caídas de la API
```

Grep de `deque|queue|Queue|sqlite|json.dump|pickle` en `agent/` no encuentra buffer de eventos. El único `json.dumps` relacionado a persistencia es [agent/enforcement.py:333](../../agent/enforcement.py#L333) — estado de procesos suspendidos para `--revert`, no eventos.

Cada `event` dict se construye en `EventFactory.build` y se pasa directo, local a la función, a `client.post_event()` dentro de `handle_signal()`. Si el POST falla, se descarta ahí mismo — no hay lista/deque/archivo reteniendo eventos pendientes, no hay estado a nivel de módulo.

## 5. Reinicio del agente (crash / reboot / servicio)

No hay servicio Windows real (pywin32). Arranque es vía **Windows Task Scheduler**: `scripts/install_agent_task.ps1` registra la tarea `PFI-AgentePEP` con `/sc onlogon` (`install_agent_task.ps1:29`), corriendo `pythonw.exe -m agent.main` al iniciar sesión — documentado explícitamente como "sin privilegios separados ni supervisión de caídas" (`install_agent_task.ps1:3-5`).

**Todo el estado en memoria se pierde en un reinicio**, incluyendo:
- Snapshots de diff de los 4 collectors: `FileSystemCollector._known` ([agent/collectors.py:129](../../agent/collectors.py#L129)), y los equivalentes en `ProcessCollector`, `AppAccessCollector`, `NetworkCollector`.
- `Debouncer._last_seen`/`_recent` ([agent/collectors.py:91-92](../../agent/collectors.py#L91-L92)).

Ninguno persiste a disco. Al reiniciar, cada collector re-snapshotea desde cero en `__init__` — el próximo poll puede generar una ráfaga de falsos `created`/`started` para todo lo que ya existía (sin continuidad del diff-state entre reinicios).

**Única excepción que sí persiste**: `Enforcer._save_suspended_state` escribe a `DEMO_ROOT/suspended_procesos.json` ([agent/enforcement.py:329-337](../../agent/enforcement.py#L329-L337)) — bookkeeping de procesos suspendidos para `resume_suspended_processes` en `--revert`. Es estado de enforcement, no de eventos/diff.

**Conclusión del punto 4 (agente**: eventos sin enviar en el momento de un crash **se pierden totalmente**, sin excepción.

## 6. Collectors y camino de envío

4 collectors en `agent/collectors.py`, todos poll/diff (sin hooks de SO — ETW/`ReadDirectoryChangesW`/WMI, limitación de PoC documentada en [agent/collectors.py:27-31](../../agent/collectors.py#L27-L31)):

| Collector | Definición | Evento | Trigger |
|---|---|---|---|
| `FileSystemCollector` | [collectors.py:117](../../agent/collectors.py#L117) | `file_created`/`file_written`/`file_renamed`/`file_deleted` | diff de `os.scandir` (`size`, `mtime_ns`) |
| `ProcessCollector` | [collectors.py:211](../../agent/collectors.py#L211) | `app_enabled`/`app_disabled` | diff PID→nombre, filtrado por denylist de ruido |
| `AppAccessCollector` | [collectors.py:260](../../agent/collectors.py#L260) | `app_enabled`/`app_disabled` (`categoria: app_vigilada`) | diff PID→nombre, scoped a allowlist de apps vigiladas — overlap intencional con `ProcessCollector` (limitación documentada, [collectors.py:271-276](../../agent/collectors.py#L271-L276)) |
| `NetworkCollector` | [collectors.py:317](../../agent/collectors.py#L317) | `public_share_accessed` | diff de conexiones ESTABLISHED `(pid, remote_ip, remote_port)` |

**Todos comparten un único funnel de envío**, no caminos separados. En `agent/main.py`:

```python
for signal in source.poll():
    if debouncer.allow(signal):
        handle_signal(signal, factory, client, enforcer)   # main.py:227-234
```

Una sola instancia de `ScoringClient`, `Debouncer` y `EventFactory` compartida entre los 4 collectors ([agent/main.py:208-221](../../agent/main.py#L208-L221)). Un buffer futuro iría en **un solo punto** — dentro de `handle_signal` o entre `Debouncer.allow` y `client.post_event` — no duplicado por collector.

## 7. Volumen/frecuencia estimado (razonado, no medido)

- Loop cadence: `DEFAULT_POLL_INTERVAL_SEC = 1.0` ([agent/config.py:89](../../agent/config.py#L89)) → hasta 60 ciclos/min.
- Debounce por `dedup_key`: `DEFAULT_DEBOUNCE_SEC = 2.0` ([agent/config.py:90](../../agent/config.py#L90)).
- Tope global: `DEFAULT_MAX_EVENTS_PER_MINUTE = 180` ([agent/config.py:91-96](../../agent/config.py#L91-L96)) — subido de un default viejo de 40 porque causaba no-determinismo; comentario del código indica que runs de demo se mantienen &lt;300/min pre-cap.
- `DEFAULT_PROCESS_NOISE_DENYLIST` existe porque, sin filtro, ruido de procesos de sistema agotaba el umbral de `en_aprendizaje` en 1-2 minutos ([collectors.py:214-219](../../agent/collectors.py#L214-L219)) — indica que el ruido pre-filtro ya era del orden de decenas de eventos/min solo por churn de SO.

**Estimado para uso normal de demo**: del orden de **decenas de eventos/min (~10-50)**, acotado duro en 180/min. Extrapolando:
- Desconexión de **minutos** → decenas a un par de cientos de eventos potenciales en el buffer.
- Desconexión de **horas** → miles a decenas de miles de eventos — orden de magnitud manejable en memoria, pero relevante para decidir tamaño/rotación de un buffer con límite.

## 8. Riesgos de tocar esto (orden/dedup/timestamps)

- **Continuidad del diff-state tras crash**: como en el punto 5, un reinicio ya genera ráfagas de falsos positivos por re-snapshot desde cero. Un buffer con reintento que reenvíe eventos viejos mezclados con esa ráfaga podría confundir aún más el orden temporal que ve la API.
- **Sin idempotencia en la API**: el `Debouncer` solo dedupea in-process, ventana de 2s. Un reintento que reenvíe un evento cuyo POST original sí llegó (pero la respuesta se perdió, ej. por timeout) generaría un duplicado en `eventos_crudos` y potencial doble-conteo en el score — la API no tiene idempotency key.
- **Orden importa para el LSTM**: el modelo consume secuencias de 50 eventos. Un buffer que reordene por drops parciales o reintentos fuera de orden podría alterar la secuencia que ve el autoencoder.
- **Timestamps**: eventos bufferizados llevan el `ts` de captura, no el de envío. Si se reenvían mucho después, hay que confirmar que la API tolera eventos "tardíos" sin romper el decay exponencial o el cierre de día — **no verificado en esta sesión**, es diagnóstico del lado agente únicamente.

## Alternativas de alto nivel (sin desarrollar — decisión pendiente del autor)

**A. Archivo local en disco (ej. JSONL) con flush periódico y reintento en el próximo ciclo del loop.**
Sobrevive a crash/reboot del agente — resuelve directamente el escenario del punto 5. Más fácil de razonar sobre integridad (append-only). Trade-off: suma I/O y complejidad (manejo de crecimiento en desconexiones largas, limpieza tras envío exitoso, posible necesidad de idempotency key del lado API para evitar duplicados en reintento).

**B. Cola en memoria con límite y drop-más-antiguo-primero (ring buffer/deque acotado).**
Más simple de implementar, sin I/O extra. Trade-off: no sobrevive crash/reboot — mismo problema de pérdida total que existe hoy si el proceso muere con la cola llena, que es justamente uno de los escenarios que motiva este diagnóstico (punto 5). Riesgo de pérdida silenciosa de eventos si la desconexión dura más que la capacidad del buffer.

**Trade-off central**: A prioriza no perder eventos ante un crash pero suma complejidad e I/O y expone el problema de duplicados sin idempotencia (punto 8); B es más simple pero no resuelve el caso "el agente se cae con la cola llena", que es el riesgo real que un buffer buscaría mitigar.
