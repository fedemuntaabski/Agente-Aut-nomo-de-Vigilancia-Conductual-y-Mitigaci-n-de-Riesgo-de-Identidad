# Limitaciones conocidas

Limitaciones deliberadas o aceptadas, no bugs. Ante cualquier duda, el código es la fuente de verdad.

## Modelos y evaluación

- **ISO de CLUE fuera de dominio en host**: aplicado a telemetría de host alerta el 53,66 % de los días contra el 4,13 % de un ISO entrenado en host, con rankings sin relación. Es el único detector de score del default. No se promovió ningún ISO de host.
- **Sustitución de cuenta sin cobertura**: sin Markov, ningún detector del default mira el orden de los eventos. Vuelve con `SCORING_TERCER_MODELO=markov`.
- **Sin recall medible**: ningún dataset propio admitido trae ataques. CLUE y LANL 2017 dan FPR; "cobertura" no es detección.
- **El país como regla, no como señal aprendida** (desde el 16/11): el IF ya no usa `n_distinct_countries`. Un país conocido nuevo fija el nivel mínimo en crítico (`SCORING_PAIS_NUEVO_NIVEL`). Es una decisión de política, no detección: en CLUE el país falta en el 99,95 % de los eventos de entrenamiento, y la regla no tiene evidencia propia de eficacia. Medida en otro dominio real (IAM-UEBA, SSO en producción, 16/11): dispara en el 1,82 % de los usuario-días con país, por encima del 1 % fijado de antemano. En IAM sería ruidosa en `critico` (`docs/data/iam_ueba.md`).
- **Regla de ubicación ruidosa fuera de CLUE** (decisión del autor, 16/11: se mantiene `critico`): en CLUE DEV dispara en el 0 % de los usuario-días, en HEIAuthRisk en el 0,45 % y en IAM-UEBA en el 1,82 %. Para un despliegue sobre IAM/SSO se recomienda `SCORING_PAIS_NUEVO_NIVEL=alto`. El crítico de la demo depende de esta regla.
- **La red del host se traduce a `public_share_accessed`**: el agente manda cada conexión saliente con ese tipo (`agent/collectors.py`, `NETWORK_CONNECTION`), que en CLUE es un evento de compartición (1,7 % de la compartición). Cualquier variable que cuente compartición cambia de significado en el host. Por eso se descartó el candidato `v1c` de M3 con los 8 tipos.
- **Demo real en el host y ruido de procesos** (07/12): con `demo_exfil.py` real y el agente vivo, el crítico llegó antes de la VPN (score 92) con y sin `--exponer`, porque el agente reporta como `app_enabled` los procesos ajenos que hay en la máquina (shells, editor). No depende de D1, D5 ni 3d. `demo/README.md` ya pide cerrar programas antes de grabar.
- **Margen chico de la demo sin VPN**: con el guion largo de `demo_exfil.py` (14 ciclos), el default llega a `alto` con score 89,50, a 0,5 puntos del crítico (16/11). Un IF reentrenado con otra columna (M3 v7) lo cruzó (90,48) sin regla de ubicación. En el ensayo en proceso (`scripts/ensayo_demo_pep.py --ciclos-exfil 14 --ciclos-vpn 0`, +45 s por evento; 07/12) el mismo guion **sí llega a crítico** (90,79 en el evento 81): el margen depende de la cadencia de eventos.
- **Novedad de recurso sin efecto en el nivel** (desde el 16/11): en el camino por defecto es informativa. En CLUE DEV, ninguna de sus 58 alertas propias merecía revisión.
- **Etiquetado de una sola analista** (07/12): la referencia es el juicio de triage de una persona (Vani). La primera ronda la hizo viendo la propuesta (ancla); la segunda, a ciegas. Su acuerdo consigo misma es alto (kappa 0,89 en 40 repetidos), pero no hay un segundo analista. Con las dos rondas hay 20 positivos de 11 usuarios: el recall sin ponderar tiene IC 0,34 a 0,74, y **el recall ponderado (0,21) depende de un solo caso aleatorio** (IC 0,04 a 0,83). El protocolo usa la línea base propia (D1 es en parte circular con la primera ronda; la segunda la confirma) y una regla de compartición pública. La elección de la novedad informativa (16/11) usó etiquetas de DEV, así que la cifra del vigente es optimista. HOLDOUT ya tiene tres usos y no se usó un cuarto.
- **Compartición pública sin feature** (07/12): 7 de los 9 días que Vani marcó y el vigente no alertó son links públicos con edición sobre contenido que ya existía. El agregado diario solo lo ve como más tipos de evento distintos; el IF los ubica alto (`risk_iso` 92 a 97) y la calibración los deja en `medio`. En el host no hay compartición real (ver la traducción de la red a `public_share_accessed`), así que un detector de compartición no se transferiría al agente. El vigente detectaba 3 de 10 positivos de compartición y 8 de 10 de volumen (`docs/mejora_matriz_20261207/04_errores.md`). Desde el 07/12 el detector de exposición (3d) cubre parte de ese patrón con una regla aparte (2 TP más en la ronda 2, parcialmente circular).
- **Una cuenta automática concentra las alertas**: en CLUE DEV, una cuenta con `login_attempt` cada 32 s generaba 61 de las 111 alertas del vigente anterior (75,7 % de las alertas en 5 usuarios). El IF compara contra la población: el automatismo propio de un usuario le parece anómalo todos los días. Con D1 en el default (07/12) baja a 14; declarándola como cuenta de servicio (3b), a 4. Con las dos rondas de etiquetas, U34 tiene 57 de los 100 FP del vigente. Excluir su automatismo por periodicidad (D2') casi no lo toca: sus pausas rompen la periodicidad en la mayoría de los días.
- **Percentil ISO sensible a empates** (resuelto el 07/12 con D5): el rango medio con tolerancia 1e-9 eliminó las diferencias entre Windows y Linux (replay A3: Δ 0,0 en 689 eventos, antes hasta 0,387).
- **La puerta D1 cuenta conexiones como compartición en el host** (07/12): el grupo compartición de la línea base propia son los tipos con "share", y el agente manda cada conexión de red como `public_share_accessed`. En el host, un día con más conexiones que de costumbre (2 × su p90) o con un récord de conexiones mantiene la alerta aunque el resto sea habitual. La puerta solo aplica con ≥ 5 días de historia: no toca a `demo-pfi` ni a usuarios nuevos; a Lucía (12 días sembrados) sí, sin cambio en la demo porque su crítico viene de la regla de ubicación.
- **D1 es una línea base de volumen, no de contenido** (07/12): baja a `medio` las alertas de días que no superan su propio volumen, aunque el IF las vea raras por otra razón (horario, mezcla de tipos). En la unión no perdió ningún TP, pero la confirmación sin circularidad (ronda 2) son 5 FP de una sola cuenta.
- **Detector de exposición (3d) parcialmente circular y limitado en el host** (07/12): en CLUE aporta 2 TP de la ronda 2 usando la misma noción que el protocolo de etiquetado (link público con edición sobre contenido existente). En el host depende de que el proceso de la conexión tenga el archivo abierto al momento del sondeo (`psutil.open_files`): leer, cerrar y después conectar no se ve. En LANL 2017 no se puede medir (sin archivos ni conexiones salientes; la cota del componente "destino nuevo" es 9,02 %). El estado de rutas crece con eventos CLUE (con `path`); con eventos del agente no.
- **Cuentas de servicio solo por API** (07/12): `PUT /config/cuentas_servicio`; el autor prefirió no tener editor en el dashboard. La única medición es optimista (la cuenta se eligió por su categoría de etiquetado).
- **Calibración siempre (3c-1) no promovida** (07/12): baja FP y mejora el orden (PR-AUC 0,238 contra 0,202), pero con una sola escala calibrada el arranque en frío queda en 0 % (ciego los primeros días) y la demo no llega a alto sin VPN. Queda apagada (`SCORING_CALIBRACION_SIEMPRE`) para decisión del autor, igual que D4.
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
- **Latencia en la nube**: p95 de 3.671 ms en `POST /eventos` (07/12; 3.110 ms el 16/11 con un RTT parecido) con la API en EC2 y Redis/Postgres gestionados en otra región (~20 viajes secuenciales de ~124 ms). El aumento probablemente viene de la lectura de `cuentas_servicio` en cada evento (sin cache de config) y del estado de rutas de 3d con eventos CLUE; no se aisló. Local (07/12): p95 13,90 ms.
- **Resolución de IAM síncrona** dentro de `POST /eventos`: el enforcement no la espera (nivel y acción ya están decididos), y el cache por uid (TTL 30 min) y el cache de fallas (60 s) acotan su costo.
- **Docker no se mantiene activamente**: `docker_config/` sirve de referencia; el despliegue usado es el de `infra/`.

## Frontend

- Suite de 112 pruebas (07/12), con 98,3 % de líneas cubiertas: páginas y formularios renderizados con respuestas de la API simuladas (`src/test/api.tsx`). La integración real con la API se sigue validando a mano y en la demo.
- **CI sin correr** desde el 08/11 (`startup_failure` del lado de GitHub): la suite se verifica en local.
- Páginas de listado y formularios de `/umbrales` con estructura repetida (deuda de mantenibilidad sin impacto funcional).
- Bundle de `recharts` de ~764 kB.
