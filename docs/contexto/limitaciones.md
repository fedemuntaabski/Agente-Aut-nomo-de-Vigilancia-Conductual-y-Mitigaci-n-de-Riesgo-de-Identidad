# Limitaciones conocidas

Limitaciones deliberadas o aceptadas, no bugs. Ante cualquier duda, el código es la fuente de verdad.

## Modelos y evaluación

- **ISO de CLUE fuera de dominio en host**: aplicado a telemetría de host alerta el 53,66 % de los días contra el 4,13 % de un ISO entrenado en host, con rankings sin relación. Es el único detector de score del default. No se promovió ningún ISO de host.
- **Sustitución de cuenta sin cobertura**: sin Markov, ningún detector del default mira el orden de los eventos. Vuelve con `SCORING_TERCER_MODELO=markov`.
- **Sin recall medible**: ningún dataset propio admitido trae ataques. CLUE y LANL 2017 dan FPR; "cobertura" no es detección.
- **El país como regla, no como señal aprendida** (desde el 16/11): el IF ya no usa `n_distinct_countries`. Un país conocido nuevo fija el nivel mínimo en crítico (`SCORING_PAIS_NUEVO_NIVEL`). Es una decisión de política, no detección: en CLUE el país falta en el 99,95 % de los eventos de entrenamiento, y la regla no tiene evidencia propia de eficacia. Medida en otro dominio real (IAM-UEBA, SSO en producción, 16/11): dispara en el 1,82 % de los usuario-días con país, por encima del 1 % fijado de antemano. En IAM sería ruidosa en `critico` (`docs/data/iam_ueba.md`).
- **Regla de ubicación ruidosa fuera de CLUE** (decisión del autor, 16/11: se mantiene `critico`): en CLUE DEV dispara en el 0 % de los usuario-días, en HEIAuthRisk en el 0,45 % y en IAM-UEBA en el 1,82 %. Para un despliegue sobre IAM/SSO se recomienda `SCORING_PAIS_NUEVO_NIVEL=alto`. El crítico de la demo depende de esta regla.
- **La red del host se traduce a `public_share_accessed`**: el agente manda cada conexión saliente con ese tipo (`agent/collectors.py`, `NETWORK_CONNECTION`), que en CLUE es un evento de compartición (1,7 % de la compartición). Cualquier variable que cuente compartición cambia de significado en el host. Por eso se descartó el candidato `v1c` de M3 con los 8 tipos.
- **Margen chico de la demo sin VPN**: con el guion largo de `demo_exfil.py` (14 ciclos), el default llega a `alto` con score 89,50, a 0,5 puntos del crítico (16/11). Un IF reentrenado con otra columna (M3 v7) lo cruzó (90,48) sin regla de ubicación. En el ensayo en proceso (`scripts/ensayo_demo_pep.py --ciclos-exfil 14 --ciclos-vpn 0`, +45 s por evento; 07/12) el mismo guion **sí llega a crítico** (90,79 en el evento 81): el margen depende de la cadencia de eventos.
- **Novedad de recurso sin efecto en el nivel** (desde el 16/11): en el camino por defecto es informativa. En CLUE DEV, ninguna de sus 58 alertas propias merecía revisión.
- **Etiquetado de una sola analista y con ancla** (07/12): la referencia es el juicio de triage de una persona (Vani), que vio la etiqueta propuesta. Solo 14 positivos y casos agrupados por usuario (uno aporta 58 de 403): los IC de recall son anchos y el recall ponderado no sostiene ninguna conclusión. El protocolo usa la línea base propia, igual que la propuesta D1, que por eso es en parte circular. La elección de la novedad informativa (16/11) usó estas etiquetas de DEV, así que la cifra del vigente es optimista. HOLDOUT ya tiene tres usos y no se usó un cuarto. La segunda ronda a ciegas (600 casos) está en curso.
- **Una cuenta automática concentra las alertas**: en CLUE DEV, una cuenta con `login_attempt` cada 32 s genera 61 de las 111 alertas del vigente (75,7 % de las alertas en 5 usuarios). El IF compara contra la población: el automatismo propio de un usuario le parece anómalo todos los días. Comparar con la línea base propia lo baja a 14 (D1, `docs/revision_modelos_20261207/05_propuestas.md`).
- **Percentil ISO sensible a empates**: `to_risk_percentile` toma el lado derecho del bloque de empates de `iso_train_reference` (hasta 241 referencias empatadas). Una diferencia de un bit en la `decision_function` entre Windows y Linux mueve el score hasta 0,49 puntos. En DEV cambia 12 niveles medio ↔ bajo y ninguna alerta. El rango medio con tolerancia lo elimina (D5).
- **Alertas por arrastre del decaimiento**: 11 de las 111 alertas del vigente vienen solo del decaimiento de días anteriores; ninguna de las 7 etiquetadas merecía revisión.
- **Arranque en frío**: FPR ≥ alto de 10,00 % en los primeros 3 días de un usuario nuevo (16/11; antes 11,43 %). Sin historia, el ISO va sin calibrar. Calibrar los días con ≥ 20 eventos la baja a 7,62 %, menos que los 3 puntos pedidos de antemano (M2, resultado negativo). Mecánica (07/12): sin calibrar, el umbral `alto` (70) cae en el percentil 70 de los días de train, así que el 30 % de los días típicos quedaría ≥ alto.
- **Reentrenamiento y `v1c`**: el pipeline de reentrenamiento (Fase3 → gate) solo produce el feature set v1. Un default `v1c` no podría reentrenarse: el gate no promovería (fail-safe). Hoy no aplica, porque `v1c` no se promovió.
- **Salto al cerrar el primer chunk LSTM** (solo camino `lstm`): el autoencoder no aporta señal hasta completar 50 eventos; al cerrarse el primero el blend pasa de 100 % ISO a 50/50.
- **Sesgo del RMS en el baseline personal**: `_rms_percentile` mapea un valor siempre ≥ 0 con una CDF normal de dos colas, lo que sesga hacia percentiles altos en usuarios inmaduros. Documentado, no rediseñado.
- **Self-poisoning del baseline personal**: los eventos anómalos no actualizan el baseline, y el corrimiento lento se detecta y audita (`drift_alerts`), pero no hay reset automático.

## Agente

- **Solo Windows**: decisión de alcance. La API no asume nada específico de Windows.
- **`DEMO_ROOT` como único alcance de enforcement**: restricción de seguridad intencional para no modificar el sistema operativo real en una demo.
- **Ruido de procesos**: `DEFAULT_PROCESS_NOISE_DENYLIST` filtra procesos de sistema y `DEFAULT_PROCESS_COALESCE_LIST` agrupa procesos del navegador. Mitiga el ruido conocido, no lo elimina.
- **Sin heartbeat**: "sin reportar" en el listado de usuarios (`SIN_REPORTAR_SEGUNDOS = 900`) no distingue agente caído de usuario inactivo.
- **Resiliencia agente ↔ API**: reintentos ante timeout, error de conexión y 5xx; los eventos que agotan reintentos se guardan en `DEMO_ROOT/event_buffer.jsonl` (TTL 3 h, tope 20.000 eventos, descarte siempre logueado) y la API deduplica del lado servidor.

## Seguridad

- **Autenticación fail-open**: sin `SCORING_API_KEY`/`SCORING_AGENT_KEY`/`SCORING_ADMIN_KEY` la API queda abierta. Es una simplificación de desarrollo, no el comportamiento esperado en producción.
- **Login del dashboard**: `ADMIN_PASSWORD` y `OPERADOR_PASSWORD` son obligatorias; con valores de ejemplo o placeholders el login se rechaza siempre.
- **Key de agente**: `POST /eventos` usa su propio tier (`require_agent_key`); además hay alta y revocación de keys por agente (`scripts/manage_agent_key.py`).
- **Sin anonimización, HMAC ni criptografía propia**: no existen en el sistema. `eventos_crudos` guarda el `uid` sin anonimizar.

## Persistencia y operación

- **`eventos_crudos` crece sin límite**: no hay retención ni poda. La escritura es síncrona en cada evento.
- **Latencia en la nube**: p95 de 3.110 ms en `POST /eventos` con la API en EC2 y Redis/Postgres gestionados en otra región (~20 viajes secuenciales de ~124 ms). Local (camino por defecto, 16/11): p95 13,51 ms.
- **Resolución de IAM síncrona** dentro de `POST /eventos`: el enforcement no la espera (nivel y acción ya están decididos), y el cache por uid (TTL 30 min) y el cache de fallas (60 s) acotan su costo.
- **Docker no se mantiene activamente**: `docker_config/` sirve de referencia; el despliegue usado es el de `infra/`.

## Frontend

- Suite chica: 35 pruebas, con 34,92 % de líneas cubiertas. Las páginas se validan manualmente contra la API local.
- **CI sin correr** desde el 08/11 (`startup_failure` del lado de GitHub): la suite se verifica en local.
- Páginas de listado y formularios de `/umbrales` con estructura repetida (deuda de mantenibilidad sin impacto funcional).
- Bundle de `recharts` de ~764 kB.
