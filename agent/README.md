# Agente PEP

Corre en el host (Windows), captura eventos y los manda a la API por `POST /eventos`; ejecuta la acción que la API decide. Arquitectura completa en `docs/agente/arquitectura_agent.md`.

## Credencial y canal

- **Key individual obligatoria.** El agente se autentica con `SCORING_AGENT_KEY` (o `--api-key`), una key propia del host. Se da de alta con:

  ```
  python scripts/manage_agent_key.py alta <agent_id> --uid <uid> [--uid <otro_uid>]
  ```

  La key queda atada a ese `agent_id` y a esos `uid`. Sin key, el agente no arranca.
- **Sin fallback a la admin key.** `SCORING_ADMIN_KEY` ya no se usa sola. Solo para la demo local existe `--allow-admin-key`, y se acepta únicamente con la API en loopback (`127.0.0.1`, `::1`, `localhost`).
- **Solo HTTPS fuera de loopback.** `--api-url http://...` contra otro host se rechaza al arrancar: con http la key y el evento viajarían en claro.

## Rechazos y circuit breaker

La API rechaza con **403** un evento cuyo `params.agent_id` no es el de la key, un evento o una confirmación de acción para un `uid` que la key no tiene, y las keys viejas dadas de alta sin `uids` (hay que volver a darlas de alta con `--uid`).

Para el agente, **un 403 cuenta como error de autenticación, igual que un 401** (`AUTH_STATUS_CODES` en `agent/api_client.py`):

- A los `DEFAULT_BREAKER_THRESHOLD` (3) rechazos 401/403 seguidos se abre el circuit breaker.
- Con el breaker abierto, los eventos se guardan en el buffer (`event_buffer.jsonl`, TTL 3 h) y el reenvío pasa a un sondeo cada `DEFAULT_BREAKER_POLL_INTERVAL_SEC` (300 s).
- El breaker cierra con la primera respuesta 2xx. El agente nunca deja de vigilar localmente.

Un 403 persistente casi siempre es un error de configuración (`--uid` o `--agent-id` distintos de los del alta), no una caída: revisar el log del servidor, que registra el `agent_id` de la key y el `uid` pedido.
